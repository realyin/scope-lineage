"""Columns the lineage takes from one and the same source column while the catalog binds them
apart: ``catalog_check.py --lineage``'s ``same_source_bound_apart``.
Standard library only; the kind is described in ``catalog_check.py``."""

from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path

IDENTIFIER_BINDINGS = ("identifier", "foreign_identifier")


class NoLineage(Exception):
    """The folder holds no lineage to compare with."""


def _bare(table: str) -> str:
    """``db.table``, lower case: lineage names carry the catalog in front, the ontology's do not."""
    return ".".join(str(table).lower().split(".")[-2:])


def _source(row: dict) -> tuple[str, str] | None:
    """The one upstream column whose values ``row``'s column holds as they are; ``None`` when
    there is another source, a change on the way, a condition, or an incomplete trace. What the
    column already held (the table's prior state, or itself read back) is not another source."""
    here = (_bare(row.get("table") or ""), str(row.get("column") or "").lower())
    others = []
    for source in row.get("value_sources") or []:
        at = (_bare(source.get("table") or ""), str(source.get("column") or "").lower())
        if source.get("source_kind") != "prior_table_state" and at != here:
            others.append((source, at))
    if len(others) != 1 or row.get("value_condition_sources") or row.get("trace_complete") is False:
        return None
    source, at = others[0]
    if (
        source.get("source_kind") != "physical_field" or source.get("transform") != "DIRECT"
        or source.get("session_scoped")  # a temporary view: another task's may have the same name
    ):
        return None
    return at


def load(folder: Path) -> dict[tuple[str, str], tuple[str, str] | None]:
    """``(db.table, column) -> its one source column or None`` for every column the
    ``lineage.json`` files under ``folder`` write. A column written several times has a source
    only when every write takes it from the same one."""
    found: dict = {}
    for path in sorted(folder.rglob("lineage.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            raise NoLineage(f"{path} 不是合法的 JSON：{error}") from error
        for row in document.get("end_to_end_lineage") or []:
            at = (_bare(row.get("table") or ""), str(row.get("column") or "").lower())
            source = _source(row)
            found[at] = source if found.get(at, source) == source else None
    if not found:
        raise NoLineage(f"{folder} 下没有带 end_to_end_lineage 的 lineage.json：同源的列没查")
    return found


def findings(
    ontology: dict, sources: dict, changes: str, look: list[str], unread: list[str]
) -> list[str]:
    """The groups bound to two identifiers. To ``look``: the groups bound to two attributes of
    one concept, or to an identifier here and an attribute there; to ``unread``: the tables the
    lineage says nothing about."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+source\s+skip", changes)}
    written = {table for table, _column in sources}
    groups: dict = {}  # source column -> ref -> [(table, db.table.column, is identifier)]
    for representation in ontology.get("representations") or []:
        table = representation["table"]
        if _bare(table) not in written:
            unread.append(table)
        for binding in representation.get("bindings") or []:
            column, ref = str(binding.get("column") or ""), binding.get("ref")
            source = sources.get((_bare(table), column.lower()))
            at = f"{table}.{column}"
            if source and ref and at.lower() not in skipped:
                places = groups.setdefault(source, {}).setdefault(ref, [])
                places.append((table.lower(), at, binding.get("to") in IDENTIFIER_BINDINGS))
    joined = {
        frozenset((identifier.get("id"), other.get("identifier")))
        for identifier in ontology.get("identifiers") or [] for other in identifier.get("maps_to") or []
        if other.get("cardinality") == "one_to_one"
    }
    owner = {a["id"]: c["id"] for c in ontology.get("concepts") or [] for a in c.get("attributes") or []}
    counted = []
    for (table, column), refs in groups.items():
        apart: set[str] = set()  # identifiers bound apart
        listed: set[str] = set()  # the pairs a person looks at
        for a, b in combinations(refs, 2):
            if {place[0] for place in refs[a]} & {place[0] for place in refs[b]}:
                continue  # one table tells the two apart: a lookup table joined twice, on purpose
            kinds = (refs[a][0][2], refs[b][0][2])
            if all(kinds):
                if frozenset((a, b)) not in joined:
                    apart |= {a, b}
            elif any(kinds) or owner.get(a) == owner.get(b):
                listed |= {a, b}
        if apart:
            first = min(at for ref in apart for _table, at, _kind in refs[ref])
            counted.append(
                f"same_source_bound_apart  {table}.{column}：{_said(refs, apart)}——血缘里这些列都原样取自它，"
                f"是同一套编号，目录却绑到不同的标识符，按目录关联会对不上。改绑到同一个标识符（只看来源列，"
                f"别的表里的同名列可能是另一套编号）；确实要分开，在 catalog_changes.md 为其中一列写一行 "
                f"`{first} source skip: <理由>`"
            )
        if listed - apart:
            look.append(f"{table}.{column}：{_said(refs, listed)}")
    return counted


def _said(refs: dict, chosen: set[str]) -> str:
    return "；".join(
        f"{'、'.join(at for _table, at, _kind in places)} 绑到 {ref}" for ref, places in refs.items() if ref in chosen
    )
