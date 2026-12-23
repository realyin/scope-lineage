"""Which reads of a table an aggregate adds up, and what limits their rows.

Shared by the ``check-sql`` rules that judge a SUM, COUNT or AVG by the rows it adds up
(``report_rows``, ``inner_snapshot_rows``). Everything here works on the plain facts
``scope.query_facts`` extracts; nothing reads SQL text or the catalog.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import NamedTuple, Optional

__all__ = [
    "AggregateRead",
    "added_columns",
    "grouped_by",
    "inner_scopes",
    "is_column",
    "limits_on",
    "own_column",
    "reads_added",
    "unclear_on",
]


class AggregateRead(NamedTuple):
    """One read of a report's table, as the column an aggregate adds up reaches it."""

    read: str
    scope: Mapping  # the scope of the aggregate
    alias: str  # the aggregate column's alias in that scope
    trees: tuple  # (condition, whether it is the aggregate's own scope's), table to aggregate


def added_columns(aggregate: Mapping) -> list[Mapping]:
    """The columns added up, without those only a CASE condition reads."""
    return [ref for ref in aggregate["columns"] if not ref.get("condition")]


def reads_added(scopes: Mapping, scope: Mapping, aggregate: Mapping, ref: Mapping, table: str) -> list[AggregateRead]:
    near = [(tree, True) for tree in [*limits_on(scope, ref["alias"]), *aggregate["filters"]]]
    inner = inner_scopes(scopes, scope)
    reads = []
    for target in ref["targets"]:
        if target["table"] == table:
            owner, _, alias = target["read"].partition(":")
            far = [(tree, False) for each in inner
                   for tree in limits_on(each, alias if each["id"] == owner else None)]
            reads.append(AggregateRead(target["read"], scope, ref["alias"], (*near, *far)))
    return reads


def limits_on(scope: Mapping, alias: Optional[str]) -> list[Mapping]:
    """The conditions that limit the rows ``alias`` brings into the scope; without an alias,
    those that limit every source."""
    return [entry["tree"] for entry in scope["filters"]
            if (entry["applies_to"] in (None, alias)
                and (entry["except"] is None or alias not in (None, entry["except"])))]


def inner_scopes(scopes: Mapping, scope: Mapping) -> list[Mapping]:
    seen: dict[str, Mapping] = {}
    waiting = list(scope["inputs"])
    while waiting:
        name = waiting.pop()
        if name not in seen and name in scopes:
            seen[name] = scopes[name]
            waiting += scopes[name]["inputs"]
    return list(seen.values())


def grouped_by(reads: list[AggregateRead], column: str) -> str:
    """``yes`` when the aggregate is grouped by the column itself, ``unclear`` when by an
    expression over it or by a name that reaches no physical column, else ``no``."""
    answer = "no"
    for ref in reads[0].scope["group_by"]:
        about = is_column(ref, column, reads)
        if about and not ref.get("expression"):
            return "yes"
        if about or not (ref["targets"] or ref["ambiguous"]):
            answer = "unclear"
    return answer


def is_column(ref: Mapping, column: str, reads: Iterable[AggregateRead]) -> bool:
    if ref["ambiguous"]:  # a bare name among several sources: it may well be this column
        return ref["column"].casefold() == column.casefold()
    wanted = {read.read for read in reads}
    return any(t["read"] in wanted and t["column"].casefold() == column.casefold() for t in ref["targets"])


def own_column(ref: Mapping, column: str, read: AggregateRead, near: bool) -> bool:
    """Whether a condition's column is this read's column -- and, in the aggregate's own
    scope (``near``), by the same alias: a CTE read twice is two sets of rows."""
    if near and not ref["ambiguous"] and ref["alias"] != read.alias:
        return False
    return is_column(ref, column, [read])


def unclear_on(tree: Mapping, column: str, read: AggregateRead, near: bool) -> bool:
    if tree["op"] == "opaque":
        return any(own_column(ref, column, read, near) for ref in tree["refs"])
    return any(unclear_on(arg, column, read, near) for arg in tree.get("args") or [])
