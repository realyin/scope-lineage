"""A JOIN ON / WHERE that pins a constant row set's columns filters its rows (L3-b).

A multi-row VALUES (or INLINE / STACK over literals) keeps every row: each column traces
to every row's leaves. A read of the set under a condition such as::

    LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'

can only see the rows whose ``kind`` is ``'TypeA'``. This pass evaluates such conditions
statically and marks each read of the set with the rows it sees (``SourceRef.row_filter``);
the traces through that read then leave out the leaves only the other rows supply.

It is deliberately narrow; anything it cannot decide keeps every row:

* only top-level AND conjuncts of the shape ``<alias>.<col> = <literal>`` (either side)
  or ``<alias>.<col> IN (<literal>, ...)`` count; any other conjunct is ignored;
* ON conjuncts count only where they filter the side they name: every alias for an INNER
  JOIN, the joined (right) alias for a LEFT JOIN, never a RIGHT / FULL / ANTI / SEMI join;
  WHERE conjuncts count for every alias;
* the alias must reach the row set through internal scopes that only project it (each hop
  a DIRECT column of one source, in a scope with no JOIN and no GROUP BY);
* a cell that is not a plain literal, or a comparison across types (Spark casts
  ``'1' = 1``), keeps its row;
* a condition that no row satisfies keeps every row and says so with a
  ``constant_row_filter_matches_no_row`` warning, rather than emptying the lineage.
"""

from __future__ import annotations

import dataclasses

from sqlglot import exp
from sqlglot.optimizer.scope import Scope

from ._constants import DIALECT, _SCOPE_ID_ATTR
from .constant_rows import literal_key
from .scope_types import (
    DiagnosticWarning,
    RowCell,
    RowFilter,
    ScopeColumn,
    ScopeLineageResult,
)
from .sqlglot_walk import _selected_sources

WARNING_TYPE = "constant_row_filter_matches_no_row"
_MAX_HOPS = 32


@dataclasses.dataclass(frozen=True)
class _Pin:
    column: str
    keys: tuple
    text: str


@dataclasses.dataclass(frozen=True)
class _RowSetPath:
    scope: str
    cells: tuple
    hops: tuple
    # 0-based rows the path can read: every row, less those a filtered hop already drops
    visible: tuple = ()


def apply_constant_row_filters(result: ScopeLineageResult, all_scopes: list) -> None:
    """Mark every read of a constant row set with the rows its conditions leave."""
    for sg_scope in all_scopes:
        scope_id = getattr(sg_scope, _SCOPE_ID_ATTR, None)
        if scope_id is None or scope_id not in result.scopes:
            continue
        select = sg_scope.expression
        if not isinstance(select, exp.Select):
            continue
        pins_by_alias = _pins_by_alias(select)
        if not pins_by_alias:
            continue
        aliases = _internal_aliases(sg_scope)
        for alias, pins in pins_by_alias.items():
            source_scope = aliases.get(alias)
            if source_scope is not None:
                _filter_reads(result, scope_id, alias, source_scope, pins, aliases)


def _internal_aliases(sg_scope: Scope) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for alias, source in _selected_sources(sg_scope).items():
        if isinstance(source, Scope):
            source_id = getattr(source, _SCOPE_ID_ATTR, None)
            if source_id:
                aliases[str(alias)] = str(source_id)
    return aliases


def _pins_by_alias(select: exp.Select) -> dict[str, list[_Pin]]:
    pins: dict[str, list[_Pin]] = {}
    for join in select.args.get("joins") or []:
        on = join.args.get("on")
        if on is None:
            continue
        side = str(join.side or "").upper()
        kind = str(join.kind or "").upper()
        if side in {"RIGHT", "FULL"} or kind in {"CROSS", "ANTI", "SEMI"}:
            continue
        if side == "LEFT":
            right = join.this
            only = str(right.alias_or_name) if right is not None else None
            if not only:
                continue
        elif kind in {"", "INNER"}:
            only = None
        else:
            continue
        for alias, pin in _conjunct_pins(on):
            if only is None or alias == only:
                pins.setdefault(alias, []).append(pin)
    where = select.args.get("where")
    if where is not None:
        for alias, pin in _conjunct_pins(where.this):
            pins.setdefault(alias, []).append(pin)
    return pins


def _conjunct_pins(condition: exp.Expression) -> list[tuple[str, _Pin]]:
    found: list[tuple[str, _Pin]] = []
    for conjunct in condition.flatten() if isinstance(condition, exp.And) else [condition]:
        pinned = _pin(conjunct)
        if pinned is not None:
            found.append(pinned)
    return found


def _pin(conjunct: exp.Expression) -> tuple[str, _Pin] | None:
    while isinstance(conjunct, exp.Paren):
        conjunct = conjunct.this
    text = conjunct.sql(dialect=DIALECT).replace("`", "")
    if isinstance(conjunct, exp.EQ):
        for column, other in ((conjunct.this, conjunct.expression),
                              (conjunct.expression, conjunct.this)):
            key = literal_key(other)
            if isinstance(column, exp.Column) and column.table and key is not None:
                return str(column.table), _Pin(column.name, (key,), text)
        return None
    if isinstance(conjunct, exp.In) and isinstance(conjunct.this, exp.Column):
        column = conjunct.this
        if not column.table or conjunct.args.get("query") is not None \
                or conjunct.args.get("unnest") is not None or not conjunct.expressions:
            return None
        keys = tuple(literal_key(item) for item in conjunct.expressions)
        if any(key is None for key in keys):
            return None
        return str(column.table), _Pin(column.name, keys, text)
    return None


def _row_set_path(
    result: ScopeLineageResult, scope_id: str, column_name: str
) -> _RowSetPath | None:
    """Follow pure projections from ``scope_id.column_name`` down to a row-set column.

    A hop whose own read of the set is already filtered (``row_filter`` on its source ref)
    narrows the rows the path can see; the scopes are visited inner first, so that filter
    is in place before an outer SELECT reads through the hop.
    """
    hops: list[str] = []
    hop_filters: list[RowFilter] = []
    for _ in range(_MAX_HOPS):
        scope = result.scopes.get(scope_id)
        if scope is None:
            return None
        column = _find_column(scope.columns, column_name)
        if column is None:
            return None
        if column.row_cells:
            visible = set(range(len(column.row_cells)))
            for hop_filter in hop_filters:
                if hop_filter.scope == scope_id:
                    visible &= {row - 1 for row in hop_filter.rows}
            return _RowSetPath(
                scope_id, tuple(column.row_cells), tuple(hops), tuple(sorted(visible))
            )
        if (
            column.transform != "DIRECT"
            or len(column.sources) != 1
            or scope.joins
            or scope.group_by
            or scope.kind in {"union", "union_branch"}
        ):
            return None
        hops.append(scope_id)
        if column.sources[0].row_filter is not None:
            hop_filters.append(column.sources[0].row_filter)
        scope_id, column_name = column.sources[0].scope, column.sources[0].column
    return None


def _find_column(columns: list[ScopeColumn], name: str) -> ScopeColumn | None:
    for column in columns:
        if column.name == name:
            return column
    lowered = name.lower()
    for column in columns:
        if column.name.lower() == lowered:
            return column
    return None


def _cell_may_match(cell: RowCell, keys: tuple) -> bool:
    if cell.literal is None:
        return True
    if cell.literal == ("null",):
        return False
    for key in keys:
        if key == ("null",):
            continue
        if key[0] != cell.literal[0]:
            return True  # Spark would cast across types: not decided here
        if key == cell.literal:
            return True
    return False


def _filter_reads(
    result: ScopeLineageResult,
    scope_id: str,
    alias: str,
    source_scope: str,
    pins: list[_Pin],
    aliases: dict[str, str],
) -> None:
    paths = [(pin, _row_set_path(result, source_scope, pin.column)) for pin in pins]
    resolved = [(pin, path) for pin, path in paths if path is not None]
    if not resolved:
        return
    target = resolved[0][1]
    resolved = [
        (pin, path) for pin, path in resolved
        if _same_path(path, target)
    ]
    kept = [
        index for index in target.visible
        if all(_cell_may_match(path.cells[index], pin.keys) for pin, path in resolved)
    ]
    if len(kept) == len(target.visible):
        return
    conditions = " AND ".join(pin.text for pin, _ in resolved)
    if not kept:
        result.diagnostics.warnings.append(DiagnosticWarning(
            type=WARNING_TYPE,
            scope=scope_id,
            msg=(
                f"{conditions} matches no row of the constant row set {target.scope} "
                f"read as {alias}; every row it can read is kept"
            ),
        ))
        return
    shared_alias = sum(1 for scope in aliases.values() if scope == source_scope) == 1
    for column in result.scopes[scope_id].columns:
        column.sources = [
            _filtered_ref(result, ref, target, kept, tuple(pin.text for pin, _ in resolved))
            if ref.scope == source_scope and ref.row_filter is None
            # bound in this SELECT: a scalar / IN subquery reading the set again under
            # the same alias is bound in its own scope and sees every row; a correlated
            # reference to this SELECT's alias inside it is bound here and is filtered
            and ref.binding_scope_id in (None, scope_id)
            and (ref.qualifier == alias or (ref.qualifier is None and shared_alias))
            else ref
            for ref in column.sources
        ]


def _same_path(path: _RowSetPath, target: _RowSetPath) -> bool:
    return (
        path.scope == target.scope and path.hops == target.hops
        and len(path.cells) == len(target.cells) and path.visible == target.visible
    )


def _row_list(texts: list[str]) -> str:
    return texts[0] if len(texts) == 1 else "(" + ", ".join(texts) + ")"


def _filtered_ref(result, ref, target: _RowSetPath, kept: list[int], conditions: tuple):
    path = _row_set_path(result, ref.scope, ref.column)
    if path is None or not _same_path(path, target):
        return ref
    kept_leaves = {
        (leaf.scope, leaf.column) for index in kept for leaf in path.cells[index].sources
    }
    visible_leaves = {
        (leaf.scope, leaf.column) for index in path.visible for leaf in path.cells[index].sources
    }
    return dataclasses.replace(ref, row_filter=RowFilter(
        scope=target.scope,
        rows=tuple(index + 1 for index in kept),
        excluded=frozenset(visible_leaves - kept_leaves),
        # what an expansion through the ref shows before this filter: the row set's
        # expression over the rows the path can read (a filtered hop shows only its own)
        full_expression=_row_list([path.cells[index].text for index in path.visible]),
        expression=_row_list([path.cells[index].text for index in kept]),
        conditions=conditions,
    ))


# ---------------------------------------------------------------- applying a row filter


def row_filter_of(
    sources: list, scope: str, column: str, qualifier: str | None = None
) -> RowFilter | None:
    """The row filter on the ref of ``sources`` that reads ``scope.column`` (via ``qualifier``)."""
    for ref in sources:
        if ref.row_filter is None or ref.scope != scope or ref.column != column:
            continue
        if qualifier is None or ref.qualifier is None or ref.qualifier == qualifier:
            return ref.row_filter
    return None


def without_excluded_rows(generated_sources: list, row_filter: RowFilter | None) -> list:
    """``generated_sources`` dicts minus the leaves only the filtered-out rows supply."""
    if row_filter is None or not row_filter.excluded:
        return list(generated_sources)
    return [
        item for item in generated_sources
        if not (
            isinstance(item, dict)
            and (str(item.get("source_type") or ""), str(item.get("value") or ""))
            in row_filter.excluded
        )
    ]


def row_filtered_expression(expression, row_filter: RowFilter | None):
    """The kept rows' expression in place of the row set's full one, when it is that."""
    if row_filter is not None and row_filter.expression and expression == row_filter.full_expression:
        return row_filter.expression
    return expression
