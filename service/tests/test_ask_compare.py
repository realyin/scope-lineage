"""W2: a follow-up's shown SQL against the turn it follows (pure over stored records)."""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources

import pytest
from test_ask_cases import _ask, _service

from scope_lineage_service.ask import compare
from scope_lineage_service.ask.store import Store
from scope_lineage_service.state import CatalogState

BASE = "SELECT c.gender_cd, COUNT(*) AS n FROM demo_dwd.cust c WHERE c.dt = '20261130' AND c.status = '1' GROUP BY c.gender_cd"


def _turn(number, sql, topic=1, named=True, placeholders=(), segments=None, notices=(), question="q"):
    return {"turn": number, "status": "done", "question": question, "answer": f"答案 {number}",
            "topic": topic, "block": {"topic": {"id": topic}} if named else None,
            "view": {"sql": sql, "placeholders": list(placeholders)},
            "segments": segments or [{"index": 1, "sql": sql, "role": "当前版", "note": None}],
            "notices": list(notices)}


def test_one_changed_condition_is_the_only_changed_line() -> None:
    turns = [_turn(1, BASE), _turn(2, BASE.replace("c.status = '1'", "c.status = '2'"))]
    cmp = compare.compare(turns, turns[1])
    assert cmp["title"] == "与第 1 轮的 SQL 相比" and cmp["label"] == "追问（话题 #1）"
    changed = [line for line in cmp["sql"]["lines"] if line[0] != " "]
    assert [op for op, _ in changed] == ["-", "+"] and "'2'" in changed[1][1]
    assert cmp["sql"]["normalised"] and not cmp["unchanged"]


def test_a_layout_only_rewrite_is_no_change() -> None:
    relaid = ("select c.gender_cd,\n       count(*) as n\n  from demo_dwd.cust c\n where c.dt = '20261130'\n"
              "   and c.status = '1'\n group by c.gender_cd")
    turns = [_turn(1, BASE), _turn(2, relaid)]
    cmp = compare.compare(turns, turns[1])
    assert not cmp["sql"]["changed"] and cmp["unchanged"]


def test_a_table_switch_shows_and_the_service_line_is_kept() -> None:
    line = "这一版换了表：去掉 demo_dwd.cust，加了 demo_dwd.cust2——取数范围可能变了，上一版是 #1 v1。"
    turns = [_turn(1, BASE), _turn(2, BASE.replace("demo_dwd.cust", "demo_dwd.cust2"), notices=[line])]
    cmp = compare.compare(turns, turns[1])
    assert cmp["table_switch"] == line and any("cust2" in text for op, text in cmp["sql"]["lines"] if op == "+")


def test_a_side_that_does_not_parse_is_compared_with_whitespace_pressed() -> None:
    turns = [_turn(1, "SELEC garbage   FROM t"), _turn(2, "SELEC garbage FROM t")]
    cmp = compare.compare(turns, turns[1])
    assert not cmp["sql"]["normalised"] and not cmp["sql"]["changed"]


def test_only_a_placeholder_changed_still_shows() -> None:
    # printing drops the comment inside IN (...): the SQL reads the same, the placeholder line must not
    before = "SELECT COUNT(*) FROM demo_dwd.cust c WHERE c.id IN (/* 待确认：取哪些 id */ 'a')"
    after = "SELECT COUNT(*) FROM demo_dwd.cust c WHERE c.id IN (/* 待确认：只取有效 id */ 'a')"
    turns = [_turn(1, before, placeholders=[{"text": "待确认：取哪些 id", "table": "demo_dwd.cust", "column": "id"}]),
             _turn(2, after, placeholders=[{"text": "待确认：只取有效 id", "table": "demo_dwd.cust", "column": "id"}])]
    cmp = compare.compare(turns, turns[1])
    assert not cmp["sql"]["changed"]
    assert cmp["placeholders"] == {"added": ["待确认：只取有效 id"], "removed": ["待确认：取哪些 id"], "same": []}
    assert not cmp["unchanged"]


def test_without_a_brief_the_turn_before_is_compared_and_the_title_says_so() -> None:
    # no brief, two SQL segments (a diagnosis, then the changed one): view.sql is the first
    diagnosis = "SELECT COUNT(*) FROM demo_dwd.cust c"
    second = _turn(2, diagnosis, named=False, topic=1,
                   segments=[{"index": 1, "sql": diagnosis, "role": None}, {"index": 2, "sql": BASE, "role": None}])
    turns = [_turn(1, BASE), second]
    cmp = compare.compare(turns, second)
    assert cmp["adjacent"] and cmp["title"].endswith("（本轮没有话题信息，按上一轮比较）")
    assert cmp["label"] == "话题未知"
    assert any(op == "+" and text.strip() == "COUNT(*)" for op, text in cmp["sql"]["lines"])


def test_a_new_topic_and_a_turn_without_sql_have_no_comparison() -> None:
    turns = [_turn(1, BASE), _turn(2, BASE, topic=2)]
    assert compare.compare(turns, turns[1]) is None and compare.topic_label(turns, turns[1]) == "新话题"
    turns = [_turn(1, None), _turn(2, BASE)]
    assert compare.compare(turns, turns[1]) is None
    assert compare.compare([_turn(1, BASE)], _turn(1, BASE)) is None


def test_a_same_topic_turn_further_back_is_the_one_compared() -> None:
    turns = [_turn(1, BASE), _turn(2, "SELECT 1", topic=2), _turn(3, BASE.replace("'1'", "'3'"))]
    assert compare.compare(turns, turns[2])["against"] == 1


def test_a_follow_up_on_the_second_ask_is_compared_with_that_asks_sql() -> None:
    other = "SELECT COUNT(*) AS n FROM demo_dwd.loan l WHERE l.dt = '20261130' AND l.kind = '1'"
    turns = [_turn(1, BASE, segments=[
        {"index": 1, "sql": BASE, "role": "当前版", "topic": 1, "version": 1},
        {"index": 2, "sql": other, "role": "另一问", "topic": 2, "version": 1, "placeholders": [{"text": "类别"}]}]),
        _turn(2, other.replace("'1'", "'3'"), topic=2)]
    cmp = compare.compare(turns, turns[1])

    assert compare.topic_label(turns, turns[1]) == "追问（话题 #2）"
    assert cmp["against"] == 1 and cmp["previous"]["sql"] == other
    assert [line for op, line in cmp["sql"]["lines"] if op == "-"] and "gender_cd" not in str(cmp["sql"]["lines"])
    assert cmp["placeholders"]["removed"] == ["类别"]


def test_the_service_returns_the_comparison_with_the_reasoning(inputs, tmp_path) -> None:
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]), pending=str(inputs["pending"]))
    service = _service(state, Store(tmp_path / "s"))
    conv, first = _ask(service, "客户数")
    assert service.reasoning(conv.id, first.id)["compare"] is None
    conv, second = _ask(service, "只看女性", conv.id)
    read = service.reasoning(conv.id, second.id)
    # the fake model's follow-up names topic #1 and shows no SQL: a follow-up, nothing to compare
    assert read["topic_label"] == "追问（话题 #1）" and read["compare"] is None
    record = conv.turns[1]
    record["view"] = {**conv.turns[0]["view"], "sql": conv.turns[0]["view"]["sql"].replace("1 = 1", "2 = 2", 1)}
    cmp = service.reasoning(conv.id, second.id)["compare"]
    assert cmp["against"] == 1 and cmp["sql"]["changed"] and cmp["previous"]["answer"]


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
def test_the_strip_says_each_line() -> None:
    module = (resources.files("scope_lineage_service") / "static").joinpath("askview.js").as_uri()
    cmp = {"title": "与第 1 轮的 SQL 相比", "against": 1, "unchanged": False, "role_note": "改了状态",
           "table_switch": None, "sql": {"lines": [[" ", "SELECT"], ["-", "a"], ["+", "b"]], "changed": True, "normalised": True},
           "placeholders": {"added": ["待确认：x"], "removed": [], "same": ["待确认：y"]}}
    same = {**cmp, "unchanged": True, "role_note": None,
            "sql": {"lines": [[" ", "SELECT"]], "changed": False, "normalised": False}, "placeholders": None}
    script = (f"import {{ compareModel }} from '{module}';\n"
              f"console.log(JSON.stringify([compareModel({json.dumps(cmp, ensure_ascii=False)}),"
              f" compareModel({json.dumps(same, ensure_ascii=False)})]));")
    done = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    changed, unchanged = json.loads(done.stdout)
    assert changed["lines"] == ["模型说明：改了状态", "SQL：改了 2 行（展开看）", "占位：新增 待确认：x / 不变 1 处"]
    assert changed["back"] == "回到第 1 轮的 SQL"
    assert unchanged["title"] == "与第 1 轮的 SQL 相比：无变化"
    assert unchanged["lines"][0].startswith("SQL：无变化（有一方未能规范化")
