"""Two processes on one ask store: the page's server and an MCP server (here: two services).

What one process writes the other reads back before it continues a conversation; a question
running in one is never marked interrupted by the other, and the other refuses to ask in that
conversation meanwhile; a running marker left by a process that is gone does not block.
"""

from __future__ import annotations

import json
import os
import time

import pytest

from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.service import AskError, AskService
from scope_lineage_service.ask.store import Store
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def _service(state, directory, **options) -> AskService:
    return AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0), store=Store(directory), **options)


def _finish(service, conv, run):
    done = False
    while not done:
        _, done = run.wait_events(0, 5)
    for _ in range(200):
        with service._lock:
            if all(item["status"] != "running" for item in conv.turns):
                break
        time.sleep(0.01)


def _ask(service, question, conversation=None):
    conv, run = service.ask(question, conversation)
    _finish(service, conv, run)
    return conv, run


def test_a_mark_made_elsewhere_survives_a_follow_up(state, tmp_path) -> None:
    mcp, page = _service(state, tmp_path, via="mcp"), _service(state, tmp_path)
    conv, run = _ask(mcp, "客户数")
    page.mark(conv.id, run.id, "helpful")                 # the person marks it on the page
    _ask(mcp, "按月分一下", conv.id)                       # the agent follows up in its process
    document = json.loads((tmp_path / f"{conv.id}.json").read_text(encoding="utf-8"))
    assert document["turns"][0]["mark"]["level"] == "helpful"
    assert [turn["turn"] for turn in document["turns"]] == [1, 2]


def test_the_page_sees_the_turns_another_process_added(state, tmp_path) -> None:
    mcp, page = _service(state, tmp_path, via="mcp"), _service(state, tmp_path)
    conv, _ = _ask(mcp, "客户数")
    assert len(page.conversation(conv.id)["turns"]) == 1
    _ask(mcp, "按月分一下", conv.id)
    assert len(page.conversation(conv.id)["turns"]) == 2   # read again: the file changed


def test_each_turn_says_where_it_was_asked(state, tmp_path) -> None:
    mcp, page = _service(state, tmp_path, via="mcp"), _service(state, tmp_path)
    conv, _ = _ask(mcp, "客户数")
    _ask(page, "按月分一下", conv.id)
    document = json.loads((tmp_path / f"{conv.id}.json").read_text(encoding="utf-8"))
    assert [turn["via"] for turn in document["turns"]] == ["mcp", "page"]
    assert page.conversations()["conversations"][0]["via"] == "mcp"


def test_a_question_running_elsewhere_is_neither_interrupted_nor_joined(state, tmp_path) -> None:
    mcp, page = _service(state, tmp_path, via="mcp"), _service(state, tmp_path)
    conv, _ = _ask(mcp, "客户数")
    # another live process is answering in this conversation: its marker and its running turn
    document = json.loads((tmp_path / f"{conv.id}.json").read_text(encoding="utf-8"))
    document["turns"].append({"turn": 2, "run": "elsewhere", "status": "running", "question": "按月"})
    (tmp_path / f"{conv.id}.json").write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    other = os.getppid()                                   # a live pid that is not this process
    (tmp_path / f"{conv.id}.running").write_text(json.dumps({"pid": other, "run": "elsewhere"}), encoding="utf-8")

    seen = page.conversation(conv.id)
    assert seen["turns"][-1]["status"] == "running"
    assert json.loads((tmp_path / f"{conv.id}.json").read_text(encoding="utf-8"))["turns"][-1]["status"] == "running"
    with pytest.raises(AskError) as refused:
        page.ask("再问一个", conv.id)
    assert refused.value.status == 409 and refused.value.kind == "busy"
    assert next(row for row in page.conversations()["conversations"] if row["conversation"] == conv.id)["running"]


def test_a_marker_left_by_a_process_that_is_gone_does_not_block(state, tmp_path) -> None:
    mcp = _service(state, tmp_path, via="mcp")
    conv, _ = _ask(mcp, "客户数")
    document = json.loads((tmp_path / f"{conv.id}.json").read_text(encoding="utf-8"))
    document["turns"].append({"turn": 2, "run": "gone", "status": "running", "question": "按月"})
    (tmp_path / f"{conv.id}.json").write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    (tmp_path / f"{conv.id}.running").write_text(json.dumps({"pid": 2 ** 22 + 12345, "run": "gone"}), encoding="utf-8")

    page = _service(state, tmp_path)
    assert page.conversation(conv.id)["turns"][-1]["status"] == "interrupted"
    _ask(page, "再问一个", conv.id)
    assert not (tmp_path / f"{conv.id}.running").exists()


def test_the_marker_is_there_while_answering_and_gone_after(state, tmp_path) -> None:
    service = AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0.2), store=Store(tmp_path))
    conv, run = service.ask("客户数")
    marker = tmp_path / f"{conv.id}.running"
    assert json.loads(marker.read_text(encoding="utf-8"))["pid"] == os.getpid()
    _finish(service, conv, run)
    assert not marker.exists()
