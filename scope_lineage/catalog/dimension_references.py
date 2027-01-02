"""The dimension tables a run's column comments name, as leads to concepts nobody drafted.

A comment often says where a code is explained: ``dim.dim_branch[branch_cd]``, or the same as
``dim.dim_branch.branch_cd``. When columns of two tables or more name one dimension, they hold
the key of one business object, whether or not the run has a table of it. Each such dimension is
listed with its key and the columns; whether it becomes a concept is the drafter's call, and
``catalog_check`` asks for an answer to each.

A name counts when its database is ``dim`` or it starts with ``dim_``. Three kinds are not an
object and are left out:

- a dictionary of many code sets: somewhere it is named with a condition (``[type=OrderStatus]``);
- a calendar: at least half the columns naming it are times;
- a combination of objects: somewhere its key is several columns (``[item_cd+shop_no]``).

Comments misspell names. Two names with the same key that differ by a few letters are one
dimension, under the name used most (``spellings`` lists them all); with no key to compare,
the names must be closer still.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from difflib import SequenceMatcher
from typing import Optional

__all__ = ["dimension_references", "reference_lines"]

_NAME = re.compile(
    r"(?<![A-Za-z0-9_.])(?:(?P<db>[A-Za-z]\w*)\.)?(?P<name>[A-Za-z]\w*)(?:\.(?P<key>[A-Za-z]\w*))?"
    r"(?:\s*\[(?P<inside>[^\]]*)\])?", re.ASCII)
# ``dim_dict:dict_type='OrderStatus'``: the condition written after the name
_CONDITION = re.compile(r"\s*[:：,，]?\s*(?:where\s+)?[A-Za-z_]\w*\s*=\s*['\"\w]", re.ASCII | re.IGNORECASE)
_ALIKE_WITH_KEY = 0.8
_ALIKE_WITHOUT_KEY = 0.9
_LEAST_TABLES = 2


def dimension_references(columns: Iterable[tuple[str, str, Optional[str], Sequence[str]]]) -> list[dict]:
    """``[{table, key?, spellings?, columns, tables}]``, most tables first, of
    ``(db.table, column, category, its texts)``."""
    named: dict[str, dict] = {}
    for table, column, category, texts in columns:
        for text in texts:
            for name, key, kind in _references(str(text or "")):
                slot = named.setdefault(name, {"columns": {}, "keys": {}, "left_out": False})
                slot["columns"][f"{table}.{column}"] = (table, category)
                slot["left_out"] |= kind != "object"
                if key:
                    slot["keys"][key] = slot["keys"].get(key, 0) + 1
    found = []
    for names in _merged(named):
        slots = [named[name] for name in names]
        at = {column: said for slot in slots for column, said in slot["columns"].items()}
        tables = {table for table, _ in at.values()}
        times = sum(category == "time" for _, category in at.values())
        if any(slot["left_out"] for slot in slots) or 2 * times >= len(at) or len(tables) < _LEAST_TABLES:
            continue
        key = _key(*slots)
        found.append({"table": names[0], **({"key": key} if key else {}),
                      **({"spellings": sorted(names)} if len(names) > 1 else {}),
                      "columns": sorted(at), "tables": len(tables)})
    return sorted(found, key=lambda entry: (-entry["tables"], entry["table"]))


def _references(text: str) -> Iterable[tuple[str, Optional[str], str]]:
    """``(name, key, "object" | "dictionary" | "combination")`` for each dimension named."""
    for match in _NAME.finditer(text):
        database, name, key = match["db"], match["name"], match["key"]
        if database and database.lower().startswith("dim_") and not key:
            database, name, key = None, database, name  # dim_branch.branch_cd
        if not name.lower().startswith("dim_") and (database or "").lower() != "dim":
            continue
        kind, inside = "object", (match["inside"] or "").strip()
        if "=" in inside or _CONDITION.match(text, match.end()):
            kind = "dictionary"
        elif re.search(r"[+,，、]", inside):
            kind = "combination"
        elif re.fullmatch(r"[A-Za-z]\w*", inside, re.ASCII):
            key = inside
        # the database is often left out; ``dim`` is where such a name lives
        yield f"{database or 'dim'}.{name}".lower(), key.lower() if key else None, kind


def _key(*slots: dict) -> Optional[str]:
    counts: dict[str, int] = {}
    for slot in slots:
        for key, times in slot["keys"].items():
            counts[key] = counts.get(key, 0) + times
    return min(counts, key=lambda key: (-counts[key], key)) if counts else None


def _merged(named: dict[str, dict]) -> list[list[str]]:
    """The names grouped by dimension, the one most columns use first in its group."""
    groups: list[list[str]] = []
    for name in sorted(named, key=lambda n: (-len(named[n]["columns"]), n)):
        home = next((group for group in groups if _same(group[0], name, named)), None)
        if home is None:
            groups.append([name])
        else:
            home.append(name)
    return groups


def _same(one: str, other: str, named: dict[str, dict]) -> bool:
    keys = _key(named[one]), _key(named[other])
    if None not in keys and keys[0] != keys[1]:
        return False
    least = _ALIKE_WITHOUT_KEY if None in keys else _ALIKE_WITH_KEY
    return SequenceMatcher(None, one.split(".")[-1], other.split(".")[-1], autojunk=False).ratio() >= least


def reference_lines(references: list[dict]) -> list[str]:
    """The digest page's section."""
    lines = [f"## Dimension tables the columns name ({len(references)})", "",
             "Leads to concepts: columns of several tables hold the key of one object, as their comments "
             "say. Answer each: a concept, or a skip line with the reason.", ""]
    for entry in references:
        key = f" [{entry['key']}]" if entry.get("key") else ""
        also = [name for name in entry.get("spellings") or [] if name != entry["table"]]
        spelled = f" (also spelled {', '.join(also)})" if also else ""
        lines.append(f"- {entry['table']}{key}{spelled}: {entry['tables']} table(s) -- {', '.join(entry['columns'])}")
    return lines + [""]
