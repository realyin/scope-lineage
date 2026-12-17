"""A LEFT JOIN whose own WHERE drops the rows it padded with NULLs.

``a LEFT JOIN b ... WHERE b.c = 'x'`` keeps no row of ``a`` that matched nothing: such a
row has every column of ``b`` NULL, and ``NULL = 'x'`` is not TRUE. The join type's own
sentence ("右侧无匹配时保留左行，右侧字段为空") and the field flag「关联未命中时为空」are
then both false. Only a WHERE that can never be TRUE on such a row changes them; one that
can (``COALESCE(b.c, '') <> 'x'``, an anti-join's ``b.k IS NULL``) leaves both as they
were. Every name is synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.render.semantic_text import JOIN_NULL_SEMANTICS
from scope_lineage.scope.scope_builder import parse_scope_lineage

SCHEMA = {
    "demo_ods.t_a": ["k", "g", "v", "dt"],
    "demo_ods.t_r": ["g", "c", "dt"],
    "demo_dwd.t_out": ["k", "v", "c", "dt"],
}

HEAD = "insert overwrite table demo_dwd.t_out partition (dt)\nselect a.k, a.v, r.c, '20260101' as dt\n"
FROM = ("from (select * from demo_ods.t_a where dt = '20260101') a\n"
        "left join (select g, max(c) as c from demo_ods.t_r where dt = '20260101' group by g) r\n"
        "on a.g = r.g\n")


def _profile(where: str) -> dict:
    document = to_lineage_dict(parse_scope_lineage(HEAD + FROM + where, "t", schema=SCHEMA))
    return build_semantic_profile(document)


def _join(profile: dict) -> dict:
    (rule,) = [rule for rule in profile["rules"] if rule["kind"] == "join_condition"]
    return rule


def _field(profile: dict, column: str) -> dict:
    return next(field for field in profile["fields"] if field["column"] == column)


@pytest.mark.parametrize("where", [
    "where r.c = 'x'",
    "where r.c in ('x', 'y')",
    "where not r.c in ('x', 'y')",
    "where r.c is not null",
    "where a.v > 0 and r.c like 'x%'",
])
def test_a_where_that_drops_the_padded_rows_withdraws_both_claims(where: str) -> None:
    profile = _profile(where)
    assert _join(profile)["null_semantics"] != JOIN_NULL_SEMANTICS["LEFT_OUTER"]
    assert "被丢弃" in _join(profile)["null_semantics"]
    assert not _field(profile, "c").get("nullable_by_join")
    assert "关联未命中时为空" not in _field(profile, "c")["summary"]


@pytest.mark.parametrize("where", [
    "",                                   # no WHERE
    "where a.v > 0",                      # the WHERE reads the left side only
    "where coalesce(r.c, '') <> 'x'",     # a padded row passes: '' <> 'x'
    "where r.g is null",                  # anti-join: keeps exactly the padded rows
    "where r.c = 'x' or a.v > 0",         # a padded row passes when a.v > 0
    "where not r.c in (select c from demo_ods.t_r)",  # an empty subquery makes it TRUE
])
def test_a_where_that_may_keep_a_padded_row_changes_nothing(where: str) -> None:
    profile = _profile(where)
    assert _join(profile)["null_semantics"] == JOIN_NULL_SEMANTICS["LEFT_OUTER"]
    assert _field(profile, "c").get("nullable_by_join") is True


def test_a_where_in_an_outer_scope_is_not_read() -> None:
    """Only the join's own scope: the WHERE one level up is a different question."""
    sql = (HEAD.replace("a.k, a.v, r.c", "s.k, s.v, s.c")
           + "from (select a.k, a.v, r.c\n" + FROM + ") s\nwhere s.c = 'x'")
    profile = build_semantic_profile(
        to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA)))
    assert _join(profile)["null_semantics"] == JOIN_NULL_SEMANTICS["LEFT_OUTER"]
