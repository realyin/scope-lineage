"""``inner_snapshot``: a partition that itself holds several copies, told apart by one more column.

The demo's loan table partitions by ``dt``. Here one ``dt`` also holds a copy of every loan per
``week_date``, so pinning ``dt`` alone still adds each loan up once a week.
"""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import pytest
import yaml
from tests.core.catalog_demo import copy_demo, write_file

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.build import ontology_findings
from scope_lineage.catalog.merge import merge_fragments
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_sql_check import check_sql, render_check_sql_text
from scope_lineage.scope.query_facts import query_facts

LOAN = "demo_dwd.dwd_lending_loan_df"
CUSTOMER = "demo_dwd.dwd_party_customer_info_df"
RULES = ("inner_snapshot_added_up", "inner_snapshot_unchecked")
FROM = f"FROM {LOAN} WHERE dt = '20240105'"
PIN = "week_date = '2024-01-05'"


def _catalog(tmp_path: Path, copies: str = "many", change=lambda rep: None) -> Path:
    root = copy_demo(tmp_path)
    path = root / "mapping" / "lending.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    (loan,) = [r for r in data["representations"] if r["table"] == LOAN]
    next(b for b in loan["bindings"] if b["column"] == "dt")["time_role"] = "partition"
    loan["bindings"].append({"column": "week_date", "to": "technical"})
    loan["inner_snapshot"] = {"column": "week_date", "copies": copies}
    change(loan)
    write_file(path, data)
    return root


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict:
    return {copies: build_ontology(load_catalog(_catalog(tmp_path_factory.mktemp(copies), copies)))
            for copies in ("many", "unknown", "one")}


@pytest.fixture(scope="module")
def document(documents: dict) -> dict:
    return documents["many"]


def _found(document: dict, sql: str) -> list[str]:
    result = check_sql(document, query_facts(sql))
    return [f["severity"] for f in result["findings"] if f["rule"] in RULES]


# ---------------------------------------------------------------- the catalog


def test_the_document_keeps_the_column_and_the_copies(document: dict) -> None:
    (loan,) = [r for r in document["representations"] if r["table"] == LOAN]
    assert loan["inner_snapshot"] == {"column": "week_date", "copies": "many"}
    assert ontology_findings(document) == []


@pytest.mark.parametrize("change, rule", [
    (lambda r: r["inner_snapshot"].update(column="week_no"), "inner_snapshot"),
    (lambda r: r["inner_snapshot"].update(column="DT"), "inner_snapshot"),
    (lambda r: r["inner_snapshot"].update(copies="several"), "schema"),
    (lambda r: r["inner_snapshot"].pop("copies"), "schema"),
])
def test_a_column_that_cannot_tell_the_copies_apart_is_an_error(tmp_path: Path, change, rule: str) -> None:
    report = validate_catalog(load_catalog(_catalog(tmp_path, change=change)))
    assert [e.rule for e in report.errors] == [rule]


def test_a_partition_column_nobody_bound_as_one_is_an_error(tmp_path: Path) -> None:
    """Without a partition column there is nothing the copies are inside of: the drafter most
    likely named the partition itself."""
    def change(rep: dict) -> None:
        next(b for b in rep["bindings"] if b["column"] == "dt").pop("time_role")

    report = validate_catalog(load_catalog(_catalog(tmp_path, change=change)))
    assert [e.rule for e in report.errors] == ["inner_snapshot"]


def test_a_fragment_carries_it_into_the_catalog(tmp_path: Path) -> None:
    root = _catalog(tmp_path)
    path = root / "mapping" / "lending.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    (loan,) = [r for r in data["representations"] if r["table"] == LOAN]
    data["representations"].remove(loan)
    write_file(path, data)
    fragment = {"doc_format": "catalog-fragment/1", "group": "loans", "representations": [loan]}
    catalog = load_catalog(root)
    assert merge_fragments(catalog, [("loans.json", fragment)]).ok
    (merged,) = [r for _file, r in catalog.records("mapping") if r["table"] == LOAN]
    assert merged["inner_snapshot"] == {"column": "week_date", "copies": "many"}


# ------------------------------------------------------------------ check-sql


@pytest.mark.parametrize("sql", [
    f"SELECT SUM(principal_amt) {FROM}",
    f"SELECT AVG(principal_amt * 2) {FROM}",
    f"SELECT COUNT(*) {FROM}",
    f"SELECT COUNT(1) {FROM}",
    f"SELECT COUNT(week_date) {FROM}",
    f"SELECT SUM(1) {FROM}",
    f"SELECT SUM(IF(loan_status = '1', 1, 0)) {FROM}",
    f"SELECT AVG(CASE WHEN loan_status = '1' THEN 1.0 ELSE 0 END) {FROM}",
    f"SELECT SUM(principal_amt) FROM (SELECT principal_amt, ROW_NUMBER() OVER (PARTITION BY loan_status "
    f"ORDER BY principal_amt) AS rn {FROM}) a WHERE rn = 1",
    f"SELECT SUM(principal_amt) {FROM} AND week_date IN ('2024-01-05', '2024-01-12')",
    f"SELECT SUM(principal_amt) {FROM} AND ({PIN} OR loan_status = '1')",
    f"SELECT SUM(principal_amt) {FROM} AND ({PIN} OR week_date = '2024-01-12')",
    f"SELECT SUM(principal_amt) {FROM} AND NOT {PIN}",
    f"SELECT SUM(x) FROM (SELECT principal_amt AS x {FROM}) a",
    f"SELECT loan_status, SUM(principal_amt) {FROM} GROUP BY loan_status",
])
def test_rows_of_several_copies_added_up_are_a_warning(document: dict, sql: str) -> None:
    assert _found(document, sql) == ["warning"]


@pytest.mark.parametrize("sql", [
    f"SELECT SUM(principal_amt) {FROM} AND week_date >= '2024-01-05'",
    f"SELECT SUM(principal_amt) {FROM} AND week_date IN (SELECT d FROM demo_tmp.days)",
    f"SELECT SUM(principal_amt) {FROM} AND week_date LIKE '2024-01%'",
    f"SELECT COUNT(DISTINCT loan_no) {FROM}",
    f"WITH a AS (SELECT * {FROM}) SELECT COUNT(*) FROM a",
    f"WITH a AS (SELECT l.* FROM {LOAN} l WHERE dt = '20240105' AND week_date >= '2024') SELECT COUNT(*) FROM a",
    f"SELECT COUNT(*) FROM (SELECT 1 AS one {FROM}) a",
    # several branches add several copies, whatever each one holds the column to
    f"SELECT SUM(CASE WHEN {PIN} THEN principal_amt WHEN loan_status = '1' THEN principal_amt END) {FROM}",
    f"SELECT SUM(IF({PIN}, principal_amt, 0) + IF(week_date = '2024-01-12', principal_amt, 0)) {FROM}",
    f"SELECT SUM(l.principal_amt) FROM {LOAN} l LEFT ANTI JOIN {CUSTOMER} c ON l.{PIN} WHERE l.dt = '20240105'",
    # the subtotal rows leave the column out of the group
    f"SELECT week_date, loan_status, SUM(principal_amt) {FROM} GROUP BY week_date, loan_status "
    f"GROUPING SETS ((week_date, loan_status), (loan_status))",
    f"SELECT week_date, loan_status, SUM(principal_amt) {FROM} GROUP BY week_date, loan_status WITH ROLLUP",
    # the latest copy of each record: right, and nothing here can prove it
    f"SELECT SUM(principal_amt) FROM (SELECT principal_amt, ROW_NUMBER() OVER (PARTITION BY loan_no "
    f"ORDER BY week_date DESC) AS rn {FROM}) a WHERE rn = 1",
    f"SELECT COUNT(*) {FROM} QUALIFY ROW_NUMBER() OVER (PARTITION BY loan_no ORDER BY week_date DESC) = 1",
    f"SELECT SUM(x) FROM (SELECT IF(loan_status = '1', principal_amt, 0) AS x {FROM}) a",
    f"SELECT SUM(x) FROM (SELECT CASE WHEN loan_status = '1' THEN principal_amt END AS x {FROM}) a",
    f"SELECT SUM(x) FROM (SELECT principal_amt * 100 AS x {FROM}) a",
    f"SELECT SUM(x) FROM (SELECT COALESCE(principal_amt, 0) AS x {FROM}) a",
    f"SELECT SUM(x) FROM (SELECT CAST(principal_amt AS DOUBLE) AS x {FROM}) a",
    f"SELECT SUM(principal_amt) FROM {LOAN} l, demo_tmp.days d WHERE l.dt = '20240105'",
    f"SELECT SUM(x) FROM (SELECT week_date, SUM(principal_amt) AS x {FROM} GROUP BY week_date) a",
    f"SELECT COUNT(*) FROM (SELECT loan_no {FROM} GROUP BY loan_no) a",
    f"SELECT SUM(x) FROM (SELECT principal_amt * 1 AS x {FROM} AND {PIN} "
    f"UNION ALL SELECT principal_amt * 1 AS x {FROM}) a",
])
def test_what_the_check_cannot_settle_is_only_a_hint(document: dict, sql: str) -> None:
    assert _found(document, sql) == ["info"]


@pytest.mark.parametrize("sql", [
    f"SELECT SUM(principal_amt) {FROM} AND {PIN}",
    f"SELECT SUM(principal_amt) {FROM} AND week_date IN ('2024-01-05')",
    f"SELECT SUM(principal_amt) {FROM} AND week_date = (SELECT MAX(week_date) {FROM})",
    f"SELECT SUM(principal_amt) {FROM} AND week_date = DATE_ADD('2024-01-04', 1)",
    f"SELECT COUNT(DISTINCT loan_no) {FROM} AND {PIN}",
    f"SELECT COUNT(*) {FROM} AND {PIN}",
    f"SELECT SUM(x) FROM (SELECT principal_amt * 1 AS x {FROM} AND {PIN}) a",
    f"SELECT SUM(a.x) FROM (SELECT week_date, principal_amt * 1 AS x {FROM}) a WHERE a.{PIN}",
    f"SELECT week_date, SUM(principal_amt), COUNT(DISTINCT loan_no), COUNT(*) {FROM} GROUP BY week_date",
    f"SELECT w, SUM(x) FROM (SELECT week_date AS w, principal_amt * 1 AS x {FROM}) a GROUP BY w",
    f"SELECT SUM(CASE week_date WHEN '2024-01-05' THEN principal_amt END) {FROM}",
    f"SELECT SUM(IF({PIN}, 1, 0)) {FROM}",
    f"SELECT SUM(principal_amt) {FROM} AND week_date <=> '2024-01-05'",
    f"SELECT week_date, loan_status, SUM(principal_amt) {FROM} GROUP BY week_date, loan_status "
    f"GROUPING SETS ((week_date, loan_status), (week_date))",
    f"SELECT COUNT(*) FROM (SELECT customer_id, week_date AS w {FROM} UNION ALL SELECT customer_id, week_date AS w "
    f"{FROM}) a JOIN (SELECT customer_id FROM {CUSTOMER} WHERE dt = '1' UNION ALL SELECT customer_id "
    f"FROM {CUSTOMER} WHERE dt = '2') b ON a.customer_id = b.customer_id WHERE a.w = '2024-01-05'",
    f"SELECT MAX(week_date) {FROM}",
    f"SELECT COUNT(DISTINCT week_date) {FROM}",
    f"SELECT COUNT(*) FROM {CUSTOMER} c LEFT SEMI JOIN {LOAN} l ON c.customer_id = l.customer_id "
    f"AND l.dt = '20240105' WHERE c.dt = '20240105'",
    f"SELECT SUM(b.x) FROM (SELECT customer_id, 1 * 1 AS x FROM {CUSTOMER} WHERE dt = '20240105') b "
    f"JOIN {LOAN} l ON b.customer_id = l.customer_id WHERE l.dt = '20240105'",
    f"SELECT loan_no, principal_amt {FROM}",
    f"SELECT SUM(IF({PIN}, principal_amt, 0)) {FROM}",
    f"WITH d AS (SELECT MAX(week_date) AS w {FROM}) SELECT COUNT(DISTINCT c.customer_id) FROM {CUSTOMER} c "
    f"CROSS JOIN d WHERE c.dt = '20240105'",
])
def test_one_copy_or_nothing_added_up_is_not_reported(document: dict, sql: str) -> None:
    assert _found(document, sql) == []


def test_a_value_taken_from_the_row_itself_picks_no_copy(document: dict) -> None:
    """``week_date = (... WHERE t.k = l.k)`` may differ from row to row."""
    sql = (f"SELECT SUM(l.principal_amt) FROM {LOAN} l WHERE l.dt = '20240105' AND l.week_date = "
           f"(SELECT MAX(t.d) FROM demo_tmp.days t WHERE t.k = l.loan_no)")
    assert _found(document, sql) == ["info"]


def test_a_chain_of_self_joined_ctes_is_walked_once_a_level(document: dict) -> None:
    ctes = [f"c0 AS (SELECT loan_no AS k {FROM})"] + [
        f"c{i} AS (SELECT x.k FROM c{i - 1} x JOIN c{i - 1} y ON x.k = y.k)" for i in range(1, 25)]
    facts = query_facts(f"WITH {', '.join(ctes)} SELECT COUNT(*) FROM c24")
    started = time.process_time()
    assert [f["rule"] for f in check_sql(document, facts)["findings"] if f["rule"] in RULES] == [
        "inner_snapshot_unchecked"]
    assert time.process_time() - started < 5


def test_a_catalog_prefix_on_the_table_changes_nothing(document: dict) -> None:
    sql = f"SELECT SUM(principal_amt) {FROM}".replace(LOAN, f"demo_lake.{LOAN}")
    assert _found(document, sql) == ["warning"]


def test_the_finding_names_the_column_and_what_was_added(document: dict) -> None:
    result = check_sql(document, query_facts(f"SELECT SUM(principal_amt), COUNT(*) {FROM}"))
    (finding,) = [f for f in result["findings"] if f["rule"] in RULES]
    assert (finding["table"], finding["column"]) == (LOAN, "week_date")
    assert finding["added"] == [f"SUM({LOAN.split('.')[1]}.principal_amt)", "COUNT(*)"]
    assert "week_date" in finding["message"] and "week_date" in render_check_sql_text(result)


def test_an_unproven_column_is_never_more_than_a_hint(documents: dict) -> None:
    assert _found(documents["unknown"], f"SELECT SUM(principal_amt) {FROM}") == ["info"]
    assert _found(documents["unknown"], f"SELECT SUM(principal_amt) {FROM} AND {PIN}") == []


def test_a_table_that_keeps_one_copy_is_not_judged(documents: dict) -> None:
    assert _found(documents["one"], f"SELECT SUM(principal_amt) {FROM}") == []


def test_the_partition_rule_still_judges_the_partition_alone(document: dict) -> None:
    result = check_sql(document, query_facts(f"SELECT SUM(principal_amt) FROM {LOAN} WHERE {PIN}"))
    assert [f["rule"] for f in result["findings"]] == ["missing_partition_filter"]


# -------------------------------------------------------------------- context


def _text(document: dict, *tables: str) -> str:
    return render_context_text(context_pack(document, None, tables=list(tables)))


def test_context_says_to_pin_the_column_before_adding_up(documents: dict) -> None:
    (line,) = [x for x in _text(documents["many"], LOAN).splitlines() if "多份快照" in x]
    assert "week_date" in line and "只取" in line
    (line,) = [x for x in _text(documents["unknown"], LOAN).splitlines() if "多份快照" in x]
    assert "week_date" in line and "可能" in line
    assert "多份快照" not in _text(documents["one"], LOAN)


def test_the_join_skeleton_pins_a_proven_column_only(documents: dict) -> None:
    pinned = "week_date = '<week_date>'"
    assert pinned in _text(documents["many"], LOAN, CUSTOMER)
    text = _text(documents["unknown"], LOAN, CUSTOMER)
    assert pinned not in text and "week_date" in text.split("```sql")[1]


def test_without_the_field_every_answer_is_what_it_was(documents: dict, tmp_path: Path) -> None:
    def change(rep: dict) -> None:
        rep.pop("inner_snapshot")

    plain = build_ontology(load_catalog(_catalog(tmp_path, change=change)))
    assert "inner_snapshot" not in json.dumps(plain)
    assert _found(plain, f"SELECT SUM(principal_amt) {FROM}") == []
    one = copy.deepcopy(documents["one"])
    for rep in one["representations"]:
        rep.pop("inner_snapshot", None)
    assert one["representations"] == plain["representations"]
    assert "inner_snapshot" not in json.dumps(context_pack(plain, None, tables=[LOAN, CUSTOMER]))
