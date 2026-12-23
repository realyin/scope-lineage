"""What the ask service does with replies, inputs and records of a shape it did not expect:
a gateway's missing keys or nulls, a stream cut or stalled, a tool call without an id, an
empty reply, an unknown stop reason, a null optional tool argument, a follow-up asked the
moment the previous answer finished, and a stored conversation of an unexpected shape.

Each case once ended as 服务内部错误 (an exception the loop does not map), hung past the
stop button, or answered silently wrong. The model seams are driven through stand-in
endpoints on this machine; no real endpoint is called.
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from scope_lineage_service.ask.loop import Cancelled, Limits, ModelError, Run, run_question
from scope_lineage_service.ask.models import parse_models
from scope_lineage_service.ask.service import AskError, AskService
from scope_lineage_service.ask.store import Store
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.ask.transport import READ_TIMEOUT, close_on_stop
from scope_lineage_service.state import CatalogState
from service_paths import CUSTOMER, ONTOLOGY, SEMANTICS

REQUEST = {
    "system": [{"type": "text", "text": "walk"}],
    "tools": [{"name": "check_sql", "description": "d",
               "input_schema": {"type": "object", "properties": {}}}],
    "messages": [{"role": "user", "content": [{"type": "text", "text": "问题：x"}]}],
    "max_tokens": 4000,
}


# ------------------------------------------------------------------ stand-in endpoints


def _serve(handler_body):
    """A local HTTP server whose POST handler is ``handler_body(handler)``."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            handler_body(self)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _sse(handler, events, *, names=True, cut=False, stall=None):
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    if cut:
        handler.send_header("Content-Length", "100000")
    else:
        handler.send_header("Connection", "close")
    handler.end_headers()
    for name, data in events:
        line = data if isinstance(data, str) else json.dumps(data)
        prefix = f"event: {name}\n" if names and name else ""
        handler.wfile.write(f"{prefix}data: {line}\n\n".encode())
        handler.wfile.flush()
    if stall is not None:
        stall.wait(10)
    handler.close_connection = True


@pytest.fixture
def endpoint():
    servers = []

    def start(body):
        httpd, url = _serve(body)
        servers.append(httpd)
        return url

    yield start
    for httpd in servers:
        httpd.shutdown()
        httpd.server_close()


# ------------------------------------------------------------------ Anthropic-compatible gateway

anthropic = pytest.importorskip("anthropic")
from scope_lineage_service.ask import anthropic_model  # noqa: E402

START = {"type": "message_start", "message": {
    "id": "m", "type": "message", "role": "assistant", "model": "x", "content": [],
    "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 1}}}
END = {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
       "usage": {"output_tokens": 5}}


def _turn_events(block=None, deltas=None, end=END, start=START):
    events = [("message_start", start),
              ("content_block_start", {"type": "content_block_start", "index": 0,
                                       "content_block": block or {"type": "text", "text": ""}})]
    for delta in deltas if deltas is not None else [{"type": "text_delta", "text": "答案"}]:
        events.append(("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": delta}))
    events += [("content_block_stop", {"type": "content_block_stop", "index": 0}),
               ("message_delta", end), ("message_stop", {"type": "message_stop"})]
    return events


def _anthropic(url):
    spec = parse_models({"models": [{"id": "gw", "provider": "anthropic", "model": "m", "base_url": url,
                                     "api_key_env": "K", "allow_insecure_http": True}]})[0]
    model, reason = anthropic_model.load_spec(spec, {"K": "v"})
    assert reason is None, reason
    model._client = model._client.with_options(max_retries=0)
    return model


@pytest.mark.parametrize("events", [
    _turn_events(block={"type": "text"}),
    _turn_events(deltas=[{"type": "text_delta"}, {"type": "text_delta", "text": "答案"}]),
    _turn_events(end={"type": "message_delta", "delta": {"stop_reason": "end_turn"}}),
    _turn_events(end={"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": None}),
    _turn_events(start={"type": "message_start", "message": {
        "id": "m", "type": "message", "role": "assistant", "model": "x",
        "usage": {"input_tokens": 1, "output_tokens": 1}}}),
    _turn_events(start={"type": "message_start", "message": {
        "id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "usage": None}}),
], ids=["text key missing", "delta text missing", "message_delta without usage",
        "message_delta usage null", "message_start without content", "message_start usage null"])
def test_a_gateway_leaving_out_keys_still_gives_the_answer(endpoint, events) -> None:
    url = endpoint(lambda h: _sse(h, events))
    result = _anthropic(url).turn(REQUEST, lambda: False)
    assert [b for b in result["content"] if b["type"] == "text"][0]["text"] == "答案"
    assert result["stop_reason"] == "end_turn"


def test_a_null_partial_json_reads_as_an_empty_piece(endpoint) -> None:
    events = _turn_events(block={"type": "tool_use", "id": "t1", "name": "check_sql", "input": {}},
                          deltas=[{"type": "input_json_delta", "partial_json": None},
                                  {"type": "input_json_delta", "partial_json": '{"sql": "select 1"}'}],
                          end={"type": "message_delta", "delta": {"stop_reason": "tool_use"},
                               "usage": {"output_tokens": 5}})
    url = endpoint(lambda h: _sse(h, events))
    result = _anthropic(url).turn(REQUEST, lambda: False)
    assert result["content"][0]["input"] == {"sql": "select 1"}


@pytest.mark.parametrize("serve, kind", [
    (lambda h: _sse(h, [("message_start", START),
                        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                 "delta": {"type": "text_delta", "text": "x"}}),
                        ("message_delta", END), ("message_stop", {"type": "message_stop"})]),
     "bad_response"),
    (lambda h: _sse(h, _turn_events(), names=False), "bad_response"),
    (lambda h: _sse(h, [("message_start", START), ("content_block_start", "{not json")]), "bad_response"),
    (lambda h: _sse(h, _turn_events()[:3], cut=True), "connection"),
], ids=["delta for a block never started", "no event lines", "a data line that is not JSON",
        "stream cut mid-way"])
def test_a_broken_stream_is_a_model_error_not_an_internal_one(endpoint, serve, kind) -> None:
    url = endpoint(serve)
    with pytest.raises(ModelError) as caught:
        _anthropic(url).turn(REQUEST, lambda: False)
    assert caught.value.kind == kind


def test_a_whole_json_reply_to_a_stream_request_is_a_model_error(endpoint) -> None:
    body = json.dumps({"id": "m", "type": "message", "role": "assistant", "model": "x",
                       "content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn",
                       "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()

    def serve(h):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    with pytest.raises(ModelError) as caught:
        _anthropic(endpoint(serve)).turn(REQUEST, lambda: False)
    assert caught.value.kind == "bad_response"


class _Wire:
    """A stream over ``sock`` (None: an SDK that does not give its socket)."""

    def __init__(self, sock):
        network = SimpleNamespace(get_extra_info=lambda name: sock if name == "socket" else None)
        self.response = SimpleNamespace(extensions={"network_stream": network})
        self.closed = 0

    def close(self):
        self.closed += 1


def test_a_stop_only_shuts_the_socket_down_and_leaves_closing_to_the_reader() -> None:
    # closing right after the shutdown can swallow the reader's wake-up, which then sleeps
    # until the read timeout: the stop must not close a socket another thread reads
    near, far = socket.socketpair()
    try:
        near.settimeout(5)
        wire, got = _Wire(near), []
        reader = threading.Thread(target=lambda: got.append(near.recv(1)))
        reader.start()
        with close_on_stop(wire, lambda: True):
            reader.join(5)
        for watcher in [t for t in threading.enumerate() if t.name == "ask-stop-watch"]:
            watcher.join(5)
        assert got == [b""] and wire.closed == 0
    finally:
        near.close()
        far.close()


def test_a_stop_closes_a_stream_that_gives_no_socket() -> None:
    wire = _Wire(None)
    with close_on_stop(wire, lambda: True):
        deadline = time.monotonic() + 5
        while not wire.closed and time.monotonic() < deadline:
            time.sleep(0.01)
    assert wire.closed == 1


def test_stop_ends_a_turn_stalled_on_the_network(endpoint) -> None:
    release = threading.Event()
    url = endpoint(lambda h: _sse(h, [("message_start", START)], stall=release))
    stop_at = time.monotonic() + 0.5
    started = time.monotonic()
    try:
        with pytest.raises(Cancelled):
            _anthropic(url).turn(REQUEST, lambda: time.monotonic() > stop_at)
    finally:
        release.set()
    assert time.monotonic() - started < 5


def test_gateway_clients_read_with_a_timeout_below_the_sdk_default(endpoint) -> None:
    model = _anthropic(endpoint(lambda h: None))
    timeout = model._client.timeout
    assert getattr(timeout, "read", timeout) == READ_TIMEOUT < 600


# ------------------------------------------------------------------ OpenAI-compatible endpoint

openai = pytest.importorskip("openai")
from scope_lineage_service.ask import openai_model  # noqa: E402


def _chunk(delta, finish=None):
    return json.dumps({"id": "c", "object": "chat.completion.chunk", "created": 1, "model": "m",
                       "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})


def _openai(url):
    spec = parse_models({"models": [{"id": "o", "provider": "openai-compatible", "model": "m",
                                     "base_url": url + "/v1", "allow_insecure_http": True}]})[0]
    model, reason = openai_model.load_spec(spec, {}, max_retries=0)
    assert reason is None, reason
    return model


def _chat(lines, stall=None):
    def serve(h):
        _sse(h, [(None, line) for line in lines], names=False, stall=stall)
    return serve


def test_tool_calls_without_index_stay_separate_calls(endpoint) -> None:
    url = endpoint(_chat([
        _chunk({"role": "assistant", "tool_calls": [{"id": "a", "type": "function", "function": {
            "name": "search_catalog", "arguments": '{"text":"x"}'}}]}),
        _chunk({"tool_calls": [{"id": "b", "type": "function", "function": {
            "name": "check_sql", "arguments": '{"sql":"select 1"}'}}]}),
        _chunk({}, "tool_calls"), "[DONE]"]))
    result = _openai(url).turn(REQUEST, lambda: False)
    calls = [(b["id"], b["name"], b["input"]) for b in result["content"] if b["type"] == "tool_use"]
    assert calls == [("a", "search_catalog", {"text": "x"}), ("b", "check_sql", {"sql": "select 1"})]


def test_a_call_without_index_next_to_one_with_an_index_does_not_crash(endpoint) -> None:
    url = endpoint(_chat([
        _chunk({"tool_calls": [{"index": 0, "id": "a", "type": "function", "function": {
            "name": "search_catalog", "arguments": '{"text":"x"}'}}]}),
        _chunk({"tool_calls": [{"id": "b", "type": "function", "function": {
            "name": "check_sql", "arguments": '{"sql":"select 1"}'}}]}),
        _chunk({}, "tool_calls"), "[DONE]"]))
    result = _openai(url).turn(REQUEST, lambda: False)
    assert [b["name"] for b in result["content"] if b["type"] == "tool_use"] == ["search_catalog", "check_sql"]


def test_a_data_line_that_is_not_json_is_a_model_error(endpoint) -> None:
    url = endpoint(_chat([_chunk({"content": "hi"}), "{bad json", _chunk({}, "stop"), "[DONE]"]))
    with pytest.raises(ModelError) as caught:
        _openai(url).turn(REQUEST, lambda: False)
    assert caught.value.kind == "bad_response"


def test_object_arguments_and_list_content_are_read(endpoint) -> None:
    url = endpoint(_chat([
        _chunk({"content": [{"type": "text", "text": "看"}, {"type": "text", "text": "一下"}]}),
        _chunk({"tool_calls": [{"index": 0, "id": "a", "type": "function", "function": {
            "name": "check_sql", "arguments": {"sql": "select 1"}}}]}),
        _chunk({}, "tool_calls"), "[DONE]"]))
    result = _openai(url).turn(REQUEST, lambda: False)
    assert result["content"][0] == {"type": "text", "text": "看一下"}
    assert result["content"][1]["input"] == {"sql": "select 1"}


def test_stop_ends_an_openai_turn_stalled_on_the_network(endpoint) -> None:
    release = threading.Event()
    url = endpoint(_chat([_chunk({"content": "hi"})], stall=release))
    stop_at = time.monotonic() + 0.5
    started = time.monotonic()
    try:
        with pytest.raises(Cancelled):
            _openai(url).turn(REQUEST, lambda: time.monotonic() > stop_at)
    finally:
        release.set()
    assert time.monotonic() - started < 5


# ------------------------------------------------------------------ the loop

STATE = CatalogState(str(ONTOLOGY), semantics=str(SEMANTICS))
USAGE = {"input_tokens": 1, "output_tokens": 1}


def _reply(content, stop):
    return {"content": content, "stop_reason": stop, "usage": USAGE, "model": "m"}


class Scripted:
    name, fake, provider = "m", False, "test"

    def __init__(self, turns):
        self.turns, self.requests = list(turns), []

    def turn(self, request, should_stop):
        self.requests.append(json.loads(json.dumps(request)))
        return self.turns.pop(0)


def _run(turns, question="客户数"):
    model = Scripted(turns)
    run = Run("r", question)
    run_question(run, model, ToolBox(STATE, max_sql=8192), [{"type": "text", "text": "walk"}], Limits())
    return run, model


def test_a_tool_call_without_an_id_gets_one_and_runs() -> None:
    run, model = _run([_reply([{"type": "tool_use", "name": "check_sql", "input": {"sql": "select 1"}}],
                              "tool_use"),
                       _reply([{"type": "text", "text": "答案"}], "end_turn")])
    assert run.status == "done"
    call = next(e for e in run.events if e["type"] == "tool_call")
    assert call["id"]
    echoed = model.requests[1]["messages"]
    assert echoed[1]["content"][0]["id"] == call["id"]
    assert echoed[2]["content"][0]["tool_use_id"] == call["id"]


def test_a_tool_call_without_a_name_is_asked_again() -> None:
    nameless = _reply([{"type": "tool_use", "id": "t", "input": {}}], "tool_use")
    run, _ = _run([nameless, _reply([{"type": "text", "text": "答案"}], "end_turn")])
    assert [e["reason"] for e in run.events if e["type"] == "retry"] == ["invalid_tool_input"]
    assert run.status == "done"


@pytest.mark.parametrize("content", [[], [{"type": "thinking", "thinking": "…"}],
                                     [{"type": "text", "text": "  "}]],
                         ids=["no blocks", "thinking only", "blank text"])
def test_an_empty_reply_is_asked_again_then_an_error(content) -> None:
    run, _ = _run([_reply(content, "end_turn"), _reply(content, "end_turn")])
    assert [e["reason"] for e in run.events if e["type"] == "retry"] == ["empty_reply"]
    assert run.status == "error" and run.events[-1]["reason"] == "empty_reply"
    assert not any(e["type"] == "answer" for e in run.events)


def test_an_empty_reply_then_an_answer_is_done() -> None:
    run, _ = _run([_reply([], "end_turn"), _reply([{"type": "text", "text": "答案"}], "end_turn")])
    assert run.status == "done"


def test_an_unknown_stop_reason_is_not_an_answer() -> None:
    cut = [{"type": "text", "text": "```sql\nSELECT COUNT(*) FROM t WHERE"}]
    run, _ = _run([_reply(cut, "model_context_window_exceeded")])
    assert run.status == "error" and run.events[-1]["reason"] == "stop_reason"
    assert "model_context_window_exceeded" in run.events[-1]["detail"]
    assert not any(e["type"] == "answer" for e in run.events)


def test_a_reply_without_a_stop_reason_but_with_text_is_still_the_answer() -> None:
    run, _ = _run([_reply([{"type": "text", "text": "答案"}], None)])
    assert run.status == "done"


# ------------------------------------------------------------------ tools


@pytest.mark.parametrize("name, args", [
    ("search_catalog", {"text": "客户", "limit": None}),
    ("search_catalog", {"text": "客户", "kinds": None}),
    ("catalog_context", {"tables": [CUSTOMER], "brief": None}),
])
def test_a_null_optional_argument_reads_as_left_out(name, args) -> None:
    outcome = ToolBox(STATE, max_sql=8192).call(name, args)
    assert outcome.ok, outcome.text


def test_a_null_required_argument_is_still_refused() -> None:
    outcome = ToolBox(STATE, max_sql=8192).call("search_catalog", {"text": None})
    assert not outcome.ok


# ------------------------------------------------------------------ the service

SQL = f"SELECT COUNT(*) FROM {CUSTOMER} c WHERE c.dt='2024-01-31'"
ANSWER = (f"```sql\n{SQL}\n```\n```text\n话题：新：客户数\n问题：客户数\n结论：见 SQL\n"
          "SQL角色：段1=当前版（首版）\n```")


def _wait(run):
    while not run.done:
        time.sleep(0.005)


def test_a_follow_up_asked_the_moment_the_answer_finished_sees_its_state(monkeypatch) -> None:
    model = Scripted([_reply([{"type": "text", "text": ANSWER}], "end_turn"),
                      _reply([{"type": "text", "text": "ok"}], "end_turn")])
    service = AskService(ToolBox(STATE, max_sql=8192), model)
    from scope_lineage_service.ask import service as service_module
    answer = service_module.run_question

    def answer_then_wait(*args, **kwargs):
        answer(*args, **kwargs)
        time.sleep(0.3)  # between `finished` and the commit: another conversation's save, a reschedule

    monkeypatch.setattr(service_module, "run_question", answer_then_wait)
    conversation, run = service.ask("客户数")
    _wait(run)
    _, follow = service.ask("按月拆", conversation.id)
    _wait(follow)
    sent = model.requests[1]["messages"][0]["content"][0]["text"]
    assert SQL in sent


def test_a_stored_conversation_of_an_unexpected_shape_opens_read_only(tmp_path) -> None:
    cid = "abcDEF123"
    path = tmp_path / f"{cid}.json"
    path.write_text(json.dumps({
        "schema": "ask-store/1", "conversation": cid,
        "state": {"statements": None, "topics": [{"id": 1, "name": "x"}], "current_topic": 1},
        "turns": [{"turn": 1, "question": "q", "status": "done"}]}), encoding="utf-8")
    before = path.read_bytes()
    service = AskService(ToolBox(STATE, max_sql=8192), Scripted([]), store=Store(str(tmp_path)))
    view = service.conversation(cid)
    assert view["read_only"] is True and view["turns"][0]["question"] == "q"
    with pytest.raises(AskError) as caught:
        service.ask("q2", cid)
    assert caught.value.kind == "read_only"
    assert path.read_bytes() == before  # the record is left as it was
    assert os.path.exists(path)
