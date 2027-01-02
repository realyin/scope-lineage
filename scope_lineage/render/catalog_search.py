"""``catalog search``: rank the catalog's objects against the words a reader uses.

``catalog query`` needs the catalog's own name for a thing and matches it exactly. A reader
has a business word or a whole question. ``search_catalog`` scores every concept, metric,
attribute, identifier, code set and table against that text and returns the best few, each
with its id, name, one line of summary and where it lives -- a list short enough to read in
full, for the reader to pick from and then ``query`` or ``context`` by id.

The match is lexical and needs nothing beyond the standard library. Text is cut into
tokens -- two-character windows over a run of CJK characters (so a business word matches
inside a longer one without a word list), lower-cased words over letters and digits (so
``loan_no`` matches ``LOAN_NO`` and each of its parts). A token found in a name counts for
more than one found in a definition, a rare token for more than a common one, and a name
the text covers whole for more than a name it only touches. The words that only frame a
question (每个, 多少, 是否, the 的 between two words ...) are left out of the text first.

A question often names two things, and one of them can bring many members -- attributes,
identifiers, tables -- that each match more of the words than the other thing's concept.
So the list keeps a concept's members to two places before every concept the text names is
listed; the rest of the members follow. Scores order the list otherwise; they mean nothing
across two searches.

It ranks and never decides: a hit is a candidate, and nothing here rewrites the catalog.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Optional

from .catalog_like_measures import like_measures, like_measures_text, unconfirmed_mark
from .catalog_number_codes import WrittenNumber, names_column, numbers_in
from .catalog_readers import by_use, readers_shown, unmapped_text, use_key
from .catalog_value_meanings import basis_text
from .catalog_values import code_columns, column_values, is_worded, value_parts
from .catalog_view import CatalogView, catalog_table_name
from .catalog_words import CJK as _CJK, folded as _fold, query_tokens as _query_tokens, tokens as _tokens
from .glossary_dictionary import fold
from .report_context import report_columns

__all__ = ["SEARCH_KINDS", "named_finder", "named_objects", "render_search_text", "search_catalog"]

SEARCH_KINDS = ("concept", "metric", "attribute", "identifier", "code_set", "table")
KIND_TEXT = {
    "concept": "概念", "metric": "指标", "attribute": "属性", "identifier": "标识",
    "code_set": "码值集", "table": "表",
}
# Field label -> weight, in the order ``matched_in`` lists them. A name-like field also
# earns more the more of it the text covers.
_FIELDS = {
    "name": 3.0, "synonym": 3.0, "term": 3.0, "id": 2.0, "column": 2.0, "comment": 1.5,
    "definition": 1.0, "values": 1.0, "concept": 1.0, "semantics": 1.0,
}
_NAME_LIKE = ("name", "synonym", "term")
# A concept the text names in one of these fields of its own is named by the text.
_NAMING = ("name", "synonym", "term", "id")
# Kinds that belong to a concept: its attributes, its identifiers, its tables.
_MEMBER_KINDS = ("attribute", "identifier", "table")
# How many places a concept's members take before each concept the text names is listed.
_MEMBER_PLACES = 2
_SUMMARY_LENGTH = 120
# How many profiled tables outside the catalog a search names.
_LEFT_OUT_SHOWN = 5
# The fields that say what an object of the catalog is called.
_CALLED = ("name", "synonym", "term", "comment", "concept")
# A stored value, a part or the meaning of one, written whole in the text and at least this
# long, names its column as a name does: it is what the reader wants to compare with.
_TELLING = 3
_VALUE_WRITTEN = 3.0
# How many values a hit lists.
_VALUES_SHOWN = 8
# How many values near the text a hit without a matching one lists.
_VALUES_NEAR = 3
_MEANING_LENGTH = 40
# How many columns are listed for a number that may be a code of theirs.
_UNCLEAR_SHOWN = 5
_DEPRECATED_SHOWN = 3
_SERIAL = re.compile(r"[^\W\d_]+[\W_]+[0-9]+")


def search_catalog(
    document: Mapping,
    text: str,
    semantics: Optional[Mapping[str, Mapping]] = None,
    *,
    kinds: Optional[Iterable[str]] = None,
    limit: int = 10,
    tables: Optional[Iterable[str]] = None,
    concepts: Optional[Iterable[str]] = None,
) -> dict:
    """``{"query": {text, kinds, limit[, tables][, concepts]}, "hits": [...]}``, best first.

    A deprecated object is no hit. The few best that match are listed apart, under
    ``deprecated``, each with what replaces it when the catalog says -- so an old name still
    leads somewhere; the key is absent when none matches. An attribute goes with its concept.

    ``tables`` scopes the search to what lives on those tables (a concept represented there,
    an attribute, identifier or code set bound to one of their columns, a metric whose measure
    is there, the tables themselves); ``concepts`` to what belongs to those concepts (the
    concept, its attributes, its identifiers, metrics on it, code sets coding its attributes,
    tables representing it). Both together keep what both keep. How rare a word is is then
    counted inside that scope."""
    wanted = list(kinds) if kinds else list(SEARCH_KINDS)
    unknown = [kind for kind in wanted if kind not in SEARCH_KINDS]
    if unknown:
        raise ValueError(f"unknown search kind {unknown[0]!r}; one of {', '.join(SEARCH_KINDS)}")
    result = {"query": {"text": text, "kinds": wanted, "limit": limit}, "hits": []}
    scope = None
    if tables is not None:
        scope = {_table_key(t) for t in tables if str(t or "").strip()}
        result["query"]["tables"] = list(tables)
    owners = None
    if concepts is not None:
        owners = {str(c or "").strip() for c in concepts if str(c or "").strip()}
        result["query"]["concepts"] = list(concepts)
    query = _query_tokens(text)
    if not query:
        return result
    written = numbers_in(text)
    view = CatalogView(document)
    items = _items(view, semantics or {}, {n.number for n in written})
    if scope is not None:
        items = [item for item in items if scope & {_table_key(t) for t in item.get("tables") or ()}]
    if owners is not None:
        items = [item for item in items if owners & set(item.get("concepts") or ())]
    unclear = _settle_numbers(items, written)
    if unclear:
        result["numbers_unclear"] = unclear
    # what is in use alone says how rare a word is
    indexed = [
        (item, {label: [_tokens(value) for value in values] for label, values in item["fields"].items()})
        for item in items
    ]
    frequency: dict[str, int] = {}
    for item, fields in indexed:
        if "retired" in item:
            continue
        seen = set().union(*(tokens for values in fields.values() for tokens in values))
        for token in seen & query:
            frequency[token] = frequency.get(token, 0) + 1
    total = sum(1 for item, _ in indexed if "retired" not in item)
    weight = {token: math.log(1 + total / frequency.get(token, 1)) for token in query} if total else {
        token: 1.0 for token in query}
    phrase = _fold(text)
    # a word that names a concept says what is asked about, not which value
    asked = set().union(*(_tokens(c["name"]) for c in document.get("concepts") or []))
    hits, retired = [], []
    uses: dict[str, tuple] = {}
    for item, fields in indexed:
        if item["kind"] not in wanted:
            continue
        score, named, matched = _score(item, fields, query, weight, phrase)
        if score > 0 and "retired" in item:
            retired.append((score, item))
        elif score > 0:
            hit = _hit(item, score, matched, phrase, query - asked)
            uses[item["id"]] = item.get("use", ())
            hits.append((hit, _family(item), named))
    hits.sort(key=lambda entry: (-entry[0]["score"], SEARCH_KINDS.index(entry[0]["kind"]),
                                 uses[entry[0]["id"]], entry[0]["id"]))
    result["hits"] = _fold_families(hits, max(limit, 0))
    left_out = _left_out(document, query, phrase, items) if scope is None and owners is None else []
    if left_out:
        result["unmapped"] = left_out
    if {"attribute", "metric"} & set(wanted):
        close = like_measures(view, items, text, hits[0][0] if hits else None, semantics or {}, scope)
        if close:
            result["like_measures"] = close
    if retired:
        retired.sort(key=lambda entry: (-entry[0], entry[1]["id"]))
        result["deprecated"] = [
            {"kind": item["kind"], "id": item["id"], "name": item["name"], **item["retired"]}
            for _, item in retired[:_DEPRECATED_SHOWN]
        ]
    return result


def _hit(item: Mapping, score: float, matched: list[str], phrase: str, query: set) -> dict:
    """What the result says of one item that matched; ``query``: the words that may mean a value."""
    hit = {
        "kind": item["kind"],
        "id": item["id"],
        "name": item["name"],
        "summary": _one_line(item["summary"]),
        "score": round(score, 3),
        "matched_in": matched,
    }
    named_as = _registered_names_in(item, phrase)
    if named_as:
        hit["named_as"] = named_as
        if set(named_as) & set(item.get("unconfirmed_names") or ()):
            hit["named_as_status"] = item["unconfirmed_as"]
    values_named = _values_in(item, phrase)
    if values_named:
        hit["values_named"] = values_named[:_VALUES_SHOWN]
    values_meant = _meant_in(item, phrase, values_named)
    if values_meant:
        hit["values_meant"] = values_meant[:_VALUES_SHOWN]
    if item.get("read") and not (values_named or values_meant):
        near = _near_in(item, query)
        hit["values_read"] = {**item["read"], **({"near": near} if near else {})}
    if item.get("where"):
        hit["where"] = item["where"]
    if item["readers"]:
        hit["readers"] = item["readers"]
    return hit


def _left_out(document: Mapping, query: set, phrase: str, items: Iterable[Mapping]) -> list[dict]:
    """The profiled tables outside the catalog a text means: those whose name it spells, and
    those whose comment it is about -- it holds most of the comment's words, or one that
    nothing in the catalog is called by. A word the catalog uses itself leads to what the
    catalog holds, so sharing that alone says nothing of a table left out of it."""
    entries = (document.get("evidence") or {}).get("unmapped_tables") or []
    if not entries:
        return []
    called = set().union(*(_tokens(value) for item in items for label in _CALLED
                           for value in item["fields"].get(label) or ()))
    near = []
    for entry in entries:
        words = _tokens(entry.get("comment"))
        shared = query & words
        if (entry["table"].rpartition(".")[2].lower() in phrase
                or shared - called or len(shared) * 2 >= max(len(words), 1)):
            near.append(entry)
    return near[:_LEFT_OUT_SHOWN]


def named_objects(document: Mapping, texts: Iterable[str]) -> list[dict]:
    """The objects whose own name, synonym, term or id *is* one of ``texts``.

    Not a search: equality after NFKC, case folding and collapsing whitespace, so a reader
    can tell whether the catalog now carries a word, not what resembles it. Each object
    once, ``{kind, id, name, matched_in}``, in the order ``search`` builds its items.
    """
    return named_finder(document)(texts)


def named_finder(document: Mapping) -> Callable[[Iterable[str]], list[dict]]:
    """``named_objects`` for one document, its objects read once: for many lookups (a
    pending report checks every item) without reading the catalog again for each."""
    named = [
        (
            item,
            {
                label: {_same_text(value) for value in item["fields"].get(label) or []}
                for label in _NAMING
            },
        )
        for item in _items(CatalogView(document), {})
    ]

    def find(texts: Iterable[str]) -> list[dict]:
        wanted = {_same_text(text) for text in texts if _same_text(text)}
        found = []
        for item, names in named:
            matched = [label for label in _NAMING if names[label] & wanted]
            if matched:
                found.append(
                    {"kind": item["kind"], "id": item["id"], "name": item["name"],
                     "matched_in": matched}
                )
        return found

    return find


def _table_key(name) -> str:
    return _fold(name).replace(" ", "")


def _same_text(text) -> str:
    return " ".join(_fold(text).split())


def _fold_families(hits: list, limit: int) -> list[dict]:
    """The first ``limit`` hits by score, except that a concept's members give way.

    Once a concept's attributes, identifiers and tables hold ``_MEMBER_PLACES`` places in the
    list, its next member waits behind every concept the text names (in that concept's own
    name, synonym, term or id) that is not listed yet. A text about one thing -- or a ``--kind``
    without ``concept`` -- has no such concept waiting and keeps the order of its scores.
    """
    listed: list[dict] = []
    members: dict[str, int] = {}
    waiting = list(hits)
    while waiting and len(listed) < limit:
        pick = waiting[0]
        hit, family, _ = pick
        if hit["kind"] in _MEMBER_KINDS and members.get(family, 0) >= _MEMBER_PLACES:
            named = next((other for other in waiting if other[0]["kind"] == "concept" and other[2]), None)
            pick = named or pick
        waiting.remove(pick)
        hit, family, _ = pick
        listed.append(hit)
        if hit["kind"] in _MEMBER_KINDS:
            members[family] = members.get(family, 0) + 1
    return listed


def _family(item: Mapping) -> str:
    """The concept an attribute, identifier or table belongs to; anything else is its own."""
    return item.get("family") or item["id"]


def _score(item, fields, query: set, weight: Mapping, phrase: str) -> tuple[float, bool, list[str]]:
    """``(score, whether a name-like or id field matched, fields matched)``."""
    best: dict[str, float] = {}
    named = False
    matched = []
    for label, base in _FIELDS.items():
        hit_here = False
        for index, tokens in enumerate(fields.get(label) or []):
            common = tokens & query
            if not common:
                continue
            hit_here = True
            named = named or label in _NAMING
            factor = base
            if label == "values":
                value = item["fields"][label][index]
                # a bare number is among the stored values only when the text names it as a code
                if _written(value, phrase) or (value.isdigit() and value in item.get("stored", ())):
                    factor = _VALUE_WRITTEN
            if label in _NAME_LIKE:
                factor *= 0.5 + 0.5 * len(common) / len(tokens)
                value = _fold(item["fields"][label][index])
                if value and value in phrase:
                    factor *= 1.5  # the text spells this name out whole
            for token in common:
                best[token] = max(best.get(token, 0.0), factor * weight.get(token, 0.0))
        if hit_here:
            matched.append(label)
    return sum(best.values()), named, matched


def _settle_numbers(items: list[dict], written: list[WrittenNumber]) -> list[dict]:
    """Leave each number of the text only with the items it is a code of, and return those the
    text leaves open: ``[{number, reads_as, stored_in: [{kind, id, name}][, more]}]``.

    The items that store it and that the word beside it names have it to themselves. With none
    of those, every item that stores it does -- unless it measures, or looks like a date or an
    amount."""
    unclear = []
    for number in _unique([n.number for n in written]):
        holders = [item for item in items if number in item.get("stored", ())]
        if not holders:
            continue
        uses = [n for n in written if n.number == number]
        kept = [item for item in holders if "retired" not in item and any(
            names_column(use, [item["name"], *(item["fields"].get("term") or ())]) for use in uses)]
        verdicts = {use.verdict for use in uses}
        if not kept and "code" in verdicts:
            kept = holders
        for item in holders:
            if not any(item is other for other in kept):
                item["stored"] = [v for v in item["stored"] if v != number]
                item["fields"]["values"] = [v for v in item["fields"].get("values", ()) if v != number]
        reads_as = next((v for v in ("date", "amount") if v in verdicts), None)
        if kept or not reads_as:
            continue
        live = [item for item in holders if "retired" not in item]
        # a code set stands for the attributes it codes, which are listed when they are there
        live = [item for item in live if item["kind"] != "code_set"] or live
        if live:
            unclear.append({
                "number": number, "reads_as": reads_as,
                "stored_in": [{k: item[k] for k in ("kind", "id", "name")} for item in live[:_UNCLEAR_SHOWN]],
                **({"more": len(live) - _UNCLEAR_SHOWN} if len(live) > _UNCLEAR_SHOWN else {})})
    return unclear


def _registered_names_in(item: Mapping, phrase: str) -> list[str]:
    """The item's registered other names (terms, synonyms) written whole in the text.

    The hit shows its own name; a reader also needs to know the catalog records the asker's
    word as a name of this object, or it will judge the object by its own name alone."""
    own = _fold(item["name"])
    names = [*item["fields"].get("term", ()), *item["fields"].get("synonym", ())]
    found = _unique([name for name in names if _fold(name) and _fold(name) != own and _fold(name) in phrase])
    # A name written inside a longer one found here is that longer name, not a second one.
    return [name for name in found if not any(_fold(name) in _fold(other) and other != name for other in found)]


def _values_in(item: Mapping, phrase: str) -> list[str]:
    """The item's stored values written in the text, whole or by a part that tells them
    (``门店退单`` of ``RX_门店退单``): what to compare its column with."""
    stored = item.get("stored") or []
    found = _unique([value for value in stored if _fold(value) in phrase])
    found = [value for value in found
             if not any(_fold(value) in _fold(other) and other != value for other in found)]
    return found or _unique([value for value in stored if _written(value, phrase)])


def _meant_in(item: Mapping, phrase: str, named: list) -> list[dict]:
    """The item's read values whose meaning stands in the text, with whose word it is. A
    meaning that is only the beginning of a longer one found here is that longer one."""
    found = []
    for m in item.get("meant") or []:
        # as a reader would write it: without the aside in brackets, or one telling part
        word = fold(m["meaning"]) or _fold(m["meaning"])
        if m["value"] in named or not is_worded(word):
            continue
        if word in phrase or _written(m["meaning"], phrase):
            found.append((word, m))
    return [m for word, m in found if not any(word != other and word in other for other, _ in found)]


def _near_in(item: Mapping, query: set) -> list[dict]:
    """The item's read values, by the value or its meaning, that share the most words with
    the text; the first read first among equals."""
    meant = {}
    for m in item.get("meant") or []:
        meant.setdefault(m["value"], m)
    entries = [meant.get(value) or {"value": value} for value in item["read_values"]]
    entries += [m for m in meant.values() if m.get("piece_of")]
    shared = [(len(_tokens(f"{e['value']} {e.get('meaning') or ''}") & query), e) for e in entries]
    return [e for count, e in sorted(shared, key=lambda pair: -pair[0]) if count][:_VALUES_NEAR]


def _telling_parts(value) -> list[str]:
    """The parts that stand for the whole value: the words beside a code (``RX_门店退单``),
    or the codes of a cell -- not one of several words, which other values share."""
    if _SERIAL.fullmatch(str(value)):
        return []  # 供货商-005601: the word is what all of them are
    parts = value_parts(value)
    words = [part for part in parts if _CJK.search(part)]
    return parts if not words else words if len(words) == 1 else []


def _written(value, phrase: str) -> bool:
    """Whether the text spells the value, its words without an aside, or a part of it, each
    long enough to tell."""
    words = [_fold(value), fold(value), *map(_fold, _telling_parts(value))]
    return any(len(word) >= _TELLING and is_worded(word) and word in phrase for word in words)


def _one_line(text) -> str:
    line = next((part.strip() for part in str(text or "").splitlines() if part.strip()), "")
    return line if len(line) <= _SUMMARY_LENGTH else line[: _SUMMARY_LENGTH - 1] + "…"


# -------------------------------------------------------------------- items


def _items(view: CatalogView, semantics: Mapping, codes: Iterable[str] = ()) -> list[dict]:
    """Every object as what a text can match. ``codes``: the numbers the text writes; of the
    stored values that are bare numbers only these take part (see ``_settle_numbers``)."""
    terms: dict[str, list[str]] = {}
    for term in view.terms:
        terms.setdefault(term.get("refers_to"), []).append(term.get("term"))
    documents = {catalog_table_name(name).lower(): doc for name, doc in semantics.items()}
    items = []
    owner_of = {attribute["id"]: concept["id"] for concept in view.concepts.values()
                for attribute in concept.get("attributes") or []}
    for concept in view.concepts.values():
        tables = by_use(view, [rep["table"] for rep in view.representations_of(concept["id"])])
        concept_item = _item(
            "concept", concept, terms,
            synonym=concept.get("synonyms"),
            definition=[concept.get("definition")],
            where="、".join(tables) or "没有自己的表",
        )
        concept_item["tables"] = tables
        concept_item["concepts"] = [concept["id"]]
        items.append(concept_item)
        for attribute in concept.get("attributes") or []:
            columns = by_use(view, [
                f"{rep['table']}.{binding['column']}"
                for rep, binding in view.bindings_of(attribute["id"])
            ])
            place = f"{concept['name']}（{concept['id']}）"
            # the code sets its columns hold, by meaning and by worded value, and the worded
            # values read in columns nobody listed values for: any of them finds the column
            listed = [v for code in view.attribute_code_sets(attribute) for v in code.get("values") or []]
            meanings = [str(v.get("meaning") or "") for v in listed]
            reads = [read for column in columns for read in column_values(view, *column.rsplit(".", 1))]
            stored = _worded([v.get("value") for v in listed] + [v for read in reads for v in read["values"]], codes)
            meant = _unique_meanings([m for column in columns for m in view.binding_evidence(
                *column.rsplit(".", 1)).get("value_meanings") or []])
            attribute_item = _item(
                "attribute", attribute, terms,
                synonym=attribute.get("synonyms"),
                definition=[attribute.get("definition")],
                column=[column.rsplit(".", 1)[-1] for column in columns],
                values=_unique(meanings + stored + [m["meaning"] for m in meant]),
                where="；".join([place] + (["、".join(columns)] if columns else [])),
                family=concept["id"],
            )
            if attribute.get("synonyms") and attribute.get("status") != "confirmed":
                attribute_item["unconfirmed_names"] = attribute["synonyms"]
                attribute_item["unconfirmed_as"] = attribute.get("status")
            attribute_item["tables"] = [column.rsplit(".", 1)[0] for column in columns]
            attribute_item["concepts"] = [concept["id"]]
            attribute_item["stored"] = stored
            attribute_item["meant"] = meant
            if reads and not listed:
                values = _unique([v for read in reads for v in read["values"] if v.strip()])
                attribute_item["read"] = {"values": values[:_VALUES_SHOWN], "total": len(values),
                                          "complete": all(read["complete"] for read in reads)}
                attribute_item["read_values"] = values
            items.append(attribute_item)
    for metric in view.metrics:
        on = metric.get("on")
        # where the measure is: the metric's own column evidence, else the measure's bindings
        held = [e for e in metric.get("evidence") or [] if isinstance(e, str) and e.count(".") >= 2]
        if not held and metric.get("measure"):
            held = [f"{rep['table']}.{binding['column']}" for rep, binding in view.bindings_of(metric["measure"])]
        held = by_use(view, held)
        place = [f"{view.name(on)}（{on}）"] if on else []
        metric_item = _item(
            "metric", metric, terms,
            definition=[metric.get("definition"), metric.get("filter"),
                        (metric.get("variant_of") or {}).get("difference")],
            where="；".join(place + (["度量在：" + "、".join(held)] if held else [])) or None,
        )
        metric_item["tables"] = [column.rsplit(".", 1)[0] for column in held]
        metric_item["concepts"] = [on] if on else []
        items.append(metric_item)
    for identifier in view.identifiers.values():
        owner = identifier.get("identifies")
        columns = _unique([f"{rep['table']}.{binding['column']}" for rep, binding in view.bindings_of(identifier["id"])]
                          + [f"{s['table']}.{s['column']}" for s in identifier.get("spellings") or []
                             if s.get("table") and s.get("column")])
        columns = by_use(view, columns)
        place = [f"{view.name(owner)}（{owner}）"] if owner else []
        identifier_item = _item(
            "identifier", identifier, terms,
            column=[s.get("column") for s in identifier.get("spellings") or []],
            definition=[identifier.get("notes")],
            where="；".join(place + (["、".join(columns)] if columns else [])) or None,
            family=owner,
        )
        identifier_item["tables"] = [column.rsplit(".", 1)[0] for column in columns]
        identifier_item["concepts"] = [owner] if owner else []
        items.append(identifier_item)
    for code_set in view.code_sets.values():
        values = code_set.get("values") or []
        meanings = [str(v.get("meaning") or "") for v in values]
        # the summary pairs each stored value with its meaning: what to write in SQL
        pairs = [str(v.get("value")) if v.get("kind") == "label" and not v.get("meaning")
                 else f"{v.get('value')}={v.get('meaning') or ''}" for v in values]
        stored = _worded([v.get("value") for v in values], codes)
        columns = _unique([f"{rep['table']}.{binding['column']}" for rep, binding in code_columns(view, code_set["id"])] + [
            e for e in code_set.get("evidence") or [] if isinstance(e, str) and e.count(".") >= 2])
        columns = by_use(view, columns)
        code_item = _item(
            "code_set", code_set, terms, values=_unique(meanings + stored), summary="、".join(pairs[:6]),
            where="、".join(columns) or None,
        )
        code_item["stored"] = stored
        code_item["tables"] = [column.rsplit(".", 1)[0] for column in columns]
        code_item["concepts"] = _unique([owner_of.get(a["id"]) for a in view.attributes_coded_by(code_set["id"])
                                         if owner_of.get(a["id"])])
        items.append(code_item)
    for table, rep in sorted(view.representations.items()):
        document = documents.get(table.lower()) or {}
        summary = document.get("summary") or {}
        comment = view.rep_evidence(table).get("table_comment")
        concept_id = rep["concept"]
        items.append({
            "kind": "table",
            "tables": [table],
            "concepts": [concept_id],
            "id": table,
            "name": table,
            "summary": summary.get("what") or comment or "",
            "where": f"{view.name(concept_id)}（{concept_id}）",
            "family": concept_id,
            "fields": _clean({
                "id": [table],
                "comment": [comment],
                "concept": [view.name(concept_id)],
                "semantics": [summary.get("what"), *(summary.get("good_for") or [])],
            }),
        })
    _report_items(view, items, documents, codes)
    for item in items:
        item["readers"] = readers_shown(view, item.get("tables") or ())
        if item["kind"] == "table":
            item["use"] = use_key(view, item["id"])
        retired = _retired(view, item)
        if retired is not None:
            item["retired"] = retired
    return items


def _report_items(view: CatalogView, items: list[dict], documents: Mapping, codes: Iterable[str]) -> None:
    """A table registered as a report is found by its columns, the rows it names and the
    metrics it holds: on the table's own item, or on one of its own when no concept is
    represented by it."""
    held = {item["id"]: item for item in items if item["kind"] == "table"}
    metric_of = {metric["id"]: metric for metric in view.metrics}
    for table, report in sorted(view.reports.items()):
        rows = [value for each in report["views"] for key in ("additive_rows", "other_rows")
                for row in each[key] for value in row.get("values") or [] if value is not None]
        metrics = [metric_of[m["metric"]] for m in report["measures"] if m.get("metric") in metric_of]
        said = _clean({
            "column": list(report_columns(report).values()),
            "values": _unique(rows),
            "definition": _unique([report.get("definition"), *(m.get("name") for m in metrics)]),
        })
        if table in held:
            held[table]["fields"] |= said
            held[table]["stored"] = _worded(rows, codes)
            continue
        summary = (documents.get(table) or {}).get("summary") or {}
        items.append({
            "kind": "table", "tables": [table], "id": table, "name": table, "stored": _worded(rows, codes),
            "concepts": _unique([m["on"] for m in metrics if m.get("on")] + [
                d["concept"] for each in report["views"] for d in each["dimensions"] if d.get("concept")]),
            "summary": report.get("definition") or summary.get("what") or report.get("name") or "",
            "where": f"报表（{len(report['measures'])} 个度量列；行不能都相加，取数前看 context）",
            "family": None,
            "fields": said | _clean({
                "name": [report.get("name")], "id": [table],
                "semantics": [summary.get("what"), *(summary.get("good_for") or [])],
            }),
        })


def _retired(view: CatalogView, item: Mapping) -> Optional[dict]:
    """``{}`` or ``{"replaced_by": {id, name}}`` for a deprecated object, None for one in use."""
    kind, object_id = item["kind"], item["id"]
    if kind == "table":
        rep = view.representations.get(object_id) or view.reports[object_id]
        if "deprecated" not in (rep.get("table_status"), rep.get("status")):
            return None
        table = rep.get("replaced_by")
        return {"replaced_by": {"id": table, "name": table}} if table else {}
    holders = {
        "concept": lambda: [view.concepts[object_id]],
        "attribute": lambda: list(view.attributes[object_id]),  # the attribute, its concept
        "identifier": lambda: [view.identifiers[object_id]],
        "code_set": lambda: [view.code_sets[object_id]],
        "metric": lambda: [m for m in view.metrics if m["id"] == object_id],
    }[kind]()
    retired = [obj for obj in holders if obj.get("status") == "deprecated"]
    if not retired:
        return None
    successor = next((s for s in map(view.replacement, retired) if s), None)
    return {"replaced_by": successor} if successor else {}


def _item(
    kind: str, obj: Mapping, terms: Mapping, *, where=None, summary=None, family=None, **fields
) -> dict:
    object_id = obj["id"]
    return {
        "kind": kind,
        "id": object_id,
        "name": obj.get("name") or object_id,
        "summary": summary if summary is not None else (obj.get("definition") or ""),
        "where": where,
        "family": family,
        "fields": _clean({
            "name": [obj.get("name")],
            "term": terms.get(object_id),
            "id": [object_id.split(":", 1)[-1]],
            **fields,
        }),
    }


def _unique_meanings(meanings: list[dict]) -> list[dict]:
    """One entry a value, meaning and basis, without what only the column's own pack needs."""
    kept = {}
    for m in meanings:
        said = {k: m[k] for k in ("value", "meaning", "basis", "set", "table", "piece_of") if k in m}
        kept.setdefault((m["value"], m["meaning"], basis_text(m)), said)
    return list(kept.values())


def _worded(values: list, codes: Iterable[str] = ()) -> list[str]:
    return _unique([str(value) for value in values if is_worded(value) or str(value) in codes])


def _unique(values: list) -> list:
    return list(dict.fromkeys(values))


def _clean(fields: Mapping) -> dict:
    return {
        label: [str(value) for value in values if value]
        for label, values in fields.items()
        if values and any(values)
    }


# --------------------------------------------------------------------- text


def render_search_text(result: Mapping) -> str:
    """One line a hit (kind, name, id, summary), and one line saying where it lives; then the
    deprecated objects that match, each with what to use instead. A number that may be a code
    or not comes first: it changes what was asked."""
    return _unclear_text(result) + _hits_text(result) + like_measures_text(
        result.get("like_measures")) + "".join(
        f"已废弃，不要用：[{KIND_TEXT[gone['kind']]}] {gone['name']}"
        + ("" if gone["name"] == gone["id"] else f" {gone['id']}")
        + (f"；改用 {gone['replaced_by']['name']}" + (
            "" if gone["replaced_by"]["name"] == gone["replaced_by"]["id"] else f" {gone['replaced_by']['id']}")
           if gone.get("replaced_by") else "；目录没有登记替代者") + "\n"
        for gone in result.get("deprecated") or []
    ) + "".join(f"没进目录：{entry['table']} — {unmapped_text(entry)}\n" for entry in result.get("unmapped") or [])


def _unclear_text(result: Mapping) -> str:
    lines = []
    for entry in result.get("numbers_unclear") or []:
        like = "年份或日期" if entry["reads_as"] == "date" else "金额"
        names = "、".join(f"{at['name']} {at['id']}" for at in entry["stored_in"])
        more = f" 等，另有 {entry['more']} 个" if entry.get("more") else ""
        lines.append(f"「{entry['number']}」看着像{like}，但也是这些列里的取值：{names}{more}。"
                     f"文字没有说是哪一种，没有按取值匹配；要问提问者\n")
    return "".join(lines)


def _whose(m: Mapping) -> str:
    return basis_text(m) + (f"；一格存多个码，用 {m['piece_of']!r} 分隔" if m.get("piece_of") else "")


def _value_text(entry: Mapping) -> str:
    if entry.get("meaning") in (None, entry["value"]):
        return repr(entry["value"])
    meaning = entry["meaning"]
    meaning = meaning if len(meaning) <= _MEANING_LENGTH else meaning[: _MEANING_LENGTH - 1] + "…"
    return f"{entry['value']!r}={meaning}（{_whose(entry)}）"


def _hits_text(result: Mapping) -> str:
    if not result["hits"]:
        if result["query"].get("tables") is not None or result["query"].get("concepts") is not None:
            where = "表" if result["query"].get("concepts") is None else (
                "概念" if result["query"].get("tables") is None else "表和概念")
            return (f"限定的{where}里没有与「{result['query']['text']}」相近的目录对象。"
                    "目录只有码值集里的值和平台读过的部分取值；搜不到不等于这些表上没有这一列。\n")
        return f"没有找到与「{result['query']['text']}」相近的目录对象。\n"
    lines = []
    for number, hit in enumerate(result["hits"], 1):
        summary = f" — {hit['summary']}" if hit["summary"] else ""
        name = "" if hit["name"] == hit["id"] else f"{hit['name']} "
        lines.append(f"{number}. [{KIND_TEXT[hit['kind']]}] {name}{hit['id']}{summary}")
        if hit.get("named_as"):
            said = "、".join(f"「{word}」" for word in hit["named_as"])
            lines.append(f"   目录把{said}登记为它的叫法{unconfirmed_mark(hit.get('named_as_status'))}")
        if hit.get("values_named"):
            said = "、".join(f"「{value}」" for value in hit["values_named"])
            lines.append(f"   {said}是它的取值（在哪些列、读没读到过：catalog query value）")
        for m in hit.get("values_meant") or []:
            sure = "对应" if m["basis"] in ("dictionary", "dimension") else "可能是"
            inside = "取值里的" if m.get("piece_of") else "取值"
            lines.append(f"   「{m['meaning']}」{sure}它的{inside} {_value_text({'value': m['value']})}（{_whose(m)}）")
        read = hit.get("values_read")
        if read:
            total = f"共 {read['total']} 个" if read["complete"] else f"没有列全，读到 {read['total']} 个"
            lines.append(f"   读到过的取值（{total}）：" + "、".join(repr(v) for v in read["values"])
                         + ("…" if read["total"] > len(read["values"]) else ""))
            if read.get("near"):
                lines.append("   没有直接对应的取值，字面相近的（是不是要问提问者）：" + "、".join(map(_value_text, read["near"])))
        if hit.get("where"):
            lines.append(f"   在：{hit['where']}")
        if hit.get("readers"):
            lines.append("   平台下游任务数：" + "、".join(f"{t} {n}" for t, n in hit["readers"].items()))
    return "\n".join(lines) + "\n"
