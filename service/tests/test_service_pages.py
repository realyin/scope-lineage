"""W6: what the browsing pages add -- metric attributes, featured concepts, and the tables,
metrics and marked answers the ask records give."""

from __future__ import annotations

import json
import threading

import pytest
from test_service_http import _get

from scope_lineage_service import pages
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

DOC = {
    "domains": [{"id": "domain:a", "name": "甲域"}],
    "concepts": [
        {"id": "concept:x", "name": "甲", "kind": "entity", "domain": "domain:a"},
        {"id": "concept:y", "name": "乙", "kind": "event", "domain": "domain:a"},
        {"id": "concept:z", "name": "丙", "kind": "entity", "domain": "domain:a"},
        {"id": "concept:r", "name": "角色", "kind": "role", "domain": "domain:a", "player": "concept:z"},
    ],
    "relations": [
        {"id": "rel:1", "from": "concept:y", "to": "concept:x"},
        {"id": "rel:2", "from": "concept:y", "to": "concept:z"},
    ],
    "metrics": [
        {"id": "metric:m1", "name": "金额", "on": "concept:y", "measure": "attr:y.amount",
         "dimensions": ["attr:y.month", "concept:x"]},
        {"id": "metric:m2", "name": "笔数", "on": "concept:y", "measure": None, "dimensions": []},
    ],
}


def test_metric_attributes_are_the_measures_and_attribute_dimensions() -> None:
    assert pages.metric_attributes(DOC) == ["attr:y.amount", "attr:y.month"]


def test_state_attributes_are_where_each_concepts_states_are_kept() -> None:
    doc = {"concepts": [{"id": "concept:a", "states": {"attribute": "attr:a.status", "values": []}},
                        {"id": "concept:b", "states": None}, {"id": "concept:c"}]}
    assert pages.state_attributes(doc) == ["attr:a.status"]


def test_featured_keeps_the_files_order_and_names_unknown_ids() -> None:
    found = pages.featured(DOC, ["concept:z", "concept:nope", "concept:x"])
    assert [c["id"] for c in found["concepts"]] == ["concept:z", "concept:x"]
    assert found["auto"] is False and found["unknown"] == ["concept:nope"]
    assert found["concepts"][0]["domain"] == {"id": "domain:a", "name": "甲域"}


def test_featured_without_a_file_takes_the_most_related_marked_auto() -> None:
    found = pages.featured(DOC, None)
    assert found["auto"] is True
    # y: 2 relations; z: 1 relation + 1 role; x: 1; r: 1 (role)
    assert [c["id"] for c in found["concepts"]][:2] == ["concept:y", "concept:z"]


def test_read_featured_takes_lines_or_a_json_array(tmp_path) -> None:
    lines = tmp_path / "f.txt"
    lines.write_text("# 精选\nconcept:x\n\nconcept:y\nconcept:x\n", encoding="utf-8")
    assert pages.read_featured(str(lines)) == ["concept:x", "concept:y"]
    array = tmp_path / "f.json"
    array.write_text('["concept:y"]', encoding="utf-8")
    assert pages.read_featured(str(array)) == ["concept:y"]
    bad = tmp_path / "bad.json"
    bad.write_text("[1]", encoding="utf-8")
    with pytest.raises(pages.FeaturedFileError):
        pages.read_featured(str(bad))


def _turn(run, *, sql=None, tables=(), answer="答", mark=None, status="done"):
    record = {"run": run, "turn": 1, "question": f"问{run}", "status": status, "answer": answer,
              "segments": [{"sql": sql, "role": "当前版"}] if sql else [],
              "block": {"tables": list(tables)}}
    if mark:
        record["mark"] = {"level": mark, "at": f"2026-12-0{run[-1]}T00:00:00"}
    return record


def _check(sql):
    return {"tables": [{"table": t, "in_catalog": True} for t in sql.split() if "." in t]}


def test_usage_counts_tables_by_check_sql_or_the_table_lines() -> None:
    documents = [{"conversation": "c1", "turns": [
        _turn("r1", sql="SELECT 1 FROM cat.db.t1", answer="用 metric:m1"),
        _turn("r2", sql="SELECT 1 FROM db.t1 JOIN db.t2", answer="metric:m1 与 metric:m2"),
        _turn("r3", tables=["db.t3 — 一行是一笔；db.t2 — 一行一人"], answer="metric:nope"),
        _turn("r4", sql="SELECT 1 FROM db.t9", status="failed"),
    ]}]
    cache: dict = {}
    found = pages.usage(documents, _check, cache, {"metric:m1": "金额", "metric:m2": "笔数"})
    assert found["answered"] == 3
    assert found["tables"] == [{"table": "db.t1", "count": 2}, {"table": "db.t2", "count": 2},
                               {"table": "db.t3", "count": 1}]
    assert found["metrics"] == [{"id": "metric:m1", "name": "金额", "count": 2},
                                {"id": "metric:m2", "name": "笔数", "count": 1}]
    assert cache["r3"] == ["db.t3", "db.t2"]


def test_common_questions_are_marked_answers_on_the_tables_confirmed_first() -> None:
    documents = [{"conversation": "c1", "title": "对话", "turns": [
        _turn("r1", sql="SELECT 1 FROM db.t1", mark="helpful"),
        _turn("r2", sql="SELECT 1 FROM db.t1", mark="confirmed"),
        _turn("r3", sql="SELECT 1 FROM db.t1"),
        _turn("r4", sql="SELECT 1 FROM db.t2", mark="helpful", answer="metric:m1"),
    ]}]
    found = pages.common_questions(documents, _check, {}, tables={"db.t1"})
    assert [item["run"] for item in found] == ["r2", "r1"]
    assert found[0]["title"] == "对话" and found[0]["level"] == "confirmed"
    assert [i["run"] for i in pages.common_questions(documents, _check, {}, metric="metric:m1")] == ["r4"]
    assert pages.common_questions(documents, _check, {}, tables={"db.none"}) == []


@pytest.fixture
def server(inputs):
    httpd = make_server(CatalogState(str(inputs["ontology"])), port=0, quiet=True,
                        featured=["concept:loan"])
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_page_facts_and_the_ask_endpoints_without_ask(server, inputs) -> None:
    status, _, body = _get(server, "/api/page-facts")
    facts = json.loads(body)
    document = json.loads(inputs["ontology"].read_text(encoding="utf-8"))
    assert status == 200 and facts["metric_attributes"] == pages.metric_attributes(document)
    ids = [c["id"] for c in document["concepts"]]
    if "concept:loan" in ids:
        assert [c["id"] for c in facts["featured"]["concepts"]] == ["concept:loan"]
    # without --ask the ask endpoints are not served and not listed
    assert _get(server, "/api/ask/usage")[0] == 404
    listed = json.loads(_get(server, "/api")[2])
    assert not any(e["path"] in ("/api/ask/usage", "/api/ask/common") for e in listed["endpoints"])


def test_usage_and_common_questions_over_real_ask_records(inputs, tmp_path) -> None:
    from test_ask_cases import _ask, _service

    from scope_lineage_service.ask.store import Store

    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                         pending=str(inputs["pending"]))
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    _ask(service, "借据余额")
    httpd = make_server(state, port=0, quiet=True, ask=service)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    try:
        usage = json.loads(_get(httpd, "/api/ask/usage")[2])
        assert usage["answered"] == 2 and usage["tables"], usage
        used = {item["table"] for item in usage["tables"]}
        first_tables = pages.turn_tables(conv.turns[0], lambda sql: state.check_sql(sql).result, {})
        assert set(first_tables) <= used

        concept = next(rep["concept"] for rep in json.loads(inputs["ontology"].read_text(encoding="utf-8"))
                       ["representations"] if rep["table"].lower().endswith(first_tables[0].split(".")[-1]))
        assert json.loads(_get(httpd, "/api/ask/common", concept=concept)[2])["items"] == []  # nothing marked
        service.mark(conv.id, run.id, "confirmed")
        items = json.loads(_get(httpd, "/api/ask/common", concept=concept)[2])["items"]
        assert [(i["run"], i["level"], i["question"]) for i in items] == [(run.id, "confirmed", "客户数")]
        assert json.loads(_get(httpd, "/api/ask/common", table=first_tables[0])[2])["items"][0]["run"] == run.id
        assert _get(httpd, "/api/ask/common")[0] == 400
        assert _get(httpd, "/api/ask/common", concept=concept, table="db.t")[0] == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_bad_featured_file_stops_the_server(inputs, tmp_path, capsys) -> None:
    from scope_lineage_service.cli import main

    bad = tmp_path / "f.json"
    bad.write_text("[", encoding="utf-8")
    assert main(["http", str(inputs["ontology"]), "--featured", str(bad), "--port", "0"]) == 2
    assert "--featured" in capsys.readouterr().err
