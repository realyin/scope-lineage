"""Stage two: every reference exists and points at the right kind of object.

Runs only on a catalog whose files all passed their schemas, so each rule may read the
fields its schema requires without guarding them. Every rule reports under its own name;
the names are the ones ``docs/*/ontology-catalog.md`` lists.
"""

from __future__ import annotations

from collections import Counter

from .index import Index, binding_carries, build_index, derived_relation_id, folded_name, grain_of, named_by
from .model import Catalog, Finding
from .reports import report_findings


class _Checks:
    def __init__(self, index: Index) -> None:
        self.index = index
        self.findings: list[Finding] = []

    def fail(self, rule: str, file: str, at, message: str) -> None:
        self.findings.append(Finding(rule, file, at, message))

    def expect(self, rule, file, at, ref, types, what: str, kinds=None) -> bool:
        """``ref`` must be one of ``types`` (and, for a concept, one of ``kinds``)."""
        ok = self.index.is_type(ref, *types)
        if ok and kinds is not None:
            ok = self.index.concept_kind(ref) in kinds
        if not ok:
            self.fail(rule, file, at, f"{ref!r} {_describe(self.index, ref)}; expected {what}")
        return ok


def _describe(index: Index, ref) -> str:
    entry = index.get(ref)
    if entry is None:
        return "does not exist"
    noun = index.concept_kind(ref) or entry.type.replace("_", " ")
    return f"is {'an' if noun[0] in 'aeiou' else 'a'} {noun}"


def check_references(catalog: Catalog) -> list[Finding]:
    index = build_index(catalog)
    checks = _Checks(index)
    for file, identifier in catalog.records("identifiers"):
        _identifier(checks, file, identifier)
    for file, code_set in catalog.records("code_sets"):
        _code_set(checks, file, code_set)
    for file, concept in catalog.records("concepts"):
        _concept(checks, file, concept)
    for file, relation in catalog.records("relations"):
        _relation(checks, file, relation)
    for file, constraint in catalog.records("constraints"):
        checks.expect(
            "constraint_on", file, constraint["id"], constraint["on"],
            ("concept", "attribute", "relation", "identifier"),
            "a concept, attribute, relation or identifier",
        )
    for file, metric in catalog.records("metrics"):
        _metric(checks, file, metric)
    for file, term in catalog.records("terms"):
        if index.get(term["refers_to"]) is None:
            checks.fail("term_refers_to", file, term["term"], f"{term['refers_to']!r} does not exist")
    _representations(checks, catalog)
    _replacements(checks, catalog)
    _variants(checks, catalog)
    checks.findings += report_findings(catalog, index)
    _derived_ids(checks, catalog)
    return index.findings + checks.findings


# --- replacements ----------------------------------------------------------------------


def _replacements(checks: _Checks, catalog: Catalog) -> None:
    """``replaced_by`` names another object of the same kind, only on a deprecated object,
    and following it from any object comes to an end."""
    held = []  # (file, object, its type, its status)
    for file, concept in catalog.records("concepts"):
        held.append((file, concept, "concept", concept.get("status")))
        for attribute in concept.get("attributes") or []:
            held.append((file, attribute, "attribute", attribute.get("status", concept.get("status"))))
    held += [(file, metric, "metric", metric.get("status")) for file, metric in catalog.records("metrics")]
    next_of = {obj["id"]: obj["replaced_by"] for _f, obj, _t, _s in held if "replaced_by" in obj}
    for file, obj, kind, status in held:
        if "replaced_by" not in obj:
            continue
        at, ref = obj["id"], obj["replaced_by"]
        if status != "deprecated":
            checks.fail("replaced_by", file, at, "replaced_by is only said of a deprecated object")
        noun = f"{'an' if kind == 'attribute' else 'a'} {kind}"
        if checks.expect("replaced_by", file, at, ref, (kind,), noun):
            seen = [at]
            while ref in next_of and ref not in seen:
                seen.append(ref)
                ref = next_of[ref]
            if ref in seen:
                checks.fail("replaced_by", file, at, f"replaced_by goes round in a circle at {ref!r}")


def _variants(checks: _Checks, catalog: Catalog) -> None:
    """``variant_of`` names the metric this one differs from, and ends at one that is no variant."""
    base_of = {m["id"]: m["variant_of"]["metric"] for _file, m in catalog.records("metrics") if "variant_of" in m}
    for file, metric in catalog.records("metrics"):
        at, ref = metric["id"], base_of.get(metric["id"])
        if ref is None or not checks.expect("metric_variant", file, at, ref, ("metric",), "a metric"):
            continue
        seen = [at]
        while ref in base_of and ref not in seen:
            seen.append(ref)
            ref = base_of[ref]
        if ref in seen:
            checks.fail("metric_variant", file, at, f"variant_of goes round in a circle at {ref!r}")


# --- identifiers and code sets ---------------------------------------------------------


def _identifier(checks: _Checks, file: str, identifier: dict) -> None:
    at = identifier["id"]
    checks.expect(
        "identifier_identifies", file, at, identifier["identifies"],
        ("concept",), "an entity or an event", kinds=("entity", "event"),
    )
    scope = identifier["scope"]
    for concept in scope.get("per", []) if isinstance(scope, dict) else []:
        checks.expect("identifier_scope", file, at, concept, ("concept",), "a concept")
    arises = identifier.get("arises_when")
    if isinstance(arises, dict) and "state" in arises:
        _state_reference(checks, file, at, arises["state"])
    for mapping in identifier.get("maps_to") or []:
        checks.expect(
            "identifier_maps_to", file, at, mapping["identifier"], ("identifier",), "an identifier"
        )


def _state_reference(checks: _Checks, file: str, at: str, reference: str) -> None:
    concept_id, _, value = reference.partition("#")
    entry = checks.index.get(concept_id)
    states = entry.obj.get("states") if entry and entry.type == "concept" else None
    if states is None:
        checks.fail("identifier_state", file, at, f"{concept_id!r} is not a concept with states")
    elif value not in {str(v["value"]) for v in states["values"]}:
        checks.fail("identifier_state", file, at, f"{concept_id!r} has no state {value!r}")


def _code_set(checks: _Checks, file: str, code_set: dict) -> None:
    counts = Counter(str(value["value"]) for value in code_set["values"])
    for value, count in sorted(counts.items()):
        if count > 1:
            checks.fail(
                "duplicate_code_value", file, code_set["id"], f"value {value!r} is listed {count} times"
            )
    if "members_of" in code_set:
        checks.expect(
            "code_set_members_of", file, code_set["id"], code_set["members_of"], ("concept",), "a concept"
        )
        if code_set.get("value_kind") != "label":
            checks.fail(
                "code_set_members_of", file, code_set["id"],
                "members_of is said of labels: write value_kind: label, or leave it out",
            )


# --- concepts --------------------------------------------------------------------------


def _concept(checks: _Checks, file: str, concept: dict) -> None:
    at = concept["id"]
    checks.expect("concept_domain", file, at, concept["domain"], ("domain",), "a domain")
    for identifier in concept.get("identifiers") or []:
        checks.expect("concept_identifier", file, at, identifier, ("identifier",), "an identifier")
    primary = concept.get("primary_identifier")
    if primary is not None and primary not in (concept.get("identifiers") or []):
        checks.fail("primary_identifier", file, at, f"{primary!r} is not in this concept's identifiers")
    if concept["kind"] == "role":
        _role(checks, file, concept)
    if concept["kind"] == "event":
        _event(checks, file, concept)
    if "states" in concept:
        _states(checks, file, concept)
    for attribute in concept.get("attributes") or []:
        _synonyms(checks, file, attribute)
        _contrasts(checks, file, attribute)
        if "code_set" in attribute:
            checks.expect(
                "attribute_code_set", file, attribute["id"], attribute["code_set"],
                ("code_set",), "a code set",
            )
            if attribute.get("free_text"):
                checks.fail(
                    "attribute_free_text", file, attribute["id"],
                    "free_text says its values cannot be listed, and code_set names a list of them",
                )


def _synonyms(checks: _Checks, file: str, attribute: dict) -> None:
    """Another name is another one: neither the attribute's own nor one already listed."""
    seen = {folded_name(attribute["name"])}
    for name in attribute.get("synonyms") or []:
        if folded_name(name) in seen:
            checks.fail(
                "attribute_synonyms", file, attribute["id"],
                f"{name!r} is the attribute's own name, or is listed twice",
            )
        seen.add(folded_name(name))


def _contrasts(checks: _Checks, file: str, attribute: dict) -> None:
    """A measure tells itself apart from other measures, each once."""
    at, seen = attribute["id"], set()
    contrasts = attribute.get("contrasts") or []
    if contrasts and attribute["category"] != "measure":
        checks.fail("attribute_contrasts", file, at, "contrasts is said of a measure")
        return
    for contrast in contrasts:
        other = contrast["with"]
        if other == at:
            checks.fail("attribute_contrasts", file, at, "contrasts names the attribute itself")
        elif other in seen:
            checks.fail("attribute_contrasts", file, at, f"{other!r} is listed twice; say it in one sentence")
        elif not checks.index.is_measure(other):
            what = "is no measure" if checks.index.is_type(other, "attribute") else _describe(checks.index, other)
            checks.fail("attribute_contrasts", file, at, f"{other!r} {what}; expected another measure attribute")
        seen.add(other)


def _role(checks: _Checks, file: str, role: dict) -> None:
    at = role["id"]
    checks.expect("role_player", file, at, role["player"], ("concept",), "an entity", kinds=("entity",))
    checks.expect("role_context", file, at, role["context"], ("domain",), "a domain")


def _event(checks: _Checks, file: str, event: dict) -> None:
    at = event["id"]
    for participant in event["participants"]:
        checks.expect(
            "event_participant", file, at, participant["concept"],
            ("concept",), "an entity or a role", kinds=("entity", "role"),
        )
    names = Counter(participant["role_name"] for participant in event["participants"])
    for name, count in sorted(names.items()):
        if count > 1:
            checks.fail("duplicate_role_name", file, at, f"role_name {name!r} is used {count} times")
    if event["occurred_at"] not in checks.index.attributes_of(at):
        checks.fail(
            "event_occurred_at", file, at,
            f"{event['occurred_at']!r} is not one of this event's own attributes",
        )


def _states(checks: _Checks, file: str, concept: dict) -> None:
    at, states = concept["id"], concept["states"]
    if states["attribute"] not in checks.index.attributes_of(at):
        checks.fail(
            "state_attribute", file, at,
            f"{states['attribute']!r} is not one of this concept's own attributes",
        )
    values = {str(value["value"]) for value in states["values"]}
    for transition in states.get("transitions") or []:
        checks.expect(
            "state_event", file, at, transition["event"], ("concept",), "an event", kinds=("event",)
        )
        for end in ("from", "to"):
            if str(transition[end]) not in values:
                checks.fail(
                    "state_value", file, at,
                    f"transition {end} {transition[end]!r} is not one of the states",
                )


def _relation(checks: _Checks, file: str, relation: dict) -> None:
    for end in ("from", "to"):
        checks.expect(
            "relation_endpoint", file, relation["id"], relation[end], ("concept",), "a concept"
        )


# --- metrics ---------------------------------------------------------------------------


def _metric(checks: _Checks, file: str, metric: dict) -> None:
    """A metric counts or adds up instances of a concept, over one of its attributes,
    broken down by attributes or by the concepts linked to it, scoped by constraints."""
    at = metric["id"]
    on = metric["on"]
    on_ok = checks.expect("metric_on", file, at, on, ("concept",), "a concept")
    owners = _metric_attribute_owners(checks.index, on) if on_ok else None
    if "measure" in metric and checks.expect(
        "metric_measure", file, at, metric["measure"], ("attribute",), "an attribute"
    ):
        _metric_attribute_owned(checks, file, at, "metric_measure", metric["measure"], on, owners)
    for dimension in metric.get("dimensions") or []:
        if not checks.expect(
            "metric_dimension", file, at, dimension, ("attribute", "concept"),
            "an attribute, or a concept linked to what the metric is on",
        ):
            continue
        if checks.index.is_type(dimension, "concept") and dimension not in checks.index.linked_concepts(on):
            checks.fail(
                "metric_dimension", file, at,
                f"{dimension!r} is neither a participant of {on} nor linked to it by a relation",
            )
        elif checks.index.is_type(dimension, "attribute"):
            _metric_attribute_owned(checks, file, at, "metric_dimension", dimension, on, owners)
    for constraint in metric.get("constraints") or []:
        checks.expect("metric_constraint", file, at, constraint, ("constraint",), "a constraint")


def _metric_attribute_owners(index: Index, on: str) -> set[str]:
    """6.3-a (owner decision D3): the concepts whose attributes a metric on ``on`` may
    measure or break down by -- ``on`` and every concept linked to it, each with its
    player when it is a role (a role's tables bind its player's attributes as their own)."""
    owners: set[str] = set()
    for concept in {on} | index.linked_concepts(on):
        owners.update(index.binding_owners(concept) or (concept,))
    return owners


def _metric_attribute_owned(checks, file, at, rule, attribute, on, owners) -> None:
    if owners is None:
        return  # `on` is broken; reported above
    owner = checks.index.get(attribute).owner
    if owner not in owners:
        checks.fail(
            rule, file, at,
            f"{attribute!r} is an attribute of {owner}, which is neither {on} nor linked to it",
        )


# --- mapping ---------------------------------------------------------------------------


def _representations(checks: _Checks, catalog: Catalog) -> None:
    # Hive table names ignore case, and so do `build`, `merge` and `digest`.
    seen: dict[str, tuple[str, str]] = {}
    for file, representation in catalog.records("mapping"):
        table = representation["table"]
        if table.lower() in seen:
            first_file, first = seen[table.lower()]
            spelled = f" (as {first})" if first != table else ""
            checks.fail("duplicate_table", file, table, f"already represented in {first_file}{spelled}")
            continue
        seen[table.lower()] = (file, table)
        _representation(checks, file, representation)


def _representation(checks: _Checks, file: str, representation: dict) -> None:
    table = representation["table"]
    concept_ok = checks.expect(
        "representation_concept", file, table, representation["concept"], ("concept",), "a concept"
    )
    for identifier in representation["grain"]["identifiers"]:
        checks.expect(
            "representation_grain", file, table, identifier, ("identifier",), "an identifier"
        )
    columns = Counter(binding["column"] for binding in representation["bindings"])
    for column, count in sorted(columns.items()):
        if count > 1:
            checks.fail("duplicate_column", file, f"{table}.{column}", f"bound {count} times")
    _inner_snapshot(checks, file, representation)
    _repeats_over(checks, file, representation)
    owners = checks.index.binding_owners(representation["concept"]) if concept_ok else None
    if owners is None:
        return  # no concept to judge the bindings against; reported above
    by_column = {b["column"]: b for b in reversed(representation["bindings"])}
    for binding in representation["bindings"]:
        at = f"{table}.{binding['column']}"
        _binding(checks, file, at, binding, owners, by_column)


def _inner_snapshot(checks: _Checks, file: str, representation: dict) -> None:
    """The column that tells apart the copies inside one partition is bound, and is not the
    partition itself: naming ``dt`` here would leave the table with no column to pin twice."""
    if "inner_snapshot" not in representation:
        return
    column = representation["inner_snapshot"]["column"]
    at = f"{representation['table']}.{column}"
    roles = {b["column"].casefold(): b.get("time_role") for b in representation["bindings"]}
    if column.casefold() not in roles:
        checks.fail("inner_snapshot", file, at, "inner_snapshot names a column with no binding")
    elif roles[column.casefold()] == "partition":
        checks.fail("inner_snapshot", file, at, "inner_snapshot names the partition column itself")
    elif "partition" not in roles.values():
        checks.fail(
            "inner_snapshot", file, at,
            "inner_snapshot needs the partition the copies are in: no binding has time_role partition",
        )


def _repeats_over(checks: _Checks, file: str, representation: dict) -> None:
    """Said of a measure's column, and naming columns of this table's grain: a column outside
    it tells no two rows apart. Where the grain is not spelled out in columns, only that the
    table has the column is checked; the rest is a warning (``repeats_over_grain_unknown``)."""
    bound = {b["column"].casefold() for b in representation["bindings"]}
    grain, whole = grain_of(representation)
    for binding in representation["bindings"]:
        if "repeats_over" not in binding:
            continue
        at = f"{representation['table']}.{binding['column']}"
        if binding["to"] not in ("attribute", "foreign_attribute") or not checks.index.is_measure(binding.get("ref")):
            checks.fail("binding_repeats_over", file, at, "repeats_over is said of a column holding a measure")
            continue
        for column in binding["repeats_over"]:
            if column.casefold() not in bound:
                checks.fail("binding_repeats_over", file, at, f"{column!r} is not a column of this table")
            elif whole and column.casefold() not in grain:
                checks.fail(
                    "binding_repeats_over", file, at,
                    f"{column!r} is not in this table's grain ({', '.join(sorted(grain))})",
                )


def _binding(checks: _Checks, file: str, at: str, binding: dict, owners, by_column) -> None:
    to, ref = binding["to"], binding.get("ref")
    index = checks.index
    for code_set in binding.get("code_sets") or []:
        checks.expect("binding_code_set", file, at, code_set, ("code_set",), "a code set")
    _binding_code_sets_by(checks, file, at, binding)
    _binding_holds(checks, file, at, binding)
    own_ids = set().union(*(index.identifiers_of(owner) for owner in owners))
    if to == "attribute":
        allowed = set().union(*(index.attributes_of(owner) for owner in owners))
        if ref not in allowed:
            checks.fail("binding_attribute", file, at, f"{ref!r} {_not_own(index, ref, 'attribute')}")
    elif to == "identifier" and ref not in own_ids:
        checks.fail("binding_identifier", file, at, f"{ref!r} {_not_own(index, ref, 'identifier')}")
    elif to == "foreign_identifier":
        _foreign_identifier(checks, file, at, ref, owners)
        if "relation" in binding and index.is_type(ref, "identifier"):
            _binding_relation(checks, file, at, ref, binding["relation"], owners)
    elif to == "foreign_attribute":
        _foreign_attribute(checks, file, at, binding, owners, by_column)


def _binding_code_sets_by(checks: _Checks, file: str, at: str, binding: dict) -> None:
    """How a list of code sets is read is said of a list: ``source`` of two sets or more
    (over one set it reads the same as ``lookup``)."""
    if "code_sets_by" not in binding:
        return
    by, count = binding["code_sets_by"], len(binding.get("code_sets") or [])
    if count == 0:
        checks.fail("binding_code_sets_by", file, at, f"code_sets_by {by!r} but names no code_sets")
    elif by == "source" and count < 2:
        checks.fail(
            "binding_code_sets_by", file, at,
            f"code_sets_by 'source' needs at least two code_sets, names {count}",
        )


def _binding_holds(checks: _Checks, file: str, at: str, binding: dict) -> None:
    """A column storing a meaning or a key stores it *of* some code set, and a language is
    only said of a stored meaning.

    One exception: a meaning stored with the record (a name beside the code) of an
    attribute that has no code set at all by rule R1 -- no dictionary is known, and no
    other column names one. Once any column gives the attribute a code set, this one must
    name its own; a key always needs a code set to be a key of."""
    holds = binding.get("holds") or ["code"]
    if {"meaning", "key"} & set(holds) and not checks.index.held_code_sets(binding) and (
        "key" in holds or checks.index.attribute_code_set_ids(binding.get("ref"))
        or binding.get("to") not in ("attribute", "foreign_attribute")
    ):
        checks.fail(
            "binding_holds_code_set", file, at,
            f"holds {holds} but names no code_sets, and {binding.get('ref')!r} has no code_set",
        )
    if "lang" in binding and "meaning" not in holds:
        checks.fail("binding_lang", file, at, f"lang {binding['lang']!r} but holds {holds} has no meaning")


def _foreign_identifier(checks: _Checks, file: str, at: str, ref, owners) -> None:
    """Another concept's identifier -- or this concept's own, when a relation links the
    concept to itself (a renewal loan's column naming the loan it renews)."""
    index = checks.index
    if not index.is_type(ref, "identifier"):
        message = f"{ref!r} {_describe(index, ref)}; expected an identifier"
        checks.fail("binding_foreign_identifier", file, at, message)
        return
    selves = [owner for owner in owners if ref in index.identifiers_of(owner)]
    if selves and not any(index.has_self_relation(owner) for owner in selves):
        checks.fail(
            "self_reference_without_relation", file, at,
            f"{ref!r} identifies this table's own concept, and no relation runs from "
            f"{selves[0]} to itself",
        )


def _binding_relation(checks: _Checks, file: str, at: str, ref: str, relation_id, owners) -> None:
    """The relation a ``foreign_identifier`` column says it realises: one end the table's
    concept, the other the concept the column's identifier names -- and, for a column
    naming another instance of the table's own concept, a relation from it to itself."""
    index = checks.index
    ends = index.relation_ends(relation_id)
    if ends is None:
        message = f"{relation_id!r} {_describe(index, relation_id)}; expected a relation"
        checks.fail("binding_relation", file, at, message)
        return
    source, target = ends
    selves = [owner for owner in owners if ref in index.identifiers_of(owner)]
    if selves:
        if source != target or source not in selves:
            checks.fail(
                "binding_relation", file, at,
                f"{relation_id!r} runs from {source} to {target}; this column names another "
                f"instance of {selves[0]}, so expected a relation from {selves[0]} to itself",
            )
        return
    if not binding_carries(index, owners[0], ref, source, target):
        checks.fail(
            "binding_relation", file, at,
            f"{relation_id!r} runs from {source} to {target}; expected a relation between "
            f"{owners[0]} and {' or '.join(sorted(named_by(index, ref)))}",
        )




def _foreign_attribute(checks: _Checks, file: str, at: str, binding: dict, owners, by_column) -> None:
    """Another concept's attribute, repeated on this row next to that concept's identifier
    -- or the table's own concept's, when ``via`` names another instance of it (a renewal
    loan repeating the status of the loan it renews, next to that loan's number)."""
    index = checks.index
    ref, via = binding["ref"], binding["via"]
    owner = index.get(ref).owner if index.is_type(ref, "attribute") else None
    if owner is None or (owner in owners and not _names_another(index, by_column.get(via), owner)):
        reason = "belongs to this table's own concept" if owner else _describe(index, ref)
        message = f"{ref!r} {reason}; expected another concept's attribute"
        checks.fail("binding_foreign_attribute", file, at, message)
        return
    reason = _via_problem(index, by_column.get(via), owner)
    if reason:
        checks.fail(
            "binding_foreign_attribute_via", file, at,
            f"via {via!r} {reason}; expected a column of this table bound as "
            f"foreign_identifier to an identifier of {owner}",
        )


def _names_another(index: Index, target, owner: str) -> bool:
    """The ``via`` column holds another instance of ``owner`` itself: it is bound as
    ``foreign_identifier`` to an identifier of ``owner`` -- not of a role's player, whose
    other instance need not play the role."""
    return (
        target is not None
        and target["to"] == "foreign_identifier"
        and target["ref"] in index.identifiers_of(owner)
    )


def _via_problem(index: Index, target, owner: str):
    """Why the ``via`` column cannot name the instance of ``owner``, or None when it can."""
    if target is None:
        return "is not a column of this table"
    if target["to"] != "foreign_identifier":
        return f"is bound as {target['to']}"
    owners = index.binding_owners(owner) or (owner,)
    if target["ref"] not in set().union(*(index.identifiers_of(o) for o in owners)):
        return f"holds {target['ref']!r}, which does not identify {owner}"
    return None


def _not_own(index: Index, ref, what: str) -> str:
    if index.get(ref) is None:
        return "does not exist"
    return f"is not an {what} of the represented concept"


def _derived_ids(checks: _Checks, catalog: Catalog) -> None:
    """A participant becomes ``rel:<event>.<role_name>``; that id must be free."""
    for file, event in catalog.records("concepts"):
        for participant in event.get("participants") or []:
            derived = derived_relation_id(event["id"], participant["role_name"])
            entry = checks.index.get(derived)
            if entry is not None:
                checks.fail(
                    "duplicate_id", entry.file, derived,
                    f"also the id of the participation relation derived from {event['id']}",
                )
