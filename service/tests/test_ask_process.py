"""The process view: each step's purpose, what was done, what came back and how the result
was used in the final answer -- built by code from the run's events, never by the model."""

from __future__ import annotations

from scope_lineage_service.ask.process import build_process

T1 = "demo_dwd.dwd_lending_loan_df"
T2 = "demo_dwd.dwd_party_customer_info_df"
SQL = f"SELECT SUM(l.principal_amt) FROM {T1} l WHERE l.dt = '20240131' AND l.loan_status = '2'"
ANSWER = f"这样取：\n```sql\n{SQL}\n```\n条件：只取一个分区（表 · 范围 r1）；状态见约束 cons:loan_active。q1 未定。"


def call(id_, name, **args):
    return {"type": "tool_call", "id": id_, "name": name, "input": args}


def result(id_, name, ok=True, **data):
    return {"type": "tool_result", "id": id_, "name": name, "ok": ok, "data": data}


EVENTS = [
    {"type": "turn", "turn": 1, "text": "先找一下放款金额在哪张表。"},
    call("a", "search_catalog", text="放款金额", kinds=["attribute"]),
    result("a", "search_catalog", hits=[
        {"kind": "attribute", "id": "attr:loan.principal", "name": "放款金额", "where": f"贷款（concept:loan）；{T1}.principal_amt"},
        {"kind": "attribute", "id": "attr:customer.gender", "name": "性别", "where": f"客户（concept:customer）；{T2}.gender_cd"},
    ]),
    {"type": "turn", "turn": 2, "text": ""},
    call("b", "catalog_context", tables=[T1, T2], brief=True),
    result("b", "catalog_context", tables=[T1, T2], columns=[], concepts=[], missing=["column foo"], facts=[
        {"table": T1, "row": "一笔贷款", "partition": {"reading": "full_copy", "columns": ["dt"],
         "format": {"shape": "yyyyMMdd", "example": "20240105"}},
         "rules": ["r1", "r2"], "constraints": ["cons:loan_active"], "questions": [{"id": "q1", "text": "唯一键？"}]},
        {"table": T2, "row": "一个客户", "partition": None, "rules": [], "constraints": [], "questions": []},
    ]),
    call("c", "check_sql", sql=SQL),
    result("c", "check_sql", errors=0, warnings=1, infos=0, findings=[
        {"severity": "warning", "rule": "code_value_unknown", "message": "loan_status 与 '9' 比较……"}]),
    call("d", "check_sql", sql=SQL),
    result("d", "check_sql", errors=0, warnings=0, infos=0, findings=[]),
]


def steps(process):
    return [s for phase in process["phases"] for s in phase["steps"]]


def test_every_step_says_purpose_action_result_and_use():
    process = build_process(EVENTS, ANSWER, SQL, [T1])
    first = steps(process)[0]
    assert first["purpose"].startswith("从问题里的词") and "先找一下放款金额在哪张表" in first["purpose"]
    assert first["did"] == "在目录里搜「放款金额」，只看属性"
    assert any("放款金额" in line for line in first["got"])
    assert any(u["mark"] == "used" and "principal_amt" in u["text"] for u in first["used"])
    assert any(u["mark"] == "unused" and "1 条" in u["text"] for u in first["used"])


def test_a_context_step_marks_tables_rules_and_the_partition_it_used():
    step = steps(build_process(EVENTS, ANSWER, SQL, [T1]))[1]
    assert step["did"].startswith("取 2 张表的取数包")
    got = " ".join(step["got"])
    assert "每个分区一份全量" in got and "yyyyMMdd" in got and "没找到：column foo" in got
    used = {u["text"]: u["mark"] for u in step["used"]}
    assert used[f"{T1}：用在最终 SQL 里"] == "used"
    assert used[f"{T2}：最终 SQL 没用这张表"] == "unused"
    assert any("r1" in t and m == "used" for t, m in used.items())
    assert any("cons:loan_active" in t and m == "used" for t, m in used.items())
    assert any("只取了一个分区" in t for t in used)


def test_check_rounds_say_what_was_fixed_and_what_stayed():
    rounds = [s for s in steps(build_process(EVENTS, ANSWER, SQL, [T1])) if s["tool"] == "check_sql"]
    assert rounds[0]["got"][0] == "错误 0，警告 1"
    assert rounds[0]["used"][0]["text"].startswith("code_value_unknown：下一次检查已经没有")
    assert rounds[1]["used"][0]["text"] == "没有问题，SQL 按这一版给出"


def test_steps_are_grouped_into_phases_and_there_is_a_one_line_summary():
    process = build_process(EVENTS, ANSWER, SQL, [T1])
    assert [p["title"] for p in process["phases"]] == ["找候选", "读表", "写 SQL 并检查"]
    assert process["summary"].startswith("先在目录里检索 1 次")
    assert "检查 2 次" in process["summary"] and "最后一次没有问题" in process["summary"]


def test_a_failed_tool_says_so_and_has_nothing_used():
    events = [call("x", "query_catalog", kind="attribute", term="nope"),
              {"type": "tool_result", "id": "x", "name": "query_catalog", "ok": False, "error": "坏了", "data": {}}]
    (step,) = steps(build_process(events, "答案", None, []))
    assert step["got"] == ["工具出错：坏了"] and step["used"] == []
