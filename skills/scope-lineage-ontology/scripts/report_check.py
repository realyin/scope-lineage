"""What a catalog left undone about its reports: ``catalog_check.py``'s findings on tables whose
rows are not instances of one thing, and on metrics that differ only in their conditions.
Standard library only; the kinds are described in ``catalog_check.py``."""

from __future__ import annotations

import re


def rules_carried(ontology: dict) -> set[str]:
    """Every ``db.table#rN`` (lower case) a report names: on itself, its rows or its columns."""
    held: list[dict] = []
    for report in ontology.get("reports") or []:
        held += [report, *(report.get("measures") or [])]
        for view in report.get("views") or []:
            held += [*(view.get("additive_rows") or []), *(view.get("other_rows") or [])]
    return {str(rule).lower() for item in held for rule in item.get("rules") or []}


def findings(ontology: dict, digest: dict | None, changes: str) -> list[str]:
    found = _row_concepts(ontology, changes) + _metrics_apart(ontology, changes)
    return found + (_columns_left_out(ontology, digest, changes) if digest is not None else [])


def _skipped(changes: str, word: str) -> set[str]:
    return {m.lower() for m in re.findall(rf"([\w:.]+)`?\s+{word}\s+skip", changes)}


def _row_concepts(ontology: dict, changes: str) -> list[str]:
    """``report_row_concept``: every table of the concept is a summary or a registered report,
    and nothing else in the catalog refers to the concept."""
    reported = {str(r.get("table")).lower() for r in ontology.get("reports") or []}
    tables: dict[str, list[dict]] = {}
    referred: set = set()
    identifies = {i.get("id"): i.get("identifies") for i in ontology.get("identifiers") or []}
    for representation in ontology.get("representations") or []:
        tables.setdefault(representation.get("concept"), []).append(representation)
        for binding in representation.get("bindings") or []:
            if binding.get("to") == "foreign_identifier":
                referred.add(identifies.get(binding.get("ref")))
    for relation in ontology.get("relations") or []:
        referred.update((relation.get("from"), relation.get("to")))
    for concept in ontology.get("concepts") or []:
        referred.update((concept.get("player"), concept.get("context")))
        referred.update(p.get("concept") for p in concept.get("participants") or [])
    skipped = _skipped(changes, "summary")
    found = []
    for concept in ontology.get("concepts") or []:
        held = tables.get(concept["id"]) or []
        if not held or concept["id"] in referred or concept["id"].lower() in skipped:
            continue
        if concept.get("status") == "deprecated":
            continue
        if all(r.get("kind") == "summary" or str(r["table"]).lower() in reported for r in held):
            found.append(
                f"report_row_concept  {concept['id']}：它的表全是汇总表（{'、'.join(r['table'] for r in held)}），"
                f"目录里也没有别的表、关系或角色指向它，多半是把报表的一行当成了业务对象；登记到 reports 并删掉这个概念，"
                f"确实是业务对象的，在 catalog_changes.md 写一行 `{concept['id']} summary skip: <理由>`"
            )
    return found


def _metrics_apart(ontology: dict, changes: str) -> list[str]:
    """``metrics_differ_unsaid``: metrics that aggregate the same thing the same way, with no
    ``variant_of`` chain between them."""
    skipped = _skipped(changes, "variant")
    groups: dict[tuple, list[dict]] = {}
    base = {}
    for metric in ontology.get("metrics") or []:
        base[metric["id"]] = (metric.get("variant_of") or {}).get("metric")
        if metric.get("status") == "deprecated" or metric["id"].lower() in skipped:
            continue
        counts = str(metric.get("aggregation")).startswith("count")
        if metric.get("measure") or counts:
            key = (metric.get("on"), metric.get("measure"), metric.get("aggregation"))
            groups.setdefault(key, []).append(metric)

    def root(metric_id: str) -> str:
        seen = set()
        while base.get(metric_id) and metric_id not in seen:
            seen.add(metric_id)
            metric_id = base[metric_id]
        return metric_id

    found = []
    for group in groups.values():
        if len({root(m["id"]) for m in group}) > 1:
            names = "、".join(f"{m['id']}（{m.get('name') or ''}）" for m in group)
            found.append(
                f"metrics_differ_unsaid  {names}：对同一个对象的同一个数做同样的汇总，却没有写明差别；同一个口径的合成一个，"
                f"口径不同的给每个变体写 variant_of（指向基础指标，difference 写差别），或在 catalog_changes.md 写一行"
                f" `<指标 id> variant skip: <理由>`"
            )
    return found


def _columns_left_out(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``report_column_left_out``: columns the digest lists for a table that is a report only,
    and the report names nowhere."""
    represented = {str(r["table"]).lower() for r in ontology.get("representations") or []}
    skipped = _skipped(changes, "report")
    listed = {}
    for table in digest.get("tables") or []:
        listed[str(table.get("table")).lower()] = [
            str(c["column"]) for key, value in table.items()
            if key.endswith("_columns") and key != "technical_columns" and isinstance(value, list)
            for c in value if isinstance(c, dict) and c.get("column")
        ]
    found = []
    for report in ontology.get("reports") or []:
        table = str(report["table"]).lower()
        if table in represented or report.get("table_status") == "deprecated":
            continue
        named = {str(name).lower() for name in _named(report)}
        left = [c for c in listed.get(table) or []
                if c.lower() not in named and f"{table}.{c}".lower() not in skipped]
        if left:
            found.append(
                f"report_column_left_out  {table}：{'、'.join(left)} 在表语义里有，报表登记里没提到；度量列写进 measures"
                f"（没有对应指标的写 unmapped 和原因），维度列写进 dimensions，确实不用登记的在 catalog_changes.md 每列写一行"
                f" `<库.表.列> report skip: <理由>`"
            )
    return found


def _named(report: dict) -> list:
    names = [(report.get("time") or {}).get("column"), *(m["column"] for m in report.get("measures") or [])]
    for view in report.get("views") or []:
        names += view.get("fix") or {}
        for key in ("dimensions", "additive_rows", "other_rows"):
            names += [item["column"] for item in view.get(key) or []]
    return [name for name in names if name]
