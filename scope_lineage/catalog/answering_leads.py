"""``answering_leads``: what the materials already say about names, look-alikes and repeated numbers.

Three optional fields help answer a question whose definition nobody settled: an attribute's
``synonyms`` and ``contrasts`` and a binding's ``repeats_over``. Their content is the
drafter's to write; this is the reading list (``catalog digest --leads``, ``catalog-leads/1``),
taken from a catalog that already has its attributes and bindings:

- ``names``: an attribute whose columns are described in other words than its name, each
  wording with where it is written (a column comment, else the opening words of the meaning in
  the table's semantics);
- ``alike``: measures of one name that no ``contrasts`` tells apart, with what each says;
- ``repeats``: measures of a table whose rows are told apart by several columns (technical and
  partition columns aside: those tell snapshots apart, not rows within one), with the facts
  that bear on whether one number stands on several rows: the JOINs the value is brought in
  through (``joined_in``), a source table of a coarser grain the value is taken from, and what
  the table's semantics says of repetition.

Every lead names its source and none draws a conclusion: a different comment may be a mistake,
two measures of one name may be one measure, and a coarser source may have been split over the
rows. A field somebody filled in is not listed again. Nothing here changes the digest.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Optional

from .digest import bare_table
from .index import folded_name, grain_of
from .model import Catalog

__all__ = ["LEADS_FORMAT", "answering_leads", "column_comments_of", "render_leads_markdown"]

LEADS_FORMAT = "catalog-leads/1"
# What a document's text has to mention to be quoted as saying a number repeats.
_REPEATS = re.compile(r"重复(计|累|入|相加)|(相加|求和|累加|汇总)[^。；]{0,12}(重复|翻倍)|同一(笔|个)(数|值|金额)|(?<!未)展开|拆成多行"
                      r"|double.?count|explode", re.IGNORECASE)
_TEXT, _PLACES = 160, 6


def answering_leads(
    digest: Mapping, documents: Iterable[Mapping], catalog: Catalog, comments: Optional[Mapping] = None
) -> dict:
    """The leads of the digest's tables. ``documents`` are the table semantics it was made
    from, ``comments`` is ``{db.table: {column: comment}}`` (``column_comments_of``)."""
    tables = {entry["table"]: entry for entry in digest["tables"]}
    by_table = {bare_table(document.get("table")): document for document in documents}
    bound = _bound(catalog)
    attributes = {attribute["id"]: (concept, attribute) for _file, concept in catalog.records("concepts")
                  for attribute in concept.get("attributes") or []}
    return {
        "doc_format": LEADS_FORMAT,
        "names": _names(attributes, bound, tables, by_table, comments or {}),
        "alike": _alike(attributes, bound, tables),
        "repeats": _repeats(catalog, attributes, tables, by_table),
    }


def column_comments_of(tables: Mapping) -> dict:
    """``{db.table: {column: comment}}`` from a ``tables-json/1`` document, names lower case."""
    found: dict = {}
    for card in tables.get("tables") or []:
        said = {str(c["name"]).lower(): str(c["comment"]).strip() for c in card.get("columns") or []
                if c.get("name") and str(c.get("comment") or "").strip()}
        if said:
            found.setdefault(bare_table(card.get("table")), {}).update(said)
    return found


def _bound(catalog: Catalog) -> dict[str, list[tuple[str, str]]]:
    """``{attribute id: [(db.table, column)]}`` in catalog order."""
    found: dict[str, list[tuple[str, str]]] = {}
    for _file, representation in catalog.records("mapping"):
        for binding in representation.get("bindings") or []:
            if binding.get("to") in ("attribute", "foreign_attribute") and binding.get("ref"):
                found.setdefault(binding["ref"], []).append((bare_table(representation["table"]), binding["column"]))
    return found


# ------------------------------------------------------------------- names


def _names(attributes, bound, tables, by_table, comments) -> list[dict]:
    found = []
    for attribute_id, (_concept, attribute) in attributes.items():
        if attribute.get("synonyms"):
            continue
        wordings: dict[str, dict] = {}
        for table, column in bound.get(attribute_id, []):
            if table not in tables:
                continue
            text, source = _wording(by_table.get(table) or {}, comments.get(table) or {}, column)
            key = _same(text)
            if key and key != _same(attribute["name"]):
                entry = wordings.setdefault(key, {"text": text, "from": source, "columns": []})
                entry["columns"].append(f"{table}.{column}")
        if wordings:
            found.append({"attribute": attribute_id, "name": attribute["name"], "written_as": list(wordings.values())})
    return found


def _same(name: str) -> str:
    """Two wordings that differ in blanks alone are one."""
    return "".join(folded_name(name).split())


def _wording(document: Mapping, comments: Mapping, column: str) -> tuple[str, str]:
    comment = comments.get(column.lower())
    if comment:
        return comment, "column comment"
    meaning = str(_semantics_of(document, column).get("meaning") or "")
    return re.split(r"[：:。；;（(，,]", meaning, maxsplit=1)[0].strip(), "table semantics"


def _semantics_of(document: Mapping, column: str) -> Mapping:
    return next((c for c in document.get("columns") or [] if str(c.get("column", "")).lower() == column.lower()), {})


# ------------------------------------------------------------------- alike


def _alike(attributes, bound, tables) -> list[dict]:
    groups: dict[str, list[str]] = {}
    for attribute_id, (_concept, attribute) in attributes.items():
        if attribute.get("category") == "measure":
            groups.setdefault(folded_name(attribute["name"]), []).append(attribute_id)
    apart = {frozenset((attribute_id, contrast["with"])) for attribute_id, (_c, attribute) in attributes.items()
             for contrast in attribute.get("contrasts") or []}
    found = []
    for ids in groups.values():
        open_pairs = [pair for i, one in enumerate(ids) for pair in [(one, other) for other in ids[i + 1:]]
                      if frozenset(pair) not in apart]
        if not open_pairs or not any(table in tables for one in ids for table, _column in bound.get(one, [])):
            continue
        found.append({
            "name": attributes[ids[0]][1]["name"],
            "attributes": [_told(one, *attributes[one], bound.get(one, [])) for one in ids],
            **({"not_told_apart": [list(pair) for pair in open_pairs]} if len(ids) > 2 else {}),
        })
    return found


def _told(attribute_id: str, concept: Mapping, attribute: Mapping, places: list) -> dict:
    return {"id": attribute_id, "concept": concept["name"],
            **{key: attribute[key] for key in ("definition", "derivation", "unit", "additivity") if attribute.get(key)},
            "columns": [f"{table}.{column}" for table, column in places]}


# ----------------------------------------------------------------- repeats


def _repeats(catalog: Catalog, attributes, tables, by_table) -> list[dict]:
    aside = {bare_table(rep["table"]): {b["column"].lower() for b in rep.get("bindings") or []
                                        if b.get("to") == "technical" or b.get("time_role") == "partition"}
             for _file, rep in catalog.records("mapping")}
    grains = {name: [c for c in map(str.lower, map(str, (entry.get("grain") or {}).get("columns") or []))
                     if c not in aside.get(name, ())]
              for name, entry in tables.items()}
    found = []
    for _file, representation in catalog.records("mapping"):
        table = bare_table(representation["table"])
        entry = tables.get(table)
        if entry is None:
            continue
        grain, source = grains[table], "table semantics"
        if not grain:
            columns, whole = grain_of(representation)
            grain, source = (sorted(columns - aside[table]) if whole else []), "catalog"
        if len(grain) < 2:
            continue
        measures = [b for b in representation.get("bindings") or [] if "repeats_over" not in b
                    and b.get("to") in ("attribute", "foreign_attribute") and b.get("ref") in attributes
                    and attributes[b["ref"]][1].get("category") == "measure"]
        if not measures:
            continue
        listed = {c["column"].lower(): c for c in entry.get("measure_columns") or []}
        document = by_table.get(table) or {}
        item: dict = {"table": table, "grain": grain, "grain_from": source, "columns": [], "nothing_said_of": []}
        for binding in measures:
            facts = _facts(binding["column"], listed.get(binding["column"].lower()) or {}, document, grain, grains)
            if facts:
                item["columns"].append({"column": binding["column"], "attribute": binding["ref"], **facts})
            else:
                item["nothing_said_of"].append(binding["column"])
        said = [{"from": f"rule {rule['id']}", "text": rule["text"]} for rule in entry.get("rules") or []
                if rule.get("kind") != "join" and _REPEATS.search(rule.get("text") or "")]
        said += [{"from": "watch", "text": w["text"]} for w in entry.get("watch") or []
                 if _REPEATS.search(w.get("text") or "")]
        found.append({**item, **({"table_says": said} if said else {})})
    return found


def _facts(column: str, listed: Mapping, document: Mapping, grain: list, grains: Mapping) -> dict:
    """What the materials say of one measure column; empty when they say nothing."""
    facts: dict = {}
    hops = [hop for hop in listed.get("joined_in") or [] if not set(grain) <= {str(k).lower() for k in hop.get("keys") or []}]
    if hops:
        facts["joined_in"] = hops
    sources = [str(s) for s in _semantics_of(document, column).get("source_columns") or []]
    if len(sources) == 1:  # one source column: taken as it stands, or folded from finer rows
        table = bare_table(sources[0].rsplit(".", 1)[0])
        if 0 < len(grains.get(table) or []) < len(grain):
            facts["coarser_source"] = {"column": sources[0], "grain": grains[table]}
    said = [{"from": key, "text": listed[key]} for key in ("derivation", "watch")
            if _REPEATS.search(str(listed.get(key) or ""))]
    if said:
        facts["says"] = said
    return facts


# ---------------------------------------------------------------- markdown


def render_leads_markdown(leads: Mapping) -> str:
    lines = [
        "# Leads for synonyms, contrasts and repeats_over", "",
        "Facts read from the materials, each with its source. None is a conclusion: write a field only when the",
        "materials support it, mark it drafted, and leave it out otherwise.", "",
        f"## Other wordings of an attribute ({len(leads['names'])})", "",
    ]
    for item in leads["names"]:
        lines.append(f"- {item['name']} (`{item['attribute']}`)")
        lines += [f"  - {_cut(w['text'])} [{w['from']}: {_places(w['columns'])}]" for w in item["written_as"]]
    lines += ["", f"## Measures of one name, not told apart ({len(leads['alike'])})", ""]
    for group in leads["alike"]:
        lines.append(f"- {group['name']}")
        for one in group["attributes"]:
            lines.append(f"  - `{one['id']}` of {one['concept']}: {_cut(one.get('definition') or 'no definition')}")
            facts = [f"{key}: {_cut(one[key])}" for key in ("derivation", "unit", "additivity") if one.get(key)]
            lines.append("    " + "; ".join([*facts, f"on {_places(one['columns'])}"]))
        if group.get("not_told_apart"):
            lines.append("  - not told apart: " + "; ".join(" / ".join(f"`{i}`" for i in pair)
                                                           for pair in group["not_told_apart"]))
    lines += ["", f"## Measures on tables with several grain columns ({len(leads['repeats'])})", ""]
    for item in leads["repeats"]:
        lines.append(f"### {item['table']}")
        lines.append(f"- grain: {', '.join(item['grain'])} [{item['grain_from']}]")
        for column in item["columns"]:
            lines.append(f"- {column['column']} (`{column['attribute']}`)")
            lines += [f"  - joined in through {hop.get('rule')} on {', '.join(hop.get('keys') or []) or 'unknown keys'} "
                      f"(fan-out {hop.get('fan_out')}) [lineage]" for hop in column.get("joined_in") or []]
            if column.get("coarser_source"):
                source = column["coarser_source"]
                lines.append(f"  - read from {source['column']}, whose table has one row per "
                             f"{', '.join(source['grain'])} [table semantics]")
            lines += [f"  - {_cut(said['text'])} [table semantics, {said['from']}]" for said in column.get("says") or []]
        lines += [f"- the table: {_cut(said['text'])} [table semantics, {said['from']}]"
                  for said in item.get("table_says") or []]
        if item["nothing_said_of"]:
            lines.append(f"- no fact found for: {', '.join(item['nothing_said_of'])}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def _cut(text: object) -> str:
    flat = " ".join(str(text).split())
    return flat if len(flat) <= _TEXT else f"{flat[:_TEXT]}…"


def _places(columns: list) -> str:
    more = f" and {len(columns) - _PLACES} more" if len(columns) > _PLACES else ""
    return ", ".join(columns[:_PLACES]) + more
