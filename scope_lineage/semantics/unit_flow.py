"""Where a written column's value comes from, and what constants it was multiplied by.

The lineage names a column's sources; a unit needs less and more than that. Less: only
the columns whose *value* is written, not the ones a CASE condition or a filter reads.
More: the constant each value was multiplied or divided by on its way, over every scope
and every earlier statement of the same task. The walk follows each scope's own
expression and gives up on a value -- ``None`` in the answer -- wherever the unit could
change in a way a constant does not say: a product or a quotient of two columns, a count,
a function it does not know. A constant 0 or NULL has no unit and adds nothing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import NamedTuple, Optional

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from .names import bare_table
from .sql_forms import DIALECT

ROOT = "ROOT"
# Powers of ten that turn one unit into another; any other constant (a tax rate, a
# quarter's share) changes the amount, not what it is counted in.
CONVERSIONS = frozenset(Fraction(10) ** power for power in (2, 3, 4, 6, 8, -2, -3, -4, -6, -8))
MAX_SOURCES = 200
MAX_TEXT = 120
_KEEPS_UNIT = (exp.Sum, exp.Max, exp.Min, exp.Avg, exp.First, exp.Last, exp.AnyValue, exp.FirstValue,
               exp.LastValue, exp.Lag, exp.Lead, exp.Round, exp.Ceil, exp.Floor, exp.Abs, exp.Neg, exp.Paren,
               exp.Cast, exp.TryCast, exp.Alias, exp.Nullif, exp.Window, exp.Distinct, exp.Filter)
_ANY_ARGUMENT = (exp.Coalesce, exp.Greatest, exp.Least)


class Source(NamedTuple):
    """One physical column a value comes from, times ``factor`` (conversions only)."""

    table: str
    column: str
    factor: Fraction
    steps: tuple[str, ...]    # the expressions that convert, inner first
    others: tuple[str, ...]   # constants that are no unit conversion


class _Term(NamedTuple):
    column: exp.Column
    factor: Fraction
    others: tuple[str, ...]


def constant(node) -> Optional[Fraction]:
    """The number a constant expression is, or None."""
    if isinstance(node, exp.Literal):
        try:
            return Fraction(str(node.this).strip())
        except (ValueError, ZeroDivisionError):
            return None
    if isinstance(node, (exp.Paren, exp.Cast, exp.TryCast)):
        return constant(node.this)
    if isinstance(node, exp.Neg):
        value = constant(node.this)
        return None if value is None else -value
    if isinstance(node, (exp.Mul, exp.Div, exp.Pow)):
        left, right = constant(node.this), constant(node.expression)
        if left is None or right is None:
            return None
        if isinstance(node, exp.Mul):
            return left * right
        if isinstance(node, exp.Div):
            return left / right if right else None
        return left ** int(right) if left and right.denominator == 1 and abs(right) <= 12 else None
    return None


def terms(node) -> list[Optional[_Term]]:
    """The columns whose value ``node`` passes on, each with its constant factor; ``None``
    stands for a value whose unit cannot be followed."""
    if node is None or isinstance(node, exp.Null):
        return []
    value = constant(node)
    if value is not None:
        return [] if value == 0 else [None]
    if isinstance(node, exp.Column):
        return [_Term(node, Fraction(1), ())]
    if isinstance(node, _KEEPS_UNIT):
        inner = node.expressions if isinstance(node, exp.Distinct) else [node.this]
        return [term for item in inner for term in terms(item)]
    if isinstance(node, _ANY_ARGUMENT):
        return [term for item in (node.this, *node.expressions) for term in terms(item)]
    if isinstance(node, exp.Case):
        values = [branch.args.get("true") for branch in node.args.get("ifs") or []] + [node.args.get("default")]
        return [term for item in values for term in terms(item)]
    if isinstance(node, exp.If):
        return [*terms(node.args.get("true")), *terms(node.args.get("false"))]
    if isinstance(node, (exp.Add, exp.Sub)):
        return [*terms(node.this), *terms(node.expression)]
    if isinstance(node, (exp.Mul, exp.Div)):
        left, right = constant(node.this), constant(node.expression)
        if right:
            return _scaled(terms(node.this), right if isinstance(node, exp.Mul) else 1 / right)
        if left and isinstance(node, exp.Mul):
            return _scaled(terms(node.expression), left)
    return [None]


def _scaled(found: list, by: Fraction) -> list:
    if abs(by) == 1:
        return found
    if by in CONVERSIONS:
        return [term and term._replace(factor=term.factor * by) for term in found]
    label = str(by.numerator) if by.denominator == 1 else f"{float(by):g}"
    return [term and term._replace(others=(*term.others, label)) for term in found]


class UnitFlow:
    """One task's statements (their lineage documents), asked for the value sources of a column."""

    def __init__(self, statements: Sequence[Mapping]) -> None:
        self.statements = sorted(statements, key=lambda s: s.get("statement_index") or 0)
        self._memo: dict[tuple, list] = {}

    def sources(self, statement: Mapping, column: str) -> list[Optional[Source]]:
        """The distinct physical sources of the target column ``statement`` writes."""
        return self._written(self.statements.index(statement), column, frozenset())

    def _written(self, at: int, column: str, seen: frozenset) -> list[Optional[Source]]:
        root = (self.statements[at].get("scopes") or {}).get(ROOT) or {}
        found: list = []
        for output in root.get("outputs") or []:
            targets = {str(name).rsplit(".", 1)[-1].strip("`").lower() for name in output.get("target_columns") or []}
            if column.lower() in (targets or {str(output.get("name")).lower()}):
                found += self._output(at, ROOT, output, seen)
        return _distinct(found) if found else [None]

    def _scope(self, at: int, scope_id: str, column: str, seen: frozenset) -> list:
        key = (at, scope_id, column.lower())
        if key in seen:
            return [None]
        if key not in self._memo:
            outputs = [o for o in self.statements[at]["scopes"][scope_id].get("outputs") or []
                       if str(o.get("name")).lower() == column.lower()]
            found = [s for o in outputs for s in self._output(at, scope_id, o, seen | {key})]
            self._memo[key] = _distinct(found) if outputs else [None]
        return self._memo[key]

    def _output(self, at: int, scope_id: str, output: Mapping, seen: frozenset) -> list:
        bound = output.get("sources") or []
        if output.get("transform") == "UNION":
            return [s for item in bound for s in self._bound(at, item, seen)]
        try:
            tree = sqlglot.parse_one(str(output.get("expression") or ""), read=DIALECT)
        except (SqlglotError, ValueError):
            return [None]
        found: list = []
        for term in terms(tree):
            if term is None:
                found.append(None)
                continue
            name, qualifier = term.column.name.lower(), term.column.table.lower()
            items = [i for i in bound if str(i.get("column")).lower() == name
                     and (not qualifier or str(i.get("qualifier") or qualifier).lower() == qualifier)]
            if not items:
                found.append(None)
            step = (_short(output["expression"]),) if term.factor != 1 else ()
            for source in (s for item in items for s in self._bound(at, item, seen)):
                found.append(source and source._replace(
                    factor=source.factor * term.factor, steps=source.steps + step,
                    others=source.others + term.others))
        return _distinct(found)

    def _bound(self, at: int, item: Mapping, seen: frozenset) -> list:
        scope, column = str(item.get("scope")), str(item.get("column"))
        if scope in (self.statements[at].get("scopes") or {}):
            return self._scope(at, scope, column, seen)
        if scope == "CONSTANT":
            return [] if column.strip("'\" ").upper() in ("0", "0.0", "NULL", "") else [None]
        table = bare_table(scope)
        written = self._writers(at, table)
        if written:
            mark = (table, column.lower(), at)
            if mark in seen:
                return [None]
            return [s for earlier in written for s in self._written(earlier, column, seen | {mark})]
        return [Source(table, column.strip("`").lower(), Fraction(1), (), ())]

    def _writers(self, at: int, table: str) -> list[int]:
        """The earlier statements of the task whose rows a read of ``table`` may see: from the
        last one that created it on. An overwrite may replace one partition only, so what
        was written before it still counts."""
        found: list[int] = []
        for index in range(at):
            statement = self.statements[index]
            if bare_table(statement.get("target_table")) != table:
                continue
            if not str(statement.get("stmt_kind")).startswith(("INSERT", "MERGE", "UPDATE")):
                found = []
            found.append(index)
        return found


def _distinct(found: list) -> list:
    """One entry per source column and factor; the unfollowed value once, last."""
    kept: dict = {}
    for source in found:
        if source is not None:
            kept.setdefault((source.table, source.column, source.factor), source)
    listed = list(kept.values())[:MAX_SOURCES]
    return listed + ([None] if None in found or len(kept) > MAX_SOURCES else [])


def _short(text) -> str:
    folded = " ".join(str(text).replace("`", "").split())
    return folded if len(folded) <= MAX_TEXT else folded[:MAX_TEXT] + "…"
