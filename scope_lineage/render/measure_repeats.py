"""Whether a SUM adds up rows that store one and the same figure.

A table whose row is finer than an object (a borrower by quota group) may write the object's
figure on each of its rows. A binding's ``repeats_over`` lists the columns this happens over:
rows that differ only there hold one figure. ``measure_repeat_findings`` reads one statement's
facts (``scope.query_facts``) and reports, once a column summed or once a table:

- ``measure_repeated``: the measure has ``repeats_over``, and one of those columns is neither
  held to one value nor grouped by, nor were the rows reduced on the way to the SUM.
- ``measure_repeat_unchecked``, known: the same, but it cannot be told for sure -- a condition
  or a GROUP BY the check cannot evaluate is on the column, a window is on the way (it may keep
  one row of each).
- ``measure_repeat_unchecked``, unknown: no ``repeats_over`` at all (or a drafted empty one on a
  table whose grain nothing proves), and the SUM runs over a
  column of the grain the query does not mention. The message gives the statement that counts
  each figure once, to be answered beside the plain SUM; ``keys`` are the columns it groups by.

Most sums over a table with several grain columns are right, and an agent acts on every line it
reads, so the unknown case is narrow: the grain holds an identifier (the object) and the column
left open is an attribute of it, no time and no measure -- a row is then finer than the object by a
breakdown. Left out: grains of identifiers alone (an order and its item), columns bound as
``technical``, any condition on the column at all, a SUM over a subquery that changed the rows,
and a measure somebody confirmed adds up (``additivity``, or a metric that sums it; a drafted one
is a guess, and ``context`` marks it so). The price is a repeat over two identifiers, or over a
column bound as ``technical``, that nobody is told of.

Only SUM is judged; SUM(DISTINCT), window sums, MAX and COUNT are not.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Optional

from .aggregate_reads import AggregateRead, added_columns, grouped_by, is_column, reads_added
from .catalog_answering import nothing_repeats_doubted
from .catalog_joins import grain_columns
from .catalog_view import IDENTIFYING_BINDINGS, CatalogView
from .inner_snapshot_rows import _held, _unreadable

__all__ = ["measure_repeat_findings"]

_SHOWN = 6  # columns named in a message; the finding itself lists them all
_SURE, _UNSURE = "sure", "unsure"
_ATTRIBUTE_BINDINGS = ("attribute", "foreign_attribute")
_ADDS_UP = ("additive", "semi_additive")  # semi: over everything but time, which is never asked


def measure_repeat_findings(view: CatalogView, statement: Mapping) -> list[dict]:
    """The findings of one statement."""
    scopes = {scope["id"]: scope for scope in statement["scopes"]}
    known: dict[tuple, dict] = {}
    unknown: dict[str, dict] = {}
    for scope, aggregate, ref, table, rep, binding in _sums(view, statement):
        reads = reads_added(scopes, scope, aggregate, ref, table)
        added = f"SUM({ref['alias'] + '.' if ref['alias'] else ''}{ref['column']})"
        if binding.get("repeats_over") is not None and not nothing_repeats_doubted(view, rep, binding):
            listed = _spelt(rep, binding["repeats_over"])
            state = {column: _open(scopes, reads, column) for column in listed}
            for verdict, rule in ((_SURE, "measure_repeated"), (_UNSURE, "measure_repeat_unchecked")):
                columns = [column for column in listed if state[column] == verdict]
                if columns:
                    known.setdefault((rep["table"], binding["column"], rule),
                                     _known(rule, rep, binding, columns, listed, added))
                    break
        elif _unstated(view, rep, binding):
            columns = [c for c in _breakdowns(view, rep) if _untouched(scopes, reads, c)]
            if columns:
                unknown.setdefault(rep["table"], _unknown(rep, binding, columns, added))
    warned = {(table, column) for table, column, rule in known if rule == "measure_repeated"}
    told = {table for table, _column, _rule in known}
    return [
        *(finding for (table, column, rule), finding in known.items()
          if rule == "measure_repeated" or (table, column) not in warned),
        *(finding for table, finding in unknown.items() if table not in told),
    ]


def _sums(view: CatalogView, statement: Mapping) -> Iterator[tuple]:
    """``(scope, aggregate, column reference, table, representation, binding)`` of each physical
    column a SUM adds up; the table as the query's facts spell it, which the catalog may not."""
    for scope in statement["scopes"]:
        for aggregate in scope["aggregates"]:
            if aggregate["function"] != "SUM" or aggregate["distinct"]:
                continue
            for ref in added_columns(aggregate):
                for table, column in dict.fromkeys((t["table"], t["column"].casefold()) for t in ref["targets"]):
                    rep = view.representation(table)
                    binding = next((b for b in rep["bindings"] if b["column"].casefold() == column), None) \
                        if rep else None
                    if binding is not None:
                        yield scope, aggregate, ref, table, rep, binding


def _spelt(rep: Mapping, columns: list) -> list[str]:
    """The names as the table's bindings spell them."""
    names = {b["column"].casefold(): b["column"] for b in rep["bindings"]}
    return [names.get(str(column).casefold(), str(column)) for column in columns]


# ------------------------------------------------------------ one column of one SUM


def _open(scopes: Mapping, reads: list[AggregateRead], column: str) -> Optional[str]:
    """None when the SUM takes one value of the column at a time, or rows already reduced over
    it; else whether that is ``sure``."""
    grouped = grouped_by(reads, column)
    if grouped == "yes":
        return None
    worst = None
    for read in reads:
        if _held(read, column):
            continue
        kept = _kept(scopes, read, column)
        if kept == "no":
            continue
        if kept == "yes" and grouped == "no" \
                and not any(_unreadable(tree, column, read, near) for tree, near in read.trees):
            return _SURE
        worst = _UNSURE
    return worst


def _kept(scopes: Mapping, read: AggregateRead, column: str) -> str:
    """Whether the rows that differ only in the column reach the SUM one by one: ``no`` when a
    GROUP BY without it, or a DISTINCT over rows that no longer have it, is on the way,
    ``unclear`` when a window is, else ``yes``."""
    answer, has_it = "yes", True
    for scope in reversed(_way(scopes, read)):  # from the table up
        if any(ref.get("window") for ref in scope["refs"]):
            answer = "unclear"
        if scope["group_by"]:
            about = [ref for ref in scope["group_by"] if is_column(ref, column, [read])]
            if not about:
                return "no"
            if any(ref.get("expression") for ref in about):
                answer = "unclear"
        has_it = has_it and (scope["star"] or any(
            ref["clause"] == "select" and not ref.get("window") and is_column(ref, column, [read])
            for ref in scope["refs"]
        ))
        if scope.get("distinct") and not has_it and answer == "yes":
            return "no"  # a window's number would keep the rows apart
    return answer


def _way(scopes: Mapping, read: AggregateRead) -> list[Mapping]:
    """The subqueries between the aggregate and the read of the table, both ends apart from
    the aggregate's own scope."""
    owner = read.read.partition(":")[0]
    found: dict[str, bool] = {}

    def leads(name: str) -> bool:
        if name not in found and name in scopes:
            found[name] = name == owner  # also what a recursive CTE finds when it returns
            inner = [leads(each) for each in scopes[name]["inputs"]]
            found[name] = found[name] or any(inner)
        return found.get(name, False)

    source = read.scope["sources"].get(read.alias) or {}
    for name in source.get("scopes") or []:
        leads(name)
    return [scopes[name] for name, on_the_way in found.items() if on_the_way]


# ---------------------------------------------------------- what the catalog leaves open


def _unstated(view: CatalogView, rep: Mapping, binding: Mapping) -> bool:
    """Whether nobody confirmed how the measure adds up."""
    ref = binding.get("ref")
    if binding["to"] not in _ATTRIBUTE_BINDINGS or ref not in view.attributes or view.report(rep["table"]):
        return False
    attribute = view.attributes[ref][0]
    if attribute.get("additivity") in _ADDS_UP and attribute["status"] == "confirmed":
        return False
    return not any(m.get("measure") == ref and m.get("aggregation") == "sum" and m.get("status") == "confirmed"
                   for m in view.metrics)


def _breakdowns(view: CatalogView, rep: Mapping) -> list[str]:
    """The grain columns that break an object down: attributes that are no time and no
    measure, beside at least one identifier."""
    bound = {b["column"].casefold(): b for b in rep["bindings"]}
    grain = [bound.get(column.casefold()) for column in grain_columns(rep) or []]
    if not any(b and b["to"] in IDENTIFYING_BINDINGS for b in grain):
        return []
    return [b["column"] for b in grain if b and b["to"] in _ATTRIBUTE_BINDINGS and not b.get("time_role")
            and (view.attributes.get(b.get("ref")) or ({},))[0].get("category") not in ("time", "measure")]


def _untouched(scopes: Mapping, reads: list[AggregateRead], column: str) -> bool:
    """Whether the rows reach the SUM as the table has them and no condition or GROUP BY
    speaks of the column."""
    return grouped_by(reads, column) == "no" and all(
        _kept(scopes, read, column) == "yes" and not any(_mentions(tree, column, read) for tree, _ in read.trees)
        for read in reads
    )


def _mentions(tree: Mapping, column: str, read: AggregateRead) -> bool:
    refs = [*(tree.get("refs") or []), *([tree["ref"]] if tree.get("ref") else [])]
    return any(is_column(ref, column, [read]) for ref in refs) \
        or any(_mentions(arg, column, read) for arg in tree.get("args") or [])


# ------------------------------------------------------------------------- wording


def _known(rule: str, rep: Mapping, binding: Mapping, columns: list, listed: list, added: str) -> dict:
    names = "、".join(columns)
    message = f"{rep['table']}.{binding['column']} 在只有 {names} 不同的几行里存的是同一笔数，"
    if rule == "measure_repeated":
        message += (f"{added} 没有把 {names} 限定成一个值，也没有按它分组，同一笔会加几遍。"
                    f"把 {names} 限定成一个值，或先在子查询里按其余的键取一行（GROUP BY 后 MAX）再加总。")
    else:
        message += (f"看不出 {added} 之前是不是已经每笔只留一行，请自己核对：{names} 要限定成一个值、"
                    "按它分组，或先去重。")
    return _finding(rule, rep, binding, message, {"repeats_over": listed})


def _unknown(rep: Mapping, binding: Mapping, columns: list, added: str) -> dict:
    """Nobody knows which way is right, so the note hands over the other one: an answer that only
    says "it may repeat" leaves the asker with one number that may be wrong."""
    grain = grain_columns(rep) or []
    opened = {column.casefold() for column in columns}
    keys = [column for column in grain if column.casefold() not in opened]
    column = binding["column"]
    message = (
        f"{rep['table']} 的一行是 {_listed(grain)}，{added} 会把不同 {_listed(columns)} 的行加在一起。这几行是各记一部分，"
        "还是重复存着同一笔数，材料没有确认过。答案里给两段 SQL：一段直接相加；一段每组只算一次，子查询里 "
        f"GROUP BY {_listed(keys)}（外层的分组列也写进去）取 MAX({column})，外层再加总。写明先用哪一段、为什么，两个数差在哪。"
        f"第二段顺带数出组内 {column} 的 MIN 和 MAX 不相等的组：有这样的组，就不是单纯的重复。"
    )
    return _finding("measure_repeat_unchecked", rep, binding, message, {"open": columns, "keys": keys})


def _listed(columns: list) -> str:
    return "、".join(columns[:_SHOWN]) + (f" 等 {len(columns)} 列" if len(columns) > _SHOWN else "")


def _finding(rule: str, rep: Mapping, binding: Mapping, message: str, catalog: dict) -> dict:
    return {"rule": rule, "table": rep["table"], "column": binding["column"], "message": message,
            "catalog": {**catalog, "grain": grain_columns(rep) or []}}
