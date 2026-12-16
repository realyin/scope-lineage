"""Which rows of a FULL JOIN the WHERE of its own scope keeps.

A FULL JOIN keeps three kinds of row: matched on the left only, on the right only, and on
both. A WHERE of the same scope can drop or keep a whole kind (``c.k IS NULL`` keeps the
left-only rows and drops the matched ones). The packet states each kind's fate on the
JOIN's rule and renders it in the 说明 column; a FULL JOIN with no WHERE, or with one
that decides no kind, says nothing. Each side must be one input: when a side is itself
the result of a join, a NULL key may mean "that input did not match", not "the value is
NULL", and nothing is said. "Kept" means passing the WHERE, not HAVING or a later
statement. Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.render.semantic_text import JOIN_NULL_SEMANTICS
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {
    "demo_dwt.t_snap": ["k", "v", "hd", "dt"],
    "demo_dwt.t_d": ["k", "x", "dt"],
    "demo_dwd.t_diff": ["k", "v", "dt"],
}

DIFF = """insert overwrite table demo_dwd.t_diff partition (dt)
select h.k, h.v, '20260102' as dt
from (select * from demo_dwt.t_snap where dt = '20260101') h
full outer join (select * from demo_dwt.t_snap where dt = '20260102') c
on h.k = c.k
where (c.k is null) or (h.k is not null and c.k is not null and h.hd <> c.hd)"""

MERGE = """insert overwrite table demo_dwd.t_diff partition (dt)
select coalesce(h.k, c.k) as k, coalesce(c.v, h.v) as v, '20260102' as dt
from (select * from demo_dwt.t_snap where dt = '20260101') h
full outer join (select * from demo_dwt.t_snap where dt = '20260102') c
on h.k = c.k"""


H = "(select * from demo_dwt.t_snap where dt = '20260101') h"
C = "(select * from demo_dwt.t_snap where dt = '20260102') c"
HEAD = "insert overwrite table demo_dwd.t_diff partition (dt)\n"


def _pack(sql: str) -> dict:
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))
    (packet,) = build_packets([(document, None)])
    return packet


def _join(packet: dict) -> dict:
    (rule,) = [rule for rule in packet["lineage"]["rules"] if rule["kind"] == "join"]
    return rule


def test_a_diff_where_keeps_left_only_drops_right_only_and_tests_matched() -> None:
    packet = _pack(DIFF)
    branches = _join(packet)["outer_branches"]
    (where,) = [rule["id"] for rule in packet["lineage"]["rules"]
                if rule["kind"] == "filter" and not rule["partition_filter"]]
    assert branches["left_aliases"] == ["h"] and branches["right_aliases"] == ["c"]
    assert branches["left_only"] == "kept"
    assert branches["right_only"] == "dropped"
    assert branches["null_key_kept"] == ["right_only"]
    assert branches["matched"] == "conditional"
    assert branches["decided_by"] == [where]


def test_the_note_names_each_kind_of_row() -> None:
    packet = _pack(DIFF)
    rule = _join(packet)
    row = next(line for line in render_packet_markdown(packet).splitlines()
               if line.startswith(f"| {rule['id']} |"))
    assert "只在 h 侧有的行保留" in row
    assert "只在 c 侧有的行丢弃（c 侧连接键为空的行除外）" in row
    assert "两侧都有的行按条件取舍" in row


def test_a_where_that_only_matches_keeps_matched_rows_only() -> None:
    packet = _pack(DIFF.replace(
        "where (c.k is null) or (h.k is not null and c.k is not null and h.hd <> c.hd)",
        "where h.k is not null and c.k is not null"))
    branches = _join(packet)["outer_branches"]
    assert (branches["left_only"], branches["right_only"], branches["matched"]) == (
        "dropped", "dropped", "kept")


def test_a_full_join_without_where_says_nothing() -> None:
    """Guard: the merge form keeps all three kinds, which the join type already says."""
    packet = _pack(MERGE)
    rule = _join(packet)
    assert "outer_branches" not in rule
    row = next(line for line in render_packet_markdown(packet).splitlines()
               if line.startswith(f"| {rule['id']} |"))
    assert "侧有的行" not in row


def test_a_where_that_decides_no_kind_says_nothing() -> None:
    """Guard: a WHERE on a column of one side that is not a null test decides no kind whole."""
    packet = _pack(DIFF.replace(
        "where (c.k is null) or (h.k is not null and c.k is not null and h.hd <> c.hd)",
        "where coalesce(h.v, c.v) > 0"))
    assert "outer_branches" not in _join(packet)


def test_a_left_join_anti_filter_is_not_annotated() -> None:
    """Guard: only FULL JOINs are read; a LEFT JOIN's anti-filter keeps its existing notes."""
    packet = _pack(DIFF.replace("full outer join", "left join"))
    assert "outer_branches" not in _join(packet)


# Shapes where a looser reading published a verdict SQLite contradicts.

def test_an_input_joined_after_the_full_join_leaves_the_sides_unproven() -> None:
    """Read with d on the left, the c-only rows would be "kept"; those with a d match are not."""
    packet = _pack(HEAD + f"select c.k, c.v, '20260102' as dt from {H} full outer join {C} "
                   "on h.k = c.k left join demo_dwt.t_d d on d.k = c.k where d.k is null")
    full = next(rule for rule in packet["lineage"]["rules"] if rule.get("join_type") == "FULL_OUTER")
    assert "outer_branches" not in full


def test_a_later_join_on_coalesce_leaves_the_sides_unproven() -> None:
    """Read loosely, the c-only rows would be "dropped"; those with a d match are kept."""
    packet = _pack(HEAD + f"select c.k, c.v, '20260102' as dt from {H} full outer join {C} "
                   "on h.k = c.k left join demo_dwt.t_d d on d.k = coalesce(h.k, c.k) "
                   "where d.k is not null")
    full = next(rule for rule in packet["lineage"]["rules"] if rule.get("join_type") == "FULL_OUTER")
    assert "outer_branches" not in full


def test_a_wrapped_key_proves_nothing_about_matched_rows() -> None:
    """With nvl keys two NULL keys match and survive: matched rows are not all dropped."""
    packet = _pack(HEAD + f"select h.k, h.v, '20260102' as dt from {H} full outer join {C} "
                   "on nvl(h.k, '') = nvl(c.k, '') where c.k is null")
    branches = _join(packet)["outer_branches"]
    assert branches["left_only"] == "kept"
    assert branches["right_only"] == "conditional"
    assert branches["matched"] == "conditional"
    assert "null_key_kept" not in branches


def _full(packet: dict) -> dict:
    return next(rule for rule in packet["lineage"]["rules"] if rule.get("join_type") == "FULL_OUTER")


def test_an_earlier_outer_join_on_the_left_leaves_the_sides_unproven() -> None:
    """h LEFT JOIN d, then FULL JOIN c on d.k: an h row without a d match has d.k NULL, so
    "the left-only rows are dropped (NULL key excepted)" is wrong for most of them. The
    left side is a join result: nothing is said."""
    packet = _pack(HEAD + f"select c.k, c.v, '20260102' as dt from {H} left join "
                   "demo_dwt.t_d d on h.k = d.k full outer join "
                   f"{C} on d.k = c.k where d.k is null")
    assert "outer_branches" not in _full(packet)


def test_an_earlier_outer_join_with_not_null_leaves_the_sides_unproven() -> None:
    """The IS NOT NULL form: "left-only kept" would be said where most rows are dropped."""
    packet = _pack(HEAD + f"select c.k, c.v, '20260102' as dt from {H} left join "
                   "demo_dwt.t_d d on h.k = d.k full outer join "
                   f"{C} on d.k = c.k where d.k is not null")
    assert "outer_branches" not in _full(packet)


def test_an_earlier_join_of_any_kind_leaves_the_sides_unproven() -> None:
    """d RIGHT JOIN h, then FULL JOIN c: the left side is a join result even with the key
    on the input that is always there; one rule for every such side."""
    packet = _pack(HEAD + "select h.k, h.v, '20260102' as dt from demo_dwt.t_d d right join "
                   f"{H} on d.k = h.k full outer join {C} on h.k = c.k where d.k is null")
    assert "outer_branches" not in _full(packet)


def test_a_self_join_of_one_table_without_subqueries_says_nothing() -> None:
    """Guard: two inputs with the same source cannot be told apart in the contract."""
    packet = _pack(HEAD + "select h.k, h.v, '20260102' as dt from demo_dwt.t_snap h "
                   "full outer join demo_dwt.t_snap c on h.k = c.k where c.k is null")
    assert "outer_branches" not in _full(packet)


def test_an_unqualified_where_column_decides_nothing() -> None:
    """Guard: a column with no qualifier is read as unknown, whichever side owns it."""
    packet = _pack(HEAD + "select h.k, h.v, '20260102' as dt from demo_dwt.t_snap h "
                   "full outer join demo_dwt.t_d d on h.k = d.k where x is null")
    assert "outer_branches" not in _full(packet)


# The profile says one thing of the join, not two.

def _profile_statement(sql: str) -> dict:
    profile = build_semantic_profile(to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA)))
    return profile


def _find(node, predicate):
    if isinstance(node, dict):
        if predicate(node):
            yield node
        for value in node.values():
            yield from _find(value, predicate)
    elif isinstance(node, list):
        for value in node:
            yield from _find(value, predicate)


def test_the_profile_replaces_the_join_type_sentence_with_the_branches() -> None:
    profile = _profile_statement(DIFF)
    (rule,) = _find(profile, lambda n: n.get("kind") == "join_condition")
    assert rule["outer_branches"]["right_only"] == "dropped"
    assert rule["null_semantics"] != JOIN_NULL_SEMANTICS["FULL_OUTER"]
    assert "只在 c 侧有的行丢弃" in rule["null_semantics"]
    (action,) = _find(profile, lambda n: n.get("type") == "join" and "text" in n)
    assert JOIN_NULL_SEMANTICS["FULL_OUTER"] not in action["text"]
    assert rule["null_semantics"] in action["text"]


def test_the_profile_keeps_the_join_type_sentence_without_branches() -> None:
    """Guard: a FULL JOIN with no deciding WHERE still says what the join type does."""
    profile = _profile_statement(MERGE)
    (rule,) = _find(profile, lambda n: n.get("kind") == "join_condition")
    assert "outer_branches" not in rule
    assert rule["null_semantics"] == JOIN_NULL_SEMANTICS["FULL_OUTER"]
    (action,) = _find(profile, lambda n: n.get("type") == "join" and "text" in n)
    assert action["text"].endswith(JOIN_NULL_SEMANTICS["FULL_OUTER"])



# Which side a WHERE column belongs to is the contract's binding of it, not its qualifier
# as written: ``h.c.k`` is field ``k`` of the struct column ``c`` of ``h``, whatever the
# other side is called.

STRUCT = {**SCHEMA, "demo_dwt.t_s": ["k", "c", "v", "dt"]}


def _pack_struct(where: str) -> dict:
    sql = (HEAD + "select h.k, h.v, '2' as dt from demo_dwt.t_s h full outer join demo_dwt.t_d c "
           f"on h.k = c.k where {where}")
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=STRUCT))
    (packet,) = build_packets([(document, None)])
    return _full(packet).get("outer_branches")


def _verdicts(branches: dict | None):
    if branches is None:
        return None
    return branches["left_only"], branches["right_only"], branches["matched"], branches.get(
        "null_key_kept")


@pytest.mark.parametrize(("where", "said"), [
    # the c-only rows have h all NULL, so h.c.k is NULL there
    ("h.c.k is null", ("conditional", "kept", "conditional", None)),
    ("h.c.k is not null", ("conditional", "dropped", "conditional", None)),
    ("h.c.k = 1", ("conditional", "dropped", "conditional", None)),
], ids=["is-null", "is-not-null", "compared"])
def test_a_struct_field_of_the_left_named_like_the_right_alias_is_the_left_s(where, said) -> None:
    assert _verdicts(_pack_struct(where)) == said
