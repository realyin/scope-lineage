"""Two days of a full-snapshot table read side by side are not one full snapshot.

A change table compares yesterday's and today's partition of the same full table (FULL
OUTER JOIN, keep the keys gone or changed). Its input reads ``dt`` at two values; the
packet must not call that a single-partition full snapshot, and check 9 must not fail
``incremental`` on it. Several values of a partition column beside a known day column (a
source system) still read one day: that stays an equality and a full snapshot.

The day column of an input, in two tiers: the partition names the tool already reads as a
day (``dt``, ``ds``, ``pt``, ``p_date``); failing that, every partition column.

Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.checks_context import check_time
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_facts import _partition_read, date_partition_columns
from scope_lineage.semantics.packet_markdown import full_snapshot_text, render_packet_markdown

SCHEMA = {
    "demo_dwt.t_snap_df": ["k", "v", "h", "dt", "src"],
    "demo_dwd.t_chg_di": ["k", "v", "dt"],
    "demo_dwd.t_all_df": ["k", "v", "dt"],
}
METADATA = {
    "demo_dwt.t_snap_df": {
        "columns": [{"name": "k"}, {"name": "v"}, {"name": "h"},
                    {"name": "dt", "comment": "分区日期"}, {"name": "src", "comment": "来源"}],
        "partitioned": True, "partition_columns": ["dt", "src"]},
}
CONVENTION = {"full": ("df",), "incremental": ("di",)}
INCREMENTAL = {"summary": {"refresh": {"time": "incremental"}}}

DIFF = """INSERT OVERWRITE TABLE demo_dwd.t_chg_di PARTITION (dt)
SELECT h.k, h.v, '${d1}' AS dt
FROM (SELECT * FROM demo_dwt.t_snap_df WHERE dt = '${d2}') h
FULL OUTER JOIN (SELECT * FROM demo_dwt.t_snap_df WHERE dt = '${d1}') c ON h.k = c.k
WHERE c.k IS NULL OR (h.k IS NOT NULL AND c.k IS NOT NULL AND h.h <> c.h)"""

SOURCES = """INSERT OVERWRITE TABLE demo_dwd.t_all_df PARTITION (dt = '${d1}')
SELECT a.k, a.v FROM demo_dwt.t_snap_df a WHERE a.dt = '${d1}' AND a.src = 'x'
UNION ALL
SELECT b.k, b.v FROM demo_dwt.t_snap_df b WHERE b.dt = '${d1}' AND b.src = 'y'"""


def _snap(sql: str) -> tuple[dict, dict]:
    document = to_lineage_dict(parse_scope_lineage(sql, "t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=METADATA.get,
                              name_convention=CONVENTION)
    return packet, next(i for i in packet["inputs"] if i["table"] == "demo_dwt.t_snap_df")


def test_two_days_of_a_full_table_are_multi_equality_not_a_full_snapshot() -> None:
    _packet, snap = _snap(DIFF)
    assert snap["name_convention"] == "full"
    assert (snap["partition_read"], snap["full_snapshot"]) == ("multi_equality", False)


@pytest.mark.parametrize("time", ["incremental", "snapshot", "unknown"])
def test_check_9_does_not_fail_a_change_table_either_way(time) -> None:
    packet, _snap_input = _snap(DIFF)
    document = {"summary": {"refresh": {"time": time}}}
    assert check_time(document, packet)[0]["status"] == "pass"


def test_several_source_slices_of_one_day_stay_one_full_snapshot() -> None:
    """Behaviour not meant to change: a non-day partition column at several values."""
    packet, snap = _snap(SOURCES)
    assert (snap["partition_read"], snap["full_snapshot"]) == ("equality", True)
    assert check_time(INCREMENTAL, packet)[0]["status"] == "fail"


@pytest.mark.parametrize(("filters", "read"), [
    (["`h`.`dt` = '${d2}'", "`c`.`dt` = '${d1}'"], "multi_equality"),
    (["`h`.`dt` = '20250101'", "`c`.`dt` = '20250101'"], "equality"),
    (["`a`.`dt` = '20250101'", "`a`.`src` = 'x'", "`b`.`src` = 'y'"], "equality"),
])
def test_one_day_column_at_several_values_is_multi_equality(filters, read) -> None:
    assert _partition_read(filters) == read


def _md_line(packet: dict) -> str:
    return next(line for line in render_packet_markdown(packet).splitlines()
                if "demo_dwt.t_snap_df" not in line and "分区读取" in line)


SOURCES_IN = """INSERT OVERWRITE TABLE demo_dwd.t_all_df PARTITION (dt = '${d1}')
SELECT a.k, a.v FROM demo_dwt.t_snap_df a WHERE a.dt = '${d1}' AND a.src IN ('x', 'y')"""


def test_source_slices_written_as_in_are_one_full_snapshot_too() -> None:
    """Two equalities or one IN on the source column, the same answer."""
    packet, snap = _snap(SOURCES_IN)
    assert (snap["partition_read"], snap["full_snapshot"]) == ("equality", True)
    assert check_time(INCREMENTAL, packet)[0]["status"] == "fail"


TWO_DAYS_ONE_SOURCE = DIFF.replace("WHERE dt = '${d2}'", "WHERE dt = '${d2}' AND src = 'x'")


def test_two_days_and_a_source_slice_list_only_the_days() -> None:
    """The fixed-partition text names the days, not the source value."""
    packet, snap = _snap(TWO_DAYS_ONE_SOURCE)
    assert snap["partition_read"] == "multi_equality"
    line = _md_line(packet)
    assert "否（读 2 个固定分区 '${d1}'、'${d2}'；表名约定 full" in line
    assert "'x'" not in line.split("全量快照：")[1]


DAY_OVER_DAY = """INSERT OVERWRITE TABLE demo_dwd.t_all_df PARTITION (dt = '${d1}')
SELECT a.k, a.v FROM (SELECT * FROM demo_dwt.t_snap_df WHERE dt = '${d1}') a
LEFT JOIN (SELECT * FROM demo_dwt.t_snap_df WHERE dt = '${d2}') b ON a.k = b.k"""


def test_intended_trade_off_a_day_over_day_snapshot_no_longer_fails_check_9() -> None:
    """An intended trade-off, locked: today's full snapshot LEFT JOIN yesterday's still
    writes one full copy a day, but its input reads two days, as ``dt IN (d1, d2)`` would.
    The fact (two partitions read) is true; check 9 no longer catches ``incremental`` here.
    """
    packet, snap = _snap(DAY_OVER_DAY)
    assert (snap["partition_read"], snap["full_snapshot"]) == ("multi_equality", False)
    assert check_time(INCREMENTAL, packet)[0]["status"] == "pass"


@pytest.mark.parametrize("filters", [
    ["`a`.`dt` = '20250101'", "`b`.`dt` = 20250101"],
    ["`a`.`dt` = '${d1}'", "`b`.`dt` = ${d1}"],
    ["`a`.`dt` = '${d8}'", "`b`.`dt` = REGEXP_REPLACE('${d10}', '-', '')"],
])
def test_known_limitation_one_day_spelt_two_ways_is_two_days(filters) -> None:
    """Known limitation, locked as it stands: values are compared as written."""
    assert _partition_read(filters) == "multi_equality"


def _columns(*specs):
    return [{"name": n, "type": t, "comment": c, "partition": True} for n, t, c in specs]


@pytest.mark.parametrize(("columns", "days"), [
    # a partition name the tool reads as a day wins; a comment never picks a column
    (_columns(("dt", "string", "分区日期"), ("src", "string", "数据日期")), {"dt"}),
    (_columns(("dt", "string", ""), ("src", "string", "update source system")), {"dt"}),
    (_columns(("dt", "string", ""), ("load_time", "string", "")), {"dt"}),
    (_columns(("ds", "string", "分区字段"),), {"ds"}),
    (_columns(("pt", "string", "分区"), ("src", "string", "来源")), {"pt"}),
    (_columns(("P_DATE", "string", ""), ("src", "string", "")), {"p_date"}),
    # no such name: every partition column, whatever its name, type or comment says
    (_columns(("p", "string", "批次日期"), ("src", "string", "来源")), {"p", "src"}),
    (_columns(("year", "string", ""), ("month", "string", ""), ("day", "string", "")),
     {"year", "month", "day"}),
    (_columns(("pday", "date", ""), ("region", "string", "按时间区域划分")), {"pday", "region"}),
    # nothing flagged: the usual partition names
    ([{"name": "dt", "partition": False}], {"dt", "ds", "pt", "p_date"}),
])
def test_the_day_columns_of_an_input(columns, days) -> None:
    assert date_partition_columns(columns) == days


def test_no_known_day_column_counts_every_partition_column() -> None:
    """A partition column with no known day name read at two values: the tool does not know
    it is the day, so it does not claim one partition was read."""
    days = date_partition_columns(_columns(("pt_x", "string", "分区")))
    assert _partition_read(["`a`.`pt_x` = '${d1}'", "`b`.`pt_x` IN ('${d2}')"], days) == (
        "multi_equality")


def _packet_for(sql: str, column: str, listed: bool) -> dict:
    """One input partitioned by ``column``; its metadata lists the partition column, or
    only says the table is partitioned."""
    schema = {"demo_dwt.t_snap_df": ["k", "v", column], "demo_dwd.t_o_df": ["k", "v", "dt"]}
    metadata = {"demo_dwt.t_snap_df": {
        "columns": [{"name": "k"}, {"name": "v"}, {"name": column}], "partitioned": True,
        **({"partition_columns": [column]} if listed else {})}}
    document = to_lineage_dict(parse_scope_lineage(sql, "t0", schema=schema))
    (packet,) = build_packets([(document, None)], metadata=metadata.get,
                              name_convention=CONVENTION)
    return packet


def _two_days(column: str, form: str) -> str:
    head = "INSERT OVERWRITE TABLE demo_dwd.t_o_df PARTITION (dt = '${d1}')\n"
    if form == "in":
        return head + (f"SELECT a.k, a.v FROM demo_dwt.t_snap_df a "
                       f"WHERE a.{column} IN ('${{d1}}', '${{d2}}')")
    return head + (
        f"SELECT a.k, a.v FROM (SELECT * FROM demo_dwt.t_snap_df WHERE {column} = '${{d2}}') a "
        f"FULL OUTER JOIN (SELECT * FROM demo_dwt.t_snap_df WHERE {column} = '${{d1}}') c "
        "ON a.k = c.k WHERE c.k IS NULL")


@pytest.mark.parametrize("column", ["dt", "ds", "pt", "p_date"])
@pytest.mark.parametrize("form", ["in", "equalities"])
@pytest.mark.parametrize("listed", [True, False])
def test_two_days_on_any_partition_name_the_tool_knows(column, form, listed) -> None:
    """The tool's own partition names are day columns, and a table reads the same whether
    its metadata lists the partition column or only says it is partitioned.

    ``p_date IN (...)`` on a table whose metadata only says it is partitioned is not read
    as a partition condition at all (``partition_read`` none, before this change too): the
    partition-name fallback takes a comparison, not an IN list. Not this change's subject.
    """
    if (column, form, listed) == ("p_date", "in", False):
        pytest.skip("p_date IN without listed partition columns is no partition read (see doc)")
    packet = _packet_for(_two_days(column, form), column, listed)
    snap = next(i for i in packet["inputs"] if i["table"] == "demo_dwt.t_snap_df")
    assert (snap["partition_read"], snap["full_snapshot"]) == ("multi_equality", False)
    assert check_time(INCREMENTAL, packet)[0]["status"] == "pass"


def test_a_time_named_second_level_beside_dt_is_a_slice() -> None:
    """``dt`` one day, a ``load_time`` partition at two values: one day read."""
    days = date_partition_columns(_columns(("dt", "string", ""), ("load_time", "string", "")))
    filters = ["`a`.`dt` = '${d1}'", "`a`.`load_time` = 'a'", "`b`.`load_time` = 'b'"]
    assert _partition_read(filters, days) == "equality"


def test_the_text_lists_only_the_day_column_read_at_several_values() -> None:
    """A month at one value beside two days is no third partition."""
    entry = {"partitioned": True, "partition_columns": ["month", "day"],
             "columns": _columns(("month", "string", ""), ("day", "string", "")),
             "partition_read": "multi_equality", "name_convention": "full",
             "full_snapshot": False,
             "partition_filters": ["`a`.`month` = '${m}'", "`a`.`day` = '01'", "`b`.`day` = '02'"]}
    assert full_snapshot_text(entry).startswith("否（读 2 个固定分区 '01'、'02'；")


TWO_STATEMENTS = """INSERT OVERWRITE TABLE demo_dwd.t_o_df PARTITION (dt = '${d1}')
SELECT k, v FROM demo_dwt.t_snap_df WHERE dt = '${d1}';
INSERT OVERWRITE TABLE demo_dwd.t_o_df PARTITION (dt = '${d2}')
SELECT k, v FROM demo_dwt.t_snap_df WHERE dt = '${d2}'"""


def test_intended_trade_off_two_statements_each_reading_its_own_day() -> None:
    """An intended trade-off, locked: a packet judges an input over every statement of the
    task, so two statements each copying their own day read two days; the fact is true,
    and check 9 no longer catches ``incremental`` here."""
    from scope_lineage.contract.task_lineage import to_task_lineage_dict
    from scope_lineage.scope.task_lineage import parse_task_lineage

    schema = {"demo_dwt.t_snap_df": ["k", "v", "dt"], "demo_dwd.t_o_df": ["k", "v", "dt"]}
    metadata = {"demo_dwt.t_snap_df": {"columns": [{"name": "k"}, {"name": "v"},
                                                   {"name": "dt", "comment": "分区日期"}],
                                       "partitioned": True, "partition_columns": ["dt"]}}
    document = to_task_lineage_dict(parse_task_lineage(TWO_STATEMENTS, "t0", schema=schema))
    (packet,) = build_packets([(document, None)], metadata=metadata.get,
                              name_convention=CONVENTION)
    snap = next(i for i in packet["inputs"] if i["table"] == "demo_dwt.t_snap_df")
    assert (snap["partition_read"], snap["full_snapshot"]) == ("multi_equality", False)
    assert check_time(INCREMENTAL, packet)[0]["status"] == "pass"


# Partition layouts whose day column is not one of the tool's partition names: every
# partition column is then a day column, so reading two periods on any of them is two
# copies, not one.

LAYOUT_HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_o_df PARTITION (dt = '${d1}')\n"


def _layout(parts: list[str], where: str, comments: dict | None = None) -> dict:
    """The demo_dwt.t_snap_df input of a statement reading it under ``where`` (``a``)."""
    comments = comments or {}
    every = ["k", "v", *parts]
    schema = {"demo_dwt.t_snap_df": every, "demo_dwd.t_o_df": ["k", "v", "dt"]}
    metadata = {"demo_dwt.t_snap_df": {
        "columns": [{"name": name, **({"comment": comments[name]} if name in comments else {})}
                    for name in every],
        "partitioned": True, "partition_columns": list(parts)}}
    sql = LAYOUT_HEAD + f"SELECT a.k, a.v FROM {where}"
    document = to_lineage_dict(parse_scope_lineage(sql, "t0", schema=schema))
    (packet,) = build_packets([(document, None)], metadata=metadata.get,
                              name_convention=CONVENTION)
    snap = next(i for i in packet["inputs"] if i["table"] == "demo_dwt.t_snap_df")
    return {"read": snap["partition_read"], "full_snapshot": snap["full_snapshot"],
            "check_9": check_time(INCREMENTAL, packet)[0]["status"]}


TWO_PERIODS = {"read": "multi_equality", "full_snapshot": False, "check_9": "pass"}
ONE_COPY = {"read": "equality", "full_snapshot": True, "check_9": "fail"}


@pytest.mark.parametrize(("parts", "where"), [
    (["year", "month", "day"],
     "demo_dwt.t_snap_df a WHERE a.year IN ('2025', '2026') AND a.month = '12' AND a.day = '01'"),
    (["year", "month"], "demo_dwt.t_snap_df a WHERE a.year IN ('2025', '2026') AND a.month = '12'"),
    (["quarter", "month"],
     "demo_dwt.t_snap_df a WHERE a.quarter IN ('q1', 'q2') AND a.month = '01'"),
    (["week", "day"], "demo_dwt.t_snap_df a WHERE a.week IN ('01', '02') AND a.day = '1'"),
    (["year", "month", "day"],
     "(SELECT * FROM demo_dwt.t_snap_df WHERE year = '2025' AND month = '12' AND day = '01') a "
     "FULL OUTER JOIN (SELECT * FROM demo_dwt.t_snap_df WHERE year = '2026' AND month = '12' "
     "AND day = '01') b ON a.k = b.k WHERE b.k IS NULL"),
], ids=["year-month-day-in", "year-month-in", "quarter-month-in", "week-day-in",
        "year-month-day-two-equalities"])
def test_two_periods_above_the_day_are_two_copies(parts, where) -> None:
    assert _layout(parts, where) == TWO_PERIODS


def test_a_comment_does_not_pick_the_day_column() -> None:
    """``pday`` read at two days beside a ``region`` partition whose comment mentions time:
    with no partition name the tool knows, both are day columns, so two days stay two."""
    where = ("(SELECT * FROM demo_dwt.t_snap_df WHERE pday = '${d2}' AND region = 'r') a "
             "FULL OUTER JOIN (SELECT * FROM demo_dwt.t_snap_df WHERE pday = '${d1}' "
             "AND region = 'r') b ON a.k = b.k WHERE b.k IS NULL")
    assert _layout(["pday", "region"], where, {"region": "按时间区域划分"}) == TWO_PERIODS


@pytest.mark.parametrize(("parts", "where"), [
    (["dt", "hour"], "demo_dwt.t_snap_df a WHERE a.dt = '${d1}' AND a.hour IN ('00', '12')"),
    (["ym", "dt"], "demo_dwt.t_snap_df a WHERE a.ym IN ('202501', '202502') AND a.dt = '${d1}'"),
], ids=["hour-beside-dt", "month-beside-dt"])
def test_known_limitation_a_level_beside_a_known_day_name_is_a_slice(parts, where) -> None:
    """Known limitation, locked as it stands: beside a partition name the tool reads as the
    day (``dt``), every other partition column is a slice of that day -- a source, a batch,
    and also an hour of an hourly full table or a month level. The tool does not guess
    from names which of those hold copies of their own; reading two of them is one copy."""
    assert _layout(parts, where) == ONE_COPY
