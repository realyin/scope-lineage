"""h3-subq (trial): a WHERE on a subquery / CTE alias names the table its column passes through.

A filter conjunct is resolved when its logic block is built, before the scopes it reads have
outputs; a reference through a derived alias used to pierce to nothing. Only an exact
pass-through (DIRECT, one source, down to a physical table -- the rule mapping.md already
uses) is followed. All names are synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets

SCHEMA = {
    "demo_ods.t_src": ["k", "v", "w", "d", "dt"],
    "demo_dwd.t_out": ["k", "dt"],
}

PHYSICAL = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') SELECT h.k FROM demo_ods.t_src h WHERE h.dt = '20260101' AND h.v > 0"
SUBQUERY = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') SELECT h.k FROM (SELECT k, v FROM demo_ods.t_src WHERE dt = '20260101') h WHERE h.v > 0"
CTE = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') WITH h AS (SELECT k, v FROM demo_ods.t_src WHERE dt = '20260101') SELECT h.k FROM h WHERE h.v > 0"
RANKED = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') SELECT h.k FROM "
          "(SELECT k, ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) AS rn FROM demo_ods.t_src WHERE dt = '20260101') h "
          "WHERE h.rn = 1")
COMPUTED = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') SELECT h.k FROM "
            "(SELECT k, COALESCE(w, '') AS w2 FROM demo_ods.t_src WHERE dt = '20260101') h WHERE h.w2 <> 'Y'")


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))


def _packet(sql: str) -> dict:
    (packet,) = build_packets([(_document(sql), None)])
    return packet


def _outer_conjunct(document: dict, text: str) -> dict:
    statement = next(iter(document["statement_lineage"].values())) if "statement_lineage" in document else document
    for block in statement["scopes"]["ROOT"].get("logic_blocks") or []:
        for conjunct in (block.get("filter_predicate_detail") or {}).get("conjuncts") or []:
            if text in conjunct["expression"].replace("`", ""):
                return conjunct
    raise AssertionError(text)


def _rule(packet: dict, text: str) -> dict:
    (rule,) = [r for r in packet["lineage"]["rules"]
               if r["kind"] == "filter" and text in r["expression"].replace("`", "")]
    return rule


def _usages(packet: dict, column: str) -> list[str]:
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    (found,) = [c for c in entry["columns"] if c["name"] == column]
    return list(found.get("usages") or [])


def test_a_filter_on_a_subquery_alias_resolves_to_the_table() -> None:
    resolution = _outer_conjunct(_document(SUBQUERY), "h.v > 0")["expression_resolution"]

    assert resolution["physical_source_fields"] == [{"table": "demo_ods.t_src", "field": "v"}]
    assert not any(r.startswith("alias_not_bound_to_input_source") for r in resolution["missing_reasons"])


def test_the_subquery_and_cte_forms_pack_like_the_physical_form() -> None:
    physical = _rule(_packet(PHYSICAL), "h.v > 0")
    for sql in (SUBQUERY, CTE):
        rule = _rule(_packet(sql), "h.v > 0")
        assert rule["tables"] == physical["tables"] == ["demo_ods.t_src"]
        assert rule["columns"] == physical["columns"]
        assert _usages(_packet(sql), "v") == ["filter"]


def test_a_rank_or_a_computed_column_is_not_pierced() -> None:
    # Guards: the nearest cases that satisfy "a filter on a derived alias" but whose column is
    # not the table's value -- a ranking, an expression. They keep no table, as before.
    for sql, text, column in ((RANKED, "h.rn = 1", "d"), (COMPUTED, "h.w2 <> 'Y'", "w")):
        packet = _packet(sql)
        assert _rule(packet, text)["tables"] == []
        assert "filter" not in _usages(packet, column)
        (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
        assert entry["date_filters"] == []


_HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "


@pytest.mark.parametrize("inner", [
    "SELECT k, dt, LAG(v) OVER (PARTITION BY k ORDER BY dt) AS pv FROM demo_ods.t_src",
    "SELECT k, dt, MAX(v) OVER (PARTITION BY k) AS mv FROM demo_ods.t_src",
    "SELECT k, dt FROM demo_ods.t_src LIMIT 10",
    "SELECT k, dt FROM demo_ods.t_src TABLESAMPLE (10 PERCENT)",
])
def test_a_pass_through_above_a_layer_that_reads_other_rows_is_not_the_tables_filter(inner) -> None:
    """``dt`` is handed up unchanged, but the layer computed over (or picked among) rows of
    every day before the outer filter kept one: the statement reads all partitions."""
    sql = _HEAD + f"SELECT h.k FROM ({inner}) h WHERE h.dt = '20260101'"
    packet = _packet(sql)
    assert _rule(packet, "h.dt = '20260101'")["tables"] == []
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    assert entry["partition_read"] == "none" and not entry.get("partition_filters")


def test_the_same_pass_through_above_a_plain_layer_is_the_tables_filter() -> None:
    packet = _packet(_HEAD + "SELECT h.k FROM (SELECT k, dt FROM demo_ods.t_src ORDER BY k) h WHERE h.dt = '20260101'")
    assert _rule(packet, "h.dt = '20260101'")["tables"] == ["demo_ods.t_src"]
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    assert entry["partition_read"] == "equality"


# review-v2 I1 / I2: whose filter a condition is (stops at a ranking / LIMIT layer) is one
# question; whether it reads a table's column (it does, through the ranking) is another.
_STATE_SCHEMA = {"demo_ods.t_src": ["k", "status", "d", "dt"], "demo_dwd.t_out": ["k", "dt"]}
_RANKED_STATUS = (_HEAD + "SELECT h.k FROM (SELECT k, status, ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) AS rn "
                  "FROM demo_ods.t_src WHERE dt = '20260101') h WHERE h.rn = 1 AND h.status = 0")
_PLAIN_STATUS = (_HEAD + "SELECT h.k FROM (SELECT k, status FROM demo_ods.t_src WHERE dt = '20260101') h "
                 "WHERE h.status = 0")
_NO_STATUS = (_HEAD + "SELECT h.k FROM (SELECT k, status, ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) AS rn "
              "FROM demo_ods.t_src WHERE dt = '20260101') h WHERE h.rn = 1")


def _state_packet(sql: str) -> dict:
    (packet,) = build_packets([(to_lineage_dict(parse_scope_lineage(sql, "t", schema=_STATE_SCHEMA)), None)])
    return packet


def _state_usages(packet: dict) -> list[str]:
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    (found,) = [c for c in entry["columns"] if c["name"] == "status"]
    return list(found.get("usages") or [])


def _state_leads(packet: dict) -> list[dict]:
    return [f for f in packet["lineage"].get("findings") or [] if f["kind"] == "state_column_unfiltered"]


def test_a_column_filtered_after_a_ranking_is_read_but_the_condition_is_not_the_tables_filter() -> None:
    packet = _state_packet(_RANKED_STATUS)
    rule = _rule(packet, "h.status = 0")
    assert rule["tables"] == [] and rule["columns"] == []
    assert rule["columns_after_row_selection"] == ["demo_ods.t_src.status"]
    assert _state_usages(packet) == ["filter"]
    assert _state_leads(packet) == []
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_src"]
    assert not any("status" in f for f in entry.get("partition_filters") or [])


def test_the_state_lead_still_asks_when_no_condition_reads_the_column() -> None:
    # Guard: the nearest case the change must not swallow -- the ranking is there, the
    # state column is not filtered at all.
    packet = _state_packet(_NO_STATUS)
    assert _state_usages(packet) == []
    assert len(_state_leads(packet)) == 1


def test_a_plain_pass_through_has_no_after_ranking_columns() -> None:
    rule = _rule(_state_packet(_PLAIN_STATUS), "h.status = 0")
    assert rule["tables"] == ["demo_ods.t_src"]
    assert "columns_after_row_selection" not in rule


@pytest.mark.parametrize("sql, owned", [(_RANKED_STATUS, False), (_PLAIN_STATUS, True)])
def test_mapping_md_and_the_packet_give_the_condition_one_owner(sql, owned) -> None:
    from scope_lineage.render.mapping_markdown import _source_table_filters

    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=_STATE_SCHEMA))
    per_table, leftovers = _source_table_filters(document, ["demo_ods.t_src"])
    in_mapping = any("status" in e["expression"] for e in per_table.get("demo_ods.t_src") or [])
    rule = _rule(_state_packet(sql), "h.status = 0")
    assert in_mapping is owned
    assert ("demo_ods.t_src" in rule["tables"]) is owned
    if not owned:
        (left,) = [e for e in leftovers if "status" in e["expression"]]
        assert any("选行层之后" in note for note in left["notes"])


def test_a_join_on_condition_above_a_ranking_is_still_listed_under_the_table_known_limitation() -> None:
    """review-v3 minor 1, pinned as it is: the stop at a row-selecting layer covers WHERE
    only. A JOIN ON condition on a ranked subquery's pass-through column is still listed
    under the physical table in mapping.md (as on 3904d6b2), while the packet does not read
    it as a partition read of that table -- a known inconsistency (plan-v3 §7), not a
    choice. Change both sides together if it is ever taken up."""
    from scope_lineage.render.mapping_markdown import _source_table_filters

    schema = {**_STATE_SCHEMA, "demo_ods.t_dim": ["k", "dt"]}
    sql = (_HEAD + "SELECT b.k FROM demo_ods.t_dim b JOIN (SELECT k, dt, ROW_NUMBER() OVER "
           "(PARTITION BY k ORDER BY d DESC) AS rn FROM demo_ods.t_src) h "
           "ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101' AND h.rn = 1")
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=schema))
    per_table, _ = _source_table_filters(document, ["demo_ods.t_src", "demo_ods.t_dim"])
    assert any("h`.`dt` = '20260101'" in e["expression"] and any("JOIN ON" in n for n in e["notes"])
               for e in per_table.get("demo_ods.t_src") or [])
    meta = {table: {"columns": [{"name": n, "type": "string"} for n in columns],
                    "partitioned": True, "partition_columns": ["dt"]} for table, columns in schema.items()}
    (packet,) = build_packets([(document, None)], metadata=meta.get)
    reads = {i["table"]: i["partition_read"] for i in packet["inputs"]}
    assert reads == {"demo_ods.t_src": "none", "demo_ods.t_dim": "equality"}
