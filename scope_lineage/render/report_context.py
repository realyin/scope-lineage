"""What ``catalog context`` says of reports: under a metric, the report columns that already
hold it; under a table, how its rows may be added up (see ``catalog.reports``)."""

from __future__ import annotations

from collections.abc import Mapping

from .catalog_view import CatalogView
from .report_rows import row_condition, rows_text

__all__ = ["metric_report_lines", "metric_reports", "report_entry", "report_lines"]


def metric_reports(view: CatalogView, metric_id: str) -> list[dict]:
    """``[{column, slice?, unit?}]``: every report column the catalog maps to the metric."""
    return [
        {"column": f"{report['table']}.{measure['column']}",
         **{key: measure[key] for key in ("slice", "unit") if key in measure},
         **({"table_status": "deprecated"} if report["table_status"] == "deprecated" else {})}
        for report, measure in view.report_columns_of(metric_id)
    ]


def metric_report_lines(metric: Mapping) -> list[str]:
    columns = metric.get("reports") or []
    if not columns:
        return []
    return ["  - 报表里已经算好的列（取之前看那张表哪些行可以相加）："] + [
        f"    - {item['column']}{_slice_text(item)}" for item in columns
    ]


def _slice_text(item: Mapping) -> str:
    part = item.get("slice") or {}
    says = [part["period"]] if part.get("period") else []
    says += [f"{member['of']} 只含 {'、'.join(member['values'])}" for member in part.get("members") or []]
    if item.get("unit"):
        says.append(f"单位 {item['unit']}")
    if item.get("table_status"):
        says.append("表已废弃")
    return f"（{'；'.join(says)}）" if says else ""


def report_entry(view: CatalogView, table: str) -> dict:
    """The table's report for a reader about to write SQL: each view's pinned columns, the
    condition of each additive group, and what the other rows repeat; empty for no report."""
    report = view.report(table)
    if report is None:
        return {}
    return {"report": {"views": [
        {
            **{key: each[key] for key in ("name", "fix") if key in each},
            "dimensions": [
                {**d, **({"concept": {"id": d["concept"], "name": view.name(d["concept"])}}
                         if "concept" in d else {})}
                for d in each["dimensions"]
            ],
            "additive_rows": [
                {"name": g["name"], "column": g["column"], "condition": row_condition(each, g),
                 **{key: g[key] for key in ("definition", "constraints") if key in g}}
                for g in each["additive_rows"]
            ],
            "other_rows": list(each["other_rows"]),
        }
        for each in report["views"]
    ]}}


def report_lines(entry: Mapping) -> list[str]:
    lines: list[str] = []
    for each in (entry.get("report") or {}).get("views") or []:
        if each.get("fix"):
            fixed = "、".join(f"{c} = {'NULL' if v is None else repr(v)}" for c, v in each["fix"].items())
            lines.append(f"- 报表视角（必须先固定 {fixed}）：{each.get('name') or ''}")
        for dimension in each["dimensions"]:
            lines.append(f"- 报表维度：{dimension['column']}{_dimension_text(dimension)}")
        for group in each["additive_rows"]:
            condition = group["condition"] or f"{group['column']} 的全部行"
            lines.append(f"- 可以相加的行「{group['name']}」：{condition}"
                         + (f"（{group['definition']}）" if group.get("definition") else ""))
        for other in each["other_rows"]:
            lines.append(f"- 不能和别的行相加：{other['column']} 为 {rows_text(other)}")
    return lines


def _dimension_text(dimension: Mapping) -> str:
    says = [dimension["concept"]["name"]] if dimension.get("concept") else []
    says += [f"第 {dimension['level']} 级"] if dimension.get("level") else []
    says += [f"经 {dimension['relation']}"] if dimension.get("relation") else []
    return f"（{'，'.join(says)}）" if says else ""
