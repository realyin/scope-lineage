"""Whether a query adds up rows of a report that may not be added to each other.

A report (the document's ``reports``) registers which of its rows may be added
(``additive_rows``), what the others repeat (``other_rows``) and which columns must be pinned
before its rows mean anything (``fix``). ``report_findings`` reads one statement's facts
(``scope.query_facts``) and judges every SUM, COUNT and AVG over a report's column:

- ``report_view_not_fixed``: the table holds several layouts and nothing in the query picks
  one, so each figure is counted once a layout.
- ``report_rows_overlap``: the rows added together are not all in one additive group. Which
  registered rows the conditions keep is worked out by testing each of them -- and, for a
  group with ``rest``, a stand-in for the rows the catalog names nowhere -- against every
  condition between the table and the aggregate. Leaving out only the total still trips over
  a special calculation that repeats a member.
- ``report_rows_unchecked``: the rows would overlap, but a condition or a GROUP BY the check
  cannot evaluate (a function, a subquery, a join to another table) works on the same column
  and may have picked them apart.

One row, or a GROUP BY on the row column, adds nothing up and is never reported.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import NamedTuple, Optional

__all__ = ["report_findings", "row_condition", "rows_text"]


class _Rest:
    """Stands for the rows whose value the view names nowhere."""


class _Unnamed(str):
    """A value the query writes and the view does not name: one of the rest."""


REST = _Rest()


class _Read(NamedTuple):
    """One read of a report's table, as the column an aggregate adds up reaches it."""

    read: str
    scope: Mapping  # the scope of the aggregate
    alias: str  # the aggregate column's alias in that scope
    trees: tuple  # (condition, whether it is the aggregate's own scope's), table to aggregate


def report_findings(report_of: Callable[[str], Optional[Mapping]], statement: Mapping) -> list[dict]:
    """The findings of one statement; ``report_of`` gives a table's report."""
    scopes = {scope["id"]: scope for scope in statement["scopes"]}
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for aggregate in scope["aggregates"]:
            if aggregate["distinct"]:
                continue
            for ref in _added(aggregate):
                for table in dict.fromkeys(target["table"] for target in ref["targets"]):
                    report = report_of(table)
                    if report is None:
                        continue
                    reads = _reads(scopes, scope, aggregate, ref, table)
                    for finding in _judge(report, reads):
                        _keep(found, finding, aggregate, ref)
    return list(found.values())


def _keep(found: dict, finding: dict, aggregate: Mapping, ref: Mapping) -> None:
    """One finding for the same rows, however many columns are added up over them."""
    key = (finding["rule"], finding["table"], finding["column"], finding["message"])
    added = f"{aggregate['function']}({ref['alias']}.{ref['column']})"
    kept = found.setdefault(key, {**finding, "alias": ref["alias"], "added": []})
    if added not in kept["added"]:
        kept["added"].append(added)


def _added(aggregate: Mapping) -> list[Mapping]:
    """The columns added up, without those only a CASE condition reads."""
    return [ref for ref in aggregate["columns"] if not ref.get("condition")]


def _reads(scopes: Mapping, scope: Mapping, aggregate: Mapping, ref: Mapping, table: str) -> list[_Read]:
    near = [(tree, True) for tree in [*_trees(scope, ref["alias"]), *aggregate["filters"]]]
    inner = _inner_scopes(scopes, scope)
    reads = []
    for target in ref["targets"]:
        if target["table"] == table:
            owner, _, alias = target["read"].partition(":")
            far = [(tree, False) for each in inner
                   for tree in _trees(each, alias if each["id"] == owner else None)]
            reads.append(_Read(target["read"], scope, ref["alias"], (*near, *far)))
    return reads


def _trees(scope: Mapping, alias: Optional[str]) -> list[Mapping]:
    """The conditions that limit the rows ``alias`` brings into the scope; without an alias,
    those that limit every source."""
    return [entry["tree"] for entry in scope["filters"]
            if (entry["applies_to"] in (None, alias)
                and (entry["except"] is None or alias not in (None, entry["except"])))]


def _inner_scopes(scopes: Mapping, scope: Mapping) -> list[Mapping]:
    seen: dict[str, Mapping] = {}
    waiting = list(scope["inputs"])
    while waiting:
        name = waiting.pop()
        if name not in seen and name in scopes:
            seen[name] = scopes[name]
            waiting += scopes[name]["inputs"]
    return list(seen.values())


# ---------------------------------------------------------------- the judgement


def _judge(report: Mapping, reads: list[_Read]) -> list[dict]:
    views, problem = _views_read(report, reads)
    if problem is not None:
        return [problem]
    found = []
    for view in views:
        columns = dict.fromkeys(item["column"].casefold() for item in _row_items(view))
        for column in columns:
            finding = _judge_rows(report, view, column, reads)
            if finding is not None:
                found.append(finding)
    return found


def _views_read(report: Mapping, reads: list[_Read]) -> tuple[list[Mapping], Optional[dict]]:
    """The views the query reads one at a time, or the finding when it mixes them."""
    views = list(report["views"])
    for column in list(views[0].get("fix") or {}):
        grouped = _grouped(reads, column)
        if grouped == "yes":
            continue
        values = [_fixed_value(view, column) for view in views]
        kept, unclear = _kept(reads, column, [*dict.fromkeys(values), REST])
        if len(kept) > 1:
            return [], _view_finding(report, column, values, unclear or grouped == "unclear")
        views = [view for view in views if _fixed_value(view, column) in kept]
        if not views:
            return [], None  # pinned to a value the catalog does not register: nothing to go by
    return views, None


def _fixed_value(view: Mapping, column: str):
    return next((v for c, v in (view.get("fix") or {}).items() if c.casefold() == column.casefold()), None)


def _judge_rows(report: Mapping, view: Mapping, column: str, reads: list[_Read]) -> Optional[dict]:
    grouped = _grouped(reads, column)
    if grouped == "yes":
        return None
    groups = [g for g in view["additive_rows"] if g["column"].casefold() == column]
    named = dict.fromkeys(
        value for item in _row_items(view) if item["column"].casefold() == column
        for value in item.get("values") or []
    )
    # a value the query names and the view does not is one of the rest
    rows = [*named, *_literals(reads, column, named), REST] if any(g.get("rest") for g in groups) else [*named]
    kept, unclear = _kept(reads, column, rows)
    if len(kept) < 2 and REST not in kept:
        return None
    outside = min(([r for r in kept if not _in_group(r, g)] for g in groups), key=len, default=kept)
    if not outside:
        return None
    return _rows_finding(report, view, groups, outside, unclear or grouped == "unclear")


def _row_items(view: Mapping) -> list[Mapping]:
    return [*view["additive_rows"], *view["other_rows"]]


def _in_group(row, group: Mapping) -> bool:
    if row is REST or isinstance(row, _Unnamed):
        return bool(group.get("rest"))
    return row in (group.get("values") or [])


def _literals(reads: list[_Read], column: str, named: Iterable) -> list:
    """The values the conditions compare the column with that no registered row has."""
    found: dict[str, None] = {}
    for read in reads:
        waiting = list(read.trees)
        while waiting:
            tree, near = waiting.pop()
            waiting += [(arg, near) for arg in tree.get("args") or []]
            if tree["op"] in ("=", "in") and _own(tree["ref"], column, read, near):
                found.update(dict.fromkeys(tree["values"]))
    known = [value for value in named if value is not None]
    return [_Unnamed(value) for value in found if not any(_same(value, k) for k in known)]


def _grouped(reads: list[_Read], column: str) -> str:
    """``yes`` when the aggregate is grouped by the column itself, ``unclear`` when by an
    expression over it or by a name that reaches no physical column, else ``no``."""
    answer = "no"
    for ref in reads[0].scope["group_by"]:
        about = _is_column(ref, column, reads)
        if about and not ref.get("expression"):
            return "yes"
        if about or not (ref["targets"] or ref["ambiguous"]):
            answer = "unclear"
    return answer


def _kept(reads: list[_Read], column: str, rows: list) -> tuple[list, bool]:
    """The rows some read keeps, and whether a condition on the column was not understood."""
    kept, unclear = [], False
    for row in rows:
        if any(all(True in _outcomes(tree, column, row, read, near) for tree, near in read.trees)
               for read in reads):
            kept.append(row)
    for read in reads:
        unclear = unclear or any(_unclear(tree, column, read, near) for tree, near in read.trees)
    return kept, unclear


# ----------------------------------------------------------- testing one row value


def _is_column(ref: Mapping, column: str, reads: Iterable[_Read]) -> bool:
    if ref["ambiguous"]:  # a bare name among several sources: it may well be this column
        return ref["column"].casefold() == column.casefold()
    wanted = {read.read for read in reads}
    return any(t["read"] in wanted and t["column"].casefold() == column.casefold() for t in ref["targets"])


def _own(ref: Mapping, column: str, read: _Read, near: bool) -> bool:
    """Whether a condition's column is this read's column -- and, in the aggregate's own
    scope (``near``), by the same alias: a CTE read twice is two sets of rows."""
    if near and not ref["ambiguous"] and ref["alias"] != read.alias:
        return False
    return _is_column(ref, column, [read])


_ANY = frozenset((True, False, None))  # None is SQL's NULL: neither true nor false


def _outcomes(tree: Mapping, column: str, row, read: _Read, near: bool) -> frozenset:
    """What the tree can come to for a row holding ``row`` in ``column``, whatever its other
    columns hold. The row is kept when it can be true."""
    op = tree["op"]
    if op in ("and", "or"):
        left, right = (_outcomes(arg, column, row, read, near) for arg in tree["args"])
        join = _and if op == "and" else _or
        return frozenset(join(a, b) for a in left for b in right)
    if op == "not":
        return frozenset(None if value is None else not value
                         for value in _outcomes(tree["args"][0], column, row, read, near))
    if op == "opaque" or not _own(tree["ref"], column, read, near):
        return _ANY
    return frozenset((_leaf(op, tree["values"], row),))


def _and(a: Optional[bool], b: Optional[bool]) -> Optional[bool]:
    return False if False in (a, b) else None if None in (a, b) else True


def _or(a: Optional[bool], b: Optional[bool]) -> Optional[bool]:
    return True if True in (a, b) else None if None in (a, b) else False


def _leaf(op: str, values: list, row) -> Optional[bool]:
    if op == "is_null":
        return row is None
    if row is None:
        return None
    if row is REST:
        return False  # a literal names no unnamed row
    if op == "like":
        return re.fullmatch(_pattern(values[0]), row, flags=re.DOTALL) is not None
    return any(_same(value, row) for value in values)


def _same(literal: str, value: str) -> bool:
    if literal == value:
        return True
    try:
        return float(literal) == float(value)
    except ValueError:
        return False


def _pattern(like: str) -> str:
    return "".join({"%": ".*", "_": "."}.get(char, re.escape(char)) for char in like)


def _unclear(tree: Mapping, column: str, read: _Read, near: bool) -> bool:
    if tree["op"] == "opaque":
        return any(_own(ref, column, read, near) for ref in tree["refs"])
    return any(_unclear(arg, column, read, near) for arg in tree.get("args") or [])


# ------------------------------------------------------------------- wording


def _quoted(value: Optional[str]) -> str:
    return "NULL" if value is None else "'" + value.replace("'", "''") + "'"


def _shown(row) -> str:
    return "其余没有点名的行" if row is REST else "（空值）" if row is None else f"「{row}」"


def row_condition(view: Mapping, group: Mapping) -> str:
    """The SQL condition that keeps exactly the rows of one additive group."""
    column = group["column"]
    if not group.get("rest"):
        return _listed(column, group["values"])
    own = group.get("values") or []
    others = [v for item in _row_items(view) if item["column"].casefold() == column.casefold()
              for v in item.get("values") or [] if v not in own]
    others = list(dict.fromkeys(others))
    texts = [_quoted(v) for v in others if v is not None]
    kept = f"{column} NOT IN ({', '.join(texts)})" if texts else ""
    if kept and None not in others:
        return f"({kept} OR {column} IS NULL)"  # NOT IN alone drops a NULL row, which is one of the rest
    if None in others and not kept:
        return f"{column} IS NOT NULL"
    return kept


def _listed(column: str, values: list) -> str:
    texts = [_quoted(v) for v in values if v is not None]
    parts = [f"{column} IN ({', '.join(texts)})"] if texts else []
    parts += [f"{column} IS NULL"] if None in values else []
    return parts[0] if len(parts) == 1 else f"({' OR '.join(parts)})"


def rows_text(item: Mapping) -> str:
    """What one ``other_rows`` entry repeats: ``「合计」（是「机构明细」的合计）``."""
    names = "、".join(_shown(value) for value in item["values"])
    says = []
    if item.get("covers"):
        says.append(f"是「{item['covers']}」的合计")
    if item.get("overlaps"):
        says.append("与 " + "、".join(_shown(value) for value in item["overlaps"]) + " 重复计算")
    if item.get("definition"):
        says.append(item["definition"])
    return names + (f"（{'；'.join(says)}）" if says else "")


def _where_text(view: Mapping) -> str:
    fixed = "、".join(f"{c} = {_quoted(v)}" for c, v in (view.get("fix") or {}).items())
    return f"（{fixed} 时）" if fixed else ""


def _view_finding(report: Mapping, column: str, values: list, unclear: bool) -> dict:
    shown = "、".join(_quoted(value) for value in dict.fromkeys(values))
    message = (
        f"{report['table']} 的 {column} 要先固定成一个值才能汇总：同一批数在每个取值下各有一份，"
        f"不固定就会重复计算。登记的取值：{shown}。"
    )
    return _finding("report_view_not_fixed", report, column, message, unclear,
                    {"fix": {column: list(dict.fromkeys(values))}})


def _rows_finding(report: Mapping, view: Mapping, groups: list, outside: list, unclear: bool) -> dict:
    column = (groups or view["other_rows"])[0]["column"]
    others = [i for i in view["other_rows"] if i["column"].casefold() == column.casefold()]
    told = []
    for item in others:
        values = [v for v in item["values"] if v in outside]
        if values:
            told.append(rows_text({**item, "values": values}))
    listed = {v for item in others for v in item["values"]}
    told += [_shown(row) for row in outside if row is not REST and row not in listed]
    if REST in outside:
        told.append(_shown(REST))
    choices = "；".join(f"「{g['name']}」：{row_condition(view, g) or '全部行'}" for g in groups)
    advice = f"只取可以相加的一组行（{choices}）" if groups else "这一列没有登记可以相加的行"
    message = (
        f"{report['table']}{_where_text(view)}的 {column} 里，有些行不能和选中的其他行相加："
        f"{'、'.join(told)}。{advice}，或只取一行，或按 {column} 分组。"
    )
    return _finding("report_rows_overlap", report, column, message, unclear, {
        "outside": [row for row in outside if row is not REST],
        "additive_rows": [{"name": g["name"], "condition": row_condition(view, g)} for g in groups],
    })


def _finding(rule: str, report: Mapping, column: str, message: str, unclear: bool, catalog: dict) -> dict:
    if unclear:
        rule = "report_rows_unchecked"
        message = f"{column} 上有读不出取值的条件或分组，判断不了选中了哪些行，请自己核对。{message}"
    return {"rule": rule, "table": report["table"], "column": column, "message": message,
            "catalog": catalog}
