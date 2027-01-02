"""``catalog check-sql``: compare a query an agent wrote against what the catalog records.

The agent reads the catalog, then writes SQL. Each rule below fires only on what the catalog
and the query together settle, and stays silent (or says ``info``) when they do not: every
rule has a case that fires and a case that must not.

Every case runs on the recorded demo ontology. Of its nine tables, seven carry a table card
(``evidence.representations[t].declared_columns``) whose count equals the bound columns, so
their column list is complete; the event table of fee waivers and the customer extension
table have none, so an unbound column there cannot be called absent.
"""

from __future__ import annotations

import copy
import io
import json
from pathlib import Path
from typing import Optional

import pytest

from scope_lineage.cli import main
from scope_lineage.render.catalog_sql_check import (
    CHECK_FORMAT,
    check_sql,
    render_check_sql_text,
)
from scope_lineage.scope.query_facts import QueryFactsError, query_facts

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
LOAN = "demo_dwd.dwd_lending_loan_df"
REPAYMENT = "demo_dwd.dwd_lending_repayment_di"
HISTORY = "demo_dwd.dwd_lending_loan_status_his"
CUSTOMER = "demo_dwd.dwd_party_customer_info_df"
WAIVER = "demo_dwd.dwd_collection_fee_waiver_di"


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(ONTOLOGY.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def partitioned(document: dict) -> dict:
    """The demo ontology with the loan snapshot's ``dt`` marked as its load partition."""
    changed = copy.deepcopy(document)
    (rep,) = [r for r in changed["representations"] if r["table"] == LOAN]
    (binding,) = [b for b in rep["bindings"] if b["column"] == "dt"]
    binding["time_role"] = "partition"
    return changed


def _check(document: dict, sql: str) -> dict:
    return check_sql(document, query_facts(sql))


def _rule(result: dict, rule: str) -> list[dict]:
    return [f for f in result["findings"] if f["rule"] == rule]


# ------------------------------------------------------------------ shape


def test_the_result_names_its_format_tables_and_findings(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    assert result["doc_format"] == CHECK_FORMAT == "catalog-sql-check/1"
    (table,) = result["tables"]
    assert table["table"] == LOAN
    assert table["in_catalog"] is True
    assert table["columns_complete"] is True
    assert result["findings"] == []


def test_sql_that_does_not_parse_is_refused() -> None:
    with pytest.raises(QueryFactsError):
        query_facts("SELECT FROM WHERE (")


def test_a_parse_failure_says_where_and_shows_the_text() -> None:
    with pytest.raises(QueryFactsError) as caught:
        query_facts("SELECT a\nFROM t\nWHERE x IN () AND y = ... AND z = 1")
    message = str(caught.value)
    assert "第 3 行第 23 列" in message
    assert "y = " in message and "..." in message


def test_the_query_inside_an_insert_is_checked_and_its_target_is_not_a_read(
    document: dict,
) -> None:
    result = _check(
        document,
        f"INSERT OVERWRITE TABLE demo_tmp.out_t PARTITION (dt = '1') "
        f"SELECT l.loan_amount FROM {LOAN} l",
    )
    assert [f["column"] for f in _rule(result, "unknown_column")] == ["loan_amount"]
    assert [t["table"] for t in result["tables"]] == [LOAN]


def test_the_query_inside_an_insert_keeps_its_leading_with(document: dict) -> None:
    result = _check(
        document,
        f"WITH x AS (SELECT * FROM {LOAN}) INSERT OVERWRITE TABLE demo_tmp.out_t "
        "SELECT x.loan_amount FROM x",
    )
    assert [f["column"] for f in _rule(result, "unknown_column")] == ["loan_amount"]


def test_the_query_inside_a_ctas_is_checked(document: dict) -> None:
    result = _check(
        document, f"CREATE TABLE demo_tmp.out_t AS SELECT l.loan_amount FROM {LOAN} l"
    )
    assert [f["column"] for f in _rule(result, "unknown_column")] == ["loan_amount"]
    assert [t["table"] for t in result["tables"]] == [LOAN]


def test_a_script_with_no_query_is_refused() -> None:
    with pytest.raises(QueryFactsError):
        query_facts("SET spark.sql.shuffle.partitions = 10")


# ------------------------------------------- rule 1: table_not_in_catalog


def test_a_table_the_catalog_does_not_represent_is_reported_as_info(document: dict) -> None:
    result = _check(document, "SELECT x.a FROM demo_ods.ods_unknown_df x")
    (finding,) = _rule(result, "table_not_in_catalog")
    assert finding["severity"] == "info"
    assert finding["table"] == "demo_ods.ods_unknown_df"
    assert "目录" in finding["message"]
    assert _rule(result, "unknown_column") == []


def test_a_catalog_table_is_not_reported_missing(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l")
    assert _rule(result, "table_not_in_catalog") == []


def test_a_cte_name_is_not_taken_for_a_table(document: dict) -> None:
    result = _check(
        document,
        f"WITH loans AS (SELECT loan_no FROM {LOAN}) SELECT loans.loan_no FROM loans",
    )
    assert _rule(result, "table_not_in_catalog") == []
    assert [t["table"] for t in result["tables"]] == [LOAN]


# ------------------------------------------------- rule 2: unknown_column


def test_a_column_a_complete_table_does_not_have_is_an_error(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_amount FROM {LOAN} l")
    (finding,) = _rule(result, "unknown_column")
    assert finding["severity"] == "error"
    assert (finding["table"], finding["column"]) == (LOAN, "loan_amount")
    assert finding["alias"] == "l"
    assert "principal_amt" in finding["catalog"]["columns"]


def test_a_column_the_catalog_records_is_silent(document: dict) -> None:
    result = _check(document, f"SELECT l.principal_amt, l.loan_status FROM {LOAN} l")
    assert _rule(result, "unknown_column") == []


def test_a_column_name_ignores_case(document: dict) -> None:
    result = _check(document, f"SELECT L.Principal_Amt FROM {LOAN} L")
    assert _rule(result, "unknown_column") == []


def test_an_unbound_column_of_a_partly_recorded_table_is_only_info(document: dict) -> None:
    result = _check(document, f"SELECT w.reviewer FROM {WAIVER} w")
    assert _rule(result, "unknown_column") == []
    (finding,) = _rule(result, "column_unchecked")
    assert finding["severity"] == "info"
    assert (finding["table"], finding["column"]) == (WAIVER, "reviewer")


def test_a_column_read_through_a_cte_star_is_checked_against_the_table(document: dict) -> None:
    result = _check(
        document,
        f"WITH x AS (SELECT * FROM {LOAN}) SELECT x.loan_amount FROM x",
    )
    (finding,) = _rule(result, "unknown_column")
    assert (finding["table"], finding["column"]) == (LOAN, "loan_amount")


def test_an_unqualified_column_of_a_single_table_is_checked(document: dict) -> None:
    result = _check(document, f"SELECT loan_amount FROM {LOAN}")
    assert [f["column"] for f in _rule(result, "unknown_column")] == ["loan_amount"]


def test_an_unqualified_column_beside_two_tables_is_not_guessed(document: dict) -> None:
    result = _check(
        document,
        f"SELECT nothing_here FROM {LOAN} l JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "unknown_column") == []


def test_a_projection_alias_used_in_order_by_is_not_a_column(document: dict) -> None:
    result = _check(
        document, f"SELECT l.principal_amt AS amount FROM {LOAN} l ORDER BY amount"
    )
    assert _rule(result, "unknown_column") == []


# ----------------------------------------------- rule 3: join_not_recorded


def test_a_join_on_columns_the_catalog_does_not_relate_is_a_warning(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r ON l.customer_id = r.loan_no",
    )
    (finding,) = _rule(result, "join_not_recorded")
    assert finding["severity"] == "warning"
    assert finding["left"] == {"table": LOAN, "alias": "l"}
    assert finding["right"] == {"table": REPAYMENT, "alias": "r"}
    assert finding["pairs"] == [{
        "left": {"table": LOAN, "column": "customer_id", "alias": "l"},
        "right": {"table": REPAYMENT, "column": "loan_no", "alias": "r"},
    }]
    recorded = {(p["left"], p["right"]) for p in finding["catalog"]["recorded"]}
    assert (f"{LOAN}.loan_no", f"{REPAYMENT}.loan_no") in recorded
    assert (f"{LOAN}.customer_id", f"{REPAYMENT}.customer_id") in recorded


def test_pairs_narrowing_a_recorded_join_are_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r "
        "ON l.loan_no = r.loan_no AND l.dt = r.dt AND l.customer_id = r.customer_id",
    )
    assert _rule(result, "join_not_recorded") == []


def test_a_join_with_no_recorded_pair_is_one_finding_listing_every_pair(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r "
        "ON l.customer_id = r.loan_no AND l.dt = r.dt",
    )
    (finding,) = _rule(result, "join_not_recorded")
    asked = [(p["left"]["column"], p["right"]["column"]) for p in finding["pairs"]]
    assert asked == [("customer_id", "loan_no"), ("dt", "dt")]
    assert f"{LOAN}.customer_id = {REPAYMENT}.loan_no" in finding["message"]
    assert f"{LOAN}.dt = {REPAYMENT}.dt" in finding["message"]


def test_narrowing_pairs_in_where_follow_the_same_rule(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l, {REPAYMENT} r "
        "WHERE l.loan_no = r.loan_no AND l.dt = r.dt",
    )
    assert _rule(result, "join_not_recorded") == []


def test_a_join_the_catalog_records_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "join_not_recorded") == []


def test_a_self_join_on_a_self_reference_is_recorded(document: dict) -> None:
    result = _check(
        document,
        f"SELECT a.loan_no FROM {LOAN} a JOIN {LOAN} b ON a.orig_loan_no = b.loan_no",
    )
    assert _rule(result, "join_not_recorded") == []


def test_a_join_through_a_cte_is_resolved_to_its_table(document: dict) -> None:
    result = _check(
        document,
        f"WITH x AS (SELECT customer_id FROM {LOAN}) "
        f"SELECT r.loan_no FROM x JOIN {REPAYMENT} r ON x.customer_id = r.loan_no",
    )
    (finding,) = _rule(result, "join_not_recorded")
    assert finding["left"]["table"] == LOAN


def test_a_join_on_a_column_of_a_partly_recorded_table_is_not_judged(document: dict) -> None:
    result = _check(
        document,
        f"SELECT w.loan_no FROM {WAIVER} w JOIN {LOAN} l ON w.case_ref = l.loan_no",
    )
    assert _rule(result, "join_not_recorded") == []


def test_an_equality_in_where_between_two_tables_is_a_join_too(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l, {REPAYMENT} r WHERE l.customer_id = r.loan_no",
    )
    assert len(_rule(result, "join_not_recorded")) == 1


# ---------------------------------------- rule 4: missing_partition_filter


def test_a_partitioned_table_read_with_no_partition_predicate_is_a_warning(
    partitioned: dict,
) -> None:
    result = _check(partitioned, f"SELECT l.loan_no FROM {LOAN} l")
    (finding,) = _rule(result, "missing_partition_filter")
    assert finding["severity"] == "warning"
    assert (finding["table"], finding["alias"]) == (LOAN, "l")
    assert finding["catalog"]["columns"] == [{"column": "dt", "role": "partition"}]


def test_a_partition_predicate_in_where_is_silent(partitioned: dict) -> None:
    result = _check(partitioned, f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    assert _rule(result, "missing_partition_filter") == []


def test_a_partition_predicate_in_join_on_is_silent(partitioned: dict) -> None:
    result = _check(
        partitioned,
        f"SELECT r.loan_no FROM {REPAYMENT} r JOIN {LOAN} l "
        "ON l.loan_no = r.loan_no AND l.dt = '2024-01-01'",
    )
    assert _rule(result, "missing_partition_filter") == []


def test_a_partition_predicate_outside_a_star_cte_still_reaches_the_read(
    partitioned: dict,
) -> None:
    result = _check(
        partitioned,
        f"WITH x AS (SELECT * FROM {LOAN}) SELECT x.loan_no FROM x WHERE x.dt = '2024-01-01'",
    )
    assert _rule(result, "missing_partition_filter") == []


def test_each_read_of_a_table_needs_its_own_predicate(partitioned: dict) -> None:
    result = _check(
        partitioned,
        f"SELECT a.loan_no FROM {LOAN} a JOIN {LOAN} b ON a.orig_loan_no = b.loan_no "
        "WHERE a.dt = '2024-01-01'",
    )
    (finding,) = _rule(result, "missing_partition_filter")
    assert finding["alias"] == "b"


def _with_partition(document: dict, table: str, *, time: Optional[str] = None) -> dict:
    """``document`` with ``table``'s ``dt`` (added when missing) marked as its partition,
    and its time form set to ``time`` when given."""
    changed = copy.deepcopy(document)
    (rep,) = [r for r in changed["representations"] if r["table"] == table]
    found = [b for b in rep["bindings"] if b["column"] == "dt"]
    if not found:
        rep["bindings"].append({"column": "dt", "to": "technical"})
        found = rep["bindings"][-1:]
    found[0]["time_role"] = "partition"
    if time is not None:
        rep["time"] = time
    return changed


def test_an_incremental_table_read_across_partitions_is_silent(document: dict) -> None:
    # each partition holds the rows a batch first wrote: reading several does not repeat rows
    changed = _with_partition(document, REPAYMENT)
    result = _check(changed, f"SELECT r.repay_amt FROM {REPAYMENT} r")
    assert _rule(result, "missing_partition_filter") == []


def test_a_partition_whose_form_the_catalog_does_not_record_is_not_judged(
    document: dict,
) -> None:
    changed = _with_partition(document, LOAN, time="unknown")
    result = _check(changed, f"SELECT l.loan_no FROM {LOAN} l")
    assert result["findings"] == []


def test_a_zippers_partition_is_not_judged_but_its_window_still_is(document: dict) -> None:
    changed = _with_partition(document, HISTORY)
    result = _check(changed, f"SELECT h.loan_no FROM {HISTORY} h")
    (finding,) = _rule(result, "missing_partition_filter")
    assert {c["column"] for c in finding["catalog"]["columns"]} == {"start_date", "end_date"}


def test_a_table_with_no_time_role_is_not_judged(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l")
    assert _rule(result, "missing_partition_filter") == []


def test_a_zipper_read_with_no_window_predicate_is_a_warning(document: dict) -> None:
    result = _check(document, f"SELECT h.loan_no, h.loan_status FROM {HISTORY} h")
    (finding,) = _rule(result, "missing_partition_filter")
    assert finding["table"] == HISTORY
    assert {c["column"] for c in finding["catalog"]["columns"]} == {"start_date", "end_date"}


def test_a_zipper_read_pinned_on_one_window_end_is_silent(document: dict) -> None:
    result = _check(
        document, f"SELECT h.loan_no FROM {HISTORY} h WHERE h.end_date = '9999-12-31'"
    )
    assert _rule(result, "missing_partition_filter") == []


# ---------------------------------------- rule 5: fan_out_unaggregated


FAN_OUT = (
    f"SELECT SUM(l.principal_amt) FROM {LOAN} l JOIN {REPAYMENT} r ON l.loan_no = r.loan_no"
)


def test_summing_the_one_side_of_a_one_to_many_join_is_a_warning(document: dict) -> None:
    result = _check(document, FAN_OUT)
    (finding,) = _rule(result, "fan_out_unaggregated")
    assert finding["severity"] == "warning"
    assert finding["table"] == LOAN
    assert finding["column"] == "principal_amt"
    assert finding["catalog"]["many_side"] == {
        "table": REPAYMENT, "alias": "r", "grain": ["repay_txn_no"], "join_columns": ["loan_no"],
    }


def test_a_fact_summed_over_a_dimension_whose_grain_the_join_leaves_open_is_a_warning(
    document: dict,
) -> None:
    # the repayment's own grain is not covered either; only the other side decides
    result = _check(
        document,
        f"SELECT SUM(r.repay_amt) FROM {REPAYMENT} r JOIN {HISTORY} h ON r.loan_no = h.loan_no",
    )
    (finding,) = _rule(result, "fan_out_unaggregated")
    assert (finding["table"], finding["column"]) == (REPAYMENT, "repay_amt")
    assert finding["catalog"]["many_side"]["table"] == HISTORY
    assert finding["catalog"]["many_side"]["grain"] == ["loan_no", "start_date"]


def test_the_same_fact_with_the_dimension_pinned_to_one_version_is_silent(
    document: dict,
) -> None:
    result = _check(
        document,
        f"SELECT SUM(r.repay_amt) FROM {REPAYMENT} r JOIN {HISTORY} h ON r.loan_no = h.loan_no "
        "AND h.end_date = '9999-12-31'",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_one_to_one_join_stays_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(l.principal_amt) FROM {LOAN} l JOIN {LOAN} o ON l.loan_no = o.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_counting_a_column_of_the_one_side_is_a_warning_too(document: dict) -> None:
    result = _check(
        document,
        f"SELECT COUNT(l.loan_no) FROM {LOAN} l JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert len(_rule(result, "fan_out_unaggregated")) == 1


def test_summing_the_many_side_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(r.repay_amt) FROM {LOAN} l JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_distinct_count_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT COUNT(DISTINCT l.loan_no) FROM {LOAN} l "
        f"JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_many_side_reduced_in_a_subquery_first_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(l.principal_amt) FROM {LOAN} l JOIN "
        f"(SELECT loan_no, SUM(repay_amt) AS paid FROM {REPAYMENT} GROUP BY loan_no) r "
        "ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_grouping_by_the_many_sides_grain_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT r.repay_txn_no, SUM(l.principal_amt) FROM {LOAN} l "
        f"JOIN {REPAYMENT} r ON l.loan_no = r.loan_no GROUP BY r.repay_txn_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_many_side_pinned_on_the_rest_of_its_grain_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(l.principal_amt) FROM {LOAN} l JOIN {HISTORY} h ON l.loan_no = h.loan_no "
        "WHERE h.end_date = '9999-12-31'",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_window_sum_is_not_an_aggregation(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(l.principal_amt) OVER (PARTITION BY l.loan_no) FROM {LOAN} l "
        f"JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


def test_a_semi_join_does_not_fan_out(document: dict) -> None:
    result = _check(
        document,
        f"SELECT SUM(l.principal_amt) FROM {LOAN} l "
        f"LEFT SEMI JOIN {REPAYMENT} r ON l.loan_no = r.loan_no",
    )
    assert _rule(result, "fan_out_unaggregated") == []


# ------------------------------------------- rule 6: code_value_unknown


def test_a_literal_outside_the_code_set_is_a_warning(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status = '5'")
    (finding,) = _rule(result, "code_value_unknown")
    assert finding["severity"] == "warning"
    assert (finding["table"], finding["column"], finding["value"]) == (LOAN, "loan_status", "5")
    assert [v["value"] for v in finding["catalog"]["values"]] == ["1", "2", "3", "9"]


def test_a_literal_in_the_code_set_is_silent(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status = '2' OR l.loan_status IN (1, '3')",
    )
    assert _rule(result, "code_value_unknown") == []


def test_only_the_unknown_members_of_an_in_list_are_reported(document: dict) -> None:
    result = _check(
        document, f"SELECT c.customer_id FROM {CUSTOMER} c WHERE c.gender_cd IN ('F', 'X')"
    )
    assert [f["value"] for f in _rule(result, "code_value_unknown")] == ["X"]


def test_a_code_compared_through_a_cte_is_checked(document: dict) -> None:
    result = _check(
        document,
        f"WITH x AS (SELECT loan_no, loan_status FROM {LOAN}) "
        "SELECT x.loan_no FROM x WHERE x.loan_status = '7'",
    )
    assert [f["value"] for f in _rule(result, "code_value_unknown")] == ["7"]


def test_a_column_with_no_code_set_is_not_judged(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_no = 'L-1'")
    assert _rule(result, "code_value_unknown") == []


# ------------------------------------- rule 7: placeholder_value_compared


@pytest.mark.parametrize("condition", ["NOT IN ('待确认')", "= '待确认'", "IN (/* 待确认：结清 */ '待确认')"])
def test_the_placeholder_filler_beside_known_codes_is_a_warning_that_lists_them(
    document: dict, condition: str
) -> None:
    """The column has codes with meanings, so a condition that runs could have been written."""
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status {condition}")
    (finding,) = _rule(result, "placeholder_value_compared")
    assert finding["severity"] == "warning"
    assert (finding["table"], finding["column"]) == (LOAN, "loan_status")
    assert "排除不掉" in finding["message"] and "取不到" in finding["message"]
    assert "1=normal、2=overdue、3=settled" in finding["message"]
    # a value whose meaning nobody confirmed is no ground to choose it
    assert [v["value"] for v in finding["catalog"]["values"]] == ["1", "2", "3"]
    assert _rule(result, "code_value_unknown") == []  # the filler is not judged as a code


def test_the_placeholder_filler_with_no_known_code_stays_a_note(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_no = '待确认'")
    (finding,) = _rule(result, "placeholder_value_compared")
    assert (finding["column"], finding["severity"]) == ("loan_no", "info")
    assert "catalog" not in finding


def test_codes_with_no_confirmed_meaning_do_not_raise_the_filler_to_a_warning(document: dict) -> None:
    changed = copy.deepcopy(document)
    (codes,) = [c for c in changed["code_sets"] if c["id"] == "code:loan_status"]
    for value in codes["values"]:
        value["unconfirmed"] = True
    result = _check(changed, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status = '待确认'")
    assert [f["severity"] for f in _rule(result, "placeholder_value_compared")] == ["info"]


@pytest.mark.parametrize("basis, severity", [
    ({"basis": "dictionary", "set": "贷款 借据 状态"}, "warning"),
    ({"basis": "dimension", "table": "demo_dim.dim_state"}, "warning"),
    ({"basis": "exporter_inference"}, "info"),  # a guess nobody confirmed
])
def test_a_read_value_the_owners_dictionary_explains_is_ground_too(
    document: dict, basis: dict, severity: str
) -> None:
    changed = copy.deepcopy(document)
    changed["evidence"]["bindings"].setdefault(f"{LOAN}.loan_no", {})["value_meanings"] = [
        {"value": "K1", "meaning": "样例借据", **basis}]
    result = _check(changed, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_no = '待确认'")
    (finding,) = _rule(result, "placeholder_value_compared")
    assert finding["severity"] == severity
    assert ("K1=样例借据" in finding["message"]) is (severity == "warning")


def test_a_placeholder_followed_by_a_real_value_runs_and_is_only_the_pending_note(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01' "
        "AND l.loan_status IN (/* 待确认：哪些状态算未结清 */ '1', '2')",
    )
    assert [(f["rule"], f["severity"]) for f in result["findings"]] == [("pending_definition", "info")]
    (hole,) = result["placeholders"]
    assert (hole["table"], hole["column"]) == (LOAN, "loan_status")


def test_a_comment_placeholder_with_no_filler_is_not_this_warning(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE /* 待确认：结清 */ 1 = 1")
    assert _rule(result, "placeholder_value_compared") == []


# ------------------------------------------- rule: unreplaced_parameter


@pytest.mark.parametrize("condition, written", [
    ("l.dt = '${bizdate}'", "${bizdate}"),
    ("l.dt = '${hiveconf:bizdate}'", "${hiveconf:bizdate}"),
    ("l.dt >= '${yyyyMMdd-1}'", "${yyyyMMdd-1}"),
    ("l.dt BETWEEN '${start}' AND '2024-01-31'", "${start}"),
    ("l.dt IN ('2024-01-01', '{{ ds }}')", "{{ ds }}"),
    ("l.dt = '$[yyyymmdd-1]'", "$[yyyymmdd-1]"),
    ("l.dt = '#{day}'", "#{day}"),
    ("l.dt = '@@{yyyyMMdd}'", "@@{yyyyMMdd}"),
    ("l.dt = '%(day)s'", "%(day)s"),
    ("l.dt = '$bizdate'", "$bizdate"),
    ("l.dt = '{bizdate}'", "{bizdate}"),
    ("l.dt <> '${bizdate}'", "${bizdate}"),
    ("l.loan_no LIKE '${prefix}%'", "${prefix}%"),
])
def test_a_parameter_left_in_a_condition_is_a_warning(document: dict, condition: str, written: str) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE {condition}")
    (finding,) = _rule(result, "unreplaced_parameter")
    assert finding["severity"] == "warning"
    assert [p["value"] for p in finding["parameters"]] == [written]
    assert finding["parameters"][0]["table"] == LOAN
    # a query of one's own needs a value; a scheduled one the asker pasted is fine as it is
    assert written in finding["message"] and "换成具体值" in finding["message"]
    assert "调度" in finding["message"] and "不用改" in finding["message"]


def test_a_statement_full_of_parameters_is_one_warning(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {CUSTOMER} c ON l.customer_id = c.customer_id "
        "AND c.dt = '${bizdate}' WHERE l.dt = '${bizdate}' AND l.loan_status = '${state}'",
    )
    (finding,) = _rule(result, "unreplaced_parameter")
    assert {(p["table"], p["column"], p["value"]) for p in finding["parameters"]} == {
        (LOAN, "dt", "${bizdate}"), (CUSTOMER, "dt", "${bizdate}"), (LOAN, "loan_status", "${state}")}
    assert _rule(result, "code_value_unknown") == []  # a parameter is no code value


@pytest.mark.parametrize("condition, written", [
    # without quotes
    ("l.dt = ${bizdate}", "${bizdate}"),
    ("l.dt = ${hiveconf:bizdate}", "${hiveconf:bizdate}"),
    ("l.dt >= ${bizdate} - 1", "${bizdate}"),
    ("l.dt IN (${days})", "${days}"),
    ("l.dt = {{ ds }}", "{{ ds }}"),
    ("l.dt = @@{yyyyMMdd}", "@@{yyyyMMdd}"),
    ("l.dt = :day", ":day"),
    # inside a function
    ("l.dt = DATE_SUB('${bizdate}', 1)", "${bizdate}"),
    ("l.dt >= DATE_FORMAT(TO_DATE('${bizdate}'), 'yyyy-MM-01')", "${bizdate}"),
    ("l.dt = REPLACE(${bizdate}, '-', '')", "${bizdate}"),
    ("DATEDIFF(l.dt, '${bizdate}') < 7", "${bizdate}"),
    ("l.dt RLIKE '${pattern}'", "${pattern}"),
    ("ARRAY_CONTAINS(SPLIT('${days}', ','), l.dt)", "${days}"),
])
def test_a_parameter_without_quotes_or_in_a_function_is_found_too(
    document: dict, condition: str, written: str,
) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_no <> 'x' AND {condition}")
    (finding,) = _rule(result, "unreplaced_parameter")
    (parameter,) = finding["parameters"]
    assert (parameter["table"], parameter["column"], parameter["value"]) == (LOAN, "dt", written)
    assert written in finding["message"]


@pytest.mark.parametrize("sql", [
    "SELECT l.loan_no FROM {t} l JOIN {t} m ON l.loan_no = m.loan_no AND m.dt = ${{d}}",
    "SELECT SUM(CASE WHEN l.dt = ${{d}} THEN 1 ELSE 0 END) FROM {t} l",
    "SELECT CASE l.dt WHEN ${{d}} THEN 1 END FROM {t} l",
    "SELECT l.loan_no FROM {t} l WHERE l.dt = (SELECT MAX(m.dt) FROM {t} m WHERE m.dt <= ${{d}})",
    "SELECT l.loan_no, MAX(l.dt) FROM {t} l GROUP BY l.loan_no HAVING MAX(l.dt) < ${{d}}",
])
def test_every_kind_of_condition_is_read_for_parameters(document: dict, sql: str) -> None:
    (finding,) = _rule(_check(document, sql.format(t=LOAN)), "unreplaced_parameter")
    assert [(p["column"], p["value"]) for p in finding["parameters"]] == [("dt", "${d}")]


def test_a_parameter_compared_with_no_column_is_found(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01' OR '${{full}}' = '1'")
    (finding,) = _rule(result, "unreplaced_parameter")
    assert finding["parameters"] == [{"table": None, "column": None, "alias": None, "value": "${full}"}]
    assert "None" not in finding["message"] + render_check_sql_text(result)


@pytest.mark.parametrize("condition", [
    "l.dt = '2024-01-01'",
    "l.dt = (SELECT MAX(dt) FROM demo_dwd.dwd_lending_loan_df WHERE dt <= '2024-01-01')",
    "l.loan_no IN ('A$1', '{}', '50%', '{\"a\": 1}', '#12', '$')",
])
def test_a_plain_value_is_no_parameter(document: dict, condition: str) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE {condition}")
    assert _rule(result, "unreplaced_parameter") == []


def test_a_parameter_outside_a_condition_is_not_judged(document: dict) -> None:
    result = _check(document, f"SELECT '${{bizdate}}' AS d, l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    assert _rule(result, "unreplaced_parameter") == []


@pytest.mark.parametrize("sql", [
    "SELECT ${{d}} AS d, DATE_SUB('${{d}}', 1) AS e, l.loan_no FROM {t} l WHERE l.dt = '2024-01-01'",
    "SELECT CASE WHEN l.dt = '2024-01-01' THEN '${{d}}' ELSE ${{d}} END FROM {t} l",
    "SELECT l.loan_no FROM {t} l JOIN ${{db}}.other o ON l.loan_no = o.loan_no WHERE l.dt = '2024-01-01'",
    "SELECT l.loan_no FROM {t} l WHERE l.dt = '2024-01-01' ORDER BY COALESCE(l.loan_no, '${{d}}')",
])
def test_a_value_handed_on_or_a_table_name_is_no_condition(document: dict, sql: str) -> None:
    assert _rule(_check(document, sql.format(t=LOAN)), "unreplaced_parameter") == []


# ----------------------------------------- rule 8: partition_value_format


def _semantics(text: str) -> dict:
    return {LOAN: {"table": LOAN, "rules": [{"id": "r1", "text": text}]}}


def test_a_partition_value_in_another_shape_than_the_semantics_is_a_warning(
    partitioned: dict,
) -> None:
    result = check_sql(
        partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'"),
        semantics=_semantics("每次运行只读 dt='20240105' 的分区"),
    )
    (finding,) = _rule(result, "partition_value_format")
    assert finding["severity"] == "warning"
    assert (finding["table"], finding["column"], finding["value"]) == (LOAN, "dt", "2024-01-01")
    assert "yyyyMMdd" in finding["message"] and "20240105" in finding["message"]


def test_a_partition_value_in_the_same_shape_is_silent(partitioned: dict) -> None:
    result = check_sql(
        partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '20240101'"),
        semantics=_semantics("每次运行只读 dt='20240105' 的分区"),
    )
    assert _rule(result, "partition_value_format") == []


def test_no_semantics_or_mixed_shapes_say_nothing_about_the_format(partitioned: dict) -> None:
    facts = query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    assert _rule(check_sql(partitioned, facts), "partition_value_format") == []
    mixed = _semantics("读 dt='20240105'，也写过 dt='2024-01-06'")
    assert _rule(check_sql(partitioned, facts, semantics=mixed), "partition_value_format") == []


def _column_doc(text: str) -> dict:
    """A document that writes the partition value only as a parameter, with the format
    named in the partition column's own entry."""
    return {LOAN: {"table": LOAN, "rules": [{"id": "r1", "text": "只读 dt='${dt8_1}' 的分区"}],
                   "columns": [{"column": "dt", "meaning": "数据日期", "derivation": text}]}}


def test_the_format_named_on_the_partition_column_is_used_when_no_literal_says_it(
    partitioned: dict,
) -> None:
    semantics = _column_doc("常量 '${dt8_1}'，即调度参数 [yyyyMMdd-1D] 的批次日")
    for where in ("l.dt = '2024-01-01'", "l.dt <= '2024-01-01'", "l.dt >= '2024-01-01'",
                  "l.dt BETWEEN '2024-01-01' AND '2024-01-31'",
                  f"l.dt = (SELECT MAX(x.dt) FROM {LOAN} x WHERE x.dt <= '2024-01-01')"):
        result = check_sql(partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE {where}"),
                           semantics=semantics)
        found = _rule(result, "partition_value_format")
        assert [f["value"] for f in found][:1] == ["2024-01-01"], where
        assert "文字说明" in found[0]["message"]
    right = check_sql(partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt <= '20240101'"),
                      semantics=semantics)
    assert _rule(right, "partition_value_format") == []


def test_a_partition_value_read_in_the_data_settles_a_format_the_text_gets_wrong(
    partitioned: dict,
) -> None:
    """A profile's reading is written unquoted (「分区 dt=20240105」): it shows a real value, so
    it outranks the pattern a sentence names -- or the right query would be warned about and
    the one that reads no partition would pass."""
    semantics = _column_doc("分区列，格式 yyyy-MM-dd；实测（分区 dt=20240105）只有一个值")
    right, wrong = (
        check_sql(partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '{value}'"),
                  semantics=semantics)
        for value in ("20240101", "2024-01-01")
    )
    assert _rule(right, "partition_value_format") == []
    (finding,) = _rule(wrong, "partition_value_format")
    assert "20240105" in finding["message"] and "文字说明" not in finding["message"]


def test_a_reading_that_disagrees_with_a_literal_or_is_of_another_table_settles_nothing(
    partitioned: dict,
) -> None:
    facts = query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    for text in ("读 dt='2024-01-06'；实测 dt=20240105", "上游 src.dt=20240105", "dt=2024010512"):
        assert _rule(check_sql(partitioned, facts, semantics=_semantics(text)),
                     "partition_value_format") == [], text


def test_a_column_entry_naming_two_formats_or_a_timestamp_says_nothing(partitioned: dict) -> None:
    facts = query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'")
    for text in ("yyyyMMdd 或 yyyy-MM-dd", "格式 yyyyMMdd HH:mm:ss", "数据日期"):
        assert _rule(check_sql(partitioned, facts, semantics=_column_doc(text)),
                     "partition_value_format") == [], text


def test_range_comparisons_are_not_judged_as_code_values_or_placeholders(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status >= '5'")
    assert _rule(result, "code_value_unknown") == []
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status > '待确认'")
    assert _rule(result, "placeholder_value_compared") == []


def test_a_column_that_is_not_the_partition_is_not_judged_for_format(document: dict) -> None:
    result = check_sql(
        document, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'"),
        semantics=_semantics("每次运行只读 dt='20240105' 的分区"),
    )
    assert _rule(result, "partition_value_format") == []


def test_the_command_reads_semantics_for_the_format(tmp_path: Path, capsys) -> None:
    document = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    (rep,) = [r for r in document["representations"] if r["table"] == LOAN]
    (binding,) = [b for b in rep["bindings"] if b["column"] == "dt"]
    binding["time_role"] = "partition"
    ontology = tmp_path / "ontology.json"
    ontology.write_text(json.dumps(document), encoding="utf-8")
    sql = tmp_path / "q.sql"
    sql.write_text(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'", encoding="utf-8")
    semantics = tmp_path / "docs"
    semantics.mkdir()
    (semantics / f"{LOAN}.json").write_text(json.dumps(
        {"doc_format": "table-semantics/1", "table": LOAN,
         "rules": [{"id": "r1", "text": "只读 dt='20240105'"}]}), encoding="utf-8")
    code = main(["catalog", "check-sql", str(ontology), str(sql), "--json",
                 "--semantics", str(semantics)])
    result = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in result["findings"] if f["rule"] == "partition_value_format"] \
        == ["partition_value_format"], result
    assert code == 1


# ---------------------------------------------------- statements and text


def test_each_statement_is_checked_and_named(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l;\nSELECT l.loan_amount FROM {LOAN} l;",
    )
    (finding,) = _rule(result, "unknown_column")
    assert finding["statement"] == 2


def test_the_text_names_each_finding_in_chinese(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_amount FROM {LOAN} l WHERE l.loan_status = '5'")
    text = render_check_sql_text(result)
    assert "错误" in text and "警告" in text
    assert "loan_amount" in text and "'5'" in text


def test_the_text_says_when_nothing_was_found(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l")
    assert "没有发现问题" in render_check_sql_text(result)


# ---------------------------------------------------------------- command


def test_the_command_exits_0_when_the_query_is_clean(tmp_path: Path, capsys) -> None:
    sql = tmp_path / "q.sql"
    sql.write_text(f"SELECT l.loan_no FROM {LOAN} l", encoding="utf-8")
    assert main(["catalog", "check-sql", str(ONTOLOGY), str(sql)]) == 0
    assert "没有发现问题" in capsys.readouterr().out


def test_the_command_exits_0_when_findings_are_only_info(tmp_path: Path, capsys) -> None:
    sql = tmp_path / "q.sql"
    sql.write_text("SELECT x.a FROM demo_ods.ods_unknown_df x", encoding="utf-8")
    assert main(["catalog", "check-sql", str(ONTOLOGY), str(sql), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [f["rule"] for f in result["findings"]] == ["table_not_in_catalog"]


def test_the_command_exits_1_on_findings_and_reads_stdin(monkeypatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(f"SELECT l.loan_amount FROM {LOAN} l"))
    assert main(["catalog", "check-sql", str(ONTOLOGY), "-", "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["doc_format"] == "catalog-sql-check/1"
    assert [f["rule"] for f in result["findings"]] == ["unknown_column"]


def test_the_command_exits_2_for_sql_that_does_not_parse(tmp_path: Path, capsys) -> None:
    sql = tmp_path / "q.sql"
    sql.write_text("SELECT FROM WHERE (", encoding="utf-8")
    assert main(["catalog", "check-sql", str(ONTOLOGY), str(sql)]) == 2
    assert "check-sql" in capsys.readouterr().err


def test_the_command_exits_2_for_a_file_that_is_not_there(tmp_path: Path, capsys) -> None:
    assert main(["catalog", "check-sql", str(ONTOLOGY), str(tmp_path / "none.sql")]) == 2
    assert "none.sql" in capsys.readouterr().err


# ------------------------------------------------------------ placeholders
#
# A definition the catalog does not give is written as a comment ``/* 待确认：<what> */``
# beside a neutral predicate or value. check-sql lists each one, never as a blocking
# finding, and ties it to a column only when it sits right after ``<column> =`` (or another
# comparison, or ``<column> IN (``).


def _placeholders(sql: str) -> list[dict]:
    return [p for s in query_facts(sql) for p in s["placeholders"]]


def test_a_placeholder_beside_a_neutral_predicate_is_listed_with_no_column(
    document: dict,
) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01' AND /* 待确认：结清的判定 */ 1 = 1",
    )
    assert result["placeholders"] == [
        {"statement": 1, "text": "结清的判定", "written": None, "table": None, "column": None}
    ]
    (finding,) = _rule(result, "pending_definition")
    assert finding["severity"] == "info"
    assert finding["statement"] == 1
    assert finding["text"] == "结清的判定"
    assert "结清的判定" in finding["message"]


def test_the_marker_takes_either_colon_and_a_line_comment(document: dict) -> None:
    found = _placeholders(
        f"SELECT l.loan_no -- 待确认: 一行算不算一笔\n"
        f"FROM {LOAN} l WHERE /* 待确认：哪些状态算正常 */ 1 = 1"
    )
    assert [p["text"] for p in found] == ["一行算不算一笔", "哪些状态算正常"]


def test_comments_without_the_marker_and_marker_text_in_strings_are_not_placeholders() -> None:
    found = _placeholders(
        f"SELECT '待确认：不是注释' AS a, l.loan_no -- 近30天，是否含今天待确认\n"
        f"FROM {LOAN} l /* 待确认 没有冒号 */ WHERE l.dt = '1'"
    )
    assert found == []


def test_a_placeholder_right_after_a_comparison_is_tied_to_that_column(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l WHERE l.loan_status = /* 待确认：哪个码算结清 */ '1'"
        f" OR l.loan_status IN (/* 待确认：哪些码算逾期 */ '2')",
    )
    assert [(p["text"], p["written"], p["table"], p["column"]) for p in result["placeholders"]] == [
        ("哪个码算结清", "l.loan_status", LOAN, "loan_status"),
        ("哪些码算逾期", "l.loan_status", LOAN, "loan_status"),
    ]


def test_a_placeholder_through_a_subquery_reaches_the_physical_column(document: dict) -> None:
    result = _check(
        document,
        f"SELECT s.st FROM (SELECT loan_status AS st FROM {LOAN}) s"
        f" WHERE s.st = /* 待确认：哪个码算结清 */ '1'",
    )
    (placeholder,) = result["placeholders"]
    assert (placeholder["written"], placeholder["table"], placeholder["column"]) == (
        "s.st", LOAN, "loan_status",
    )


def test_a_placeholder_not_right_after_a_comparison_is_not_tied_to_a_column() -> None:
    found = _placeholders(
        f"SELECT l.loan_no FROM {LOAN} l WHERE /* 待确认：甲 */ l.loan_status = '1'"
        f" AND l.dt = '1' /* 待确认：乙 */ AND l.principal_amt + 1 = /* 待确认：丙 */ 2"
    )
    assert [(p["text"], p["written"], p["targets"]) for p in found] == [
        ("甲", None, []), ("乙", None, []), ("丙", None, []),
    ]


def test_a_bare_column_of_two_sources_is_written_but_not_attributed(document: dict) -> None:
    result = _check(
        document,
        f"SELECT l.loan_no FROM {LOAN} l JOIN {CUSTOMER} c ON l.customer_id = c.customer_id"
        f" WHERE gender_cd = /* 待确认：未知性别怎么算 */ 'U'",
    )
    (placeholder,) = result["placeholders"]
    assert (placeholder["written"], placeholder["table"], placeholder["column"]) == (
        "gender_cd", None, None,
    )


def test_placeholders_belong_to_the_statement_they_are_written_in() -> None:
    """A comment after a semicolon opens the next statement; one before it closes its own."""
    statements = query_facts(
        f"SELECT l.loan_no FROM {LOAN} l WHERE /* 待确认：甲 */ 1 = 1 /* 待确认：乙 */;\n"
        f"/* 待确认：丙 */\n"
        f"SELECT c.customer_id FROM {CUSTOMER} c WHERE /* 待确认：丁 */ 1 = 1;"
    )
    first, second = statements
    assert [p["text"] for p in first["placeholders"]] == ["甲", "乙"]
    assert [p["text"] for p in second["placeholders"]] == ["丙", "丁"]
    assert second["statement"] > first["statement"]


def test_the_text_lists_placeholders(document: dict) -> None:
    result = _check(document, f"SELECT l.loan_no FROM {LOAN} l WHERE /* 待确认：结清的判定 */ 1 = 1")
    text = render_check_sql_text(result)
    assert "pending_definition" in text and "结清的判定" in text


def test_the_command_exits_0_when_the_only_findings_are_placeholders(
    tmp_path: Path, capsys,
) -> None:
    sql = tmp_path / "q.sql"
    sql.write_text(
        f"SELECT l.loan_no FROM {LOAN} l WHERE /* 待确认：结清的判定 */ 1 = 1", encoding="utf-8"
    )
    assert main(["catalog", "check-sql", str(ONTOLOGY), str(sql), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [p["text"] for p in result["placeholders"]] == ["结清的判定"]


def test_the_format_said_where_the_document_explains_the_partition_is_used(partitioned: dict) -> None:
    semantics = {LOAN: {"table": LOAN, "rules": [{"id": "r1", "text": (
        "dt 的等值条件是调度参数 ${dt8_1}（参数表定义 [yyyyMMdd-1D]）。create_time 是 yyyy-MM-dd HH:mm:ss；"
        "open_date 是 yyyy-MM-dd")}]}}
    result = check_sql(partitioned, query_facts(f"SELECT l.loan_no FROM {LOAN} l WHERE l.dt = '2024-01-01'"),
                       semantics=semantics)
    assert [f["value"] for f in _rule(result, "partition_value_format")] == ["2024-01-01"]


def test_a_reference_in_a_case_when_condition_says_so_and_others_do_not() -> None:
    [statement] = query_facts(
        "SELECT SUM(CASE WHEN t.st = 'A' THEN t.amt ELSE 0 END), IF(t.org = 'x', 1, 0) FROM d.t t")
    refs = {(ref["column"], ref.get("condition", False)) for ref in statement["scopes"][0]["refs"]}
    assert refs == {("st", True), ("amt", False), ("org", True)}
