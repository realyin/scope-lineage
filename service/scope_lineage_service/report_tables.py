"""The tables the catalog registers as reports, for the parts of the service that would
otherwise read only its representations.

A report (``scope_lineage.catalog.reports``) carries no concept and has no grain, so a table
that is only a report has no entry in ``representations``. ``report_only`` names those;
``browse_index`` and ``browse_tables`` add them to the core's browse answers, and
``concept_reports`` says which reports have to do with a concept. With no such table every
caller keeps the core's own answer, unchanged.
"""

from __future__ import annotations

from typing import Mapping, Optional, Sequence

from scope_lineage.render import catalog_browse as core
from scope_lineage.render.catalog_overview import table_about
from scope_lineage.render.report_context import report_columns

KIND = "report"


def report_only(document: Mapping) -> list[dict]:
    """The reports whose table no representation names, by table."""
    reports = document.get("reports") or []
    if not reports:
        return []
    represented = {rep["table"].lower() for rep in document.get("representations") or []}
    return [report for report in reports if report["table"].lower() not in represented]


def concept_reports(document: Mapping) -> dict[str, list[dict]]:
    """``{concept id: [{table, name?, metrics, breaks_down}]}``: the reports holding metrics
    on the concept (``metrics``: how many) or broken down by it, in table order."""
    on = {metric["id"]: metric.get("on") for metric in document.get("metrics") or []}
    found: dict[str, list[dict]] = {}
    for report in document.get("reports") or []:
        held: dict[str, set] = {}
        for measure in report["measures"]:
            if on.get(measure.get("metric")):
                held.setdefault(on[measure["metric"]], set()).add(measure["metric"])
        by = {d["concept"] for view in report["views"] for d in view["dimensions"] if d.get("concept")}
        for concept in held.keys() | by:
            found.setdefault(concept, []).append({
                "table": report["table"], **({"name": report["name"]} if report.get("name") else {}),
                "metrics": len(held.get(concept, ())), "breaks_down": concept in by})
    return found


def measure_name(measure: Mapping, metric_name: Optional[str]) -> Optional[str]:
    """What a report's measure column holds: the metric's name and, when the column holds a
    part of it, which part -- two columns of one metric must not read the same."""
    if not metric_name:
        return None
    part = measure.get("slice") or {}
    says = [part["period"]] if part.get("period") else []
    says += ["只含" + "、".join(str(v) for v in member["values"]) for member in part.get("members") or []]
    return f"{metric_name}（{'，'.join(says)}）" if says else metric_name


# ------------------------------------------------------------------ the browse answers

def browse_index(document: Mapping, semantics: Optional[Mapping] = None) -> dict:
    """The core's index, its counts with ``report_tables``: the tables that are only reports."""
    index = core.browse_index(document, semantics)
    return {**index, "counts": {**(index["counts"] or {}), "report_tables": len(report_only(document))}}


def browse_tables(
    document: Mapping, semantics: Optional[Mapping] = None, *,
    domain: Optional[str | Sequence[str]] = None, concept: Optional[str] = None,
    text: Optional[str] = None, sort: Optional[str] = None, offset: int = 0,
    limit: int = core.DEFAULT_LIMIT, filters: Optional[Mapping[str, Sequence[str]]] = None,
    facets: bool = False,
) -> dict:
    """``catalog_browse.browse_list`` of the tables with the report-only ones among them:
    kind ``report``, no concept (so no domain, and none under a ``concept`` filter) and no
    by-table numbers. Every filter, count, sort and page covers both."""
    chosen = {name: {values} if isinstance(values, str) else set(values)
              for name, values in (filters or {}).items()}
    core._check_sort("tables", sort, semantics)
    core._check_filters("tables", {name: values - {KIND} if name == "table_kind" else values
                                   for name, values in chosen.items()})
    core.check_page(offset, limit)
    chosen = {name: values for name, values in chosen.items() if values}
    prepared = core._prepared(document, semantics)
    view = prepared.view
    base, rows = None, []
    while base is None or len(rows) < base["total"]:
        page = core.browse_list(document, "tables", semantics=semantics, concept=concept, text=text,
                                facets=facets, offset=len(rows), limit=core.MAX_LIMIT)
        base = base or page
        rows += page["items"]
    open_counts = core._open_questions(prepared.docs) if prepared.docs is not None else {}
    listed = {row["table"] for row in rows}
    needle = core._fold(text) if text else None
    for report in report_only(document) if concept is None else []:
        if report["table"] in listed or not core._contains(needle, [report["table"], report.get("name")]):
            continue
        row = _row(view, report)
        if facets and prepared.docs is not None:
            row["open_questions"] = open_counts.get(report["table"], 0)
        rows.append(row)
    rows.sort(key=lambda row: row["table"])

    domains = None if domain is None else {domain} if isinstance(domain, str) else set(domain)
    fields = core._FILTER_FIELDS
    homes = {row["table"]: core._row_domain(view, "tables", row) for row in rows}

    def kept(row: Mapping, skip: Optional[str] = None) -> bool:
        if skip != "domain" and domains is not None and homes[row["table"]] not in domains:
            return False
        return all(name == skip or row.get(fields[name]) in values for name, values in chosen.items())

    answer = {**base, "query": {**base["query"], "domain": domain, "sort": sort}}
    if chosen:
        answer["query"]["filters"] = {name: sorted(values) for name, values in chosen.items()}
    if facets:
        answer["facets"] = {
            name: core._count(homes[row["table"]] if name == "domain" else row.get(fields[name])
                              for row in rows if kept(row, name))
            for name in ("domain", *core.LIST_FILTERS["tables"])
        }
    items = [row for row in rows if kept(row)]
    if sort and sort.removeprefix("-") in ("table", "columns", "open"):
        items = core._sorted_tables(items, sort, open_counts)
    elif sort:  # a by-table number, which a report has not: last, as any table without one
        items = core._sorted_tables([row for row in items if "by_table" in row], sort) + [
            row for row in items if "by_table" not in row]
    return {**answer, **core._page(items, offset, limit)}


def _row(view, report: Mapping) -> dict:
    row = {"table": report["table"], "concept": None, "kind": KIND, "time": report["time"]["kind"],
           "table_status": report["table_status"], "status": report.get("status"),
           "columns": len(report_columns(report))}
    about = report.get("name") or table_about(view, report)
    return {**row, "about": about} if about else row
