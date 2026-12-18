"""h6-readcols: a source table's reader that reads it in several statements reads it the
way every one of those statements does. The table card has one ``consumed_by`` entry per
statement; 「读它的任务」 used to keep the last entry of each task, so a column only an
earlier statement read -- and the partition column it filtered on -- dropped out of
``read_columns`` while the same packet's rule table still listed that statement's
partition filter. All names are synthetic.
"""

from __future__ import annotations

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.semantics.packet import build_packets

SCHEMA = {"demo_ods.t_src": ["k", "st", "d", "dt"], "demo_dwd.t_out": ["k", "dt"],
          "demo_dwd.t_mid": ["k", "d"], "demo_dwd.t_sum": ["st", "n"]}
FIRST = ("INSERT OVERWRITE TABLE demo_dwd.t_mid "
         "SELECT k, d FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0;\n")
LAST = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20260101') "
        "SELECT k FROM demo_ods.t_src WHERE st = 1;\n")
GROUPED = ("INSERT OVERWRITE TABLE demo_dwd.t_sum "
           "SELECT st, COUNT(1) AS n FROM demo_ods.t_src WHERE dt = '20260101' GROUP BY st;\n")


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _packet(sql: str) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql}],
                              metadata=_metadata, only=["demo_ods.t_src"])
    assert packet["kind"] == "source"
    return packet


def _reader(sql: str) -> dict:
    (reader,) = _packet(sql)["readers"]
    return reader


def test_every_statement_of_a_reader_gives_its_columns() -> None:
    reader = _reader(FIRST + LAST)
    read = {c["name"]: c["usages"] for c in reader["read_columns"]}
    # `d` and `dt` are read by the first statement only; `st` by both.
    assert read == {"k": ["output"], "st": ["filter"], "d": ["output"],
                    "dt": ["filter", "partition_filter"]}
    # The rule table lists the first statement's partition filter, and now the column too.
    (rule,) = [r for r in reader["rules"] if r["columns"] == ["demo_ods.t_src.dt"]]
    assert rule["partition_filter"] is True


def test_the_reader_takes_the_most_specific_role_of_its_statements() -> None:
    # The first statement reads the table as its driving table, the last aggregates it.
    packet = _packet(FIRST + GROUPED)
    (reader,) = packet["readers"]
    assert reader["role_in_task"] == "driving"
    # 4.4 of the same packet lists every role of the reader; 第 6 节 names the most specific.
    (downstream,) = [d for d in packet["lineage"]["downstream"] if d["task"] == "t0"]
    assert sorted(downstream["roles"]) == ["aggregate_source", "driving"]
    read = {c["name"]: c["usages"] for c in reader["read_columns"]}
    assert read["st"] == ["filter", "group_by", "output"] and read["d"] == ["output"]


def test_a_reader_with_one_statement_reads_as_before() -> None:
    # Guard: one statement, one card entry -- the same columns, order and role as it had.
    reader = _reader(FIRST)
    assert reader["role_in_task"] == "driving"
    assert reader["read_columns"] == [
        {"name": "k", "usages": ["output"]}, {"name": "st", "usages": ["filter"]},
        {"name": "d", "usages": ["output"]},
        {"name": "dt", "usages": ["filter", "partition_filter"]},
    ]


def test_two_tasks_reading_the_table_stay_two_readers() -> None:
    # Guard: the merge is per task. The same two statements in two tasks are two readers,
    # each with only its own statement's columns.
    documents = [
        (to_task_lineage_dict(parse_task_lineage(sql, task_name=name, schema=SCHEMA)), None)
        for name, sql in (("t1", FIRST), ("t2", LAST))
    ]
    (packet,) = build_packets(documents, tasks=[{"name": "t1", "sql": FIRST}, {"name": "t2", "sql": LAST}],
                              metadata=_metadata, only=["demo_ods.t_src"])
    read = {reader["task"]: {c["name"]: c["usages"] for c in reader["read_columns"]}
            for reader in packet["readers"]}
    assert read == {
        "t1": {"k": ["output"], "st": ["filter"], "d": ["output"], "dt": ["filter", "partition_filter"]},
        "t2": {"k": ["output"], "st": ["filter"]},
    }
