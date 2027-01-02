"""15. profile: a document against the platform's measurements of its table (warnings only).

Runs only when the packet was built with ``--table-profiles`` and has a usable
measurement of the table (``profile.json`` beside it, probe not ``empty``). A measurement
of a partitioned table speaks of that partition, unless the document judges each
partition a full snapshot (``refresh.time: snapshot``, ``confidence: high``); a table
without partitions is measured whole. Every finding is a ``warn``: a measurement is a
day's fact, not a definition, and the writer settles it.

- a code value the complete measured values lack, not marked ``observed``;
- a value marked ``observed`` (unseen) that the measurement holds -- the mark is wrong;
- ``observed: none`` (unseen in the whole table) where the measurement covers a partition;
- a value that is words itself written as 「含义未知」 (one finding a column);
- a column whose measured list was cut short, said to have its whole list measured;
- measured values a code column's ``code_values`` leave out (NULL and '' aside);
- ``unique: yes`` against duplicates measured on the same columns, ``unique: no`` against
  a whole-table measurement that found none;
- a primary key the platform declares and the measurement finds unique, where it is only part
  of the written grain, or the written grain has measured duplicates (partition columns aside);
- a ``unit`` on a column whose unit evidence is in conflict, or a money unit other than the
  one the comments and the SQL suggest; not where the column cites ``confirmed``.
"""

from __future__ import annotations

import re

from .checks import result
from .packet_profile import CJK, SIDE_KEY, measured, partitioned, snapshot_judged
from .units import agree, is_money, unit_of_word

CODE_CATEGORIES = ("state", "descriptive")
_UNKNOWN = "含义未知"
# 「不是全量取值」 is no claim: only the words that call the measured list whole are.
_CALLED_WHOLE = re.compile(r"实测的?(?:完整|全量|全部)的?取值")


def check_profile(document: dict, packet: dict) -> list[dict]:
    side = packet.get(SIDE_KEY)
    if not side or not measured(side["profile"]):
        return []
    profile = side["profile"]
    whole = not partitioned(profile) or snapshot_judged(document)
    partition_columns = {c.lower() for c in profile["platform"]["partition_columns"]}
    complete = {c["column"].lower(): {i["value"] for i in c["values"]["items"]}
                for c in profile["columns"] if (c.get("values") or {}).get("complete")}
    found: list[dict] = []
    for ci, column in enumerate(document.get("columns") or []):
        name = str(column.get("column", "")).lower()
        values = complete.get(name)
        if values is None or name in partition_columns:
            continue
        written = column.get("code_values") or []
        for vi, code in enumerate(written):
            at, value, mark = f"columns[{ci}].code_values[{vi}]", code.get("value"), code.get("observed")
            if value in values and mark:
                found.append(result("profile", "warn", at,
                                    f"{value} 标了未见（observed: {mark}），实测却有这个值：删掉 observed"))
            elif value not in values and not mark:
                found.append(result("profile", "warn", at, (
                    f"实测全量取值里没有 {value}：确认它还在用就保留并标 observed（"
                    f"{'none' if whole else 'none_in_partition'}）写进 watch，否则核对注释")))
            elif mark == "none" and not whole:
                found.append(result("profile", "warn", at, (
                    "实测只覆盖一个分区、文档没判本表为全量快照：只能标 observed: none_in_partition")))
        missing = sorted(values - {code.get("value") for code in written} - {""})
        if missing and (written or column.get("category") in CODE_CATEGORIES):
            found.append(result("profile", "warn", f"columns[{ci}].code_values", (
                "实测有、文档没写的值：" + "、".join(missing[:20])
                + ("…" if len(missing) > 20 else "")
                + "；按第 7 节补上含义（没有含义来源的不编，写进 watch 并提问）")))
    found += _worded(document, profile)
    found += _uniqueness(document, profile, whole)
    found += _declared_key(document, profile, partition_columns)
    found += _units(document, side.get("unit_evidence") or [])
    # A document the measurement has nothing against says so once, as check 14 does.
    return found or [result("profile", "pass", "columns")]


def _worded(document: dict, profile: dict) -> list[dict]:
    """Values in words called unknown, and lists cut short called whole."""
    read = {c["column"].lower(): c["values"] for c in profile["columns"] if c.get("values")}
    found = []
    for ci, column in enumerate(document.get("columns") or []):
        values = read.get(str(column.get("column", "")).lower())
        if not values:
            continue
        measured_here = {i["value"] for i in values["items"]}
        unknown = [str(code["value"]) for code in column.get("code_values") or []
                   if str(code.get("meaning") or "").startswith(_UNKNOWN) and code.get("value") in measured_here
                   and CJK.search(str(code["value"]))]
        if unknown:
            found.append(result("profile", "warn", f"columns[{ci}].code_values", (
                "这些值本身就是文字，不写「含义未知」：" + "、".join(unknown[:20]) + ("…" if len(unknown) > 20 else "")
                + "；meaning 照抄值里的文字，sources 写 profile，不标 unconfirmed；"
                "光看字面说不清指什么的，meaning 写哪里说不清，留着 unconfirmed")))
        text = "\n".join(str(column.get(key) or "") for key in ("meaning", "derivation", "null_meaning", "watch"))
        if not values.get("complete") and _CALLED_WHOLE.search(text):
            found.append(result("profile", "warn", f"columns[{ci}]", (
                f"写成了实测全部取值，第 7.2 节这一列却没有列全（只列了 {len(measured_here)} 个）："
                "改成「只列了前几个，未截全」")))
    return found


def _units(document: dict, evidence: list[dict]) -> list[dict]:
    known = {entry["column"].lower(): entry for entry in evidence}
    found = []
    for ci, column in enumerate(document.get("columns") or []):
        entry, written = known.get(str(column.get("column", "")).lower()), column.get("unit")
        if not entry or not written or "confirmed" in (column.get("sources") or []):
            continue
        if entry["status"] == "conflict":
            found.append(result("profile", "warn", f"columns[{ci}].unit", (
                f"写了单位 {written}，第 7.7 节的依据却互相冲突：删掉 unit，两边依据写进 watch 并提问")))
        elif entry["status"] == "suggested":
            left, right = unit_of_word(written, True), unit_of_word(entry["unit"], True)
            if left and right and is_money(left) and is_money(right) and not agree(left, right):
                found.append(result("profile", "warn", f"columns[{ci}].unit", (
                    f"写了单位 {written}，第 7.7 节按注释与 SQL 建议 {entry['unit']}：核对换算方向")))
    return found


def _uniqueness(document: dict, profile: dict, whole: bool) -> list[dict]:
    row = (document.get("summary") or {}).get("row") or {}
    grain = {str(c).lower() for c in row.get("grain_columns") or []}
    if not grain:
        return []
    for test in profile["grain_tests"]:
        if {c.lower() for c in test["columns"]} != grain:
            continue
        if row.get("unique") == "yes" and test["duplicate_groups"] > 0:
            return [result("profile", "warn", "summary.row.unique", (
                f"实测同一组列有 {test['duplicate_groups']} 个重复组：写 unique: no")) ]
        if (row.get("unique") == "no" and test["duplicate_groups"] == 0
                and not test.get("keys_have_null_or_empty") and whole):
            return [result("profile", "warn", "summary.row.unique", (
                "实测这组列没有重复、且覆盖全表：核对 unique: no 的依据"))]
    return []


def _declared_key(document: dict, profile: dict, partition_columns: set) -> list[dict]:
    """The grain against the platform's primary key, where the key is measured unique."""
    row = (document.get("summary") or {}).get("row") or {}
    grain = {str(c).lower() for c in row.get("grain_columns") or []} - partition_columns
    key = {c.lower() for c in profile["platform"].get("primary_key") or []} - partition_columns
    if not grain or not key or key == grain:
        return []

    def measured_as(columns: set) -> list[dict]:
        return [t for t in profile["grain_tests"] if {c.lower() for c in t["columns"]} - partition_columns == columns]

    of_key = measured_as(key)
    if not of_key or any(t["duplicate_groups"] or t.get("keys_have_null_or_empty") for t in of_key):
        return []
    repeated = any(t["duplicate_groups"] for t in measured_as(grain))
    if not repeated and not key < grain:
        return []
    why = "写的粒度实测有重复" if repeated else "它只是所写粒度的一部分，粒度可能写多了列"
    return [result("profile", "warn", "summary.row.grain_columns", (
        f"平台登记的主键 {'、'.join(sorted(key))} 实测没有重复，{why}：核对一行是什么；确实不是它就保留"))]
