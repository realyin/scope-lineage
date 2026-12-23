"""``catalog changes preview | apply | undo | log``: the catalog edited through a ledger.

A change is applied whole or not at all, says who asked for it and on what basis, and
can be taken back by a further change. The ledger only grows.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.catalog.change_targets import KINDS
from scope_lineage.catalog.model import FILE_KINDS
from scope_lineage.catalog.structure import packaged_schema

from .catalog_demo import mutate
from .changes_demo import (
    INSTALLMENT, LOAN, REL, RELATION, WAIVER, add, apply, change, changes, concept, content, found, ledger,
    make_run, remove, snapshot, undo, update, write_change,
)

TERM = {"kind": "term", "term": "借据", "refers_to": "concept:loan"}
TABLE = {"kind": "table", "table": "demo_dwd.dwd_lending_loan_status_his"}

GUARANTOR = {"id": "concept:guarantor", "kind": "role", "name": "保证人", "domain": "domain:lending",
             "player": "concept:customer", "context": "domain:lending", "condition": "signed for someone's loan"}


@pytest.fixture
def run(tmp_path: Path) -> Path:
    return make_run(tmp_path)


def _refused(run: Path, capsys, *ops, **more) -> str:
    """Apply must fail, say why, and leave the catalog and the ledger as they were."""
    before, records = snapshot(run / "merged"), len(ledger(run))
    assert apply(run, *ops, **more) == 1
    assert snapshot(run / "merged") == before
    assert len(ledger(run)) == records
    return capsys.readouterr().err


# --- the format and the table of kinds ---------------------------------------------------


def test_the_schema_is_a_valid_draft_7_schema() -> None:
    from jsonschema import Draft7Validator

    Draft7Validator.check_schema(packaged_schema("catalog-changes"))


def test_every_kind_of_catalog_file_has_a_row_in_the_table_of_kinds() -> None:
    """A new kind of catalog file must say how its objects are addressed, or nobody could
    change them. Add a ``TargetKind`` row to ``change_targets.KINDS``."""
    assert {kind.file_kind for kind in KINDS.values()} == set(FILE_KINDS)


def test_each_kind_can_be_addressed_in_the_demo(run: Path) -> None:
    from scope_lineage.catalog import load_catalog
    from scope_lineage.catalog.change_targets import Tree

    tree = Tree(load_catalog(run / "merged"))
    for target in (
        LOAN, WAIVER, TERM, TABLE, {"kind": "domain", "id": "domain:lending"},
        {"kind": "identifier", "id": "id:loan_no"}, {"kind": "attribute", "id": "attr:loan.principal"},
        {"kind": "table", "table": "DEMO_DWD.DWD_LENDING_LOAN_DF"},
        {"kind": "binding", "table": "demo_dwd.dwd_lending_loan_df", "column": "dt"},
        {"kind": "code_value", "code_set": "code:verification_status", "value": 0},
    ):
        assert tree.find(tree.canonical(target)) is not None, target


# --- apply -------------------------------------------------------------------------------


def test_an_owner_change_confirms_what_it_adds_and_records_who_when_why(run: Path) -> None:
    assert apply(run, add(REL, RELATION)) == 0

    relation = found(run, "relations", "id", RELATION["id"])
    assert relation == {**RELATION, "status": "confirmed", "source": "owner"}
    assert [path.name for path in sorted((run / "changes").glob("*.json"))] == ["0001-change.json"]
    record = ledger(run)[0]
    assert (record["seq"], record["id"], record["by"], record["basis"]) == (1, "chg-0001", "demo-owner", "owner")
    assert record["at"] and record["reason"] == "the owner said so"
    assert [(e["change"], e["target"]) for e in record["effects"]] == [("added", REL)]


def test_a_change_from_material_stays_a_draft(run: Path) -> None:
    assert apply(run, add(REL, RELATION), update(INSTALLMENT, "synonyms", add=["分期单"]), basis="material") == 0

    assert found(run, "relations", "id", RELATION["id"])["status"] == "drafted"
    changed = concept(run, "concept:installment_loan")
    assert (changed["status"], changed["source"]) == ("drafted", "llm")
    assert changed["synonyms"] == ["分期单"]


def test_the_record_keeps_the_values_before_the_change(run: Path) -> None:
    assert apply(run, update(INSTALLMENT, "name", value="分期贷款")) == 0

    fields = ledger(run)[0]["effects"][0]["fields"]
    assert fields["name"] == {"before": "分期借据", "after": "分期贷款"}
    assert fields["status"] == {"before": "drafted", "after": "confirmed", "mark": True}
    assert fields["source"] == {"before": "llm", "after": "owner", "mark": True}


def test_objects_without_an_id_are_addressed_by_their_natural_key(run: Path) -> None:
    assert apply(
        run,
        update(TERM, "notes", value="the word the shop uses"),
        update({"kind": "table", "table": "demo_dwd.dwd_lending_loan_df"}, "refresh", value="hourly"),
        update({"kind": "binding", "table": "demo_dwd.dwd_lending_loan_df", "column": "penalty_amt"},
               "derivation", value="sum of accruals"),
        update({"kind": "code_value", "code_set": "code:waiver_type", "value": "OTH"}, "meaning",
               value="other charges waived"),
    ) == 0

    table = found(run, "mapping", "table", "demo_dwd.dwd_lending_loan_df")
    assert table["refresh"] == "hourly"
    binding = next(b for b in table["bindings"] if b["column"] == "penalty_amt")
    assert (binding["derivation"], binding["status"], binding["source"]) == ("sum of accruals", "confirmed", "owner")
    value = found(run, "code_sets", "id", "code:waiver_type")["values"][2]
    assert value == {"value": "OTH", "meaning": "other charges waived"}      # the owner settled it
    assert found(run, "code_sets", "id", "code:waiver_type")["status"] == "drafted"


def test_adding_a_concept_with_attributes_records_each_of_them(run: Path) -> None:
    item = {**GUARANTOR, "attributes": [{"id": "attr:guarantor.grade", "name": "等级", "definition": "Its grade.",
                                           "category": "descriptive", "type": "string"}]}
    before = content(run)
    assert apply(run, add({"kind": "concept", "id": item["id"]}, item)) == 0

    assert [e["target"]["kind"] for e in ledger(run)[0]["effects"]] == ["concept", "attribute"]
    assert concept(run, item["id"])["attributes"][0]["status"] == "confirmed"
    assert undo(run, 1) == 0
    assert content(run) == before


def test_a_change_that_would_not_validate_writes_nothing(run: Path, capsys) -> None:
    broken = {**RELATION, "to": "concept:nobody"}
    err = _refused(run, capsys, update(LOAN, "synonyms", add=["借条"]), add(REL, broken))
    assert "concept:nobody" in err and "relation_endpoint" in err


@pytest.mark.parametrize("op, says", [
    (add(LOAN, {"id": "concept:loan"}), "already"),
    (update({"kind": "concept", "id": "concept:nobody"}, "name", value="x"), "no such"),
    (update(LOAN, "name", value="借据"), "already"),
    (update(LOAN, "synonyms", add=["对客借据"]), "already"),
    (update(LOAN, "synonyms", remove=["没有这个词"]), "not in"),
    (update(LOAN, "id", value="concept:other"), "address"),
    (update(LOAN, "attributes", value=[]), "attribute"),
    (update(LOAN, "colour", value="red"), "colour"),
    (update({"kind": "concept"}, "name", value="x"), "id"),
    (update({"kind": "planet", "id": "x"}, "name", value="x"), "planet"),
    (add(REL, {**RELATION, "id": "rel:another"}), "rel:another"),
])
def test_an_operation_that_cannot_be_done_is_refused_whole(run: Path, capsys, op, says) -> None:
    assert says in _refused(run, capsys, update(INSTALLMENT, "synonyms", add=["分期单"]), op)


def _without(field: str) -> dict:
    document = change(update(LOAN, "synonyms", add=["借条"]))
    del document[field]
    return document


@pytest.mark.parametrize("document", [
    _without("by"), _without("reason"), _without("basis"), _without("ops"),
    change(update(LOAN, "synonyms", add=["借条"]), basis="material", evidence=[]),
    change(update(LOAN, "synonyms", add=["借条"]), basis="hearsay"),
    change(update(LOAN, "synonyms", add=["借条"]), seq=1, id="chg-0001", at="2026-01-01T10:00:00Z", effects=[]),
    change(update(LOAN, "synonyms", add=["借条"]), at="yesterday"),
    change(update(LOAN, "synonyms", add=["借条"], value=["借条"])),
    change(update(LOAN, "synonyms")),
    change({"op": "merge", "target": LOAN}),
    change({"op": "remove", "target": LOAN, "item": {}}),
    change(),
    {"doc_format": "catalog-changes/2"},
    [],
])
def test_a_malformed_change_is_refused(run: Path, document) -> None:
    before = snapshot(run / "merged")
    assert changes("apply", run, write_change(run, document)) == 1
    assert snapshot(run / "merged") == before and ledger(run) == []


def test_an_unreadable_input_exits_2(run: Path, tmp_path: Path) -> None:
    (run / "bad.json").write_text("{", encoding="utf-8")
    assert changes("apply", run, run / "bad.json") == 2
    assert changes("apply", run, run / "absent.json") == 2
    assert changes("apply", tmp_path / "no-run", write_change(run, change(remove(TERM)))) == 2


def test_material_does_not_touch_what_the_owner_confirmed(run: Path, capsys) -> None:
    err = _refused(run, capsys, update(LOAN, "definition", value="Something else."), basis="material")
    assert "confirmed" in err


@pytest.mark.parametrize("op", [
    update(INSTALLMENT, "status", value="confirmed"), update(INSTALLMENT, "source", value="owner"),
    add(REL, {**RELATION, "status": "confirmed"}),
])
def test_material_cannot_claim_the_owners_confirmation(run: Path, capsys, op) -> None:
    assert "owner" in _refused(run, capsys, op, basis="material")


def test_the_owner_can_confirm_a_draft_without_changing_it(run: Path) -> None:
    assert apply(run, update(INSTALLMENT, "status", value="confirmed")) == 0
    assert (concept(run, INSTALLMENT["id"])["status"], concept(run, INSTALLMENT["id"])["source"]) == ("confirmed", "owner")


def test_an_object_the_owner_deprecates_is_not_marked_confirmed(run: Path) -> None:
    assert apply(run, update(LOAN, "status", value="deprecated")) == 0
    assert concept(run)["status"] == "deprecated"
    assert apply(run, update(LOAN, "notes", value="use another")) == 0
    assert concept(run)["status"] == "deprecated"


# --- removing, and what still refers ------------------------------------------------------


def test_an_object_still_referred_to_is_not_removed(run: Path, capsys) -> None:
    err = _refused(run, capsys, remove({"kind": "code_set", "id": "code:loan_status"}))
    assert "attr:loan.loan_status" in err and "code_set" in err


def test_removing_the_references_in_the_same_change_lets_it_go(run: Path) -> None:
    assert apply(run, remove({"kind": "code_set", "id": "code:loan_status"}),
                 update({"kind": "attribute", "id": "attr:loan.loan_status"}, "code_set", unset=True)) == 0
    assert found(run, "code_sets", "id", "code:loan_status") is None


def test_an_attribute_removed_with_its_concept_still_counts_as_referred_to(run: Path, capsys) -> None:
    err = _refused(run, capsys, remove(LOAN))
    assert "attr:loan.principal" in err and "demo_dwd.dwd_lending_loan_df" in err


def test_a_column_another_one_goes_through_is_not_removed(run: Path, capsys) -> None:
    column = {"kind": "binding", "table": "demo_dwd.dwd_lending_loan_df", "column": "customer_id"}
    assert "customer_gender_cd" in _refused(run, capsys, remove(column))


def test_a_table_other_objects_only_mention_can_go(run: Path, capsys) -> None:
    table = {"kind": "table", "table": "demo_dwd.dwd_party_account_map_df"}
    path = write_change(run, change(remove(table)))
    assert changes("preview", run, path) == 0
    assert "id:app_account_id" in capsys.readouterr().out        # a spelling names the table: shown, not blocking
    assert changes("apply", run, path) == 0


# --- preview ----------------------------------------------------------------------------


def test_preview_shows_the_change_and_who_refers_to_it_and_writes_nothing(run: Path, capsys) -> None:
    before = snapshot(run)
    path = write_change(run, change(update(WAIVER, "name", value="减免类型")))
    before["draft.json"] = path.read_bytes()

    assert changes("preview", run, path) == 0

    out = capsys.readouterr().out
    assert "豁免类型" in out and "减免类型" in out
    assert "attr:fee_waiver.waiver_type" in out                   # what refers to the code set
    assert snapshot(run) == before and not (run / "changes").exists()


def test_preview_says_what_apply_would_refuse(run: Path, capsys) -> None:
    path = write_change(run, change(remove({"kind": "code_set", "id": "code:loan_status"})))
    assert changes("preview", run, path, "--json") == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert any("attr:loan.loan_status" in problem for problem in report["problems"])


# --- undo -------------------------------------------------------------------------------


def test_undo_adds_a_reverse_change_and_restores_the_catalog(run: Path) -> None:
    before = content(run)
    ops = (add(REL, RELATION), update(INSTALLMENT, "name", value="分期贷款"),
           update(LOAN, "synonyms", add=["借条"], remove=["对客借据"]), remove(TERM))
    assert apply(run, *ops) == 0
    applied = content(run)

    assert undo(run, 1) == 0
    assert content(run) == before
    assert [record.get("undoes") for record in ledger(run)] == [None, 1]
    assert {op["op"] for op in ledger(run)[1]["ops"]} == {"add", "remove", "update"}

    assert undo(run, 2) == 0                                       # the undo taken back in turn
    assert content(run)["relations.yaml"] == applied["relations.yaml"]
    assert concept(run, INSTALLMENT["id"])["name"] == "分期贷款"
    assert undo(run, 3) == 0
    assert content(run) == before
    assert len(ledger(run)) == 4


def test_undoing_twice_is_refused_and_names_the_undo(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    undo(run, 1)
    assert undo(run, 1) == 1
    assert "2" in capsys.readouterr().err


def test_undo_is_refused_when_a_later_change_touched_the_same_field(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    apply(run, update(LOAN, "definition", value="Money lent."))
    apply(run, update(LOAN, "name", value="贷款合同"))
    before = snapshot(run / "merged")

    assert undo(run, 1) == 1

    err = capsys.readouterr().err
    assert "#3" in err and "#2" not in err
    assert snapshot(run / "merged") == before and len(ledger(run)) == 3
    assert undo(run, 3) == 0 and undo(run, 1) == 0                 # last one first
    assert concept(run)["name"] == "借据"


def test_undo_is_refused_when_the_value_was_edited_by_hand(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    mutate(run / "merged", "concepts/lending.yaml", lambda data: data["concepts"][0].update(name="手改"))
    assert undo(run, 1) == 1
    assert "手改" in capsys.readouterr().err


def test_undoing_an_addition_is_refused_once_something_was_built_on_it(run: Path, capsys) -> None:
    assert apply(run, add({"kind": "concept", "id": "concept:guarantor"}, GUARANTOR)) == 0
    apply(run, add({"kind": "attribute", "id": "attr:guarantor.grade"},
                   {"name": "等级", "definition": "Its grade.", "category": "descriptive", "type": "string"}))
    assert undo(run, 1) == 1
    assert "#2" in capsys.readouterr().err


def test_two_words_added_by_two_changes_are_undone_independently(run: Path) -> None:
    apply(run, update(LOAN, "synonyms", add=["借条"]))
    apply(run, update(LOAN, "synonyms", add=["贷款"]))
    assert undo(run, 1) == 0
    assert concept(run)["synonyms"] == ["对客借据", "贷款"]


def test_a_draft_stays_confirmed_until_the_last_owner_change_is_undone(run: Path) -> None:
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    apply(run, update(INSTALLMENT, "definition", value="Repaid monthly."))
    undo(run, 1)
    assert concept(run, INSTALLMENT["id"])["status"] == "confirmed"
    undo(run, 2)
    assert (concept(run, INSTALLMENT["id"])["status"], concept(run, INSTALLMENT["id"])["source"]) == ("drafted", "llm")


def test_only_the_owner_takes_back_what_the_owner_said(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    assert changes("undo", run, 1, "--by", "demo-editor", "--reason", "x", "--basis", "material",
                   "--evidence", "demo_dwd.dwd_lending_loan_df") == 1
    assert "owner" in capsys.readouterr().err


def test_undoing_a_change_that_does_not_exist_is_refused(run: Path) -> None:
    assert undo(run, 1) == 1


# --- log --------------------------------------------------------------------------------


def test_log_tells_who_when_why_and_the_values_of_one_object(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"), at="2026-01-01T10:20:00+08:00")
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    undo(run, 1)
    capsys.readouterr()

    assert changes("log", run, "concept:loan") == 0

    out = capsys.readouterr().out
    assert "2026-01-01T10:20:00+08:00" in out and "demo-owner" in out and "the owner said so" in out
    assert "借据" in out and "贷款" in out and "undone by #3" in out
    assert "分期贷款" not in out
    assert changes("log", run, "concept:nobody") == 1


def test_the_log_of_a_table_covers_its_columns(run: Path, capsys) -> None:
    apply(run, update({"kind": "binding", "table": "demo_dwd.dwd_lending_loan_df", "column": "penalty_amt"},
                      "derivation", value="sum of accruals"))
    capsys.readouterr()
    assert changes("log", run, "demo_dwd.dwd_lending_loan_df", "--json") == 0
    assert [record["seq"] for record in json.loads(capsys.readouterr().out)["changes"]] == [1]


def test_a_run_without_a_ledger_has_an_empty_log(run: Path, capsys) -> None:
    assert changes("log", run) == 0
    assert not (run / "changes").exists()


def test_a_ledger_with_a_gap_or_a_broken_record_is_not_used(run: Path) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    apply(run, update(LOAN, "name", value="贷款合同"))
    first = run / "changes" / "0001-change.json"
    text = first.read_text(encoding="utf-8")
    first.unlink()
    assert changes("log", run) == 2
    first.write_text(text.replace('"seq": 1', '"seq": 7'), encoding="utf-8")
    assert changes("log", run) == 2


def test_a_field_changed_on_an_added_object_goes_back_to_what_it_said_before(run: Path) -> None:
    apply(run, add(REL, RELATION))
    apply(run, update(REL, "name", value="comes from"))
    apply(run, update(REL, "name", value="belongs to"))
    assert undo(run, 3) == 0
    assert found(run, "relations", "id", RELATION["id"])["name"] == "comes from"


def test_undoing_a_deprecation_leaves_what_another_owner_change_confirmed(run: Path) -> None:
    apply(run, update(INSTALLMENT, "status", value="deprecated"))
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    assert concept(run, INSTALLMENT["id"])["status"] == "deprecated"
    assert undo(run, 1) == 0
    assert concept(run, INSTALLMENT["id"])["status"] == "confirmed"
