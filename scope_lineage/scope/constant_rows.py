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


def constant_generator_rows(
    inner: exp.Expression | None,
) -> tuple[list[str], list[list[exp.Expression]]] | None:
    """The rows of ``INLINE(ARRAY(STRUCT(...), ...))`` or ``STACK(n, ...)`` over literals.

    Returns the generator's default column names (an INLINE's struct field names, a
    STACK's ``col0..``) and its rows of cells, or None when the call is not such a
    constant row set: an argument that reads a column, an array that is not a literal
    ARRAY of STRUCTs of one width, a STACK whose count is not a positive integer literal
    or whose values do not fill its rows exactly (Spark pads those with NULL).
    """
    if inner is None:
        return None
    if isinstance(inner, exp.Inline):
        found = _inline_rows(inner)
    elif _function_name(inner) == "stack":
        found = _stack_rows(inner)
    else:
        return None
    if found is None:
        return None
    names, rows = found
    if not rows or any(cell.find(exp.Column) for row in rows for cell in row):
        return None
    return names, rows


def _function_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name or "").lower()
    if isinstance(node, exp.Func):
        return node.sql_name().lower()
    return ""


def _inline_rows(inner: exp.Inline) -> tuple[list[str], list[list[exp.Expression]]] | None:
    array = inner.this
    if not isinstance(array, exp.Array) or not array.expressions:
        return None
    names: list[str] | None = None
    rows: list[list[exp.Expression]] = []
    for element in array.expressions:
        if not isinstance(element, exp.Struct) or not element.expressions:
            return None
        row_names: list[str] = []
        cells: list[exp.Expression] = []
        for position, field in enumerate(element.expressions, start=1):
            if isinstance(field, exp.PropertyEQ):
                row_names.append(field.this.name if field.this is not None else f"col{position}")
                cells.append(field.expression)
            elif isinstance(field, exp.Alias):
                row_names.append(field.alias)
                cells.append(field.this)
            else:
                row_names.append(f"col{position}")
                cells.append(field)
        if names is None:
            names = row_names
        elif len(row_names) != len(names):
            return None
        rows.append(cells)
    return (names or []), rows


def _stack_rows(inner: exp.Expression) -> tuple[list[str], list[list[exp.Expression]]] | None:
    args = list(inner.expressions or []) if isinstance(inner, exp.Anonymous) else [
        arg for arg in [inner.this, *(inner.expressions or [])] if arg is not None
    ]
    if len(args) < 2:
        return None
    count = literal_key(args[0])
    if count is None or count[0] != "number" or count[1] != count[1].to_integral_value() \
            or count[1] <= 0:
        return None
    row_count = int(count[1])
    values = args[1:]
    if len(values) % row_count:
        return None
    width = len(values) // row_count
    rows = [values[index * width:(index + 1) * width] for index in range(row_count)]
    return [f"col{index}" for index in range(width)], rows
