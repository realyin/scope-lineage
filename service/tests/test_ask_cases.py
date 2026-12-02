"""Marks on answers, search over past questions and answers, and the search_cases tool."""

from __future__ import annotations

import json
import time

import pytest

from scope_lineage_service.ask import memory
from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.service import AskError, AskService
from scope_lineage_service.ask.store import Store
from scope_lineage_service.ask.tools import SEARCH_CASES, ConversationTools, ToolBox
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def _service(state, store=None) -> AskService:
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


# ---------------------------------------------------------------------- marks


def test_an_answer_is_marked_helpful_then_confirmed_then_cleared(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")

    marked = service.mark(conv.id, run.id, "helpful")
    assert marked["mark"]["level"] == "helpful" and marked["turn"] == 1 and marked["mark"]["by"]
    marked = service.mark(conv.id, run.id, "confirmed", note="和月报核对过")
    assert marked["mark"]["level"] == "confirmed" and marked["mark"]["note"] == "和月报核对过"

    again = _service(state, Store(tmp_path / "s"))   # kept across a restart
    turns = again.conversation(conv.id)["turns"]
    assert turns[0]["mark"]["level"] == "confirmed" and turns[0]["run"] == run.id
    assert again.mark(conv.id, run.id, None)["mark"] is None
    document = json.loads((tmp_path / "s" / f"{conv.id}.json").read_text(encoding="utf-8"))
    assert "mark" not in document["turns"][0]


def test_a_mark_needs_a_finished_answer_a_known_run_and_a_level(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    for args, status in (((conv.id, "nope", "helpful"), 404), ((conv.id, run.id, "great"), 400),
                         (("nope", run.id, "helpful"), 404)):
        with pytest.raises(AskError) as refused:
            service.mark(*args)
        assert refused.value.status == status, args
    with pytest.raises(AskError) as long_note:
        service.mark(conv.id, run.id, "confirmed", note="x" * 201)
    assert long_note.value.status == 400
    conv.turns[0]["status"] = "error"
    with pytest.raises(AskError) as unanswered:
        service.mark(conv.id, run.id, "helpful")
    assert unanswered.value.status == 409


def test_each_turn_records_the_catalog_version_it_was_answered_against(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, _ = _ask(service, "客户数")
    assert conv.turns[0]["catalog"] == memory.catalog_version(state.ontology_path)


# ---------------------------------------------------------------------- search


def _three(service):
    first, r1 = _ask(service, "客户数")
    _ask(service, "按性别分", first.id)
    second, r2 = _ask(service, "借据余额")
    return first, r1, second, r2


def test_search_finds_turns_across_conversations_question_words_first(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    first, _, second, _ = _three(service)

    hits = service.search("客户")["hits"]
    assert hits and hits[0]["conversation"] == first.id and hits[0]["question"] == "客户数"
    assert {hit["conversation"] for hit in service.search("借据")["hits"]} == {second.id}
    row = hits[0]
    assert {"conversation", "title", "turn", "run", "question", "snippet", "mark", "updated"} <= set(row)
    assert service.search("完全无关的词汇组合")["hits"] == []


def test_search_reaches_the_sql(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, _ = _ask(service, "客户数")
    sql = conv.turns[0]["segments"][0]["sql"]
    table = sql.split("FROM", 1)[1].split()[0]
    assert service.search(table.split(".")[-1])["hits"]


def test_cases_only_and_deleted_conversations(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    first, r1, second, r2 = _three(service)
    service.mark(second.id, r2.id, "helpful")

    assert [hit["conversation"] for hit in service.search("借据", cases_only=True)["hits"]] == [second.id]
    assert service.search("客户", cases_only=True)["hits"] == []
    service.delete(second.id)
    assert service.search("借据")["hits"] == []


def test_search_sees_a_change_after_a_restart(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    assert service.search("客户", cases_only=True)["hits"] == []
    service.mark(conv.id, run.id, "confirmed")
    assert _service(state, Store(tmp_path / "s")).search("客户", cases_only=True)["hits"][0]["mark"]["level"] == "confirmed"


def test_without_a_store_search_covers_the_conversations_in_memory(state) -> None:
    service = _service(state)
    conv, _ = _ask(service, "客户数")
    assert service.search("客户")["hits"][0]["conversation"] == conv.id


# ---------------------------------------------------------------------- the tool


def test_search_cases_returns_marked_turns_of_other_conversations_with_their_sql(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    first, r1, second, r2 = _three(service)
    service.mark(first.id, r1.id, "confirmed", note="和月报核对过")
    current, _ = _ask(service, "客户总数")

    ok, text, data = service.cases_for(current.id)("客户有多少")
    assert ok and len(data["cases"]) == 1
    case = data["cases"][0]
    assert case["conversation"] == first.id and case["level"] == "confirmed"
    assert "已确认" in text and "和月报核对过" in text and first.turns[0]["segments"][0]["sql"] in text
    assert "重新核对" in text and first.turns[0]["answer"] not in text   # never the answer text
    # its own conversation is left out
    service.mark(current.id, current.turns[0]["run"], "confirmed")
    assert {c["conversation"] for c in service.cases_for(current.id)("客户有多少")[2]["cases"]} == {first.id}


def test_an_unconfirmed_case_says_it_cannot_stand_alone(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    service.mark(conv.id, run.id, "helpful")
    ok, text, data = service.cases_for("another")("客户有多少")
    assert "提问者认可，未确认" in text and "不能单独" in text


def test_a_case_from_another_catalog_version_says_so(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    service.mark(conv.id, run.id, "confirmed")
    conv.turns[0]["catalog"] = "000000000000"
    service._save(conv)   # an answer written under an older catalog
    _, text, _ = service.cases_for("another")("客户有多少")
    assert "目录已变" in text


def test_at_most_three_cases_and_none_said_plainly(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    for _ in range(5):
        conv, run = _ask(service, "客户数")
        service.mark(conv.id, run.id, "helpful")
    assert len(service.cases_for("x")("客户数")[2]["cases"]) == 3
    ok, text, data = service.cases_for("x")("完全无关的词汇组合")
    assert ok and data["cases"] == [] and "没有" in text


def test_the_panel_offers_search_cases_after_recall(state) -> None:
    tools = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}),
                              lambda text: (True, f"cases for {text}", {"cases": []}))
    names = [item["name"] for item in tools.definitions()]
    assert names[-2:] == ["recall", "search_cases"] and SEARCH_CASES["name"] == "search_cases"
    outcome = tools.call("search_cases", {"text": "客户"})
    assert outcome.ok and outcome.text == "cases for 客户"
    assert not tools.call("search_cases", {}).ok


def test_the_preamble_says_how_to_use_cases(state) -> None:
    from scope_lineage_service.ask.walk import preamble

    text = preamble(True)
    assert "search_cases" in text and "线索" in text and "check_sql" in text and "参考了案例" in text


def test_the_mark_and_search_endpoints(state, tmp_path) -> None:
    from test_ask_history import _call, _serve

    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    httpd = _serve(state, service)
    try:
        status, body = _call(httpd, "POST", "/api/ask/mark",
                             {"conversation": conv.id, "run": run.id, "level": "confirmed", "note": "核对过"})
        assert status == 200 and body["mark"]["level"] == "confirmed" and body["mark"]["note"] == "核对过"
        status, body = _call(httpd, "GET", "/api/ask/search", q="客户", cases="1")
        assert status == 200 and [hit["conversation"] for hit in body["hits"]] == [conv.id]
        status, body = _call(httpd, "POST", "/api/ask/mark", {"conversation": conv.id, "run": run.id, "level": None})
        assert status == 200 and body["mark"] is None
        assert _call(httpd, "GET", "/api/ask/search", q="客户", cases="1")[1]["hits"] == []
        assert _call(httpd, "POST", "/api/ask/mark", {"conversation": conv.id, "run": run.id, "level": "x"})[0] == 400
        assert _call(httpd, "POST", "/api/ask/mark", {"conversation": conv.id})[0] == 400
        assert _call(httpd, "GET", "/api/ask/search")[0] == 400
        paths = {item["path"] for item in _call(httpd, "GET", "/api")[1]["endpoints"]}
        assert {"/api/ask/search", "/api/ask/mark"} <= paths
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_server_others_reach_refuses_marks_and_search_unless_allowed(state, tmp_path) -> None:
    from test_ask_history import _call, _serve

    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    refusing = _serve(state, service, allow_hosts=("tunnel.example",))
    try:
        for method, path, payload, params in (
                ("GET", "/api/ask/search", None, {"q": "客户"}),
                ("POST", "/api/ask/mark", {"conversation": conv.id, "run": run.id, "level": "helpful"}, {})):
            status, body = _call(refusing, method, path, payload, **params)
            assert status == 403 and body["error"]["kind"] == "forbidden_remote", path
    finally:
        refusing.shutdown()
        refusing.server_close()


def test_the_preamble_says_when_not_to_cite_a_case_and_that_differences_need_a_source(state) -> None:
    from scope_lineage_service.ask.walk import preamble

    text = preamble(True)
    assert "也不写「参考了案例：无」" in text
    assert "每一处不同都写出本轮材料里的出处" in text
