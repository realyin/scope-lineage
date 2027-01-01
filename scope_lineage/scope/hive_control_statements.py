"""Hive session/metadata statements that do not change relation lineage.

Hive scripts routinely start with ``ADD JAR``, ``CREATE TEMPORARY FUNCTION``, ``ADD FILE``
or a partition repair before their INSERT.  These statements modify the session or table
metadata, not the set of columns a relation carries.  Leaving them as ``unsupported``
turns an otherwise parseable script into a partial/failed task and emits warnings that
have nothing to do with lineage.

Only statements with no relation-lineage effect belong here.  Writes, schema-changing
ALTERs (rename/add/drop column) and relation drops stay on their existing paths, and so
does ``ALTER TABLE ... DROP PARTITION``: it deletes rows, so it is a row mutation
(:func:`is_partition_drop`), like ``TRUNCATE``.

ALTERs are judged on their parsed actions, never on the statement text, so the words
"add partition" inside a property value do not make an ALTER lineage-free.
"""

from __future__ import annotations

import re

from sqlglot import exp

__all__ = ["is_hive_control_statement", "is_partition_drop"]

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

# Looked up by name: an older sqlglot without the node simply never matches.
_ADD_PARTITION = getattr(exp, "AddPartition", None)
_DROP_PARTITION = getattr(exp, "DropPartition", None)
# sqlglot folds ALTER with ${param} / IF EXISTS into Command, not exp.Alter.
_ALTER_DROP_PARTITION_CMD = re.compile(
    r"(?is)^ALTER\s+TABLE\s+\S+\s+DROP\s+(?:IF\s+EXISTS\s+)?PARTITION\b"
)
_ALTER_ADD_PARTITION_CMD = re.compile(
    r"(?is)^ALTER\s+TABLE\s+\S+\s+ADD\s+(?:IF\s+NOT\s+EXISTS\s+)?PARTITION\b"
)


def _alter_actions_are(tree: exp.Expression, node_type) -> bool:
    if node_type is None or not isinstance(tree, exp.Alter):
        return False
    actions = tree.args.get("actions") or []
    return bool(actions) and all(isinstance(action, node_type) for action in actions)


def is_partition_drop(tree: exp.Expression) -> bool:
    """Whether ``tree`` is ``ALTER TABLE ... DROP [IF EXISTS] PARTITION ...``."""
    if _alter_actions_are(tree, _DROP_PARTITION):
        return True
    if isinstance(tree, exp.Command):
        return bool(_ALTER_DROP_PARTITION_CMD.match(str(tree.this or "").strip()))
    return False


def is_hive_control_statement(tree: exp.Expression) -> bool:
    """Whether ``tree`` is a Hive session/metadata statement that carries no lineage."""
    if tree is None:
        return False
    if isinstance(tree, exp.Command):
        command = str(tree.this or "").strip().upper()
        if _ALTER_ADD_PARTITION_CMD.match(command):
            return True
        return any(command == item or command.startswith(item + " ") for item in _CONTROL_COMMANDS)
    if isinstance(tree, exp.Create):
        return str(tree.args.get("kind") or "").strip().upper() == "FUNCTION"
    if isinstance(tree, exp.Analyze):
        return True
    if isinstance(tree, exp.Alter):
        return _alter_actions_are(tree, _ADD_PARTITION)
    return False
