"""h7-untracedread: a filter on a UNION's column is, branch by branch, the filter of the table
each branch hands the column up from. The contract pierced a subquery / CTE reference only
down exact pass-throughs, so `(SELECT k, dt FROM a UNION ALL SELECT k, dt FROM b) h WHERE
h.dt = …` named no table: 4.2 kept the lineage's 「分区过滤：是」 while 第 3 节 and
`partition_filters` of both inputs said no partition was read, and mapping.md listed the
condition under 「其他过滤」. All names are synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.render.mapping_markdown import render_mapping_markdown
from scope_lineage.semantics.packet import build_packets

SCHEMA = {"demo_ods.t_src": ["k", "st", "dt"], "demo_ods.t_dim": ["k", "dt"], "demo_ods.t_c": ["k", "dt"],
          "demo_dwd.t_a": ["k", "dt"]}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_a PARTITION (dt = '20260101') "
BRANCHES = "SELECT k, dt FROM demo_ods.t_src UNION ALL SELECT k, dt FROM demo_ods.t_dim"
ON_DT = "`h`.`dt` = '20260101'"
SUBQUERY = HEAD + f"SELECT h.k FROM ({BRANCHES}) h WHERE h.dt = '20260101'"
CTE = f"WITH h AS ({BRANCHES}) " + HEAD + "SELECT h.k FROM h WHERE h.dt = '20260101'"
DISTINCT = HEAD + ("SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src UNION SELECT k, dt FROM demo_ods.t_dim) h "
                   "WHERE h.dt = '20260101'")
THREE = HEAD + (f"SELECT h.k FROM ({BRANCHES} UNION ALL SELECT k, dt FROM demo_ods.t_src) h "
                "WHERE h.dt = '20260101'")
RENAMED = HEAD + ("SELECT h.k FROM (SELECT k, dt AS d8 FROM demo_ods.t_src UNION ALL "
                  "SELECT k, dt AS d8 FROM demo_ods.t_dim) h WHERE h.d8 = '20260101'")
BESIDE_ANOTHER = HEAD + f"SELECT h.k FROM ({BRANCHES}) h WHERE h.dt = '20260101' AND h.k = 'a'"
CONSTANT_BRANCH = HEAD + ("SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src UNION ALL "
                          "SELECT k, '20260101' AS dt FROM demo_ods.t_dim) h WHERE h.dt = '20260101'")
LIMITED_BRANCH = HEAD + ("SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src UNION ALL "
                         "SELECT * FROM (SELECT k, dt FROM demo_ods.t_dim LIMIT 10) x) h WHERE h.dt = '20260101'")
LIMITED_UNION = HEAD + f"SELECT h.k FROM ({BRANCHES} LIMIT 10) h WHERE h.dt = '20260101'"
EXCEPT = HEAD + ("SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src EXCEPT SELECT k, dt FROM demo_ods.t_dim) h "
                 "WHERE h.dt = '20260101'")
INTERSECT = EXCEPT.replace("EXCEPT", "INTERSECT")
SRC, DIM, THIRD = ("SELECT k, dt FROM demo_ods." + name for name in ("t_src", "t_dim", "t_c"))
NESTED_LIMIT_INNER = HEAD + f"SELECT h.k FROM ({SRC} UNION ALL ({DIM} UNION ALL {THIRD} LIMIT 5)) h WHERE h.dt = '20260101'"
NESTED_LIMIT_OUTER = HEAD + f"SELECT h.k FROM (({SRC} UNION ALL {DIM} LIMIT 5) UNION ALL {THIRD}) h WHERE h.dt = '20260101'"
EXCEPT_IN_UNION = HEAD + f"SELECT h.k FROM ({SRC} EXCEPT {DIM} UNION ALL {THIRD}) h WHERE h.dt = '20260101'"
INTERSECT_IN_UNION = HEAD + f"SELECT h.k FROM ({SRC} UNION ALL ({DIM} INTERSECT {THIRD})) h WHERE h.dt = '20260101'"
COMPUTED_BRANCHES = HEAD + ("SELECT h.k FROM (SELECT k, SUBSTR(dt, 1, 8) AS dt FROM demo_ods.t_src UNION ALL "
                            "SELECT k, CAST(ROW_NUMBER() OVER (ORDER BY k) AS STRING) AS dt FROM demo_ods.t_dim) h "
                            "WHERE h.dt = '20260101'")


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _document(sql: str) -> dict:
    return to_task_lineage_dict(parse_task_lineage(sql + ";\n", task_name="t0", schema=SCHEMA))


def _resolution(sql: str, expression: str = ON_DT) -> dict:
    statement = next(iter(_document(sql)["statement_lineage"].values()))
    (conjunct,) = [conjunct for scope in statement["scopes"].values()
                   for block in scope.get("logic_blocks") or []
                   for conjunct in (block.get("filter_predicate_detail") or {}).get("conjuncts") or []
                   if conjunct["expression"] == expression]
    return conjunct["expression_resolution"]


def _pairs(fields) -> set[tuple[str, str]]:
    return {(item["table"], item["field"]) for item in fields or []}


def _packet(sql: str) -> dict:
    (packet,) = build_packets([(_document(sql), None)], tasks=[{"name": "t0", "sql": sql + ";\n"}],
                              metadata=_metadata, only=["demo_dwd.t_a"])
    return packet


def _rule(packet: dict, expression: str = ON_DT) -> dict:
    (rule,) = [r for r in packet["lineage"]["rules"]
               if r["kind"] == "filter" and r["expression"] == expression]
    return rule


def _input(packet: dict, table: str) -> dict:
    (entry,) = [i for i in packet["inputs"] if i["table"] == table]
    return entry


def _mapping(sql: str) -> str:
    statement = next(iter(_document(sql)["statement_lineage"].values()))
    return render_mapping_markdown(statement)


BOTH = {("demo_ods.t_src", "dt"), ("demo_ods.t_dim", "dt")}


@pytest.mark.parametrize("sql, expression", [
    (SUBQUERY, ON_DT), (CTE, ON_DT), (DISTINCT, ON_DT), (THREE, ON_DT),
    (RENAMED, "`h`.`d8` = '20260101'"), (BESIDE_ANOTHER, ON_DT),
], ids=["a_subquery", "a_cte", "union_distinct", "three_branches", "a_renamed_column", "beside_another_conjunct"])
def test_a_filter_on_a_union_column_is_each_branch_tables_filter(sql: str, expression: str) -> None:
    resolution = _resolution(sql, expression)
    assert resolution["status"] == "resolved"
    assert _pairs(resolution["physical_source_fields"]) == BOTH
    assert not resolution.get("after_row_selection_fields")
    packet = _packet(sql)
    rule = _rule(packet, expression)
    assert rule["tables"] == ["demo_ods.t_dim", "demo_ods.t_src"]
    assert rule["partition_filter"] is True and rule["partition_basis"] == "metadata"
    # 第 3 节 of both inputs now lists the condition 4.2 calls a partition filter.
    for table in ("demo_ods.t_src", "demo_ods.t_dim"):
        entry = _input(packet, table)
        assert entry["partition_read"] == "equality" and entry["partition_filters"] == [expression]
        (dt,) = [column for column in entry["columns"] if column["name"] == "dt"]
        assert "partition_filter" in dt["usages"]


def test_each_branch_is_judged_alone() -> None:
    # A branch that hands up a constant reads no table; the other branch's table still has
    # the condition as its filter. The reference is not wholly pierced, so the alias stays.
    resolution = _resolution(CONSTANT_BRANCH)
    assert resolution["status"] == "partially_resolved"
    assert _pairs(resolution["physical_source_fields"]) == {("demo_ods.t_src", "dt")}
    packet = _packet(CONSTANT_BRANCH)
    assert _rule(packet)["tables"] == ["demo_ods.t_src"]
    assert _input(packet, "demo_ods.t_src")["partition_read"] == "equality"
    assert _input(packet, "demo_ods.t_dim")["partition_read"] == "none"


def test_a_branch_through_a_limit_is_read_after_row_selection() -> None:
    # A LIMIT inside one branch: that branch's column is read above a row-selecting layer
    # (after_row_selection_fields), the other branch's is its table's filter.
    resolution = _resolution(LIMITED_BRANCH)
    assert _pairs(resolution["physical_source_fields"]) == {("demo_ods.t_src", "dt")}
    assert _pairs(resolution["after_row_selection_fields"]) == {("demo_ods.t_dim", "dt")}
    packet = _packet(LIMITED_BRANCH)
    assert _input(packet, "demo_ods.t_src")["partition_read"] == "equality"
    assert _input(packet, "demo_ods.t_dim")["partition_read"] == "none"


def test_a_limit_on_the_whole_union_is_a_row_selecting_layer() -> None:
    # Guard, the nearest case: the UNION itself picks rows by position; no table's filter,
    # read above a row-selecting layer on both branches (h6's no_table).
    resolution = _resolution(LIMITED_UNION)
    assert resolution["physical_source_fields"] == []
    assert _pairs(resolution["after_row_selection_fields"]) == BOTH
    rule = _rule(_packet(LIMITED_UNION))
    assert rule["tables"] == [] and rule["partition_basis"] == "no_table"


@pytest.mark.parametrize("sql", [EXCEPT, INTERSECT, COMPUTED_BRANCHES],
                         ids=["except", "intersect", "branches_that_compute_the_column"])
def test_what_is_not_a_union_of_pass_throughs_is_not_pierced(sql: str) -> None:
    # Guard, the nearest cases: EXCEPT / INTERSECT are not read as UNION, and branches
    # that compute the column (an expression, a window) hand up no table column -- as
    # before, the condition names no table and the lineage's flag stands.
    resolution = _resolution(sql)
    assert resolution["status"] == "unresolved"
    assert resolution["physical_source_fields"] == [] and not resolution.get("after_row_selection_fields")
    rule = _rule(_packet(sql))
    assert rule["tables"] == [] and rule["partition_filter"] is True and rule["partition_basis"] == "lineage"


@pytest.mark.parametrize("sql", [NESTED_LIMIT_INNER, NESTED_LIMIT_OUTER], ids=["inner", "outer"])
def test_a_limit_on_a_nested_union_stops_the_walk(sql: str) -> None:
    # review-part-v3 U10: the contract flattens a nested UNION's branches into one `union`
    # scope, so which branches its LIMIT holds is lost. The column is not followed at all
    # -- as before h7-untracedread, the condition names no table and the flag stands --
    # rather than every branch being read as above a row-selecting layer.
    resolution = _resolution(sql)
    assert resolution["status"] == "unresolved"
    assert resolution["physical_source_fields"] == [] and not resolution.get("after_row_selection_fields")
    rule = _rule(_packet(sql))
    assert rule["tables"] == [] and rule["partition_basis"] == "lineage"


@pytest.mark.parametrize("sql, table", [(EXCEPT_IN_UNION, "demo_ods.t_c"), (INTERSECT_IN_UNION, "demo_ods.t_src")],
                         ids=["except_then_union", "union_of_an_intersect"])
def test_a_set_operation_nested_in_a_union_is_not_followed(sql: str, table: str) -> None:
    # review-part-v3 U11: a nested INTERSECT / EXCEPT is not followed, as a lone one is not
    # (no after_row_selection_fields for its side); the plain UNION branch still is.
    resolution = _resolution(sql)
    assert resolution["status"] == "partially_resolved"
    assert _pairs(resolution["physical_source_fields"]) == {(table, "dt")}
    assert not resolution.get("after_row_selection_fields")


def test_mapping_lists_the_union_filter_under_each_branch_table() -> None:
    text = _mapping(SUBQUERY)
    note = "（WHERE @ ROOT；经 subq:h.dt 直传（UNION 分支））"
    assert text.count(f"`` {ON_DT} ``{note}") == 2
    assert "跨表" not in text and "其他过滤" not in text


def _filed(sql: str, needle: str) -> dict[str, list[str]]:
    from scope_lineage.render.mapping_markdown import _source_table_filters

    statement = next(iter(_document(sql)["statement_lineage"].values()))
    per_table, leftovers = _source_table_filters(statement, ["demo_ods.t_src", "demo_ods.t_dim"])
    filed = {table: entry["notes"] for table, entries in per_table.items()
             for entry in entries if needle in entry["expression"]}
    filed.update({"": entry["notes"] for entry in leftovers if needle in entry["expression"]})
    return filed


ST_BRANCHES = ("SELECT k, st, dt FROM demo_ods.t_src UNION ALL "
               "SELECT k, k AS st, dt FROM demo_ods.t_dim")
SELF = f"WITH u AS ({ST_BRANCHES}) " + HEAD
BOTH_TABLES = {"demo_ods.t_src", "demo_ods.t_dim"}


# The 跨表 rule, shape by shape (review-part-v3 U8): a condition is 跨表 between two tables
# when one row of it reads both -- two references through two different inputs, or
# through one input along ways down that do not part at a UNION into different branches.
@pytest.mark.parametrize("sql, needle, crossed", [
    (HEAD + ("SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src) h JOIN demo_ods.t_dim d "
             "ON h.k = d.k WHERE h.dt = d.dt"), "`h`.`dt` = `d`.`dt`", BOTH_TABLES),
    (SUBQUERY, ON_DT, set()),
    (HEAD + f"SELECT h.k FROM ({ST_BRANCHES}) h WHERE h.st <> h.dt", "`h`.`st` <> `h`.`dt`", set()),
    (HEAD + ("SELECT h.k FROM (SELECT k, st, dt FROM demo_ods.t_src UNION ALL "
             "SELECT k, SUBSTR(dt, 1, 4) AS st, dt FROM demo_ods.t_dim) h WHERE h.st <> h.dt"),
     "`h`.`st` <> `h`.`dt`", set()),
    (HEAD + f"SELECT h.k FROM ({BRANCHES}) h JOIN demo_ods.t_dim d ON h.k = d.k WHERE h.dt = d.dt",
     "`h`.`dt` = `d`.`dt`", BOTH_TABLES),
    (HEAD + (f"SELECT h.k FROM ({BRANCHES}) h JOIN (SELECT k, dt FROM demo_ods.t_dim UNION ALL "
             "SELECT k, dt FROM demo_ods.t_src) g ON h.k = g.k WHERE h.dt = g.dt"),
     "`h`.`dt` = `g`.`dt`", BOTH_TABLES),
    (SELF + "SELECT a.k FROM u a JOIN u b ON a.k = b.k WHERE a.dt > b.dt", "`a`.`dt` > `b`.`dt`", BOTH_TABLES),
    (SELF + "SELECT a.k FROM u a JOIN (SELECT k, dt FROM u) b ON a.k = b.k WHERE a.dt > b.dt",
     "`a`.`dt` > `b`.`dt`", BOTH_TABLES),
    (SELF + "SELECT a.k FROM u a WHERE a.st <> a.dt", "`a`.`st` <> `a`.`dt`", set()),
], ids=["two_tables", "one_column_of_one_union", "two_columns_of_one_union", "one_column_on_fewer_branches",
        "a_union_column_and_a_branch_table", "two_unions", "one_union_read_twice",
        "one_union_read_twice_through_a_subquery", "two_columns_of_one_union_cte"])
def test_mapping_marks_across_tables_when_one_row_reads_both(sql: str, needle: str, crossed: set[str]) -> None:
    filed = _filed(sql, needle)
    assert "demo_ods.t_src" in filed
    marked = {table for table, notes in filed.items() if any(note.startswith("跨表") for note in notes)}
    assert marked == crossed


def test_mapping_does_not_follow_a_union_column_in_a_join_on() -> None:
    # Guard: the contract follows a UNION column for a WHERE conjunct only
    # (filter_predicate_detail); a JOIN ON condition on one stays under 其他过滤, as before.
    sql = HEAD + (f"SELECT h.k FROM ({BRANCHES}) h LEFT JOIN demo_ods.t_dim d "
                  "ON h.k = d.k AND h.dt = '20260101'")
    filed = _filed(sql, "`h`.`dt` = '20260101'")
    assert set(filed) == {""}
    assert any("subq:h.dt" in note for note in filed[""])


@pytest.mark.parametrize("sql", [SUBQUERY, CTE, DISTINCT, THREE, CONSTANT_BRANCH, LIMITED_BRANCH,
                                 LIMITED_UNION, EXCEPT, INTERSECT, COMPUTED_BRANCHES, NESTED_LIMIT_INNER,
                                 NESTED_LIMIT_OUTER, EXCEPT_IN_UNION, INTERSECT_IN_UNION],
                         ids=["a_subquery", "a_cte", "union_distinct", "three_branches", "a_constant_branch",
                              "a_limited_branch", "a_limited_union", "except", "intersect", "computed_branches",
                              "nested_limit_inner", "nested_limit_outer", "except_in_union", "intersect_in_union"])
def test_mapping_and_the_contract_name_the_same_tables(sql: str) -> None:
    # row_selection's promise: mapping.md and the contract never give one condition two
    # owners. The tables mapping.md files the condition under are the contract's
    # physical_source_fields tables, shape by shape.
    from scope_lineage.render.mapping_markdown import _source_table_filters

    statement = next(iter(_document(sql)["statement_lineage"].values()))
    per_table, _ = _source_table_filters(statement, ["demo_ods.t_src", "demo_ods.t_dim", "demo_ods.t_c"])
    filed = {table for table, entries in per_table.items() if any(e["expression"] == ON_DT for e in entries)}
    assert filed == {table for table, _ in _pairs(_resolution(sql)["physical_source_fields"])}
