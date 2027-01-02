"""The four steps of an answer: the plan tool and the item argument, the plan-first rule in
the loop, the answer block's new lines, the card's elements and the steps view."""

from __future__ import annotations

import pytest
from service_paths import LOAN

from scope_lineage_service.ask import memory, steps
from scope_lineage_service.ask.tools import PLAN, ConversationTools, ToolBox, check_input
from scope_lineage_service.state import CatalogState

PLAN_INPUT = {"kind": "写取数 SQL", "approach": "对借据求本金合计", "items": [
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
    assert table["chosen"] and table["cells"]["E1"] == ["principal_amt"] and table["cells"]["E2"] is None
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


def _verdict_of(tools, state, condition: str) -> dict:
    sql = f"SELECT COUNT(*) FROM {LOAN} l WHERE l.dt = '2024-01-31' AND {condition}"
    return steps.build(_events(tools, [("plan", PLAN_INPUT)]), {}, "", sql, state.check_sql(sql).result, state)["verdict"]


def test_a_placeholder_with_an_assumed_value_runs_and_asks_for_a_confirmation(tools, state) -> None:
    verdict = _verdict_of(tools, state, "l.loan_status IN (/* 待确认：哪些状态算未结清 */ '1', '2')")

    assert verdict["level"] == "confirm" and verdict["stop"] == []
    assert verdict["confirm"][0] == {"text": "按假设写的：哪些状态算未结清", "effect": "不是这样的话，要改这一处，数会变"}


@pytest.mark.parametrize("condition, said", [
    ("l.loan_status IN (/* 待确认：哪些状态算未结清 */ '待确认')", "还没定：哪些状态算未结清"),
    ("l.loan_no = '${loan_no}'", "还有没替换的参数：${loan_no}"),
])
def test_a_condition_with_no_value_in_it_stops_the_sql(tools, state, condition: str, said: str) -> None:
    verdict = _verdict_of(tools, state, condition)

    assert verdict["level"] == "stop" and [line["text"] for line in verdict["stop"]] == [said]
    assert "取不到行" in verdict["stop"][0]["effect"]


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
    # the search's every hit id, in rank order, rides on its result for the record
    expected = [h["id"] for h in tools.state.search("本金", None, 10).result["hits"]]
    assert results[2]["data"]["hit_ids"] == expected and expected


def test_the_plan_offers_what_is_counted_as_a_category() -> None:
    from scope_lineage_service.ask.tools import PLAN_CATEGORIES
    assert "数什么" in PLAN_CATEGORIES


def test_a_model_that_never_plans_is_let_through_after_two_refused_turns(tools) -> None:
    lookup = [("search_catalog", {"text": "本金"})]
    run = _run(tools, Script(lookup, lookup, lookup, "答案"))
    oks = [e["ok"] for e in run.events if e["type"] == "tool_result"]
    assert oks == [False, False, True] and run.events[-1]["status"] == "done"


def test_a_measure_named_by_its_column_alone_still_gets_a_view(tools, state) -> None:
    events = _events(tools, [("plan", PLAN_INPUT)])
    sql = f"SELECT SUM(l.principal_amt) FROM {LOAN} l WHERE l.dt = '2024-01-31'"
    block = memory.parse_block("\n".join([
        "话题：新：本金", "问题：q", "结论：c", "SQL角色：段1=当前版（首版）",
        f"发现：E1 — 找到；相关：{LOAN}.principal_amt", f"选表：{LOAN} — 本金在这张表"]))
    view = steps.build(events, block, "", sql, state.check_sql(sql).result, state)
    table = next(t for t in view["choice"]["tables"] if t["table"] == LOAN)
    assert table["cells"]["E1"] == ["principal_amt"]


def test_evidence_that_names_a_table_is_not_a_column() -> None:
    assert steps._columns(["db.t.c", "db.t", "x", None, "DB.T.C2"]) == ["db.t.c", "db.t.c2"]


def test_the_third_search_for_one_item_says_what_is_left_once(tools) -> None:
    tools.call("plan", PLAN_INPUT)
    texts = [tools.call("search_catalog", {"text": word, "item": "E2"}).text for word in ("逾期", "状态", "逾期状态", "到期")]
    assert ["已搜 3 次" in text for text in texts] == [False, False, True, False]
    assert "tables=" in texts[2] and "code_set" in texts[2]
    # another item counts on its own, and a new plan starts the count again
    assert "已搜" not in tools.call("search_catalog", {"text": "本金", "item": "E1"}).text
    tools.call("plan", PLAN_INPUT)
    assert ["已搜" in tools.call("search_catalog", {"text": "逾期", "item": "E2"}).text for _ in range(3)] \
        == [False, False, True]


def test_a_search_can_be_scoped_to_tables(tools) -> None:
    tools.call("plan", PLAN_INPUT)
    scoped = tools.call("search_catalog", {"text": "状态", "item": "E2", "tables": [LOAN], "limit": 50})
    assert scoped.ok and scoped.data["hit_ids"]
    # every hit lives on the table: its own id, or the table in where it lives
    for hit in tools.state.search("状态", None, 50, [LOAN]).result["hits"]:
        assert hit["id"] == LOAN or LOAN in (hit.get("where") or ""), hit
    assert set(scoped.data["hit_ids"]) <= {h["id"] for h in tools.state.search("状态", None, 500).result["hits"]}


def test_choose_needs_every_plan_item_and_comes_before_the_first_context_or_check(tools) -> None:
    tools.call("plan", PLAN_INPUT)
    missing = tools.call("choose", {"items": [{"item": "E1", "verdict": "找到", "use": [LOAN + ".loan_amount"]}],
                                    "tables": [{"table": LOAN}]})
    assert not missing.ok and "E2" in missing.text
    run = _run(tools, Script([("plan", PLAN_INPUT), ("check_sql", {"sql": f"SELECT 1 FROM {LOAN}"})],
                             [("choose", {"items": [{"item": "E1", "verdict": "找到", "use": ["沿用"]},
                                                    {"item": "E2", "verdict": "找到", "use": ["沿用"]}],
                                          "tables": [{"table": LOAN}]}),
                              ("check_sql", {"sql": f"SELECT 1 FROM {LOAN}"})], "答案"))
    results = [(e["name"], e["ok"]) for e in run.events if e["type"] == "tool_result"]
    assert results == [("plan", True), ("check_sql", False), ("choose", True), ("check_sql", True)]
    assert run.events[-1]["usage"]["tool_calls"] == 1  # neither plan nor choose counts


def test_the_first_context_waits_for_choose_too(tools) -> None:
    run = _run(tools, Script([("plan", PLAN_INPUT), ("catalog_context", {"tables": [LOAN]})],
                             [("choose", {"items": [{"item": "E1", "verdict": "找到", "use": ["沿用"]},
                                                    {"item": "E2", "verdict": "找到", "use": ["沿用"]}],
                                          "tables": [{"table": LOAN}]}),
                              ("catalog_context", {"tables": [LOAN]})], "答案"))
    results = [(e["name"], e["ok"]) for e in run.events if e["type"] == "tool_result"]
    assert results == [("plan", True), ("catalog_context", False), ("choose", True), ("catalog_context", True)]
    refused = next(e for e in run.events if e["type"] == "tool_result" and e["ok"] is False)
    assert refused["data"] == {"choose_first": True} and "catalog_context 没有执行" in refused["error"]


CLARIFY_INPUT = {"kind": "先澄清", "approach": "问得太泛，先问要看哪一项",
                 "items": [{"id": "E1", "category": "对象", "phrase": "借据", "find": "借据上的指标和状态"}]}


def test_a_clarify_first_plan_may_list_no_items_and_other_plans_still_must(tools) -> None:
    assert tools.call("plan", {**CLARIFY_INPUT, "items": []}).ok
    assert tools.call("plan", CLARIFY_INPUT).ok
    assert not tools.call("plan", {**PLAN_INPUT, "items": []}).ok


def test_a_clarify_first_answer_without_sql_says_answer_the_question_first(tools, state) -> None:
    events = _events(tools, [("plan", CLARIFY_INPUT)])
    block = memory.parse_block("\n".join([
        "话题：新：借据", "问题：q", "结论：c",
        "未决问题：要看借据的哪一项？；选项：剩余欠款合计｜按状态计数；不答按：剩余欠款合计"]))
    view = steps.build(events, block, "", None, None, state)
    assert view["plan"]["kind"] == "先澄清"
    assert view["verdict"]["level"] == "confirm" and view["verdict"]["head"] == "先回答上面这个问题"
    other = steps.build(_events(tools, [("plan", PLAN_INPUT)]), block, "", None, None, state)
    assert other["verdict"]["head"] == "这次没有写 SQL"  # only the clarify-first kind reads this way


def test_a_code_value_the_asker_gave_is_kept_and_said_so(state) -> None:
    sql = f"SELECT COUNT(*) FROM {LOAN} l WHERE l.dt = '2024-01-31' AND l.loan_status = 'ZZZ'"
    plain = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))
    assert "提问者给的" not in plain.call("check_sql", {"sql": sql}).text
    asked = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}),
                              asker=lambda: "loan_status 为 ZZZ 的借据有多少笔")
    outcome = asked.call("check_sql", {"sql": sql})
    assert "这个值是提问者给的、目录没登记" in outcome.text
    finding = next(f for f in outcome.data["findings"] if f["rule"] == "code_value_unknown")
    assert finding["asker_value"] is True and "提问者给的" in finding["message"]
    other = f"SELECT COUNT(*) FROM {LOAN} l WHERE l.dt = '2024-01-31' AND l.loan_status = 'YYY'"
    assert "提问者给的" not in asked.call("check_sql", {"sql": other}).text  # a value the asker never wrote


def test_a_placeholder_in_another_asks_sql_stops_the_answer_too(tools, state) -> None:
    clean = f"SELECT COUNT(*) FROM {LOAN} l WHERE l.dt = '2024-01-31'"
    held = clean + " AND l.x_flag IN (/* 待确认：标识对应哪一列 */ 'A')"
    events = _events(tools, [("plan", PLAN_INPUT)])
    asks = [{"topic": 2, "topic_name": "借据数", "sql": held, "check": state.check_sql(held).result}]
    view = steps.build(events, {}, "", clean, state.check_sql(clean).result, state, asks)

    assert view["verdict"]["level"] == "stop"
    assert view["verdict"]["head"] == "有的 SQL 不能直接跑"
    assert all(line["text"].startswith("#2 借据数：") for line in view["verdict"]["stop"])
