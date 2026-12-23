"""4.4.1: the conditions downstream tasks filter a written table by.

4.4 named the filtered columns only, so a writer could not tell a column every reader
holds to one value from one read as a range. The conditions are the readers' own choice:
they are kept beside the packet's facts and never move ``packet_digest``. Names are
synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {"demo_ods.t_src": ["k", "wk", "st", "dt"], "demo_dwd.t_plan": ["k", "wk", "st", "dt"],
          "demo_ads.t_a": ["k", "dt"], "demo_ads.t_b": ["k", "dt"], "demo_ads.t_c": ["k", "dt"]}
WRITER = ("INSERT OVERWRITE TABLE demo_dwd.t_plan PARTITION (dt = '20260101') "
          "SELECT k, wk, st FROM demo_ods.t_src WHERE dt = '20260101'")


def _reader(target: str, where: str) -> str:
    return (f"INSERT OVERWRITE TABLE demo_ads.{target} PARTITION (dt = '20260101') "
            f"SELECT p.k FROM demo_dwd.t_plan p WHERE {where}")


A = _reader("t_a", "p.dt = '20260101' AND p.wk = '2026-01-02' AND p.st = 'x'")
B = _reader("t_b", "p.dt = '20260101' AND p.wk = '2026-01-02'")
C = _reader("t_c", "p.dt = '20260101'")


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _packet(*readers: str, writer: str = WRITER, only=("demo_dwd.t_plan",)) -> dict:
    sqls = {"w": writer, **{f"r{i}": sql for i, sql in enumerate(readers, start=1)}}
    documents = [(to_task_lineage_dict(parse_task_lineage(sql, task_name=name, schema=SCHEMA)), None)
                 for name, sql in sqls.items()]
    packets = build_packets(documents, tasks=[{"name": n, "sql": s} for n, s in sqls.items()],
                            metadata=_metadata, only=only)
    return next(p for p in packets if p["table"] == "demo_dwd.t_plan")


def _conditions(packet: dict) -> list[tuple[str, list[str]]]:
    return [(c["expression"], c["tasks"]) for c in packet["reader_filters"]["conditions"]]


def test_one_condition_of_several_readers_is_one_row_the_widest_first() -> None:
    packet = _packet(A, B, C)
    assert packet["reader_filters"]["readers"] == ["r1", "r2", "r3"]
    assert _conditions(packet) == [("`wk` = '2026-01-02'", ["r1", "r2"]), ("`st` = 'x'", ["r1"])]


def test_a_column_more_readers_filter_on_comes_first_whatever_each_one_writes() -> None:
    other = B.replace("2026-01-02", "2026-01-09")
    packet = _packet(A, other, _reader("t_c", "p.dt = '20260101' AND p.st = 'x' AND p.wk = '2026-01-16'"))
    assert [e.split(" ")[0] for e, _ in _conditions(packet)] == ["`wk`", "`wk`", "`wk`", "`st`"]


def test_the_partition_condition_is_left_out() -> None:
    assert "`dt`" not in str(_packet(A, B, C)["reader_filters"]["conditions"])


def test_the_conditions_never_move_the_digest() -> None:
    # The same columns read, another value: 4.4 is the same, only the condition differs.
    first, second = _packet(B), _packet(B.replace("2026-01-02", "2026-01-09"))
    assert _conditions(first) != _conditions(second)
    assert first["packet_digest"] == second["packet_digest"]


def test_the_producers_own_read_is_no_reader() -> None:
    own = ("INSERT OVERWRITE TABLE demo_dwd.t_plan PARTITION (dt = '20260102') "
           "SELECT k, wk, st FROM demo_dwd.t_plan WHERE dt = '20260101' AND st = 'y'")
    packet = _packet(B, writer=own)
    assert packet["reader_filters"]["readers"] == ["r1"]
    assert "'y'" not in str(packet["reader_filters"])


def test_a_table_nobody_reads_keeps_the_packet_it_had() -> None:
    packet = _packet()
    assert "reader_filters" not in packet
    assert "4.4.1" not in render_packet_markdown(packet)


def test_packing_every_table_says_the_same() -> None:
    assert _packet(A, B, C, only=None) == _packet(A, B, C)


def test_readers_with_different_aliases_share_a_row() -> None:
    other = B.replace("p.", "q.").replace("t_plan p", "t_plan q")
    assert _conditions(_packet(A, other))[0] == ("`wk` = '2026-01-02'", ["r1", "r2"])


def test_a_value_that_looks_like_the_alias_is_kept() -> None:
    packet = _packet(_reader("t_a", "p.dt = '20260101' AND p.st = 'p.wk'"))
    assert _conditions(packet) == [("`st` = 'p.wk'", ["r1"])]


def test_a_self_join_keeps_its_aliases() -> None:
    twice = ("INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') "
             "SELECT p.k FROM demo_dwd.t_plan p JOIN demo_dwd.t_plan q ON p.k = q.k "
             "WHERE p.dt = '20260101' AND q.dt = '20260101' AND p.wk > q.wk")
    assert _conditions(_packet(twice)) == [("`p`.`wk` > `q`.`wk`", ["r1"])]


def test_a_column_renamed_before_the_filter_is_named_beside_it() -> None:
    renamed = ("INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') SELECT s.k FROM "
               "(SELECT k, wk AS week_day FROM demo_dwd.t_plan WHERE dt = '20260101') s "
               "WHERE s.week_day = '2026-01-02'")
    packet = _packet(renamed)
    (condition,) = packet["reader_filters"]["conditions"]
    assert condition["columns"] == ["wk"]
    assert "（本表的列：`wk`）" in render_packet_markdown(packet).split("### 4.4.1")[1]


def test_a_condition_on_two_tables_names_the_other_one() -> None:
    joined = ("INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') "
              "SELECT p.k FROM demo_dwd.t_plan p JOIN demo_ods.t_src s ON p.k = s.k "
              "WHERE p.dt = '20260101' AND s.dt = '20260101' AND p.wk > s.wk")
    packet = _packet(joined)
    (condition,) = packet["reader_filters"]["conditions"]
    assert condition == {"expression": "`p`.`wk` > `s`.`wk`", "columns": ["wk"],
                         "other_tables": ["demo_ods.t_src"], "tasks": ["r1"]}
    assert "（本表的列：`wk`；另一张表：`demo_ods.t_src`）" in render_packet_markdown(packet)


def test_the_page_says_whose_conditions_they_are() -> None:
    text = render_packet_markdown(_packet(A, B, C))
    section = text.split("### 4.4.1")[1].split("\n## 5")[0]
    assert "有 SQL 的读者 3 个" in section and "不是本表的范围" in section
    assert "| `` `wk` = '2026-01-02' `` | 2 个：`r1`、`r2` |" in section


def test_readers_without_a_condition_are_said_so() -> None:
    section = render_packet_markdown(_packet(C)).split("### 4.4.1")[1].split("\n## 5")[0]
    assert "没有可列出的条件" in section


def test_a_long_list_is_cut_with_its_count() -> None:
    many = " AND ".join(f"p.st <> 'v{i}'" for i in range(60))
    packet = _packet(_reader("t_a", f"p.dt = '20260101' AND {many}"))
    assert len(packet["reader_filters"]["conditions"]) == 60
    section = render_packet_markdown(packet).split("### 4.4.1")[1].split("\n## 5")[0]
    assert section.count("| 1 个：") == 40 and "另有 20 条" in section and "packet.json" in section


def _section(packet: dict) -> str:
    return render_packet_markdown(packet).split("### 4.4.1")[1].split("\n## 5")[0]


def _joined(on: str, how: str = "LEFT JOIN") -> str:
    return ("INSERT OVERWRITE TABLE demo_ads.t_c PARTITION (dt = '20260101') SELECT s.k "
            f"FROM demo_ods.t_src s {how} demo_dwd.t_plan p ON p.k = s.k AND p.dt = '20260101'{on} "
            "WHERE s.dt = '20260101'")


def test_a_join_that_holds_the_table_to_a_value_is_listed_with_the_filters() -> None:
    packet = _packet(A, B, _joined(" AND p.wk = '2026-01-02'"))
    assert _conditions(packet)[0] == ("`wk` = '2026-01-02'", ["r1", "r2", "r3"])
    assert "`dt`" not in str(packet["reader_filters"])
    assert "not_listed" not in packet["reader_filters"]


def test_a_right_join_keeps_every_row_so_its_condition_is_only_counted() -> None:
    found = _packet(_joined(" AND p.wk = '2026-01-02'", "RIGHT JOIN"))["reader_filters"]
    assert found["conditions"] == [] and found["not_listed"] == ["r1"]


def _over(inner: str, where: str) -> str:
    return ("INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') "
            f"SELECT h.k FROM ({inner}) h WHERE {where}")


UNLISTED = {
    "derived": _over("SELECT k, CONCAT(wk, st) AS v FROM demo_dwd.t_plan WHERE dt = '20260101'", "h.v = 'x'"),
    "aggregate": _over("SELECT k, MAX(wk) AS v FROM demo_dwd.t_plan WHERE dt = '20260101' GROUP BY k", "h.v = 'x'"),
    "ranking": _over("SELECT k, wk, ROW_NUMBER() OVER (PARTITION BY k ORDER BY st) AS rn FROM demo_dwd.t_plan "
                     "WHERE dt = '20260101'", "h.rn = 1 AND h.wk = 'x'"),
    "latest": ("INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') SELECT p.k FROM demo_dwd.t_plan p "
               "JOIN (SELECT MAX(wk) AS mw FROM demo_dwd.t_plan WHERE dt = '20260101') m ON p.wk = m.mw "
               "WHERE p.dt = '20260101'"),
    "view": ("CREATE TEMPORARY VIEW v AS SELECT k, wk FROM demo_dwd.t_plan WHERE dt = '20260101';\n"
             "INSERT OVERWRITE TABLE demo_ads.t_a PARTITION (dt = '20260101') SELECT k FROM v WHERE wk = 'x'"),
}


@pytest.mark.parametrize("form", UNLISTED)
def test_a_reader_with_a_condition_that_cannot_be_listed_is_named(form: str) -> None:
    packet = _packet(B, UNLISTED[form])
    assert packet["reader_filters"]["not_listed"] == ["r2"]
    assert "`r2`" in _section(packet) and "不能说它们没有限定" in _section(packet)


def test_a_constant_condition_or_an_ordinary_join_leaves_nothing_unsaid() -> None:
    plain = _joined("", "JOIN").replace("WHERE ", "WHERE 1 = 1 AND ")
    assert "not_listed" not in _packet(plain)["reader_filters"]


def test_without_metadata_the_partition_condition_is_still_left_out() -> None:
    sqls = {"w": WRITER, "r1": A}
    documents = [(to_task_lineage_dict(parse_task_lineage(sql, task_name=name, schema=SCHEMA)), None)
                 for name, sql in sqls.items()]
    (packet,) = build_packets(documents, only=["demo_dwd.t_plan"])
    assert [e for e, _ in _conditions(packet)] == ["`st` = 'x'", "`wk` = '2026-01-02'"]


def test_a_table_of_the_same_name_in_another_database_is_another_table() -> None:
    schema = {**SCHEMA, "other_db.t_plan": SCHEMA["demo_dwd.t_plan"]}
    sqls = {"w": WRITER, "r1": B, "r2": A.replace("demo_dwd.t_plan", "other_db.t_plan")}
    documents = [(to_task_lineage_dict(parse_task_lineage(sql, task_name=name, schema=schema)), None)
                 for name, sql in sqls.items()]
    (packet,) = build_packets(documents, metadata=_metadata, only=["demo_dwd.t_plan"])
    assert packet["reader_filters"]["readers"] == ["r1"]


def test_an_address_in_a_readers_condition_is_masked() -> None:
    packet = _packet(_reader("t_a", "p.dt = '20260101' AND p.st = 'bob@example.com'"))
    assert "bob@example.com" not in str(packet) and "<email>" in str(packet["reader_filters"])


def test_a_row_names_a_few_readers_and_keeps_its_pipes() -> None:
    readers = [_reader("t_a", "p.dt = '20260101' AND p.st = 'a|b'") for _ in range(12)]
    packet = _packet(*readers)
    assert len(packet["reader_filters"]["conditions"][0]["tasks"]) == 12
    (row,) = [line for line in _section(packet).splitlines() if line.startswith("| `") and "12 个" in line]
    assert row.count("`r") == 8 and "等" in row and r"'a\|b'" in row
