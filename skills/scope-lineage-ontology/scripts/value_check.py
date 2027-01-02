"""What a catalog left undone about its code sets: ``catalog_check.py``'s findings on values that
are names rather than codes, on two sets that list the same values, and on values read in the
data that a set does not list.
Standard library only; the kinds are described in ``catalog_check.py``."""

from __future__ import annotations

import re
from itertools import combinations

# A value written in words: a CJK character, or two letters together. ``1`` and ``Y`` stand in
# every other set, so sharing them says nothing.
_WORDED = re.compile(r"[㐀-䶿一-鿿]|[^\W\d_]{2}")
_ALIKE_SHARE = 0.8  # of the smaller set's worded values
_ALIKE_LEAST = 3
_LISTED_ONE_BY_ONE = 20  # more values than this missing from a set are a list kept in a table


def findings(ontology: dict, changes: str) -> list[str]:
    sets = [s for s in ontology.get("code_sets") or [] if s.get("status") != "deprecated"]
    return _labels_unsaid(sets, changes) + _alike(sets, changes) + _unlisted(ontology, sets, changes)


def _unlisted(ontology: dict, sets: list[dict], changes: str) -> list[str]:
    """``measured_values_unlisted``: values the platform read in a set's columns that the set
    does not list. A few are asked about one by one; a set that misses many is a list kept
    elsewhere, and only has to name the table holding it (``lookup``). Blank cells, values that
    are a meaning of the set, and columns that hold the meaning are not codes it misses."""
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+values\s+skip", changes)}
    wording = {f"{rep['table']}.{b['column']}".lower() for rep in ontology.get("representations") or []
               for b in rep.get("bindings") or [] if b.get("holds") and "code" not in b["holds"]}
    read: dict[str, dict[str, int]] = {}
    places: dict[str, list[str]] = {}
    for column, said in ((ontology.get("evidence") or {}).get("bindings") or {}).items():
        measured = said.get("measured") or {}
        if not measured.get("code_sets") or column.lower() in wording:
            continue
        rows = {v["value"]: v["rows"] for v in measured.get("values") or []}
        for value in (v for v in measured.get("unlisted_values") or [] if v.strip()):
            at = read.setdefault(measured["code_sets"][0], {})
            at[value] = at.get(value, 0) + (rows.get(value) or 0)
            if column not in places.setdefault(measured["code_sets"][0], []):
                places[measured["code_sets"][0]].append(column)
    found = []
    for code_set in sets:
        name = code_set["id"]
        known = {str(v.get("meaning")) for v in code_set.get("values") or [] if v.get("meaning")}
        missing = {v: n for v, n in read.get(name, {}).items() if v not in known}
        many = len(missing) > _LISTED_ONE_BY_ONE
        if not missing or name.lower() in skipped or (many and code_set.get("lookup")):
            continue
        at = "、".join(places[name][:3]) + ("…" if len(places[name]) > 3 else "")
        if many:
            ask = "这么多值多半另有码表：给码值集写 `lookup` 指向它，不用逐个列"
            shown = f" {len(missing)} 个值（例如 {'、'.join(list(missing)[:3])}）"
        else:
            ask = "逐个补进 `values`，含义查不到的写 `unconfirmed: true`；这一列其实存的是另一套码，改绑"
            shown = "、".join(f"{value!r} {rows} 行" for value, rows in missing.items())
        found.append(f"measured_values_unlisted  {name}：平台在 {at} 读到码值集没有的{'' if many else '值 '}{shown}。{ask}；"
                     f"不该收的，在 catalog_changes.md 写一行 `{name} values skip: <理由>`")
    return found


def _labels_unsaid(sets: list[dict], changes: str) -> list[str]:
    """``label_values_unsaid``: a set that does not say what its values are, most of whose
    values with no confirmed meaning are written in words."""
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+label\s+skip", changes)}
    found = []
    for code_set in sets:
        if "value_kind" in code_set or code_set["id"].lower() in skipped:
            continue
        asked = [str(v["value"]) for v in code_set.get("values") or [] if v.get("unconfirmed")]
        words = [v for v in asked if _WORDED.search(v)]
        if words and 2 * len(words) > len(asked):
            found.append(
                f"label_values_unsaid  {code_set['id']}：{len(asked)} 个值写着含义待确认，其中 {len(words)} 个本身就是文字"
                f"（{'、'.join(words[:3])}{'…' if len(words) > 3 else ''}）；值就是名称、不用问含义的，写 `value_kind: label`、"
                f"`meaning` 留空、去掉 `unconfirmed`；确实要问的，写 `value_kind: code`，或在 catalog_changes.md 写一行"
                f" `{code_set['id']} label skip: <理由>`"
            )
    return found


def _alike(sets: list[dict], changes: str) -> list[str]:
    """``code_sets_alike``: two sets that share most of the smaller one's worded values."""
    skipped = {
        frozenset((a.lower(), b.lower()))
        for a, b in re.findall(r"`?([\w:.]+)`?\s+`?([\w:.]+)`?\s+alike\s+skip", changes)
    }
    words = {s["id"]: {str(v["value"]) for v in s.get("values") or [] if _WORDED.search(str(v["value"]))} for s in sets}
    found = []
    for one, other in combinations(sets, 2):
        a, b = one["id"], other["id"]
        shared, least = words[a] & words[b], min(len(words[a]), len(words[b]))
        if least < _ALIKE_LEAST or len(shared) < _ALIKE_SHARE * least or frozenset((a.lower(), b.lower())) in skipped:
            continue
        found.append(
            f"code_sets_alike  {a}（{len(words[a])} 个文字值）与 {b}（{len(words[b])} 个）有 {len(shared)} 个相同；"
            f"是同一套的合成一个码值集，两边的列都指向它；不是同一套（例如一个比另一个分得细）或定不下来的，"
            f"在 catalog_changes.md 写一行 `{a} {b} alike skip: <理由>`"
        )
    return found
