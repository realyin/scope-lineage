"""The ask panel's system prompt: the skill's walk, one source, and a preamble that only maps."""

from __future__ import annotations

import json
import re

import pytest
from service_paths import REPO

from scope_lineage_service.ask import walk
from scope_lineage_service.ask.memory import parse_roles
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
    step4 = text.split("**4. 材料没给的定义：按最有依据的写，留占位注释。**", 1)[1].split("**5.", 1)[0]

    assert "提问者自己能拍板的选择" in step4 and "不是缺口" in step4
    assert "在「假设」里写取了什么、换值改哪里" in step4 and "不写占位" in step4
    assert "不写 `1 = 1` 这类什么也不做的条件当占位" in step4
    # neither the example nor any rule uses 1 = 1 as a placeholder body
    assert "*/ 1 = 1" not in text and "AND /* 待确认：… */" not in text


def test_a_missing_definition_still_gets_sql_that_runs() -> None:
    text = walk.walk_text("catalog-answers.md")
    step4 = text.split("**4. ", 1)[1].split("**5. ", 1)[0]
    example = step4.split("```sql\n", 1)[1].split("```", 1)[0]

    # the example is the main SQL: a comment that says what is open, then real values
    assert "/* 待确认：" in example and "'待确认'" not in example
    order = ("本表这一列的码值含义", "同一属性在别的表上", "列注释和加工 SQL", "数值条件")
    assert [step4.index(each) for each in order] == sorted(step4.index(each) for each in order)
    assert "答案第一句写按什么假设算的、不是这样结果会怎样" in step4
    assert "各写出改哪一行" in step4 and "「备选」" in step4
    # the filler only when nothing ranks the values, and never alone
    filler = step4.split("才写 `'待确认'`", 1)
    assert "含义全都未知" in filler[0].rsplit("\n- ", 1)[1] and "必须另给一段不加这个条件、能跑的" in filler[1]


def test_one_word_for_several_measures_gets_a_main_sql_and_the_rest_listed() -> None:
    step4 = walk.walk_text("catalog-answers.md").split("**4. ", 1)[1].split("**5. ", 1)[0]
    rule = step4.split("- 同一个叫法对得上几张表的度量", 1)[1].split("\n- ", 1)[0]

    assert "选最有依据的一个写主写法" in rule and "为什么是它" in rule and "其余" in rule


def test_no_other_step_still_asks_for_a_condition_that_returns_nothing() -> None:
    text = walk.walk_text("catalog-answers.md")
    outside = text.replace(text.split("**4. ", 1)[1].split("**5. ", 1)[0], "")

    assert "留占位" not in outside.replace("留占位注释", "") and "只留占位" not in text
    assert "`'待确认'`" not in outside.split("**5. ", 1)[0]


def test_every_parameter_is_written_with_a_value() -> None:
    step3 = walk.walk_text("catalog-answers.md").split("**3. ", 1)[1].split("**4. ", 1)[0]

    assert "不留 `${...}`" in step3 and "取最近分区的子查询" in step3


def test_the_walk_says_what_to_do_with_the_new_findings() -> None:
    step5 = walk.walk_text("catalog-answers.md").split("**5. ", 1)[1].split("**6. ", 1)[0]

    for rule in ("unreplaced_parameter", "placeholder_value_compared", "measure_repeated", "measure_repeat_unchecked"):
        assert f"`{rule}`" in step5
    assert "提问者贴来的调度 SQL" in step5
    assert "给两段 SQL（直接相加、每组只算一次），只写「可能偏大」不算处理" in step5


def test_the_walk_grows_no_longer() -> None:
    """The whole walk is in every question's prompt: a new rule pays for itself by merging others."""
    assert len(walk.walk_text("catalog-answers.md")) <= 17252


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


def test_two_open_readings_are_undetermined_and_open_the_answer() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("- **两种读法没定，就写「定不了」。**", 1)[1].split("\n- ", 1)[0]

    # when it holds: one word fits two things, the result differs, and neither asker nor material chose
    for when in ("对得上两个以上的日期列、金额列或指标", "会改变结果", "提问者没说、材料也没定"):
        assert when in rule
    # the verdict and the readings come first; a remark further down does not do
    assert "答案第一句写「定不了：" in rule and "紧接着列出每种读法" in rule and "写进 `未决问题`" in rule
    assert "只在「假设」「待确认」里或 SQL 后面提不算" in rule
    assert "自己觉得更合理，不算材料定了" in rule
    # the SQL still runs, on a stated reading; a settled question and a mere missing definition stay as they were
    assert "SQL 照第 4 步写，前面写明「下面按 <读法> 假设」" in rule
    assert "指明了的照用，不写「定不了」" in rule and "只缺定义（哪些码算 X）的照第 4 步" in rule


def test_the_other_rules_agree_that_an_open_reading_comes_first() -> None:
    text = walk.walk_text("catalog-answers.md")
    step4 = text.split("**4. ", 1)[1].split("**5. ", 1)[0]
    step7 = text.split("**7. 答案按这个顺序写。**", 1)[1].split("## 多轮问数", 1)[0]

    assert "用哪个日期列" not in step4.split("提问者自己能拍板的选择", 1)[1].split("\n- ", 1)[0]
    assert "读法没定时「定不了」和各种读法写在最前" in step7.split("1. **找到了什么**", 1)[0]
    assert "读法没定" in step7.split("先确认 N 处：", 1)[1].split("不能给：", 1)[0]
    assert "读法没定写「定不了：…」" in text.split("```text\n话题：", 1)[1].split("```", 1)[0]


def test_shortening_the_walk_keeps_the_words_that_prevent_a_mistake() -> None:
    text = walk.walk_text("catalog-answers.md")

    # the service compares a quote with the asker's message character by character
    assert "标点照抄，不改写" in text
    # an answer without SQL names every meaning; one with SQL says what to change for the others
    assert "不悄悄只答一种" in text and "照「定不了」那条，其余写出改哪里" in text
    # why the code sets are searched on their own
    assert "按名字排的属性会把它挤出前列" in text


def test_an_askers_restriction_lands_in_the_main_sql() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("4. **提问者给的限定不落空。**", 1)[1].split("\n5. ", 1)[0]

    # the order: catalog, then the nearest column with a placeholder, then step 4's best founded one
    assert rule.index("目录定了的照目录写") < rule.index("只有近似的") < rule.index("什么都对不上的按第 4 步写")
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


def test_several_asks_share_one_sql_unless_one_of_three_reasons_splits_them() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("**一次问了几件事时，先定写几段 SQL，默认一段。**", 1)[1].split("**先分题。**", 1)[0]

    assert "分组键（一行是什么）相不相同" in rule
    merged, split = rule.split("\n- 拆成几段", 1)
    for one in ("分组键相同", "两个时点对比", "按同一组键关联", "用 CTE 接"):
        assert one in merged
    assert "只能是这三种" in split
    for reason in ("**粒度不同**", "**没有关联路径**", "**要人先看**"):
        assert reason in split
    assert "超过 5 段" in split and "先答前 5 段" in split and "还没答" in split


def test_an_answer_to_several_asks_opens_with_what_it_covers() -> None:
    text = walk.walk_text("catalog-answers.md")
    rule = text.split("**问了几件事时**", 1)[1].split("\n1. **找到了什么**", 1)[0]

    assert "第一句说覆盖情况" in rule and "最后一行「要答全」" in rule
    assert rule.index("能直接给：") < rule.index("先确认 N 处：") < rule.index("不能给：")
    for reason in ("做了假设", "只有近似", "缺定义", "缺数据", "不在范围"):
        assert reason in rule
    # "no data" only after the searches of step 1; another measure or grain is not the answer
    assert "第 1 步的几种搜法都试过" in rule
    assert "换了度量或粒度才写得出的" in rule and "不是这一问的答案" in rule
    # a date worked out from today is in every answer: it is no reason to hold one back
    assert "按今天换算的日期、取最近一份快照不算" in rule
    # one level per ask, the same in the opening and in its section; two amounts divided with no
    # known unit are to be confirmed first
    assert "三档选一档，覆盖情况和各节写的要一致" in rule
    assert "单位没定的列要和别的列相除、相加" in rule
    # the reason of a split is said to the asker, not only in the brief
    assert "单独一段：<粒度不同 / 没有关联路径 / 要人先看>" in rule


def test_a_single_ask_keeps_the_plain_answer() -> None:
    text = walk.walk_text("catalog-answers.md")

    assert "只问一件事的题不写覆盖情况、不编号，直接从 1 写" in text


def test_several_asks_write_one_brief_and_each_later_ask_names_its_topic() -> None:
    text = walk.walk_text("catalog-answers.md")
    roles = text.split("- SQL角色：", 1)[1].split("\n- ", 1)[0]

    assert "最多一段" in roles and "一次问了几件事也只写一份" in roles
    assert "`另一问（新：<这一问的名称>；第②问，粒度不同）`" in roles
    assert "追问其中一问时，`话题` 写那一问的号" in roles
    # the topic's tables and conditions on the card are those of its current SQL
    assert "有几段时只写当前版那段；下面的 表、关联、取、算、条件、没加、假设 也只写它的" in text
    parsed = parse_roles("段1=当前版（第①问）；段2=另一问（新：借据数；第②问，粒度不同）", problems := [])
    assert [role["role"] for role in parsed] == ["当前版", "另一问"] and problems == []


def test_a_condition_nobody_asked_for_never_empties_the_main_sql() -> None:
    """A state column whose codes nobody explained made the main SQL return nothing, for a
    restriction the asker had not given."""
    step3 = walk.walk_text("catalog-answers.md").split("**3. ", 1)[1].split("**4. ", 1)[0]
    assert "含义全都未知时不加这个条件" in step3


def test_a_source_the_asker_did_not_name_is_not_a_choice_of_one() -> None:
    assert "哪个来源或分支（没说就全取）" in walk.walk_text("catalog-answers.md")


def test_a_measure_that_mixes_meanings_is_shown_apart_and_summed() -> None:
    assert "口径混用的，按它点名的列分列，再给合计" in walk.walk_text("catalog-answers.md")
