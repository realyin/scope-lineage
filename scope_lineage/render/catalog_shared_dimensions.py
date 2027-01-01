"""A dimension table the exporter read for one column, offered to the columns of the same name.

An exporter reads a dimension table only for a column whose comment names it. The same code
often stands under the same name in other tables with no such comment. Such a column gets the
meanings when its own values say it is the same code system:

- at least ``_MIN_FIT`` of its non-blank values are codes of the table, and
- at least ``_MIN_EVIDENCE`` of them are longer than one character. A flag ``1`` or a status
  ``S`` agrees with any list by chance, and one agreeing value proves as little.

A column that has a dimension of its own keeps to it. Two selections (``filter``) of one table
are two code systems. A code that fitting tables explain differently gets no meaning. The result
is a lead: same name and same values, not anybody's statement.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

__all__ = ["shared_dimensions"]

_MIN_FIT = 0.9
_MIN_EVIDENCE = 2


def shared_dimensions(profiles: Mapping[str, Mapping]) -> dict[str, dict]:
    """``db.table.column (lower case) -> {table, from, fit, meanings}`` of the columns filled."""
    read = [(f"{table}.{column['column']}", column) for table, profile in sorted(profiles.items())
            if profile["probe"]["status"] != "empty" for column in profile.get("columns") or []]
    sources = _sources(read)
    found = {}
    for key, column in read:
        values = {str(i["value"]) for i in (column.get("values") or {}).get("items") or [] if str(i["value"]).strip()}
        if column.get("dimension") or not values:
            continue
        fitting = [(len(values & codes.keys()), source, codes)
                   for source, codes in sources.get(column["column"].lower(), {}).items() if _fits(values, codes)]
        if not fitting:
            continue
        hits, (table, _), codes = max(fitting, key=lambda f: f[0])
        meanings = {v: codes[v][0] for v in sorted(values & codes.keys())
                    if all(other.get(v, codes[v])[0] == codes[v][0] for _, _, other in fitting)}
        if meanings:
            origin = min(origin for _, origin in codes.values())
            found[key.lower()] = {"table": table, "from": origin, "fit": f"{hits}/{len(values)}", "meanings": meanings}
    return found


def _sources(read) -> dict[str, dict[tuple, dict[str, tuple[str, str]]]]:
    """``column name -> (table, selection) -> code -> (meaning, the column it was read for)``.
    A code one table explains in two ways (two exports of it) is left out."""
    sources: dict = {}
    torn = set()
    for key, column in read:
        dimension = column.get("dimension")
        if not dimension:
            continue
        name = column["column"].lower()
        selection = json.dumps([dimension["code_column"], dimension["name_column"], dimension.get("filter") or {}],
                               ensure_ascii=False, sort_keys=True)
        source = (dimension["table"], selection)
        codes = sources.setdefault(name, {}).setdefault(source, {})
        for code, meaning in {**(dimension.get("other_meanings") or {}), **dimension["meanings"]}.items():
            if meaning and codes.setdefault(str(code), (meaning, key))[0] != meaning:
                torn.add((name, source, str(code)))
    for name, source, code in torn:
        del sources[name][source][code]
    return sources


def _fits(values: set[str], codes: Mapping) -> bool:
    hits = values & codes.keys()
    return len(hits) >= _MIN_FIT * len(values) and sum(len(v) > 1 for v in hits) >= _MIN_EVIDENCE
