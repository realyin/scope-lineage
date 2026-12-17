"""h4-noflag: when the metadata does not decide a filter conjunct, the packet keeps the
lineage's flag -- and that flag is a name rule over the whole WHERE, so ``dt = '…' AND
st = 0`` reads no partition. All names are synthetic.

This is the documented ``lineage`` basis (docs/zh-CN/table-semantics.md, 「两者都没有：沿用
血缘的标记」), taken with no metadata for the table and also when the metadata says
``partitioned: false`` (``packet_facts.partition_column``). It is pinned here, not changed:
the runs that pass ``--schema`` have 0 real cases of a partition-named filter read this
way (h4-noflag.md). The reported QUALIFY and IN-subquery shapes are not the cause; with
partition metadata both read their partition, and stay guarded below.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets

SCHEMA = {"demo_ods.t_src": ["k", "st", "d", "dt"], "demo_ods.t_dim": ["k", "dt"],
          "demo_dwd.t_out": ["k", "dt"]}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "


def _metadata(kind: str):
    """``columns``: partition columns stated; ``flag``: partitioned, columns not stated;
    ``unpartitioned``: the metadata says no partition; ``none``: no metadata at all."""
    if kind == "none":
        return lambda table: None
    return {
        table: {"columns": [{"name": n, "type": "string"} for n in columns],
                "partitioned": kind != "unpartitioned",
                **({"partition_columns": ["dt"]} if kind == "columns" else {})}
        for table, columns in SCHEMA.items()
    }.get


def _packet(sql: str, kind: str) -> dict:
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=_metadata(kind))
    return packet


def _input(packet: dict, table: str) -> dict:
    (entry,) = [i for i in packet["inputs"] if i["table"] == table]
    return entry


@pytest.mark.parametrize("kind", ["none", "unpartitioned"])
def test_without_a_metadata_verdict_a_partition_condition_beside_another_reads_no_partition(kind) -> None:
    # The located cause, pinned as documented: the lineage's whole-WHERE flag stands.
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0", kind)
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert (rule["partition_filter"], rule["partition_basis"]) == (False, "lineage")
    assert _input(packet, "demo_ods.t_src")["partition_read"] == "none"


@pytest.mark.parametrize("kind", ["none", "unpartitioned"])
def test_without_a_metadata_verdict_a_lone_partition_condition_keeps_the_lineages_yes(kind) -> None:
    # The other half of the same fallback: `dt` alone passes the name rule. Under
    # `partitioned: false` that is a partition read of an unpartitioned table -- observed
    # on real inputs and recorded in h4-noflag.md as not fixed; pinned so a change shows.
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101'", kind)
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert (rule["partition_filter"], rule["partition_basis"]) == (True, "lineage")


QUALIFY = (HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0 "
           "QUALIFY ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) = 1")
ALIASED = (HEAD + "SELECT a.k FROM demo_ods.t_src a WHERE a.dt = '20260101' AND a.st = 0 "
           "QUALIFY ROW_NUMBER() OVER (PARTITION BY a.k ORDER BY a.d DESC) = 1")


@pytest.mark.parametrize("sql", [QUALIFY, ALIASED])
@pytest.mark.parametrize("kind", ["columns", "flag"])
def test_a_where_beside_qualify_reads_one_partition(sql, kind) -> None:
    # Guard on the reported shape: a WHERE in the same SELECT as a QUALIFY runs before the
    # window, so with metadata its partition condition is the table's partition read.
    entry = _input(_packet(sql, kind), "demo_ods.t_src")
    assert entry["partition_read"] == "equality"
    assert len(entry["partition_filters"]) == 1 and "dt" in entry["partition_filters"][0]
    assert entry["date_filters"] == []


@pytest.mark.parametrize("where", [
    "b.k IN (SELECT k FROM demo_ods.t_dim WHERE dt = '20260101') AND b.dt = '20260101'",
    "b.dt = '20260101' AND b.k NOT IN (SELECT k FROM demo_ods.t_dim WHERE dt = '20260101') AND b.st = 0",
])
@pytest.mark.parametrize("kind", ["columns", "flag"])
def test_a_partition_condition_beside_an_in_subquery_is_a_partition_read(where, kind) -> None:
    # Guard on the other reported shape: the IN conjunct is judged on its own.
    packet = _packet(HEAD + f"SELECT b.k FROM demo_ods.t_src b WHERE {where}", kind)
    assert (_input(packet, "demo_ods.t_src")["partition_read"],
            _input(packet, "demo_ods.t_src")["date_filters"]) == ("equality", [])
    assert _input(packet, "demo_ods.t_dim")["partition_read"] == "equality"
    (rule,) = [r for r in packet["lineage"]["rules"] if r["kind"] == "filter" and " IN (" in r["expression"]]
    assert rule["partition_filter"] is False
