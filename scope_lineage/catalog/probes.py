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
  null_key_rows, keys, duplicate_keys, partition_duplicate_keys``);
- ``overlap`` -- an identifier bound as a table's own under another column name than the
  one its reference tables spell it with: how many of the column's keys those tables hold
  (the ``reference`` columns);
- ``lookup`` -- how many of the values a column holds are codes of the dictionary table its
  code sets look them up in, read through the day (the ``reference`` columns, values for
  keys);
- ``agreement`` -- whether two columns bound to one attribute of one instance hold the same
  value, joined on the instance's identifier (``rows, both_null, one_null, equal,
  differ``);
- ``report_rows``, ``report_total`` -- which rows a report holds, and whether its totals are
  the sums the catalog says (``report_probes``).

``unique`` constraints are listed in ``skipped`` only: their key is the identifier a grain
probe already reads alone, an identifier no probe reads alone, or none a query can read.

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
  column: its parent's column joins it -- in a grain the parent's column of the table, in a
  reference both sides' columns bound to one same identifier of the parent; when there is no
  such column, or the table binds two or more columns to the identifier (roles: the row's
  parent is the parent of one of them at most), the probe is skipped;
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
KINDS = ("code_values", "reference", "fanout", "grain", "overlap", "lookup", "agreement",
         "report_rows", "report_total")
SKIPPED_ONLY = ("unique",)  # listed in skipped, never generated
# the attribute categories an agreement probe can warn on (validation's _disagree): the
# others are compared and recorded, never judged
WARNING_CATEGORIES = ("descriptive", "time")
ATTRIBUTE_CATEGORIES = ("descriptive", "state", "measure", "time")
ENGINE = "spark"
VALUE_ROWS = 51
_MATCH = ("rows", "non_null", "keys", "matched_keys", "matched_rows", "ref_keys")
COLUMNS = {
    "code_values": ("value", "cnt"),
    "reference": _MATCH,
    "fanout": ("keys", "shared_keys"),
    "grain": ("rows", "null_key_rows", "keys", "duplicate_keys", "partition_duplicate_keys"),
    "overlap": _MATCH,
    "lookup": _MATCH,
    "agreement": ("rows", "both_null", "one_null", "equal", "differ"),
}  # the columns of a report's kinds are ``report_probes``' to say
_PREFIX = {"code_values": "cv", "reference": "ref", "fanout": "fan", "grain": "grn",
           "overlap": "ovl", "lookup": "lkp", "agreement": "agr",
           "report_rows": "rrw", "report_total": "rtl"}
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
    "overlap": (
        "keys: the distinct non-null keys of the column (with its scope columns); matched_keys: "
        "how many of them are among the ref_keys keys of the tables that spell the identifier "
        "another way, read the same day; rows / non_null / matched_rows count rows. Fill every "
        "date placeholder with the same day. Run on {engine}."),
    "lookup": (
        "keys: the distinct non-null values of the column read that day; matched_keys: how many "
        "of them are among the ref_keys codes of the dictionary table, every partition up to "
        "that day (its filter applied); rows / non_null / matched_rows count rows. Fill every "
        "date placeholder with the same day. Run on {engine}."),
    "agreement": (
        "rows: the rows of the table whose key is on exactly one row of the other table read the "
        "same day; equal / differ: both values non-null and equal (text as written, numbers by "
        "value) or not; both_null / one_null: NULL on both sides or on one. Fill every date "
        "placeholder with the same day. Run on {engine}."),
    "report_rows": (
        "One row per value the row column holds in the period read, with the view's columns "
        "pinned; NULL is a row of its own. repeated: how many combinations of the view's other "
        "columns (about.with) hold the value on more than one row. 51 rows back means the list "
        "is not complete. Run on {engine}."),
    "report_total": (
        "compared: the combinations of the view's other columns (about.with; one when there is "
        "none) holding the total row once and at least one row of the group it covers; "
        "total_only / members_only / total_repeated: the total without the group, the group "
        "without the total, the total more than once -- not compared. m<n>_*: the n-th of "
        "about.measures, the total against the sum of the group (NULL figures left out): "
        "both_null / one_null, equal, rounding (no further apart than rounding each figure can "
        "make) or differ. Run on {engine}."),
}
# added to the how_to_read of a probe whose identifier is unique only per another (``per``)
PER_HOW_TO_READ = (
    " The key is read together with its parent column(s) (about.per): a key counts, and "
    "non_null counts its row, only when the key and every parent column are non-null; a key "
    "matches only under the same parent.")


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
        self.reports = list(document.get("reports") or [])
        self._named: dict[str, set[str]] = {}
        self._carried: dict[tuple[str, str], list[dict]] = {}
        self._spellings: dict[str, set[str]] | None = None
        self._attributes: dict[str, list[tuple[dict, dict]]] | None = None

    def spellings(self, ref: str) -> set[str]:
        """The column names active tables bind ``ref`` under as their own identifier."""
        if self._spellings is None:
            self._spellings = {}
            for r in _active(self.representations):
                for b in r.get("bindings") or []:
                    if b.get("to") == "identifier":
                        self._spellings.setdefault(b["ref"], set()).add(b["column"].lower())
        return self._spellings.get(ref, set())

    def attribute_bindings(self, ref: str) -> list[tuple[dict, dict]]:
        """``(representation, binding)`` of every active table binding attribute ``ref`` as
        its own (``to: attribute``), in document order."""
        if self._attributes is None:
            self._attributes = {}
            for r in _active(self.representations):
                for b in r.get("bindings") or []:
                    if b.get("to") == "attribute":
                        self._attributes.setdefault(b["ref"], []).append((r, b))
        return self._attributes.get(ref, [])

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


def _parent(view: _View, representation: dict, ref: str, parent: str) -> tuple[str, set[str]] | None:
    """The column of ``representation`` naming the instance of ``parent`` an identifier
    ``ref`` (``scope.per`` it) is unique inside, and the parent's identifiers it is bound to:
    the one column bound to another identifier of ``parent``, or, when several are, the one
    of them in the grain; None when there is not exactly one."""
    refs = view.index.identifiers_of(parent) - {ref}
    found = sorted(set(_columns_bound(representation, refs)))
    if len(found) > 1:
        found = sorted(set(_columns_bound(
            representation, refs & set(representation["grain"]["identifiers"]))))
    if len(found) != 1:
        return None
    bound = {b["ref"] for b in representation.get("bindings") or []
             if b["column"].lower() == found[0] and b.get("to") in _KEY_BINDINGS
             and b.get("ref") in refs}
    return found[0], bound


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
    # the kinds of the second version after those of the first, so their order is kept
    agreements: list[Target] = []
    for representation in view.representations:
        deprecated = representation.get("table_status") == "deprecated"
        seen = set()
        for binding in representation.get("bindings") or []:
            column = binding["column"].lower()
            for kind, target in (("overlap", _overlap), ("lookup", _lookup),
                                 ("agreement", _agreement)):
                if kind == "lookup":
                    if column in seen or not _looked_up(view, binding):
                        continue
                    seen.add(column)
                if deprecated:
                    if _candidate(view, kind, binding):
                        put(_skip(kind, {"table": representation["table"], "column": column},
                                  "table_deprecated"))
                    continue
                found = target(view, representation, binding)
                if isinstance(found, Target) and kind == "agreement":
                    agreements.append(found)
                elif found is not None:
                    put(found)
    # one table pair after another: each pair can be run as one batch
    targets += sorted(agreements, key=lambda t: (t.about["table"], t.about["against"]["table"]))
    skipped += _unique_constraints(view) + _same_names(document)
    from . import report_probes  # it reads this module's rules for names, types and literals

    of_reports, not_checked = report_probes.plan(document)
    return targets + of_reports, skipped + not_checked


def _candidate(view: _View, kind: str, binding: dict) -> bool:
    """Whether a binding of a deprecated table would be a target of ``kind`` were the table
    active (to list it skipped)."""
    if kind == "overlap":
        return binding.get("to") == "identifier" and len(view.spellings(binding["ref"])) > 1
    if kind == "lookup":
        return True  # _looked_up already
    if binding.get("to") == "foreign_attribute":
        return True
    return binding.get("to") == "attribute" and bool(view.attribute_bindings(binding["ref"]))


def _unique_constraints(view: _View) -> list[dict]:
    """``unique`` constraints are not generated: one on an identifier says what the identifier
    already does, and the grain probe of a table whose grain it is alone reads it
    (``identifier_read_by_grain``); one only in grains with other identifiers or columns is
    read by no probe alone (``identifier_not_a_grain_alone``); one on anything else names no
    columns a query can group by."""
    alone = set()
    for representation in _active(view.representations):
        grain = representation["grain"]
        if len(grain["identifiers"]) == 1 and not grain.get("extra") and \
                isinstance(_grain(view, representation), Target):
            alone.add(grain["identifiers"][0])
    found = []
    for key, entry in view.index.of_type("constraint"):
        constraint = entry.obj
        if constraint.get("kind") != "unique":
            continue
        on = view.index.get(constraint.get("on"))
        if on is None or on.type != "identifier":
            reason = "no_key_columns"
        elif constraint.get("on") in alone:
            reason = "identifier_read_by_grain"
        else:
            reason = "identifier_not_a_grain_alone"
        found.append(_skip("unique", {"constraint": key, "on": constraint.get("on")}, reason))
    return sorted(found, key=lambda s: s["about"]["constraint"])


def _same_names(document: Mapping) -> list[dict]:
    """Attributes of one name on different concepts are different attributes by the
    catalog: equal or different values contradict nothing, so they are not compared."""
    names: dict[str, list[str]] = {}
    for concept in document.get("concepts") or []:
        for attribute in concept.get("attributes") or []:
            names.setdefault(attribute["name"], []).append(attribute["id"])
    return [_skip("agreement", {"name": name, "attributes": sorted(ids)},
                  "different_attributes_by_the_catalog")
            for name, ids in sorted(names.items()) if len(ids) > 1]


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
    from . import report_probes

    if kind in report_probes.REPORT_KINDS:
        return report_probes.resolve(document, kind, about)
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
    elif kind in ("reference", "fanout"):
        binding = next((b for b in representation.get("bindings") or []
                        if b["column"].lower() == about.get("column")
                        and b.get("to") == "foreign_identifier"), None)
        if binding is None:
            return "binding_not_in_catalog"
        found = (_reference(view, representation, binding) if kind == "reference"
                 else _fanout(view, representation, binding, claims=False))
    else:
        wanted = {"overlap": lambda b: b.get("to") == "identifier",
                  "lookup": lambda b: _looked_up(view, b),
                  "agreement": lambda b: b.get("ref") == about.get("attribute")}[kind]
        binding = next((b for b in representation.get("bindings") or []
                        if b["column"].lower() == about.get("column") and wanted(b)), None)
        if binding is None:
            return "binding_not_in_catalog"
        found = {"overlap": _overlap, "lookup": _lookup, "agreement": _agreement}[kind](
            view, representation, binding)
        if found is None:
            return "nothing_to_compare"
    if isinstance(found, Target):
        return found.about
    return found["reason"]


def _skip(kind: str, about: dict, reason: str) -> dict:
    return {"kind": kind, "about": about, "reason": reason}


def _reference(view: _View, representation: dict, binding: dict,
               kind: str = "reference") -> Target | dict | None:
    """A ``reference`` of a foreign identifier, or -- ``kind`` ``overlap`` -- of an own
    identifier against those of its reference tables that spell it another way (None when
    every one spells it as this column does: nothing to compare)."""
    table, column, ref = representation["table"], binding["column"].lower(), binding["ref"]
    about = {"table": table, "column": column, "identifier": ref}
    identifier = view.identifier(ref)
    if identifier is None:
        return _skip(kind, about, "identifier_unknown")
    candidates = [r for r in _active(view.representations)
                  if _columns_bound(r, {ref}, ("identifier",))]
    if not candidates:
        return _skip(kind, about, "no_table_for_identified_concept")
    snapshots = [r for r in candidates if r.get("time") == "snapshot"]
    if not snapshots:
        return _skip(kind, about, "reference_tables_not_snapshot")
    chosen = next(tier for tier in (
        [r for r in snapshots if r.get("kind") == "core" and ref in r["grain"]["identifiers"]],
        [r for r in snapshots if ref in r["grain"]["identifiers"]],
        [r for r in snapshots if r.get("kind") == "core"],
        snapshots,
    ) if tier)
    chosen = sorted(chosen, key=lambda r: r["table"])
    reference = []
    for r in chosen:
        columns = _columns_bound(r, {ref}, ("identifier",))
        if len(set(columns)) != 1:
            return _skip(kind, about, "reference_column_ambiguous")
        reference.append({"table": r["table"], "column": columns[0],
                          "by": _by_columns(identifier, r["table"])})
    if kind == "overlap":
        # another spelling of one identifier: only the tables spelling it otherwise
        kept = [i for i, entry in enumerate(reference) if entry["column"] != column]
        if not kept:
            return None
        chosen, reference = [chosen[i] for i in kept], [reference[i] for i in kept]
    held = _by_columns(identifier, table)
    if held is None or any(entry["by"] is None for entry in reference):
        return _skip(kind, about, "scope_columns_missing")
    about.update(by=held, reference=reference)
    if any(len(entry["by"]) != len(about["by"]) for entry in reference):
        return _skip(kind, about, "scope_columns_missing")
    parents = _per(identifier)
    if parents and len(set(_columns_bound(representation, {ref}))) > 1:
        # two columns of one row naming instances of one per identifier (roles): the row's
        # parent column can be the parent of one of them at most
        return _skip(kind, about, "parent_not_of_this_column")
    if parents:
        # unique only inside an instance of each parent: both sides add the column naming
        # it, bound to one same identifier of the parent
        own_columns, their_columns = [], [[] for _ in chosen]
        for parent in parents:
            own = _parent(view, representation, ref, parent)
            theirs = [_parent(view, r, ref, parent) for r in chosen]
            if own is None or any(found is None for found in theirs):
                return _skip(kind, about, "parent_column_unresolved")
            common = own[1].intersection(*(found[1] for found in theirs))
            if not common:
                return _skip(kind, about, "parent_identifiers_differ")
            if any(_per(view.identifier(c) or {}) for c in common):
                return _skip(kind, about, "parent_scoped_per")
            own_columns.append(own[0])
            for columns, found in zip(their_columns, theirs):
                columns.append(found[0])
        about["per"] = own_columns
        for entry, columns in zip(reference, their_columns):
            entry["per"] = columns
    return Target(kind, about)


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
    key_parents = _parents(view, representation, ref, identifier)
    if isinstance(key_parents, str):
        return _skip("fanout", about, key_parents)
    if key_parents and len(set(_columns_bound(representation, {ref}))) > 1:
        return _skip("fanout", about, "parent_not_of_this_column")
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
    holder_parents = _parents(view, representation, bound[0][1], holder)
    if isinstance(holder_parents, str):
        return _skip("fanout", about, holder_parents)
    by, holder_by = _by_columns(identifier, table), _by_columns(holder, table)
    if by is None or holder_by is None:
        return _skip("fanout", about, "scope_columns_missing")
    about.update(by=by, holder={"identifier": bound[0][1],
                                "columns": holder_parents + columns + holder_by})
    if key_parents:
        about["per"] = key_parents
    return Target("fanout", about)


def _parents(view: _View, representation: dict, ref: str, identifier: dict) -> list[str] | str:
    """The columns of one table naming the instances an identifier is unique inside
    (``scope.per``; [] when it is unique without), or why they are not known."""
    found = []
    for parent in _per(identifier):
        column = _parent(view, representation, ref, parent)
        if column is None:
            return "parent_column_unresolved"
        if any(_per(view.identifier(c) or {}) for c in column[1]):
            return "parent_scoped_per"
        found.append(column[0])
    return found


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
            found = _parent(view, representation, ref, parent)
            if found is None:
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


def _overlap(view: _View, representation: dict, binding: dict) -> Target | dict | None:
    """An own identifier bound under another name than its reference tables give it: its
    keys against theirs. None for a binding that is no own identifier, or one spelled as
    they spell it."""
    if binding.get("to") != "identifier" or len(view.spellings(binding["ref"])) < 2:
        return None
    return _reference(view, representation, binding, kind="overlap")


def _looked_up(view: _View, binding: dict) -> bool:
    """Whether one of a column's code sets is looked up in a table (``lookup``)."""
    return any((view.code_set(ref) or {}).get("lookup")
               for ref in view.index.held_code_sets(binding))


_LITERAL_UNSAFE = re.compile(r"['\\]")


def _lookup(view: _View, representation: dict, binding: dict) -> Target | dict | None:
    """A column whose values are codes looked up in dictionary tables: its values against the
    codes those tables hold. Only a column that holds the codes themselves (``holds`` absent
    or ``[code]``, no ``code_map``) of code sets that all look them up."""
    if not _looked_up(view, binding):
        return None
    table, column = representation["table"], binding["column"].lower()
    about: dict = {"table": table, "column": column}
    if binding.get("to") in _KEY_BINDINGS:
        return _skip("lookup", about, "identifier_column")
    coded = [b for b in representation.get("bindings") or []
             if b["column"].lower() == column and view.index.held_code_sets(b)]
    if len(coded) != 1:
        return _skip("lookup", about, "column_bound_twice")
    if binding.get("holds", ["code"]) != ["code"]:
        return _skip("lookup", about, "holds_not_code")
    if binding.get("code_map"):
        return _skip("lookup", about, "code_map")
    sets = [view.code_set(ref) for ref in view.index.held_code_sets(binding)]
    if any(s is None or not s.get("lookup") for s in sets):
        return _skip("lookup", about, "code_sets_not_all_looked_up")
    lookups = []
    for code_set in sets:
        lookup = code_set["lookup"]
        filters = dict(sorted((k.lower(), v) for k, v in (lookup.get("filter") or {}).items()))
        if not _NAME.fullmatch(lookup["code_column"]) or any(
                not _NAME.fullmatch(k) or not isinstance(v, str) or _LITERAL_UNSAFE.search(v)
                for k, v in filters.items()):
            return _skip("lookup", about, "lookup_not_plain")
        entry = {"table": lookup["table"].lower(), "column": lookup["code_column"].lower(),
                 "filter": filters}
        if entry not in lookups:
            lookups.append(entry)
    if any(entry["table"] == table for entry in lookups):
        return _skip("lookup", about, "lookup_in_the_same_table")
    about["lookup"] = sorted(lookups, key=lambda e: json.dumps(e, sort_keys=True))
    return Target("lookup", about)


def _instance_key(view: _View, representation: dict, ref: str | None = None) -> tuple | str:
    """``(identifier, column, by columns)`` of a table holding one row per instance of its
    concept as of the day read -- a snapshot, no history kept, its grain one own identifier
    of the table's concept and nothing else (``ref``, when given, that one) -- or why not."""
    grain = representation["grain"]
    if representation.get("time") != "snapshot" or _history(representation):
        return "table_not_snapshot"
    if len(grain["identifiers"]) != 1 or grain.get("extra"):
        return "not_one_row_per_instance"
    key = grain["identifiers"][0]
    if key not in view.own_identifiers(representation["concept"]) or (ref and key != ref):
        return "not_one_row_per_instance"
    identifier = view.identifier(key)
    if identifier is None:
        return "identifier_unknown"
    if _per(identifier):
        return "identifier_scoped_per"
    columns = sorted(set(_columns_bound(representation, {key}, ("identifier",))))
    if len(columns) != 1:
        return "grain_identifier_unbound"
    by = _by_columns(identifier, representation["table"])
    if by is None:
        return "scope_columns_missing"
    return key, columns[0], by


_STORED = ("holds", "code_map", "code_sets", "code_sets_by", "lang")


def _agreement(view: _View, representation: dict, binding: dict) -> Target | dict | None:
    """A column bound to an attribute another table also binds: its values against that
    table's, joined on the instance's identifier. ``to: attribute`` in a table holding one
    row per instance: against the first other such table keyed alike (core first, then by
    name; the first itself compares nothing). ``to: foreign_attribute``: against the first
    such table keyed by the identifier its ``via`` column holds."""
    if binding.get("to") not in ("attribute", "foreign_attribute"):
        return None
    table, column, ref = representation["table"], binding["column"].lower(), binding["ref"]
    others = [(r, b) for r, b in view.attribute_bindings(ref) if r is not representation]
    if binding["to"] == "attribute" and not others:
        return None
    about: dict = {"table": table, "column": column, "attribute": ref}
    if len([b for b in representation.get("bindings") or []
            if b.get("ref") == ref and b.get("to") == binding["to"]]) != 1:
        return _skip("agreement", about, "attribute_column_ambiguous")
    if binding["to"] == "attribute":
        own = _instance_key(view, representation)
        if isinstance(own, str):
            return _skip("agreement", about, own)
        key, key_columns = own[0], [own[1], *own[2]]
    else:
        via = next((b for b in representation.get("bindings") or []
                    if b["column"].lower() == binding["via"].lower()
                    and b.get("to") == "foreign_identifier"), None)
        if via is None:
            return _skip("agreement", about, "via_not_foreign_identifier")
        key = via["ref"]
        identifier = view.identifier(key)
        if identifier is None:
            return _skip("agreement", about, "identifier_unknown")
        if _per(identifier):
            return _skip("agreement", about, "identifier_scoped_per")
        by = _by_columns(identifier, table)
        if by is None:
            return _skip("agreement", about, "scope_columns_missing")
        key_columns = [via["column"].lower(), *by]
    peers = []
    for r, b in others:
        if len([x for x in r.get("bindings") or []
                if x.get("ref") == ref and x.get("to") == "attribute"]) != 1:
            continue
        found = _instance_key(view, r, key)
        if not isinstance(found, str) and 1 + len(found[2]) == len(key_columns):
            peers.append((r, b, [found[1], *found[2]]))
    if binding["to"] == "attribute":
        peers.append((representation, binding, key_columns))
    peers.sort(key=lambda p: (p[0].get("kind") != "core", p[0]["table"]))
    if not peers:
        return _skip("agreement", about, "no_table_keyed_by_its_identifier")
    if peers[0][0] is representation:
        if len(peers) == 1:
            return _skip("agreement", about, "no_table_keyed_by_its_identifier")
        return None  # the one the others are compared with
    anchor, anchor_binding, anchor_key = peers[0]
    if any(binding.get(k) != anchor_binding.get(k) for k in _STORED):
        return _skip("agreement", about, "stored_another_way")
    about.update(key=key_columns, against={"table": anchor["table"],
                                           "column": anchor_binding["column"].lower(),
                                           "key": anchor_key})
    return Target("agreement", about)


# ------------------------------------------------------------------ the SQL


@dataclass(frozen=True)
class Probe:
    """One generated item (before the query checks)."""

    target: Target
    sql: str
    partitions: list[dict]
    reads_all: list[dict]
    columns: tuple[str, ...]
    skips: tuple[dict, ...] = ()  # parts of the target the query leaves out

    def item(self) -> dict:
        kind = self.target.kind
        return {
            "id": self.target.id,
            "kind": kind,
            "about": self.target.about,
            "sql": self.sql,
            "engine": ENGINE,
            "columns": list(self.columns),
            "partitions": self.partitions,
            "reads_all": self.reads_all,
            "how_to_read": HOW_TO_READ[kind].format(engine=ENGINE)
            + (PER_HOW_TO_READ if self.target.about.get("per") else ""),
        }


class _Skip(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def tables_read(kind: str, about: Mapping) -> list[str]:
    """The tables a probe reads, the one it is about first."""
    tables = [about["table"]]
    if kind in ("reference", "overlap"):
        tables += [entry["table"] for entry in about["reference"]]
    elif kind == "lookup":
        tables += [entry["table"] for entry in about["lookup"]]
    elif kind == "agreement":
        tables.append(about["against"]["table"])
    return list(dict.fromkeys(tables))


def read_through(kind: str, about: Mapping) -> set[str]:
    """The tables a probe reads up to the day (``<=`` on each date partition) rather than on
    it: a lookup's dictionary tables -- every code still held in a partition up to the day,
    whether a partition holds all codes or the day's new ones. That is every code only when
    each partition is whole or none has been removed."""
    return {entry["table"] for entry in about["lookup"]} if kind == "lookup" else set()


def render(target: Target, facts: Mapping[str, TableFacts], dates: Mapping[str, str],
           prefix: str | None = None) -> Probe | str:
    """The probe's SQL over ``facts`` (bare ``db.table`` -> ``TableFacts``), or the reason
    there is none. ``dates`` maps each date partition column to its placeholder name
    (``dt`` -> ``dt`` writes ``dt = '${dt}'``); ``prefix`` goes before every table name."""
    from . import report_probes

    of_report = target.kind in report_probes.REPORT_KINDS
    try:
        partitions, reads_all, filters = [], [], {}
        through = read_through(target.kind, target.about)
        for table in tables_read(target.kind, target.about):
            dated, whole = _read(table, facts, dates)
            if of_report:
                report_probes.one_period(target.about, dated, whole)
                whole = []  # the others are pinned by the view
            op = "<=" if table in through else "="
            filters[table] = [f"{c} {op} '${{{dates[c]}}}'" for c in dated]
            partitions += [{"table": table, "column": c, "want": f"${{{dates[c]}}}",
                            **({"op": op} if op != "=" else {})} for c in dated]
            reads_all += [{"table": table, "column": c} for c in whole]

        def where(table: str, extra: Iterable[str] = ()) -> str:
            conditions = [*filters[table], *extra]
            return f" WHERE {' AND '.join(conditions)}" if conditions else ""

        whole = {t: [r["column"] for r in reads_all if r["table"] == t] for t in filters}
        read = _Read(where, whole)
        if of_report:
            sql, columns, skips = report_probes.sql(target.kind, target.about, facts, read, prefix)
        else:
            sql, columns, skips = _SQL[target.kind](target.about, facts, read, prefix), \
                COLUMNS[target.kind], []
    except _Skip as skip:
        return skip.reason
    return Probe(target, sql, partitions, reads_all, columns, tuple(skips))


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
    per = about.get("per") or []
    holder = _need(facts, table, [column, *per], by)
    references = [(entry["table"], entry["column"], entry["by"], entry.get("per") or [], [])
                  for entry in about["reference"]]
    return _match_sql(table, column, by, per, holder, references, facts, read, prefix)


_WHOLE_NUMBER = re.compile(r"-?[0-9]+")


def _lookup_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column = about["table"], about["column"]
    holder = _need(facts, table, [column])
    dictionaries, types = [], [holder.columns[column]]
    for entry in about["lookup"]:
        found = _need(facts, entry["table"], [entry["column"], *entry["filter"]])
        types.append(found.columns[entry["column"]])
        conditions = []
        for name, value in entry["filter"].items():
            # an integer column against a whole number as written; any other as text
            literal = value if _family(found.columns[name]) == "integer" and \
                _WHOLE_NUMBER.fullmatch(value) else f"'{value}'"
            conditions.append(f"{name} = {literal}")
        dictionaries.append((entry["table"], entry["column"], [], [], conditions))
    if len(set(_comparable(types))) > 1:
        # one value not found is reported: no cast (1 is no '01' as text, yet joins as a number)
        raise _Skip("code_types_differ")
    return _match_sql(table, column, [], [], holder, dictionaries, facts, read, prefix)


def _comparable(types: list[str | None]) -> list[str]:
    """The key families of ``types``: integer or text, else the probe is skipped."""
    families = [_family(t) for t in types]
    if None in families:
        raise _Skip("column_type_unknown")
    if not set(families) <= {"integer", "text"}:
        raise _Skip("key_types_incomparable")
    return families


def _match_sql(table: str, column: str, by: list[str], per: list[str], holder: TableFacts,
               references: list[tuple], facts, read: _Read, prefix) -> str:
    """The keys of ``table.column`` (with its ``by`` and ``per`` columns) against the keys of
    every ``(table, column, by, per, conditions)`` of ``references``, read on one day."""
    types = [holder.columns[column]]
    for name, key, scope, parents, _ in references:
        types.append(_need(facts, name, [key, *parents], scope).columns[key])
    families = _comparable(types)
    mixed = len(set(families)) > 1

    def key(name: str, family: str) -> str:
        return f"CAST({name} AS STRING)" if mixed and family == "integer" else name

    parent_families = []
    for n, own in enumerate(per):
        found = _comparable([holder.columns[own]] + [facts[r[0]].columns[r[3][n]] for r in references])
        parent_families.append((found, len(set(found)) > 1))

    def parent(name: str, n: int, side: int) -> str:
        found, cast = parent_families[n]
        return f"CAST({name} AS STRING)" if cast and found[side] == "integer" else name

    scope = [f"s{n}" for n in range(1, len(by) + 1)]
    parents = [f"p{n}" for n in range(1, len(per) + 1)]
    selects = []
    for side, ((name, ref_key, ref_by, ref_per, conditions), family) in enumerate(
            zip(references, families[1:]), 1):
        outputs = [f"{key(ref_key, family)} AS k"]
        outputs += [f"{c} AS {s}" for c, s in zip(ref_by, scope)]
        outputs += [f"{parent(c, n, side)} AS {p}" for n, (c, p) in enumerate(zip(ref_per, parents))]
        present = [f"{ref_key} IS NOT NULL", *[f"{c} IS NOT NULL" for c in ref_per], *conditions]
        selects.append(f"SELECT DISTINCT {', '.join(outputs)} FROM "
                       f"{_name(name, prefix)}{read.where(name, present)}")
    held_key = key(column, families[0])
    if per:  # no parent, no key: the row counts, its key does not
        held_key = (f"CASE WHEN {' AND '.join(f'{c} IS NOT NULL' for c in per)} "
                    f"THEN {held_key} END")
    held_outputs = [f"{held_key} AS k"]
    held_outputs += [f"{c} AS {s}" for c, s in zip(by, scope)]
    held_outputs += [f"{parent(c, n, 0)} AS {p}" for n, (c, p) in enumerate(zip(per, parents))]
    groups = [held_key, *by, *[parent(c, n, 0) for n, c in enumerate(per)]]
    on = " AND ".join(["held.k = refs.k", *[f"held.{s} = refs.{s}" for s in scope + parents]])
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


_EXACT = {"integer": "number", "decimal": "number", "text": "text", "date": "date",
          "timestamp": "timestamp", "boolean": "boolean"}
_DECIMAL = re.compile(r"(decimal|numeric)(\(\s*[0-9]+\s*(,\s*[0-9]+\s*)?\))?")
_INEXACT = re.compile(r"(float|double|real)")


def _value_family(type_name: str | None) -> str | None:
    """How a value compares: ``number`` (integers and decimals, by value), ``text`` (as
    written), ``date``, ``timestamp``, ``boolean``; ``inexact`` (float, double) and
    ``other`` (``char(n)`` pads) do not."""
    if type_name is None:
        return None
    text = type_name.strip().lower()
    family = _family(text)
    if family == "integer" or _DECIMAL.fullmatch(text):
        return "number"
    if family == "text":
        return "text"
    if _INEXACT.fullmatch(text):
        return "inexact"
    return _EXACT.get(text, "other")


def _agreement_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column, key = about["table"], about["column"], about["key"]
    against = about["against"]
    held = _need(facts, table, [column, *key])
    other = _need(facts, against["table"], [against["column"], *against["key"]])
    families = _comparable([held.columns[key[0]], other.columns[against["key"][0]]])
    mixed = len(set(families)) > 1

    def key_of(name: str, family: str) -> str:
        return f"CAST({name} AS STRING)" if mixed and family == "integer" else name

    values = [_value_family(held.columns[column]), _value_family(other.columns[against["column"]])]
    if None in values:
        raise _Skip("column_type_unknown")
    if "inexact" in values:
        raise _Skip("value_types_inexact")
    if values[0] != values[1] or values[0] == "other":
        raise _Skip("value_types_incomparable")
    scope = [f"s{n}" for n in range(1, len(key))]
    held_outputs = [f"{key_of(key[0], families[0])} AS k",
                    *[f"{c} AS {s}" for c, s in zip(key[1:], scope)], f"{column} AS v"]
    anchor_key = key_of(against["key"][0], families[1])
    anchor_outputs = [f"{anchor_key} AS k",
                      *[f"{c} AS {s}" for c, s in zip(against["key"][1:], scope)],
                      f"MAX({against['column']}) AS v"]
    groups = [anchor_key, *against["key"][1:]]
    on = " AND ".join(f"held.{s} = anchor.{s}" for s in ["k", *scope])
    anchor_present = f"{against['key'][0]} IS NOT NULL"
    held_present = f"{key[0]} IS NOT NULL"
    return (
        f"WITH anchor AS (SELECT {', '.join(anchor_outputs)} "
        f"FROM {_name(against['table'], prefix)}{read.where(against['table'], [anchor_present])} "
        f"GROUP BY {', '.join(groups)} HAVING COUNT(*) = 1) "
        "SELECT COUNT(*) AS rows, "
        "COUNT(CASE WHEN held.v IS NULL AND anchor.v IS NULL THEN 1 END) AS both_null, "
        "COUNT(CASE WHEN held.v IS NULL AND anchor.v IS NOT NULL "
        "OR held.v IS NOT NULL AND anchor.v IS NULL THEN 1 END) AS one_null, "
        "COUNT(CASE WHEN held.v = anchor.v THEN 1 END) AS equal, "
        "COUNT(CASE WHEN held.v <> anchor.v THEN 1 END) AS differ "
        f"FROM (SELECT {', '.join(held_outputs)} FROM {_name(table, prefix)}"
        f"{read.where(table, [held_present])}) AS held "
        f"JOIN anchor ON {on}"
    )


def _fanout_sql(about: Mapping, facts, read: _Read, prefix) -> str:
    table, column, by = about["table"], about["column"], about["by"]
    holder, per = about["holder"]["columns"], about.get("per") or []
    _need(facts, table, [column, *holder, *per], by)
    keys = [f"{column} AS k", *[f"{c} AS s{n}" for n, c in enumerate(by, 1)],
            *[f"{c} AS p{n}" for n, c in enumerate(per, 1)]]
    holders = [f"{c} AS h{n}" for n, c in enumerate(holder, 1)]
    groups = ["k", *[f"s{n}" for n in range(1, len(by) + 1)],
              *[f"p{n}" for n in range(1, len(per) + 1)]]
    not_null = [f"{c} IS NOT NULL" for c in dict.fromkeys([column, *per, *holder])]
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
    "overlap": _reference_sql,
    "lookup": _lookup_sql,
    "agreement": _agreement_sql,
}


# ------------------------------------------------------------------ the file


def generate(
    document: Mapping,
    facts: Mapping[str, TableFacts],
    dates: Mapping[str, str],
    *,
    kinds: Iterable[str] = KINDS + SKIPPED_ONLY,
    tables: Iterable[str] | None = None,
    relations: Iterable[str] | None = None,
    prefix: str | None = None,
    categories: Iterable[str] | None = None,
) -> tuple[list[Probe], list[dict]]:
    """The probes the catalog and the facts allow, and every target skipped with its reason,
    filtered to ``kinds``, ``tables`` (the table a probe is about), ``relations`` (a
    reference or fanout whose column carries one of them; other kinds dropped) and
    ``categories`` (an agreement whose attribute has one of them; other kinds kept)."""
    view = _View(document)
    wanted_categories = set(categories) if categories is not None else None
    kinds, wanted_tables = set(kinds), set(tables) if tables is not None else None
    carriers = _carriers(view, set(relations)) if relations is not None else None
    targets, skipped = plan(document)

    def keep(kind: str, about: Mapping) -> bool:
        if kind not in kinds:
            return False
        if wanted_tables is not None and about.get("table") not in wanted_tables:
            return False
        if wanted_categories is not None and kind == "agreement" and \
                attribute_category(view, about) not in wanted_categories:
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
            skips += [s for s in found.skips if s not in skips]
    return probes, skips


def attribute_category(view: _View, about: Mapping) -> str | None:
    """The category of the attribute an agreement compares (None for one listed skipped by
    name only)."""
    entry = view.index.get(about.get("attribute"))
    return entry.obj.get("category") if entry is not None and entry.type == "attribute" else None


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
