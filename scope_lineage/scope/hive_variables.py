"""Resolve Hive ``SET var=value`` references in later statements.

Hive scripts commonly parameterise a table name (or partition value) with a session
variable::

    SET tardb = flt_predb;
    SET tartable = target_df;
    INSERT OVERWRITE TABLE ${tardb}.${tartable} SELECT id FROM db.src;

sqlglot parses ``SET`` as a control statement but does not substitute variables; the
INSERT target remains ``@tardb.@tartable`` (or a pair of placeholders) and loses its
physical table identity.  This pass substitutes simple assignments in statement order,
leaving the ``SET`` statements themselves in the script as control statements.

Only variables that a preceding ``SET`` explicitly defines are replaced, so scheduler
parameters such as ``${clock.format("yyyyMMdd")}`` stay untouched for the existing
spliced-parameter handling.
"""

from __future__ import annotations

import re

import sqlglot
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

from ._constants import DIALECT

__all__ = ["substitute_hive_variables"]

_ASSIGNMENT = re.compile(r"^\s*SET\s+(?:hivevar\s*:\s*)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$", re.IGNORECASE | re.DOTALL)
_VAR_REF = re.compile(r"\$\{([A-Za-z_]\w*)\}")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _statement_segments(sql: str, tokens) -> list[tuple[int, int, list]]:
    """Character spans and tokens of top-level statements, preserving whitespace/comments."""
    spans: list[tuple[int, int, list]] = []
    start = 0
    current = []
    for token in tokens:
        current.append(token)
        if token.token_type == TokenType.SEMICOLON:
            spans.append((start, token.end + 1, current))
            start = token.end + 1
            current = []
    if start < len(sql) or current:
        spans.append((start, len(sql), current))
    return spans


def _assignment(text: str) -> tuple[str, str] | None:
    match = _ASSIGNMENT.match(text.strip().rstrip(";"))
    if match is None:
        return None
    return match.group(1), _strip_quotes(match.group(2))


def substitute_hive_variables(sql: str) -> tuple[str, tuple[str, ...]]:
    """Return ``(rewritten_sql, substituted_variable_names)``.

    Variables are applied in statement order, so a later ``SET`` overrides an earlier
    one only for statements that follow it.  If the text cannot be tokenized the
    original SQL is returned unchanged.
    """
    try:
        tokens = sqlglot.tokenize(sql, dialect=DIALECT)
    except SqlglotError:
        return sql, ()

    variables: dict[str, str] = {}
    substituted: list[str] = []
    out: list[str] = []
    cursor = 0
    for start, end, statement_tokens in _statement_segments(sql, tokens):
        out.append(sql[cursor:start])
        segment = sql[start:end]
        first = statement_tokens[0] if statement_tokens else None
        if first is not None and first.token_type == TokenType.SET:
            assignment = _assignment(sql[first.start:end])
            if assignment is not None:
                variables[assignment[0]] = assignment[1]
            out.append(segment)
        else:
            if variables:
                def repl(match: re.Match) -> str:
                    name = match.group(1)
                    if name not in variables:
                        return match.group(0)
                    if name not in substituted:
                        substituted.append(name)
                    return variables[name]

                segment = _VAR_REF.sub(repl, segment)
            out.append(segment)
        cursor = end
    out.append(sql[cursor:])
    return "".join(out), tuple(substituted)
