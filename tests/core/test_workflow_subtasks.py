"""``parse`` reads a workflow task's SQL from its subtasks, and a task without SQL is its own outcome.

A scheduler exports a workflow as one task JSON whose ``meta.sql`` is empty: the scripts are
in ``meta.subtasks[].sql`` and ``meta.workflow_dag`` says what runs after what. Each subtask
that has SQL is parsed as a task of its own, named ``<workflow>__<subtask>`` from the file
alone. A task with no SQL anywhere (a data sync) is neither parsed nor failed: it is counted
and listed. SQL that is lost -- a subtask the exporter reports an error for, a workflow
without its subtasks, a template without its instance -- stays an input failure. All names
are synthetic.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from scope_lineage.cli import main

from .table_semantics_demo import read_json, run, write_json


def _node(ident: str, label: str) -> dict:
    return {"id": ident, "label": label}


def _edge(source: str, target: str) -> dict:
    return {"source": source, "target": target}


def _workflow() -> dict:
    return {"meta": {
        "task_id": "900", "task_name": "order_flow", "is_workflow": True,
        "project_name": "demo", "owner": "flow_owner", "schedule": "0 0 2 * * ?",
        "schedule_cycle": "daily", "description": "builds the order summary",
        "expect_date": "2026-01-03", "sql": "", "task_sql": "", "task_parameters": [],
        "upstream_tasks": [{"task_id": 800, "task_name": "orders_sync"}],
        "downstream_tasks": [{"task_id": 950, "task_name": "order_report"}],
        "subtasks": [
            {"task_id": "903", "task_name": "summary", "status": "success", "error_code": None,
             "sql": "INSERT OVERWRITE TABLE demo_mart.summary SELECT o.id, i.qty "
                    "FROM demo_tmp.o o JOIN demo_tmp.i i ON o.id = i.id WHERE o.dt = '20260102'",
             "task_sql": "INSERT OVERWRITE TABLE ${db}.summary SELECT o.id, i.qty "
                         "FROM demo_tmp.o o JOIN demo_tmp.i i ON o.id = i.id WHERE o.dt = '${dt}'",
             "task_parameters": [{"paramKey": "db", "paramValue": "demo_mart"},
                                 {"paramKey": "dt", "paramValue": "[yyyyMMdd-1D]"}],
             "upstream_tasks": [{"task_id": 901, "task_name": "load"}],
             "schedule": "0 0 3 * * ?", "owner": "summary_owner"},
            {"task_id": "901", "task_name": "load", "status": "success", "error_code": None,
             "sql": "INSERT OVERWRITE TABLE demo_tmp.o SELECT id, dt FROM demo_ods.orders"},
            {"task_id": "902", "task_name": "load_items", "description": " ",
             "sql": "INSERT OVERWRITE TABLE demo_tmp.i SELECT id, qty FROM demo_ods.items"},
            {"task_id": "904", "task_name": "push", "task_type": "sync", "sql": "",
             "output_tables": ["demo_out.summary"]},
        ],
        "workflow_dag": {
            "nodes": [_node("s", "order_flow_start"), _node("a", "load"), _node("b", "load_items"),
                      _node("c", "summary"), _node("d", "push"), _node("e", "order_flow_end")],
            "edges": [_edge("s", "a"), _edge("s", "b"), _edge("a", "c"), _edge("b", "c"),
                      _edge("c", "d"), _edge("d", "e")],
        },
    }}


SUBTASKS = ("order_flow__load", "order_flow__load_items", "order_flow__summary")


def _parse(work: Path, documents: dict[str, dict], *flags: str, expect: int = 0) -> Path:
    for name, document in documents.items():
        write_json(work / "tasks" / name, document)
    assert run("parse", "--input-dir", work / "tasks", "--out", work / "out", *flags) == expect
    return work / "out"


def _lineage(out: Path, name: str) -> dict:
    return read_json(out / name / "lineage.json")


def _names(out: Path) -> set[str]:
    return {path.parent.relative_to(out).as_posix() for path in out.rglob("lineage.json")}


@pytest.fixture(scope="module")
def parsed(tmp_path_factory) -> Path:
    return _parse(tmp_path_factory.mktemp("flow"), {"flow/order_flow.json": _workflow()})


# ------------------------------------------------------------------ subtasks


def test_each_subtask_with_sql_is_a_task_of_its_own(parsed: Path) -> None:
    assert _names(parsed) == {f"flow/{name}" for name in SUBTASKS}
    document = _lineage(parsed / "flow", "order_flow__summary")

    assert document["task_id"] == "order_flow__summary"
    assert list(document["final_table_states"]) == ["demo_mart.summary"]


def test_a_subtask_links_to_its_workflow_and_takes_what_it_lacks_from_it(parsed: Path) -> None:
    assert _lineage(parsed / "flow", "order_flow__load_items")["task_meta"] == {
        "task_name": "load_items", "task_id": "902", "project": "demo", "owner": "flow_owner",
        "schedule": "0 0 2 * * ?", "schedule_cycle": "daily",
        "description": "builds the order summary", "expect_date": "2026-01-03",
        "source_file": "flow/order_flow.json",
        "workflow_name": "order_flow", "workflow_task_id": "900",
        "upstream_tasks": ["orders_sync"], "downstream_tasks": ["order_flow__summary"],
    }


def test_what_a_subtask_says_itself_wins(parsed: Path) -> None:
    meta = _lineage(parsed / "flow", "order_flow__summary")["task_meta"]

    assert (meta["schedule"], meta["owner"]) == ("0 0 3 * * ?", "summary_owner")


def test_a_project_code_is_not_hidden_by_the_workflows_project_name(tmp_path) -> None:
    flow = _workflow()
    flow["meta"]["subtasks"][1]["project_code"] = "other"
    out = _parse(tmp_path, {"f.json": flow})

    assert _lineage(out, "order_flow__load")["task_meta"]["project"] == "other"


def test_the_order_comes_from_the_dag(parsed: Path) -> None:
    """``summary`` itself registers one of its two predecessors; the DAG has both. Start and
    end nodes are not tasks, so the first and last subtasks take the workflow's own."""
    dependencies = _lineage(parsed / "flow", "order_flow__summary")["task_dependencies"]

    assert [(item["task_name"], item["task_id"], item["source"])
            for item in dependencies["upstream_tasks"]] == [
        ("order_flow__load", "901", "task_info.meta.workflow_dag"),
        ("order_flow__load_items", "902", "task_info.meta.workflow_dag")]
    assert [item["task_name"] for item in dependencies["downstream_tasks"]] == ["order_flow__push"]
    [first] = _lineage(parsed / "flow", "order_flow__load")["task_dependencies"]["upstream_tasks"]
    assert (first["task_name"], first["source"]) == ("orders_sync", "task_info.meta.upstream_tasks")
    assert first["raw_record"] == {"task_id": 800, "task_name": "orders_sync"}


def test_without_a_dag_the_subtasks_own_registrations_give_the_order(tmp_path) -> None:
    flow = _workflow()
    del flow["meta"]["workflow_dag"]
    flow["meta"]["subtasks"][0]["upstream_tasks"].append({"task_id": 7, "task_name": "outside"})
    out = _parse(tmp_path, {"f.json": flow})

    assert _lineage(out, "order_flow__summary")["task_meta"]["upstream_tasks"] == [
        "order_flow__load", "outside"]


@pytest.mark.parametrize("dag", [
    "x", {"nodes": 3, "edges": [1]}, {"nodes": [None], "edges": None},
    {"nodes": [_node("x", "x1"), _node("y", "y1")],
     "edges": [_edge("x", "y"), _edge("y", "x"), _edge("x", "nowhere")]},
])
def test_an_unusable_dag_does_not_lose_a_subtask(tmp_path, dag) -> None:
    flow = _workflow()
    flow["meta"]["workflow_dag"] = dag

    assert _names(_parse(tmp_path, {"f.json": flow})) == set(SUBTASKS)


def test_a_subtasks_template_is_read_like_a_tasks(parsed: Path) -> None:
    diagnostics = read_json(parsed / "flow/order_flow__summary/diagnostics.json")
    [warning] = [w for w in diagnostics["warnings"] if w["type"] == "task_template_sql_used"]

    assert warning["bound_parameters"] == {"db": 1}


def test_the_instance_switch_reaches_subtasks(tmp_path) -> None:
    out = _parse(tmp_path, {"f.json": _workflow()}, "--instance-sql")

    assert "20260102" in (out / "order_flow__summary/lineage.json").read_text(encoding="utf-8")


def test_the_published_documents_are_valid(parsed: Path) -> None:
    from scope_lineage.contract import validate_lineage_document

    for path in parsed.rglob("lineage.json"):
        validate_lineage_document(read_json(path))
    with pytest.raises(jsonschema.ValidationError):
        document = _lineage(parsed / "flow", "order_flow__load")
        validate_lineage_document({**document, "task_meta": {"workflow_name": 7}})


def test_a_workflow_with_sql_of_its_own_keeps_it(tmp_path) -> None:
    flow = _workflow()
    flow["meta"]["sql"] = "INSERT OVERWRITE TABLE demo_mart.own SELECT id FROM demo_ods.orders"
    out = _parse(tmp_path, {"f.json": flow})

    assert _names(out) == {"order_flow", *SUBTASKS}
    assert "workflow_name" not in _lineage(out, "order_flow")["task_meta"]


def test_a_workflow_inside_a_workflow_is_read_too(tmp_path) -> None:
    flow = _workflow()
    inner = {"task_id": "910", "task_name": "inner", "is_workflow": True, "subtasks": [
        {"task_id": "911", "task_name": "leaf",
         "sql": "INSERT OVERWRITE TABLE demo_mart.leaf SELECT id FROM demo_ods.orders"}]}
    flow["meta"]["subtasks"].append(inner)
    out = _parse(tmp_path, {"f.json": flow})
    meta = _lineage(out, "order_flow__inner__leaf")["task_meta"]

    assert (meta["workflow_name"], meta["schedule"]) == ("order_flow__inner", "0 0 2 * * ?")


# ------------------------------------------------------------------ names


def test_the_same_subtask_name_in_two_workflows_does_not_clash(tmp_path) -> None:
    other = _workflow()
    other["meta"]["task_name"] = "return_flow"
    alone = {"meta": {"task_name": "load", "sql": "INSERT INTO demo_mart.x SELECT 1 AS id"}}
    out = _parse(tmp_path, {"a.json": _workflow(), "b.json": other, "c.json": alone})

    assert {"load", "order_flow__load", "return_flow__load"} <= _names(out)


def test_subtasks_of_one_name_are_told_apart_by_task_id(tmp_path, capsys) -> None:
    flow = _workflow()
    flow["meta"]["subtasks"][2]["task_name"] = "load"
    out = _parse(tmp_path, {"f.json": flow})

    assert _names(out) == {"order_flow__load__901", "order_flow__load__902", "order_flow__summary"}


def test_subtasks_nothing_tells_apart_fail_and_the_others_are_kept(tmp_path, capsys) -> None:
    flow = _workflow()
    flow["meta"]["subtasks"][2].update(task_name="load", task_id="901")
    out = _parse(tmp_path, {"f.json": flow}, expect=1)
    captured = capsys.readouterr()

    assert _names(out) == {"order_flow__summary"}
    assert "input_failed=2" in captured.out
    assert "more than one subtask" in captured.err


def test_two_tasks_of_one_output_directory_are_refused_not_overwritten(tmp_path, capsys) -> None:
    flow = _workflow()
    flow["meta"]["subtasks"][1]["task_name"] = "a#b"
    flow["meta"]["subtasks"][2]["task_name"] = "a_b"
    _parse(tmp_path, {"f.json": flow}, expect=1)

    assert "output directory collision" in capsys.readouterr().err


def test_the_task_name_switch_renames_the_workflow(tmp_path) -> None:
    write_json(tmp_path / "f.json", _workflow())
    assert run("parse", "--task-file", tmp_path / "f.json", "--task-name", "renamed",
               "--out", tmp_path / "out") == 0

    assert _names(tmp_path / "out") == {name.replace("order_flow", "renamed") for name in SUBTASKS}


# ------------------------------------------------------------------ no SQL


SYNC = {"meta": {"task_id": "77", "task_name": "orders_sync", "task_type": "sync", "sql": "",
                 "output_tables": ["demo_ods.orders"], "subtasks": []}}


def test_a_task_without_sql_is_counted_and_listed_apart_from_failures(tmp_path, capsys) -> None:
    out = _parse(tmp_path, {"f.json": _workflow(), "sync/s.json": SYNC})
    captured = capsys.readouterr()

    assert "tasks=3," in captured.out and "input_failed=0," in captured.out
    assert ", no_sql=2, workflow_subtasks=3" in captured.out
    assert "No SQL: 2 task(s)" in captured.out
    assert "FAILED" not in captured.err
    assert read_json(out / "tasks_without_sql.json") == {
        "artifact_kind": "tasks_without_sql_report",
        "task_count": 2,
        "tasks": [
            {"task_name": "order_flow__push", "task_id": "904", "task_type": "sync",
             "workflow_name": "order_flow", "source_file": "f.json",
             "output_tables": ["demo_out.summary"]},
            {"task_name": "orders_sync", "task_id": "77", "task_type": "sync",
             "workflow_name": None, "source_file": "sync/s.json",
             "output_tables": ["demo_ods.orders"]},
        ],
    }


def test_a_run_with_nothing_else_to_report_says_nothing_new(tmp_path, capsys) -> None:
    out = _parse(tmp_path, {"t.json": {"meta": {
        "task_name": "t", "sql": "INSERT INTO demo_mart.x SELECT 1 AS id"}}})

    printed = capsys.readouterr().out
    assert "no_sql" not in printed and "workflow_subtasks" not in printed
    assert not (out / "tasks_without_sql.json").exists()


def test_a_run_that_parsed_nothing_still_ends_non_zero(tmp_path, capsys) -> None:
    write_json(tmp_path / "s.json", SYNC)
    command = ["parse", "--task-file", str(tmp_path / "s.json"), "--out", str(tmp_path / "out")]

    assert main(command) == 1
    captured = capsys.readouterr()
    assert "orders_sync" in captured.out and "input_failed=0" in captured.out
    assert not (tmp_path / "out").exists()
    assert main([*command, "--allow-partial"]) == 0


def test_the_preflight_does_not_count_a_task_without_sql_as_a_failure(tmp_path, capsys) -> None:
    write_json(tmp_path / "schema.json", {"demo_ods.orders": ["id"], "demo_mart.x": ["id"]})
    document = {"meta": {"task_name": "t", "sql": "INSERT INTO demo_mart.x SELECT id FROM demo_ods.orders"}}
    out = _parse(tmp_path, {"t.json": document, "s.json": SYNC},
                 "--metadata-preflight", "--schema", str(tmp_path / "schema.json"))

    assert read_json(out / "metadata_gaps.json")["input_failed_count"] == 0
    assert "No SQL: 1 task(s)" in capsys.readouterr().out


@pytest.mark.parametrize(("change", "said"), [
    ({"subtasks": []}, "no subtasks"),
    ({"subtasks": [], "is_workflow": False, "task_sql": "SELECT 1"}, "meta.task_sql"),
    ({"subtasks": [], "is_workflow": False, "sql": ["SELECT 1"]}, "meta.sql"),
    ({"subtasks": [{"task_name": "a", "sql": "", "status": "error", "error_code": "E42"}]}, "E42"),
    ({"subtasks": [{"task_name": "a", "sql": "", "task_sql": "SELECT 1"}]}, "task_sql"),
    ({"subtasks": [{"sql": "SELECT 1"}]}, "task_name"),
    ({"subtasks": ["a"]}, "object"),
])
def test_sql_that_was_lost_is_an_input_failure(tmp_path, capsys, change, said) -> None:
    flow = _workflow()
    flow["meta"].update(change)
    _parse(tmp_path, {"f.json": flow}, expect=1)
    captured = capsys.readouterr()

    assert "input_failed=1" in captured.out and "no_sql" not in captured.out
    assert said in captured.err


def test_a_workflow_that_reports_trouble_still_gives_its_subtasks(tmp_path, capsys) -> None:
    flow = _workflow()
    flow["meta"].update(status="error", error_code="E1", task_sql="SELECT 1")
    out = _parse(tmp_path, {"f.json": flow}, expect=1)

    assert _names(out) == set(SUBTASKS)
    assert "input_failed=1" in capsys.readouterr().out


@pytest.mark.parametrize("document", [{"total": 3, "results": []}, {"meta": {}}, [1]])
def test_a_json_that_is_no_task_is_an_input_failure(tmp_path, capsys, document) -> None:
    _parse(tmp_path, {"f.json": document}, expect=1)

    assert "input_failed=1" in capsys.readouterr().out


# ------------------------------------------------------------------ packets


def _packed(work: Path, documents: dict[str, dict], only: str) -> dict:
    out = _parse(work, documents)
    assert run("semantic", "packet", "--lineage", out, "--tasks", work / "tasks",
               "--out", work / "packets") == 0
    return read_json(work / "packets" / only / "packet.json")


def test_the_packet_quotes_the_sql_of_the_subtask_that_writes_the_table(tmp_path) -> None:
    decoy = {"meta": {"task_name": "load", "sql": "INSERT INTO demo_mart.x SELECT 1 AS id"}}
    [task] = _packed(tmp_path, {"a.json": decoy, "f.json": _workflow()}, "demo_tmp.o")["tasks"]

    assert task["name"] == "order_flow__load"
    assert task["sql"] == _workflow()["meta"]["subtasks"][1]["sql"]
    assert task["schedule"] == "0 0 2 * * ?"


def test_the_packet_of_a_templated_subtask_quotes_its_template(tmp_path) -> None:
    packet = _packed(tmp_path, {"f.json": _workflow()}, "demo_mart.summary")
    [task] = packet["tasks"]

    assert "TABLE demo_mart.summary" in task["sql"] and "'${dt}'" in task["sql"]
    assert [item["name"] for item in task["scheduling_parameters"]["in_sql"]] == ["dt"]


def test_the_packet_reader_names_what_it_skipped(tmp_path, capsys) -> None:
    _packed(tmp_path, {"f.json": _workflow()}, "demo_tmp.o")

    assert "order_flow__push: no SQL" in capsys.readouterr().err


def test_a_lineage_named_otherwise_does_not_get_another_subtasks_sql(tmp_path) -> None:
    """Every subtask of a workflow is read from one file, so the file alone names none of them."""
    out = _parse(tmp_path, {"f.json": _workflow()})
    for path in out.rglob("lineage.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        document["task_id"] = f"old_{document['task_id']}"
        document["task_meta"]["task_name"] = None
        path.write_text(json.dumps(document), encoding="utf-8")
    assert run("semantic", "packet", "--lineage", out, "--tasks", tmp_path / "tasks",
               "--out", tmp_path / "packets") == 0

    [task] = read_json(tmp_path / "packets/demo_tmp.o/packet.json")["tasks"]
    assert task["sql"] is None
