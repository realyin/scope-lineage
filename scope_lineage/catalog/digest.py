"""``digest_tables``: table-semantics documents condensed into catalog-drafting material.

A drafter deciding which concepts, identifiers and attributes a catalog needs reads the
same few facts of every table: what one row is, its grain and time semantics, which
columns identify it or another object, which carry states, times and amounts, which
tables it is built from, and what is still open. The digest (``catalog-digest/1``) is
those facts and nothing else, one entry per table in table order. Given a catalog it
also says what the catalog does not cover yet: tables with no representation (nor a report), and
columns of represented tables with no binding. A table a code set's ``lookup`` names is
a code-set source, not a gap: a dictionary table holds code values, not a concept. Given
the lookup facts ``render.value_lookups`` read from a lineage corpus (``--lineage``), a
column also says which joined inputs its value is read through; without them the digest
is byte for byte what it was. A question somebody answered (``semantic confirm``) is not
open any more, but its answer is a fact the drafter has no other way to read: it rides
along as ``answered_questions`` (``{id, text, answer}`` and, when recorded, who answered
and when). A table with no answered question has no such key. Only answers written into
the documents count: one a browsing page still holds in its record file is not read here.

What a drafter needs to write constraints and derivations rides along from the document
itself: each table's ``rules`` (``{id, kind, text}``), and each listed column's
``derivation``, ``null_meaning`` and ``watch`` when the document has them. A constraint
names the rule it carries as ``<db.table>#<rule id>``. Given the physical column types of
the corpus's table cards (``--tables``), a column also says its ``type``.

The documents are read as plain JSON (legal ``table-semantics/1`` documents, checked by
the caller); this package imports nothing from the table-semantics package.

``dimension_references`` lists the dimension tables that columns of two tables or more name in
their texts (:mod:`.dimension_references`); a digest with none has no such key. A rule the
document's scope cites is ``in_scope`` in ``digest.json``, so that a reason "the scope says it"
can be checked.
"""

from __future__ import annotations

from typing import Optional

from .dimension_references import dimension_references, reference_lines
from .model import Catalog

DIGEST_FORMAT = "catalog-digest/1"

# ``keyed_by`` of a read whose join key is the table's own row identifier.
ROW_IDENTIFIER = "row_identifier"

# Column categories the digest lists with their meanings; ``technical`` by name only.
_LISTED = {
    "identifier": "identifier_columns",
    "foreign_identifier": "foreign_identifier_columns",
    "state": "state_columns",
    "time": "time_columns",
    "measure": "measure_columns",
    "descriptive": "descriptive_columns",
}


def bare_table(name: object) -> str:
    """``db.table`` in lower case: a leading catalog and identifier quotes dropped."""
    parts = [part.strip("`") for part in str(name or "").strip().split(".") if part]
    return ".".join(parts[-2:]).lower()


def digest_tables(
    documents: list[dict],
    catalog: Optional[Catalog] = None,
    lookups: Optional[dict] = None,
    column_types: Optional[dict] = None,
    column_texts: Optional[dict] = None,
) -> dict:
    """The digest of ``documents`` in table order; with ``catalog``, what it does not cover.

    ``lookups`` is what ``render.value_lookups.column_lookups`` read from a lineage corpus
    (``{"tables": {db.table: {column: facts}}}``): each listed column of a table it names
    gains those facts, tagged with the catalog's matching code set when a catalog is given;
    a measure column also gains ``joined_in`` (the JOINs its value is brought in through,
    with their left keys as this table's columns and their fan-out status), compared with
    nothing here. Without it the digest is exactly what it was.

    ``column_types`` is ``{db.table: {column: physical type}}`` (both keys lower case), as
    ``column_types_of`` reads it from table cards: each listed column it names gains ``type``.

    ``column_texts`` is ``{db.table: {column: [text, ...]}}`` (both keys lower case): what the
    metadata says of a column beside the document's ``meaning``; read only for the dimension
    tables it names.
    """
    facts = (lookups or {}).get("tables") or {}
    types = column_types or {}
    code_sets = _code_set_lookups(catalog) if catalog is not None and facts else []
    pairs = sorted(
        (
            (
                _table(document, facts, code_sets, types),
                [column["column"] for column in document["columns"]],
            )
            for document in documents
        ),
        key=lambda pair: pair[0]["table"],
    )
    digest: dict = {"doc_format": DIGEST_FORMAT, "tables": [entry for entry, _ in pairs]}
    named = dimension_references(_column_words(documents, column_texts or {}))
    if named:
        digest["dimension_references"] = named
    if catalog is not None:
        digest["catalog"] = _catalog_gaps(catalog, pairs)
    return digest


def _column_words(documents: list[dict], texts: dict):
    for document in documents:
        table = bare_table(document["table"])
        said = texts.get(table) or {}
        for column in document["columns"]:
            name = column["column"].lower()
            yield table, name, column["category"], [column["meaning"], *said.get(name, ())]


def column_types_of(tables: dict) -> dict:
    """``{db.table: {column: type}}`` from a ``tables-json/1`` document; unknown types left out."""
    found: dict = {}
    for card in tables.get("tables") or []:
        if not isinstance(card, dict):
            continue
        known = {
            str(column.get("name")).lower(): column["type"]
            for column in card.get("columns") or []
            if isinstance(column, dict) and column.get("name") and column.get("type")
        }
        if known:
            found.setdefault(bare_table(card.get("table")), {}).update(known)
    return found


def _inner_snapshot(refresh: dict) -> dict:
    """The column telling apart copies inside one partition, as a representation takes it."""
    said = refresh.get("inner_snapshot")
    return {"inner_snapshot": {"column": said["column"], "copies": said["copies"]}} if said else {}


def _table(document: dict, facts: dict, code_sets: list[dict], types: dict) -> dict:
    summary = document["summary"]
    row, refresh = summary["row"], summary["refresh"]
    concept = document.get("concept") or {}
    entry: dict = {
        "table": bare_table(document["table"]),
        # A table the corpus only reads (`kind: "source"`): no rules, no upstream.
        **({"kind": "source"} if document.get("kind") == "source" else {}),
        "what": summary["what"],
        "concept": concept.get("concept"),
        "representation_kind": concept.get("representation_kind"),
        "row": row["text"],
        "grain": {
            "columns": row["grain_columns"],
            "source": row["grain_source"],
            "unique": row["unique"],
            # what a platform query counted; with source ``observed``, ``unique`` speaks of
            # its partitions only
            **({"observed": row["observed"]} if row.get("observed") else {}),
        },
        "time": {
            "kind": refresh["time"],
            "cycle": refresh["cycle"],
            "how_to_read": refresh["how_to_read"],
        },
        **_inner_snapshot(refresh),
        "scope": [scope["text"] for scope in summary["scope"]],
    }
    columns = document["columns"]
    read = {name.lower(): value for name, value in (facts.get(entry["table"]) or {}).items()}
    typed = types.get(entry["table"]) or {}
    for category, key in _LISTED.items():
        entry[key] = [
            _column(
                column, read.get(column["column"].lower()), code_sets,
                typed.get(column["column"].lower()),
            )
            for column in columns
            if column["category"] == category
        ]
    if read:
        _mark_row_reads(entry)
    entry["technical_columns"] = [c["column"] for c in columns if c["category"] == "technical"]
    entry["columns"] = len(columns)
    entry["related"] = {
        "upstream": [{"table": up["table"], "role": up["role"]} for up in summary["upstream"]],
        "downstream": sorted({down["table"] for down in summary["downstream"] if down.get("table")}),
    }
    if document.get("observed_inputs"):
        entry["observed_inputs"] = [dict(item) for item in document["observed_inputs"]]
    cited = {ref for scope in summary["scope"] for ref in scope.get("rule_refs") or []}
    entry["rules"] = [
        {"id": rule["id"], "kind": rule["kind"], "text": rule["text"],
         **({"in_scope": True} if rule["id"] in cited else {})}
        for rule in document.get("rules") or []
    ]
    entry["watch"] = [{"kind": watch["kind"], "text": watch["text"]} for watch in summary["watch"]]
    entry["open_questions"] = [
        {"id": question["id"], "text": question["text"]}
        for question in summary["questions"]
        if question["status"] == "open"
    ]
    answered = [
        _answered(question)
        for question in summary["questions"]
        if question["status"] == "answered" and question.get("answer")
    ]
    if answered:
        entry["answered_questions"] = answered
    return entry


def _answered(question: dict) -> dict:
    """An answered question with its answer, and who gave it and when if recorded."""
    result = {"id": question["id"], "text": question["text"], "answer": question["answer"]}
    for key in ("answered_by", "answered_on"):
        if question.get(key):
            result[key] = question[key]
    return result


def _answered_line(question: dict) -> str:
    by = ", ".join(question[key] for key in ("answered_by", "answered_on") if key in question)
    return f"- Answered {question['id']}: {question['text']} -> {question['answer']}" + (
        f" ({by})" if by else ""
    )


def _mark_row_reads(entry: dict) -> None:
    """``keyed_by: "row_identifier"`` on a read keyed by this table's own row identifier.

    A join key that is one of the table's grain columns, or a column the document calls an
    identifier, picks rows describing the same record (an attribute row of this entity, a
    participant of this call), not a code's translation. The mark goes on the ``key_of``
    entry of that column and on the same read (rule and table) in each column reading it.
    """
    identifiers = {str(name).lower() for name in entry["grain"]["columns"]}
    identifiers |= {column["column"].lower() for column in entry["identifier_columns"]}
    columns = {column["column"].lower(): column for key in _LISTED.values() for column in entry[key]}
    for name, column in columns.items():
        if name not in identifiers:
            continue
        for read in column.get("key_of") or []:
            read["keyed_by"] = ROW_IDENTIFIER
            for reader in read["read_by"]:
                for other in (columns.get(str(reader).lower()) or {}).get("lookups") or []:
                    if (other["rule"], other["table"]) == (read["rule"], read["table"]):
                        other["keyed_by"] = ROW_IDENTIFIER


def _column(
    column: dict,
    facts: Optional[dict] = None,
    code_sets: Optional[list] = None,
    physical_type: Optional[str] = None,
) -> dict:
    result = {"column": column["column"], "meaning": column["meaning"]}
    if physical_type:
        result["type"] = physical_type
    if column.get("unit"):
        result["unit"] = column["unit"]
    if column.get("code_values"):
        result["code_values"] = [_code_value(value) for value in column["code_values"]]
    for key in ("derivation", "null_meaning", "watch"):
        if str(column.get(key) or "").strip():
            result[key] = column[key]
    if column.get("observed_values"):
        result["observed_values"] = column["observed_values"]
    if facts:
        result.update(_lookup_facts(facts, code_sets or []))
        if column["category"] == "measure" and facts.get("joined_in"):
            result["joined_in"] = [dict(hop) for hop in facts["joined_in"]]
    return result


def _lookup_facts(facts: dict, code_sets: list[dict]) -> dict:
    """A column's lookup facts, each read tagged with the code set it matches, if any."""
    result: dict = {}
    for key in ("lookups_by", "lookups", "fallback", "other_sources", "key_of", "key_of_order"):
        if key not in facts:
            continue
        value = facts[key]
        if key in ("lookups", "key_of"):
            value = [_tagged(dict(read), code_sets) for read in value]
        result[key] = value
    return result


def _tagged(read: dict, code_sets: list[dict]) -> dict:
    """``code_set`` when a code set's lookup has this table and exactly this filter, and the
    read's join columns (``key``, when the lineage names them) include its code column;
    ``reads_as`` when the column read is that code set's meaning or key column.

    A read that matches the table and filter but joins on other columns -- a stored
    meaning looked up back to its code -- is not that code set's translation: it gets
    ``code_set_mismatch`` (the code set and the code column it looks up by) instead."""
    where = {str(column).lower(): str(value) for column, value in read["where"].items()}
    for code_set in code_sets:
        if code_set["table"] != read["table"] or code_set["filter"] != where:
            continue
        keys = {str(column).lower() for column in read.get("key") or []}
        if keys and code_set["code_column"] and code_set["code_column"] not in keys:
            read["code_set_mismatch"] = {
                "code_set": code_set["id"], "code_column": code_set["code_column"],
            }
            break
        read["code_set"] = code_set["id"]
        reads = str(read.get("reads") or "").lower()
        if reads and reads in code_set["meaning"]:
            read["reads_as"] = "meaning"
        elif reads and reads == code_set["key"]:
            read["reads_as"] = "key"
        break
    return read


def _code_set_lookups(catalog: Catalog) -> list[dict]:
    """Every code set with a filtered ``lookup``, in id order, in comparable form."""
    found = []
    for _file, code_set in catalog.records("code_sets"):
        lookup = code_set.get("lookup")
        if not isinstance(lookup, dict) or not lookup.get("table") or not lookup.get("filter"):
            continue
        found.append({
            "id": str(code_set.get("id")),
            "table": bare_table(lookup["table"]),
            "filter": {str(k).lower(): str(v) for k, v in (lookup.get("filter") or {}).items()},
            "meaning": {
                str(column.get("column")).lower()
                for column in lookup.get("meaning_columns") or []
                if isinstance(column, dict)
            },
            "key": str(lookup.get("key_column") or "").lower() or None,
            "code_column": str(lookup.get("code_column") or "").lower() or None,
        })
    return sorted(found, key=lambda item: item["id"])


def _code_value(value: dict) -> dict:
    result = {"value": value["value"], "meaning": value["meaning"]}
    if value.get("unconfirmed"):
        result["unconfirmed"] = True
    return result


def _catalog_gaps(catalog: Catalog, tables: list[tuple[dict, list[str]]]) -> dict:
    """What the catalog lacks for these tables; each table entry gains its own ``catalog``."""
    representations: dict[str, dict] = {}
    for _file, representation in catalog.records("mapping"):
        representations.setdefault(bare_table(representation.get("table")), representation)
    reported = {bare_table(report.get("table")) for _file, report in catalog.records("reports")}
    lookups = _lookup_tables(catalog)
    missing, unbound, sources = [], {}, {}
    for entry, columns in tables:
        representation = representations.get(entry["table"])
        code_sets = lookups.get(entry["table"])
        if code_sets:
            sources[entry["table"]] = code_sets
        if representation is None:
            entry["catalog"] = {"represented": False}
            if code_sets:
                entry["catalog"]["code_sets"] = code_sets
            if entry["table"] in reported:
                entry["catalog"]["report"] = True
            elif not code_sets:
                missing.append(entry["table"])
            continue
        bound = {
            str(binding.get("column")).lower()
            for binding in representation.get("bindings") or []
            if isinstance(binding, dict)
        }
        loose = [column for column in columns if column.lower() not in bound]
        entry["catalog"] = {
            "represented": True,
            "concept": representation.get("concept"),
            "kind": representation.get("kind"),
            "unbound_columns": loose,
        }
        if code_sets:
            entry["catalog"]["code_sets"] = code_sets
        if loose:
            unbound[entry["table"]] = loose
    return {
        "name": catalog.name,
        "tables_without_representation": missing,
        "columns_without_binding": unbound,
        "code_set_sources": sources,
    }


def _lookup_tables(catalog: Catalog) -> dict[str, list[str]]:
    """``db.table -> the ids of the code sets whose values it holds``, ids sorted."""
    found: dict[str, list[str]] = {}
    for _file, code_set in catalog.records("code_sets"):
        lookup = code_set.get("lookup")
        if isinstance(lookup, dict) and lookup.get("table"):
            found.setdefault(bare_table(lookup["table"]), []).append(str(code_set.get("id")))
    return {table: sorted(ids) for table, ids in found.items()}


# ------------------------------------------------------------------ markdown


def render_digest_markdown(digest: dict) -> str:
    lines = [
        "# Catalog digest",
        "",
        f"{len(digest['tables'])} table(s), condensed from their table-semantics documents "
        "as material for drafting concepts, identifiers, attributes and representations.",
        "",
    ]
    if "catalog" in digest:
        lines += _catalog_section(digest["catalog"])
    if "dimension_references" in digest:
        lines += reference_lines(digest["dimension_references"])
    for entry in digest["tables"]:
        lines += _table_section(entry)
    return "\n".join(lines).rstrip() + "\n"


def _catalog_section(gaps: dict) -> list[str]:
    lines = [f"## Catalog coverage ({gaps['name']})", ""]
    missing = gaps["tables_without_representation"]
    lines.append(f"- Tables without a representation ({len(missing)}): "
                 + (", ".join(missing) if missing else "none"))
    unbound = gaps["columns_without_binding"]
    lines.append(f"- Represented tables with unbound columns ({len(unbound)}):"
                 + ("" if unbound else " none"))
    lines += [f"  - {table}: {', '.join(columns)}" for table, columns in unbound.items()]
    sources = gaps["code_set_sources"]
    if sources:
        lines.append(f"- Code-set sources ({len(sources)}):")
        lines += [f"  - {table}: {', '.join(ids)}" for table, ids in sources.items()]
    return lines + [""]


def _table_section(entry: dict) -> list[str]:
    grain, time = entry["grain"], entry["time"]
    concept = entry["concept"] or "(no concept)"
    kind = f" / {entry['representation_kind']}" if entry["representation_kind"] else ""
    lines = [
        f"## {entry['table']}",
        "",
        *(["- Source table: no task in this corpus was parsed writing it; no rules, no upstream"]
          if entry.get("kind") == "source" else []),
        f"- What: {entry['what']}",
        f"- Concept: {concept}{kind}",
        f"- Row: {entry['row']}",
        f"- Grain: {', '.join(grain['columns']) or '(none)'} ({_grain_text(grain)})",
        *_grain_observed(grain),
        f"- Time: {time['kind']}, {time['cycle']} -- {time['how_to_read']}",
    ]
    if entry.get("inner_snapshot"):
        said = entry["inner_snapshot"]
        lines.append(
            f"- Inner snapshot (copy into the representation): column {said['column']}, copies {said['copies']}")
    lines += [f"- Scope: {text}" for text in entry["scope"]]
    labels = (
        ("identifier_columns", "Identifiers"),
        ("foreign_identifier_columns", "Foreign identifiers"),
        ("state_columns", "States"),
        ("time_columns", "Times"),
        ("measure_columns", "Measures"),
        ("descriptive_columns", "Descriptive"),
    )
    for key, label in labels:
        if entry[key]:
            lines.append(f"- {label}: " + "; ".join(_column_text(c) for c in entry[key]))
    if entry["technical_columns"]:
        lines.append(f"- Technical: {', '.join(entry['technical_columns'])}")
    lines += _lookup_lines(entry)
    lines.append(f"- Columns: {entry['columns']}")
    upstream = [f"{up['table']} ({up['role']})" for up in entry["related"]["upstream"]]
    if upstream:
        lines.append(f"- Built from: {', '.join(upstream)}")
    if entry["related"]["downstream"]:
        lines.append(f"- Read by: {', '.join(entry['related']['downstream'])}")
    lines += [f"- Observed input: {item['table']} {_observed_text(item, item['columns'])}"
              for item in entry.get("observed_inputs") or []]
    lines += [f"- Rule {rule['id']} ({rule['kind']}): {rule['text']}" for rule in entry["rules"]]
    lines += [f"- Watch ({watch['kind']}): {watch['text']}" for watch in entry["watch"]]
    lines += [f"- Open {q['id']}: {q['text']}" for q in entry["open_questions"]]
    lines += [_answered_line(q) for q in entry.get("answered_questions", [])]
    if "catalog" in entry:
        lines.append(f"- Catalog: {_coverage_text(entry['catalog'])}")
    return lines + [""]


def _column_text(column: dict) -> str:
    typed = f" <{column['type']}>" if column.get("type") else ""
    text = f"{column['column']}{typed} {column['meaning']}"
    if column.get("unit"):
        text += f" [{column['unit']}]"
    if column.get("code_values"):
        values = ", ".join(
            f"{value['value']}={value['meaning']}" + ("?" if value.get("unconfirmed") else "")
            for value in column["code_values"]
        )
        text += f" ({values})"
    if column.get("observed_values"):
        text += f" [{_observed_values_text(column['observed_values'])}]"
    return text


def _grain_text(grain: dict) -> str:
    """``source, unique: x``; an observed grain is said as the observation it is, never as
    unique outright."""
    observed = grain.get("observed")
    if grain["source"] == "observed" and observed:
        return f"{_observed_text(observed, observed['grain_columns'])} -- not a definition"
    return f"{grain['source']}, unique: {grain['unique']}"


def _grain_observed(grain: dict) -> list[str]:
    """A declared or proven grain a query also counted: the observation on its own line."""
    observed = grain.get("observed")
    if not observed or grain["source"] == "observed":
        return []
    return [f"- Grain observed: {_observed_text(observed, observed['grain_columns'])}"]


def _observed_place(value: dict) -> str:
    """``observed in dt=20261119 on 2026-11-20 (query q, 120 rows)``."""
    partition = value["partition"]
    column = partition.get("column")
    if column is None:
        place = "the whole table"
    elif "from" in partition:
        place = f"{column} {partition['from']}..{partition['to']}"
    else:
        values = [str(item) for item in partition.get("values") or []]
        place = f"{column}={values[0]}" if len(values) == 1 else f"{column} in {', '.join(values)}"
    read = f", read from {value['observed_on']}" if value.get("observed_on") else ""
    return f"observed in {place} on {value['on']} (query {value['query']}, {value['rows']} rows{read})"


def _observed_text(value: dict, columns) -> str:
    """``observed in … on …: no duplicate by (a, b)``, or ``duplicates by (a, b)``."""
    counted = "no duplicate" if value["unique"] == "yes" else "duplicates"
    return f"{_observed_place(value)}: {counted} by ({', '.join(columns)})"


def _value_word(value) -> str:
    """An observed value; the empty string as ``'' (empty string)``, not as nothing."""
    return "'' (empty string)" if str(value) == "" else str(value)


def _observed_values_text(value: dict) -> str:
    """``observed in … on …: F x60, M x50, complete; absent U -- not a code list``."""
    items = value.get("values") or []
    seen = ", ".join(f"{_value_word(item['value'])} x{item['count']}" for item in items)
    parts = [f"{seen}, {'complete' if value['complete'] else 'not complete'}" if items else "counts only"]
    if value.get("absent"):
        parts.append(f"absent {', '.join(_value_word(item) for item in value['absent'])}")
    return f"{_observed_place(value)}: {'; '.join(parts)} -- not a code list"


def _lookup_lines(entry: dict) -> list[str]:
    """One line per column the lineage says is read through, or keys, a joined input."""
    lines = []
    rows = {
        (read["rule"], read["table"]): column["column"]
        for key in _LISTED.values() for column in entry[key]
        for read in column.get("key_of") or [] if read.get("keyed_by")
    }
    for key in _LISTED.values():
        for column in entry[key]:
            parts = []
            if column.get("lookups_by") == "source":
                parts.append(_by_source_text(column, rows))
            elif column.get("lookups"):
                parts.append("reads " + _reads_text(column["lookups"], rows))
            if column.get("fallback"):
                parts.append("falls back to " + ", ".join(column["fallback"]))
            if column.get("key_of"):
                order = "; order unknown" if column.get("key_of_order") else ""
                parts.append("join key of " + ", ".join(
                    _read_text(read) + f" ({_read_note(read, _readers_text(read), rows)})"
                    for read in column["key_of"]
                ) + order)
            parts += [_joined_in_text(hop) for hop in column.get("joined_in") or []]
            if parts:
                lines.append(f"  - {column['column']}: " + "; ".join(parts))
    return ["- Joined inputs read (from the lineage):", *lines] if lines else []


def _joined_in_text(hop: dict) -> str:
    """``joined in through <rule> on k1, k2 (fan-out: safe)``: the JOIN a measure's value
    enters through and its left keys, as this table's columns."""
    source = f" [{hop['source']}]" if hop.get("source") else ""
    return (f"joined in through {hop['rule']} on {', '.join(hop['keys'])} "
            f"(fan-out: {hop['fan_out']}){source}")


def _reads_text(reads: list[dict], rows: dict) -> str:
    """Reads in the order one value falls back through them: ``A, then B``."""
    return ", then ".join(
        _read_text(read) + f" ({_read_note(read, read['reads'], rows)})" for read in reads
    )


def _by_source_text(column: dict, rows: dict) -> str:
    """``by source: <s1> reads A; <s2> stores t.c directly`` -- or ``every source reads A``
    when every source reads the same rows the same way and none stores a column directly."""
    by_source: dict[str, list[dict]] = {}
    for read in column["lookups"]:
        by_source.setdefault(read["source"], []).append(read)
    others = column.get("other_sources") or {}
    shapes = {
        tuple((read["table"], tuple(read["where"].items()), read["reads"]) for read in reads)
        for reads in by_source.values()
    }
    if len(by_source) > 1 and len(shapes) == 1 and not others:
        return "every source reads " + _reads_text(next(iter(by_source.values())), rows)
    parts = [f"{source} reads {_reads_text(reads, rows)}" for source, reads in by_source.items()]
    parts += [f"{source} stores {', '.join(stored)} directly" for source, stored in others.items()]
    return "by source: " + "; ".join(parts)


def _readers_text(read: dict) -> str:
    return "read by " + (", ".join(read["read_by"]) or "no column")


def _read_text(read: dict) -> str:
    where = " and ".join(f"{column} = '{value}'" for column, value in read["where"].items())
    return f"rows of {read['table']} where {where}"


def _read_note(read: dict, first: str, rows: dict) -> str:
    notes = [first]
    if read.get("key"):
        notes.append(f"keyed on {', '.join(read['key'])}")
    if read.get("keyed_by") == ROW_IDENTIFIER:
        identifier = rows.get((read["rule"], read["table"]))
        notes.append(
            "keyed by this table's row identifier" + (f" {identifier}" if identifier else "")
            + ": reads rows describing the same record, not a code translation"
        )
    mismatch = read.get("code_set_mismatch")
    if mismatch:
        notes.append(f"code set {mismatch['code_set']} looks up by {mismatch['code_column']} "
                     "(reverse lookup?)")
    if read.get("code_set"):
        notes.append(f"code set {read['code_set']}" + (
            f", {read['reads_as']}" if read.get("reads_as") else ""
        ))
    return "; ".join(notes)


def _coverage_text(coverage: dict) -> str:
    codes = coverage.get("code_sets")
    source = f"code-set source of {', '.join(codes)}" if codes else ""
    if not coverage["represented"]:
        report = "registered as a report" if coverage.get("report") else ""
        return "; ".join(filter(None, (report, source))) or "no representation"
    text = f"{coverage['concept']} / {coverage['kind']}"
    loose = coverage["unbound_columns"]
    text += f"; unbound: {', '.join(loose)}" if loose else "; every column bound"
    return text + (f"; {source}" if source else "")
