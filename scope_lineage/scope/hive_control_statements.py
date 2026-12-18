"""Hive session/metadata statements that do not change relation lineage.

Hive scripts routinely start with ``ADD JAR``, ``CREATE TEMPORARY FUNCTION``, ``ADD FILE``
or a partition repair before their INSERT.  These statements modify the session or table
metadata, not the set of columns a relation carries.  Leaving them as ``unsupported``
turns an otherwise parseable script into a partial/failed task and emits warnings that
have nothing to do with lineage.

Only statements with no relation-lineage effect belong here.  Writes, schema-changing
ALTERs (rename/add/drop column) and relation drops stay on their existing paths.
"""

from __future__ import annotations

import re

from sqlglot import exp

from ._constants import DIALECT

__all__ = ["is_hive_control_statement"]

_CONTROL_COMMANDS = (
    "ADD JAR",
    "ADD FILE",
    "ADD ARCHIVE",
    "DELETE JAR",
    "DELETE FILE",
    "LIST JAR",
    "LIST FILE",
    "MSCK",
    "ANALYZE",
    "RESET",
)

_PARTITION_ALTER = re.compile(
    r"(?is)\b(?:ADD|DROP)\s+(?:IF\s+NOT\s+EXISTS\s+)?PARTITIONS?\b"
    r"|\bRECOVER\s+PARTITIONS\b"
)


def is_hive_control_statement(tree: exp.Expression) -> bool:
    """Whether ``tree`` is a Hive session/metadata statement that carries no lineage."""
    if tree is None:
        return False
    if isinstance(tree, exp.Command):
        command = str(tree.this or "").strip().upper()
        return any(command == item or command.startswith(item + " ") for item in _CONTROL_COMMANDS)
    if isinstance(tree, exp.Create):
        return str(tree.args.get("kind") or "").strip().upper() == "FUNCTION"
    if isinstance(tree, exp.Analyze):
        return True
    if isinstance(tree, exp.Alter):
        return bool(_PARTITION_ALTER.search(tree.sql(dialect=DIALECT)))
    return False
