"""Session-scoped relations at table level: which tables a statement reads through a
CACHE TABLE or a temporary view, read as the relation stood when that statement ran.

``contract.fold`` folds the same hops at column level (``fold_session_scoped``) and builds
on the walks defined here, so the two answers rest on one reading of the contract:
the rows a statement reads (:func:`relation_rowsets`) and the state each relation was in
when it ran (:func:`states_read`). The packet, the catalog evidence and the domain-profile
evidence ask the table-level question (:func:`session_reads`).

A package-root leaf module: it imports nothing from ``scope_lineage`` and reads contract
documents as plain dicts, so the render and semantics layers use it without a new
dependency edge.
"""

from __future__ import annotations

# A relation defined through more than this many session-scoped hops is not something to keep
# walking; the bound exists so a cycle terminates rather than to model real nesting.
MAX_HOPS = 16


def relation_rowsets(document: dict) -> dict[str, list[str]]:
    """``state_id -> the physical tables whose rows that state's statement reads``.

    Walked from the statement's ROOT through the relations each scope reads, the same
    walk the task level uses for a ``COUNT(*)``'s own row set.
    """
    statements = document.get("statement_lineage") or {}
    found: dict[str, list[str]] = {}
    for step in document.get("statement_sequence") or []:
        state = step.get("output_state")
        scopes = (statements.get(step.get("statement_id")) or {}).get("scopes") or {}
        if not state or "ROOT" not in scopes:
            continue
        tables: list[str] = []
        pending, seen = ["ROOT"], set()
        while pending:
            scope_id = pending.pop(0)
            if scope_id in seen:
                continue
            seen.add(scope_id)
            for item in (scopes.get(scope_id) or {}).get("depends_on") or []:
                if item in scopes:
                    pending.append(item)
                elif item not in tables:
                    tables.append(item)
        found[state] = tables
    return found


def states_read(document: dict) -> dict[str, dict[str, str]]:
    """``state_id -> {table: the state that table was in when that state's statement ran}``.

    What a statement read is the latest state each table had *before* it, not the one the
    script ends with: a view redefined after the read is not what was read.
    """
    current: dict[str, str] = {}
    found: dict[str, dict[str, str]] = {}
    for step in document.get("statement_sequence") or []:
        state = step.get("output_state")
        if not state:
            continue
        found[state] = dict(current)
        if step.get("target_table"):
            current[str(step["target_table"])] = str(state)
    return found


# What a write does to the rows already there: every other operation adds to or changes them.
_REPLACES_ROWS = frozenset({"REPLACE", "DROP_RELATION", "DELETE_ALL_ROWS", "RESET_ALL_ROWS"})


def state_inputs(document: dict) -> dict[str, list[tuple[str, str | None]]]:
    """``state_id -> [(table its rows come from, the state that table was in)]``.

    The rows of a state are those its own statement reads and, when that statement adds to a
    relation the script already wrote, those of the state before: three INSERTs into one
    temporary table are read through to the sources of all three, each as it stood for the
    INSERT that read it. The state is None for a table the script had not written by then.
    """
    rowsets = relation_rowsets(document)
    read_states = states_read(document)
    found: dict[str, list[tuple[str, str | None]]] = {}
    for step in document.get("statement_sequence") or []:
        state = step.get("output_state")
        if not state:
            continue
        before = read_states.get(state) or {}
        inputs = [(name, before.get(name)) for name in rowsets.get(state) or []]
        operation = ((step.get("effect") or {}).get("rowset_effect") or {}).get("operation")
        if operation not in _REPLACES_ROWS:
            # The state the write says it started from, not the last one of that name: a new
            # temporary table takes nothing over from the stored table it hides.
            for earlier in step.get("input_states") or []:
                inputs.extend(item for item in found.get(earlier) or [] if item not in inputs)
        found[state] = inputs
    return found


def session_statements(document: dict) -> set[str]:
    """The ``statement_id`` of every statement that builds or writes a session-scoped relation."""
    return {
        str(step["statement_id"])
        for step in document.get("statement_sequence") or []
        if step.get("is_session_scoped_relation") and step.get("statement_id")
    }


def session_reads(document: dict) -> dict[str, dict[str, list[str]]]:
    """``statement_id -> {session relation it reads: the tables behind that relation}``.

    The table-level counterpart of ``contract.fold.fold_session_scoped``, for a consumer that asks
    which tables a statement reads rather than where a column comes from, built on the
    same two facts so the two answers cannot drift apart:

    * what was read is the relation *as it stood when the statement ran* -- the latest
      definition before it (:func:`states_read`), not the one the script ends with, so a
      view redefined later, or redefined before, names the definition that was read;
    * a name read before any session definition of it is not a session relation at that
      read (it is the table of that name) and is not listed.

    The tables behind a relation are those the statements that filled it read
    (:func:`state_inputs`), walked through further session relations the same way. A cycle, a chain past ``MAX_HOPS`` or a
    definition that reads no table keeps the relation's own name: an unresolved hop stays
    visible instead of becoming a shorter answer.
    """
    return _session_reads(document)[0]


def unresolved_session_reads(document: dict) -> dict[str, dict[str, list[str]]]:
    """``statement_id -> {session relation it reads: the session names left in its answer}``,
    only for a read :func:`session_reads` could not resolve in full (review-v3 I1).

    A name left in a :func:`session_reads` answer is not always a session relation: the
    view ``t`` over the table ``t`` (``CREATE TEMPORARY VIEW t AS SELECT … FROM t``) resolves to
    the table ``t``. This says which ones are -- a hop that kept the relation's own name
    because its definition reads no table, the chain loops or runs past ``MAX_HOPS`` -- so a
    reader need not infer it from the names.
    """
    return _session_reads(document)[1]


def _session_reads(document: dict) -> tuple[dict[str, dict[str, list[str]]], dict[str, dict[str, list[str]]]]:
    sequence = document.get("statement_sequence") or []
    rowsets = relation_rowsets(document)
    read_states = states_read(document)
    inputs = state_inputs(document)
    session = {
        str(step["output_state"])
        for step in sequence
        if step.get("is_session_scoped_relation") and step.get("output_state")
    }

    def behind(table: str, state: str, seen: frozenset, left: list[str]) -> list[str]:
        if state in seen or len(seen) >= MAX_HOPS:
            return _kept(table, left)
        found: list[str] = []
        for name, prior in inputs.get(state) or []:
            for item in behind(name, prior, seen | {state}, left) if prior in session else [name]:
                if item not in found:
                    found.append(item)
        return found or _kept(table, left)

    reads: dict[str, dict[str, list[str]]] = {}
    unresolved: dict[str, dict[str, list[str]]] = {}
    for step in sequence:
        state = step.get("output_state")
        statement_id = str(step.get("statement_id"))
        for name in rowsets.get(state) or []:
            prior = read_states.get(state, {}).get(name)
            if prior in session:
                left: list[str] = []
                reads.setdefault(statement_id, {})[name] = behind(name, prior, frozenset(), left)
                if left:
                    unresolved.setdefault(statement_id, {})[name] = left
    return reads, unresolved


def _kept(table: str, left: list[str]) -> list[str]:
    """An unresolved hop keeps the relation's own name, and says so."""
    if table not in left:
        left.append(table)
    return [table]
