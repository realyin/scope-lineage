"""What a platform read in a column nobody listed values for, kept as facts of that column.

A complete list is kept as it is. A list the exporter cut short is kept when it holds most of
the column's non-empty rows, and says that it is cut: how many different values there are and
which share of the rows the list covers. A cut list of keys or ciphertext, or one the platform
masked, says nothing a reader could compare a column with and is left out.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Optional

__all__ = ["first_values", "seen_lines", "seen_values"]

# How many values a fetch pack shows; the rest are found by ``catalog query value``.
_SHOWN = 30

# A cut list is worth showing when a reader finds most rows in it; below this it is the
# first page of an identifier, a name or an amount.
_MIN_COVERAGE = 0.8
# A key or ciphertext: a long run of digits, a hex digest, a padded base64 text.
_OPAQUE = re.compile(r"\d{11,}|(?=.*\d)[0-9a-fA-F]{16,}|[\x21-\x7e]{15,}={1,2}")


def seen_values(column: Mapping, rows: Optional[int]) -> Optional[dict]:
    """``{complete, values[, distinct, distinct_exact, coverage]}`` of one profiled column,
    None when its list is not worth keeping. The last three stand on a cut list only."""
    values = column.get("values") or {}
    items = values.get("items") or []
    if not items:
        return None
    listed = [{"value": str(i["value"]), "rows": i["count"]} for i in items]
    if values.get("complete"):
        return {"complete": True, "values": listed}
    worded = [v for v in listed if v["value"].strip()]
    filled = (rows or 0) - (column.get("null_rows") or 0) - (column.get("empty_rows") or 0)
    if values.get("masked_rows") or not worded or filled <= 0:
        return None
    if 2 * sum(bool(_OPAQUE.fullmatch(v["value"])) for v in worded) > len(worded):
        return None
    coverage = min(sum(v["rows"] for v in worded) / filled, 1.0)
    if coverage < _MIN_COVERAGE:
        return None
    found = {"complete": False, "coverage": round(coverage, 4), "values": listed}
    if column.get("distinct"):
        found |= {"distinct": column["distinct"], "distinct_exact": bool(column.get("distinct_exact"))}
    return found


def first_values(seen: Mapping) -> dict:
    """The read with the values a fetch pack shows, and ``more``: how many it leaves out."""
    left = len(seen["values"]) - _SHOWN
    return {**seen, "values": seen["values"][:_SHOWN], "more": left} if left > 0 else dict(seen)


def seen_lines(seen: Optional[Mapping]) -> list[str]:
    """The fetch pack's line of a read: the values, whose rows they are and what is missing."""
    if not seen:
        return []
    scope = ("覆盖全表" + ("，按目录声明为快照" if seen.get("premise") else "")
             if seen["covers"] == "whole_table" else "只是读到的分区")
    values = "、".join(f"{v['value']!r} {v['rows']} 行" for v in seen["values"])
    more = f"；另有 {seen['more']} 个，用 catalog query value 查" if seen.get("more") else ""
    return [f"  - 实测取值（{seen.get('as_of')}，{scope}；目录没有登记码值）：{values}{more}{_cut_text(seen)}"]


def _cut_text(seen: Mapping) -> str:
    if seen["complete"]:
        return ""
    total = f"这一列{'有' if seen.get('distinct_exact') else '约'} {seen['distinct']} 个不同值，" if seen.get("distinct") else ""
    return (f"（没有列全：{total}列出的占非空行 {seen['coverage'] * 100:.1f}%；"
            "没列出的值不等于不存在）")
