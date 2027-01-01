"""``glossary --dictionary``: bind an owner's code dictionary to columns by their values.

A ``code-dictionary/1`` document names each code set by a business word (``交易场景``),
never by a table or a column, and the same word may name several sets (several groups,
several layers). This module decides, per physical column of the corpus, which set -- if
any -- explains its values, and says why. It only adds the ``dictionary_applied`` block;
no value's ``meaning`` changes (that key stays the owner's), so a glossary built without a
dictionary is the glossary it always was.

The rules take no threshold:

- a column is a *candidate* of a set when one of its comments contains the set's name
  (both folded: NFKC, no blanks, no bracketed asides);
- its *known values* are the SQL literals the glossary holds for it plus, given table
  profiles, the values measured in the column ('' and NULL aside);
- the set sharing strictly the most known values is bound; when several share the most,
  the column is still bound if every one of them gives the same folded meaning to each
  shared value (``agreeing`` names the others), and ``ambiguous`` otherwise;
- no shared value: ``unbound`` with the known values; no known value: ``name_only``.

Two more readings stand beside these, each in a list of its own that is there only when a
column has one; ``bound`` is the same with or without them:

- ``by_meaning``: the column stores the dictionary's words. Two or more of its values are,
  whole, meanings of one set, whatever the comments say. The set sharing the most is taken;
  sets sharing as many are named in ``agreeing`` and the codes of all of them listed.
- ``by_pieces``: the column stores several codes in a cell. A candidate set's codes are
  among the pieces its values give at one delimiter -- two different codes or more.

Columns are named ``db.table.column`` in lower case, a catalog prefix dropped, so the
corpus's spelling and a profile's meet. A bound set's meanings never overwrite the owner's: a differing owner meaning is a
``conflicts`` entry. A group bound on columns of two or more tables is a ``family`` -- one
business attribute however the columns are spelt.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Mapping, Sequence

from ..catalog.digest import bare_table



def bare_column(reference: object) -> str:
    """``db.table.column`` in lower case, from a three- or four-part reference."""
    parts = [part.strip("`") for part in str(reference or "").strip().split(".") if part]
    return ".".join(parts[-3:]).lower()


_ASIDE = re.compile(r"[（(][^（()）]*[)）]")
_BLANK = re.compile(r"\s+")


def fold(text) -> str:
    """NFKC, bracketed asides and blanks dropped, lower-cased."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    previous = None
    while previous != text:
        previous, text = text, _ASIDE.sub("", text)
    return _BLANK.sub("", text).lower()


def apply_dictionary(
    glossary: dict, dictionary: Mapping, profiles: Sequence[Mapping] = ()
) -> None:
    """Add ``dictionary_applied`` to ``glossary`` (in place)."""
    sets = [item for item in dictionary.get("sets") or [] if fold(item.get("name"))]
    comments = _comments(glossary)
    known = _known_values(glossary, profiles)
    owner = _owner_meanings(glossary)
    result = {key: [] for key in ("bound", "ambiguous", "unbound", "name_only")}
    pieces: list[dict] = []
    for ref in sorted(set(comments) | set(known)):
        texts = [fold(text) for text in comments.get(ref, ())]
        candidates = [s for s in sets if any(fold(s["name"]) in text for text in texts)]
        if not candidates:
            continue
        kind, entry = _decide(ref, candidates, known.get(ref, set()))
        result[kind].append(entry)
        cut = _by_pieces(ref, candidates, known.get(ref, set()))
        if cut:
            pieces.append(cut)
    coded = {item["column_ref"] for item in result["bound"]}
    worded = [entry for ref in sorted(set(known) - coded) if (entry := _by_meaning(ref, sets, known[ref]))]
    stored = {key: items for key, items in (("by_meaning", worded), ("by_pieces", pieces)) if items}
    conflicts = [
        {"column_ref": item["column_ref"], "value": value["value"],
         "dictionary": value["meaning"], "owner": owner[(item["column_ref"], value["value"])]}
        for item in result["bound"] for value in item["values"]
        if (item["column_ref"], value["value"]) in owner
        and fold(owner[(item["column_ref"], value["value"])]) != fold(value["meaning"])
    ]
    families = _families(result["bound"])
    glossary["dictionary_applied"] = {
        "source": dict(dictionary.get("source") or {}),
        **result,
        **stored,
        "conflicts": conflicts,
        "families": families,
        "summary": {
            **{key: len(items) for key, items in (result | stored).items()},
            "conflicts": len(conflicts),
            "families": len(families),
        },
    }


def _name(item: Mapping) -> dict:
    return {"group": str(item["group"]), "layer": str(item["layer"]), "name": item["name"]}


def _meanings(item: Mapping) -> dict[str, str]:
    found: dict[str, str] = {}
    for value in item.get("values") or []:
        found.setdefault(str(value["value"]), str(value.get("meaning") or ""))
    return found


def _decide(ref: str, candidates: list, known: set) -> tuple[str, dict]:
    if not known:
        return "name_only", {"column_ref": ref, "candidates": [_name(c) for c in candidates]}
    shared = [(c, sorted(known & set(_meanings(c)))) for c in candidates]
    most = max(len(values) for _, values in shared)
    if most == 0:
        return "unbound", {
            "column_ref": ref,
            "candidates": [_name(c) for c in candidates],
            "known_values": sorted(known),
            "reason": "no_overlap",
        }
    top = [(c, values) for c, values in shared if len(values) == most]
    first, values = top[0]
    readings = [_meanings(c) for c, _ in top]
    if any(len({fold(r[v]) for r in readings}) > 1 for v in values):
        return "ambiguous", {
            "column_ref": ref,
            "candidates": [
                {**_name(c), "overlap": f"{most}/{len(known)}",
                 "meanings": {v: _meanings(c)[v] for v in shared_values}}
                for c, shared_values in top
            ],
        }
    meanings = readings[0]
    entry = {
        "column_ref": ref,
        "set": _name(first),
        "overlap": f"{most}/{len(known)}",
        "values": [{"value": v, "meaning": meanings[v]} for v in values],
        "unlisted_values": sorted(known - set(meanings)),
    }
    if len(top) > 1:
        entry["agreeing"] = [_name(c) for c, _ in top[1:]]
    return "bound", entry


def _phrase(text) -> str:
    """A stored text for comparison whole: NFKC, no blanks, lower-cased, asides kept."""
    return _BLANK.sub("", unicodedata.normalize("NFKC", str(text or ""))).lower()


def _by_meaning(ref: str, sets: list, known: set) -> dict | None:
    """The set whose meanings the column stores. Words of one or two characters (是, 成功)
    stand in any set and count for none."""
    phrases = {_phrase(value): value for value in sorted(known) if len(_phrase(value)) >= 3}
    shared = []
    for item in sets:
        codes: dict[str, list] = {}
        for code, meaning in _meanings(item).items():
            value = phrases.get(_phrase(meaning))
            if value is not None and _phrase(code) != _phrase(meaning):
                codes.setdefault(value, []).append(code)
        shared.append((item, codes))
    most = max((len(codes) for _, codes in shared), default=0)
    if most < 2:
        return None
    top = [(item, codes) for item, codes in shared if len(codes) == most]
    values = sorted({value for _, codes in top for value in codes})
    entry = {
        "column_ref": ref, "set": _name(top[0][0]), "overlap": f"{len(values)}/{len(known)}",
        "values": [{"value": value, "codes": sorted({c for _, codes in top for c in codes.get(value, ())})}
                   for value in values],
    }
    if len(top) > 1:
        entry["agreeing"] = [_name(item) for item, _ in top[1:]]
    return entry


def _by_pieces(ref: str, candidates: list, known: set) -> dict | None:
    best = None
    for delimiter in sorted({c for v in known for c in v if not c.isalnum() and not c.isspace()}):
        cut = [[p for p in v.split(delimiter) if p] for v in known if delimiter in v]
        if not any(len(parts) >= 2 for parts in cut):
            continue
        kind, entry = _decide(ref, candidates, {p for parts in cut for p in parts})
        if kind == "bound" and len(entry["values"]) >= 2 and (
                best is None or len(entry["values"]) > len(best["pieces"])):
            best = {"column_ref": ref, "set": entry["set"], "delimiter": delimiter, "overlap": entry["overlap"],
                    "pieces": entry["values"], "unknown_pieces": entry["unlisted_values"],
                    **({"agreeing": entry["agreeing"]} if "agreeing" in entry else {})}
    return best


def _comments(glossary: Mapping) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for term in glossary.get("terms") or []:
        for comment in term.get("comments") or []:
            for table in comment.get("tables") or []:
                ref = f"{bare_table(table)}.{str(term['column']).lower()}"
                found.setdefault(ref, []).append(comment["text"])
    return found


def _usable(value) -> bool:
    return value is not None and str(value).strip() != ""


def _known_values(glossary: Mapping, profiles: Sequence[Mapping]) -> dict[str, set]:
    found: dict[str, set] = {}
    for entry in glossary.get("values") or []:
        if entry.get("logical") or not _usable(entry.get("value")):
            continue
        found.setdefault(bare_column(entry["column_ref"]), set()).add(str(entry["value"]))
    for profile in profiles:
        for column in profile.get("columns") or []:
            items = (column.get("values") or {}).get("items") or []
            for item in items:
                if _usable(item.get("value")):
                    ref = f"{bare_table(profile['table'])}.{str(column['column']).lower()}"
                    found.setdefault(ref, set()).add(str(item["value"]))
    return found


def _owner_meanings(glossary: Mapping) -> dict[tuple, str]:
    return {
        (bare_column(entry["column_ref"]), str(entry["value"])): entry["meaning"]["text"]
        for entry in glossary.get("values") or []
        if not entry.get("logical") and (entry.get("meaning") or {}).get("text")
    }


def _families(bound: Sequence[Mapping]) -> list[dict]:
    groups: dict[str, list] = {}
    for item in bound:
        for named in [item["set"], *item.get("agreeing", [])]:
            groups.setdefault(named["group"], []).append(
                {"column_ref": item["column_ref"], "layer": named["layer"],
                 "name": named["name"]})
    families = []
    for group, columns in groups.items():
        unique = {c["column_ref"]: c for c in columns}
        tables = {ref.rpartition(".")[0] for ref in unique}
        if len(tables) < 2:
            continue
        ordered = [unique[ref] for ref in sorted(unique)]
        families.append({
            "group": group,
            "name": ordered[0]["name"],
            "layers": sorted({c["layer"] for c in ordered}),
            "columns": [{"column_ref": c["column_ref"], "layer": c["layer"]} for c in ordered],
        })
    return sorted(families, key=lambda f: (len(f["group"]), f["group"]))
