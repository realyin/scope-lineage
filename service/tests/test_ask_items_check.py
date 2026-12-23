"""``check_sql`` in the panel adds 问题的各项: each 筛选 / 时间 item's chosen column must be in a
condition of the SQL (WHERE, JOIN ON, HAVING, a CASE WHEN or FILTER condition) and each 分组
item's in GROUP BY; the ones that are not are listed, so a qualifier the asker gave does not
silently drop out of the main SQL."""

from __future__ import annotations

import pytest
from service_paths import LOAN

from scope_lineage.render.catalog_view import CatalogView
from scope_lineage_service.ask.items_check import items_not_in_sql, render_items
from scope_lineage_service.ask.tools import ConversationTools, ToolBox
from scope_lineage_service.state import CatalogState

T = "d.loan_df"
DOC = {
    "concepts": [{"id": "concept:l", "name": "借据", "attributes": [
        {"id": "attr:l.amt", "name": "本金"}, {"id": "attr:l.st", "name": "状态"},
        {"id": "attr:l.org", "name": "机构"}, {"id": "attr:l.day", "name": "放款日"}]}],
    "representations": [{"table": T, "concept": "concept:l", "bindings": [
        {"column": "amt", "to": "attribute", "ref": "attr:l.amt"},
        {"column": "st", "to": "attribute", "ref": "attr:l.st"},
        {"column": "org", "to": "attribute", "ref": "attr:l.org"},
        {"column": "day", "to": "attribute", "ref": "attr:l.day"}]}],
    "identifiers": [], "code_sets": [], "metrics": [], "terms": [], "relations": [], "constraints": [],
}
VIEW = CatalogView(DOC)


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]),
                        pending=str(inputs["pending"]))
PLAN = [{"id": "E1", "category": "度量", "phrase": "本金合计"},
        {"id": "E2", "category": "筛选", "phrase": "逾期的"},
        {"id": "E3", "category": "时间", "phrase": "上月放款"},
        {"id": "E4", "category": "分组", "phrase": "按机构"}]


def _choice(**verdicts):
    use = {"E1": ["attr:l.amt"], "E2": ["attr:l.st"], "E3": [T + ".day"], "E4": ["attr:l.org (机构)"]}
    return {"tables": [{"table": T}], "items": [
        {"item": item, "verdict": verdicts.get(item, "找到"), "use": refs} for item, refs in use.items()]}


def _missing(sql, choice=None, plan=PLAN):
    return [(m["item"], m["where"]) for m in items_not_in_sql(VIEW, plan, choice or _choice(), sql)]


def test_items_in_where_and_group_by_are_not_listed() -> None:
    sql = (f"SELECT t.org, SUM(t.amt) FROM {T} t WHERE t.st = 'OVD' AND t.day >= '2024-01-01' "
           "GROUP BY t.org")
    assert _missing(sql) == []


def test_a_filter_dropped_from_the_sql_is_listed_with_where_it_belongs() -> None:
    sql = f"SELECT t.org, SUM(t.amt) FROM {T} t WHERE t.day >= '2024-01-01' GROUP BY t.org"
    assert _missing(sql) == [("E2", "condition")]
    sql = f"SELECT SUM(t.amt) FROM {T} t WHERE t.st = 'OVD' AND t.day >= '2024-01-01'"
    assert _missing(sql) == [("E4", "group")]


def test_a_column_only_selected_is_not_a_condition() -> None:
    sql = f"SELECT t.org, t.st, SUM(t.amt) FROM {T} t WHERE t.day >= '2024-01-01' GROUP BY t.org, t.st"
    assert _missing(sql) == [("E2", "condition")]


def test_case_when_having_join_and_a_subquery_count_as_conditions() -> None:
    case = (f"SELECT t.org, SUM(CASE WHEN t.st = 'OVD' THEN t.amt END) FROM {T} t "
            "WHERE t.day >= '2024-01-01' GROUP BY t.org")
    assert _missing(case) == []
    having = (f"SELECT t.org, t.st, SUM(t.amt) FROM {T} t GROUP BY t.org, t.st, t.day "
              "HAVING t.st = 'OVD' AND MAX(t.day) >= '2024-01-01'")
    assert _missing(having) == []
    nested = (f"SELECT x.org, SUM(x.amt) FROM (SELECT * FROM {T} WHERE st = 'OVD' "
              "AND day >= '2024-01-01') x GROUP BY x.org")
    assert _missing(nested) == []


def test_the_same_column_name_on_another_table_counts() -> None:
    other = ("SELECT o.org, SUM(o.amt) FROM d.other_df o WHERE o.st = 'OVD' AND o.day >= '2024-01-01' "
             "GROUP BY o.org")
    assert _missing(other) == []


def test_items_not_judged_are_left_out() -> None:
    sql = f"SELECT SUM(t.amt) FROM {T} t"
    # nothing found (a placeholder), kept from the last answer, or a reference that names no column
    choice = _choice(E2="没找到")
    choice["items"][2]["use"] = ["沿用"]
    choice["items"][3]["use"] = ["attr:l.nowhere"]
    assert _missing(sql, choice) == []
    # an item choose did not cover, or a SQL that does not parse
    assert _missing(sql, {"items": [], "tables": []}) == []
    assert _missing("SELECT FROM WHERE", _choice()) == []


def test_the_text_names_each_item_its_words_and_columns() -> None:
    missing = items_not_in_sql(VIEW, PLAN, _choice(), f"SELECT SUM(t.amt) FROM {T} t")
    text = render_items(missing)
    assert text.startswith("\n问题的各项：")
    assert "E2（筛选「逾期的」）选的 attr:l.st" in text and "不在条件里" in text
    assert "E4（分组「按机构」）" in text and "不在 GROUP BY 里" in text
    assert "主写法" in text and "改用了别的列" in text
    assert render_items([]) == ""


def test_the_panel_check_adds_the_section_once_choose_has_run(state) -> None:
    tools = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))
    sql = f"SELECT SUM(l.principal_amt) FROM {LOAN} l WHERE l.dt = '2024-01-31'"
    assert "问题的各项" not in tools.call("check_sql", {"sql": sql}).text  # no choose yet
    tools.call("plan", {"kind": "写取数 SQL", "approach": "逾期借据本金合计", "items": [
        {"id": "E1", "category": "度量", "phrase": "本金合计", "find": "本金"},
        {"id": "E2", "category": "筛选", "phrase": "逾期的", "find": "状态"}]})
    tools.call("choose", {"items": [
        {"item": "E1", "verdict": "找到", "use": ["attr:loan.principal"]},
        {"item": "E2", "verdict": "找到", "use": ["attr:loan.loan_status"]}], "tables": [{"table": LOAN}]})
    outcome = tools.call("check_sql", {"sql": sql})
    assert "E2（筛选「逾期的」）" in outcome.text
    assert outcome.data["items_missing"] == [
        {"item": "E2", "category": "筛选", "phrase": "逾期的", "use": ["attr:loan.loan_status"],
         "where": "condition"}]
    kept = tools.call("check_sql", {"sql": sql + " AND l.loan_status = 'OVD'"})
    assert "问题的各项" not in kept.text and "items_missing" not in kept.data
    # a new plan drops the old choice: its items are checked against a new choose only
    tools.call("plan", {"kind": "写取数 SQL", "approach": "逾期借据本金合计", "items": [
        {"id": "E1", "category": "度量", "phrase": "本金合计", "find": "本金"},
        {"id": "E2", "category": "筛选", "phrase": "逾期的", "find": "状态"}]})
    assert "问题的各项" not in tools.call("check_sql", {"sql": sql}).text


def test_the_ask_search_tool_takes_concepts(state) -> None:
    tools = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))
    scoped = tools.call("search_catalog", {"text": "状态 性别", "concepts": ["concept:loan"], "limit": 30})
    assert scoped.ok and "attr:loan.loan_status" in scoped.data["hit_ids"]
    assert "attr:customer.gender" not in scoped.data["hit_ids"]


def test_a_sql_for_one_of_several_asks_is_checked_against_that_asks_items(state) -> None:
    tools = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))
    items = [{"id": "E1", "category": "度量", "phrase": "本金合计", "find": "本金", "ask": 1},
             {"id": "E2", "category": "筛选", "phrase": "逾期的", "find": "状态", "ask": 1},
             {"id": "E3", "category": "分组", "phrase": "按状态", "find": "状态", "ask": 2},
             {"id": "E4", "category": "时间", "phrase": "一月底", "find": "日期"}]
    assert tools.call("plan", {"kind": "写取数 SQL", "approach": "两问", "items": items}).ok
    assert tools.call("choose", {"tables": [{"table": LOAN}], "items": [
        {"item": "E1", "verdict": "找到", "use": ["attr:loan.principal"]},
        {"item": "E2", "verdict": "找到", "use": ["attr:loan.loan_status"]},
        {"item": "E3", "verdict": "找到", "use": ["attr:loan.loan_status"]},
        {"item": "E4", "verdict": "找到", "use": [LOAN + ".dt"]}]}).ok
    first = f"SELECT SUM(l.principal_amt) FROM {LOAN} l WHERE l.dt = '2024-01-31' AND l.loan_status = 'OVD'"

    def missed(**args):
        outcome = tools.call("check_sql", args)
        assert outcome.ok, outcome.text
        return [m["item"] for m in outcome.data.get("items_missing") or []], outcome.text

    assert missed(sql=first, asks=[1])[0] == [] and missed(sql=first, asks=1)[0] == []
    # an item no ask owns belongs to every ask; two asks in one SQL are both checked
    assert missed(sql=first.replace("l.dt = '2024-01-31'", "1 = 1"), asks=[1])[0] == ["E4"]
    assert missed(sql=first, asks=[1, 2])[0] == ["E3"]
    # without asks every item is checked, and the note says how to name the ask
    found, text = missed(sql=first)
    assert found == ["E3"] and "asks" in text
    assert missed(sql=first, asks=[7])[0] == ["E3"]  # no item is of that ask: nothing is hidden


def test_asks_is_a_panel_argument_the_catalog_tool_never_sees(state) -> None:
    tools = ConversationTools(ToolBox(state, max_sql=8192), lambda **_: (True, "", {}))
    def props(box):
        return next(t for t in box.definitions() if t["name"] == "check_sql")["input_schema"]["properties"]
    assert "asks" in props(tools) and "asks" not in props(tools.toolbox)
    assert not tools.call("check_sql", {"sql": "SELECT 1", "asks": "one"}).ok
