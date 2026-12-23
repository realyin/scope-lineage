"""``catalog changes replay``: a catalog merged again gets the recorded changes back.

The rules under test: several changes of one field fold into their net change; lists go
element by element; what the new catalog already says is recognised; what was removed is
kept out; what differs is listed and never overwritten; a second replay changes nothing.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from .catalog_demo import mutate
from .changes_demo import (
    INSTALLMENT, LOAN, REL, RELATION, add, apply, concept, content, found, ledger, make_run, remerge,
    remove, replay, snapshot, undo, update,
)

TERM = {"kind": "term", "term": "用户", "refers_to": "concept:customer"}
LENDING = "concepts/lending.yaml"


@pytest.fixture
def run(tmp_path: Path) -> Path:
    return make_run(tmp_path)


def _loan(run: Path, **fields) -> None:
    mutate(run / "merged", LENDING, lambda data: data["concepts"][0].update(fields))


def _relations(run: Path, *items: dict) -> None:
    mutate(run / "merged", "relations.yaml", lambda data: data["relations"].extend(items))


def _conflict(run: Path, capsys) -> str:
    before, records = snapshot(run / "merged"), len(ledger(run))
    capsys.readouterr()
    assert replay(run) == 1
    assert snapshot(run / "merged") == before and len(ledger(run)) == records
    return capsys.readouterr().err


def test_a_catalog_merged_again_gets_the_changes_back_and_a_record_of_it(run: Path) -> None:
    apply(run, add(REL, RELATION), update(INSTALLMENT, "name", value="分期贷款"), remove(TERM))
    changed = content(run)
    remerge(run)

    assert replay(run) == 0

    assert content(run) == changed
    record = ledger(run)[-1]
    assert record["replay"] == {"start": 0, "decisions": []} and record["by"] == "demo-editor"
    assert undo(run, 1) == 0                              # and what was put back can still be undone
    remerged = make_run(run.parent, "plain")
    assert content(run) == content(remerged)


def test_a_second_replay_changes_nothing(run: Path) -> None:
    apply(run, add(REL, RELATION))
    remerge(run)
    replay(run)
    before, records = snapshot(run / "merged"), len(ledger(run))
    assert replay(run) == 0 and replay(run) == 0
    assert snapshot(run / "merged") == before and len(ledger(run)) == records


def test_several_changes_of_one_field_fold_into_the_net_change(run: Path) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    apply(run, update(LOAN, "name", value="贷款合同"))
    remerge(run)
    assert replay(run) == 0
    assert concept(run)["name"] == "贷款合同"
    fields = ledger(run)[-1]["effects"][0]["fields"]
    assert fields["name"] == {"before": "借据", "after": "贷款合同"}


def test_an_undone_change_is_not_put_back(run: Path) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    undo(run, 1)
    remerge(run)
    before = snapshot(run / "merged")
    assert replay(run) == 0
    assert snapshot(run / "merged") == before


def test_lists_are_merged_element_by_element(run: Path) -> None:
    apply(run, update(LOAN, "synonyms", add=["借条"], remove=["对客借据"]))
    remerge(run)
    _loan(run, synonyms=["对客借据", "贷款"])
    assert replay(run) == 0
    assert concept(run)["synonyms"] == ["贷款", "借条"]


def test_what_the_new_catalog_already_says_is_recognised(run: Path) -> None:
    apply(run, add(REL, RELATION), update(LOAN, "name", value="贷款"), remove(TERM))
    remerge(run)
    _relations(run, {**RELATION, "status": "drafted", "source": "llm"})
    _loan(run, name="贷款")
    mutate(run / "merged", "terms.yaml",
           lambda data: data.update(terms=[t for t in data["terms"] if t["term"] != "用户"]))
    assert replay(run) == 0
    assert found(run, "relations", "id", RELATION["id"])["status"] == "confirmed"    # the owner's word still holds
    assert concept(run)["name"] == "贷款"


def test_an_added_object_drafted_differently_is_a_conflict(run: Path, capsys) -> None:
    apply(run, add(REL, RELATION))
    remerge(run)
    _relations(run, {**RELATION, "cardinality": {"from": "0..*", "to": "1"}})
    err = _conflict(run, capsys)
    assert f"{RELATION['id']}@cardinality" in err


def test_a_field_drafted_differently_is_a_conflict_until_someone_decides(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"), add(REL, RELATION))
    remerge(run)
    _loan(run, name="借款")
    err = _conflict(run, capsys)
    assert "concept:loan@name" in err and "借款" in err and "贷款" in err

    assert replay(run, "--take-ledger", "concept:loan@name") == 1            # a decision needs a reason
    assert replay(run, "--take-ledger", "concept:loan@name", "--reason", "asked again") == 0
    assert concept(run)["name"] == "贷款"
    assert ledger(run)[-1]["replay"]["decisions"] == [
        {"target": LOAN, "field": "name", "take": "ledger", "base": "借款"}]

    remerge(run)                                                              # decided once, not every time
    _loan(run, name="借款")
    assert replay(run) == 0
    assert concept(run)["name"] == "贷款"


def test_deciding_for_the_new_catalog_ends_the_change(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    remerge(run)
    _loan(run, name="借款")
    assert replay(run, "--take-base", "concept:loan@name", "--reason", "the draft is right") == 0
    assert concept(run)["name"] == "借款"
    assert undo(run, 1) == 1 and "#2" in capsys.readouterr().err
    remerge(run)
    _loan(run, name="借款")
    assert replay(run) == 0
    assert concept(run)["name"] == "借款"


def test_a_decision_about_something_that_is_no_conflict_is_refused(run: Path) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    remerge(run)
    assert replay(run, "--take-base", "concept:loan@definition", "--reason", "x") == 1


def test_a_changed_object_that_is_gone_is_a_conflict(run: Path, capsys) -> None:
    apply(run, update({"kind": "relation", "id": "rel:borrower_owes_loan"}, "name", value="must repay"))
    remerge(run)
    mutate(run / "merged", "relations.yaml", lambda data: data.update(
        relations=[r for r in data["relations"] if r["id"] != "rel:borrower_owes_loan"]))
    assert "rel:borrower_owes_loan" in _conflict(run, capsys)
    assert replay(run, "--take-base", "rel:borrower_owes_loan", "--reason", "no longer needed") == 0


def test_a_removed_object_drafted_again_is_kept_out(run: Path, capsys) -> None:
    apply(run, remove(REL | {"id": "rel:borrower_owes_loan"}))
    remerge(run)
    mutate(run / "merged", "relations.yaml", lambda data: data["relations"][2].update(definition="Reworded."))
    assert replay(run) == 0
    assert found(run, "relations", "id", "rel:borrower_owes_loan") is None
    assert "rel:borrower_owes_loan" in capsys.readouterr().out


def test_a_removed_object_back_under_another_id_is_listed_for_a_person(run: Path, capsys) -> None:
    apply(run, remove(REL | {"id": "rel:borrower_owes_loan"}))
    remerge(run)
    mutate(run / "merged", "relations.yaml", lambda data: data["relations"][2].update(id="rel:borrower_has_loan"))
    capsys.readouterr()
    assert replay(run) == 0
    out = capsys.readouterr().out
    assert "rel:borrower_has_loan" in out and "rel:borrower_owes_loan" in out
    assert found(run, "relations", "id", "rel:borrower_has_loan") is not None


def test_a_removed_attribute_back_on_the_same_column_is_listed(run: Path, capsys) -> None:
    attribute = {"kind": "attribute", "id": "attr:loan.overdue_penalty"}
    binding = {"kind": "binding", "table": "demo_dwd.dwd_lending_loan_df", "column": "penalty_amt"}
    term = {"kind": "term", "term": "罚息", "refers_to": attribute["id"]}
    rule = {"kind": "constraint", "id": "cons:penalty_rule"}
    assert apply(run, remove(binding), remove(term), remove(rule), remove(attribute)) == 0, capsys.readouterr().err
    remerge(run)

    def renamed(data: dict) -> None:
        data["concepts"][0]["attributes"][2].update(id="attr:loan.late_fee", name="滞纳金")

    mutate(run / "merged", LENDING, renamed)
    mutate(run / "merged", "terms.yaml", lambda data: data["terms"].pop())

    def rebound(data: dict) -> None:
        columns = data["representations"][0]["bindings"]
        next(b for b in columns if b["column"] == "penalty_amt")["ref"] = "attr:loan.late_fee"
        columns.append({"column": "late_fee_amt", "to": "attribute", "ref": "attr:loan.late_fee"})

    mutate(run / "merged", "mapping/lending.yaml", rebound)
    capsys.readouterr()
    assert replay(run) == 0
    assert "attr:loan.late_fee" in capsys.readouterr().out


def test_a_removed_object_the_new_catalog_refers_to_is_a_conflict(run: Path, capsys) -> None:
    code_set = {"kind": "code_set", "id": "code:gender_old"}
    item = {"id": "code:gender_old", "name": "旧性别", "values": []}
    apply(run, add(code_set, item))
    apply(run, remove(code_set))
    remerge(run)
    mutate(run / "merged", "code_sets.yaml", lambda data: data["code_sets"].append(item))
    mutate(run / "merged", LENDING,
           lambda data: data["concepts"][0]["attributes"][1].update(code_set="code:gender_old"))
    err = _conflict(run, capsys)
    assert "code:gender_old" in err and "attr:loan.loan_status" in err
    assert replay(run, "--take-base", "code:gender_old", "--reason", "needed after all") == 0
    assert found(run, "code_sets", "id", "code:gender_old") is not None


def test_a_confirmed_object_drafted_differently_elsewhere_is_pointed_out(run: Path, capsys) -> None:
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    remerge(run)
    mutate(run / "merged", LENDING, lambda data: data["concepts"][1].update(definition="Reworded."))
    capsys.readouterr()
    assert replay(run) == 0
    assert "concept:installment_loan" in capsys.readouterr().out.split("confirmed", 1)[1]


def test_changes_wait_until_a_catalog_merged_again_was_replayed(run: Path, capsys) -> None:
    apply(run, update(LOAN, "name", value="贷款"))
    remerge(run)
    before = snapshot(run / "merged")
    assert apply(run, update(LOAN, "synonyms", add=["借条"])) == 1
    assert "replay" in capsys.readouterr().err
    assert undo(run, 1) == 1
    assert snapshot(run / "merged") == before


# --- the next round, starting from the old merged/ ----------------------------------------


def _next_round(run: Path) -> Path:
    """S10a and S10e of a later run: the old ``merged/`` is the start, ``changes/`` comes along."""
    later = run.parent / "later"
    shutil.copytree(run / "merged", later / "catalog")
    shutil.copytree(run / "changes", later / "changes")
    shutil.copytree(later / "catalog", later / "merged", ignore=shutil.ignore_patterns(".*"))
    return later


def test_a_round_started_from_the_old_catalog_does_not_apply_the_changes_again(run: Path) -> None:
    apply(run, add(REL, RELATION), update(LOAN, "synonyms", add=["借条"]))
    later = _next_round(run)
    before = snapshot(later / "merged")
    assert replay(later) == 0
    assert snapshot(later / "merged") == before and len(ledger(later)) == 1
    assert apply(later, update(LOAN, "name", value="贷款")) == 0             # and the round goes on from there


def test_a_draft_changed_from_material_is_protected_in_the_next_round(run: Path, capsys) -> None:
    apply(run, update(INSTALLMENT, "definition", value="Repaid in equal parts."), basis="material")
    later = _next_round(run)

    def redrafted(text: str) -> None:
        mutate(later / "merged", LENDING, lambda data: data["concepts"][1].update(definition=text))

    redrafted("Something new.")
    assert "concept:installment_loan@definition" in _conflict(later, capsys)
    redrafted("A loan repaid in fixed monthly instalments.")                   # the draft from before the change
    assert replay(later) == 0
    out = capsys.readouterr().out
    assert "restored" in out and "concept:installment_loan" in out
    assert concept(later, INSTALLMENT["id"])["definition"] == "Repaid in equal parts."


def test_a_catalog_that_knows_changes_the_ledger_lacks_is_refused(run: Path, capsys) -> None:
    apply(run, add(REL, RELATION))
    later = _next_round(run)
    shutil.rmtree(later / "changes")
    assert replay(later) == 1
    assert "changes/" in capsys.readouterr().err


def test_the_mark_of_what_is_included_does_not_disturb_the_catalog(run: Path, capsys) -> None:
    from scope_lineage.cli import main

    apply(run, add(REL, RELATION))
    capsys.readouterr()
    assert main(["catalog", "validate", str(run / "merged"), "--json"]) == 0
    assert "unknown_file" not in {w["rule"] for w in json.loads(capsys.readouterr().out)["warnings"]}


def test_preview_of_a_replay_writes_nothing(run: Path, capsys) -> None:
    apply(run, add(REL, RELATION))
    remerge(run)
    before, records = snapshot(run / "merged"), len(ledger(run))
    capsys.readouterr()
    assert replay(run, "--preview") == 0
    assert RELATION["id"] in capsys.readouterr().out
    assert snapshot(run / "merged") == before and len(ledger(run)) == records


def test_changes_and_undos_replayed_on_the_same_drafts_give_the_same_catalog(run: Path) -> None:
    """Whatever was applied and undone, merging again and replaying ends where it was."""
    apply(run, update(LOAN, "name", value="贷款"), update(LOAN, "synonyms", add=["借条"]))
    apply(run, update(INSTALLMENT, "definition", value="Repaid monthly."), add(REL, RELATION))
    apply(run, update(LOAN, "synonyms", remove=["对客借据"]))
    undo(run, 1)
    undo(run, 4)
    apply(run, update(REL, "name", value="comes from"), remove(TERM))
    undo(run, 3)
    ended = content(run)
    remerge(run)
    assert replay(run) == 0
    assert content(run) == ended


def test_a_deprecation_after_a_confirmation_is_put_back_over_the_draft(run: Path) -> None:
    apply(run, update(INSTALLMENT, "name", value="分期贷款"))
    apply(run, update(INSTALLMENT, "status", value="deprecated"))
    remerge(run)
    assert replay(run) == 0
    assert concept(run, INSTALLMENT["id"])["status"] == "deprecated"
