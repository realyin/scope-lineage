"""W7: the 待确认 queue -- what a question is about, how much hangs on it, the 影响 order."""

from __future__ import annotations

import json
import threading

import pytest
from test_service_http import _get

from scope_lineage_service import question_queue as q
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

DOC = {
    "metrics": [
        {"id": "metric:a", "measure": "attr:x.amount", "dimensions": ["attr:x.month"]},
        {"id": "metric:b", "measure": "attr:x.amount", "dimensions": []},
    ],
    "representations": [
        {"table": "cat.db.t1", "grain": {"identifiers": ["id:x"], "extra": ["src"]}, "bindings": [
            {"column": "amt", "to": "attribute", "ref": "attr:x.amount"},
            {"column": "mon", "to": "attribute", "ref": "attr:x.month"},
            {"column": "xid", "to": "identifier", "ref": "id:x"},
            {"column": "src", "to": "attribute", "ref": "attr:x.src"},
            {"column": "note", "to": "attribute", "ref": "attr:x.note"},
        ]},
        {"table": "db.t2", "bindings": [{"column": "c", "to": "attribute", "ref": "attr:y.c"}]},
    ],
    "evidence": {"representations": {
        "db.t2": {"upstream_tables": ["cat.db.t1"]}, "db.t3": {"upstream_tables": ["db.t1", "ods.z"]}}},
}


def _item(id_, table, about, columns=()):
    return {"source": "semantics", "id": id_, "table": table, "about": list(about),
            "columns": [{"column": c} for c in columns], "status": "open"}


@pytest.mark.parametrize("about,kind", [
    (["column:amt"], "column"), (["rule:r1"], "rule"), (["summary:row"], "summary"),
    (["note"], "column"), (["其他说法"], "other"), ([], "other"), (["weird:x"], "other"),
])
def test_about_kinds(about, kind) -> None:
    assert q.Facts(DOC).about_kind(_item("q1", "db.t1", about)) == kind


def test_impact_counts_metrics_downstream_and_key_columns() -> None:
    facts = q.Facts(DOC)
    assert facts.impact(_item("q1", "db.t1", ["column:amt"])) == {"metrics": 2, "downstream": 2, "key": 0}
    assert facts.impact(_item("q2", "db.t1", ["column:mon"])) == {"metrics": 1, "downstream": 2, "key": 0}
    assert facts.impact(_item("q3", "db.t1", ["column:xid"])) == {"metrics": 0, "downstream": 2, "key": 1}
    assert facts.impact(_item("q4", "db.t1", ["src"])) == {"metrics": 0, "downstream": 2, "key": 1}
    assert facts.impact(_item("q5", "db.t2", ["column:c"])) == {"metrics": 0, "downstream": 0, "key": 0}


def test_the_impact_order_is_the_tuple_then_table_then_question_number() -> None:
    items = [_item("q10", "db.t2", []), _item("q2", "db.t2", []), _item("q1", "db.t1", ["column:xid"]),
             _item("q9", "db.t1", ["column:amt"]), _item("q3", "db.t1", ["column:mon"]), _item("q1", "db.t0", [])]
    q.enrich(items, q.Facts(DOC))
    ordered = [(i["table"], i["id"]) for i in q.arrange(items, about=None, sort="impact")]
    assert ordered == [("db.t1", "q9"), ("db.t1", "q3"), ("db.t1", "q1"),
                       ("db.t0", "q1"), ("db.t2", "q2"), ("db.t2", "q10")]
    assert [i["id"] for i in q.arrange(items, about="column", sort="default")] == ["q1", "q9", "q3"]


def test_progress_counts_the_four_states() -> None:
    items = [{"status": "open"}, {"status": "answered", "written": False}, {"status": "answered"},
             {"status": "set_aside"}, {"status": "open"}]
    assert q.progress(None, items) == {"open": 2, "unwritten": 1, "written": 1, "set_aside": 1}


@pytest.fixture
def server(inputs):
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                         pending=str(inputs["pending"]))
    httpd = make_server(state, port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_the_board_carries_the_queue_additions(server) -> None:
    plain = json.loads(_get(server, "/api/questions", status="all")[2])
    assert "queue" not in plain and all("impact" not in i for i in plain["items"])  # the core's board
    board = json.loads(_get(server, "/api/questions", status="all", queue="1")[2])
    assert board["items"] and all({"about_kind", "impact"} <= set(i) for i in board["items"])
    assert set(board["queue"]["progress"]) == {"open", "unwritten", "written", "set_aside"}
    assert sum(board["queue"]["about"].values()) == board["total"]

    ranked = json.loads(_get(server, "/api/questions", status="all", sort="impact", limit=200)[2])["items"]
    keys = [q.impact_key(i) for i in ranked]
    assert keys == sorted(keys)
    last = len(ranked) - 1
    one = json.loads(_get(server, "/api/questions", status="all", sort="impact", limit=1, offset=last)[2])
    assert [i["id"] for i in one["items"]] == [ranked[last]["id"]] and one["total"] == len(ranked)
    columns = json.loads(_get(server, "/api/questions", status="all", about="column")[2])
    assert all(i["about_kind"] == "column" for i in columns["items"])
    assert columns["total"] == board["queue"]["about"]["column"]
    for bad in ({"sort": "x"}, {"about": "x"}, {"limit": 0}, {"limit": 201}):
        assert _get(server, "/api/questions", **bad)[0] == 400, bad
