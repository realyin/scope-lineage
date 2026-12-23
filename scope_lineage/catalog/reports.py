"""``reports``: tables whose rows are not instances of one thing, and how to add them up.

A summary table a business reads as a report mixes, in one column, the members of a level,
their totals and special calculations that count a member twice. A representation cannot say
that: its rows are instances of one concept. A report says instead which rows may be added to
each other (``additive_rows``), what the remaining rows repeat (``other_rows``), which columns
must be pinned before the rows mean anything (``fix``, one view for each layout the table
holds), what its columns break down by, and which metric each measure column holds.

A filter or formula of the table's task that holds for some of its rows or columns only is
said where it holds, and ``rules`` there names the table-semantics rules it carries.

It names the rows that *may* be added, not the totals to leave out: leaving out the totals
still adds a special calculation to the member it repeats.
"""

from __future__ import annotations

from typing import Iterable, Optional

from .index import Index
from .model import Catalog, Finding


def row_text(value) -> Optional[str]:
    """A row value as the built document writes it: text, or None for a NULL."""
    return None if value is None else str(value)


# --- references ------------------------------------------------------------------------


class _Report:
    """The checks of one report; every finding names its table."""

    def __init__(self, index: Index, file: str, report: dict) -> None:
        self.index = index
        self.file = file
        self.report = report
        self.findings: list[Finding] = []

    def fail(self, rule: str, message: str, at: str = "") -> None:
        where = f"{self.report['table']}{'.' + at if at else ''}"
        self.findings.append(Finding(rule, self.file, where, message))

    def expect(self, at: str, ref, *types: str) -> bool:
        ok = ref is None or self.index.is_type(ref, *types)
        if not ok:
            entry = self.index.get(ref)
            found = "does not exist" if entry is None else f"is a {entry.type.replace('_', ' ')}"
            wanted = " or ".join(kind.replace("_", " ") for kind in types)
            self.fail("report_reference", f"{ref!r} {found}; expected a {wanted}", at)
        return ok


def report_findings(catalog: Catalog, index: Index) -> list[Finding]:
    """Every rule a report breaks, in file order."""
    findings: list[Finding] = []
    seen: dict[str, str] = {}
    for file, report in catalog.records("reports"):
        table = report["table"].lower()
        if table in seen:
            findings.append(Finding("duplicate_report", file, report["table"],
                                    f"already registered in {seen[table]}"))
            continue
        seen[table] = file
        checks = _Report(index, file, report)
        _measures(checks)
        _views(checks)
        findings += checks.findings
    return findings


def _measures(checks: _Report) -> None:
    seen: set[str] = set()
    for measure in checks.report["measures"]:
        column = measure["column"]
        if column.casefold() in seen:
            checks.fail("report_measure", "listed more than once", column)
        seen.add(column.casefold())
        checks.expect(column, measure.get("metric"), "metric")
        for member in (measure.get("slice") or {}).get("members") or []:
            checks.expect(column, member["of"], "attribute", "concept")


def _views(checks: _Report) -> None:
    views = checks.report["views"]
    keys = {frozenset(column.casefold() for column in view.get("fix") or {}) for view in views}
    if len(keys) > 1:
        checks.fail("report_views", "every view must fix the same columns; else nothing tells them apart")
    fixed = [tuple(sorted((column.casefold(), str(row_text(value)))
                          for column, value in (view.get("fix") or {}).items())) for view in views]
    if len(set(fixed)) < len(fixed):
        checks.fail("report_views", "two views fix the same values; one view for each layout")
    for view in views:
        for dimension in view.get("dimensions") or []:
            _dimension(checks, dimension)
        _rows(checks, view)


def _dimension(checks: _Report, dimension: dict) -> None:
    column, concept, ref = dimension["column"], dimension.get("concept"), dimension.get("ref")
    known = checks.expect(column, concept, "concept")
    if checks.index.relation_ends(dimension.get("relation")) is None and "relation" in dimension:
        checks.fail("report_reference", f"{dimension['relation']!r} is not a relation", column)
    if not checks.expect(column, ref, "attribute", "identifier") or not known:
        return
    if ref is None or concept is None:
        return
    owners = checks.index.binding_owners(concept) or (concept,)
    own = set().union(*(checks.index.attributes_of(o) | checks.index.identifiers_of(o) for o in owners))
    if ref not in own:
        checks.fail("report_reference", f"{ref!r} does not belong to {concept}", column)


def _rows(checks: _Report, view: dict) -> None:
    groups = view.get("additive_rows") or []
    others = view.get("other_rows") or []
    names = [group["name"] for group in groups]
    if len(set(names)) < len(names):
        checks.fail("report_rows", "two additive_rows groups have the same name")
    for item in [*groups, *others]:
        for constraint in item.get("constraints") or []:
            checks.expect(item["column"], constraint, "constraint")
    for other in others:
        column = other["column"]
        added = _values(groups, column)
        for value in sorted(_values([other], column) & added, key=str):
            checks.fail("report_rows", f"{value!r} is both in additive_rows and in other_rows", column)
        if "covers" in other and other["covers"] not in names:
            checks.fail("report_rows", f"covers {other['covers']!r}, which is no additive_rows group", column)
        named = added | _values(others, column)
        if any(g.get("rest") and g["column"].casefold() == column.casefold() for g in groups):
            continue  # the rows it repeats may be among those the view does not name
        for value in sorted({row_text(v) for v in other.get("overlaps") or []} - named, key=str):
            checks.fail("report_rows", f"overlaps {value!r}, which is no row of this view", column)


def _values(items: Iterable[dict], column: str) -> set:
    return {
        row_text(value)
        for item in items
        if item["column"].casefold() == column.casefold()
        for value in item.get("values") or []
    }


def unbound_columns(catalog: Catalog) -> list[Finding]:
    """A warning a column that a report names and the same table's representation does not
    bind: misspelt, it would switch the row check off without a word."""
    bound = {
        rep["table"].lower(): {b["column"].casefold() for b in rep["bindings"]}
        for _file, rep in catalog.records("mapping")
    }
    return [
        Finding("report_column_unbound", file, f"{report['table']}.{column}",
                "the table's representation binds no such column: misspelt, or not bound yet")
        for file, report in catalog.records("reports")
        for column in _named_columns(report)
        if column.casefold() not in bound.get(report["table"].lower(), {column.casefold()})
    ]


def _named_columns(report: dict) -> list[str]:
    named: dict[str, None] = {}
    if report["time"].get("column"):
        named[report["time"]["column"]] = None
    for view in report["views"]:
        named.update(dict.fromkeys(view.get("fix") or {}))
        for key in ("dimensions", "additive_rows", "other_rows"):
            named.update(dict.fromkeys(item["column"] for item in view.get(key) or []))
    named.update(dict.fromkeys(measure["column"] for measure in report["measures"]))
    return list(named)


# --- build -----------------------------------------------------------------------------


def normalised_report(report: dict) -> dict:
    """The report in the built document's fixed order: table names lower-case, row values
    text, every list of a view present. The common fields are the builder's to add."""
    out = {"table": report["table"].lower(), **_pick(report, "name", "definition", "time", "refresh", "table_status")}
    if "replaced_by" in report:
        out["replaced_by"] = report["replaced_by"].lower()
    out["views"] = [_view(view) for view in report["views"]]
    out["measures"] = [_measure(measure) for measure in report["measures"]]
    return out | _pick(report, "rules", "status", "source", "evidence", "notes")


def _pick(obj: dict, *keys: str) -> dict:
    return {key: obj[key] for key in keys if key in obj}


def _view(view: dict) -> dict:
    out = _pick(view, "name")
    if "fix" in view:
        out["fix"] = {column: row_text(value) for column, value in view["fix"].items()}
    out["dimensions"] = [
        {**_pick(d, "column", "concept", "ref", "relation"),
         **({"level": str(d["level"])} if "level" in d else {}), **_pick(d, "notes")}
        for d in view.get("dimensions") or []
    ]
    out["additive_rows"] = [_row(g) for g in view.get("additive_rows") or []]
    out["other_rows"] = [_row(o) for o in view.get("other_rows") or []]
    return out


def _row(item: dict) -> dict:
    out = _pick(item, "name", "column")
    if "values" in item:
        out["values"] = [row_text(value) for value in item["values"]]
    out.update(_pick(item, "rest", "covers"))
    if "overlaps" in item:
        out["overlaps"] = [row_text(value) for value in item["overlaps"]]
    return {**out, **_pick(item, "definition", "constraints", "rules", "evidence", "notes")}


def _measure(measure: dict) -> dict:
    return _pick(measure, "column", "metric", "unmapped", "slice", "unit", "derivation", "rules",
                 "status", "source", "evidence", "notes")
