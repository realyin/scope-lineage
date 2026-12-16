"""A same-task feeder's own filter stays out of the target's ``lineage.rules`` (checks 5
and 10 read those as the target task's rules), while the packet still points the writer
at the feeder: the input's ``via``, and the feeder's SQL with its ``-- [stmt:NNN] 写 <表>``
mark in 2.1. Every name is synthetic."""
from __future__ import annotations

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {"demo_dwt.t_snap": ["k", "v", "dt"], "demo_dwd.t_chg": ["k", "v", "dt"],
          "demo_dwd.t_chg_extd": ["k", "v", "dt"]}
SQL = (
    "INSERT OVERWRITE TABLE demo_dwd.t_chg PARTITION (dt = '20250102') SELECT h.k, h.v "
    "FROM (SELECT * FROM demo_dwt.t_snap WHERE dt = '20250101') h FULL OUTER JOIN "
    "(SELECT * FROM demo_dwt.t_snap WHERE dt = '20250102') c ON h.k = c.k "
    "WHERE c.k IS NULL OR (h.k IS NOT NULL AND c.k IS NOT NULL AND h.v <> c.v);\n"
    "INSERT OVERWRITE TABLE demo_dwd.t_chg_extd PARTITION (dt) SELECT k, v, dt "
    "FROM demo_dwd.t_chg WHERE dt = '20250102';\n"
)
META = {table: {"columns": [{"name": n, "type": "string", "comment": n} for n in columns],
                "partitioned": True, "partition_columns": ["dt"]}
        for table, columns in SCHEMA.items()}


def _packet() -> dict:
    document = to_task_lineage_dict(parse_task_lineage(SQL, task_name="t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": SQL}],
                              metadata=META.get, only=["demo_dwd.t_chg_extd"])
    return packet


def test_a_feeder_filter_is_not_a_rule_of_the_target() -> None:
    rules = _packet()["lineage"]["rules"]
    assert [rule["expression"] for rule in rules] == ["`t_chg`.`dt` = '20250102'"]
    assert not any(rule["kind"] == "join" for rule in rules)


def test_the_packet_still_points_at_the_feeder() -> None:
    packet = _packet()
    inputs = {entry["table"]: entry for entry in packet["inputs"]}
    # Only the pointer is guarded; other keys a via entry carries (such as a FULL JOIN's
    # branch facts) are not this test's business.
    (via,) = inputs["demo_dwt.t_snap"]["via"]
    assert {key: via[key] for key in ("task", "statement_id", "writes")} == {
        "task": "t0", "statement_id": "stmt:001", "writes": "demo_dwd.t_chg"}
    text = render_packet_markdown(packet)
    assert "-- [stmt:001] 写 demo_dwd.t_chg" in text
    assert "c.k IS NULL" in text
    assert "经同任务中间语句读入：`stmt:001` 写 `demo_dwd.t_chg`" in text
