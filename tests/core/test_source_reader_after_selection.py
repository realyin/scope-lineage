"""h5-srcrule: a source table's packet lists, under 「读它的任务」, the condition its reader
puts above a ranking / LIMIT layer on one of its columns. The reader's card calls that
column a filter; the rule says where it applies -- after the row-selecting layer, not on
the table -- the way 4.2 does in the reader's own packet. All names are synthetic.
"""

from __future__ import annotations

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "
SCHEMA = {"demo_ods.t_src": ["k", "st", "d", "dt"], "demo_dwd.t_out": ["k", "dt"]}
LATEST = ("SELECT h.k FROM (SELECT k, st, ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) AS rn "
          "FROM demo_ods.t_src WHERE dt = '20260101') h WHERE h.rn = 1 AND h.st = 0")


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _source_packet(sql: str) -> dict:
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=_metadata, only=["demo_ods.t_src"])
    assert packet["kind"] == "source"
    return packet


def test_a_condition_above_a_ranking_is_listed_with_its_caveat() -> None:
    packet = _source_packet(HEAD + LATEST)
    (reader,) = packet["readers"]
    read = {c["name"]: c["usages"] for c in reader["read_columns"]}
    assert "filter" in read["st"]
    (rule,) = [r for r in reader["rules"] if r.get("columns_after_row_selection")]
    assert rule["columns_after_row_selection"] == ["demo_ods.t_src.st"]
    assert rule["columns"] == [] and rule["partition_filter"] is False
    page = render_packet_markdown(packet)
    (row,) = [line for line in page.splitlines() if "`st` = 0" in line and line.startswith("| filter")]
    assert "作用于选行层之后的中间结果（不是表上的过滤" in row and "—（见说明）" in row


def test_a_filter_on_the_table_itself_is_listed_as_before() -> None:
    # Guard: the reader's own WHERE on the table has the column in `columns` and no caveat.
    packet = _source_packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0")
    (reader,) = packet["readers"]
    (rule,) = [r for r in reader["rules"] if r["columns"] == ["demo_ods.t_src.st"]]
    assert "columns_after_row_selection" not in rule
    page = render_packet_markdown(packet)
    assert "选行层之后" not in page


def test_a_partition_named_condition_above_a_limit_is_no_partition_read() -> None:
    # The whole WHERE above the LIMIT names only `dt`, so the lineage's name rule flags it;
    # it still picks none of this table's partitions, as `read_columns` says.
    packet = _source_packet(
        HEAD + "SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src LIMIT 10) h WHERE h.dt = '20260101'"
    )
    (reader,) = packet["readers"]
    read = {c["name"]: c["usages"] for c in reader["read_columns"]}
    assert "partition_filter" not in read["dt"]
    (rule,) = [r for r in reader["rules"] if r.get("columns_after_row_selection")]
    assert rule["columns_after_row_selection"] == ["demo_ods.t_src.dt"]
    assert rule["partition_filter"] is False
    page = render_packet_markdown(packet)
    (row,) = [line for line in page.splitlines() if "`h`.`dt` = '20260101'" in line and line.startswith("| filter")]
    cells = [cell.strip() for cell in row.strip("|").split("|")]
    assert cells[2] == "—（见说明）" and cells[3] == "—"
