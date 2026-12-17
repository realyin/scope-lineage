"""h3-4: which partition columns of a carded right side one JOIN reads a single value of.

A column pinned by the JOIN's own WHERE, by a WHERE inside a row-subset subquery, or by
the ON clause itself is not "left unaligned" (4a, 4b) -- but only a pin on the right side
*as bound* counts: a self-join's other side, a left alias spelled like the right table,
or a subquery column merely *named* like the partition column pins nothing (B9). Every
name is synthetic.
"""
from __future__ import annotations

import pytest

from scope_lineage.contract import to_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile, card_read_claim
from scope_lineage.render.table_cards import apply_table_cards, build_table_cards
from scope_lineage.scope.scope_builder import parse_scope_lineage

SCHEMA = {
    "demo_ods.t_e": ["id", "v", "dt", "src"],
    "demo_ods.t_base": ["id", "b", "dt"],
    "demo_dwd.t_dim": ["id", "v", "dt", "src"],
    "demo_dwd.t_out": ["id", "v"],
}
# One row per id within each (dt, src) partition: unique by (id, dt, src).
PRODUCER = (
    "INSERT OVERWRITE TABLE demo_dwd.t_dim PARTITION (dt = '1', src = 'a') "
    "SELECT id, MAX(v) AS v FROM demo_ods.t_e GROUP BY id"
)
# Partitioned by dt only; src is a written column, so the key is (id, src, dt).
PRODUCER_DT = (
    "INSERT OVERWRITE TABLE demo_dwd.t_dim PARTITION (dt = '1') "
    "SELECT id, MAX(v) AS v, src FROM demo_ods.t_e GROUP BY id, src"
)
READ = "INSERT INTO demo_dwd.t_out SELECT b.id, d.v FROM demo_ods.t_base b LEFT JOIN "


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "c", schema=SCHEMA))


def _cards(*sqls: str) -> dict:
    return build_table_cards([build_semantic_profile(_document(sql)) for sql in sqls])


def _join(document: dict) -> tuple[str, dict]:
    block = next(b for b in document["scopes"]["ROOT"]["logic_blocks"] if b["logic_type"] == "join")
    return block["logic_block_id"], block["join_relation_detail"]


def _read_claim(sql: str):
    document = _document(sql)
    return card_read_claim(document, *_join(document), _cards(PRODUCER))


def _risk(sql: str, producer: str = PRODUCER) -> dict:
    cards = _cards(producer, sql)
    profile = apply_table_cards(build_semantic_profile(_document(sql), table_cards=cards), cards)
    (risk,) = profile["output_shape"]["fan_out_risks"]
    return risk


@pytest.mark.parametrize("on, left_free", [
    ("b.id = d.id AND d.dt = '1'", ("src",)),             # 4b: the ON clause pins dt
    ("b.id = d.id AND '1' = d.dt", ("src",)),             # either side
    ("b.id = d.id AND d.dt = '${p}'", ("src",)),          # a scheduler parameter is one value
    ("b.id = d.id AND d.dt = b.dt", ("src",)),            # 4a: aligned as a join key
    # guards: a left-side column, a range, an OR, nothing at all pin nothing on d
    ("b.id = d.id AND b.dt = '1'", ("dt", "src")),
    ("b.id = d.id AND d.dt > '1'", ("dt", "src")),
    ("b.id = d.id AND (d.dt = '1' OR d.dt = '2')", ("dt", "src")),
    ("b.id = d.id", ("dt", "src")),
])
def test_only_the_partition_columns_the_join_leaves_free_are_conditions(on, left_free) -> None:
    claim = _read_claim(READ + f"demo_dwd.t_dim d ON {on}")
    assert claim.status == "conditional"
    assert claim.conditions == (("partition_columns_pinned", left_free),)


def test_a_where_pin_is_not_listed_as_unaligned() -> None:
    """4a: the WHERE pins dt, so the condition left is src alone."""
    claim = _read_claim(READ + "demo_dwd.t_dim d ON b.id = d.id WHERE d.dt = '1'")
    assert claim.conditions == (("partition_columns_pinned", ("src",)),)


def test_every_partition_column_pinned_in_the_on_clause_proves_the_read() -> None:
    claim = _read_claim(READ + "demo_dwd.t_dim d ON b.id = d.id AND d.dt = '1' AND d.src = 'a'")
    assert claim.status == "proven" and claim.rule == "R-READ-PIN"


def test_an_unaliased_right_table_is_pinned_through_its_own_name() -> None:
    claim = _read_claim(
        "INSERT INTO demo_dwd.t_out SELECT b.id, t_dim.v FROM demo_ods.t_base b "
        "LEFT JOIN demo_dwd.t_dim ON b.id = t_dim.id AND t_dim.dt = '1'")
    assert claim.conditions == (("partition_columns_pinned", ("src",)),)


def test_the_reason_names_only_the_column_left_free() -> None:
    reason = _risk(READ + "(SELECT id, v FROM demo_dwd.t_dim WHERE dt = '1') d ON b.id = d.id")["reason"]
    assert "没有按分区列 src 对齐" in reason and "dt" not in reason


@pytest.mark.parametrize("sql", [
    # A self-join: t_dim.dt is the LEFT copy's partition; d reads every partition.
    "INSERT INTO demo_dwd.t_out SELECT t_dim.id, d.v FROM demo_dwd.t_dim "
    "LEFT JOIN demo_dwd.t_dim d ON t_dim.id = d.id AND t_dim.dt = '1' AND t_dim.src = 'a'",
    # A left alias spelled like the right table's name.
    "INSERT INTO demo_dwd.t_out SELECT t_dim.id, d.v FROM demo_ods.t_base t_dim "
    "LEFT JOIN demo_dwd.t_dim d ON t_dim.id = d.id AND t_dim.dt = '1' AND d.src = 'a'",
    # A subquery that renames a value column to the partition column's name.
    READ + "(SELECT id, v AS dt, src FROM demo_dwd.t_dim) d ON b.id = d.id AND b.b = d.src AND d.dt = '1'",
    # ... or another partition column to it.
    READ + "(SELECT id, v, src AS dt FROM demo_dwd.t_dim WHERE src = 'a') d ON b.id = d.id AND d.dt = '1'",
])
def test_a_pin_on_anything_but_the_right_tables_own_column_proves_nothing(sql) -> None:
    producer = PRODUCER_DT if "b.b = d.src" in sql else PRODUCER
    risk = _risk(sql, producer)
    assert risk["status"] == "unknown"
    assert "没有按分区列 dt" in risk["reason"]


def test_an_on_pin_on_a_column_the_subquery_passes_through_holds() -> None:
    """The nearest shape the guards above must not catch: dt reaches the table unchanged."""
    risk = _risk(READ + "(SELECT id, v, dt FROM demo_dwd.t_dim WHERE src = 'a') d ON b.id = d.id AND d.dt = '1'")
    assert risk["status"] == "safe"


def test_an_on_pin_counts_only_when_the_contract_binds_the_column_to_the_right_side() -> None:
    """review-v2 minor 2: the binding, not the text, decides whose column it is. No SQL
    found reaches a conjunct spelled with the right alias yet bound elsewhere (the alias
    check already keeps the shapes above out), so this holds the rule on the contract's
    own shape: the same conjunct, bound to the right input or to another scope."""
    from scope_lineage.render.semantic_profile import _on_clause_pins

    def detail(scope: str) -> dict:
        return {"right_alias": "d", "condition_filters": [{
            "expression": "`d`.`dt` = '1'",
            "fields": [{"scope": scope, "column": "dt", "qualifier": "d"}],
        }]}

    assert _on_clause_pins({}, detail("demo_dwd.t_dim"), "demo_dwd.t_dim") == ["dt"]
    assert _on_clause_pins({}, detail("demo_ods.t_base"), "demo_dwd.t_dim") == []
