"""h7-cteconst: a filter on a column a subquery or CTE fills with a constant is on no table.
`WITH c AS (SELECT '20260101' AS dt, k FROM t) … WHERE c.dt = …` compares a literal with a
literal; the lineage's partition flag is a name rule over the whole WHERE, so 4.2 said
「分区过滤：是」 while 第 3 节 and `partition_filters` -- which only list conditions on a
table -- said no partition was read. The contract already resolves the column to
generated values (its output's ``source_kind``); the profile now carries that per
reference (``scope_fields[].generated``) and the packet reads it. All names are synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {"demo_ods.t_src": ["k", "st", "dt"], "demo_ods.t_dim": ["k", "dt"], "demo_dwd.t_a": ["k", "dt"]}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_a PARTITION (dt = '20260101') "
CONSTANT_CTE = "WITH c AS (SELECT '20260101' AS dt, k FROM demo_ods.t_src) "
IN_A_CTE = CONSTANT_CTE + HEAD + "SELECT c.k FROM c WHERE c.dt = '20260101'"
IN_A_SUBQUERY = HEAD + "SELECT h.k FROM (SELECT k, '20260101' AS dt FROM demo_ods.t_src) h WHERE h.dt = '20260101'"
TWO_LAYERS = CONSTANT_CTE + HEAD + "SELECT h.k FROM (SELECT dt, k FROM c) h WHERE h.dt = '20260101'"
OF_LITERALS = HEAD + "SELECT h.k FROM (SELECT k, CONCAT('2026', '0101') AS dt FROM demo_ods.t_src) h WHERE h.dt = '20260101'"
A_PARAMETER = HEAD + "SELECT h.k FROM (SELECT k, '${bizdate}' AS dt FROM demo_ods.t_src) h WHERE h.dt = '20260101'"


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _document(sql: str) -> dict:
    return to_task_lineage_dict(parse_task_lineage(sql + ";\n", task_name="t0", schema=SCHEMA))


def _packet(sql: str) -> dict:
    (packet,) = build_packets([(_document(sql), None)], tasks=[{"name": "t0", "sql": sql + ";\n"}],
                              metadata=_metadata, only=["demo_dwd.t_a"])
    return packet


def _rule(packet: dict, expression: str) -> dict:
    (rule,) = [r for r in packet["lineage"]["rules"]
               if r["kind"] == "filter" and r["expression"] == expression]
    return rule


def _profile_rule(sql: str, expression: str) -> dict:
    profile = build_semantic_profile(_document(sql), None)
    (rule,) = [r for statement in profile["statements"] for r in statement["rules"]
               if r["kind"] == "filter" and r["expression"] == expression]
    return rule


def _row(packet: dict, rule: dict) -> list[str]:
    (line,) = [line for line in render_packet_markdown(packet).splitlines()
               if line.startswith(f"| {rule['id']} | filter |")]
    return [cell.strip() for cell in line.strip("|").split("|")]


@pytest.mark.parametrize("sql, expression", [
    (IN_A_CTE, "`c`.`dt` = '20260101'"),
    (IN_A_SUBQUERY, "`h`.`dt` = '20260101'"),
    (TWO_LAYERS, "`h`.`dt` = '20260101'"),
    (A_PARAMETER, "`h`.`dt` = '20260101'"),
    (OF_LITERALS, "`h`.`dt` = '20260101'"),
], ids=["in_a_cte", "in_a_subquery", "through_a_second_layer", "a_quoted_parameter", "an_expression_of_literals"])
def test_a_filter_on_a_constant_column_is_on_no_table(sql: str, expression: str) -> None:
    packet = _packet(sql)
    rule = _rule(packet, expression)
    assert rule["columns"] == [] and rule["tables"] == []
    assert rule["partition_filter"] is False and rule["partition_basis"] == "no_table"
    assert _row(packet, rule)[4] == ""
    (source,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    # 第 3 节 never listed it: 4.2 and 第 3 节 now say one thing.
    assert source["partition_read"] == "none" and expression not in source["partition_filters"]


def test_the_profile_marks_the_constant_reference() -> None:
    rule = _profile_rule(IN_A_CTE, "`c`.`dt` = '20260101'")
    assert rule["fields"] == []
    assert rule["scope_fields"] == [{"scope": "cte:c", "column": "dt", "generated": True}]


@pytest.mark.parametrize("sql, expression", [
    (HEAD + "SELECT h.k FROM (SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_src UNION ALL "
     "SELECT k, '20260101' AS dt FROM demo_ods.t_dim) h WHERE h.dt = '20260101'", "`h`.`dt` = '20260101'"),
    (HEAD + "SELECT h.k FROM (SELECT k, COUNT(1) AS dt FROM demo_ods.t_src GROUP BY k) h "
     "WHERE h.dt = '1'", "`h`.`dt` = '1'"),
], ids=["a_union_with_one_constant_branch", "a_count"])
def test_a_column_that_is_not_generated_alone_keeps_the_flag(sql: str, expression: str) -> None:
    # Guard, the nearest cases: `columns` and `tables` are empty and the column is partly
    # or wholly built from literals, but the contract does not resolve it to generated
    # values alone -- one UNION branch computes `dt` from the table's (`mixed`; a branch
    # that only passes the table's `dt` up would be traced, h7-untracedread), a COUNT
    # depends on the rows (`rowset`). Kept as before.
    rule = _rule(_packet(sql), expression)
    assert rule["columns"] == [] and rule["tables"] == []
    assert rule["partition_filter"] is True and rule["partition_basis"] == "lineage"
    assert not any(item.get("generated") for item in _profile_rule(sql, expression)["scope_fields"])


def test_a_constant_compared_with_a_table_column_is_judged_on_that_column() -> None:
    # Guard: one side is a table column, so the condition is on that table; the metadata
    # judges it as before.
    sql = CONSTANT_CTE + HEAD + "SELECT c.k FROM c JOIN demo_ods.t_dim d ON c.k = d.k WHERE c.dt = d.dt"
    rule = _rule(_packet(sql), "`c`.`dt` = `d`.`dt`")
    assert rule["tables"] == ["demo_ods.t_dim"]
    assert rule["partition_filter"] is True and rule["partition_basis"] == "metadata"


def test_a_constant_filter_the_flag_already_denied_is_left_as_it_was() -> None:
    # Guard (h6's rule): the whole WHERE's flag already says no, so the rule keeps its
    # `lineage` basis and such packets do not change.
    sql = CONSTANT_CTE + HEAD + "SELECT c.k FROM c WHERE c.dt = '20260101' AND c.k = 'a'"
    rule = _rule(_packet(sql), "`c`.`dt` = '20260101'")
    assert rule["partition_filter"] is False and rule["partition_basis"] == "lineage"


def test_a_constant_column_the_condition_does_not_read_is_not_marked() -> None:
    # Guard: only a filter's own references are marked; the CTE's constant `dt` is not
    # what `c.k = 'a'` reads.
    sql = CONSTANT_CTE + HEAD + "SELECT c.k FROM c WHERE c.k = 'a'"
    rule = _profile_rule(sql, "`c`.`k` = 'a'")
    assert [(item["table"], item["column"]) for item in rule["fields"]] == [("demo_ods.t_src", "k")]
    assert not any(item.get("generated") for item in rule["scope_fields"])


def test_a_generated_column_compared_with_one_the_lineage_did_not_trace_keeps_the_flag() -> None:
    # Guard, the nearest case: one reference is generated, the other a UNION's output
    # whose branches compute it (a SUBSTR, a WINDOW) so the lineage cannot hand it up;
    # only a condition whose every reference is generated is shown to be on no table.
    sql = (CONSTANT_CTE + HEAD + "SELECT c.k FROM c JOIN (SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_dim UNION ALL "
           "SELECT k, CAST(ROW_NUMBER() OVER (ORDER BY k) AS STRING) AS dt FROM demo_ods.t_dim) u "
           "ON c.k = u.k WHERE c.dt = u.dt")
    rule = _rule(_packet(sql), "`c`.`dt` = `u`.`dt`")
    assert rule["partition_filter"] is True and rule["partition_basis"] != "no_table"
