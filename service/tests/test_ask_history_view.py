"""A turn read back from the store carries what the page needs to draw it like a live answer.

A conversation opened from the history after a restart has no runs, only the record; the
record keeps the answer's view (SQL, brief, process view, memory event, placeholders,
usage) so the page draws it with the same parts as the answer it showed live. A record
written before the view was kept still gets the SQL and brief, read from its answer text.
"""

from __future__ import annotations

import json
import time

import pytest

from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.loop import final_brief
from scope_lineage_service.ask.service import AskService
from scope_lineage_service.ask.store import Store
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def _service(state, store) -> AskService:
    return AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0), store=store)


def _ask(service, question, conversation=None):
    conv, run = service.ask(question, conversation)
    while not run.wait_events(0, 5)[1]:
        pass
    for _ in range(200):
        with service._lock:
            if all(item["status"] != "running" for item in conv.turns):
                break
        time.sleep(0.01)
    return conv, run


def _answer_event(run) -> dict:
    return [event for event in run.events if event["type"] == "answer"][-1]


def test_a_stored_turn_keeps_the_answer_view_across_a_restart(state, tmp_path) -> None:
    conv, run = _ask(_service(state, Store(tmp_path / "s")), "客户数")
    live = _answer_event(run)

    turn = _service(state, Store(tmp_path / "s")).conversation(conv.id)["turns"][0]
    view = turn["view"]
    assert view["sql"] == live["sql"] and view["sql"]
    assert view["brief"] == live["brief"] and view["brief_missing"] is False
    assert view["process"] == live["process"] and view["process"]["phases"]
    assert view["memory"] == live["memory"]
    assert view["placeholders"] == live["placeholders"]
    assert view["usage"]["tool_calls"] == 5


def test_a_turn_stored_before_the_view_was_kept_gets_sql_and_brief_from_its_text(state, tmp_path) -> None:
    conv, _ = _ask(_service(state, Store(tmp_path / "s")), "客户数")
    path = tmp_path / "s" / f"{conv.id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    del document["turns"][0]["view"]
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    turn = _service(state, Store(tmp_path / "s")).conversation(conv.id)["turns"][0]
    view = turn["view"]
    assert view["brief"] == final_brief(turn["answer"]) and view["brief"]
    assert view["sql"] and view["sql"] in turn["answer"]
    assert view["process"] is None and view["memory"] is None


def test_a_turn_without_an_answer_has_no_view(state, tmp_path) -> None:
    conv, _ = _ask(_service(state, Store(tmp_path / "s")), "客户数")
    path = tmp_path / "s" / f"{conv.id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    turn = document["turns"][0]
    for key in ("view", "answer"):
        turn.pop(key, None)
    turn["status"] = "interrupted"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    assert _service(state, Store(tmp_path / "s")).conversation(conv.id)["turns"][0]["view"] is None
