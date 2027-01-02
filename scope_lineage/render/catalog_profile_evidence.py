"""A platform's joins and key measurements as catalog evidence (``--table-profiles``).

``table-profile/1`` files (one a table, from a platform's export) say two things the
corpus cannot: how the platform's *other* SQL joins a table, and which key sets are
unique in the probed data. This module files both beside the catalog, in the same
``evidence`` block :mod:`.catalog_evidence` writes, and changes no catalog object:

- ``evidence.representations[table].key_uniqueness``: the measurement of the
  representation's grain key -- the columns bound to ``grain.identifiers`` plus
  ``grain.extra``, matched to a grain test of exactly that column set (never a subset or
  superset). ``covers`` says whether it speaks of the whole table: ``whole_table`` for an
  unpartitioned table, or a partitioned one the catalog declares a ``snapshot`` (then
  ``premise: snapshot`` -- the catalog's own judgment lets it through); ``partition_only``
  otherwise. ``status`` is ``unique``, ``duplicates``, ``keys_null`` (the key holds NULL
  or '', not judged) or ``untested``.
- ``evidence.relations[rel].platform_joins``: the platform's joins on a key pair whose
  two columns are bound to one identifier of either end (the corpus rule of
  ``joins``), counted once per task and key pair; a relation from a concept to itself
  counts only joins on a ``self_reference`` column realising it. Two relations between
  one pair of concepts that a join cannot tell apart (no binding names its
  ``relation``) get nothing; the join is listed in ``relation_pairs_unassigned``.
  A pair carries ``cardinality_check`` when the platform counted its keys on both sides
  (``join_checks``): ``from_unique`` / ``to_unique``, the partitions read, and ``covers``.
  It is ``whole_table`` for an end only when that end was read whole; a check of one
  partition is ``partition_only`` whatever the catalog declares, and no basis rests on it.
- ``evidence.relations[rel].basis``: three facets, each with its strongest support.
  ``link``: ``owner`` (the relation is confirmed) > ``platform_sql`` > ``corpus_sql``
  (the corpus ``joins`` / ``source_joins``, when ``--lineage`` was given) >
  ``platform_outside`` (``outside_joins``, see :mod:`.catalog_platform_pairs`) > ``carried``
  (one end binds the other's identifier) > ``inferred``. ``cardinality``: ``owner`` >
  ``measured`` (a platform join's key on one end is that end's grain key, measured unique
  over the whole table, or a join check read that end whole and found it unique) > ``carried`` > ``inferred``. ``meaning``: ``owner`` or
  ``inferred`` -- no SQL proves a verb.

:func:`profile_findings` turns the same evidence into ``catalog validate`` findings:
``grain_not_unique_measured`` (error), ``relation_cardinality_measured`` (error),
``relation_cardinality_measured_weak`` (warning; also for a join check of one partition
that does not fit the catalog's cardinality) and ``grain_not_measured`` (one warning
listing the tables whose grain no test matches).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from ..catalog.model import Finding
from ..catalog.digest import bare_table
from .catalog_platform_pairs import outside_joins, table_joins
from .catalog_read_values import seen_values
from .catalog_shared_dimensions import shared_dimensions
from .catalog_value_meanings import dictionary_columns, value_meanings
from .catalog_evidence import IDENTIFYING_BINDINGS, _Catalog, _ordered_evidence
from .catalog_view import realises

MANY = ("0..*", "1..*")
SINGLE = ("1", "0..1")


def attach_profile_evidence(
    ontology: Mapping, profiles: Mapping[str, Mapping], glossary: Mapping | None = None
) -> dict:
    """The document with the profiles' evidence merged in; unchanged without profiles. A
    ``glossary`` adds what its code dictionary says of the values read."""
    if not profiles:
        return dict(ontology)
    profiles = {bare_table(table): profile for table, profile in profiles.items()}
    catalog = _Catalog(ontology)
    evidence = dict(ontology.get("evidence") or {
        "inputs": {}, "representations": {}, "bindings": {}, "relations": {}})
    evidence = {
        **evidence,
        "inputs": dict(evidence["inputs"]),
        "representations": {k: dict(v) for k, v in evidence["representations"].items()},
        "relations": {k: dict(v) for k, v in evidence["relations"].items()},
    }
    reps = {table: rep for table, rep in catalog.reps.items() if table in profiles}
    evidence["inputs"]["table_profiles"] = {
        "profiles": len(profiles), "representations_matched": len(reps)}
    for table, rep in sorted(reps.items()):
        uniqueness = _key_uniqueness(rep, profiles[table])
        if uniqueness:
            evidence["representations"].setdefault(table, {})["key_uniqueness"] = uniqueness
        evidence["representations"].setdefault(table, {}).update(_platform_facts(profiles[table]))
    joins, unassigned = _platform_joins(catalog, profiles)
    checks = pair_checks(profiles)
    outside = outside_joins(catalog, profiles, checks)
    for relation in catalog.relations:
        entry = evidence["relations"].setdefault(relation["id"], {})
        if relation["id"] in joins:
            entry["platform_joins"] = _with_checks(joins[relation["id"]], checks)
        if relation["id"] in outside:
            entry["outside_joins"] = outside[relation["id"]]
        entry["basis"] = _basis(catalog, relation, entry, evidence["representations"])
    document = {**ontology, "evidence": _ordered_evidence(evidence)}
    for table, entry in evidence["representations"].items():
        for key in ("key_uniqueness", "platform", "platform_readers", "platform_downstream"):
            if key in entry:
                document["evidence"]["representations"].setdefault(table, {})[key] = entry[key]
    if unassigned:
        document["evidence"]["relation_pairs_unassigned"] = unassigned
    between = table_joins(catalog, profiles)
    if between:
        document["evidence"]["table_joins"] = between
    unmapped = _unmapped_tables(ontology, catalog, profiles)
    if unmapped:
        document["evidence"]["unmapped_tables"] = unmapped
    measured = _code_measurements(ontology, reps, profiles, dictionary_columns(glossary))
    if measured:
        bindings = document["evidence"].setdefault("bindings", {})
        for key, entry in sorted(measured.items()):
            bindings[key] = {**bindings.get(key, {}), **entry}
        document["evidence"]["bindings"] = dict(sorted(bindings.items()))
    return document


def _unmapped_tables(ontology: Mapping, catalog, profiles: Mapping) -> list[dict]:
    """The profiled tables the catalog holds neither as a representation nor as a report, most
    read first: someone exported them to be modelled, so a reader is told they exist."""
    known = {table.lower() for table in catalog.reps}
    known |= {str(report["table"]).lower() for report in ontology.get("reports") or []}
    found = []
    for table, profile in profiles.items():
        if table.lower() in known:
            continue
        comment = (profile.get("platform") or {}).get("table_alias")
        readers = (profile.get("usage") or {}).get("consumer_tasks")
        found.append({"table": table, **({"comment": comment} if comment else {}),
                      **({"readers": readers} if readers is not None else {})})
    return sorted(found, key=lambda entry: (-entry.get("readers", 0), entry["table"]))


def _platform_facts(profile: Mapping) -> dict:
    """What the platform states about the table: its levels, how many downstream tasks read
    it, and the tables its downstream SQL writes (names and task counts only)."""
    facts: dict = {}
    platform = profile.get("platform") or {}
    levels = {k: platform[k] for k in ("sensitive_level", "data_level") if platform.get(k)}
    if levels:
        facts["platform"] = levels
    readers = (profile.get("usage") or {}).get("consumer_tasks")
    if readers is not None:
        facts["platform_readers"] = readers
    downstream = (profile.get("usage") or {}).get("downstream_tables") or []
    if downstream:
        facts["platform_downstream"] = [{"table": d["table"], "tasks": d["tasks"]} for d in downstream]
    return facts


# ------------------------------------------------------------------ code values


def _code_measurements(ontology: Mapping, reps: Mapping, profiles: Mapping, dictionary: Mapping) -> dict:
    """``{"db.table.column": {"nulls"?, "unit_guess"?, "measured"?, "seen_values"?, "value_meanings"?}}`` for the
    bound columns a profile measured: the unit the exporter guessed for a measure that has none, NULL / empty rows for any of them, the values of a column with codes, and
    of a column without any whose attribute is neither a measure nor a time, its values when
    the platform listed them all or most of its rows (:mod:`.catalog_read_values`)."""
    from .profile_digest import _multi

    attributes = {a["id"]: a for c in ontology.get("concepts") or [] for a in c.get("attributes") or []}
    code_sets = {c["id"]: c for c in ontology.get("code_sets") or []}
    shared = shared_dimensions(profiles)
    found: dict[str, dict] = {}
    for table, rep in sorted(reps.items()):
        profile = profiles[table]
        if profile["probe"]["status"] == "empty":
            continue
        columns = {c["column"].lower(): c for c in profile.get("columns") or []}
        covers, premise = _covers(rep, profile)
        rows = profile["probe"].get("rows")
        partitions = {str(c).lower() for c in profile["platform"].get("partition_columns") or []}
        for binding in rep["bindings"]:
            column = columns.get(binding["column"].lower())
            if column is None:
                continue
            key = f"{table}.{binding['column']}"
            if column.get("null_rows") or column.get("empty_rows"):
                found.setdefault(key, {})["nulls"] = {
                    "null_rows": column.get("null_rows") or 0, "empty_rows": column.get("empty_rows") or 0,
                    **({"rows": rows, "covers": covers, **premise, "as_of": profile["probe"].get("data_date")}
                       if rows is not None else {})}
            sets = list(binding.get("code_sets") or [])
            attribute = attributes.get(binding.get("ref")) or {}
            guess = (column.get("candidates") or {}).get("unit") or {}
            if attribute.get("category") == "measure" and not attribute.get("unit") and guess.get("value"):
                found.setdefault(key, {})["unit_guess"] = guess["value"]
            if not sets and attribute.get("code_set"):
                sets = [attribute["code_set"]]
            values = column.get("values") or {}
            if not (sets or binding.get("code_map")):
                if (attribute and attribute.get("category") not in ("measure", "time")
                        and not column.get("dates")
                        and column["column"].lower() not in partitions):
                    seen_here = seen_values(column, rows)
                    if seen_here:
                        found.setdefault(key, {})["seen_values"] = {
                            **seen_here, "covers": covers, **premise, "as_of": profile["probe"].get("data_date")}
                        _add_meanings(found[key], column, seen_here["values"], (), dictionary.get(key.lower(), ()),
                                      shared.get(key.lower()))
                continue
            if not values.get("items"):
                continue
            listed = [str(v["value"]) for s in sets for v in (code_sets.get(s) or {}).get("values") or []]
            listed += [str(k) for k in binding.get("code_map") or {} if str(k) not in listed]
            items = [(str(i["value"]), i["count"]) for i in values["items"]]
            seen = {value for value, _ in items}
            entry = {
                "code_sets": sets, "complete": bool(values.get("complete")), "covers": covers, **premise,
                "as_of": profile["probe"].get("data_date"), "rows": rows,
                "null_rows": column.get("null_rows") or 0, "empty_rows": column.get("empty_rows") or 0,
                "values": [{"value": value, "rows": count,
                            "share": round(count / rows, 4) if rows else None, "listed": value in listed}
                           for value, count in items],
                "unlisted_values": [value for value, _ in items if listed and value not in listed],
            }
            if values.get("complete") and listed:
                entry["not_seen"] = {
                    "values": [value for value in listed if value not in seen],
                    "scope": "none" if covers == "whole_table" else "none_in_partition",
                }
            known = set(listed) | seen
            multi = _multi(key, [{"value": v, "rows": n} for v, n in items], known)
            if multi:
                pieces = {p for v in seen for p in v.split(multi["delimiter"]) if p and multi["delimiter"] in v}
                entry["multi_code"] = {k: multi[k] for k in ("delimiter", "values", "pieces", "pieces_known")}
                entry["multi_code"]["unknown_pieces"] = sorted(pieces - known)
            found.setdefault(key, {})["measured"] = entry
            explained = {str(v["value"]) for s in sets for v in (code_sets.get(s) or {}).get("values") or []
                         if v.get("meaning") and not v.get("unconfirmed")} | {
                str(k) for k, meaning in (binding.get("code_map") or {}).items() if meaning}
            _add_meanings(found[key], column, entry["values"], explained, dictionary.get(key.lower(), ()),
                          shared.get(key.lower()))
    return found


def _add_meanings(entry: dict, column: Mapping, read: list, explained, dictionary, shared) -> None:
    meanings = value_meanings(column, [v["value"] for v in read], explained, dictionary, shared)
    if meanings:
        entry["value_meanings"] = meanings


# ------------------------------------------------------------------ key uniqueness


def grain_columns(rep: Mapping) -> list[str] | None:
    """The grain key's columns, lower case, or None when an identifier has no column."""
    grain = rep.get("grain") or {}
    columns = []
    for identifier in grain.get("identifiers") or []:
        bound = [b["column"] for b in rep["bindings"]
                 if b["to"] in IDENTIFYING_BINDINGS and b.get("ref") == identifier]
        if not bound:
            return None
        columns.append(bound[0])
    columns += list(grain.get("extra") or [])
    return sorted({str(c).lower() for c in columns})


def _covers(rep: Mapping, profile: Mapping) -> tuple[str, dict]:
    if not profile["platform"]["partition_columns"]:
        return "whole_table", {}
    if rep.get("time") == "snapshot":
        return "whole_table", {"premise": "snapshot"}
    return "partition_only", {}


def _key_uniqueness(rep: Mapping, profile: Mapping) -> dict | None:
    if profile["probe"]["status"] == "empty":
        return None
    columns = grain_columns(rep)
    if not columns:
        return None
    for test in profile.get("grain_tests") or []:
        if sorted(str(c).lower() for c in test["columns"]) != columns:
            continue
        covers, premise = _covers(rep, profile)
        status = ("keys_null" if test.get("keys_have_null_or_empty")
                  else "duplicates" if test["duplicate_groups"] else "unique")
        return {"columns": columns, "status": status, "duplicate_groups": test["duplicate_groups"],
                "covers": covers, **premise, "as_of": profile["probe"].get("data_date"),
                "partitions": dict(profile["probe"].get("partitions") or {})}
    return {"columns": columns, "status": "untested"}


# ------------------------------------------------------------------ platform joins


def _technical(catalog: _Catalog, table: str, column: str) -> bool:
    rep = catalog.reps.get(table) or {}
    return any(b["column"].lower() == column and b["to"] == "technical" for b in rep.get("bindings") or [])


def _platform_joins(catalog: _Catalog, profiles: Mapping) -> tuple[dict, list]:
    """``({relation id: platform_joins}, relation_pairs_unassigned)``."""
    concept_of = {table: rep["concept"] for table, rep in catalog.reps.items()}
    hits: dict[str, dict] = {}       # relation -> {(from col, to col): {tasks, types}}
    unresolved: dict[str, set] = {}
    unassigned: dict[tuple, dict] = {}
    seen: set = set()
    for table, profile in sorted(profiles.items()):
        if table not in catalog.reps:
            continue
        for join in profile["usage"].get("joins") or []:
            target = bare_table(join["target"])
            if target not in catalog.reps:
                continue
            pairs = [(str(a).lower(), str(b).lower()) for a, b in join["pairs"]]
            for relation, near, far in _candidates(catalog, concept_of, table, target, pairs):
                if relation is None:
                    key = tuple(sorted((concept_of[table], concept_of[target])))
                    bucket = unassigned.setdefault(key, {"tasks": set()})
                    bucket["tasks"].update(join["task_ids"])
                    continue
                unresolved.setdefault(relation["id"], set()).update(join["unresolved_task_ids"])
                for task in join["task_ids"]:
                    mark = (relation["id"], task, frozenset((near, far)))
                    if mark in seen:
                        continue
                    seen.add(mark)
                    slot = hits.setdefault(relation["id"], {}).setdefault(
                        (near, far), {"tasks": set(), "types": set()})
                    slot["tasks"].add(task)
                    slot["types"].add(join["join_type"])
    found = {}
    for relation_id, by_pair in hits.items():
        tasks = set().union(*(slot["tasks"] for slot in by_pair.values()))
        found[relation_id] = {
            "tasks": len(tasks),
            "by_pair": [
                {"from_column": near, "to_column": far, "tasks": len(slot["tasks"]),
                 "join_types": sorted(slot["types"])}
                for (near, far), slot in sorted(by_pair.items(), key=lambda kv: (-len(kv[1]["tasks"]), kv[0]))
            ],
            "unresolved_tasks": len(unresolved.get(relation_id, set()) - tasks),
        }
    pairs_out = [{"concepts": list(key), "tasks": len(value["tasks"])}
                 for key, value in sorted(unassigned.items())]
    return found, pairs_out


def pair_checks(profiles: Mapping[str, Mapping]) -> dict[tuple[str, str], dict]:
    """``(column, column) -> {unique: {column: bool}, whole: {column: bool}, partitions}`` of
    every join the platform counted on one key pair, partition columns aside. A check on
    more columns says nothing of one of them, and is left out."""
    found: dict[tuple[str, str], dict] = {}
    for table, profile in sorted(profiles.items()):
        own = {str(c).lower() for c in (profile.get("platform") or {}).get("partition_columns") or []}
        for check in (profile.get("join_checks") or {}).get("verified") or []:
            target = bare_table(check["target"])
            theirs = {str(c).lower() for c in ((profiles.get(target) or {}).get("platform") or {})
                      .get("partition_columns") or []}
            pairs = [(str(a).lower(), str(b).lower()) for a, b in check["pairs"]]
            pairs = [(a, b) for a, b in pairs if not (a in own and (b in theirs or target not in profiles))]
            if len(pairs) != 1:
                continue
            left, right = f"{table}.{pairs[0][0]}", f"{target}.{pairs[0][1]}"
            if left == right:
                continue
            found.setdefault(tuple(sorted((left, right))), {
                "unique": {left: check["own_unique"], right: check["target_unique"]},
                "whole": {left: not own, right: bool(check.get("target_whole_table"))},
                "partitions": {left: check.get("own_partition"), right: check.get("target_partition")},
                "as_of": check.get("checked_at"),
            })
    return found


def _with_checks(joins: Mapping, checks: Mapping) -> dict:
    by_pair = []
    for pair in joins["by_pair"]:
        near, far = pair["from_column"], pair["to_column"]
        check = checks.get(tuple(sorted((near, far))))
        if check:
            whole = {"from": check["whole"][near], "to": check["whole"][far]}
            pair = {**pair, "cardinality_check": {
                "from_unique": check["unique"][near], "to_unique": check["unique"][far],
                "covers": {end: "whole_table" if whole[end] else "partition_only" for end in ("from", "to")},
                "partitions": {"from": check["partitions"][near], "to": check["partitions"][far]},
                "as_of": check["as_of"]}}
        by_pair.append(pair)
    return {**joins, "by_pair": by_pair}


def _checked_pairs(entry: Mapping) -> Iterable[tuple[Mapping, Mapping]]:
    for pair in (entry.get("platform_joins") or {}).get("by_pair") or []:
        if pair.get("cardinality_check"):
            yield pair, pair["cardinality_check"]


def _candidates(catalog: _Catalog, concept_of, table, target, pairs) -> Iterable[tuple]:
    """``(relation or None, from column, to column)`` for the identifying pairs of one join.

    The columns are ``db.table.column``, ordered from the relation's ``from`` end.
    """
    a, b = concept_of[table], concept_of[target]
    for left, right in pairs:
        ref_left = catalog.identifying[table].get(left)
        ref_right = catalog.identifying[target].get(right)
        if ref_left is None or ref_left != ref_right:
            continue
        if a == b:
            relation = _self_relation(catalog, a, table, left, target, right)
            if relation is not None:
                ends = _oriented(catalog, relation, table, left, target, right)
                yield relation, *ends
            continue
        if ref_left not in catalog.keys.get(a, set()) | catalog.keys.get(b, set()):
            continue
        between = [r for r in catalog.relations if {r["from"], r["to"]} == {a, b}]
        named = [r for r in between if _named(catalog, table, left, r) or _named(catalog, target, right, r)]
        chosen = between if len(between) == 1 else named if len(named) == 1 else []
        if not between:
            continue
        if not chosen:
            yield None, None, None
            continue
        yield chosen[0], *_oriented(catalog, chosen[0], table, left, target, right)


def _named(catalog: _Catalog, table: str, column: str, relation: Mapping) -> bool:
    rep = catalog.reps[table]
    return any(b["column"].lower() == column and b.get("relation") == relation["id"]
               for b in rep["bindings"])


def _self_relation(catalog: _Catalog, concept, table, left, target, right):
    for relation in catalog.relations:
        if relation["from"] != concept or relation["to"] != concept:
            continue
        for tab, col in ((table, left), (target, right)):
            binding = {k.lower(): v for k, v in catalog.self_referencing[tab].items()}.get(col)
            if binding is not None and realises(binding, relation["id"]):
                return relation
    return None


def _oriented(catalog: _Catalog, relation, table, left, target, right) -> tuple[str, str]:
    """``(from column, to column)``. For a relation to itself the from end is the side
    whose column is the self-referencing one (the instance that names the other)."""
    near, far = f"{table}.{left}", f"{target}.{right}"
    if relation["from"] == relation["to"]:
        own = {k.lower() for k in catalog.self_referencing[table]}
        return (near, far) if left in own else (far, near)
    return (near, far) if catalog.reps[table]["concept"] == relation["from"] else (far, near)


# ------------------------------------------------------------------ basis


def _basis(catalog: _Catalog, relation: Mapping, entry: Mapping, reps: Mapping) -> dict:
    owner = relation.get("status") == "confirmed"
    carried = _carried(catalog, relation)
    if owner:
        link = "owner"
    elif (entry.get("platform_joins") or {}).get("tasks"):
        link = "platform_sql"
    elif (entry.get("joins") or {}).get("count") or (entry.get("source_joins") or {}).get("count"):
        link = "corpus_sql"
    elif entry.get("outside_joins"):
        link = "platform_outside"
    else:
        link = "carried" if carried else "inferred"
    if owner:
        cardinality = "owner"
    elif any(m["status"] == "unique" and m["covers"] == "whole_table"
             for m in _measured_ends(catalog, relation, entry, reps).values()) or any(
            check[f"{end}_unique"] and check["covers"][end] == "whole_table"
            for _, check in _checked_pairs(entry) for end in ("from", "to")
            if relation["from"] != relation["to"]):
        cardinality = "measured"
    else:
        cardinality = "carried" if carried else "inferred"
    return {"link": link, "cardinality": cardinality, "meaning": "owner" if owner else "inferred"}


def _carried(catalog: _Catalog, relation: Mapping) -> bool:
    for near, far in ((relation["from"], relation["to"]), (relation["to"], relation["from"])):
        keys = catalog.keys.get(far, set())
        for table in catalog.by_concept.get(near, ()):
            if any(b["to"] == "foreign_identifier" and b.get("ref") in keys
                   for b in catalog.reps[table]["bindings"]):
                return True
    return False


def _measured_ends(catalog: _Catalog, relation: Mapping, entry: Mapping, reps: Mapping) -> dict:
    """``{"from" | "to": key_uniqueness}`` for each end a platform join meets on its grain key."""
    if relation["from"] == relation["to"]:
        return {}
    found = {}
    for pair in (entry.get("platform_joins") or {}).get("by_pair") or []:
        for end, column in (("from", pair["from_column"]), ("to", pair["to_column"])):
            table, _, name = column.rpartition(".")
            measured = (reps.get(table) or {}).get("key_uniqueness") or {}
            if measured.get("columns") == [name] and measured.get("status") in ("unique", "duplicates"):
                found.setdefault(end, measured)
    return found


# ------------------------------------------------------------------ findings


def superseded(warnings: list[Finding], errors: list[Finding]) -> list[Finding]:
    """``warnings`` without a ``relation_cardinality_reversed`` on a relation a
    ``relation_cardinality_measured`` already reports: the measurement says it better."""
    measured = {e.at for e in errors if e.rule == "relation_cardinality_measured"}
    return [w for w in warnings
            if not (w.rule == "relation_cardinality_reversed" and w.at in measured)]


def _form(value: str) -> frozenset:
    """The kinds of characters a value is written in: digits, latin letters, other letters,
    the rest. Two values of one form may be codes of one set; values of no common form
    cannot be."""
    kinds = set()
    for char in value:
        if char.isdigit():
            kinds.add("digit")
        elif char.isascii() and char.isalpha():
            kinds.add("latin")
        elif char.isalpha():
            kinds.add("letter")
        else:
            kinds.add("other")
    return frozenset(kinds)


def _check_findings(relation: Mapping, entry: Mapping, measured: Mapping) -> list[tuple[str, Finding]]:
    """Warnings where a counted join does not fit the declared cardinality. An end the grain
    test already speaks for is left to it."""
    if relation["from"] == relation["to"]:
        return []
    found = []
    for pair, check in _checked_pairs(entry):
        for end in ("from", "to"):
            said = (relation.get("cardinality") or {}).get(end)
            unique = check[f"{end}_unique"]
            if end in measured or not ((unique and said in MANY) or (not unique and said in SINGLE)):
                continue
            whole = check["covers"][end] == "whole_table"
            where = "全表" if whole else f"分区 {check['partitions'][end] or '（未知）'} 内"
            found.append(("warning", Finding(
                "relation_cardinality_measured_weak", None, relation["id"],
                f"平台实测关联键 {pair[end + '_column']} 在{where}{'唯一' if unique else '有重复'}，{end} 端的基数写 {said}："
                + ("请复核" if whole else "只是这个分区的观察，不是全表结论，请复核"))))
    return found


def profile_findings(document: Mapping) -> list[tuple[str, Finding]]:
    """``[(level, finding)]`` for ``catalog validate --table-profiles``; level is
    ``error`` or ``warning``."""
    evidence = document.get("evidence") or {}
    if "table_profiles" not in (evidence.get("inputs") or {}):
        return []
    catalog = _Catalog(document)
    reps = evidence.get("representations") or {}
    found: list[tuple[str, Finding]] = []
    untested = []
    for table, entry in sorted(reps.items()):
        measured = entry.get("key_uniqueness")
        if not measured:
            continue
        if measured["status"] == "untested":
            untested.append(table)
        elif measured["status"] == "duplicates" and measured["covers"] == "whole_table":
            premise = "按目录声明为快照；" if measured.get("premise") else ""
            found.append(("error", Finding(
                "grain_not_unique_measured", None, table,
                f"{premise}粒度键 ({', '.join(measured['columns'])}) 实测有 "
                f"{measured['duplicate_groups']} 个重复组（{measured.get('as_of')}）：粒度或时间语义至少一处有误")))
    for relation in catalog.relations:
        entry = (evidence.get("relations") or {}).get(relation["id"]) or {}
        for end, measured in sorted(_measured_ends(catalog, relation, entry, reps).items()):
            said = (relation.get("cardinality") or {}).get(end)
            if measured["status"] == "unique" and measured["covers"] == "whole_table" and said in MANY:
                found.append(("error", Finding(
                    "relation_cardinality_measured", None, relation["id"],
                    f"平台按 {end} 端的粒度键 ({', '.join(measured['columns'])}) 连接，该键实测唯一"
                    f"（{measured.get('as_of')}，覆盖全表）：{end} 端最多一个，基数却写 {said}")))
            elif measured["status"] == "duplicates" and said in SINGLE:
                found.append(("warning", Finding(
                    "relation_cardinality_measured_weak", None, relation["id"],
                    f"{end} 端的连接键 ({', '.join(measured['columns'])}) 实测有 "
                    f"{measured['duplicate_groups']} 个重复组，基数写 {said}：拉链、多版本或按来源多份都会这样，请复核")))
        found += _check_findings(relation, entry, _measured_ends(catalog, relation, entry, reps))
    code_meanings = {
        c["id"]: {str(v.get("meaning")) for v in c.get("values") or [] if v.get("meaning")}
        for c in document.get("code_sets") or []
    }
    for key, entry in sorted((evidence.get("bindings") or {}).items()):
        measured = entry.get("measured")
        if not measured or not measured["complete"] or measured["covers"] != "whole_table":
            continue
        listed = (measured.get("not_seen") or {}).get("values") or []
        if not measured["values"] or any(v["listed"] for v in measured["values"]) or not listed:
            continue
        if {_form(v["value"]) for v in measured["values"]} & {_form(v) for v in listed}:
            continue  # the same kinds of characters as a code: unlisted values, not another form
        meanings = set().union(*(code_meanings.get(s, set()) for s in measured["code_sets"])) if measured["code_sets"] else set()
        same = sum(1 for v in measured["values"] if v["value"] in meanings)
        shown = "、".join(repr(v["value"]) for v in measured["values"][:6])
        found.append(("error", Finding(
            "code_value_form_mismatch", None, key,
            f"实测全部取值（{measured.get('as_of')}，覆盖全表）{shown} 与码值集的值 "
            + "、".join(repr(v) for v in listed[:6])
            + f" 一个都不重合，其中 {same} 个与码值集的含义相同：列里存的不是这些码，绑定或码值集的值形态要改")))
    if untested:
        found.append(("warning", Finding(
            "grain_not_measured", None, None,
            f"{len(untested)} 张表的粒度键没有同列集的实测，未检查：" + "、".join(untested))))
    return found
