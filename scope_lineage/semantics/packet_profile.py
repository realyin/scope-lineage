"""A platform's measurements of a table (``table-profile/1``) in its packet: section 7.

``semantic packet --table-profiles DIR`` reads one ``table-profile/1`` file a table. Three
things come of a table's profile:

- ``packet["profile"]``: the **conclusions** a document is written from, and so the only
  part ``packet_digest`` covers -- which key sets are unique and whether their keys hold
  NULL or '', which columns hold a complete low-cardinality value list (for a table
  without partitions, the values themselves), NULL and '' together, the exporter's flags,
  date issues, the source values, the platform's filters on the table and whether a
  platform task dedups it before joining. Counts, dates, task numbers and display order
  are left out: re-exporting the same table tomorrow changes none of these.
- ``profile.json`` beside the packet: the profile itself and ``values_digest``. A
  partitioned table's value sets speak of the measured partition only, so they are not
  conclusions; they are digested apart and bind a document only when it judges each
  partition a full snapshot (``refresh.time: snapshot``, ``confidence: high``), through
  the document's ``profile_values_digest``. A document whose judgement changes is held to
  the other rule at once.
- packet.md section 7: every measurement with its partition and date, for the writer.

Without the option, or for a table no profile names, the packet is what it always was.
"""

from __future__ import annotations

import json
from pathlib import Path

from .digests import canonical_digest
from .names import bare_table
from .schema import TABLE_PROFILE_FORMAT, schema_errors

SIDE_FILE = "profile.json"
SIDE_FORMAT = "table-semantics-packet-profile/1"
SIDE_KEY = "_profile"  # where a reader of the packets directory puts the side file in memory
SECTION = "## 7. 数据实测（平台表详情）"
MAX_VALUES = 30
MAX_ROWS = 10
_DATE_ISSUES = (("sentinel_present", "sentinel"), ("future_rows", "future"),
                ("format_invalid_rows", "format_invalid"), ("mixed_format", "mixed_format"))


class ProfileError(ValueError):
    """A ``--table-profiles`` file is unreadable or off ``table-profile/1``."""


def load_table_profiles(directory) -> dict[str, dict]:
    """``db.table -> table-profile/1`` for every ``*.json`` in ``directory``."""
    found: dict[str, dict] = {}
    problems: list[str] = []
    root = Path(directory)
    if not root.is_dir():
        raise ProfileError(f"--table-profiles: not a directory: {root}")
    for path in sorted(root.glob("*.json")):
        try:
            profile = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            problems.append(f"{path.name}: not a readable JSON document ({error})")
            continue
        errors = schema_errors(profile, TABLE_PROFILE_FORMAT)
        if errors:
            problems += [f"{path.name}: {e['at'] or '(document)'}: {e['message']}" for e in errors[:5]]
            continue
        table = bare_table(profile["table"])
        if table in found:
            problems.append(f"{path.name}: a second profile of {table}")
            continue
        found[table] = profile
    if problems:
        raise ProfileError("--table-profiles: " + "; ".join(problems))
    return found


def partitioned(profile: dict) -> bool:
    return bool(profile["platform"].get("partition_columns"))


def measured(profile: dict) -> bool:
    return profile["probe"]["status"] != "empty"


def _complete(column: dict) -> list[str] | None:
    values = column.get("values")
    if not values or not values.get("complete"):
        return None
    return sorted(item["value"] for item in values["items"])


def conclusions(profile: dict) -> dict:
    """What a document is written from, and nothing that moves with the date (3A.4)."""
    whole = not partitioned(profile)
    ok = measured(profile)
    columns: dict[str, dict] = {}
    for column in profile["columns"] if ok else []:
        entry: dict = {}
        complete = _complete(column)
        if complete is not None:
            entry["complete_values"] = True
            if whole:
                entry["values"] = complete
        if (column.get("null_rows") or 0) > 0 and (column.get("empty_rows") or 0) > 0:
            entry["null_and_empty"] = True
        if column.get("flags"):
            entry["flags"] = sorted(column["flags"])
        dates = column.get("dates") or {}
        issues = [name for key, name in _DATE_ISSUES if dates.get(key)]
        if issues:
            entry["date_issues"] = issues
        if entry:
            columns[column["column"]] = entry
    sources: dict[str, list[str]] = {}
    for item in profile["source_coverage"] if ok else []:
        sources.setdefault(item["column"], []).append("NULL" if item["value"] is None else item["value"])
    usage = profile["usage"]
    return {
        "partitioned": not whole,
        "status": profile["probe"]["status"],
        "keys": sorted(
            ({"columns": test["columns"], "unique": test["duplicate_groups"] == 0,
              "keys_have_null_or_empty": bool(test.get("keys_have_null_or_empty"))}
             for test in profile["grain_tests"]) if ok else (),
            key=lambda key: key["columns"]),
        "columns": columns,
        "sources": {column: sorted(set(values)) for column, values in sorted(sources.items())},
        "filters": sorted({item["condition"] for item in usage["filters"]}),
        "dedup_before_join": usage["dedup_before_join_tasks"] > 0,
    }


def values_digest(profile: dict) -> str | None:
    """The digest of a partitioned table's complete value sets; None when it has none."""
    if not partitioned(profile) or not measured(profile):
        return None
    sets = {column["column"]: values for column in profile["columns"]
            if (values := _complete(column)) is not None}
    return canonical_digest(sets) if sets else None


def side_file(profile: dict) -> dict:
    return {"doc_format": SIDE_FORMAT, "table": bare_table(profile["table"]),
            "values_digest": values_digest(profile), "profile": profile}


def attach(packet: dict | None, directory: Path) -> dict | None:
    """``packet`` with its side file (if any) under ``SIDE_KEY``, for the checks."""
    if packet is None:
        return None
    path = directory / SIDE_FILE
    if path.is_file():
        try:
            side = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            side = None
        if isinstance(side, dict) and side.get("doc_format") == SIDE_FORMAT:
            packet[SIDE_KEY] = side
    return packet


def snapshot_judged(document: dict) -> bool:
    refresh = (document.get("summary") or {}).get("refresh") or {}
    return refresh.get("time") == "snapshot" and refresh.get("confidence") == "high"


def values_digest_problem(document: dict, packet: dict) -> str | None:
    """Why a snapshot document is stale against its packet's measured values, or None."""
    side = packet.get(SIDE_KEY) or {}
    expected = side.get("values_digest")
    if not expected or not snapshot_judged(document):
        return None
    found = document.get("profile_values_digest")
    if found == expected:
        return None
    return (f"stale: 文档判本表为全量快照，实测取值按 profile_values_digest {expected}"
            f"（第 7 节），文档写的是 {found or '（没写）'}；取值变了或没对照实测写，"
            "按第 7 节重写码值后把 profile_values_digest 改成第 7 节的值")


# ------------------------------------------------------------------ packet.md section 7


def _pct(count: int, rows) -> str:
    return f"{count / rows:.1%}" if rows else "-"


def _code(text) -> str:
    return "`" + str(text).replace("`", "'") + "`"


def render(side: dict) -> list[str]:
    profile = side["profile"]
    probe = profile["probe"]
    where = "、".join(f"{k}={v}" for k, v in probe["partitions"].items())
    lines = [SECTION, "",
             f"来源：平台表详情（`{profile['source']['file']}`），探查日 {probe.get('data_date') or '-'}，"
             f"状态 {probe['status']}，模式 {probe['mode']}，行数 {probe.get('rows')}。只是事实，不含导出方的推断。", ""]
    if not measured(profile):
        return lines + ["> 探查没读到行：实测全部作废，本节没有可用的实测（空表证明不了唯一，也证明不了取值）。", ""]
    if partitioned(profile):
        lines += [f"> 范围：实测只覆盖分区 {where or '（未知）'}。下面的唯一性和取值都是「该分区内」的观察。"
                  "你按 SQL 判定本表每个分区是全量快照（`refresh.time: snapshot` 且 `confidence: high`）时，"
                  "才可把它们写成全表结论，并带前提「按本表为全量快照」"
                  + (f"；这时把文档的 `profile_values_digest` 写成 `{side['values_digest']}`。"
                     if side.get("values_digest") else "。"), ""]
    else:
        lines += ["> 范围：表无分区，实测覆盖全表。", ""]
    rows = probe.get("rows")
    lines += _keys(profile) + _values(profile, rows) + _sources(profile, rows) + _dates(profile) \
        + _quality(profile) + _usage(profile)
    if profile["dropped"]:
        lines += ["导出转换时丢弃：" + "；".join(f"{d['what']}（{d['reason']}）" for d in profile["dropped"]), ""]
    return lines


def _keys(profile: dict) -> list[str]:
    tests = profile["grain_tests"]
    if not tests:
        return ["### 7.1 行与键", "", "没有键的实测。", ""]
    lines = ["### 7.1 行与键", "", "| 列组 | 重复组 | 重复行 | 键含空值 |", "| --- | --- | --- | --- |"]
    for test in tests:
        lines.append(f"| {', '.join(_code(c) for c in test['columns'])} | {test['duplicate_groups']} | "
                     f"{test.get('duplicate_rows') if test.get('duplicate_rows') is not None else '-'} | "
                     f"{'是' if test.get('keys_have_null_or_empty') else '否'} |")
    return lines + ["", "重复组为 0 才说明该列组唯一；键含空值时不判。", ""]


def _values(profile: dict, rows) -> list[str]:
    lines = ["### 7.2 码值（实测取值）", ""]
    found = False
    for column in profile["columns"]:
        values = column.get("values")
        if not values:
            continue
        found = True
        items = values["items"]
        head = f"- {_code(column['column'])}（{'全量取值' if values['complete'] else '只列了前几个，未截全'}）："
        shown = "、".join(f"{_code(i['value'] if i['value'] != '' else '(空串)')} {i['count']} 行（{_pct(i['count'], rows)}）"
                         for i in items[:MAX_VALUES])
        more = f"；另有 {len(items) - MAX_VALUES} 个值" if len(items) > MAX_VALUES else ""
        lines.append(head + (shown or "（没有非空值）") + more)
        extra = []
        if column.get("null_rows"):
            extra.append(f"NULL {column['null_rows']} 行")
        if values.get("masked_rows"):
            extra.append(f"平台遮盖 {values['masked_rows']} 行")
        if values.get("comment_only"):
            extra.append("平台导出的注释列了、本次未见：" + "、".join(_code(v) for v in values["comment_only"]))
        dimension = column.get("dimension")
        if dimension and dimension["meanings"]:
            how = "平台登记" if dimension["linked_by"] == "declared" else "导出方推断出的维表"
            extra.append(f"维表 {_code(dimension['table'])} 的含义（{how}）："
                         + "、".join(f"{_code(k)}={v}" for k, v in list(dimension["meanings"].items())[:MAX_VALUES]))
        lines += [f"  - {item}" for item in extra]
    return lines + ([""] if found else ["没有取值实测。", ""])


def _sources(profile: dict, rows) -> list[str]:
    if not profile["source_coverage"]:
        return []
    lines = ["### 7.3 来源覆盖", ""]
    for item in profile["source_coverage"]:
        lines.append(f"- {_code(item['column'])} = {_code(item['value'])}：{item['rows']} 行（{_pct(item['rows'], rows)}）")
    return lines + [""]


def _dates(profile: dict) -> list[str]:
    lines = []
    for column in profile["columns"]:
        dates = column.get("dates")
        if not dates:
            continue
        marks = []
        if dates.get("sentinel_present"):
            marks.append("有哨兵日期")
        if dates.get("future_rows"):
            marks.append(f"未来日期 {dates['future_rows']} 行")
        if dates.get("format_invalid_rows"):
            marks.append(f"格式错 {dates['format_invalid_rows']} 行")
        if dates.get("mixed_format"):
            marks.append("格式混用")
        detail = "、".join(marks)
        lines.append(f"- {_code(column['column'])}：最早 {dates.get('min')}，最晚 {dates.get('max')}"
                     + (f"；{detail}" if detail else ""))
    return (["### 7.4 时间列", ""] + lines + [""]) if lines else []


def _quality(profile: dict) -> list[str]:
    lines = []
    for column in profile["columns"]:
        parts = []
        if column.get("empty_rows"):
            parts.append(f"空串 {column['empty_rows']} 行")
        if column.get("null_rows") and not column.get("values"):
            parts.append(f"NULL {column['null_rows']} 行")
        if column.get("negative_rows"):
            parts.append(f"负数 {column['negative_rows']} 行")
        if column.get("flags"):
            parts.append("导出方标记 " + "、".join(column["flags"]))
        if column.get("min") is not None and column.get("max") is not None and not column.get("dates"):
            parts.append(f"最小 {column['min']}，最大 {column['max']}")
        if parts:
            lines.append(f"- {_code(column['column'])}：" + "；".join(parts))
    return (["### 7.5 列的数据状况", ""] + lines + [""]) if lines else []


def _usage(profile: dict) -> list[str]:
    usage = profile["usage"]
    lines = ["### 7.6 全平台用法（本语料之外的平台 SQL，静态解析；是别人的用法，不是本表的定义）", ""]
    if usage["consumer_tasks"] is not None:
        projects = "、".join(f"{p['name']} {p['tasks']}" for p in usage["projects"][:5])
        lines.append(f"- 全平台 {usage['consumer_tasks']} 个任务读本表" + (f"；主要项目：{projects}" if projects else "") + "。")
    for join in usage["joins"][:MAX_ROWS]:
        pairs = "、".join(f"{_code(a)} = {_code(b)}" for a, b in join["pairs"]) or "（键未解析）"
        kind = "自连接" if join["self_join"] else join["join_type"]
        tail = f"，另有 {len(join['unresolved_task_ids'])} 个任务未追全" if join["unresolved_task_ids"] else ""
        lines.append(f"- 连 {_code(join['target'])}（{kind}）：{pairs}，{len(join['task_ids'])} 个任务{tail}")
    if len(usage["joins"]) > MAX_ROWS:
        lines.append(f"- 另有 {len(usage['joins']) - MAX_ROWS} 组连接")
    for item in usage["filters"][:MAX_ROWS * 2]:
        lines.append(f"- 全平台 {item['tasks']} 个任务连接本表时按 {_code(item['condition'])} 取本表")
    if usage["dedup_before_join_tasks"]:
        lines.append(f"- 全平台 {usage['dedup_before_join_tasks']} 个任务先去重（按派生列，如行号）再连本表")
    if usage["filters_unattributed"]:
        lines.append(f"- 另有 {usage['filters_unattributed']} 处连接条件分不清属于哪张表，未列")
    if usage["downstream_tables"]:
        lines.append("- 主要写入：" + "、".join(f"{_code(t['table'])} {t['tasks']}" for t in usage["downstream_tables"][:5]))
    lines += ["", "引用本节时：句子以「全平台 N 个任务…」开头、`sources` 带 `platform_sql`，单独成句，不写成建议。", ""]
    return lines
