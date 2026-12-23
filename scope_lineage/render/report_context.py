"""What ``catalog context`` and ``catalog query`` say of reports: under a metric, the report
columns that already hold it; under a table, how its rows may be added up and what each
measure column is; for a column, its place in the report (see ``catalog.reports``)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from ..catalog.observed import report_check_text, report_checks
from .catalog_view import CatalogView
from .report_rows import row_condition, rows_text

__all__ = [
    "column_report_lines", "metric_report_lines", "metric_reports", "report_column",
    "report_columns", "report_entry", "report_head_lines", "report_lines", "report_only", "slice_text",
]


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
        f"    - {item['column']}{slice_text(item)}" for item in columns
    ]


def slice_text(item: Mapping) -> str:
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
            **({"observed": checks} if (checks := report_checks(view.observed, table, each)) else {}),
        }
        for each in report["views"]
    ], "measures": [_measure(view, m) for m in report["measures"]]}}


def _measure(view: CatalogView, measure: Mapping) -> dict:
    """The measure column with its metric's name; a deprecated metric says so."""
    out = {key: measure[key] for key in ("column", "unmapped", "slice", "unit", "derivation") if key in measure}
    metric = next((m for m in view.metrics if m["id"] == measure.get("metric")), None)
    if metric is not None:
        out["metric"] = {"id": metric["id"], "name": metric.get("name") or metric["id"],
                         **({"status": "deprecated"} if metric.get("status") == "deprecated" else {})}
    return out


def report_only(report: Mapping) -> dict:
    """The facts of a table the catalog registers as a report and represents by no concept, in
    the shape a represented table's have: no concept, and no grain, since its rows are not
    instances of one thing."""
    time = report["time"]
    return {
        "table": report["table"],
        "concept": None,
        "kind": "report",
        **{key: report[key] for key in ("name", "definition", "notes", "replaced_by") if key in report},
        "table_status": report["table_status"],
        "grain": {"columns": [], "source": None},
        "time": time["kind"],
        "refresh": report.get("refresh"),
        "scope": [],
        "time_columns": [{"column": time["column"], "role": "partition"}] if time.get("column") else [],
    }


def report_columns(report: Mapping) -> dict[str, str]:
    """``{column (lower case): as written}`` of every column a report names."""
    names = [report["time"].get("column"), *(m["column"] for m in report["measures"])]
    for each in report["views"]:
        names += list(each.get("fix") or {})
        names += [item["column"] for key in ("dimensions", "additive_rows", "other_rows") for item in each[key]]
    return {name.casefold(): name for name in reversed(names) if name}


def report_column(view: CatalogView, table: str, column: str) -> Optional[dict]:
    """What the table's report says of one column, or None: ``measure``, ``dimension``,
    ``fix`` (the values one must be pinned to), ``time``."""
    report = view.report(table)
    folded = column.casefold()
    if report is None or folded not in report_columns(report):
        return None
    out: dict = {"column": report_columns(report)[folded]}
    entry = report_entry(view, table)["report"]
    for measure in entry["measures"]:
        if measure["column"].casefold() == folded:
            out["measure"] = measure
    for each in entry["views"]:
        out["fix"] = out.get("fix", []) + [v for c, v in (each.get("fix") or {}).items() if c.casefold() == folded]
        for dimension in each["dimensions"]:
            if dimension["column"].casefold() == folded:
                out.setdefault("dimension", dimension)
        if any(row["column"].casefold() == folded for row in (*each["additive_rows"], *each["other_rows"])):
            out["mixed_rows"] = True
    if not out["fix"]:
        del out["fix"]
    if (report["time"].get("column") or "").casefold() == folded:
        out["time"] = report["time"]["kind"]
    return out


def column_report_lines(entry: Mapping) -> list[str]:
    """The lines of ``report_column``, for a column's text."""
    lines = []
    if entry.get("measure"):
        lines.append(f"- 报表度量：{_measure_text(entry['measure'])}")
    if entry.get("dimension"):
        lines.append(f"- 报表维度{_dimension_text(entry['dimension'])}")
    if entry.get("mixed_rows"):
        lines.append("- 这一列里混着明细、合计或专算行：汇总前先按表里「可以相加的行」的条件过滤")
    if entry.get("fix"):
        values = "、".join("NULL" if v is None else repr(v) for v in dict.fromkeys(entry["fix"]))
        lines.append(f"- 必须先固定成一个值：{values}")
    if entry.get("time"):
        lines.append(f"- 报表的期次列（{entry['time']}）")
    return lines


def report_head_lines(table: Mapping) -> list[str]:
    """How the text of a report-only table opens, in place of its concept and grain."""
    lines = ["- 登记为报表：一行不是同一种东西的实例，没有承载概念，也没有粒度"]
    if table.get("table_status") == "deprecated":
        successor = table.get("replaced_by")
        lines.append(f"- **已废弃{f'，改用 {successor}' if successor else ''}**")
    said = "：".join(table[key] for key in ("name", "definition") if table.get(key))
    return lines + ([f"- 报表：{said}"] if said else []) + (
        [f"- 备注：{table['notes']}"] if table.get("notes") else [])


def _measure_text(measure: Mapping) -> str:
    metric = measure.get("metric")
    if metric is None:
        return f"没有对应的指标（{measure.get('unmapped') or '未说明'}）{slice_text(measure)}"
    gone = "，指标已废弃" if metric.get("status") else ""
    return f"{metric['name']}（{metric['id']}{gone}）{slice_text(measure)}"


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
        lines += [f"  - {report_check_text(check)}" for check in each.get("observed") or []]
    for measure in (entry.get("report") or {}).get("measures") or []:
        lines.append(f"- 报表度量：{measure['column']} = {_measure_text(measure)}")
    return lines


def _dimension_text(dimension: Mapping) -> str:
    says = [dimension["concept"]["name"]] if dimension.get("concept") else []
    says += [f"第 {dimension['level']} 级"] if dimension.get("level") else []
    says += [f"经 {dimension['relation']}"] if dimension.get("relation") else []
    return f"（{'，'.join(says)}）" if says else ""
