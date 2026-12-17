"""A date column compared with another column is no business-date filter.

``read_facts`` took every date column a filter rule names as a date filter on it, and
``_mark_date_shapes`` called whatever named no batch a ``cutoff`` (固定起止（截取历史）).
A condition holding a date column against *another column* -- ``a.start_dt = b.end_dt``,
``a.finish_dt > a.start_dt``, two row hashes compared -- names no batch, so it was printed
as a fixed cutoff, though it compares with no fixed date at all. A date filter now needs
the column held against a value: a literal, a run parameter, the current date, a day
computed from those, or a subquery. Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_facts import input_time_facts

TABLE = "demo_dwd.t_a"
OTHER = "demo_dwd.t_b"
COLUMNS = [
    {"name": "start_dt", "type": "date", "partition": False},
    {"name": "finish_dt", "type": "date", "partition": False},
    {"name": "v", "type": "string", "partition": False},
    {"name": "dt", "type": "string", "partition": True},
]
PARTITION = {"kind": "filter", "partition_filter": True, "tables": [TABLE],
             "expression": "`a`.`dt` = '20260101'", "statement_id": "stmt:001", "id": "p1",
             "columns": [f"{TABLE}.dt"]}


def _shapes(expression: str, *columns: str) -> list[tuple[str, str]]:
    rule = {"kind": "filter", "partition_filter": False,
            "tables": sorted({column.rsplit(".", 1)[0] for column in columns}),
            "expression": expression, "statement_id": "stmt:001", "id": "p2",
            "columns": list(columns)}
    facts = input_time_facts(TABLE, [PARTITION, rule], COLUMNS)
    return [(item["column"], item["shape"]) for item in facts["date_filters"]]


@pytest.mark.parametrize(("expression", "columns"), [
    ("`a`.`start_dt` = `b`.`end_dt`", (f"{TABLE}.start_dt", f"{OTHER}.end_dt")),
    ("`a`.`finish_dt` > `a`.`start_dt`", (f"{TABLE}.finish_dt", f"{TABLE}.start_dt")),
    ("HASH(CONCAT_WS('|', `a`.`v`, `a`.`start_dt`)) <> HASH(CONCAT_WS('|', `b`.`v`, `b`.`end_dt`))",
     (f"{TABLE}.v", f"{TABLE}.start_dt", f"{OTHER}.v", f"{OTHER}.end_dt")),
    ("TO_DATE(`a`.`start_dt`) = `b`.`end_dt`", (f"{TABLE}.start_dt", f"{OTHER}.end_dt")),
])
def test_a_date_column_against_another_column_is_no_date_filter(expression, columns) -> None:
    assert _shapes(expression, *columns) == []


def test_only_the_column_held_against_a_value_is_a_date_filter() -> None:
    expression = "(`a`.`start_dt` >= '2024-01-01' OR `a`.`finish_dt` > `a`.`start_dt`)"

    assert _shapes(expression, f"{TABLE}.start_dt", f"{TABLE}.finish_dt") == [
        ("start_dt", "cutoff")]


# The nearest cases that satisfy "the condition reads two columns" yet compare a date with
# a value: they keep their date filter and shape.
@pytest.mark.parametrize(("expression", "columns", "shapes"), [
    ("(`a`.`start_dt` >= '20260101' OR `a`.`finish_dt` >= '20260101')",
     (f"{TABLE}.start_dt", f"{TABLE}.finish_dt"),
     [("start_dt", "window"), ("finish_dt", "window")]),
    ("COALESCE(`a`.`finish_dt`, `a`.`start_dt`) >= '20260101'",
     (f"{TABLE}.finish_dt", f"{TABLE}.start_dt"),
     [("finish_dt", "window"), ("start_dt", "window")]),
    ("`a`.`start_dt` BETWEEN `b`.`end_dt` AND '20260101'",
     (f"{TABLE}.start_dt", f"{OTHER}.end_dt"), [("start_dt", "window")]),
    ("`a`.`start_dt` = (SELECT MAX(`x`.`start_dt`) AS `_col_0` FROM `demo_dwd`.`t_a` AS `x` "
     "WHERE `x`.`v` = `a`.`v`)", (f"{TABLE}.start_dt",), [("start_dt", "snapshot_pick")]),
    ("`a`.`finish_dt` IS NULL", (f"{TABLE}.finish_dt",), [("finish_dt", "null_check")]),
    # Read through a renaming subquery the condition writes the column under its alias.
    ("`h`.`s_dt` = '20260101'", (f"{TABLE}.start_dt",), [("start_dt", "window")]),
])
def test_a_date_held_against_a_value_keeps_its_shape(expression, columns, shapes) -> None:
    assert _shapes(expression, *columns) == shapes


SCHEMA = {
    TABLE: ["id", "v", "start_dt", "dt"],
    OTHER: ["id", "end_dt", "dt"],
    "demo_dwd.t_out": ["id", "v", "dt"],
}


def _metadata(table: str):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": name, "type": "date" if name.endswith("_dt") else "string"}
                        for name in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _packet_line(sql: str) -> list[dict]:
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=_metadata)
    return next(item for item in packet["inputs"] if item["table"] == TABLE)["date_filters"]


def test_the_packet_lists_no_date_filter_for_a_column_comparison() -> None:
    sql = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "
           "SELECT a.id, a.v FROM demo_dwd.t_a a JOIN demo_dwd.t_b b ON a.id = b.id "
           "WHERE a.dt = '20260101' AND b.dt = '20260101' AND a.start_dt = b.end_dt")

    assert _packet_line(sql) == []


def test_the_packet_keeps_a_window_beside_a_column_comparison() -> None:
    sql = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "
           "SELECT a.id, a.v FROM demo_dwd.t_a a JOIN demo_dwd.t_b b ON a.id = b.id "
           "WHERE a.dt = '20260101' AND b.dt = '20260101' AND a.start_dt = b.end_dt "
           "AND a.start_dt >= '20260101'")

    assert [(item["column"], item["shape"]) for item in _packet_line(sql)] == [
        ("start_dt", "window")]
