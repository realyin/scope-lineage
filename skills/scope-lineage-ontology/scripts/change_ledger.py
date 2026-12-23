"""Read a run's change ledger (``$RUN/changes/``, written by ``scope-lineage catalog changes``).

The runbook's scripts only read it; the command writes it. ``RUN/changes/`` holds one record
per change, numbered without a gap; a catalog directory says which of them it contains in a
hidden file, ``.changes-applied``. A run without ``changes/`` has no ledger: every function
answers "none" and the scripts behave as they did before there was one. Standard library only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MARK = ".changes-applied"
TXN = ".txn"      # there while a change is being put in place; the next command finishes it
RECORD = re.compile(r"^(\d{4,})-(change|undo|replay)\.json$")


class Broken(Exception):
    """The ledger or a mark cannot be read; the text says which file."""


def files(changes: Path) -> list[Path]:
    """The records in order. ``Broken`` when one is missing or a file is not a record."""
    if not changes.is_dir():
        return []
    found = [path for path in changes.glob("*.json") if not path.name.startswith(".")]
    strange = [path.name for path in found if not RECORD.match(path.name)]
    if strange:
        raise Broken(f"{changes}: not a record: {', '.join(sorted(strange))}")
    found.sort(key=lambda path: int(path.name.split("-", 1)[0]))
    for expected, path in enumerate(found, 1):
        if int(path.name.split("-", 1)[0]) != expected:
            raise Broken(f"{changes}: record {expected:04d} is missing")
    return found


def records(changes: Path) -> list[dict]:
    loaded = []
    for path in files(changes):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            assert isinstance(record["seq"], int) and isinstance(record["effects"], list)
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            raise Broken(f"{path}: not a readable record") from None
        loaded.append(record)
    return loaded


def through(catalog: Path) -> int:
    """How many records a catalog directory says it contains; 0 when it says nothing."""
    path = catalog / MARK
    if not path.is_file():
        return 0
    try:
        return int(json.loads(path.read_text(encoding="utf-8"))["through"])
    except (OSError, ValueError, KeyError, TypeError):
        raise Broken(f"{path}: not readable") from None


def address(target: dict) -> str:
    """One text per object: its id; for the ones without an id, what the runbook calls them."""
    kind = target.get("kind")
    if kind == "binding":
        return f"{target.get('table')}.{target.get('column')}".lower()
    if kind == "table":
        return str(target.get("table")).lower()
    if kind == "report":  # a table may have a report and a representation: two objects
        return f"report {target.get('table')}".lower()
    if kind == "code_value":
        return f"{target.get('code_set')}={target.get('value')}"
    if "id" in target:
        return str(target["id"])
    return " -> ".join(str(value) for key, value in target.items() if key != "kind")


def standing(loaded: list[dict]) -> dict[str, tuple[str, dict, int]]:
    """``address -> (added | removed, target, seq)`` for the objects the changes in force added
    or removed. An undone change does not count, nor what a replay left to the drafts."""
    off: set[int] = set()
    for record in reversed(loaded):
        if record["seq"] not in off and "undoes" in record:
            off.add(record["undoes"])
    found: dict[str, tuple[str, dict, int]] = {}
    merged: dict[str, set[int]] = {}  # old id -> the changes that merged or moved it
    for record in loaded:
        if "replay" in record:
            for decision in record["replay"].get("decisions") or []:
                if decision.get("take") == "base" and "field" not in decision:
                    found.pop(address(decision["target"]), None)
                    for name in [n for n, (_c, _t, seq) in found.items() if seq in merged.get(address(decision["target"]), ())]:
                        del found[name]  # a merge or move given up goes whole
        elif record["seq"] not in off and "undoes" not in record:
            for redirect in record.get("redirects") or []:
                merged.setdefault(redirect["from"], set()).add(record["seq"])
            for effect in record["effects"]:
                if effect["change"] != "updated":
                    found[address(effect["target"])] = (effect["change"], effect["target"], record["seq"])
    return found
