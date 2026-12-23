"""Tables the catalog registers only as reports, everywhere the service lists tables.

The demo catalog plus one fictional weekly report that no concept is represented by.
"""

from __future__ import annotations

import copy
import json
import threading

import pytest
from service_paths import LOAN, ONTOLOGY
from test_service_http import _get
from test_service_page_js import NODE, _run

from scope_lineage.catalog.reports import normalised_report
from scope_lineage.render.catalog_view import CatalogView
from scope_lineage_service import report_tables
from scope_lineage_service.ask import choose, reasoning
from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.steps import _Catalog
from scope_lineage_service.graph import catalog_graph
from scope_lineage_service.http_server import make_server
from scope_lineage_service.owners import catalog_tables
from scope_lineage_service.question_queue import Facts
from scope_lineage_service.state import CatalogState

WEEKLY = "demo_ads.ads_lending_weekly"
METRIC = {"id": "metric:disbursed", "name": "disbursed amount", "on": "concept:loan",
          "measure": "attr:loan.principal", "aggregation": "sum", "dimensions": [], "constraints": [],
          "status": "drafted", "source": "sql", "evidence": []}
REPORT = {
    "table": "demo_ads.ADS_lending_weekly", "name": "Weekly lending",
    "time": {"column": "week_dt", "kind": "snapshot"}, "table_status": "active",
    "views": [{
        "fix": {"data_type": "org"},
        "dimensions": [{"column": "org_name", "concept": "concept:borrower"}],
        "additive_rows": [{"name": "organisations", "column": "org_name", "values": ["North"], "rest": True}],
        "other_rows": [{"column": "org_name", "values": ["Total"], "covers": "organisations"}],
    }],
    "measures": [
        {"column": "q1_amt", "metric": "metric:disbursed", "slice": {"period": "Q1"}, "unit": "CNY"},
        {"column": "year_amt", "metric": "metric:disbursed", "unit": "CNY"},
        {"column": "q1_rate", "unmapped": "no such metric"},
    ],
    "status": "drafted", "source": "sql",
}


def _document() -> dict:
    document = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    document["metrics"] = [*(document.get("metrics") or []), METRIC]
    document["reports"] = [normalised_report(REPORT)]
    document["counts"]["reports"] = 1
    return document


@pytest.fixture
def state(inputs) -> CatalogState:
    inputs["ontology"].write_text(json.dumps(_document(), ensure_ascii=False), encoding="utf-8")
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]))


@pytest.fixture
def server(state):
    httpd = make_server(state, port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _json(server, path, **params):
    status, _, body = _get(server, path, **params)
    assert status == 200, body
    return json.loads(body)


# ------------------------------------------------------------------ the list and the counts


def test_the_table_list_and_count_have_the_report(server) -> None:
    page = _json(server, "/api/list", kind="tables", facets=1, limit=200)
    row = next(item for item in page["items"] if item["table"] == WEEKLY)
    counts = _json(server, "/api/browse")["counts"]

    assert (row["kind"], row["concept"], row["about"], row["columns"]) == ("report", None, "Weekly lending", 6)
    assert page["facets"]["table_kind"]["report"] == 1
    assert page["total"] == len(page["items"]) == counts["representations"] + counts["report_tables"]
    assert [item["table"] for item in page["items"]] == sorted(item["table"] for item in page["items"])


def test_filters_sorts_and_pages_cover_the_report(server) -> None:
    def tables(**params) -> list[str]:
        return [item["table"] for item in _json(server, "/api/list", kind="tables", **params)["items"]]

    every = tables(limit=200)
    assert tables(table_kind="report") == [WEEKLY] == tables(text="weekly")
    assert WEEKLY not in tables(table_kind="core") and WEEKLY not in tables(concept="concept:loan")
    assert WEEKLY not in tables(domain="domain:lending")
    assert tables(sort="-measures", limit=200)[-1] == WEEKLY
    assert tables(sort="-table", limit=200) == every[::-1]
    assert [table for at in range(len(every)) for table in tables(offset=at, limit=1)] == every
    assert _get(server, "/api/list", kind="tables", table_kind="nothing")[0] == 400
    assert _get(server, "/api/list", kind="tables", sort="nothing")[0] == 400


def test_the_merged_list_is_the_cores_own_when_there_is_nothing_to_add(state) -> None:
    document = _document()
    del document["reports"], document["counts"]["reports"]
    semantics = state.inputs().semantics
    from scope_lineage.render.catalog_browse import browse_list

    for request in ({}, {"facets": True, "sort": "-open", "limit": 2, "offset": 1},
                    {"filters": {"table_kind": ["core"]}, "domain": "domain:lending", "facets": True},
                    {"sort": "-measures"}, {"concept": "concept:loan", "text": "loan"}):
        want = browse_list(document, "tables", semantics=semantics, **request)
        got = report_tables.browse_tables(document, semantics, **request)
        assert json.dumps(got) == json.dumps(want)


def test_a_catalog_without_reports_keeps_its_answers(inputs) -> None:
    document = json.loads(inputs["ontology"].read_text(encoding="utf-8"))
    state = CatalogState(str(inputs["ontology"]))
    assert state.browse_index().result["counts"] == document["counts"]
    assert all("reports" not in node for node in catalog_graph(document)["nodes"])


def test_an_owner_of_a_report_is_not_unknown(state, inputs) -> None:
    assert {WEEKLY, LOAN} <= catalog_tables(inputs["ontology"])


# ------------------------------------------------------------------ concepts and questions


def test_a_concept_knows_the_reports_about_it(server) -> None:
    nodes = {node["id"]: node["reports"] for node in _json(server, "/api/graph")["nodes"]}
    assert nodes["concept:loan"] == [{"table": WEEKLY, "name": "Weekly lending", "metrics": 1, "breaks_down": False}]
    assert nodes["concept:borrower"][0]["breaks_down"] and nodes["concept:borrower"][0]["metrics"] == 0
    assert nodes["concept:customer"] == []


def test_a_question_on_a_reports_column_counts_the_metric_it_holds() -> None:
    facts = Facts(_document())
    item = {"table": WEEKLY, "about": ["q1_amt"], "columns": []}
    assert facts.about_kind(item) == "column"
    assert facts.impact(item) == {"metrics": 1, "downstream": 0, "key": 0}


# ------------------------------------------------------------------ asking


def test_a_metric_sits_on_the_report_columns_that_hold_it(state) -> None:
    held = {f"{WEEKLY}.q1_amt", f"{WEEKLY}.year_amt"}
    assert held <= set(_Catalog(state).objects["metric:disbursed"]["columns"])
    refs = choose.ref_columns(CatalogView(_document()), "metric:disbursed")
    assert held <= {".".join(ref) for ref in refs}
    assert any(table != WEEKLY for table, _ in refs)


def test_a_report_has_a_name_and_a_time_but_no_grain(state) -> None:
    catalog = _Catalog(state)
    catalog.docs[WEEKLY] = {"table": WEEKLY, "summary": {"row": {"text": "one row a loan", "unique": "yes"}}}
    facts = catalog.facts(WEEKLY)
    assert catalog.label(WEEKLY) == "Weekly lending"
    assert (facts["row"], facts["unique"]) == ("登记为报表，没有粒度", None) and facts["time"].startswith("快照")


def test_two_columns_of_one_metric_do_not_read_the_same() -> None:
    catalog = reasoning.Catalog(_document(), None)
    names = [catalog.NAME[catalog.BIND[(WEEKLY, column)]] for column in ("q1_amt", "year_amt")]
    assert names == ["disbursed amount（Q1）", "disbursed amount"]
    assert catalog.TL[WEEKLY] == "Weekly lending" and WEEKLY not in catalog.GRAIN


def test_the_fake_model_can_answer_from_a_report(state) -> None:
    plan = FakeModel(state)._plan("ads_lending_weekly")
    assert plan["table"] == WEEKLY and plan["columns"] == ["q1_amt", "year_amt"]


def test_a_represented_table_that_is_also_a_report_is_listed_once() -> None:
    document = _document()
    both = copy.deepcopy(document["reports"][0]) | {"table": LOAN}
    document["reports"].append(both)
    assert [report["table"] for report in report_tables.report_only(document)] == [WEEKLY]
    listed = [row["table"] for row in report_tables.browse_tables(document, limit=200)["items"]]
    assert listed.count(LOAN) == 1


# ------------------------------------------------------------------ the page

pytestmark_js = pytest.mark.skipif(NODE is None, reason="needs Node.js")


@pytestmark_js
def test_the_page_words_a_report() -> None:
    got = _run(
        "globalThis.window = { location: { hash: '' }, addEventListener() {} };\n"
        "const s = await import('STATIC/views/shared.js');\n"
        "const m = await import('STATIC/views/metric.js');\n"
        "const g = await import('STATIC/views/map.js');\n"
        "const f = await import('STATIC/views/search.js');\n"
        "const t = await import('STATIC/views/table.js');\n"
        "const node = { id: 'c', name: 'c', kind: 'entity', domain: null, tables: 1 };\n"
        "const report = { views: [{ fix: { kind: 'a' }, dimensions: [{ column: 'org' }], additive_rows: [], other_rows: [] }],"
        " measures: [{ column: 'amt', metric: { name: 'M' } }] };\n"
        "console.log(JSON.stringify([s.tableCount({ representations: 5 }), s.tableCount({ representations: 5, report_tables: 2 }),"
        " s.timeWord('report', 'snapshot'), s.timeWord('core', 'snapshot'), s.TABLE_KIND_WORDS.report,"
        " s.reportText({ metrics: 2, breaks_down: true }),"
        " m.reportColumnText({ slice: { period: 'Q1', members: [{ of: 'attr:x', values: ['a', 'b'] }] }, unit: 'CNY',"
        " table_status: 'deprecated' }), m.reportColumnText({}),"
        " g.mapRows({ edges: [], nodes: [node] })[0].reports ?? null,"
        " g.mapRows({ edges: [], nodes: [{ ...node, reports: [{}] }] })[0].reports,"
        " f.hitContext({ kind: 'table', id: 'd.t', where: '报表（3 个度量列）' }, null),"
        " t.mergedColumns([], [{ column: 'amt' }], report, [{ column: 'dt' }]).map((c) => [c.name, c.kind, c.reported])]));"
    )
    assert got == [
        5, 7, "每期一份", "每日快照", "报表", "有它的 2 个指标，按它分组",
        "Q1，只含 a、b，单位 CNY，表已停用", "", None, 1, "报表",
        [["amt", "bound", "报表度量 · M"], ["dt", "unbound", "报表的期次"],
         ["kind", "unbound", "报表视角：要先固定成一个值"], ["org", "unbound", "报表维度"]],
    ]
