"""``catalog-probes/1``: read-only data checks of a built catalog, written as SQL a person runs.

The tool never runs a query and never connects anywhere. It reads one ``ontology-json/3``
document and, per table, the columns, their types and the partition columns (``TableFacts``,
read from the material packets by the command line), and writes one SELECT per thing the
data can check:

- ``code_values`` -- the values a column bound to a code set holds (``value, cnt``, at most
  51 rows);
- ``reference`` -- how many keys of a ``foreign_identifier`` column are found among the keys
  of the tables that bind the identifier as their own (``rows, non_null, keys, matched_keys,
  matched_rows, ref_keys``);
- ``fanout`` -- how many keys of a ``foreign_identifier`` column are held by more than one
  instance of the table's own concept, counted by that concept's identifier column, not by
  rows (``keys, shared_keys``);
- ``grain`` -- whether the columns of a representation's grain repeat (``rows,
  null_key_rows, keys, duplicate_keys, partition_duplicate_keys``).

What a probe checks is its ``about``: the catalog inputs that decide its SQL and nothing
else -- never a claim such as a cardinality, a code list or a relation, which validation
reads from the catalog as it is now. A probe's ``id`` is its kind and ``about`` hashed, so
the same check keeps its id across generations; an observation whose ``about`` the catalog
no longer resolves to is stale (``resolve``).

Rules every kind shares:

- the partitions come from ``TableFacts``. A partitioned table is read for one day: each
  partition column named a date partition is filtered on its own placeholder; the others are
  read whole and listed in ``reads_all``. A partitioned table with no date partition, or a
  table whose partitions are unknown, is skipped;
- an identifier ``scope.per`` another (unique only inside its parent) is not compared as one
  column: reference and fanout skip it; a grain adds the parent's column;
- an identifier ``scope.by`` columns is compared together with them; one whose ``by`` names
  no column of the table read is skipped (``scope_columns_missing``);
- a fanout is not read on a table that keeps the history of its instances (``time: zipper``
  or ``kind: state_history``): one key held by two instances one after the other is no
  contradiction there (``holder_table_keeps_history``);
- keys are compared as they are typed. Integer and text (``string``, ``varchar(n)``)
  columns compare (the integer side cast to text when the two differ); any other type --
  ``char(n)`` included, which pads -- or a type not known, is skipped;
- NULL is no key: a NULL foreign key is not counted in ``non_null`` nor matched; a grain row
  with a NULL key column counts in ``null_key_rows`` only.

This module reads no packet, no lineage and nothing outside the catalog package; the command
line hands it the facts and checks each query (``semantics.probes.check_query``).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .index import Index, binding_carries, named_by

PROBES_FORMAT = "catalog-probes/1"
KINDS = ("code_values", "reference", "fanout", "grain")
ENGINE = "spark"
VALUE_ROWS = 51
COLUMNS = {
    "code_values": ("value", "cnt"),
    "reference": ("rows", "non_null", "keys", "matched_keys", "matched_rows", "ref_keys"),
    "fanout": ("keys", "shared_keys"),
    "grain": ("rows", "null_key_rows", "keys", "duplicate_keys", "partition_duplicate_keys"),
}
_PREFIX = {"code_values": "cv", "reference": "ref", "fanout": "fan", "grain": "grn"}
_ONE = {"1", "0..1"}
_KEY_BINDINGS = ("identifier", "foreign_identifier")
_REFERENCE_TIERS = ("core_in_grain", "in_grain", "core", "any")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INTEGER = re.compile(r"(tinyint|smallint|int|integer|bigint|long)")
_WHOLE_DECIMAL = re.compile(r"(decimal|numeric)\(\s*[0-9]+\s*(,\s*0\s*)?\)")
_TEXT = re.compile(r"(string|varchar\(\s*[0-9]+\s*\))")  # char(n) pads: compared as other

HOW_TO_READ = {
    "code_values": (
        "One row per value the column holds in the partition read, most frequent first; NULL "
        "is a row of its own. 51 rows back means the list is not complete. Run on {engine}."),
    "reference": (
        "keys: the distinct non-null keys of the column (with its scope columns); matched_keys: "
        "how many of them are among the ref_keys keys of the reference tables read the same "
        "day; rows / non_null / matched_rows count rows. Fill every date placeholder with "
        "the same day. Run on {engine}."),
    "fanout": (
        "keys: the distinct non-null keys of the column; shared_keys: how many of them are "
        "held by more than one instance of the table's own concept (counted by its "
        "identifier, so several rows of one instance count once). Run on {engine}."),
    "grain": (
        "keys: the distinct grain keys with no NULL column; duplicate_keys: keys on more than "
        "one row of what was read; partition_duplicate_keys: keys on more than one row of one "
        "partition (they differ only when a partition column is read whole); null_key_rows: "
        "rows with a NULL grain column, not keys. Run on {engine}."),
}


@dataclass(frozen=True)
class TableFacts:
    """What the catalog does not say about a table: its columns, their types (None when not
    known) and its partition columns (None when not known; empty when not partitioned)."""

    columns: Mapping[str, str | None]
    partitions: frozenset[str] | None


@dataclass(frozen=True)
class Target:
    """One thing to check, from the catalog alone."""

    kind: str
    about: dict

    @property
    def id(self) -> str:
        return probe_id(self.kind, self.about)


def probe_id(kind: str, about: Mapping) -> str:
    text = json.dumps([kind, about], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return f"{_PREFIX[kind]}_{hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]}"


# ------------------------------------------------------------------ reading the document


class _View:
    """The parts of a built document the probes read, with the catalog's own index rules
    (``binding_owners``, ``identifiers_of``, ``named_by``, ``binding_carries``)."""

    def __init__(self, document: Mapping):
        index = Index()
        for key, object_type in (("domains", "domain"), ("identifiers", "identifier"),
                                 ("code_sets", "code_set"), ("concepts", "concept"),
                                 ("relations", "relation"), ("constraints", "constraint"),
                                 ("metrics", "metric")):
            for obj in document.get(key) or []:
                index.add(object_type, obj, "ontology.json")
                if object_type == "concept":
                    for attribute in obj.get("attributes") or []:
                        index.add("attribute", attribute, "ontology.json", owner=obj["id"])
        self.representations = [r for r in document.get("representations") or []]
        index.bindings = [b for r in self.representations for b in r.get("bindings") or []]
        self.index = index
        self.relations = list(document.get("relations") or [])
        self._named: dict[str, set[str]] = {}
        self._carried: dict[tuple[str, str], list[dict]] = {}

    def identifier(self, ref) -> dict | None:
        entry = self.index.get(ref)
        return entry.obj if entry is not None and entry.type == "identifier" else None

    def code_set(self, ref) -> dict | None:
        entry = self.index.get(ref)
        return entry.obj if entry is not None and entry.type == "code_set" else None

    def named_by(self, ref: str) -> set[str]:
        if ref not in self._named:
            self._named[ref] = named_by(self.index, ref)
        return self._named[ref]

    def owners(self, concept: str) -> tuple[str, ...]:
        return self.index.binding_owners(concept) or (concept,)

    def own_identifiers(self, concept: str) -> set[str]:
        return set().union(*(self.index.identifiers_of(o) for o in self.owners(concept)))

    def carried(self, representation: dict, binding: dict) -> list[dict]:
        """The relations between two different concepts this foreign identifier carries: the
        one it names, else every one ``binding_carries`` allows."""
        holder, ref = representation["concept"], binding["ref"]
        if binding.get("relation"):
            relations = [r for r in self.relations if r["id"] == binding["relation"]]
            return [r for r in relations if r["from"] != r["to"]]
        if (holder, ref) not in self._carried:
            self._carried[(holder, ref)] = [
                r for r in self.relations if r["from"] != r["to"]
                and binding_carries(self.index, holder, ref, r["from"], r["to"])]
        return self._carried[(holder, ref)]

    def holder_end(self, representation: dict, relation: dict) -> str | None:
        """``from`` or ``to``: the end of ``relation`` the table's own concept is."""
        owners = self.owners(representation["concept"])
        ends = [end for end in ("from", "to") if relation[end] in owners]
        return ends[0] if len(ends) == 1 else None


def _active(representations: Iterable[dict]) -> list[dict]:
    return [r for r in representations if r.get("table_status") != "deprecated"]


def _columns_bound(representation: dict, refs: set[str],
                   kinds: tuple[str, ...] = _KEY_BINDINGS) -> list[str]:
    return [b["column"].lower() for b in representation.get("bindings") or []
            if b.get("to") in kinds and b.get("ref") in refs]


def _by_columns(identifier: dict, table: str) -> list[str] | None:
    """The ``scope.by`` columns of an identifier as ``table`` spells them; None when it has
    ``by`` entries and none of them is for ``table`` (each names another table): the key is
    unique only with a column this table is not said to have."""
    scope = identifier.get("scope")
    if not isinstance(scope, dict) or not scope.get("by"):
        return []
    found = []
    for spec in scope["by"]:
        if spec.get("table") and spec["table"].lower() != table:
            continue
        name = spec["column"].lower()
        if name not in found:
            found.append(name)
    return found or None


def _history(representation: dict) -> bool:
    """Whether a table keeps the history of its instances: one row per version (a zipper,
    or a state history), so a key may pass from one instance to another over its rows."""
    return representation.get("time") == "zipper" or representation.get("kind") == "state_history"


def _per(identifier: dict) -> list[str]:
    scope = identifier.get("scope")
    return list(scope.get("per") or []) if isinstance(scope, dict) else []


# ------------------------------------------------------------------ what to check


def plan(document: Mapping) -> tuple[list[Target], list[dict]]:
    """Every target the catalog alone allows, and ``{kind, about, reason}`` for each one it
    does not; both in document order."""
    view = _View(document)
    targets: list[Target] = []
    skipped: list[dict] = []

    def put(found: Target | dict) -> None:
        (targets if isinstance(found, Target) else skipped).append(found)

    for representation in view.representations:
        table = representation["table"]
        if representation.get("table_status") == "deprecated":
            skipped += _deprecated(view, representation)
            continue
        put(_grain(view, representation))
        seen = set()
        for binding in representation.get("bindings") or []:
            column = binding["column"].lower()
            if binding.get("to") == "foreign_identifier":
                put(_reference(view, representation, binding))
                fanout = _fanout(view, representation, binding)
                if fanout is not None:
                    put(fanout)
            if view.index.held_code_sets(binding) and (table, column) not in seen:
                seen.add((table, column))
                about = {"table": table, "column": column}
                if binding.get("to") in _KEY_BINDINGS:
                    put({"kind": "code_values", "about": about, "reason": "identifier_column"})
                else:
                    put(Target("code_values", about))
    return targets, skipped


def _deprecated(view: _View, representation: dict) -> list[dict]:
    """A deprecated table is not checked: each probe it would have, skipped as such."""
    table = representation["table"]
    found = [_skip("grain", {"table": table}, "table_deprecated")]
    seen = set()
    for binding in representation.get("bindings") or []:
        about = {"table": table, "column": binding["column"].lower()}
        if binding.get("to") == "foreign_identifier":
            about["identifier"] = binding["ref"]
            found += [_skip("reference", about, "table_deprecated"),
                      _skip("fanout", dict(about), "table_deprecated")]
        elif view.index.held_code_sets(binding) and about["column"] not in seen:
            seen.add(about["column"])
            found.append(_skip("code_values", about, "table_deprecated"))
    return found


def resolve(document: Mapping, kind: str, about: Mapping, view: _View | None = None) -> dict | str:
    """What the catalog resolves ``about`` to now -- the ``about`` the same target has when
    generated today -- or the reason it resolves to nothing. An observation is current
    exactly when this returns its ``about`` unchanged. ``view`` is ``document`` already read
    (one per batch)."""
    view = view or _View(document)
    table = about.get("table")
    representation = next((r for r in _active(view.representations) if r["table"] == table), None)
    if representation is None:
        return "table_not_in_catalog"
    if kind == "grain":
        found = _grain(view, representation)
    elif kind == "code_values":
        bound = [b for b in representation.get("bindings") or []
                 if b["column"].lower() == about.get("column")]
        found = Target(kind, {"table": table, "column": about.get("column")}) if bound else \
            {"reason": "column_not_in_catalog"}
    else:
        binding = next((b for b in representation.get("bindings") or []
                        if b["column"].lower() == about.get("column")
                        and b.get("to") == "foreign_identifier"), None)
        if binding is None:
            return "binding_not_in_catalog"
        found = (_reference(view, representation, binding) if kind == "reference"
                 else _fanout(view, representation, binding, claims=False))
    if isinstance(found, Target):
        return found.about
    return found["reason"]


def _skip(kind: str, about: dict, reason: str) -> dict:
    return {"kind": kind, "about": about, "reason": reason}


def _reference(view: _View, representation: dict, binding: dict) -> Target | dict:
    table, column, ref = representation["table"], binding["column"].lower(), binding["ref"]
    about = {"table": table, "column": column, "identifier": ref}
    identifier = view.identifier(ref)
    if identifier is None:
        return _skip("reference", about, "identifier_unknown")
    if _per(identifier):
        return _skip("reference", about, "identifier_scoped_per")
    candidates = [r for r in _active(view.representations)
                  if _columns_bound(r, {ref}, ("identifier",))]
    if not candidates:
        return _skip("reference", about, "no_table_for_identified_concept")
    snapshots = [r for r in candidates if r.get("time") == "snapshot"]
    if not snapshots:
        return _skip("reference", about, "reference_tables_not_snapshot")
    chosen = next(tier for tier in (
        [r for r in snapshots if r.get("kind") == "core" and ref in r["grain"]["identifiers"]],
        [r for r in snapshots if ref in r["grain"]["identifiers"]],
        [r for r in snapshots if r.get("kind") == "core"],
        snapshots,
    ) if tier)
    reference = []
    for r in sorted(chosen, key=lambda r: r["table"]):
        columns = _columns_bound(r, {ref}, ("identifier",))
        if len(set(columns)) != 1:
            return _skip("reference", about, "reference_column_ambiguous")
        reference.append({"table": r["table"], "column": columns[0],
                          "by": _by_columns(identifier, r["table"])})
    held = _by_columns(identifier, table)
    if held is None or any(entry["by"] is None for entry in reference):
        return _skip("reference", about, "scope_columns_missing")
    about.update(by=held, reference=reference)
    if any(len(entry["by"]) != len(about["by"]) for entry in reference):
        return _skip("reference", about, "scope_columns_missing")
    return Target("reference", about)


def _fanout(view: _View, representation: dict, binding: dict,
            claims: bool = True) -> Target | dict | None:
    """``claims=False`` resolves the SQL inputs only (for staleness): which relation says
    what is validation's business, not the probe's."""
    table, column, ref = representation["table"], binding["column"].lower(), binding["ref"]
    about = {"table": table, "column": column, "identifier": ref}
    if claims:
        carried = view.carried(representation, binding)
        if not carried:
            return _skip("fanout", about, "no_relation_carried")
        if not any(r["cardinality"].get(view.holder_end(representation, r) or "") in _ONE
                   for r in carried):
            return _skip("fanout", about, "no_one_holder_claim")
    if _history(representation):
        return _skip("fanout", about, "holder_table_keeps_history")
    identifier = view.identifier(ref)
    if identifier is None:
        return _skip("fanout", about, "identifier_unknown")
    if _per(identifier):
        return _skip("fanout", about, "identifier_scoped_per")
    own = view.own_identifiers(representation["concept"])
    bound = [(b["column"].lower(), b["ref"]) for b in representation.get("bindings") or []
             if b.get("to") == "identifier" and b.get("ref") in own]
    if len({c for c, _ in bound}) > 1:
        in_grain = [(c, r) for c, r in bound if r in representation["grain"]["identifiers"]]
        bound = in_grain if len({c for c, _ in in_grain}) == 1 else bound
    columns = sorted({c for c, _ in bound})
    if not columns:
        return _skip("fanout", about, "holder_identifier_missing")
    if len(columns) > 1:
        return _skip("fanout", about, "holder_identifier_ambiguous")
    holder = view.identifier(bound[0][1]) or {}
    if _per(holder):
        return _skip("fanout", about, "identifier_scoped_per")
    by, holder_by = _by_columns(identifier, table), _by_columns(holder, table)
    if by is None or holder_by is None:
        return _skip("fanout", about, "scope_columns_missing")
    about.update(by=by, holder={"identifier": bound[0][1], "columns": columns + holder_by})
    return Target("fanout", about)


def _grain(view: _View, representation: dict) -> Target | dict:
    table = representation["table"]
    grain = representation["grain"]
    about: dict = {"table": table}
    if grain.get("source") == "proven":
        return _skip("grain", about, "grain_proven")
    columns: list[str] = []

    def add(name: str) -> None:
        if name not in columns:
            columns.append(name)

    for ref in grain["identifiers"]:
        identifier = view.identifier(ref)
        bound = sorted(set(_columns_bound(representation, {ref})))
        if identifier is None or len(bound) != 1:
            # no column, or several, bound to it: which one is the grain is not written
            return _skip("grain", about, "grain_identifier_unbound")
        for parent in _per(identifier):
            # unique only inside an instance of ``parent``: that instance's column joins it
            refs = view.index.identifiers_of(parent) - {ref}
            found = sorted(set(_columns_bound(representation, refs)))
            if len(found) > 1:
                found = sorted(set(_columns_bound(
                    representation, refs & set(grain["identifiers"]))))
            if len(found) != 1:
                return _skip("grain", about, "grain_parent_unresolved")
            add(found[0])
        add(bound[0])
        by = _by_columns(identifier, table)
        if by is None:
            return _skip("grain", about, "scope_columns_missing")
        for name in by:
            add(name)
    for extra in grain.get("extra") or []:
        if not _NAME.fullmatch(extra):
            return _skip("grain", about, "grain_extra_not_column")
        add(extra.lower())
    if not columns:
        return _skip("grain", about, "grain_empty")
    about["columns"] = columns
    return Target("grain", about)


# ------------------------------------------------------------------ the SQL


@dataclass(frozen=True)
class Probe:
    """One generated item (before the query checks)."""

    target: Target
    sql: str
    partitions: list[dict]
    reads_all: list[dict]

    def item(self) -> dict:
        kind = self.target.kind
        return {
            "id": self.target.id,
            "kind": kind,
            "about": self.target.about,
            "sql": self.sql,
            "engine": ENGINE,
            "columns": list(COLUMNS[kind]),
            "partitions": self.partitions,
            "reads_all": self.reads_all,
            "how_to_read": HOW_TO_READ[kind].format(engine=ENGINE),
        }


class _Skip(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def tables_read(kind: str, about: Mapping) -> list[str]:
    """The tables a probe reads, the one it is about first."""
    tables = [about["table"]]
    if kind == "reference":
        tables += [entry["table"] for entry in about["reference"]]
    return list(dict.fromkeys(tables))


def render(target: Target, facts: Mapping[str, TableFacts], dates: Mapping[str, str],
           prefix: str | None = None) -> Probe | str:
    """The probe's SQL over ``facts`` (bare ``db.table`` -> ``TableFacts``), or the reason
    there is none. ``dates`` maps each date partition column to its placeholder name
    (``dt`` -> ``dt`` writes ``dt = '${dt}'``); ``prefix`` goes before every table name."""
    try:
        partitions, reads_all, filters = [], [], {}
        for table in tables_read(target.kind, target.about):
            dated, whole = _read(table, facts, dates)
            filters[table] = [f"{c} = '${{{dates[c]}}}'" for c in dated]
            partitions += [{"table": table, "column": c, "want": f"${{{dates[c]}}}"}
                           for c in dated]
            reads_all += [{"table": table, "column": c} for c in whole]

        def where(table: str, extra: Iterable[str] = ()) -> str:
            conditions = [*filters[table], *extra]
            return f" WHERE {' AND '.join(conditions)}" if conditions else ""

        whole = {t: [r["column"] for r in reads_all if r["table"] == t] for t in filters}
        sql = _SQL[target.kind](target.about, facts, _Read(where, whole), prefix)
    except _Skip as skip:
        return skip.reason
    return Probe(target, sql, partitions, reads_all)


@dataclass(frozen=True)
class _Read:
    """How each table is read: ``where(table, extra)`` its WHERE clause (date filters, then
    ``extra``), ``whole[table]`` its partition columns read whole."""

    where: object
    whole: Mapping[str, list[str]]


def _read(table: str, facts: Mapping[str, TableFacts], dates: Mapping[str, str]):
    """``(date partition columns filtered, partition columns read whole)``."""
    found = facts.get(table)
    if found is None or found.partitions is None:
        raise _Skip("partitions_unknown")
    if not found.partitions:
        return [], []
    dated = sorted(c for c in found.partitions if c in dates)
    if not dated:
        raise _Skip("no_date_partition")
    return dated, sorted(c for c in found.partitions if c not in dates)


def _name(table: str, prefix: str | None) -> str:
    return f"{prefix}.{table}" if prefix else table


def _need(facts: Mapping[str, TableFacts], table: str, columns: Iterable[str],
          scope: Iterable[str] = ()) -> TableFacts:
    """The table's facts, the columns read and its identifier's ``scope.by`` columns all in
    it."""
    found = facts.get(table)
    if found is None:
        raise _Skip("partitions_unknown")
    if any(c not in found.columns for c in columns):
        raise _Skip("column_not_in_table")
    if any(c not in found.columns for c in scope):
        raise _Skip("scope_columns_missing")
    return found


def _family(type_name: str | None) -> str | None:
    if type_name is None:
        return None
    text = type_name.strip().lower()
    if _INTEGER.fullmatch(text) or _WHOLE_DECIMAL.fullmatch(text):
        return "integer"
    if _TEXT.fullmatch(text):
        return "text"
    return "other"


def _code_values(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column = about["table"], about["column"]
    _need(facts, table, [column])
    return (f"SELECT {column} AS value, COUNT(*) AS cnt FROM {_name(table, prefix)}"
            f"{read.where(table)} GROUP BY {column} ORDER BY cnt DESC LIMIT {VALUE_ROWS}")


def _reference_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column, by = about["table"], about["column"], about["by"]
    holder = _need(facts, table, [column], by)
    types = [holder.columns[column]]
    for entry in about["reference"]:
        types.append(_need(facts, entry["table"], [entry["column"]], entry["by"])
                     .columns[entry["column"]])
    families = [_family(t) for t in types]
    if None in families:
        raise _Skip("column_type_unknown")
    if not set(families) <= {"integer", "text"}:
        raise _Skip("key_types_incomparable")
    mixed = len(set(families)) > 1

    def key(name: str, family: str) -> str:
        return f"CAST({name} AS STRING)" if mixed and family == "integer" else name

    scope = [f"s{n}" for n in range(1, len(by) + 1)]
    selects = []
    for entry, family in zip(about["reference"], families[1:]):
        outputs = [f"{key(entry['column'], family)} AS k"]
        outputs += [f"{c} AS {s}" for c, s in zip(entry["by"], scope)]
        present = f"{entry['column']} IS NOT NULL"
        selects.append(f"SELECT DISTINCT {', '.join(outputs)} FROM "
                       f"{_name(entry['table'], prefix)}{read.where(entry['table'], [present])}")
    held_outputs = [f"{key(column, families[0])} AS k"]
    held_outputs += [f"{c} AS {s}" for c, s in zip(by, scope)]
    groups = [key(column, families[0]), *by]
    on = " AND ".join(["held.k = refs.k", *[f"held.{s} = refs.{s}" for s in scope]])
    return (
        f"WITH refs AS ({' UNION '.join(selects)}), "
        f"held AS (SELECT {', '.join(held_outputs)}, COUNT(*) AS probe_n "
        f"FROM {_name(table, prefix)}{read.where(table)} GROUP BY {', '.join(groups)}) "
        "SELECT SUM(held.probe_n) AS rows, "
        "SUM(CASE WHEN held.k IS NOT NULL THEN held.probe_n ELSE 0 END) AS non_null, "
        "COUNT(held.k) AS keys, "
        "COUNT(refs.k) AS matched_keys, "
        "SUM(CASE WHEN refs.k IS NOT NULL THEN held.probe_n ELSE 0 END) AS matched_rows, "
        "MAX(ref_count.probe_n) AS ref_keys "
        f"FROM held LEFT JOIN refs ON {on} "
        "CROSS JOIN (SELECT COUNT(*) AS probe_n FROM refs) AS ref_count"
    )


def _fanout_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column, by = about["table"], about["column"], about["by"]
    holder = about["holder"]["columns"]
    _need(facts, table, [column, *holder], by)
    keys = [f"{column} AS k", *[f"{c} AS s{n}" for n, c in enumerate(by, 1)]]
    holders = [f"{c} AS h{n}" for n, c in enumerate(holder, 1)]
    groups = ["k", *[f"s{n}" for n in range(1, len(by) + 1)]]
    not_null = [f"{c} IS NOT NULL" for c in [column, *holder]]
    return (
        "SELECT COUNT(*) AS keys, COUNT(CASE WHEN probe_holders > 1 THEN 1 END) AS shared_keys "
        f"FROM (SELECT {', '.join(groups)}, COUNT(*) AS probe_holders FROM ("
        f"SELECT DISTINCT {', '.join(keys + holders)} FROM {_name(table, prefix)}"
        f"{read.where(table, not_null)}) AS d GROUP BY {', '.join(groups)}) AS g"
    )


def _grain_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, columns = about["table"], about["columns"]
    _need(facts, table, columns)
    whole = [c for c in read.whole[table] if c not in columns]
    present = " AND ".join(f"{c} IS NOT NULL" for c in columns)
    absent = " OR ".join(f"{c} IS NULL" for c in columns)
    inner = ", ".join(columns + whole)
    keys = ", ".join(columns)
    return (
        "SELECT SUM(probe_n) AS rows, "
        f"SUM(CASE WHEN {absent} THEN probe_n ELSE 0 END) AS null_key_rows, "
        f"COUNT(CASE WHEN {present} THEN 1 END) AS keys, "
        f"COUNT(CASE WHEN {present} AND probe_n > 1 THEN 1 END) AS duplicate_keys, "
        f"COUNT(CASE WHEN {present} AND probe_np > 1 THEN 1 END) AS partition_duplicate_keys "
        f"FROM (SELECT {keys}, SUM(probe_c) AS probe_n, MAX(probe_c) AS probe_np FROM ("
        f"SELECT {inner}, COUNT(*) AS probe_c FROM {_name(table, prefix)}{read.where(table)} "
        f"GROUP BY {inner}) AS p GROUP BY {keys}) AS g"
    )


_SQL = {
    "code_values": _code_values,
    "reference": _reference_sql,
    "fanout": _fanout_sql,
    "grain": _grain_sql,
}


# ------------------------------------------------------------------ the file


def generate(
    document: Mapping,
    facts: Mapping[str, TableFacts],
    dates: Mapping[str, str],
    *,
    kinds: Iterable[str] = KINDS,
    tables: Iterable[str] | None = None,
    relations: Iterable[str] | None = None,
    prefix: str | None = None,
) -> tuple[list[Probe], list[dict]]:
    """The probes the catalog and the facts allow, and every target skipped with its reason,
    filtered to ``kinds``, ``tables`` (the table a probe is about) and ``relations`` (a
    reference or fanout whose column carries one of them; other kinds dropped)."""
    view = _View(document)
    kinds, wanted_tables = set(kinds), set(tables) if tables is not None else None
    carriers = _carriers(view, set(relations)) if relations is not None else None
    targets, skipped = plan(document)

    def keep(kind: str, about: Mapping) -> bool:
        if kind not in kinds:
            return False
        if wanted_tables is not None and about.get("table") not in wanted_tables:
            return False
        return carriers is None or (about.get("table"), about.get("column")) in carriers

    probes, skips = [], [s for s in skipped if keep(s["kind"], s["about"])]
    seen: dict[str, dict] = {}
    for target in targets:
        if not keep(target.kind, target.about):
            continue
        if target.id in seen and seen[target.id] != target.about:
            raise ValueError(f"probe id {target.id} names two different checks")
        seen[target.id] = target.about
        found = render(target, facts, dates, prefix)
        if isinstance(found, str):
            skips.append(_skip(target.kind, target.about, found))
        else:
            probes.append(found)
    return probes, skips


def _carriers(view: _View, relations: set[str]) -> set[tuple[str, str]]:
    found = set()
    for representation in view.representations:
        for binding in representation.get("bindings") or []:
            if binding.get("to") != "foreign_identifier":
                continue
            if any(r["id"] in relations for r in view.carried(representation, binding)):
                found.add((representation["table"], binding["column"].lower()))
    return found


def identifier_columns(document: Mapping) -> dict[str, str]:
    """``db.table.column`` -> why a query may not output it: every column the catalog binds
    as an identifier or a foreign identifier."""
    return {
        f"{r['table']}.{b['column'].lower()}": f"is bound as {b['to']} {b.get('ref')} in the catalog"
        for r in document.get("representations") or []
        for b in r.get("bindings") or [] if b.get("to") in _KEY_BINDINGS
    }
