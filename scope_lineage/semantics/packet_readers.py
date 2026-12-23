"""4.4.1: the conditions downstream tasks filter a written table by.

4.4 names the columns a consumer joins and filters on; whether it holds a column to one
value or reads a range of it is only in the condition. A source table's packet has every
reader's rules in section 6; a written table's packet has this shorter list: each condition
once, with the tasks that write it.

The conditions are the readers' own choice, no fact of the table, so ``packet_digest`` does
not cover them (:data:`READER_FILTERS` is left out of it): a report that moves its filter
does not make the table's document stale.
"""

from __future__ import annotations

import re
from typing import Iterable

from sqlglot import exp

from ..render.semantic_text import parse_expression
from . import packet_facts as facts
from .names import bare_table

READER_FILTERS = "reader_filters"


def reader_filters(
    table: str, reading: Iterable[tuple[str, dict]], producers: set[str], metadata,
    partitions: set[str], filtered_later: set[str],
) -> dict | None:
    """``{readers, conditions: [{expression, columns, other_tables?, tasks}], not_listed?}``,
    or None when no other task with lineage reads ``table``.

    Listed: WHERE / HAVING conjuncts on the table, and what a JOIN's ON compares with a
    constant when the table is its right side. Left out: a condition on the table's
    ``partitions`` alone. ``not_listed`` names the readers with a condition that may hold
    the table and cannot be put as one on its columns -- above an aggregate, a ranking or a
    LIMIT, on a computed column, in any other ON, or (``filtered_later``) in a statement
    reading a session view of the table -- so an absent row is not taken for "no condition".

    A condition on a column more readers filter on comes first, so a column every reader
    pins leads the list even when each one writes its own value.
    """
    readers: set[str] = set()
    unlisted: set[str] = set()
    found: dict[tuple, set[str]] = {}
    for task, statement in reading:
        if task in producers:
            continue
        readers.add(task)
        for rule in facts.judged_statement_rules(task, statement, metadata):
            tables = {bare_table(name) for name in rule.get("tables") or []}
            if rule["kind"] == "join":
                pinned, said_all = _join_conditions(table, tables, rule)
                for text, column in pinned:
                    if column not in partitions:
                        found.setdefault((_unqualified(text), (column,), ()), set()).add(task)
                if not said_all:
                    unlisted.add(task)
                continue
            if rule["kind"] != "filter":
                continue
            if table not in tables:
                if _may_hold(table, tables, rule):
                    unlisted.add(task)
                continue
            if rule.get("partition_filter"):
                continue
            others = tuple(sorted(tables - {table}))
            text = str(rule.get("expression") or "")
            columns = tuple(sorted({
                name.rsplit(".", 1)[-1] for name in rule.get("columns") or []
                if bare_table(name.rsplit(".", 1)[0]) == table}))
            if not others and set(columns) <= partitions:
                continue  # the metadata does not know the partition; the writer's SQL does
            # An alias means something only inside its task: two tables under one alias in
            # two tasks are two conditions, one table under two aliases is one.
            key = (text if others else _unqualified(text), columns, others)
            found.setdefault(key, set()).add(task)
    if not readers:
        return None
    unlisted |= filtered_later & readers
    by_column: dict[str, set[str]] = {}
    for (_, columns, _), tasks in found.items():
        for column in columns:
            by_column.setdefault(column, set()).update(tasks)

    def order(item: tuple[tuple, set[str]]) -> tuple:
        (text, columns, others), tasks = item
        widest = min(((-len(by_column[c]), c) for c in columns), default=(0, ""))
        return (*widest, -len(tasks), text, others)

    return {
        "readers": sorted(readers),
        "conditions": [
            {"expression": text, "columns": list(columns),
             **({"other_tables": list(others)} if others else {}), "tasks": sorted(tasks)}
            for (text, columns, others), tasks in sorted(found.items(), key=order)
        ],
        **({"not_listed": sorted(unlisted)} if unlisted else {}),
    }


def _join_conditions(table: str, tables: set[str], rule: dict) -> tuple[list[tuple[str, str]], bool]:
    """``([(condition, column of table)], whether nothing else in this ON may hold it)``."""
    extra = [str(text) for text in rule.get(facts.EXTRA_CONDITIONS) or []]
    sides = {bare_table(str(name)) for name in (rule.get("left"), rule.get("right")) if name}
    if table not in tables | sides:
        return [], True
    pinned = facts.right_side_comparisons(rule) if rule.get("right") == table else []
    # The table joined to something read from itself: `p.wk = m.latest`.
    itself = len(tables) == 1 and not extra
    return pinned, len(pinned) == len(extra) and not itself


def _may_hold(table: str, tables: set[str], rule: dict) -> bool:
    """Whether a filter on no table may still pick ``table``'s rows: it reads the table above
    a ranking or LIMIT, or a computed column nobody traced to one table."""
    if any(bare_table(name.rsplit(".", 1)[0]) == table
           for name in rule.get("columns_after_row_selection") or []):
        return True
    return not tables and not rule.get(facts.ON_NO_TABLE)


def _unqualified(text: str) -> str:
    """``text`` without its one qualifier; kept as written when it has several (a self join
    needs them) or does not parse."""
    node = parse_expression(text)
    if node is None:
        return text
    qualifiers = {column.table for column in node.find_all(exp.Column) if column.table}
    if len(qualifiers) != 1:
        return text
    (name,) = qualifiers
    # Only outside string literals: `'p.x'` is a value.
    pieces = _STRING.split(text)
    return "".join(piece if index % 2 else _qualifier(name).sub("", piece)
                   for index, piece in enumerate(pieces))


_STRING = re.compile(r"('(?:[^'\\]|\\.|'')*')")


def _qualifier(name: str) -> re.Pattern:
    return re.compile(rf"(?<![\w`.])`?{re.escape(name)}`?\.(?=[`\w])", re.IGNORECASE)
