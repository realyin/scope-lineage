"""The filters and counts the redesigned 待确认 page asks /api/questions for: the four
stages as statuses (unwritten / written split the board's answered), several domains or
concepts at once, the table order, and ``facets`` under every other filter. A request
without them is the core's board, byte for byte (test_service_queue, test_service_http)."""

from __future__ import annotations

import json
import threading
from urllib.parse import urlencode

import pytest
from answer_fixtures import prepare
from service_paths import CUSTOMER
from test_service_answers import post
from test_service_http import _get

from scope_lineage_service import question_queue as q
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs, tmp_path):
    prepare(inputs["semantics"])
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        answers=str(tmp_path / "answers.json"), answers_writer=True,
                        today=lambda: "2026-11-23")


@pytest.fixture
def server(state):
    httpd = make_server(state, port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _board(server, *pairs, **params):
    query = urlencode([*pairs, *params.items()])
    status, _, body = _get(server, "/api/questions?" + query) if query else _get(server, "/api/questions")
    return status, json.loads(body)


def _ids(board):
    return [(item["table"], item["id"]) for item in board["items"]]


@pytest.fixture
def answered(state, server):
    """One question answered on the page (unwritten), one set aside, the rest as on disk."""
    everything = _board(server, status="all", limit=200)[1]["items"]
    open_ids = [item["id"] for item in everything if item["status"] == "open" and item["table"] == CUSTOMER]
    post(state, CUSTOMER, open_ids[0], "是的。")
    post(state, CUSTOMER, open_ids[1], "问错了", kind="invalid")
    return open_ids[0], open_ids[1]


def test_each_stage_is_a_status_and_they_split_the_board(server, answered) -> None:
    whole = _board(server, status="all", limit=200, queue="1")[1]
    by_stage = {}
    for stage in q.STAGES:
        status, board = _board(server, status=stage, limit=200)
        assert status == 200, board
        assert all(q.stage(item) == stage for item in board["items"])
        by_stage[stage] = board
    assert sum(board["total"] for board in by_stage.values()) == whole["total"]
    assert [item["id"] for item in by_stage["unwritten"]["items"]] == [answered[0]]
    assert [item["id"] for item in by_stage["set_aside"]["items"]] == [answered[1]]
    assert by_stage["unwritten"]["query"]["status"] == "unwritten"
    # answered is still both together
    both = _board(server, status="answered", limit=200)[1]
    assert both["total"] == by_stage["unwritten"]["total"] + by_stage["written"]["total"]


def test_facets_count_the_stages_and_the_others_under_every_other_filter(server, answered) -> None:
    status, board = _board(server, facets="1", status="unwritten")
    assert status == 200
    facets = board["facets"]
    assert set(facets) == {"status", "domain", "source", "about"}
    assert list(facets["status"]) == list(q.STAGES)
    progress = _board(server, status="all", queue="1")[1]["queue"]["progress"]
    # the status counts ignore the status filter: they are the progress
    assert facets["status"] == progress
    # the others follow it: one unwritten question
    assert sum(facets["source"].values()) == 1 and sum(facets["about"].values()) == 1
    assert facets["domain"] == {"domain:party": 1}


def test_domains_keep_the_questions_about_a_concept_of_them(server) -> None:
    every = _board(server, status="all", limit=200)[1]
    party = _board(server, domain="domain:party", status="all", limit=200)[1]
    lending = _board(server, domain="domain:lending", status="all", limit=200)[1]
    both = _board(server, ("domain", "domain:party"), ("domain", "domain:lending"), status="all",
                  limit=200)[1]
    assert party["total"] > 0 and lending["total"] > 0
    assert set(_ids(party)).isdisjoint(_ids(lending))
    assert set(_ids(both)) == set(_ids(party)) | set(_ids(lending))
    # the order is the board's
    assert _ids(both) == [key for key in _ids(every) if key in set(_ids(both))]
    assert both["query"]["domain"] == ["domain:lending", "domain:party"]
    assert both["counts"]["semantics"] == both["total"]
    none = _board(server, domain="domain:collection", status="all")[1]
    assert none["total"] == 0 and none["items"] == []
    status, refused = _board(server, domain="domain:kitchen")
    assert status == 400 and "no such domain" in refused["error"]["message"]


def test_a_domain_scopes_the_progress_and_the_concept_choices_too(server, answered) -> None:
    whole = _board(server, queue="1", status="all", limit=200)[1]
    party = _board(server, queue="1", domain="domain:party", limit=1)[1]
    mine = [item for item in whole["items"] if "domain:party" in _homes(server, item)]
    assert sum(party["queue"]["progress"].values()) == len(mine) < len(whole["items"])
    assert party["queue"]["progress"]["unwritten"] == 1
    assert {c["id"] for c in party["concepts"]} <= {c["id"] for item in mine for c in item["concepts"]}
    assert party["concepts"]


def _homes(server, item) -> set:
    view = server.state.inputs().document
    return {c["domain"] for c in view["concepts"] if c["id"] in {x["id"] for x in item["concepts"]}}


def test_several_concepts_keep_a_question_about_any_of_them(server) -> None:
    customer = _board(server, concept="concept:customer", status="all", limit=200)[1]
    loan = _board(server, concept="concept:loan", status="all", limit=200)[1]
    two = _board(server, ("concept", "concept:customer"), ("concept", "concept:loan"),
                 status="all", limit=200)[1]
    assert customer["total"] > 0 and loan["total"] > 0
    assert set(_ids(two)) == set(_ids(customer)) | set(_ids(loan))
    assert two["query"]["concept"] == ["concept:customer", "concept:loan"]


def test_the_table_order_is_table_then_question_number(server) -> None:
    board = _board(server, status="all", sort="table", limit=200)[1]
    keys = [(item["table"], q._id_order(item["id"])) for item in board["items"]]
    assert keys == sorted(keys)


def test_a_plain_request_has_no_additions(server) -> None:
    board = _board(server)[1]
    assert "facets" not in board and "queue" not in board
