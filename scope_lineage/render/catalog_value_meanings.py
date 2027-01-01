"""What a read value means when the catalog does not say, and whose word that is.

``value_meanings`` files one meaning a value beside the read that found it, the strongest
there is, under its ``basis``:

- ``dictionary``: the owner's code dictionary, as ``glossary --dictionary`` bound it to the
  column -- by its codes, by its words (then ``codes`` says which codes the words belong to)
  or by the codes inside a cell of several (then ``piece_of`` is the delimiter);
- ``dimension``: a dimension table the platform declares for the column;
- ``dimension_inferred``: a dimension table the exporter guessed;
- ``dimension_same_name``: a dimension table read for a column of the same name elsewhere, whose
  codes this column's values are (:mod:`.catalog_shared_dimensions`; ``from`` names that
  column and ``fit`` how many of the values it holds);
- ``exporter_inference``: the exporter's own guess at the value's meaning.

The last three are leads, never facts: every text that shows one says nobody confirmed it. A
value the catalog itself explains is left out.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Optional

from .glossary_dictionary import bare_column

__all__ = ["basis_text", "dictionary_columns", "meaning_lines", "value_meanings"]

_BASIS = {
    "dimension": "维表，平台登记",
    "dimension_inferred": "维表是导出方推断的，没有确认",
    "dimension_same_name": "按同名列的维表补，没有确认",
    "exporter_inference": "导出方推断，没有确认",
}
_SHOWN = 30


def dictionary_columns(glossary: Optional[Mapping]) -> dict[str, list[dict]]:
    """``db.table.column -> value meanings`` of the glossary's ``dictionary_applied``."""
    applied = (glossary or {}).get("dictionary_applied") or {}
    found: dict[str, list[dict]] = {}
    for key in ("bound", "by_meaning", "by_pieces"):
        for entry in applied.get(key) or []:
            named = entry["set"]
            said = {"basis": "dictionary", "set": f"{named['group']} {named['layer']} {named['name']}"}
            kept = found.setdefault(bare_column(entry["column_ref"]), [])
            if key == "by_meaning":
                kept += [{"value": v["value"], "meaning": v["value"], **said, "codes": list(v["codes"])}
                         for v in entry["values"]]
                continue
            piece = {"piece_of": entry["delimiter"]} if key == "by_pieces" else {}
            held = {m["value"] for m in kept}
            kept += [{"value": v["value"], "meaning": v["meaning"], **said, **piece}
                     for v in entry["pieces" if piece else "values"] if v.get("meaning") and v["value"] not in held]
    return found


def value_meanings(
    column: Mapping, read: Iterable[str], explained: Iterable[str], dictionary: Iterable[Mapping],
    shared: Optional[Mapping] = None,
) -> list[dict]:
    """The meanings of the values ``read`` in a profiled column, ``explained`` ones aside, in
    the order they were read; then the dictionary's meanings of the pieces of its cells."""
    explained = set(explained)
    sources: list[dict[str, dict]] = [
        {m["value"]: dict(m) for m in dictionary if "piece_of" not in m}]
    dimension = column.get("dimension") or {}
    basis = "dimension" if dimension.get("linked_by") == "declared" else "dimension_inferred"
    sources.append({str(value): {"value": str(value), "meaning": meaning, "basis": basis, "table": dimension["table"]}
                    for value, meaning in (dimension.get("meanings") or {}).items()})
    shared = shared or {}
    sources.append({value: {"value": value, "meaning": meaning, "basis": "dimension_same_name",
                            "table": shared["table"], "from": shared["from"], "fit": shared["fit"]}
                    for value, meaning in (shared.get("meanings") or {}).items()})
    guess = (column.get("candidates") or {}).get("meanings") or {}
    sources.append({str(value): {"value": str(value), "meaning": meaning, "basis": "exporter_inference"}
                    for value, meaning in (guess.get("values") or {}).items()})
    found = []
    for value in read:
        said = next((source[value] for source in sources if value in source and source[value]["meaning"]), None)
        if value.strip() and value not in explained and said:
            found.append(said)
    return found + [dict(m) for m in dictionary if "piece_of" in m and m["value"] not in explained]


def basis_text(meaning: Mapping) -> str:
    """Whose word a meaning is, for the brackets after it."""
    if meaning["basis"] == "dictionary":
        return f"字典「{meaning['set']}」"
    return f"{meaning['table']} {_BASIS[meaning['basis']]}" if meaning.get("table") else _BASIS[meaning["basis"]]


def meaning_lines(meanings: Iterable[Mapping], shown: Optional[set] = None) -> list[str]:
    """The fetch pack's lines: the meanings by whose word they are, a guess said to be one."""
    groups: dict[str, list[str]] = {}
    for m in meanings or []:
        if shown is not None and m["value"] not in shown and not m.get("piece_of"):
            continue
        if m["basis"] == "exporter_inference":
            title = "导出方推断（没有确认，不能单凭它定条件）"
        elif m["basis"] == "dimension_inferred":
            title = f"维表 {m['table']}（导出方推断出的维表，没有确认，不能单凭它定条件）"
        elif m["basis"] == "dimension_same_name":
            title = (f"维表 {m['table']}（导出方为同名列 {m['from']} 读的，这一列的取值有 {m['fit']} 在里面；"
                     "没有确认，不能单凭它定条件）")
        elif m["basis"] == "dimension":
            title = f"维表 {m['table']}（平台登记）"
        else:
            title = basis_text(m) + (f"，一格存多个码（分隔符 {m['piece_of']!r}），拆开后" if m.get("piece_of") else "")
        said = f"（码 {'/'.join(m['codes'])}）" if m.get("codes") else f"={m['meaning']}"
        groups.setdefault(title, []).append(f"{m['value']!r}{said}")
    return [f"  - 实测值的含义（目录没有登记）{title}：" + "、".join(said[:_SHOWN])
            + (f"；另有 {len(said) - _SHOWN} 个" if len(said) > _SHOWN else "")
            for title, said in groups.items()]
