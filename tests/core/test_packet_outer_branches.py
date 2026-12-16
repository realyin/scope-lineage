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

from scope_lineage import parse_task_lineage
from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.metadata.schema_metadata import SchemaMap
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.render.semantic_text import JOIN_NULL_SEMANTICS
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import _marked_summary, render_packet_markdown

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


# A pass-through table written later in the same task.

PASS = DIFF + """;
insert overwrite table demo_dwd.t_pass partition (dt)
select k, v, dt from demo_dwd.t_diff where dt = '20260102'"""

SCHEMA["demo_dwd.t_pass"] = ["k", "v", "dt"]


def _pack_table(sql: str, table: str) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=SCHEMA))
    return next(packet for packet in build_packets([(document, None)]) if packet["table"] == table)


def test_the_intermediate_write_s_branches_ride_on_its_pointer_not_in_the_rules() -> None:
    packet = _pack_table(PASS, "demo_dwd.t_pass")
    (via,) = [item for entry in packet["inputs"] for item in entry.get("via") or []]
    (branch,) = via["outer_branches"]
    assert (branch["left_only"], branch["right_only"], branch["matched"]) == (
        "kept", "dropped", "conditional")
    # Guard: never a rule of the pass-through table (checks 5 and 10 read rules).
    assert not any(rule.get("join_type") for rule in packet["lineage"]["rules"])
    line = next(text for text in render_packet_markdown(packet).splitlines()
                if "经同任务中间语句读入" in text)
    assert "上游语句 `stmt:001` 的 FULL JOIN" in line
    assert "在写入层，经同一层的 WHERE 后：" in line
    assert "只在 c 侧有的行丢弃（c 侧连接键为空的行除外）" in line


def _via_branches(first: str) -> list:
    packet = _pack_table(first + PASS[len(DIFF):], "demo_dwd.t_pass")
    return [branch for entry in packet["inputs"] for item in entry.get("via") or []
            for branch in item.get("outer_branches") or []]


def test_a_full_join_under_a_union_is_not_said_of_the_written_table() -> None:
    """The c-only rows the diff drops are written by the other UNION branch."""
    assert _via_branches(DIFF + "\nunion all select k, v, '20260102' as dt from demo_dwt.t_snap"
                         " where dt = '20260102'") == []


def test_a_full_join_inside_an_in_subquery_is_not_said_of_the_written_table() -> None:
    """The FULL JOIN only picks keys; neither side's rows are written."""
    assert _via_branches(
        HEAD + "select s.k, s.v, '20260102' as dt from demo_dwt.t_snap s where s.dt = '20260102'"
        " and s.k in (select a.k from demo_dwt.t_d a full outer join demo_dwt.t_snap b"
        " on a.k = b.k where b.k is null)") == []


def test_a_write_layer_where_with_a_subquery_is_not_said_of_the_written_table() -> None:
    """Guard: the join is in the root, but an IN subquery in the same WHERE filters further."""
    assert _via_branches(DIFF + " and h.k in (select k from demo_dwt.t_d)") == []


def test_a_write_layer_with_group_by_is_not_said_of_the_written_table() -> None:
    """Guard: GROUP BY merges the kept rows; they are not the written rows one for one."""
    assert _via_branches(DIFF.replace("select h.k, h.v,", "select h.k, max(h.v) as v,")
                         + " group by h.k") == []




def test_offset_after_the_where_is_not_the_write_layer() -> None:
    """Guard: OFFSET drops some of the kept rows; only SELECT … FROM … JOIN … WHERE is the
    write layer, whatever else a later dialect adds."""
    assert _via_branches(DIFF + " order by h.k offset 5") == []


def test_a_single_writer_says_no_other_writer() -> None:
    packet = _pack_table(PASS, "demo_dwd.t_pass")
    line = next(text for text in render_packet_markdown(packet).splitlines()
                if "经同任务中间语句读入" in text)
    assert "本表另由" not in line


# The intermediate table is written by two statements: the diff writes one partition and
# a full copy of today's snapshot another. The branches are said of the diff's rows only.
TWO_WRITERS = DIFF + """;
insert overwrite table demo_dwd.t_diff partition (dt)
select k, v, '99991231' as dt from demo_dwt.t_snap where dt = '20260102';
insert overwrite table demo_dwd.t_pass partition (dt)
select k, v, dt from demo_dwd.t_diff where dt in ('20260102', '99991231')"""


def test_another_writer_of_the_intermediate_table_is_named_beside_the_branches() -> None:
    packet = _pack_table(TWO_WRITERS, "demo_dwd.t_pass")
    vias = [item for entry in packet["inputs"] for item in entry.get("via") or []]
    (diff,) = [item for item in vias if item.get("outer_branches")]
    assert diff["statement_id"] == "stmt:001"
    (branch,) = diff["outer_branches"]
    assert branch["also_written_by"] == ["stmt:002"]
    line = next(text for text in render_packet_markdown(packet).splitlines()
                if "经同任务中间语句读入" in text)
    assert ("两侧都有的行按条件取舍；本表另由 `stmt:002` 写入，这些行不受此限）" in line)
    assert "`stmt:002` 写 `demo_dwd.t_diff`" in line


def test_the_producer_summary_marks_the_metadata_comment() -> None:
    assert _marked_summary({"summary": "日期分区：常量 '1'", "comment": "日期分区"}) == (
        "元数据注释原文「日期分区」；写法：常量 '1'")
    assert _marked_summary({"summary": "（注释未知）：常量 '1'"}) == "无元数据注释；写法：常量 '1'"


def test_known_limitation_a_summary_not_opening_with_its_comment_is_left_unmarked() -> None:
    """Known limitation, locked as it stands: the comment carried beside a summary is the one
    the summary was built from, so they agree by construction; when they do not, the summary
    is printed as it is, with no mark, rather than cut in a wrong place."""
    assert _marked_summary({"summary": "别的：常量 '1'", "comment": "日期分区"}) == "别的：常量 '1'"


COMMENTED = {"demo_ods.t_src": ["k", "v"], "demo_dim.t_dim": ["k", "v"], "demo_dwd.t_fact": ["k", "v"]}
WORDS = {"k": "编号：主键", "v": "取值"}


def _metadata(table: str):
    columns = COMMENTED.get(table)
    return {"columns": [{"name": name, "type": "string", "comment": WORDS[name]} for name in columns]} if columns else None


def _commented_schema():
    return SchemaMap(COMMENTED, column_details={
        table: [{"name": name, "type": "string", "comment": WORDS[name]} for name in columns]
        for table, columns in COMMENTED.items()})


def _pack_commented(table: str, only=None) -> dict:
    sqls = ["insert overwrite table demo_dim.t_dim select k, upper(v) as v from demo_ods.t_src",
            "insert overwrite table demo_dwd.t_fact select f.k, d.v from demo_ods.t_src f"
            " left join demo_dim.t_dim d on f.k = d.k"]
    documents = [(to_lineage_dict(parse_scope_lineage(sql, f"t{index}", schema=_commented_schema())), None)
                 for index, sql in enumerate(sqls)]
    return next(p for p in build_packets(documents, metadata=_metadata, only=only)
                if p["table"] == table)


def test_the_producer_column_carries_the_comment_its_summary_opens_with() -> None:
    """The comment is carried from the table card, not cut back out of the summary; one
    holding the separator itself is still told apart."""
    packet = _pack_commented("demo_dwd.t_fact")
    entry = next(item for item in packet["inputs"] if item["table"] == "demo_dim.t_dim")
    (item,) = [item for item in entry["producer_columns"] if item["column"] == "k"]
    assert item["comment"] == "编号：主键"
    assert "元数据注释原文「编号：主键」；写法：" in render_packet_markdown(packet)


def test_a_reader_column_summary_marks_the_metadata_comment_too() -> None:
    """The second place a table card summary is copied: a source table's readers."""
    packet = _pack_commented("demo_ods.t_src", only=["demo_ods.t_src"])
    reader = next(item for item in packet["readers"] if "demo_dim.t_dim" in item["tables"])
    (item,) = [item for item in reader["columns"] if item["column"] == "demo_dim.t_dim.v"]
    assert item["comment"] == "取值"
    row = next(line for line in render_packet_markdown(packet).splitlines()
               if line.startswith("| `v` | `demo_dim.t_dim.v`"))
    assert "元数据注释原文「取值」；写法：" in row
