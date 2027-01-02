"""The statement list (``skills/scope-lineage-ontology/scripts/eval_list.py``).

Two reviewers of one catalog used to count different denominators, so their error rates could
not be compared. The script numbers what the catalog says, once, for everybody. A catalog field
it forgets would silently never be reviewed: the coverage tests walk the catalog's schemas and
hold every writable field to be either listed, and visible in the output, or on the not-listed
table with a reason.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_harness import (  # noqa: E402
    CHANNEL, LOAN, REPORT, ROOT, SCRIPTS, card, jsonl, lineage, make_list, make_run, ontology, script, write)

sys.path.insert(0, str(SCRIPTS))
import eval_list  # noqa: E402

SCHEMAS = ROOT / "scope_lineage" / "schemas"
FILES = ("concepts", "metrics", "constraints", "code-sets", "relations", "identifiers", "mapping", "terms", "domains", "reports")


@pytest.fixture
def run(tmp_path):
    return make_run(tmp_path)


def _leaves(schema: dict) -> set[str]:
    out: set[str] = set()

    def walk(node: dict, path: str) -> bool:
        while "$ref" in node:
            target = schema
            for part in node["$ref"].split("/")[1:]:
                target = target[part]
            node = target
        deeper = False
        for key, child in (node.get("properties") or {}).items():
            deeper = True
            name = f"{path}.{key}" if path else key
            if not walk(child, name):
                out.add(name)
        for branch in [node.get("items"), *(node.get("oneOf") or []), *(node.get("anyOf") or [])]:
            if isinstance(branch, dict):
                deeper = walk(branch, path) or deeper
        return deeper

    walk(schema, "")
    return out


def _writable() -> set[str]:
    fields = set()
    for name in FILES:
        fields |= _leaves(json.loads((SCHEMAS / f"catalog-{name}.schema.json").read_text(encoding="utf-8")))
    return {field for field in fields if field != "doc_format"}


def test_the_coverage_test_knows_every_catalog_schema():
    """A new kind of catalog file has to be added to FILES, or its fields go unreviewed unnoticed."""
    not_claims = {"changes", "fragment", "manifest", "observations", "probes"}
    assert {p.name[len("catalog-"):-len(".schema.json")] for p in SCHEMAS.glob("catalog-*.schema.json")} == set(FILES) | not_claims


def test_every_writable_field_is_listed_or_left_out_for_a_reason():
    listed, left_out = set(eval_list.LISTED), set(eval_list.NOT_LISTED)
    assert listed & left_out == set()
    assert _writable() - listed - left_out == set()
    assert (listed | left_out) - _writable() == set()
    assert all(reason.strip() for reason in eval_list.NOT_LISTED.values())


def _nodes(data, parts):
    """The (holder, key) pairs a schema path names in the fixture, lists passed through."""
    if isinstance(data, list):
        return [found for item in data for found in _nodes(item, parts)]
    if not isinstance(data, dict) or parts[0] not in data:
        return []
    if len(parts) == 1:
        return [(data, parts[0])]
    return _nodes(data[parts[0]], parts[1:])


def _changed(value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, list):
        return [_changed(v) for v in value] if value else ["zz_changed"]
    if isinstance(value, dict):
        return {**value, "zz_changed": "zz_changed"}
    return "zz_changed"


def _everything(data: dict) -> str:
    listing = eval_list.build(data, [LOAN, CHANNEL, REPORT], "", sample=0, seed=1)
    return json.dumps([[s["text"] for s in listing["statements"]], listing["bindings"]], ensure_ascii=False)


@pytest.mark.parametrize("field", sorted(eval_list.LISTED))
def test_a_listed_field_really_reaches_the_reviewer(field):
    before = _everything(ontology())
    data = copy.deepcopy(ontology())
    found = [(holder, key) for holder, key in _nodes(data, field.split(".")) if holder[key] not in (None, [], "")]
    assert found, f"the fixture never writes {field}"
    holder, key = found[0]
    holder[key] = _changed(holder[key])
    assert _everything(data) != before


def test_a_column_checked_for_repeats_says_so_to_the_reviewer():
    data = copy.deepcopy(ontology())
    holder = _nodes(data, ["representations", "bindings", "repeats_over"])[0][0]
    holder["repeats_over"] = []
    assert "同一笔数会不会存在几行上：不会" in _everything(data)


def _kinds(listing: dict, table=None) -> list[str]:
    return [s["kind"] for s in listing["statements"] if table is None or s["table"] == table]


def _texts(listing: dict, kind: str, table=None) -> list[str]:
    return [s["text"] for s in listing["statements"] if s["kind"] == kind and (table is None or s["table"] == table)]


def test_what_one_table_says_counted_by_hand(run):
    kinds = _kinds(make_list(run), LOAN)
    assert {kind: kinds.count(kind) for kind in kinds} == {
        "粒度": 1, "时间读法": 1, "分区内快照": 1, "范围": 2, "停用": 1, "表说明": 1,
        "加工口径": 1,       # amt
        "表内码值": 1,       # status has its own code_map
        "属性定义": 4,       # amount (two columns), fee, status, channel name
        "单位": 2,           # amount is CNY; the columns waiting for an answer
    }


def test_what_the_report_says_counted_by_hand(run):
    kinds = _kinds(make_list(run), REPORT)
    assert {kind: kinds.count(kind) for kind in kinds} == {
        "报表": 1, "报表维度": 1, "报表可加行": 1, "报表其他行": 1, "报表指标列": 1, "单位": 1, "时间读法": 1, "停用": 1}


def test_what_belongs_to_no_single_table_counted_by_hand(run):
    kinds = _kinds(make_list(run), "")
    assert {kind: kinds.count(kind) for kind in kinds} == {
        "概念": 5, "参与方": 1, "状态": 2, "标识符": 3, "标识符对应": 1, "码值集": 3, "码值含义待确认": 1,
        "关系": 1, "约束": 1, "指标": 1, "单位": 1, "术语": 1, "跳过说明": 3,
        "属性定义": 1}  # the repayment time, bound in no table


def test_the_numbers_are_unique_and_in_order(run):
    ids = [s["id"] for s in make_list(run)["statements"]]
    assert ids == [f"S{n:03d}" for n in range(1, len(ids) + 1)]


def test_units_waiting_for_an_answer_are_one_statement_per_table_and_leave_the_definition_unmarked(run):
    data = ontology()
    data["concepts"][0]["attributes"].append({**data["concepts"][0]["attributes"][1], "id": "attr:loan.tax", "name": "税"})
    data["representations"][0]["bindings"].append({"column": "tax", "to": "attribute", "ref": "attr:loan.tax"})
    write(run / "onto/ontology.json", data)
    statements = [s for s in make_list(run)["statements"] if s["table"] == LOAN]
    waiting = [s for s in statements if s["kind"] == "单位" and s["pending"]]
    assert len(waiting) == 1 and "fee" in waiting[0]["text"] and "tax" in waiting[0]["text"]
    fee = next(s for s in statements if s["object"] == "attr:loan.fee")
    assert not fee["pending"] and "单位" not in fee["text"] and "fee note" in fee["text"]


def test_the_numbers_follow_the_order_the_tables_were_chosen_in(run):
    listing = make_list(run, "--tables", CHANNEL, LOAN)
    assert listing["statements"][0]["table"] == CHANNEL


def test_a_full_stop_is_not_doubled_by_the_separator(run):
    data = ontology()
    data["concepts"][0]["definition"] = "一笔放款。"
    write(run / "onto/ontology.json", data)
    assert not [s for s in make_list(run)["statements"] if "。；" in s["text"]]


def test_code_values_waiting_for_an_answer_are_their_own_statement(run):
    sets = [s for s in make_list(run)["statements"] if s["object"] == "code:loan_status"]
    assert [(s["kind"], s["pending"]) for s in sets] == [("码值集", False), ("码值含义待确认", True)]
    assert "written off" not in sets[0]["text"] and "written off" in sets[1]["text"]


def _code_set_statements(**code_set) -> dict[str, str]:
    data = ontology()
    data["code_sets"][0] = {"id": "code:loan_status", "name": "借据状态", **code_set}
    listing = eval_list.build(data, [LOAN, CHANNEL, REPORT], "", sample=0, seed=1)
    return {s["kind"]: s["text"] for s in listing["statements"] if s["object"] == "code:loan_status"}


def test_a_value_that_is_a_name_is_not_waiting_for_a_meaning():
    said = _code_set_statements(value_kind="label", members_of="concept:channel", values=[{"value": "North", "meaning": "", "kind": "label"}])
    assert "码值含义待确认" not in said
    assert "North（本身就是名称）" in said["码值集"] and "渠道" in said["码值集"]


def test_one_value_may_differ_from_the_rest_of_its_set():
    """A built catalog marks each name; a code in a set of names carries no kind."""
    said = _code_set_statements(value_kind="label", values=[{"value": "North", "meaning": "", "kind": "label"}, {"value": "7", "meaning": ""}])
    assert "7" in said["码值含义待确认"] and "North" not in said["码值含义待确认"]


def test_a_name_still_marked_unconfirmed_is_waiting():
    said = _code_set_statements(value_kind="label", values=[{"value": "North", "meaning": "", "kind": "label", "unconfirmed": True}])
    assert "North" in said["码值含义待确认"]


def test_a_spelling_whose_codes_nobody_confirmed_says_so(run):
    said = [s["text"] for s in make_list(run)["statements"] if s["kind"] == "标识符" and s["object"] == "id:loan_no"]
    assert "是否同一套编码没有确认" in said[0]


def test_what_the_owner_confirmed_is_marked(run):
    listing = make_list(run)
    marked = {s["object"] for s in listing["statements"] if s["owner_confirmed"]}
    assert marked == {"attr:loan.status", "id:channel_code"}


def test_the_relations_built_from_participants_are_not_listed_twice(run):
    assert [s["object"] for s in make_list(run)["statements"] if s["kind"] == "关系"] == ["rel:loan_channel"]


def test_the_column_bindings_are_one_table_without_numbers(run):
    listing = make_list(run)
    assert len(listing["bindings"]) == 10
    text = (run / "evaluation/statements.md").read_text(encoding="utf-8")
    assert f"`B:{LOAN}.amt_usd`" in text


def test_a_shared_attribute_is_judged_once_per_table(run):
    tables = [s["table"] for s in make_list(run)["statements"] if s["object"] == "attr:channel.name"]
    assert tables == [LOAN, CHANNEL]


def test_objects_the_chosen_tables_do_not_touch_are_counted_but_not_listed(run):
    listing = make_list(run, "--tables", CHANNEL)
    assert {s["object"] for s in listing["statements"] if s["kind"] == "标识符"} == {"id:channel_code"}
    assert [s["object"] for s in listing["statements"] if s["kind"] == "概念"] == ["concept:channel"]
    assert listing["counts"]["概念"] == {"total": 5, "listed": 1}
    assert listing["counts"]["粒度"] == {"total": 2, "listed": 1}
    assert listing["counts"]["关系"] == {"total": 1, "listed": 1}


def test_a_skip_line_about_an_unchosen_table_is_not_listed(run):
    listing = make_list(run, "--tables", CHANNEL)
    assert _texts(listing, "跳过说明") == ["concept:loan states skip: none"]
    assert listing["counts"]["跳过说明"] == {"total": 3, "listed": 1}


def test_long_kinds_are_sampled_and_the_size_is_recorded(run):
    data = ontology()
    data["metrics"] = [{**data["metrics"][0], "id": f"metric:m{n}"} for n in range(9)]
    write(run / "onto/ontology.json", data)
    first = make_list(run, "--all", "--sample", "4")
    assert first["counts"]["指标"] == {"total": 9, "listed": 4}
    assert make_list(run, "--all", "--sample", "4") == first


def test_a_constraint_on_a_chosen_table_is_kept_by_the_sample(run):
    data = ontology()
    far = {**data["constraints"][0], "on": "concept:other", "rules": ["demo_dwd.far#r1"]}
    data["constraints"] = [{**far, "id": f"cons:far{n}"} for n in range(20)] + data["constraints"]
    write(run / "onto/ontology.json", data)
    kept = [s["object"] for s in make_list(run, "--all", "--sample", "2")["statements"] if s["kind"] == "约束"]
    assert len(kept) == 2 and "cons:amount" in kept


def _many(run: Path) -> None:
    data, cards, names = ontology(), [], []
    data["reports"] = []
    data["representations"] = []
    for n in range(12):
        name = f"demo_dwd.t{n:02d}"
        names.append(name)
        data["representations"].append({**ontology()["representations"][1], "table": name})
        cards.append(card(name, writers=[f"job{n}"]))
        lineage(run, f"job{n}", "SELECT 1" + " UNION ALL SELECT CASE WHEN a THEN b END" * n)
    write(run / "onto/ontology.json", data)
    write(run / "tables.txt", "\n".join(names))
    write(run / "corpus/tables.json", {"tables": cards})


def test_the_default_is_the_three_heaviest_tables_and_two_at_random(run):
    _many(run)
    tables = make_list(run, "--seed", "3")["tables"]
    assert [t["table"] for t in tables if t["group"] == "复杂"] == ["demo_dwd.t11", "demo_dwd.t10", "demo_dwd.t09"]
    assert len([t for t in tables if t["group"] == "随机"]) == 2
    assert make_list(run, "--seed", "3")["tables"] == tables


def test_the_sql_of_a_task_in_a_subdirectory_is_found(run):
    """parse keeps the task directory's subdirectories under artifacts/."""
    _many(run)
    (run / "artifacts/group").mkdir()
    for n in range(12):
        (run / f"artifacts/job{n}").rename(run / f"artifacts/group/job{n}")
    done = script("eval_list.py", run, "--materials", run.parent / "tasks")
    assert "读不到" not in done.stderr and "demo_dwd.t11（复杂）" in done.stdout


def test_a_table_without_a_writing_task_is_marked(run):
    tables = {t["table"]: t["has_sql"] for t in make_list(run)["tables"]}
    assert tables == {LOAN: True, CHANNEL: False, REPORT: True}


def test_without_table_cards_nobody_claims_a_table_has_no_sql(run):
    (run / "corpus/tables.json").unlink()
    assert {t["has_sql"] for t in make_list(run)["tables"]} == {None}


def test_the_reviewers_material_list_names_tasks_and_nothing_the_catalog_says(run):
    make_list(run)
    text = (run / "evaluation/tables.md").read_text(encoding="utf-8")
    assert "t_loan" in text and "t_report" in text and "demo_ods.loan_src" in text
    assert "借据" not in text and "concept:" not in text


def test_an_unknown_table_is_refused(run):
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", "--tables", "demo_dwd.nope")
    assert done.returncode == 2 and "demo_dwd.nope" in done.stderr


@pytest.mark.parametrize("path", [".", "..", "docs", "packets/x", "onto", "merged", "merged.sample", "artifacts"])
def test_our_own_products_are_refused_as_material(run, path):
    (run / path).mkdir(parents=True, exist_ok=True)
    done = script("eval_list.py", run, "--materials", run / path, "--all")
    assert done.returncode == 2 and "不能当依据" in done.stderr


@pytest.mark.parametrize("path", ["docs", "docs/part"])
@pytest.mark.parametrize("through_link", [False, True])
def test_our_own_products_kept_elsewhere_behind_a_link_are_refused(run, path, through_link):
    """A run may link its docs to another folder; followed to its target, the path no longer looks like ours."""
    kept = run.parent / "kept_elsewhere"
    (kept / "part").mkdir(parents=True)
    (run / "docs").symlink_to(kept, target_is_directory=True)
    named = run
    if through_link:  # the material named by another spelling of the run directory
        named = run.parent / "run_link"
        named.symlink_to(run, target_is_directory=True)
    done = script("eval_list.py", run, "--materials", named / path, "--all")
    assert done.returncode == 2 and "不能当依据" in done.stderr


def test_raw_inputs_behind_a_link_are_accepted(run):
    kept = run.parent / "kept_elsewhere"
    kept.mkdir()
    (run / "confirmations").symlink_to(kept, target_is_directory=True)
    done = script("eval_list.py", run, "--materials", run / "confirmations", "--all")
    assert done.returncode == 0, done.stderr


def test_the_raw_inputs_a_run_keeps_are_accepted(run):
    for name in ("tasks", "inputs", "confirmations", "probes"):
        (run / name).mkdir()
    write(run / "owner_decisions.md", "x")
    done = script("eval_list.py", run, "--all", "--materials",
                  *(run / name for name in ("tasks", "inputs", "confirmations", "probes", "owner_decisions.md")))
    assert done.returncode == 0, done.stderr


def test_a_material_path_that_is_not_there_is_refused(run):
    done = script("eval_list.py", run, "--materials", run.parent / "nope", "--all")
    assert done.returncode == 2 and "nope" in done.stderr


def test_the_list_is_not_replaced_under_verdicts_already_given(run):
    make_list(run)
    jsonl(run / "evaluation/verdicts/a.jsonl", [{"id": "S001", "verdict": "对"}])
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", "--all")
    assert done.returncode == 2 and "verdicts" in done.stderr


def test_the_public_demo_catalog_lists_without_error():
    demo = json.loads((ROOT / "tests/core/fixtures/catalog/ontology.json").read_text(encoding="utf-8"))
    tables = [r["table"] for r in demo["representations"]]
    listing = eval_list.build(demo, tables, "", sample=0, seed=1)
    assert listing["counts"]["粒度"] == {"total": len(tables), "listed": len(tables)}
    assert listing["counts"]["概念"]["total"] == len(demo["concepts"])


# -- edges found in review ---------------------------------------------------------------------

@pytest.mark.parametrize("count", ["0", "-1"])
def test_choosing_no_table_is_refused(run, count):
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", "--count", count)
    assert done.returncode == 2 and "Traceback" not in done.stderr


def test_unreadable_table_cards_are_pointed_out(run):
    (run / "corpus/tables.json").unlink()
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", "--count", "2")
    assert done.returncode == 0 and "表卡读不到" in done.stderr


def test_material_that_is_not_there_is_named_and_the_rest_is_used(run):
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", run / "confirmations_gone", "--all")
    assert done.returncode == 0 and "confirmations_gone" in done.stderr
    listing = json.loads((run / "evaluation/statements.json").read_text(encoding="utf-8"))
    assert [Path(p).name for p in listing["materials_missing"]] == ["confirmations_gone"]
    assert "confirmations_gone" in (run / "evaluation/tables.md").read_text(encoding="utf-8")
    assert "confirmations_gone" in script("eval_report.py", "report", run).stdout + (run / "evaluation/REPORT.md").read_text(encoding="utf-8")


def test_no_material_at_all_is_refused(run):
    assert script("eval_list.py", run, "--materials", run / "confirmations_gone").returncode == 2


def test_a_skipped_table_with_skip_in_its_name_belongs_to_its_own_table_only(run):
    write(run / "catalog_changes.md", f"- demo_dwd.skip_log#r1 skip: not a rule\n- {CHANNEL}#r1 skip: only a format\n")
    listing = make_list(run, "--tables", CHANNEL)
    skips = [s["text"] for s in listing["statements"] if s["kind"] == "跳过说明"]
    assert len(skips) == 1 and CHANNEL in skips[0]


def test_the_judges_page_names_every_table_and_who_writes_it(run):
    make_list(run, "--tables", CHANNEL)
    page = (run / "evaluation/statements.md").read_text(encoding="utf-8")
    assert "## 目录里全部的表" in page and f"| `{LOAN}` | `t_loan` |" in page
    assert "没有选" not in (run / "evaluation/tables.md").read_text(encoding="utf-8")
