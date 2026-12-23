"""The two ``catalog probes`` kinds that check a report (``catalog.reports``) on one period.

- ``report_rows`` -- per view and row column, the values the column holds with the view's
  ``fix`` pinned (``value, cnt, repeated``, at most 51 rows). ``repeated`` counts the
  combinations of the view's other dimension and row columns that hold the value on more than
  one row, NULL being a value like any other here;
- ``report_total`` -- per row that ``covers`` an additive group, whether each measure of that
  row equals the sum over the group's rows, per combination of the view's other columns. One
  query reads every measure that adds up: ``compared, total_only, members_only,
  total_repeated``, then ``m<n>_both_null, m<n>_one_null, m<n>_equal, m<n>_rounding,
  m<n>_differ`` for the n-th measure of ``about``.

What ``report_total`` compares:

- a combination is compared when it holds the total row once and at least one row of the group;
  with the total alone, the group alone or the total twice it is counted apart and compared
  with nothing;
- a NULL figure is left out of the sum, as SUM leaves it; a sum over NULLs only is NULL. NULL
  on both sides counts in ``both_null``, on one in ``one_null``, never in ``differ``;
- integers and decimals compare by value, as an ``agreement`` does, and ``float`` / ``double``
  are skipped as there. A decimal with ``s`` places off by no more than rounding each figure to
  ``s`` places can make (half a unit per row, the total included) counts in ``rounding``:
  adding rounded figures need not give the rounded total;
- a measure adds up when its metric says so (``additivity``: over the rows of one period a
  ``semi_additive`` one does too), or, with no ``additivity``, when it is a ``sum`` or a
  ``count``.

Both read one period: the report's ``time`` column has to be one of the date partitions, and
every other partition column pinned by ``fix``. ``about`` holds what decides the SQL. For
``report_rows`` that leaves the named rows out: naming a row later keeps the observation
current, and ``row_verdict`` compares it with the rows the catalog names now.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping

from .probes import (
    _DECIMAL, _LITERAL_UNSAFE, _NAME, _WHOLE_NUMBER, VALUE_ROWS, Target, _family, _name, _need,
    _Skip, _skip, _value_family,
)

REPORT_KINDS = ("report_rows", "report_total")
ROW_COLUMNS = ("value", "cnt", "repeated")
TOTAL_COUNTS = ("compared", "total_only", "members_only", "total_repeated")
MEASURE_COUNTS = ("both_null", "one_null", "equal", "rounding", "differ")
_ADDS_UP = ("sum", "count")
_NOT_LITERAL = re.compile(r"\$\{|[\x00-\x1f\x7f]")  # read as a placeholder, or no plain text
_MEASURE_COLUMN = re.compile(r"m([0-9]+)_([a-z_]+)")


# ------------------------------------------------------------------ what to check


def plan(document: Mapping) -> tuple[list[Target], list[dict]]:
    """The targets of every active report and what is skipped, in document order."""
    targets: list[Target] = []
    skipped: list[dict] = []
    aggregates = {m["id"]: m for m in document.get("metrics") or []}
    for report in document.get("reports") or []:
        covering = any("covers" in other for view in report["views"] for other in view["other_rows"])
        if report["table_status"] == "deprecated":
            kinds = REPORT_KINDS if covering else REPORT_KINDS[:1]
            skipped += [_skip(kind, {"table": report["table"]}, "table_deprecated") for kind in kinds]
            continue
        measures, refused = _measures(report, aggregates)
        found = [_rows_target(report, view, column)
                 for view in report["views"] for column in _row_columns(view)]
        found += [{"kind": "report_rows", "about": _about(report, view), "reason": "view_names_no_rows"}
                  for view in report["views"] if not _row_columns(view)]
        found += [_total_target(report, view, other, value, measures)
                  for view in report["views"] for other in view["other_rows"] if "covers" in other
                  for value in other["values"]]
        targets += [t for t in found if isinstance(t, Target)]
        skipped += [s for s in found if not isinstance(s, Target)]
        skipped += refused if covering else []
    return targets, skipped


def resolve(document: Mapping, kind: str, about: Mapping) -> dict | str:
    """``probes.resolve`` for a report's kinds: the same view, row column and total row."""
    reports = [r for r in document.get("reports") or []
               if r["table"] == about.get("table") and r["table_status"] != "deprecated"]
    if not reports:
        return "report_not_in_catalog"
    targets, skipped = plan({"reports": reports, "metrics": document.get("metrics")})
    same = [t.about for t in targets if t.kind == kind and check_key(t.about) == check_key(about)]
    if same:
        return dict(about) if about in same else same[0]
    return next((s["reason"] for s in skipped
                 if s["kind"] == kind and check_key(s["about"]) == check_key(about)),
                "report_rows_not_in_catalog")


def check_key(about: Mapping) -> tuple:
    """What tells apart the checks of one report whatever their other SQL inputs."""
    return (about.get("column"), tuple(sorted((about.get("fix") or {}).items())),
            "total" in about, about.get("total"))


def _about(report: Mapping, view: Mapping, column: str | None = None) -> dict:
    about = {"table": report["table"], **({"column": column} if column else {}),
             "fix": {name.lower(): value for name, value in sorted((view.get("fix") or {}).items())}}
    if report["time"].get("column"):
        about["time"] = report["time"]["column"].lower()
    return about


def _row_items(view: Mapping) -> list[Mapping]:
    return [*view["additive_rows"], *view["other_rows"]]


def _row_columns(view: Mapping) -> list[str]:
    return list(dict.fromkeys(item["column"].lower() for item in _row_items(view)))


def _others(view: Mapping, column: str) -> list[str]:
    """The view's other columns that tell its rows apart: dimensions and row columns."""
    names = [d["column"].lower() for d in view["dimensions"]] + _row_columns(view)
    fixed = {name.lower() for name in view.get("fix") or {}}
    return [name for name in dict.fromkeys(names) if name != column and name not in fixed]


def _not_plain(about: Mapping, columns: Iterable[str], values: Iterable) -> str | None:
    """Why the catalog's names cannot be written into a query, or None."""
    if not all(_NAME.fullmatch(name) for name in [*columns, *about["fix"]]):
        return "column_name_not_plain"
    if not all(map(_plain, about["fix"].values())):
        return "fix_value_not_plain"
    return None if all(map(_plain, values)) else "row_name_not_plain"


def _plain(value: str | None) -> bool:
    return value is None or not (_LITERAL_UNSAFE.search(value) or _NOT_LITERAL.search(value))


def _rows_target(report: Mapping, view: Mapping, column: str) -> Target | dict:
    about = {**_about(report, view, column), "with": _others(view, column)}
    refused = _not_plain(about, [column, *about["with"]], [])
    return _skip("report_rows", about, refused) if refused else Target("report_rows", about)


def _total_target(report: Mapping, view: Mapping, other: Mapping, value: str | None,
                  measures: list[str]) -> Target | dict:
    column = other["column"].lower()
    about = {**_about(report, view, column), "total": value}
    group = next(g for g in view["additive_rows"] if g["name"] == other["covers"])
    if group["column"].lower() != column:
        return _skip("report_total", about, "group_on_another_column")
    if not measures:
        return _skip("report_total", about, "no_measure_adds_up")
    own = group.get("values") or []
    if group.get("rest"):
        named = [v for item in _row_items(view) if item["column"].lower() == column
                 for v in item.get("values") or [] if v not in own]
        rows = {"not_in": list(dict.fromkeys(named))}
    else:
        rows = {"in": list(own)}
    about.update({"rows": rows, "with": _others(view, column), "measures": measures})
    refused = _not_plain(about, [column, *about["with"], *measures],
                         [value, *next(iter(rows.values()))])
    return _skip("report_total", about, refused) if refused else Target("report_total", about)


def _measures(report: Mapping, metrics: Mapping[str, Mapping]) -> tuple[list[str], list[dict]]:
    """``(the measure columns that add up, one skipped entry for each that does not)``."""
    added, refused = [], []
    for measure in report["measures"]:
        column, metric = measure["column"].lower(), metrics.get(measure.get("metric") or "")
        if metric is None:
            reason = "metric_unknown" if measure.get("metric") else "measure_unmapped"
        elif metric.get("additivity"):
            reason = "metric_not_additive" if metric["additivity"] == "non_additive" else None
        else:
            reason = None if metric["aggregation"] in _ADDS_UP else "metric_not_additive"
        if reason is None:
            added.append(column)
        else:
            refused.append(_skip("report_total", {"table": report["table"], "column": column}, reason))
    return added, refused


# ------------------------------------------------------------------ the SQL


def one_period(about: Mapping, dated: Iterable[str], whole: Iterable[str]) -> None:
    """Refuse a read that holds more than one period or partition (``_Skip``)."""
    if about.get("time") and about["time"] not in {*dated, *about["fix"]}:
        raise _Skip("time_column_not_a_date_partition")
    if any(column not in about["fix"] for column in whole):
        raise _Skip("partition_not_pinned")


def sql(kind: str, about: Mapping, facts, read, prefix) -> tuple[str, tuple[str, ...], list[dict]]:
    """``(the query, its output columns, the measures left out of it as skipped entries)``."""
    if kind == "report_rows":
        return _rows_sql(about, facts, read, prefix), ROW_COLUMNS, []
    return _total_sql(about, facts, read, prefix)


def _rows_sql(about: Mapping, facts, read, prefix) -> str:
    table, column, others = about["table"], about["column"], about["with"]
    types = _need(facts, table, [column, *others, *about["fix"]]).columns
    _value_type(types[column])  # a value is compared with a row name as text
    pinned = [_is(name, value, types[name]) for name, value in about["fix"].items()]
    return (
        "SELECT value, SUM(probe_n) AS cnt, COUNT(CASE WHEN probe_n > 1 THEN 1 END) AS repeated "
        f"FROM (SELECT {column} AS value, COUNT(*) AS probe_n FROM {_name(table, prefix)}"
        f"{read.where(table, pinned)} GROUP BY {', '.join([column, *others])}) AS g "
        f"GROUP BY value ORDER BY repeated DESC, cnt DESC, value LIMIT {VALUE_ROWS}")


def _total_sql(about: Mapping, facts, read, prefix) -> tuple[str, tuple[str, ...], list[dict]]:
    table, column, others = about["table"], about["column"], about["with"]
    types = _need(facts, table, [column, *others, *about["fix"], *about["measures"]]).columns
    pinned = [_is(name, value, types[name]) for name, value in about["fix"].items()]
    total, member = _is(column, about["total"], types[column]), _members(about, types[column])
    inner = [f"COUNT(CASE WHEN {total} THEN 1 END) AS probe_t",
             f"COUNT(CASE WHEN {member} THEN 1 END) AS probe_n"]
    outer = ["COUNT(CASE WHEN probe_t = 1 AND probe_n > 0 THEN 1 END) AS compared",
             "COUNT(CASE WHEN probe_t = 1 AND probe_n = 0 THEN 1 END) AS total_only",
             "COUNT(CASE WHEN probe_t = 0 AND probe_n > 0 THEN 1 END) AS members_only",
             "COUNT(CASE WHEN probe_t > 1 THEN 1 END) AS total_repeated"]
    columns: list[str] = list(TOTAL_COUNTS)
    skips: list[dict] = []
    for n, measure in enumerate(about["measures"], 1):
        reason = _not_compared(types[measure])
        if reason:
            skips.append(_skip("report_total", {"table": table, "column": measure}, reason))
            continue
        inner += [f"SUM(CASE WHEN {total} THEN {measure} END) AS t{n}",
                  f"SUM(CASE WHEN {member} THEN {measure} END) AS s{n}"]
        for name, condition in _comparisons(n, _places(types[measure])):
            outer.append(f"COUNT(CASE WHEN probe_t = 1 AND probe_n > 0 AND {condition} THEN 1 END) "
                         f"AS m{n}_{name}")
            columns.append(f"m{n}_{name}")
    if len(columns) == len(TOTAL_COUNTS):
        raise _Skip(skips[0]["reason"])
    grouped = f" GROUP BY {', '.join(others)}" if others else ""
    return (f"SELECT {', '.join(outer)} FROM (SELECT {', '.join(inner)} "
            f"FROM {_name(table, prefix)}{read.where(table, [*pinned, f'({total} OR {member})'])}"
            f"{grouped}) AS g"), tuple(columns), skips


def _comparisons(n: int, places: int) -> list[tuple[str, str]]:
    t, s = f"t{n}", f"s{n}"
    found = [("both_null", f"{t} IS NULL AND {s} IS NULL"),
             ("one_null", f"({t} IS NULL AND {s} IS NOT NULL OR {t} IS NOT NULL AND {s} IS NULL)"),
             ("equal", f"{t} = {s}")]
    if not places:  # whole numbers: nothing was rounded
        return [*found, ("differ", f"{t} <> {s}")]
    # half a unit of the last place per figure: the group's rows and the total
    slack = f"(probe_n + 1) * 0.{'0' * places}5"
    return [*found, ("rounding", f"{t} <> {s} AND ABS({t} - {s}) <= {slack}"),
            ("differ", f"ABS({t} - {s}) > {slack}")]


def _not_compared(type_name: str | None) -> str | None:
    family = _value_family(type_name)
    return {None: "column_type_unknown", "number": None,
            "inexact": "value_types_inexact"}.get(family, "measure_not_a_number")


def _places(type_name: str | None) -> int:
    text = (type_name or "").strip().lower()
    match = re.search(r",\s*([0-9]+)\s*\)", text) if _DECIMAL.fullmatch(text) else None
    return int(match[1]) if match else 0


def _value_type(type_name: str | None) -> str:
    family = _family(type_name)
    if family is None:
        raise _Skip("column_type_unknown")
    if family == "other":
        raise _Skip("row_column_not_text_or_integer")
    return family


def _literal(value: str, type_name: str | None) -> str:
    if _value_type(type_name) == "text":
        return f"'{value}'"
    if not _WHOLE_NUMBER.fullmatch(value):
        raise _Skip("value_not_of_column_type")
    return value


def _is(column: str, value: str | None, type_name: str | None) -> str:
    return f"{column} IS NULL" if value is None else f"{column} = {_literal(value, type_name)}"


def _members(about: Mapping, type_name: str | None) -> str:
    """The condition that keeps the group's rows. Under ``rest`` a NULL no row names is one of
    the rest, though ``NOT IN`` alone would drop it."""
    column, (how, values) = about["column"], next(iter(about["rows"].items()))
    texts = ", ".join(_literal(v, type_name) for v in values if v is not None)
    null = f"{column} IS NULL"
    if how == "in":
        parts = [f"{column} IN ({texts})"] if texts else []
        parts += [null] if None in values else []
        return f"({' OR '.join(parts)})" if len(parts) > 1 else parts[0]
    if None in values:
        return f"({column} IS NOT NULL AND {column} NOT IN ({texts}))" if texts else f"{column} IS NOT NULL"
    return f"({null} OR {column} NOT IN ({texts}))"


# ------------------------------------------------------------------ the result


def result_of(kind: str, rows: list, about: Mapping, columns: Iterable[str],
              count: Callable) -> dict | str:
    """The observation's ``result``, or why the rows cannot be one (``observations.result_of``;
    ``count`` reads one cell)."""
    return _rows_result(rows, count) if kind == "report_rows" else \
        _total_result(rows, about, list(columns), count)


def _rows_result(rows: list, count: Callable) -> dict | str:
    if not rows:
        return "no row back: the view was read empty (that period not loaded?), nothing is proven"
    if len(rows) > VALUE_ROWS:
        return f"a value list returns at most {VALUE_ROWS} rows, not {len(rows)}"
    found, seen = [], set()
    for value, *cells in rows:
        value = None if value is None or value == "null" else value
        if isinstance(value, bool) or not isinstance(value, (str, int, type(None))):
            return f"a value is not text ({value!r})"
        value = None if value is None else str(value)
        if value in seen:
            return f"the value {'NULL' if value is None else repr(value)} is listed twice"
        seen.add(value)
        entry: dict = {"value": value}
        for name, cell in zip(ROW_COLUMNS[1:], cells):
            entry[name] = count(cell)
            if isinstance(entry[name], str):
                return f"{name} {entry[name]}"
        if entry["cnt"] < 1 or 2 * entry["repeated"] > entry["cnt"]:
            return f"repeated does not fit cnt for the value {value!r}"
        found.append(entry)
    # the 51st row only says the list is not complete
    return {"values": found[:VALUE_ROWS - 1], "complete": len(rows) < VALUE_ROWS}


def _total_result(rows: list, about: Mapping, columns: list[str], count: Callable) -> dict | str:
    if len(rows) != 1:
        return f"a report_total probe returns one row, not {len(rows)}"
    counts = {}
    for name, cell in zip(columns, rows[0]):
        counts[name] = count(cell)
        if isinstance(counts[name], str):
            return f"{name} {counts[name]}"
    measures: dict[int, dict] = {}
    for name in columns[len(TOTAL_COUNTS):]:
        match = _MEASURE_COLUMN.fullmatch(name)
        if match is None or not 1 <= int(match[1]) <= len(about["measures"]):
            return f"{name} is no column of a report_total probe"
        entry = measures.setdefault(int(match[1]), {
            "column": about["measures"][int(match[1]) - 1], **dict.fromkeys(MEASURE_COUNTS, 0)})
        entry[match[2]] = counts[name]
    result = {**{name: counts[name] for name in TOTAL_COUNTS}, "measures": list(measures.values())}
    return total_problem(result) or result


def total_problem(result: Mapping) -> str | None:
    """Why the counts of a ``report_total`` cannot be read together, or None."""
    if not any(result[name] for name in TOTAL_COUNTS):
        return "every count is 0: the view was read empty (that period not loaded?), nothing is proven"
    for measure in result["measures"]:
        if sum(measure[name] for name in MEASURE_COUNTS) != result["compared"]:
            return f"the counts of {measure['column']} do not add up to compared"
    return None


# ------------------------------------------------------------------ against the catalog


def view_of(report: Mapping, about: Mapping) -> Mapping | None:
    """The view of ``report`` whose pinned columns an observation read."""
    return next((v for v in report["views"]
                 if {c.lower(): x for c, x in (v.get("fix") or {}).items()} == about["fix"]), None)


def row_verdict(view: Mapping, column: str, result: Mapping) -> dict:
    """What a value list says of the rows ``view`` names in ``column`` now: ``missing`` (named,
    not read; None when the list is not complete), ``unnamed`` (read, named nowhere; None when a
    group takes the ``rest``) and ``repeated``."""
    items = [i for i in _row_items(view) if i["column"].lower() == column]
    named = list(dict.fromkeys(v for item in items for v in item.get("values") or []))
    read = [v["value"] for v in result["values"]]
    rest = any(item.get("rest") for item in items)
    return {
        "missing": [v for v in named if v not in read] if result["complete"] else None,
        "unnamed": None if rest else [v for v in read if v not in named],
        "repeated": [v["value"] for v in result["values"] if v["repeated"]],
    }


def total_group(view: Mapping, column: str, total: str | None) -> str | None:
    """The name of the additive group the total row covers."""
    return next((o["covers"] for o in view["other_rows"]
                 if "covers" in o and o["column"].lower() == column and total in o["values"]), None)
