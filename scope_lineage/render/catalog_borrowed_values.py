"""Values to look at when nobody read a column: what other tables' columns of the same attribute hold.

A platform's export reads some tables and not others, and a cut list of values is not kept, so
a coded column often has no read of its own while the same attribute was read elsewhere. Those
values are a lead for the writer of a condition, nothing more: the other table may hold other
sources, other years, another spelling. So they stand apart from a column's own facts
(``values_elsewhere``, never ``measured`` or ``seen_values``), say which column each comes
from, and ``check-sql`` and ``query value`` never see them.

Borrowed only between columns that store the same thing: the same ``holds`` and language, the
same code sets, and no different ``code_map``. A measure, a time and a free text have no list
of values to lend. Complete lists come first, then reads of a whole table before reads of some
of its partitions, then the tables people read most.
"""

from __future__ import annotations

from collections.abc import Mapping

from .catalog_readers import readers_of, use_key
from .catalog_values import column_values
from .catalog_view import CatalogView

__all__ = ["borrowed_lines", "values_elsewhere"]

# (columns to borrow from, values of each)
_SHOWN, _BRIEF = (2, 12), (1, 8)


def values_elsewhere(view: CatalogView, table: str, binding: Mapping, brief: bool = False) -> list[dict]:
    """``[{column, complete, when, values[, more, readers, shares_none]}]``, empty when the column has a read
    of its own or no other column of its attribute has one."""
    ref = binding.get("ref")
    if ref not in view.attributes or column_values(view, table, binding["column"]):
        return []
    attribute = view.attributes[ref][0]
    if attribute.get("category") in ("measure", "time") or attribute.get("free_text"):
        return []
    found = []
    for rep, other in view.bindings_of(ref):
        if rep["table"] == table or not _stores_alike(view, attribute, binding, other):
            continue
        reads = [read for read in column_values(view, rep["table"], other["column"]) if _filled(read)]
        if reads:
            read = min(reads, key=lambda r: not r["complete"])
            order = (not read["complete"], not _whole_table(view, rep["table"], other["column"]),
                     *use_key(view, rep["table"]), rep["table"], other["column"])
            found.append((order, rep["table"], other["column"], read))
    columns, values = _BRIEF if brief else _SHOWN
    chosen = sorted(found, key=lambda item: item[0])[:columns]
    entries = [_entry(view, *item[1:], limit=values) for item in chosen]
    seen = [set(_filled(item[3])) for item in chosen]
    if len(seen) == 2 and not seen[0] & seen[1]:  # the attribute's values differ by table: all the less proven here
        entries[1]["shares_none"] = True
    return entries


def _stores_alike(view: CatalogView, attribute: Mapping, one: Mapping, other: Mapping) -> bool:
    def said(binding: Mapping) -> tuple:
        sets = binding.get("code_sets") or [s["id"] for s in view.attribute_code_sets(attribute)]
        return tuple(binding.get("holds") or ("code",)), binding.get("lang"), frozenset(sets)

    maps = [binding["code_map"] for binding in (one, other) if binding.get("code_map")]
    return said(one) == said(other) and (len(maps) < 2 or maps[0] == maps[1])


def _whole_table(view: CatalogView, table: str, column: str) -> bool:
    evidence = view.binding_evidence(table, column)
    return any((evidence.get(key) or {}).get("covers") == "whole_table" for key in ("measured", "seen_values"))


def _filled(read: Mapping) -> list[str]:
    """The values but the empty ones, which say nothing of how a code is spelled."""
    return [value for value in read["values"] if value.strip()]


def _entry(view: CatalogView, table: str, column: str, read: Mapping, limit: int) -> dict:
    values = _filled(read)
    readers = readers_of(view, table)
    return {
        "column": f"{table}.{column}", "complete": read["complete"], "when": read["when"], "values": values[:limit],
        **({"more": len(values) - limit} if len(values) > limit else {}),
        **({"readers": readers} if readers is not None else {}),
    }


def borrowed_lines(entries: list) -> list[str]:
    if not entries:
        return []
    lines = ["- 同一属性在别的表上的取值（本列没有读到取值，这些不是本表的；是否适用于本表没有证明，写条件前先查本列）："]
    for entry in entries:
        whole = "列全了" if entry["complete"] else "没有列全"
        more = f"；另有 {entry['more']} 个没有列出" if entry.get("more") else ""
        lines.append(f"  - 来自 {entry['column']}（{entry['when']}，{whole}）：{'、'.join(map(repr, entry['values']))}{more}")
        if entry.get("shares_none"):
            lines.append("  - 上面两列没有一个相同的值：同一属性在各表收的取值不同，更不能直接用到本列")
    return lines
