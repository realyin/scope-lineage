"""A construct that makes one row many is a ``row_expansion`` block, and every reader stops on it.

A SELECT-list generator (``explode``, ``posexplode … AS (p, w)``, ``inline``, ``stack``,
``json_tuple``, ``variant_explode`` …), a ``TRANSFORM … USING`` script and an UNPIVOT on a
FROM / JOIN relation all turn one input row into several. The scope layer always knew
them (it names their output columns) but the contract emitted no block, so the profile
could not see that the layer adds rows: a key proven below it -- a GROUP BY, a
``row_number() = 1`` -- was carried up through it, and a JOIN onto it, or the statement's
own key, was called proven.

The contract now emits one ``row_expansion`` block per construct (``subtype`` = the
function name, ``transform`` or ``unpivot``). Every reader of "this layer adds rows" reads
that block: the single-input chain stops on it, the grain walk is blocked by it, a scope
that groups and then expands in its SELECT list is not keyed by its GROUP BY, ROOT's
GROUP BY / ``rn = 1`` does not survive a SELECT-list expansion above it, and a ranking
below ROOT does not survive an UNPIVOT on ROOT. An UNPIVOT expands the FROM item, so a
GROUP BY or a window of the same layer still proves its key.

A function the tool cannot name (a custom table function) is not known to add rows: that
gap is locked here on purpose. Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets

SCHEMA = {
    "demo_ods.t_a": ["k1", "k2", "v", "dt"],
    "demo_ods.t_b": ["k1", "k2", "m", "act", "arr", "dt"],
    "demo_ods.t_c": ["k1", "x", "dt"],
    "demo_dwd.t_out": ["k1", "k2", "w", "dt"],
}

HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20260101')\n"
# One row per (k1, k2): the GROUP BY a right side or ROOT is read from.
GROUPED = (
    "SELECT k1, k2, max(m) AS mx, min(m) AS mn, collect_list(m) AS arr"
    " FROM demo_ods.t_b GROUP BY k1, k2"
)
# One row per (k1, k2) once a scope above keeps rn = 1.
RANKED = (
    "SELECT k1, k2, m AS mx, m AS mn, arr,"
    " row_number() OVER (PARTITION BY k1, k2 ORDER BY m) AS rn FROM demo_ods.t_b"
)


def _right(middle: str, low: str = GROUPED) -> str:
    """A LEFT JOIN on both keys onto ``middle``, which reads ``low`` as ``{low}``."""
    return HEAD + (
        "SELECT t1.k1, t1.k2, r.w FROM (SELECT k1, k2 FROM demo_ods.t_a) t1\n"
        f"LEFT JOIN ({middle.format(low=low)}) r ON t1.k1 = r.k1 AND t1.k2 = r.k2"
    )


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "t0", schema=SCHEMA))


def _pack(sql: str) -> dict:
    (packet,) = build_packets([(_document(sql), None)])
    return packet


def _verdicts(sql: str) -> list[tuple[str, str]]:
    return [
        (rule["fan_out"]["status"], rule["fan_out"]["path"])
        for rule in _pack(sql)["lineage"]["rules"]
        if rule["kind"] == "join"
    ]


def _reasons(sql: str) -> list[str]:
    return [
        rule["fan_out"]["reason"]
        for rule in _pack(sql)["lineage"]["rules"]
        if rule["kind"] == "join"
    ]


def _keys(sql: str) -> tuple[str, list[str]]:
    (entry,) = _pack(sql)["lineage"]["keys"]
    return entry["key_confidence"], entry["candidate_keys"]


def _expansions(sql: str) -> list[str]:
    return [
        str(block.get("subtype"))
        for scope in _document(sql)["scopes"].values()
        for block in scope.get("logic_blocks") or []
        if block["logic_type"] == "row_expansion"
    ]


# ------------------------------------------------------------------ the contract


@pytest.mark.parametrize(
    "middle,subtype",
    [
        ("SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({low}) a", "explode"),
        ("SELECT a.k1, a.k2, explode_outer(a.arr) AS w FROM ({low}) a", "explode_outer"),
        ("SELECT a.k1, a.k2, posexplode(a.arr) FROM ({low}) a", "posexplode"),
        ("SELECT a.k1, a.k2, posexplode(a.arr) AS (p, w) FROM ({low}) a", "posexplode"),
        ("SELECT a.k1, a.k2, inline(array(struct(a.mx AS w))) FROM ({low}) a", "inline"),
        ("SELECT a.k1, a.k2, inline_outer(array(struct(a.mx AS w))) FROM ({low}) a", "inline_outer"),
        ("SELECT a.k1, a.k2, stack(2, a.mx, a.mx) AS w FROM ({low}) a", "stack"),
        ("SELECT a.k1, a.k2, json_tuple(a.mx, 'x', 'y') FROM ({low}) a", "json_tuple"),
        ("SELECT a.k1, a.k2, variant_explode(a.mx) FROM ({low}) a", "variant_explode"),
        ("SELECT k1, k2, w FROM ({low}) a UNPIVOT (w FOR n IN (mx, mn))", "unpivot"),
        ("SELECT TRANSFORM(a.k1, a.k2, a.mx) USING 'cat' AS (k1, k2, w) FROM ({low}) a", "transform"),
    ],
)
def test_the_contract_emits_one_row_expansion_block_per_construct(middle, subtype):
    assert _expansions(_right(middle)) == [subtype]


@pytest.mark.parametrize(
    "middle",
    [
        "SELECT a.k1, a.k2, e.w FROM ({low}) a LATERAL VIEW explode(a.arr) e AS w",
        "SELECT a.k1, a.k2, a.mx AS w FROM ({low}) a",
        "SELECT a.k1, a.k2, sequence(1, 3) AS w FROM ({low}) a",
    ],
    ids=["lateral-view-keeps-its-own-block", "plain-projection", "array-valued-call"],
)
def test_no_row_expansion_block_where_no_select_item_expands(middle):
    assert _expansions(_right(middle)) == []


# ------------------------------------------------------------------ JOIN fan-out

# Each right side reads a GROUP BY (or rn = 1) on both join keys, then expands the rows.
EXPANDING_RIGHT_SIDES = {
    "explode": ("SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({low}) a", GROUPED),
    "explode_outer": ("SELECT a.k1, a.k2, explode_outer(a.arr) AS w FROM ({low}) a", GROUPED),
    "posexplode-no-alias": ("SELECT a.k1, a.k2, posexplode(a.arr) FROM ({low}) a", GROUPED),
    "posexplode-two-aliases": ("SELECT a.k1, a.k2, posexplode(a.arr) AS (p, w) FROM ({low}) a", GROUPED),
    "posexplode_outer": ("SELECT a.k1, a.k2, posexplode_outer(a.arr) AS (p, w) FROM ({low}) a", GROUPED),
    "inline": ("SELECT a.k1, a.k2, inline(array(struct(a.mx AS w))) FROM ({low}) a", GROUPED),
    "inline_outer": ("SELECT a.k1, a.k2, inline_outer(array(struct(a.mx AS w))) FROM ({low}) a", GROUPED),
    "stack": ("SELECT a.k1, a.k2, stack(2, a.mx, a.mx) AS w FROM ({low}) a", GROUPED),
    "json_tuple": ("SELECT a.k1, a.k2, json_tuple(a.mx, 'x', 'y') FROM ({low}) a", GROUPED),
    "variant_explode": ("SELECT a.k1, a.k2, variant_explode(a.mx) FROM ({low}) a", GROUPED),
    "variant_explode_outer": ("SELECT a.k1, a.k2, variant_explode_outer(a.mx) FROM ({low}) a", GROUPED),
    "explode-two-levels-up": (
        "SELECT b.k1, b.k2, b.w FROM (SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({low}) a) b",
        GROUPED,
    ),
    "unpivot": ("SELECT k1, k2, w FROM ({low}) a UNPIVOT (w FOR n IN (mx, mn))", GROUPED),
    "unpivot-in-a-subquery": (
        "SELECT u.k1, u.k2, u.w FROM (SELECT * FROM ({low}) a UNPIVOT (w FOR n IN (mx, mn))) u",
        GROUPED,
    ),
    "rank-then-unpivot": ("SELECT k1, k2, w FROM ({low}) a UNPIVOT (w FOR n IN (mx, mn)) WHERE rn = 1", RANKED),
    "rank-then-explode": ("SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({low}) a WHERE a.rn = 1", RANKED),
    "rank-then-posexplode": (
        "SELECT a.k1, a.k2, posexplode(a.arr) AS (p, w) FROM ({low}) a WHERE a.rn = 1",
        RANKED,
    ),
    "rank-then-inline": (
        "SELECT a.k1, a.k2, inline(array(struct(a.k1 AS w))) FROM ({low}) a WHERE a.rn = 1",
        RANKED,
    ),
    "group-then-explode-in-one-layer": (
        "SELECT k1, k2, explode(collect_list(m)) AS w FROM demo_ods.t_b GROUP BY k1, k2",
        GROUPED,
    ),
}


@pytest.mark.parametrize("name", sorted(EXPANDING_RIGHT_SIDES))
def test_a_right_side_that_expands_rows_is_not_proven_unique(name):
    middle, low = EXPANDING_RIGHT_SIDES[name]
    assert _verdicts(_right(middle, low)) == [("risk", "grain")]


def test_a_right_side_that_groups_then_explodes_says_which_function_expands():
    sql = _right("SELECT k1, k2, explode(collect_list(m)) AS w FROM demo_ods.t_b GROUP BY k1, k2")
    assert _reasons(sql) == ["右侧 subq:r 含 explode（一行展开为多行），按连接键唯一未证"]


def test_an_unpivot_right_side_says_the_unpivot_stopped_the_proof():
    sql = _right("SELECT k1, k2, w FROM ({low}) a UNPIVOT (w FOR n IN (mx, mn))")
    (reason,) = _reasons(sql)
    assert reason == "右侧未被证明按连接键唯一：subq:r 含 unpivot（一行展开为多行）"


def test_a_group_by_after_an_unpivot_in_one_layer_still_proves_the_right_side():
    # UNPIVOT expands the FROM item; the GROUP BY of the same layer collapses it again.
    sql = _right(
        "SELECT k1, k2, max(w) AS w FROM demo_ods.t_b UNPIVOT (w FOR n IN (m, act)) GROUP BY k1, k2"
    )
    assert _verdicts(sql) == [("safe", "grain")]


def test_known_gap_an_unregistered_table_function_is_not_recognised():
    # Residual, locked on purpose: a function the tool cannot name is not known to add
    # rows, so the GROUP BY below it is carried up as if it were a plain projection.
    sql = _right("SELECT a.k1, a.k2, my_split_rows(a.mx) AS w FROM ({low}) a")
    assert _verdicts(sql) == [("safe", "grain")]


def test_known_gap_a_map_or_reduce_script_is_not_parsed_and_stays_unproven():
    # MAP / REDUCE are TRANSFORM's other spellings. They do not parse to a scope today, so
    # the right side is undecided -- conservative, not recognised. If the parser learns
    # them this must become a row_expansion like TRANSFORM, never a safe verdict.
    for verb in ("MAP", "REDUCE"):
        sql = _right(f"{verb} a.k1, a.k2, a.mx USING 'cat' AS (k1, k2, w) FROM ({{low}}) a")
        assert all(status != "safe" for status, _ in _verdicts(sql))


# ------------------------------------------------------------------ the statement's own key

KEY_LOST = {
    "explode-over-a-group-by": f"SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({GROUPED}) a",
    "unpivot-over-a-group-by": f"SELECT k1, k2, w FROM ({GROUPED}) a UNPIVOT (w FOR n IN (mx, mn))",
    "explode-over-rn-1": f"SELECT a.k1, a.k2, explode(a.arr) AS w FROM ({RANKED}) a WHERE a.rn = 1",
    "group-then-explode-in-one-layer": (
        "SELECT k1, k2, explode(collect_list(m)) AS w FROM demo_ods.t_b GROUP BY k1, k2"
    ),
    # The rank is computed below ROOT; ROOT's UNPIVOT turns each rn = 1 row into two
    # before ROOT's WHERE keeps them both.
    "root-unpivot-over-a-lower-rank": (
        f"SELECT k1, k2, w FROM ({RANKED}) a UNPIVOT (w FOR n IN (mx, mn)) WHERE rn = 1"
    ),
}


@pytest.mark.parametrize("name", sorted(KEY_LOST))
def test_rows_expanded_above_a_key_do_not_keep_it_proven(name):
    confidence, keys = _keys(HEAD + KEY_LOST[name])
    assert confidence != "proven" and keys == []


def test_a_transform_script_over_a_group_by_does_not_keep_its_key():
    low = "SELECT k1, k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, k2"
    sql = HEAD + f"SELECT TRANSFORM(a.k1, a.k2, a.mx) USING 'cat' AS (k1, k2, w) FROM ({low}) a"
    assert _keys(sql)[0] not in ("proven", "proven_unexposed")


def test_a_group_by_after_an_unpivot_in_one_layer_keeps_its_key():
    sql = HEAD + "SELECT k1, k2, max(w) AS w FROM demo_ods.t_b UNPIVOT (w FOR n IN (m, act)) GROUP BY k1, k2"
    assert _keys(sql) == ("proven", ["k1", "k2"])


def test_a_rank_qualified_after_an_unpivot_on_root_keeps_its_key():
    # The ranking is computed on ROOT after the UNPIVOT, so it numbers the expanded rows.
    sql = HEAD + (
        "SELECT k1, k2, w FROM demo_ods.t_b UNPIVOT (w FOR n IN (m, act))"
        " QUALIFY row_number() OVER (PARTITION BY k1, k2 ORDER BY w) = 1"
    )
    assert _keys(sql) == ("proven", ["k1", "k2"])


def test_a_plain_projection_over_a_group_by_keeps_its_key():
    sql = HEAD + f"SELECT a.k1, a.k2, a.mx AS w FROM ({GROUPED}) a"
    assert _keys(sql) == ("proven", ["k1", "k2"])


def test_known_gap_an_unregistered_table_function_over_a_group_by_keeps_the_key():
    sql = HEAD + f"SELECT a.k1, a.k2, my_split_rows(a.mx) AS w FROM ({GROUPED}) a"
    assert _keys(sql) == ("proven", ["k1", "k2"])
