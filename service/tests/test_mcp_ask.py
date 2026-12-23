"""The MCP server's ask tools: the page's 问数 service for another agent, in memory.

The fake model plays the model (no network). ``wait`` is shortened so a slow answer comes
back as running and is picked up with ask_result; a cancelled call cancels the run.
"""

from __future__ import annotations

import json
import re

import anyio
import pytest
from mcp import Client

from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.service import AskService
from scope_lineage_service.ask.store import Store
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.cli import main as service_main
from scope_lineage_service.mcp_server import build_server
from scope_lineage_service.state import CatalogState


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def _service(state, store_dir, delay=0.0) -> AskService:
    return AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=delay), store=Store(store_dir), via="mcp")


def _ids(text: str) -> tuple[str, str]:
    found = re.match(r"conversation=(\S+) run=(\S+)", text)
    assert found, text[:200]
    return found.group(1), found.group(2)


def _session(server, steps):
    """Run ``steps(client)`` against the server in memory; return what it returns."""
    async def run():
        async with Client(server) as client:
            return await steps(client)
    return anyio.run(run)


def test_with_ask_only_the_ask_tools_and_the_pending_ones_are_offered(state, tmp_path) -> None:
    service = _service(state, tmp_path)

    async def names(client):
        return {tool.name for tool in (await client.list_tools()).tools}

    assert _session(build_server(state, service, catalog_tools=False), names) == {
        "ask", "ask_result", "list_pending", "add_pending"}
    assert {"search_catalog", "catalog_context", "query_catalog", "check_sql", "ask"} <= _session(
        build_server(state, service, catalog_tools=True), names)


def test_ask_answers_and_a_follow_up_continues_the_conversation(state, tmp_path) -> None:
    service = _service(state, tmp_path)

    async def steps(client):
        first = (await client.call_tool("ask", {"question": "客户数"})).content[0].text
        conversation, _ = _ids(first)
        second = (await client.call_tool("ask", {"question": "按月分一下", "conversation": conversation})).content[0].text
        return first, second

    first, second = _session(build_server(state, service, catalog_tools=False), steps)
    assert "turn=1 follow_up=否 status=done" in first.splitlines()[0]
    assert "—— 服务核对 ——" in first and "check-sql（服务重跑）" in first
    assert "照抄" in first.splitlines()[-1]
    assert "提问者看不到工具输出" in first
    body = first.split("===== 答案开始 =====\n", 1)[1].split("\n===== 答案结束 =====", 1)[0]
    assert body.strip() and "—— 服务核对 ——" not in body
    assert "turn=2 follow_up=是 status=done" in second.splitlines()[0]
    assert _ids(first)[0] == _ids(second)[0]
    stored = json.loads((tmp_path / f"{_ids(first)[0]}.json").read_text(encoding="utf-8"))
    assert [turn["via"] for turn in stored["turns"]] == ["mcp", "mcp"]


def test_a_slow_answer_comes_back_running_and_ask_result_picks_it_up(state, tmp_path) -> None:
    service = _service(state, tmp_path, delay=0.6)
    progress: list[str] = []

    async def on_progress(value, total, message):
        progress.append(message)

    async def steps(client):
        first = (await client.call_tool("ask", {"question": "客户数"}, progress_callback=on_progress)).content[0].text
        conversation, run = _ids(first)
        later = first
        while "status=running" in later.splitlines()[0]:
            later = (await client.call_tool("ask_result", {"conversation": conversation, "run": run, "wait": 5})).content[0].text
        return first, later

    first, later = _session(build_server(state, service, catalog_tools=False, wait=1), steps)
    assert "status=running" in first.splitlines()[0] and "ask_result(" in first and "不要重问" in first
    assert "status=done" in later.splitlines()[0] and "—— 服务核对 ——" in later
    assert progress and progress[0].startswith("第 1 步 · ")


def test_a_cancelled_call_cancels_the_run(state, tmp_path) -> None:
    service = _service(state, tmp_path, delay=0.6)

    async def steps(client):
        with anyio.move_on_after(0.5):
            await client.call_tool("ask", {"question": "客户数"})
        for _ in range(100):
            rows = service.conversations()["conversations"]
            if rows and not rows[0]["running"]:
                break
            await anyio.sleep(0.1)
        return rows

    rows = _session(build_server(state, service, catalog_tools=False, wait=30), steps)
    turn = service.conversation(rows[0]["conversation"])["turns"][0]
    assert turn["status"] == "cancelled"


def test_a_follow_up_while_answering_and_an_unknown_conversation_are_tool_errors(state, tmp_path) -> None:
    service = _service(state, tmp_path, delay=0.6)

    async def steps(client):
        first = (await client.call_tool("ask", {"question": "客户数"})).content[0].text
        conversation, _ = _ids(first)
        busy = await client.call_tool("ask", {"question": "再问", "conversation": conversation})
        gone = await client.call_tool("ask", {"question": "再问", "conversation": "nosuchconversation"})
        return busy, gone

    busy, gone = _session(build_server(state, service, catalog_tools=False, wait=1), steps)
    assert busy.is_error and "还有一题在答" in busy.content[0].text
    assert gone.is_error and "不带 conversation 重新问" in gone.content[0].text


def test_add_pending_takes_an_answer_and_skips_what_is_recorded(state, tmp_path) -> None:
    service = _service(state, tmp_path)

    async def steps(client):
        first = (await client.call_tool("ask", {"question": "客户数"})).content[0].text
        conversation, run = _ids(first)
        added = (await client.call_tool("add_pending", {"conversation": conversation, "run": run})).content[0].text
        again = (await client.call_tool("add_pending", {"conversation": conversation, "run": run})).content[0].text
        half = await client.call_tool("add_pending", {"conversation": conversation})
        return first, added, again, half

    first, added, again, half = _session(build_server(state, service, catalog_tools=False), steps)
    assert "待确认占位" in first and "add_pending(conversation=" in first
    assert re.search(r"Appended [1-9]\d* missing", added)
    assert "Appended 0 missing" in again and "Already recorded" in again
    assert half.is_error


def test_the_model_is_told_the_assistant_records_gaps_over_mcp(state, tmp_path) -> None:
    text = _service(state, tmp_path).system[0]["text"]
    assert "经 MCP" in text and "点那个按钮" not in text


def test_the_mcp_ask_options_need_ask(inputs, capsys) -> None:
    code = service_main(["mcp", str(inputs["ontology"]), "--with-catalog-tools"])
    assert code == 2 and "add --ask" in capsys.readouterr().err
    code = service_main(["mcp", str(inputs["ontology"]), "--ask", "--ask-dev-fake-model", "--ask-mcp-wait", "90"])
    assert code == 2 and "1 to 60" in capsys.readouterr().err


def test_the_command_serves_ask_over_stdio(inputs, tmp_path) -> None:
    import sys

    from mcp.client.stdio import StdioServerParameters

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "scope_lineage_service", "mcp", str(inputs["ontology"]), "--semantics",
              str(inputs["semantics"]), "--ask", "--ask-dev-fake-model", "--ask-store", str(tmp_path / "s")],
        cwd=str(inputs["ontology"].parent),
    )

    async def run():
        async with Client(params, read_timeout_seconds=60) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            result = await client.call_tool("ask", {"question": "客户数"})
            return names, result.content[0].text

    names, text = anyio.run(run)
    assert names == {"ask", "ask_result"}
    assert "status=done" in text.splitlines()[0]
    assert len(list((tmp_path / "s").glob("*.json"))) == 1


def test_the_stdio_server_keeps_http_client_logs_quiet(state, tmp_path) -> None:
    import logging

    from scope_lineage_service.mcp_server import HTTP_LOGGERS, quiet_http_logs

    build_server(state, _service(state, tmp_path), catalog_tools=False)
    quiet_http_logs()
    assert all(logging.getLogger(name).level == logging.WARNING for name in HTTP_LOGGERS)


def test_every_asks_gaps_are_told_and_recorded(state, tmp_path) -> None:
    from service_paths import CUSTOMER, LOAN
    from test_ask_memory import Replay, answer, block

    held = (f"SELECT COUNT(*) AS n FROM {CUSTOMER} c WHERE c.dt = '2024-01-31' AND c.a_flag IN (/* 待确认：甲标识 */ 'A')",
            f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt = '2024-01-31' AND l.b_flag IN (/* 待确认：乙标识 */ 'B')")
    text = answer(block("新：客户数", "SQL角色：段1=当前版；段2=另一问（新：借据数；第②问，粒度不同）"), *held)
    service = AskService(ToolBox(state, max_sql=8192), Replay(text), store=Store(tmp_path), via="mcp")

    async def steps(client):
        first = (await client.call_tool("ask", {"question": "客户数？另外借据数？"})).content[0].text
        conversation, run = _ids(first)
        ids = {"conversation": conversation, "run": run}
        second = (await client.call_tool("add_pending", {**ids, "placeholder": 2})).content[0].text
        both = (await client.call_tool("add_pending", ids)).content[0].text
        beyond = await client.call_tool("add_pending", {**ids, "placeholder": 3})
        return first, second, both, beyond

    first, second, both, beyond = _session(build_server(state, service, catalog_tools=False), steps)
    assert "待确认占位 2 处" in first and "另一问 #2 借据数" in first
    assert "Appended 1 missing" in second
    assert "Appended 1 missing" in both and "乙标识" in both  # the second was already recorded
    assert beyond.is_error
