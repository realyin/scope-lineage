"""Whether a derived layer keeps each row on that row alone: the one rule the contract
(h3-subq: is a filter above the layer the table's filter?) and mapping.md (does a
condition pass through the layer to the table?) both apply, so the two never give one
condition two owners.

A projection, a WHERE, a JOIN, a GROUP BY on the column, a DISTINCT and an ORDER BY all
commute with a filter on a column they hand up unchanged: put above the layer or on the
table, the filter selects the same rows. These do not: a window function (QUALIFY
included) computes each row from others, and LIMIT / OFFSET / TABLESAMPLE pick rows by
position or chance -- a filter above them selects among rows the layer already chose. A
layer whose SQL is not held is not read as row-wise.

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
def _raw_sql_selects_rows(sql: str) -> bool:
    try:
        node = sqlglot.parse_one(sql, read=_DIALECT)
    except Exception:  # noqa: BLE001 -- an unreadable layer is not read as row-wise
        return True
    while isinstance(node, exp.Subquery):
        node = node.this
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
