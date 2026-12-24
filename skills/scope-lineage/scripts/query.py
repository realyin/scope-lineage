#!/usr/bin/env python3
"""Targeted extraction from scope-lineage artifacts.

A lineage.json can be large; an agent that reads the whole file into its context wastes
it and still has to find the needle. This script pulls only the answer out. Five
subcommands, stdlib only, Python 3.9+:

  summary <task_dir | lineage.json>          one task's status, statements, targets, gaps
  chain   [--expanded] <db.table.column> <path...>
                                             how one written field is derived, step by step
  impact  <db.table[.column]> <root>         who reads this table/column, across artifacts
  trace   [--upstream N] [--downstream N] <db.table[.column]> <root>
                                             walk lineage across tasks, N hops each way
  concept-impact [--depth N] [--attribute NAME] [--json]
                 <concept id | name> --ontology <ontology.json> --lineage <root>
                                             who breaks if this business concept changes

Paths may be task artifact directories (containing lineage.json), lineage.json files,
or (for impact/trace) a root directory that is scanned recursively. trace keeps a
routing index (.scope-lineage-index.json) at the corpus root and refreshes it
incrementally by file fingerprint; the artifacts stay the single source of truth.
Exit 0 on success (even when the answer is "not found" -- that IS the answer), 2 on
usage/IO errors.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple


_EXPRESSION_PREVIEW_CHARS = 500


def _candidate_lineage_paths(paths: list[str]) -> Iterator[Path]:
    for raw in paths:
        path = Path(raw)
        candidates: list[Path]
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            direct = path / "lineage.json"
            candidates = [direct] if direct.is_file() else sorted(path.rglob("lineage.json"))
        else:
            print(f"path does not exist: {path}", file=sys.stderr)
            raise SystemExit(2)
        for candidate in candidates:
            yield candidate


def _iter_task_docs(
    paths: list[str],
    stats: dict[str, int],
) -> Iterator[tuple[Path, dict]]:
    """Yield one document at a time so corpus scans do not retain prior artifacts."""
    for candidate in _candidate_lineage_paths(paths):
        try:
            document = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"cannot read {candidate}: {exc}", file=sys.stderr)
            continue
        if document.get("artifact_kind") == "task_lineage":
            stats["documents"] = stats.get("documents", 0) + 1
            yield candidate, document
        elif document.get("schema_version") == "1.0":
            stats["stale"] = stats.get("stale", 0) + 1


class _JsonByteReader:
    """Small JSON scanner used to skip large top-level values without decoding them."""

    def __init__(self, path: Path):
        self._handle = path.open("rb")
        self._buffer = b""
        self._position = 0

    def close(self) -> None:
        self._handle.close()

    def _fill(self) -> bool:
        if self._position < len(self._buffer):
            return True
        self._buffer = self._handle.read(64 * 1024)
        self._position = 0
        return bool(self._buffer)

    def peek(self) -> int | None:
        return self._buffer[self._position] if self._fill() else None

    def get(self) -> int:
        value = self.peek()
        if value is None:
            raise ValueError("unexpected end of JSON")
        self._position += 1
        return value

    def skip_whitespace(self) -> None:
        while self.peek() in {9, 10, 13, 32}:
            self.get()

    def expect(self, value: int) -> None:
        self.skip_whitespace()
        actual = self.get()
        if actual != value:
            raise ValueError(f"expected {chr(value)!r}, found {chr(actual)!r}")

    def read_string(self) -> str:
        self.skip_whitespace()
        if self.peek() != 34:
            raise ValueError("expected JSON string")
        return json.loads(self.read_value(store=True).decode("utf-8"))

    def read_value(self, *, store: bool) -> bytes:
        self.skip_whitespace()
        first = self.peek()
        if first is None:
            raise ValueError("missing JSON value")
        captured = bytearray()

        def take() -> int:
            value = self.get()
            if store:
                captured.append(value)
            return value

        if first == 34:
            escaped = False
            take()
            while True:
                value = take()
                if escaped:
                    escaped = False
                elif value == 92:
                    escaped = True
                elif value == 34:
                    return bytes(captured)

        if first in {91, 123}:
            closing = {91: 93, 123: 125}
            stack: list[int] = []
            in_string = False
            escaped = False
            while True:
                value = take()
                if in_string:
                    if escaped:
                        escaped = False
                    elif value == 92:
                        escaped = True
                    elif value == 34:
                        in_string = False
                    continue
                if value == 34:
                    in_string = True
                elif value in closing:
                    stack.append(closing[value])
                elif stack and value == stack[-1]:
                    stack.pop()
                    if not stack:
                        return bytes(captured)

        while self.peek() not in {44, 125, None}:
            take()
        return bytes(captured).rstrip()


_SUMMARY_TOP_LEVEL_FIELDS = {
    "analysis_status",
    "artifact_kind",
    "diagnostics",
    "final_table_states",
    "parse_status",
    "schema_version",
    "statement_sequence",
    "syntax_status",
    "task_id",
}


def _read_selected_top_level(path: Path, fields: set[str]) -> dict:
    reader = _JsonByteReader(path)
    selected: dict[str, object] = {}
    try:
        reader.expect(123)
        reader.skip_whitespace()
        if reader.peek() == 125:
            reader.get()
            return selected
        while True:
            key = reader.read_string()
            reader.expect(58)
            raw = reader.read_value(store=key in fields)
            if key in fields:
                selected[key] = json.loads(raw.decode("utf-8"))
            reader.skip_whitespace()
            delimiter = reader.get()
            if delimiter == 125:
                return selected
            if delimiter != 44:
                raise ValueError("expected ',' or '}' in top-level object")
    finally:
        reader.close()


def _iter_task_summaries(
    paths: list[str],
    stats: dict[str, int],
) -> Iterator[tuple[Path, dict]]:
    for candidate in _candidate_lineage_paths(paths):
        try:
            document = _read_selected_top_level(
                candidate,
                _SUMMARY_TOP_LEVEL_FIELDS,
            )
        except (OSError, ValueError) as exc:
            print(f"cannot read {candidate}: {exc}", file=sys.stderr)
            continue
        if document.get("artifact_kind") == "task_lineage":
            stats["documents"] = stats.get("documents", 0) + 1
            yield candidate, document
        elif document.get("schema_version") == "1.0":
            stats["stale"] = stats.get("stale", 0) + 1


def _report_stale(stale: int) -> None:
    if stale:
        print(f"note: skipped {stale} statement document(s) (schema_version 1.0) -- "
              "these look like artifacts from scope-lineage < 0.2.0; re-parse with the "
              "current version to get task documents")


def _split_column_ref(ref: str) -> tuple[str, str]:
    table, _, column = ref.rpartition(".")
    return table, column


def _table_matches(recorded: str, query: str) -> bool:
    """Artifacts record fully-qualified names (catalog.db.table); accept an
    under-qualified query (db.table) as a suffix match."""
    return recorded == query or recorded.endswith("." + query)


def _full_diagnostics(path: Path, summary: dict) -> dict | None:
    name = summary.get("full_diagnostics_file") or "diagnostics.json"
    candidate = path.parent / str(name)
    try:
        document = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return document if isinstance(document, dict) else None


# ---------------------------------------------------------------- summary


def _type_counts(items: list[dict]) -> str:
    counts: dict[str, int] = {}
    for item in items:
        name = str(item.get("type"))
        counts[name] = counts.get(name, 0) + 1
    return ", ".join(f"{name}x{count}" for name, count in sorted(counts.items()))


def _distinct(items: object) -> list[dict]:
    """The dict entries of one list, a repeated one counted once (as warnings.md does)."""
    entries = items if isinstance(items, list) else []
    return list({
        json.dumps(item, sort_keys=True): item for item in entries if isinstance(item, dict)
    }.values())


def _warnings_text(summary: dict, full: dict | None) -> str:
    """Every warning of the task, wherever diagnostics.json records it.

    lineage.json counts only the script-level warnings; what a single statement produced is
    under ``statement_diagnostics``. (Fact gaps need no such sum: parsing already lifts each
    statement's gaps to the task level.)
    """
    if full is None:
        return (
            f"{int(summary.get('warning_count') or 0)} at task level; "
            "statement level unknown (diagnostics.json unavailable)"
        )
    found = _distinct(full.get("warnings"))
    places = [f"task {len(found)}"]
    for statement_id, entry in sorted((full.get("statement_diagnostics") or {}).items()):
        own = _distinct(entry.get("warnings") if isinstance(entry, dict) else None)
        if own:
            places.append(f"{statement_id} {len(own)}")
            found.extend(own)
    if not found:
        return "0"
    return f"{len(found)}  ({_type_counts(found)})  [{', '.join(places)}]"


def cmd_summary(args: list[str]) -> int:
    stats: dict[str, int] = {}
    for path, doc in _iter_task_summaries(args or ["."], stats):
        print(f"task: {doc.get('task_id')}  ({path})")
        print(f"  parse_status: {doc.get('parse_status')}  syntax_status: {doc.get('syntax_status')}")
        analysis = doc.get("analysis_status") or {}
        blocking_reasons = analysis.get("blocking_reasons") or []
        print(f"  analysis_status: {analysis.get('status')}"
              + (f"  blocking_reasons: {', '.join(blocking_reasons)}" if blocking_reasons else ""))
        for statement in doc.get("statement_sequence") or []:
            print(
                f"  {statement.get('statement_id')}: {statement.get('stmt_kind')}"
                f" [{statement.get('category')}] -> {statement.get('model_status')}"
            )
        finals = doc.get("final_table_states") or {}
        if finals:
            print(f"  final tables: {', '.join(sorted(finals))}")
        diagnostics = doc.get("diagnostics") or {}
        full = _full_diagnostics(path, diagnostics)
        gap_types = diagnostics.get("lineage_fact_gap_types") or {}
        gap_count = int(diagnostics.get("lineage_fact_gap_count") or 0)
        print(f"  warnings: {_warnings_text(diagnostics, full)}")
        gap_suffix = (
            f"  ({', '.join(f'{k}x{v}' for k, v in sorted(gap_types.items()))})"
            if gap_types
            else ""
        )
        if gap_count:
            root_gap_count = None if full is None else sum(
                gap.get("root_impact") is True
                for gap in full.get("lineage_fact_gaps") or []
                if isinstance(gap, dict)
            )
            root_text = "unknown (diagnostics.json unavailable)" if root_gap_count is None else str(root_gap_count)
            gap_suffix += f"  root_impact: {root_text}"
        print(f"  fact_gaps: {gap_count}{gap_suffix}")
    _report_stale(stats.get("stale", 0))
    if not stats.get("documents"):
        print("no task lineage.json found")
    return 0


# ---------------------------------------------------------------- chain


def _render_expression(value: object, *, expanded: bool) -> str:
    text = str(value or "")
    if expanded or len(text) <= _EXPRESSION_PREVIEW_CHARS:
        return text
    return (
        text[:_EXPRESSION_PREVIEW_CHARS]
        + "... [truncated; rerun chain with --expanded]"
    )


def _print_chain(entry: dict, column: str, *, expanded: bool) -> bool:
    found = False
    for chain in entry.get("field_mapping_chains") or []:
        if chain.get("target_field") != column:
            continue
        found = True
        print(f"  chain -> {chain.get('target_field')}  "
              f"[{chain.get('chain_type')}, trace: {chain.get('trace_status')}]")
        if chain.get("missing_reasons"):
            print(f"    incomplete because: {', '.join(chain['missing_reasons'])}")
        for step in chain.get("ordered_steps") or []:
            print(f"    step {step.get('step_no')} @{step.get('scope_id')} "
                  f"[{step.get('step_type')}/{step.get('transform')}]: "
                  f"{_render_expression(step.get('expression_sql'), expanded=expanded)}")
        roots = chain.get("root_source_fields") or []
        if roots:
            rendered = ", ".join(
                r if isinstance(r, str)
                else f"{r.get('table')}.{r.get('field') or r.get('column')}"
                for r in roots
            )
            print(f"    physical roots: {rendered}")
        print(
            "    expanded: "
            + _render_expression(chain.get("expanded_expression"), expanded=expanded)
        )
    for item in entry.get("end_to_end_lineage") or []:
        if item.get("column") != column:
            continue
        found = True
        sources = item.get("physical_sources") or []
        rendered = ", ".join(f"{s.get('table')}.{s.get('column')} ({s.get('transform')})" for s in sources)
        print(f"  e2e: {column} [{item.get('transform')}, source_kind: {item.get('source_kind')}, "
              f"trace_complete: {item.get('trace_complete')}]")
        print(
            "    expression: "
            + _render_expression(item.get("expression"), expanded=expanded)
        )
        print(f"    physical sources: {rendered or '(none - generated/rowset)'}")
        for generated in item.get("generated_sources") or []:
            print(f"    generated: {generated.get('source_type')} {generated.get('value') or ''}")
    return found


def cmd_chain(args: list[str]) -> int:
    expanded = "--expanded" in args
    args = [arg for arg in args if arg != "--expanded"]
    if len(args) < 2:
        print(
            "usage: query.py chain [--expanded] <db.table.column> <artifact path...>",
            file=sys.stderr,
        )
        return 2
    table, column = _split_column_ref(args[0])
    found = False
    stats: dict[str, int] = {}
    for path, doc in _iter_task_docs(args[1:], stats):
        task_hits = [
            item for item in doc.get("end_to_end_lineage") or []
            if _table_matches(str(item.get("table")), table) and item.get("column") == column
        ]
        entry_hits = [
            (sid, entry) for sid, entry in (doc.get("statement_lineage") or {}).items()
            if _table_matches(str(entry.get("target_table")), table)
        ]
        if not task_hits and not entry_hits:
            continue
        print(f"task: {doc.get('task_id')}  ({path})")
        for item in task_hits:
            found = True
            print(f"  final state {item.get('target_state')} "
                  f"[trace_complete: {item.get('trace_complete')}]")
            if item.get("missing_reasons"):
                print(f"    incomplete because: {', '.join(item['missing_reasons'])}")
            for source in item.get("value_sources") or []:
                print(f"    <- {source.get('table')}.{source.get('column')} "
                      f"[{source.get('source_kind')}, state: {source.get('state_id')}]")
        for sid, entry in entry_hits:
            if _print_chain(entry, column, expanded=expanded):
                found = True
    _report_stale(stats.get("stale", 0))
    if not found:
        print(f"{table}.{column}: not found in the given artifacts "
              "(check the table name is fully qualified and the artifacts cover this task)")
    return 0


# ---------------------------------------------------------------- impact


def cmd_impact(args: list[str]) -> int:
    if len(args) < 2:
        print("usage: query.py impact <db.table[.column]> <artifacts root>", file=sys.stderr)
        return 2
    ref = args[0]
    hits: list[str] = []
    stats: dict[str, int] = {}
    for path, doc in _iter_task_docs(args[1:], stats):
        for sid, entry in (doc.get("statement_lineage") or {}).items():
            # try table-only first; fall back to table.column
            source_tables = entry.get("source_tables") or []
            table_ref, column_ref = ref, None
            if not any(_table_matches(str(s), table_ref) for s in source_tables):
                table_ref, column_ref = _split_column_ref(ref)
                if not any(_table_matches(str(s), table_ref) for s in source_tables):
                    continue
            for item in entry.get("end_to_end_lineage") or []:
                for source in item.get("physical_sources") or []:
                    if not _table_matches(str(source.get("table")), table_ref):
                        continue
                    if column_ref and source.get("column") != column_ref:
                        continue
                    hits.append(
                        f"{doc.get('task_id')} {sid}: "
                        f"{entry.get('target_table')}.{item.get('column')} "
                        f"<- {source.get('table')}.{source.get('column')} ({source.get('transform')})"
                    )
    _report_stale(stats.get("stale", 0))
    document_count = stats.get("documents", 0)
    if hits:
        print(f"consumers of {ref}: {len(hits)} edge(s) across {document_count} task doc(s)")
        for line in sorted(set(hits)):
            print(f"  {line}")
    else:
        print(f"no consumers found for {ref} across {document_count} task doc(s)")
    return 0


# ---------------------------------------------------------------- trace

_INDEX_FILE_NAME = ".scope-lineage-index.json"
# 2: `edges`, per target, instead of one source list per task
# 3: a relation that lives in the task's session is told apart from a stored table
_INDEX_SCHEMA_VERSION = 3


class _Relation(NamedTuple):
    """A stored table, or one state of a relation that lives only in one task's session.

    A stored table is its name, and joins tasks. A temporary view is not: another task's view
    of the same name, a stored table of that name and the same view defined again are all
    other relations, so ``state`` says which definition it is and ``rel`` which artifact.
    """

    table: str
    state: str = ""  # empty for a stored table
    rel: str = ""  # filled in when the relation leaves its own document


def _same_relation(a: _Relation, b: _Relation) -> bool:
    return a == b if a.state or b.state else _same_table(a.table, b.table)


def _index_fingerprint(path: Path) -> list[int]:
    stat = path.stat()
    return [stat.st_mtime_ns, stat.st_size]


def _effect_source_tables(effect: dict) -> set[str]:
    """The tables a DELETE / UPDATE / MERGE reads, which only its effect records."""
    groups = [
        (effect.get("rowset_effect") or {}).get("membership_sources"),
        effect.get("condition_sources"),
        *(item.get("value_sources") for item in effect.get("assignments") or []),
    ]
    return {
        str(source["table"])
        for group in groups
        for source in group or []
        if source.get("table") and source["table"] != "UNKNOWN"
    }


def _statement_reads(document: dict) -> Iterator[tuple[dict, str, set[str]]]:
    """``(statement, target table, tables it reads)`` in script order."""
    lineage = document.get("statement_lineage") or {}
    for statement in document.get("statement_sequence") or []:
        entry = lineage.get(statement.get("statement_id")) or {}
        target = statement.get("target_table") or entry.get("target_table")
        if not target:
            continue
        reads = _effect_source_tables(statement.get("effect") or {}) - {target}
        yield statement, str(target), reads | set(entry.get("source_tables") or [])


class _Write(NamedTuple):
    statement: dict
    target: _Relation
    reads: set[_Relation]
    before: _Relation | None  # the state this write adds to; None when it replaces it


def _task_writes(document: dict) -> Iterator[_Write]:
    """Every write in script order, each name resolved to what it meant at that point."""
    session: dict[str, str] = {}  # session relation -> its current state
    for statement, target, tables in _statement_reads(document):
        reads = {_Relation(table, session.get(table, "")) for table in tables}
        rowset = (statement.get("effect") or {}).get("rowset_effect") or {}
        operation = rowset.get("operation")
        before = _Relation(target, session.get(target, ""))
        if operation == "DROP_RELATION" and before.state:
            del session[target]  # the name is free again; no table was written
            continue
        if statement.get("is_session_scoped_relation") or (
            before.state and statement.get("stmt_kind") != "CTAS"
        ):
            session[target] = str(statement.get("output_state") or statement.get("statement_id"))
        else:
            session.pop(target, None)
        # The first write to a new temporary table finds it empty, whatever its name held.
        created = not before.state and session.get(target)
        replaces = created or operation in {"REPLACE", "DROP_RELATION"}
        yield _Write(
            statement,
            _Relation(target, session.get(target, "")),
            reads,
            None if replaces else before,
        )


def _task_edges(document: dict) -> dict[_Relation, set[_Relation]]:
    """{written relation: every relation it depends on}, one task as one hop.

    A statement's target depends on what that statement reads, plus whatever those tables
    were built from earlier in the same script -- a staging table or temporary view passes
    its sources on. A name written twice passes on what it held when it was read.
    """
    edges: dict[_Relation, set[_Relation]] = {}
    held: dict[_Relation, set[_Relation]] = {}  # what the current content was built from
    for _, target, reads, before in _task_writes(document):
        sources = set(reads)
        for read in reads:
            # A session view is only ever read under its own name; `db.v` is another table.
            for name in [read] if read in held else [
                name for name in held if not name.state and _same_relation(name, read)
            ]:
                sources |= held[name]
        content = sources if before is None else held.get(before, set()) | sources
        # A state of a session relation is a relation of its own, so it has all it holds.
        edges.setdefault(target, set()).update(content if target.state else sources)
        held[target] = content
    return edges


def _column_rows(
    document: dict, rel: str
) -> list[tuple[_Relation, str, set[tuple[_Relation, str]]]]:
    """``(written relation, column, the columns it reads)``, one statement as one hop.

    ``end_to_end_lineage`` describes the state each table ends the script in. A session
    relation that was dropped or defined again was still read before that, so its earlier
    states are taken from the statements that built them.
    """
    writes = list(_task_writes(document))
    states = {write.target.state for write in writes} - {""}

    def relation(table: object, state: object) -> _Relation:
        return _Relation(str(table), str(state), rel) if state in states else _Relation(str(table))

    rows = []
    described = set()
    for item in document.get("end_to_end_lineage") or []:
        target = relation(item.get("table"), item.get("target_state"))
        described.add(target.state)
        sources = {
            (relation(source.get("table"), source.get("source_state")), str(source.get("column")))
            for source in item.get("value_sources") or []
            if source.get("source_kind") == "physical_field"
        }
        rows.append((target, str(item.get("column")), sources))

    lineage = document.get("statement_lineage") or {}
    held: dict[str, dict[str, set[tuple[_Relation, str]]]] = {}
    for statement, target, reads, before in writes:
        if not target.state:
            continue
        read_as = {read.table: relation(*read[:2]) for read in reads}
        columns = {
            column: set(sources)
            for column, sources in (held.get(before.state, {}) if before else {}).items()
        }
        entry = lineage.get(statement.get("statement_id")) or {}
        for item in entry.get("end_to_end_lineage") or []:
            columns.setdefault(str(item.get("column")), set()).update(
                (read_as.get(str(source.get("table")), _Relation(str(source.get("table")))),
                 str(source.get("column")))
                for source in item.get("physical_sources") or []
            )
        held[target.state] = columns
        if target.state not in described:
            rows.extend(
                (relation(*target[:2]), column, sources) for column, sources in columns.items()
            )
    return rows


def _index_scan_doc(path: Path) -> dict | None:
    """Extract the routing facts for one lineage.json, or None if unreadable."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"cannot read {path}: {exc}", file=sys.stderr)
        return None
    entry: dict[str, object] = {"task": document.get("artifact_kind") == "task_lineage"}
    if entry["task"]:
        writes = list(_task_writes(document))
        session = {write.target for write in writes if write.target.state}
        stored = {write.target.table for write in writes if not write.target.state}
        only_session = {relation.table for relation in session} - stored
        entry["task_id"] = document.get("task_id")
        entry["targets"] = sorted(set(document.get("final_table_states") or {}) - only_session)
        entry["sources"] = sorted(
            {read.table for write in writes for read in write.reads if not read.state}
        )
        # A relation is written [table, state], with an empty state for a stored table.
        entry["session"] = sorted([table, state] for table, state, _ in session)
        entry["edges"] = [
            [list(target[:2]), sorted(list(source[:2]) for source in sources)]
            for target, sources in sorted(_task_edges(document).items())
            if sources
        ]
    return entry


def _load_index(root: Path) -> dict[str, dict]:
    """Return {relative lineage.json path: routing entry}, refreshed incrementally.

    The index file is a pure cache over the artifacts: any doc whose fingerprint
    (mtime, size) changed is re-scanned, new docs are added, deleted docs dropped.
    The artifacts stay the single source of truth.
    """
    index_path = root / _INDEX_FILE_NAME
    stored: dict[str, dict] = {}
    had_index = False
    if index_path.is_file():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = None
        if isinstance(loaded, dict) and loaded.get("index_schema_version") == _INDEX_SCHEMA_VERSION:
            stored = loaded.get("docs") or {}
            had_index = True

    docs: dict[str, dict] = {}
    added = changed = 0
    seen: set[str] = set()
    for candidate in sorted(root.rglob("lineage.json")):
        rel = str(candidate.relative_to(root))
        seen.add(rel)
        fingerprint = _index_fingerprint(candidate)
        prior = stored.get(rel)
        if prior is not None and prior.get("fingerprint") == fingerprint:
            docs[rel] = prior
            continue
        entry = _index_scan_doc(candidate)
        if entry is None:
            continue
        entry["fingerprint"] = fingerprint
        docs[rel] = entry
        if prior is None:
            added += 1
        else:
            changed += 1
    removed = sum(1 for rel in stored if rel not in seen)

    task_docs = sum(1 for entry in docs.values() if entry.get("task"))
    if not had_index:
        status = f"index: built ({task_docs} task docs)"
    elif added or changed or removed:
        status = f"index: updated (+{added} ~{changed} -{removed}, {task_docs} task docs)"
    else:
        status = f"index: reused ({task_docs} task docs)"
    print(status, file=sys.stderr)

    if not had_index or added or changed or removed:
        payload = {"index_schema_version": _INDEX_SCHEMA_VERSION, "docs": docs}
        try:
            index_path.write_text(json.dumps(payload), encoding="utf-8")
        except OSError as exc:
            print(f"cannot write {index_path}: {exc}", file=sys.stderr)
    return docs


def _routing_maps(docs: dict[str, dict]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    producers: dict[str, list[str]] = {}
    consumers: dict[str, list[str]] = {}
    for rel, entry in sorted(docs.items()):
        if not entry.get("task"):
            continue
        for table in entry.get("targets") or []:
            producers.setdefault(table, []).append(rel)
        for table in entry.get("sources") or []:
            consumers.setdefault(table, []).append(rel)
    return producers, consumers


def _same_table(a: str, b: str) -> bool:
    """One corpus records the same table under several qualification levels
    (dwd.t in hive-style reads, catalog.dwd.t at the iceberg writer); treat a
    name that is a dotted suffix of the other as the same table."""
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def _equiv_key(table: str) -> tuple[str, ...]:
    return tuple(table.split(".")[-2:])


def _resolve_tables(known: set[str], query: str) -> list[str]:
    """All known spellings equivalent to the query, one (the most qualified)
    per logical table."""
    groups: dict[tuple[str, ...], list[str]] = {}
    for table in known:
        if _same_table(table, query):
            groups.setdefault(_equiv_key(table), []).append(table)
    return sorted(max(names, key=len) for names in groups.values())


def _routing_lookup(routing: dict[str, list[str]], table: str) -> list[str]:
    rels: list[str] = []
    for known, entries in routing.items():
        if _same_table(known, table):
            rels.extend(rel for rel in entries if rel not in rels)
    return rels


class _TaskEdges:
    """The edges each task proves, between whole tables or between columns."""

    def __init__(self, root: Path, docs: dict[str, dict]):
        self._root = root
        self._docs = docs
        self._tables: dict[str, list] = {}
        self._columns: dict[str, list] = {}

    def of(self, rel: str, *, columns: bool) -> list:
        """``[(target relation, its column, {(source relation, its column)})]`` of one task;
        the columns are None between whole tables."""
        found = self._columns if columns else self._tables
        if rel not in found:
            found[rel] = self._read_columns(rel) if columns else self._read_tables(rel)
        return found[rel]

    def _read_tables(self, rel: str) -> list:
        def relation(stored: list[str]) -> _Relation:
            table, state = stored
            return _Relation(table, state, rel if state else "")

        rows = []
        for stored, sources in self._docs[rel].get("edges") or []:
            target = relation(stored)
            # A session relation defined over itself keeps its name; what it was built from
            # is among the sources already.
            rows.append((target, None, {
                (source, None)
                for source in map(relation, sources)
                if not (source.state and target.state and source.table == target.table)
            }))
        return rows

    def _read_columns(self, rel: str) -> list:
        try:
            document = json.loads((self._root / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"cannot read {self._root / rel}: {exc}", file=sys.stderr)
            return []
        return _column_rows(document, rel)


_Node = tuple[_Relation, "str | None"]


def _tasks_of(routing: dict[str, list[str]], relation: _Relation) -> list[str]:
    """The artifacts to look in: a session relation is known to its own task only."""
    return [relation.rel] if relation.state else _routing_lookup(routing, relation.table)


def _walk(
    docs: dict[str, dict],
    routing: dict[str, list[str]],
    edges_of: _TaskEdges,
    start: list[_Node],
    depth: int,
    *,
    upstream: bool,
) -> Iterator[tuple[int, _Node, _Node | None, str, str]]:
    """Walk ``depth`` hops, yielding one edge at a time in a stable order.

    An edge is ``(hop, from, to, task, artifact)``; ``to`` is None when no task in the corpus
    produces (upstream) or consumes (downstream) the frontier table. Two states of one session
    relation read the same, so an edge that would repeat a line is walked but not yielded.
    """

    def key(node: _Node) -> tuple:
        relation, column = node
        name = relation if relation.state else _equiv_key(relation.table)
        return (name, column)

    frontier = list(start)
    visited = {key(node) for node in frontier}
    yielded: set[tuple[str, str, str]] = set()
    for hop in range(1, depth + 1):
        next_frontier: list[_Node] = []
        for node in frontier:
            relation, column = node
            rels = _tasks_of(routing, relation)
            if not rels:
                yield (hop, node, None, "", "")
                continue
            found = {
                (other, rel)
                for rel in rels
                for other in _neighbours(edges_of, rel, node, upstream=upstream)
            }
            for other, rel in sorted(found, key=lambda e: (e[0][0].table, str(e[0][1]), e[1], e[0][0])):
                line = (_label(node), _label(other), rel)
                if line not in yielded:
                    yielded.add(line)
                    yield (hop, node, other, str(docs[rel].get("task_id")), rel)
                if key(other) not in visited:
                    visited.add(key(other))
                    next_frontier.append(other)
        frontier = next_frontier
        if not frontier:
            break


def _neighbours(
    edges_of: _TaskEdges, rel: str, node: _Node, *, upstream: bool
) -> Iterator[_Node]:
    """What one task links ``node`` to, one hop up or down."""
    relation, column = node

    def is_node(other: _Relation, other_column: str | None) -> bool:
        return other_column == column and _same_relation(other, relation)

    for target, target_column, sources in edges_of.of(rel, columns=column is not None):
        if upstream:
            if is_node(target, target_column):
                yield from (item for item in sources if not _same_relation(item[0], relation))
        elif not is_node(target, target_column) and any(is_node(*item) for item in sources):
            yield (target, target_column)


def _label(node: _Node) -> str:
    relation, column = node
    return relation.table if column is None else f"{relation.table}.{column}"


def _print_walk(edges: Iterator[tuple[int, _Node, _Node | None, str, str]], *, upstream: bool) -> None:
    arrow, nothing = ("<-", "producing") if upstream else ("->", "consuming")
    printed = False
    for hop, node, other, task_id, rel in edges:
        if other is None:
            print(f"  [hop {hop}] {_label(node)}: no {nothing} task in corpus")
        else:
            print(f"  [hop {hop}] {_label(node)} {arrow} {_label(other)}  (task {task_id}, {rel})")
        printed = True
    if not printed:
        print("  (no edges)")


def _start_relations(docs: dict[str, dict], known: set[str], query: str) -> list[_Relation]:
    """The stored tables a query names, then every task's session relation of that name.

    `picked` may be short for the stored `db.picked`, but `db.picked` never names a view.
    """
    found = [_Relation(table) for table in _resolve_tables(known, query)]
    for rel, entry in sorted(docs.items()):
        found.extend(
            _Relation(table, state, rel)
            for table, state in entry.get("session") or []
            if table == query or table.endswith("." + query)
        )
    return found


def cmd_trace(args: list[str]) -> int:
    upstream = downstream = None
    positional: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in {"--upstream", "--downstream"}:
            if index + 1 >= len(args) or not args[index + 1].isdigit():
                print(f"{arg} requires a non-negative integer", file=sys.stderr)
                return 2
            if arg == "--upstream":
                upstream = int(args[index + 1])
            else:
                downstream = int(args[index + 1])
            index += 2
            continue
        positional.append(arg)
        index += 1
    if len(positional) != 2:
        print(
            "usage: query.py trace [--upstream N] [--downstream N] "
            "<db.table[.column]> <artifacts root>",
            file=sys.stderr,
        )
        return 2
    if upstream is None and downstream is None:
        upstream = downstream = 1
    ref, root_arg = positional
    root = Path(root_arg)
    if not root.is_dir():
        print(f"artifacts root must be a directory: {root}", file=sys.stderr)
        return 2

    docs = _load_index(root)
    producers, consumers = _routing_maps(docs)
    known = set(producers) | set(consumers)

    column: str | None = None
    relations = _start_relations(docs, known, ref)
    if not relations:
        query_table, column = _split_column_ref(ref)
        relations = _start_relations(docs, known, query_table)
    if not relations:
        print(f"{ref}: not found in corpus index "
              "(no task produces or consumes this table)")
        return 0
    start: list[_Node] = [(relation, column) for relation in relations]
    names = dict.fromkeys(
        _label(node)
        + (f" (temporary in task {docs[node[0].rel].get('task_id')})" if node[0].state else "")
        for node in start
    )
    if list(names) != [ref]:
        print(f"resolved: {ref} -> " + ", ".join(names))

    edges_of = _TaskEdges(root, docs)
    if upstream:
        print("== upstream ==")
        _print_walk(
            _walk(docs, producers, edges_of, start, upstream, upstream=True), upstream=True
        )
    if downstream:
        print("== downstream ==")
        _print_walk(
            _walk(docs, consumers, edges_of, start, downstream, upstream=False), upstream=False
        )
    return 0


# ---------------------------------------------------- concept-impact

_ONTOLOGY_DOC_FORMAT = "ontology-json/2"


def _fail(message: str) -> int:
    """Every concept-impact error is one sentence on stderr and exit 2."""
    print(message, file=sys.stderr)
    return 2


def _load_ontology(raw: str) -> tuple[dict | None, str]:
    path = Path(raw)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"cannot read ontology {path}: {exc}"
    if not isinstance(document, dict):
        return None, f"ontology {path} is not a JSON object"
    found = str(document.get("doc_format") or "(no doc_format)")
    if found != _ONTOLOGY_DOC_FORMAT:
        return None, (
            f"ontology {path} is {found}; concept-impact needs {_ONTOLOGY_DOC_FORMAT} "
            "-- re-run `scope-lineage ontology` with the current version"
        )
    return document, ""


def _resolve_concept(concepts: list[dict], query: str) -> tuple[dict | None, list[dict]]:
    """Resolve by id, then by exact name, then by unique name prefix.

    Returns (concept, candidates): a None concept with candidates is ambiguous, a None
    concept without them is unknown.
    """
    for concept in concepts:
        if str(concept.get("id")) == query:
            return concept, []
    wanted = query.casefold()
    for match in (
        [c for c in concepts if str(c.get("name") or "").casefold() == wanted],
        [c for c in concepts if str(c.get("name") or "").casefold().startswith(wanted)],
    ):
        if len(match) == 1:
            return match[0], []
        if match:
            return None, sorted(match, key=lambda c: str(c.get("id")))
    return None, []


def _relation_view(relation: dict, concept_id: str) -> dict:
    outgoing = str(relation.get("from")) == concept_id
    cardinality = relation.get("cardinality") or {}
    return {
        "id": str(relation.get("id")),
        "direction": "out" if outgoing else "in",
        "from": str(relation.get("from")),
        "to": str(relation.get("to")),
        "type": str(relation.get("type")),
        "cardinality": str(cardinality.get("claim") or "unknown"),
        "tier": str(cardinality.get("tier") or relation.get("tier") or "unknown"),
        "other": str(relation.get("to") if outgoing else relation.get("from")),
        "evidence": [str(item) for item in relation.get("evidence") or []],
    }


def _concept_relations(ontology: dict, concept_id: str) -> list[dict]:
    views = [
        _relation_view(relation, concept_id)
        for relation in ontology.get("relations") or []
        if concept_id in {str(relation.get("from")), str(relation.get("to"))}
    ]
    return sorted(views, key=lambda view: view["id"])


def _attribute_sources(concept: dict, name: str) -> list[dict] | None:
    wanted = name.casefold()
    for attribute in concept.get("attributes") or []:
        label = str(attribute.get("stem") or attribute.get("name") or "")
        if label.casefold() != wanted:
            continue
        return sorted(
            (
                {"table": str(source.get("table")), "column": str(source.get("column"))}
                for source in attribute.get("sources") or []
            ),
            key=lambda source: (source["table"], source["column"]),
        )
    return None


def _join_pairs(table_relation: dict) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for side in (table_relation.get("from"), table_relation.get("to")):
        if not isinstance(side, dict):
            continue
        entity = str(side.get("entity"))
        pairs.update((entity, str(column)) for column in side.get("columns") or [])
    return pairs


def _relations_joining_on(
    ontology: dict,
    views: list[dict],
    sources: list[dict],
) -> list[dict]:
    """The concept's relations whose table-level JOIN evidence uses one of the
    attribute's source columns."""
    by_id = {str(item.get("id")): item for item in ontology.get("table_relations") or []}
    wanted = {(source["table"], source["column"]) for source in sources}
    matched = []
    for view in views:
        pairs: set[tuple[str, str]] = set()
        for evidence in view["evidence"]:
            table_relation = by_id.get(evidence)
            if table_relation is not None:
                pairs |= _join_pairs(table_relation)
        if pairs & wanted:
            matched.append(view)
    return matched


def _concept_downstream(
    root: Path,
    start: list[tuple[str, str | None]],
    depth: int,
) -> list[dict]:
    """Downstream tasks of the concept's representation tables (or of one attribute's
    source columns), one row per task -- the shallowest hop it was reached at wins."""
    docs = _load_index(root)
    _, consumers = _routing_maps(docs)
    nodes: list[_Node] = [(_Relation(table), column) for table, column in start]
    best: dict[str, tuple[int, str, str]] = {}
    for hop, node, other, task_id, rel in _walk(
        docs, consumers, _TaskEdges(root, docs), nodes, depth, upstream=False
    ):
        if other is None or not task_id:
            continue
        candidate = (hop, _label(node), rel)
        if task_id not in best or candidate < best[task_id]:
            best[task_id] = candidate
    rows = [
        {"task": task_id, "table": table, "depth": hop, "artifact": rel}
        for task_id, (hop, table, rel) in best.items()
    ]
    return sorted(rows, key=lambda row: (row["depth"], row["task"], row["table"]))


def _print_relation_lines(views: list[dict]) -> None:
    for view in views:
        print(
            f"- {view['id']}  {view['direction']}: {view['from']} -> {view['to']}"
            f"  ({view['type']}, {view['cardinality']}, tier: {view['tier']})"
        )
    if not views:
        print("- (none)")


def _print_attribute_section(attribute: dict) -> None:
    print()
    print(f"## attribute: {attribute['name']}  ({len(attribute['sources'])} source column(s))")
    for source in attribute["sources"]:
        print(f"- {source['table']}.{source['column']}")
    if not attribute["sources"]:
        print("- (none)")
    print(f"### relations joining on this attribute ({len(attribute['relations'])})")
    _print_relation_lines(attribute["relations"])


def _render_concept_impact(payload: dict, depth: int) -> None:
    concept = payload["concept"]
    print(f"# concept: {concept['name']}  ({concept['id']})")
    print(f"kind: {concept['kind']}  tier: {concept['tier']}")
    print()
    print(f"## representation tables ({len(payload['tables'])})")
    for table in payload["tables"]:
        print(f"- {table['table']}  [role: {table['role']}, basis: {table['membership_basis']}]")
    if not payload["tables"]:
        print("- (none)")
    print()
    print(f"## concept relations ({len(payload['relations'])})")
    _print_relation_lines(payload["relations"])
    if payload.get("attribute") is not None:
        _print_attribute_section(payload["attribute"])
    print()
    print(f"## downstream tasks ({len(payload['downstream'])}, depth {depth})")
    for row in payload["downstream"]:
        print(f"- {row['task']}  reads {row['table']}  (depth {row['depth']})")
    if not payload["downstream"]:
        print("- (none)")


_CONCEPT_IMPACT_USAGE = (
    "usage: query.py concept-impact <concept id | name> --ontology <ontology.json> "
    "--lineage <artifacts root> [--depth N] [--attribute NAME] [--json]"
)


def _parse_concept_impact_args(args: list[str]) -> tuple[dict | None, str]:
    options: dict = {"json": False, "depth": 1, "attribute": None, "concept": None}
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--json":
            options["json"] = True
            index += 1
            continue
        if arg in {"--ontology", "--lineage", "--depth", "--attribute"}:
            if index + 1 >= len(args):
                return None, f"{arg} requires a value"
            value = args[index + 1]
            if arg != "--depth":
                options[arg[2:]] = value
            elif value.isdigit() and int(value) >= 1:
                options["depth"] = int(value)
            else:
                return None, "--depth requires a positive integer"
            index += 2
            continue
        if options["concept"] is not None:
            return None, f"unexpected argument: {arg}"
        options["concept"] = arg
        index += 1
    if not all(options.get(key) for key in ("concept", "ontology", "lineage")):
        return None, _CONCEPT_IMPACT_USAGE
    return options, ""


def _concept_tables(concept: dict) -> list[dict]:
    rows = [
        {
            "table": str(item.get("table")),
            "role": str(item.get("role") or "unknown"),
            "membership_basis": str(item.get("membership_basis") or "unknown"),
        }
        for item in concept.get("tables") or []
    ]
    return sorted(rows, key=lambda row: row["table"])


def _concept_payload(ontology: dict, concept: dict) -> dict:
    concept_id = str(concept.get("id"))
    return {
        "concept": {
            "id": concept_id,
            "name": str(concept.get("name")),
            "kind": str(concept.get("kind") or "unknown"),
            "tier": str(concept.get("tier") or "unknown"),
        },
        "tables": _concept_tables(concept),
        "relations": _concept_relations(ontology, concept_id),
    }


def cmd_concept_impact(args: list[str]) -> int:
    options, error = _parse_concept_impact_args(args)
    if options is None:
        return _fail(error)
    ontology, error = _load_ontology(str(options["ontology"]))
    if ontology is None:
        return _fail(error)
    query = str(options["concept"])
    concept, candidates = _resolve_concept(ontology.get("concepts") or [], query)
    if concept is None:
        if not candidates:
            return _fail(f"concept {query!r} is not in this ontology")
        return _fail(
            f"concept {query!r} is ambiguous: "
            + ", ".join(f"{c.get('id')} ({c.get('name')})" for c in candidates)
        )
    payload = _concept_payload(ontology, concept)
    start: list[tuple[str, str | None]] = [(row["table"], None) for row in payload["tables"]]
    if options["attribute"] is not None:
        name = str(options["attribute"])
        sources = _attribute_sources(concept, name)
        if sources is None:
            return _fail(f"attribute {name!r} is not an attribute of {payload['concept']['id']}")
        payload["attribute"] = {
            "name": name,
            "sources": sources,
            "relations": _relations_joining_on(ontology, payload["relations"], sources),
        }
        start = [(source["table"], source["column"]) for source in sources]
    root = Path(str(options["lineage"]))
    if not root.is_dir():
        return _fail(f"artifacts root must be a directory: {root}")
    payload["downstream"] = _concept_downstream(root, start, int(options["depth"]))
    if options["json"]:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        _render_concept_impact(payload, int(options["depth"]))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = {
        "summary": cmd_summary,
        "chain": cmd_chain,
        "impact": cmd_impact,
        "trace": cmd_trace,
        "concept-impact": cmd_concept_impact,
    }
    if not argv or argv[0] not in commands:
        print(__doc__, file=sys.stderr)
        return 2
    return commands[argv[0]](argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
