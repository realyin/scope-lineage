"""``catalog_check.py``'s finding on dimension tables nobody drafted a concept for. Standard
library only; the kind is described in ``catalog_check.py``."""

from __future__ import annotations

import re

_SHOWN = 6


def findings(ontology: dict, digest: dict | None, changes: str) -> list[str]:
    if digest is None:
        return []
    return _dimensions(ontology, digest, changes)


def _dimensions(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``dimension_without_concept``: no column naming the dimension is bound to an identifier."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+concept\s+skip", changes)}
    keys = {f"{rep['table']}.{b['column']}".lower() for rep in ontology.get("representations") or []
            for b in rep.get("bindings") or [] if b.get("to") in ("identifier", "foreign_identifier")}
    found = []
    for entry in digest.get("dimension_references") or []:
        columns = entry["columns"]
        if skipped & {name.lower() for name in [entry["table"], *(entry.get("spellings") or [])]}:
            continue
        if any(column.lower() in keys for column in columns):
            continue
        found.append(
            f"dimension_without_concept  {entry['table']}：{entry['tables']} 张表的列注释写明取值在这张维表里"
            f"（{_some(columns)}），却没有一列绑成标识——它说的对象没有概念。建概念和标识符、把这些列改绑 "
            f"foreign_identifier；不是业务对象的，在 catalog_changes.md 写一行 `{entry['table']} concept skip: <理由>`")
    return found


def _some(items: list[str]) -> str:
    more = f" 等 {len(items)} 个" if len(items) > _SHOWN else ""
    return "、".join(items[:_SHOWN]) + more
