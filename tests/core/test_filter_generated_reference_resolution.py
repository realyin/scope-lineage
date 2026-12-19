"""h7-conjstatus: a filter conjunct's reference to a subquery / CTE column the lineage
resolves to generated values alone is bound and resolved.

The conjunct is resolved when its block is built, before the scopes it reads have outputs;
the refresh afterwards pierced only pass-throughs to tables, so `c.dt = '20260101'` over
`'${dt}' AS dt` kept `unresolved` and `alias_not_bound_to_input_source:c` although `c`
is bound and its `dt` resolved. A literal written in the condition itself already counts
as a generated source; the CTE's value now does too.
"""
from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict

SCHEMA = {"demo_ods.t_src": ["k", "dt"], "demo_dwd.t_a": ["k"]}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_a "
CTE = "WITH c AS (SELECT '${dt}' AS dt, 'a' AS k) "


def _conjunct(sql: str, expression: str) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql + ";\n", task_name="t0", schema=SCHEMA))
    statement = next(iter(document["statement_lineage"].values()))
    (conjunct,) = [conjunct for scope in statement["scopes"].values()
                   for block in scope.get("logic_blocks") or []
                   for conjunct in (block.get("filter_predicate_detail") or {}).get("conjuncts") or []
                   if conjunct["expression"] == expression]
    return conjunct["expression_resolution"]


def _values(resolution: dict) -> list[str]:
    return [str(item.get("value")) for item in resolution.get("generated_sources") or []]


@pytest.mark.parametrize("sql, expression", [
    (CTE + HEAD + "SELECT s.k FROM demo_ods.t_src s CROSS JOIN c WHERE c.dt = '20260101'", "`c`.`dt` = '20260101'"),
    (HEAD + "SELECT h.k FROM (SELECT k, '${dt}' AS dt FROM demo_ods.t_src) h WHERE h.dt = '20260101'",
     "`h`.`dt` = '20260101'"),
    (CTE + HEAD + "SELECT s.k FROM demo_ods.t_src s CROSS JOIN (SELECT dt FROM c) x WHERE x.dt = '20260101'",
     "`x`.`dt` = '20260101'"),
], ids=["a_cte", "a_subquery", "through_a_second_layer"])
def test_a_reference_to_a_generated_column_is_resolved(sql: str, expression: str) -> None:
    resolution = _conjunct(sql, expression)
    assert resolution["status"] == "resolved" and resolution["source_kind"] == "generated"
    assert resolution["missing_reasons"] == [] and "unresolved_qualifiers" not in resolution
    assert "'${dt}'" in _values(resolution)
    assert resolution["physical_source_fields"] == []


def test_a_generated_reference_beside_a_table_column_is_mixed() -> None:
    resolution = _conjunct(CTE + HEAD + "SELECT s.k FROM demo_ods.t_src s CROSS JOIN c WHERE c.dt = s.dt",
                           "`c`.`dt` = `s`.`dt`")
    assert resolution["status"] == "resolved" and resolution["source_kind"] == "mixed"
    assert [(f["table"], f["field"]) for f in resolution["physical_source_fields"]] == [("demo_ods.t_src", "dt")]
    assert "'${dt}'" in _values(resolution)


@pytest.mark.parametrize("sql, expression", [
    (HEAD + "SELECT h.k FROM (SELECT k, SUBSTR(dt, 1, 6) AS dt FROM demo_ods.t_src) h WHERE h.dt = '202601'",
     "`h`.`dt` = '202601'"),
    (HEAD + "SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src UNION ALL SELECT k, '20260101' AS dt "
     "FROM demo_ods.t_src) h WHERE h.dt = '20260101'", "`h`.`dt` = '20260101'"),
], ids=["a_column_computed_from_a_table_column", "a_union_with_one_constant_branch"])
def test_a_column_not_generated_alone_is_left_as_it_was(sql: str, expression: str) -> None:
    # Guard, the nearest cases: the column is built from a table column, wholly or on one
    # branch (`physical`, `mixed`); the conjunct keeps what it had -- no generated value is
    # added and the alias stays unbound.
    resolution = _conjunct(sql, expression)
    assert _values(resolution) == []
    assert "alias_not_bound_to_input_source:h" in resolution["missing_reasons"]
