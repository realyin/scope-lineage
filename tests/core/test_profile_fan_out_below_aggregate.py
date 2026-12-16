"""JOINs under an aggregate get a verdict, and a GROUP BY below a projection proves the right side.

1. **Every aggregate's input subtree is judged (``path = anchor``).** The anchor list used
   to be derived from metrics -- the inputs of the aggregate a metric is anchored to, less
   that metric's own grain path -- so a JOIN on a metric's grain path below the aggregate,
   or under an aggregate no metric is anchored to (the first branch of a UNION of two
   aggregates), was never asked about and read "工具未判定". The list is now structural:
   the input subtree of every scope that aggregates, by the same predicate the stage's
   ``aggregate`` action is emitted by.
2. **A GROUP BY below the right side proves it unique.** ``(SELECT a.k1, a.k2 … FROM
   (… GROUP BY k1, k2) a) r`` is one row per ``(k1, k2)``: the proof now follows the
   single-input chain down to the grouping scope, as the ``row_number() = 1`` proof does,
   and lifts its keys up by bare-column projections only.
3. **A bare column with an inline comment is still a bare column.** ``a.k1 /* note */``
   was read as derived, so the key could not be lifted.
4. **Wording.** A verdict on the anchor path says the rows feed an aggregate without
   copying output rows; when the right side is not proven unique it says rows before the
   aggregate may repeat. The argument path keeps its sentence: there the JOIN feeds the
   aggregated measure itself.

Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage import build_semantic_profile
from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.render import semantic_profile
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {
    "demo_ods.t_a": ["k1", "k2", "v", "dt"],
    "demo_ods.t_b": ["k1", "k2", "m", "act", "arr", "dt"],
    "demo_ods.t_c": ["k1", "x", "dt"],
    "demo_dwd.t_out": ["k1", "k2", "w", "dt"],
    "demo_dwd.t_agg": ["k1", "s", "dt"],
}

AGG_HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_agg PARTITION (dt = '20260101')\n"
OUT_HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20260101')\n"

SINGLE_AGGREGATE = AGG_HEAD + """SELECT k1, sum(v) AS s FROM (
  SELECT t1.k1, t1.v + coalesce(t2.x, 0) AS v FROM demo_ods.t_a t1
  LEFT JOIN (SELECT k1, max(x) AS x FROM demo_ods.t_c GROUP BY k1) t2 ON t1.k1 = t2.k1
) a GROUP BY k1"""

# Two aggregating branches: a metric anchors to one of them only.
UNION_OF_AGGREGATES = AGG_HEAD + """SELECT k1, sum(v) AS s FROM (
  SELECT t1.k1, t1.v + coalesce(t2.x, 0) AS v FROM demo_ods.t_a t1
  LEFT JOIN (SELECT k1, max(x) AS x FROM demo_ods.t_c GROUP BY k1) t2 ON t1.k1 = t2.k1
) a GROUP BY k1
UNION ALL
SELECT k1, sum(v) AS s FROM (
  SELECT t1.k1, t1.v + coalesce(t3.x, 0) AS v FROM demo_ods.t_a t1
  LEFT JOIN (SELECT k1, max(x) AS x FROM demo_ods.t_c GROUP BY k1) t3 ON t1.k1 = t3.k1
  LEFT JOIN demo_ods.t_c t4 ON t1.k1 = t4.k1
) b GROUP BY k1"""

SEMI_UNDER_AGGREGATE = AGG_HEAD + (
    "SELECT k1, sum(v) AS s FROM (SELECT t1.k1, t1.v FROM demo_ods.t_a t1"
    " LEFT SEMI JOIN demo_ods.t_c t2 ON t1.k1 = t2.k1) a GROUP BY k1"
)


def _wrapped(on: str, low: str = "", key: str = "a.k1", comment: bool = True) -> str:
    """The right side projects from a scope that GROUP BYs both join keys."""
    low = low or "SELECT k1, k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, k2"
    first = " /* key one */" if comment else ""
    second = " /* key two */" if comment else ""
    return OUT_HEAD + f"""SELECT t1.k1, t1.k2, r.w
FROM (SELECT k1, k2 FROM demo_ods.t_a WHERE dt = '20260101') t1
LEFT JOIN (
  SELECT {key} AS k1{first}
        ,a.k2{second}
        ,split(a.mx, '@')[0] AS w
  FROM ({low}) a
) r ON {on}"""


BOTH_KEYS = "t1.k1 = r.k1 AND t1.k2 = r.k2"


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "t0", schema=SCHEMA))


def _pack(sql: str) -> dict:
    (packet,) = build_packets([(_document(sql), None)])
    return packet


def _joins(packet: dict) -> list[dict]:
    return [rule for rule in packet["lineage"]["rules"] if rule["kind"] == "join"]


def _verdicts(sql: str) -> list[tuple[str | None, str | None]]:
    return [
        ((rule.get("fan_out") or {}).get("status"), (rule.get("fan_out") or {}).get("path"))
        for rule in _joins(_pack(sql))
    ]


def _cell(packet: dict, rule_id: str) -> str:
    line = next(line for line in render_packet_markdown(packet).splitlines()
                if line.startswith(f"| {rule_id} |"))
    return line.split(" | ")[6]


# ------------------------------------------------------------------ 1. structural entry


def test_a_join_under_a_single_aggregate_gets_an_anchor_verdict():
    (join,) = _joins(_pack(SINGLE_AGGREGATE))
    assert join["fan_out"]["status"] == "safe" and join["fan_out"]["path"] == "anchor"
    assert "below_aggregate" not in join


def test_every_branch_of_a_union_of_aggregates_is_judged():
    assert _verdicts(UNION_OF_AGGREGATES) == [
        ("safe", "anchor"), ("safe", "anchor"), ("unknown", "anchor"),
    ]


def test_a_semi_join_under_an_aggregate_is_judged_like_any_other_join():
    # Locked as it is: a semi join adds no rows, yet the existing rule for a physical
    # right side without a card says unknown, and the anchor path now reaches it.
    packet = _pack(SEMI_UNDER_AGGREGATE)
    (join,) = _joins(packet)
    assert (join["fan_out"]["status"], join["fan_out"]["path"]) == ("unknown", "anchor")
    assert _cell(packet, join["id"]).startswith(
        "unknown（位于聚合 `ROOT` 之下，不复制输出行；右侧未证按连接键唯一：聚合前的行可能重复）："
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT k1 FROM demo_ods.t_c GROUP BY k1",
        "SELECT max(x) AS x FROM demo_ods.t_c",
        "SELECT k1, max(x) AS x FROM demo_ods.t_c GROUP BY k1",
        "SELECT k1, x FROM demo_ods.t_c",
    ],
    ids=["group-by-only", "aggregate-only", "both", "neither"],
)
def test_one_predicate_decides_an_aggregating_scope(sql):
    document = _document(AGG_HEAD + sql)
    for scope_id in document["scopes"]:
        acts = semantic_profile._stage_actions(document, scope_id, {})
        emitted = any(action["type"] == "aggregate" for action in acts)
        assert semantic_profile._is_aggregating_scope(document, scope_id) is emitted


# ------------------------------------------------------------------ 2-3. lower GROUP BY


def test_a_right_side_over_a_grouping_with_commented_keys_is_safe():
    assert _verdicts(_wrapped(BOTH_KEYS)) == [("safe", "grain")]


def test_a_right_side_over_a_grouping_is_safe_and_says_where_the_grouping_is():
    (join,) = _joins(_pack(_wrapped(BOTH_KEYS, comment=False)))
    assert join["fan_out"]["status"] == "safe"
    assert join["fan_out"]["reason"].startswith("右侧取自 subq:a 按 k1、k2 GROUP BY 的行")


@pytest.mark.parametrize(
    "low",
    [
        "SELECT k1, k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, k2 WITH ROLLUP",
        "SELECT k1, k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, k2 HAVING count(1) > 1",
    ],
    ids=["rollup", "having"],
)
def test_the_lower_grouping_proof_reads_the_grouping_scope_as_its_own_layer_does(low):
    assert _verdicts(_wrapped(BOTH_KEYS, low=low)) == [("safe", "grain")]


def test_a_lower_grouping_not_covered_by_the_join_keys_stays_a_risk():
    assert _verdicts(_wrapped("t1.k1 = r.k1")) == [("risk", "grain")]


def test_a_derived_key_with_a_comment_is_still_derived():
    assert _verdicts(_wrapped(BOTH_KEYS, key="concat('x', a.k1)")) == [("risk", "grain")]


def test_a_key_projected_from_another_column_is_not_lifted():
    low = "SELECT k1, max(k2) AS k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, act"
    assert _verdicts(_wrapped(BOTH_KEYS, low=low)) == [("risk", "grain")]


@pytest.mark.parametrize(
    "text,name",
    [
        ("`a`.`k1` /* note */", "k1"),
        ("a.k1 /* note */", "k1"),
        ("concat('x', a.k1) /* note */", None),
        ("'/* not a comment */'", None),
    ],
)
def test_a_bare_column_is_read_without_its_comments(text, name):
    assert semantic_profile._bare_column_name(text) == name


def test_a_merge_using_side_with_a_lower_grouped_right_side_is_covered():
    sql = """MERGE INTO demo_dwd.t_out t USING (
  SELECT u.k1, u.k2, r.w FROM (
    SELECT k1, k2 FROM (SELECT k1, k2, row_number() OVER (PARTITION BY k1, k2 ORDER BY v DESC) AS rn
      FROM demo_ods.t_a) z WHERE rn = 1
  ) u LEFT JOIN (
    SELECT a.k1 /* key */, a.k2, a.mx AS w
    FROM (SELECT k1, k2, max(m) AS mx FROM demo_ods.t_b GROUP BY k1, k2) a
  ) r ON u.k1 = r.k1 AND u.k2 = r.k2
) s ON t.k1 = s.k1 AND t.k2 = s.k2
WHEN MATCHED THEN UPDATE SET t.w = s.w
WHEN NOT MATCHED THEN INSERT (k1, k2, w, dt) VALUES (s.k1, s.k2, s.w, '20260101')"""
    merge = build_semantic_profile(_document(sql))["output_shape"]["merge"]
    assert merge["coverage"] == "covered"


# ------------------------------------------------------------------ 4. wording


def test_an_anchor_verdict_reads_as_rows_feeding_an_aggregate():
    packet = _pack(UNION_OF_AGGREGATES)
    cells = {join["fan_out"]["status"]: _cell(packet, join["id"]) for join in _joins(packet)}
    assert cells["safe"].startswith("safe（位于聚合 ")
    assert "，不复制输出行）：" in cells["safe"] and "重复" not in cells["safe"]
    assert "，不复制输出行；右侧未证按连接键唯一：聚合前的行可能重复）：" in cells["unknown"]
