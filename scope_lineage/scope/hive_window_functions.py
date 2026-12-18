"""Normalize the legacy Hive two-argument ``last_value`` / ``first_value`` form.

Old Hive scripts carry ``last_value(odate, false) OVER (...)`` where the second
argument controls whether nulls are ignored.  sqlglot's Hive/Spark grammar accepts only
one argument and raises ``ParseError``, which drops the whole SELECT (and with it the
target's column lineage).  The second argument changes null handling, not which source
column the value comes from; for lineage purposes it is removed for parsing and the
repair is disclosed by the caller.
"""

from __future__ import annotations

import re

__all__ = ["repair_two_arg_window_functions"]

_FUNCTION = re.compile(r"(?i)\b(last_value|first_value)\s*\(")
_BOOL = {"true", "false"}


def _skip_literal_or_comment(sql: str, i: int) -> int | None:
    """Return the position after a string/quoted identifier/comment starting at ``i``."""
    if sql.startswith("--", i):
        end = sql.find("\n", i + 2)
        return len(sql) if end < 0 else end + 1
    if sql.startswith("/*", i):
        end = sql.find("*/", i + 2)
        return len(sql) if end < 0 else end + 2
    if sql[i] in ("'", '"', "`"):
        quote = sql[i]
        j = i + 1
        while j < len(sql):
            ch = sql[j]
            if ch == "\\":
                j += 2
                continue
            if ch == quote:
                if j + 1 < len(sql) and sql[j + 1] == quote:
                    j += 2
                    continue
                return j + 1
            j += 1
        return len(sql)
    return None


def _matching_paren(sql: str, open_pos: int) -> int | None:
    depth = 0
    i = open_pos
    while i < len(sql):
        skipped = _skip_literal_or_comment(sql, i)
        if skipped is not None:
            i = skipped
            continue
        ch = sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _top_level_comma(sql: str, open_pos: int, close_pos: int) -> int | None:
    depth = 0
    comma = None
    i = open_pos + 1
    while i < close_pos:
        skipped = _skip_literal_or_comment(sql, i)
        if skipped is not None:
            i = skipped
            continue
        ch = sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            if comma is not None:
                return None
            comma = i
        i += 1
    return comma


def repair_two_arg_window_functions(sql: str) -> tuple[str, tuple[str, ...]]:
    """Remove the boolean second argument from ``last_value`` / ``first_value`` calls."""
    edits: list[tuple[int, int]] = []
    repaired: list[str] = []
    i = 0
    while i < len(sql):
        skipped = _skip_literal_or_comment(sql, i)
        if skipped is not None:
            i = skipped
            continue
        match = _FUNCTION.match(sql, i)
        if match is None:
            i += 1
            continue
        name = match.group(1).lower()
        open_pos = match.end() - 1
        close_pos = _matching_paren(sql, open_pos)
        if close_pos is None:
            i = match.end()
            continue
        comma = _top_level_comma(sql, open_pos, close_pos)
        if comma is not None:
            second = sql[comma + 1:close_pos].strip().lower()
            if second in _BOOL:
                edits.append((comma, close_pos))
                repaired.append(name)
        i = close_pos + 1
    if not edits:
        return sql, ()
    out, cursor = [], 0
    for start, end in edits:
        out.append(sql[cursor:start])
        cursor = end
    out.append(sql[cursor:])
    return "".join(out), tuple(repaired)
