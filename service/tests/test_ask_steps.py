"""The four steps of an answer: the plan tool and the item argument, the plan-first rule in
the loop, the answer block's new lines, the card's elements and the steps view."""

from __future__ import annotations

import pytest
from service_paths import LOAN

from scope_lineage_service.ask import memory, steps
from scope_lineage_service.ask.tools import PLAN, ConversationTools, ToolBox, check_input
from scope_lineage_service.state import CatalogState

PLAN_INPUT = {"kind": "要数", "approach": "对借据求本金合计", "items": [
    {"id": "E1", "category": "度量", "phrase": "本金合计", "find": "本金在哪一列", "terms": ["本金"]},
    {"id": "E2", "category": "筛选", "phrase": "逾期的", "find": "状态列", "terms": ["逾期", "状态"]}]}


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


@pytest.fixture
def tools(state) -> ConversationTools:
    return ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))


def test_the_plan_tool_is_offered_first_and_checks_its_items(tools) -> None:
    names = [tool["name"] for tool in tools.definitions()]
    assert names[0] == "plan"
    assert check_input(PLAN["input_schema"], PLAN_INPUT) is None
    bad = {**PLAN_INPUT, "items": [{"id": "E1", "category": "别的", "phrase": "x", "find": "y"}]}
    assert "must be one of" in check_input(PLAN["input_schema"], bad)
    missing = {**PLAN_INPUT, "items": [{"id": "E1", "category": "度量", "phrase": "x"}]}
    assert "find is required" in check_input(PLAN["input_schema"], missing)
    assert not tools.call("plan", {**PLAN_INPUT, "items": []}).ok
    assert tools.call("plan", PLAN_INPUT).ok


def test_item_is_a_panel_argument_the_catalog_tools_never_see(tools) -> None:
    search = next(t for t in tools.definitions() if t["name"] == "search_catalog")
    assert "item" in search["input_schema"]["properties"]
    assert next(t for t in tools.toolbox.definitions() if t["name"] == "search_catalog")[
        "input_schema"]["properties"].get("item") is None  # the MCP tool is unchanged
    assert tools.call("search_catalog", {"text": "本金", "item": "E1"}).ok


def test_the_new_block_lines_are_read_and_the_card_shows_the_elements() -> None:
    text = "\n".join(["话题：新：本金", "问题：q", "结论：c", "SQL角色：段1=当前版（首版）",
                      f"表：{LOAN} — 一行是一笔借据", "关联：无",
                      "发现：E1 — 找到；相关：attr:loan.principal", "选表：x — y", "没选：a — b",
                      "取：principal_amt — 本金", "算：SUM — 求和",
                      "条件：l.dt = '2024-01-31' — 取数：快照只取一个分区", "没加：状态 — 都算"])
    parsed = memory.parse_block(text)
    assert parsed["findings"] == ["E1 — 找到；相关：attr:loan.principal"]
    assert parsed["takes"] == ["principal_amt — 本金"] and parsed["calcs"] == ["SUM — 求和"]
    assert parsed["without"] == ["状态 — 都算"] and parsed["unchosen"] == ["a — b"]
    assert parsed["conditions"] == ["l.dt = '2024-01-31' — 取数：快照只取一个分区"]  # the condition stays first
    answer = f"答。\n```sql\nSELECT 1 FROM {LOAN}\n```\n```text\n{text}\n```"
    out = memory.apply_turn(memory.new_state(), turn=1, question="q", answer=answer, segments=[f"SELECT 1 FROM {LOAN}"],
                            user_messages={1: "q"}, check=lambda sql: (None, None), catalog="c", plan=PLAN_INPUT)
    card = memory.render_card(out["state"], turn=2)
    assert "- E1 度量「本金合计」→ 本金在哪一列" in card
    assert "取数：快照只取一个分区" in card


def test_a_finding_line_splits_into_its_parts() -> None:
    found = steps.parse_finding("E2 — 近似；相关：attr:a.b、t.x.c；不相关：attr:z.y（另一件事、不是它）；搜过：甲、乙")
    assert found["item"] == "E2" and found["verdict"] == "近似"
    assert found["related"] == ["attr:a.b", "t.x.c"]
    assert found["unrelated"] == ["attr:z.y（另一件事、不是它）"]
    assert found["searched"] == ["甲", "乙"]


def _events(tools, calls):
    events = []
    for number, (name, args) in enumerate(calls):
        outcome = tools.call(name, args)
        events += [{"type": "tool_call", "id": f"t{number}", "name": name, "input": args},
                   {"type": "tool_result", "id": f"t{number}", "name": name, "ok": outcome.ok, "data": outcome.data}]
    return events


def test_the_steps_view_fills_the_table_from_the_catalog_and_says_what_is_open(tools, state) -> None:
    events = _events(tools, [("plan", PLAN_INPUT), ("search_catalog", {"text": "本金", "item": "E1"}),
                             ("search_catalog", {"text": "逾期 状态", "item": "E2"})])
    sql = f"SELECT SUM(l.principal_amt) FROM {LOAN} l WHERE l.dt = '2024-01-31'"
    block = memory.parse_block("\n".join([
        "话题：新：本金", "问题：q", "结论：c", "SQL角色：段1=当前版（首版）",
        "发现：E1 — 找到；相关：attr:loan.principal", "发现：E2 — 没找到；搜过：逾期、状态",
        f"选表：{LOAN} — 本金在这张表", "取：principal_amt — attr:loan.principal",
        "条件：l.dt = '2024-01-31' — 取数：快照只取一个分区"]))
    check = state.check_sql(sql).result
    view = steps.build(events, block, "", sql, check, state)

    assert view["plan"]["approach"] == "对借据求本金合计" and [i["id"] for i in view["plan"]["items"]] == ["E1", "E2"]
    table = next(t for t in view["choice"]["tables"] if t["table"] == LOAN)
    assert table["chosen"] and table["cells"]["E1"] == ["principal_amt"] and table["cells"]["E2"] == []
    assert view["method"]["conditions"][0]["group"] == "取数需要的"
    assert view["verdict"]["level"] == "confirm"
    assert any("「逾期的」目录里没找到" in c["text"] for c in view["verdict"]["confirm"])
    assert view["format"] == []


def test_a_placeholder_stops_the_sql_and_an_old_answer_has_no_steps_view(tools, state) -> None:
    sql = (f"SELECT COUNT(*) FROM {LOAN} l WHERE l.dt = '2024-01-31' "
           "AND l.x_flag IN (/* 待确认：标识对应哪一列 */ 'A')")
    check = state.check_sql(sql).result
    events = _events(tools, [("plan", PLAN_INPUT)])
    view = steps.build(events, {}, "", sql, check, state)
    assert view["verdict"]["level"] == "stop" and view["verdict"]["head"] == "不能直接跑"
    assert "没写「选表」" in view["format"]
    assert steps.build([], {"conditions": ["x — y"]}, "", sql, check, state) is None


class Script:
    """A model that plays a fixed list of turns: a list of tool calls, or the answer text."""

    name = "script"

    def __init__(self, *turns):
        self.turns = list(turns)

    def turn(self, request, should_stop):
        step = self.turns.pop(0)
        if isinstance(step, str):
            return {"content": [{"type": "text", "text": step}], "stop_reason": "end_turn",
                    "stop_details": None, "usage": {}, "model": "script"}
        return {"content": [{"type": "tool_use", "id": f"t{len(self.turns)}_{n}", "name": name, "input": args}
                            for n, (name, args) in enumerate(step)],
                "stop_reason": "tool_use", "stop_details": None, "usage": {}, "model": "script"}


def _run(tools, model):
    from scope_lineage_service.ask.loop import Limits, Run, run_question
    run = Run("r1", "q")
    run_question(run, model, tools, [{"type": "text", "text": "s"}], Limits())
    return run


def test_the_loop_runs_no_lookup_before_the_plan_and_does_not_count_the_plan(tools) -> None:
    run = _run(tools, Script([("search_catalog", {"text": "本金"})],
                             [("plan", PLAN_INPUT), ("search_catalog", {"text": "本金", "item": "E1"})], "答案"))
    results = [e for e in run.events if e["type"] == "tool_result"]
    assert [(r["name"], r["ok"]) for r in results] == [("search_catalog", False), ("plan", True), ("search_catalog", True)]
    assert results[0]["data"] == {"plan_first": True}
    finished = run.events[-1]
    assert finished["type"] == "finished" and finished["usage"]["tool_calls"] == 1


def test_a_model_that_never_plans_is_let_through_after_two_refused_turns(tools) -> None:
    lookup = [("search_catalog", {"text": "本金"})]
    run = _run(tools, Script(lookup, lookup, lookup, "答案"))
    oks = [e["ok"] for e in run.events if e["type"] == "tool_result"]
    assert oks == [False, False, True] and run.events[-1]["status"] == "done"
