"""``semantic packet``: every fact a writer needs about one target table, in one place.

A packet is deterministic. It gathers, per table the corpus writes: the table's metadata
with its comments, each producing task with its SQL, the input tables' metadata, and the
lineage facts the semantic profile (``describe``'s builder, the old semantic card)
already derives -- column sources and derivations, rules, keys, neighbours. A model
writes ``table-semantics/1`` from it; ``semantic validate`` checks that document against
it; its ``packet_digest`` says whether a document was written against the facts as they
are now.

Everything leaving this module passes :func:`~.names.scrub`: no owner key, no email.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable, Mapping, Optional

from . import packet_facts as facts
from ..session_relations import session_reads, unresolved_session_reads
from .digests import canonical_digest
from .names import _COMMENT_OR_STRING, bare_table, scrub
from .packet_comments import References, marker_keys
from .packet_confirmed import Confirmed
from .packet_context import _named_after
from .packet_notes import (
    RightSides,
    mark_outer_branches,
    mark_right_side_filters,
    mark_undecided_joins,
    mark_unfiltered_rankings,
    mark_verdict_paths,
)
from .packet_readers import READER_FILTERS, reader_filters
from .packet_sections import inputs_section, lineage_section, target_section, tasks_section

PACKET_FORMAT = "table-semantics-packet/1"

MetadataLookup = Callable[[str], Optional[dict]]


class PacketRefused(ValueError):
    """``--only`` named a table no packet can be built for; the message says why."""


class UnknownTables(PacketRefused):
    """``--only`` named a table the corpus neither writes nor reads."""

    def __init__(self, names: list[str]):
        super().__init__(f"the corpus neither writes nor reads a table named {', '.join(names)}, "
                         "and the metadata has no such table")
        self.names = names


SOURCE_KIND = "source"


def build_packets(
    documents: Iterable[tuple[dict, Optional[dict]]],
    *,
    tasks: Iterable[dict] = (),
    metadata: MetadataLookup | None = None,
    cards: dict | None = None,
    only: Iterable[str] | None = None,
    glossary: Mapping | None = None,
    patched: Mapping | None = None,
    name_convention: Mapping | None = None,
    table_profiles: Mapping[str, dict] | None = None,
    unit_evidence: dict[str, list] | None = None,
) -> list[dict]:
    """One packet per table the corpus writes (or per ``only`` table), sorted by name.

    ``documents`` are ``(lineage document, diagnostics or None)`` pairs; ``tasks`` the
    task JSON records ``{name, source_file, sql}``; ``metadata`` answers
    ``{comment, layer, domain, columns, partitioned, partition_columns}`` for a
    ``db.table`` or None; ``cards`` a ``tables-json/1`` document, built from
    ``documents`` when not given. Only the documents that write or read a selected
    table are profiled for the packets; the others serve the cards alone.

    ``glossary`` (a ``glossary-json/1`` document) and ``patched`` (the reviewed metadata
    patch as plain data, see :class:`~.packet_confirmed.Confirmed`) mark what the owner
    already confirmed; the caller has applied the patch to ``documents`` and ``metadata``
    already, so ``patched`` only says which of the comments are its answers.

    ``name_convention`` is the caller's table-name convention (``domain-profile/1``'s
    ``table_name_convention``: ``{"full": [suffix, ...], "incremental": [...]}``); without
    it every input's ``name_convention`` is ``unknown`` and none is a ``full_snapshot``.

    ``table_profiles`` (``db.table -> table-profile/1``) puts a table's measured
    conclusions under ``profile`` (:mod:`.packet_profile`); a table it does not name keeps
    the packet it always had. ``unit_evidence``, a dict the caller gives, is filled with each
    profiled table's candidate units (:mod:`.unit_evidence`): they go into the side file, never
    into the packet or its digest. A profile's long descriptions of a table or its columns
    stand in where the metadata has none.
    """
    documents = list(documents)
    tasks = list(tasks)  # read twice: the task index, then the unparsed-writer search
    wanted = {bare_table(name) for name in only} if only else None
    producers = [
        pair for pair in documents if wanted is None or document_writes(pair[0]) & wanted
    ]
    sources = sorted(wanted - set().union(*(document_writes(d) for d, _ in documents))) \
        if wanted else []
    profiles, cards = _profiles(producers, documents, cards, metadata)
    produced = _produced_statements(profiles)
    statements = _lineage_statements(producers)
    corpus = _Corpus(
        cards, _TaskIndex(tasks), metadata or (lambda _table: None), Confirmed(glossary, patched),
        _task_reads(documents), _right_side_shapes(statements), statements,
    )
    corpus.script = _task_statements(profiles)
    corpus.session = _session_reads(producers)
    corpus.session_unresolved = _session_reads(producers, unresolved_session_reads)
    corpus.name_convention = name_convention
    corpus.table_profiles = table_profiles or {}
    corpus.unit_evidence = unit_evidence if unit_evidence is not None else {}
    packed = set(produced if wanted is None else wanted)
    # A producer that also reads a packed table is profiled already.
    profiled = {id(pair[0]): profile for pair, profile in zip(producers, profiles)}
    others = [pair for pair in documents
              if id(pair[0]) not in profiled and document_reads(pair[0]) & packed]
    profiled.update(zip((id(pair[0]) for pair in others),
                        _profiles(others, documents, cards, metadata)[0]))
    reading = _reading_statements(
        [profiled[id(pair[0])] for pair in documents if id(pair[0]) in profiled], packed)
    corpus.filtered_later = _filtered_through_sessions(
        list(profiled.values()), _session_reads(producers + others))
    _check_sources(sources, corpus, tasks, reading)
    selected = _selected({**produced, **{table: [] for table in sources}}, only)
    return [
        _source_packet(table, reading.get(table, []), corpus) if table in sources
        else _with_reader_filters(
            _packet(table, produced[table], corpus), produced[table], reading.get(table, []), corpus)
        for table in selected
    ]


def _with_reader_filters(packet: dict, statements: list, reading: list, corpus) -> dict:
    """``packet`` with the conditions other tasks filter its table by (4.4.1), when some task
    reads it. Added after the digest is taken: no fact of the table."""
    found = reader_filters(
        packet["table"], reading, {task for task, _ in statements}, corpus.metadata,
        {column["name"] for column in packet["target"]["columns"] if column.get("partition")},
        corpus.filtered_later.get(packet["table"], set()))
    return {**packet, READER_FILTERS: scrub(found)} if found else packet


def _check_sources(sources: list[str], corpus, tasks: list[dict],
                   reading: dict[str, list]) -> None:
    """A table only read gets a packet when the corpus reads it and its metadata is known.

    A table no statement reads is still packed when the metadata knows it: the owner's
    list may name a table as an ontology input of its own. Its packet has no readers,
    and the summary line says "metadata only", so a misspelt name shows at once.

    Refused, in order: a table a task's SQL writes though the lineage has no such write (a
    task that did not parse -- calling it a source table would say something false); a
    table neither the lineage nor the metadata knows; a table whose table card names a
    producing task (another batch writes it: its packet needs that batch's lineage); a
    table with no metadata, whose packet would have no columns of its own.
    """
    for table in sources:
        writer = _unparsed_writer(table, tasks)
        if writer:
            raise PacketRefused(
                f"{table} is written by task {writer[0]} but its lineage has no write "
                f"({writer[1]} ...): re-parse that task, or fix its SQL if it does not parse")
    unknown = [t for t in sources if not reading.get(t) and not corpus.metadata(t)]
    if unknown:
        raise UnknownTables(unknown)
    for table in sources:
        producers = sorted({str(item.get("task")) for item in corpus.card(table).get("produced_by") or []})
        if producers:
            raise PacketRefused(
                f"{table} is written by task {', '.join(producers)} according to its table card, "
                "but the lineage given has no such write: pack it with the lineage of the batch "
                "that writes it")
    missing = [t for t in sources if not (corpus.metadata(t) or {}).get("columns")]
    if missing:
        raise PacketRefused(
            f"no metadata for source table {', '.join(missing)}: "
            "a table only read needs --schema columns")


_WRITE = re.compile(
    r"\b(?:INSERT\s+(?:INTO|OVERWRITE)(?:\s+TABLE)?|CREATE\s+(?:OR\s+REPLACE\s+)?TABLE"
    r"(?:\s+IF\s+NOT\s+EXISTS)?)\s+([`\w.${}]+)", re.IGNORECASE)
_CREATE = re.compile(r"\bCREATE\b", re.IGNORECASE)
_AS_QUERY = re.compile(r"^\s*(?:\([^;]*?\)\s*)?(?:[^;]*?\s)?AS\s*\(?\s*(?:SELECT|WITH)\b",
                       re.IGNORECASE)
_STRING = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")


def _unparsed_writer(table: str, tasks: Iterable[dict]) -> tuple[str, str] | None:
    """``(task, the statement's head)`` of a task whose SQL text writes ``table``.

    Read without parsing: comments and string literals are blanked first, so a commented
    out INSERT or a quoted one is no write, and a ``CREATE TABLE`` counts only with
    ``AS SELECT`` -- a bare DDL creates the table, it writes no row. Not found (accepted):
    a name without its database after ``USE``, ``MERGE INTO``, a database named by a
    parameter, ``LOAD DATA ... INTO TABLE``, ``CREATE TEMPORARY TABLE ... AS SELECT``; the
    packet only says no write was *parsed*.
    """
    for record in tasks:
        sql = _code_only(record)
        for match in _WRITE.finditer(sql):
            if bare_table(match.group(1).replace("`", "")) != table:
                continue
            if _CREATE.match(match.group(0)) and not _AS_QUERY.match(sql[match.end():]):
                continue
            head = " ".join(sql[match.start():match.end() + 40].split())
            return str(record.get("name")), head
    return None


def _code_only(record: Mapping) -> str:
    """A task's SQL with comments and string literals blanked. The CLI hands the text with
    its comments blanked over as ``code`` (by the scope package's comment reader); a caller
    that does not gets them blanked here, comments and strings in one left-to-right pass so
    an apostrophe inside a comment opens no string."""
    if record.get("code") is not None:
        return _STRING.sub(lambda m: " " * len(m.group(0)), str(record["code"]))
    return _COMMENT_OR_STRING.sub(lambda m: " " * len(m.group(0)), str(record.get("sql") or ""))


def _reading_statements(profiles: list[dict], sources: set[str]) -> dict[str, list[tuple]]:
    """``source table -> [(task, statement profile)]`` of every statement reading it."""
    found: dict[str, list[tuple]] = {}
    for profile in profiles:
        task = str(profile.get("task_id") or (profile.get("task") or {}).get("task_name") or "")
        for statement in profile.get("statements") or [profile]:
            read = {bare_table(item.get("table")) for item in statement.get("inputs") or []}
            for table in read & sources:
                found.setdefault(table, []).append((task, statement))
    return found


def document_writes(document: dict) -> set[str]:
    """``db.table`` names a lineage document finally writes, read without profiling it."""
    finals = document.get("final_table_states")
    names = list(finals) if isinstance(finals, dict) else [document.get("target_table")]
    return {bare_table(name) for name in names if name}


def document_reads(document: dict) -> set[str]:
    """``db.table`` names a lineage document reads, over every statement it holds."""
    statements = list((document.get("statement_lineage") or {}).values()) or [document]
    return {
        bare_table(name) for statement in statements for name in statement.get("source_tables") or []
    }


def _task_reads(documents: list) -> dict[str, set[str]]:
    """``task -> db.table`` names the task reads from outside itself, over all statements."""
    reads: dict[str, set[str]] = {}
    for document, _ in documents:
        task = _task_of(document)
        if task:
            reads.setdefault(str(task), set()).update(
                document_reads(document) - document_writes(document))
    return reads


def _task_of(document: dict):
    return document.get("task_id") or (document.get("task_meta") or {}).get("task_name")


def _lineage_statements(documents: list) -> dict[tuple, dict]:
    """Per ``(task, statement_id)``: the statement's lineage, keyed by task *and* statement,
    as two tasks name their scopes and blocks alike."""
    found: dict[tuple, dict] = {}
    for document, _ in documents:
        task = str(_task_of(document) or "")
        for statement in list((document.get("statement_lineage") or {}).values()) or [document]:
            found[(task, statement.get("statement_id"))] = statement
    return found


def _right_side_shapes(statements: Mapping[tuple, dict]) -> dict[tuple, RightSides]:
    """Per ``(task, statement_id)``: the structural shapes a right-side filter can have (B-V2).

    Asked of the statement's lineage, with the profile's own rules: the predicates that
    keep a ranking's first row, and the scopes that read an inline VALUES list.
    """
    from ..render.semantic_profile import first_row_filters, inline_values_scopes

    return {key: RightSides(first_row_filters(statement), set(inline_values_scopes(statement)))
            for key, statement in statements.items()}


def packet_digest(packet: Mapping) -> str:
    """Sixteen hex digits over every fact in the packet but the digest itself."""
    return canonical_digest({key: value for key, value in packet.items()
                             if key not in ("packet_digest", READER_FILTERS)})


def _target_partitions(metadata):
    """The lookup the profile reads a clause-free write's partition columns with: a
    target table's partition columns as the metadata states them; ``None`` without
    metadata."""
    if metadata is None:
        return None
    return lambda table: (metadata(bare_table(table)) or {}).get("partition_columns") or []


def _profiles(
    producers: list, documents: list, cards: dict | None, metadata=None
) -> tuple[list[dict], dict]:
    """The producers' semantic profiles, read with the corpus's table cards.

    Without ``--tables`` the cards are built from ``documents`` first -- the same two
    passes ``tables`` then ``describe --tables`` make -- so a packet always knows its
    downstream consumers and every JOIN another task proved unique.
    """
    from ..render.semantic_profile import build_semantic_profile
    from ..render.table_cards import apply_table_cards, build_table_cards

    partitions = _target_partitions(metadata)
    if cards is None:
        cards = build_table_cards(
            build_semantic_profile(doc, diag, target_partitions=partitions)
            for doc, diag in documents)
    # h4-usage (review-v1 I1): the findings a packet quotes judge a partition filter the
    # way the packet's 4.2 does, metadata first.
    verdict = facts.profile_partition_verdict(metadata) if metadata is not None else None
    profiles = [
        apply_table_cards(
            build_semantic_profile(doc, diag, table_cards=cards, target_partitions=partitions,
                                   partition_verdict=verdict),
            cards)
        for doc, diag in producers
    ]
    return profiles, cards


def _produced_statements(profiles: list[dict]) -> dict[str, list[tuple[str, dict]]]:
    """``db.table -> [(task, statement profile)]`` for every table a task finally writes."""
    produced: dict[str, list[tuple[str, dict]]] = {}
    for profile in profiles:
        # A bare 1.0 statement profile names its task inside, not above, its statement.
        task = str(profile.get("task_id") or (profile.get("task") or {}).get("task_name") or "")
        finals = {bare_table(name) for name in profile.get("produced_tables") or []}
        for statement in profile.get("statements") or [profile]:
            target = bare_table((statement.get("task") or {}).get("target_table"))
            if target and (target in finals or not finals):
                produced.setdefault(target, []).append((task, statement))
    return produced


def _session_reads(documents: list, answer=session_reads) -> dict[str, dict[str, dict[str, list[str]]]]:
    """``task -> statement_id -> {session relation it reads: the tables behind it}``, the
    contract's own answer (:func:`~scope_lineage.session_relations.session_reads`) with table
    names bare as the packet writes them; with ``unresolved_session_reads``, the session
    names left in the reads it could not resolve in full."""
    found: dict[str, dict[str, dict[str, list[str]]]] = {}
    for document, _ in documents:
        task = str(_task_of(document) or "")
        for statement_id, reads in answer(document).items():
            found.setdefault(task, {})[statement_id] = {
                bare_table(name): _dedupe_names(bare_table(table) for table in tables)
                for name, tables in reads.items()
            }
    return found


def _filtered_through_sessions(profiles: list[dict], session: dict) -> dict[str, set[str]]:
    """``table -> tasks`` with a statement that filters a session relation built from it."""
    found: dict[str, set[str]] = {}
    for task, statements in _task_statements(profiles).items():
        for statement in statements:
            if not any(facts.is_filter(rule) for rule in statement.get("rules") or []):
                continue
            for tables in session.get(task, {}).get(statement.get("statement_id"), {}).values():
                for table in tables:
                    found.setdefault(table, set()).add(task)
    return found


def _dedupe_names(names) -> list[str]:
    return list(dict.fromkeys(names))


def _task_statements(profiles: list[dict]) -> dict[str, list[dict]]:
    """``task -> [statement profile]`` in script order, every write of the task (G1)."""
    found: dict[str, list[dict]] = {}
    for profile in profiles:
        task = str(profile.get("task_id") or (profile.get("task") or {}).get("task_name") or "")
        found.setdefault(task, []).extend(profile.get("statements") or [profile])
    return found


def feeding_statements(statements: list[tuple[str, dict]], script: dict) -> list[tuple[str, dict, str]]:
    """G1: ``(task, statement, table it writes)`` of each earlier write of the same task that
    feeds a target-writing statement, transitively -- an intermediate table read later.

    Only a write before the reading statement counts, and never one of ``statements``.
    """
    own = {id(statement) for _task, statement in statements}
    found: list[tuple[str, dict, str]] = []
    queue = list(statements)
    while queue:
        task, reader = queue.pop(0)
        writes = script.get(task) or []
        position = next((i for i, item in enumerate(writes) if item is reader), len(writes))
        reads = {bare_table(item.get("table")) for item in reader.get("inputs") or []}
        for statement in writes[:position]:
            table = bare_table((statement.get("task") or {}).get("target_table"))
            if (table in reads and id(statement) not in own
                    and all(statement is not item for _t, item, _w in found)):
                found.append((task, statement, table))
                queue.append((task, statement))
    order = {id(item): i for items in script.values() for i, item in enumerate(items)}
    return sorted(found, key=lambda entry: order.get(id(entry[1]), 0))


def _selected(produced: dict, only: Iterable[str] | None) -> list[str]:
    if not only:
        return sorted(produced)
    wanted = list(dict.fromkeys(bare_table(name) for name in only))
    unknown = [name for name in wanted if name not in produced]
    if unknown:
        raise UnknownTables(unknown)
    return sorted(wanted)


class _TaskIndex:
    """Task JSON records, found by task name first and by source file second."""

    def __init__(self, records: Iterable[dict]):
        self.by_name: dict[str, dict] = {}
        self.by_file: dict[str, dict] = {}
        for record in records:
            self.by_name.setdefault(str(record.get("name")), record)
            self.by_file.setdefault(str(record.get("source_file")), record)

    def find(self, names: list, source_file) -> dict | None:
        for name in names:
            if name and str(name) in self.by_name:
                return self.by_name[str(name)]
        return self.by_file.get(str(source_file)) if source_file else None


class _Corpus:
    """What every packet reads besides its own statements, indexed once."""

    def __init__(
        self, cards: dict, tasks: _TaskIndex, metadata: MetadataLookup, confirmed: Confirmed,
        reads: dict[str, set[str]] | None = None,
        right_sides: dict[tuple, RightSides] | None = None,
        statements: dict[tuple, dict] | None = None,
    ):
        self.tasks = tasks
        self._reads = reads or {}
        self.right_sides = right_sides or {}
        self._statements = statements or {}
        # G1: `task -> [statement profile]` in script order, set by `build_packets`.
        self.script: dict[str, list[dict]] = {}
        # h3-cache: `task -> statement_id -> {session relation: tables behind it}`.
        self.session: dict[str, dict[str, dict[str, list[str]]]] = {}
        # review-v3 I1: the same shape, only for reads not resolved in full -- the session
        # names (definition reads no table, loop, too many hops) left in the answer.
        self.session_unresolved: dict[str, dict[str, dict[str, list[str]]]] = {}
        # `table -> tasks` that filter a session view built from it (4.4.1).
        self.filtered_later: dict[str, set[str]] = {}
        # WP11: the caller's table-name convention, or None (set by `build_packets`).
        self.name_convention: Optional[Mapping] = None
        # `db.table -> table-profile/1`, and the unit evidence built from them (set by
        # `build_packets`).
        self.table_profiles: Mapping[str, dict] = {}
        self.unit_evidence: dict[str, list] = {}
        self.confirmed = confirmed
        self._metadata = metadata
        self._looked_up: dict[str, Optional[dict]] = {}
        self._cards: dict[str, dict] = {}
        self._described: dict[str, dict[Optional[str], Optional[str]]] = {}
        self._written: dict[str, set] = {}
        tables: set[str] = set()
        for card in (cards or {}).get("tables") or []:
            name = bare_table(card.get("table"))
            tables.add(name)
            for spelling in [card.get("table"), *card.get("aliases", [])]:
                self._cards.setdefault(bare_table(spelling), card)
            for producer in card.get("produced_by") or []:
                self._written.setdefault(str(producer.get("task")), set()).add(name)

        # A comment's `[db.table.col]` is in the run when the table has a card: some task
        # of the corpus reads or writes it.
        self.references = References(tables, self.metadata)

    def metadata(self, table: str) -> Optional[dict]:
        if table not in self._looked_up:
            self._looked_up[table] = self._metadata(table)
        return self._looked_up[table]

    def platform_description(self, table: str, column: str | None = None) -> Optional[str]:
        """The long description the table's profile gives the table, or one of its columns."""
        if table not in self._described:
            profile = self.table_profiles.get(table) or {}
            self._described[table] = {
                None: (profile.get("platform") or {}).get("description"),
                **{str(c["column"]).lower(): c.get("description") for c in profile.get("columns") or []}}
        return self._described[table].get(column and str(column).lower())

    def card(self, table: str) -> dict:
        return self._cards.get(table, {})

    def tables_written_by(self, task: str) -> list[str]:
        return sorted(self._written.get(task, set()))

    def grain_columns(self, task: str, statement: dict) -> list[dict]:
        """The target column each logical grain key of a statement lands on (round 3 M1)."""
        from ..render.semantic_profile import grain_key_columns

        lineage = self._statements.get((task, statement.get("statement_id")))
        grain = (statement.get("output_shape") or {}).get("grain") or {}
        return grain_key_columns(lineage, grain) if lineage and grain.get("keys") else []

    def task_writes(self, task: str) -> list[dict]:
        """W6: ``[{statement_id, statement_index, table}]`` of every write ``task`` makes."""
        writes = [
            {"statement_id": statement_id, "statement_index": lineage.get("statement_index"),
             "table": bare_table(lineage.get("target_table"))}
            for (owner, statement_id), lineage in self._statements.items()
            if owner == task and lineage.get("target_table")
            and isinstance(lineage.get("statement_index"), int)
        ]
        return sorted(writes, key=lambda item: item["statement_index"])

    def scripts_of(self, statements: list[tuple[str, dict]]) -> list[tuple[list[dict], dict]]:
        """``(every lineage statement of the task, the one named)`` of each statement given."""
        found = []
        for task, statement in statements:
            lineage = self._statements.get((task, statement.get("statement_id")))
            if lineage is not None:
                found.append(([s for (owner, _), s in self._statements.items() if owner == task], lineage))
        return found

    def task_reads(self, task: str) -> set[str] | None:
        """What ``task`` reads over all its statements; ``None`` for a task not parsed."""
        return self._reads.get(task)


def _source_packet(table: str, reading: list[tuple[str, dict]], corpus: _Corpus) -> dict:
    """A table the corpus only reads: a written table's packet with every producing fact
    empty, ``kind: "source"`` and ``readers`` -- how each reading task reads it."""
    packet = _packet(table, [], corpus, extra={
        "kind": SOURCE_KIND, "readers": source_readers(table, reading, corpus)})
    return packet


_SUBQUERY = re.compile(r"\b(subq|cte|union|udtf):[\w$]+\s*")
_SCOPE_WORDS = {"subq": "子查询", "cte": "CTE", "union": "合并分支", "udtf": "展开"}


def source_readers(table: str, reading: list[tuple[str, dict]], corpus: _Corpus) -> list[dict]:
    """Per reading task: what it writes, how its table card says it reads ``table``, the
    rules that name ``table``'s columns and the columns it writes from them.

    Rules and columns are deduplicated by what they say and carry no task-local number,
    so another reader changing a line elsewhere does not change them.
    """
    by_task: dict[str, list[dict]] = {}
    for task, statement in reading:
        by_task.setdefault(task, []).append(statement)
    # The card has one `consumed_by` entry per statement (h6-readcols): a task reading the
    # table in two statements has two, and every one of them is how the task reads it.
    usage: dict[str, list[dict]] = {}
    for item in corpus.card(table).get("consumed_by") or []:
        usage.setdefault(str(item.get("task")), []).append(item)
    readers = []
    for task in sorted(by_task):
        rules, columns, partitions = [], [], set()
        for statement in by_task[task]:
            # Judged the way a written table's packet judges its inputs: a filter by the
            # metadata's partition columns, a JOIN by the ON conditions that pick this
            # table's partitions (``partition_reads``).
            statement_rules = facts.judged_statement_rules(task, statement, corpus.metadata)
            partitions |= facts.partition_read_columns(table, statement_rules)
            for rule in statement_rules:
                # h5-srcrule: a condition above a ranking / LIMIT layer reads this table's
                # column but is no filter on the table (its `tables` is empty, review-v2
                # I1). It is listed, with the columns it reads there and nothing in
                # `columns`, so the reader's usage `filter` has its rule and its caveat.
                after = sorted(c for c in rule.get("columns_after_row_selection") or []
                               if bare_table(c.rsplit(".", 1)[0]) == table)
                on_table = table in {bare_table(name) for name in rule.get("tables") or []}
                if not on_table and not after:
                    continue
                reads_partition = any(bare_table(read["table"]) == table
                                      for read in rule.get("partition_reads") or [])
                entry = {
                    "kind": rule["kind"], "expression": rule.get("expression"),
                    "columns": sorted(c for c in rule.get("columns") or []
                                      if bare_table(c.rsplit(".", 1)[0]) == table),
                    # Listed only for what it reads above the row-selecting layer, it picks
                    # none of this table's partitions (and `read_columns` says so), whatever
                    # the lineage's whole-WHERE name rule flagged on its empty `columns`.
                    "partition_filter": on_table and (bool(rule.get("partition_filter")) or reads_partition),
                    **({"columns_after_row_selection": after} if after else {}),
                    **({"join_type": rule["join_type"]} if rule.get("join_type") else {}),
                    # A dedup / window / union step says what it does in words; a DISTINCT
                    # has no expression, and only the words say a ranking keeps row 1.
                    # The subquery's task-local name goes: it shifts when the reader changes
                    # elsewhere, and two rankings alike in all else are one row.
                    **({"text": _SUBQUERY.sub(lambda m: _SCOPE_WORDS[m.group(1)] + " ", rule["text"])} if rule.get("text") else {}),
                }
                if entry not in rules:
                    rules.append(entry)
            target = bare_table((statement.get("task") or {}).get("target_table"))
            for field in statement.get("fields") or []:
                for source in field.get("sources") or []:
                    if bare_table(source.get("table")) != table:
                        continue
                    # The source's own transform: a field computed from several sources
                    # is DIRECT of one and an EXPRESSION of another.
                    entry = {"source": source.get("column"),
                             "column": f"{target}.{field.get('column')}",
                             "transform": source.get("transform") or field.get("transform"),
                             "summary": field.get("summary"),
                             **({"comment": field["target_comment"]}
                                if field.get("target_comment") else {})}
                    if entry not in columns:
                        columns.append(entry)
        read = _read_columns(usage.get(task) or [])
        # A task the reader's schedule waits on, named after this table (the usual sign of
        # the task that lands it), whose SQL the corpus does not have: a lead, not a write.
        registered = sorted({
            str(name) for statement in by_task[task]
            for name in (((statement.get("task") or {}).get("meta") or {}).get("upstream_tasks") or [])
            if _named_after(str(name).lower(), table)
        })
        readers.append({
            "task": task,
            "tables": corpus.tables_written_by(task),
            "role_in_task": _role_in_task(usage.get(task) or []),
            # h4-usage: `partition_filter` as these rules judge it, as an input's §3 does.
            "read_columns": [
                {"name": name, "usages": usages}
                for name, usages in facts.with_partition_usages(read, partitions & set(read)).items()
            ],
            "rules": rules,
            "columns": columns,
            **({"registered_writers": registered} if registered else {}),
        })
    return readers


def _read_columns(entries: list[dict]) -> dict[str, list]:
    """Column -> usages over every statement's card entry of one reader, merged as an
    input's §3 merges its statements (``_merge_used``): first seen first, each usage once."""
    read: dict[str, list] = {}
    for entry in entries:
        for column in entry.get("columns") or []:
            usages = read.setdefault(str(column.get("name")), [])
            usages.extend(u for u in column.get("usages") or [] if u not in usages)
    return read


def _role_in_task(entries: list[dict]):
    """The most specific role any of the reader's statements gives the table, as a
    profile input's ``role_in_task`` is the most specific of its ``roles`` (R7)."""
    from ..render.semantic_profile import ROLE_PRIORITY

    roles = [entry.get("role_in_task") for entry in entries if entry.get("role_in_task")]
    ranked = [role for role in ROLE_PRIORITY if role in roles]
    return (ranked or roles or [None])[0]


def _with_profile(packet: dict, statements: list[tuple[str, dict]], corpus: _Corpus) -> dict:
    """``packet`` with its table's measured conclusions, when a profile names the table."""
    from .packet_profile import conclusions
    from .unit_evidence import unit_evidence

    profile = corpus.table_profiles.get(packet["table"])
    if not profile:
        return packet
    corpus.unit_evidence[packet["table"]] = scrub(
        unit_evidence(packet, corpus.scripts_of(statements), corpus.table_profiles))
    return {**packet, "profile": scrub(conclusions(profile))}


def _packet(table: str, statements: list[tuple[str, dict]], corpus: _Corpus,
            extra: Mapping | None = None) -> dict:
    # Every rule row first, numbered once, then every note that names a rule by its number;
    # a note never adds or drops a rule (README 裁决 12).
    rules = [rule for task, statement in statements for rule in facts.statement_rules(task, statement)]
    for index, rule in enumerate(rules, start=1):
        rule["id"] = f"p{index}"
    facts.mark_partition_filters(rules, corpus.metadata)
    mark_undecided_joins(rules, statements)
    mark_verdict_paths(rules, statements)
    mark_unfiltered_rankings(rules, statements)
    mark_right_side_filters(rules, statements, corpus.right_sides)
    mark_outer_branches(rules)
    target = target_section(table, statements, corpus)
    feeders = feeding_statements(statements, corpus.script)
    feeder_rules = [rule for task, statement, _table in feeders
                    for rule in facts.statement_rules(task, statement)]
    facts.mark_partition_filters(feeder_rules, corpus.metadata)
    inputs = inputs_section(table, statements, rules, corpus, feeders, feeder_rules)
    lineage = lineage_section(table, statements, rules, target, corpus, inputs, feeders, feeder_rules)
    facts.drop_private(feeder_rules)
    facts.drop_private(rules)
    markers = marker_keys(
        [(table, column) for column in target["columns"]]
        + [(entry["table"], column) for entry in inputs for column in entry["columns"]]
    )
    packet = scrub({
        "doc_format": PACKET_FORMAT,
        "table": table,
        **({"kind": extra["kind"]} if extra else {}),
        "packet_digest": "",
        **({"comment_marker_keys": markers} if markers else {}),
        "target": target,
        "tasks": tasks_section(table, statements, corpus,
                               [column["name"] for column in target["columns"]]),
        "inputs": inputs,
        "lineage": lineage,
        **({"readers": extra["readers"]} if extra else {}),
    })
    packet = _with_profile(packet, statements, corpus)
    packet["packet_digest"] = packet_digest(packet)
    return packet
