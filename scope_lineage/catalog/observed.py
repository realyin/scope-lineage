"""What the recorded data checks showed, for readers: pages, ``catalog context``, warnings.

``catalog build`` copies ``observations.json`` into ``ontology.json`` (``observations``,
each with ``state``); ``catalog validate`` reads the same list (``stated_observations``).
This module is the one place a reader takes them from.

Which observation: per probe, the one ``catalog validate`` judges --
``observations.latest_current``, the same function, not a second ordering. A **stale**
observation is never shown: its SQL is not the one the catalog would write now (another
reference table, holder or grain column), so its figures answer another question.

What can be shown: each kind a reader knows is registered once in ``KINDS`` -- the result
keys it needs (each a non-negative integer) and how its figures are summarised. A kind not
registered, or an entry whose result lacks a needed key or has another shape, is counted
(``Observed.unshown``) and never shown; nothing raises. A kind added to the observation
schema must be registered here or listed in ``NOT_SHOWN`` (a test holds the two to the
schema), so a new kind cannot be forgotten silently.

The summaries are plain figures the JSON outputs carry as they are, one list per check
(kind, table, column): today one probe answers a check, and a list keeps a later kind with
several (a per-scope reference, several unique keys) from overwriting one with another. The
``*_text`` functions say them in the words of the pages and the pack: facts with where they
were read, and only consequences that follow from the figures alone. Every figure is about
what was read -- one day, the partitions read whole named -- never about the whole table: a
positive count is a fact, a zero says only that what was read held none.

No observation, or none current of a registered kind: ``Observed`` is false and every
reader prints what it printed before, byte for byte.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Optional

from . import report_probes
from .observations import _CONSISTENT, MAX_VALUES, code_judge, latest_current

__all__ = ["KINDS", "NOT_SHOWN", "Observed", "along_text", "fanout_text", "grain_text",
           "rate_text", "reference_text", "reference_words", "report_check_text", "report_checks",
           "values_text", "when_text"]


# ------------------------------------------------------------------ the kinds shown


def _count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _when(observation: Mapping) -> dict:
    """Where and when the check read: the run date, each partition filtered as recorded
    (``column=value``, or ``column<=value`` for every partition up to the day; once however
    many tables it filtered) and each partition column read whole."""
    partitions = list(dict.fromkeys(
        f"{p['column']}{p.get('op', '=')}{p['value']}" for p in observation["partitions"]))
    whole = list(dict.fromkeys(r["column"] for r in observation.get("reads_all") or []))
    when: dict = {"on": observation["on"], "partitions": partitions}
    if whole:
        when["read_whole"] = whole
    return when


def _by(about: Mapping) -> dict:
    """The columns a key was compared together with: its parent's (``per``, an identifier
    unique only inside another instance) and its scope's (``by``)."""
    found = {}
    for key in ("per", "by"):
        columns = [str(c) for c in about.get(key) or []]
        if columns:
            found[key] = columns
    return found


def _reference(o: Mapping, judge) -> dict:
    r, about = o["result"], o["about"]
    return {
        **_when(o),
        "found_in": [f"{e['table']}.{e['column']}" for e in about.get("reference") or []],
        **_by(about),
        "rows": r["rows"],
        "null_rows": r["rows"] - r["non_null"],
        "keys": r["keys"],
        "matched_keys": r["matched_keys"],
        "matched_rows": r["matched_rows"],
        "ref_keys": r["ref_keys"],
        # rows whose key is null or not found in the reference tables taken together
        "unmatched_rows": r["rows"] - r["matched_rows"],
    }


def _fanout(o: Mapping, judge) -> dict:
    r, about = o["result"], o["about"]
    return {
        **_when(o),
        **_by(about),
        "holder": [str(c) for c in (about.get("holder") or {}).get("columns") or []],
        "keys": r["keys"],
        "shared_keys": r["shared_keys"],
    }


def _grain(o: Mapping, judge) -> dict:
    r, about = o["result"], o["about"]
    return {
        **_when(o),
        "columns": [str(c) for c in about.get("columns") or []],
        "rows": r["rows"],
        "null_key_rows": r["null_key_rows"],
        "keys": r["keys"],
        "duplicate_keys": r["duplicate_keys"],
        "partition_duplicate_keys": r["partition_duplicate_keys"],
    }


def _consistent(kind: str) -> Callable[[Mapping], bool]:
    """The figures agree with one another as ``catalog probes record`` requires
    (``observations._CONSISTENT``): only a hand-edited file breaks this."""
    def check(result: Mapping) -> bool:
        return _CONSISTENT[kind](result) is None
    return check


def _values_shape(result: Mapping) -> bool:
    values = result.get("values")
    return (isinstance(values, list)
            and all(isinstance(v, Mapping) and isinstance(v.get("value"), str) and _count(v.get("cnt"))
                    for v in values)
            and (result.get("nulls") is None or _count(result.get("nulls")))
            and isinstance(result.get("complete"), bool))


def _code_values(o: Mapping, judge) -> dict:
    r, about = o["result"], o["about"]
    summary = {
        **_when(o),
        "values": [{"value": v["value"], "cnt": v["cnt"]} for v in r["values"]],
        "nulls": r.get("nulls"),
        "complete": r["complete"],
    }
    if not r["complete"]:
        summary["limit"] = MAX_VALUES
    unlisted = judge(about["table"], about["column"], r["values"]) if judge else None
    if unlisted is not None:  # judged as ``catalog validate`` judges it
        summary["unlisted"] = [v["value"] for v in unlisted]
    return summary


def _report_rows(o: Mapping, judge) -> dict:
    about = o["about"]
    return {**_when(o), "column": about["column"], "fix": about["fix"], "with": about["with"],
            "values": [dict(v) for v in o["result"]["values"]], "complete": o["result"]["complete"]}


def _report_total(o: Mapping, judge) -> dict:
    about, r = o["about"], o["result"]
    return {**_when(o), "column": about["column"], "fix": about["fix"], "total": about["total"],
            "with": about["with"], **{name: r[name] for name in report_probes.TOTAL_COUNTS},
            "measures": [dict(m) for m in r["measures"]]}


def _report_rows_shape(result: Mapping) -> bool:
    values = result.get("values")
    return (isinstance(values, list) and bool(values) and isinstance(result.get("complete"), bool)
            and all(isinstance(v, Mapping) and isinstance(v.get("value"), (str, type(None)))
                    and _count(v.get("cnt")) and _count(v.get("repeated")) for v in values))


def _report_total_shape(result: Mapping) -> bool:
    measures = result.get("measures")
    return (isinstance(measures, list) and bool(measures)
            and all(isinstance(m, Mapping) and isinstance(m.get("column"), str)
                    and all(_count(m.get(name)) for name in report_probes.MEASURE_COUNTS)
                    for m in measures)
            and report_probes.total_problem(result) is None)


def _report_about(about: Mapping) -> bool:
    fix = about.get("fix")
    return (isinstance(fix, Mapping) and _names(about.get("with"))
            and all(isinstance(v, (str, type(None))) for v in fix.values()))


def _report_total_about(about: Mapping) -> bool:
    return (_report_about(about) and "total" in about
            and isinstance(about["total"], (str, type(None))))


def _names(value, empty=True) -> bool:
    return isinstance(value, list) and (empty or bool(value)) and all(
        isinstance(c, str) and c for c in value)


def _entries(value, keys: frozenset, check) -> bool:
    return isinstance(value, list) and bool(value) and all(
        isinstance(e, Mapping) and set(e) <= keys and check(e) for e in value)


def _reference_about(about: Mapping) -> bool:
    return (isinstance(about.get("identifier"), str) and _names(about.get("by") or [])
            and _names(about.get("per") or [])
            and _entries(about.get("reference"), frozenset({"table", "column", "by", "per"}),
                         lambda e: isinstance(e.get("table"), str) and isinstance(e.get("column"), str)
                         and _names(e.get("by") or []) and _names(e.get("per") or [])))


def _fanout_about(about: Mapping) -> bool:
    holder = about.get("holder")
    return (_names(about.get("by") or []) and _names(about.get("per") or [])
            and isinstance(holder, Mapping) and set(holder) <= {"identifier", "columns"}
            and _names(holder.get("columns") or []))


@dataclass(frozen=True)
class Kind:
    """A kind readers show, everything about an entry its words account for: the result keys
    it needs (each a non-negative integer, consistent as ``record`` requires), whether a check
    is per column, the ``about`` keys the words say (an entry with another key -- a way of
    comparing the words do not say -- is not shown), a check of their shapes, a check of the
    result's shape, and its summary (``observation, code judge -> dict``)."""

    needs: tuple[str, ...]
    per_column: bool
    about: frozenset
    summary: Callable[[Mapping, Optional[Callable]], dict]
    about_shape: Optional[Callable[[Mapping], bool]] = None
    shape: Optional[Callable[[Mapping], bool]] = None


KINDS: dict[str, Kind] = {
    "reference": Kind(("rows", "non_null", "keys", "matched_keys", "matched_rows", "ref_keys"),
                      True, frozenset({"table", "column", "identifier", "reference", "by", "per"}),
                      _reference, _reference_about, _consistent("reference")),
    "fanout": Kind(("keys", "shared_keys"), True,
                   frozenset({"table", "column", "identifier", "by", "holder", "per"}),
                   _fanout, _fanout_about, _consistent("fanout")),
    "grain": Kind(("rows", "null_key_rows", "keys", "duplicate_keys",
                   "partition_duplicate_keys"), False, frozenset({"table", "columns"}), _grain,
                  lambda about: _names(about.get("columns"), empty=False), _consistent("grain")),
    "code_values": Kind((), True, frozenset({"table", "column"}), _code_values,
                        shape=_values_shape),
    "report_rows": Kind((), True, frozenset({"table", "column", "fix", "with", "time"}),
                        _report_rows, _report_about, _report_rows_shape),
    "report_total": Kind(report_probes.TOTAL_COUNTS, True,
                         frozenset({"table", "column", "fix", "with", "time", "total", "rows",
                                    "measures"}),
                         _report_total, _report_total_about, _report_total_shape),
}
# Kinds the observation schema has that readers deliberately do not show yet: counted on
# the governance page. Showing one takes its own words (``overlap``'s and ``lookup``'s "not
# found" mean another spelling, a dictionary read up to the day -- not a reference's).
NOT_SHOWN: frozenset[str] = frozenset({"overlap", "lookup", "agreement"})
# The partition filters the words say (``when_text``).
_OPS = ("=", "<=")


def _shown(observation: Mapping) -> bool:
    """Whether a reader can show an entry: a registered kind, ``about`` holding only keys its
    words say and in their shapes, partitions filtered as the words say, the fields
    ``record`` always writes, and a result of the kind's shape. Anything else is counted,
    never raised on."""
    kind = KINDS.get(observation.get("kind"))
    about, result = observation.get("about"), observation.get("result")
    if kind is None or not isinstance(about, Mapping) or not isinstance(result, Mapping):
        return False
    if not set(about) <= kind.about or not isinstance(about.get("table"), str):
        return False
    if kind.per_column and not isinstance(about.get("column"), str):
        return False
    if kind.about_shape and not kind.about_shape(about):
        return False
    partitions = observation.get("partitions")
    if not isinstance(partitions, list) or not all(
            isinstance(p, Mapping) and set(p) <= {"table", "column", "value", "op"}
            and isinstance(p.get("column"), str) and "value" in p
            and p.get("op", "=") in _OPS for p in partitions):
        return False
    whole = observation.get("reads_all") or []
    if not isinstance(whole, list) or not all(
            isinstance(r, Mapping) and isinstance(r.get("column"), str) for r in whole):
        return False
    if not isinstance(observation.get("on"), str):
        return False
    if not all(_count(result.get(key)) for key in kind.needs):
        return False
    return kind.shape(result) if kind.shape else True


class Observed:
    """The latest current observation of each probe, summarised by check (see the module)."""

    def __init__(self, observations: Optional[Iterable[Mapping]],
                 judge: Optional[Callable] = None) -> None:
        entries = [o for o in observations or []
                   if isinstance(o, Mapping) and isinstance(o.get("probe"), str)]
        self.stale = sum(1 for o in entries if o.get("state") == "stale")
        self.current = sum(1 for o in entries if o.get("state") == "current")
        latest = latest_current([o for o in entries if _sortable(o)])
        self.checks = len(latest)
        self.unshown = 0
        self._by_check: dict[tuple, list[dict]] = {}
        for probe in sorted(latest):
            observation = latest[probe]
            if not _shown(observation):
                self.unshown += 1
                continue
            kind = KINDS[observation["kind"]]
            about = observation["about"]
            key = (observation["kind"], about["table"].lower(),
                   about["column"].lower() if kind.per_column else None)
            try:
                summary = kind.summary(observation, judge)
            except (KeyError, TypeError, ValueError, AttributeError):
                self.unshown += 1
                continue
            self._by_check.setdefault(key, []).append(summary)

    @classmethod
    def of(cls, document: Mapping) -> "Observed":
        observations = document.get("observations")
        if not observations:
            return cls(None)
        judge = code_judge(document) if any(
            isinstance(o, Mapping) and o.get("kind") == "code_values" for o in observations) else None
        return cls(observations, judge)

    def __bool__(self) -> bool:
        return bool(self._by_check)

    def get(self, kind: str, table: str, column: Optional[str] = None) -> list[dict]:
        """The summaries of one check, [] when none."""
        return list(self._by_check.get(
            (kind, str(table).lower(), None if column is None else str(column).lower())) or [])

    def join(self, table: str, column: str) -> Optional[dict]:
        """``{reference?: [...], fanout?: [...]}`` of a foreign-key column, or None."""
        found = {kind: self.get(kind, table, column) for kind in ("reference", "fanout")}
        return {kind: items for kind, items in found.items() if items} or None

    def columns(self, kind: str) -> list[tuple[str, Optional[str]]]:
        """``(table, column)`` of every check of ``kind`` shown, sorted."""
        return sorted((t, c) for k, t, c in self._by_check if k == kind)


def _sortable(observation: Mapping) -> bool:
    """What ``latest_current`` can order: partitions with values, a run date."""
    partitions = observation.get("partitions")
    return (isinstance(partitions, list)
            and all(isinstance(p, Mapping) and isinstance(p.get("value"), str) for p in partitions)
            and isinstance(observation.get("on"), str))


# ------------------------------------------------------------------ words


def rate_text(part: int, whole: int) -> str:
    """``part/whole`` as a share with one decimal, rounded down: short of the whole never
    reads 100%, and more than none never reads 0.0%."""
    if whole <= 0:
        return "—"
    if part >= whole:
        return "100%"
    tenths = part * 1000 // whole
    if part > 0 and tenths == 0:
        return "不到 0.1%"
    return f"{tenths // 10}.{tenths % 10}%"


def when_text(summary: Mapping) -> str:
    """「dt=20240131，2024-02-01 执行」, with the partition columns read whole."""
    read = "、".join(summary["partitions"]) or "不分区"
    text = f"{read}，{summary['on']} 执行"
    if summary.get("read_whole"):
        text += f"，整读 {'、'.join(summary['read_whole'])}"
    return text


def _found_in(summary: Mapping) -> str:
    """「在 t.c 里」, or 「在 t.c、u.c（合起来）里」 for a key found in any of several tables."""
    tables = summary["found_in"]
    return f"在 {tables[0]} 里" if len(tables) == 1 else f"在 {'、'.join(tables)}（合起来）里"


def _along(summary: Mapping) -> list[str]:
    """「父列 p」 and the scope columns a key was compared together with."""
    return ([f"父列 {'、'.join(summary['per'])}"] if summary.get("per") else []) + \
        list(summary.get("by") or [])


def along_text(summary: Mapping) -> str:
    """「父列 p、s」: what a key was compared together with, empty when nothing."""
    return "、".join(_along(summary))


def _keys_word(summary: Mapping) -> str:
    along = _along(summary)
    if not along:
        return "个键"
    gap = "" if summary.get("per") else " "  # 「连同父列 p」, 「连同 s」
    return f"个键（连同{gap}{'、'.join(along)} 一起比）"


def reference_text(summary: Mapping) -> str:
    """How many keys and rows of a column were found in the reference tables (taken
    together when several); none found says what ``observed_no_match`` says."""
    keys, rows = summary["keys"], summary["rows"]
    where = _found_in(summary)
    if keys == 0:
        return f"读到的 {rows} 行这一列都为空，没有键可比"
    if summary["matched_keys"] == 0:
        return (f"读到的 {rows} 行、{keys} {_keys_word(summary)}{where}一个都找不到："
                "这一列可能不是这个标识（catalog validate 报 observed_no_match）")
    text = (f"{summary['matched_keys']}/{keys} {_keys_word(summary)}{where}找得到"
            f"（{rate_text(summary['matched_keys'], keys)}）")
    if summary["unmatched_rows"]:
        text += f"；读到的 {rows} 行里 {summary['unmatched_rows']} 行找不到"
        if summary["null_rows"]:
            text += f"（其中键为空 {summary['null_rows']} 行）"
    else:
        text += f"；读到的 {rows} 行全部找得到（只说明读到的分区）"
    return text


def fanout_text(summary: Mapping, holder: Optional[str] = None) -> str:
    """How many keys more than one holder holds; ``holder`` names the holder's concept."""
    columns = "、".join(summary["holder"])
    who = f"{holder}（按 {columns} 计）" if holder else f" {columns} " if columns else "持有方"
    if summary["shared_keys"]:
        return f"{summary['shared_keys']}/{summary['keys']} {_keys_word(summary)}被不止一个{who}持有"
    return f"{summary['keys']} {_keys_word(summary)}各只被一个{who}持有（只说明读到的分区）"


def _across(summary: Mapping) -> str:
    return "、".join(c for c in summary.get("read_whole") or [] if c not in summary["columns"])


def grain_text(summary: Mapping) -> str:
    """Whether the grain columns repeat inside one partition, only across the values of a
    partition column read whole, or not at all in what was read -- the same words on any
    table: what the repeat means for a table's design is not a figure."""
    columns = "、".join(summary["columns"])
    keys = summary["keys"]
    inside = summary["partition_duplicate_keys"]
    across = summary["duplicate_keys"] - inside
    if inside:
        text = f"按（{columns}）有 {inside}/{keys} 个键在读到的一个分区里不止一行"
        if across > 0:
            text += f"，另 {across} 个只在整读的分区之间重复"
    elif across > 0:
        whole = _across(summary)
        place = f"整读的 {whole} 的不止一个取值下" if whole else "整读的不止一个分区里"
        text = f"按（{columns}）有 {across}/{keys} 个键出现在{place}，读到的一个分区里不重复"
    else:
        text = f"按（{columns}）{keys} 个键在读到的分区里都只有一行（只说明读到的分区）"
    if summary["null_key_rows"]:
        text += f"；键为空 {summary['null_key_rows']} 行"
    return text


def values_text(summary: Mapping) -> str:
    """The values read with their rows, 「清单没有」 after each in ``unlisted``."""
    marks = set(summary.get("unlisted") or [])
    parts = [f"{v['value']}（{v['cnt']} 行{'，清单没有' if v['value'] in marks else ''}）"
             for v in summary["values"]]
    if summary.get("nulls"):
        parts.append(f"空值（{summary['nulls']} 行）")
    text = "、".join(parts) or "（没有取值）"
    if not summary["complete"]:
        text += f"；只读了行数最多的 {summary.get('limit', MAX_VALUES)} 个取值"
    return text


def reference_words(summary: Mapping) -> str:
    """The reference figures in the words of ``catalog validate`` (English)."""
    together = " taken together" if len(summary["found_in"]) > 1 else ""
    along = [f"parent {', '.join(summary['per'])}"] if summary.get("per") else []
    along += list(summary.get("by") or [])
    by = f" (with {', '.join(along)})" if along else ""
    return (f"{summary['matched_keys']} of {summary['keys']} key(s){by} found in "
            f"{', '.join(summary['found_in'])}{together}, {summary['unmatched_rows']} of "
            f"{summary['rows']} row(s) read not found ({', '.join(summary['partitions']) or 'every partition'}, "
            f"run {summary['on']})")


def report_checks(observed: Observed, table: str, view: Mapping) -> list[dict]:
    """The checks shown of one view of a report, each with ``kind``: the value list read
    against the rows the view names now (``report_probes.row_verdict``), and each total."""
    fix = {column.lower(): value for column, value in (view.get("fix") or {}).items()}
    found = []
    columns = dict.fromkeys(i["column"].lower() for i in (*view["additive_rows"], *view["other_rows"]))
    for column in columns:
        for summary in observed.get("report_rows", table, column):
            if summary["fix"] == fix:
                kept = {k: v for k, v in summary.items() if k not in ("fix", "values")}
                found.append({"kind": "report_rows", **kept, "values_read": len(summary["values"]),
                              **report_probes.row_verdict(view, column, summary)})
        for summary in observed.get("report_total", table, column):
            group = report_probes.total_group(view, column, summary["total"])
            if summary["fix"] == fix and group is not None:
                kept = {k: v for k, v in summary.items() if k != "fix"}
                found.append({"kind": "report_total", **kept, "covers": group})
    return found


def report_check_text(check: Mapping) -> str:
    """「实测：…（分区 …，日期 …）」: what one period held, never what the rows mean."""
    said = _report_rows_words(check) if check["kind"] == "report_rows" else _report_total_words(check)
    return f"实测：{said}（分区 {'、'.join(check['partitions']) or '不分区'}，日期 {check['on']}）"


def _row_names(values: list) -> str:
    more = f"等 {len(values)} 个" if len(values) > _ROWS_NAMED else ""
    return "、".join("空值" if v is None else f"「{v}」" for v in values[:_ROWS_NAMED]) + more


_ROWS_NAMED = 10


def _report_rows_words(check: Mapping) -> str:
    says = [f"{check['column']} 读到 {check['values_read']} 个取值" if check["complete"]
            else f"{check['column']} 只读了 {check['values_read']} 个取值，没读到哪些点名的行不作判断"]
    if check["missing"] is not None:
        says.append(f"没读到点名的 {_row_names(check['missing'])}" if check["missing"]
                    else "点名的行都读到了")
    if check["unnamed"]:
        says.append(f"{_row_names(check['unnamed'])} 没有点名")
    if check["repeated"]:
        along = f"同一 {'、'.join(check['with'])} 下" if check["with"] else ""
        says.append(f"{_row_names(check['repeated'])} {along}不止一行")
    return "；".join(says)


def _report_total_words(check: Mapping) -> str:
    name = "空值" if check["total"] is None else f"「{check['total']}」"
    head = f"{check['column']} 为{name}的行与「{check['covers']}」各行之和相比，"
    apart = [f"{check[key]} 组{text}" for key, text in (
        ("total_only", "只有这一行"), ("members_only", "没有这一行"), ("total_repeated", "这一行不止一条"))
        if check[key]]
    along = f"（按 {'、'.join(check['with'])} 分 {check['compared']} 组）" if check["with"] else ""
    if not check["compared"]:
        return head + "没有可比的组：" + "，".join(apart)
    says = [f"{m['column']} {_measure_words(m, check['compared'])}" for m in check["measures"]]
    return head + "；".join(says) + along + (f"；没有比的：{'，'.join(apart)}" if apart else "")


def _measure_words(measure: Mapping, compared: int) -> str:
    words = (("equal", "相等"), ("rounding", "只差在舍入以内"), ("differ", "不相等"),
             ("one_null", "一边为空"), ("both_null", "两边都为空"))
    held = [(measure[key], text) for key, text in words if measure[key]]
    if len(held) == 1:
        return held[0][1]
    return "，".join(f"{n}/{compared} 组{text}" for n, text in held)
