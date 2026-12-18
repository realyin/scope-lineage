"""h6-srcrule42: a 4.2 filter shown to be on no table picks no table's partitions. The
lineage's partition flag is a name rule over a whole WHERE, so a constant conjunct beside
a partition condition (`1 = 1 AND dt = …`) and a condition on a partition-named column
above a LIMIT layer carried 「分区过滤：是」 in 4.2 while 第 3 节 and `partition_filters` --
which only list conditions on a table -- said no partition was read. A condition whose
column the lineage could not trace keeps the flag. All names are synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {"demo_ods.t_src": ["k", "st", "d", "dt"], "demo_ods.t_dim": ["k", "dt"], "demo_dwd.t_out": ["k", "dt"]}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20260101') "
LIMIT = HEAD + "SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src LIMIT 10) h WHERE h.dt = '20260101'"
CONSTANT = HEAD + "SELECT k FROM demo_ods.t_src WHERE 1 = 1 AND dt = '20260101'"
PARAMETER = HEAD + "SELECT k FROM demo_ods.t_src WHERE '${flag}' = '1' AND dt = '20260101'"
# h7-untracedread: a UNION whose branches hand `dt` up unchanged is now each branch table's
# filter (test_union_filter_piercing); one whose branches compute it is still untraced.
UNION_COMPUTED = (HEAD + "SELECT h.k FROM (SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_src UNION ALL "
                  "SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_dim) h WHERE h.dt = '20260101'")
# h7-untracedread: a UNION of pass-throughs is pierced now, so `u` computes its `dt` to
# stay a column the lineage cannot trace.
TWO_REFERENCES = (HEAD + "SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src LIMIT 10) h "
                  "JOIN (SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_src UNION ALL "
                  "SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_dim) u "
                  "ON h.k = u.k WHERE h.dt = u.dt")
CTE_PASSED = "WITH c AS (SELECT k, dt FROM demo_ods.t_src) " + HEAD + "SELECT k FROM c WHERE dt = '20260101'"


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _packet(sql: str, metadata=_metadata) -> dict:
    sql += ";\n"
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql}],
                              metadata=metadata, only=["demo_dwd.t_out"])
    return packet


def _rule(packet: dict, expression: str) -> dict:
    (rule,) = [r for r in packet["lineage"]["rules"]
               if r["kind"] == "filter" and r["expression"] == expression]
    return rule


def _source(packet: dict) -> dict:
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    return entry


def _row(packet: dict, rule: dict) -> list[str]:
    (line,) = [line for line in render_packet_markdown(packet).splitlines()
               if line.startswith(f"| {rule['id']} | filter |")]
    return [cell.strip() for cell in line.strip("|").split("|")]


@pytest.mark.parametrize("sql, expression", [
    (LIMIT, "`h`.`dt` = '20260101'"),
    (CONSTANT, "1 = 1"),
    (PARAMETER, "'${flag}' = '1'"),
], ids=["above_a_limit", "a_constant", "a_parameter"])
def test_a_filter_on_no_table_is_no_partition_filter(sql: str, expression: str) -> None:
    packet = _packet(sql)
    rule = _rule(packet, expression)
    assert rule["columns"] == [] and rule["tables"] == []
    assert rule["partition_filter"] is False and rule["partition_basis"] == "no_table"
    assert _row(packet, rule)[4] == ""
    # 第 3 节 and `partition_filters` never listed it: the three now say one thing.
    assert expression not in (_source(packet).get("partition_filters") or [])


@pytest.mark.parametrize("sql, expression, metadata", [
    (UNION_COMPUTED, "`h`.`dt` = '20260101'", _metadata),
    (HEAD + "SELECT h.k FROM (SELECT * FROM demo_x.t_u) h WHERE h.dt = '20260101'",
     "`h`.`dt` = '20260101'", lambda table: None),
    (HEAD + "SELECT a.k FROM demo_x.t_u a JOIN demo_x.t_v b ON a.k = b.k WHERE dt = '20260101'",
     "`dt` = '20260101'", lambda table: None),
    (TWO_REFERENCES, "`h`.`dt` = `u`.`dt`", _metadata),
], ids=["a_computed_union_output", "a_star_output", "an_unqualified_name", "two_references"])
def test_a_column_the_lineage_could_not_trace_keeps_the_flag(sql: str, expression: str, metadata) -> None:
    # Guard, the nearest cases: `columns` and `tables` are empty here too, but the lineage
    # did not show the condition is on no table -- a UNION's computed `dt` may still be
    # read from both tables' partitions. The lineage's flag stands, as before.
    rule = _rule(_packet(sql, metadata=metadata), expression)
    assert rule["columns"] == [] and rule["tables"] == []
    assert rule["partition_filter"] is True and rule["partition_basis"] == "lineage"


def test_the_partition_condition_beside_a_constant_still_reads_a_partition() -> None:
    # Guard: in `1 = 1 AND dt = …` only the constant changes; the table's own partition
    # condition is judged by the metadata as before.
    packet = _packet(CONSTANT)
    rule = _rule(packet, "`t_src`.`dt` = '20260101'")
    assert rule["partition_filter"] is True and rule["partition_basis"] == "metadata"
    assert _source(packet)["partition_filters"] == ["`t_src`.`dt` = '20260101'"]


def test_a_cte_column_passed_through_from_the_table_is_still_a_partition_filter() -> None:
    # Guard, the nearest case: the same `WHERE dt = …` on a CTE, whose `dt` is the
    # table's own column, reads the table's partitions.
    packet = _packet(CTE_PASSED)
    rule = _rule(packet, "`c`.`dt` = '20260101'")
    assert rule["columns"] == ["demo_ods.t_src.dt"]
    assert rule["partition_filter"] is True and rule["partition_basis"] == "metadata"
    assert _row(packet, rule)[4] == "是"


def test_a_resolved_column_without_metadata_keeps_the_lineage_flag() -> None:
    # Guard: no metadata, but the column is bound to its table -- the lineage's flag stands.
    sql = HEAD + "SELECT k FROM demo_x.t_u WHERE dt = '20260101'"
    packet = _packet(sql, metadata=lambda table: None)
    rule = _rule(packet, "`t_u`.`dt` = '20260101'")
    assert rule["partition_filter"] is True and rule["partition_basis"] == "lineage"


def test_a_filter_on_no_table_the_flag_already_denied_is_left_as_it_was() -> None:
    # Guard: `1 = 1` beside a column that is no partition name -- the whole WHERE's flag
    # already says no, so the rule keeps its `lineage` basis and such packets do not change.
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE 1 = 1 AND st = 0")
    rule = _rule(packet, "1 = 1")
    assert rule["partition_filter"] is False and rule["partition_basis"] == "lineage"
