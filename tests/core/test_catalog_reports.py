"""``reports``: registering which rows of a report may be added up, and ``check-sql`` using it.

The demo catalog plus one fictional weekly report. Its ``org_name`` column mixes the lending
organisations (they come and go), one organisation counted twice in a special row, and two
totals; its ``data_type`` column repeats the whole report by organisation and by product.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from tests.core.catalog_demo import copy_demo, write_file

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.build import ontology_findings
from scope_lineage.catalog.merge import merge_fragments
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_sql_check import check_sql
from scope_lineage.scope.query_facts import query_facts

WEEKLY = "demo_ads.ads_lending_weekly"
METRICS = {"metrics": [{
    "id": "metric:disbursed", "name": "disbursed amount", "on": "concept:loan",
    "measure": "attr:loan.principal", "aggregation": "sum",
}]}
REPORT = {
    "table": "demo_ads.ADS_lending_weekly",
    "time": {"column": "week_dt", "kind": "snapshot"},
    "table_status": "active",
    "views": [
        {
            "name": "by organisation",
            "fix": {"data_type": "org"},
            "dimensions": [{"column": "org_name", "concept": "concept:borrower", "level": 1}],
            "additive_rows": [
                {"name": "organisations", "column": "org_name", "values": ["North (own)"], "rest": True},
            ],
            "other_rows": [
                {"column": "org_name", "values": ["Total", "Total excl. pilots"], "covers": "organisations"},
                {"column": "org_name", "values": ["North (shared)"], "overlaps": ["South"]},
            ],
        },
        {
            "fix": {"data_type": "product"},
            "additive_rows": [{"name": "products", "column": "prod_name", "values": ["cash", "card"]}],
            "other_rows": [{"column": "prod_name", "values": [None], "covers": "products"}],
        },
    ],
    "measures": [
        {"column": "q1_amt", "metric": "metric:disbursed", "slice": {"period": "Q1 of this year"}, "unit": "CNY"},
        {"column": "q1_rate", "unmapped": "a ratio the catalog defines no metric for"},
    ],
    "source": "sql",
}


def _catalog(tmp_path: Path, report: dict = REPORT):
    root = copy_demo(tmp_path)
    write_file(root / "metrics.yaml", METRICS)
    write_file(root / "reports" / "lending.yaml", {"reports": [report]})
    return load_catalog(root)


@pytest.fixture(scope="module")
def document(tmp_path_factory) -> dict:
    return build_ontology(_catalog(tmp_path_factory.mktemp("reports")))


def _changed(change) -> dict:
    report = copy.deepcopy(REPORT)
    change(report)
    return report


def _errors(tmp_path: Path, change) -> list[tuple]:
    return [(e.rule, e.at) for e in validate_catalog(_catalog(tmp_path, _changed(change))).errors]


# ---------------------------------------------------------------- the format


def test_a_report_is_changed_through_the_ledger_and_keeps_its_metric(tmp_path: Path, capsys) -> None:
    from .changes_demo import add, apply, make_run, remove, undo, update

    run = make_run(tmp_path)
    write_file(run / "merged" / "metrics.yaml", METRICS)
    target = {"kind": "report", "table": "demo_ads.ads_lending_weekly"}

    def reports() -> list[dict]:
        return [item for _file, item in load_catalog(run / "merged").records("reports")]

    assert apply(run, add(target, {**REPORT, "table": target["table"]})) == 0
    assert apply(run, update({**target, "table": "DEMO_ADS.ADS_LENDING_WEEKLY"}, "name", value="Weekly lending")) == 0
    assert reports()[0]["name"] == "Weekly lending" and reports()[0]["status"] == "confirmed"
    capsys.readouterr()
    assert apply(run, remove({"kind": "metric", "id": "metric:disbursed"})) == 1
    assert "ads_lending_weekly" in capsys.readouterr().err
    assert undo(run, 2) == 0
    assert "name" not in reports()[0]


def test_a_report_is_built_with_lower_case_table_and_text_values(document: dict) -> None:
    (report,) = document["reports"]
    assert report["table"] == WEEKLY
    assert document["counts"]["reports"] == 1
    assert report["status"] == "drafted" and report["measures"][0]["source"] == "sql"
    assert report["views"][0]["dimensions"][0]["level"] == "1"
    assert report["views"][1]["dimensions"] == []
    assert report["views"][1]["other_rows"][0]["values"] == [None]
    assert ontology_findings(document) == []


def test_a_catalog_without_reports_builds_the_document_it_always_built(tmp_path: Path) -> None:
    built = build_ontology(load_catalog(copy_demo(tmp_path)))
    assert "reports" not in built and "reports" not in built["counts"]


@pytest.mark.parametrize("change, rule", [
    (lambda r: r["measures"][0].update(metric="metric:none"), "report_reference"),
    (lambda r: r["measures"].append({"column": "Q1_AMT", "unmapped": "x"}), "report_measure"),
    (lambda r: r["views"][0]["dimensions"][0].update(relation="rel:none"), "report_reference"),
    (lambda r: r["views"][0]["dimensions"][0].update(ref="attr:loan.principal"), "report_reference"),
    (lambda r: r["views"][0]["other_rows"][0].update(covers="branches"), "report_rows"),
    (lambda r: r["views"][0]["other_rows"][1].update(values=["North (own)"]), "report_rows"),
    (lambda r: r["views"][1]["other_rows"][0].update(overlaps=["gold"]), "report_rows"),
    (lambda r: r["views"][1].pop("fix"), "report_views"),
    (lambda r: r["views"][1].update(fix={"data_type": "org"}), "report_views"),
    (lambda r: r["measures"][1].pop("unmapped"), "schema"),
    (lambda r: r.update(time={"kind": "snapshot"}), "schema"),
])
def test_a_broken_report_is_an_error(tmp_path: Path, change, rule: str) -> None:
    assert [found for found, _at in _errors(tmp_path, change)] == [rule]


def test_a_table_registered_twice_is_an_error(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    write_file(catalog.root / "reports" / "other.json", {"reports": [{**REPORT, "table": WEEKLY}]})
    assert [e.rule for e in validate_catalog(load_catalog(catalog.root)).errors] == ["duplicate_report"]


def test_a_column_the_representation_does_not_bind_is_a_warning(tmp_path: Path) -> None:
    report = {**REPORT, "table": "demo_dws.dws_lending_loan_summary_1d"}
    found = validate_catalog(_catalog(tmp_path, report))
    assert found.errors == []
    at = [w.at for w in found.warnings if w.rule == "report_column_unbound"]
    assert "demo_dws.dws_lending_loan_summary_1d.org_name" in at


def test_a_fragment_carries_a_report(tmp_path: Path) -> None:
    catalog = load_catalog(copy_demo(tmp_path))
    fragment = {"doc_format": "catalog-fragment/1", "group": "weekly", "reports": [REPORT]}
    result = merge_fragments(catalog, [("a.json", fragment), ("b.json", fragment)])
    assert result.ok and result.added["report"] == 1 and result.unchanged == 1
    assert result.changed == {"reports/weekly.yaml"}


# ----------------------------------------------------------------- check-sql


def _rules(document: dict, sql: str) -> list[str]:
    return [f["rule"] for f in check_sql(document, query_facts(sql))["findings"]]


BY_ORG = "r.week_dt = '20240105' AND r.data_type = 'org'"


def _sum(where: str, select: str = "SUM(r.q1_amt)", tail: str = "") -> str:
    return f"SELECT {select} FROM {WEEKLY} r WHERE {BY_ORG}{where} {tail}"


@pytest.mark.parametrize("sql", [
    _sum(" AND r.org_name NOT IN ('Total', 'Total excl. pilots', 'North (shared)')"),
    _sum(" AND r.org_name <> 'North (shared)' AND r.org_name NOT LIKE '%Total%'"),
    _sum(" AND r.org_name IN ('East', 'North (own)')"),
    _sum(" AND r.org_name = 'Total'"),
    _sum(" AND r.org_name = '${org}'"),
    _sum("", "r.org_name, SUM(r.q1_amt)", "GROUP BY r.org_name"),
    _sum("", "r.org_name, SUM(r.q1_amt)", "GROUP BY 1"),
    _sum("", "r.org_name, r.q1_amt"),
    _sum("", "MAX(r.q1_amt)"),
    _sum("", "SUM(CASE WHEN r.org_name = 'Total' THEN r.q1_amt ELSE 0 END)"),
    _sum("", "SUM(IF(r.org_name IN ('Total', 'Total excl. pilots', 'North (shared)'), 0, r.q1_amt))"),
    _sum("", "SUM(r.q1_amt) FILTER (WHERE r.org_name = 'Total')"),
    f"WITH w AS (SELECT * FROM {WEEKLY} r WHERE {BY_ORG}) SELECT SUM(q1_amt) FROM w WHERE org_name = 'Total'",
    f"SELECT SUM(t.q1_amt) FROM (SELECT org_name, q1_amt FROM {WEEKLY} r WHERE {BY_ORG}"
    " AND org_name IN ('East', 'South')) t",
    f"SELECT SUM(r.q1_amt) FROM {WEEKLY} r WHERE r.week_dt = '20240105' AND r.data_type = 'product'"
    " AND r.prod_name IS NOT NULL",
    f"SELECT SUM(r.q1_amt) FROM {WEEKLY} r WHERE r.week_dt = '20240105' AND r.data_type = 'product'"
    " AND NOT (r.prod_name = 'other')",  # NULL <> 'other' is not true: the total is left out
])
def test_rows_of_one_additive_group_are_not_reported(document: dict, sql: str) -> None:
    assert _rules(document, sql) == []


@pytest.mark.parametrize("sql", [
    _sum(""),
    _sum(" AND r.org_name <> 'Total'"),
    _sum(" AND r.org_name NOT IN ('Total', 'Total excl. pilots')"),
    _sum(" AND r.org_name IN ('East', 'Total')"),
    _sum(" AND (r.org_name = 'East' OR r.q1_rate > 1)"),
    _sum("", "AVG(r.q1_amt)"),
    _sum("", "COUNT(r.q1_amt)"),
    _sum("", "SUM(CASE WHEN r.org_name <> 'Total' THEN r.q1_amt END)"),
    f"WITH w AS (SELECT * FROM {WEEKLY} r WHERE {BY_ORG}) SELECT SUM(q1_amt) FROM w",
    f"WITH w AS (SELECT * FROM {WEEKLY} r WHERE {BY_ORG}) SELECT SUM(a.q1_amt) FROM w a"
    " JOIN w b ON a.week_dt = b.week_dt WHERE b.org_name = 'Total'",
    f"SELECT SUM(u.q1_amt) FROM (SELECT q1_amt FROM {WEEKLY} r WHERE {BY_ORG} AND org_name = 'East'"
    f" UNION ALL SELECT q1_amt FROM {WEEKLY} r WHERE {BY_ORG} AND org_name = 'Total') u",
    f"SELECT SUM(r.q1_amt) FROM {WEEKLY} r LEFT JOIN demo_x.t k ON k.a = r.week_dt AND r.org_name = 'East'"
    f" WHERE {BY_ORG}",
    f"SELECT SUM(r.q1_amt) FROM {WEEKLY} r WHERE r.week_dt = '20240105' AND r.data_type = 'product'",
])
def test_rows_that_repeat_each_other_are_reported(document: dict, sql: str) -> None:
    assert "report_rows_overlap" in _rules(document, sql)


def test_the_message_names_the_rows_and_a_condition_that_passes(document: dict) -> None:
    result = check_sql(document, query_facts(_sum(" AND r.org_name <> 'Total'", "SUM(r.q1_amt), SUM(r.q1_rate)")))
    (finding,) = result["findings"]
    assert finding["severity"] == "warning" and finding["added"] == ["SUM(r.q1_amt)", "SUM(r.q1_rate)"]
    assert finding["catalog"]["outside"] == ["Total excl. pilots", "North (shared)"]
    assert "「North (shared)」（与 「South」 重复计算）" in finding["message"]
    (group,) = finding["catalog"]["additive_rows"]
    assert group["condition"] in finding["message"]
    assert _rules(document, _sum(f" AND r.{group['condition']}")) == []


@pytest.mark.parametrize("sql", [
    _sum(" AND SUBSTR(r.org_name, 1, 1) = 'E'"),
    _sum(" AND r.org_name IN (SELECT o.name FROM demo_x.org o)"),
    f"SELECT SUM(r.q1_amt) FROM {WEEKLY} r JOIN demo_x.org o ON o.name = r.org_name WHERE {BY_ORG}",
    _sum("", "SUBSTR(r.org_name, 1, 1), SUM(r.q1_amt)", "GROUP BY SUBSTR(r.org_name, 1, 1)"),
])
def test_a_condition_the_check_cannot_read_is_only_an_info(document: dict, sql: str) -> None:
    rules = [r for r in _rules(document, sql) if r.startswith("report_")]
    assert rules == ["report_rows_unchecked"]


def test_layouts_must_be_pinned_before_anything_is_added(document: dict) -> None:
    dated = f"SELECT {{}} FROM {WEEKLY} r WHERE r.week_dt = '20240105' {{}}"
    assert _rules(document, dated.format("SUM(r.q1_amt)", "AND r.org_name = 'Total'")) == ["report_view_not_fixed"]
    assert _rules(document, dated.format("SUM(r.q1_amt)", "AND r.data_type IN ('org', 'product')")) == [
        "report_view_not_fixed"]
    grouped = dated.format("r.data_type, SUM(r.q1_amt)", "AND r.org_name = 'Total' GROUP BY r.data_type")
    # each layout is its own figure now; in the product one the condition leaves the product rows mixed
    assert _rules(document, grouped) == ["report_rows_overlap"]


def test_a_table_known_only_as_a_report_is_in_the_catalog_and_read_one_period_at_a_time(
    document: dict,
) -> None:
    result = check_sql(document, query_facts(f"SELECT r.q1_amt FROM {WEEKLY} r"))
    assert result["tables"][0]["in_catalog"] is True
    assert [f["rule"] for f in result["findings"]] == ["missing_partition_filter"]


# ------------------------------------------------------------------- context


def test_a_metric_names_the_report_columns_that_hold_it(document: dict) -> None:
    pack = context_pack(document, {}, concepts=["concept:loan"])
    (metric,) = pack["concepts"][0]["metrics"]
    assert metric["reports"] == [
        {"column": f"{WEEKLY}.q1_amt", "slice": {"period": "Q1 of this year"}, "unit": "CNY"}]
    assert f"{WEEKLY}.q1_amt（Q1 of this year；单位 CNY）" in render_context_text(pack)


def test_a_table_pack_says_which_rows_add_up(tmp_path: Path) -> None:
    table = "demo_dws.dws_lending_loan_summary_1d"
    built = build_ontology(_catalog(tmp_path, {**REPORT, "table": table}))
    text = render_context_text(context_pack(built, {}, tables=[table]))
    assert ("可以相加的行「organisations」：org_name NOT IN "
            "('Total', 'Total excl. pilots', 'North (shared)')") in text
    assert "必须先固定 data_type = 'org'" in text
    json.dumps(built)


def test_a_simple_case_fixes_the_view_like_a_searched_one(document: dict) -> None:
    where = f"FROM {WEEKLY} WHERE week_dt = '20240105' AND org_name = 'Total'"
    simple = f"SELECT SUM(CASE data_type WHEN 'org' THEN q1_amt END) {where}"
    searched = f"SELECT SUM(CASE WHEN data_type = 'org' THEN q1_amt END) {where}"
    assert _rules(document, simple) == _rules(document, searched) == []


def test_subtotal_rows_are_not_grouped_by_the_row_column(document: dict) -> None:
    sql = (f"SELECT org_name, SUM(q1_amt) FROM {WEEKLY} WHERE week_dt = '20240105' AND data_type = 'org' "
           "GROUP BY org_name")
    assert _rules(document, sql) == []
    assert _rules(document, f"{sql} WITH ROLLUP") == ["report_rows_unchecked"]
