"""What the catalog says about joining two tables: one place for ``context`` and ``check-sql``.

``catalog context`` tells an agent how to join two tables before it writes SQL, and
``catalog check-sql`` judges the joins it wrote. Both read the same facts from the
built document, here, so the advice and the check can never disagree:

- ``backed_pairs``: the column pairs the catalog backs between two tables -- both columns
  bind the same identifier (``identifier`` / ``foreign_identifier``), or the corpus evidence
  recorded a JOIN on exactly that pair.
- ``usual_pair``: the one backed pair most of the platform's tasks that join the two tables
  use (``evidence.table_joins``), or None; a few tasks are followed only to a pair the catalog
  shows to be no coarser. It orders the backed pairs and never adds one: a
  count says how people join, not what the columns mean.
- ``grain_columns``: the columns of a table's recorded grain, or None when it records none.
- ``uncovered``: the grain columns a set of columns leaves open (one row per key when none).
- ``inner_snapshot``: the column that tells apart several copies inside one partition. It is
  not one of the ``time_groups``: whether it must be pinned depends on what the query adds up
  (``inner_snapshot_rows``), not on the read alone.
- ``time_groups``: the column groups a read must filter -- the partition of a table whose
  every partition is a full copy, and a zipper's validity window -- and ``pin_window``: a
  predicate on one window column pins the whole window.

Whether a partition must be filtered is the representation's ``time``: only a ``snapshot``
table holds a full copy in each partition, so reading two partitions counts every row twice.
An ``incremental`` table's partition is the batch that first wrote a row, not the day the
event happened, and a period is read across partitions by the event-time column; a missing
partition predicate there is no correctness problem. A ``zipper`` is read by its window, and
an ``unknown`` (or missing) form says nothing either way: ``partition_reading`` names the
three cases so ``context`` can say which one a table is in.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Optional

from .catalog_view import IDENTIFYING_BINDINGS, CatalogView

__all__ = [
    "PARTITION_BATCH",
    "PARTITION_FULL",
    "PARTITION_UNSTATED",
    "WINDOW_ROLES",
    "backed_pairs",
    "grain_columns",
    "grain_met",
    "inner_snapshot",
    "pair_backed",
    "pair_tasks",
    "partition_columns",
    "partition_reading",
    "period_columns",
    "pin_window",
    "shares_identifier",
    "time_groups",
    "uncovered",
    "usual_pair",
    "window_columns",
]

WINDOW_ROLES = ("valid_from", "valid_to")
# what a table's partition is, by the representation's ``time``
PARTITION_FULL = "full_copy"  # snapshot: each partition is a full copy, read one
PARTITION_BATCH = "write_batch"  # incremental: the batch that wrote the row, not the event day
PARTITION_UNSTATED = "unstated"  # zipper, unknown or missing: the catalog does not say
_PARTITION_BY_TIME = {"snapshot": PARTITION_FULL, "incremental": PARTITION_BATCH}
# this many tasks joining two tables one way are a practice, not one report's habit
MANY_TASKS = 4
# the roles a period is filtered on, in order of preference
_PERIOD_ROLES = ("event_time", "business_date")


def shares_identifier(a: Mapping, b: Mapping) -> bool:
    """Whether two bindings hold the same identifier (a key, or a foreign key to it)."""
    return (
        a["to"] in IDENTIFYING_BINDINGS
        and b["to"] in IDENTIFYING_BINDINGS
        and bool(a.get("ref"))
        and a.get("ref") == b.get("ref")
    )


def backed_pairs(view: CatalogView, rep_a: Mapping, rep_b: Mapping) -> list[dict]:
    """The column pairs the catalog backs between two tables: shared identifiers (with
    ``identifier``), then the JOINs the corpus evidence recorded between them (with
    ``relation``). ``left`` is always a column of ``rep_a``, as ``db.table.column``."""
    found: list[dict] = []
    for a in rep_a["bindings"]:
        for b in rep_b["bindings"]:
            if shares_identifier(a, b):
                found.append({
                    "left": f"{rep_a['table']}.{a['column']}",
                    "right": f"{rep_b['table']}.{b['column']}",
                    "identifier": a["ref"],
                })
    wanted = {rep_a["table"].lower(), rep_b["table"].lower()}
    for relation_id in sorted(view.relations):
        joins = view.relation_joins(relation_id) or {}
        for sample in joins.get("samples") or []:
            left, _, right = str(sample.get("on") or "").partition(" = ")
            tables = {left.rpartition(".")[0].lower(), right.rpartition(".")[0].lower()}
            if tables != wanted or not left or not right:
                continue
            if rep_a["table"].lower() != left.rpartition(".")[0].lower():
                left, right = right, left
            if not any({p["left"], p["right"]} == {left, right} for p in found):
                found.append({"left": left, "right": right, "relation": relation_id})
    return found


def pair_tasks(view: CatalogView, left: str, right: str) -> Optional[int]:
    """How many platform tasks join on the two ``db.table.column``; None when no export
    says how the two tables are joined."""
    joins = view.table_joins(left.rpartition(".")[0], right.rpartition(".")[0])
    if joins is None:
        return None
    asked = (left.casefold(), right.casefold())
    return next((p["tasks"] for p in joins["by_pair"]
                 if (p["left"].casefold(), p["right"].casefold()) == asked), 0)


def grain_met(rep_a: Mapping, rep_b: Mapping, pair: Mapping) -> int:
    """How many of the pair's two columns are in their own table's recorded grain."""
    return sum(
        pair[side].rpartition(".")[2].casefold() in {g.casefold() for g in grain_columns(rep) or []}
        for rep, side in ((rep_a, "left"), (rep_b, "right")))


def usual_pair(view: CatalogView, rep_a: Mapping, rep_b: Mapping, pairs: list[dict]) -> Optional[dict]:
    """The pair of ``pairs`` (from ``backed_pairs``) the platform's tasks are followed on, with
    its ``tasks`` and ``of``: the one more than half of the tasks joining the two tables use.

    ``MANY_TASKS`` of them are followed as they are. Fewer, two at least, may be the habit of
    one report, so they are followed only to a pair that is no coarser than the one the grain
    gives (``_no_coarser``): on a coarser key each row meets more rows, and sums count twice."""
    joins = view.table_joins(rep_a["table"], rep_b["table"]) if pairs else None
    if joins is None:
        return None
    by_grain = sorted(pairs, key=lambda p: -grain_met(rep_a, rep_b, p))     # stable: first on ties
    counted = [(pair_tasks(view, p["left"], p["right"]) or 0, p) for p in by_grain]
    tasks = max(n for n, _ in counted)
    if tasks < 2 or tasks * 2 <= joins["tasks"]:
        return None
    for n, pair in counted:
        if n == tasks and (tasks >= MANY_TASKS or _no_coarser(view, rep_a, rep_b, pair, by_grain[0])):
            return {**pair, "tasks": tasks, "of": joins["tasks"]}
    return None


def _no_coarser(view: CatalogView, rep_a: Mapping, rep_b: Mapping, pair: Mapping, than: Mapping) -> bool:
    """Whether the catalog shows that joining on ``pair`` meets no more rows a key than on
    ``than``: it gives up no grain column, and its identifier is the same or names something
    that belongs to one instance of the other's (a loan to one contract). False when the
    catalog cannot tell."""
    if pair is than:
        return True
    if grain_met(rep_a, rep_b, pair) < grain_met(rep_a, rep_b, than):
        return False
    ours, theirs = pair.get("identifier"), than.get("identifier")
    if not ours or not theirs:
        return False
    return ours == theirs or _belongs_to_one(
        view, view.identifiers[ours]["identifies"], view.identifiers[theirs]["identifies"])


def _belongs_to_one(view: CatalogView, concept: str, other: str) -> bool:
    """Whether an instance of ``concept`` has at most one ``other``, by following relations
    only towards an end that has at most one, and a role to its player."""
    seen, todo = {concept}, [concept]
    while todo:
        here = todo.pop()
        if here == other:
            return True
        ahead = [(view.concepts.get(here) or {}).get("player")]
        for relation in view.relations.values():
            cardinality = relation.get("cardinality") or {}
            ahead += [relation[far] for near, far in (("from", "to"), ("to", "from"))
                      if relation[near] == here and cardinality.get(far) in ("1", "0..1")]
        fresh = {c for c in ahead if c} - seen
        seen |= fresh
        todo += sorted(fresh)
    return False


def pair_backed(view: CatalogView, rep_a: Mapping, bind_a: Mapping, rep_b: Mapping,
                bind_b: Mapping) -> bool:
    """Whether the catalog backs joining ``rep_a.bind_a`` to ``rep_b.bind_b``."""
    if shares_identifier(bind_a, bind_b):
        return True
    asked = {f"{rep_a['table']}.{bind_a['column']}", f"{rep_b['table']}.{bind_b['column']}"}
    return any({p["left"], p["right"]} == asked for p in backed_pairs(view, rep_a, rep_b))


def grain_columns(rep: Mapping) -> Optional[list[str]]:
    """The columns of the table's recorded grain, or None when the catalog does not say."""
    grain = rep.get("grain") or {}
    columns = []
    for identifier in grain.get("identifiers") or []:
        column = _identifier_column(rep, identifier)
        if column is None:
            return None
        columns.append(column)
    columns += list(grain.get("extra") or [])
    return columns or None


def _identifier_column(rep: Mapping, identifier: str) -> Optional[str]:
    """The column a grain identifier stands for: the table's own, else the only reference to
    another object's -- with several (a payer and a borrower) the catalog does not say which."""
    bound = [b for b in rep["bindings"] if b.get("ref") == identifier]
    own = [b["column"] for b in bound if b["to"] == "identifier"]
    if own:
        return own[0]
    references = [b["column"] for b in bound if b["to"] == "foreign_identifier"]
    return references[0] if len(references) == 1 else None


def uncovered(grain: Iterable[str], columns: Iterable[str]) -> list[str]:
    """The grain columns not among ``columns`` (names compared ignoring case)."""
    folded = {str(c).casefold() for c in columns}
    return [g for g in grain if g.casefold() not in folded]


def window_columns(rep: Mapping) -> set[str]:
    """A zipper's validity-window columns, case-folded."""
    return {b["column"].casefold() for b in rep["bindings"] if b.get("time_role") in WINDOW_ROLES}


def pin_window(rep: Mapping, pinned: set[str]) -> set[str]:
    """``pinned`` (case-folded) plus the whole window when it pins one window column."""
    window = window_columns(rep)
    return pinned | window if pinned & window else set(pinned)


def partition_columns(rep: Mapping) -> list[str]:
    """The columns bound with ``time_role: partition``."""
    return [b["column"] for b in rep["bindings"] if b.get("time_role") == "partition"]


def partition_reading(rep: Mapping) -> Optional[str]:
    """``PARTITION_FULL`` / ``PARTITION_BATCH`` / ``PARTITION_UNSTATED`` for a table with a
    partition column, by its ``time``; None for a table with none."""
    if not partition_columns(rep):
        return None
    return _PARTITION_BY_TIME.get(rep.get("time"), PARTITION_UNSTATED)


def inner_snapshot(rep: Mapping) -> Optional[dict]:
    """``{column, copies}`` when one partition of the table holds, or may hold, several copies
    told apart by that column; None when it holds one or the catalog says nothing."""
    found = rep.get("inner_snapshot")
    return dict(found) if found and found["copies"] != "one" else None


def period_columns(rep: Mapping) -> list[str]:
    """The columns a period is filtered on: those with ``time_role: event_time``, or, when
    there are none, those with ``business_date``."""
    for role in _PERIOD_ROLES:
        columns = [b["column"] for b in rep["bindings"] if b.get("time_role") == role]
        if columns:
            return columns
    return []


def time_groups(rep: Mapping) -> list[tuple[str, list[dict]]]:
    """``[(partition | window, [{column, role}, ...])]``: the groups a read must filter --
    the partition only when each partition is a full copy (see the module)."""
    groups = []
    roles = [("window", WINDOW_ROLES)]
    if partition_reading(rep) == PARTITION_FULL:
        roles.insert(0, ("partition", ("partition",)))
    for name, wanted in roles:
        columns = [
            {"column": b["column"], "role": b["time_role"]}
            for b in rep["bindings"]
            if b.get("time_role") in wanted
        ]
        if columns:
            groups.append((name, columns))
    return groups
