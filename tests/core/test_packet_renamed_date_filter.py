"""h7-casecutoff: a date column a subquery or CTE renames is judged at the places the
condition writes it, not by the condition's other columns.

`m` renames `t_src.biz_dt` to `d`. Before the fix the packet could not tell which
written column stood for `biz_dt`, judged the whole condition, and a `m.p = 'x'` beside
it made `m.d < cal.cur_d` a date filter with a fixed bound (`cutoff`). The profile now
lists `scope_fields[].renamed_from`: the table columns a reference hands up unchanged
under another name -- not those a window, aggregate or expression column reads
(review-part-v3 K1). All names are synthetic.
"""
from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.semantics.packet import build_packets

SCHEMA = {"demo_ods.t_src": ["k", "p", "biz_dt", "dt"], "demo_ods.t_c": ["k", "st", "dt"],
          "demo_dwd.t_a": ["k", "dt"]}
HEAD = ("WITH cal AS (SELECT SUBSTR('${dt}', 1, 6) AS cur_d), "
        "m AS (SELECT k, p, biz_dt AS d FROM demo_ods.t_src WHERE dt = '${dt}') "
        "INSERT OVERWRITE TABLE demo_dwd.t_a PARTITION (dt = '20260101') "
        "SELECT m.k FROM m CROSS JOIN cal WHERE ")
WRITE = "INSERT OVERWRITE TABLE demo_dwd.t_a PARTITION (dt = '20260101') "
WINDOW = WRITE + (
    "SELECT y.k FROM (SELECT k, biz_dt FROM demo_ods.t_src) y "
    "JOIN (SELECT k, ROW_NUMBER() OVER (PARTITION BY k ORDER BY biz_dt DESC) AS rn FROM demo_ods.t_src) x "
    "ON y.k = x.k JOIN demo_ods.t_c c ON y.k = c.k WHERE (y.biz_dt < c.st OR x.rn = 1)")
AGGREGATE = WRITE + (
    "SELECT y.k FROM (SELECT k, biz_dt FROM demo_ods.t_src) y "
    "JOIN (SELECT k, COUNT(DISTINCT biz_dt) AS n FROM demo_ods.t_src GROUP BY k) x "
    "ON y.k = x.k JOIN demo_ods.t_c c ON y.k = c.k WHERE (y.biz_dt < c.st OR x.n > 3)")
UNION = WRITE + (
    "SELECT u.k FROM (SELECT k, biz_dt AS d FROM demo_ods.t_src UNION ALL "
    "SELECT k, st AS d FROM demo_ods.t_c) u WHERE u.d >= '202601'")


def _metadata(table):
    if table not in SCHEMA:
        return None
    return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]],
            "partitioned": True, "partition_columns": ["dt"]}


def _document(sql: str) -> dict:
    return to_task_lineage_dict(parse_task_lineage(sql + ";\n", task_name="t0", schema=SCHEMA))


def _date_filters(sql: str) -> list[dict]:
    (packet,) = build_packets([(_document(sql), None)], tasks=[{"name": "t0", "sql": sql + ";\n"}],
                              metadata=_metadata, only=["demo_dwd.t_a"])
    (entry,) = [item for item in packet["inputs"] if item["table"] == "demo_ods.t_src"]
    return entry["date_filters"]


def _scope_fields(sql: str, needle: str) -> list[dict]:
    statement = next(iter(_document(sql)["statement_lineage"].values()))
    profile = build_semantic_profile(statement, None)
    (rule,) = [rule for rule in profile["rules"]
               if rule.get("kind") == "filter" and needle in str(rule.get("expression"))]
    return rule["scope_fields"]


def _renamed(item: dict) -> list[tuple[str, str]]:
    return [(field["table"], field["column"]) for field in item.get("renamed_from") or []]


@pytest.mark.parametrize("condition", [
    "(CASE WHEN m.p = 'x' THEN m.d < cal.cur_d ELSE TRUE END)",
    "(m.p IN ('x', 'y') OR m.d < cal.cur_d)",
], ids=["in_a_case", "in_an_or"])
def test_a_renamed_date_column_compared_with_a_column_is_no_date_filter(condition: str) -> None:
    # As `t_src.biz_dt < cal.cur_d` written directly is not: the date column is held
    # against another column, not a value. Before the fix `m.p`'s comparison with a
    # literal stood in for it and the condition was listed as a `cutoff`.
    assert _date_filters(HEAD + condition) == []


def test_a_catalog_qualified_input_is_matched_by_its_bare_name() -> None:
    # The profile names lineage tables as written (`catalog.db.table`); the packet's inputs
    # are bare `db.table`. The renamed column is found under either.
    sql = (HEAD + "(CASE WHEN m.p = 'x' THEN m.d < cal.cur_d ELSE TRUE END)").replace(
        "demo_ods.t_src", "demo_cat.demo_ods.t_src")
    schema = {"demo_cat.demo_ods.t_src": SCHEMA["demo_ods.t_src"], "demo_dwd.t_a": SCHEMA["demo_dwd.t_a"]}
    document = to_task_lineage_dict(parse_task_lineage(sql + ";\n", task_name="t0", schema=schema))
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql + ";\n"}],
                              metadata=lambda table: _metadata("demo_ods.t_src" if table.endswith("demo_ods.t_src") else table),
                              only=["demo_dwd.t_a"])
    (entry,) = [item for item in packet["inputs"] if item["table"].endswith("demo_ods.t_src")]
    assert entry["date_filters"] == []


def test_the_profile_names_the_table_column_a_renamed_reference_is() -> None:
    (item,) = [item for item in _scope_fields(HEAD + "m.d >= '202601'", "`d`") if item["column"] == "d"]
    assert item["scope"] == "cte:m"
    # The shape of the rule's `fields` / `after_row_selection_fields` (review-part-v3 K2).
    assert _renamed(item) == [("demo_ods.t_src", "biz_dt")]
    assert set(item["renamed_from"][0]) == {"table", "column", "comment"}


def test_a_renamed_union_column_names_each_branch_table_column() -> None:
    (item,) = [item for item in _scope_fields(UNION, "`u`.`d`") if item["column"] == "d"]
    assert _renamed(item) == [("demo_ods.t_src", "biz_dt"), ("demo_ods.t_c", "st")]


@pytest.mark.parametrize("condition", [
    "m.d >= '202601'",
    "(CASE WHEN m.p = 'x' THEN m.d >= '202601' ELSE TRUE END)",
    "(m.p IN ('x', 'y') OR m.d >= '202601')",
], ids=["alone", "in_a_case", "in_an_or"])
def test_a_renamed_date_column_compared_with_a_value_is_still_a_date_filter(condition: str) -> None:
    # Guard, the nearest cases: the renamed column itself is held against a literal, so it
    # stays a date filter on `biz_dt`, as before.
    assert [item["column"] for item in _date_filters(HEAD + condition)] == ["biz_dt"]


@pytest.mark.parametrize("sql, column", [(WINDOW, "rn"), (AGGREGATE, "n")], ids=["a_window", "an_aggregate"])
def test_a_column_computed_from_the_date_is_not_the_date_renamed(sql: str, column: str) -> None:
    # Guard (review-part-v3 K1): `rn` orders by `biz_dt`, `n` counts it; neither is
    # `biz_dt` under another name. Their comparisons with a value do not stand in for
    # `biz_dt`, which is only compared with another column -- no date filter, as before.
    (item,) = [item for item in _scope_fields(sql, f"`x`.`{column}`") if item["column"] == column]
    assert "renamed_from" not in item
    assert _date_filters(sql) == []


def test_a_reference_not_renamed_carries_no_renamed_from() -> None:
    # Guard: `m.p` reads `t_src.p` under its own name; nothing is added.
    assert all("renamed_from" not in item for item in _scope_fields(HEAD + "m.p = 'x'", "`m`.`p` = 'x'"))
