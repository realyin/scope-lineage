"""A column nobody read values of lists what other tables' columns of the same attribute hold:
a lead that names where it was read, never this table's own values, and nothing ``check-sql``
or ``query value`` takes for them."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence
from scope_lineage.render.catalog_query import query_catalog
from scope_lineage.render.catalog_sql_check import check_sql
from scope_lineage.scope.query_facts import query_facts
from tests.core.catalog_demo import item
from tests.core.test_catalog_profile_evidence import _profile
from tests.core.test_catalog_value_usage import COLUMN, WAIVER, _demo

UNREAD, HERE = "demo_dwd.dwd_collection_fee_waiver_hist_df", "branch_nm"  # which nobody read


def _document(tmp_path: Path, here=None, there=None, **attribute) -> dict:
    """The demo with the branch also on a second table of fee waivers (``here`` changes that
    column); ``there`` changes the first table's, whose values are read."""
    document = build_ontology(load_catalog(_demo(tmp_path, **attribute)))
    first = item(document["representations"], "table", WAIVER)
    item(first["bindings"], "column", COLUMN).update(there or {})
    return _with_table(document, UNREAD, {"column": HERE, **(here or {})})


def _with_table(document: dict, table: str, branch: dict) -> dict:
    """A copy of the fee waivers' table, its branch column changed by ``branch``."""
    rep = copy.deepcopy(item(document["representations"], "table", WAIVER))
    rep["table"] = table
    column = item(rep["bindings"], "column", COLUMN)
    for key in ("holds", "lang", "code_map"):
        column.pop(key, None)
    column.update(branch)
    document["representations"].append(rep)
    return document


def _read(document: dict, reads: dict, readers=None, whole=()) -> dict:
    """``{(table, column): (values, complete)}`` read by a platform."""
    profiles = {}
    for (table, column), (values, complete) in reads.items():
        profile = _profile(table)
        profile["columns"] = [{"column": column, "type": "string", "null_rows": 0, "empty_rows": 0, "flags": [],
                               "values": {"complete": complete,
                                          "items": [{"value": v, "count": 1000} for v in values]}}]
        profiles[table] = profile
    found = attach_profile_evidence(document, profiles)
    for table, count in (readers or {}).items():
        found["evidence"]["representations"].setdefault(table, {})["platform_readers"] = count
    for key in whole:
        found["evidence"]["bindings"][key]["seen_values"]["covers"] = "whole_table"
    return found


def _column(document: dict, column=f"{UNREAD}.{HERE}", brief=False):
    pack = context_pack(document, [], columns=[column], brief=brief)
    return pack["columns"][0], render_context_text(pack)


ONE = {(WAIVER, COLUMN): (["城东网点", "城西网点"], True)}


def test_an_unread_column_lists_what_the_same_attribute_holds_elsewhere(tmp_path) -> None:
    column, text = _column(_read(_document(tmp_path), ONE))
    (entry,) = column["values_elsewhere"]
    assert (entry["column"], entry["values"], entry["complete"]) == \
        (f"{WAIVER}.{COLUMN}", ["城东网点", "城西网点"], True)
    assert "本列没有读到取值，这些不是本表的；是否适用于本表没有证明" in text
    assert f"来自 {WAIVER}.{COLUMN}" in text and "'城东网点'、'城西网点'" in text
    assert "measured" not in column["catalog"] and "seen_values" not in column["catalog"]


def test_a_column_with_a_read_of_its_own_borrows_nothing(tmp_path) -> None:
    document = _read(_document(tmp_path), {**ONE, (UNREAD, HERE): (["城南网点"], True)})
    assert "values_elsewhere" not in _column(document)[0]
    assert "values_elsewhere" not in _column(document, f"{WAIVER}.{COLUMN}")[0]


def test_without_any_read_nothing_is_said(tmp_path) -> None:
    column, text = _column(_document(tmp_path))
    assert "values_elsewhere" not in column and "别的表上的取值" not in text


@pytest.mark.parametrize("here, there", [
    ({"lang": "en"}, None),
    ({"holds": ["key"]}, None),
    ({"code_map": {"1": "城东"}}, {"code_map": {"E": "城东"}}),
])
def test_columns_that_store_it_another_way_lend_nothing(tmp_path, here, there) -> None:
    assert "values_elsewhere" not in _column(_read(_document(tmp_path, here, there), ONE))[0]


def test_a_free_text_lends_nothing(tmp_path) -> None:
    assert "values_elsewhere" not in _column(_read(_document(tmp_path, free_text=True), ONE))[0]


def _three(tmp_path) -> dict:
    """The branch on two more tables, all read."""
    document = _document(tmp_path)
    for table in ("demo_dwd.a_df", "demo_dwd.b_df"):
        _with_table(document, table, {})
    return document


def test_complete_lists_come_first_then_whole_tables_then_the_most_read(tmp_path) -> None:
    reads = {(WAIVER, COLUMN): (["甲店"], True), ("demo_dwd.a_df", COLUMN): (["乙店"], True),
             ("demo_dwd.b_df", COLUMN): (["丙店"], True)}
    document = _three(tmp_path)
    readers = {WAIVER: 1, "demo_dwd.a_df": 9, "demo_dwd.b_df": 5}

    def order(**kw):
        found = _column(_read(document, reads, readers, **kw))[0]["values_elsewhere"]
        return [e["column"].split(".")[1] for e in found]

    assert order() == ["a_df", "b_df"]  # two of the three, the most read
    assert order(whole=[f"demo_dwd.b_df.{COLUMN}"])[0] == "b_df"


def test_long_lists_are_cut_and_counted_and_brief_shows_less(tmp_path) -> None:
    document = _read(_document(tmp_path), {(WAIVER, COLUMN): ([f"网点{i:02d}" for i in range(15)], True)})
    full, brief = _column(document), _column(document, brief=True)
    assert len(full[0]["values_elsewhere"][0]["values"]) == 12 and "另有 3 个没有列出" in full[1]
    assert len(brief[0]["values_elsewhere"][0]["values"]) == 8 and "另有 7 个没有列出" in brief[1]


def test_neither_the_check_nor_a_value_lookup_takes_them_for_this_tables(tmp_path) -> None:
    plain = _document(tmp_path)
    read = _read(plain, ONE)
    sql = f"SELECT count(*) FROM {UNREAD} WHERE {HERE} = '没有的网点'"

    def said(document):
        return [(f["rule"], f["message"]) for f in check_sql(document, query_facts(sql))["findings"]]

    assert said(read) == said(plain)
    assert HERE not in str(query_catalog(read, "value", "城东网点"))


@pytest.mark.parametrize("second, apart", [(["丙店"], True), (["甲店", "丙店"], False)])
def test_two_sources_that_share_no_value_say_so(tmp_path, second, apart) -> None:
    document = _with_table(_document(tmp_path), "demo_dwd.a_df", {})
    column, text = _column(_read(document, {(WAIVER, COLUMN): (["甲店"], True), ("demo_dwd.a_df", COLUMN): (second, True)}))
    assert [e.get("shares_none", False) for e in column["values_elsewhere"]] == [False, apart]
    assert ("没有一个相同的值" in text) is apart
