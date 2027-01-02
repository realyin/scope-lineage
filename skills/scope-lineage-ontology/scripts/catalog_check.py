#!/usr/bin/env python3
"""List what a built catalog left undone.

``catalog validate`` and the merge coverage report catch what is wrong. They pass a
catalog that left work undone, and a weaker drafter leaves exactly that behind. This
script reads a built ``ontology.json`` (``ontology-json/3``, runbook S10g) and reports
these kinds of omission:

  empty_concept                      a concept with no attribute at all, unless it has no
                                     table of its own in the batch and ``catalog_changes.md``
                                     has ``<concept id> empty skip: …``;
  missing_participant                an event whose table points at an entity or a role
                                     through a foreign identifier, while neither that concept
                                     nor a role it plays is among the event's participants
                                     (an identifier names the roles its concept plays). Known
                                     limitation: with one role of an entity among the
                                     participants, every column holding that entity's
                                     identifier passes, a column meant for another of its
                                     roles too -- the table cannot say which role a column is;
  event_reference_without_relation   (cleared by ``<db.table.column> link skip: …``) an event
                                     whose table points at another event (or any concept that
                                     is not an entity or a role) through a foreign identifier:
                                     it cannot be a participant, and no ``association`` or
                                     ``composition`` joins the two (either way round). Known
                                     limitation: one such relation clears every column of the
                                     table naming the other event, whatever the relation says;
                                     ``relation_without_carrier`` catches a relation no column
                                     carries, not a second column the relation does not cover;
  attribute_beside_foreign_identifier
                                     a name or description column (``*_desc``, ``*_name``,
                                     ``*_nm``) bound as an attribute of the table's own
                                     concept, while a code column with the same stem in the
                                     same table is a foreign identifier of another concept --
                                     it is probably that concept's attribute;
  state_without_states               an entity with a state attribute that has a code set (its
                                     own or a binding's) and no ``states`` (one state machine, an
                                     object; events and roles carry none), unless
                                     ``catalog_changes.md`` has ``<concept id> states skip: …``;
  measure_without_unit               a measure attribute with no ``unit``, unless its
                                     ``notes`` carry 「待 owner 确认：单位」 (the material gives
                                     none; listed after the findings for the owner, not counted);
  unit_in_digest                     (with ``--digest``) a measure attribute whose ``notes``
                                     carry that sentence while the digest gives a unit for a
                                     column bound to it -- the unit is in the material, write it;
  metric_incomplete                  a metric with no ``unit`` or ``additivity``, or a sum,
                                     avg, min or max with no ``measure``; no unit is not reported
                                     when the measure has none and its notes carry that sentence;
  metric_evidence_unbound            a metric with a ``measure`` whose ``evidence`` names a column
                                     (``db.table.column``) that is not bound to that measure (as
                                     an attribute or a foreign attribute): it is bound to another
                                     attribute, or to none -- the reader is led to the measure's
                                     columns and never to the one the metric was written from
                                     (a table the catalog does not hold is not compared);
  code_attribute_without_relation    (cleared by ``<db.table.column> code skip: …`` in
                                     ``catalog_changes.md``) a column named like a code or a key (``*_cd``, ``*_id``,
                                     ``*_no``, ``*_code``) bound as a plain attribute, not as an
                                     identifier or a foreign identifier, whose attribute has no
                                     code set, and whose stem names another concept (a concept
                                     id's last word or an identifier column's stem) -- it wants a
                                     relation (a participant when the table's concept is an
                                     event and the named one an entity or a role). Such columns naming no concept are listed after
                                     the findings for a look and do not count;
  unabsorbed_rule                    (with ``--digest``) a filter, dedup or derive rule of a
                                     table in ``digest.json`` that no constraint and no report (nor
                                     one of its row groups or measures) names in its
                                     ``rules`` (``db.table#rN``) and that ``catalog_changes.md``
                                     (``--changes``) does not name either -- each such rule wants
                                     a constraint or a line ``db.table#rN skip: <reason>``;
  inner_snapshot_not_carried         (with ``--digest``; cleared by ``<db.table> snapshot skip: …``)
                                     the digest has an ``inner_snapshot`` for a table and its
                                     representation has another column or ``copies``, or none
                                     (``one`` may be left out): ``check-sql`` then lets a sum
                                     over every copy pass, or warns about a right one;
  measure_repeats_within_grain       (with ``--digest``) an ``additive`` measure attribute bound
                                     to a column whose digest ``joined_in`` names a JOIN whose
                                     keys do not cover that table's grain (a grain column is not
                                     among the keys): rows sharing the key carry the same value,
                                     and adding across rows counts it again. One finding per
                                     attribute, listing each such table, column, JOIN, keys,
                                     grain (and whether it is declared, inferred or proven) and
                                     fan-out status, and the ``sum`` + ``additive`` metrics over
                                     it; an empty grain is not compared. Cleared when the
                                     binding says ``repeats_over`` (an empty list too: somebody
                                     looked), when the attribute is no longer ``additive``, when its ``notes`` name
                                     every listed table (by ``db.table`` or the table name), or
                                     by ``<attribute id> repeats skip: <reason>``;
  empty_repeats_on_shared_grain      (cleared by ``<db.table> repeats skip: …``) an unconfirmed binding says
                                     ``repeats_over: []`` (looked at, does not repeat) on a table
                                     whose rows are known to share the whole grain: the platform
                                     counted duplicates of the grain key (``key_uniqueness`` in
                                     ``ontology.json``), or, where it counted none of it, the
                                     digest's grain is ``unique: no`` (with ``--digest``). One
                                     finding per table, listing the columns;
  binding_kind_mismatch              (cleared by ``<db.table.column> kind skip: …``) a code
                                     column bound to a name attribute, a name column bound to a
                                     code attribute, or a name column bound as an identifier or
                                     a foreign identifier. A column's kind comes from its name
                                     (``*_code``, ``*_no``, ``*_id``, ``*_cd``: a code; ``*_name``,
                                     ``*_nm``, ``*_desc``: a name; ``ontology.json`` carries no
                                     column comment); an attribute's from the last part of its id
                                     (the same suffixes or the bare word) and from how its name
                                     ends (编码 / 编号 / 代码 / 工号 / ID; 名称 / 姓名 / 描述). A side
                                     of unknown kind, or an attribute whose two clues disagree, is
                                     not reported, nor a column already reported as
                                     ``code_attribute_without_relation`` or
                                     ``attribute_beside_foreign_identifier``;
  columns_share_attribute            (cleared by ``<db.table.column> shared skip: …`` on any of
                                     its columns) two or more columns of one table bound to one
                                     attribute the same way: the same ``via``, or none (the
                                     table's own concept's attribute) and the same ``holds``.
                                     One finding per group, listing its columns; columns bound
                                     through different ``via`` columns (by role), and a code
                                     column beside the column holding its meaning, are not
                                     reported; a column one of the findings above already names
                                     is left out of the groups;
  relation_without_carrier           (cleared by ``<relation id> carrier skip: …``) an
                                     ``association`` or ``composition`` both of whose ends
                                     have a table of their own, while no foreign identifier
                                     links them: no binding names it in ``relation``, and no
                                     foreign identifier column of one end's table names the
                                     other end -- a role's table counts for its player's
                                     relations too, and an identifier names the roles its
                                     concept plays. A self relation wants a column naming
                                     another instance of the concept (``self_reference``). A
                                     binding naming a relation carries only that one. The
                                     relation has nothing in the tables behind it: fix the
                                     binding, drop the relation, or say why it stays;
  column_spells_other_identifier     (cleared by ``<db.table.column> spelling skip: …``) a column
                                     bound as an identifier or a foreign identifier Y whose name
                                     is in the ``spellings`` of another identifier X (a spelling
                                     with a ``table`` counts only on that table) and not in Y's.

  report_row_concept                 (cleared by ``<concept id> summary skip: …``) a concept all of
                                     whose tables are summaries or registered reports, and that
                                     nothing else in the catalog refers to: no foreign identifier,
                                     relation, participant or role. Probably a report's row drafted
                                     as a business object;
  metrics_differ_unsaid              (cleared by ``<metric id> variant skip: …`` on all but one)
                                     metrics on one concept with the same measure and aggregation
                                     (or both counting it), not joined by ``variant_of``: a reader
                                     cannot tell which one is asked for;
  report_column_left_out             (with ``--digest``; cleared by ``<db.table.column> report
                                     skip: …``) columns of a table that is registered as a report
                                     only, which the report names nowhere: with no representation
                                     nothing else in the catalog says what they hold.
  label_values_unsaid                (cleared by ``<code set id> label skip: …``, or by any
                                     ``value_kind``) a code set that does not say what its values
                                     are, while most of its values with no confirmed meaning are
                                     written in words: names are asked about as if they were codes;
  code_sets_alike                    (cleared by ``<code set id> <code set id> alike skip: …``, in
                                     either order) two code sets that share at least four fifths of
                                     the smaller one's worded values (three or more): perhaps one
                                     set drafted twice;
  measured_values_unlisted           (an ontology built with ``--table-profiles``; cleared by
                                     ``<code set id> values skip: …``) values the platform read in
                                     a set's columns that the set does not list. Up to twenty are
                                     named, each to be added; more, and the set only has to say
                                     which table lists them (``lookup``). Blank cells, values that
                                     are meanings of the set and columns that hold the meaning
                                     (``holds``) are not counted;
  dimension_without_concept          (with ``--digest``; cleared by ``<dimension table> concept
                                     skip: …``) a dimension table the comments of several tables'
                                     columns name (``dimension_references``), none of whose columns
                                     is bound to an identifier: the object they name has no concept;
  skip_reason_unfounded              (with ``--digest``; no skip: correct the reason) a
                                     ``<db.table>#rN skip`` whose reason says the scope or a
                                     derivation holds the rule, while no scope line of the table's
                                     document cites it, or no column the rule names has a
                                     derivation in the catalog or the document. One finding per
                                     table and place.

With ``--lineage`` (``$RUN/artifacts``, every ``lineage.json`` under it):

  same_source_bound_apart            (cleared by ``<db.table.column> source skip: …`` on one of
                                     its columns) columns of different tables that the lineage
                                     takes as they are (one ``DIRECT`` source, no condition) from
                                     one column of one upstream table, bound to different
                                     identifiers: they hold the same numbers, and the catalog
                                     cannot join the tables on them. Two identifiers bound side
                                     by side in one table from that column (a lookup table joined
                                     twice) are told apart on purpose, and two joined by a
                                     ``one_to_one`` ``maps_to`` can be joined: neither is
                                     reported. Listed after the findings for a look, not counted:
                                     two attributes of one concept, or an identifier in one table
                                     and an attribute in another. Attributes of two concepts are
                                     not listed: a copy kept on another object is ordinary.
                                     Without ``--lineage`` the output says it was not checked.

With ``--profile-digest`` (``onto/profile-digest.json``, written by ``catalog build
--table-profiles`` beside the document it was sorted against):

  relation_candidate_unanswered      (cleared by ``<db.table> <db.table> candidate skip: …``,
                                     the two tables in either order) a ``direct`` or ``self``
                                     relation candidate -- the platform joins two concepts on
                                     one's identifier, or one concept to itself -- while no
                                     relation links the concepts the two tables represent now.
  join_key_unbound                   (cleared by the same line) the platform joins a column
                                     bound to an identifier with one bound to none, or to
                                     another one.
  profile_digest_stale               (no skip: build again) the digest calls tables unmapped
                                     that the catalog maps: it was written before the catalog,
                                     by ``catalog digest``, and its candidates were never sorted.

With ``--ledger`` (``$RUN/changes``, written by ``catalog changes``):

  ledger_change_missing              (no skip: replay and rebuild) an object a recorded change
                                     added is not in the catalog, or one it removed is there:
                                     the catalog was merged again and built without
                                     ``catalog changes replay``. Undone changes do not count.
                                     Only objects with an id are looked up, and only whether
                                     they are there; ``next_step.py`` tells when a changed field
                                     is behind.

Each finding is something to look at, not proof of an error: fix it (back to S10c / S10d)
or write in ``catalog_changes.md`` why it stays.

Listed after the findings for a person, not counted: measures with no unit whose notes
carry that sentence, and (with ``--digest``) measures with a unit that no column bound to
them has in the digest -- a unit with nothing in the material behind it. The orchestrator
copies both lists into ``RESULT.md``'s pending-confirmation summary for the owner. A measure
none of whose bound columns the digest lists is not compared with it. With
``--profile-digest``, also the tables outside the catalog the platform joins most.

  catalog_check.py ONTOLOGY_JSON [--digest DIGEST_JSON] [--changes CATALOG_CHANGES_MD]
                   [--profile-digest PROFILE_DIGEST_JSON] [--ledger CHANGES_DIR]
                   [--lineage ARTIFACTS_DIR]

Exit 0 with no findings, 1 with findings (both print ``N finding(s)`` last), 2 when a
file is missing or not what it should be (``ontology-json`` / ``catalog-digest``).
Read-only; standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answer_check  # noqa: E402
import change_ledger  # noqa: E402
import report_check  # noqa: E402
import source_check  # noqa: E402
import value_check  # noqa: E402

CODE_SUFFIXES = ("_cd", "_code", "_id", "_no", "_key")
POINTER_SUFFIXES = ("_cd", "_id", "_no", "_code")
RULE_KINDS = ("filter", "dedup", "derive")
MEASURED_AGGREGATIONS = ("sum", "avg", "min", "max")
TEXT_SUFFIXES = ("_desc", "_name", "_nm")
# What T5 and T6 tell the drafter to write in a measure's ``notes`` when the digest gives no
# unit (the drafter then writes no ``unit``); the same literal as ``UNIT_LEFT_TO_OWNER`` in
# ``scope_lineage/catalog/soft_checks.py``, which this standard-library script cannot import.
UNIT_LEFT_TO_OWNER = "待 owner 确认：单位"


def _stem(column: str, suffixes: tuple[str, ...]) -> str | None:
    for suffix in suffixes:
        if column.endswith(suffix) and len(column) > len(suffix):
            return column[: -len(suffix)]
    return None


def check(
    ontology: dict,
    digest: dict | None = None,
    changes: str = "",
    look: list[str] | None = None,
    units: dict[str, list[str]] | None = None,
) -> list[str]:
    """The findings; code columns bound as plain attributes that name no concept go to
    ``look``, and the measures whose unit a person has to settle to ``units`` (``left``:
    no unit, left to the owner; ``unsupported``: a unit the digest does not give) -- listed
    for a person, not counted."""
    concepts = {c["id"]: c for c in ontology.get("concepts") or []}
    look = look if look is not None else []
    units = units if units is not None else {}
    reported: set[str] = set()  # db.table.column already named by a finding about its binding
    link_skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+link\s+skip", changes)}
    findings = _empty_concept_findings(ontology, concepts, changes)
    for representation in ontology.get("representations") or []:
        findings += _representation_findings(ontology, concepts, representation, reported, link_skipped)
    findings += _state_and_measure_findings(ontology, concepts, changes)
    findings += _unit_findings(
        ontology, digest, units.setdefault("left", []), units.setdefault("unsupported", [])
    )
    code_look: list[tuple[str, str]] = []
    findings += _code_column_findings(ontology, concepts, changes, code_look, reported)
    kind_findings = _kind_findings(ontology, concepts, changes, reported)
    findings += kind_findings
    look += [item for at, item in code_look if at not in reported]
    findings += _shared_attribute_findings(ontology, changes, reported)
    findings += _spelling_findings(ontology, changes)
    findings += _carrier_findings(ontology, concepts, changes)
    findings += _metric_findings(ontology)
    findings += _metric_evidence_findings(ontology)
    findings += report_check.findings(ontology, digest, changes)
    findings += _empty_repeat_findings(ontology, digest, changes)
    findings += value_check.findings(ontology, changes)
    findings += answer_check.findings(ontology, digest, changes)
    if digest is not None:
        findings += _rule_findings(ontology, digest, changes)
        findings += _inner_snapshot_findings(ontology, digest, changes)
        findings += _repeat_findings(ontology, digest, changes)
    return findings


def _candidate_findings(ontology: dict, profile_digest: dict, changes: str) -> list[str]:
    """``relation_candidate_unanswered``: a direct or self candidate of the profile digest
    with no relation between the concepts its tables represent and no skip line;
    ``join_key_unbound``: a ``gap`` candidate with an identifier on one side only, or two
    different ones; ``profile_digest_stale``: a digest sorted before the tables were mapped."""
    concept_of = {r["table"].lower(): r["concept"] for r in ontology.get("representations") or []}
    linked = {frozenset((r["from"], r["to"])) for r in ontology.get("relations") or []}
    skipped = {
        frozenset((a.lower(), b.lower()))
        for a, b in re.findall(r"`?([\w.]+)`?\s+`?([\w.]+)`?\s+candidate\s+skip", changes)
    }
    keys = {f"{r['table']}.{b['column']}".lower(): b.get("ref")
            for r in ontology.get("representations") or [] for b in r.get("bindings") or []
            if b["to"] in ("identifier", "foreign_identifier")}
    findings: list[str] = []
    stale: list[list[str]] = []
    for candidate in profile_digest.get("relation_candidates") or []:
        tables = [t.lower() for t in candidate["tables"]]
        concepts = [concept_of.get(t) for t in tables]
        if candidate.get("class") == "unmapped" and None not in concepts:
            stale.append(tables)
        if candidate.get("class") == "gap" and frozenset(tables) not in skipped:
            findings += _unbound_key(candidate, tables, keys)
        if candidate.get("class") not in ("direct", "self"):
            continue
        if None not in concepts and frozenset(concepts) in linked:
            continue
        if frozenset(tables) in skipped:
            continue
        pair = candidate["pairs"][0]
        findings.append(
            f"relation_candidate_unanswered  {tables[0]} ↔ {tables[1]}：平台 {candidate['tasks']} 个任务这样连接"
            f"（如 {pair['columns'][0]} = {pair['columns'][1]}），两端概念之间没有关系——建关系，或在 catalog_changes.md"
            f" 写一行 `{tables[0]} {tables[1]} candidate skip: <理由>`"
        )
    if stale:
        findings.append(
            f"profile_digest_stale  {len(stale)} 条连接记成「未入目录」，两端的表却都有表现（如 {stale[0][0]} ↔ {stale[0][1]}）："
            "这份摘要是建目录之前生成的，关系候选没有真正核对——改传 catalog build --table-profiles 写出的 onto/profile-digest.json"
        )
    return findings


def _unbound_key(candidate: dict, tables: list[str], keys: dict) -> list[str]:
    """``join_key_unbound``: tasks join a column bound to an identifier with one bound to
    something else. Two plain columns (a date, an organisation) are no key and need no answer."""
    for pair in candidate["pairs"]:
        bound = [keys.get(column.lower()) for column in pair["columns"]]
        if pair["tasks"] and any(bound):
            said = "，".join(f"{column} {'绑的是 ' + ref if ref else '没绑成标识'}"
                            for column, ref in zip(pair["columns"], bound))
            return [f"join_key_unbound  {tables[0]} ↔ {tables[1]}：平台 {pair['tasks']} 个任务按 {pair['columns'][0]} = "
                    f"{pair['columns'][1]} 连接，{said}——是同一个标识就改绑（外键绑 foreign_identifier），不是就在 "
                    f"catalog_changes.md 写一行 `{tables[0]} {tables[1]} candidate skip: <理由>`"]
    return []


SUGGESTED_TABLES = 10


def _suggested_tables(profile_digest: dict) -> list[str]:
    """The tables the catalog does not hold that the platform joins most, for a person."""
    found = [e for e in profile_digest.get("missing_tables") or [] if e["tasks"] > 1]
    found.sort(key=lambda e: (-e["tasks"], e["table"]))
    return [f"{e['table']}：{e['tasks']} 个任务连到它" + (
        f"，按 {e['identifier']} 连接，能支持关系 {'、'.join(e['relations'])}" if e.get("relations") else "")
        for e in found[:SUGGESTED_TABLES]]


def _empty_concept_findings(ontology: dict, concepts: dict, changes: str) -> list[str]:
    """``empty_concept``. A concept with a table of its own takes its attributes from that
    table's columns; one with none (only ever the target of a foreign identifier in this
    batch) may be cleared by ``<concept id> empty skip: <reason>``."""
    tables = {}
    for representation in ontology.get("representations") or []:
        tables.setdefault(representation.get("concept"), []).append(representation["table"])
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+empty\s+skip", changes)}
    findings = []
    for concept_id, concept in concepts.items():
        if concept.get("attributes"):
            continue
        if concept_id in tables:
            findings.append(
                f"empty_concept  {concept_id}：没有任何属性（它有自己的表 {'、'.join(tables[concept_id])}，"
                f"从这些表的列建属性）"
            )
        elif concept_id.lower() not in skipped:
            findings.append(
                f"empty_concept  {concept_id}：没有任何属性（本批没有它自己的表；属性确实只在本批以外的表里时，"
                f"在 catalog_changes.md 写一行 `{concept_id} empty skip: <理由>`）"
            )
    return findings


def _carrier_findings(ontology: dict, concepts: dict, changes: str) -> list[str]:
    """``relation_without_carrier``: an association or composition between two concepts
    with tables of their own that no foreign identifier carries."""
    holders, named = _end_widening(ontology)
    with_table = {r.get("concept") for r in ontology.get("representations") or []}
    carriers = []  # (concept of the table, concepts the column names, self, relation named)
    for representation in ontology.get("representations") or []:
        for binding in representation.get("bindings") or []:
            if binding.get("to") == "foreign_identifier":
                carriers.append((
                    representation.get("concept"), named(binding.get("ref")),
                    bool(binding.get("self_reference")), binding.get("relation"),
                ))
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+carrier\s+skip", changes)}
    findings = []
    for relation in ontology.get("relations") or []:
        if relation.get("kind") not in ("association", "composition"):
            continue
        rid, a, b = relation.get("id"), relation.get("from"), relation.get("to")
        if a not in with_table or b not in with_table or str(rid).lower() in skipped:
            continue
        if any(_carries(c, rid, a, b, holders) for c in carriers):
            continue
        findings.append(
            f"relation_without_carrier  {rid}：{a} 与 {b} 都有自己的表，但两端之间没有外部标识列"
            f"（也没有绑定用 relation 指向它），这条关系只有定义里的说法；补绑定、删关系，或在"
            f" catalog_changes.md 写一行 `{rid} carrier skip: <理由>`"
        )
    return findings


def _end_widening(ontology: dict):
    """``holders(concept)``: the concepts a table of ``concept`` binds as its own (a role's
    table, its player's too); ``named(ref)``: the concepts an identifier names (the one it
    identifies and the roles that one plays). The same rules as ``binding_owners`` and
    ``named_by`` in ``scope_lineage/catalog/index.py``, which this script cannot import;
    ``tests/core/test_catalog_relation_basis.py`` keeps the two the same."""
    concepts = {c["id"]: c for c in ontology.get("concepts") or []}
    identified: dict[str, set[str]] = {}  # identifier -> concepts it identifies or that list it
    for identifier in ontology.get("identifiers") or []:
        if identifier.get("identifies"):
            identified.setdefault(identifier["id"], set()).add(identifier["identifies"])
    for concept_id, concept in concepts.items():
        for ref in concept.get("identifiers") or []:
            identified.setdefault(ref, set()).add(concept_id)
    roles_of: dict[str, set[str]] = {}
    for concept_id, concept in concepts.items():
        if concept.get("kind") == "role" and concept.get("player"):
            roles_of.setdefault(concept["player"], set()).add(concept_id)

    def holders(concept_id: str) -> set[str]:
        concept = concepts.get(concept_id) or {}
        player = concept.get("player") if concept.get("kind") == "role" else None
        return {concept_id, player} if player else {concept_id}

    def named(ref: str) -> set[str]:
        targets = identified.get(ref, set())
        return set(targets).union(*(roles_of.get(t, set()) for t in targets))

    return holders, named


def _carries(carrier: tuple, rid: str, a: str, b: str, holders) -> bool:
    holder, names, self_reference, relation = carrier
    if relation:
        return relation == rid
    if a == b:
        return self_reference and a in holders(holder)
    return (bool(holders(holder) & {a}) and b in names) or (bool(holders(holder) & {b}) and a in names)


def _metric_findings(ontology: dict) -> list[str]:
    """``metric_incomplete``: a metric with no ``unit`` or ``additivity``, or one that adds
    up, averages or picks an extreme with no ``measure`` to do it over. A metric whose
    measure has no unit and leaves it to the owner has none to copy: no unit is not
    reported for it."""
    attributes = {a["id"]: a for a in _measures(ontology)}
    findings = []
    for metric in ontology.get("metrics") or []:
        measure = attributes.get(metric.get("measure") or "") or {}
        unit_left = bool(measure) and not measure.get("unit") and _left_to_owner(measure)
        missing = [
            key for key in ("measure", "unit", "additivity")
            if not metric.get(key)
            and (key != "measure" or metric.get("aggregation") in MEASURED_AGGREGATIONS)
            and (key != "unit" or not unit_left)
        ]
        if missing:
            findings.append(f"metric_incomplete  {metric['id']}：缺 {'、'.join(missing)}")
    return findings


def _metric_evidence_findings(ontology: dict) -> list[str]:
    """``metric_evidence_unbound``: a metric with a ``measure`` whose ``evidence`` names a
    column (``db.table.column``) that does not carry that measure -- bound as an attribute or
    a foreign attribute with the measure as its ref. The metric and its evidence are written in
    one step, the columns are bound to attributes in another; a reader is led to the columns
    that carry the measure and never sees the one the metric was written from. Evidence that
    is not three dotted parts (a table, a task), evidence on a table the catalog does not hold
    (one built from part of the tables) and metrics with no measure are not compared."""
    carriers: dict[str, list[str]] = {}
    bound_to: dict[str, str] = {}
    tables: set[str] = set()
    for representation in ontology.get("representations") or []:
        table = str(representation.get("table") or "")
        tables.add(table.lower())
        for binding in representation.get("bindings") or []:
            if not binding.get("column") or not binding.get("ref"):
                continue
            column = f"{table}.{binding['column']}"
            if binding.get("to") in ("attribute", "foreign_attribute"):
                carriers.setdefault(binding["ref"], []).append(column)
                bound_to.setdefault(column.lower(), binding["ref"])
    findings = []
    for metric in ontology.get("metrics") or []:
        measure = metric.get("measure")
        if not measure:
            continue
        carried = carriers.get(measure, [])
        own = {column.lower() for column in carried}
        for evidence in metric.get("evidence") or []:
            if not isinstance(evidence, str) or evidence.count(".") != 2 or evidence.lower() in own:
                continue
            if evidence.lower().rsplit(".", 1)[0] not in tables:
                continue  # a table this catalog does not hold: nothing to compare against
            other = bound_to.get(evidence.lower())
            said = f"绑的是 {other}" if other else "不是任何属性的承载列（可能不在表里）"
            findings.append(
                f"metric_evidence_unbound  {metric['id']}：evidence {evidence} {said}，不是度量 {measure}"
                f"（度量的承载列：{'、'.join(carried) or '无'}）"
            )
    return findings


def _representation_findings(
    ontology: dict, concepts: dict, representation: dict, reported: set[str],
    link_skipped: set[str] = frozenset(),
) -> list[str]:
    """``missing_participant``, ``event_reference_without_relation`` and
    ``attribute_beside_foreign_identifier`` of one table; the columns of the last go into
    ``reported``. ``link_skipped``: the ``db.table.column`` of ``link skip`` lines, lower case."""
    identifies = {i["id"]: i.get("identifies") for i in ontology.get("identifiers") or []}
    table, own = representation["table"], representation.get("concept")
    bindings = representation.get("bindings") or []
    findings = []
    pointers = {}  # column -> (concept it points at, identifier it holds)
    for binding in bindings:
        if binding.get("to") == "foreign_identifier":
            target = identifies.get(binding.get("ref"))
            if target and target != own:
                pointers[binding["column"]] = (target, binding.get("ref"))

    event = concepts.get(own) or {}
    if event.get("kind") == "event":
        participants = {p.get("concept") for p in event.get("participants") or []}
        _holders, named = _end_widening(ontology)
        linked = {
            frozenset((r.get("from"), r.get("to"))) for r in ontology.get("relations") or []
            if r.get("kind") in ("association", "composition")
        }
        for column, (target, ref) in pointers.items():
            kind = (concepts.get(target) or {}).get("kind")
            if kind not in ("entity", "role"):
                # Only an entity or a role can be a participant: another event is linked by a relation.
                at = f"{table}.{column}"
                if frozenset((own, target)) not in linked and at.lower() not in link_skipped:
                    findings.append(
                        f"event_reference_without_relation  {own}：{at} 指向 {target}"
                        f"（{kind or '未知种类'}，不能作参与者），两者之间没有关联 / 组成关系；"
                        f"目录起草者在 relations 里建两者之间的 association（或 composition），"
                        f"这一列其实不指向 {target} 时，在 catalog_changes.md 写一行 `{at} link skip: <理由>`"
                    )
                continue
            if not participants & named(ref):
                findings.append(
                    f"missing_participant  {own}：{table}.{column} 指向 {target}，它不在参与者里"
                )

    code_stems = {}
    for column, (target, _ref) in pointers.items():
        stem = _stem(column, CODE_SUFFIXES)
        if stem:
            code_stems[stem] = (column, target)
    for binding in bindings:
        if binding.get("to") != "attribute":
            continue
        stem = _stem(binding["column"], TEXT_SUFFIXES)
        if stem in code_stems:
            code_column, target = code_stems[stem]
            reported.add(f"{table}.{binding['column']}".lower())
            findings.append(
                f"attribute_beside_foreign_identifier  {table}.{binding['column']} 绑成 {binding.get('ref')}，"
                f"但同表 {code_column} 指向 {target}：可能是 {target} 的属性"
            )
    return findings


def _state_and_measure_findings(ontology: dict, concepts: dict, changes: str) -> list[str]:
    """``state_without_states`` and ``measure_without_unit``."""
    # An attribute is coded when it has a code set of its own or a binding of it lists one
    # (the rule ``catalog validate`` applies).
    bound_codes = {
        b.get("ref") for r in ontology.get("representations") or [] for b in r.get("bindings") or []
        if b.get("code_sets")
    }
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+states\s+skip", changes)}
    findings = []
    for concept_id, concept in concepts.items():
        # ``states`` is one state machine (an object) and only an entity carries it.
        coded = [
            a["id"] for a in concept.get("attributes") or []
            if a.get("category") == "state" and (a.get("code_set") or a["id"] in bound_codes)
        ]
        if (
            concept.get("kind") == "entity" and coded and not concept.get("states")
            and concept_id.lower() not in skipped
        ):
            findings.append(
                f"state_without_states  {concept_id}：状态属性 {'、'.join(coded)} 有码值集，概念没有 states"
                f"（挑描述生命周期的那一个写 states；都不是生命周期状态时，在 catalog_changes.md 写一行 "
                f"`{concept_id} states skip: <理由>`）"
            )
        for attribute in concept.get("attributes") or []:
            if (
                attribute.get("category") == "measure" and not attribute.get("unit")
                and not _left_to_owner(attribute)
            ):
                findings.append(f"measure_without_unit  {attribute['id']}：度量属性没有 unit")
    return findings


def _left_to_owner(attribute: dict) -> bool:
    """Whether the attribute's ``notes`` carry ``UNIT_LEFT_TO_OWNER``."""
    notes = attribute.get("notes")
    if isinstance(notes, list):
        notes = "；".join(str(note) for note in notes)
    return UNIT_LEFT_TO_OWNER in str(notes or "")


def _measures(ontology: dict) -> list[dict]:
    return [
        a for c in ontology.get("concepts") or [] for a in c.get("attributes") or []
        if a.get("category") == "measure"
    ]


def _bound_columns(ontology: dict) -> dict:
    """``attribute id -> [(db.table, column), ...]``: every column bound to it."""
    found: dict = {}
    for representation in ontology.get("representations") or []:
        for binding in representation.get("bindings") or []:
            if binding.get("ref") and binding.get("column"):
                found.setdefault(binding["ref"], []).append((representation["table"], binding["column"]))
    return found


def _digest_units(digest: dict) -> dict:
    """``(db.table, column) -> unit or ""`` (lower case) for every column the digest lists."""
    found: dict = {}
    for table in digest.get("tables") or []:
        name = str(table.get("table") or "").lower()
        for key, value in table.items():
            if not key.endswith("_columns") or not isinstance(value, list):
                continue
            for column in value:
                if isinstance(column, dict) and column.get("column"):
                    found[(name, str(column["column"]).lower())] = str(column.get("unit") or "").strip()
                elif isinstance(column, str):
                    found.setdefault((name, column.lower()), "")
    return found


def _unit_findings(ontology: dict, digest: dict | None, left: list[str], unsupported: list[str]) -> list[str]:
    """``unit_in_digest`` (with ``--digest``): a measure whose notes leave the unit to the
    owner while the digest gives a unit for a column bound to it. A measure with no unit and
    no such sentence is ``measure_without_unit`` already and is not reported twice.

    Listed, not counted: measures with no unit whose notes leave it to the owner (``left``),
    and, with ``--digest``, measures with a unit that no column bound to them has in the
    digest (``unsupported``). A measure none of whose bound columns the digest lists is not
    compared with it."""
    bound = _bound_columns(ontology)
    units = _digest_units(digest) if digest is not None else {}
    findings = []
    for attribute in _measures(ontology):
        columns = bound.get(attribute["id"]) or []
        listed = [
            (f"{table}.{column}", units[(table.lower(), column.lower())])
            for table, column in columns if (table.lower(), column.lower()) in units
        ]
        given = [(at, unit) for at, unit in listed if unit]
        where = "、".join(f"{table}.{column}" for table, column in columns) or "没有绑定的列"
        if _left_to_owner(attribute) and given:
            findings.append(
                f"unit_in_digest  {attribute['id']}：notes 写着「{UNIT_LEFT_TO_OWNER}」，digest 却给了所绑列的单位 "
                f"{'、'.join(f'{at} [{unit}]' for at, unit in given)}——照 digest 写 unit，去掉这句"
            )
        elif not attribute.get("unit"):
            if _left_to_owner(attribute):
                left.append(f"{attribute['id']}（{where}）")
        elif listed and not given:
            unsupported.append(f"{attribute['id']} [{attribute['unit']}]（{where}）")
    return findings


def _code_column_findings(
    ontology: dict, concepts: dict, changes: str, look: list[tuple[str, str]], reported: set[str]
) -> list[str]:
    """``code_attribute_without_relation``; the code columns naming no concept go to ``look``
    (``(db.table.column, line)``), the reported ones into ``reported``.
    A column may be cleared by ``<db.table.column> code skip: <reason>``. What the finding asks
    for depends on both concepts: an event's table naming an entity or a role lists it as a
    participant (participation relations are derived, never handwritten); anything else --
    another event included, which cannot be a participant -- gets a relation."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+code\s+skip", changes)}
    names = _concept_stems(concepts, ontology.get("identifiers") or [])
    attributes = {a["id"]: a for c in concepts.values() for a in c.get("attributes") or []}
    findings = []
    for representation in ontology.get("representations") or []:
        own = representation.get("concept")
        for binding in representation.get("bindings") or []:
            column = binding.get("column", "")
            if binding.get("to") != "attribute" or not column.endswith(POINTER_SUFFIXES):
                continue
            if (attributes.get(binding.get("ref")) or {}).get("code_set"):
                continue  # a coded value with its code set, not a pointer
            at = f"{representation['table']}.{column}"
            target = names.get(_stem(column, POINTER_SUFFIXES) or "")
            if target and target != own:
                if at.lower() in skipped:
                    continue
                reported.add(at.lower())
                if (concepts.get(own) or {}).get("kind") == "event" and (
                    (concepts.get(target) or {}).get("kind") in ("entity", "role")
                ):
                    action = (f"{own} 是事件：目录起草者把 {target} 列进它的 participants（没有标识符就先建），"
                              f"片段作者把这一列改绑 foreign_identifier（参与关系自动派生，不手写）")
                else:
                    action = (f"目录起草者在 relations 里建 {own} 与 {target} 的关系（没有标识符就先建），"
                              f"片段作者把这一列改绑 foreign_identifier")
                findings.append(
                    f"code_attribute_without_relation  {at} 绑成属性 {binding.get('ref')}（无码值集），"
                    f"列名词干指向 {target}。{action}；确实只是本概念自己的编号、或材料证明不了它指向 {target}，"
                    f"就在 catalog_changes.md 写一行 `{at} code skip: <理由>`"
                )
            else:
                look.append((at.lower(), f"{at}（{binding.get('ref')}）"))
    return findings


KIND_SUFFIXES = {"code": ("_code", "_no", "_id", "_cd"), "name": ("_name", "_nm", "_desc")}
KIND_ENDINGS = {"code": ("编码", "编号", "代码", "工号", "id"), "name": ("名称", "姓名", "描述")}
KIND_TEXT = {"code": "编码", "name": "名称"}


def _word_kind(word: str) -> str | None:
    """``code`` / ``name`` for a column name or an attribute id's last part, by its suffix or
    when it is the bare word (``name``, ``id``); ``None`` when neither."""
    word = word.lower()
    for kind, suffixes in KIND_SUFFIXES.items():
        if word in {s[1:] for s in suffixes} or _stem(word, suffixes):
            return kind
    return None


def _attribute_kind(attribute_id: str, name: str) -> str | None:
    """An attribute's kind from its id's last part and its name's ending; ``None`` when
    neither tells or the two disagree."""
    last = attribute_id.split(":", 1)[-1].rsplit(".", 1)[-1]
    text = name.strip().lower()
    clues = {_word_kind(last)} | {
        kind for kind, endings in KIND_ENDINGS.items() if text.endswith(endings)
    }
    clues.discard(None)
    return clues.pop() if len(clues) == 1 else None


def _kind_findings(ontology: dict, concepts: dict, changes: str, reported: set[str]) -> list[str]:
    """``binding_kind_mismatch`` (module docstring); a column in ``reported`` is skipped, the
    reported ones are added to it."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+kind\s+skip", changes)}
    attributes = {a["id"]: a for c in concepts.values() for a in c.get("attributes") or []}
    findings = []
    for representation in ontology.get("representations") or []:
        for binding in representation.get("bindings") or []:
            column, ref, to = binding.get("column", ""), binding.get("ref") or "", binding.get("to")
            at = f"{representation['table']}.{column}"
            if at.lower() in reported or at.lower() in skipped:
                continue
            column_kind = _word_kind(column)
            if column_kind is None:
                continue
            if to in ("identifier", "foreign_identifier") and column_kind == "name":
                what = f"绑成了标识符 {ref}（{'标识符' if to == 'identifier' else '外键标识符'}）"
                fix = "名称列不当标识符：改绑成那个概念的名称属性（本表概念的用 attribute，别的概念的用 foreign_attribute）"
            elif to in ("attribute", "foreign_attribute") and ref in attributes:
                attribute = attributes[ref]
                attribute_kind = _attribute_kind(ref, str(attribute.get("name") or ""))
                if attribute_kind is None or attribute_kind == column_kind:
                    continue
                what = f"绑到了{KIND_TEXT[attribute_kind]}属性 {ref}（{attribute.get('name')}）"
                fix = (f"改绑到同一概念的{KIND_TEXT[column_kind]}属性（没有就先建），"
                       f"编码列是外键的，按 code_attribute_without_relation 的做法改绑 foreign_identifier")
            else:
                continue
            reported.add(at.lower())
            findings.append(
                f"binding_kind_mismatch  {at} 是{KIND_TEXT[column_kind]}列，{what}。{fix}；"
                f"列里存的确实就是属性说的那种值（列名起错了），在 catalog_changes.md 写一行 `{at} kind skip: <理由>`"
            )
    return findings


def _shared_attribute_findings(ontology: dict, changes: str, reported: set[str]) -> list[str]:
    """``columns_share_attribute`` (module docstring): one finding per group; a column in
    ``reported`` (its binding already has a finding) is left out of the groups."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+shared\s+skip", changes)}
    findings = []
    for representation in ontology.get("representations") or []:
        table = representation["table"]
        groups: dict = {}
        for binding in representation.get("bindings") or []:
            if binding.get("to") not in ("attribute", "foreign_attribute") or not binding.get("ref"):
                continue
            if f"{table}.{binding.get('column')}".lower() in reported:
                continue
            # a column holding the code's meaning (``holds``) spells out the coded column beside
            # it: the same attribute in another form, not a second column for it
            holds = tuple(sorted(binding.get("holds") or ["code"]))
            columns = groups.setdefault((binding["ref"], binding.get("via") or "", holds), [])
            if binding.get("column") and binding["column"] not in columns:
                columns.append(binding["column"])
        for (ref, via, _holds), columns in groups.items():
            if len(columns) < 2 or any(f"{table}.{c}".lower() in skipped for c in columns):
                continue
            path = f"都经 {via}" if via else "都是本表概念自己的属性"
            findings.append(
                f"columns_share_attribute  {table}：{'、'.join(columns)} 都绑到 {ref}（{path}）——同一张表里一个属性只该有一列。"
                f"含义不同的（不同的时点、口径或角色），给各自建属性或改绑到对应的概念；只是同一个值的副本，保留一列，"
                f"其余改绑或写进属性的 notes；确实都该绑它，在 catalog_changes.md 为其中一列写一行 "
                f"`{table}.{columns[0]} shared skip: <理由>`"
            )
    return findings


def _spelling_findings(ontology: dict, changes: str) -> list[str]:
    """``column_spells_other_identifier`` (module docstring)."""
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+spelling\s+skip", changes)}
    spellings = []  # (column, table or "", identifier id), lower case
    for identifier in ontology.get("identifiers") or []:
        for spelling in identifier.get("spellings") or []:
            if spelling.get("column"):
                spellings.append((str(spelling["column"]).lower(), str(spelling.get("table") or "").lower(),
                                  identifier.get("id")))
    findings = []
    for representation in ontology.get("representations") or []:
        table = representation["table"]
        for binding in representation.get("bindings") or []:
            ref, column = binding.get("ref"), binding.get("column", "")
            if binding.get("to") not in ("identifier", "foreign_identifier") or not ref:
                continue
            spelled = sorted({
                identifier for name, on, identifier in spellings
                if name == column.lower() and on in ("", table.lower())
            })
            at = f"{table}.{column}"
            if not spelled or ref in spelled or at.lower() in skipped:
                continue
            others = "、".join(spelled)
            findings.append(
                f"column_spells_other_identifier  {at} 绑到标识符 {ref}，列名却是 {others} 的拼法（spellings）。"
                f"绑错了，片段作者改绑到 {others}；这一列确实是 {ref} 的一种拼法，目录起草者把它写进 {ref} 的 spellings"
                f"（不是 {others} 的拼法就从那里去掉）；都不改时，在 catalog_changes.md 写一行 `{at} spelling skip: <理由>`"
            )
    return findings


def _rule_findings(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``unabsorbed_rule``: a digest rule neither a constraint nor a report carries and no skip line names."""
    carried = {ref.lower() for c in ontology.get("constraints") or [] for ref in c.get("rules") or []}
    carried |= report_check.rules_carried(ontology)
    named = {m.lower() for m in re.findall(r"([\w.]+#r\d+)`?\s+skip", changes)}
    findings = []
    for table in digest.get("tables") or []:
        for rule in table.get("rules") or []:
            if rule.get("kind") not in RULE_KINDS:
                continue
            ref = f"{table['table']}#{rule['id']}"
            if ref.lower() not in carried and ref.lower() not in named:
                findings.append(
                    f"unabsorbed_rule  {ref} {rule['kind']}：{rule.get('text', '')} —— 没有约束或报表的 rules 引用它，"
                    f"catalog_changes.md 也没写 skip 理由"
                )
    return findings


def _inner_snapshot_findings(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``inner_snapshot_not_carried``: copies inside a partition the digest names and the
    table's representation does not, or not the same way."""
    held = {r["table"].lower(): r.get("inner_snapshot") for r in ontology.get("representations") or []}
    skipped = {m.lower() for m in re.findall(r"([\w.]+)`?\s+snapshot\s+skip", changes)}
    findings = []
    for table in digest.get("tables") or []:
        name, said = str(table.get("table") or "").lower(), table.get("inner_snapshot")
        if not said or name not in held or name in skipped:
            continue
        has = held[name]
        if said["copies"] == "one" and not has:
            continue  # nothing is judged by a single copy: leaving it out loses nothing
        if has and (has["column"].lower(), has["copies"]) == (said["column"].lower(), said["copies"]):
            continue
        now = f"写的是 {has['column']} / {has['copies']}" if has else "没有写"
        findings.append(
            f"inner_snapshot_not_carried  {name}：digest 写着分区内快照列（column {said['column']}，"
            f"copies {said['copies']}），表现的 inner_snapshot {now}——照 digest 抄，或在 catalog_changes.md"
            f" 写一行 `{name} snapshot skip: <理由>`"
        )
    return findings


GRAIN_SOURCE_TEXT = {"declared": "声明", "inferred": "推断", "proven": "证实"}


def _digest_joins(digest: dict) -> dict:
    """``(db.table, column) -> (joined_in, grain columns, grain source)`` (names lower case)
    for every digest column that carries ``joined_in``."""
    found: dict = {}
    for table in digest.get("tables") or []:
        name = str(table.get("table") or "").lower()
        grain = table.get("grain") if isinstance(table.get("grain"), dict) else {}
        columns = [str(column).lower() for column in grain.get("columns") or []]
        for key, value in table.items():
            if not key.endswith("_columns") or not isinstance(value, list):
                continue
            for column in value:
                if isinstance(column, dict) and column.get("column") and column.get("joined_in"):
                    found[(name, str(column["column"]).lower())] = (
                        column["joined_in"], columns, str(grain.get("source") or ""),
                    )
    return found


def _repeat_findings(ontology: dict, digest: dict, changes: str) -> list[str]:
    """``measure_repeats_within_grain``: an ``additive`` measure whose value, on some table,
    is joined in by keys that leave a grain column out (module docstring)."""
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+repeats\s+skip", changes)}
    joins = _digest_joins(digest)
    bound = _bound_columns(ontology)
    settled = {(rep["table"].lower(), binding["column"].lower()) for rep in ontology.get("representations") or []
               for binding in rep.get("bindings") or [] if "repeats_over" in binding}
    findings = []
    for attribute in _measures(ontology):
        if attribute.get("additivity") != "additive" or attribute["id"].lower() in skipped:
            continue
        places = []
        for table, column in bound.get(attribute["id"]) or []:
            fact = joins.get((table.lower(), column.lower()))
            if fact is None or not fact[1] or (table.lower(), column.lower()) in settled:
                continue
            hops, grain, source = fact
            open_hops = [
                hop for hop in hops
                if not set(grain) <= {str(key).lower() for key in hop.get("keys") or []}
            ]
            if open_hops:
                places.append((table, column, open_hops, grain, source))
        if not places or _notes_name_all(attribute, [table for table, *_ in places]):
            continue
        metrics = [
            metric["id"] for metric in ontology.get("metrics") or []
            if metric.get("measure") == attribute["id"] and metric.get("aggregation") == "sum"
            and metric.get("additivity") == "additive"
        ]
        said = "；".join(
            f"{table}.{column} 经 " + "、".join(
                f"{hop.get('rule')} 按 {'、'.join(hop.get('keys') or [])} 连接带入（fan-out {hop.get('fan_out')}）"
                for hop in hops
            ) + f"，键没盖住行粒度（{'、'.join(grain)}，粒度{GRAIN_SOURCE_TEXT.get(source, source or '来源未说明')}）"
            for table, column, hops, grain, source in places
        )
        uses = ("；以它为度量的 sum + additive 指标：" + "、".join(f"{m}（sum）" for m in metrics)) if metrics else ""
        findings.append(
            f"measure_repeats_within_grain  {attribute['id']}：{said}——同键的多行带同一个值{uses}。"
            "读 SQL 确认：重复的，在列出的每一列的绑定写 repeats_over（粒度里不在键里的那些列），粒度没有全写成列、点不出名的才在属性的 "
            "notes 写「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」（additivity 不为此改）；"
            f"不重复的，绑定写 repeats_over: []，或在 catalog_changes.md 写一行 `{attribute['id']} repeats skip: <理由>`"
        )
    return findings


def _empty_repeat_findings(ontology: dict, digest: dict | None, changes: str) -> list[str]:
    """``empty_repeats_on_shared_grain`` (module docstring)."""
    skipped = {m.lower() for m in re.findall(r"([\w:.]+)`?\s+repeats\s+skip", changes)}
    evidence = (ontology.get("evidence") or {}).get("representations") or {}
    measured = {table.lower(): said.get("key_uniqueness") or {} for table, said in evidence.items()}
    grains = {str(table.get("table") or "").lower(): table.get("grain") or {} for table in (digest or {}).get("tables") or []}
    findings = []
    for rep in ontology.get("representations") or []:
        name = rep["table"].lower()
        columns = [b["column"] for b in rep.get("bindings") or [] if b.get("repeats_over") == [] and b.get("status") != "confirmed"]
        key = measured.get(name) or {}
        if not columns or name in skipped or key.get("status") == "unique":
            continue
        if key.get("duplicate_groups"):
            why = f"实测粒度列有 {key['duplicate_groups']} 组重复"
        elif (grains.get(name) or {}).get("unique") == "no":
            why = "digest 写着粒度不唯一（unique: no）"
        else:
            continue
        findings.append(
            f"empty_repeats_on_shared_grain  {rep['table']}：{why}，{'、'.join(columns)} 的绑定却写着 repeats_over: []"
            "——粒度相同的几行是不是同一笔没有证明，读者会当成可以直接相加。粒度漏了列的，先补粒度；补不了的去掉这几列的"
            f"空列表；确实每行各是一笔的，在 catalog_changes.md 写一行 `{rep['table']} repeats skip: <理由>`"
        )
    return findings


def _notes_name_all(attribute: dict, tables: list[str]) -> bool:
    """Whether the attribute's ``notes`` name every table, by ``db.table`` or its table name."""
    notes = attribute.get("notes")
    if isinstance(notes, list):
        notes = "；".join(str(note) for note in notes)
    text = str(notes or "").lower()
    return all(table.lower().rpartition(".")[2] in text for table in tables)


def _concept_stems(concepts: dict, identifiers: list[dict]) -> dict:
    """``stem -> concept`` a code column's name may point at: the last word of each concept id
    (``concept:queue`` -> ``queue``) and the stem of each identifier spelling's column
    (``cust_id`` -> ``cust``)."""
    stems = {concept_id.rsplit(".", 1)[-1].split(":")[-1]: concept_id for concept_id in concepts}
    for identifier in identifiers:
        columns = [str(s.get("column") or "") for s in identifier.get("spellings") or []]
        columns.append(str(identifier.get("id") or "").split(":", 1)[-1])
        for column in columns:
            stem = _stem(column, POINTER_SUFFIXES)
            if stem and identifier.get("identifies"):
                stems.setdefault(stem, identifier["identifies"])
    return stems


def _ledger_findings(ontology: dict, loaded: list[dict]) -> list[str]:
    there = set()
    for value in ontology.values():
        for item in value if isinstance(value, list) else ():
            if isinstance(item, dict):
                there.add(item.get("id"))
                there.update(a.get("id") for a in item.get("attributes") or [] if isinstance(a, dict))
    findings = []
    for name, (change, target, seq) in change_ledger.standing(loaded).items():
        if "id" in target and (name in there) != (change == "added"):
            said = "加了它，目录里没有" if change == "added" else "删了它，目录里还在"
            findings.append(f"ledger_change_missing  {name}：第 {seq} 份改动{said}——"
                            "目录重新合并后没有重放：跑 `catalog changes replay`，再重做 S10g")
    return findings


def _load(path: Path, prefix: str) -> dict | None:
    if not path.is_file():
        print(f"文件不存在：{path}", file=sys.stderr)
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not str(data.get("doc_format", "")).startswith(prefix + "/"):
        found = data.get("doc_format") if isinstance(data, dict) else None
        print(f"{path} 不是 {prefix}（doc_format={found}）", file=sys.stderr)
        return None
    return data


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="catalog_check.py", usage="catalog_check.py ONTOLOGY_JSON "
                                     "[--digest DIGEST_JSON] [--changes CATALOG_CHANGES_MD] "
                                     "[--profile-digest PROFILE_DIGEST_JSON] [--ledger CHANGES_DIR] "
                                     "[--lineage ARTIFACTS_DIR]")
    parser.add_argument("ontology")
    parser.add_argument("--digest", help="digest/digest.json (catalog-digest/1)")
    parser.add_argument("--changes", help="catalog_changes.md, where a rule left out is named with its reason")
    parser.add_argument("--profile-digest", help="onto/profile-digest.json, written by catalog build --table-profiles")
    parser.add_argument("--ledger", help="changes/, the run's record of catalog changes")
    parser.add_argument("--lineage", help="artifacts/, holding the tasks' lineage.json")
    args = parser.parse_args(argv[1:])
    ontology = _load(Path(args.ontology), "ontology-json")
    if ontology is None:
        return 2
    digest = None
    if args.digest:
        digest = _load(Path(args.digest), "catalog-digest")
        if digest is None:
            return 2
    changes = ""
    if args.changes:
        if not Path(args.changes).is_file():
            print(f"文件不存在：{args.changes}", file=sys.stderr)
            return 2
        changes = Path(args.changes).read_text(encoding="utf-8")
    look: list[str] = []
    units: dict[str, list[str]] = {}
    suggested: list[str] = []
    findings = check(ontology, digest, changes, look, units)
    if args.profile_digest:
        profile_digest = _load(Path(args.profile_digest), "profile-digest")
        if profile_digest is None:
            return 2
        findings += _candidate_findings(ontology, profile_digest, changes)
        suggested = _suggested_tables(profile_digest)
    if args.ledger:
        if not Path(args.ledger).is_dir():
            print(f"目录不存在：{args.ledger}", file=sys.stderr)
            return 2
        try:
            findings += _ledger_findings(ontology, change_ledger.records(Path(args.ledger)))
        except change_ledger.Broken as error:
            print(f"改动账读不了：{error}", file=sys.stderr)
            return 2
    same_source: list[str] = []
    unread: list[str] = []
    if args.lineage:
        try:
            findings += source_check.findings(
                ontology, source_check.load(Path(args.lineage)), changes, same_source, unread)
        except source_check.NoLineage as error:
            print(error, file=sys.stderr)
            return 2
    for finding in findings:
        print(finding)
    if not args.lineage:
        print("没查：没带 --lineage，不知道有没有同源的列绑到不同标识符（same_source_bound_apart）")
    if unread:
        print(f"供人看（不计入）：{len(unread)} 张有表现的表没有血缘（没有任务写的源表，或产物不全），同源的列没查：{'、'.join(unread)}")
    if same_source:
        print(f"供人看（不计入）：{len(same_source)} 组列原样取自同一个上游列，却绑到同一概念的不同属性，或一边是标识符一边是属性——"
              "说的是同一件事就合成一个，否则不用处理")
        for item in same_source:
            print(f"  {item}")
    if suggested:
        print(f"供人看（不计入）：平台任务常连、目录里没有的表，前 {len(suggested)} 张，建议补进目录——"
              "编排者抄进 RESULT.md 的「待确认汇总」，由 owner 决定加哪些")
        for item in suggested:
            print(f"  {item}")
    if units["left"]:
        print(f"供人看（不计入）：{len(units['left'])} 个度量属性没有单位（材料没给，notes 写着「{UNIT_LEFT_TO_OWNER}」）——"
              "编排者抄进 RESULT.md 的「待确认汇总」交 owner，不用返工")
        for item in units["left"]:
            print(f"  {item}")
    if units["unsupported"]:
        print(f"供人看（不计入）：{len(units['unsupported'])} 个度量属性有 unit，digest 里所绑的列却都没有单位（单位没有材料依据）——"
              "编排者抄进 RESULT.md 的「待确认汇总」交 owner")
        for item in units["unsupported"]:
            print(f"  {item}")
    if look:
        print(f"供人看（不计入）：{len(look)} 个编码列绑成属性、无码值集、列名不指向已有概念——"
              "若其实指向一个还没建的对象，按 S10g 返工建概念；否则不用处理")
        for item in look:
            print(f"  {item}")
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
