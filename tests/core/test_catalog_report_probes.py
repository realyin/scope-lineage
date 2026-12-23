"""``catalog probes`` on reports: ``report_rows`` and ``report_total``. The generated Spark SQL
is run on made-up rows; a correct report passes, and a wrong ``covers`` and a row name the data
does not have are each caught."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import sqlglot

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.build import ontology_findings
from scope_lineage.catalog.probes import TableFacts, generate, resolve
from scope_lineage.catalog.structure import schema_findings
from scope_lineage.cli import main
from scope_lineage.cli_catalog_probes import static_failures
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_pages import render_catalog_pages
from scope_lineage.semantics.probes import Sensitive

from .catalog_demo import copy_demo, write_file
from .probe_catalog import run

TABLE = "demo_ads.ads_lending_weekly"
DATES = {"week_dt": "week_dt"}
DAY = "20240105"
TYPES = {"week_dt": "string", "data_type": "string", "org_name": "string", "prod_name": "string",
         "q1_amt": "decimal(18,2)", "loan_cnt": "bigint", "q1_rate": "double"}
FACTS = {TABLE: TableFacts(TYPES, frozenset({"week_dt"}))}
METRICS = {"metrics": [
    {"id": "metric:disbursed", "name": "disbursed amount", "on": "concept:loan",
     "measure": "attr:loan.principal", "aggregation": "sum"},
    {"id": "metric:loans", "name": "loans", "on": "concept:loan", "aggregation": "count"},
    {"id": "metric:largest", "name": "largest loan", "on": "concept:loan",
     "measure": "attr:loan.principal", "aggregation": "max"},
]}
SPECIAL = '华北（"试点" 除外）'
REPORT = {
    "table": TABLE, "time": {"column": "week_dt", "kind": "snapshot"}, "table_status": "active",
    "views": [
        {"name": "by organisation", "fix": {"data_type": "org"},
         "dimensions": [{"column": "org_name"}],
         "additive_rows": [{"name": "organisations", "column": "org_name", "values": ["North"], "rest": True}],
         "other_rows": [{"column": "org_name", "values": ["Total"], "covers": "organisations"},
                        {"column": "org_name", "values": [SPECIAL], "overlaps": ["North"]}]},
        {"fix": {"data_type": "product"},
         "additive_rows": [{"name": "products", "column": "prod_name", "values": ["cash", "card"]}],
         "other_rows": [{"column": "prod_name", "values": [None], "covers": "products"}]},
    ],
    "measures": [{"column": "q1_amt", "metric": "metric:disbursed"},
                 {"column": "loan_cnt", "metric": "metric:loans"},
                 {"column": "q1_rate", "unmapped": "a ratio"}],
    "source": "sql",
}
ROWS = [
    (DAY, "org", "North", None, 10.25, 1, 0.1), (DAY, "org", "South", None, 20.5, 2, 0.2),
    (DAY, "org", "East", None, None, 3, 0.2),
    (DAY, "org", SPECIAL, None, 8, 1, 0.1), (DAY, "org", "Total", None, 30.75, 6, 0.2),
    (DAY, "product", None, "cash", 30, 4, 0.1), (DAY, "product", None, "card", 0.75, 2, 0.2),
    (DAY, "product", None, None, 30.75, 6, 0.2),
    ("20231229", "org", "Total", None, 999, 9, 0.2), ("20231229", "org", "West", None, 1, 1, 0.2),
]


def _root(tmp_path: Path, change=None) -> Path:
    report, metrics = copy.deepcopy(REPORT), copy.deepcopy(METRICS)
    if change is not None:
        change(report, metrics["metrics"])
    root = copy_demo(tmp_path)
    write_file(root / "metrics.yaml", metrics)
    write_file(root / "reports" / "lending.yaml", {"reports": [report]})
    return root


def _document(tmp_path: Path, change=None) -> dict:
    return build_ontology(load_catalog(_root(tmp_path, change)))


def _probes(document: dict, facts=None, dates=None, **options):
    options.setdefault("kinds", ("report_rows", "report_total"))
    return generate(document, facts or FACTS, dates or DATES, **options)


def _result(probe, rows) -> dict | str:
    from scope_lineage.catalog.observations import result_of

    lite = {"string": "TEXT", "bigint": "INTEGER"}
    [*answer] = run(probe.sql, {TABLE: ({c: lite.get(t, "NUMERIC") for c, t in TYPES.items()}, rows)},
                    {"${week_dt}": DAY})
    return result_of(probe.target.kind, [list(r.values()) for r in answer],
                     about=probe.target.about, columns=probe.item()["columns"])


def _run(probe, rows=ROWS) -> dict:
    result = _result(probe, rows)
    assert isinstance(result, dict), result
    return result


def _reasons(skipped) -> set:
    return {(s["kind"], s["about"].get("column"), s["reason"]) for s in skipped}


# ------------------------------------------------------------------ generation


def test_one_probe_per_view_and_per_total(tmp_path: Path) -> None:
    document = _document(tmp_path)
    probes, skipped = _probes(document)
    assert [(p.target.kind, p.target.about["column"], p.target.about.get("total", "-")) for p in probes] == [
        ("report_rows", "org_name", "-"), ("report_rows", "prod_name", "-"),
        ("report_total", "org_name", "Total"), ("report_total", "prod_name", None)]
    assert _reasons(skipped) == {("report_total", "q1_rate", "measure_unmapped")}
    for probe in probes:
        assert static_failures(probe.item(), FACTS, DATES, Sensitive(), {}) == []
        assert len(sqlglot.parse(probe.sql, read="spark")) == 1
        assert probe.sql.count("week_dt = '${week_dt}'") == probe.sql.count(f"FROM {TABLE}") == 1
        assert resolve(document, probe.target.kind, probe.target.about) == probe.target.about


@pytest.mark.parametrize("change, facts, reason", [
    (lambda r, m: r["views"][0]["other_rows"][0].update(values=["Total's"]), {},
     ("report_total", "org_name", "row_name_not_plain")),
    (lambda r, m: r["views"][0]["other_rows"][0].update(values=["${x}"]), {},
     ("report_total", "org_name", "row_name_not_plain")),
    (lambda r, m: r["views"][0].update(fix={"data_type": "o\\"}), {},
     ("report_rows", "org_name", "fix_value_not_plain")),
    (lambda r, m: r["measures"][1].update(metric="metric:largest"), {},
     ("report_total", "loan_cnt", "metric_not_additive")),
    (lambda r, m: m[1].update(additivity="non_additive"), {},
     ("report_total", "loan_cnt", "metric_not_additive")),
    (lambda r, m: r.update(table_status="deprecated"), {}, ("report_rows", None, "table_deprecated")),
    (lambda r, m: r["views"][0].update(additive_rows=[], other_rows=[]), {},
     ("report_rows", None, "view_names_no_rows")),
    (None, {"q1_amt": "double"}, ("report_total", "q1_amt", "value_types_inexact")),
    (None, {"org_name": "bigint"}, ("report_total", "org_name", "value_not_of_column_type")),
    (None, {"org_name": None}, ("report_rows", "org_name", "column_type_unknown")),
])
def test_what_cannot_be_checked_is_skipped_with_a_reason(tmp_path: Path, change, facts, reason) -> None:
    table = {TABLE: TableFacts({**TYPES, **facts}, frozenset({"week_dt"}))}
    assert reason in _reasons(_probes(_document(tmp_path, change), table)[1])


def test_only_one_period_and_partition_is_read(tmp_path: Path) -> None:
    document = _document(tmp_path)
    two = {TABLE: TableFacts({**TYPES, "src": "string"}, frozenset({"week_dt", "src"}))}
    assert {r[2] for r in _reasons(_probes(document, two)[1])} >= {"partition_not_pinned"}
    pinned = {TABLE: TableFacts(TYPES, frozenset({"week_dt", "data_type"}))}
    probes, _ = _probes(document, pinned)
    assert len(probes) == 4 and all(p.reads_all == [] for p in probes)
    loaded = {TABLE: TableFacts({**TYPES, "dt": "string"}, frozenset({"dt"}))}
    probes, skipped = _probes(document, loaded, {"dt": "dt"})
    assert probes == [] and "time_column_not_a_date_partition" in {r[2] for r in _reasons(skipped)}


def test_a_catalog_without_reports_gets_the_probes_it_always_got(tmp_path: Path, monkeypatch) -> None:
    from scope_lineage.catalog import report_probes

    from .probe_catalog import DATES as dates, V2_FACTS, built, files, v2_change

    document = built(tmp_path, files(v2_change))

    def written() -> str:
        probes, skipped = generate(document, V2_FACTS, dates)
        return json.dumps([[p.item() for p in probes], skipped], ensure_ascii=False)

    now = written()
    assert "report_" not in now
    monkeypatch.setattr(report_probes, "plan", lambda document: ([], []))
    assert written() == now


# ------------------------------------------------------------------ on rows


def test_a_correct_report_passes(tmp_path: Path) -> None:
    probes, _ = _probes(_document(tmp_path))
    by_org, by_product, org_total, product_total = map(_run, probes)
    assert by_org["complete"] and {v["value"] for v in by_org["values"]} == {
        "North", "South", "East", SPECIAL, "Total"}
    assert {v["value"] for v in by_product["values"]} == {"cash", "card", None}
    for total in (org_total, product_total):
        assert total["compared"] == 1 and [m["equal"] for m in total["measures"]] == [1, 1]


@pytest.mark.parametrize("figure, held", [(30.76, "rounding"), (30.78, "differ"), (None, "one_null")])
def test_a_total_off_by_more_than_rounding_differs(tmp_path: Path, figure, held: str) -> None:
    probe = _probes(_document(tmp_path))[0][2]
    rows = [(*r[:4], figure, *r[5:]) if r[2] == "Total" else r for r in ROWS]
    amount, count = _run(probe, rows)["measures"]
    assert amount[held] == 1 and amount["equal"] == 0 and count["equal"] == 1


def test_totals_are_compared_inside_each_value_of_the_other_dimensions(tmp_path: Path) -> None:
    def change(report, metrics):
        report["views"][0]["dimensions"].append({"column": "prod_name"})

    rows = [(DAY, "org", o, p, a, 1, 0) for o, p, a in (
        ("North", "a", 1), ("South", "a", 2), ("Total", "a", 3),
        ("North", None, 1), ("Total", None, 2),
        ("North", "b", 1), ("Total", "c", 1), ("North", "d", 1), ("Total", "d", 1), ("Total", "d", 1))]
    probes, _ = _probes(_document(tmp_path, change))
    total = _run(next(p for p in probes if p.target.kind == "report_total"), rows)
    assert [total[k] for k in ("compared", "total_only", "members_only", "total_repeated")] == [2, 1, 1, 1]
    assert (total["measures"][0]["equal"], total["measures"][0]["differ"]) == (1, 1)
    repeated = {v["value"]: v["repeated"] for v in _run(probes[0], rows)["values"]}
    assert repeated == {"Total": 1, "North": 0, "South": 0}


def test_an_unnamed_null_row_is_one_of_the_rest(tmp_path: Path) -> None:
    probe = _probes(_document(tmp_path))[0][2]
    extra = (DAY, "org", None, None, 5, 1, 0)
    assert _run(probe, [*ROWS, extra])["measures"][0]["differ"] == 1


def test_an_empty_read_proves_nothing(tmp_path: Path) -> None:
    for probe in _probes(_document(tmp_path))[0]:
        assert "nothing is proven" in _result(probe, [])


# ------------------------------------------------------------------ recorded and read


def _recorded(tmp_path: Path, change=None, rows=ROWS) -> Path:
    """The catalog with every probe generated by the command, run on ``rows`` and recorded."""
    root = _root(tmp_path, change)
    out, packets = tmp_path / "out", tmp_path / "packets"
    (packets / "p").mkdir(parents=True)
    (packets / "p" / "packet.json").write_text(json.dumps({"target": {
        "table": TABLE, "metadata_source": "schema", "columns": [
            {"name": c, "type": t, **({"partition": True} if c == "week_dt" else {})}
            for c, t in TYPES.items()]}}), encoding="utf-8")
    assert main(["catalog", "build", str(root), "--out", str(out)]) == 0
    probes = tmp_path / "probes.json"
    assert main(["catalog", "probes", "generate", str(out / "ontology.json"), "--packets", str(packets),
                 "--date-partition", "week_dt", "--table", TABLE, "--out", str(probes)]) == 0
    written = json.loads(probes.read_text(encoding="utf-8"))
    assert schema_findings("catalog-probes", written, "probes.json") == []
    results = []
    for n, item in enumerate(written["items"]):
        lite = {"string": "TEXT", "bigint": "INTEGER"}
        answer = run(item["sql"], {TABLE: ({c: lite.get(t, "NUMERIC") for c, t in TYPES.items()}, rows)},
                     {"${week_dt}": DAY})
        results.append(tmp_path / f"r{n}.json")
        results[-1].write_text(json.dumps({
            "sql_id": item["id"], "status": "ok", "run_on": "2024-01-08", "bizdate": DAY,
            "sql_executed": item["sql"].replace("${week_dt}", DAY), "columns": item["columns"],
            "rows": [[None if v is None else str(v) for v in r.values()] for r in answer],
            "note": None}, ensure_ascii=False), encoding="utf-8")
    assert main(["catalog", "probes", "record", str(root), "--probes", str(probes), "--by", "tester",
                 *map(str, results)]) == 0
    return root


def _warnings(root: Path) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for warning in validate_catalog(load_catalog(root)).warnings:
        if warning.rule.startswith(("observed_report", "observation_stale")):
            found.setdefault(warning.rule, []).append(warning.message)
    return found


def test_a_correct_report_is_recorded_without_a_warning_and_shown(tmp_path: Path) -> None:
    root = _recorded(tmp_path)
    assert _warnings(root) == {}
    document = build_ontology(load_catalog(root))
    assert ontology_findings(document) == []
    text = render_context_text(context_pack(document, {}, tables=[TABLE]))
    page = render_catalog_pages(document)["reports.md"]
    for shown in (text, page):
        assert ("实测：org_name 读到 5 个取值；点名的行都读到了"
                "（分区 week_dt=20240105，日期 2024-01-08）") in shown
        assert ("实测：org_name 为「Total」的行与「organisations」各行之和相比，q1_amt 相等；loan_cnt 相等"
                "（分区 week_dt=20240105，日期 2024-01-08）") in shown


def test_without_observations_the_report_reads_as_before(tmp_path: Path) -> None:
    document = _document(tmp_path)
    pack = context_pack(document, {}, tables=[TABLE])
    assert "observed" not in json.dumps(pack["tables"][0]["report"])
    assert "实测" not in render_context_text(pack) + render_catalog_pages(document)["reports.md"]


def test_a_wrong_covers_is_caught(tmp_path: Path) -> None:
    def change(report, metrics):  # the special row is no total
        report["views"][0]["other_rows"][1] = {
            "column": "org_name", "values": [SPECIAL], "covers": "organisations"}

    found = _warnings(_recorded(tmp_path, change))
    assert list(found) == ["observed_report_total_differs"]
    [message] = found["observed_report_total_differs"]
    assert repr(SPECIAL) in message and "q1_amt (1 of 1), loan_cnt (1 of 1)" in message


def test_a_row_name_the_data_does_not_have_and_one_not_named_are_caught(tmp_path: Path) -> None:
    def change(report, metrics):
        report["views"][1]["additive_rows"][0]["values"] = ["cash", "crad"]

    found = _warnings(_recorded(tmp_path, change))
    assert "names 'crad'" in found["observed_report_rows_missing"][0]
    assert "holds 'card'" in found["observed_report_rows_unnamed"][0]
    assert "observed_report_total_differs" in found  # the sum lacks the row


def test_a_repeated_row_is_caught(tmp_path: Path) -> None:
    found = _warnings(_recorded(tmp_path, rows=[*ROWS, ROWS[0]]))
    assert "'North' on more than one row" in found["observed_report_rows_repeated"][0]


def test_naming_a_row_keeps_the_value_list_and_ages_the_total(tmp_path: Path) -> None:
    root = _recorded(tmp_path)
    report = copy.deepcopy(REPORT)
    report["views"][0]["other_rows"][1]["values"].append("East")
    write_file(root / "reports" / "lending.yaml", {"reports": [report]})
    states = {(o["kind"], o["about"]["column"]): o["state"]
              for o in build_ontology(load_catalog(root))["observations"]}
    assert states == {("report_rows", "org_name"): "current", ("report_rows", "prod_name"): "current",
                      ("report_total", "org_name"): "stale", ("report_total", "prod_name"): "current"}
    assert len(_warnings(root)["observation_stale"]) == 1


def test_a_long_value_list_judges_no_missing_row(tmp_path: Path) -> None:
    many = [(DAY, "org", f"org {n:02}", None, 1, 1, 0) for n in range(60)]
    found = _warnings(_recorded(tmp_path, rows=[*many, *ROWS[5:8], (DAY, "org", "Total", None, 60, 60, 0)]))
    assert found == {}
