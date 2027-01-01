"""A column that stores a dictionary's words, or several of its codes in one cell.

``by_meaning``: two or more of the column's values *are* meanings of one set -- no comment
has to name the set, the words themselves do. ``by_pieces``: the column's comment names the
set, and its cells, cut at one delimiter, hold the set's codes. Both stand beside ``bound``
and change nothing there: the packets read ``bound`` alone.
"""

from __future__ import annotations

from scope_lineage.render.glossary_dictionary import apply_dictionary
from scope_lineage.render.glossary_markdown import _dictionary_section


def _set(group, name, pairs, layer="dwd"):
    return {"group": group, "layer": layer, "name": name,
            "values": [{"value": v, "meaning": m} for v, m in pairs]}


LOCKS = _set("1", "退单码", [("RX", "RX_门店退单"), ("QA", "超期取消"), ("QX", "超期取消"), ("QC", "提前完结"),
                          ("B", "冻结")])


def _applied(values, comment="退单原因", sets=(LOCKS,), literals=()):
    glossary = {"terms": [{"column": "rsn", "comments": [{"text": comment, "tables": ["db.acct"], "count": 1}]}],
                "values": [{"column_ref": "db.acct.rsn", "column": "rsn", "value": v, "meaning": None} for v in literals]}
    profile = {"table": "db.acct", "columns": [{"column": "rsn", "values": {
        "complete": True, "items": [{"value": v, "count": 1} for v in values]}}]}
    apply_dictionary(glossary, {"sets": list(sets), "source": {}}, [profile])
    return glossary["dictionary_applied"]


def test_values_that_are_a_sets_meanings_bind_without_a_comment() -> None:
    applied = _applied(["RX_门店退单", "提前完结", "人工补录", ""])
    assert applied["bound"] == []
    assert applied["by_meaning"] == [{
        "column_ref": "db.acct.rsn", "set": {"group": "1", "layer": "dwd", "name": "退单码"}, "overlap": "2/3",
        "values": [{"value": "RX_门店退单", "codes": ["RX"]}, {"value": "提前完结", "codes": ["QC"]}]}]
    assert applied["summary"]["by_meaning"] == 1


def test_a_meaning_of_several_codes_names_them_all() -> None:
    (entry,) = _applied(["超期取消", "提前完结"])["by_meaning"]
    assert entry["values"][1] == {"value": "超期取消", "codes": ["QA", "QX"]}


def test_one_shared_phrase_or_short_words_bind_nothing() -> None:
    assert "by_meaning" not in _applied(["提前完结", "别的原因"])
    flags = _set("2", "标志", [("1", "是"), ("0", "否"), ("2", "成功"), ("3", "失败")])
    assert "by_meaning" not in _applied(["是", "否", "成功", "失败"], sets=[flags])


def test_sets_that_share_as_many_phrases_are_all_named() -> None:
    other = _set("9", "取消码", [("X1", "超期取消"), ("X2", "提前完结")])
    (entry,) = _applied(["超期取消", "提前完结"], sets=[LOCKS, other])["by_meaning"]
    assert entry["agreeing"] == [{"group": "9", "layer": "dwd", "name": "取消码"}]
    assert entry["values"][0]["codes"] == ["QC", "X2"]


def test_cells_holding_several_codes_are_cut_and_bound() -> None:
    applied = _applied(["|RX|QC|", "|QA|ZZ|", "|B|"], comment="退单码列表")
    assert applied["by_pieces"] == [{
        "column_ref": "db.acct.rsn", "set": {"group": "1", "layer": "dwd", "name": "退单码"}, "delimiter": "|",
        "overlap": "4/5",
        "pieces": [{"value": "B", "meaning": "冻结"}, {"value": "QA", "meaning": "超期取消"},
                   {"value": "QC", "meaning": "提前完结"}, {"value": "RX", "meaning": "RX_门店退单"}],
        "unknown_pieces": ["ZZ"]}]


def test_pieces_need_a_comment_that_names_the_set_and_two_codes() -> None:
    assert "by_pieces" not in _applied(["|RX|QC|"], comment="退单原因")
    assert "by_pieces" not in _applied(["RX|别的"], comment="退单码")


def test_sets_that_read_the_pieces_differently_bind_nothing() -> None:
    other = _set("9", "退单码", [("RX", "甲"), ("QC", "乙")])
    assert "by_pieces" not in _applied(["|RX|QC|"], comment="退单码", sets=[LOCKS, other])


def test_the_page_lists_both() -> None:
    page = "\n".join(_dictionary_section({"dictionary_applied": _applied(["超期取消", "提前完结"])}))
    assert "存的是字典的说明文字" in page and "`db.acct.rsn`" in page and "超期取消=QA/QX" in page
    page = "\n".join(_dictionary_section({"dictionary_applied": _applied(["|RX|QC|"], comment="退单码")}))
    assert "一格存多个码" in page and "分隔符 `|`" in page
