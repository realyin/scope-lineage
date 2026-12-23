"""Whether a query adds up rows of several copies that share one physical partition.

A representation's ``inner_snapshot`` names the column that tells the copies in one partition
apart (one ``dt`` that carries a copy per week). Pinning the partition alone reads them all, so
a SUM, COUNT or AVG counts each row once a copy. ``inner_snapshot_findings`` reads one
statement's facts (``scope.query_facts``) and reports, once a table:

- ``inner_snapshot_added_up``: the rows added up are the table's, and nothing holds the column
  to one value or groups by it.
- ``inner_snapshot_unchecked``: the same, but it cannot be told for sure -- the column has a
  condition or a GROUP BY the check cannot evaluate, the aggregate adds a computed column or a
  bare name no source can be named for, it is a COUNT DISTINCT (a key may or may not repeat from
  copy to copy), a window reads the column (it may keep the latest copy of each record), or the catalog itself says ``copies: unknown``.

One value is a literal, or an expression or subquery that reads no column of the query around
it. A read that takes nothing but the column and the partition only looks the value up.
Listing rows without adding them up, and window aggregates, are not judged.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import NamedTuple, Optional

from .aggregate_reads import (
    AggregateRead,
    added_columns,
    grouped_by,
    inner_scopes,
    is_column,
    limits_on,
    own_column,
    reads_added,
    unclear_on,
)

__all__ = ["inner_snapshot_findings"]


class _Copies(NamedTuple):
    table: str
    column: str
    copies: str  # many | unknown
    partitions: tuple


def inner_snapshot_findings(
    representation_of: Callable[[str], Optional[Mapping]],
    partitions_of: Callable[[Mapping], list[str]],
    statement: Mapping,
) -> list[dict]:
    """The findings of one statement; ``representation_of`` gives a table's representation."""

    def copies_of(table: str) -> Optional[_Copies]:
        rep = representation_of(table)
        found = (rep or {}).get("inner_snapshot")
        if not found or found["copies"] == "one":
            return None
        return _Copies(rep["table"], found["column"], found["copies"], tuple(partitions_of(rep)))

    if not any(copies_of(read["table"]) for read in statement["reads"]):
        return []
    scopes = {scope["id"]: scope for scope in statement["scopes"]}
    below: dict = {}
    sure: dict[str, tuple[_Copies, dict]] = {}
    unsure: dict[str, tuple[_Copies, dict]] = {}
    for scope in statement["scopes"]:
        for aggregate in scope["aggregates"]:
            for copies, added, certain in _judge(scopes, scope, aggregate, copies_of, below):
                found = sure if certain and copies.copies == "many" else unsure
                found.setdefault(copies.table, (copies, {}))[1][added] = None
    return [
        *(_finding("inner_snapshot_added_up", copies, list(added)) for copies, added in sure.values()),
        *(_finding("inner_snapshot_unchecked", copies, list(added))
          for table, (copies, added) in unsure.items() if table not in sure),
    ]


def _judge(scopes: Mapping, scope: Mapping, aggregate: Mapping, copies_of, below: dict) -> Iterator[tuple]:
    """``(copies, what is added up, whether that is certain)`` for each table one aggregate
    adds several copies of."""
    for ref, name in _added(scope, aggregate):
        if ref is not None and ref["targets"]:
            for table in dict.fromkeys(target["table"] for target in ref["targets"]):
                copies = copies_of(table)
                if copies is None or (aggregate["distinct"] and _is_about(ref, copies)):
                    continue
                reads = reads_added(scopes, scope, aggregate, ref, table)
                verdict = _verdict(reads, copies)
                if verdict is not None:
                    certain = verdict and not aggregate["distinct"] and not _ranked(scopes, reads, copies)
                    yield copies, name, certain
            continue
        # no physical column to go by: every read the aggregate stands on
        for table, read, direct in _reads_below(scopes, scope, aggregate, ref, below):
            copies = copies_of(table)
            if copies is None or (not direct and _only_looks_up(scopes, read, copies)):
                continue
            verdict = _verdict([read], copies)
            if verdict is not None:
                yield copies, name, verdict and direct and ref is None and not _ranked(scopes, [read], copies)


def _added(scope: Mapping, aggregate: Mapping) -> list[tuple[Optional[Mapping], str]]:
    """Each column added up with its name in the finding; None as the column of an aggregate
    that names none: ``COUNT(*)``, or a SUM of ones, which counts rows as well."""
    refs = added_columns(aggregate)
    if not refs:
        return [(None, "COUNT(*)" if aggregate["function"] == "COUNT" else f"{aggregate['function']}(常数)")]
    what = "DISTINCT " if aggregate["distinct"] else ""
    return [
        (ref, f"{aggregate['function']}({what}{ref['alias'] + '.' if ref['alias'] else ''}{ref['column']})")
        for ref in refs
    ]


def _is_about(ref: Mapping, copies: _Copies) -> bool:
    """Whether the column added up is the one that tells the copies apart: counting them."""
    return ref["column"].casefold() == copies.column.casefold()


def _verdict(reads: list[AggregateRead], copies: _Copies) -> Optional[bool]:
    """None when every read is held to one copy or the copies are kept apart by the GROUP BY;
    else whether several copies are added up for sure."""
    grouped = grouped_by(reads, copies.column)
    if grouped == "yes":
        return None
    loose = [read for read in reads if not _held(read, copies.column)]
    if not loose:
        return None
    return grouped == "no" and not any(
        _unreadable(tree, copies.column, read, near) for read in loose for tree, near in read.trees
    )


def _ranked(scopes: Mapping, reads: list[AggregateRead], copies: _Copies) -> bool:
    """Whether a window on the way to the aggregate reads the column."""
    within = [reads[0].scope, *inner_scopes(scopes, reads[0].scope)]
    return any(ref.get("window") and is_column(ref, copies.column, reads)
               for scope in within for ref in scope["refs"])


def _held(read: AggregateRead, column: str) -> bool:
    for tree, near in read.trees:
        values = _values(tree, column, read, near)
        if values is not None and len(values) <= 1:
            return True
    return False


def _values(tree: Mapping, column: str, read: AggregateRead, near: bool) -> Optional[set]:
    """The values the condition leaves the column, or None when it may leave any."""
    op = tree["op"]
    if op in ("and", "or"):
        sides = [_values(arg, column, read, near) for arg in tree["args"]]
        if op == "or":
            return None if None in sides else sides[0] | sides[1]
        known = [side for side in sides if side is not None]
        return min(known, key=len) if known else None
    if op in ("=", "in", "is_null") and own_column(tree["ref"], column, read, near):
        return set(tree["values"])
    if op == "opaque" and tree.get("single") and own_column(tree["single"], column, read, near):
        return {id(tree)}  # one value, whichever it is
    return None


def _unreadable(tree: Mapping, column: str, read: AggregateRead, near: bool) -> bool:
    if tree["op"] == "like":
        return own_column(tree["ref"], column, read, near)
    if tree["op"] in ("and", "or", "not"):
        return any(_unreadable(arg, column, read, near) for arg in tree["args"])
    return unclear_on(tree, column, read, near)


# ------------------------------------------------- reads no column leads down to


def _reads_below(
    scopes: Mapping, scope: Mapping, aggregate: Mapping, ref: Optional[Mapping], below: dict
) -> Iterator[tuple[str, AggregateRead, bool]]:
    """``(table, read, whether the aggregate's own scope reads it)``, each read with the
    conditions between it and the aggregate. ``below`` keeps what was walked."""
    filters = [(tree, True) for tree in aggregate["filters"]]
    dropped = {join["alias"] for join in scope["joins"] if "SEMI" in join["kind"] or "ANTI" in join["kind"]}
    for alias in scope["sources"]:
        if alias in dropped or (ref is not None and ref["alias"] not in (None, alias)):
            continue
        near = (*filters, *((tree, True) for tree in limits_on(scope, alias)))
        for table, read_id, trees in _below(scopes, scope, alias, below):
            far = ((tree, False) for tree in trees)
            yield table, AggregateRead(read_id, scope, alias, (*near, *far)), read_id == f"{scope['id']}:{alias}"


def _below(scopes: Mapping, scope: Mapping, alias: str, below: dict) -> list[tuple]:
    """``(table, read, the conditions under this source)`` for each read behind one source,
    each once: a CTE joined to itself again and again is still one read of the table."""
    key = (scope["id"], alias)
    if key in below:
        return below[key]
    below[key] = []  # what a recursive CTE finds when it comes back to itself
    source = scope["sources"][alias]
    if source.get("table"):
        below[key] = [(source["table"], f"{scope['id']}:{alias}", ())]
        return below[key]
    found: dict = {}
    for inner in (scopes[name] for name in source.get("scopes") or [] if name in scopes):
        for name in inner["sources"]:
            limits = limits_on(inner, name)
            for table, read_id, trees in _below(scopes, inner, name, below):
                every = {id(tree): tree for tree in (*limits, *trees)}
                found[(read_id, *sorted(every))] = (table, read_id, tuple(every.values()))
    below[key] = list(found.values())
    return below[key]


def _only_looks_up(scopes: Mapping, read: AggregateRead, copies: _Copies) -> bool:
    """Whether the scope takes nothing from the table but the column and the partition."""
    owner, _, alias = read.read.partition(":")
    if scopes[owner]["star"]:
        return False
    taken = {
        ref["column"].casefold() for ref in scopes[owner]["refs"] if ref["alias"] in (None, alias)
    }
    column = copies.column.casefold()
    return column in taken and taken <= {column, *(c.casefold() for c in copies.partitions)}


# ------------------------------------------------------------------- wording


def _finding(rule: str, copies: _Copies, added: list[str]) -> dict:
    table, column = copies.table, copies.column
    if rule == "inner_snapshot_added_up":
        message = (
            f"{table} 的一个分区里有多份快照，用 {column} 区分。这里没有把 {column} 限定成一个值，"
            f"各份的行会加在一起重复计算。把它限定成一个值，或按它分组。"
        )
    elif copies.copies == "unknown":
        message = (
            f"{table} 的一个分区里可能有多份快照，用 {column} 区分，目录还没有确认。先查一个分区里 {column} "
            f"有几个取值；不止一个而且各份的行会重复时，加总前把它限定成一个值，或按它分组。"
        )
    else:
        message = (
            f"{table} 的一个分区里有多份快照，用 {column} 区分。看不出这里的加总是不是只取了一份，"
            f"请自己核对：{column} 要限定成一个值，或按它分组。"
        )
    return {"rule": rule, "table": table, "column": column, "message": message, "added": added,
            "catalog": {"inner_snapshot": {"column": column, "copies": copies.copies}}}
