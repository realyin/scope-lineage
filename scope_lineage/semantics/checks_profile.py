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
- measured values a code column's ``code_values`` leave out (NULL and '' aside);
- ``unique: yes`` against duplicates measured on the same columns, ``unique: no`` against
  a whole-table measurement that found none.
"""

from __future__ import annotations

from .checks import result
from .packet_profile import SIDE_KEY, measured, partitioned, snapshot_judged

CODE_CATEGORIES = ("state", "descriptive")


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
    found += _uniqueness(document, profile, whole)
    # A document the measurement has nothing against says so once, as check 14 does.
    return found or [result("profile", "pass", "columns")]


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
