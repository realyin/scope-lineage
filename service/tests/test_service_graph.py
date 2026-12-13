"""``GET /api/graph``: every concept and relation of the loaded catalog, for ``#/map``."""

from __future__ import annotations

import json
import threading

import pytest
from test_service_http import _get

from scope_lineage_service.graph import catalog_graph
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState


@pytest.fixture
def server(inputs):
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                         pending=str(inputs["pending"]))
    httpd = make_server(state, port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_the_graph_has_every_concept_and_relation(server, inputs) -> None:
    document = json.loads(inputs["ontology"].read_text(encoding="utf-8"))
    status, _, body = _get(server, "/api/graph")
    graph = json.loads(body)

    assert status == 200 and graph["doc_format"] == "catalog-graph/1"
    assert [n["id"] for n in graph["nodes"]] == [c["id"] for c in document["concepts"]]
    roles = sum(1 for c in document["concepts"] if c.get("player"))
    assert len(graph["edges"]) == len(document.get("relations") or []) + roles
    for node in graph["nodes"]:
        assert set(node) >= {"id", "name", "kind", "domain", "tables", "open", "metrics"}
        assert "centre" not in node
    tables = {}
    for rep in document["representations"]:
        tables[rep["concept"]] = tables.get(rep["concept"], 0) + 1
    assert {n["id"]: n["tables"] for n in graph["nodes"]} == {
        c["id"]: tables.get(c["id"], 0) for c in document["concepts"]}
    assert [d["id"] for d in graph["domains"]] == [d["id"] for d in document["domains"]]


def test_the_open_counts_are_the_boards(server) -> None:
    graph = json.loads(_get(server, "/api/graph")[2])
    board = json.loads(_get(server, "/api/questions", status="open", limit=1)[2])

    want = {entry["id"]: entry["count"] for entry in board["concepts"]}
    assert {n["id"]: n["open"] for n in graph["nodes"] if n["open"]} == want


def test_the_graph_is_listed_and_takes_no_parameters(server) -> None:
    listed = json.loads(_get(server, "/api")[2])
    assert any(e["path"] == "/api/graph" for e in listed["endpoints"])
    assert _get(server, "/api/graph", x="1")[0] == 400


def test_a_catalog_without_relations_has_no_edges() -> None:
    document = {
        "domains": [{"id": "domain:a", "name": "甲"}],
        "concepts": [{"id": "concept:x", "name": "某物", "kind": "entity", "domain": "domain:a"}],
        "metrics": [{"id": "metric:m", "name": "数量", "on": "concept:x"}],
    }
    graph = catalog_graph(document)
    assert graph["edges"] == []
    assert graph["nodes"][0]["metrics"] == 1 and graph["nodes"][0]["open"] == 0
