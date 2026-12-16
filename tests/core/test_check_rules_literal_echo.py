"""Check 5 on a subquery filter whose projection ``qualify`` named after itself.

``qualify`` aliases every unaliased projection of a subquery by its output name, or
``_col_N`` when it has none: ``select 1`` comes back as ``SELECT 1 AS `1```,
``select 'x'`` as ``SELECT 'x' AS `x```, ``select avg(e.amt)`` as
``SELECT AVG(e.amt) AS `_col_0```. Quoting the script must cite such a filter. A name the
author wrote stays: ``select 1 as flag`` is not ``select 1``. All names are synthetic.
"""

from __future__ import annotations

import pytest

from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.checks_context import check_rules

SCRIPT = """INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '${bizdate}')
SELECT a.k, a.amt
FROM demo_ods.t_a a
WHERE NOT EXISTS (select 1 from demo_ods.t_b b where b.k = a.k)
  AND EXISTS (select 1 as flag from demo_ods.t_c c where c.k = a.k)
  AND a.tp IN (select 'x' from demo_ods.t_d)
  AND a.k IN (select cast(d.k as string) from demo_ods.t_d d)
  AND a.amt > (select avg(e.amt) from demo_ods.t_e e)
"""

# Each filter exactly as `scope-lineage parse` renders the conjunct above (sqlglot 30.17).
CASES = [
    ("NOT EXISTS(SELECT 1 AS `1` FROM `demo_ods`.`t_b` AS `b` WHERE `b`.`k` = `a`.`k`)",
     "NOT EXISTS (select 1 from demo_ods.t_b b where b.k = a.k)"),
    ("`a`.`tp` IN (SELECT 'x' AS `x` FROM `demo_ods`.`t_d` AS `t_d`)",
     "a.tp IN (select 'x' from demo_ods.t_d)"),
    ("`a`.`k` IN (SELECT CAST(`d`.`k` AS STRING) AS `k` FROM `demo_ods`.`t_d` AS `d`)",
     "a.k IN (select cast(d.k as string) from demo_ods.t_d d)"),
    ("`a`.`amt` > (SELECT AVG(`e`.`amt`) AS `_col_0` FROM `demo_ods`.`t_e` AS `e`)",
     "a.amt > (select avg(e.amt) from demo_ods.t_e e)"),
]
AUTHOR_ALIAS = "EXISTS(SELECT 1 AS `flag` FROM `demo_ods`.`t_c` AS `c` WHERE `c`.`k` = `a`.`k`)"


def _packet(expression: str) -> dict:
    rule = {"kind": "filter", "partition_filter": False, "expression": expression,
            "task": "t_out", "id": "p1", "statement_id": "stmt:001", "scope": "ROOT"}
    return {"tasks": [{"sql": SCRIPT}], "lineage": {"rules": [rule]}}


def _document(quote: str) -> dict:
    rule = {"id": "r1", "kind": "filter", "text": "…", "sql": quote, "sources": ["sql"]}
    return {"rules": [rule], "summary": {"scope": []}}


def _failures(quote: str, expression: str) -> list[dict]:
    return [r for r in check_rules(_document(quote), _packet(expression))
            if r["status"] != "pass"]


@pytest.mark.parametrize(("expression", "quote"), CASES)
def test_quoting_the_script_cites_a_filter_qualify_named(expression, quote) -> None:
    assert _failures(quote, expression) == []


def test_an_alias_the_author_wrote_is_still_quoted_with_it() -> None:
    assert _failures("EXISTS (select 1 as flag from demo_ods.t_c c where c.k = a.k)",
                     AUTHOR_ALIAS) == []


def test_dropping_an_alias_the_author_wrote_cites_nothing() -> None:
    failures = _failures("EXISTS (select 1 from demo_ods.t_c c where c.k = a.k)", AUTHOR_ALIAS)

    assert {item["at"] for item in failures} == {"rules", "rules[0].sql"}


# The same predicates rendered by the parser itself, not copied: if a sqlglot release
# names an unaliased projection differently, the rendering below changes with it and the
# quote must still cite it (CI runs the sqlglot version matrix).
LIVE = [
    ("NOT EXISTS (select 1 from demo_ods.t_b b where b.k = a.k)", "AS `1`"),
    ("a.tp IN (select 'x' from demo_ods.t_d)", "AS `x`"),
    ("a.amt > (select avg(e.amt) from demo_ods.t_e e)", "AS `_col_0`"),
]


def _rendered_filter(predicate: str) -> str:
    sql = f"INSERT OVERWRITE TABLE demo_dwd.t_out SELECT a.k FROM demo_ods.t_a a WHERE {predicate}"
    [where] = [f.expression for f in parse_scope_lineage(sql, "t_out").scopes["ROOT"].filters]
    return where.removeprefix("WHERE ")


@pytest.mark.parametrize(("predicate", "added"), LIVE)
def test_quoting_the_script_cites_the_parsers_own_rendering(predicate, added) -> None:
    expression = _rendered_filter(predicate)
    # The rendering still carries the alias qualify added; without it this test checks nothing.
    assert added in expression

    assert _failures(predicate, expression) == []
