"""The column pairs the platform's tasks join tables on (``--table-profiles``).

:mod:`.catalog_profile_evidence` files the joins that fit a relation. Two readings of the
same joins are made here, each with its own place in the document:

- ``evidence.table_joins``: for every two different catalog tables, each column pair and how
  many tasks join on it, whether or not a relation or an identifier backs it. ``context``
  and ``check-sql`` order the pairs the catalog backs by it.
- ``evidence.relations[rel].outside_joins``: joins from one end's table to a table the
  catalog does not hold. A join counts when our column is a ``foreign_identifier`` of the
  other end and the outside column is how that identifier, and no other, is spelled. What the
  outside table is cannot be read from the catalog, so the tables that plainly are not about
  the other end are left out: one joined on another identifier too, one a join check found
  several rows a key in, and one only a single catalog table joins (a one-off list of keys).
  It stays weaker than a join between two catalog tables, and is never mixed with one.

Columns that partition a table, or that the catalog binds as ``technical``, are left out of
both. A count says how people join. It proves neither a meaning nor a cardinality.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from ..catalog.digest import bare_table

__all__ = ["outside_joins", "table_joins", "technical_column"]


def technical_column(catalog, profiles: Mapping, table: str, column: str) -> bool:
    """Whether the platform partitions ``table`` by ``column`` or the catalog binds it as technical."""
    platform = (profiles.get(table) or {}).get("platform") or {}
    if column in {str(c).lower() for c in platform.get("partition_columns") or []}:
        return True
    rep = catalog.reps.get(table) or {}
    return any(b["column"].lower() == column and b["to"] == "technical" for b in rep.get("bindings") or [])


def _joins(catalog, profiles: Mapping):
    """``(table, target, [(own, target's)], join)`` for the profiled tables of the catalog."""
    for table, profile in sorted(profiles.items()):
        if table not in catalog.reps:
            continue
        for join in profile["usage"].get("joins") or []:
            target = bare_table(join["target"])
            pairs = [(str(a).lower(), str(b).lower()) for a, b in join["pairs"]]
            yield table, target, [
                (a, b) for a, b in pairs
                if not technical_column(catalog, profiles, table, a)
                and not technical_column(catalog, profiles, target, b)], join


def table_joins(catalog, profiles: Mapping) -> list[dict]:
    """``evidence.table_joins``, most joined tables first; a task counts once a pair, from
    whichever of the two tables it was read."""
    found: dict[tuple, dict[tuple, set]] = {}
    for table, target, pairs, join in _joins(catalog, profiles):
        if target not in catalog.reps or target == table or not join["task_ids"]:
            continue
        for a, b in pairs:
            (left_table, left), (right_table, right) = sorted([(table, a), (target, b)])
            key = (f"{left_table}.{left}", f"{right_table}.{right}")
            found.setdefault((left_table, right_table), {}).setdefault(key, set()).update(join["task_ids"])
    listed = [{
        "tables": list(tables),
        "tasks": len(set().union(*by_pair.values())),
        "by_pair": [{"left": left, "right": right, "tasks": len(tasks)} for (left, right), tasks in
                    sorted(by_pair.items(), key=lambda item: (-len(item[1]), item[0]))],
    } for tables, by_pair in found.items()]
    return sorted(listed, key=lambda entry: (-entry["tasks"], entry["tables"]))


def outside_joins(catalog, profiles: Mapping, checks: Mapping) -> dict[str, dict]:
    """``{relation id: {tasks, by_pair}}`` of the joins to tables outside the catalog.
    ``checks`` is what ``pair_checks`` found."""
    bindings = {(table, b["column"].lower()): b for table, rep in catalog.reps.items() for b in rep["bindings"]
                if b["column"] in catalog.identifying[table]}
    joined_on: dict[str, set] = {}            # outside table -> the identifiers joined on
    joined_by: dict[str, set] = {}            # outside table -> the catalog tables that join it
    hits: dict[tuple, dict] = {}              # (relation, own, theirs, identifier) -> {tasks, types}
    for table, target, pairs, join in _joins(catalog, profiles):
        if target in catalog.reps or not join["task_ids"]:
            continue
        for own, theirs in pairs:
            binding = bindings.get((table, own))
            if binding is None:
                continue
            joined_on.setdefault(target, set()).add(binding["ref"])
            joined_by.setdefault(target, set()).add(table)
            near, far = f"{table}.{own}", f"{target}.{theirs}"
            relation = _carried_relation(catalog, table, binding)
            check = checks.get(tuple(sorted((near, far))))
            if relation is None or _spelled_as(catalog, target, theirs) != {binding["ref"]} \
                    or (check and not check["unique"][far]):
                continue
            slot = hits.setdefault((relation, near, far, binding["ref"]), {"tasks": set(), "types": set()})
            slot["tasks"].update(join["task_ids"])
            slot["types"].add(join["join_type"])
    by_relation: dict[str, list] = {}
    for (relation, near, far, identifier), slot in hits.items():
        outside = far.rpartition(".")[0]
        if joined_on[outside] == {identifier} and len(joined_by[outside]) > 1:
            by_relation.setdefault(relation, []).append((near, far, identifier, slot))
    return {relation: {
        "tasks": len(set().union(*(slot["tasks"] for *_, slot in entries))),
        "by_pair": [{"column": near, "outside_column": far, "identifier": identifier,
                     "tasks": len(slot["tasks"]), "join_types": sorted(slot["types"])}
                    for near, far, identifier, slot in
                    sorted(entries, key=lambda e: (-len(e[3]["tasks"]), e[0], e[1]))],
    } for relation, entries in sorted(by_relation.items())}


def _spelled_as(catalog, table: str, column: str) -> set:
    """The identifiers the outside column is a spelling of; one that names the table wins."""
    named = {ref for ref, spelt in catalog.spelled.items() if (table, column) in spelt}
    return named or {ref for ref, spelt in catalog.spelled.items() if (None, column) in spelt}


def _carried_relation(catalog, table: str, binding: Mapping) -> Optional[str]:
    """The one relation a foreign identifier of ``table`` carries to another concept: the one
    its binding names, or the only one it could be. None when several could be."""
    own, ref = catalog.reps[table]["concept"], binding.get("ref")
    if binding["to"] != "foreign_identifier" or ref in catalog.keys.get(own, set()):
        return None
    between = [r["id"] for r in catalog.relations if r["from"] != r["to"] and own in (r["from"], r["to"])
               and ref in catalog.keys.get(r["to"] if r["from"] == own else r["from"], set())]
    if binding.get("relation"):
        return binding["relation"] if binding["relation"] in between else None
    return between[0] if len(between) == 1 else None
