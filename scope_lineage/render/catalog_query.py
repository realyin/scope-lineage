"""``catalog query``: one question to a built ``ontology-json/3`` document, one short answer.

Ten kinds of question, each answered from the document alone:

- ``concept``    -- by id, name, synonym or term: identity, attributes, states, tables, and
  the concept page's one-page overview (``overview``);
- ``table``      -- ``db.table`` (a catalog prefix is ignored; the bare table name when one
  catalog table has it): the concept it carries and
  what every bound column points at (another concept's attribute repeated here, with the
  column it is reached through; another instance of the same concept, with the relation),
  with the evidence merged at build time; for a dictionary table a code set's ``lookup``
  names, the code sets whose values it holds and how each is looked up;
- ``column``     -- ``db.table.column``: the attribute or identifier it holds (with the
  code sets that translate it, in order), the identifier it spells when the catalog only
  names it as a spelling, or the code sets a dictionary column serves and in what role;
- ``identifier`` -- by id, name or physical spelling: what it identifies, where it is bound;
- ``attribute``  -- by id, name or term: its concept, code values and every table column;
- ``related``    -- a concept's one-hop neighbourhood: relations, events, roles, tables,
  and the tables carrying its identifiers;
- ``carriers``   -- every table, of any concept, that binds one of a concept's identifiers
  (as ``identifier`` or ``foreign_identifier``): where the concept can be joined in;
- ``scope``      -- a kind of filter (``validity``/有效记录, ``deletion``/删除, ``dedup``/去重,
  ``partition``/分区, ``other``/其他) or a keyword: the tables whose scope lines or cited
  business rules state it, each with those lines;
- ``readers``    -- ``db.table`` of any table, in the catalog or not (a bare table name when
  one table the catalog knows has it): the catalog tables whose producing statements read
  it (the lineage evidence's ``upstream_tables``), each with its concept and the metrics
  measured on it, then the catalog tables reached from those, hop after hop, each with the
  table it reads; for a catalog table also its readers outside the catalog.
- ``value``      -- a stored value, as it is written in the data (or, when it is none, what a
  code means): the code sets listing it with the columns they code, the ``code_map`` of a
  column, the report rows it names, and the columns a platform read it in while nobody
  listed it, each column with the partitions it was looked for in. ``nearest`` lists stored
  values that contain it or look like it.

A ``table`` or ``readers`` term without a database that names no one table gets no match;
when several tables have that name the result lists them (``candidates``).

Agents often spell a term the catalog would know in another way. When the term as given
matches nothing, two exact re-spellings are tried, and the result says which one answered
(``resolved: {term, how}``): an id written without its prefix (``loan.status`` for an
``attribute``, ``customer`` for a ``concept``; ``how: "prefix"``), and, for ``attribute``,
``identifier`` and ``column``, a physical column name -- the attributes or identifiers bound
to a column of that name, or every ``db.table.column`` with it (``how: "column"``). When
still nothing matches, ``nearest`` lists up to three ids or names of that kind that look
closest; they are suggestions, never answered for.

``query_catalog`` returns ``{"query": {kind, term}, "matches": [...]}`` -- the structure
an agent reads (``--json``); ``render_query_text`` is the few lines a person reads.
Names match exactly, ignoring case and surrounding spaces; nothing is guessed.
"""

from __future__ import annotations

import difflib
from collections.abc import Mapping
from typing import Optional

from .catalog_concept_page import reading_text
from .catalog_observed import column_observed
from .catalog_overview import concept_overview
from .catalog_query_text import render_query_text
from .catalog_scopes import query_scopes, rules_citing
from .report_context import report_column, report_entry, report_only
from .catalog_values import find_values, near_values
from .catalog_view import (
    CatalogView,
    catalog_table_name,
    concept_filename,
    lookup_columns,
    realises,
    replaced,
    usage_hint,
)

__all__ = [
    "QUERY_KINDS",
    "query_catalog",
    "reader_index",
    "render_query_text",
    "resolve_table",
    "table_candidates",
]

QUERY_KINDS = (
    "concept",
    "table",
    "column",
    "identifier",
    "attribute",
    "related",
    "carriers",
    "scope",
    "readers",
    "value",
)
# The kinds whose term is a table: a bare name with several tables lists them.
TABLE_KINDS = ("table", "readers")
CONCEPTS_DIR = "concepts"


def query_catalog(document: Mapping, kind: str, term: str) -> dict:
    if kind not in QUERY_KINDS:
        raise ValueError(f"unknown query kind {kind!r}; one of {', '.join(QUERY_KINDS)}")
    view = CatalogView(document)
    answer = {
        "concept": _concept_matches,
        "table": _table_matches,
        "column": _column_matches,
        "identifier": _identifier_matches,
        "attribute": _attribute_matches,
        "related": _related_matches,
        "carriers": _carrier_matches,
        "scope": query_scopes,
        "readers": _reader_matches,
        "value": find_values,
    }[kind]
    result = {"query": {"kind": kind, "term": term}, "matches": answer(view, term)}
    if not result["matches"] and kind in TABLE_KINDS:
        candidates = table_candidates(view, term, known=kind == "readers")
        if len(candidates) > 1:
            result["candidates"] = candidates
    if not result["matches"] and not result.get("candidates"):
        _respell(view, kind, str(term or "").strip(), answer, result)
    return result


# Kinds whose term may be an id, with the prefix the id carries.
_PREFIX = {"concept": "concept:", "related": "concept:", "carriers": "concept:",
           "attribute": "attr:", "identifier": "id:"}


def _respell(view: CatalogView, kind: str, term: str, answer, result: dict) -> None:
    """When ``term`` matched nothing: an id without its prefix, then a physical column name
    (both exact), else the nearest ids or names as suggestions."""
    if not term:
        return
    prefix = _PREFIX.get(kind)
    if prefix and ":" not in term:
        matches = answer(view, prefix + term)
        if matches:
            result.update(matches=matches, resolved={"term": prefix + term, "how": "prefix"})
            return
    if kind in ("attribute", "identifier", "column"):
        matches = _by_column_name(view, kind, term, answer)
        if matches:
            result.update(matches=matches, resolved={"term": term, "how": "column"})
            return
    nearest = _nearest(view, kind, term)
    if nearest:
        result["nearest"] = nearest


def _by_column_name(view: CatalogView, kind: str, term: str, answer) -> list:
    """What a physical column name answers: the attributes or identifiers bound to columns
    of that name, or (``column``) every ``db.table.column`` with it."""
    name = term.rsplit(".", 1)[-1].strip("` ").casefold()
    keys: list[str] = []
    for rep in view.representations.values():
        for binding in rep["bindings"]:
            if binding["column"].casefold() != name:
                continue
            if kind == "column":
                key = f"{rep['table']}.{binding['column']}"
            else:
                key = binding.get("ref")
                pool = view.attributes if kind == "attribute" else view.identifiers
                if key not in pool:
                    continue
            if key and key not in keys:
                keys.append(key)
    found, seen = [], set()
    for key in keys:
        for match in answer(view, key):
            ident = match.get("id") or (match.get("table"), match.get("column"))
            if str(ident) not in seen:
                seen.add(str(ident))
                found.append(match)
    return found


def _nearest(view: CatalogView, kind: str, term: str) -> list[dict]:
    """Up to three ids or names of ``kind`` that look closest to ``term`` (values: five)."""
    if kind == "value":
        return near_values(view, term)
    if kind in ("concept", "related", "carriers"):
        pool = [(c["id"], c["name"]) for c in view.concepts.values()]
    elif kind == "attribute":
        pool = [(a["id"], a["name"]) for a, _ in view.attributes.values()]
    elif kind == "identifier":
        pool = [(i["id"], i.get("name") or i["id"]) for i in view.identifiers.values()]
    elif kind in TABLE_KINDS:
        pool = [(r["table"], r["table"]) for r in view.representations.values()]
    elif kind == "column":
        pool = [(f"{r['table']}.{b['column']}", f"{r['table']}.{b['column']}")
                for r in view.representations.values() for b in r["bindings"]]
    else:
        return []
    keys: dict[str, tuple[str, str]] = {}
    for ident, name in pool:
        keys.setdefault(ident.casefold(), (ident, name))
        keys.setdefault(ident.split(":", 1)[-1].casefold(), (ident, name))
        keys.setdefault(str(name).casefold(), (ident, name))
    picked: list[dict] = []
    for key in difflib.get_close_matches(term.casefold(), list(keys), n=6, cutoff=0.6):
        ident, name = keys[key]
        if all(item["id"] != ident for item in picked):
            picked.append({"id": ident, "name": name})
    return picked[:3]


# ------------------------------------------------------------ table names


def _bare(term) -> Optional[str]:
    """The table name a term without a database spells (lower case), else None."""
    name = catalog_table_name(str(term or "").strip())
    return name if name and "." not in name else None


def _known_tables(view: CatalogView) -> list[str]:
    """Every table the catalog names: its tables, and the tables its lineage evidence says
    they read (lower case, ``db.table``)."""
    known = {rep["table"].lower() for rep in view.representations.values()}
    known |= set(reader_index(view))
    return sorted(known)


def table_candidates(view: CatalogView, term, *, known: bool = False) -> list[str]:
    """The tables a bare name could be: catalog tables with that name, and with ``known``
    also the tables outside the catalog its lineage evidence names."""
    bare = _bare(term)
    if bare is None:
        return []
    names = _known_tables(view) if known else [*view.representations, *view.reports]
    return sorted({name for name in names if name.rpartition(".")[2].lower() == bare})


def resolve_table(view: CatalogView, term) -> Optional[dict]:
    """A catalog table's representation by ``db.table`` (``view.representation``), or by its
    bare name when exactly one catalog table has it."""
    rep = view.representation(term)
    if rep is not None:
        return rep
    found = [name for name in table_candidates(view, term) if view.representation(name)]
    return view.representation(found[0]) if len(found) == 1 else None


def reader_index(view: CatalogView) -> dict[str, list[str]]:
    """``{table read (db.table, lower case): [catalog tables whose producing statements read
    it]}``, from each catalog table's ``upstream_tables`` in the lineage evidence."""
    index: dict[str, list[str]] = {}
    for rep in view.representations.values():
        for name in view.rep_evidence(rep["table"]).get("upstream_tables") or []:
            readers = index.setdefault(catalog_table_name(name).lower(), [])
            if rep["table"] not in readers:
                readers.append(rep["table"])
    return {key: sorted(value) for key, value in index.items()}


def _fold(text) -> str:
    return str(text).strip().casefold()


def _ref(view: CatalogView, object_id: str) -> dict:
    return {"id": object_id, "name": view.name(object_id)}


def _first_level(candidates: list, term: str, levels) -> list[tuple[dict, str]]:
    """The candidates the first matching level finds, each with that level's name.

    An id is always answered. A word an object in use and a deprecated one share is the one in
    use, at whatever level it is found; deprecated objects answer when nothing else does."""
    key = _fold(term)
    retired: list[tuple[dict, str]] = []
    for matched_by, values in levels:
        found = [(c, matched_by) for c in candidates if key in {_fold(v) for v in values(c)}]
        live = found if matched_by == "id" else _in_use(found)
        if live:
            return live
        retired = retired or found
    return retired


def _in_use(found: list) -> list:
    return [entry for entry in found if entry[0].get("status") != "deprecated"]


def _or_term(found: list, by_term: list) -> list[tuple[dict, str]]:
    """``found``, unless it is only deprecated objects and a registered term names one in use."""
    if found and (found[0][1] == "id" or _in_use(found)):
        return found
    termed = [(obj, "term") for obj in by_term]
    return _in_use(termed) or found or termed


def _by_term(view: CatalogView, term: str, index: Mapping) -> list:
    refs = [t["refers_to"] for t in view.terms if _fold(t["term"]) == _fold(term)]
    return [index[ref] for ref in dict.fromkeys(refs) if ref in index]


# ---------------------------------------------------------------- concept


def find_concepts(view: CatalogView, term: str) -> list[tuple[dict, str]]:
    levels = (
        ("id", lambda c: [c["id"]]),
        ("name", lambda c: [c["name"]]),
        ("synonym", lambda c: c["synonyms"]),
    )
    found = _first_level(list(view.concepts.values()), term, levels)
    return _or_term(found, _by_term(view, term, view.concepts))


def find_metrics(view: CatalogView, term: str) -> list[tuple[dict, str]]:
    """The metrics a term names: by id, then name, then a term that refers to one."""
    levels = (("id", lambda m: [m["id"]]), ("name", lambda m: [m.get("name") or ""]))
    found = _first_level(view.metrics, term, levels)
    by_id = {m["id"]: m for m in view.metrics}
    return _or_term(found, _by_term(view, term, by_id))


def _concept_matches(view: CatalogView, term: str) -> list[dict]:
    return [_concept_answer(view, c, matched_by) for c, matched_by in find_concepts(view, term)]


def _concept_answer(view: CatalogView, concept: dict, matched_by: str) -> dict:
    primary = concept.get("primary_identifier")
    states = (concept.get("states") or {}).get("values") or []
    answer = {
        "id": concept["id"],
        "matched_by": matched_by,
        "name": concept["name"],
        "kind": concept["kind"],
        "definition": concept.get("definition"),
        "domain": _ref(view, concept["domain"]),
        "status": concept["status"],
        "source": concept["source"],
        "synonyms": list(concept["synonyms"]),
        "identifiers": [
            {"id": i["id"], "name": i["name"], "primary": i["id"] == primary}
            for i in view.identifiers_of(concept["id"])
        ],
        "attributes": [
            {"id": a["id"], "name": a["name"], "category": a["category"]}
            for a in concept.get("attributes") or []
        ],
        "states": [state["name"] for state in states],
        "tables": _tables(view, concept["id"]),
        "page": f"{CONCEPTS_DIR}/{concept_filename(concept['id'])}",
        "overview": concept_overview(view, concept["id"]),
    }
    return {**answer, **replaced(view, concept)}



def _tables(view: CatalogView, concept_id: str) -> list[dict]:
    return [{"table": r["table"], "kind": r["kind"]} for r in view.representations_of(concept_id)]


# ------------------------------------------------------------ table/column


def _table_matches(view: CatalogView, term: str) -> list[dict]:
    rep = resolve_table(view, term)
    held = view.code_sets_in(rep["table"] if rep else term)
    sources = [_code_set_source(code_set) for code_set in held]
    if rep is None:
        named = view.report(term) or next(iter(
            view.reports[name] for name in table_candidates(view, term) if name in view.reports), None)
        if named is not None and len(table_candidates(view, term)) <= 1:
            answer = {**report_only(named), "status": named["status"], **report_entry(view, named["table"])}
            evidence = view.rep_evidence(named["table"])
            return [{**answer, **({"evidence": evidence} if evidence else {}),
                     **({"code_sets": sources} if sources else {})}]
        # A dictionary table: it holds code values, not a concept.
        return [{"table": held[0]["lookup"]["table"], "code_sets": sources}] if held else []
    keys = (
        "kind",
        "grain",
        "time",
        "refresh",
        "scope",
        "table_status",
        "replaced_by",
        "status",
        "notes",
    )
    answer = {"table": rep["table"], "concept": _ref(view, rep["concept"])}
    answer.update({key: rep[key] for key in keys if key in rep})
    hint = usage_hint(rep)
    if hint:
        answer["usage"] = hint
    answer.update(report_entry(view, rep["table"]))
    answer["columns"] = [_column(view, rep, binding) for binding in rep["bindings"]]
    answer["constraints"] = rules_citing(view, rep["table"])
    evidence = view.rep_evidence(rep["table"])
    if evidence:
        answer["evidence"] = evidence
    if sources:
        answer["code_sets"] = sources
    grain = view.observed.get("grain", rep["table"]) if view.observed else None
    if grain:
        answer["observed"] = {"grain": grain}
    return [answer]


def _attribute_code_set(code_set: dict) -> dict:
    """One code set of an attribute: its values, and how to look them up when a table
    holds them."""
    answer = {"id": code_set["id"], "values": code_set["values"]}
    if code_set.get("lookup"):
        answer.update(_code_set_source(code_set, with_table=True))
    return answer


def _code_set_source(code_set: dict, with_table: bool = False) -> dict:
    """A code set and, when it has one, how its values are looked up (the lookup's keys;
    ``table`` only where the answer is not already about that table)."""
    lookup = dict(code_set.get("lookup") or {})
    if not with_table:
        lookup.pop("table", None)
    return {"id": code_set["id"], "name": code_set["name"], **lookup}


def _value_keys(code_set: dict, binding: dict) -> dict:
    """For a column storing keys: ``keys``, each listed value's key with its code and
    meaning, so the answer translates what the column stores."""
    if "key" not in (binding.get("holds") or []):
        return {}
    keys = [
        {"key": value["key"], "value": value["value"], "meaning": value["meaning"]}
        for value in code_set.get("values") or []
        if value.get("key") not in (None, "")
    ]
    return {"keys": keys} if keys else {}


def _column(view: CatalogView, rep: dict, binding: dict) -> dict:
    """One bound column: what it binds to (with the attribute's ``type`` for a column bound
    to an attribute), its code map, derivation and evidence."""
    answer = {"column": binding["column"], "to": binding["to"]}
    if binding.get("ref"):
        answer.update(ref=binding["ref"], ref_name=view.name(binding["ref"]))
        if binding["ref"] in view.attributes and view.attributes[binding["ref"]][0].get("type"):
            answer["type"] = view.attributes[binding["ref"]][0]["type"]
    if binding["to"] == "foreign_attribute":
        answer.update(via=binding["via"], concept=_owner(view, binding["ref"]))
        if view.other_instance_concept(rep, binding):
            answer["other_instance"] = True
    if binding.get("self_reference"):
        owner = _owner(view, binding["ref"]) or {}
        answer["self_reference"] = True
        answer["self_relations"] = [
            {"id": r["id"], "name": r["name"]}
            for r in view.self_relations_of(owner.get("id"))
            if realises(binding, r["id"])
        ]
    if "code_map" in binding:
        answer["code_map"] = binding["code_map"]
    if binding.get("code_sets"):
        answer["code_sets"] = [
            {**_code_set_source(code_set, with_table=True), **_value_keys(code_set, binding)}
            for code_set in view.translating(binding)
        ]
    answer.update({key: binding[key] for key in ("code_sets_by", "holds", "lang") if key in binding})
    if "derivation" in binding:
        answer["derivation"] = binding["derivation"]
    evidence = view.binding_evidence(rep["table"], binding["column"])
    if evidence:
        answer["evidence"] = evidence
    observed = column_observed(view, rep["table"], binding["column"])
    if observed is not None:
        answer["observed"] = observed
    return answer


def _owner(view: CatalogView, ref: str) -> dict | None:
    """The concept an attribute belongs to, or the one an identifier identifies."""
    if ref in view.attributes:
        return _ref(view, view.attributes[ref][1]["id"])
    if ref in view.identifiers:
        return _ref(view, view.identifiers[ref]["identifies"])
    return None


def _column_matches(view: CatalogView, term: str) -> list[dict]:
    table_part, _, column = str(term).strip().rpartition(".")
    rep = view.representation(table_part)
    table = rep["table"] if rep else catalog_table_name(table_part).lower()
    bound = [b for b in (rep or {}).get("bindings") or [] if _same(b["column"], column)]
    reported = report_column(view, table, column)
    if bound:
        return [{**_bound_column(view, rep, binding), **({"report": reported} if reported else {})}
                for binding in bound]
    if reported:
        return [{"table": table, "column": reported["column"], "report": reported}]
    served = [
        {**_code_set_source(code_set), "role": role}
        for code_set in view.code_sets_in(table_part)
        for name, role in lookup_columns(code_set["lookup"])
        if _same(name, column)
    ]
    if served:
        return [{"table": table, "column": column, "code_sets": served}]
    return [
        {"table": table, "column": column, "spelling_of": _ref(view, identifier["id"])}
        for identifier in view.identifiers.values()
        if any(_spells(s, table, column) for s in identifier["spellings"])
    ]


def _bound_column(view: CatalogView, rep: dict, binding: dict) -> dict:
    answer = {"table": rep["table"], **_column(view, rep, binding)}
    owner = _owner(view, binding.get("ref") or "")
    if owner:
        answer["concept"] = owner
    return answer


def _spells(spelling: Mapping, table: str, column: str) -> bool:
    return _same(spelling["column"], column) and (
        spelling.get("table") is None or _same(spelling["table"], table)
    )


def _same(left, right) -> bool:
    """Hive names ignore case."""
    return str(left).lower() == str(right).lower()


# ------------------------------------------------------------- identifier


def _identifier_matches(view: CatalogView, term: str) -> list[dict]:
    levels = (("id", lambda i: [i["id"]]), ("name", lambda i: [i["name"]]))
    found = _first_level(list(view.identifiers.values()), term, levels)
    if not found:
        table_part, _, column = str(term).strip().rpartition(".")
        table = catalog_table_name(table_part) if table_part else None
        found = [
            (identifier, "spelling")
            for identifier in view.identifiers.values()
            if any(_spelled_as(s, table, column) for s in identifier["spellings"])
        ]
    return [_identifier_answer(view, identifier, how) for identifier, how in found]


def _spelled_as(spelling: Mapping, table, column: str) -> bool:
    if not _same(spelling["column"], column):
        return False
    return table is None or spelling.get("table") is None or _same(spelling["table"], table)


def _identifier_answer(view: CatalogView, identifier: dict, matched_by: str) -> dict:
    keys = ("scope", "arises_when", "spellings", "maps_to", "format", "status", "notes")
    answer = {
        "id": identifier["id"],
        "matched_by": matched_by,
        "name": identifier["name"],
        "identifies": _ref(view, identifier["identifies"]),
    }
    answer.update({key: identifier[key] for key in keys if key in identifier})
    answer["bound_columns"] = [
        {"table": rep["table"], "column": binding["column"], "to": binding["to"]}
        for rep, binding in view.bindings_of(identifier["id"])
    ]
    return answer


# -------------------------------------------------------------- attribute


def _attribute_matches(view: CatalogView, term: str) -> list[dict]:
    attributes = [attribute for attribute, _ in view.attributes.values()]
    levels = (("id", lambda a: [a["id"]]), ("name", lambda a: [a["name"]]))
    found = _first_level(attributes, term, levels)
    index = {key: attribute for key, (attribute, _) in view.attributes.items()}
    found = _or_term(found, _by_term(view, term, index))
    return [_attribute_answer(view, attribute, how) for attribute, how in found]


def _attribute_answer(view: CatalogView, attribute: dict, matched_by: str) -> dict:
    keys = ("definition", "category", "type", "unit", "free_text", "derivation", "status", "notes")
    answer = {
        "id": attribute["id"],
        "matched_by": matched_by,
        "name": attribute["name"],
        "concept": _ref(view, view.attributes[attribute["id"]][1]["id"]),
    }
    answer.update({key: attribute[key] for key in keys if key in attribute})
    answer.update(replaced(view, attribute))
    code_sets = view.attribute_code_sets(attribute)
    if attribute.get("code_set"):
        # Its own code set: ``code_set``, one object (none when the id names no set).
        if code_sets:
            answer["code_set"] = _attribute_code_set(code_sets[0])
    elif code_sets:
        # None of its own: the code sets its columns name (rule R1), each with its name.
        answer["code_sets"] = [
            {"id": s["id"], "name": s["name"], **_attribute_code_set(s)} for s in code_sets
        ]
    answer["columns"] = [
        {"table": rep["table"], **_column(view, rep, binding)}
        for rep, binding in view.bindings_of(attribute["id"])
    ]
    return answer


# ---------------------------------------------------------------- related


def _related_matches(view: CatalogView, term: str) -> list[dict]:
    return [_neighbourhood(view, concept) for concept, _ in find_concepts(view, term)]


def _neighbourhood(view: CatalogView, concept: dict) -> dict:
    concept_id = concept["id"]
    relations = view.relations_of(concept_id)
    answer = {
        "concept": _ref(view, concept_id),
        "relations": [
            _relation(view, concept_id, r) for r in relations if r["kind"] != "participation"
        ],
        "events": [
            _participation(view, r, r["from"])
            for r in relations
            if r["kind"] == "participation" and r["to"] == concept_id
        ],
        "roles": [
            {"id": role["id"], "name": role["name"], "condition": role["condition"]}
            for role in view.roles_played_by(concept_id)
        ],
        "tables": _tables(view, concept_id),
        "carriers": _carriers(view, concept_id),
    }
    if concept["kind"] == "event":
        answer["participants"] = [
            _participation(view, r, r["to"])
            for r in relations
            if r["kind"] == "participation" and r["from"] == concept_id
        ]
    if concept.get("player"):
        answer["player"] = _ref(view, concept["player"])
    return answer


def _carrier_matches(view: CatalogView, term: str) -> list[dict]:
    return [_carrier_answer(view, concept) for concept, _ in find_concepts(view, term)]


def _carrier_answer(view: CatalogView, concept: dict) -> dict:
    answer = {
        "concept": _ref(view, concept["id"]),
        "identifiers": [_ref(view, i["id"]) for i in view.identifiers_of(concept["id"])],
        "tables": _carriers(view, concept["id"]),
    }
    if concept.get("player"):
        answer["player"] = _ref(view, concept["player"])
    return answer


def _carriers(view: CatalogView, concept_id: str) -> list[dict]:
    return [
        {
            "table": rep["table"],
            "concept": _ref(view, rep["concept"]),
            "columns": [_carrier_column(view, binding) for binding in bindings],
        }
        for rep, bindings in view.carriers_of(concept_id)
    ]


def _carrier_column(view: CatalogView, binding: dict) -> dict:
    column = {
        "column": binding["column"],
        "identifier": _ref(view, binding["ref"]),
        "to": binding["to"],
    }
    if binding.get("self_reference"):
        column["self_reference"] = True
    return column


def _relation(view: CatalogView, concept_id: str, relation: dict) -> dict:
    other = relation["to"] if relation["from"] == concept_id else relation["from"]
    joins = view.relation_joins(relation["id"])
    return {
        "id": relation["id"],
        "kind": relation["kind"],
        "reading": reading_text(view, concept_id, relation),
        "other": _ref(view, other),
        "cardinality": relation["cardinality"],
        "joins": joins["count"] if joins else None,
        **_backing(view, relation),
    }


def _participation(view: CatalogView, relation: dict, other: str) -> dict:
    joins = view.relation_joins(relation["id"])
    key = "event" if other == relation["from"] else "concept"
    return {
        key: _ref(view, other),
        "role_name": relation["name"],
        "tables": len(view.representations_of(other)),
        "joins": joins["count"] if joins else None,
        **_backing(view, relation),
    }


def _backing(view: CatalogView, relation: dict) -> dict:
    """JOINs inside producing tasks (only when there are some), and what the catalog itself
    says about where the relation lives, JOINs or not."""
    source = view.relation_source_joins(relation["id"])
    return {
        **({"source_joins": source["count"]} if source else {}),
        "carried_together": view.carried_together(relation),
        "evidence": list(relation.get("evidence") or []),
    }


# ---------------------------------------------------------------- readers


def _reader_matches(view: CatalogView, term: str) -> list[dict]:
    index = reader_index(view)
    name = catalog_table_name(str(term).strip()).lower()
    rep = view.representation(name)
    if rep is None and name not in index:
        found = table_candidates(view, term, known=True)
        if len(found) != 1:
            return []
        name = found[0]
        rep = view.representation(name)
    table = rep["table"] if rep else name
    answer: dict = {"table": table, "in_catalog": rep is not None}
    if not view.lineage_checked():
        answer.update(lineage=False, readers=[], further=[])
        return [answer]
    direct = index.get(table.lower(), [])
    answer["readers"] = [_reader(view, reader) for reader in direct]
    answer["further"] = _further(view, index, table, direct)
    if rep is not None:
        outside = [
            other for other in view.rep_evidence(table).get("downstream_tables") or []
            if view.representation(other) is None
        ]
        if outside:
            answer["outside_catalog"] = outside
    return [answer]


def _reader(view: CatalogView, table: str, via: Optional[str] = None) -> dict:
    """A catalog table reading the asked one: its concept and the metrics whose measure is
    bound to one of its columns (and, further down, the table it reads)."""
    rep = view.representation(table)
    entry: dict = {"table": table, "concept": _ref(view, rep["concept"])}
    if via:
        entry["via"] = via
    entry["metrics"] = [
        {"id": metric["id"], "name": metric.get("name") or metric["id"]}
        for metric in sorted(view.metrics, key=lambda m: m["id"])
        if metric.get("measure")
        and any(bound["table"] == table for bound, _ in view.bindings_of(metric["measure"]))
    ]
    return entry


def _further(view: CatalogView, index: Mapping, table: str, direct: list) -> list[dict]:
    """The catalog tables reading the direct readers, hop after hop, each with the first
    table found that it reads."""
    seen = {table, *direct}
    found: list[dict] = []
    todo = list(direct)
    while todo:
        current = todo.pop(0)
        for reader in index.get(current.lower(), []):
            if reader not in seen:
                seen.add(reader)
                found.append(_reader(view, reader, via=current))
                todo.append(reader)
    return found
