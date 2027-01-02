"""``catalog check-sql``: what the catalog says about a query an agent wrote.

An agent reads the catalog (``search``, ``context``) and then writes SQL. ``check_sql``
compares that SQL, handed over as the plain facts ``scope.query_facts`` extracts, with the
built ``ontology-json/3`` document, and lists what does not agree. Every rule fires only on
what the two together settle; where they cannot tell, it says nothing or says ``info``:

- ``table_not_in_catalog`` (info): a physical table with no representation, so nothing about
  it can be checked.
- ``unknown_column`` (error): a column a table does not have. The document records a table's
  columns only as its bindings, and a catalog may bind some of a table's columns and not the
  others; the only statement of how many columns the table has is the table card count
  ``evidence.representations[t].declared_columns`` (``build --tables``). So a column is called
  absent only when that count is present and equals the number of bound columns. Otherwise an
  unbound column is ``column_unchecked`` (info).
- ``join_not_recorded`` (warning): judged once per JOIN between two reads (or per WHERE
  across two aliases), over all its equality pairs. One pair that shares an identifier (both
  ``identifier`` / ``foreign_identifier`` bindings of the same ref) or appears in a JOIN the
  corpus evidence recorded carries the join, and the other pairs (a date, an environment) only
  narrow it. When none does, one finding lists every pair asked and the pairs the catalog
  records between the two tables. A JOIN with a pair whose side reaches no single physical
  column, or a column the catalog does not bind, is not judged.
- ``join_differs_from_platform`` (info): a JOIN the catalog backs, on other columns than the
  pair more than half of the platform's tasks joining the two tables use (``usual_pair``, the
  pair ``context`` puts in its skeleton; a few tasks count only for a pair no coarser). Another path may be just what the question needs,
  so it only asks for a second look.
- ``missing_partition_filter`` (warning): a read of a ``snapshot`` table whose bindings carry
  ``time_role: partition`` (each partition a full copy), or the validity window of a zipper
  (``valid_from`` / ``valid_to``), with no WHERE or JOIN ON predicate on any column of that
  group anywhere in the statement that reaches this read. The partition of an
  ``incremental`` table is the batch that wrote a row, and a period is read across
  partitions, so it is not judged; nor is the partition of a table whose form the catalog
  leaves ``unknown`` (or of a zipper): an agent acts on every line it reads, and a line
  that cannot say whether to add a partition predicate pushes it to add one. ``context``
  says in those cases how to read the partition.
- ``inner_snapshot_added_up`` (warning) and ``inner_snapshot_unchecked`` (info): a SUM, COUNT or
  AVG over a table whose one partition holds several copies (the representation's
  ``inner_snapshot``) adds the copies up (``inner_snapshot_rows``).
- ``fan_out_unaggregated`` (warning): a SUM or COUNT (not DISTINCT, not windowed, not
  ``COUNT(*)``) whose columns all belong to one table A read directly in a SELECT, and another
  table B read directly in the same SELECT and joined to A (not SEMI / ANTI) whose recorded
  grain is not covered by the join columns plus the columns of B a predicate pins (a zipper's
  window pins its start), nor by the GROUP BY. Only B decides; A's own grain does not matter.
  A B reduced in a subquery first is not a direct read, and a B with no recorded grain is not
  judged.
- ``code_value_unknown`` (warning): a column whose binding or attribute has listed code values
  compared with ``=`` or ``IN`` to a literal that is not one of them. Code sets whose values
  live in a lookup table, and columns that store meanings or keys (``holds``), are not judged.

- ``placeholder_value_compared`` (warning or info): a column compared with ``=`` or ``IN``
  (including ``NOT IN``) to the placeholder filler ``'待确认'``, which is no value of any column:
  as written ``=`` / ``IN`` match no row and ``NOT IN`` excludes none (and drops NULL rows). A
  warning, with the values, when the column has values whose meaning is known: the query could
  take the best founded of them and still say what is open. An info when it has none, where the
  filler is all there is to write. The filler is not judged again as a code value.
- ``unreplaced_parameter`` (warning): a scheduler's parameter (``'${bizdate}'``) left in a
  condition, with or without quotes, in a function or not (``unreplaced_parameters``); it is not judged as a code value either.
- ``measure_repeated`` (warning) and ``measure_repeat_unchecked`` (info): a SUM over rows that
  store one and the same figure, by the binding's ``repeats_over`` -- or, when the catalog does
  not say, that may (``measure_repeats``).
- ``partition_value_format`` (warning): a partition column (``time_role: partition``) compared
  to a date literal whose shape (``yyyyMMdd`` or ``yyyy-MM-dd``) differs
  from the column's shape in the table's semantics document: the shape every literal compared
  with that column there shares, or, with no such literal, the one date pattern the column's own
  entry writes. Only when semantics are given and one shape is found; otherwise it says nothing.

- ``report_view_not_fixed`` (warning), ``report_rows_overlap`` (warning) and
  ``report_rows_unchecked`` (info): a SUM, COUNT or AVG over a column of a table the catalog
  registers as a report adds up rows that may not be added to each other (``report_rows``).
- ``identifier_codes_unconfirmed`` (warning): a JOIN on one identifier where a column is among
  its ``spellings`` with ``codes_unconfirmed`` -- the catalog takes the two for one identifier,
  and nobody has confirmed they are written in one set of codes.
- ``free_text_compared`` (warning): a column whose attribute is ``free_text`` tested with ``=``
  or ``IN``: the other spellings of the same thing are missed.
- ``value_not_seen`` (info): a column nobody listed values for, compared with a value that is in
  none of the reads the catalog keeps, one of which listed every value. It says of which
  partitions; ``code_value_unknown`` adds the same of a column with codes.
- ``pending_definition`` (info): a ``/* 待确认：… */`` placeholder the agent left for a
  definition the catalog does not give, also listed in the result's ``placeholders`` with the
  physical column it follows when ``query_facts`` settled one. It never blocks.

Nothing here reads a file or the SQL text; the command composes the two halves.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Optional

from .catalog_joins import (
    backed_pairs,
    grain_columns,
    pair_backed,
    pair_tasks,
    partition_columns,
    pin_window,
    time_groups,
    uncovered,
    usual_pair,
)
from .catalog_value_meanings import basis_text
from .catalog_values import column_values
from .catalog_view import FREE_TEXT, CatalogView, is_unconfirmed
from .catalog_readers import unmapped_table, unmapped_text
from .date_shapes import date_shape, semantic_date_shape
from .inner_snapshot_rows import inner_snapshot_findings
from .measure_repeats import measure_repeat_findings
from .report_rows import report_findings
from .unreplaced_parameters import is_parameter, parameter_findings

__all__ = ["CHECK_FORMAT", "RULES", "check_sql", "placeholders_of", "render_check_sql_text"]

CHECK_FORMAT = "catalog-sql-check/1"
# rule id -> severity (a finding may carry its own), in the order findings are listed
RULES = {
    "unknown_column": "error",
    "join_not_recorded": "warning",
    "join_differs_from_platform": "info",
    "identifier_codes_unconfirmed": "warning",
    "missing_partition_filter": "warning",
    "inner_snapshot_added_up": "warning",
    "fan_out_unaggregated": "warning",
    "measure_repeated": "warning",
    "report_view_not_fixed": "warning",
    "report_rows_overlap": "warning",
    "code_value_unknown": "warning",
    "free_text_compared": "warning",
    "unreplaced_parameter": "warning",
    "value_not_seen": "info",
    "placeholder_value_compared": "info",
    "partition_value_format": "warning",
    "table_not_in_catalog": "info",
    "column_unchecked": "info",
    "report_rows_unchecked": "info",
    "inner_snapshot_unchecked": "info",
    "measure_repeat_unchecked": "info",
    "pending_definition": "info",
}
SEVERITY_TEXT = {"error": "错误", "warning": "警告", "info": "提示"}
_PREDICATE_CLAUSES = ("where", "join")
PLACEHOLDER_FILLER = "待确认"
_EQUALITY_OPS = ("=", "in")


def check_sql(document: Mapping, statements: Iterable[Mapping],
              semantics: Optional[Mapping] = None) -> dict:
    """``{doc_format, tables, findings}`` for the query statements' facts. ``semantics``
    (``{db.table: table-semantics document}``) is read only for the partition value format and for the open
    questions on what tells a table's rows apart."""
    view = CatalogView(document)
    formats: dict = {}
    statements = list(statements)
    findings: list[dict] = []
    tables: dict[str, dict] = {}
    for statement in statements:
        number = statement["statement"]
        for read in statement["reads"]:
            entry = tables.setdefault(read["table"], _table_entry(view, read["table"]))
            if number not in entry["statements"]:
                entry["statements"].append(number)
        found: list[dict] = []
        found += _missing_tables(view, statement, document)
        found += _columns(view, statement)
        found += _joins(view, statement)
        found += _codes_unconfirmed(view, statement)
        found += _partition_filters(view, statement)
        found += inner_snapshot_findings(view.representation, partition_columns, statement)
        found += _fan_out(view, statement)
        found += measure_repeat_findings(view, statement, lambda table: _semantics_of(semantics, table))
        found += report_findings(view.report, statement)
        found += _code_values(view, statement)
        found += _free_text(view, statement)
        found += _not_seen(view, statement)
        found += _fillers(view, statement)
        found += parameter_findings(statement)
        found += _partition_formats(view, statement, semantics, formats)
        found += _pending(statement)
        order = list(RULES)
        found.sort(key=lambda f: order.index(f["rule"]))
        findings += [{"rule": f["rule"], "severity": RULES[f["rule"]], "statement": number,
                      **{k: v for k, v in f.items() if k != "rule"}} for f in found]
    return {
        "doc_format": CHECK_FORMAT,
        "statements": [s["statement"] for s in statements],
        "tables": list(tables.values()),
        "placeholders": placeholders_of(statements),
        "findings": findings,
    }


def placeholders_of(statements: Iterable[Mapping]) -> list[dict]:
    """Every ``待确认`` placeholder of the statements' facts, with the physical column it
    follows when ``query_facts`` settled one (``table`` / ``column``), else None."""
    found = []
    for statement in statements:
        for placeholder in statement.get("placeholders") or []:
            targets = placeholder.get("targets") or []
            target = targets[0] if len(targets) == 1 else None
            found.append({
                "statement": statement["statement"],
                "text": placeholder["text"],
                "written": placeholder.get("written"),
                "table": target["table"] if target else None,
                "column": target["column"] if target else None,
            })
    return found


def _pending(statement: Mapping) -> list[dict]:
    """One ``info`` finding a placeholder: a definition the query leaves open on purpose."""
    found = []
    for placeholder in placeholders_of([statement]):
        if placeholder["table"]:
            where = f"（写在 {placeholder['written']} 的比较之后，即 {placeholder['table']}." \
                    f"{placeholder['column']}）"
        elif placeholder["written"]:
            where = f"（写在 {placeholder['written']} 的比较之后，这个名字落不到唯一一列）"
        else:
            where = ""
        found.append({
            "rule": "pending_definition",
            "table": placeholder["table"],
            "column": placeholder["column"],
            "text": placeholder["text"],
            "message": (
                f"待确认的定义：{placeholder['text'] or '（占位没有写缺什么）'}{where}。"
                "目录没有给出它，查询里留了占位；提问者同意后用 catalog pending add --from-sql 记下来交给目录负责人。"
            ),
        })
    return found


def _table_entry(view: CatalogView, table: str) -> dict:
    rep = view.representation(table)
    if rep is None:
        return {"table": table, "in_catalog": view.report(table) is not None, "concept": None,
                "columns_complete": None, "statements": []}
    return {
        "table": rep["table"],
        "in_catalog": True,
        "concept": rep["concept"],
        "columns_complete": _complete(view, rep),
        "statements": [],
    }


def _bound(rep: Mapping) -> dict[str, Mapping]:
    return {str(b["column"]).casefold(): b for b in rep["bindings"]}


def _complete(view: CatalogView, rep: Mapping) -> bool:
    """Whether the bindings are every column the table has, by its table card's count."""
    declared = view.rep_evidence(rep["table"]).get("declared_columns")
    return isinstance(declared, int) and declared == len(_bound(rep))


def _all_refs(statement: Mapping):
    for scope in statement["scopes"]:
        for ref in scope["refs"]:
            yield scope, ref


def _single_target(ref: Mapping) -> Optional[Mapping]:
    targets = ref.get("targets") or []
    return targets[0] if len(targets) == 1 else None


# ------------------------------------------------------- tables and columns


def _missing_tables(view: CatalogView, statement: Mapping, document: Mapping) -> list[dict]:
    seen: dict[str, dict] = {}
    for read in statement["reads"]:
        if (view.representation(read["table"]) is None and view.report(read["table"]) is None
                and read["table"] not in seen):
            seen[read["table"]] = {
                "rule": "table_not_in_catalog",
                "table": read["table"],
                "alias": read["alias"],
                "message": f"目录里没有表 {read['table']} 的表示，它的列、关联和码值都无法核对。"
                + (f"{unmapped_text(left_out)}。" if (left_out := unmapped_table(document, read["table"])) else ""),
            }
    return list(seen.values())


def _columns(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for _scope, ref in _all_refs(statement):
        for target in ref["targets"]:
            rep = view.representation(target["table"])
            if rep is None:
                continue
            key = (rep["table"], target["column"].casefold())
            if key in found or key[1] in _bound(rep):
                continue
            columns = [b["column"] for b in rep["bindings"]]
            if _complete(view, rep):
                found[key] = {
                    "rule": "unknown_column",
                    "table": rep["table"],
                    "column": target["column"],
                    "alias": ref["alias"],
                    "message": (
                        f"表 {rep['table']} 没有列 {target['column']}：目录按表卡记录了它的全部 "
                        f"{len(columns)} 列。"
                    ),
                    "catalog": {"columns": columns},
                }
            else:
                declared = view.rep_evidence(rep["table"]).get("declared_columns")
                total = f"元数据声明 {declared} 列" if declared is not None else "没有表卡说明共有几列"
                found[key] = {
                    "rule": "column_unchecked",
                    "table": rep["table"],
                    "column": target["column"],
                    "alias": ref["alias"],
                    "message": (
                        f"目录没有绑定 {rep['table']}.{target['column']}，但目录只绑定了这张表的 "
                        f"{len(columns)} 列（{total}），无法判断这一列是否存在。"
                    ),
                    "catalog": {"columns": columns},
                }
    return list(found.values())


# -------------------------------------------------------------------- joins


def _joins(view: CatalogView, statement: Mapping) -> list[dict]:
    """One judgement per JOIN between two reads (or per WHERE across two aliases)."""
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for join in scope["joins"]:
            groups: dict[frozenset, list] = {}
            for pair in join["pairs"]:
                key = frozenset((pair["left"]["alias"], pair["right"]["alias"]))
                groups.setdefault(key, []).append(pair)
            for pairs in groups.values():
                finding = _join_finding(view, pairs)
                if finding is not None:
                    key = tuple(sorted(
                        f"{p['left']['table']}.{p['left']['column']}={p['right']['table']}."
                        f"{p['right']['column']}".casefold()
                        for p in finding["pairs"]
                    ))
                    found.setdefault(key, finding)
    return list(found.values())


def _placed(view: CatalogView, pair: Mapping, first_alias: str) -> Optional[list[tuple]]:
    """``[(rep, binding, ref), (rep, binding, ref)]`` with ``first_alias`` first, or None
    when a side is not one bound catalog column."""
    refs = [pair["left"], pair["right"]]
    if refs[0]["alias"] != first_alias:
        refs.reverse()
    sides = []
    for ref in refs:
        target = _single_target(ref)
        rep = view.representation(target["table"]) if target else None
        binding = _bound(rep).get(target["column"].casefold()) if rep else None
        if binding is None:
            return None
        sides.append((rep, binding, ref))
    return sides


def _pair_recorded(view: CatalogView, sides: list[tuple]) -> bool:
    (rep_a, bind_a, _), (rep_b, bind_b, _) = sides
    return pair_backed(view, rep_a, bind_a, rep_b, bind_b)


def _join_finding(view: CatalogView, pairs: list[Mapping]) -> Optional[dict]:
    """A finding when no equality of one JOIN is backed by the catalog, or when the backed
    ones are not those the platform's tasks mostly use.

    One backed pair carries the join; the others only narrow it (a date, an environment).
    A pair whose side is not one bound catalog column might be the real key, so the JOIN
    is then not judged.
    """
    first_alias = pairs[0]["left"]["alias"]
    placed = []
    for pair in pairs:
        sides = _placed(view, pair, first_alias)
        if sides is None:
            return None
        placed.append(sides)
    (rep_a, bind_a, ref_a), (rep_b, _bind_b, ref_b) = placed[0]
    asked = [
        {
            "left": {"table": ra["table"], "column": ba["column"], "alias": fa["alias"]},
            "right": {"table": rb["table"], "column": bb["column"], "alias": fb["alias"]},
        }
        for (ra, ba, fa), (rb, bb, fb) in placed
    ]
    recorded = backed_pairs(view, rep_a, rep_b)
    used = max(pair_tasks(view, *(f"{p[side]['table']}.{p[side]['column']}" for side in ("left", "right"))) or 0
               for p in asked)
    where = {
        "table": rep_a["table"],
        "column": bind_a["column"],
        "alias": ref_a["alias"],
        "left": {"table": rep_a["table"], "alias": ref_a["alias"]},
        "right": {"table": rep_b["table"], "alias": ref_b["alias"]},
        "pairs": asked,
    }
    asked_text = "；".join(
        f"{p['left']['table']}.{p['left']['column']} = {p['right']['table']}.{p['right']['column']}"
        for p in asked
    )
    if any(_pair_recorded(view, sides) for sides in placed):
        usual = usual_pair(view, rep_a, rep_b, recorded)
        if usual is None or used >= usual["tasks"]:
            return None
        return {
            "rule": "join_differs_from_platform",
            **where,
            "message": (
                f"{rep_a['table']} 与 {rep_b['table']} 按 {asked_text} 关联，平台上这样连的有 {used} 个任务；"
                f"连接这两张表的 {usual['of']} 个任务里有 {usual['tasks']} 个用 {usual['left']} = {usual['right']}。"
                "两种写法可能是两条不同的路径：确认问题要的是哪一条，不必为了一致而改。"
            ),
            "catalog": {"usual": usual},
        }
    shown = "；".join(f"{p['left']} = {p['right']}" for p in recorded) or "无"
    seen = f"平台上有 {used} 个任务这样连，可以据此去确认两列是不是同一个东西。" if used else ""
    return {
        "rule": "join_not_recorded",
        **where,
        "message": (
            f"{rep_a['table']}（别名 {ref_a['alias']}）与 {rep_b['table']}（别名 "
            f"{ref_b['alias']}）的关联在目录里没有依据：关联条件 {asked_text} 中没有一对是同一个"
            f"标识，语料中也没有见过。目录记录的关联：{shown}。{seen}"
        ),
        "catalog": {"recorded": recorded},
    }


def _codes_unconfirmed(view: CatalogView, statement: Mapping) -> list[dict]:
    """A JOIN whose two columns are one identifier, one of them written in codes nobody has
    confirmed to be the same set."""
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for join in scope["joins"]:
            for pair in join["pairs"]:
                sides = _placed(view, pair, pair["left"]["alias"])
                if sides is None:
                    continue
                (rep_a, bind_a, ref_a), (rep_b, bind_b, _) = sides
                identifier = view.identifiers.get(bind_a.get("ref"))
                columns = [(rep_a["table"], bind_a["column"]), (rep_b["table"], bind_b["column"])]
                if identifier is None or bind_a["ref"] != bind_b.get("ref") or columns[0] == columns[1]:
                    continue
                doubted = [c for c in columns if _doubted(identifier, *c)]
                if not doubted:
                    continue
                found.setdefault(tuple(sorted(columns)), {
                    "rule": "identifier_codes_unconfirmed",
                    "table": rep_a["table"],
                    "column": bind_a["column"],
                    "alias": ref_a["alias"],
                    "message": (
                        f"{'.'.join(columns[0])} 与 {'.'.join(columns[1])} 在目录里算同一个标识"
                        f"「{identifier['name']}」，但 {'、'.join('.'.join(c) for c in doubted)} "
                        "是否用同一套编码没有确认：编码不同时关联不上的行会悄悄丢掉。"
                        "先数一下关联不上的行，答案里说明。"
                    ),
                    "catalog": {"identifier": identifier["id"]},
                })
    return list(found.values())


def _doubted(identifier: Mapping, table: str, column: str) -> bool:
    """Whether the spelling that names the column (one with a table first) is unconfirmed."""
    spelt = [s for s in identifier["spellings"] if s["column"].casefold() == column.casefold()
             and s.get("table") in (None, table)]
    spelt.sort(key=lambda s: s.get("table") is None)
    return bool(spelt and spelt[0].get("codes_unconfirmed"))


# -------------------------------------------------------- partition filters


def _predicated(statement: Mapping) -> tuple[set, set]:
    """``(read, column)`` pairs a WHERE / JOIN ON predicate reaches, and ``(scope, column)``
    for bare names that could belong to any source of their scope."""
    reached, bare = set(), set()
    for scope, ref in _all_refs(statement):
        if ref["clause"] not in _PREDICATE_CLAUSES:
            continue
        if ref["ambiguous"]:
            bare.add((scope["id"], ref["column"].casefold()))
        for target in ref["targets"]:
            reached.add((target["read"], target["column"].casefold()))
    return reached, bare


def _partition_filters(view: CatalogView, statement: Mapping) -> list[dict]:
    reached, bare = _predicated(statement)
    found = []
    for read in statement["reads"]:
        rep = view.representation(read["table"])
        report = view.report(read["table"])
        if rep is None and report is None:
            continue
        for name, columns in time_groups(rep) if rep else _report_time(report):
            if any(
                (read["read"], c["column"].casefold()) in reached
                or (read["scope"], c["column"].casefold()) in bare
                for c in columns
            ):
                continue
            names = "、".join(c["column"] for c in columns)
            what, rows = (
                ("分区列", "所有分区（每个分区是一份全量，跨分区会重复计数）") if name == "partition"
                else ("拉链有效期列", "所有版本")
            )
            found.append({
                "rule": "missing_partition_filter",
                "table": (rep or report)["table"],
                "alias": read["alias"],
                "column": columns[0]["column"],
                "message": (
                    f"读 {(rep or report)['table']}（别名 {read['alias']}）时没有按{what} {names} 过滤，"
                    f"会把{rows}的行一起读进来。"
                ),
                "catalog": {"columns": columns},
            })
    return found


def _report_time(report: Mapping) -> list[tuple]:
    """``time_groups`` for a table registered only as a report: its period column, when each
    period holds the whole report."""
    time = report["time"]
    if time["kind"] != "snapshot":
        return []
    return [("partition", [{"column": time["column"], "role": "partition"}])]


# ------------------------------------------------------------------ fan-out


def _direct(scope: Mapping, ref: Mapping) -> Optional[str]:
    """The table alias ``ref`` reads directly in ``scope``, else None."""
    target = _single_target(ref)
    if target and not ref["ambiguous"] and target["read"] == f"{scope['id']}:{ref['alias']}":
        return ref["alias"]
    return None


def _fan_out(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for finding in _scope_fan_out(view, scope):
            key = (
                finding["table"], finding["column"], finding["function"],
                finding["catalog"]["many_side"]["table"],
            )
            found.setdefault(key, finding)
    return list(found.values())


def _join_columns(scope: Mapping) -> dict[str, dict[str, set]]:
    """``alias -> {other alias: the other side's join columns}`` between tables read
    directly in the scope, over every JOIN that can repeat rows (not SEMI / ANTI)."""
    joined: dict[str, dict[str, set]] = {}
    for join in scope["joins"]:
        if "SEMI" in join["kind"] or "ANTI" in join["kind"]:
            continue
        for pair in join["pairs"]:
            a, b = _direct(scope, pair["left"]), _direct(scope, pair["right"])
            if not a or not b or a == b:
                continue
            joined.setdefault(a, {}).setdefault(b, set()).add(pair["right"]["column"].casefold())
            joined.setdefault(b, {}).setdefault(a, set()).add(pair["left"]["column"].casefold())
    return joined


def _scope_fan_out(view: CatalogView, scope: Mapping) -> list[dict]:
    """A SUM / COUNT over one side is inflated by every other side the join leaves
    non-unique: only the other side's grain decides, never the summed side's own."""
    joined = _join_columns(scope)
    found = []
    for aggregate in scope["aggregates"]:
        if aggregate["distinct"] or not aggregate["columns"] or aggregate["function"] == "AVG":
            continue
        owners = {_direct(scope, ref) for ref in aggregate["columns"]}
        if len(owners) != 1 or None in owners:
            continue
        summed = owners.pop()
        for other, columns in joined.get(summed, {}).items():
            rep = view.representation(scope["sources"][other]["table"])
            grain = grain_columns(rep) if rep else None
            if grain is None or _other_side_unique(scope, other, rep, grain, columns):
                continue
            found.append(_fan_out_finding(scope, aggregate, summed, other, rep, grain, columns))
    return found


def _other_side_unique(scope: Mapping, alias: str, rep: Mapping, grain: list, joined: set) -> bool:
    """Whether at most one row of ``alias`` meets each row of the summed side: its grain is
    covered by the join columns and the columns a predicate pins, or it is grouped by it."""
    grouped = {r["column"] for r in scope["group_by"] if _direct(scope, r) == alias}
    if not uncovered(grain, grouped):
        return True
    pinned = {
        r["column"].casefold()
        for r in scope["refs"]
        if r["clause"] in _PREDICATE_CLAUSES and _direct(scope, r) == alias
    }
    return not uncovered(grain, joined | pin_window(rep, pinned))


def _fan_out_finding(
    scope: Mapping, aggregate: Mapping, summed: str, other: str, rep: Mapping, grain: list,
    joined: set,
) -> dict:
    table = scope["sources"][summed]["table"]
    column = aggregate["columns"][0]["column"]
    join_columns = [b["column"] for b in rep["bindings"] if b["column"].casefold() in joined]
    return {
        "rule": "fan_out_unaggregated",
        "table": table,
        "column": column,
        "alias": summed,
        "function": aggregate["function"],
        "message": (
            f"{aggregate['function']}({summed}.{column}) 会重复计数：{rep['table']}（别名 "
            f"{other}）的粒度是 {'、'.join(grain)}，按 {'、'.join(join_columns) or '这些列'} 关联"
            f"时一行 {table} 会对上多行。先在子查询里把 {other} 聚合到关联列、用谓词钉住它其余"
            "的粒度列，或改用 DISTINCT。"
        ),
        "catalog": {
            "many_side": {
                "table": rep["table"],
                "alias": other,
                "grain": list(grain),
                "join_columns": join_columns,
            },
        },
    }


# -------------------------------------------------------------- code values


def _listed_values(view: CatalogView, binding: Mapping) -> Optional[list[dict]]:
    """The values the catalog lists for a column, or None when it cannot list them all."""
    if binding.get("holds") and list(binding["holds"]) != ["code"]:
        return None
    code_sets = view.translating(binding)
    ref = binding.get("ref")
    if not code_sets and ref in view.attributes:
        code_sets = view.attribute_code_sets(view.attributes[ref][0])
    if any(code_set.get("lookup") for code_set in code_sets):
        return None
    values = [
        {"value": str(v["value"]), "meaning": v.get("meaning"), "code_set": code_set["id"]}
        for code_set in code_sets
        for v in code_set.get("values") or []
    ]
    known = {v["value"] for v in values}
    for value, meaning in (binding.get("code_map") or {}).items():
        if str(value) not in known:
            values.append({"value": str(value), "meaning": meaning, "code_set": None})
    return values or None


def _same_value(literal: str, value: str) -> bool:
    if literal == value:
        return True
    try:
        return float(literal) == float(value)
    except ValueError:
        return False


def _code_values(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for comparison in scope["comparisons"]:
            if comparison["op"] not in _EQUALITY_OPS:
                continue  # a range bound is not a code value
            for target in comparison["ref"]["targets"]:
                rep = view.representation(target["table"])
                binding = _bound(rep).get(target["column"].casefold()) if rep else None
                values = _listed_values(view, binding) if binding else None
                if not values:
                    continue
                for literal in comparison["values"]:
                    if literal == PLACEHOLDER_FILLER or is_parameter(literal) \
                            or any(_same_value(literal, v["value"]) for v in values):
                        continue
                    key = (rep["table"], binding["column"], literal)
                    shown = "、".join(f"{v['value']}={v['meaning']}" if v["meaning"] else v["value"] for v in values)
                    found.setdefault(key, {
                        "rule": "code_value_unknown",
                        "table": rep["table"],
                        "column": binding["column"],
                        "alias": comparison["ref"]["alias"],
                        "value": literal,
                        "message": (
                            f"{rep['table']}.{binding['column']} 与 '{literal}' 比较，但目录列出的"
                            f"取值里没有它。可用的值：{shown}。{_read_note(view, rep, binding, literal)}"
                        ),
                        "catalog": {"values": values},
                    })
    return list(found.values())


def _read_note(view: CatalogView, rep: Mapping, binding: Mapping, literal: str) -> str:
    """What the reads of the column say of a value: where it was found, else where it was not
    -- of the partitions read, never of the table."""
    reads = column_values(view, rep["table"], binding["column"])
    held = [r["when"] for r in reads if any(_same_value(literal, v) for v in r["values"])]
    if held:
        return f"但读数据时见过它（{'；'.join(held)}），是目录漏登记了。"
    missed = [r["when"] for r in reads if r["complete"]]
    return f"读过的范围里也没有它（{'；'.join(missed)}），没读的分区不知道。" if missed else ""


def _compared(view: CatalogView, statement: Mapping):
    """``(rep, binding, alias, literals)`` of every ``=`` / ``IN`` on one bound column."""
    for scope in statement["scopes"]:
        for comparison in scope["comparisons"]:
            target = _single_target(comparison["ref"])
            rep = view.representation(target["table"]) if target else None
            binding = _bound(rep).get(target["column"].casefold()) if rep else None
            literals = [v for v in comparison["values"] if v not in ("", PLACEHOLDER_FILLER)]
            if binding and literals and comparison["op"] in _EQUALITY_OPS:
                yield rep, binding, comparison["ref"]["alias"], literals


def _free_text(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for rep, binding, alias, literals in _compared(view, statement):
        attribute = (view.attributes.get(binding.get("ref")) or ({},))[0]
        if attribute.get("free_text"):
            found.setdefault((rep["table"], binding["column"]), {
                "rule": "free_text_compared", "table": rep["table"], "column": binding["column"], "alias": alias,
                "message": f"{rep['table']}.{binding['column']} 与 '{literals[0]}' 比较，而这一列是{FREE_TEXT}。",
            })
    return list(found.values())


def _not_seen(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for rep, binding, alias, literals in _compared(view, statement):
        if _listed_values(view, binding) or binding["to"] not in ("attribute", "foreign_attribute"):
            continue
        if (view.attributes.get(binding.get("ref")) or ({},))[0].get("free_text"):
            continue  # free_text_compared says it: no list of such a column is ever whole
        reads = column_values(view, rep["table"], binding["column"])
        if not any(read["complete"] for read in reads):
            continue
        for literal in literals:
            if is_parameter(literal) or any(_same_value(literal, v) for read in reads for v in read["values"]):
                continue
            found.setdefault((rep["table"], binding["column"], literal), {
                "rule": "value_not_seen", "table": rep["table"], "column": binding["column"], "alias": alias,
                "value": literal,
                "message": (f"{rep['table']}.{binding['column']} 与 '{literal}' 比较，"
                            f"{_read_note(view, rep, binding, literal)}"),
            })
    return list(found.values())


# ------------------------------------------------- placeholder fillers


def _fillers(view: CatalogView, statement: Mapping) -> list[dict]:
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for comparison in scope["comparisons"]:
            if comparison["op"] not in _EQUALITY_OPS or PLACEHOLDER_FILLER not in comparison["values"]:
                continue
            ref = comparison["ref"]
            target = _single_target(ref)
            table, column = (target["table"], target["column"]) if target else (None, ref["column"])
            key = (table, column.casefold())
            values = _meant_values(view, target) if target else []
            shown = "、".join(
                (f"{v['value']}={v['meaning']}" if v["meaning"] else v["value"])
                + (f"（{v['basis']}）" if v.get("basis") else "") for v in values)
            found.setdefault(key, {
                "rule": "placeholder_value_compared",
                **({"severity": "warning"} if values else {}),
                "table": table,
                "column": column,
                "alias": ref["alias"],
                "message": (
                    f"{(table + '.') if table else ''}{column} 与占位值 '{PLACEHOLDER_FILLER}' 比较：它不是任何取值。"
                    "照现在的写法，= / IN 一行也取不到，NOT IN 一行也排除不掉（还会丢掉该列为空的行）。"
                    + (f"这一列有含义已知的取值：{shown}。选最有依据的写进条件，前面保留 /* 待确认：… */ 注释，"
                       "答案里说明按什么假设取的、不是这样该换哪个值。" if values else
                       "没有含义已知的取值可选：答案里说清填上取值之前这条 SQL 的结果（为空，或没有剔除），"
                       "并另给一段不加这个条件、能跑的 SQL。")
                ),
                **({"catalog": {"values": values}} if values else {}),
            })
    return list(found.values())


def _meant_values(view: CatalogView, target: Mapping) -> list[dict]:
    """The values of a column whose meaning is known, to write in place of the filler: those the
    catalog lists, then those read in the data that the owner's dictionary or a dimension table
    the platform registers explains (``basis`` says which). A guessed meaning is no ground."""
    rep = view.representation(target["table"])
    binding = _bound(rep).get(target["column"].casefold()) if rep else None
    unsure = {(code_set["id"], str(value["value"])) for code_set in view.code_sets.values()
              for value in code_set.get("values") or [] if is_unconfirmed(value)}
    if binding is None:
        return []
    listed = [v for v in _listed_values(view, binding) or []
              if (v["code_set"], v["value"]) not in unsure and (v["code_set"] or not is_unconfirmed(v))]
    read = view.binding_evidence(rep["table"], binding["column"]).get("value_meanings") or []
    return listed + [
        {"value": m["value"], "meaning": m["meaning"], "code_set": None, "basis": basis_text(m)}
        for m in read if m["basis"] in ("dictionary", "dimension") and not m.get("piece_of")
    ]


# ------------------------------------------------- partition value format


def _semantics_of(semantics: Optional[Mapping], table: str) -> Optional[Mapping]:
    wanted = table.casefold()
    return next((doc for name, doc in (semantics or {}).items()
                 if ".".join(str(name).split(".")[-2:]).casefold() == wanted), None)


def _semantic_shape(semantics: Optional[Mapping], table: str, column: str,
                    cache: dict) -> Optional[tuple[str, str]]:
    """The shared date shape of ``column`` in the table's semantics document (cached)."""
    key = (table, column.casefold())
    if key not in cache:
        cache[key] = semantic_date_shape(_semantics_of(semantics, table), column)
    return cache[key]


def _partition_formats(view: CatalogView, statement: Mapping, semantics: Optional[Mapping],
                       cache: dict) -> list[dict]:
    if not semantics:
        return []
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for comparison in scope["comparisons"]:
            target = _single_target(comparison["ref"])
            rep = view.representation(target["table"]) if target else None
            binding = _bound(rep).get(target["column"].casefold()) if rep else None
            if not binding or binding.get("time_role") != "partition":
                continue
            expected = _semantic_shape(semantics, rep["table"], binding["column"], cache)
            if expected is None:
                continue
            for literal in comparison["values"]:
                shape = date_shape(literal)
                if shape is None or shape == expected[0]:
                    continue
                found.setdefault((rep["table"], binding["column"], literal), {
                    "rule": "partition_value_format",
                    "table": rep["table"],
                    "column": binding["column"],
                    "alias": comparison["ref"]["alias"],
                    "value": literal,
                    "message": (
                        f"{rep['table']}.{binding['column']} 是分区列，写的是 '{literal}'（{shape}），"
                        + (f"表语义里这一列的值是 {expected[0]} 格式（如 '{expected[1]}'）：格式不同会一个分区也取不到。"
                           if expected[1] != expected[0] else
                           f"表语义的文字说这一列是 {expected[0]} 格式（文字说明，不是取值样例；文字和实际不符时以实际为准）："
                           "格式不同会一个分区也取不到。")
                    ),
                    "catalog": {"format": expected[0], "example": expected[1]},
                })
    return list(found.values())


# --------------------------------------------------------------------- text


def render_check_sql_text(result: Mapping) -> str:
    """The findings as short Markdown, one block a statement."""
    lines: list[str] = []
    for table in result["tables"]:
        if not table["in_catalog"]:
            state = "不在目录里"
        elif table["columns_complete"]:
            state = "目录记录了全部列"
        else:
            state = "目录只记录了部分列"
        lines.append(f"- 表 {table['table']}：{state}")
    if lines:
        lines = ["# 读到的表", *lines, ""]
    if not result["findings"]:
        lines.append("没有发现问题。")
        return "\n".join(lines) + "\n"
    for number in result["statements"]:
        mine = [f for f in result["findings"] if f["statement"] == number]
        if not mine:
            continue
        lines.append(f"# 第 {number} 条语句")
        for finding in mine:
            label = SEVERITY_TEXT[finding["severity"]]
            lines.append(f"- {label} [{finding['rule']}] {finding['message']}")
        lines.append("")
    counts = {s: sum(1 for f in result["findings"] if f["severity"] == s) for s in SEVERITY_TEXT}
    lines.append("合计：" + "，".join(f"{SEVERITY_TEXT[s]} {n}" for s, n in counts.items()))
    return "\n".join(lines) + "\n"
