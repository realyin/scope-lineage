"""The warnings: what a reviewer should look at, none of which fails the catalog."""

from __future__ import annotations

import unicodedata
from collections import defaultdict

from .index import binding_carries, build_index, grain_of, named_by
from .model import Catalog, Finding
from .reports import unbound_columns

# Every object that carries a status of its own (attributes and bindings inherit theirs).
STATUS_KINDS = (
    "domains",
    "identifiers",
    "code_sets",
    "concepts",
    "relations",
    "constraints",
    "metrics",
    "terms",
    "mapping",
    "reports",
)

# The sentence the drafting templates (skill scope-lineage-ontology, T5 and T6) tell the
# drafter to write in a measure's ``notes`` when the material gives no unit; the drafter
# then writes no ``unit``. The same literal is in that skill's ``catalog_check.py``.
UNIT_LEFT_TO_OWNER = "待 owner 确认：单位"


def status_counts(catalog: Catalog) -> dict[str, int]:
    counts = {"drafted": 0, "confirmed": 0, "deprecated": 0}
    for kind in STATUS_KINDS:
        for _file, obj in catalog.records(kind):
            status = obj.get("status", "drafted")
            if status in counts:
                counts[status] += 1
    return counts


def unknown_file_warnings(catalog: Catalog) -> list[Finding]:
    return [
        Finding("unknown_file", file, None, "not part of the catalog layout; ignored")
        for file in catalog.unknown_files
    ]


def soft_checks(catalog: Catalog) -> list[Finding]:
    return [
        *_drafted_ratio(catalog),
        *_concepts_without_definition(catalog),
        *_relations_without_name(catalog),
        *_empty_code_sets(catalog),
        *_code_sets_missing_the_attributes(catalog),
        *_held_forms_the_code_sets_lack(catalog),
        *_unmapped_bindings(catalog),
        *unbound_columns(catalog),
        *_grain_identifiers_unbound(catalog),
        *_repeats_over_an_unknown_grain(catalog),
        *_contrasts_told_twice(catalog),
        *_self_references_without_relation_named(catalog),
        *_relation_cardinalities_reversed(catalog),
        *_foreign_identifiers_without_relation(catalog),
        *_duplicate_attribute_names(catalog),
        *semantic_checks(catalog),
    ]


def _grain_identifiers_unbound(catalog: Catalog) -> list[Finding]:
    """6.3-a: a grain identifier no column of the table binds. A grain may well be made of
    another concept's identifiers (a summary keyed by loan number and period), so whose
    identifier it is is not checked -- only that the table holds it somewhere."""
    findings = []
    for file, representation in catalog.records("mapping"):
        bound = {
            binding.get("ref")
            for binding in representation.get("bindings") or []
            if binding.get("to") in ("identifier", "foreign_identifier")
        }
        for identifier in representation["grain"]["identifiers"]:
            if identifier not in bound:
                findings.append(Finding(
                    "grain_identifier_unbound", file, representation["table"],
                    f"grain identifier {identifier!r} is bound by no column of this table, "
                    "so the grain cannot be compared with the table's keys",
                ))
    return findings


def _repeats_over_an_unknown_grain(catalog: Catalog) -> list[Finding]:
    """A binding naming the columns its number repeats over, on a table whose grain the catalog
    does not spell out in columns: whether they are part of it cannot be checked."""
    findings = []
    for file, representation in catalog.records("mapping"):
        grain, whole = grain_of(representation)
        for binding in representation["bindings"] if not whole else []:
            unknown = [c for c in binding.get("repeats_over") or [] if c.casefold() not in grain]
            if unknown:
                findings.append(Finding(
                    "repeats_over_grain_unknown", file, f"{representation['table']}.{binding['column']}",
                    f"repeats_over names {', '.join(unknown)}, and the grain of this table is not written "
                    "as columns; write it, so the two can be compared",
                ))
    return findings


def _contrasts_told_twice(catalog: Catalog) -> list[Finding]:
    """Two measures that each say how they differ from the other. Readers show the sentence on
    both, so one is enough, and two written apart can disagree."""
    said: dict[tuple[str, str], str] = {}
    findings = []
    for file, concept in catalog.records("concepts"):
        for attribute in concept.get("attributes") or []:
            for contrast in attribute.get("contrasts") or []:
                here, other = attribute["id"], contrast["with"]
                said[here, other] = contrast["how"]
                if (other, here) in said:
                    findings.append(Finding(
                        "contrast_told_twice", file, here,
                        f"says of {other!r} {contrast['how']!r}, and {other!r} says of it {said[other, here]!r}; "
                        "keep one sentence, and see that they agree",
                    ))
    return findings


# --- semantic completeness: what the catalog leaves unsaid ------------------------------


def semantic_checks(catalog: Catalog) -> list[Finding]:
    """Places where the catalog's meaning is thinner than its own shape asks for."""
    return [
        *_state_attributes_without_states(catalog),
        *_measures_without_unit(catalog),
        *_zippers_without_validity(catalog),
        *_participations_without_event(catalog),
        *_generalization_cycles(catalog),
        *_relations_without_definition(catalog),
    ]


def _state_attributes_without_states(catalog: Catalog) -> list[Finding]:
    """An entity with a state attribute whose codes are known (a code set, by rule R1) and
    no ``states``: the life cycle the codes describe is never written down. Only an entity
    carries ``states`` (one state machine); an event's or a role's coded column has nowhere
    to put one."""
    index = build_index(catalog)
    findings = []
    for file, concept in catalog.records("concepts"):
        if concept.get("kind") != "entity" or "states" in concept:
            continue
        coded = [
            attribute["id"]
            for attribute in concept.get("attributes") or []
            if attribute.get("category") == "state" and index.attribute_code_set_ids(attribute["id"])
        ]
        if coded:
            findings.append(Finding(
                "state_attribute_without_states", file, concept["id"],
                f"state attribute(s) {', '.join(coded)} have a code set, and the concept "
                "has no states (values, transitions)",
            ))
    return findings


def unit_left_to_owner(attribute: dict) -> bool:
    """Whether the attribute's ``notes`` carry the sentence the drafting templates prescribe
    when the material gives no unit (``UNIT_LEFT_TO_OWNER``)."""
    notes = attribute.get("notes")
    if isinstance(notes, list):
        notes = "；".join(str(note) for note in notes)
    return UNIT_LEFT_TO_OWNER in str(notes or "")


def _measures_without_unit(catalog: Catalog) -> list[Finding]:
    """A measure with no unit, unless its notes say the unit is left to the owner: the
    material gave none, and a unit the drafter made up would read as a confirmed one."""
    return [
        Finding("measure_without_unit", file, attribute["id"], "a measure with no unit")
        for file, concept in catalog.records("concepts")
        for attribute in concept.get("attributes") or []
        if attribute.get("category") == "measure"
        and not str(attribute.get("unit") or "").strip()
        and not unit_left_to_owner(attribute)
    ]


def _zippers_without_validity(catalog: Catalog) -> list[Finding]:
    """A zipper table whose rows hold a validity window, and no column is said to open
    (``time_role: valid_from``) or close (``valid_to``) it."""
    findings = []
    for file, representation in catalog.records("mapping"):
        if representation.get("time") != "zipper":
            continue
        roles = {binding.get("time_role") for binding in representation["bindings"]}
        missing = [role for role in ("valid_from", "valid_to") if role not in roles]
        if missing:
            findings.append(Finding(
                "zipper_without_validity", file, representation["table"],
                f"a zipper table with no binding of time_role {' or '.join(missing)}",
            ))
    return findings


def _participations_without_event(catalog: Catalog) -> list[Finding]:
    index = build_index(catalog)
    return [
        Finding(
            "participation_without_event", file, relation["id"],
            f"a participation between {relation['from']} and {relation['to']}, neither an event",
        )
        for file, relation in catalog.records("relations")
        if relation["kind"] == "participation"
        and "event" not in (index.concept_kind(relation["from"]), index.concept_kind(relation["to"]))
    ]


def _generalization_cycles(catalog: Catalog) -> list[Finding]:
    """Each cycle of ``generalization`` relations once, named from its smallest concept."""
    parents: dict[str, set[str]] = {}
    files: dict[str, str] = {}
    for file, relation in catalog.records("relations"):
        if relation["kind"] == "generalization":
            parents.setdefault(relation["from"], set()).add(relation["to"])
            files.setdefault(relation["from"], file)
    findings, seen = [], set()
    for start in sorted(parents):
        path = _cycle_from(start, parents)
        if path is None or frozenset(path) in seen:
            continue
        seen.add(frozenset(path))
        findings.append(Finding(
            "generalization_cycle", files[start], start,
            "generalization runs in a circle: " + " -> ".join([*path, start]),
        ))
    return findings


def _cycle_from(start: str, parents: dict[str, set[str]]):
    """The shortest path ``start -> ... `` back to ``start``, or None; ties by id order."""
    queue, came = [[start]], set()
    while queue:
        path = queue.pop(0)
        for parent in sorted(parents.get(path[-1], ())):
            if parent == start:
                return path
            if parent not in came:
                came.add(parent)
                queue.append([*path, parent])
    return None


def _relations_without_definition(catalog: Catalog) -> list[Finding]:
    return [
        Finding("relation_without_definition", file, relation["id"], "has no definition")
        for file, relation in catalog.records("relations")
        if not str(relation.get("definition") or "").strip()
    ]


def _drafted_ratio(catalog: Catalog) -> list[Finding]:
    counts = status_counts(catalog)
    total = sum(counts.values())
    drafted = counts["drafted"]
    if not drafted:
        return []
    share = round(100 * drafted / total)
    return [
        Finding(
            "drafted_ratio", None, None,
            f"{drafted}/{total} objects ({share}%) are still drafted -- "
            "nothing an owner has not confirmed should be read as settled",
        )
    ]


def _concepts_without_definition(catalog: Catalog) -> list[Finding]:
    return [
        Finding("concept_without_definition", file, concept["id"], "has no definition")
        for file, concept in catalog.records("concepts")
        if not str(concept.get("definition") or "").strip()
    ]


def _relations_without_name(catalog: Catalog) -> list[Finding]:
    return [
        Finding("relation_without_name", file, relation["id"], "has no verb (name)")
        for file, relation in catalog.records("relations")
        if not str(relation.get("name") or "").strip()
    ]


def _empty_code_sets(catalog: Catalog) -> list[Finding]:
    """A code set that neither lists its values nor says where they live (``lookup``)."""
    return [
        Finding("empty_code_set", file, code_set["id"], "lists no values and has no lookup")
        for file, code_set in catalog.records("code_sets")
        if not code_set["values"] and "lookup" not in code_set
    ]


def _code_sets_missing_the_attributes(catalog: Catalog) -> list[Finding]:
    """A binding lists the code sets that translate its column, and the bound attribute's
    own code set is not among them: one of the two is probably wrong."""
    code_set_of = {
        attribute.get("id"): attribute.get("code_set")
        for _file, concept in catalog.records("concepts")
        for attribute in concept.get("attributes") or []
        if "code_set" in attribute
    }
    findings = []
    for file, representation in catalog.records("mapping"):
        for binding in representation["bindings"]:
            expected = code_set_of.get(binding.get("ref"))
            if "code_sets" in binding and expected and expected not in binding["code_sets"]:
                findings.append(Finding(
                    "binding_code_sets_miss_attribute", file,
                    f"{representation['table']}.{binding['column']}",
                    f"code_sets does not include {expected!r}, the code set of {binding['ref']}",
                ))
    return findings


def _held_forms_the_code_sets_lack(catalog: Catalog) -> list[Finding]:
    """A column said to hold keys, or meanings in one language, whose code sets have no
    key column, or no meaning column in that language: the catalog cannot translate it."""
    index = build_index(catalog)
    findings = []
    for file, representation in catalog.records("mapping"):
        for binding in representation["bindings"]:
            at = f"{representation['table']}.{binding['column']}"
            held = [
                index.get(code_set).obj
                for code_set in index.held_code_sets(binding)
                if index.is_type(code_set, "code_set")
            ]
            lookups = [code_set["lookup"] for code_set in held if "lookup" in code_set]
            keyed = any("key_column" in x for x in lookups) or any(
                "key" in value for code_set in held for value in code_set.get("values") or []
            )
            if "key" in (binding.get("holds") or []) and not keyed:
                findings.append(Finding(
                    "binding_key_without_key_column", file, at,
                    "holds key, and none of its code sets has a lookup with a key_column "
                    "or values carrying a key",
                ))
            langs = sorted({column.get("lang") or "" for x in lookups for column in x["meaning_columns"]})
            if "lang" in binding and lookups and binding["lang"] not in langs:
                findings.append(Finding(
                    "binding_lang_unknown", file, at,
                    f"lang {binding['lang']!r}, and its code sets' lookups have meaning columns "
                    f"only in {[lang for lang in langs if lang] or 'no language'}",
                ))
    return findings


def _self_references_without_relation_named(catalog: Catalog) -> list[Finding]:
    """A column naming another instance of its table's own concept, which has two or more
    relations to itself, and no ``relation`` saying which one the column realises: every
    page and query then attributes it to all of them."""
    index = build_index(catalog)
    findings = []
    for file, representation in catalog.records("mapping"):
        owners = index.binding_owners(representation["concept"]) or ()
        for binding in representation["bindings"]:
            if binding["to"] != "foreign_identifier" or "relation" in binding:
                continue
            selves = [owner for owner in owners if binding["ref"] in index.identifiers_of(owner)]
            candidates = sorted({r for owner in selves for r in index.self_relations(owner)})
            if len(candidates) >= 2:
                findings.append(Finding(
                    "self_reference_relation_unnamed", file,
                    f"{representation['table']}.{binding['column']}",
                    f"names another instance of {selves[0]}, which has {len(candidates)} "
                    f"relations to itself ({', '.join(candidates)}); say which one this "
                    "column realises with relation",
                ))
    return findings


_MANY = {"0..*", "1..*"}
_ONE = {"1", "0..1"}


def _relation_cardinalities_reversed(catalog: Catalog) -> list[Finding]:
    """A relation whose cardinality runs against the foreign identifiers that carry it.

    A column binding another concept's identifier as ``foreign_identifier`` names one
    instance of that concept per row: per one instance of the holder, at most one of the
    other. So when concept A's tables hold B's identifier and B's tables hold none of A's,
    a relation between A and B has A's end "many" and B's end "one" (each end counts
    *this* end per one instance of the other). Warned only when the cardinality says
    exactly the reverse. A binding that names the relation with ``relation`` decides
    alone; otherwise every binding between the two concepts counts. Foreign identifiers
    on both sides, or on neither, decide nothing.

    Known false alarm: a foreign identifier held only on the "one" side (a wide table's
    "latest such-and-such" column) while the "many" side binds none. The structure cannot
    tell this apart, so the message says to read the definition.
    """
    index = build_index(catalog)
    identifies = {key: entry.obj.get("identifies") for key, entry in index.of_type("identifier")}
    held: dict[tuple[str, str], str] = {}
    named: dict[str, dict[tuple[str, str], str]] = defaultdict(dict)
    for _file, representation in catalog.records("mapping"):
        for binding in representation.get("bindings") or []:
            target = identifies.get(binding.get("ref"))
            if binding.get("to") != "foreign_identifier" or not target:
                continue
            pair = (representation["concept"], target)
            column = f"{representation['table']}.{binding['column']}"
            held.setdefault(pair, column)
            if binding.get("relation"):
                named[binding["relation"]].setdefault(pair, column)
    findings = []
    for file, relation in catalog.records("relations"):
        ends = relation.get("from"), relation.get("to")
        if relation.get("kind") not in ("association", "composition") or ends[0] == ends[1]:
            continue
        carriers = named.get(relation.get("id")) or held
        forward, backward = carriers.get(ends), carriers.get(ends[::-1])
        if bool(forward) == bool(backward):
            continue
        cardinality = relation.get("cardinality") or {}
        said = str(cardinality.get("from")), str(cardinality.get("to"))
        holder, other = (ends if forward else ends[::-1])
        holder_said, other_said = (said if forward else said[::-1])
        if not (holder_said in _ONE and other_said in _MANY):
            continue
        how = "names the relation" if relation.get("id") in named else "inferred from the bindings"
        findings.append(Finding(
            "relation_cardinality_reversed", file, relation.get("id"),
            f"{forward or backward} holds {other}'s identifier ({how}): one {other} per "
            f"{holder}, so {holder}'s end reads 0..* / 1..* and {other}'s 1 / 0..1; the "
            f"cardinality says {holder}: {holder_said}, {other}: {other_said}, the reverse "
            "(each end counts that end per one instance of the other). Read the definition: "
            f"a foreign identifier held only on the one side ({holder} keeping a single "
            f"{other} such as the latest) looks the same",
        ))
    return findings


def _foreign_identifiers_without_relation(catalog: Catalog) -> list[Finding]:
    """A column holding another concept's identifier while no relation joins the two.

    The column says rows of its table's concept point at an instance of the other; the
    catalog then has a connection no relation, page or query knows about. Warned when both
    concepts have a table and no relation of any kind -- nor an event's participation -- is
    one the column could carry (``binding_carries``: a role's table binds its player's
    identifiers, an identifier names the roles its concept plays). Not warned: a binding
    naming its ``relation``; a column naming another instance of its own concept (an error
    of its own when no relation runs to itself); an event's table, which ``catalog_check``
    reports -- ``missing_participant`` for an entity or a role it points at,
    ``event_reference_without_relation`` for another event. One warning per pair, listing
    the columns.
    Whether a relation should be drafted is the drafter's call. A column a reference probe
    checked adds what the latest current observation read (``_observed_tail``): how many of
    its keys the identifier's tables hold -- a figure, never a verdict. Without an
    observation the text is what it always was.
    """
    index = build_index(catalog)
    tabled = {representation["concept"] for _file, representation in catalog.records("mapping")}
    ends = [
        (entry.obj.get("from"), entry.obj.get("to")) for _key, entry in index.of_type("relation")
    ]
    for concept_id, entry in index.of_type("concept"):
        for participant in entry.obj.get("participants") or []:
            ends.append((concept_id, participant.get("concept")))
    ends = [(a, b) for a, b in ends if a and b and a != b]
    pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    files: dict[tuple[str, str], str] = {}
    for file, representation in catalog.records("mapping"):
        holder = representation["concept"]
        owners = index.binding_owners(holder) or (holder,)
        if index.concept_kind(holder) == "event":
            continue
        for binding in representation.get("bindings") or []:
            ref = binding.get("ref")
            if binding.get("to") != "foreign_identifier" or binding.get("relation"):
                continue
            named = named_by(index, ref)
            if not named or set(owners) & named or not named & tabled:
                continue
            if any(binding_carries(index, holder, ref, a, b) for a, b in ends):
                continue
            target = index.get(ref).obj.get("identifies") or sorted(named)[0]
            pair = tuple(sorted((holder, target)))
            pairs[pair].append(f"{representation['table']}.{binding['column']}")
            files.setdefault(pair, file)
    tail = _observed_tail(catalog) if pairs else (lambda columns: "")
    return [
        Finding(
            "fk_without_relation", files[pair], f"{pair[0]} ↔ {pair[1]}",
            f"{len(columns)} column(s) hold one concept's identifier in the other's table "
            f"({', '.join(columns)}), and no relation or participation joins {pair[0]} and "
            f"{pair[1]}; draft the relation, or leave it if the column is not one"
            f"{tail(columns)}",
        )
        for pair, columns in sorted(pairs.items())
    ]


def _observed_tail(catalog: Catalog):
    """``columns -> text``: 「; observed: …」 for the columns a current reference observation
    checked, empty for the others and for a catalog with no observation."""
    from .observations import stated_observations

    stated = stated_observations(catalog)
    if not stated:
        return lambda columns: ""
    from .observed import Observed, reference_words

    observed = Observed(stated)

    def tail(columns: list[str]) -> str:
        found = []
        for qualified in columns:
            table, _, column = qualified.rpartition(".")
            for summary in observed.get("reference", table, column):
                found.append(f"{qualified}: {reference_words(summary)}")
        return f"; observed: {'; '.join(found)}" if found else ""

    return tail


def _duplicate_attribute_names(catalog: Catalog) -> list[Finding]:
    """Two or more attributes of one concept with the same name (NFKC, trimmed).

    Fragments drafted in parallel each name an attribute after their own columns, and
    ``catalog merge`` joins by id; the same thing can end up twice under one name, and a
    reader cannot tell which to use. Reported only: they may be one thing, or two that
    want different names.
    """
    index = build_index(catalog)
    tables: dict[str, set[str]] = defaultdict(set)
    for _file, representation in catalog.records("mapping"):
        for binding in representation.get("bindings") or []:
            if binding.get("to") in ("attribute", "foreign_attribute"):
                tables[binding.get("ref")].add(representation["table"])
    findings = []
    for concept_id, entry in index.of_type("concept"):
        groups: dict[str, list[dict]] = defaultdict(list)
        for attribute in entry.obj.get("attributes") or []:
            name = unicodedata.normalize("NFKC", str(attribute.get("name") or "")).strip()
            if name:
                groups[name].append(attribute)
        for name, attributes in groups.items():
            if len(attributes) < 2:
                continue
            definitions = {str(a.get("definition") or "").strip() for a in attributes}
            listed = "; ".join(
                f"{a['id']} ({', '.join(sorted(tables.get(a['id'], ()))) or 'no table'})"
                for a in attributes
            )
            same = "definitions are the same" if len(definitions) == 1 else "definitions differ"
            findings.append(Finding(
                "duplicate_attribute_name", entry.file, concept_id,
                f"{len(attributes)} attributes named {name!r}: {listed}; {same}",
            ))
    return findings


def _unmapped_bindings(catalog: Catalog) -> list[Finding]:
    return [
        Finding(
            "unmapped_binding", file, f"{representation['table']}.{binding['column']}",
            "column not yet bound to anything in the concept layer",
        )
        for file, representation in catalog.records("mapping")
        for binding in representation["bindings"]
        if binding["to"] == "unmapped"
    ]
