"""The ask panel's system prompt: the skill's walk, one source, and a preamble that only maps."""

from __future__ import annotations

import json
import re

import pytest
from service_paths import REPO

from scope_lineage_service.ask import walk
from scope_lineage_service.ask.tools import CHECK_SQL, CONTEXT, PLAN, QUERY, RECALL, SEARCH, SEARCH_CASES

SOURCES = {
    "catalog-answers.md": REPO / "skills" / "scope-lineage-ask" / "references" / "catalog-answers.md",
    "catalog-questions.md": REPO / "skills" / "scope-lineage-ask" / "references" / "catalog-questions.md",
}


@pytest.mark.parametrize("name", walk.WALK_FILES)
def test_the_packaged_walk_is_the_skill_file_byte_for_byte(name) -> None:
    source = SOURCES[name]
    assert walk.walk_text(name) == source.read_text(encoding="utf-8"), (
        f"service/scope_lineage_service/ask/{name} differs from {source.relative_to(REPO)}: "
        "the skill file is the source; copy it over the packaged one"
    )


@pytest.mark.parametrize("pending", [True, False])
def test_the_system_prompt_is_preamble_then_the_walk_whole(pending) -> None:
    blocks = walk.system_blocks(pending)

    assert [block["type"] for block in blocks] == ["text", "text", "text"]
    assert blocks[1]["text"] == walk.walk_text("catalog-answers.md")
    assert blocks[2]["text"].endswith(walk.walk_text("catalog-questions.md"))
    # one breakpoint, on the last block: tools and the whole system prompt cache together
    assert [("cache_control" in block) for block in blocks] == [False, False, True]


def test_the_preamble_maps_commands_and_states_limits_without_restating_steps() -> None:
    text = walk.preamble(pending=True)
    steps = re.findall(r"^\*\*\d\. ", walk.walk_text("catalog-answers.md"), flags=re.M)

    assert len(text) < len(walk.walk_text("catalog-answers.md")) / 2
    assert len(steps) == 8 and not re.search(r"^\*\*\d\. ", text, flags=re.M)
    for limit in ("不执行 SQL", "读不到任何文件", "提问者的语言"):
        assert limit in text
    named = set(re.findall(r"`([a-z_]+)\(", text))
    offered = {tool["name"] for tool in (PLAN, SEARCH, CONTEXT, QUERY, CHECK_SQL, RECALL, SEARCH_CASES)}
    assert named == offered


def test_with_a_pending_file_the_asker_records_gaps_with_the_page_button() -> None:
    text = walk.preamble(pending=True)

    # no tool stands for `catalog pending add`: the model cannot record, nor say it did
    assert "add_pending" not in text and "没有这个工具" in text
    assert "「记入待确认」按钮" in text and "提问者点了服务才写" in text
    assert "未记入" in text and "不要说已记入" in text


def test_without_a_pending_file_the_preamble_offers_no_pending_tool() -> None:
    text = walk.preamble(pending=False)

    assert "add_pending" not in text and "未记入" in text and "没有待确认文件" in text


def test_the_walk_records_a_gap_only_when_the_asker_agrees() -> None:
    answers = walk.walk_text("catalog-answers.md")
    step6 = answers.split("**6. ", 1)[1].split("**7. ", 1)[0]

    assert step6.startswith("列出缺口，问提问者记不记。")
    assert "提问者同意了才记" in step6 and "没同意就不记" in step6
    assert "未记入 / 已按提问者同意记入 `<P>`" in answers
    assert "待确认：<占位文字> — <列>；<表 q 号 / 无>；未记入 / 已按提问者同意记入 <P>" in answers
    assert "已记入 <P>" not in answers.replace("已按提问者同意记入 <P>", "")


def test_the_prompt_has_nothing_that_varies_between_requests() -> None:
    first = json.dumps(walk.system_blocks(True), ensure_ascii=False, sort_keys=True)
    walk.walk_text.cache_clear()
    second = json.dumps(walk.system_blocks(True), ensure_ascii=False, sort_keys=True)

    assert first == second
    for pending in (True, False):
        preamble = walk.preamble(pending)
        assert not re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}", preamble)
        assert "/" + "Users" + "/" not in preamble and "/home/" not in preamble


def test_the_walk_resolves_relative_time_against_todays_date() -> None:
    answers = walk.walk_text("catalog-answers.md")

    assert "今天的日期以消息开头的「今天：YYYY-MM-DD」为准" in answers
    assert "今天的日期是假设" in answers  # no date given (Claude Code): say it is assumed
    assert "（上个月，按今天 2026-11-25 解析）" in answers
    assert "不是「最新」「上个月」" in answers


def test_the_walk_brief_is_the_increment_block_of_both_paths() -> None:
    answers = walk.walk_text("catalog-answers.md")
    brief = answers.split("## 多轮问数", 1)[1].split("```text\n", 1)[1].split("```", 1)[0]
    keys = [line.split("：", 1)[0] for line in brief.splitlines()]

    assert keys == ["话题", "问题", "结论", "SQL角色", "SQL", "表", "关联", "思路", "要素", "发现", "选表", "没选",
                    "取", "算", "条件", "没加", "假设", "说法", "提议缺口", "待确认", "check-sql"]
    for optional in ("撤销说法：", "名字映射：", "偏好：", "未决问题："):
        assert optional in answers
    assert "`未决问题：<这轮反问的那一句>；选项：<做法一>｜<做法二>[｜<做法三>]；不答按：<默认做法>`" in answers
    assert "选项 2–3 个，用「｜」隔开，每个是一句完整的做法" in answers


def test_the_preamble_explains_the_card_and_recall() -> None:
    text = walk.preamble(pending=True)

    assert "【对话状态卡】" in text and "今天：YYYY-MM-DD" in text
    assert "`recall(turn, topic, version)`" in text and "没调 `recall` 之前" in text
    assert "第一行以\"话题：\"开头" in text
    assert "上一轮提醒过" in text and "`提醒答复：第 N 轮 加上`" in text and "`提醒答复：第 N 轮 不加`" in text


def test_the_walk_defines_a_statement_narrowly_with_examples() -> None:
    answers = walk.walk_text("catalog-answers.md")
    rule = answers.split("- 说法只记", 1)[1].split("\n- ", 1)[0]

    assert "业务规则、定义或纠正" in rule and rule.count("」「") >= 1  # two positive examples
    for not_one in ("问题本身", "选哪张表、哪一列、按什么维度拆", "对服务提醒「要不要加上」的答复"):
        assert not_one in rule
    assert "`；SQL：<表达式>`" in answers


def test_the_walk_asks_at_most_one_clarifying_question_and_names_its_cases() -> None:
    text = walk.walk_text("catalog-answers.md")

    # W1: the question is at the very start of the answer and goes into the brief's 未决问题 line
    assert "每个都答：答案开头先问「你要的是哪一种？」，再逐条列出找到的几种意思" in text
    assert "最后一句问" not in text
    assert "问句放在答案开头，并写进增量块的\n`未决问题` 行" in text
    assert "反问每题最多一句" in text and "提醒、问记不记缺口、页面按钮不算" in text
    assert "用一句短问题列出候选" in text and "答案里说取的是哪一个" in text
    assert "先问期望的数是多少、在哪看到的" in text and "不改口径" in text
    assert "对象是提问者贴来的那段" in text and "解释他的原文" in text


def test_the_walk_makes_every_catalog_claim_carry_its_source() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("- 答案里每一句关于目录的话", 1)[1].split("\n- ", 1)[0]

    for claim in ("约束属于哪张表", "指标量的是哪一列", "有没有待确认问题", "读哪张表"):
        assert claim in rule
    assert "`表 · 节 · 规则 r?`、`q?`、约束 id，或状态卡" in rule
    assert "写不出出处就不说，或说「材料没说」" in rule
    assert "卡里条件后面的\n  依据是上轮写的，复述前在本轮材料里核对" in rule
    absence = text.split("- 说「没有」", 1)[1].split("\n\n", 1)[0]
    assert "那一节要读全" in absence and "「略去 N 条」就是没读全" in absence and "「未查全」" in absence


def test_the_walk_keeps_placeholders_for_real_gaps_and_never_a_no_op() -> None:
    text = walk.walk_text("catalog-answers.md")
    step4 = text.split("**4. 材料没给的定义：留占位。**", 1)[1].split("**5.", 1)[0]

    assert "提问者自己能拍板的选择" in step4 and "不是缺口" in step4
    assert "在「假设」里写取了什么、换值改哪里" in step4 and "不写占位" in step4
    assert "不写 `1 = 1` 这类什么也不做的条件当占位" in step4
    # neither the example nor any rule uses 1 = 1 as a placeholder body
    assert "*/ 1 = 1" not in text and "AND /* 待确认：… */" not in text


def test_the_preamble_explains_the_unverified_basis_and_the_asker_values() -> None:
    text = walk.preamble(pending=True)

    assert "「上轮写的依据」没在本轮核对过" in text and "「提问者给的取值」" in text


def test_a_reference_to_the_last_result_keeps_its_rows() -> None:
    answers = walk.walk_text("catalog-answers.md")
    rule = answers.split("- 指代上一版**结果**", 1)[1].split("\n- ", 1)[0]

    assert "「同一批」" in rule and "上一版结果里的那些行" in rule
    assert "`LIMIT` / `TOP` / `HAVING` 一起沿用" in rule
    assert "不是只沿用筛选条件后的全部行" in rule
    assert "「同样的表」「再出一份」说的是同一种写法换条件" in rule


def test_comparing_two_points_in_time_leads_with_two_snapshots_even_when_good_for_uses_a_column() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("- 比较两个时点", 1)[1].split("\n   - ", 1)[0]

    assert "每个时点各取一个分区，各自汇总后按键对齐再相减" in rule
    assert "上期值 / 差额 / 环比列而目录没定它的口径时，主写法仍用两份快照相减" in rule
    assert "现成列只放进\n     一段核对用的写法，写明口径未定义（引问题编号）" in rule
    assert "表语义的「适用」把这些列写成用法时也一样" in rule
    assert "两种写法都给" not in rule


def test_a_state_the_question_names_is_a_condition() -> None:
    text = walk.walk_text("catalog-answers.md")
    named = text.split("- 问题里的词就是某个状态列一个码值的含义", 1)[1].split("\n- ", 1)[0]

    # the code's meaning comes from the catalog (code set or the column's text), never from the walk
    assert "码值集或那一列的说明里写的含义" in named
    assert "写进主写法" in named and "不放进「假设」当可选项" in named
    assert "依据写「提问者第 N 轮」和码值的出处" in named
    assert "换读同一概念里有这一列的表" in named and "说为什么不能换" in named


def test_an_askers_restriction_lands_in_the_main_sql() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("4. **提问者给的限定不落空。**", 1)[1].split("\n5. ", 1)[0]

    # the order: catalog, then the nearest column with a placeholder, then a placeholder alone
    assert rule.index("目录定了的照目录写") < rule.index("只有近似的") < rule.index("什么都对不上才留占位")
    assert "「不加这个条件」只能放在 SQL 角色为「备选」的那段里" in rule
    assert "主写法按提问者的限定" in rule and "另给一段按指标原样的「备选」" in rule
    # counting: distinct only when the counted thing is coarser than a row; unknown grain does not
    assert "COUNT(DISTINCT <该标识>)" in rule and "粒度未知）时不去重" in rule
    # an item met by the table's choice still takes the table's own status of that thing
    assert "一项靠选表就满足了" in rule and "按「办成了」的那个值写进主写法" in rule


def test_counting_questions_plan_what_is_counted_and_dates_follow_the_partition_format() -> None:
    text = walk.walk_text("catalog-answers.md")
    assert "要计数的题必须有一项「数什么」" in text
    assert "`<目标日>` 也按该表分区列的格式写" in text


def test_the_other_items_are_searched_both_everywhere_and_on_the_measures_tables() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("- 先找要计数或要算的东西", 1)[1].split("\n- ", 1)[0]
    assert "一次全目录，一次用\n  `--table`" in rule and "度量那一项**全部候选**所在的表" in rule
    assert "`--kind code_set`" in rule
    assert "不说明表上没有这一列" in rule


def test_choose_comes_before_the_first_context_only_where_the_tool_exists() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("有 `choose` 工具时", 1)[1].split("**2. ", 1)[0]
    assert "（问数面板里有，命令行没有）" in rule and "第一次取数包之前调一次 `choose`" in rule
    assert "线索点到的表放进同一次取数包里一起比较" in rule
    assert "近似 / 不在所选表上 / 含义不对 / 其他" in rule
    assert "换或不换，都在「选表」「没选」里写为什么" in rule
