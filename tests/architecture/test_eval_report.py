"""Checking what reviewers hand back, and the report (``scripts/eval_report.py``).

The report's one job is not to look better than the work behind it: a number nobody judged is
not 「对」, a table nobody read is not free of errors, a quote nobody can find is not evidence,
and one reviewer's word is not two.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_harness import CHANNEL, LOAN, REPORT, jsonl, make_list, make_run, ontology, script, write  # noqa: E402

QUOTE = {"file": "t_loan.json", "quote": "WHERE is_test = 0"}
ASPECTS = ["一行是什么", "读哪个分区", "哪些行不能相加", "哪些行被过滤掉", "哪些列不能按字面理解"]


@pytest.fixture
def run(tmp_path):
    return make_run(tmp_path)


def _wrong(number: str, **more) -> dict:
    return {"id": number, "verdict": "错", "reason": "SQL keeps no test rows", "evidence": [QUOTE],
            "changes_result": True, "fix": "say so", **more}


def _judge(run: Path, name: str, changes: dict | None = None, leave_out=()) -> Path:
    """One reviewer's file: 「对」 for every number but the changed ones."""
    numbers = [s["id"] for s in json.loads((run / "evaluation/statements.json").read_text(encoding="utf-8"))["statements"]]
    rows = [(changes or {}).get(n, {"id": n, "verdict": "对"}) for n in numbers if n not in leave_out]
    rows += [row for key, row in (changes or {}).items() if key not in numbers]
    return jsonl(run / "evaluation/verdicts" / f"{name}.jsonl", rows)


def _check(run: Path, name: str):
    return script("eval_report.py", "check", run, run / "evaluation" / name)


def _report(run: Path):
    done = script("eval_report.py", "report", run)
    assert done.returncode in (0, 1) and not done.stderr, done.stderr
    return done.returncode, (run / "evaluation/REPORT.md").read_text(encoding="utf-8")


def _section(text: str, head: str) -> str:
    return text.split(f"\n## {head}", 1)[1].split("\n## ", 1)[0]


def _cells(text: str, first: str) -> list[str]:
    row = next(line for line in text.splitlines() if line.startswith(f"| {first} |"))
    return [cell.strip() for cell in row.strip("|").split("|")]


# -- one file ----------------------------------------------------------------------------------

def test_a_complete_file_passes(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    done = _check(run, "verdicts/a.jsonl")
    assert done.returncode == 0, done.stdout


@pytest.mark.parametrize("quote", ["WHERE is_test = 0", "FROM demo_ods.loan_src WHERE  is_test\n = 0", "paid - returned AS amt\nFROM"])
def test_a_true_quote_passes_whatever_its_line_breaks_and_spaces(run, quote):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001", evidence=[{"file": "t_loan.json", "quote": quote}])})
    assert _check(run, "verdicts/a.jsonl").returncode == 0


@pytest.mark.parametrize("evidence,why", [
    ([{"file": "t_loan.json", "quote": "WHERE is_test = 1"}], "找不到这段原文"),
    ([QUOTE, {"file": "t_loan.json", "quote": "never written"}], "找不到这段原文"),
    ([{"file": "gone.json", "quote": "WHERE is_test = 0"}], "没有这个文件"),
    ([{"file": "../run/onto/ontology.json", "quote": "money lent once"}], "没有这个文件"),
    ([{"file": "t_loan.json", "quote": "SELECT"}], "引文太短"),
    ([{"file": "t_loan.json", "quote": ""}], "引文太短"),
    ([], "没有依据"),
    ("WHERE is_test = 0", "没有依据"),
])
def test_an_error_without_a_real_quote_is_sent_back(run, evidence, why):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001", evidence=evidence)})
    done = _check(run, "verdicts/a.jsonl")
    assert done.returncode == 1 and "S001" in done.stdout and why in done.stdout


def test_a_quote_may_name_the_line_and_the_whole_path(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001", evidence=[{**QUOTE, "file": f"{run.parent}/tasks/t_loan.json:12"}])})
    assert _check(run, "verdicts/a.jsonl").returncode == 0


@pytest.mark.parametrize("row,why", [
    ({"id": "S001", "verdict": "基本对"}, "判定"),
    ({"id": "S001", "verdict": "没依据"}, "理由"),
    ({"id": "S001", "verdict": "判不了"}, "缺什么"),
    ({"id": "S001", "verdict": "待确认"}, "没有标待确认"),
    ({"id": "S001", "verdict": ["错"]}, "判定"),
    ({"id": "S001", "verdict": "没依据", "reason": "x", "evidence": [{"quote": "WHERE is_test = 0"}]}, "没有这个文件"),
    (_wrong("S001", changes_result="maybe"), "取数结果"),
    (_wrong("S001", reason=""), "理由"),
])
def test_an_incomplete_verdict_is_sent_back(run, row, why):
    make_list(run)
    _judge(run, "a", {"S001": row})
    done = _check(run, "verdicts/a.jsonl")
    assert done.returncode == 1 and "S001" in done.stdout and why in done.stdout


def test_missing_double_and_unknown_numbers_are_named(run):
    make_list(run)
    path = _judge(run, "a", {"S999": {"id": "S999", "verdict": "对"}}, leave_out=["S002"])
    path.write_text(path.read_text(encoding="utf-8") + '{"id": "S003", "verdict": "待确认"}\nnot json\n', encoding="utf-8")
    out = _check(run, "verdicts/a.jsonl").stdout
    assert "S002" in out and "漏判" in out
    assert "S003" in out and "判了两次" in out
    assert "S999" in out and "没有这个编号" in out
    assert "不是 JSON" in out


def test_a_column_binding_can_be_reported_and_is_never_missing(run):
    make_list(run)
    _judge(run, "a", {f"B:{LOAN}.fee": _wrong(f"B:{LOAN}.fee")})
    assert _check(run, "verdicts/a.jsonl").returncode == 0


# -- the numbers of the report -------------------------------------------------------------------

def test_a_number_nobody_judged_is_not_counted_as_right(run):
    listing = make_list(run)
    _judge(run, "a", leave_out=["S001"])
    _judge(run, "b")
    code, text = _report(run)
    kind = listing["statements"][0]["kind"]
    row = _cells(_section(text, "二"), kind)
    assert code == 1 and row[-1] == "1"
    assert int(row[3]) == listing["counts"][kind]["listed"] - 1
    assert "S001" in _section(text, "五")


def test_one_reviewer_is_not_two(run):
    make_list(run)
    _judge(run, "a")
    code, text = _report(run)
    assert code == 1 and "只有 1 位评审人" in text
    assert _cells(_section(text, "二"), "粒度")[3] == "0"


def test_a_difference_waits_for_the_third_reader(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b")
    code, text = _report(run)
    assert code == 1 and "S001" in _section(text, "五")
    done = script("eval_report.py", "disputes", run)
    assert done.returncode == 0
    page = (run / "evaluation/disputes.md").read_text(encoding="utf-8")
    assert "S001" in page and "S002" not in page and "WHERE is_test = 0" in page
    jsonl(run / "evaluation/verdicts/final.jsonl", [_wrong("S001")])
    code, text = _report(run)
    assert code == 0 and "S001" in _section(text, "三")


def test_a_third_reader_without_a_real_quote_settles_nothing(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b")
    jsonl(run / "evaluation/verdicts/final.jsonl", [_wrong("S001", evidence=[{"file": "t_loan.json", "quote": "made up text"}])])
    code, text = _report(run)
    assert code == 1 and "S001" not in _section(text, "三") and "S001" in _section(text, "五")


def test_the_third_readers_file_need_not_cover_what_was_agreed(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b")
    jsonl(run / "evaluation/verdicts/final.jsonl", [_wrong("S001")])
    assert _check(run, "verdicts/final.jsonl").returncode == 0
    jsonl(run / "evaluation/verdicts/final.jsonl", [_wrong("S002")])
    done = _check(run, "verdicts/final.jsonl")
    assert done.returncode == 1 and "S001" in done.stdout


def test_a_column_binding_only_one_reported_is_a_difference(run):
    make_list(run)
    _judge(run, "a", {f"B:{LOAN}.fee": _wrong(f"B:{LOAN}.fee")})
    _judge(run, "b")
    code, text = _report(run)
    assert code == 1 and f"B:{LOAN}.fee" in _section(text, "五")


def test_how_much_the_two_reviewers_shared_is_stated(run):
    make_list(run)
    _judge(run, "a", {n: _wrong(n) for n in ("S001", "S002", "S003")})
    _judge(run, "b", {n: _wrong(n) for n in ("S003", "S004")})
    _, text = _report(run)
    assert "`a` 报错 3 条，`b` 报错 2 条，两人都报 1 条" in text


def test_a_table_nobody_read_says_so_and_never_zero_errors(run):
    make_list(run, "--tables", CHANNEL)
    _judge(run, "a")
    _judge(run, "b")
    code, text = _report(run)
    part = _section(text, "二")
    assert code == 0 and "目录里全部 3 张表，查了 1 张" in part
    assert _cells(part, f"`{LOAN}`")[1:] == ["没查"] and _cells(part, f"`{REPORT}`")[1:] == ["没查"]


def test_a_kind_that_was_sampled_shows_total_and_listed(run):
    data = ontology()
    data["metrics"] = [{**data["metrics"][0], "id": f"metric:m{n}"} for n in range(9)]
    write(run / "onto/ontology.json", data)
    make_list(run, "--all", "--sample", "4")
    _judge(run, "a")
    _judge(run, "b")
    assert _cells(_section(_report(run)[1], "二"), "指标")[1:3] == ["9", "4"]


def test_a_source_table_is_marked(run):
    make_list(run)
    _judge(run, "a")
    _judge(run, "b")
    part = _section(_report(run)[1], "二")
    assert _cells(part, f"`{CHANNEL}`")[2] == "没有" and _cells(part, f"`{LOAN}`")[2] == "有"


def test_what_changes_a_result_comes_first(run):
    make_list(run)
    both = {"S001": _wrong("S001", changes_result=False), "S002": _wrong("S002", overbroad=True)}
    _judge(run, "a", both)
    _judge(run, "b", both)
    part = _section(_report(run)[1], "三")
    assert part.index("S002") < part.index("S001") and "说宽了" in part


def test_two_reviewers_who_disagree_whether_the_result_changes_keep_the_careful_answer(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001", changes_result=False)})
    _judge(run, "b", {"S001": _wrong("S001")})
    part = _section(_report(run)[1], "三")
    assert part.index("会让取数结果变") < part.index("S001") < part.index("不影响取数结果")


def test_a_catalog_changed_after_the_list_is_pointed_out(run):
    make_list(run)
    _judge(run, "a")
    _judge(run, "b")
    assert "改过" not in _report(run)[1]
    data = ontology()
    data["concepts"][0]["definition"] = "new words"
    write(run / "onto/ontology.json", data)
    assert "目录在列清单之后改过" in _report(run)[1]


def test_there_is_no_total_score_and_no_blame(run):
    make_list(run)
    _judge(run, "a")
    _judge(run, "b")
    text = _report(run)[1]
    assert "总分" not in text and "准确率" not in text and "最早" not in text


def test_parts_that_were_not_done_say_so(run):
    make_list(run)
    text = _report(run)[1]
    assert "没做" in _section(text, "一") and "没做" in _section(text, "三") and "没做" in _section(text, "四")


def test_a_report_on_nothing_judged_is_not_a_clean_one(run):
    make_list(run, "--tables", CHANNEL)
    code, text = _report(run)
    assert code == 1 and "一位评审人的结果都没有" in _section(text, "五")
    assert "没有报出来的" not in text
    assert "查了 1 张" not in text and "选了 1 张" in text
    assert f"| `{LOAN}` | 没查 |" in text


def test_with_only_the_missing_facts_looked_for_no_table_counts_as_checked(run):
    make_list(run, "--tables", CHANNEL)
    fact = _one_fact(run, "a")
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{fact['id']}"])])
    text = _report(run)[1]
    assert "逐条核对没做" in _section(text, "二") and "查了 1 张" not in text


def test_a_run_without_a_list_exits_2(run):
    assert script("eval_report.py", "report", run).returncode == 2


def test_a_kept_older_round_is_not_a_second_reviewer(run):
    make_list(run)
    _judge(run, "a")
    _judge(run, "a.round1")
    code, text = _report(run)
    assert code == 1 and "只有 1 位评审人" in text and "a.round1" in _section(text, "五")
    assert _cells(_section(text, "二"), "粒度")[3] == "0"
    assert _check(run, "verdicts/a.round1.jsonl").returncode == 2


def test_an_error_the_third_reader_turned_down_stays_visible(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b")
    final = run / "evaluation/verdicts/final.jsonl"
    jsonl(final, [{"id": "S001", "verdict": "对"}])
    done = _check(run, "verdicts/final.jsonl")
    assert done.returncode == 1 and "理由" in done.stdout
    jsonl(final, [{"id": "S001", "verdict": "对", "reason": "the filter is in the upper layer"}])
    code, text = _report(run)
    part = _section(text, "三")
    assert code == 0 and "S001" in part and "the filter is in the upper layer" in part and "SQL keeps no test rows" in part
    assert "1 条由第三人定" in _section(text, "二")


def test_what_nobody_could_judge_names_what_is_missing(run):
    make_list(run)
    both = {"S001": {"id": "S001", "verdict": "判不了", "missing": "no metadata of the upstream table"}}
    _judge(run, "a", both)
    _judge(run, "b", both)
    part = _section(_report(run)[1], "三")
    assert "### 判不了" in part and "S001" in part and "no metadata of the upstream table" in part


def _of_kind(listing: dict, kind: str) -> list[dict]:
    return [s for s in listing["statements"] if s["kind"] == kind]


def test_one_mistake_in_several_statements_of_a_kind_is_told_once_with_every_text_whole(run):
    first, second, third = _of_kind(make_list(run), "属性定义")[:3]
    other = {"evidence": [{**QUOTE, "quote": "FROM demo_ods.loan_src"}]}
    both = {first["id"]: _wrong(first["id"]), second["id"]: _wrong(second["id"], **other), third["id"]: _wrong(third["id"], reason="another thing")}
    _judge(run, "a", both)
    _judge(run, "b", both)
    part = _section(_report(run)[1], "三")
    assert part.count("SQL keeps no test rows") == 1 and part.count("another thing") == 1
    assert f"**{first['id']}、{second['id']}**" in part
    assert all(" ".join(s["text"].split()) in part for s in (first, second, third))
    where = next(line for line in part.splitlines() if "FROM demo_ods.loan_src」" in line)
    assert second["id"] in where and first["id"] not in where


def test_statements_that_share_only_a_stock_reason_stay_apart(run):
    listing = make_list(run)
    kinds = [_of_kind(listing, "属性定义")[0]["id"], _of_kind(listing, "属性定义")[1]["id"], _of_kind(listing, "关系")[0]["id"]]
    both = {n: {"id": n, "verdict": "没依据", "reason": "nothing in the material"} for n in kinds}
    _judge(run, "a", both)
    _judge(run, "b", both)
    part = _section(_report(run)[1], "三")
    assert all(f"- **{n}**（" in part for n in kinds)


def test_an_error_settled_as_without_basis_keeps_the_error_and_its_quote(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b", {"S001": {"id": "S001", "verdict": "没依据", "reason": "found nothing"}})
    jsonl(run / "evaluation/verdicts/final.jsonl", [{"id": "S001", "verdict": "没依据", "reason": "only half of it is there"}])
    part = _section(_report(run)[1], "三")
    assert "only half of it is there" in part and "SQL keeps no test rows" in part and "WHERE is_test = 0" in part


def test_the_page_of_differences_shows_what_the_catalog_marked(run):
    listing = make_list(run)
    pending = next(s["id"] for s in listing["statements"] if s["pending"])
    owner = next(s["id"] for s in listing["statements"] if s["owner_confirmed"] and not s["pending"])
    _judge(run, "a", {pending: {"id": pending, "verdict": "待确认"}, owner: _wrong(owner)})
    _judge(run, "b")
    assert script("eval_report.py", "disputes", run).returncode == 0
    page = (run / "evaluation/disputes.md").read_text(encoding="utf-8")
    assert "【待确认】" in page.split(f"## {pending}")[1].split("\n## ")[0]
    assert "【负责人确认过】" in page.split(f"## {owner}")[1].split("\n## ")[0]


def test_a_quote_inside_another_one_is_shown_once(run):
    make_list(run)
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b", {"S001": _wrong("S001", evidence=[{**QUOTE, "quote": "FROM demo_ods.loan_src WHERE is_test = 0"}])})
    assert _section(_report(run)[1], "三").count("is_test = 0") == 1


def test_one_file_spelled_two_ways_is_quoted_once(run):
    make_list(run)
    folder = next(path for path in run.parent.rglob("t_loan.json")).parent.name
    _judge(run, "a", {"S001": _wrong("S001")})
    _judge(run, "b", {"S001": _wrong("S001", evidence=[{**QUOTE, "file": f"{folder}/t_loan.json"}])})
    assert _check(run, "verdicts/b.jsonl").returncode == 0
    assert _section(_report(run)[1], "三").count("WHERE is_test = 0") == 1


def test_a_sentence_repeated_in_many_statements_does_not_fill_the_report(run):
    """The first few are told whole; the rest by number and object, with the way to their text."""
    same = _of_kind(make_list(run), "属性定义")[:5]
    assert len(same) == 5
    for name in "ab":
        _judge(run, name, {s["id"]: _wrong(s["id"]) for s in same})
    part = _section(_report(run)[1], "三")
    assert "、".join(s["id"] for s in same) in part
    assert [f"    - {s['id']}：{' '.join(s['text'].split())}" in part for s in same] == [True] * 3 + [False] * 2
    rest = next(line for line in part.splitlines() if "statements.md" in line)
    assert all(s["id"] in rest and s["object"] in rest for s in same[3:])
    assert "1 处（5 条陈述）" in part


def test_a_binding_one_reviewer_reported_alone_does_not_stand(run):
    make_list(run)
    _judge(run, "a", {f"B:{LOAN}.fee": _wrong(f"B:{LOAN}.fee")})
    text = _report(run)[1]
    assert "报出并成立 0 个" in text and f"B:{LOAN}.fee" not in _section(text, "三")
    assert "查了 3 张" not in text


def test_a_file_outside_the_evaluation_is_not_checked_in_its_place(run, tmp_path):
    make_list(run)
    _judge(run, "a")
    other = jsonl(tmp_path / "elsewhere/verdicts/a.jsonl", [{"id": "S001", "verdict": "x"}])
    assert script("eval_report.py", "check", run, other).returncode == 2


def test_a_quote_is_looked_for_in_every_file_of_that_name(run):
    write(run.parent / "schema/t_loan.json", {"comment": "one row per loan and day"})
    assert script("eval_list.py", run, "--materials", run.parent / "tasks", run.parent / "schema", "--all").returncode == 0
    _judge(run, "a", {"S001": _wrong("S001", evidence=[{"file": "t_loan.json", "quote": "one row per loan and day"}])})
    assert _check(run, "verdicts/a.jsonl").returncode == 0


def test_an_empty_or_unreadable_facts_table_is_not_called_not_run(run):
    make_list(run)
    write(run / "evaluation/facts.md", "")
    assert "是空的" in _section(_report(run)[1], "一")
    (run / "evaluation/facts.md").write_bytes("# 输入事实表".encode("gb18030"))
    assert "读不出" in _section(_report(run)[1], "一")


def test_a_crash_is_not_an_unfinished_report(run):
    make_list(run)
    path = run / "evaluation/statements.json"
    path.write_text('{"materials": []}', encoding="utf-8")
    assert script("eval_report.py", "report", run).returncode == 3


# -- what one must know --------------------------------------------------------------------------

def _facts(run: Path, name: str, rows: list[dict] | None = None, tables=(CHANNEL,)) -> Path:
    if rows is None:
        rows = [{"id": f"{t}#{n}", "table": t, "aspect": aspect, "fact": "没有"} for t in tables for n, aspect in enumerate(ASPECTS)]
    return jsonl(run / f"evaluation/missed/{name}.jsonl", rows)


def _one_fact(run: Path, name: str) -> dict:
    fact = {"id": f"{CHANNEL}#0", "table": CHANNEL, "aspect": ASPECTS[0], "fact": "test rows are dropped", "evidence": [QUOTE]}
    rest = [{"id": f"{CHANNEL}#{n}", "table": CHANNEL, "aspect": a, "fact": "没有"} for n, a in enumerate(ASPECTS) if n]
    _facts(run, name, [fact, *rest])
    return fact


def test_every_aspect_of_every_table_has_an_answer(run):
    make_list(run, "--tables", CHANNEL)
    _facts(run, "a")
    assert _check(run, "missed/a.jsonl").returncode == 0
    path = _facts(run, "a")
    path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[1:]), encoding="utf-8")
    done = _check(run, "missed/a.jsonl")
    assert done.returncode == 1 and ASPECTS[0] in done.stdout


def test_a_fact_needs_a_real_quote(run):
    make_list(run, "--tables", CHANNEL)
    _one_fact(run, "a")
    assert _check(run, "missed/a.jsonl").returncode == 0
    path = run / "evaluation/missed/a.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("is_test = 0", "is_test = 7"), encoding="utf-8")
    assert _check(run, "missed/a.jsonl").returncode == 1


@pytest.mark.parametrize("more", [{"fact": 5}, {"table": [CHANNEL]}, {"aspect": {}}, {"id": ["x"]}])
def test_a_field_of_the_wrong_type_is_sent_back_and_breaks_nothing(run, more):
    make_list(run, "--tables", CHANNEL)
    fact = _one_fact(run, "a")
    _facts(run, "a", [{**fact, **more}])
    done = _check(run, "missed/a.jsonl")
    assert done.returncode == 1 and not done.stderr, done.stderr
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([["a"]], reason=7)])
    assert _report(run)[0] == 1


def test_what_the_third_reader_left_out_or_changed_stays_visible(run):
    make_list(run, "--tables", CHANNEL)
    for name in ("a", "b"):
        fact = _one_fact(run, name)
        jsonl(run / f"evaluation/missed/{name}.compare.jsonl", [{"id": fact["id"], "verdict": "都没写", "reason": "searched"}])
    _judge(run, "a")
    _judge(run, "b")
    jsonl(run / "evaluation/missed/final.jsonl", [
        _merged_fact([f"a:{fact['id']}"], verdict="都写了", reason="it is in the scope"), {"from": [f"b:{fact['id']}"], "drop": "same as the filter"}])
    code, text = _report(run)
    part = _section(text, "三")
    assert code == 0 and "same as the filter" in part and "test rows are dropped" in part
    assert "it is in the scope" in part and "都没写" in part


def test_a_fact_one_reviewer_missed_in_the_catalog_and_the_third_found_stays_visible(run):
    make_list(run, "--tables", CHANNEL)
    for name, verdict in (("a", "都没写"), ("b", "都写了")):
        fact = _one_fact(run, name)
        jsonl(run / f"evaluation/missed/{name}.compare.jsonl", [{"id": fact["id"], "verdict": verdict, "reason": "searched"}])
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{fact['id']}", f"b:{fact['id']}"], verdict="都写了")])
    part = _section(_report(run)[1], "三")
    assert "第三人没有采用的" in part and "判「都没写」" in part


def test_every_fact_is_compared_with_the_catalog(run):
    make_list(run, "--tables", CHANNEL)
    fact = _one_fact(run, "a")
    path = jsonl(run / "evaluation/missed/a.compare.jsonl", [{"id": fact["id"], "verdict": "都没写", "reason": "nothing"}])
    assert _check(run, "missed/a.compare.jsonl").returncode == 0
    jsonl(path, [{"id": fact["id"], "verdict": "写了", "reason": "nothing"}])
    assert _check(run, "missed/a.compare.jsonl").returncode == 1
    jsonl(path, [])
    done = _check(run, "missed/a.compare.jsonl")
    assert done.returncode == 1 and fact["id"] in done.stdout


def _merged_fact(sources: list[str], **more) -> dict:
    return {"from": sources, "table": CHANNEL, "fact": "test rows are dropped", "evidence": [QUOTE], "verdict": "写了事实，没写后果",
            "reason": "no consequence", "changes_result": True, "fix": "add it", **more}


def test_a_merged_list_may_not_drop_what_a_reviewer_said(run):
    make_list(run, "--tables", CHANNEL)
    _one_fact(run, "a")
    _one_fact(run, "b")
    path = jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{CHANNEL}#0"])])
    done = _check(run, "missed/final.jsonl")
    assert done.returncode == 1 and f"b:{CHANNEL}#0" in done.stdout
    jsonl(path, [_merged_fact([f"a:{CHANNEL}#0"]), {"from": [f"b:{CHANNEL}#0"], "drop": "same as the filter"}])
    assert _check(run, "missed/final.jsonl").returncode == 0


def test_a_merged_list_may_not_name_a_source_that_does_not_exist(run):
    make_list(run, "--tables", CHANNEL)
    _one_fact(run, "a")
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{CHANNEL}#0", "c:1"])])
    done = _check(run, "missed/final.jsonl")
    assert done.returncode == 1 and "c:1" in done.stdout


def test_what_is_missing_from_the_catalog_is_among_the_problems(run):
    make_list(run, "--tables", CHANNEL)
    _judge(run, "a")
    _judge(run, "b")
    for name in ("a", "b"):
        fact = _one_fact(run, name)
        jsonl(run / f"evaluation/missed/{name}.compare.jsonl", [{"id": fact["id"], "verdict": "都没写", "reason": "x"}])
    code, text = _report(run)
    assert code == 1 and "missed/final.jsonl" in _section(text, "五")
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{CHANNEL}#0", f"b:{CHANNEL}#0"])])
    code, text = _report(run)
    assert code == 0 and "test rows are dropped" in _section(text, "三") and "写了事实，没写后果" in _section(text, "三")


def test_a_fact_the_catalog_has_is_counted_but_is_no_problem(run):
    make_list(run, "--tables", CHANNEL)
    fact = _one_fact(run, "a")
    jsonl(run / "evaluation/missed/final.jsonl", [_merged_fact([f"a:{fact['id']}"], verdict="都写了")])
    text = _report(run)[1]
    assert "test rows are dropped" not in _section(text, "三") and "都写了 1 件" in text


# -- modelling -----------------------------------------------------------------------------------

def _opinion(**more) -> dict:
    return {"id": "1", "question": 3, "finding": "no parent relation", "basis": f"{LOAN}: channel_code",
            "effect": "totals by parent cannot be asked", "fix": "add a relation", **more}


@pytest.mark.parametrize("lost", ["basis", "effect", "fix", "finding"])
def test_an_opinion_without_basis_effect_or_fix_is_sent_back(run, lost):
    make_list(run)
    jsonl(run / "evaluation/model/a.jsonl", [_opinion(**{lost: ""})])
    assert _check(run, "model/a.jsonl").returncode == 1
    jsonl(run / "evaluation/model/a.jsonl", [_opinion()])
    assert _check(run, "model/a.jsonl").returncode == 0


def test_a_question_only_data_can_settle_needs_no_fix(run):
    make_list(run)
    jsonl(run / "evaluation/model/a.jsonl", [_opinion(fix="", needs_data="count the parents")])
    assert _check(run, "model/a.jsonl").returncode == 0


def test_opinions_of_both_and_of_one_are_apart(run):
    make_list(run)
    for name in ("a", "b"):
        jsonl(run / f"evaluation/model/{name}.jsonl", [_opinion(), _opinion(id="2"), _opinion(id="3")])
    jsonl(run / "evaluation/model/final.jsonl", [
        _opinion(**{"from": ["a:1", "b:1"], "finding": "both say"}), _opinion(**{"from": ["a:2"], "finding": "one says"}),
        _opinion(**{"from": ["a:3", "b:3"], "finding": "ask the data", "needs_data": "count"}), {"from": ["b:2"], "drop": "not so"}])
    part = _section(_report(run)[1], "四")
    assert part.index("两人都提") < part.index("both say") < part.index("只有一人提") < part.index("one says")
    assert part.index("one says") < part.index("要看数据") < part.index("ask the data")
    assert "not so" in part


def test_the_facts_table_is_part_of_the_report(run):
    make_list(run)
    write(run / "evaluation/facts.md", "# 输入事实表\n\n| 内容 | 数 |\n| --- | --- |\n| 有写入任务却没收的表 | 0 张 |\n")
    assert "有写入任务却没收的表" in _section(_report(run)[1], "一")


def test_the_check_and_the_report_agree_on_an_unknown_place(run):
    make_list(run)
    write(run / "evaluation/other/a.jsonl", "")
    assert _check(run, "other/a.jsonl").returncode == 2
