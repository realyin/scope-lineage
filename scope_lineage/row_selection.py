"""Whether a derived layer keeps each row on that row alone: the one rule the contract
(h3-subq: is a filter above the layer the table's filter?) and mapping.md (does a
condition pass through the layer to the table?) both apply, so the two never give one
condition two owners.

A projection, a WHERE, a JOIN, a GROUP BY on the column, a DISTINCT and an ORDER BY all
commute with a filter on a column they hand up unchanged: put above the layer or on the
table, the filter selects the same rows. These do not: a window function (QUALIFY
included) computes each row from others, and LIMIT / OFFSET / TABLESAMPLE pick rows by
position or chance -- a filter above them selects among rows the layer already chose. A
layer whose SQL is not held is not read as row-wise. A UNION [ALL] stacks its branches'
rows and is row-wise unless the UNION itself carries a LIMIT / OFFSET; its branches are
layers of their own (h7-untracedread). INTERSECT / EXCEPT are not read.

A package-root leaf module: it imports nothing from ``scope_lineage``, so the scope layer
(dataclasses) and the render layer (the serialized contract) both call it without a new
dependency edge.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Iterable

import sqlglot
from sqlglot import exp

_DIALECT = "spark"
_ROW_SELECTING_CLAUSES = ("limit", "offset")


def selects_rows_by_others(
    column_transforms: Iterable[str | None],
    logic_types: Iterable[str | None],
    raw_sql: str | None,
    raw_sql_available: bool,
    qualify: bool = False,
) -> bool:
    """Whether the layer picks a row by looking at other rows (or cannot be read)."""
    if any(str(transform or "") == "WINDOW" for transform in column_transforms):
        return True
    if qualify or any(str(kind or "") == "window" for kind in logic_types):
        return True
    if not raw_sql_available or not raw_sql:
        return True
    return _raw_sql_selects_rows(raw_sql)


def scope_dict_selects_rows_by_others(scope: dict) -> bool:
    """:func:`selects_rows_by_others` for a scope of the serialized contract."""
    return selects_rows_by_others(
        (column.get("transform") for column in scope.get("columns") or []),
        (block.get("logic_type") for block in scope.get("logic_blocks") or []),
        scope.get("raw_sql"),
        bool(scope.get("raw_sql_available")),
    )


@lru_cache(maxsize=4096)
def union_column_followed(kind: str | None, sql: str | None) -> bool:
    """Whether a walk follows a UNION column of this scope into its branches (h7-untracedread).

    ``sql`` is the scope's own SQL when it has one (``raw_sql_available``), else ``None``.
    The contract keeps a UNION [ALL] in a ``union`` scope with no SQL of its own, under the
    layer whose SQL the set operation is: that layer is judged on the way down. A
    ``union`` scope that carries SQL of its own is a set operation nested in another one
    and is followed only when that SQL is a UNION -- a nested INTERSECT / EXCEPT is not
    followed, as a lone one is not (review-part-v3 U11). Nor is a UNION with a LIMIT /
    OFFSET on a UNION nested inside it, ``a UNION ALL (b UNION ALL c LIMIT 5)``: the
    contract flattens the nested branches into one ``union`` scope, so which branch the
    LIMIT holds is lost and the column is not followed at all (review-part-v3 U10). A
    LIMIT on the whole UNION is the layer's own row selection, judged as such.
    """
    if not sql:
        return kind == "union"
    try:
        node = sqlglot.parse_one(sql, read=_DIALECT)
    except Exception:  # noqa: BLE001 -- an unreadable layer is no UNION we can vouch for
        return False
    while isinstance(node, exp.Subquery):
        node = node.this
    if not isinstance(node, exp.Union):
        return False
    return not any(_union_selects_rows(child) for child in (node.this, node.expression))


def _union_selects_rows(node: exp.Union) -> bool:
    """A LIMIT / OFFSET on the UNION, or on a UNION nested in it (``A UNION B UNION C``)."""
    stack: list[exp.Expression] = [node]
    while stack:
        item = stack.pop()
        while isinstance(item, exp.Subquery):
            if any(item.args.get(key) for key in _ROW_SELECTING_CLAUSES):
                return True
            item = item.this
        if isinstance(item, exp.Union):
            if any(item.args.get(key) for key in _ROW_SELECTING_CLAUSES):
                return True
            stack.extend((item.this, item.expression))
    return False


@lru_cache(maxsize=4096)
def _raw_sql_selects_rows(sql: str) -> bool:
    try:
        node = sqlglot.parse_one(sql, read=_DIALECT)
    except Exception:  # noqa: BLE001 -- an unreadable layer is not read as row-wise
        return True
    while isinstance(node, exp.Subquery):
        node = node.this
    if isinstance(node, exp.Union):
        # h7-untracedread: UNION [ALL] stacks its branches' rows; a filter on a column
        # every branch hands up selects the same rows above it or in each branch. Its
        # branches are layers of their own, judged when a walk enters them; only a
        # LIMIT / OFFSET on the UNION itself picks rows. INTERSECT / EXCEPT are not read.
        return _union_selects_rows(node)
    if not isinstance(node, exp.Select):
        return True
    if any(node.args.get(key) for key in _ROW_SELECTING_CLAUSES):
        return True
    if any(window.find_ancestor(exp.Select) is node for window in node.find_all(exp.Window)):
        return True
    sources = [node.args.get("from_") or node.args.get("from"), *(node.args.get("joins") or [])]
    return any(
        sample.find_ancestor(exp.Select) is node
        for source in sources if source is not None
        for sample in source.find_all(exp.TableSample)
    )
