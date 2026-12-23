"""The ask panel's pure JavaScript (askview.js), run with node when it is on PATH.

As in ``test_service_page_js.py``: node imports the page's own module and prints JSON; the
assertions are Python. The events fed to the view model come from a real run of the loop
with the development fake model over the demo catalog, so the shapes are the server's.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources

import pytest
from service_paths import CUSTOMER

from scope_lineage_service.ask import walk
from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.loop import Limits, Run, run_question
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.state import CatalogState

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not on PATH")


def _call(function: str, *args):
    static = resources.files("scope_lineage_service") / "static"
    module = static.joinpath("askview.js").as_uri()
    arguments = ", ".join(json.dumps(arg, ensure_ascii=False) for arg in args)
    script = (f"import * as view from '{module}';\n"
              f"console.log(JSON.stringify(view.{function}({arguments})));")
    done = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True,
                          text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))


def test_placeholders_are_the_ones_check_sql_finds(state) -> None:
    sql = (
        f"SELECT COUNT(*) FROM {CUSTOMER} c -- 待确认：按哪天的状态\n"
        "WHERE c.gender_cd IN (/* 待确认：性别码还有哪些值 */ 'F', 'M')\n"
        "  AND c.note <> '/* 待确认：字符串里的不算 */'\n"
        "  AND c.name <> 'it''s -- 待确认：也不算'\n"
        "  AND /* 普通注释 */ /* 待确认:半角冒号也算 */ 1 = 1"
    )
    found = _call("extractPlaceholders", sql)
    server = [item["text"] for item in state.check_sql(sql).result["placeholders"]]

    assert [item["text"] for item in found] == ["按哪天的状态", "性别码还有哪些值", "半角冒号也算"]
    assert sorted(server) == sorted(item["text"] for item in found)


def test_the_brief_splits_into_its_labelled_lines() -> None:
    brief = (
        "问题：上月新增客户数\n结论：见 SQL\nSQL：SELECT COUNT(*)\nFROM t\n"
        "表：db.t — 一行是一个客户\n关联：无\n"
        "条件：t.dt = '2024-01-31' — db.t · 目录 · 分区\n条件：t.status = 'A' — 约束 c1\n"
        "假设：无\n待确认：注销的算不算 — status；无；未记入\ncheck-sql：错误 0，警告 1"
    )
    parsed = _call("parseBrief", brief)

    assert parsed["question"] == "上月新增客户数" and parsed["sql"] == "SELECT COUNT(*)\nFROM t"
    assert parsed["conditions"] == [
        {"text": "t.dt = '2024-01-31'", "basis": "db.t · 目录 · 分区"},
        {"text": "t.status = 'A'", "basis": "约束 c1"},
    ]
    assert parsed["tables"] == [{"text": "db.t", "basis": "一个客户"}]
    assert parsed["joins"] == [] and parsed["assumptions"] == []
    assert parsed["pending"] == ["注销的算不算 — status；无；未记入"]


def test_a_real_run_becomes_the_view_model(state) -> None:
    job = Run("r", "客户数")
    tools = ToolBox(state, max_sql=8192)
    run_question(job, FakeModel(state, delay=0), tools, walk.system_blocks(True), Limits())
    vm = _call("viewModel", job.events)

    assert vm["status"] == "done" and vm["question"] == "客户数"
    tools_used = [step["name"] for step in vm["steps"] if step["kind"] == "tool"]
    assert tools_used == ["search_catalog", "query_catalog", "search_catalog", "catalog_context",
                          "check_sql"]
    assert all(step["done"] and step["ok"] for step in vm["steps"] if step["kind"] == "tool")
    assert vm["candidates"] and vm["taken"]["tables"]
    assert [check["round"] for check in vm["checks"]] == [1]
    assert vm["answer"]["sql"] and vm["answer"]["placeholders"][0]["column"]
    assert vm["answer"]["parsed"]["question"] == "客户数"
    notes = [step["text"] for step in vm["steps"] if step["kind"] == "note"]
    assert vm["answer"]["text"] not in notes  # the answer is shown once, as the answer
    assert vm["usage"]["turns"] == 5 and vm["usage"]["tool_calls"] == 5


def test_without_the_server_list_placeholders_come_from_the_sql() -> None:
    events = [
        {"seq": 1, "type": "started", "question": "q", "follow_up": False, "t": 0},
        {"seq": 2, "type": "answer", "text": "x", "sql": "SELECT /* 待确认：口径 */ 1",
         "brief": "问题：q", "brief_missing": False, "placeholders": [],
         "placeholder_check_error": "parse error", "t": 1},
        {"seq": 3, "type": "finished", "status": "done", "reason": None, "detail": None,
         "usage": None, "t": 1.5},
    ]
    vm = _call("viewModel", events)

    assert vm["answer"]["placeholders"] == [{"text": "口径", "table": None, "column": None}]
    assert vm["elapsed"] == 1.5


def test_a_finished_event_that_was_not_stored_reaches_the_view() -> None:
    base = [{"seq": 1, "type": "started", "question": "q", "follow_up": False, "t": 0}]
    stored = _call("viewModel", base + [{"seq": 2, "type": "finished", "status": "done", "t": 1}])
    held = _call("viewModel", base + [{"seq": 2, "type": "finished", "status": "done", "t": 1,
                                       "store_problem": "这次的改动没有存进历史：记录文件正被别的程序打开。"}])
    assert stored["storeProblem"] is None
    assert held["storeProblem"].startswith("这次的改动没有存进历史")


def test_the_question_length_shows_the_limit_and_asks_for_parts_when_over() -> None:
    empty = _call("questionLength", "", 20000)
    assert empty == {"chars": 0, "limit": 20000, "over": False, "text": ""}  # the limit is in the placeholder

    short = _call("questionLength", "字" * 15999, 20000)
    assert short["text"] == ""
    near = _call("questionLength", "字" * 16000, 20000)
    assert near["text"] == "已 16000 字，最多 20000 字。"

    fits = _call("questionLength", "  " + "字" * 20000 + "\n", 20000)  # trimmed, as the server does
    assert fits["chars"] == 20000 and not fits["over"] and "已 20000 字" in fits["text"]

    over = _call("questionLength", "字" * 20001, 20000)
    assert over["over"] and "请分段贴" in over["text"] and "20001" in over["text"]

    # an older server's status has no limit: the page assumes this server's
    assert _call("questionLength", "x", None)["limit"] == 20000


def test_a_click_records_the_gap_with_or_without_a_definition() -> None:
    hole = {"text": "注销的算不算", "table": "db.t", "column": "status"}

    assert _call("pendingPayload", hole, "上月客户数", "  ") == {
        "question": "上月客户数", "missing": "注销的算不算", "unless_recorded": True,
        "tables": ["db.t"], "columns": ["db.t.status"]}
    assert _call("pendingPayload", hole, "q", "只算 A")["proposed"] == "只算 A"
    loose = _call("pendingPayload", {"text": "", "table": None, "column": None}, "q", "")
    assert loose == {"question": "q", "missing": "（占位没写缺什么）", "unless_recorded": True}


def test_a_word_found_only_approximately_is_recorded_as_a_term_gap() -> None:
    payload = _call("termPayload", "银行标识", {"id": "attr:loan.partner_cd", "name": "合作方代码"}, "q")
    assert payload == {"question": "q", "missing": "「银行标识」是不是「合作方代码」（attr:loan.partner_cd）",
                       "term": "银行标识", "proposed": "银行标识 = attr:loan.partner_cd", "gap_type": "term",
                       "unless_recorded": True}


def test_the_page_says_when_someone_already_recorded_the_gap() -> None:
    assert _call("pendingResult", 201, {"appended": 1}) == {"done": True, "text": "已记入待确认文件。"}
    recorded = {"appended": 0, "lines": [], "recorded": {
        "missing": "注销的算不算", "hits": 2, "dates": {"first": "2026-11-20", "last": "2026-11-21"},
        "proposed": ["只算 A"]}}
    said = _call("pendingResult", 200, recorded)
    assert said["done"] and said["text"].startswith("已有人记过（2 次，最近 2026-11-21）")
    assert "只算 A" in said["text"]
    assert _call("pendingResult", 422, {"error": {"message": "x"}}) == {"done": False, "text": None}


def test_usage_reads_as_one_line() -> None:
    usage = {"input_tokens": 1200, "output_tokens": 110, "cache_creation_input_tokens": 5200,
             "cache_read_input_tokens": 50000, "turns": 2, "tool_calls": 1}

    assert _call("usageText", usage) == (
        "输入 1,200 · 缓存读 50,000 · 缓存写 5,200 · 输出 110 · 2 轮 · 1 次工具调用")
    assert _call("usageText", None) == ""


# ------------------------------------------------------------------ several models

MODELS = [
    {"id": "first", "label": "First", "provider": "anthropic", "available": True, "reason": None,
     "default": False, "fake": False},
    {"id": "second", "label": "Second", "provider": "openai-compatible", "available": True,
     "reason": None, "default": True, "fake": False},
    {"id": "third", "label": "Third", "provider": "openai-compatible", "available": False,
     "reason": "its API key variable (api_key_env) is not set", "default": False, "fake": False},
]


@pytest.mark.parametrize(
    ("remembered", "picked"),
    [("first", "first"), (None, "second"), ("third", "second"), ("gone", "second")],
)
def test_the_picker_starts_on_the_remembered_model_when_it_can_answer(remembered, picked) -> None:
    assert _call("pickModel", MODELS, remembered) == picked


def test_with_the_default_unavailable_the_first_usable_model_is_picked() -> None:
    models = [dict(MODELS[2], default=True), MODELS[0]]

    assert _call("pickModel", models, None) == "first"
    assert _call("pickModel", [MODELS[2]], None) is None


def test_the_option_text_says_why_a_model_cannot_answer() -> None:
    assert _call("modelOptionText", MODELS[0]) == "First"
    assert _call("modelOptionText", MODELS[2]) == "Third（不可用：its API key variable (api_key_env) is not set）"


def test_the_view_model_names_the_model_that_answered() -> None:
    events = [
        {"seq": 1, "type": "started", "question": "q", "follow_up": False, "model": "example-model",
         "model_id": "second", "model_label": "Second", "t": 0},
        {"seq": 2, "type": "finished", "status": "done", "model_id": "second", "reason": None,
         "detail": None, "usage": {"input_tokens": 3, "output_tokens": 4, "estimated": True}, "t": 1},
    ]
    vm = _call("viewModel", events)

    assert vm["modelId"] == "second" and vm["modelLabel"] == "Second" and vm["model"] == "example-model"
    assert _call("usageText", vm["usage"]).endswith("（估算）")


def test_the_answer_shows_its_topic_version_notices_and_what_is_in_effect() -> None:
    memory = {
        "turn": 3, "topic": 1, "topic_name": "客户数", "version": 3, "new_version": 3, "block": "ok",
        "problems": [], "sql_missing": False,
        "notices": ["这次没有沿用你第 2 轮说的「只算有效客户」，要不要加上？"],
        "view": {"statements": [{"turn": 2, "text": "只算有效客户", "topic": 1, "pending": False},
                                {"turn": 3, "text": "整句", "topic": 1, "pending": True}],
                 "params": ["期间 = 2026-10"], "conditions": ["c.dt — 本体"]},
    }
    shown = _call("memoryView", memory)

    assert shown == {"tag": "话题 #1 客户数 · SQL v3（新版）", "notices": memory["notices"],
                     "statements": ["第 2 轮「只算有效客户」", "待定 第 3 轮「整句」"],
                     "assumptions": ["期间 = 2026-10", "c.dt — 本体"], "problem": None, "asks": []}
    missing = _call("memoryView", {**memory, "block": "missing"})
    assert "没有交回增量块" in missing["problem"]
    assert _call("memoryView", None) is None
    events = [{"seq": 1, "type": "started", "question": "q", "t": 0},
              {"seq": 2, "type": "answer", "text": "x", "sql": None, "brief": "话题：#1\n问题：q",
               "brief_missing": False, "placeholders": [], "memory": memory, "t": 1}]
    assert _call("viewModel", events)["answer"]["memory"]["tag"] == shown["tag"]


def test_the_answer_shows_every_ask_with_its_topic_version_sql_and_placeholders() -> None:
    hole = {"text": "口径", "table": "d.t", "column": "c"}
    memory = {"turn": 1, "topic": 1, "topic_name": "客户数", "version": 1, "new_version": 1, "block": "ok",
              "notices": [], "view": {}, "asks": [
                  {"topic": 2, "topic_name": "借据数", "version": 1, "new_version": 1, "note": "第②问，粒度不同",
                   "sql": "SELECT 2", "placeholders": [hole], "check": "错误 0，警告 0，提示 0"}]}
    shown = _call("memoryView", memory)

    assert shown["asks"] == [{"tag": "话题 #2 借据数 · SQL v1（新版）", "note": "第②问，粒度不同", "sql": "SELECT 2",
                              "check": "错误 0，警告 0，提示 0", "placeholders": [hole]}]


def test_the_increment_blocks_new_lines_do_not_run_into_the_conclusion() -> None:
    parsed = _call("parseBrief", "话题：#1 客户数\n问题：q\n结论：见 SQL\nSQL角色：段1=当前版\n"
                                 "说法：第 2 轮「只算有效客户」— 范围：#1\n条件：c.dt — 本体")

    assert parsed["question"] == "q" and parsed["conclusion"] == "见 SQL" and parsed["sql"] is None
    assert parsed["conditions"] == [{"text": "c.dt", "basis": "本体"}]


def test_the_answer_keeps_the_process_view_the_server_built() -> None:
    process = {"summary": "先在目录里检索 1 次", "phases": [{"title": "找候选", "steps": [
        {"n": 1, "tool": "search_catalog", "phase": "找候选", "purpose": "找", "did": "搜", "got": ["命中 1 条"],
         "used": [{"mark": "used", "text": "用了"}], "ok": True}]}]}
    events = [
        {"seq": 1, "type": "started", "question": "q", "follow_up": False, "t": 0},
        {"seq": 2, "type": "answer", "text": "x", "sql": None, "brief": "问题：q", "brief_missing": False,
         "placeholders": [], "placeholder_check_error": None, "process": process, "t": 1},
    ]
    vm = _call("viewModel", events)
    assert vm["answer"]["process"] == process


@pytest.mark.parametrize("row, expected", [
    ({"turns": 3, "updated": "2026-12-01T14:05:09+08:00"}, "3 问 · 今天 14:05"),
    ({"turns": 1, "updated": "2026-11-30T09:30:00+08:00"}, "1 问 · 11-30 09:30"),
    ({"turns": 2, "updated": "2025-06-01T09:30:00+08:00"}, "2 问 · 2025-06-01"),
    ({"turns": 0, "updated": None}, "0 问"),
    ({"turns": 2, "updated": "2026-12-01T08:00:00+08:00", "running": True}, "2 问 · 今天 08:00 · 回答中"),
    ({"turns": 1, "updated": "2026-12-01T08:00:00+08:00", "read_only": True}, "1 问 · 今天 08:00 · 旧格式，只读"),
])
def test_a_history_row_says_how_many_questions_and_when(row, expected) -> None:
    assert _call("historyMeta", row, "2026-12-01T20:00:00+08:00", "+08:00") == expected


def test_a_mark_reads_as_its_level_date_and_note() -> None:
    assert _call("markText", None) is None
    assert _call("markText", {"level": "helpful", "at": "2026-12-01T10:00:00+08:00"}) == "标为有用（未确认） · 2026-12-01"
    assert _call("markText", {"level": "confirmed", "at": "2026-12-01T10:00:00+08:00", "note": "和月报核对过"}) \
        == "已确认为标准答案 · 2026-12-01 · 依据：和月报核对过"


def test_the_history_row_counts_marked_answers() -> None:
    row = {"turns": 3, "confirmed": 1, "helpful": 2}
    assert _call("historyMeta", row) == "3 问 · 已确认 1 · 有用 2"


def test_the_history_row_says_an_agent_asked_over_mcp() -> None:
    assert _call("historyMeta", {"turns": 1, "via": "mcp"}) == "1 问 · Agent 经 MCP 问的"
    assert _call("historyMeta", {"turns": 1, "via": "page"}) == "1 问"


def test_a_turn_read_back_from_the_store_draws_like_the_live_answer(state, tmp_path) -> None:
    import time

    from scope_lineage_service.ask.service import AskService
    from scope_lineage_service.ask.store import Store

    service = AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0), store=Store(tmp_path / "s"))
    conv, run = service.ask("客户数", None)
    while not run.wait_events(0, 5)[1]:
        pass
    for _ in range(200):
        if all(item["status"] != "running" for item in conv.turns):
            break
        time.sleep(0.01)
    live = _call("viewModel", run.events)
    again = AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0), store=Store(tmp_path / "s"))
    stored = _call("storedViewModel", again.conversation(conv.id)["turns"][0])

    assert stored["question"] == "客户数" and stored["status"] == "done"
    assert stored["steps"] == []
    for key in ("text", "sql", "brief", "parsed", "memory", "process", "placeholders"):
        assert stored["answer"][key] == live["answer"][key], key
    assert stored["usage"] == live["usage"]


def test_a_turn_without_a_view_still_reads_its_brief_and_a_turn_without_an_answer_has_none() -> None:
    old = _call("storedViewModel", {"turn": 1, "question": "q", "status": "done", "answer": "全文",
                                    "view": {"sql": "SELECT /* 待确认：口径 */ 1", "brief": "问题：q\n结论：有 3 个",
                                             "brief_missing": False, "placeholders": None, "process": None,
                                             "memory": None, "usage": None}})
    assert old["answer"]["parsed"]["conclusion"] == "有 3 个"
    assert old["answer"]["placeholders"] == [{"text": "口径", "table": None, "column": None}]
    assert old["answer"]["text"] == "全文"
    none = _call("storedViewModel", {"turn": 2, "question": "q2", "status": "interrupted", "answer": None,
                                     "view": None})
    assert none["answer"] is None and none["status"] == "interrupted"


def test_the_send_hint_names_both_keys() -> None:
    static = resources.files("scope_lineage_service") / "static"
    script = (f"import {{ SEND_KEYS }} from '{static.joinpath('askview.js').as_uri()}';\n"
              "console.log(JSON.stringify(SEND_KEYS));")
    done = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True,
                          timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    hint = json.loads(done.stdout)
    assert "Ctrl + Enter" in hint and "⌘ + Enter" in hint


# ------------------------------------------------------------------ W3: the reasoning view


def _reasoning_view(rows, unconfirmed=(), **extra):
    return {"tier": "go", "tools": ["search_catalog", "query_catalog", "search_catalog"], "tables": ["客户主表"],
            "statements": 0, "prev": None, "has_block": True, "open_question": None, "params": [],
            "unconfirmed": list(unconfirmed),
            "blocks": [{"title": "最后一部分（用到：客户主表）", "listed": [], "uses": [], "rows": rows}], **extra}


def _reason_row(s, cat="none", strength="none", kind="compare"):
    return {"s": s, "cat": cat, "strength": strength, "kind": kind, "tables": ["客户主表"], "basis": [],
            "premises": [], "sql": ["x"], "branch_label": None, "branch_all": False, "quote": None}


def test_the_reasoning_model_counts_one_number_and_tags_the_first_row() -> None:
    unconfirmed = [{"kind": "question", "name": "性别", "ref": "q:t:q1"},
                   {"kind": "question", "name": "性别", "ref": "q:t:q2"},
                   {"kind": "grain", "name": "客户主表", "what": "一行是什么（目录是推断的，还没核实）", "ref": "grain:t"}]
    rows = [_reason_row("只算「性别」等于「female」（F）的", "cat", "strong"), _reason_row("按「性别」分组", "you")]
    model = _call("reasoningModel", _reasoning_view(rows, unconfirmed))
    assert model["n"] == 2 and model["total"] == 3  # grouped by name: two items, three questions
    assert model["use"] == "可以先用，但有 2 处待确认；确认前别直接对外报。"
    assert [s["line"] for s in model["steps"]][-1] == "2 处待确认"
    assert model["steps"][1]["line"] == "搜了 2 次，查了 1 张表的说明"
    shown = model["blocks"][0]["shown"]
    assert shown[0]["warn"] == ["性别"] and shown[1]["warn"] == []  # tagged where it first shows in a part
    assert shown[0]["solid"] and not shown[1]["solid"]
    assert model["summary"] == "2 项做法：你说的 1 项，答案写了同样的条件 1 项"
    assert _call("groupLine", model["groups"][0]) == "：目录里还有 2 个没答的问题"


def test_the_reasoning_model_without_a_brief_and_with_a_question_for_the_asker() -> None:
    model = _call("reasoningModel", _reasoning_view([_reason_row("算「行数」", kind="calc")], has_block=False,
                                                    open_question="按注册日还是认证日？", tier="stop"))
    lines = {str(s["n"]): s["line"] for s in model["steps"]}
    assert lines["1"] == lines["3"] == lines["4"] == lines["6"] == "这轮模型没交结构化说明"
    assert lines["2"].startswith("搜了") and "1′" in lines
    assert model["use"].startswith("先别用")


def test_more_than_eight_rows_fold_all_but_the_ones_to_look_at() -> None:
    rows = [_reason_row(f"只算「列{i}」等于 {i} 的") for i in range(9)]
    rows[3]["cat"] = "you"
    rows[5]["kind"] = "fallback"
    model = _call("reasoningModel", _reasoning_view(rows))
    block = model["blocks"][0]
    assert model["fold"] and len(block["shown"]) == 2 and len(block["rest"]) == 7


def test_the_reasoning_wording_keeps_the_rules_terms_out_and_the_cards_short() -> None:
    texts = _run(
        f"import {{ REASONING_TEXT as T, REASONING_FORBIDDEN as F }} from '{(resources.files('scope_lineage_service') / 'static').joinpath('askview.js').as_uri()}';\n"
        "const all = [...Object.values(T.cats), ...Object.values(T.chips), T.use.stop, T.use.go(3), T.use.none, T.legend,"
        " T.noBlock, T.step5, ...T.steps, T.stepAsk, T.basisStrong, T.basisWeak, T.premises, T.unmatched, T.checkHelp,"
        " T.checkTitle(2, 3), T.fallback];\n"
        "console.log(JSON.stringify({bad: all.filter((t) => F.some((w) => t.includes(w))),"
        " long: [...T.steps, T.step5, T.noBlock].filter((t) => t.length > 30)}));")
    assert texts == {"bad": [], "long": []}


def _run(script: str):
    done = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)
