"""``answering_leads``: what the materials already say about names, look-alikes and repeated numbers.

Three optional fields help answer a question whose definition nobody settled: an attribute's
``synonyms`` and ``contrasts`` and a binding's ``repeats_over``. Their content is the
drafter's to write; this is the reading list (``catalog digest --leads``, ``catalog-leads/1``),
taken from a catalog that already has its attributes and bindings:

- ``names``: an attribute whose columns are described in other words than its name, each
  wording with where it is written (a column comment, else the opening words of the meaning in
  the table's semantics) and the other attributes already called that (``names_also``); one that
  says no more than the name (blanks, punctuation, 的, a bracketed remark) is left out;
- ``alike``: measures of one name that no ``contrasts`` tells apart, with what each says, what
  one row of its tables is, and the columns the platform found no number in (``without_number``:
  0 or empty on every row it read, with the partition it read);
- ``repeats``: measures of a table whose rows are told apart by several columns (technical and
  partition columns aside: those tell snapshots apart, not rows within one), with the facts
  that bear on whether one number stands on several rows: the JOINs the value is brought in
  through (``joined_in``), a source table of a coarser grain the value is taken from, and what
  the table's semantics says of repetition. Columns the semantics names no source for (often a
  constant) and values nobody adds up (``non_additive``) are listed apart. Beside them: whether
  anything shows what makes a row (``rows_proven``, with the platform's measurement of the key,
  ``measured``), the catalog's grain where it lacks a column of the semantics'
  (``repeats_over`` may name only the catalog's), and the tables of a coarser grain the
  same measures stand on (``coarser_tables``). A table of one grain column is listed only when
  the platform counted rows sharing it: its grain misses a column.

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
from .row_evidence import key_repeats, rows_proven, why_unproven

__all__ = ["LEADS_FORMAT", "answering_leads", "column_comments_of", "columns_without_a_number", "render_leads_markdown"]

LEADS_FORMAT = "catalog-leads/1"
# What a document's text has to mention to be quoted as saying a number repeats.
_REPEATS = re.compile(r"重复(计|累|入|相加)|(相加|求和|累加|汇总)[^。；]{0,12}(重复|翻倍)|同一(笔|个)(数|值|金额)|(?<!未)展开|拆成多行"
                      r"|double.?count|explode", re.IGNORECASE)
# A bracketed remark, and what two writings of one name differ in without saying anything else.
_REMARK = re.compile(r"[（(][^（()）]*[)）]")
_FILLER = re.compile(r"[\s的、，,。.·\-—_/／:：;；\"'“”]+")
_TEXT, _PLACES, _ALSO = 160, 6, 3


def answering_leads(
    digest: Mapping, documents: Iterable[Mapping], catalog: Catalog, comments: Optional[Mapping] = None,
    measured: Optional[Mapping] = None, without_number: Optional[Mapping] = None,
) -> dict:
    """The leads of the digest's tables. ``documents`` are the table semantics it was made
    from, ``comments`` is ``{db.table: {column: comment}}`` (``column_comments_of``), ``measured``
    what the platform measured of each table's key (``{db.table: key_uniqueness}``),
    ``without_number`` the columns it found no number in (``columns_without_a_number``)."""
    tables = {entry["table"]: entry for entry in digest["tables"]}
    by_table = {bare_table(document.get("table")): document for document in documents}
    bound = _bound(catalog)
    attributes = {attribute["id"]: (concept, attribute) for _file, concept in catalog.records("concepts")
                  for attribute in concept.get("attributes") or []}
    return {
        "doc_format": LEADS_FORMAT,
        "names": _names(attributes, bound, tables, by_table, comments or {}),
        "alike": _alike(attributes, bound, tables, without_number or {}),
        "repeats": _repeats(catalog, attributes, tables, by_table, measured or {}, bound),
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


def columns_without_a_number(profiles: Mapping) -> dict:
    """``{db.table: {column: {held, partition}}}``: the columns that hold 0 or nothing on every
    row the platform read. A column it did not measure, or an empty partition, is not in it."""
    found: dict = {}
    for name, profile in profiles.items():
        probe = profile.get("probe") or {}
        rows = probe.get("rows") or 0
        partition = ", ".join(f"{k}={v}" for k, v in (probe.get("partitions") or {}).items())
        for column in profile.get("columns") or []:
            empty = (column.get("null_rows") or 0) + (column.get("empty_rows") or 0)
            if rows and empty >= rows:
                held = "always empty"
            elif rows and _zero(column.get("min")) and _zero(column.get("max")):
                held = "only 0 or empty" if empty else "only 0"
            else:
                continue
            found.setdefault(bare_table(name), {})[str(column["column"]).lower()] = {
                "held": held, **({"partition": partition} if partition else {})}
    return found


def _zero(value: object) -> bool:
    try:
        return float(str(value)) == 0
    except ValueError:
        return False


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
    called: dict[str, list[str]] = {}
    for attribute_id, (_concept, attribute) in attributes.items():
        for name in [attribute["name"], *(attribute.get("synonyms") or [])]:
            called.setdefault(_same(name), []).append(attribute_id)
    for attribute_id, (concept, attribute) in attributes.items():
        if attribute.get("synonyms"):
            continue
        wordings: dict[str, dict] = {}
        for table, column in bound.get(attribute_id, []):
            if table not in tables:
                continue
            texts, source = _wordings(by_table.get(table) or {}, comments.get(table) or {}, column)
            for text in texts:
                key = _same(_REMARK.sub("", text)) or _same(text)
                if not key or key == _same(attribute["name"]):
                    continue
                entry = wordings.setdefault(key, {"text": text, "from": source, "columns": []})
                entry["columns"].append(f"{table}.{column}")
        for key, entry in wordings.items():
            also = [{"id": other, "same_concept": attributes[other][0]["id"] == concept["id"]}
                    for other in dict.fromkeys(called.get(key) or []) if other != attribute_id]
            if also:
                entry["names_also"] = sorted(also, key=lambda one: not one["same_concept"])
        if wordings:
            found.append({"attribute": attribute_id, "name": attribute["name"], "written_as": list(wordings.values())})
    return found


def _same(name: str) -> str:
    """Two wordings that differ in blanks, punctuation or a 的 alone are one."""
    return _FILLER.sub("", folded_name(name)).replace("日期时间", "时间")


def _wordings(document: Mapping, comments: Mapping, column: str) -> tuple[list[str], str]:
    """What one column is called, ``A / B`` being two names, and where that is written."""
    text, source = comments.get(column.lower()), "column comment"
    if not text:
        meaning = _REMARK.sub("", str(_semantics_of(document, column).get("meaning") or ""))
        text, source = re.split(r"[：:。；;（(，,]", meaning, maxsplit=1)[0], "table semantics"
    return [part.strip() for part in re.split(r"\s[/／]\s", text) if part.strip()], source


def _semantics_of(document: Mapping, column: str) -> Mapping:
    return next((c for c in document.get("columns") or [] if str(c.get("column", "")).lower() == column.lower()), {})


# ------------------------------------------------------------------- alike


def _alike(attributes, bound, tables, without_number) -> list[dict]:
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
            "attributes": [_told(one, *attributes[one], bound.get(one, []), tables, without_number) for one in ids],
            **({"not_told_apart": [list(pair) for pair in open_pairs]} if len(ids) > 2 else {}),
        })
    return found


def _told(attribute_id: str, concept: Mapping, attribute: Mapping, places: list, tables: Mapping,
          without_number: Mapping) -> dict:
    grains = {table: list((tables[table].get("grain") or {}).get("columns") or [])
              for table, _column in places if table in tables}
    rows = [{"table": table, "one_row_per": grain} for table, grain in grains.items() if grain]
    bare = [{"column": f"{table}.{column}", **without_number[table][column.lower()]} for table, column in places
            if column.lower() in without_number.get(table, {})]
    return {"id": attribute_id, "concept": concept["name"],
            **{key: attribute[key] for key in ("definition", "derivation", "unit", "additivity") if attribute.get(key)},
            "columns": [f"{table}.{column}" for table, column in places], **({"rows": rows} if rows else {}),
            **({"without_number": bare} if bare else {})}


# ----------------------------------------------------------------- repeats


def _repeats(catalog: Catalog, attributes, tables, by_table, measured, bound) -> list[dict]:
    aside = {bare_table(rep["table"]): {b["column"].lower() for b in rep.get("bindings") or []
                                        if b.get("to") == "technical" or b.get("time_role") == "partition"}
             for _file, rep in catalog.records("mapping")}
    grains = {name: [c for c in map(str.lower, map(str, (entry.get("grain") or {}).get("columns") or []))
                     if c not in aside.get(name, ())]
              for name, entry in tables.items()}
    meant = {bare_table(rep["table"]): {b["column"].lower(): b.get("ref") or b["column"].lower()
                                         for b in rep.get("bindings") or []} for _file, rep in catalog.records("mapping")}
    rows = {name: frozenset(meant.get(name, {}).get(c, c) for c in grain) for name, grain in grains.items()}
    found = []
    for _file, representation in catalog.records("mapping"):
        table = bare_table(representation["table"])
        entry, key = tables.get(table), measured.get(table)
        if entry is None:
            continue
        grain, source = grains[table], "table semantics"
        columns, whole = grain_of(representation)
        written = sorted(columns - aside[table]) if whole else []
        if not grain:
            grain, source = written, "catalog"
        if not grain or (len(grain) < 2 and not key_repeats(key)):
            continue
        measures = [b for b in representation.get("bindings") or [] if "repeats_over" not in b
                    and b.get("to") in ("attribute", "foreign_attribute") and b.get("ref") in attributes
                    and attributes[b["ref"]][1].get("category") == "measure"]
        if not measures:
            continue
        listed = {c["column"].lower(): c for c in entry.get("measure_columns") or []}
        document = by_table.get(table) or {}
        said_unique = str((entry.get("grain") or {}).get("unique") or "unknown")
        doubt = "" if rows_proven(representation, key) else why_unproven(representation, key)
        if not doubt and said_unique == "no" and (key or {}).get("status") != "unique":
            doubt = "the table semantics says rows share the whole grain"
        item: dict = {"table": table, "grain": grain, "grain_from": source,
                      **({"catalog_grain": written} if written and not set(grain) <= set(written) else {}),
                      "grain_unique": said_unique,
                      **({"measured": {k: key[k] for k in ("columns", "status", "duplicate_groups") if k in key}}
                         if key else {}),
                      "rows_proven": not doubt, **({"why_unproven": doubt} if doubt else {}),
                      "columns": [], "no_source_column": [], "not_added_up": [], "nothing_said_of": []}
        for binding in measures:
            facts = _facts(binding["column"], listed.get(binding["column"].lower()) or {}, document, grain, grains)
            if facts:
                item["columns"].append({"column": binding["column"], "attribute": binding["ref"], **facts})
            elif (said := _semantics_of(document, binding["column"])) and not said.get("source_columns"):
                item["no_source_column"].append(binding["column"])
            elif attributes[binding["ref"]][1].get("additivity") == "non_additive":
                item["not_added_up"].append(binding["column"])
            else:
                item["nothing_said_of"].append(binding["column"])
        said = [{"from": f"rule {rule['id']}", "text": rule["text"]} for rule in entry.get("rules") or []
                if rule.get("kind") != "join" and _REPEATS.search(rule.get("text") or "")]
        said += [{"from": "watch", "text": w["text"]} for w in entry.get("watch") or []
                 if _REPEATS.search(w.get("text") or "")]
        coarser: dict[str, list[str]] = {}
        for binding in measures:
            for other in dict.fromkeys(place for place, _column in bound.get(binding["ref"], [])):
                if rows.get(other) and rows[other] < rows[table]:
                    coarser.setdefault(other, []).append(binding["column"])
        beside = [{"table": other, "grain": grains[other], "columns": held} for other, held in coarser.items()]
        found.append({**item, **({"coarser_tables": beside} if beside else {}), **({"table_says": said} if said else {})})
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
        lines += [f"  - {_cut(w['text'])} [{w['from']}: {_places(w['columns'])}]{_also(w)}" for w in item["written_as"]]
    lines += ["", f"## Measures of one name, not told apart ({len(leads['alike'])})", ""]
    for group in leads["alike"]:
        lines.append(f"- {group['name']}")
        for one in group["attributes"]:
            lines.append(f"  - `{one['id']}` of {one['concept']}: {_cut(one.get('definition') or 'no definition')}")
            facts = [f"{key}: {_cut(one[key])}" for key in ("derivation", "unit", "additivity") if one.get(key)]
            lines.append("    " + "; ".join([*facts, f"on {_places(one['columns'])}"]))
            rows = [f"{row['table']} has one row per {', '.join(row['one_row_per'])}" for row in one.get("rows") or []]
            lines += [f"    {'; '.join(rows[:_ALSO])}" + (f"; and {len(rows) - _ALSO} more" if len(rows) > _ALSO else "")
                      ] if rows else []
            if one.get("without_number"):
                bare = [f"{b['column']} ({', '.join(filter(None, (b['held'], b.get('partition'))))})"
                        for b in one["without_number"]]
                lines.append(f"    the platform found no number on {len(bare)} of {len(one['columns'])} column(s): "
                             + ", ".join(bare))
        if group.get("not_told_apart"):
            lines.append("  - not told apart: " + "; ".join(" / ".join(f"`{i}`" for i in pair)
                                                           for pair in group["not_told_apart"]))
    lines += ["", f"## Measures on tables with several grain columns ({len(leads['repeats'])})", ""]
    for item in leads["repeats"]:
        lines.append(f"### {item['table']}")
        lines.append(f"- grain: {', '.join(item['grain'])} [{item['grain_from']}], unique: {item['grain_unique']}")
        if item.get("catalog_grain"):
            lines.append(f"- the catalog's grain: {', '.join(item['catalog_grain'])}; repeats_over may only name these")
        if not item["rows_proven"]:
            lines.append(f"- {item['why_unproven']}: write no empty list here, it reads as leave to add the rows up")
        elif item.get("measured", {}).get("status") == "unique":
            lines.append("- the platform measured the grain unique")
        if len(item["grain"]) == 1:
            lines.append("- the grain misses a column: nothing to write here until the catalog's grain names what tells "
                         "these rows apart; the contrasts of these measures still can be")
        for column in item["columns"]:
            lines.append(f"- {column['column']} (`{column['attribute']}`)")
            lines += [f"  - joined in through {hop.get('rule')} on {', '.join(hop.get('keys') or []) or 'unknown keys'} "
                      f"(fan-out {hop.get('fan_out')}) [lineage]" for hop in column.get("joined_in") or []]
            if column.get("coarser_source"):
                source = column["coarser_source"]
                lines.append(f"  - read from {source['column']}, whose table has one row per "
                             f"{', '.join(source['grain'])} [table semantics]")
            lines += [f"  - {_cut(said['text'])} [table semantics, {said['from']}]" for said in column.get("says") or []]
        lines += [f"- also on {one['table']}, one row per {', '.join(one['grain'])} (does this table repeat that number, or "
                  f"split it?): {', '.join(one['columns'])}" for one in item.get("coarser_tables") or []]
        lines += [f"- the table: {_cut(said['text'])} [table semantics, {said['from']}]"
                  for said in item.get("table_says") or []]
        if item["no_source_column"]:
            lines.append(f"- no source column named (often a constant, see the derivation): {', '.join(item['no_source_column'])}")
        if item["not_added_up"]:
            lines.append(f"- no fact found for, and never added up (non_additive): {', '.join(item['not_added_up'])}")
        if item["nothing_said_of"]:
            lines.append(f"- no fact found for: {', '.join(item['nothing_said_of'])}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def _also(wording: Mapping) -> str:
    """Whose name a wording already is: the attributes of the same concept first."""
    told = [f"`{one['id']}` of {'the same' if one['same_concept'] else 'another'} concept"
            for one in wording.get("names_also") or []]
    more = f" and {len(told) - _ALSO} more" if len(told) > _ALSO else ""
    return f" -- already names {', '.join(told[:_ALSO])}{more}" if told else ""


def _cut(text: object) -> str:
    flat = " ".join(str(text).split())
    return flat if len(flat) <= _TEXT else f"{flat[:_TEXT]}…"


def _places(columns: list) -> str:
    more = f" and {len(columns) - _PLACES} more" if len(columns) > _PLACES else ""
    return ", ".join(columns[:_PLACES]) + more
