"""The ask store as an application's history: a default place, a list, titles, delete to trash."""

from __future__ import annotations

import json
import os
import threading
import time

import pytest

from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.service import AskError, AskService
from scope_lineage_service.ask.store import Store, default_directory
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def _service(state, store=None, **options) -> AskService:
    return AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0), store=store, **options)


def _ask(service, question, conversation=None):
    conv, run = service.ask(question, conversation)
    done = False
    while not done:
        _, done = run.wait_events(0, 5)
    for _ in range(200):
        with service._lock:
            if all(item["status"] != "running" for item in conv.turns):
                break
        time.sleep(0.01)
    return conv


# ---------------------------------------------------------------------- the default place


def test_the_default_place_is_under_the_home_one_folder_per_catalog(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SCOPE_LINEAGE_HOME", str(tmp_path / "home"))
    (tmp_path / "a" / "目录").mkdir(parents=True)
    (tmp_path / "b" / "目录").mkdir(parents=True)
    first = default_directory(tmp_path / "a" / "目录" / "ontology.json")
    second = default_directory(tmp_path / "b" / "目录" / "ontology.json")

    assert first.parent == tmp_path / "home" / "ask" and second.parent == first.parent
    assert first.name.startswith("目录-") and second.name.startswith("目录-") and first != second
    assert default_directory(tmp_path / "a" / "目录" / "ontology.json") == first   # stable


def test_without_the_variable_the_place_is_under_the_user_home(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("SCOPE_LINEAGE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert default_directory(tmp_path / "x" / "ontology.json").parent == tmp_path / ".scope-lineage" / "ask"


# ---------------------------------------------------------------------- the list


def test_the_list_is_newest_first_with_a_title_from_the_first_question(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    old = _ask(service, "客户数")
    _ask(service, "按性别分", old.id)
    time.sleep(0.02)
    new = _ask(service, "上个月新增了多少客户，按渠道拆开看一下，再按月份汇总，最后给出环比变化的写法")

    listed = service.conversations()
    assert listed["stored"] is True
    rows = listed["conversations"]
    assert [row["conversation"] for row in rows] == [new.id, old.id]
    assert rows[1]["title"] == "客户数" and rows[1]["turns"] == 2 and rows[1]["last_question"] == "按性别分"
    assert len(rows[0]["title"]) <= 40 and rows[0]["title"].startswith("上个月新增了多少客户")
    assert rows[0]["owner"] and rows[0]["read_only"] is False and rows[0]["running"] is False


def test_the_list_survives_a_restart_and_skips_files_it_cannot_read(state, tmp_path, caplog) -> None:
    directory = tmp_path / "s"
    first = _ask(_service(state, Store(directory)), "客户数")
    (directory / "broken.json").write_text("{not json", encoding="utf-8")
    (directory / "old.json").write_text(json.dumps({"schema": "ask-store/0", "conversation": "old",
                                                    "turns": [{"turn": 1, "question": "旧的"}]}))

    rows = _service(state, Store(directory)).conversations()["conversations"]
    by_id = {row["conversation"]: row for row in rows}
    assert set(by_id) == {first.id, "old"}
    assert by_id["old"]["read_only"] is True and by_id["old"]["title"] == "旧的"
    assert "broken.json" in caplog.text


def test_the_list_rereads_a_file_only_when_it_changed(state, tmp_path) -> None:
    store = Store(tmp_path / "s")
    service = _service(state, store)
    conv = _ask(service, "客户数")
    assert service.conversations()["conversations"][0]["turns"] == 1
    _ask(service, "按性别分", conv.id)
    assert service.conversations()["conversations"][0]["turns"] == 2


def test_without_a_store_the_list_is_the_conversations_in_memory(state) -> None:
    service = _service(state)
    conv = _ask(service, "客户数")
    listed = service.conversations()
    assert listed["stored"] is False and [row["conversation"] for row in listed["conversations"]] == [conv.id]


# ---------------------------------------------------------------------- titles, owner


def test_a_title_is_kept_across_a_restart(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv = _ask(service, "客户数")
    row = service.rename(conv.id, "  月度客户数  ")
    assert row["title"] == "月度客户数"

    again = _service(state, Store(tmp_path / "s"))
    assert again.conversations()["conversations"][0]["title"] == "月度客户数"
    _ask(again, "按性别分", conv.id)   # a later turn keeps the title
    assert again.conversations()["conversations"][0]["title"] == "月度客户数"
    document = json.loads((tmp_path / "s" / f"{conv.id}.json").read_text(encoding="utf-8"))
    assert document["title"] == "月度客户数" and document["owner"]


@pytest.mark.parametrize("title", ["", "   ", "x" * 81])
def test_a_title_is_one_to_eighty_characters(state, tmp_path, title) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv = _ask(service, "客户数")
    with pytest.raises(AskError) as refused:
        service.rename(conv.id, title)
    assert refused.value.status == 400


def test_an_older_record_is_not_renamed(state, tmp_path) -> None:
    (tmp_path / "old.json").write_text(json.dumps({"schema": "ask-store/0", "conversation": "old", "turns": []}))
    with pytest.raises(AskError) as refused:
        _service(state, Store(tmp_path)).rename("old", "新名字")
    assert refused.value.status == 409 and refused.value.kind == "read_only"


def test_a_record_without_title_or_owner_is_listed_and_continued(state, tmp_path) -> None:
    store = Store(tmp_path / "s")
    service = _service(state, store)
    conv = _ask(service, "客户数")
    path = tmp_path / "s" / f"{conv.id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document.pop("owner")
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    again = _service(state, Store(tmp_path / "s"))
    assert again.conversations()["conversations"][0]["owner"] is None
    _ask(again, "按性别分", conv.id)
    assert len(json.loads(path.read_text(encoding="utf-8"))["turns"]) == 2


# ---------------------------------------------------------------------- delete


def test_delete_moves_the_record_to_the_trash(state, tmp_path) -> None:
    directory = tmp_path / "s"
    service = _service(state, Store(directory))
    conv = _ask(service, "客户数")

    assert service.delete(conv.id)["deleted"] is True
    assert not (directory / f"{conv.id}.json").exists()
    assert (directory / "trash" / f"{conv.id}.json").is_file()
    assert service.conversations()["conversations"] == []
    with pytest.raises(AskError) as gone:
        service.conversation(conv.id)
    assert gone.value.status == 404
    if os.name == "posix":
        assert oct(os.stat(directory / "trash").st_mode & 0o777) == "0o700"


def test_deleting_twice_keeps_both_copies_in_the_trash(state, tmp_path) -> None:
    directory = tmp_path / "s"
    store = Store(directory)
    for _ in range(2):
        store.save({"conversation": "same", "created": "x", "state": {}, "turns": []})
        assert store.delete("same") is True
    assert len(list((directory / "trash").glob("same*.json"))) == 2


def test_a_conversation_still_answering_is_not_deleted(state, tmp_path) -> None:
    gate = threading.Event()

    class Slow(FakeModel):
        def turn(self, *args, **kwargs):
            gate.wait(5)
            return super().turn(*args, **kwargs)

    service = AskService(ToolBox(state, max_sql=8192), Slow(state, delay=0), store=Store(tmp_path / "s"))
    conv, run = service.ask("客户数")
    try:
        with pytest.raises(AskError) as busy:
            service.delete(conv.id)
        assert busy.value.status == 409 and busy.value.kind == "busy"
        assert service.conversations()["conversations"][0]["running"] is True
    finally:
        gate.set()
        while not run.wait_events(0, 5)[1]:
            pass


def test_delete_of_an_unknown_or_malformed_id(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    for bad, status in (("nope", 404), ("../x", 404)):
        with pytest.raises(AskError) as refused:
            service.delete(bad)
        assert refused.value.status == status


def test_without_a_store_delete_forgets_the_conversation(state) -> None:
    service = _service(state)
    conv = _ask(service, "客户数")
    service.delete(conv.id)
    assert service.conversations()["conversations"] == []


# ---------------------------------------------------------------------- the options


def _args(*extra):
    from scope_lineage_service.cli import _parser
    return _parser().parse_args(["http", *extra])


def test_without_options_the_store_is_on_in_the_default_place(state, inputs, tmp_path, monkeypatch) -> None:
    from scope_lineage_service.cli import _ask_service

    monkeypatch.setenv("SCOPE_LINEAGE_HOME", str(tmp_path / "home"))
    service, notice = _ask_service(_args(str(inputs["ontology"]), "--ask-dev-fake-model"), state)
    expected = default_directory(inputs["ontology"])
    assert isinstance(service.store, Store) and service.store.directory == expected
    assert str(expected) in notice and "--no-ask-store" in notice


def test_no_ask_store_keeps_conversations_in_memory(state, inputs, tmp_path, monkeypatch) -> None:
    from scope_lineage_service.cli import _ask_service

    monkeypatch.setenv("SCOPE_LINEAGE_HOME", str(tmp_path / "home"))
    service, notice = _ask_service(_args(str(inputs["ontology"]), "--ask-dev-fake-model", "--no-ask-store"), state)
    assert service.store is None and "memory only" in notice
    assert not (tmp_path / "home").exists()


def test_ask_store_and_no_ask_store_together_are_refused(inputs, tmp_path, capsys) -> None:
    from scope_lineage_service.cli import main

    code = main(["http", str(inputs["ontology"]), "--ask-dev-fake-model", "--ask-store", str(tmp_path / "s"),
                 "--no-ask-store"])
    assert code == 2 and "--no-ask-store" in capsys.readouterr().err


@pytest.mark.parametrize("option", [["--no-ask-store"], ["--ask-allow-remote"]])
def test_the_history_options_need_ask(inputs, capsys, option) -> None:
    from scope_lineage_service.cli import main

    assert main(["http", str(inputs["ontology"]), *option]) == 2
    assert option[0] in capsys.readouterr().err


# ---------------------------------------------------------------------- HTTP


def _serve(state, ask, **options):
    from scope_lineage_service.http_server import make_server

    httpd = make_server(state, host="127.0.0.1", port=0, quiet=True, max_body=8192, ask=ask, **options)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    return httpd


def _call(httpd, method, path, payload=None, **params):
    import http.client
    from urllib.parse import urlencode

    host, port = httpd.server_address[:2]
    connection = http.client.HTTPConnection(host, port, timeout=10)
    headers = {"Host": f"127.0.0.1:{port}", "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    connection.request(method, path + ("?" + urlencode(params) if params else ""), body=body, headers=headers)
    response = connection.getresponse()
    data = json.loads(response.read() or b"null")
    connection.close()
    return response.status, data


@pytest.fixture
def history_server(state, tmp_path):
    service = _service(state, Store(tmp_path / "s"))
    httpd = _serve(state, service)
    yield httpd, service
    httpd.shutdown()
    httpd.server_close()


def test_the_list_rename_and_delete_endpoints(history_server) -> None:
    httpd, service = history_server
    conv = _ask(service, "客户数")

    status, body = _call(httpd, "GET", "/api/ask/conversations")
    assert status == 200 and body["stored"] is True
    assert [row["conversation"] for row in body["conversations"]] == [conv.id]
    status, body = _call(httpd, "POST", "/api/ask/conversation/title", {"conversation": conv.id, "title": "月度"})
    assert status == 200 and body["title"] == "月度"
    status, body = _call(httpd, "GET", "/api/ask/conversation", conversation=conv.id)
    assert body["title"] == "月度"
    status, body = _call(httpd, "POST", "/api/ask/conversation/delete", {"conversation": conv.id})
    assert status == 200 and body["deleted"] is True
    assert _call(httpd, "GET", "/api/ask/conversations")[1]["conversations"] == []
    assert _call(httpd, "POST", "/api/ask/conversation/delete", {"conversation": conv.id})[0] == 404


def test_the_endpoints_check_their_input(history_server) -> None:
    httpd, service = history_server
    conv = _ask(service, "客户数")
    assert _call(httpd, "POST", "/api/ask/conversation/title", {"conversation": conv.id})[0] == 400
    assert _call(httpd, "POST", "/api/ask/conversation/title", {"conversation": conv.id, "title": ""})[0] == 400
    assert _call(httpd, "POST", "/api/ask/conversation/delete", {})[0] == 400
    assert _call(httpd, "GET", "/api/ask/conversations", limit="x")[0] == 400


def test_the_list_takes_a_limit(history_server) -> None:
    httpd, service = history_server
    for question in ("一", "二", "三"):
        _ask(service, question)
    status, body = _call(httpd, "GET", "/api/ask/conversations", limit="2")
    assert status == 200 and len(body["conversations"]) == 2 and body["total"] == 3


def test_the_endpoint_list_names_the_history_endpoints(history_server) -> None:
    httpd, _ = history_server
    paths = {item["path"] for item in _call(httpd, "GET", "/api")[1]["endpoints"]}
    assert {"/api/ask/conversations", "/api/ask/conversation/title", "/api/ask/conversation/delete"} <= paths


def test_a_server_others_reach_refuses_the_history_unless_allowed(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv = _ask(service, "客户数")
    refusing = _serve(state, service, allow_hosts=("tunnel.example",))
    allowing = _serve(state, service, allow_hosts=("tunnel.example",), ask_allow_remote=True)
    try:
        for method, path, payload in (("GET", "/api/ask/conversations", None),
                                      ("POST", "/api/ask/conversation/title", {"conversation": conv.id, "title": "x"}),
                                      ("POST", "/api/ask/conversation/delete", {"conversation": "nope"})):
            status, body = _call(refusing, method, path, payload)
            assert status == 403 and body["error"]["kind"] == "forbidden_remote", path
            assert "--ask-allow-remote" in body["error"]["message"]
        assert _call(allowing, "GET", "/api/ask/conversations")[0] == 200
    finally:
        for httpd in (refusing, allowing):
            httpd.shutdown()
            httpd.server_close()


def test_a_question_after_a_restart_is_still_a_follow_up(state, tmp_path) -> None:
    first = _ask(_service(state, Store(tmp_path / "s")), "客户数")
    again = _service(state, Store(tmp_path / "s"))   # the server restarted: the brief was in memory only
    conv, run = again.ask("按月分一下", first.id)
    started = next(event for event in run.events if event["type"] == "started")
    assert started["follow_up"] is True
    assert again.conversation(conv.id)["runs"][0]["follow_up"] is True
    fresh, run = again.ask("另一个问题")
    assert next(e for e in run.events if e["type"] == "started")["follow_up"] is False
