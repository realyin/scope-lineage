"""A relation a script keeps only for its session is no upstream table of what it writes.

``CACHE [LAZY] TABLE r AS SELECT ...`` and ``CREATE TEMPORARY VIEW r AS SELECT ...`` build a
relation that is gone when the script ends. The lineage marks it (``is_session_scoped_relation``
on the statement, ``session_scoped`` on every edge reading it) and the table cards leave it
out; the packet's 4.4 「上游表」 listed it as a table all the same, and writers copied it
into ``summary.upstream``. Its upstream is now the tables the relation was built from, and
its 第 3 节 entry says it is a session relation. A table the script writes and keeps -- an
intermediate another statement reads -- stays an upstream table. Every name is synthetic.
"""
from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.semantics.packet import build_packets

SCHEMA = {"demo_ods.t_src": ["k", "v", "dt"], "demo_ods.t_dim": ["k", "name", "dt"],
          "demo_dwd.t_out": ["k", "v", "name", "dt"], "demo_dwt.t_mid": ["k", "v", "dt"]}
META = {table: {"columns": [{"name": n, "type": "string", "comment": n} for n in columns],
                "partitioned": True, "partition_columns": ["dt"]}
        for table, columns in SCHEMA.items()}
TAIL = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20250101') "
        "SELECT r.k, r.v, d.name FROM {relation} r "
        "LEFT JOIN (SELECT k, name FROM demo_ods.t_dim WHERE dt = '20250101') d ON r.k = d.k;\n")
DEFINE = "SELECT k, v FROM demo_ods.t_src WHERE dt = '20250101'"


def _packet(sql: str) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql}],
                              metadata=META.get, only=["demo_dwd.t_out"])
    return packet


@pytest.mark.parametrize("define", [
    f"CACHE LAZY TABLE r_cache AS {DEFINE};\n",
    f"CACHE TABLE r_cache AS {DEFINE};\n",
    f"CREATE OR REPLACE TEMPORARY VIEW r_cache AS {DEFINE};\n",
    f"CREATE TEMPORARY TABLE r_cache (k string, v string);\nINSERT INTO r_cache {DEFINE};\n",
])
def test_a_session_relation_is_read_through_to_its_tables(define: str) -> None:
    packet = _packet(define + TAIL.format(relation="r_cache"))

    assert packet["lineage"]["upstream_tables"] == ["demo_ods.t_dim", "demo_ods.t_src"]
    entry = next(item for item in packet["inputs"] if item["table"] == "r_cache")
    assert entry.get("session_scoped") is True


def test_a_chain_of_session_relations_is_read_through_to_the_end() -> None:
    sql = (f"CREATE TEMPORARY VIEW r_base AS {DEFINE};\n"
           "CACHE TABLE r_cache AS SELECT k, v FROM r_base;\n"
           + TAIL.format(relation="r_cache"))

    assert _packet(sql)["lineage"]["upstream_tables"] == ["demo_ods.t_dim", "demo_ods.t_src"]


# The nearest case the session rule must leave alone: the same shape, but the relation is a
# table the script writes and keeps. It has its own packet and card; it stays upstream.
def test_an_intermediate_table_the_script_keeps_stays_upstream() -> None:
    sql = (f"INSERT OVERWRITE TABLE demo_dwt.t_mid PARTITION (dt = '20250101') {DEFINE};\n"
           + TAIL.format(relation="(SELECT k, v FROM demo_dwt.t_mid WHERE dt = '20250101')"))
    packet = _packet(sql)

    assert packet["lineage"]["upstream_tables"] == ["demo_dwt.t_mid", "demo_ods.t_dim"]
    assert not any(item.get("session_scoped") for item in packet["inputs"])


def test_a_redefined_view_is_read_as_it_stood_when_read() -> None:
    """``CREATE OR REPLACE TEMPORARY VIEW`` twice under one name: the target reads the second
    definition, so the table only the first one read is no upstream table."""
    sql = (f"CREATE OR REPLACE TEMPORARY VIEW r_cache AS {DEFINE};\n"
           "CREATE OR REPLACE TEMPORARY VIEW r_cache AS SELECT k, v FROM demo_dwt.t_mid WHERE dt = '20250101';\n"
           + TAIL.format(relation="r_cache"))

    assert _packet(sql)["lineage"]["upstream_tables"] == ["demo_dwt.t_mid", "demo_ods.t_dim"]


def test_a_name_read_before_any_session_definition_is_the_table_of_that_name() -> None:
    sql = (TAIL.format(relation="demo_dwt.t_mid")
           + "CREATE OR REPLACE TEMPORARY VIEW demo_dwt.t_mid AS SELECT k, v FROM demo_ods.t_src;\n")
    packet = _packet(sql)

    assert packet["lineage"]["upstream_tables"] == ["demo_dwt.t_mid", "demo_ods.t_dim"]
    assert not any(item.get("session_scoped") for item in packet["inputs"])


def test_the_page_says_a_session_relation_is_no_table() -> None:
    from scope_lineage.semantics.packet_markdown import SESSION_ENTRY, SESSION_TABLES, render_packet_markdown

    page = render_packet_markdown(_packet(f"CACHE TABLE r_cache AS {DEFINE};\n" + TAIL.format(relation="r_cache")))
    section = page[page.index("### `r_cache`"):]
    section = section[:section.index("\n### ")] if "\n### " in section else section
    assert section.startswith("### `r_cache`（会话关系）") and SESSION_ENTRY + SESSION_TABLES in section
    assert "分区读取" not in section and "全量快照" not in section and "生产任务" not in section
    # A real input keeps the table form.
    assert "分区读取" in page[page.index("### `demo_ods.t_dim`"):]


def test_a_session_relation_reading_no_table_is_said_so_and_never_an_upstream() -> None:
    """review-v2 minor 1: ``CACHE TABLE r AS SELECT 1 ...`` has no table behind it; 4.4
    keeps its own name, the page must not point at 4.4 for its tables, and check 6 does
    not take it as an upstream table."""
    from scope_lineage.semantics.checks_context import check_neighbours
    from scope_lineage.semantics.packet_markdown import SESSION_NO_TABLE, render_packet_markdown

    packet = _packet("CACHE TABLE r_cache AS SELECT 'a' AS k, 1 AS v;\n" + TAIL.format(relation="r_cache"))
    assert "r_cache" in packet["lineage"]["upstream_tables"]
    # review-v3 I1: the packet says so itself, in §3 and beside 4.4.
    assert packet["lineage"]["unresolved_session_relations"] == ["r_cache"]
    (entry,) = [item for item in packet["inputs"] if item["table"] == "r_cache"]
    assert entry["session_unresolved"] is True
    page = render_packet_markdown(packet)
    assert SESSION_NO_TABLE in page[page.index("### `r_cache`"):]
    assert "其中 `r_cache` 是没解开的会话关系" in page[page.index("### 4.4"):]
    document = {"summary": {"upstream": [{"table": "r_cache"}, {"table": "demo_ods.t_dim"}], "downstream": []}}
    statuses = [r["status"] for r in check_neighbours(document, packet) if r["at"].startswith("summary.upstream")]
    assert statuses == ["fail", "pass"]


BARE = {**SCHEMA, "t_phys": ["k", "v", "dt"]}


def _bare_packet(sql: str) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=BARE))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql}],
                              metadata=META.get, only=["demo_dwd.t_out"])
    return packet


def _check6(packet: dict, table: str) -> str:
    from scope_lineage.semantics.checks_context import check_neighbours

    document = {"summary": {"upstream": [{"table": table}], "downstream": []}}
    (status,) = [r["status"] for r in check_neighbours(document, packet) if r["at"].startswith("summary.upstream")]
    return status


def test_a_view_named_like_the_table_it_reads_resolves_to_that_table() -> None:
    """review-v3 I1: ``CREATE TEMPORARY VIEW t AS SELECT … FROM t`` -- filter a table, keep its
    name. The view is a session relation, the ``t`` in 4.4 is the table it read; the page
    must not say the view reads no table, and check 6 takes the table."""
    from scope_lineage.semantics.packet_markdown import SESSION_NO_TABLE, SESSION_TABLES, render_packet_markdown

    packet = _bare_packet("CREATE TEMPORARY VIEW t_phys AS SELECT k, v FROM t_phys WHERE dt = '20250101';\n"
                          + TAIL.format(relation="t_phys"))
    assert packet["lineage"]["upstream_tables"] == ["demo_ods.t_dim", "t_phys"]
    assert "unresolved_session_relations" not in packet["lineage"]
    (entry,) = [item for item in packet["inputs"] if item["table"] == "t_phys"]
    assert entry["session_scoped"] is True and "session_unresolved" not in entry
    section = render_packet_markdown(packet)
    section = section[section.index("### `t_phys`（会话关系）"):]
    assert SESSION_TABLES in section and SESSION_NO_TABLE not in section
    assert _check6(packet, "t_phys") == "pass"


def test_the_same_target_reading_the_table_then_a_view_of_its_name_keeps_the_table() -> None:
    """review-v3 I1: two writes of the target, the first reading the table ``t_phys``, the
    second a temporary view later given that name. 4.4 has the table (the first read);
    check 6 takes it."""
    write = TAIL.format(relation="t_phys").replace("INSERT OVERWRITE", "INSERT INTO")
    packet = _bare_packet(write + f"CREATE TEMPORARY VIEW t_phys AS {DEFINE};\n" + write)
    assert "t_phys" in packet["lineage"]["upstream_tables"]
    assert "unresolved_session_relations" not in packet["lineage"]
    assert _check6(packet, "t_phys") == "pass"


def test_a_view_over_the_qualified_table_of_its_short_name_is_no_upstream() -> None:
    """Guard: ``CREATE TEMPORARY VIEW t_src AS … FROM demo_ods.t_src`` -- the view's name is
    no table, the qualified one is."""
    packet = _packet("CREATE TEMPORARY VIEW t_src AS SELECT k, v FROM demo_ods.t_src WHERE dt = '20250101';\n"
                     + TAIL.format(relation="t_src"))
    assert packet["lineage"]["upstream_tables"] == ["demo_ods.t_dim", "demo_ods.t_src"]
    assert _check6(packet, "demo_ods.t_src") == "pass"
    assert _check6(packet, "t_src") == "fail"
