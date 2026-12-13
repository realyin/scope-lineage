"""W1: the 未决问题 line with its options -- parsed by the service, put first on the page (a
card on the latest turn) and in the MCP answer; steps marked 暂定 or without a reason can be
changed by a follow-up that names them."""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources

import pytest
from test_ask_cases import _ask, _service

from scope_lineage_service.ask import memory
from scope_lineage_service.ask.store import Store
from scope_lineage_service.mcp_ask import question_lines
from scope_lineage_service.state import CatalogState

NODE = shutil.which("node")


@pytest.mark.parametrize(("line", "options", "default"), [
    ("按签约日期还是放款日期？；不答按：签约日期", [], "签约日期"),  # the older form, still valid
    ("按哪个日期算？；选项：按回款日期算｜按开票日期算；不答按：按回款日期算", ["按回款日期算", "按开票日期算"], "按回款日期算"),
    ("按哪个日期算？；选项：按回款日期算｜按开票日期算｜按签约日期算；不答按：按回款日期算",
     ["按回款日期算", "按开票日期算", "按签约日期算"], "按回款日期算"),
    ("按哪个日期算？；选项：按回款日期算；不答按：按回款日期算", [], "按回款日期算"),  # one option is no choice
    ("按哪个日期？；选项：甲｜乙｜丙｜丁；不答按：甲", [], "甲"),  # four is too many
    ("按哪个日期？；选项：甲｜｜乙；不答按：甲", [], "甲"),  # an empty option
    # only ｜ separates: a comma, a slash or a semicolon-free 、 stays inside one option
    ("要哪种收入？；选项：合同收入，按签约算｜确认收入/按月、含税；不答按：先按确认收入",
     ["合同收入，按签约算", "确认收入/按月、含税"], "先按确认收入"),
])
def test_the_open_question_line_is_cut_into_its_parts(line, options, default) -> None:
    card = memory.parse_open_question(line)
    assert card["options"] == options and card["default"] == default and card["line"] == line
    assert "选项" not in card["text"] and "不答按" not in card["text"]


def test_no_line_no_card() -> None:
    assert memory.parse_open_question(None) is None and memory.parse_open_question("  ") is None


def _js(script: str):
    module = (resources.files("scope_lineage_service") / "static").joinpath("askview.js").as_uri()
    done = subprocess.run([NODE, "--input-type=module", "-e", script.replace("ASKVIEW", module)],
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
def test_the_card_sends_the_whole_option_and_only_the_latest_turn_is_clickable() -> None:
    card = memory.parse_open_question("按哪个日期算？；选项：按回款日期算｜按开票日期算；不答按：按回款日期算")
    odd = memory.parse_open_question("按哪个日期算？；选项：按回款日期算｜按开票日期算；不答按：两种都给")
    latest, earlier, apart, none = _js(
        "import { questionCard } from 'ASKVIEW';\n"
        f"const card = {json.dumps(card, ensure_ascii=False)}, odd = {json.dumps(odd, ensure_ascii=False)};\n"
        "const live = questionCard(card, 3, true, null);\n"
        "console.log(JSON.stringify([{...live, other: live.other(' 按到账日 ')}, questionCard(card, 2, false, '按开票日期算'),"
        " questionCard(odd, 3, true, null), questionCard(null, 3, true, null)]));")
    assert latest["clickable"] and latest["answered"] is None
    assert [o["send"] for o in latest["options"]] == ["（回答第 3 轮的问题）按回款日期算", "（回答第 3 轮的问题）按开票日期算"]
    assert [o["isDefault"] for o in latest["options"]] == [True, False] and latest["defaultLine"] is None
    assert latest["other"] == "（回答第 3 轮的问题）按到账日"
    assert not earlier["clickable"] and earlier["answered"] == "后来第 3 轮问的是：「按开票日期算」"
    # a default that is none of the options is its own line, marked on no option
    assert apart["defaultLine"] == "暂按此计算：两种都给" and not any(o["isDefault"] for o in apart["options"])
    # an answer with only 假设 lines and no 未决问题 has no card (the understanding bar stays)
    assert none is None


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
def test_only_unsure_steps_can_be_changed_and_the_change_names_what_it_replaces() -> None:
    rows = [{"cat": "tent", "basis": ["dt 取最新分区 — 暂定"], "sql": ["t.dt = '1'"]},
            {"cat": "none", "basis": [], "sql": ["t.status = '1'"]},
            {"cat": "maybe", "basis": ["甲 — 注意", "乙 — 注意"], "sql": ["x"]},
            {"cat": "cat", "basis": ["状态 — 目录「范围」"], "sql": ["y"]},
            {"cat": "you", "basis": [], "sql": ["z"]},
            {"cat": "none", "kind": "fallback", "basis": [], "sql": ["w"]}]
    got = _js("import { changeChoices, changeText } from 'ASKVIEW';\n"
              f"const rows = {json.dumps(rows, ensure_ascii=False)};\n"
              "console.log(JSON.stringify([rows.map(changeChoices), changeText('t.status = \\'1\\'', ' 只看 2 ')]));")
    assert got[0] == [["dt 取最新分区 — 暂定"], ["t.status = '1'"], ["甲 — 注意", "乙 — 注意"], None, None, None]
    assert got[1] == "把『t.status = '1'』改为：只看 2"


def test_the_mcp_answer_puts_the_question_and_numbered_options_first() -> None:
    lines = question_lines("按哪个日期算？；选项：按回款日期算｜按开票日期算；不答按：按回款日期算")
    assert lines == ["这一轮有一个问题要你回答：按哪个日期算？", "1. 按回款日期算（不回答就按这个算）", "2. 按开票日期算",
                     "回复编号或选项原文都可以。", ""]
    assert question_lines("按签约日期还是放款日期？；不答按：签约日期") == [
        "这一轮有一个问题要你回答：按签约日期还是放款日期？", "不回答就按：签约日期", ""]
    assert question_lines(None) == []


def test_the_stored_view_gives_the_card(inputs, tmp_path) -> None:
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]), pending=str(inputs["pending"]))
    service = _service(state, Store(tmp_path / "s"))
    conv, first = _ask(service, "客户数")
    read = service.reasoning(conv.id, first.id)
    assert read["latest"] and read["answered_by"] is None
    assert read["reasoning"]["open_card"] is None  # the fake model asks nothing
    conv, second = _ask(service, "只看女性", conv.id)
    earlier = service.reasoning(conv.id, first.id)
    assert not earlier["latest"] and earlier["answered_by"] == "只看女性"


# ------------------------------------------------------------------ 「出处存在」


from scope_lineage_service.ask import reasoning  # noqa: E402

SECTIONS = reasoning.context_sections([
    "# 表 demo_dwd.alpha\n## 被引用的规则\n- r1（filter）：x\n- q2（open）：y\n\n"
    "# 表 demo_dwd.beta\n## 被引用的规则\n- r3（filter）：z\n- 约束 cons:one_per_day（cardinality）\n"])


def test_the_context_sections_are_read_per_table() -> None:
    assert SECTIONS == {"demo_dwd.alpha": {"r1", "q2"}, "demo_dwd.beta": {"r3", "cons:one_per_day"}}


@pytest.mark.parametrize(("line", "found"), [
    ("t.dt = 最新 — demo_dwd.alpha 规则 r1", True),
    ("t.dt = 最新 — alpha 表 · 范围 · 规则 r1", True),  # the part after the dot names the table too
    ("c.x = 1 — beta 的约束 cons:one_per_day", True),
    # read alpha and beta; the line cites alpha's R3, which only beta has: no mark
    ("t.status = '1' — alpha 表 规则 R3", False),
    ("t.status = '1' — 规则 r1", False),  # a number with no table
    ("t.status = '1' — gamma 规则 r1", False),  # a table this turn did not read
    ("t.status = '1' — r1 见 alpha", False),  # the table comes after the number
    ("t.status = '1' — 见上", False),
    ("t.status = '1' — 同上", False),
    ("", False),
])
def test_a_source_counts_only_as_a_table_and_its_own_number(line, found) -> None:
    assert reasoning.source_found([line], SECTIONS) is found


def test_without_context_nothing_is_marked() -> None:
    assert reasoning.source_found(["demo_dwd.alpha 规则 r1"], {}) is False
    assert reasoning.source_found(["demo_dwd.alpha 规则 r1"], None) is False


def test_a_finished_turn_reads_its_context_calls_again_for_the_mark(inputs, tmp_path) -> None:
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]), pending=str(inputs["pending"]))
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    record = conv.turns[0]
    assert any(call["name"] == "catalog_context" for call in record["tools"])
    rows = [row for block in record["reasoning"]["blocks"] for row in block["rows"]]
    assert all("found" in row for row in rows)


def test_this_table_counts_only_when_the_query_reads_one_table() -> None:
    line = ["t.status = '1' — 本表 · 范围 r1"]
    # one table in the whole query: 「本表」 is it
    assert reasoning.source_found(line, SECTIONS, ["demo_dwd.alpha"], {"t"}) is True
    # two tables (the row is given none): 「本表」 could be either, so no mark -- the case seen on a
    # real turn, where a line about the other table hung on this row and its r1 matched by chance
    assert reasoning.source_found(line, SECTIONS, [], {"t"}) is False
    # an alias the row's SQL uses names the table; one it does not use names nothing
    assert reasoning.source_found(["t.dt = 1 — 表 t 规则 r1"], SECTIONS, ["demo_dwd.alpha"], {"t"}) is True
    assert reasoning.source_found(["t.dt = 1 — 表 a 规则 r1"], SECTIONS, ["demo_dwd.alpha"], {"t"}) is False


def test_the_catalog_name_of_a_table_names_it() -> None:
    labels = {"demo_dwd.beta": "客户主表"}
    assert reasoning.source_found(["x — 客户主表 · 规则 r3"], SECTIONS, (), (), labels) is True
    assert reasoning.source_found(["x — 客户主表 · 规则 r1"], SECTIONS, (), (), labels) is False
