"""``merge`` and ``move``: an object gets another id, and everything that named it follows.

The rules under test: nothing is made one because it has the same name; what a merge merely
reaches is not confirmed by it; an undo gives back exactly what was there; a replay carries
the merge out again on the new drafts, wherever *they* refer to the old id.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from .catalog_demo import mutate
from .changes_demo import (
    INSTALLMENT, LOAN, REL, RELATION, add, apply, change, changes, concept, content, found, ledger,
    make_run, remerge, remove, replay, snapshot, undo, update, write_change,
)

LENDING = "concepts/lending.yaml"
IS_A = {"kind": "relation", "id": "rel:installment_loan_is_a_loan"}
OLD, NEW = "attr:installment_loan.term_count", "attr:loan.term_count"
TERM_COUNT = {"kind": "attribute", "id": OLD}
MOVED = {"kind": "attribute", "id": NEW}
METRIC = {"id": "metric:instalments", "name": "分期期数合计", "on": "concept:installment_loan",
          "measure": OLD, "aggregation": "sum", "dimensions": [OLD]}


def merge(target: dict, into: str, **more) -> dict:
    return {"op": "merge", "target": target, "into": into, **more}


def move(target: dict, to: str, **more) -> dict:
    return {"op": "move", "target": target, "to": to, **more}


MERGE = (merge(INSTALLMENT, "concept:loan"), remove(IS_A))


@pytest.fixture
def run(tmp_path: Path) -> Path:
    return make_run(tmp_path)


def _attributes(run: Path, concept_id: str = "concept:loan") -> dict[str, dict]:
    return {a["id"]: a for a in concept(run, concept_id).get("attributes") or []}


def _text(run: Path) -> str:
    return json.dumps(content(run), ensure_ascii=False)


def _second_principal(root: Path) -> None:
    def change_it(data: dict) -> None:
        item = next(c for c in data["concepts"] if c["id"] == "concept:installment_loan")
        item["attributes"].append({"id": "attr:installment_loan.principal", "name": "分期本金",
                                   "definition": "The amount split.", "category": "measure", "type": "decimal(18,2)"})
    mutate(root, LENDING, change_it)


def _refused(run: Path, capsys, *ops, **more) -> str:
    before, records = snapshot(run / "merged"), len(ledger(run))
    capsys.readouterr()
    assert apply(run, *ops, **more) == 1
    assert snapshot(run / "merged") == before and len(ledger(run)) == records
    return capsys.readouterr().err


# --- merging -----------------------------------------------------------------------------


def test_a_merged_concept_leaves_no_trace_but_its_attributes_and_its_name(run: Path) -> None:
    assert apply(run, *MERGE) == 0
    assert found(run, "concepts", "id", "concept:installment_loan") is None
    assert NEW in _attributes(run)
    assert "分期借据" in concept(run)["synonyms"]
    assert "installment_loan" not in _text(run)
    redirect = ledger(run)[0]["redirects"]
    assert redirect == [{"op": "merge", "kind": "concept", "from": "concept:installment_loan", "to": "concept:loan",
                         "ids": {"concept:installment_loan": "concept:loan", OLD: NEW},
                         "folded": ["concept:installment_loan"]}]


def test_two_entries_of_a_list_that_became_one_are_said_once() -> None:
    from scope_lineage.catalog.change_redirects import renamed

    ids = {"a": "b", "c": "d"}
    assert renamed(["a", "b", "x"], ids) == ["b", "x"]
    assert renamed([{"of": "c"}, {"of": "d"}, "a"], ids) == [{"of": "d"}, "b"]
    assert renamed("a#r1", ids) == "b#r1"
    assert renamed(["x", "x"], ids) == ["x", "x"]               # what was there twice is not ours to mend


def test_references_follow(run: Path) -> None:
    apply(run, add({"kind": "metric", "id": METRIC["id"]}, METRIC),
          add({"kind": "term", "term": "分期", "refers_to": "concept:installment_loan"},
              {"term": "分期", "refers_to": "concept:installment_loan", "preferred": True}))
    assert apply(run, *MERGE) == 0
    metric = found(run, "metrics", "id", METRIC["id"])
    assert (metric["on"], metric["measure"], metric["dimensions"]) == ("concept:loan", NEW, [NEW])
    assert found(run, "terms", "term", "分期")["refers_to"] == "concept:loan"


def test_a_merge_confirms_the_object_that_stays_and_nothing_it_merely_reaches(run: Path) -> None:
    apply(run, add({"kind": "metric", "id": METRIC["id"]}, METRIC), basis="material")
    assert apply(run, *MERGE) == 0
    assert found(run, "metrics", "id", METRIC["id"])["status"] == "drafted"
    assert _attributes(run)[NEW].get("status") != "confirmed"
    assert concept(run)["status"] == "confirmed"


def test_material_does_not_merge_into_what_the_owner_confirmed(run: Path, capsys) -> None:
    assert "only a change with basis owner" in _refused(run, capsys, *MERGE, basis="material")


def test_a_relation_between_the_two_has_to_be_decided(run: Path, capsys) -> None:
    said = _refused(run, capsys, MERGE[0])
    assert "rel:installment_loan_is_a_loan would now run from concept:loan to itself" in said


def test_attributes_of_one_name_are_not_taken_for_one(run: Path, capsys) -> None:
    _second_principal(run / "merged")
    said = _refused(run, capsys, *MERGE)
    assert "attr:installment_loan.principal and attr:loan.principal" in said

    apart = {"attr:installment_loan.principal": "attr:loan.split_principal"}
    assert apply(run, merge(INSTALLMENT, "concept:loan", attributes=apart), remove(IS_A)) == 0
    assert _attributes(run)["attr:loan.split_principal"]["name"] == "分期本金"


def test_an_attribute_said_to_be_the_same_is_dropped_and_the_difference_shown(run: Path, capsys) -> None:
    _second_principal(run / "merged")
    same = {"attr:installment_loan.principal": "attr:loan.principal"}
    assert apply(run, merge(INSTALLMENT, "concept:loan", attributes=same), remove(IS_A)) == 0
    assert _attributes(run)["attr:loan.principal"]["name"] == "本金"
    assert "look at: attr:loan.principal stays as it is; attr:installment_loan.principal said otherwise about " \
           "definition, name" in capsys.readouterr().out


@pytest.mark.parametrize("op, says", [
    (merge(INSTALLMENT, "concept:nowhere"), "use move"),
    (move(INSTALLMENT, "concept:loan"), "use merge"),
    (merge(LOAN, "concept:loan"), "the object itself"),
    (move(TERM_COUNT, "attr:nowhere.term_count"), "no such concept"),
    (merge(INSTALLMENT, "concept:loan", attributes={"attr:loan.principal": "attr:loan.x"}), "not an attribute of"),
    (merge(INSTALLMENT, "concept:loan", attributes={OLD: "attr:customer.x"}), "not an id for an attribute of"),
    (merge({"kind": "code_set", "id": "code:waiver_type"}, "code:loan_status"), "cannot be merged"),
    (merge(INSTALLMENT, "concept:loan", to="concept:x"), "not allowed here"),
    ({"op": "merge", "target": INSTALLMENT}, "into"),
])
def test_what_cannot_be_done_is_refused_with_the_reason(run: Path, capsys, op: dict, says: str) -> None:
    assert says in _refused(run, capsys, op)


def test_a_foreign_column_becomes_the_tables_own(run: Path) -> None:
    from scope_lineage.catalog import load_catalog

    tables = [r for _f, r in load_catalog(run / "merged").records("mapping")]
    held = [(r, b) for r in tables for b in r["bindings"] if b["to"] == "foreign_attribute"]
    assert held, "the demo has a column that carries another concept's attribute"
    table, binding = held[0]
    old = binding["ref"]
    here = table["concept"].split(":", 1)[1]
    new = f"attr:{here}.{old.split('.', 1)[1]}_here"
    at = {"kind": "binding", "table": table["table"], "column": binding["column"]}
    from scope_lineage.catalog.changes import apply_ops

    tree, _report = apply_ops(load_catalog(run / "merged"), change(move({"kind": "attribute", "id": old}, new)))
    now = tree.find(tree.canonical(at)).obj
    assert (now["to"], now["ref"]) == ("attribute", new) and "via" not in now


# --- moving ------------------------------------------------------------------------------


def test_a_moved_attribute_keeps_what_it_says(run: Path) -> None:
    before = _attributes(run, "concept:installment_loan")[OLD]
    assert apply(run, move(TERM_COUNT, NEW)) == 0
    after = _attributes(run)[NEW]
    assert after == {**before, "id": NEW, "status": "confirmed", "source": "owner"}
    assert OLD not in _text(run)
    assert undo(run, 1) == 0
    assert content(run) == content(make_run(run.parent, "plain"))


def test_a_concept_gets_another_id_in_its_place(run: Path) -> None:
    order = [c["id"] for c in content(run)[LENDING]["concepts"]]
    assert apply(run, move(LOAN, "concept:credit")) == 0
    now = [c["id"] for c in content(run)[LENDING]["concepts"]]
    assert now == ["concept:credit" if c == "concept:loan" else c for c in order]
    assert concept(run, "concept:credit")["states"]["attribute"] == "attr:credit.loan_status"
    assert '"concept:loan"' not in _text(run) and '"attr:loan.' not in _text(run)
    assert undo(run, 1) == 0
    assert content(run) == content(make_run(run.parent, "plain"))


def test_text_that_still_names_the_old_id_is_pointed_out(run: Path, capsys) -> None:
    apply(run, update(LOAN, "notes", value=f"see {OLD}."))
    capsys.readouterr()
    assert changes("preview", run, write_change(run, change(move(TERM_COUNT, NEW)))) == 0
    assert f"look at: concept:loan notes still says {OLD}" in capsys.readouterr().out


# --- undoing -----------------------------------------------------------------------------


def test_undoing_a_merge_gives_back_exactly_what_was_there(run: Path) -> None:
    _second_principal(run / "merged")
    apply(run, add({"kind": "metric", "id": METRIC["id"]}, METRIC))
    before = content(run)
    same = {"attr:installment_loan.principal": "attr:loan.principal"}
    assert apply(run, merge(INSTALLMENT, "concept:loan", attributes=same), remove(IS_A)) == 0
    merged = content(run)
    assert undo(run, 2) == 0
    assert content(run) == before
    assert undo(run, 3) == 0                                    # and the undo can be undone
    assert content(run) == merged
    assert undo(run, 2) == 1 or content(run) == before


def test_a_change_that_builds_on_the_new_id_has_to_go_first(run: Path, capsys) -> None:
    apply(run, *MERGE)
    apply(run, update(MOVED, "unit", value="months"))
    capsys.readouterr()
    assert undo(run, 1) == 1
    assert "#2; undo that first" in capsys.readouterr().err
    assert undo(run, 2) == 0 and undo(run, 1) == 0
    assert content(run) == content(make_run(run.parent, "plain"))


def test_a_later_merge_has_to_go_first(run: Path, capsys) -> None:
    apply(run, move(INSTALLMENT, "concept:split_loan"))
    apply(run, merge({"kind": "concept", "id": "concept:split_loan"}, "concept:loan"), remove(IS_A))
    capsys.readouterr()
    assert undo(run, 1) == 1 and "#2; undo that first" in capsys.readouterr().err
    assert undo(run, 2) == 0 and undo(run, 1) == 0
    assert content(run) == content(make_run(run.parent, "plain"))


def test_undoing_an_edit_made_before_a_later_edit_of_a_reference(run: Path) -> None:
    apply(run, add({"kind": "metric", "id": METRIC["id"]}, METRIC))
    apply(run, *MERGE)
    apply(run, update({"kind": "metric", "id": METRIC["id"]}, "measure", value="attr:loan.principal"))
    assert undo(run, 3) == 0
    assert found(run, "metrics", "id", METRIC["id"])["measure"] == NEW


# --- replaying ---------------------------------------------------------------------------


def test_a_replay_merges_again_and_a_second_one_does_nothing(run: Path) -> None:
    apply(run, *MERGE)
    merged = content(run)
    remerge(run)
    assert replay(run) == 0
    assert content(run) == merged
    before, records = snapshot(run / "merged"), len(ledger(run))
    assert replay(run) == 0
    assert snapshot(run / "merged") == before and len(ledger(run)) == records


def test_references_only_the_new_drafts_have_follow_too(run: Path, capsys) -> None:
    apply(run, *MERGE)
    remerge(run)
    fresh = {**RELATION, "from": "concept:installment_loan"}
    mutate(run / "merged", "relations.yaml", lambda data: data["relations"].append(fresh))
    drafted = content(run)
    capsys.readouterr()
    assert replay(run) == 0
    assert "concept:installment_loan -> concept:loan" in capsys.readouterr().out
    assert found(run, "relations", "id", RELATION["id"])["from"] == "concept:loan"
    assert undo(run, 1) == 0                                    # as it was drafted this time
    assert content(run) == drafted


def test_drafts_that_caught_up_need_nothing(run: Path) -> None:
    apply(run, *MERGE)
    (run / "merged" / ".changes-applied").unlink()
    before = snapshot(run / "merged")
    assert replay(run) == 0
    assert snapshot(run / "merged") == before
    assert len(ledger(run)) == 1
    assert undo(run, 1) == 0
    assert content(run) == content(make_run(run.parent, "plain"))


def test_what_was_said_of_a_moved_object_before_and_with_the_move_stays_said(run: Path) -> None:
    apply(run, update(TERM_COUNT, "name", value="总期数"))
    apply(run, move(TERM_COUNT, NEW), update(MOVED, "definition", value="Months to repay."))
    apply(run, update(MOVED, "unit", value="months"))
    after = content(run)
    remerge(run)

    def redraft(data: dict) -> None:
        item = next(c for c in data["concepts"] if c["id"] == "concept:installment_loan")
        item["attributes"][0]["type"] = "bigint"                # nobody said anything about the type
    mutate(run / "merged", LENDING, redraft)
    assert replay(run) == 0
    now = _attributes(run)[NEW]
    assert (now["name"], now["definition"], now["unit"], now["type"]) == ("总期数", "Months to repay.", "months", "bigint")
    assert now["status"] == "confirmed"
    mutate(run / "merged", LENDING, lambda data: [
        a.update(type="integer") for c in data["concepts"] for a in c.get("attributes") or [] if a["id"] == NEW])
    assert content(run) == after


def test_changes_before_a_merge_speak_of_the_object_that_stands_for_both(run: Path) -> None:
    apply(run, add(REL, {**RELATION, "from": "concept:installment_loan"}))
    apply(run, *MERGE)
    after = content(run)
    remerge(run)
    assert replay(run) == 0
    assert content(run) == after


def test_merges_that_follow_each_other_are_replayed_in_order(run: Path) -> None:
    apply(run, move(INSTALLMENT, "concept:split_loan"))
    apply(run, merge({"kind": "concept", "id": "concept:split_loan"}, "concept:loan"), remove(IS_A))
    after = content(run)
    remerge(run)
    drafted = content(run)
    assert replay(run) == 0
    assert content(run) == after
    assert undo(run, 2) == 0 and undo(run, 1) == 0
    assert content(run) == drafted


def test_an_added_object_stands_before_another_is_merged_into_it(run: Path) -> None:
    credit = {"id": "concept:credit", "kind": "entity", "name": "授信", "domain": "domain:lending",
              "definition": "What may be borrowed.", "identifiers": ["id:loan_no"], "primary_identifier": "id:loan_no"}
    apply(run, add({"kind": "concept", "id": "concept:credit"}, credit))
    apply(run, merge(INSTALLMENT, "concept:credit"))
    after = content(run)
    remerge(run)
    assert replay(run) == 0
    assert content(run) == after


def test_what_the_new_drafts_leave_open_is_asked_once(run: Path, capsys) -> None:
    apply(run, *MERGE)
    remerge(run)
    _second_principal(run / "merged")
    drafted = copy.deepcopy(content(run))
    capsys.readouterr()
    assert replay(run) == 1
    assert "conflict concept:installment_loan: was merged into concept:loan" in capsys.readouterr().err
    assert replay(run, "--reason", "one amount", "--take-ledger", "concept:installment_loan") == 0
    assert "attr:loan.principal" in _attributes(run) and "分期本金" not in _text(run)
    remerge(run)
    _second_principal(run / "merged")
    assert replay(run) == 0                                      # decided already
    assert undo(run, 1) == 0
    assert content(run) == drafted


def test_a_merge_given_up_for_the_new_drafts_ends_whole(run: Path, capsys) -> None:
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    apply(run, *MERGE)
    remerge(run)
    assert replay(run, "--reason", "they are two after all", "--take-base", "concept:installment_loan") == 0
    assert concept(run, "concept:installment_loan")["name"] == "分期贷款"
    assert found(run, "relations", "id", IS_A["id"]) is not None
    assert "分期借据" not in (concept(run).get("synonyms") or [])
    capsys.readouterr()
    assert undo(run, 2) == 1 and "given up for the new drafts by #3" in capsys.readouterr().err
    assert changes("log", run, "concept:installment_loan") == 0
    assert "given up by replay #3" in capsys.readouterr().out
    after = content(run)
    remerge(run)
    assert replay(run) == 0
    assert content(run) == after


def test_the_log_says_what_went_where(run: Path, capsys) -> None:
    apply(run, *MERGE)
    capsys.readouterr()
    assert changes("log", run, "concept:installment_loan") == 0
    assert "merged: concept:installment_loan -> concept:loan" in capsys.readouterr().out


def test_the_runbooks_scripts_read_a_merge_and_one_that_was_given_up(run: Path) -> None:
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "skills/scope-lineage-ontology/scripts/change_ledger.py"
    spec = importlib.util.spec_from_file_location("change_ledger_of_the_skill", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    apply(run, *MERGE)
    standing = module.standing(module.records(run / "changes"))
    assert {name: how for name, (how, _t, _n) in standing.items()} == {
        "concept:installment_loan": "removed", OLD: "removed", IS_A["id"]: "removed", NEW: "added"}
    remerge(run)
    replay(run, "--reason", "two after all", "--take-base", "concept:installment_loan")
    assert module.standing(module.records(run / "changes")) == {}
