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
  When several columns are left and the table's semantics document has an open question on the
  object and one of them (``questions``), the message no longer lets a column's name settle it.

- ``measure_repeat_unchecked``, measured: the platform counted several rows of the recorded row key,
  and the rows reach the SUM as the table has them. Either the recorded grain lacks a column and
  the plain SUM is right, or one figure is stored twice: the message gives both, and the query
  that tells them apart. A query that kept one row of the key by ROW_NUMBER is told too: it is
  too low when the grain lacks a column; so is one that kept a row by columns outside the key
  (``kept_by``), which takes them for the real key. A key with empty values proves nothing, its
  rows fall into one group.

- ``measure_repeat_unchecked``, two objects: the grain holds another object of the row's own kind
  (``self_reference``: the loan this one was turned into) and the query never mentions it
  (``linked``). The figure may be that object's, stored on each row that points to it.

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

from collections.abc import Callable, Iterator, Mapping
from typing import Optional

from .aggregate_reads import AggregateRead, added_columns, grouped_by, is_column, reads_added
from .catalog_answering import nothing_repeats_doubted
from .catalog_joins import grain_columns, partition_columns
from .catalog_view import IDENTIFYING_BINDINGS, CatalogView
from .inner_snapshot_rows import _held, _unreadable

__all__ = ["measure_repeat_findings"]

_SHOWN = 6  # columns named in a message; the finding itself lists them all
_SPELT_OUT = 3  # open columns whose groupings a message writes out one by one
_SURE, _UNSURE = "sure", "unsure"
_ATTRIBUTE_BINDINGS = ("attribute", "foreign_attribute")
_ADDS_UP = ("additive", "semi_additive")  # semi: over everything but time, which is never asked


def measure_repeat_findings(view: CatalogView, statement: Mapping,
                            semantics_of: Callable[[str], Optional[Mapping]] = lambda table: None) -> list[dict]:
    """The findings of one statement; ``semantics_of`` gives a table's semantics document."""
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
            measured = _repeated_key(view, rep)
            kept_by = _one_row_by(scopes, reads, table, rep, measured["columns"]) if measured else None
            if kept_by is None and not _as_they_are(scopes, reads):
                measured = None
            linked = [] if binding.get("repeats_over") is not None else [
                c for c in _linked_objects(rep)
                if _untouched(scopes, reads, c) or _one_row_a_pair(scopes, reads, table, rep, c)]
            if linked:
                unknown.setdefault(rep["table"], _whose(rep, binding, linked, columns, added, measured))
            elif columns:
                settled = len(columns) < 2 or measured  # one column may be the instalment; a repeated key lacks one
                asked = [] if settled else _row_questions(rep, semantics_of(rep["table"]), columns)
                unknown.setdefault(rep["table"], _unknown(rep, binding, columns, added, measured, asked))
            elif measured:
                unknown.setdefault(rep["table"], _key_repeats(rep, binding, added, measured, kept_by))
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


def _linked_objects(rep: Mapping) -> list[str]:
    """The grain columns that hold another object of the row's own kind: the loan this one was
    turned into. A reference to another kind is left out: its figures usually show whose they are."""
    own = {column.casefold() for column in grain_columns(rep) or []}
    return [b["column"] for b in rep["bindings"] if b["column"].casefold() in own and b.get("self_reference")]


def _one_row_a_pair(scopes: Mapping, reads: list[AggregateRead], table: str, rep: Mapping, column: str) -> bool:
    """Whether the only reduction on the way kept one row by both objects of a row: the rows
    that point to one and the same other object are all still there."""
    own = {b["column"].casefold() for b in rep["bindings"] if b["to"] == "identifier"}
    numbered = [refs for read in reads for scope in _way(scopes, read)
                if (refs := [ref for ref in scope["refs"] if ref.get("numbered_by")])]
    by = [{t["column"].casefold() for ref in refs for t in ref["targets"] if t["table"] == table} for refs in numbered]
    return bool(by) and all(column.casefold() in columns and columns & own for columns in by) \
        and grouped_by(reads, column) == "no" \
        and not any(_mentions(tree, column, read) for read in reads for tree, _ in read.trees) \
        and not any(scope["group_by"] or scope.get("distinct") for read in reads for scope in _way(scopes, read))


def _untouched(scopes: Mapping, reads: list[AggregateRead], column: str) -> bool:
    """Whether the rows reach the SUM as the table has them and no condition or GROUP BY
    speaks of the column."""
    return grouped_by(reads, column) == "no" and all(
        _kept(scopes, read, column) == "yes" and not any(_mentions(tree, column, read) for tree, _ in read.trees)
        for read in reads
    )


def _repeated_key(view: CatalogView, rep: Mapping) -> Optional[Mapping]:
    """The platform's test of the recorded row key, when it counted keys with several rows."""
    measured = view.rep_evidence(rep["table"]).get("key_uniqueness") or {}
    return measured if measured.get("status") == "duplicates" and measured.get("duplicate_groups") else None


def _as_they_are(scopes: Mapping, reads: list[AggregateRead]) -> bool:
    """Whether nothing on the way to the SUM can have left one row of several: no GROUP BY, no
    window, no DISTINCT."""
    return not any(
        scope["group_by"] or scope.get("distinct") or any(ref.get("window") for ref in scope["refs"])
        for read in reads for scope in _way(scopes, read)
    )


def _one_row_by(scopes: Mapping, reads: list[AggregateRead], table: str, rep: Mapping,
                keys: list) -> Optional[list[str]]:
    """The columns of the table the rows were numbered by, when that may have left one row of a
    recorded key: the key or part of it, or columns outside it. None when they were not, when a
    column beside the key may tell its rows apart, or when it cannot be told."""
    way = [scope for read in reads for scope in _way(scopes, read)]
    numbered = [ref for scope in way for ref in scope["refs"] if ref.get("numbered_by")]
    if not numbered or not all(ref["targets"] and {t["table"] for t in ref["targets"]} == {table} for ref in numbered):
        return None
    columns = {target["column"].casefold() for ref in numbered for target in ref["targets"]}
    columns -= {column.casefold() for column in partition_columns(rep)}
    known = {key.casefold() for key in keys}
    if not columns or (columns & known and not columns <= known):
        return None
    if not columns <= known and any(scope["group_by"] or scope.get("distinct") for scope in way):
        return None
    return _spelt(rep, sorted(columns))


def _row_questions(rep: Mapping, document: Optional[Mapping], columns: list) -> list[str]:
    """The open questions of the table's semantics document on what tells its rows apart: about the
    object and a column left open together. One about a column alone asks what its values mean; one
    about the row alone does not say which column is in doubt, and answers told to leave one out
    of such a key lost rows."""
    identifying = {b["column"].casefold() for b in rep["bindings"] if b["to"] in IDENTIFYING_BINDINGS}
    objects = identifying & {column.casefold() for column in grain_columns(rep) or []}
    opened = {column.casefold() for column in columns}
    found = []
    for question in ((document or {}).get("summary") or {}).get("questions") or []:
        about = {str(ref).casefold().removeprefix("column:") for ref in question.get("about") or []}
        if question.get("id") and question.get("status", "open") == "open" \
                and about & objects and about & opened:
            found.append(str(question["id"]))
    return found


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


def _unknown(rep: Mapping, binding: Mapping, columns: list, added: str, measured: Optional[Mapping],
             asked: list[str]) -> dict:
    """Nobody knows which way is right, so the note hands over the other one: an answer that only
    says "it may repeat" leaves the asker with one number that may be wrong."""
    grain = grain_columns(rep) or []
    opened = {column.casefold() for column in columns}
    keys = [column for column in grain if column.casefold() not in opened]
    column = binding["column"]
    message = (
        f"{rep['table']} 的一行是 {_listed(grain)}，{added} 会把不同 {_listed(columns)} 的行加在一起。这几行是各记一部分，"
        f"还是重复存着同一笔数，材料没有确认过。{_which_way(columns, asked)}：一段直接相加；一段每组只算一次，子查询里 "
        f"{_grouping(grain, columns, keys, asked)}，取 MAX({column})，外层再加总；"
        "漏写分开数的列会把不同期的数并成一个。写明先用哪一段、为什么，两个数差在哪。"
        f"第二段顺带数出组内 {column} 的 MIN 和 MAX 不相等的组：有这样的组，就不是单纯的重复。"
    )
    catalog = {"open": columns, "keys": keys, **({"questions": asked} if asked else {})}
    if measured:
        message += f"另外，{_counted(measured)}：粒度可能漏了一列，也可能同一行存了几遍，答案里一并说明。"
        catalog["duplicate_groups"] = measured["duplicate_groups"]
    return _finding("measure_repeat_unchecked", rep, binding, message, catalog)


def _whose(rep: Mapping, binding: Mapping, linked: list, columns: list, added: str,
           measured: Optional[Mapping]) -> dict:
    """Two objects of one kind in a row. The answers saw that the other one has many rows and
    still looked for repeats by the whole row key, where there are none to find."""
    grain, column = grain_columns(rep) or [], binding["column"]
    bound = {b["column"].casefold(): b for b in rep["bindings"]}
    own = [each for each in grain if bound.get(each.casefold(), {}).get("to") in IDENTIFYING_BINDINGS
           and each not in linked]
    keys = linked + [each for each in grain if each not in own + linked]
    message = (
        f"{rep['table']} 的一行是 {_listed(grain)}，连着两个同类对象：{_listed(own)} 和 {_listed(linked)}。"
        f"{column} 是这一行自己的数，还是 {_listed(linked)} 那一个对象的数，目录没有记录；是后者时，几行指向同一个对象，"
        f"{added} 会把同一笔数算几次。先看 {column} 的列说明和来源写的是哪一侧的数，再在答案里给两段 SQL：一段直接相加；"
        f"一段每个对象只算一次，子查询里 GROUP BY {_listed(keys)}，再加上外层的分组列，取 MAX({column})，外层再加总，"
        f"顺带数出组内 {column} 的 MIN 和 MAX 不相等的组（这样的组多，说明各行各记各的，直接相加才对）。"
        "按整个行键去重或核对看不出这种重复。写明先用哪一段、为什么，两个数差在哪。"
    )
    catalog = {"open": columns, "linked": linked, "keys": keys}
    if measured:
        message += f"另外，{_counted(measured)}，答案里一并说明。"
        catalog["duplicate_groups"] = measured["duplicate_groups"]
    return _finding("measure_repeat_unchecked", rep, binding, message, catalog)


def _which_way(columns: list, asked: list[str]) -> str:
    """When the plain SUM alone will do. Never by a column's name where the material itself asks
    what a row is: an answer that read the question still took the name for an answer."""
    if asked:
        return (f"这张表的一行怎么认定，材料自己列成了没答的待确认问题 {_listed(asked)}：凭列名或粒度说几行各记各的，"
                "不算理由，两段 SQL 都要给")
    return (f"先看 {_listed(columns)} 里哪些本来就把数分开（第几期、哪一类费用，各有各的数）："
            "全是这样的，直接相加就对，写明理由。还有拿不准的，答案里给两段 SQL")


def _grouping(grain: list, columns: list, keys: list, asked: list[str]) -> str:
    """The GROUP BY of the form that counts each figure once. Where both forms are asked for it is
    written out: left to put it together, answers merged the instalments or dropped no column."""
    if asked and len(columns) <= _SPELT_OUT:
        ways = "；".join(
            f"去掉 {out} 就是 GROUP BY {_listed([each for each in grain if each.casefold() != out.casefold()])}"
            for out in columns
        )
        return (f"从行键里只去掉拿不准的那一列再分组（{ways}；第几期、期次这类序号列不能去掉，"
                "一列都不去掉等于直接相加），再加上外层的分组列")
    return f"GROUP BY {_listed(keys)}，再加上本来就把数分开的列和外层的分组列"


def _key_repeats(rep: Mapping, binding: Mapping, added: str, measured: Mapping,
                 kept_by: Optional[list[str]]) -> dict:
    """The data has several rows of one recorded key. Most often the recorded grain lacks a
    column, and then the plain SUM is right: the note must not read as an order to keep one row."""
    keys, column = list(measured["columns"]), binding["column"]
    kept_one = bool(kept_by) and {c.casefold() for c in kept_by} <= {key.casefold() for key in keys}
    way, catalog = "会把它们都加进去", {}
    if kept_one:
        way, catalog = "之前按这个键编号，看起来每键只取了一行", {"kept_one_row": True}
    elif kept_by:
        way = f"之前按 {_listed(kept_by)} 编号取行，等于认定它才是一行的键，目录没有登记这一点"
        catalog = {"kept_by": kept_by}
    message = (
        f"{rep['table']} {_counted(measured)}，{added} "
        f"{way}。要么粒度漏了一列、各行各记各的，"
        "直接相加是对的，每键取一行会少算；要么同一笔存了几行，直接相加偏大。先看有没有别的列能分开同键的几行，"
        "有就按各记各的算，写明是哪一列。答案里给两段 SQL：一段直接相加；一段核对，子查询里 "
        f"GROUP BY {_listed(keys)} 取 {column} 的 MIN 和 MAX，外层给出 MAX 的合计，和组内 MIN 和 MAX 不相等的组数"
        "（这样的组多，说明各行各记各的）。写明先用哪一段、为什么。"
    )
    return _finding("measure_repeat_unchecked", rep, binding, message,
                    {"open": [], "keys": keys, "duplicate_groups": measured["duplicate_groups"], **catalog})


def _counted(measured: Mapping) -> str:
    day = f"（数据日期 {measured['as_of']}）" if measured.get("as_of") else ""
    return f"目录记的行键是 {_listed(list(measured['columns']))}，实测{day}有 {measured['duplicate_groups']} 组同键多行"


def _listed(columns: list) -> str:
    return "、".join(columns[:_SHOWN]) + (f" 等 {len(columns)} 列" if len(columns) > _SHOWN else "")


def _finding(rule: str, rep: Mapping, binding: Mapping, message: str, catalog: dict) -> dict:
    return {"rule": rule, "table": rep["table"], "column": binding["column"], "message": message,
            "catalog": {**catalog, "grain": grain_columns(rep) or []}}
