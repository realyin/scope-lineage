"""The 待确认 queue (W7): what each question on the board is about, and how much hangs on it.

``about_kind`` sorts a question by its ``about``: ``column`` (``column:x``, or a bare name
that is a column of its table), ``rule`` (``rule:…``), ``summary`` (``summary:…``) and
``other`` (any other bare name, or none).

``impact`` is three numbers, never folded into one score, so the page can say each:
``metrics`` -- how many metrics measure or group by an attribute the question's columns are
bound to, or a report's columns hold; ``downstream`` -- how many catalog tables list the question's table among their
upstream tables (the lineage evidence ``catalog build`` attached); ``key`` -- 1 when one of
its columns is a grain or identifier column. The 影响 order is that tuple descending, then
table name and question id. Answers in the ask records do not count (W7: no real records
yet, and matching table.column in text was never swept for false hits).
"""

from __future__ import annotations

from typing import Mapping

from scope_lineage.render.report_context import report_columns
from scope_lineage.semantics.names import bare_table

ABOUT_KINDS = ("column", "rule", "summary", "other")
SORTS = ("default", "impact", "table")
# The four stages a question is in (``stage``), the board's statuses split by whether an
# answer is written back to its document; ``unwritten`` and ``written`` are statuses
# ``/api/questions`` takes besides the board's own.
STAGES = ("open", "unwritten", "written", "set_aside")


class Facts:
    """What the queue reads from the catalog, built once per document."""

    def __init__(self, document: Mapping) -> None:
        self.bindings: dict[str, dict[str, dict]] = {}
        self.grain: dict[str, set[str]] = {}
        self.downstream: dict[str, list[str]] = {}
        uses: dict[str, list[dict]] = {}
        for metric in document.get("metrics") or []:
            refs = {metric.get("measure")} | set(metric.get("dimensions") or [])
            for ref in refs:
                if isinstance(ref, str) and ref.startswith("attr:"):
                    uses.setdefault(ref, []).append({"id": metric.get("id"), "name": metric.get("name") or metric.get("id")})
        self.metric_uses = uses
        for rep in document.get("representations") or []:
            table = bare_table(rep["table"]).lower()
            columns = {}
            for binding in rep.get("bindings") or []:
                if isinstance(binding, Mapping) and binding.get("column"):
                    columns[str(binding["column"]).lower()] = dict(binding)
            self.bindings[table] = columns
            grain = rep.get("grain") or {}
            identifiers = set(grain.get("identifiers") or [])
            keyed = {str(c).lower() for c in grain.get("extra") or []}
            keyed |= {name for name, b in columns.items()
                      if b.get("to") == "identifier" or (b.get("ref") in identifiers)}
            self.grain[table] = keyed
        # a report's columns are bound too: a dimension to its attribute, a measure to its
        # metric; it has no grain, so none of them is a key column
        self.held: dict[str, dict[str, dict]] = {}
        names = {metric.get("id"): metric.get("name") or metric.get("id") for metric in document.get("metrics") or []}
        for report in document.get("reports") or []:
            table = bare_table(report["table"]).lower()
            columns = self.bindings.setdefault(table, {})
            for name in report_columns(report):
                columns.setdefault(name.lower(), {"column": name})
            for dimension in (d for view in report["views"] for d in view["dimensions"]):
                if dimension.get("ref"):
                    columns[dimension["column"].lower()].setdefault("ref", dimension["ref"])
            self.held[table] = {m["column"].lower(): {"id": m["metric"], "name": names[m["metric"]]}
                                for m in report["measures"] if m.get("metric") in names}
        evidence = ((document.get("evidence") or {}).get("representations") or {})
        for table, found in evidence.items():
            for upstream in (found or {}).get("upstream_tables") or []:
                key = bare_table(upstream).lower()
                self.downstream.setdefault(key, []).append(table)

    def columns_of(self, item: Mapping) -> list[str]:
        named = [str(c.get("column")).lower() for c in item.get("columns") or [] if c.get("column")]
        for about in item.get("about") or []:
            text = str(about)
            if text.startswith("column:"):
                named.append(text.split(":", 1)[1].lower())
            elif ":" not in text and text.lower() in self.bindings.get(self.table(item), {}):
                named.append(text.lower())
        return list(dict.fromkeys(named))

    @staticmethod
    def table(item: Mapping) -> str:
        return bare_table(str(item.get("table") or "")).lower()

    def about_kind(self, item: Mapping) -> str:
        about = [str(a) for a in item.get("about") or []]
        if not about:
            return "other"
        first = about[0]
        if ":" in first:
            prefix = first.split(":", 1)[0]
            return prefix if prefix in ("column", "rule", "summary") else "other"
        return "column" if first.lower() in self.bindings.get(self.table(item), {}) else "other"

    def related(self, item: Mapping) -> dict:
        """The metrics using the question's columns and the catalog tables downstream of its
        table, by name: what the 影响 numbers count."""
        table = self.table(item)
        columns = self.columns_of(item)
        bound = self.bindings.get(table, {})
        attributes = sorted({bound[c]["ref"] for c in columns
                             if c in bound and str(bound[c].get("ref", "")).startswith("attr:")})
        metrics = [m for a in attributes for m in self.metric_uses.get(a, [])]
        held = self.held.get(table, {})
        for metric in (held[c] for c in columns if c in held):
            if metric not in metrics:
                metrics.append(metric)
        return {"metrics": metrics, "downstream": sorted(self.downstream.get(table, [])),
                "key_columns": [c for c in columns if c in self.grain.get(table, set())]}

    def impact(self, item: Mapping) -> dict:
        related = self.related(item)
        return {"metrics": len(related["metrics"]), "downstream": len(related["downstream"]),
                "key": int(bool(related["key_columns"]))}


def impact_key(item: Mapping) -> tuple:
    impact = item["impact"]
    return (-impact["metrics"], -impact["downstream"], -impact["key"],
            str(item.get("table") or ""), _id_order(str(item.get("id") or "")))


def _id_order(value: str) -> tuple:
    digits = "".join(ch for ch in value if ch.isdigit())
    return (value.rstrip("0123456789"), int(digits) if digits else -1, value)


def enrich(items: list[dict], facts: Facts) -> None:
    for item in items:
        if item.get("source") == "semantics":
            item["about_kind"] = facts.about_kind(item)
            item["related"] = facts.related(item)
            item["impact"] = facts.impact(item)
        else:
            item["about_kind"] = "other"
            item["related"] = {"metrics": [], "downstream": [], "key_columns": []}
            item["impact"] = {"metrics": 0, "downstream": 0, "key": 0}


def arrange(items: list[dict], *, about: str | None, sort: str) -> list[dict]:
    kept = [item for item in items if about is None or item["about_kind"] == about]
    if sort == "impact":
        kept.sort(key=impact_key)
    elif sort == "table":
        kept.sort(key=lambda item: (str(item.get("table") or ""), _id_order(str(item.get("id") or ""))))
    return kept


def stage(item: Mapping) -> str:
    """One of ``STAGES``, by the board's own marks (``status`` and ``written``)."""
    status = item.get("status")
    if status == "set_aside":
        return "set_aside"
    if status == "answered":
        return "unwritten" if item.get("written") is False else "written"
    return "open"


def count(values) -> dict:
    """``{value: how many}``, most first, then by value."""
    counts: dict = {}
    for value in values:
        if value is not None:
            counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], str(pair[0]))))


def progress(page_states: Mapping | None, items_all: list[dict]) -> dict:
    """Unanswered / answered not written back / written back / set aside, by the board's
    own marks (``status`` and ``written``)."""
    counts = {key: 0 for key in STAGES}
    for item in items_all:
        counts[stage(item)] += 1
    return counts
