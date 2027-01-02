"""The platform's joins where a question is answered (``evidence.table_joins``), and its joins
to tables the catalog does not hold (``evidence.relations[rel].outside_joins``).

How many tasks join two tables on a column pair says how people do it. It proves neither what
the pair means nor how many rows meet, so it orders the pairs the catalog backs and never
backs one by itself.
"""

from __future__ import annotations

import copy

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, ontology_findings
from scope_lineage.cli import main
from scope_lineage.render.catalog_concept_page import basis_text
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence
from scope_lineage.render.catalog_sql_check import check_sql
from scope_lineage.render.catalog_view import CatalogView
from scope_lineage.scope.query_facts import query_facts

from .catalog_demo import DEMO
from .table_semantics_demo import read_json
from .test_catalog_profile_evidence import _join, _profile, _write_profiles

LOAN = "demo_dwd.dwd_lending_loan_df"
REPAYMENT = "demo_dwd.dwd_lending_repayment_di"
WAIVER = "demo_dwd.dwd_collection_fee_waiver_di"
OUTSIDE = "demo_dwd.dwd_outside_loan_df"
WAIVER_LOAN = "rel:fee_waiver.loan"


def _built(*profiles) -> dict:
    return attach_profile_evidence(
        build_ontology(load_catalog(DEMO)), {p["table"]: p for p in profiles})


def _used(customer=(1, 2, 3, 4), loan=(5,), extra=()) -> dict:
    """The demo catalog where most tasks join loan and repayment on the customer."""
    return _built(
        _profile(LOAN, joins=[
            _join(REPAYMENT, [("customer_id", "customer_id"), ("dt", "dt")], customer),
            _join(REPAYMENT, [("loan_no", "loan_no")], loan), *extra]),
        # the same tasks seen from the other table count once
        _profile(REPAYMENT, joins=[_join(LOAN, [("customer_id", "customer_id")], customer)]))


def _link(document: dict) -> dict:
    (link,) = context_pack(document, None, tables=[LOAN, REPAYMENT])["links"]
    return link


def _differs(document: dict, on: str) -> list[dict]:
    sql = f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r ON {on}"
    return [f for f in check_sql(document, query_facts(sql))["findings"]
            if f["rule"] == "join_differs_from_platform"]


# ------------------------------------------------------------------ evidence


def test_each_table_pair_lists_its_column_pairs_once_a_task() -> None:
    document = _used()
    assert document["evidence"]["table_joins"] == [{
        "tables": [LOAN, REPAYMENT], "tasks": 5, "by_pair": [
            {"left": f"{LOAN}.customer_id", "right": f"{REPAYMENT}.customer_id", "tasks": 4},
            {"left": f"{LOAN}.loan_no", "right": f"{REPAYMENT}.loan_no", "tasks": 1}]}]
    assert ontology_findings(document, "ontology.json") == []


def test_a_table_joined_to_itself_is_left_out() -> None:
    document = _built(_profile(LOAN, joins=[_join(LOAN, [("loan_no", "loan_no")], [1], self_join=True)]))
    assert "table_joins" not in document["evidence"]


# ------------------------------------------------------------------ context


def test_the_skeleton_takes_the_pair_most_tasks_use_and_says_the_counts() -> None:
    document = _used()
    link = _link(document)
    counts = {p["left"]: (p["platform_tasks"], p["in_skeleton"]) for p in link["pairs"]}
    assert counts[f"{LOAN}.customer_id"] == (4, True)
    assert counts[f"{LOAN}.loan_no"][0] == 1
    assert "a.customer_id = b.customer_id" in link["skeleton"]
    text = render_context_text(context_pack(document, None, tables=[LOAN, REPAYMENT]))
    assert "平台 4 个任务这样连" in text and "不说明" in text


def test_without_a_majority_the_grain_decides() -> None:
    link = _link(_used(customer=(1, 2), loan=(3, 4)))
    (first,) = [p for p in link["pairs"] if p["left"] == f"{LOAN}.loan_no"]
    assert first["in_skeleton"]


def _ungrained(document: dict, *, keep_relations: bool = True) -> dict:
    """The document with no recorded grain on the two tables, so the identifiers alone say
    which pair is the coarser; the customer pair comes first and is the one taken by default."""
    changed = copy.deepcopy(document)
    for rep in changed["representations"]:
        if rep["table"] in (LOAN, REPAYMENT):
            rep.pop("grain", None)
            rep["bindings"].sort(key=lambda b: b["column"] != "customer_id")
    if not keep_relations:
        changed["relations"] = []
    return changed


def _on(document: dict) -> set:
    return {p["left"].rpartition(".")[2] for p in _link(document)["pairs"] if p["in_skeleton"]}


def test_a_few_tasks_do_not_move_the_join_to_a_coarser_identifier() -> None:
    # one customer holds many loans: three tasks are too few to join on the customer instead
    document = _used(customer=(1, 2, 3), loan=(4,))
    assert _on(document) == {"loan_no"}
    assert _differs(document, "l.loan_no = r.loan_no") == []        # the check agrees
    text = render_context_text(context_pack(document, None, tables=[LOAN, REPAYMENT]))
    assert "平台 3 个任务这样连" in text                             # still told


def test_a_few_tasks_may_move_the_join_to_a_finer_identifier() -> None:
    assert _on(_ungrained(_used(customer=(), loan=()))) == {"customer_id"}
    document = _ungrained(_used(customer=(), loan=(1, 2)))
    assert _on(document) == {"loan_no"}
    assert len(_differs(document, "l.customer_id = r.customer_id")) == 1


def test_a_few_tasks_change_nothing_when_the_catalog_cannot_tell_which_is_coarser() -> None:
    document = _ungrained(_used(customer=(), loan=(1, 2)), keep_relations=False)
    assert _on(document) == {"customer_id"}
    assert _differs(document, "l.customer_id = r.customer_id") == []


def test_a_few_tasks_do_not_move_the_join_off_a_grain_column() -> None:
    # the same identifier on both pairs, but orig_loan_no is no key of the loan table
    document = _built(_profile(LOAN, joins=[_join(REPAYMENT, [("orig_loan_no", "loan_no")], [1, 2])]))
    assert _on(document) == {"loan_no"}
    many = _built(_profile(LOAN, joins=[_join(REPAYMENT, [("orig_loan_no", "loan_no")], [1, 2, 3, 4])]))
    assert "orig_loan_no" in _on(many)


def test_one_task_is_no_majority() -> None:
    link = _link(_used(customer=(1,), loan=()))
    (first,) = [p for p in link["pairs"] if p["left"] == f"{LOAN}.loan_no"]
    assert first["in_skeleton"]


def test_a_pair_the_catalog_does_not_back_is_told_and_never_joined_on() -> None:
    document = _used(customer=(1,), extra=[
        _join(REPAYMENT, [("loan_status", "repay_channel")], [5, 6, 7, 8, 9])])
    link = _link(document)
    assert link["platform"]["unbacked"] == [
        {"left": f"{LOAN}.loan_status", "right": f"{REPAYMENT}.repay_channel", "tasks": 5}]
    code = "\n".join(line.split("--")[0] for line in link["skeleton"].splitlines())
    assert "loan_status" not in code
    text = render_context_text(context_pack(document, None, tables=[LOAN, REPAYMENT]))
    assert f"{LOAN}.loan_status = {REPAYMENT}.repay_channel" in text


def test_without_platform_joins_the_link_is_what_it_was() -> None:
    link = _link(build_ontology(load_catalog(DEMO)))
    assert "platform" not in link
    assert all("platform_tasks" not in p for p in link["pairs"])


# ------------------------------------------------------------------ check-sql


def test_a_join_off_the_usual_pair_is_a_hint_naming_it() -> None:
    (finding,) = _differs(_used(), "l.loan_no = r.loan_no")
    assert finding["severity"] == "info"
    assert f"{LOAN}.customer_id = {REPAYMENT}.customer_id" in finding["message"]
    assert "有 1 个任务" in finding["message"] and "有 4 个用" in finding["message"]
    assert finding["catalog"]["usual"]["tasks"] == 4


@pytest.mark.parametrize("on", [
    "l.customer_id = r.customer_id",
    "r.customer_id = l.customer_id AND l.loan_no = r.loan_no",
])
def test_a_join_that_holds_the_usual_pair_is_silent(on) -> None:
    assert _differs(_used(), on) == []


def test_no_majority_or_no_platform_joins_gives_no_hint() -> None:
    assert _differs(_used(customer=(1, 2), loan=(3, 4)), "l.customer_id = r.customer_id") == []
    assert _differs(build_ontology(load_catalog(DEMO)), "l.loan_no = r.loan_no") == []


def test_a_skeleton_never_earns_the_hint() -> None:
    for document in (_used(), _used(customer=(1,), loan=(2, 3, 4)), _used(customer=(1, 2, 3), loan=(4,))):
        findings = check_sql(document, query_facts(_link(document)["skeleton"]))["findings"]
        assert {"join_differs_from_platform", "join_not_recorded"}.isdisjoint(
            f["rule"] for f in findings)


def test_an_unrecorded_join_the_platform_runs_stays_a_warning_and_says_how_many() -> None:
    document = _used(extra=[_join(REPAYMENT, [("customer_id", "loan_no")], [6, 7])])
    sql = f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r ON l.customer_id = r.loan_no"
    (finding,) = [f for f in check_sql(document, query_facts(sql))["findings"]
                  if f["rule"] == "join_not_recorded"]
    assert finding["severity"] == "warning"
    assert "平台上有 2 个任务" in finding["message"]


# ------------------------------------------------------------------ outside the catalog


def _shared(*tasks) -> dict:
    return _join(OUTSIDE, [("loan_no", "loan_no")], tasks)


def _outside(joins, *more, checks=(), shared=True) -> dict:
    """The waiver relation's evidence. ``shared``: a second catalog table joins the outside one."""
    waiver = _profile(WAIVER, joins=joins)
    waiver["join_checks"] = {"verified": list(checks), "not_verified": []}
    second = [_profile("demo_dwd.dwd_lending_loan_status_his", joins=[_shared(90)])] if shared else []
    document = _built(waiver, *second, *more)
    assert ontology_findings(document, "ontology.json") == []
    return document["evidence"]["relations"][WAIVER_LOAN]


def test_a_join_to_a_table_outside_the_catalog_supports_the_relation_and_is_kept_apart() -> None:
    entry = _outside([_join(OUTSIDE, [("loan_no", "loan_no"), ("dt", "dt")], [1, 2])])
    assert "platform_joins" not in entry
    assert entry["outside_joins"] == {"tasks": 2, "by_pair": [
        {"column": f"{WAIVER}.loan_no", "outside_column": f"{OUTSIDE}.loan_no",
         "identifier": "id:loan_no", "tasks": 2, "join_types": ["LEFT OUTER"]}]}
    assert entry["basis"] == {"link": "platform_outside", "cardinality": "carried", "meaning": "inferred"}


def test_a_join_inside_the_catalog_outranks_one_outside() -> None:
    entry = _outside([_join(OUTSIDE, [("loan_no", "loan_no")], [1, 2]),
                      _join(LOAN, [("loan_no", "loan_no")], [3])])
    assert entry["basis"]["link"] == "platform_sql"
    assert entry["outside_joins"]["tasks"] == 2


def test_an_outside_column_no_identifier_is_spelled_as_says_nothing() -> None:
    entry = _outside([_join(OUTSIDE, [("loan_no", "ref_nbr")], [1, 2])])
    assert "outside_joins" not in entry and entry["basis"]["link"] == "carried"


def test_an_outside_table_only_one_catalog_table_joins_may_be_a_one_off_list() -> None:
    entry = _outside([_shared(1, 2)], shared=False)
    assert "outside_joins" not in entry and entry["basis"]["link"] == "carried"


def test_an_outside_table_joined_on_several_identifiers_may_be_of_any_concept() -> None:
    repayment = _profile(REPAYMENT, joins=[_join(OUTSIDE, [("customer_id", "customer_id")], [3])])
    entry = _outside([_join(OUTSIDE, [("loan_no", "loan_no")], [1, 2])], repayment)
    assert "outside_joins" not in entry


def test_an_outside_table_counted_with_several_rows_a_key_is_not_that_concept() -> None:
    check = {"target": OUTSIDE, "pairs": [["loan_no", "loan_no"]], "cardinality": "many_to_many",
             "own_unique": False, "target_unique": False, "own_null_keys": 0, "target_null_keys": 0,
             "own_partition": None, "target_partition": None, "target_whole_table": True, "checked_at": None}
    entry = _outside([_join(OUTSIDE, [("loan_no", "loan_no")], [1, 2])], checks=[check])
    assert "outside_joins" not in entry


def test_the_concept_page_says_the_other_table_is_outside() -> None:
    document = _built(_profile(WAIVER, joins=[_shared(1, 2)]), _profile(LOAN, joins=[_shared(3)]))
    (relation,) = [r for r in document["relations"] if r["id"] == WAIVER_LOAN]
    text = basis_text(CatalogView(copy.deepcopy(document)), relation)
    assert "目录外" in text and "2 个任务" in text and OUTSIDE in text


# ------------------------------------------------------------------ build


def test_build_sorts_the_candidates_again_with_the_finished_catalog(tmp_path) -> None:
    profiles = {p["table"]: p for p in (
        _profile("demo_dwd.dwd_party_customer_ext_df", joins=[
            _join(LOAN, [("customer_id", "customer_id")], [1, 2])]),
        _profile(WAIVER, joins=[_shared(3, 4)]), _profile(LOAN, joins=[_shared(5)]))}
    out = tmp_path / "o"
    assert main(["catalog", "build", str(DEMO), "--out", str(out), "--table-profiles",
                 str(_write_profiles(tmp_path / "profiles", profiles))]) == 0
    digest = read_json(out / "profile-digest.json")
    assert [(c["class"], c["tasks"]) for c in digest["relation_candidates"]] == [("direct", 2)]
    (missing,) = digest["missing_tables"]
    assert (missing["table"], missing["identifier"], missing["relations"]) == (
        OUTSIDE, "id:loan_no", [WAIVER_LOAN])
    page = (out / "profile-digest.md").read_text(encoding="utf-8")
    assert WAIVER_LOAN in page and "建议补充" in page


def test_build_without_profiles_writes_no_digest(tmp_path) -> None:
    assert main(["catalog", "build", str(DEMO), "--out", str(tmp_path / "o")]) == 0
    assert not (tmp_path / "o" / "profile-digest.json").exists()
