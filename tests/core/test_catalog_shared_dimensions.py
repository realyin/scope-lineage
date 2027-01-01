"""A dimension table read for one column explains a column of the same name when the values say
it is the same code system, and only then; what is filled in says where it comes from."""

from __future__ import annotations

import pytest

from scope_lineage.render.catalog_shared_dimensions import shared_dimensions
from scope_lineage.render.catalog_value_meanings import meaning_lines, value_meanings

GOODS = {f"{n:04d}": f"goods {n}" for n in range(1, 41)}


def _dim(meanings=None, other=None, table="db.dim_goods", **more):
    return {"table": table, "code_column": "c", "name_column": "n", "linked_by": "inferred",
            "meanings": meanings or {}, **({"other_meanings": other} if other else {}), **more}


def _table(**columns):
    """``name=(values, dimension or None)``"""
    return {"probe": {"status": "full"}, "columns": [
        {"column": name, "values": {"complete": True, "items": [{"value": v, "count": 9} for v in values]},
         **({"dimension": dimension} if dimension else {})}
        for name, (values, dimension) in columns.items()]}


def _found(values, dimension=None, name="goods_cd", source=None):
    return shared_dimensions({
        "db.a": _table(goods_cd=(["0001"], source or _dim({"0001": "goods 1"}, GOODS))),
        "db.b": _table(**{name: (values, dimension)})}).get(f"db.b.{name.lower()}")


def test_a_column_of_the_same_name_whose_values_are_codes_of_the_table_is_explained() -> None:
    assert _found(["0002", "0003"]) == {
        "table": "db.dim_goods", "from": "db.a.goods_cd", "fit": "2/2",
        "meanings": {"0002": "goods 2", "0003": "goods 3"}}
    assert _found(["0002", "0003"], name="GOODS_CD")["fit"] == "2/2"


def test_the_few_values_the_table_lacks_stay_without_a_meaning() -> None:
    found = _found([f"{n:04d}" for n in range(1, 20)] + ["9999"])
    assert found["fit"] == "19/20" and "9999" not in found["meanings"]


@pytest.mark.parametrize("values", [
    ["0001", "0002", "000003", "000004"],  # half of them are another form of the code
    ["000001", "000002"],                  # all of them
    ["0001"],                              # one value can agree by chance
    [],
])
def test_a_column_whose_values_do_not_fit_is_left_alone(values) -> None:
    assert _found(values) is None


def test_codes_of_one_character_prove_nothing() -> None:
    flags = _dim({}, {"1": "yes", "2": "no", "S": "shrunk", "F": "finished"})
    assert _found(["1", "2"], source=flags) is None
    assert _found(["S", "F"], source=flags) is None


def test_blank_values_are_no_evidence_either_way() -> None:
    assert _found(["", " ", "0002", "0003"])["fit"] == "2/2"


def test_another_name_or_a_dimension_of_its_own_is_left_alone() -> None:
    assert _found(["0002", "0003"], name="shop_cd") is None
    assert _found(["0002", "0003"], _dim({"0002": "own"})) is None


def test_two_selections_of_one_table_are_two_code_systems() -> None:
    found = shared_dimensions({
        "db.a": _table(rsn=([], _dim({}, {"10": "late", "11": "lost"}, filter={"kind": "A"}))),
        "db.b": _table(rsn=([], _dim({}, {"10": "gift", "20": "sale"}, filter={"kind": "B"}))),
        "db.c": _table(rsn=(["10", "20"], None))})
    assert found["db.c.rsn"]["meanings"] == {"10": "gift", "20": "sale"}
    assert found["db.c.rsn"]["from"] == "db.b.rsn"


def test_a_code_two_fitting_tables_explain_differently_is_left_out() -> None:
    one = {"10": "late", "11": "lost", "12": "torn"}
    found = shared_dimensions({
        "db.a": _table(rsn=([], _dim({}, one))),
        "db.b": _table(rsn=([], _dim({}, {**one, "10": "early"}, table="db.dim_other"))),
        "db.c": _table(rsn=(["10", "11", "12"], None))})
    assert found["db.c.rsn"]["meanings"] == {"11": "lost", "12": "torn"}


def test_an_empty_probe_is_neither_a_source_nor_filled() -> None:
    empty = {**_table(goods_cd=(["0002", "0003"], None)), "probe": {"status": "empty"}}
    assert shared_dimensions({"db.a": _table(goods_cd=(["0001"], _dim({}, GOODS))), "db.b": empty}) == {}


SHARED = {"table": "db.dim_goods", "from": "db.a.goods_cd", "fit": "2/2", "meanings": {"0002": "goods 2"}}


def test_a_shared_meaning_ranks_above_a_guess_and_says_where_it_comes_from() -> None:
    column = {"candidates": {"meanings": {"values": {"0002": "a guess", "0003": "another"}}}}
    meant = value_meanings(column, ["0002", "0003"], (), (), SHARED)
    assert meant == [
        {"value": "0002", "meaning": "goods 2", "basis": "dimension_same_name", "table": "db.dim_goods",
         "from": "db.a.goods_cd", "fit": "2/2"},
        {"value": "0003", "meaning": "another", "basis": "exporter_inference"}]
    line = meaning_lines(meant)[0]
    for part in ("db.dim_goods", "同名列 db.a.goods_cd", "2/2", "没有确认", "'0002'=goods 2"):
        assert part in line


def test_what_the_catalog_or_the_columns_own_table_says_comes_first() -> None:
    column = {"dimension": _dim({"0002": "own"})}
    assert value_meanings(column, ["0002"], (), (), SHARED)[0]["meaning"] == "own"
    assert value_meanings({}, ["0002"], ["0002"], (), SHARED) == []
