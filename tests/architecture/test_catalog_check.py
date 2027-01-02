"""The catalog completeness check (``skills/scope-lineage-ontology/scripts/catalog_check.py``).

``catalog validate`` and the merge coverage report catch what is wrong -- a schema error, a
conflict, an unbound column. They pass a catalog that left work undone: a concept drafted
with no attribute at all, an event whose table points at a concept through a foreign
identifier that is not among its participants, and a name or description column bound to
the table's own concept although the code column beside it points at another concept. A
weaker drafter leaves exactly these behind and nothing in the runbook noticed. The check
reads a built ``ontology.json`` (runbook S10g) and lists them.

The tests run it as the runbook does -- a subprocess over a file -- on a made-up catalog
(``concept:task``, ``concept:queue``, ``demo_dwd.task_det``).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"


def _check(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, encoding="utf-8"
    )


def _attr(concept: str, name: str) -> dict:
    return {"id": f"attr:{concept}.{name}", "name": name}


def _ontology(concepts: list[dict], identifiers: list[dict], representations: list[dict]) -> dict:
    return {
        "doc_format": "ontology-json/3",
        "concepts": concepts,
        "identifiers": identifiers,
        "representations": representations,
    }


IDENTIFIERS = [
    {"id": "id:task_id", "identifies": "concept:task"},
    {"id": "id:queue_cd", "identifies": "concept:queue"},
    {"id": "id:cust_id", "identifies": "concept:customer"},
    {"id": "id:rec_id", "identifies": "concept:record"},
]


def _complete() -> dict:
    """A catalog with nothing left undone."""
    return _ontology(
        [
            {"id": "concept:customer", "kind": "entity", "attributes": [_attr("customer", "name")]},
            {"id": "concept:queue", "kind": "entity", "attributes": [_attr("queue", "desc")]},
            {"id": "concept:task", "kind": "entity", "attributes": [_attr("task", "amount")]},
            {
                "id": "concept:record",
                "kind": "event",
                "attributes": [_attr("record", "op_time")],
                "participants": [
                    {"role_name": "customer", "concept": "concept:customer"},
                    {"role_name": "task", "concept": "concept:task"},
                ],
            },
        ],
        IDENTIFIERS,
        [
            {
                "table": "demo_dwd.task_det",
                "concept": "concept:task",
                "bindings": [
                    {"column": "task_id", "to": "identifier", "ref": "id:task_id"},
                    {"column": "queue_cd", "to": "foreign_identifier", "ref": "id:queue_cd"},
                    {"column": "queue_desc", "to": "foreign_attribute", "ref": "attr:queue.desc"},
                    {"column": "amount", "to": "attribute", "ref": "attr:task.amount"},
                ],
            },
            {
                "table": "demo_dwd.record_det",
                "concept": "concept:record",
                "bindings": [
                    {"column": "rec_id", "to": "identifier", "ref": "id:rec_id"},
                    {"column": "cust_id", "to": "foreign_identifier", "ref": "id:cust_id"},
                    {"column": "task_id", "to": "foreign_identifier", "ref": "id:task_id"},
                    {"column": "op_time", "to": "attribute", "ref": "attr:record.op_time"},
                ],
            },
        ],
    )


def _save(tmp_path: Path, ontology: dict) -> Path:
    path = tmp_path / "ontology.json"
    path.write_text(json.dumps(ontology, ensure_ascii=False), encoding="utf-8")
    return path


def _concept(ontology: dict, concept_id: str) -> dict:
    return next(c for c in ontology["concepts"] if c["id"] == concept_id)


def _bindings(ontology: dict, table: str) -> list[dict]:
    return next(r for r in ontology["representations"] if r["table"] == table)["bindings"]


def test_a_complete_catalog_passes(tmp_path):
    result = _check(_save(tmp_path, _complete()))
    assert result.returncode == 0, result.stdout
    assert "0 finding(s)" in result.stdout


def test_a_concept_with_no_attribute_is_reported(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:queue")["attributes"] = []
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    line = next(line for line in result.stdout.splitlines() if "empty_concept" in line)
    assert "concept:queue" in line


def test_an_event_missing_a_participant_its_table_points_at_is_reported(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:record")["participants"] = [{"role_name": "customer", "concept": "concept:customer"}]
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    line = next(line for line in result.stdout.splitlines() if "missing_participant" in line)
    assert "concept:record" in line and "concept:task" in line and "demo_dwd.record_det.task_id" in line


def test_a_description_column_bound_to_the_wrong_concept_is_reported(tmp_path):
    ontology = _complete()
    desc = next(b for b in _bindings(ontology, "demo_dwd.task_det") if b["column"] == "queue_desc")
    desc.update({"to": "attribute", "ref": "attr:task.queue"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    line = next(line for line in result.stdout.splitlines() if "attribute_beside_foreign_identifier" in line)
    assert "demo_dwd.task_det.queue_desc" in line and "concept:queue" in line and "queue_cd" in line


def test_an_attribute_that_only_shares_a_word_is_not_reported(tmp_path):
    # task_amount and queue_cd share no stem once the suffix is removed.
    ontology = _complete()
    # (its own attribute: two columns of one table bound to one attribute are columns_share_attribute)
    _bindings(ontology, "demo_dwd.task_det").append({"column": "task_amount", "to": "attribute", "ref": "attr:task.task_amount"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 0, result.stdout


def test_a_foreign_identifier_to_the_events_own_concept_is_not_a_missing_participant(tmp_path):
    ontology = _complete()
    _bindings(ontology, "demo_dwd.record_det").append({"column": "parent_rec_id", "to": "foreign_identifier", "ref": "id:rec_id"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 0, result.stdout


def test_a_missing_file_exits_2(tmp_path):
    result = _check(tmp_path / "nowhere.json")
    assert result.returncode == 2
    assert "nowhere.json" in result.stderr


def test_a_file_that_is_not_an_ontology_exits_2(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"doc_format": "catalog-digest/1"}), encoding="utf-8")
    result = _check(path)
    assert result.returncode == 2
    assert "ontology-json" in result.stderr


@pytest.mark.parametrize("suffix", ["_desc", "_name"])
def test_both_name_and_description_suffixes_are_matched(tmp_path, suffix):
    ontology = _complete()
    _bindings(ontology, "demo_dwd.task_det").append({"column": f"queue{suffix}", "to": "attribute", "ref": "attr:task.q"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    assert f"demo_dwd.task_det.queue{suffix}" in result.stdout


# ---- semantic omissions: states, units, code columns, and rules the digest carries ----

def _check_with(path: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *extra], capture_output=True, text=True, encoding="utf-8"
    )


def _lines(result: subprocess.CompletedProcess, kind: str) -> list[str]:
    return [line for line in result.stdout.splitlines() if line.startswith(kind + " ")]


DIGEST = {
    "doc_format": "catalog-digest/1",
    "tables": [
        {"table": "demo_dwd.task_det", "rules": [
            {"id": "r1", "kind": "filter", "text": "只读当日分区"},
            {"id": "r2", "kind": "dedup", "text": "每个 task_id 留最新一条"},
            {"id": "r3", "kind": "join", "text": "按 queue_cd 关联队列"},
            {"id": "r12", "kind": "derive", "text": "金额为空时写 0"},
        ]},
        {"table": "demo_dwd.record_det", "rules": []},
        {"table": "demo_dwd.no_rules_det"},
    ],
}


def _save_digest(tmp_path: Path, digest: dict = DIGEST) -> Path:
    path = tmp_path / "digest.json"
    path.write_text(json.dumps(digest, ensure_ascii=False), encoding="utf-8")
    return path


def test_a_state_attribute_with_codes_but_no_states_is_reported(tmp_path):
    ontology = _complete()
    task = _concept(ontology, "concept:task")
    task["attributes"].append({"id": "attr:task.status", "name": "状态", "category": "state", "code_set": "code:task_status"})
    task["attributes"].append({"id": "attr:task.phase", "name": "阶段", "category": "state"})   # no codes: nothing to draft
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    lines = _lines(result, "state_without_states")
    assert len(lines) == 1 and "concept:task" in lines[0] and "attr:task.status" in lines[0]
    # ``states`` is one state machine (an object), as ``catalog build`` writes it
    task["states"] = {"attribute": "attr:task.status", "values": [{"value": "1", "name": "进行中"}], "transitions": []}
    assert _check(_save(tmp_path, ontology)).returncode == 0, _check(_save(tmp_path, ontology)).stdout


def test_one_state_machine_covers_the_concept_and_events_carry_none(tmp_path):
    ontology = _complete()
    task = _concept(ontology, "concept:task")
    task["attributes"] += [
        {"id": "attr:task.status", "name": "状态", "category": "state", "code_set": "code:task_status"},
        {"id": "attr:task.result", "name": "结果", "category": "state", "code_set": "code:task_result"},
    ]
    task["states"] = {"attribute": "attr:task.status", "values": [], "transitions": []}
    record = _concept(ontology, "concept:record")   # an event: the schema gives it no states
    record["attributes"].append({"id": "attr:record.outcome", "name": "结果", "category": "state", "code_set": "code:outcome"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 0, result.stdout


def test_a_measure_without_a_unit_is_reported(tmp_path):
    ontology = _complete()
    amount = _concept(ontology, "concept:task")["attributes"][0]
    amount["category"] = "measure"
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    assert any("attr:task.amount" in line for line in _lines(result, "measure_without_unit"))
    amount["unit"] = "元"
    assert _check(_save(tmp_path, ontology)).returncode == 0


# ---- units: what the material gives, what is left to the owner ----

LEFT_TO_OWNER = "待 owner 确认：单位"


def _measure(ontology: dict, **fields) -> dict:
    amount = _concept(ontology, "concept:task")["attributes"][0]
    amount["category"] = "measure"
    amount.update(fields)
    return amount


def _unit_digest(unit: str | None = None) -> dict:
    """A digest with no rules whose task table lists the amount column, with ``unit``."""
    column = {"column": "amount", "meaning": "金额"}
    if unit:
        column["unit"] = unit
    return {"doc_format": "catalog-digest/1", "tables": [
        {"table": "demo_dwd.task_det", "measure_columns": [column], "technical_columns": ["dt"], "rules": []},
        {"table": "demo_dwd.record_det", "rules": []},
    ]}


def _check_units(tmp_path: Path, ontology: dict, digest: dict | None = None) -> subprocess.CompletedProcess:
    extra = ["--digest", str(_save_digest(tmp_path, digest))] if digest is not None else []
    return _check_with(_save(tmp_path, ontology), *extra)


def _section(result: subprocess.CompletedProcess, opening: str) -> list[str]:
    """The indented items under the for-the-reader line that starts with ``opening``."""
    lines = result.stdout.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(opening)), None)
    if start is None:
        return []
    items = []
    for line in lines[start + 1:]:
        if not line.startswith("  "):
            break
        items.append(line.strip())
    return items


NO_UNIT = "供人看（不计入）：1 个度量属性没有单位"
UNSUPPORTED = "供人看（不计入）：1 个度量属性有 unit"


def test_a_measure_whose_unit_is_left_to_the_owner_is_listed_for_the_reader_not_reported(tmp_path):
    ontology = _complete()
    _measure(ontology, notes=f"列注释没写单位；{LEFT_TO_OWNER}")
    result = _check_units(tmp_path, ontology)
    assert result.returncode == 0, result.stdout
    assert _lines(result, "measure_without_unit") == []
    assert result.stdout.splitlines()[-1] == "0 finding(s)"
    assert any("attr:task.amount" in item for item in _section(result, NO_UNIT))
    assert "RESULT.md" in next(line for line in result.stdout.splitlines() if line.startswith(NO_UNIT))


def test_a_measure_with_no_unit_and_no_sentence_is_still_reported(tmp_path):
    ontology = _complete()
    _measure(ontology, notes="待 owner 确认：是否含税")
    for digest in (None, _unit_digest(), _unit_digest("元")):
        result = _check_units(tmp_path, ontology, digest)
        assert result.returncode == 1
        assert _lines(result, "measure_without_unit") == ["measure_without_unit  attr:task.amount：度量属性没有 unit"]
        assert result.stdout.splitlines()[-1] == "1 finding(s)", result.stdout
        assert _section(result, NO_UNIT) == []


def test_a_metric_over_a_measure_left_to_the_owner_is_not_reported_for_its_unit(tmp_path):
    ontology = _complete()
    _measure(ontology, notes=LEFT_TO_OWNER, additivity="additive")
    ontology["metrics"] = [{"id": "metric:task_amount", "on": "concept:task", "aggregation": "sum",
                            "measure": "attr:task.amount", "additivity": "additive"}]
    result = _check_units(tmp_path, ontology)
    assert result.returncode == 0, result.stdout
    # still reported for what it lacks besides the unit
    del ontology["metrics"][0]["additivity"]
    line = _lines(_check_units(tmp_path, ontology), "metric_incomplete")[0]
    assert "additivity" in line and "unit" not in line


def test_a_metric_with_no_unit_over_a_measure_that_has_one_is_still_reported(tmp_path):
    ontology = _complete()
    _measure(ontology, unit="元", notes=LEFT_TO_OWNER)
    ontology["metrics"] = [{"id": "metric:task_amount", "on": "concept:task", "aggregation": "sum",
                            "measure": "attr:task.amount", "additivity": "additive"}]
    line = _lines(_check_units(tmp_path, ontology), "metric_incomplete")[0]
    assert "unit" in line


def test_the_sentence_where_the_digest_gives_a_unit_is_reported(tmp_path):
    """Writing only the sentence must not clear a unit the material does give."""
    ontology = _complete()
    _measure(ontology, notes=LEFT_TO_OWNER)
    result = _check_units(tmp_path, ontology, _unit_digest("元"))
    assert result.returncode == 1
    (line,) = _lines(result, "unit_in_digest")
    assert "attr:task.amount" in line and "demo_dwd.task_det.amount" in line and "元" in line
    assert _section(result, NO_UNIT) == []
    # a unit written beside the sentence does not clear it either
    _measure(ontology, unit="元")
    assert len(_lines(_check_units(tmp_path, ontology, _unit_digest("元")), "unit_in_digest")) == 1


def test_a_supported_unit_replaced_by_the_sentence_is_told_apart_from_one_the_material_lacks(tmp_path):
    """Before, both read only as a missing unit; now the first is a finding, the second is
    listed for the reader."""
    ontology = _complete()
    _measure(ontology, notes=LEFT_TO_OWNER)
    supported = _check_units(tmp_path, ontology, _unit_digest("元"))
    lacking = _check_units(tmp_path, ontology, _unit_digest())
    assert len(_lines(supported, "unit_in_digest")) == 1 and supported.returncode == 1
    assert _lines(lacking, "unit_in_digest") == [] and lacking.returncode == 0, lacking.stdout
    assert any("attr:task.amount" in item for item in _section(lacking, NO_UNIT))


def test_a_unit_no_bound_column_has_in_the_digest_is_listed_for_the_reader(tmp_path):
    ontology = _complete()
    _measure(ontology, unit="元")
    result = _check_units(tmp_path, ontology, _unit_digest())
    assert result.returncode == 0, result.stdout
    (item,) = _section(result, UNSUPPORTED)
    assert "attr:task.amount" in item and "元" in item
    assert "RESULT.md" in next(line for line in result.stdout.splitlines() if line.startswith(UNSUPPORTED))


def test_a_unit_the_digest_supports_is_not_listed(tmp_path):
    ontology = _complete()
    _measure(ontology, unit="元")
    result = _check_units(tmp_path, ontology, _unit_digest("元"))
    assert result.returncode == 0 and _section(result, UNSUPPORTED) == [], result.stdout
    # one bound column with a unit in the digest is enough for the attribute
    _bindings(ontology, "demo_dwd.record_det").append({"column": "amt", "to": "attribute", "ref": "attr:task.amount"})
    digest = _unit_digest("元")
    digest["tables"][1]["measure_columns"] = [{"column": "amt", "meaning": "金额"}]
    result = _check_units(tmp_path, ontology, digest)
    assert result.returncode == 0 and _section(result, UNSUPPORTED) == [], result.stdout


def test_the_sentence_is_the_one_the_templates_prescribe_and_validate_reads():
    """The script, ``catalog validate`` and the two drafting templates must agree on the
    sentence, or a measure drafted by the rule is reported anyway."""
    from scope_lineage.catalog.soft_checks import UNIT_LEFT_TO_OWNER

    script = SCRIPT.read_text(encoding="utf-8")
    assert f'UNIT_LEFT_TO_OWNER = "{LEFT_TO_OWNER}"' in script
    assert UNIT_LEFT_TO_OWNER == LEFT_TO_OWNER
    templates = REPO / "skills" / "scope-lineage-ontology" / "references" / "templates"
    for name in ("T5.md", "T6.md"):
        text = templates.joinpath(name).read_text(encoding="utf-8")
        assert f"「{LEFT_TO_OWNER}」" in text, name
        assert "暂填" not in text.replace("不要按列注释、列名或常识暂填", ""), name


def test_the_answering_workflow_asks_for_a_metric_with_the_semantics():
    """Without ``--semantics`` a metric's unit is never compared with the material."""
    workflow = (REPO / "skills" / "scope-lineage-ask" / "references" / "catalog-answers.md").read_text(encoding="utf-8")
    commands = [line for line in workflow.splitlines() if "catalog context <O>" in line and "--concept" in line]
    assert commands and all("--semantics <S>" in line for line in commands)
    assert "材料未给" in workflow


def test_without_a_digest_no_unit_is_compared_with_the_material(tmp_path):
    ontology = _complete()
    _measure(ontology, unit="元", notes=LEFT_TO_OWNER)
    result = _check_units(tmp_path, ontology)
    assert result.returncode == 0, result.stdout
    assert "供人看" not in result.stdout


def test_a_code_column_naming_another_concept_bound_as_a_plain_attribute_is_reported(tmp_path):
    ontology = _complete()
    bindings = _bindings(ontology, "demo_dwd.task_det")
    bindings.append({"column": "cust_no", "to": "attribute", "ref": "attr:task.cust"})      # stem of id:cust_id's column
    bindings.append({"column": "queue_code", "to": "attribute", "ref": "attr:task.queue"})  # concept:queue's name
    bindings.append({"column": "batch_no", "to": "attribute", "ref": "attr:task.batch"})    # names no concept
    bindings.append({"column": "remark", "to": "attribute", "ref": "attr:task.remark"})
    # a coded value with its code set is not a pointer
    _concept(ontology, "concept:task")["attributes"].append({"id": "attr:task.kind", "name": "类型", "code_set": "code:kind"})
    bindings.append({"column": "kind_cd", "to": "attribute", "ref": "attr:task.kind"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    lines = _lines(result, "code_attribute_without_relation")
    assert len(lines) == 2
    assert "demo_dwd.task_det.cust_no" in lines[0] and "concept:customer" in lines[0]
    assert "demo_dwd.task_det.queue_code" in lines[1] and "concept:queue" in lines[1]
    assert result.stdout.splitlines()[-1] == "2 finding(s)"
    # a code column that names no concept is listed for a look, and does not count
    assert "demo_dwd.task_det.batch_no" in result.stdout
    assert "demo_dwd.task_det.kind_cd" not in result.stdout


def test_without_a_digest_no_rule_is_checked(tmp_path):
    assert _check(_save(tmp_path, _complete())).returncode == 0


def test_a_filter_dedup_or_derive_rule_no_constraint_carries_is_reported(tmp_path):
    result = _check_with(_save(tmp_path, _complete()), "--digest", str(_save_digest(tmp_path)))
    assert result.returncode == 1
    found = sorted(line.split()[1] for line in _lines(result, "unabsorbed_rule"))
    assert found == ["demo_dwd.task_det#r1", "demo_dwd.task_det#r12", "demo_dwd.task_det#r2"]   # join: not asked
    assert result.stdout.splitlines()[-1] == "3 finding(s)"


def test_a_rule_is_absorbed_by_a_constraint_or_a_skip_line(tmp_path):
    ontology = _complete()
    ontology["constraints"] = [{"id": "con:task_latest", "kind": "unique", "on": "concept:task",
                                "rules": ["demo_dwd.task_det#r2"]}]
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("# changes\n\n- demo_dwd.task_det#r1 skip: 只是分区读取，不是业务约束\n", encoding="utf-8")
    result = _check_with(_save(tmp_path, ontology), "--digest", str(_save_digest(tmp_path)), "--changes", str(changes))
    found = [line.split()[1] for line in _lines(result, "unabsorbed_rule")]
    assert found == ["demo_dwd.task_det#r12"]                  # r1 in changes does not cover r12
    changes.write_text("- demo_dwd.task_det#r12 skip: 回填值已写在属性定义里\n" + changes.read_text(encoding="utf-8"),
                       encoding="utf-8")
    result = _check_with(_save(tmp_path, ontology), "--digest", str(_save_digest(tmp_path)), "--changes", str(changes))
    assert result.returncode == 0, result.stdout


def test_a_missing_or_wrong_digest_or_changes_file_exits_2(tmp_path):
    ontology = _save(tmp_path, _complete())
    assert _check_with(ontology, "--digest", str(tmp_path / "none.json")).returncode == 2
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"doc_format": "ontology-json/3"}), encoding="utf-8")
    result = _check_with(ontology, "--digest", str(wrong))
    assert result.returncode == 2 and "catalog-digest" in result.stderr
    assert _check_with(ontology, "--digest", str(_save_digest(tmp_path)), "--changes", str(tmp_path / "none.md")).returncode == 2


def test_a_state_attribute_coded_through_its_binding_counts_and_a_skip_line_clears_it(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:task")["attributes"].append({"id": "attr:task.result", "name": "结果", "category": "state"})
    _bindings(ontology, "demo_dwd.task_det").append(
        {"column": "result_cd", "to": "attribute", "ref": "attr:task.result", "code_sets": ["code:result"]}
    )
    path = _save(tmp_path, ontology)
    result = _check(path)
    assert any("concept:task" in line for line in _lines(result, "state_without_states")), result.stdout
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- concept:task states skip: 结果列不是生命周期状态\n", encoding="utf-8")
    assert _check_with(path, "--changes", str(changes)).returncode == 0


def test_only_a_skip_line_clears_a_rule_and_a_quoted_concept_id_still_skips_states(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:task")["attributes"].append(
        {"id": "attr:task.status", "name": "状态", "category": "state", "code_set": "code:task_status"}
    )
    path = _save(tmp_path, ontology)
    changes = tmp_path / "catalog_changes.md"
    changes.write_text(
        "- 讨论过 demo_dwd.task_det#r1，还没定\n"
        "- `demo_dwd.task_det#r2` skip: 去重是表的写法\n"
        "- `demo_dwd.task_det#r12` skip: 回填已写进属性定义\n"
        "- `concept:task` states skip: 状态列只是标志\n",
        encoding="utf-8",
    )
    result = _check_with(path, "--digest", str(_save_digest(tmp_path)), "--changes", str(changes))
    assert [line.split()[1] for line in _lines(result, "unabsorbed_rule")] == ["demo_dwd.task_det#r1"]
    assert _lines(result, "state_without_states") == []


def test_an_empty_concept_with_no_table_of_its_own_is_cleared_by_an_empty_skip_line(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:queue")["attributes"] = []   # only ever a foreign identifier's target
    _bindings(ontology, "demo_dwd.task_det").remove(
        {"column": "queue_desc", "to": "foreign_attribute", "ref": "attr:queue.desc"}
    )
    path = _save(tmp_path, ontology)
    result = _check(path)
    line = _lines(result, "empty_concept")[0]
    assert "concept:queue empty skip:" in line                  # the hint names the skip line
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- `concept:queue` empty skip: 本批没有它的表，属性在别的表里\n", encoding="utf-8")
    assert _check_with(path, "--changes", str(changes)).returncode == 0


def test_an_empty_skip_line_does_not_clear_a_concept_that_has_its_own_table(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:task")["attributes"] = []
    path = _save(tmp_path, ontology)
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- concept:task empty skip: 不想建\n", encoding="utf-8")
    result = _check_with(path, "--changes", str(changes))
    line = _lines(result, "empty_concept")[0]
    assert "concept:task" in line and "demo_dwd.task_det" in line   # its table's columns are where attributes come from
    assert "empty skip" not in line


@pytest.mark.parametrize(
    ("metric", "missing"),
    [
        ({"aggregation": "sum", "unit": "元", "additivity": "additive"}, "measure"),
        ({"aggregation": "sum", "measure": "attr:task.amount", "additivity": "additive"}, "unit"),
        ({"aggregation": "avg", "measure": "attr:task.amount", "unit": "元"}, "additivity"),
    ],
)
def test_a_metric_missing_its_measure_unit_or_additivity_is_reported(tmp_path, metric, missing):
    ontology = _complete()
    ontology["metrics"] = [{"id": "metric:task_amount", "on": "concept:task", **metric}]
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    line = _lines(result, "metric_incomplete")[0]
    assert "metric:task_amount" in line and missing in line


def test_a_count_metric_needs_no_measure(tmp_path):
    ontology = _complete()
    ontology["metrics"] = [
        {"id": "metric:task_count", "on": "concept:task", "aggregation": "count", "unit": "个", "additivity": "additive"},
        {"id": "metric:task_amount", "on": "concept:task", "aggregation": "sum", "measure": "attr:task.amount",
         "unit": "元", "additivity": "additive"},
    ]
    assert _check(_save(tmp_path, ontology)).returncode == 0


# ---- code_attribute_without_relation: a reason the script can read, and who does what ----

def _two_code_columns() -> dict:
    """The same column name bound as a plain attribute on an entity's table and on an event's."""
    ontology = _complete()
    _bindings(ontology, "demo_dwd.task_det").append({"column": "queue_code", "to": "attribute", "ref": "attr:task.queue"})
    _bindings(ontology, "demo_dwd.record_det").append({"column": "queue_code", "to": "attribute", "ref": "attr:record.queue"})
    return ontology


def test_a_code_skip_line_clears_that_column_and_not_its_namesake_on_another_table(tmp_path):
    ontology = _two_code_columns()
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- demo_dwd.task_det.queue_code 不补：只是本任务自己的队列编码\n", encoding="utf-8")   # a reason, not a skip line
    result = _check_with(_save(tmp_path, ontology), "--changes", str(changes))
    assert len(_lines(result, "code_attribute_without_relation")) == 2
    changes.write_text("- `demo_dwd.task_det.queue_code` code skip: 只是本任务自己的队列编码\n", encoding="utf-8")
    result = _check_with(_save(tmp_path, ontology), "--changes", str(changes))
    lines = _lines(result, "code_attribute_without_relation")
    assert len(lines) == 1 and "demo_dwd.record_det.queue_code" in lines[0]
    assert result.stdout.splitlines()[-1] == "1 finding(s)"


def test_the_other_skip_lines_do_not_clear_a_code_column(tmp_path):
    ontology = _two_code_columns()
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- concept:task empty skip: x\n- concept:task states skip: x\n- demo_dwd.task_det#r1 skip: x\n"
                       "- demo_dwd.task_det.queue_code skip: 没写 code\n", encoding="utf-8")
    result = _check_with(_save(tmp_path, ontology), "--changes", str(changes))
    assert len(_lines(result, "code_attribute_without_relation")) == 2


def test_the_finding_says_what_to_build_for_an_event_table_and_for_an_entity_table(tmp_path):
    result = _check(_save(tmp_path, _two_code_columns()))
    on_entity, on_event = _lines(result, "code_attribute_without_relation")
    assert "demo_dwd.task_det.queue_code" in on_entity and "demo_dwd.record_det.queue_code" in on_event
    # an entity's table: a relation in the catalog, then the column rebound
    assert "relations" in on_entity and "foreign_identifier" in on_entity and "participants" not in on_entity
    # an event's table: the concept becomes a participant -- participation relations are derived, never handwritten
    assert "participants" in on_event and "foreign_identifier" in on_event and "relations" not in on_event
    for line in (on_entity, on_event):
        assert "code skip:" in line


# ---- measure_repeats_within_grain: a measure joined in by keys that do not cover the grain ----
#
# The digest says, per measure column, which JOIN its value is brought in through and the
# left keys as this table's columns (``joined_in``). Keys that leave a grain column out mean
# the rows sharing a key carry the same value, so an ``additive`` measure adds it again.
# One finding per measure attribute, listing each such table; cleared when the attribute is
# no longer ``additive``, when its ``notes`` name every listed table, or by a skip line.

REPEATS = "measure_repeats_within_grain"
JOIN = "logic:ROOT:join:001"


def _repeat_catalog(**fields) -> dict:
    ontology = _complete()
    _measure(ontology, unit="元", additivity="additive", **fields)
    return ontology


def _repeat_digest(keys=("task_id",), grain=("task_id", "line_no"), fan_out="safe",
                   source="inferred", joined=True) -> dict:
    column = {"column": "amount", "meaning": "金额", "unit": "元"}
    if joined:
        column["joined_in"] = [{"rule": JOIN, "keys": list(keys), "fan_out": fan_out}]
    return {"doc_format": "catalog-digest/1", "tables": [
        {"table": "demo_dwd.task_det", "grain": {"columns": list(grain), "source": source, "unique": "unknown"},
         "measure_columns": [column], "technical_columns": ["dt"], "rules": []},
        {"table": "demo_dwd.record_det", "rules": []},
    ]}


def _repeats(tmp_path, ontology, digest, changes: str | None = None) -> list[str]:
    extra = ["--digest", str(_save_digest(tmp_path, digest))]
    if changes is not None:
        path = tmp_path / "catalog_changes.md"
        path.write_text(changes, encoding="utf-8")
        extra += ["--changes", str(path)]
    return _lines(_check_with(_save(tmp_path, ontology), *extra), REPEATS)


def _second_table(ontology: dict, digest: dict, grain: list, fan_out: str) -> None:
    """The attribute also bound on the record table, joined in there by task_id."""
    _bindings(ontology, "demo_dwd.record_det").append(
        {"column": "amount", "to": "attribute", "ref": "attr:task.amount"})
    digest["tables"][1] = {
        "table": "demo_dwd.record_det", "rules": [],
        "grain": {"columns": grain, "source": "proven", "unique": "yes"},
        "measure_columns": [{"column": "amount", "meaning": "金额", "unit": "元",
                             "joined_in": [{"rule": JOIN, "keys": ["task_id"], "fan_out": fan_out}]}],
    }


def test_keys_leaving_a_grain_column_out_are_reported(tmp_path):
    (line,) = _repeats(tmp_path, _repeat_catalog(), _repeat_digest())
    assert "attr:task.amount" in line
    assert "demo_dwd.task_det.amount" in line and JOIN in line
    assert "task_id" in line and "task_id、line_no" in line
    assert "推断" in line and "safe" in line


def test_the_remedy_is_a_note_naming_each_table_or_a_skip_line(tmp_path):
    (line,) = _repeats(tmp_path, _repeat_catalog(), _repeat_digest())
    assert "notes" in line and "按 <键> 每组取一行后再加" in line
    assert "attr:task.amount repeats skip: <理由>" in line
    assert "不再写 additive" not in line and "additivity 不为此改" in line


def test_keys_covering_the_grain_are_not_reported(tmp_path):
    assert _repeats(tmp_path, _repeat_catalog(), _repeat_digest(keys=("line_no", "task_id"))) == []


def test_an_empty_grain_is_not_compared(tmp_path):
    assert _repeats(tmp_path, _repeat_catalog(), _repeat_digest(grain=())) == []


def test_a_key_outside_a_surrogate_grain_is_reported(tmp_path):
    (line,) = _repeats(tmp_path, _repeat_catalog(), _repeat_digest(keys=("queue_cd",), grain=("row_id",)))
    assert "queue_cd" in line and "row_id" in line


def test_a_value_from_the_driving_side_is_not_reported(tmp_path):
    """The mirror case: grain columns brought by a joined detail, the measure from the driving
    side -- the digest has no ``joined_in`` for it."""
    assert _repeats(tmp_path, _repeat_catalog(), _repeat_digest(joined=False)) == []


@pytest.mark.parametrize("additivity", ["semi_additive", "non_additive", None])
def test_an_attribute_that_is_not_additive_is_not_reported(tmp_path, additivity):
    ontology = _repeat_catalog()
    attribute = _measure(ontology)
    attribute.pop("additivity")
    if additivity:
        attribute["additivity"] = additivity
    assert _repeats(tmp_path, ontology, _repeat_digest()) == []


def test_notes_naming_every_listed_table_clear_it_and_one_of_two_does_not(tmp_path):
    ontology, digest = _repeat_catalog(), _repeat_digest()
    _second_table(ontology, digest, ["rec_id"], "risk")
    _measure(ontology, notes="在 demo_dwd.task_det 按 task_id 取一行后再加")
    (line,) = _repeats(tmp_path, ontology, digest)
    assert "demo_dwd.task_det.amount" in line and "demo_dwd.record_det.amount" in line
    _measure(ontology, notes="在 task_det 按 task_id 取一行后再加；在 demo_dwd.record_det 按 task_id 取一行后再加")
    assert _repeats(tmp_path, ontology, digest) == []


@pytest.mark.parametrize("over", [["line_no"], []])
def test_a_binding_that_says_over_which_columns_it_repeats_clears_it(tmp_path, over):
    """An empty list clears it too: somebody looked. Only that table's column is settled."""
    ontology, digest = _repeat_catalog(), _repeat_digest()
    _second_table(ontology, digest, ["rec_id"], "risk")
    column = next(b for b in _bindings(ontology, "demo_dwd.task_det") if b.get("ref") == "attr:task.amount")
    column["repeats_over"] = over
    (line,) = _repeats(tmp_path, ontology, digest)
    assert "demo_dwd.record_det.amount" in line and "demo_dwd.task_det" not in line
    assert "repeats_over" in line


def test_a_skip_line_clears_it(tmp_path):
    changes = "- `attr:task.amount` repeats skip: 上游每个 task_id 只有一行明细\n"
    assert _repeats(tmp_path, _repeat_catalog(), _repeat_digest(), changes) == []
    other = "- attr:task.amount states skip: x\n- demo_dwd.task_det#r1 skip: x\n"
    assert len(_repeats(tmp_path, _repeat_catalog(), _repeat_digest(), other)) == 1


def test_a_join_that_may_multiply_rows_is_still_reported_with_its_status(tmp_path):
    (line,) = _repeats(tmp_path, _repeat_catalog(), _repeat_digest(fan_out="risk", source="proven"))
    assert "risk" in line and "证实" in line


def test_the_sum_additive_metrics_on_the_attribute_are_named(tmp_path):
    ontology = _repeat_catalog()
    ontology["metrics"] = [
        {"id": "metric:task_amount", "on": "concept:task", "aggregation": "sum",
         "measure": "attr:task.amount", "unit": "元", "additivity": "additive"},
        {"id": "metric:task_amount_avg", "on": "concept:task", "aggregation": "avg",
         "measure": "attr:task.amount", "unit": "元", "additivity": "non_additive"},
    ]
    (line,) = _repeats(tmp_path, ontology, _repeat_digest())
    assert "metric:task_amount（" in line and "metric:task_amount_avg" not in line


def test_only_the_tables_where_it_repeats_are_listed(tmp_path):
    ontology, digest = _repeat_catalog(), _repeat_digest()
    _second_table(ontology, digest, ["task_id"], "safe")
    (line,) = _repeats(tmp_path, ontology, digest)
    assert "demo_dwd.task_det.amount" in line and "demo_dwd.record_det" not in line


def test_without_a_digest_nothing_is_compared(tmp_path):
    result = _check_with(_save(tmp_path, _repeat_catalog()))
    assert _lines(result, REPEATS) == []


# ---- suggest lines: T5 records a wanted change to an existing entry without making it ----

def test_a_suggest_line_clears_no_finding(tmp_path):
    """In new mode T5 leaves an existing entry's values alone and writes ``<file> <id> suggest: …``
    into ``catalog_changes.md`` instead. Only ``… skip`` lines clear a finding; a suggest line
    naming the very same ids must leave every finding standing."""
    ontology = _repeat_catalog()
    task = _concept(ontology, "concept:task")
    task["attributes"].append({"id": "attr:task.status", "name": "状态", "category": "state", "code_set": "code:task_status"})
    _concept(ontology, "concept:queue")["attributes"] = []
    _bindings(ontology, "demo_dwd.task_det").remove(
        {"column": "queue_desc", "to": "foreign_attribute", "ref": "attr:queue.desc"}
    )
    _bindings(ontology, "demo_dwd.task_det").append({"column": "queue_code", "to": "attribute", "ref": "attr:task.queue"})
    digest = _repeat_digest()
    digest["tables"][0]["rules"] = DIGEST["tables"][0]["rules"]
    path, digest_path = _save(tmp_path, ontology), _save_digest(tmp_path, digest)
    bare = _check_with(path, "--digest", str(digest_path))
    kinds = {line.split()[0] for line in bare.stdout.splitlines() if line and not line[0].isdigit()}
    assert {"empty_concept", "state_without_states", "code_attribute_without_relation",
            "unabsorbed_rule", REPEATS} <= kinds, bare.stdout
    changes = tmp_path / "catalog_changes.md"
    changes.write_text(
        "- concepts/demo.json concept:queue suggest: 补一句定义；依据：digest demo_dwd.task_det 的 What\n"
        "- concepts/demo.json concept:task suggest: notes 改成按状态列区分；依据：digest demo_dwd.task_det 的 Watch\n"
        "- `concepts/demo.json` `attr:task.amount` suggest: additivity 改 semi_additive；依据：digest demo_dwd.task_det 的 Grain\n"
        "- constraints.json demo_dwd.task_det#r1 suggest: 并进已有约束的 rules；依据：digest demo_dwd.task_det#r1\n"
        "- concepts/demo.json demo_dwd.task_det.queue_code suggest: 改绑到队列；依据：digest demo_dwd.task_det 的 Keys\n",
        encoding="utf-8",
    )
    with_suggest = _check_with(path, "--digest", str(digest_path), "--changes", str(changes))
    assert with_suggest.returncode == bare.returncode == 1
    assert with_suggest.stdout == bare.stdout


# ---- binding_kind_mismatch: a code column bound to a name attribute, and the reverse ----
#
# A column's kind comes from its name (``*_code``, ``*_no``, ``*_id``, ``*_cd``: a code;
# ``*_name``, ``*_nm``, ``*_desc``: a name; ontology.json carries no column comment); an
# attribute's from the last part of its id (the same suffixes, or the bare word) and from
# how its name ends (编码 / 编号 / 代码 / 工号 / ID; 名称 / 姓名 / 描述). Either side of
# unknown kind, or an attribute whose two clues disagree, is not reported.

KIND = "binding_kind_mismatch"


def _kind_catalog() -> dict:
    ontology = _complete()
    _concept(ontology, "concept:customer")["attributes"] += [
        {"id": "attr:customer.cust_level_cd", "name": "客户等级编码", "code_set": "code:level"},
        {"id": "attr:customer.region", "name": "所在区域名称"},
        {"id": "attr:customer.manager", "name": "客户经理工号"},
    ]
    return ontology


def test_a_code_column_bound_to_a_name_attribute_and_the_reverse_are_reported(tmp_path):
    ontology = _kind_catalog()
    bindings = _bindings(ontology, "demo_dwd.record_det")
    bindings += [
        {"column": "cust_name", "to": "foreign_attribute", "ref": "attr:customer.cust_level_cd", "via": "cust_id"},
        {"column": "region_code", "to": "foreign_attribute", "ref": "attr:customer.region", "via": "cust_id"},
        {"column": "manager_nm", "to": "foreign_attribute", "ref": "attr:customer.manager", "via": "cust_id"},
    ]
    result = _check(_save(tmp_path, ontology))
    lines = _lines(result, KIND)
    assert len(lines) == 3, result.stdout
    assert "demo_dwd.record_det.cust_name" in lines[0] and "attr:customer.cust_level_cd" in lines[0]
    assert "demo_dwd.record_det.region_code" in lines[1] and "attr:customer.region" in lines[1]
    assert "demo_dwd.record_det.manager_nm" in lines[2]
    for line in lines:
        assert "kind skip: <理由>" in line
    assert result.stdout.splitlines()[-1] == "3 finding(s)"


def test_a_name_column_bound_as_an_identifier_is_reported(tmp_path):
    ontology = _complete()
    _bindings(ontology, "demo_dwd.record_det").append({"column": "cust_name", "to": "foreign_identifier", "ref": "id:cust_id"})
    (line,) = _lines(_check(_save(tmp_path, ontology)), KIND)
    assert "demo_dwd.record_det.cust_name" in line and "id:cust_id" in line


def test_a_side_of_unknown_or_conflicting_kind_is_not_reported(tmp_path):
    ontology = _kind_catalog()
    _concept(ontology, "concept:customer")["attributes"] += [
        {"id": "attr:customer.grade", "name": "等级"},                  # unknown
        {"id": "attr:customer.org_name", "name": "机构编码"},           # id says name, name says code
    ]
    _bindings(ontology, "demo_dwd.record_det").extend([
        {"column": "grade_cd", "to": "foreign_attribute", "ref": "attr:customer.grade", "via": "cust_id"},
        {"column": "org_cd", "to": "foreign_attribute", "ref": "attr:customer.org_name", "via": "cust_id"},
        {"column": "region_text", "to": "foreign_attribute", "ref": "attr:customer.manager", "via": "cust_id"},
        {"column": "cust_level_cd", "to": "foreign_attribute", "ref": "attr:customer.cust_level_cd", "via": "cust_id"},
        {"column": "region_name", "to": "foreign_attribute", "ref": "attr:customer.region", "via": "cust_id"},
    ])
    result = _check(_save(tmp_path, ontology))
    assert _lines(result, KIND) == [] and result.returncode == 0, result.stdout


def test_a_kind_skip_line_clears_that_column_only(tmp_path):
    ontology = _kind_catalog()
    _bindings(ontology, "demo_dwd.record_det").extend([
        {"column": "region_code", "to": "foreign_attribute", "ref": "attr:customer.region", "via": "cust_id"},
        {"column": "cust_name", "to": "foreign_identifier", "ref": "id:cust_id"},
    ])
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- `demo_dwd.record_det.region_code` kind skip: 列里存的就是区域名称\n"
                       "- demo_dwd.record_det.cust_name code skip: 写错关键词\n", encoding="utf-8")
    lines = _lines(_check_with(_save(tmp_path, ontology), "--changes", str(changes)), KIND)
    assert len(lines) == 1 and "demo_dwd.record_det.cust_name" in lines[0]


def test_a_column_already_reported_by_another_check_is_not_reported_again(tmp_path):
    ontology = _complete()
    _concept(ontology, "concept:task")["attributes"] += [
        {"id": "attr:task.cust_name", "name": "客户名称"},
        {"id": "attr:task.queue_cd", "name": "队列编码"},
        {"id": "attr:task.batch_name", "name": "批次名称"},
    ]
    bindings = _bindings(ontology, "demo_dwd.task_det")
    bindings.append({"column": "cust_no", "to": "attribute", "ref": "attr:task.cust_name"})     # wants a relation
    bindings.append({"column": "queue_name", "to": "attribute", "ref": "attr:task.queue_cd"})   # beside queue_cd
    bindings.append({"column": "batch_no", "to": "attribute", "ref": "attr:task.batch_name"})   # names no concept
    result = _check(_save(tmp_path, ontology))
    assert len(_lines(result, "code_attribute_without_relation")) == 1
    assert len(_lines(result, "attribute_beside_foreign_identifier")) == 1
    (line,) = _lines(result, KIND)
    assert "demo_dwd.task_det.batch_no" in line
    # counted here, it leaves the uncounted list of code columns bound as attributes
    assert all("batch_no" not in item for item in _section(result, "供人看（不计入）"))


# ---- columns_share_attribute: two columns of one table bound to one attribute the same way ----

SHARE = "columns_share_attribute"


def test_two_columns_of_one_table_bound_to_one_attribute_are_reported_once(tmp_path):
    ontology = _complete()
    bindings = _bindings(ontology, "demo_dwd.task_det")
    bindings.append({"column": "amount_bak", "to": "attribute", "ref": "attr:task.amount"})
    bindings.append({"column": "amount_old", "to": "attribute", "ref": "attr:task.amount"})
    bindings.append({"column": "queue_desc2", "to": "foreign_attribute", "ref": "attr:queue.desc", "via": "queue_cd"})
    _bindings(ontology, "demo_dwd.task_det")[2]["via"] = "queue_cd"
    result = _check(_save(tmp_path, ontology))
    lines = _lines(result, SHARE)
    assert len(lines) == 2, result.stdout
    amount = next(line for line in lines if "attr:task.amount" in line)
    assert "demo_dwd.task_det" in amount and all(c in amount for c in ("amount、", "amount_bak", "amount_old"))
    assert "shared skip: <理由>" in amount
    assert any("attr:queue.desc" in line and "queue_desc2" in line for line in lines)


def test_columns_bound_through_different_paths_are_not_reported(tmp_path):
    ontology = _complete()
    _bindings(ontology, "demo_dwd.record_det").extend([
        {"column": "agent_cust_id", "to": "foreign_identifier", "ref": "id:cust_id"},
        {"column": "cust_name", "to": "foreign_attribute", "ref": "attr:customer.name", "via": "cust_id"},
        {"column": "agent_cust_name", "to": "foreign_attribute", "ref": "attr:customer.name", "via": "agent_cust_id"},
    ])
    _bindings(ontology, "demo_dwd.task_det").append({"column": "amount", "to": "attribute", "ref": "attr:task.amount"})
    _bindings(ontology, "demo_dwd.record_det").append({"column": "amount", "to": "attribute", "ref": "attr:task.amount"})
    result = _check(_save(tmp_path, ontology))
    # by role, one per via; and one column per table (the same column twice is not two columns)
    assert _lines(result, SHARE) == [], result.stdout


def test_a_code_column_and_the_column_holding_its_meaning_are_not_reported(tmp_path):
    """``holds: [meaning]`` is how a label column is bound to the coded attribute it spells out."""
    ontology = _complete()
    _concept(ontology, "concept:task")["attributes"].append(
        {"id": "attr:task.status", "name": "状态", "category": "state", "code_set": "code:task_status"})
    _concept(ontology, "concept:task")["states"] = {"attribute": "attr:task.status", "values": [], "transitions": []}
    bindings = _bindings(ontology, "demo_dwd.task_det")
    bindings.append({"column": "status", "to": "attribute", "ref": "attr:task.status"})
    bindings.append({"column": "status_label", "to": "attribute", "ref": "attr:task.status", "holds": ["meaning"]})
    result = _check(_save(tmp_path, ontology))
    assert _lines(result, SHARE) == [] and result.returncode == 0, result.stdout
    # two label columns of one code still are
    bindings.append({"column": "status_text", "to": "attribute", "ref": "attr:task.status", "holds": ["meaning"]})
    (line,) = _lines(_check(_save(tmp_path, ontology)), SHARE)
    assert "status_label、status_text" in line


def test_a_column_reported_for_its_kind_does_not_also_make_a_group(tmp_path):
    ontology = _kind_catalog()
    _bindings(ontology, "demo_dwd.record_det").extend([
        {"column": "region_code", "to": "foreign_attribute", "ref": "attr:customer.region", "via": "cust_id"},
        {"column": "region_name", "to": "foreign_attribute", "ref": "attr:customer.region", "via": "cust_id"},
    ])
    result = _check(_save(tmp_path, ontology))
    assert len(_lines(result, KIND)) == 1 and _lines(result, SHARE) == [], result.stdout


def test_a_shared_skip_line_on_any_column_of_the_group_clears_it(tmp_path):
    ontology = _complete()
    _bindings(ontology, "demo_dwd.task_det").append({"column": "amount_bak", "to": "attribute", "ref": "attr:task.amount"})
    path = _save(tmp_path, ontology)
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- demo_dwd.task_det.amount_bak kind skip: 关键词不对\n", encoding="utf-8")
    assert len(_lines(_check_with(path, "--changes", str(changes)), SHARE)) == 1
    changes.write_text("- `demo_dwd.task_det.amount_bak` shared skip: 两列同值，备份列\n", encoding="utf-8")
    assert _check_with(path, "--changes", str(changes)).returncode == 0


# ---- column_spells_other_identifier: a column named as one identifier's spelling, bound to another ----

SPELL = "column_spells_other_identifier"


def _spelling_catalog() -> dict:
    ontology = _complete()
    ids = {i["id"]: i for i in ontology["identifiers"]}
    ids["id:cust_id"]["spellings"] = [{"column": "cust_id"}, {"column": "buyer_id", "table": "demo_dwd.record_det"}]
    ids["id:task_id"]["spellings"] = [{"column": "task_id"}]
    return ontology


def test_a_column_spelling_one_identifier_bound_to_another_is_reported(tmp_path):
    ontology = _spelling_catalog()
    _bindings(ontology, "demo_dwd.record_det").append({"column": "buyer_id", "to": "foreign_identifier", "ref": "id:task_id"})
    result = _check(_save(tmp_path, ontology))
    (line,) = _lines(result, SPELL)
    assert "demo_dwd.record_det.buyer_id" in line and "id:task_id" in line and "id:cust_id" in line
    assert "spelling skip: <理由>" in line


def test_a_spelling_of_another_table_or_of_both_identifiers_is_not_reported(tmp_path):
    ontology = _spelling_catalog()
    _bindings(ontology, "demo_dwd.task_det").append({"column": "buyer_id", "to": "foreign_identifier", "ref": "id:task_id"})
    assert _lines(_check(_save(tmp_path, ontology)), SPELL) == []
    ontology = _spelling_catalog()
    _bindings(ontology, "demo_dwd.record_det").append({"column": "buyer_id", "to": "foreign_identifier", "ref": "id:task_id"})
    next(i for i in ontology["identifiers"] if i["id"] == "id:task_id")["spellings"].append({"column": "buyer_id"})
    assert _lines(_check(_save(tmp_path, ontology)), SPELL) == []


def test_a_spelling_skip_line_clears_it(tmp_path):
    ontology = _spelling_catalog()
    _bindings(ontology, "demo_dwd.record_det").append({"column": "buyer_id", "to": "foreign_identifier", "ref": "id:task_id"})
    changes = tmp_path / "catalog_changes.md"
    changes.write_text("- `demo_dwd.record_det.buyer_id` spelling skip: 本表里这一列存的是任务号\n", encoding="utf-8")
    assert _check_with(_save(tmp_path, ontology), "--changes", str(changes)).returncode == 0


def test_the_new_checks_are_listed_where_the_runbook_lists_the_findings():
    script = SCRIPT.read_text(encoding="utf-8")
    s10g = (REPO / "skills" / "scope-lineage-ontology" / "references" / "steps" / "S10g.md").read_text(encoding="utf-8")
    for name, keyword in ((KIND, "kind skip"), (SHARE, "shared skip"), (SPELL, "spelling skip")):
        assert name in script.split('"""')[1], name      # the module docstring's list
        assert f"`{name}`" in s10g and keyword in s10g, name


# ---- a metric's evidence column against the columns bound to its measure ----


def _metric_over_amount(*evidence: str, **fields) -> dict:
    """``_complete()`` with ``attr:task.amount`` a measure and one sum metric over it."""
    ontology = _complete()
    _measure(ontology, unit="元", additivity="additive")
    metric = {"id": "metric:task_amount", "on": "concept:task", "aggregation": "sum",
              "measure": "attr:task.amount", "unit": "元", "additivity": "additive",
              "evidence": list(evidence)}
    metric.update(fields)
    ontology["metrics"] = [metric]
    return ontology


def test_a_metric_whose_evidence_column_carries_its_measure_passes(tmp_path):
    result = _check(_save(tmp_path, _metric_over_amount("demo_dwd.task_det.amount")))
    assert result.returncode == 0, result.stdout
    assert _lines(result, "metric_evidence_unbound") == []


def test_a_metric_whose_evidence_column_is_bound_to_another_attribute_is_reported(tmp_path):
    ontology = _metric_over_amount("demo_dwd.task_det.fee")
    _concept(ontology, "concept:task")["attributes"].append(_attr("task", "fee"))
    _bindings(ontology, "demo_dwd.task_det").append({"column": "fee", "to": "attribute", "ref": "attr:task.fee"})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 1
    assert _lines(result, "metric_evidence_unbound") == [
        "metric_evidence_unbound  metric:task_amount：evidence demo_dwd.task_det.fee 绑的是 attr:task.fee，"
        "不是度量 attr:task.amount（度量的承载列：demo_dwd.task_det.amount）"
    ]


def test_a_metric_whose_evidence_column_carries_no_attribute_is_reported(tmp_path):
    result = _check(_save(tmp_path, _metric_over_amount("demo_dwd.task_det.no_such_col")))
    assert result.returncode == 1
    assert _lines(result, "metric_evidence_unbound") == [
        "metric_evidence_unbound  metric:task_amount：evidence demo_dwd.task_det.no_such_col "
        "不是任何属性的承载列（可能不在表里），不是度量 attr:task.amount（度量的承载列：demo_dwd.task_det.amount）"
    ]


def test_a_measure_carried_by_a_foreign_attribute_binding_is_not_reported(tmp_path):
    ontology = _metric_over_amount("demo_dwd.record_det.task_amount")
    _bindings(ontology, "demo_dwd.record_det").append(
        {"column": "task_amount", "to": "foreign_attribute", "ref": "attr:task.amount", "via": "id:task_id"})
    result = _check(_save(tmp_path, ontology))
    assert _lines(result, "metric_evidence_unbound") == [], result.stdout


def test_a_count_metric_and_evidence_that_is_not_a_column_are_not_compared(tmp_path):
    ontology = _metric_over_amount("demo_dwd.task_det", "demo_dwd.task_det.amount")
    ontology["metrics"].append({"id": "metric:task_count", "on": "concept:task", "aggregation": "count",
                                "unit": "个", "additivity": "additive",
                                "evidence": ["demo_dwd.record_det.rec_id"]})
    result = _check(_save(tmp_path, ontology))
    assert result.returncode == 0, result.stdout
    assert _lines(result, "metric_evidence_unbound") == []


def test_a_column_matched_in_another_case_counts_as_the_same_column(tmp_path):
    result = _check(_save(tmp_path, _metric_over_amount("DEMO_DWD.Task_Det.AMOUNT")))
    assert _lines(result, "metric_evidence_unbound") == [], result.stdout


def test_evidence_on_a_table_the_catalog_does_not_hold_is_not_judged(tmp_path):
    # a catalog built from part of the tables keeps the metrics written for all of them
    result = _check(_save(tmp_path, _metric_over_amount("demo_dwd.other_det.amount")))
    assert _lines(result, "metric_evidence_unbound") == [], result.stdout


# --------------------------------------------------- several copies in one partition


def _copies_run(tmp_path: Path, said: dict | None, held: dict | None, changes: str = "") -> list[str]:
    ontology = _complete()
    representation = next(r for r in ontology["representations"] if r["table"] == "demo_dwd.task_det")
    if held:
        representation["inner_snapshot"] = held
    entry = {"table": "demo_dwd.task_det", **({"inner_snapshot": said} if said else {})}
    unmapped = {"table": "demo_dwd.not_in_catalog", "inner_snapshot": {"column": "wk", "copies": "many"}}
    digest = tmp_path / "digest.json"
    digest.write_text(json.dumps({"doc_format": "catalog-digest/1", "tables": [entry, unmapped]}), encoding="utf-8")
    notes = tmp_path / "catalog_changes.md"
    notes.write_text(changes, encoding="utf-8")
    result = _check_with(_save(tmp_path, ontology), "--digest", str(digest), "--changes", str(notes))
    return _lines(result, "inner_snapshot_not_carried")


@pytest.mark.parametrize("held", [
    None, {"column": "other_date", "copies": "many"}, {"column": "week_date", "copies": "one"}])
def test_copies_the_digest_names_are_in_the_catalog(tmp_path, held):
    [line] = _copies_run(tmp_path, {"column": "week_date", "copies": "many"}, held)
    assert "demo_dwd.task_det" in line and "week_date" in line and "many" in line


def test_a_single_copy_drafted_as_many_is_reported(tmp_path):
    [line] = _copies_run(tmp_path, {"column": "week_date", "copies": "one"}, {"column": "week_date", "copies": "many"})
    assert "copies one" in line


@pytest.mark.parametrize("said, held", [
    (None, None),
    (None, {"column": "week_date", "copies": "many"}),
    ({"column": "Week_Date", "copies": "many"}, {"column": "week_date", "copies": "many"}),
    ({"column": "week_date", "copies": "one"}, None),
])
def test_copies_carried_or_never_said_are_not_reported(tmp_path, said, held):
    assert _copies_run(tmp_path, said, held) == []


def test_a_snapshot_skip_line_clears_copies_left_out(tmp_path):
    changes = "- `demo_dwd.task_det` snapshot skip: owner 说只有一份\n"
    assert _copies_run(tmp_path, {"column": "week_date", "copies": "many"}, None, changes) == []


# ---- empty_repeats_on_shared_grain: "does not repeat" said where rows share the grain ----

EMPTY = "empty_repeats_on_shared_grain"


def _checked_empty(over=()) -> dict:
    ontology = _repeat_catalog()
    column = next(b for b in _bindings(ontology, "demo_dwd.task_det") if b.get("ref") == "attr:task.amount")
    column["repeats_over"] = list(over)
    return ontology


def _unique(digest: dict, answer: str) -> dict:
    digest["tables"][0]["grain"]["unique"] = answer
    return digest


def _empties(tmp_path, ontology, digest=None, changes: str = "") -> list[str]:
    path = tmp_path / "catalog_changes.md"
    path.write_text(changes, encoding="utf-8")
    extra = ["--digest", str(_save_digest(tmp_path, digest))] if digest else []
    return _lines(_check_with(_save(tmp_path, ontology), "--changes", str(path), *extra), EMPTY)


def test_an_empty_list_on_a_grain_the_semantics_says_repeats_is_reported(tmp_path):
    (line,) = _empties(tmp_path, _checked_empty(), _unique(_repeat_digest(), "no"))
    assert "demo_dwd.task_det" in line and "amount" in line and "去掉" in line
    proven = _checked_empty()
    _grain(proven)["source"] = "proven"
    for answer in ("yes", "unknown"):
        assert _empties(tmp_path, proven, _unique(_repeat_digest(), answer)) == []


@pytest.mark.parametrize("source", ["declared", "inferred"])
def test_an_empty_list_on_a_grain_nothing_shows_is_reported(tmp_path, source):
    """The reader gives it no credit (``nothing_repeats_doubted``), so the drafter must hear of it."""
    ontology = _checked_empty()
    _grain(ontology)["source"] = source
    for answer in ("yes", "unknown"):
        (line,) = _empties(tmp_path, ontology, _unique(_repeat_digest(), answer))
        assert "没有证明" in line
    key = {"columns": ["task_id"], "status": "keys_null", "duplicate_groups": 0}
    ontology.setdefault("evidence", {}).setdefault("representations", {})["demo_dwd.task_det"] = {"key_uniqueness": key}
    assert "空值" in _empties(tmp_path, ontology)[0]


def _grain(ontology: dict) -> dict:
    return next(r for r in ontology["representations"] if r["table"] == "demo_dwd.task_det").setdefault("grain", {})


def test_a_measured_duplicate_is_enough_and_a_measured_unique_outweighs_the_semantics(tmp_path):
    ontology = _checked_empty()
    key = {"columns": ["task_id"], "status": "duplicates", "duplicate_groups": 3}
    ontology.setdefault("evidence", {}).setdefault("representations", {})["demo_dwd.task_det"] = {"key_uniqueness": key}
    (line,) = _empties(tmp_path, ontology)
    assert "3" in line
    key.update(status="unique", duplicate_groups=0)
    assert _empties(tmp_path, ontology, _unique(_repeat_digest(), "no")) == []


def test_named_columns_or_a_skip_line_are_not_reported(tmp_path):
    digest = _unique(_repeat_digest(), "no")
    assert _empties(tmp_path, _checked_empty(["line_no"]), digest) == []
    assert _empties(tmp_path, _checked_empty(), digest, "- `demo_dwd.task_det` repeats skip: 重复的行各是一笔\n") == []


def test_an_empty_list_the_owner_confirmed_is_taken_as_said(tmp_path):
    ontology = _checked_empty()
    next(b for b in _bindings(ontology, "demo_dwd.task_det") if b.get("repeats_over") == [])["status"] = "confirmed"
    assert _empties(tmp_path, ontology, _unique(_repeat_digest(), "no")) == []
