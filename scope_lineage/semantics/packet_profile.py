"""A platform's measurements of a table (``table-profile/1``) in its packet: section 7.

``semantic packet --table-profiles DIR`` reads one ``table-profile/1`` file a table. Three
things come of a table's profile:

- ``packet["profile"]``: the **conclusions** a document is written from, and so the only
  part ``packet_digest`` covers -- which key sets are unique and whether their keys hold
  NULL or '', which columns hold a complete low-cardinality value list (for a table
  without partitions, the values themselves), NULL and '' together, the exporter's flags,
  date issues, the source values, the platform's filters on the table and whether a
  platform task dedups it before joining, and the keys the platform declares. Counts, dates,
  task numbers and display order are left out: re-exporting the same table tomorrow changes
  none of these. So are the exporter's guesses, distributions, frequent values, join checks,
  the sources expected but not read, and the unit evidence that rests on them: a quantile
  crossing a threshold makes no document stale. (The profile's long descriptions are no
  conclusions either: the packet shows them in its sections 1 and 3, :mod:`.packet_sections`.)
- ``profile.json`` beside the packet: the profile itself and ``values_digest``. A
  partitioned table's value sets speak of the measured partition only, so they are not
  conclusions; they are digested apart and bind a document only when it judges each
  partition a full snapshot (``refresh.time: snapshot``, ``confidence: high``), through
  the document's ``profile_values_digest``. A document whose judgement changes is held to
  the other rule at once.
  It also holds ``unit_evidence`` (:mod:`.unit_evidence`) when some column has any, and
  ``leads`` (:mod:`.profile_leads`): the columns whose dates or stated unit a document should
  have been read against, though they make none stale.
- packet.md section 7: every measurement with its partition and date, for the writer;
  beside them what the platform declares, said to be declared (a key next to the grain
  measured for it); and apart from both, marked 候选 or 线索, what the exporter guessed.

Without the option, or for a table no profile names, the packet is what it always was.
"""

from __future__ import annotations

import unicodedata
import json
import math
import re
from pathlib import Path

from ..render.markdown_text import cell
from .digests import canonical_digest
from .names import bare_table
from .profile_leads import leads_entry
from .schema import TABLE_PROFILE_FORMAT, schema_errors
from .unit_evidence import all_zero
from .units import is_numeric

SIDE_FILE = "profile.json"
SIDE_FORMAT = "table-semantics-packet-profile/1"
CJK = re.compile(r"[㐀-䶿一-鿿]")
SIDE_KEY = "_profile"  # where a reader of the packets directory puts the side file in memory
SECTION = "## 7. 数据实测（平台表详情）"
MAX_VALUES = 30
MAX_ROWS = 10
MAX_TOP = 5
MAX_EVIDENCE = 6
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


def declared_keys(profile: dict) -> dict[str, list[str]]:
    """``{"primary_key": [column], "unique": [column]}`` as somebody marked them on the
    platform, a kind without a column left out. Never a measurement."""
    marked = {kind: sorted(c["column"] for c in profile["columns"] if (c.get("declared") or {}).get(mark))
              for kind, mark in (("primary_key", "is_primary_key"), ("unique", "is_unique"))}
    return {kind: columns for kind, columns in marked.items() if columns}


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
        **({"declared_keys": declared} if (declared := declared_keys(profile)) else {}),
    }


def values_digest(profile: dict) -> str | None:
    """The digest of a partitioned table's complete value sets; None when it has none."""
    if not partitioned(profile) or not measured(profile):
        return None
    sets = {column["column"]: values for column in profile["columns"]
            if (values := _complete(column)) is not None}
    return canonical_digest(sets) if sets else None


def _own(profile: dict) -> dict:
    """The profile without the codes of a dimension table its column does not hold: they are
    for other tables' columns, and the packet is about this one."""
    return {**profile, "columns": [
        {**c, "dimension": {k: v for k, v in c["dimension"].items() if k not in ("filter", "other_meanings")}}
        if c.get("dimension") else c for c in profile["columns"]]} if profile.get("columns") else profile


def side_file(profile: dict, units: list | None = None) -> dict:
    return {"doc_format": SIDE_FORMAT, "table": bare_table(profile["table"]),
            "values_digest": values_digest(profile), "profile": _own(profile),
            **({"unit_evidence": units} if units else {}), **leads_entry(profile, units)}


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


def _plain(text) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).casefold()


def says_itself(packet: dict, column: dict, code: dict) -> bool:
    """Whether a code value is words the platform read in the column and its meaning only
    repeats them: the whole value, or the words beside its code (``RX_门店退单``)."""
    value, side = str(code.get("value") or ""), packet.get(SIDE_KEY)
    if not side or "profile" not in (code.get("sources") or []) or not CJK.search(value):
        return False
    words = [part for part in re.split(r"[\W_]+", value) if CJK.search(part)]
    if _plain(code.get("meaning")) not in {_plain(value), *(map(_plain, words) if len(words) == 1 else ())}:
        return False
    name = str(column.get("column", "")).lower()
    return any(c["column"].lower() == name and any(i["value"] == value for i in (c.get("values") or {}).get("items") or [])
               for c in side["profile"]["columns"])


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
             f"状态 {probe['status']}，模式 {probe['mode']}，行数 {probe.get('rows')}。" + _reading_note(side), ""]
    if not measured(profile):
        return lines + ["> 探查没读到行：实测全部作废，本节没有可用的实测（空表证明不了唯一，也证明不了取值）。", "",
                        *_leads_note(side), *_declared_only(profile), *_units(side), *_platform_leads(profile)]
    if partitioned(profile):
        lines += [f"> 范围：实测只覆盖分区 {where or '（未知）'}。下面的唯一性和取值都是「该分区内」的观察。"
                  "你按 SQL 判定本表每个分区是全量快照（`refresh.time: snapshot` 且 `confidence: high`）时，"
                  "才可把它们写成全表结论，并带前提「按本表为全量快照」"
                  + (f"；这时把文档的 `profile_values_digest` 写成 `{side['values_digest']}`。"
                     if side.get("values_digest") else "。"), ""]
    else:
        lines += ["> 范围：表无分区，实测覆盖全表。", ""]
    lines += _leads_note(side)
    rows = probe.get("rows")
    lines += _keys(profile) + _values(profile, rows) + _sources(profile, rows) + _dates(profile) \
        + _quality(profile) + _usage(profile) + _units(side) + _platform_leads(profile)
    if profile["dropped"]:
        lines += ["导出转换时丢弃：" + "；".join(f"{d['what']}（{d['reason']}）" for d in profile["dropped"]), ""]
    return lines


def _leads_note(side: dict) -> list[str]:
    found = side.get("leads")
    if not found:
        return []
    kinds = [f"{words} {'、'.join(_code(name) for name in found[kind])}" for kind, words in (
        ("dates", "一个分区里不止一个取值的日期列（7.4）"), ("units", "注释或 SQL 写明了单位的列（7.7）"))
        if kind in found]
    return ["> 下面这些列的材料变了不会让文档过期，写的时候要逐列判断：" + "；".join(kinds)
            + f"。判断完（用不上也算），把文档根上的 `profile_leads_digest` 写成 `{side['leads_digest']}`。", ""]


def _reading_note(side: dict) -> str:
    profile = side["profile"]
    if not side.get("unit_evidence") and not profile.get("candidates") \
            and not any(c.get("candidates") for c in profile["columns"]):
        return "只是事实，不含导出方的推断。"
    return ("数出来的是事实；标「候选」的是导出方按列名、注释猜的，不是事实，"
            "没有别的依据时不写进文档。")


def _keys(profile: dict) -> list[str]:
    tests = profile["grain_tests"]
    declared = _declared(profile)
    if not tests:
        return ["### 7.1 行与键", "", "没有键的实测。", "", *declared]
    proposed = any(test.get("source") for test in tests)
    lines = ["### 7.1 行与键", "", "| 列组 | 重复组 | 重复行 | 键含空值 |" + (" 谁提出测它 |" if proposed else ""),
             "| --- | --- | --- | --- |" + (" --- |" if proposed else "")]
    for test in tests:
        lines.append(f"| {', '.join(_code(c) for c in test['columns'])} | {test['duplicate_groups']} | "
                     f"{test.get('duplicate_rows') if test.get('duplicate_rows') is not None else '-'} | "
                     f"{'是' if test.get('keys_have_null_or_empty') else '否'} |"
                     + (f" {_proposer(test.get('source'))} |" if proposed else ""))
    return lines + ["", "重复组为 0 才说明该列组唯一；键含空值时不判。", "", *declared]


_PROPOSERS = {
    "platform_key": "平台登记的主键", "platform_unique": "平台登记的唯一约束", "platform_key_with_id": "平台主键加编号列",
    "downstream_join_key": "下游任务的关联键", "id_name": "按名字像编号", "id_combination": "编号列的组合",
    "exporter_inference": "导出方推断"}


def _proposer(source) -> str:
    return _PROPOSERS.get(source) or cell(source or "-")


def _declared(profile: dict) -> list[str]:
    """What the platform declares of the keys, each next to the grain measured for it, and the
    key set the exporter picked."""
    declared = declared_keys(profile)
    lines = []
    if "primary_key" in declared:
        columns = declared["primary_key"]
        lines.append(f"- 平台声明的主键（声明，不是实测）{'、'.join(map(_code, columns))}：{_against(columns, profile)}")
    for column in declared.get("unique", []):
        lines.append(f"- 平台声明唯一的列 {_code(column)}（声明，不是实测）：{_against([column], profile)}")
    chosen = (profile.get("candidates") or {}).get("grain")
    if chosen:
        lines.append(f"- 候选粒度（导出方从测出唯一的列组里挑的，未确认）：{'、'.join(map(_code, chosen['columns']))}"
                     f"，由来：{_proposer(chosen['source'])}。唯一是实测，选它作粒度不是；对照第 4.3 节的键再定")
    return [*lines, ""] if lines else []


def _against(columns: list[str], profile: dict) -> str:
    """The test of exactly these columns; or, a partition being fixed, of these but for the
    partition columns."""
    fixed = {str(c).lower() for c in profile["platform"].get("partition_columns") or []}
    wanted = {c.lower() for c in columns}
    named = [({c.lower() for c in test["columns"]}, test) for test in profile["grain_tests"]]
    test = next((t for names, t in named if names == wanted), None)
    if test is None and wanted - fixed:
        test = next((t for names, t in named if names - fixed == wanted - fixed), None)
    if test is None:
        return "没有测过这个列组，不能当作唯一"
    if test.get("keys_have_null_or_empty"):
        return f"实测重复组 {test['duplicate_groups']}，键含空值，实测不判"
    if test["duplicate_groups"]:
        return f"实测重复组 {test['duplicate_groups']}，与声明不符：粒度以实测为准，冲突写进 `watch`"
    return f"实测重复组 0，{'该分区内' if fixed else ''}唯一，与声明相符"


def _declared_only(profile: dict) -> list[str]:
    found = _declared(profile)
    return ["### 7.1 行与键", "", "没有键的实测。", "", *found] if found else []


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
        lines.append(head + (shown or _no_values(column)) + more)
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
        guess = (column.get("candidates") or {}).get("meanings")
        if guess:
            extra.append(f"候选含义（导出方推断，不是事实；{_signed(guess)}）："
                         + "、".join(f"{_code(k or '(空串)')}={v}" for k, v in list(guess["values"].items())[:MAX_VALUES]))
        lines += [f"  - {item}" for item in extra]
    return lines + ([""] if found else ["没有取值实测。", ""])


def _no_values(column: dict) -> str:
    """What an empty value list says: a complete read found nothing, a cut one lost what it read."""
    if column["values"]["complete"]:
        return "（没有非空值）"
    counted = f"有 {column['distinct']} 个不同取值，导出没有给出内容" if column.get("distinct") else "导出没有给出取值内容"
    return f"（{counted}，不能当作没有值）"


def _sources(profile: dict, rows) -> list[str]:
    if not profile["source_coverage"]:
        return []
    lines = ["### 7.3 来源覆盖", ""]
    for item in profile["source_coverage"]:
        lines.append(f"- {_code(item['column'])} = {_code(item['value'])}：{item['rows']} 行（{_pct(item['rows'], rows)}）")
    return lines + _source_conflict(profile) + [""]


def _source_conflict(profile: dict) -> list[str]:
    found = profile.get("source_conflict")
    if not found or not (found["missing"] or found["unexpected"]):
        return []
    read = "、".join(f"{k}={v}" for k, v in profile["probe"]["partitions"].items()) or "全表"
    said = [f"登记了、没测到 {'、'.join(map(_code, found['missing']))}"] if found["missing"] else []
    said += [f"测到了、没登记 {'、'.join(map(_code, found['unexpected']))}"] if found["unexpected"] else []
    of = f"按 {_code(found['column'])}，" if found.get("column") else ""
    return [f"- 来源冲突（平台质量任务登记的来源对实测，{read}）：{of}{'；'.join(said)}。可能已停写、还没接入，"
            "也可能是登记过时：来源以实测为准，差异写进 `watch`，不写原因"]


def _latest(lead: dict, named: bool = False) -> str:
    value = f" {lead['latest']} " if named else ""
    return f"最新值{value}占 {lead['rows_at_latest']} 行（{_pct(lead['rows_at_latest'], lead.get('rows'))}）"


def _dates(profile: dict) -> list[str]:
    lines = []
    told = profile.get("snapshot_leads") or []
    leads = {lead["column"]: lead for lead in told if 2 * lead["rows_at_latest"] >= (lead.get("rows") or 0)}
    few = len(told) - len(leads)
    shown = bool(leads)
    for column in profile["columns"]:
        dates = column.get("dates")
        if not dates:
            continue
        marks = []
        if column.get("distinct"):
            about = "" if column.get("distinct_exact") else "约 "
            marks.append(f"{about}{column['distinct']} 个不同取值")
        if dates.get("sentinel_present"):
            marks.append("有哨兵日期")
        if dates.get("future_rows"):
            marks.append(f"未来日期 {dates['future_rows']} 行")
        if dates.get("format_invalid_rows"):
            marks.append(f"格式错 {dates['format_invalid_rows']} 行")
        if dates.get("mixed_format"):
            marks.append("格式混用")
        if column["column"] in leads:
            marks.append(_latest(leads.pop(column["column"])))
        detail = "；".join(marks)
        lines.append(f"- {_code(column['column'])}：最早 {dates.get('min')}，最晚 {dates.get('max')}"
                     + (f"；{detail}" if detail else ""))
    lines += [f"- {_code(name)}：{_latest(lead, named=True)}" for name, lead in leads.items()]
    if shown:
        lines += ["", "「最新值占多少行」是数出来的，怎么解释只是线索：几乎每行都是最新值的列，多半记的是加工或快照时间，"
                  "不是业务发生的日期；对照 SQL 再写。" + (f"不到一半的 {few} 列见 profile.json。" if few else "")]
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
        if all_zero(column):
            nulls = f"（另有 NULL {column['null_rows']} 行）" if column.get("null_rows") else ""
            parts.append(f"{'该分区内' if partitioned(profile) else ''}全为 0{nulls}：只说明这次探查读到的行，"
                         "不说明业务上没有发生，也可能是没写入")
        elif column.get("min") is not None and column.get("max") is not None and not column.get("dates"):
            parts.append(f"最小 {column['min']}，最大 {column['max']}")
            parts += _spread(column)
        if column.get("top_values") and not all_zero(column) and not column.get("dates"):
            parts.append("出现最多的值（不是全部取值）" + "、".join(
                f"{_code(i['value'] if i['value'] != '' else '(空串)')} {i['count']} 行"
                for i in column["top_values"][:MAX_TOP]))
        if parts:
            lines.append(f"- {_code(column['column'])}：" + "；".join(parts))
    return (["### 7.5 列的数据状况", ""] + lines + [""]) if lines else []


def _spread(column: dict) -> list[str]:
    """Quantiles of a measure; a whole-number column with no unit is as likely an id."""
    spread = column.get("distribution")
    fractional = re.match(r"decimal|numeric|double|float|real", str(column.get("type") or ""), re.IGNORECASE)
    if not spread or not (fractional or (column.get("candidates") or {}).get("unit")):
        return []
    named = (("p25", "四分之一分位"), ("p50", "中位数"), ("p95", "95% 分位"), ("mean", "均值"))
    return ["近似分布：" + "、".join(f"{label} {_plain_number(spread[key])}"
                                for key, label in named if spread.get(key) is not None)]


def _plain_number(value) -> str:
    """A number in digits, never in powers of ten; small ones to four significant digits."""
    if value == 0:
        return "0"
    if abs(value) >= 1:
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{value:.{3 - math.floor(math.log10(abs(value)))}f}".rstrip("0")


def _signed(guess: dict) -> str:
    basis = f"，依据：{guess['evidence']}" if guess.get("evidence") else ""
    return f"置信度 {guess.get('confidence') or '未给'}{basis}"


_CHECKED = {"one_to_one": "一对一", "one_to_many": "一对多", "many_to_one": "多对一", "many_to_many": "多对多"}


def _join_checks(profile: dict) -> list[str]:
    checks = profile.get("join_checks") or {}
    lines = []
    for check in checks.get("verified") or []:
        pairs = "、".join(f"{_code(a)} = {_code(b)}" for a, b in check["pairs"])
        target = "全表" if check.get("target_whole_table") else f"分区 {check.get('target_partition') or '（未知）'}"
        own = f"分区 {check['own_partition']}" if check.get("own_partition") else "全表"
        nulls = f"；本表键为 NULL {check['own_null_keys']} 行，不参与判断" if check.get("own_null_keys") else ""
        lines.append(f"- 关联基数实测：按 {pairs}，本表（{own}）对 {_code(check['target'])}（{target}）是"
                     f"{_CHECKED[check['cardinality']]}{nulls}。只对这次读到的分区成立，不是全表结论")
    for check in checks.get("not_verified") or []:
        if bare_table(check["target"]) == bare_table(profile["table"]):
            continue  # the exporter never checks a self join
        pairs = "、".join(f"{_code(a)} = {_code(b)}" for a, b in check["pairs"]) or "（键未解析）"
        lines.append(f"- 关联基数没测成：对 {_code(check['target'])}，按 {pairs}（{check.get('reason') or check['status']}）；"
                     "不能据此说多或一")
    return lines


def _units(side: dict) -> list[str]:
    """7.7: the units the evidence suggests, disputes, or only hints at."""
    entries = side.get("unit_evidence") or []
    if not entries:
        return []
    lines = ["### 7.7 单位（建议与候选，没有一条经过确认）", ""]
    for status, title in _UNIT_TITLES:
        chosen = [e for e in entries if e["status"] == status]
        if not chosen:
            continue
        lines += [f"**{title}**", ""]
        plain: dict[tuple, list] = {}
        for entry in chosen:
            kinds = {e["kind"] for e in entry["evidence"]}
            if status == "candidate" and kinds == {"guess"}:
                plain.setdefault((entry["unit"],), []).append(entry["column"])
                continue
            unit = f"：{entry['unit']}" if entry["unit"] else ""
            sure = "（依据是列注释）" if entry["confidence"] == "high" else ""
            lines.append(f"- {_code(entry['column'])}{unit}{sure}")
            shown = entry["evidence"][:MAX_EVIDENCE]
            lines += [f"  - {item['text']}" for item in shown]
            if len(entry["evidence"]) > MAX_EVIDENCE:
                lines.append(f"  - 另有 {len(entry['evidence']) - MAX_EVIDENCE} 条依据，见同目录 profile.json")
            lines += [f"  - 注意：{note}" for note in entry.get("notes") or []]
        for (unit,), columns in plain.items():
            lines.append(f"- 只有导出方按列名、注释的推断，{unit or '没有写明的单位'}：" + "、".join(map(_code, columns)))
        lines.append("")
    return lines


_CATEGORIES = (("identifier", "标识列"), ("foreign_key", "外键列"), ("measure", "度量列"), ("time", "时间列"))
_ADDITIVITY = (("additive", "可加"), ("within_partition", "同一分区内可加，跨分区不可加"), ("not_additive", "不可加"))


def _by(guess: dict) -> str:
    """Who guessed, and how sure; the evidence stays in profile.json."""
    if guess.get("source") == "exporter_rule":
        return "导出方规则"
    return f"导出方推断，置信度 {guess.get('confidence') or '未给'}"


def _grouped(profile: dict, kind: str, wanted) -> dict[tuple, list[str]]:
    groups: dict[tuple, list[str]] = {}
    for column in profile["columns"]:
        guess = (column.get("candidates") or {}).get(kind)
        if guess and wanted(column):
            groups.setdefault((guess["value"], _by(guess)), []).append(column["column"])
    return groups


def _platform_leads(profile: dict) -> list[str]:
    """7.8: what the platform's quality tasks declare, and what the exporter suspects of the
    columns and the table. Nothing in it is measured and nothing in it is confirmed."""
    lines = _quality_checks(profile)
    for kind, head, words, wanted in (
            ("category", "候选", _CATEGORIES, lambda _column: True),
            ("additivity", "候选可加性：", _ADDITIVITY, _added_up)):
        groups = _grouped(profile, kind, wanted)
        for value, name in words:
            lines += [f"- {head}{name}（{by}）：{'、'.join(map(_code, columns))}"
                      for (found, by), columns in sorted(groups.items()) if found == value]
    marked = {kind: [c["column"] for c in profile["columns"] if (c.get("candidates") or {}).get(kind)]
              for kind in ("business_date", "sensitive")}
    if marked["business_date"]:
        lines.append(f"- 候选业务日期（导出方推断）：{'、'.join(map(_code, marked['business_date']))}")
    if marked["sensitive"]:
        lines.append(f"- 候选敏感列（导出方标的；要在文档里写它们的取值，先问能不能写）：{'、'.join(map(_code, marked['sensitive']))}")
    guesses = profile.get("candidates") or {}
    lines += [f"- 线索（导出方推断，严重度 {item.get('severity') or '未给'}）：{cell(item['text'])}"
              for item in guesses.get("pitfalls") or []]
    lines += [f"- 线索（导出方规则）：{cell(risk)}" for risk in profile.get("risks") or []]
    if guesses.get("join_advice"):
        lines.append(f"- 连接建议：导出方另给了 {len(guesses['join_advice'])} 条，见同目录 profile.json；7.6 的用法和"
                     "实测比它可靠")
    if not lines:
        return []
    return ["### 7.8 平台登记与导出方的线索（候选和线索没有一条经过确认）", "", *lines, "",
            "候选和线索只告诉你去哪里核对：注释、SQL 或上面的实测支持才写进文档，写的时候引那处依据；只有它们作依据的，"
            "不写成事实，要紧的写成一个问题。", ""]


def _added_up(column: dict) -> bool:
    """A number that is no date: nobody adds up the others."""
    category = ((column.get("candidates") or {}).get("category") or {}).get("value")
    return is_numeric(column.get("type")) and category != "time"


def _quality_checks(profile: dict) -> list[str]:
    checks = profile.get("quality_checks") or []
    said = list(dict.fromkeys(check["description"] for check in checks if check["description"]))
    expected: dict[str, set] = {}
    for check in checks:
        for name, values in check["expected_partitions"].items():
            expected.setdefault(name, set()).update(values)
    lines = [f"- 平台登记的质量检查（说明它查什么，不说明查过了）：{'；'.join(map(cell, said))}"] if said else []
    return lines + [f"- 质量任务登记的分区取值 {_code(name)}：{'、'.join(map(_code, sorted(values)))}（登记，不是实测）"
                    for name, values in sorted(expected.items())]


_UNIT_TITLES = (
    ("suggested", "建议：注释或 SQL 给出，几处依据一致，可以写 `unit`，并在 `derivation` 里写依据"),
    ("conflict", "冲突：依据互相矛盾或与数值量级不合，不写 `unit`，两边依据都写进 `watch` 并提问"),
    ("candidate", "候选：依据不够，不写 `unit`；要用到金额时合并成一个问题问"),
)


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
    lines += _join_checks(profile)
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
