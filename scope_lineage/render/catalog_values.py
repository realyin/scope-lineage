"""From a value to the columns that hold it: the stored values a catalog knows of.

A reader is given a value (a department's name, a row's label) far more often than the column
it stands in. ``find_values`` answers where a value is written: in a code set, and so in the
columns the set codes; in one column's ``code_map``; as a row of a report; or only in what a
platform read of a column nobody listed values for. Each column says in which partitions the
value was looked for and whether it was there -- a read of one partition says nothing of the
others, and the texts keep that apart.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Mapping
from typing import Optional

from ..catalog.observed import when_text
from .catalog_value_meanings import basis_text
from .catalog_view import CatalogView

__all__ = ["code_columns", "column_values", "find_values", "is_worded", "near_values", "value_lines", "value_parts"]

_WORDED = re.compile(r"[㐀-䶿一-鿿]|[^\W\d_]{2}")
_NEAREST = 5
_CELLS = 5


def is_worded(value) -> bool:
    """Whether a value is written in words -- a CJK character, or two letters together --
    rather than a bare ``1`` or ``Y`` that stands in every other set too."""
    return bool(_WORDED.search(str(value or "")))


def value_parts(value) -> list[str]:
    """The worded parts of a value made of several (``RX_门店退单``, ``|QA|QB|``), cut at
    anything that is neither a letter, a digit nor a CJK character; none of a plain value."""
    parts = [part for part in re.split(r"[\W_]+", str(value)) if part]
    return [part for part in parts if is_worded(part)] if len(parts) > 1 or parts != [str(value)] else []


def code_columns(view: CatalogView, code_set_id: str) -> list[tuple[dict, dict]]:
    """``(representation, binding)`` of the columns a code set's values are stored in: the
    columns translated by it, then those of the attributes it codes (rule R1)."""
    found = list(view.columns_translated_by(code_set_id))
    for attribute in view.attributes_coded_by(code_set_id):
        found += [pair for pair in view.bindings_of(attribute["id"]) if pair not in found]
    return found


def column_values(view: CatalogView, table: str, column: str) -> list[dict]:
    """``[{values, complete, when}]``: every read of the column's values the document keeps."""
    reads = []
    evidence = view.binding_evidence(table, column)
    for key in ("measured", "seen_values"):
        read = evidence.get(key)
        if read:
            where = "全表" if read["covers"] == "whole_table" else "只读了一部分分区"
            reads.append({"values": [str(v["value"]) for v in read["values"]], "complete": read["complete"],
                          "when": f"{where}，数据日期 {read.get('as_of') or '没写'}"})
    if view.observed:
        for read in view.observed.get("code_values", table.lower(), column.lower()):
            reads.append({"values": [str(v["value"]) for v in read["values"]], "complete": read["complete"],
                          "when": when_text(read)})
    return reads


def find_values(view: CatalogView, term) -> list[dict]:
    """Every place the catalog knows the stored value ``term`` from; when it is no stored
    value, the listed values with that meaning. Then the values a read found that mean it, are
    the words of that code, or hold it as a part -- the value to compare with is theirs."""
    wanted = _fold(term)
    if not wanted:
        return []
    found = _listed(view, wanted, "value") + _rows(view, wanted) + _only_seen(view, wanted) \
        or _listed(view, wanted, "meaning")
    placed = {(c["table"], c["column"]) for match in found for c in match["columns"]}
    return found + _meant(view, wanted, placed) + _holding(view, term, wanted, placed)


def near_values(view: CatalogView, term) -> list[dict]:
    """Up to five stored values that contain ``term``, are contained in it or look like it."""
    wanted = _fold(term)
    pool: dict[str, str] = {}
    for value in _every_value(view):
        if is_worded(value):
            pool.setdefault(_fold(value), value)
    inside = sorted((key for key in pool if wanted and (wanted in key or key in wanted)),
                    key=lambda key: (abs(len(key) - len(wanted)), key))
    close = difflib.get_close_matches(wanted, list(pool), n=_NEAREST, cutoff=0.6)
    return [{"id": pool[key], "name": pool[key]} for key in dict.fromkeys(inside + close)][:_NEAREST]


def _fold(value) -> str:
    return unicodedata.normalize("NFKC", str(value if value is not None else "")).casefold().strip()


def _listed(view: CatalogView, wanted: str, by: str) -> list[dict]:
    found = []
    for code_set_id in sorted(view.code_sets):
        code_set = view.code_sets[code_set_id]
        for value in code_set.get("values") or []:
            if _fold(value.get(by)) != wanted:
                continue
            entry = {"matched_by": by, **{k: value[k] for k in ("value", "meaning", "kind", "retired", "unconfirmed")
                                          if k in value},
                     "code_set": {"id": code_set_id, "name": code_set["name"]}}
            if code_set.get("members_of") and value.get("kind") == "label":
                concept = code_set["members_of"]
                entry["member_of"] = {"id": concept, "name": view.name(concept)}
            entry["columns"] = [
                {**_place(view, rep["table"], binding["column"], value["value"]),
                 **({"holds": binding["holds"]} if binding.get("holds") else {})}
                for rep, binding in code_columns(view, code_set_id)]
            found.append(entry)
    placed = {(c["table"], c["column"], match["value"]) for match in found for c in match["columns"]}
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            for value, meaning in (binding.get("code_map") or {}).items():
                said = (rep["table"], binding["column"], str(value)) in placed  # by the column's code set
                if _fold(value if by == "value" else meaning) == wanted and not said:
                    found.append({"matched_by": by, "value": str(value), "meaning": meaning,
                                  "columns": [_place(view, rep["table"], binding["column"], value)]})
    return found


def _rows(view: CatalogView, wanted: str) -> list[dict]:
    """The rows of reports: a value of the column that tells a report's rows apart."""
    found = []
    for table, report in sorted(view.reports.items()):
        for each in report["views"]:
            for key, adds_up in (("additive_rows", True), ("other_rows", False)):
                for row in each[key]:
                    for value in row.get("values") or []:
                        if value is None or _fold(value) != wanted:
                            continue
                        found.append({
                            "matched_by": "report_row", "value": str(value),
                            "report": {"table": table, "view": each.get("name"), "rows": row.get("name"),
                                       "adds_up": adds_up},
                            "columns": [{"table": table, "column": row["column"]}]})
    return found


def _only_seen(view: CatalogView, wanted: str) -> list[dict]:
    """Columns a read found the value in while no code set or ``code_map`` of theirs lists it."""
    columns: dict[str, list[dict]] = {}
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            if _fold_in(wanted, _known(view, binding)):
                continue
            for read in column_values(view, rep["table"], binding["column"]):
                value = _fold_in(wanted, read["values"])
                if value is not None:
                    columns.setdefault(value, []).append(_place(view, rep["table"], binding["column"], value))
                    break
    return [{"matched_by": "seen", "value": value, "columns": places} for value, places in columns.items()]


def _meant(view: CatalogView, wanted: str, placed: set) -> list[dict]:
    """Read values whose meaning is ``wanted``, or that are the words of the code ``wanted``."""
    found: dict[tuple, dict] = {}
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            at = (rep["table"], binding["column"])
            for m in view.binding_evidence(*at).get("value_meanings") or []:
                by = ("code" if _fold_in(wanted, m.get("codes") or []) is not None
                      else "meaning" if _fold(m["meaning"]) == wanted and not m.get("codes") else None)
                if by is None or at in placed:
                    continue
                place = {"table": at[0], "column": at[1]} if m.get("piece_of") else _place(view, *at, m["value"])
                place |= {k: m[k] for k in ("piece_of",) if k in m}
                said = {k: m[k] for k in ("meaning", "basis", "set", "table") if k in m}
                found.setdefault((by, m["value"], basis_text(m)), {
                    "matched_by": by, "value": m["value"], "means": said, "columns": []})["columns"].append(place)
    placed |= {(c["table"], c["column"]) for match in found.values() for c in match["columns"]}
    return list(found.values())


def _holding(view: CatalogView, term, wanted: str, placed: set) -> list[dict]:
    """Columns with read values that hold ``wanted`` as a part, each with the first of them."""
    if not is_worded(wanted):
        return []
    columns = []
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            if (rep["table"], binding["column"]) in placed:
                continue
            held = list(dict.fromkeys(
                value for read in column_values(view, rep["table"], binding["column"]) for value in read["values"]
                if wanted in _fold(value) and _fold_in(wanted, value_parts(value)) is not None))
            if held:
                columns.append({"table": rep["table"], "column": binding["column"], "stored": held[:_CELLS],
                                **({"stored_more": len(held) - _CELLS} if len(held) > _CELLS else {})})
    return [{"matched_by": "part", "value": str(term).strip(), "columns": columns}] if columns else []


def _known(view: CatalogView, binding: Mapping) -> list[str]:
    sets = view.translating(binding)
    if not sets and binding.get("ref") in view.attributes:
        sets = view.attribute_code_sets(view.attributes[binding["ref"]][0])
    return [str(v["value"]) for s in sets for v in s.get("values") or []] + list(binding.get("code_map") or {})


def _fold_in(wanted: str, values) -> Optional[str]:
    return next((str(value) for value in values if _fold(value) == wanted), None)


def _place(view: CatalogView, table: str, column: str, value) -> dict:
    place = {"table": table, "column": column}
    reads = [{"when": read["when"], "complete": read["complete"], "found": str(value) in read["values"]}
             for read in column_values(view, table, column)]
    return {**place, "read": reads} if reads else place


def _every_value(view: CatalogView):
    for code_set in view.code_sets.values():
        yield from (str(v["value"]) for v in code_set.get("values") or [])
    for report in view.reports.values():
        for each in report["views"]:
            for row in [*each["additive_rows"], *each["other_rows"]]:
                yield from (str(v) for v in row.get("values") or [] if v is not None)
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            yield from map(str, binding.get("code_map") or {})
            for read in column_values(view, rep["table"], binding["column"]):
                yield from read["values"]


# ---------------------------------------------------------------------- text


def value_lines(match: Mapping) -> list[str]:
    head = f"值「{match['value']}」"
    if match.get("meaning"):
        head += f" = {match['meaning']}" + ("（含义待确认）" if match.get("unconfirmed") else "")
    elif match.get("unconfirmed"):
        head += "（含义待确认）"
    if match.get("retired"):
        head += "（已停用）"
    if match.get("code_set"):
        head += f" · 码值集 {match['code_set']['name']} {match['code_set']['id']}"
    if match.get("member_of"):
        head += f" · 是「{match['member_of']['name']}」{match['member_of']['id']} 的一个名称"
    if match.get("report"):
        report = match["report"]
        head += f" · 报表的行（{'可相加的明细行' if report['adds_up'] else '不能和明细行一起相加'}）"
    if match["matched_by"] == "seen":
        head += " · 目录没有登记，只在读过的数据里见到"
    if match["matched_by"] == "part":
        head += " · 不是整个取值，是下面这些取值里的一段（条件要照整个取值写，或按分隔符拆开比较）"
    if match.get("means"):
        said = match["means"]
        head += (f" = {said['meaning']}（{basis_text(said)}）" if said["meaning"] != match["value"]
                 else f" · 是{basis_text(said)}里这个码的说明文字，列里存的就是它") + " · 目录没有登记"
    columns = [f"  - {c['table']}.{c['column']}"
               + (f"（这一列存的是 {'、'.join(c['holds'])}）" if c.get("holds") and c["holds"] != ["code"] else "")
               + (f"（一格存多个码，用 {c['piece_of']!r} 分隔；这是其中一段）" if c.get("piece_of") else "")
               + ("：" + "、".join(repr(v) for v in c["stored"]) if c.get("stored") else "")
               + (f"；另有 {c['stored_more']} 个" if c.get("stored_more") else "")
               + "".join(f"；{_read_text(read)}" for read in c.get("read") or [])
               for c in match["columns"]]
    return [head, *(columns or ["  - 没有绑定到列"])]


def _read_text(read: Mapping) -> str:
    if read["found"]:
        return f"读到过（{read['when']}）"
    return f"没有读到（{read['when']}{'' if read['complete'] else '，只列了行数最多的值'}）"
