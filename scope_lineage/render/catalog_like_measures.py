"""Measures close in meaning to the one a text asks for, side by side (``catalog search``).

A search ranks by the words of a name, so the column called exactly what the asker said comes
first and the one people use, worded a little differently, may come far behind. When the text
asks for a measure, this lists the candidates with what tells them apart.

What is asked for is read off the end of a name: a measure's name ends in what kind of number
it is (``还款|金额``, ``信用|额度``, ``overdue |amount``), its *head*, and the words before say
which. The longest ending of a measure's name that stands in the text is the word asked.
Another measure is close when the catalog itself says so, and each says why:

- it has the asked word for a name, or is registered under it;
- it has the same head, and the word before it stands in its name, its definition or the name
  of its concept;
- its definition writes the asked word out, or the other way round;
- a ``contrasts`` entry sets the two side by side;
- it lies on the most read table of a concept the text names, and a metric measures it.

Among those, a name that adds less to the word asked comes first and then the one whose table
is read more.

A head alone says what kind of number, not which: it then takes one more word of the text,
unless it is itself the name of a concept. There is no word list and no threshold tuned to a
catalog. The order is no judgement: nothing here says which one is meant.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Optional

from .catalog_joins import grain_columns
from .catalog_readers import readers_of, use_key
from .catalog_view import STATUS_TEXT, TIME_TEXT, CatalogView
from .catalog_words import CJK, PARTICLES, folded, query_tokens, tokens

__all__ = ["like_measures", "like_measures_text", "unconfirmed_mark"]

_SHOWN = 8
# Measures of the asked name take this many places while others wait, and the measures a
# concept's most read table adds at most this many.
_SAME_FIRST = 4
_MAIN_SHOWN = 2
_TEXT_LENGTH = 90
_ASIDE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|【[^【】]*】")
_UNIT = re.compile(r"[a-z]+|[0-9]+|[㐀-䶿一-鿿]|\s+|_|[^\s]")
# Asked of a concept, these ask for a sum and not for how many there are.
_SUM_ASKED = re.compile(r"多少钱|总额|合计|汇总|总计|how much|total")
_SAME, _WORDED, _LOOSE, _MAIN = range(4)


def unconfirmed_mark(status: Optional[str]) -> str:
    return f"（{STATUS_TEXT.get(status, status)}，未确认）" if status and status != "confirmed" else ""


def like_measures(
    view: CatalogView,
    items: Iterable[Mapping],
    text: str,
    top: Optional[Mapping],
    semantics: Mapping[str, Mapping],
    scope: Optional[set] = None,
) -> Optional[dict]:
    """``{asked, total, measures: [...][, more]}``, or None when the text asks for no measure
    or only one answers to it. ``items``: the search's own, already scoped; ``top``: its first
    hit, which says what is asked when the text spells a column and no measure's name."""
    measures = [_measure(view, item) for item in items if item["kind"] == "attribute" and "retired" not in item
                and view.attributes[item["id"]][0].get("category") == "measure"]
    asked = _asked(measures, text) or _asked_by(view, top)
    concepts = [c for c in view.concepts.values()
                if c.get("status") != "deprecated" and any(folded(n) and folded(n) in folded(text) for n in _names_of(view, c))]
    found: dict[str, tuple[int, int, str]] = {}  # (tier, what the name adds, why)
    context = {word for word in query_tokens(text) if not word.isdigit()}
    own = {tuple(_units(name)) for c in view.concepts.values() for name in _names_of(view, c)}
    for word in asked:
        for measure_id, close in _close_to(word, measures, context, word in own).items():
            found[measure_id] = min(close, found.get(measure_id, close))
    _contrasted(measures, found)
    if asked or _SUM_ASKED.search(folded(text)):
        _main_measures(view, measures, concepts, found, bool(asked))
    by_id = {m["id"]: m for m in measures}
    chosen = _choose([(tier, added, by_id[i]) for i, (tier, added, _) in found.items()])
    entries = [_entry(view, m, found[m["id"]][2], semantics, scope) for m in chosen]
    if not entries or (len(entries) == 1 and not entries[0].keys() & {"contrasts", "repeats_over"}):
        return None
    return {
        "asked": [_joined(word) for word in asked], "total": len(found), "measures": entries,
        **({"more": len(found) - len(entries)} if len(found) > len(entries) else {}),
    }


# ------------------------------------------------------------ what is asked for


def _units(text) -> list[str]:
    """One CJK character or one run of letters or digits each; an empty one where
    punctuation parts two words."""
    found = [u for u in _UNIT.findall(folded(text)) if u != "_" and not u.isspace()]
    return [u if u.isalnum() else "" for u in found]


def _name_units(name) -> tuple:
    """A name's units without an aside in brackets, which says more of it and is not its end."""
    return tuple(_units(_ASIDE.sub(" ", folded(name))) or _units(name))


def _joined(units: Iterable[str]) -> str:
    units = list(units)
    return "".join(units) if any(CJK.match(u) for u in units) else " ".join(units)


def _head(units: tuple) -> int:
    """How many units at the end of a name say what kind of number it is: one Latin word, or
    two characters. 0 when the name has no such end."""
    if not units or "" in units:
        return 0
    size = 1 if units[-1].isascii() and units[-1].isalpha() else 2
    return size if len(units) >= size and not units[-1].isdigit() else 0


def _asked(measures: list[dict], text: str) -> list[tuple]:
    """The endings of measure names the text holds, the longest at each place, without one
    that stops inside another: what is asked for comes last (``还款|金额`` and not ``还款``)."""
    words, joints = [], set()
    for unit in _units(text):
        if unit in PARTICLES:
            joints.add(len(words))  # 代偿的金额 is 代偿金额, 11月的还款金额 is not 月还款金额
        else:
            words.append(unit)
    ends: dict[tuple, list[int]] = {}
    longest = max((len(name) for m in measures for name in m["names"]), default=0)
    for start in range(len(words)):
        for stop in range(start + 1, min(len(words), start + longest) + 1):
            if words[stop - 1] == "":
                break
            ends.setdefault(tuple(words[start:stop]), []).append(stop)
    spans: dict[int, int] = {}
    for name in {name for m in measures for name in m["names"]}:
        head = _head(name)
        for size in range(len(name), head - 1, -1) if head else ():
            stops = ends.get(name[-size:])
            if stops:
                for stop in stops:
                    parted = [stop - at for at in joints if stop - size < at and stop - at > head]
                    spans[stop] = max(spans.get(stop, 0), min([size, *parted]))
                break
    kept = [(stop - size, stop) for stop, size in spans.items()]
    kept = [a for a in kept if not any(b[0] < a[1] < b[1] for b in kept)]
    return list(dict.fromkeys(tuple(words[start:stop]) for start, stop in sorted(kept)))


def _asked_by(view: CatalogView, top: Optional[Mapping]) -> list[tuple]:
    """The name of the measure a column name or an id led to."""
    if not top or not {"name", "synonym", "term", "id", "column"} & set(top["matched_in"]):
        return []
    measure = top["id"]
    if top["kind"] == "metric":
        measure = next((m.get("measure") for m in view.metrics if m["id"] == top["id"]), None)
    attribute = (view.attributes.get(measure) or ({},))[0]
    name = _name_units(attribute.get("name"))
    return [name] if attribute.get("category") == "measure" and _head(name) else []


# ------------------------------------------------------------------ who is close


def _names_of(view: CatalogView, concept: Mapping) -> list[str]:
    terms = [t.get("term") for t in view.terms if t.get("refers_to") == concept["id"]]
    return [n for n in [concept.get("name"), *(concept.get("synonyms") or []), *terms] if n]


def _measure(view: CatalogView, item: Mapping) -> dict:
    attribute, concept = view.attributes[item["id"]]
    registered = [*(item["fields"].get("term") or ()), *(item["fields"].get("synonym") or ())]
    own = _name_units(item["name"])
    return {
        "id": item["id"], "attribute": attribute, "concept": concept, "own": own,
        "names": [n for n in dict.fromkeys([own, *(tuple(_units(name)) for name in registered)]) if n],
        "said": _units(attribute.get("definition")),
        "of": [_units(name) for name in _names_of(view, concept)],
        "use": min((use_key(view, table) for table in item.get("tables") or ()), default=(True, 0)),
    }


def _holds(units, part) -> bool:
    size = len(part)
    return bool(size) and any(tuple(units[i : i + size]) == tuple(part) for i in range(len(units) - size + 1))


def _close_to(word: tuple, measures: list[dict], context: set, whole: bool) -> dict[str, tuple[int, int, str]]:
    """``{measure id: (tier, units its name adds, why)}`` of the measures close to one asked word. ``whole``: the
    word is the name of a concept, so a head alone says enough."""
    size = _head(word)
    head, which = word[-size:], word[:-size][-2:]
    asked = _joined(word)
    found = {}
    same = [m for m in measures if word in m["names"]]
    for measure in measures:
        reason = _why(measure, word, head, which, context, whole)
        if reason is None and any(len(measure["own"]) > size and _holds(s["said"], measure["own"]) for s in same):
            reason = _WORDED, f"「{asked}」的定义里写着它"
        if reason:
            found[measure["id"]] = (reason[0], _added(measure, word), reason[1])
    return found


def _added(measure: Mapping, word: tuple) -> int:
    """How many units the name adds to the asked word, its concept's own words aside."""
    rest = [u for u in measure["own"] if not any(u in name for name in measure["of"])]
    return sum((Counter(rest) - Counter(word)).values())


def _why(measure: Mapping, word: tuple, head: tuple, which: tuple, context: set,
         whole: bool) -> Optional[tuple[int, str]]:
    asked = _joined(word)
    if word == measure["own"]:
        return _SAME, "同名"
    if word in measure["names"]:
        return _SAME, f"目录把「{asked}」登记为它的叫法{unconfirmed_mark(measure['attribute'].get('status'))}"
    ending = any(name[-len(head):] == head for name in measure["names"])
    if which:
        if _holds(measure["said"], word):
            return (_WORDED if ending else _LOOSE), f"定义里写着「{asked}」"
        if not ending:
            return None
        said = _joined(which)
        if any(_holds(name, which) for name in measure["names"]):
            return _WORDED, f"名称也有「{said}」，同是{_joined(head)}"
        if any(_holds(name, which) for name in measure["of"]):
            return _WORDED, f"「{measure['concept'].get('name')}」的{_joined(head)}"
        return (_LOOSE, f"定义里提到「{said}」，同是{_joined(head)}") if _holds(measure["said"], which) else None
    if not ending:
        return None
    shared = context - tokens(asked)
    for where, units in (("名称", measure["names"]), ("所属概念", measure["of"]), ("定义", [measure["said"]])):
        both = sorted(shared & set().union(*(tokens(_joined(u)) for u in units), set()))
        if both:
            return (_LOOSE if where == "定义" else _WORDED), f"同是{asked}，{where}里有「{'、'.join(both)}」"
    return (_WORDED, f"同是{asked}") if whole or not shared else None


def _contrasted(measures: list[dict], found: dict) -> None:
    """A measure the catalog sets beside one of the asked name belongs beside it here."""
    known = {m["id"] for m in measures}
    same = {i for i, (tier, *_) in found.items() if tier == _SAME}
    for measure in measures:
        for other in measure["attribute"].get("contrasts") or []:
            pair = {measure["id"], other.get("with")}
            for new in pair - found.keys() if pair & same else ():
                if new in known:
                    found[new] = (_WORDED, 0, "目录登记了它和同名度量的区别")


def _main_measures(view: CatalogView, measures: list[dict], concepts: list[dict], found: dict, worded: bool) -> None:
    """Measures of the most read table of each concept the text names. With a measure asked by
    its word (``worded``), only what a metric measures there; with only ``how much`` asked, what
    a metric measures first and then the other amounts that add up."""
    measured = {m.get("measure") for m in view.metrics if m.get("status") != "deprecated"}
    for concept in concepts:
        tables = [r["table"] for r in view.representations_of(concept["id"])
                  if not use_key(view, r["table"])[0] and (not worded or readers_of(view, r["table"]))]
        if not tables:
            continue
        table = min(tables, key=lambda t: (use_key(view, t), t))
        main = [m for m in measures if m["id"] not in found and m["concept"]["id"] == concept["id"]
                and (m["id"] in measured or not worded and m["attribute"].get("additivity") == "additive")
                and any(rep["table"] == table for rep, _ in view.bindings_of(m["id"]))]
        most = "最常用的" if readers_of(view, table) else ""
        for m in main:
            found[m["id"]] = (_MAIN, 0 if m["id"] in measured else len(m["own"]),
                              f"「{concept.get('name')}」{most}表上的度量"
                              + ("，有指标用它" if m["id"] in measured else ""))


def _choose(found: list[tuple[int, int, dict]]) -> list[dict]:
    """The measures shown: the asked name first, then by how the tie is said, how little the
    name adds and how much the table is read; a name many share leaves room for the others."""
    ordered = sorted(found, key=lambda each: (*each[:2], each[2]["use"], len(each[2]["own"]), each[2]["id"]))
    same = [m for tier, _, m in ordered if tier == _SAME]
    rest = [m for tier, _, m in ordered if tier in (_WORDED, _LOOSE)]
    main = [m for tier, _, m in ordered if tier == _MAIN]
    main_places = min(len(main), _SHOWN if not same and not rest else _MAIN_SHOWN)
    room = _SHOWN - main_places
    same_places = max(min(len(same), _SAME_FIRST), min(len(same), room - len(rest)))
    return same[:same_places] + rest[: room - same_places] + main[:main_places]


# ------------------------------------------------------------- what is said of each


def _entry(view: CatalogView, measure: Mapping, why: str, semantics: Mapping, scope: Optional[set]) -> dict:
    attribute, concept = measure["attribute"], measure["concept"]
    entry = {
        "id": measure["id"], "name": attribute.get("name") or measure["id"],
        "definition": attribute.get("definition") or "",
        "concept": {"id": concept["id"], "name": concept.get("name") or concept["id"]}, "why": why,
    }
    held = [(rep, b) for rep, b in view.bindings_of(measure["id"]) if scope is None or rep["table"].lower() in scope]
    held.sort(key=lambda pair: use_key(view, pair[0]["table"]))
    if held:
        rep, binding = held[0]
        entry["column"] = f"{rep['table']}.{binding['column']}"
        row = _row_text(rep, semantics)
        if row:
            entry["row"] = row
        if rep.get("time"):
            entry["time"] = rep["time"]
        if readers_of(view, rep["table"]) is not None:
            entry["readers"] = readers_of(view, rep["table"])
        if len(held) > 1:
            entry["more_columns"] = len(held) - 1
        if binding.get("repeats_over"):
            entry["repeats_over"] = {"columns": list(binding["repeats_over"]), "status": binding.get("status")}
    if attribute.get("contrasts"):
        entry["contrasts"] = [
            {"with": c["with"], "name": view.name(c["with"]), "how": c["how"], "status": attribute.get("status")}
            for c in attribute["contrasts"]]
    return entry


def _row_text(rep: Mapping, semantics: Mapping) -> Optional[str]:
    """One row of the table, in its semantics document's words, else by its recorded grain."""
    document = next((d for name, d in semantics.items() if name.lower() == rep["table"].lower()), None) or {}
    said = ((document.get("summary") or {}).get("row") or {}).get("text")
    columns = grain_columns(rep)
    return said or (f"每个 {'、'.join(columns)} 一行" if columns else None)


def like_measures_text(near: Optional[Mapping]) -> str:
    if not near:
        return ""
    lines = [f"意思相近的度量（共 {near['total']} 个）。名称越近越靠前，一样近的用得多的在前；用得多不等于口径对，"
             "对照定义、一行是什么和所在的表再选："]
    for m in near["measures"]:
        said = f" — {_short(m['definition'])}" if m["definition"] else ""
        lines.append(f"- {m['name']} {m['id']}{said}")
        if m.get("column"):
            facts = [TIME_TEXT.get(m.get("time"))] + ([f"{m['readers']} 个下游任务"] if "readers" in m else [])
            lines.append(f"  在：{m['column']}（{'；'.join(f for f in facts if f)}）"
                         + (f"；{_short(m['row'])}" if m.get("row") else "")
                         + (f"；另有 {m['more_columns']} 列" if m.get("more_columns") else ""))
        lines.append(f"  列出的理由：{m['why']}")
        if m.get("repeats_over"):
            over = m["repeats_over"]
            lines.append(f"  只在 {'、'.join(over['columns'])} 上不同的几行存的是同一笔数，直接相加会重复"
                         + unconfirmed_mark(over["status"]))
        for c in m.get("contrasts") or []:
            name = c["with"] if c["name"] == c["with"] else f"{c['name']}（{c['with']}）"
            lines.append(f"  和 {name}的区别：{c['how']}{unconfirmed_mark(c['status'])}")
    if near.get("more"):
        lines.append(f"  还有 {near['more']} 个没列；用 --table、--concept 缩小范围，或把问的是哪一种说得更细")
    return "\n".join(lines) + "\n"


def _short(text: str) -> str:
    line = " ".join(str(text).split())
    return line if len(line) <= _TEXT_LENGTH else line[: _TEXT_LENGTH - 1] + "…"
