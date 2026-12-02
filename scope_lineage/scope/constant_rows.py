"""Constant row sets: a multi-row VALUES, and INLINE / STACK over literals.

An inline dictionary can be spelled several ways in Spark SQL::

    SELECT * FROM VALUES ('k1', 'Zero'), ('k2', 'One') AS t(id, label)
    SELECT INLINE(ARRAY(STRUCT('k1', 'Zero'), STRUCT('k2', 'One'))) AS (id, label)
    SELECT STACK(2, 'k1', 'Zero', 'k2', 'One') AS (id, label)
    ... LATERAL VIEW INLINE(ARRAY(STRUCT(...), ...)) t AS id, label

Each is a set of rows of cells. A column of the set takes every row's leaf sources, the
classification its rows share (EXPRESSION when they differ, so row order cannot change
it) and the expression ``(<row 1>, <row 2>, ...)``. A column of several rows also keeps
its cells (``ScopeColumn.row_cells``) so a JOIN ON / WHERE that pins a column of the set
to literals can tell which rows a read sees (``constant_row_filters``).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sqlglot import exp

from ._constants import DIALECT
from .scope_types import RowCell, ScopeColumn, SourceRef
from .source_refs import _constant_sources
from .sqlglot_walk import _classify_extended, _source_free_leaf_sources


def literal_key(node: exp.Expression | None) -> tuple | None:
    """A comparable key for a plain literal, None for anything else.

    Strings and numbers keep their type: Spark casts ``'1' = 1`` implicitly, and a
    comparison across types is left to the caller to treat as not decidable.
    """
    if isinstance(node, exp.Paren):
        return literal_key(node.this)
    if isinstance(node, exp.Null):
        return ("null",)
    if isinstance(node, exp.Boolean):
        return ("boolean", bool(node.this))
    negative = False
    if isinstance(node, exp.Neg):
        negative, node = True, node.this
    if not isinstance(node, exp.Literal):
        return None
    if node.is_string:
        return None if negative else ("string", str(node.this))
    try:
        number = Decimal(str(node.this))
    except InvalidOperation:
        return None
    return ("number", -number if negative else number)


def constant_row_columns(
    names: list[str], rows: list[list[exp.Expression]]
) -> list[ScopeColumn]:
    """The columns of a constant row set, one per name, every row kept."""
    columns: list[ScopeColumn] = []
    first_row = rows[0] if rows else []
    for index, name in enumerate(names):
        cells = [row[index] for row in rows if index < len(row)]
        if len(cells) > 1:
            columns.append(_column_over_rows(name, cells))
            continue
        cell = first_row[index] if index < len(first_row) else None
        expression = cell.sql(dialect=DIALECT) if cell is not None else ""
        columns.append(ScopeColumn(
            name=name,
            transform=_classify_extended(cell) if cell is not None else "CONSTANT",
            expression=expression,
            sources=(
                _source_free_leaf_sources(cell, expression)
                if cell is not None else _constant_sources(expression)
            ),
        ))
    return columns


def _column_over_rows(name: str, cells: list[exp.Expression]) -> ScopeColumn:
    texts = [cell.sql(dialect=DIALECT) for cell in cells]
    sources: list[SourceRef] = []
    seen: set[tuple[str, str]] = set()
    row_cells: list[RowCell] = []
    for cell, text in zip(cells, texts):
        leaves = _source_free_leaf_sources(cell, text)
        row_cells.append(RowCell(text=text, literal=literal_key(cell), sources=tuple(leaves)))
        for ref in leaves:
            if (ref.scope, ref.column) not in seen:
                seen.add((ref.scope, ref.column))
                sources.append(ref)
    kinds = {_classify_extended(cell) for cell in cells}
    return ScopeColumn(
        name=name,
        transform=kinds.pop() if len(kinds) == 1 else "EXPRESSION",
        expression="(" + ", ".join(texts) + ")",
        sources=sources,
        row_cells=row_cells,
    )

