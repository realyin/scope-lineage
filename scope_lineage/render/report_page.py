"""``reports.md``: every table the catalog registers as a report, one section each -- how its
rows may be added up and which metric each measure column holds (see ``catalog.reports``).
Written only for a catalog that registers one."""

from __future__ import annotations

from ..catalog.observed import report_check_text
from .catalog_view import TABLE_STATUS_TEXT, CatalogView, status_text
from .markdown_text import cell, expr_span
from .report_context import report_entry, report_only, slice_text
from .report_rows import rows_text

REPORTS_FILENAME = "reports.md"
_TIME_TEXT = {
    "snapshot": "每期一份完整报表，不能跨期相加", "incremental": "每期只含本期的数", "unknown": "期次含义未说明",
}


def reports_summary(view: CatalogView) -> str:
    return (f"{len(view.reports)} 张表登记为报表：行里混着明细、合计和专算行，不能直接求和；"
            f"哪些行可以相加见 [{REPORTS_FILENAME}]({REPORTS_FILENAME})。")


def render_reports(view: CatalogView) -> str:
    lines = ["# 报表", "", "这些表的行不能都加在一起。取数前先固定要固定的列，再只留下可以相加的行。"]
    for table in sorted(view.reports):
        lines += ["", *_section(view, table)]
    return "\n".join(lines) + "\n"


def _section(view: CatalogView, table: str) -> list[str]:
    report = view.reports[table]
    facts = report_only(report)
    state = TABLE_STATUS_TEXT[report["table_status"]]
    if report.get("replaced_by"):
        state += f"，改用 {expr_span(report['replaced_by'])}"
    said = [text for text in (report.get("name"), report.get("definition")) if text]
    time = report["time"]
    column = f"{expr_span(time['column'])}：" if time.get("column") else ""
    lines = [f"## {expr_span(table)}", "", *([cell("：".join(said)), ""] if said else [])]
    lines += [f"- 状态：{state}；登记 {status_text(report)}", f"- 期次：{column}{_TIME_TEXT[time['kind']]}"]
    if facts.get("refresh"):
        lines.append(f"- 刷新：{cell(facts['refresh'])}")
    rep = view.representation(table)
    lines.append(f"- 承载概念：{view.name(rep['concept'])}" if rep else "- 没有承载概念：一行不是同一种东西的实例")
    entry = report_entry(view, table)["report"]
    for each in entry["views"]:
        fixed = "、".join(f"{c} = {'NULL' if v is None else repr(v)}" for c, v in (each.get("fix") or {}).items())
        title = each.get("name") or ("全表" if not fixed else fixed)
        lines += ["", f"### {cell(title)}", ""]
        if fixed:
            lines.append(f"- 先固定：{expr_span(fixed)}")
        for dimension in each["dimensions"]:
            concept = (dimension.get("concept") or {}).get("name")
            level = f"第 {dimension['level']} 级" if dimension.get("level") else None
            about = "，".join(cell(text) for text in (concept, level) if text)
            lines.append(f"- 维度：{expr_span(dimension['column'])}" + (f"（{about}）" if about else ""))
        for group in each["additive_rows"]:
            condition = group["condition"] or f"{group['column']} 的全部行"
            lines.append(f"- 可以相加「{cell(group['name'])}」：{expr_span(condition)}"
                         + (f"（{cell(group['definition'])}）" if group.get("definition") else ""))
        for other in each["other_rows"]:
            lines.append(f"- 不能和别的行相加：{expr_span(other['column'])} 为 {cell(rows_text(other))}")
        lines += [f"- {cell(report_check_text(check))}" for check in each.get("observed") or []]
    lines += ["", "| 度量列 | 指标 | 部分与单位 |", "| --- | --- | --- |"]
    for measure in entry["measures"]:
        metric = measure.get("metric")
        held = (f"{cell(metric['name'])} {expr_span(metric['id'])}" + ("（已废弃）" if metric.get("status") else "")
                if metric else cell(f"没有对应的指标：{measure.get('unmapped') or '未说明'}"))
        lines.append(f"| {expr_span(measure['column'])} | {held} | {cell(slice_text(measure).strip('（）')) or '—'} |")
    rules = list(dict.fromkeys(_rules(report)))
    if rules:
        lines += ["", "- 承接规则：" + "、".join(expr_span(rule) for rule in rules)]
    return lines


def _rules(report: dict) -> list[str]:
    held = [report, *report["measures"]]
    for each in report["views"]:
        held += [*each["additive_rows"], *each["other_rows"]]
    return [rule for item in held for rule in item.get("rules") or []]
