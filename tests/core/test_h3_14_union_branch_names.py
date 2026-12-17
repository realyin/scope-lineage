"""H3-14: a UNION branch that lists its columns in another order keeps its own names."""
from collections import Counter

from scope_lineage.scope.task_lineage import parse_task_lineage

REORDERED = """
insert overwrite table demo_dwd.t_out
select t.a, t.b, t.c from (
  select s1.x1 as a, s1.x2 as b, s1.x3 as c from demo_ods.s1 s1
  union all
  select s2.y2 as b, s2.y1 as a, s2.y3 as c from demo_ods.s2 s2
) t
"""

REPEATED = """
insert overwrite table demo_dwd.t_out2
select u.m, u.k from (
  select s1.p as m, s1.q as m from demo_ods.s1 s1
  union all
  select s2.n1 as m, s2.n2 as k from demo_ods.s2 s2
) u
"""


def _statement(sql):
    lineage = parse_task_lineage(sql, task_name="h314").statement_lineage
    return next(iter(lineage.values()))


def _sources(statement):
    return {
        item["column"]: sorted(f"{p['table']}.{p['column']}" for p in item["physical_sources"])
        for item in statement["end_to_end_lineage"]
    }


def _chain_roots(statement):
    return {
        chain["target_field"].rsplit(".", 1)[-1]: sorted(chain["root_source_fields"])
        for chain in statement["field_mapping_chains"]
    }


def test_union_values_follow_position_in_sources_and_steps() -> None:
    statement = _statement(REORDERED)
    expected = {
        "a": ["demo_ods.s1.x1", "demo_ods.s2.y2"],
        "b": ["demo_ods.s1.x2", "demo_ods.s2.y1"],
        "c": ["demo_ods.s1.x3", "demo_ods.s2.y3"],
    }
    assert _sources(statement) == expected
    assert _chain_roots(statement) == expected


def test_no_branch_scope_ends_with_two_outputs_of_one_name() -> None:
    statement = _statement(REORDERED)
    for scope_id, scope in statement["scopes"].items():
        names = Counter(output["name"] for output in scope["outputs"])
        assert not [n for n, k in names.items() if k > 1], scope_id


def test_a_branch_that_repeats_a_name_is_still_split_by_position() -> None:
    # guard: the case the rename exists for keeps its current answer
    statement = _statement(REPEATED)
    expected = {"m": ["demo_ods.s1.p", "demo_ods.s2.n1"], "k": ["demo_ods.s1.q", "demo_ods.s2.n2"]}
    assert _sources(statement) == expected
    assert _chain_roots(statement) == expected
