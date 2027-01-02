"""Whether the answers the drafter owed are there, and true: ``catalog_check.py``'s findings on
dimension tables nobody drafted a concept for, and on skip reasons that point at a place where
nothing stands. Standard library only; the kinds are described in ``catalog_check.py``."""

from __future__ import annotations

import re

_SHOWN = 6


def findings(ontology: dict, digest: dict | None, changes: str) -> list[str]:
    if digest is None:
        return []
    return _dimensions(ontology, digest, changes) + _reasons(ontology, digest, changes)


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


def _reasons(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``skip_reason_unfounded``: a rule left out because "the scope says it" that no scope line
    cites, or because "the derivation says it" on a table where no derivation does."""
    tables = {str(t.get("table") or "").lower(): t for t in digest.get("tables") or []}
    bound = {rep["table"].lower(): rep.get("bindings") or [] for rep in ontology.get("representations") or []}
    marked = any(rule.get("in_scope") for t in tables.values() for rule in t.get("rules") or [])
    wrong: dict[tuple, list[str]] = {}
    for table, rule_id, reason in re.findall(r"([\w.]+)#(r\d+)`?\s+skip\s*[:：]?([^\n]*)", changes):
        entry = tables.get(table.lower())
        rule = next((r for r in (entry or {}).get("rules") or [] if r["id"] == rule_id), None)
        if rule is None:
            continue
        if re.search(r"\bscope\b", reason, re.ASCII | re.IGNORECASE):
            # a digest written before rules were marked can only say that there is no scope at all
            if not (rule.get("in_scope") if marked else entry.get("scope")):
                wrong.setdefault((table.lower(), "scope"), []).append(rule_id)
        elif re.search(r"\bderivation\b", reason, re.ASCII | re.IGNORECASE):
            if not _derived(rule, entry, bound.get(table.lower(), [])):
                wrong.setdefault((table.lower(), "derivation"), []).append(rule_id)
    said = {"scope": "表语义的 scope 没有一条引用它们",
            "derivation": "绑定和表语义里，规则点到的列都没有 derivation"}
    return [
        f"skip_reason_unfounded  {table}：{_some(rules)} 的 skip 理由说口径在 {place}，{said[place]}——"
        f"读的人照理由去找会落空。逐条看：是业务口径的写成约束，不是的把理由改成真正的原因"
        for (table, place), rules in sorted(wrong.items())]


def _derived(rule: dict, entry: dict, bindings: list[dict]) -> bool:
    """Whether a column the rule names (any column, when it names none) has a derivation. A
    technical column (a load time) needs none: nobody looks for its definition."""
    held = {str(b.get("column") or "").lower(): bool(b.get("derivation")) for b in bindings}
    for key, value in entry.items():
        if key.endswith("_columns") and isinstance(value, list):
            for column in value:
                if isinstance(column, dict):
                    name = str(column.get("column") or "").lower()
                    held[name] = held.get(name, False) or bool(column.get("derivation"))
                else:
                    held[str(column).lower()] = True
    named = set(re.findall(r"[a-z_]\w*", str(rule.get("text") or "").lower(), re.ASCII)) & held.keys()
    return any(held[name] for name in named or held)


def _some(items: list[str]) -> str:
    more = f" 等 {len(items)} 个" if len(items) > _SHOWN else ""
    return "、".join(items[:_SHOWN]) + more
