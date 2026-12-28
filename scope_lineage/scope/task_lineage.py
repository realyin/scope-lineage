"""Task-level table-state lineage for ordered Spark SQL statements."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

import sqlglot
from sqlglot import exp

from ..metadata.schema_metadata import DictSchemaProvider
from ._constants import DIALECT, PARSE_OPTS
from .expansion_budget import expansion_limit as scoped_expansion_limit
from .sqlglot_walk import render_sql_or_none
from .composition import dedupe_sources
from .end_to_end import _scope_column_roots
from .parser import unbound_table_parameters
from .scope_types import (
    AMBIGUOUS_SCOPE_ID,
    CONSTANT_SCOPE_ID,
    SYSTEM_SCOPE_ID,
    ScopeLineageResult,
)
from .ctas_missing_as import repair_ctas_missing_as
from .hive_variables import substitute_hive_variables
from .hive_window_functions import repair_two_arg_window_functions
from .keyword_identifiers import repair_keyword_identifiers
from .spliced_parameters import quote_spliced_parameters
from .multi_insert import MultiTableInsert, split_multi_table_inserts
from .hive_control_statements import is_partition_drop
from .scope_builder import (
    _is_ctas,
    _is_session_scoped_relation,
    _schema_with_script_local_tables,
    script_local_schema,
    _normalize_directory_insert_sql,
    _qualified_table,
    _statement_category,
    _statement_kind_label,
    _stmt_kind_for_tree,
    _syntax_status,
    parse_scope_lineage,
)
from ..metadata.target_table_metadata import lookup_target_table_metadata
from .session_settings import (
    DEFAULT_QUOTED_REGEX_COLUMN_NAMES,
    quoted_regex_column_names_setting,
)
from .sql_comments import (
    merge_comments,
    redact as redact_comment_text,
    redact_comments as redact_sql_comments,
    script_header_comments,
    strip_comments as strip_sql_comments,
)


# WI-2.2: which task-metadata facts the contract carries, and under what neutral name.
# `owner_email` is deliberately NOT in this map: it is a person's contact address, it
# proves nothing about the data, and an artifact that travels between systems should not
# carry it. A source key absent from the map is ignored rather than passed through, so
# widening an exporter's `meta` object cannot widen this contract by accident.
TASK_META_FIELDS = (
    ("task_name", ("task_name",)),
    ("task_id", ("task_id",)),
    ("project", ("project_name", "project_code")),
    ("owner", ("owner",)),
    ("schedule", ("schedule",)),
    ("schedule_cycle", ("schedule_cycle",)),
    ("description", ("description",)),
    ("expect_date", ("expect_date",)),
    ("source_file", ("source_file",)),
)

# B4: the two task-metadata facts that are LISTS rather than single values -- what the
# scheduler registered as running before and after this task. They are kept apart from
# `TASK_META_FIELDS` because their normalization is a different one (a list of names,
# deduplicated, order kept) and because an empty list publishes no key at all: `[]` is
# what an exporter writes for "nothing registered", and a key holding it would read as
# the proven answer to "who consumes this table".
#
# This is scheduling registration, not lineage: `task.downstream_consumers` is the corpus
# proving who reads the table, and the two are never merged.
TASK_META_LIST_FIELDS = (
    ("upstream_tasks", ("upstream_tasks",)),
    ("downstream_tasks", ("downstream_tasks",)),
)


def normalize_task_meta(
    task_meta: Mapping[str, object] | None, *, redact: bool = True
) -> dict[str, object] | None:
    """The published ``task_meta`` object, or None when no task metadata was supplied.

    Every value becomes a string, ``null``, or -- for the two list facts -- an array of
    strings; nothing is composed, defaulted or inferred. ``None`` and an object holding
    nothing this contract names both answer "no metadata", because publishing nine nulls
    would state that a task JSON was read and found empty.

    ``description`` is the one free-text field here -- a person writes it the way they
    write a comment, contact details included -- so it goes through the same masking the
    comments do. The others are identifiers, names and schedules the exporter produced,
    and rewriting those would corrupt a fact rather than protect a person.
    """
    if not task_meta:
        return None
    normalized: dict[str, object] = {
        name: _task_meta_value(task_meta, sources) for name, sources in TASK_META_FIELDS
    }
    if redact and normalized.get("description"):
        normalized["description"] = redact_comment_text(str(normalized["description"]))
    lists = {
        name: names
        for name, sources in TASK_META_LIST_FIELDS
        if (names := _task_meta_list(task_meta, sources))
    }
    if not lists and not any(value is not None for value in normalized.values()):
        return None
    normalized.update(lists)
    return normalized


def _task_meta_value(
    task_meta: Mapping[str, object], sources: tuple[str, ...]
) -> str | None:
    for key in sources:
        value = task_meta.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _task_meta_list(
    task_meta: Mapping[str, object], sources: tuple[str, ...]
) -> list[str]:
    """The task names one list registers, in the exporter's order, each published once.

    Order is kept because it is the only thing the list says beyond membership, and a
    repeat is published once because one registration written twice is one dependency.
    """
    collected: list[str] = []
    for key in sources:
        value = task_meta.get(key)
        if not isinstance(value, (list, tuple)):
            continue
        for item in value:
            name = _task_reference_name(item)
            if name and name not in collected:
                collected.append(name)
    return collected


def _task_reference_name(item: object) -> str:
    """One entry of a task list as a name: exporters write either a string or a record."""
    if isinstance(item, Mapping):
        for key in ("task_name", "task_id"):
            text = str(item.get(key) or "").strip()
            if text:
                return text
        return ""
    return "" if item is None else str(item).strip()


@dataclass
class TaskLineageResult:
    task_id: str
    parse_status: str
    syntax_status: str
    syntax_errors: list[dict] = field(default_factory=list)
    analysis_status: dict = field(default_factory=dict)
    statements: list[dict] = field(default_factory=list)
    table_state_graph: dict = field(default_factory=dict)
    final_table_states: dict[str, str] = field(default_factory=dict)
    statement_lineage: dict[str, object] = field(default_factory=dict)
    end_to_end_lineage: list[dict] = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)
    task_dependencies: dict = field(default_factory=dict)
    # WI-2.2: the normalized task metadata, or None when the input was a bare `.sql`
    # file. None publishes no key at all -- absence means "no task JSON supplied one".
    task_meta: dict | None = None
    # B1: the script's opening comment block, held once at task level. It is also copied
    # onto the first modelled write's `statement_comments`, so a consumer reading one
    # statement still sees it; this key is what keeps a multi-write task from being read as
    # if the block described each write separately.
    script_comments: list[str] = field(default_factory=list)


@dataclass
class _State:
    state_id: str
    table: str
    ordinal: int
    known_empty: bool
    value_sources: dict[str, list[dict]]
    # Whether the relation itself is gone, not merely emptied. `known_empty` cannot say
    # this: a TRUNCATE leaves a table with a schema and no rows, a DROP leaves no table at
    # all, and `final_table_states` names both. A consumer reconciling against a catalogue
    # has to be able to tell them apart (DROP-001).
    known_dropped: bool = False
    row_membership_sources: list[dict] = field(default_factory=list)
    value_condition_sources: dict[str, list[dict]] = field(default_factory=dict)
    # Per column: the keys a window grouped or ordered by. Parallel to value_sources,
    # which keeps every one of them as well -- this array only says which role they played.
    window_context_sources: dict[str, list[dict]] = field(default_factory=dict)
    columns_known: bool = True
    missing_reasons: list[str] = field(default_factory=list)
    column_missing_reasons: dict[str, list[str]] = field(default_factory=dict)
    # Whether the relation this state belongs to survives the session. Kept here so an edge
    # reading it can say so on itself, rather than making a consumer join against the
    # statement that produced it (TEMPVIEW-003).
    session_scoped: bool = False


class _StateBuilder:
    def __init__(self, schema: Mapping[str, Iterable[str]] | None):
        self.schema_provider = DictSchemaProvider(schema)
        self.states: dict[str, _State] = {}
        self.current_by_table: dict[str, _State] = {}
        self.nodes: list[dict] = []
        self.edges: list[dict] = []
        # The names that are session relations at this point of the script. A temporary table
        # is one from its CREATE on, whichever statement fills it.
        self.session_relations: set[str] = set()
        # Temporary tables created and not written yet: empty, whatever their name held.
        self._empty_temporary: set[str] = set()

    def declare_temporary_table(self, table: str) -> None:
        if table not in self.session_relations:  # else IF NOT EXISTS, which changes nothing
            self.session_relations.add(table)
            self._empty_temporary.add(table)

    def current(self, table: str) -> _State:
        current = self.current_by_table.get(table)
        if table in self._empty_temporary:
            self._empty_temporary.discard(table)
            ordinal = current.ordinal + 1 if current is not None else 0
            created = _State(
                state_id=_state_id(table, ordinal),
                table=table,
                ordinal=ordinal,
                known_empty=True,
                value_sources={},
                session_scoped=True,
            )
            self._add(created, producer_statement_id=None)
            return created
        if current is not None:
            return current
        columns = self.schema_provider.get_columns(table)
        state_id = _state_id(table, 0)
        value_sources = {
            column: [_prior_state_source(state_id, table, column)]
            for column in (columns or [])
        }
        current = _State(
            state_id=state_id,
            table=table,
            ordinal=0,
            known_empty=False,
            value_sources=value_sources,
            columns_known=columns is not None,
            missing_reasons=(
                []
                if columns is not None
                else ["schema_missing_for_state_passthrough"]
            ),
        )
        self._add(current, producer_statement_id=None)
        return current

    def transition(
        self,
        previous: _State | None,
        *,
        table: str,
        statement_id: str,
        effect: str,
        known_empty: bool,
        value_sources: dict[str, list[dict]],
        row_membership_sources: list[dict] | None = None,
        value_condition_sources: dict[str, list[dict]] | None = None,
        window_context_sources: dict[str, list[dict]] | None = None,
        columns_known: bool = True,
        missing_reasons: list[str] | None = None,
        column_missing_reasons: dict[str, list[str]] | None = None,
        session_scoped: bool | None = None,
        known_dropped: bool = False,
    ) -> _State:
        # None: a write that does not define the relation leaves it living where it lived.
        if session_scoped is None:
            session_scoped = not known_dropped and table in self.session_relations
        if session_scoped:
            self.session_relations.add(table)
        else:
            self.session_relations.discard(table)
        self._empty_temporary.discard(table)
        # Two different questions, and they used to share one answer. `previous` says what
        # this state inherits: a CTAS is handed None because it replaces the relation, so its
        # value sources must carry no prior-state passthrough. The ordinal says which state of
        # this table it is, and that has to count every state the table has had, inherited
        # from or not. Deriving the ordinal from `previous` gave every CTAS ordinal 1, so a
        # script that redefined a relation produced two nodes with the same `state_id` and
        # different producers -- and nothing pointing at that id could say which it meant
        # (STATE-ID-001).
        latest = self.current_by_table.get(table)
        highest = max(
            previous.ordinal if previous is not None else 0,
            latest.ordinal if latest is not None else 0,
        )
        ordinal = highest + 1
        state = _State(
            state_id=_state_id(table, ordinal),
            table=table,
            ordinal=ordinal,
            session_scoped=session_scoped,
            known_empty=known_empty,
            known_dropped=known_dropped,
            value_sources=value_sources,
            row_membership_sources=list(row_membership_sources or []),
            window_context_sources={
                key: [dict(item) for item in value]
                for key, value in (window_context_sources or {}).items()
            },
            value_condition_sources={
                key: list(value)
                for key, value in (value_condition_sources or {}).items()
            },
            columns_known=columns_known,
            missing_reasons=list(missing_reasons or []),
            column_missing_reasons={
                column: list(reasons)
                for column, reasons in (column_missing_reasons or {}).items()
            },
        )
        self._add(state, producer_statement_id=statement_id)
        if previous is not None:
            self.edges.append({
                "from": previous.state_id,
                "to": state.state_id,
                "statement_id": statement_id,
                "effect": effect,
            })
        return state

    def _add(self, state: _State, producer_statement_id: str | None) -> None:
        self.states[state.state_id] = state
        self.current_by_table[state.table] = state
        node = {
            "state_id": state.state_id,
            "table": state.table,
            "ordinal": state.ordinal,
            "known_empty": state.known_empty,
            "columns_known": state.columns_known,
            "producer_statement_id": producer_statement_id,
        }
        # Only true is recorded, so a node for a relation that still exists keeps exactly
        # the shape it had before this field existed.
        if state.known_dropped:
            node["known_dropped"] = True
        self.nodes.append(node)

    def graph(self) -> dict:
        return {
            "nodes": list(self.nodes),
            "edges": list(self.edges),
            "nodes_by_id": {
                item["state_id"]: dict(item)
                for item in self.nodes
            },
        }

    def end_to_end(self) -> list[dict]:
        items: list[dict] = []
        for table in sorted(self.current_by_table):
            state = self.current_by_table[table]
            for column, sources in state.value_sources.items():
                missing_reasons = list(state.missing_reasons)
                for reason in state.column_missing_reasons.get(column, []):
                    if reason not in missing_reasons:
                        missing_reasons.append(reason)
                items.append({
                    "target_state": state.state_id,
                    "table": table,
                    "column": column,
                    "value_sources": _dedupe_dicts(sources),
                    "row_membership_sources": _dedupe_dicts(
                        state.row_membership_sources
                    ),
                    "value_condition_sources": _dedupe_dicts(
                        state.value_condition_sources.get(column, [])
                    ),
                    "trace_complete": not missing_reasons,
                    "missing_reasons": missing_reasons,
                })
                context = _dedupe_dicts(state.window_context_sources.get(column, []))
                if context:
                    # Optional and omitted when empty, so a row without a window keeps exactly
                    # the shape it had before this field existed.
                    items[-1]["window_context_sources"] = context
        return items


def _gaps_marked_for_recovered_syntax(
    gaps: list[dict],
    syntax_status: str,
) -> list[dict]:
    """Flag gaps that a repaired parse produced, so counting them stays honest.

    Script-level, matching how ``syntax_status`` itself is scoped: no single statement can
    be blamed, because the strict parse that detects the repair runs on the whole script.
    """
    if syntax_status == "strict_ok":
        return gaps
    for gap in gaps:
        if isinstance(gap, dict):
            gap["derived_from_recovered_syntax"] = True
    return gaps


def _apply_use_database(trees: list) -> None:
    """Qualify unqualified relation names with the script's current ``USE`` database.

    Spark/Hive ``USE db`` changes the session database for later statements. Without
    applying it here, ``USE tmp; CREATE TABLE t ...`` and a later ``FROM tmp.t`` are
    two different table states, and ``source_state`` cannot connect them. ``USE``
    itself stays an ignored control statement; only later statements inherit the db.
    CTE references (which are also ``exp.Table`` nodes) must stay unqualified.

    Spark temporary views and cached relations belong to no database either: ``USE``
    does not move them, so qualifying them would name a table that does not exist and,
    after a second ``USE``, split one view into a write under one database and a read
    under another. From the statement that defines one, its unqualified name stays
    unqualified. A Hive ``CREATE TEMPORARY TABLE`` does live in the current database,
    so it is qualified like any other table.
    """
    current_db: str | None = None
    session_views: set[str] = set()
    for tree in trees:
        if tree is None:
            continue
        if isinstance(tree, exp.Use):
            if tree.args.get("kind") is None and isinstance(tree.this, exp.Table):
                current_db = _qualified_table(tree.this)
            continue
        view = _defined_session_view(tree)
        if view is not None:
            session_views.add(view)
        if not current_db:
            continue
        cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
        for table in tree.find_all(exp.Table):
            if table.args.get("db") is not None or table.args.get("catalog") is not None:
                continue
            if table.name.lower() in cte_names or table.name.lower() in session_views:
                continue
            table.set("db", exp.to_identifier(current_db))


def _rewrite_alter_view_as(tree: exp.Expression) -> exp.Expression:
    """``ALTER VIEW name AS SELECT`` is a view replacement; model it as CREATE OR REPLACE VIEW.

    Left as ALTER it is an unsupported data change and the whole task goes partial,
    even though the new definition is the same shape as a CTAS/view write already modeled.
    """
    if not isinstance(tree, exp.Alter):
        return tree
    if str(tree.args.get("kind") or "").upper() != "VIEW":
        return tree
    actions = tree.args.get("actions") or []
    query = actions[0] if len(actions) == 1 else None
    if not isinstance(query, exp.Query):
        return tree
    return exp.Create(this=tree.this, kind="VIEW", expression=query, replace=True)


def _defined_session_view(tree: exp.Expression) -> str | None:
    """The lower-cased name of the database-less view ``tree`` defines, if it defines one.

    ``CACHE [LAZY] TABLE name`` and ``CREATE [GLOBAL] TEMPORARY VIEW name``; only an
    unqualified name counts, since a qualified one already says where it lives.
    """
    if isinstance(tree, exp.Cache):
        target = tree.this
    elif (
        isinstance(tree, exp.Create)
        and str(tree.args.get("kind") or "").upper() == "VIEW"
        and tree.args.get("properties") is not None
        and any(
            isinstance(prop, exp.TemporaryProperty)
            for prop in tree.args["properties"].expressions
        )
    ):
        target = tree.this.this if isinstance(tree.this, exp.Schema) else tree.this
    else:
        return None
    if not isinstance(target, exp.Table) or target.args.get("db") is not None:
        return None
    return target.name.lower() or None


def _declared_temporary_table(tree: exp.Expression) -> str | None:
    """The table a ``CREATE TEMPORARY TABLE`` without ``AS SELECT`` declares, if it is one.

    The statement writes no rows and is not modelled, but every later write to the name goes
    to a table that is gone when the session ends. A ``CREATE TEMPORARY VIEW ... USING`` is
    left out: what is written through it does reach storage.
    """
    if (
        not isinstance(tree, exp.Create)
        or str(tree.args.get("kind") or "").upper() != "TABLE"
        or _is_projection_write(tree)
        or not _is_session_scoped_relation(tree)
    ):
        return None
    target = tree.this.this if isinstance(tree.this, exp.Schema) else tree.this
    return _table_name(target) or None


def _parse_script_trees(
    sql: str, *, strip_comments: bool = False, redact_comments: bool = True
) -> tuple[list, list[str], list[str], tuple[str, ...], tuple[str, ...]]:
    """The script's statement ASTs, plus what had to be repaired to get them.

    Repairs are text-level and are disclosed to the caller rather than applied
    silently; none costs the script its comments, which is why the strip below is the
    only thing that removes them. Stripping happens here, once, on trees this module owns:
    ``parse_scope_lineage`` deliberately leaves a caller-supplied tree alone, so a tree
    handed to it later must already be clean.
    """
    sql, session_variables = substitute_hive_variables(sql)
    sql, window_repairs = repair_two_arg_window_functions(sql)
    ctas_repaired_sql, ctas_repairs = repair_ctas_missing_as(
        _normalize_directory_insert_sql(sql)
    )
    normalized, quoted_identifiers = repair_keyword_identifiers(ctas_repaired_sql)
    trees = [
        _rewrite_alter_view_as(tree) if tree is not None else tree
        for tree in sqlglot.parse(normalized, dialect=DIALECT, **PARSE_OPTS)
    ]
    _apply_use_database(trees)
    for parsed in trees:
        if strip_comments:
            strip_sql_comments(parsed)
        elif redact_comments:
            redact_sql_comments(parsed)
    return trees, ctas_repairs, quoted_identifiers, session_variables, window_repairs


def _repair_disclosure_warnings(
    ctas_repairs: list[str], quoted_identifiers: list[str], parameter_names=(),
    session_variables=(), window_repairs=(),
) -> list[dict]:
    """Declare each text-level repair `_parse_script_trees` had to make.

    A rewritten statement must not be presented as if the author wrote it that way. These
    are deliberately not `syntax_status: recovered`, which is script-scoped and would
    degrade every other statement in the same script along with this one.
    """
    warnings: list[dict] = []
    if ctas_repairs:
        warnings.append({
            "type": "ctas_as_inserted_for_parse",
            "scope": "TASK",
            "msg": (
                "inserted the omitted AS to parse CREATE ... AS <query>: "
                + ", ".join(ctas_repairs)
            ),
        })
    if quoted_identifiers:
        warnings.append({
            "type": "identifiers_quoted_for_parse",
            "scope": "TASK",
            "msg": (
                "quoted keyword-colliding identifiers to parse the script: "
                + ", ".join(quoted_identifiers)
            ),
        })
    if parameter_names:
        warnings.append({
            "type": "parameter_names_quoted_for_parse",
            "scope": "TASK",
            "msg": (
                "quoted names with a run parameter spliced into them to parse the script: "
                + ", ".join(parameter_names)
            ),
        })
    if session_variables:
        warnings.append({
            "type": "hive_variables_substituted",
            "scope": "TASK",
            "msg": (
                "substituted Hive SET variables to resolve table/expression names: "
                + ", ".join(session_variables)
            ),
        })
    if window_repairs:
        warnings.append({
            "type": "hive_window_arguments_normalized_for_parse",
            "scope": "TASK",
            "msg": (
                "removed the legacy second boolean argument from Hive window functions "
                "for parsing: " + ", ".join(window_repairs)
            ),
        })
    return warnings


def _multi_table_insert_split_warnings(found: list[MultiTableInsert]) -> list[dict]:
    """Declare each FROM-first multi-table insert that was split before parsing.

    Same reason as the repairs above: the statements a reader sees -- one per target, each
    with the shared FROM clause -- are not the text the author wrote.
    """
    return [
        {
            "statement_id": f"stmt:{item.statement_index + 1:03d}",
            "type": "multi_table_insert_split",
            "scope": "TASK",
            "msg": (
                f"split one FROM-first multi-table insert into {len(item.targets)} "
                "statements, one per target, each reading the shared FROM clause: "
                + ", ".join(item.targets)
            ),
        }
        for item in found
        if item.split
    ]


def _multi_table_insert_unsupported_gaps(found: list[MultiTableInsert]) -> list[dict]:
    """One gap per FROM-first multi-table insert that could not be split (audit 1.2).

    The parse keeps only ``SELECT * FROM <source>`` of such a statement, so without this
    every target it writes would be missing from the document with no word about which.
    """
    return [
        {
            "gap_type": "multi_table_insert_unsupported",
            "statement_id": f"stmt:{item.statement_index + 1:03d}",
            "targets": list(item.targets),
            "reason": item.reason,
            "root_impact": True,
            "needed_fact": (
                "lineage of each target of the multi-table insert; rewrite it as one "
                "INSERT ... SELECT ... FROM per target"
            ),
        }
        for item in found
        if not item.split
    ]


def parse_task_lineage(
    sql: str,
    task_name: str,
    schema: Mapping[str, Iterable[str]] | None = None,
    target_metadata=None,
    task_dependencies: dict | None = None,
    partition_overwrite_mode: str | None = None,
    task_meta: Mapping[str, object] | None = None,
    strip_comments: bool = False,
    redact_comments: bool = True,
    expansion_limit: int | None = None,
) -> TaskLineageResult:
    """Parse an ordered SQL script into table-state and statement lineage.

    ``task_meta`` is an exported task object's ``meta`` block (plus, optionally, a
    ``source_file``). It is normalized by :func:`normalize_task_meta`, which copies the
    facts ``TASK_META_FIELDS`` and ``TASK_META_LIST_FIELDS`` name and drops everything
    else -- ``owner_email``
    included. ``strip_comments`` drops every SQL comment from the whole document;
    ``redact_comments``, on by default, instead keeps each comment and masks the contact
    shapes inside it, and masks ``task_meta.description`` and every comment loaded from
    schema metadata (E1) the same way.

    ``expansion_limit`` raises (or lowers) the expression-expansion substitution guard
    for this call only; ``None`` keeps ``EXPANSION_MAX_SUBSTITUTIONS``, so a caller that
    does not ask for one gets the artifact it always got. It is applied around the whole
    script because the budget is constructed per output, several layers down.
    """
    with scoped_expansion_limit(expansion_limit):
        return _parse_task_lineage(
            sql,
            task_name,
            schema=schema,
            target_metadata=target_metadata,
            task_dependencies=task_dependencies,
            partition_overwrite_mode=partition_overwrite_mode,
            task_meta=task_meta,
            strip_comments=strip_comments,
            redact_comments=redact_comments,
        )


def _parse_task_lineage(
    sql: str,
    task_name: str,
    *,
    schema: Mapping[str, Iterable[str]] | None = None,
    target_metadata=None,
    task_dependencies: dict | None = None,
    partition_overwrite_mode: str | None = None,
    task_meta: Mapping[str, object] | None = None,
    strip_comments: bool = False,
    redact_comments: bool = True,
) -> TaskLineageResult:
    """The script walk itself, inside whatever expansion allowance the caller set."""
    trees, ctas_repairs, quoted_identifiers, session_variables, window_repairs = _parse_script_trees(
        sql, strip_comments=strip_comments, redact_comments=redact_comments
    )
    syntax_status, syntax_errors = _syntax_status(sql)
    state_builder = _StateBuilder(schema)
    statements: list[dict] = []
    statement_lineage: dict[str, object] = {}
    warnings: list[dict] = _repair_disclosure_warnings(
        ctas_repairs, quoted_identifiers, quote_spliced_parameters(sql)[1],
        session_variables=session_variables, window_repairs=window_repairs,
    )
    gaps: list[dict] = []
    multi_inserts = split_multi_table_inserts(sql)[1]
    warnings.extend(_multi_table_insert_split_warnings(multi_inserts))
    gaps.extend(_multi_table_insert_unsupported_gaps(multi_inserts))
    # Columns proved by a CREATE ... AS SELECT earlier in this script, so the statements
    # that consume it are not modelled against a table nobody can describe.
    script_local: dict[str, list[str]] = {}
    parse_failed = False
    unsupported_data_changes = 0
    unsupported_statements = 0
    # Spark's own default for spark.sql.sources.partitionOverwriteMode. A script that never
    # sets it gets STATIC semantics, under which a dynamic-partition overwrite replaces the
    # whole table rather than only the partitions it writes.
    declared_overwrite_mode = (
        partition_overwrite_mode.strip().lower() if partition_overwrite_mode else None
    )
    if declared_overwrite_mode not in (None, "static", "dynamic"):
        raise ValueError(
            "partition_overwrite_mode must be 'static' or 'dynamic', got "
            f"{partition_overwrite_mode!r}"
        )
    dynamic_partition_overwrite = declared_overwrite_mode == "dynamic"
    # Tracked beside the value, not folded into it: "assumed static" and "observed static"
    # are the same bool but not the same fact, and only the second one is something the
    # script said. Kept local -- this setting is folded once and consumed in this module,
    # unlike quoted_regex_column_names_setting which earned its own module by being folded
    # in both entry points.
    partition_overwrite_mode_observed = False
    # Folded the same way, and handed to parse_scope_lineage rather than left to it: this
    # is the caller that holds the script, so the callee has nothing to guess from and its
    # default would silently disagree with the statement document (SESSION-001).
    regex_columns_enabled = DEFAULT_QUOTED_REGEX_COLUMN_NAMES

    for statement_index, tree in enumerate(trees):
        statement_id = f"stmt:{statement_index + 1:03d}"
        if tree is None:
            statements.append({
                "statement_id": statement_id,
                "statement_index": statement_index,
                "stmt_kind": "EMPTY",
                "category": "empty_statement",
                "model_status": "ignored",
                "normalized_sql": "",
            })
            continue
        statement = _statement_record(statement_id, statement_index, tree)
        declared = _declared_temporary_table(tree)
        if declared:
            state_builder.declare_temporary_table(declared)
        if not _normalized_sql_is_equivalent(tree, statement["normalized_sql"]):
            warnings.append({
                "statement_id": statement_id,
                "type": "normalized_sql_not_equivalent",
                "scope": "TASK",
                "msg": (
                    "normalized_sql was generated from the AST and does not parse back to "
                    "the same query structure; it is a rendering of this statement, not a "
                    "runnable copy of it"
                ),
            })
        setting = _partition_overwrite_mode_setting(tree)
        if setting is not None:
            dynamic_partition_overwrite = setting
            partition_overwrite_mode_observed = True
        regex_setting = quoted_regex_column_names_setting(tree)
        if regex_setting is not None:
            regex_columns_enabled = regex_setting
        try:
            if _is_projection_write(tree):
                _apply_projection_write(
                    statement,
                    tree,
                    task_name,
                    _schema_with_script_local_tables(schema, script_local),
                    target_metadata,
                    state_builder,
                    statement_lineage,
                    gaps,
                    script_local,
                    dynamic_partition_overwrite=dynamic_partition_overwrite,
                    regex_columns_enabled=regex_columns_enabled,
                    partition_overwrite_mode_observed=partition_overwrite_mode_observed,
                    declared_overwrite_mode=declared_overwrite_mode,
                    redact_comments=redact_comments,
                )
            elif isinstance(tree, exp.Delete):
                _apply_delete(statement, tree, state_builder, gaps)
            elif isinstance(tree, exp.TruncateTable):
                _apply_truncate(statement, tree, state_builder)
            elif is_partition_drop(tree):
                _apply_partition_drop(statement, tree, state_builder)
            elif _is_modeled_drop(tree):
                _apply_drop(statement, tree, state_builder)
            elif isinstance(tree, exp.Update):
                _apply_update(statement, tree, state_builder, gaps)
            elif statement["category"] in {
                "control_statement",
                "empty_statement",
            }:
                statement["model_status"] = "ignored"
            else:
                if _unsupported_statement_changes_data(tree):
                    unsupported_data_changes += 1
                else:
                    unsupported_statements += 1
                warnings.append({
                    "statement_id": statement_id,
                    "type": "unsupported_statement",
                    "scope": "TASK",
                    "msg": (
                        f"{statement['stmt_kind']} is not modeled by task lineage"
                    ),
                })
        except Exception as exc:  # noqa: BLE001 - statement boundary: recorded as model_status=failed + LINEAGE_ERROR, script continues
            parse_failed = True
            statement["model_status"] = "failed"
            warnings.append({
                "statement_id": statement_id,
                "type": "LINEAGE_ERROR",
                "scope": "TASK",
                "msg": f"{type(exc).__name__}: {exc}",
            })
        # Only true is recorded. `final_table_states` gains an entry for every relation a
        # script writes, so without this a consumer reconciling it against the catalogue
        # reports session relations as new warehouse tables (TEMPVIEW-001).
        written = state_builder.states.get(str(statement.get("output_state")))
        if written is not None and written.session_scoped:
            statement["is_session_scoped_relation"] = True
        statements.append(statement)

    script_header = _publish_script_header(trees, statements, statement_lineage)
    gaps.extend(_statement_fact_gaps(statement_lineage, task_level_gaps=gaps))
    metadata_coverage = _metadata_coverage(
        state_builder,
        statement_lineage,
        statements,
        schema,
        script_local,
    )
    # A run that never received a table's columns produces gaps that read exactly like a
    # parser that could not handle the SQL. The fact was already recorded in
    # metadata_coverage, but nothing pointed at it from where a reader starts, and the same
    # run was read three times as a capability-gap report (METADATA-003).
    # Only source tables. A target without a schema entry is an ordinary shape — target DDL
    # is supplied separately — and it cannot be why a source-side reference failed to
    # resolve, so counting it would put a metadata explanation on gaps that have none.
    missing_sources = _missing_source_tables(metadata_coverage, statement_lineage)
    unbound_gaps = _unbound_table_parameter_gaps(statement_lineage)
    gaps.extend(unbound_gaps)
    if unbound_gaps:
        warnings.append({
            "type": "input_incomplete",
            "scope": "TASK",
            "msg": (
                "table name(s) hold unbound run parameters ("
                + ", ".join(gap["table"] for gap in unbound_gaps[:5])
                + "): the SQL names no real table until the scheduler binds them; supply "
                "the SQL with the parameters replaced"
            ),
        })
    if missing_sources:
        warnings.append({
            "type": "metadata_incomplete",
            "scope": "TASK",
            "msg": (
                f"no column metadata for {len(missing_sources)} source table(s) "
                f"({', '.join(missing_sources[:5])}"
                f"{', ...' if len(missing_sources) > 5 else ''}). "
                "Field-level gaps in this document may follow from that rather than from "
                "the SQL, and should not be counted as parser capability gaps"
            ),
        })
    partial = bool(
        syntax_status != "strict_ok"
        or unsupported_data_changes
        or unsupported_statements
        or gaps
        or any(item["model_status"] == "failed" for item in statements)
    )
    analysis_status = {
        "status": "partial" if partial else "complete",
        "blocking_reasons": _analysis_blocking_reasons(
            syntax_status,
            unsupported_data_changes,
            unsupported_statements,
            gaps,
            statements,
            missing_sources,
            input_incomplete=bool(unbound_gaps),
        ),
    }
    # Said once for the whole script, after every statement is known. The per-statement flag
    # is on `statement_sequence[]`, while the entry that misleads is in `final_table_states`,
    # and `analysis_status` stays `complete` -- so a consumer who does not know to
    # cross-reference the two reads a confident artifact naming tables that were never
    # written to storage (TEMPVIEW-001). Naming the relations makes the warning actionable
    # rather than merely alarming.
    session_scoped = sorted({
        statement["target_table"]
        for statement in statements
        if statement.get("is_session_scoped_relation") and statement.get("target_table")
    })
    if session_scoped:
        warnings.append({
            "type": "session_scoped_relations_present",
            "scope": "TASK",
            "msg": (
                "these relations only live for the session and were never written to "
                "storage; exclude them from final_table_states and from table-level "
                "coverage before reconciling against a catalogue: "
                + ", ".join(session_scoped)
            ),
        })
    # Same phantom-table shape as above, different cause: INSERT OVERWRITE DIRECTORY
    # writes a path, not a table, yet its `directory:` entry lands in final_table_states
    # like any table. v1 documents the exclusion rule on target_table; without this the
    # task document carried the entry with no hint at all (DIRTARGET-001).
    directory_targets = sorted({
        str(statement.get("target_table"))
        for statement in statements
        if str(statement.get("target_table") or "").startswith("directory:")
    })
    if directory_targets:
        warnings.append({
            "type": "directory_targets_present",
            "scope": "TASK",
            "msg": (
                "these targets are directory writes, not tables; exclude them from "
                "final_table_states and from table-level coverage before reconciling "
                "against a catalogue: " + ", ".join(directory_targets)
            ),
        })

    result = TaskLineageResult(
        task_id=task_name,
        parse_status="failed" if parse_failed else "ok",
        syntax_status=syntax_status,
        syntax_errors=syntax_errors,
        analysis_status=analysis_status,
        statements=statements,
        table_state_graph=state_builder.graph(),
        final_table_states={
            table: state.state_id
            for table, state in sorted(state_builder.current_by_table.items())
        },
        statement_lineage=statement_lineage,
        end_to_end_lineage=state_builder.end_to_end(),
        diagnostics={
            "warnings": warnings,
            # The per-statement lineage is built from `tree.sql()`, and a truncation is
            # invisible once the tree is rendered back out — the rendered statement parses
            # cleanly because the tokens sqlglot dropped are simply not in it. So the
            # script-level verdict is the only one that can say these gaps are shadows of a
            # repaired parse rather than facts about the query (PARSE-002).
            "lineage_fact_gaps": _gaps_marked_for_recovered_syntax(gaps, syntax_status),
                        "metadata_coverage": metadata_coverage,
            "stats": {
                "statement_count": len(statements),
                "modeled_statement_count": sum(
                    item["model_status"] == "modeled" for item in statements
                ),
                "ignored_statement_count": sum(
                    item["model_status"] == "ignored" for item in statements
                ),
                "failed_statement_count": sum(
                    item["model_status"] == "failed" for item in statements
                ),
            },
        },
        task_dependencies=dict(task_dependencies or {}),
        task_meta=normalize_task_meta(task_meta, redact=redact_comments),
        script_comments=script_header,
    )
    return result


def _publish_script_header(
    trees: list,
    statements: list[dict],
    statement_lineage: dict[str, object],
) -> list[str]:
    """Hoist the script's opening comment block onto its first modelled write.

    A task script's header block -- the lines that say what the job does -- is written
    above the session settings, so sqlglot attaches it to the first ``SET``. Nothing
    models a ``SET``, so the block used to reach no artifact: the single best sentence
    about the task was dropped while ``sql_comment_counts.header`` read 0.

    Only the statements *before* the first modelled write are read. A comment written
    between two writes is already attached to the write it was written above, and moving
    it would file one statement's note under another.

    The trees are the ones this module parsed, so ``--strip-comments`` and the default
    redaction have already been applied to them; no flag is re-applied here.
    """
    first = next(
        (item for item in statements if item["statement_id"] in statement_lineage), None
    )
    if first is None:
        return []
    header = script_header_comments(trees[: first["statement_index"]])
    if not header:
        return []
    document = statement_lineage[first["statement_id"]]
    if isinstance(document, dict):
        document["statement_comments"] = merge_comments(
            header, document.get("statement_comments") or []
        )
    return header


def _statement_record(
    statement_id: str,
    statement_index: int,
    tree: exp.Expression,
) -> dict:
    if _is_projection_write(tree):
        kind = _stmt_kind_for_tree(tree)
        category = (
            "conditional_write"
            if kind == "MERGE"
            else "projection_write"
        )
    else:
        kind = _statement_kind_label(tree)
        # Decided from the tree, not from the kind label: `DROP` names both the relation
        # drop this module models and the `DROP DATABASE` / `DROP FUNCTION` it does not,
        # and only the first is a relation state this document can state (DROP-001).
        category = (
            "relation_mutation"
            if _is_modeled_drop(tree)
            else _statement_category(kind, tree)
        )
    return {
        "statement_id": statement_id,
        "statement_index": statement_index,
        "stmt_kind": kind,
        "category": category,
        "model_status": (
            "ignored"
            if category in {"control_statement", "empty_statement"}
            else "unsupported"
        ),
        # Best effort: a tree that cannot be printed still has usable lineage.
        "normalized_sql": render_sql_or_none(tree) or "",
    }


def _normalized_sql_is_equivalent(tree: exp.Expression, normalized_sql: str) -> bool:
    """Does the rendered statement still parse back to the same query structure?

    ``normalized_sql`` is generated from the AST, and generation is not always lossless: a
    WITH carried by an individual UNION branch is hoisted to statement level, so two
    same-named CTEs end up in one clause and the text will not run (ROUNDTRIP-001). The
    lineage is unaffected — it is built from the AST — but a consumer handed SQL that looks
    executable deserves to be told when it is not.

    The test is whether a single WITH clause ends up holding two CTEs of the same name that
    the original kept apart — the shadowing that makes the text unrunnable. Where the clause
    merely moves (a WITH written inside an INSERT is rendered ahead of it) nothing is lost
    and nothing is reported: an equivalence check that cries wolf on a re-rendering teaches
    consumers to ignore it.
    """
    # Only a statement that defines CTEs can lose one to shadowing. Skipping the rest also
    # keeps comment-only and control statements out of it: their rendering is not SQL, so
    # "does it parse back to the same structure" has no answer to give.
    if not normalized_sql or not any(True for _ in tree.find_all(exp.With)):
        return True
    try:
        reparsed = sqlglot.parse_one(normalized_sql, dialect=DIALECT, **PARSE_OPTS)
    except Exception:  # noqa: BLE001 - an unparseable rendering is itself the answer
        return False
    return not (_has_shadowed_cte(reparsed) and not _has_shadowed_cte(tree))


def _has_shadowed_cte(tree: exp.Expression) -> bool:
    for node in tree.find_all(exp.With):
        names = [cte.alias_or_name for cte in node.expressions]
        if len(names) != len(set(names)):
            return True
    return False


def _is_projection_write(tree: exp.Expression) -> bool:
    return bool(
        isinstance(tree, (exp.Insert, exp.Merge))
        or _is_ctas(tree)
        or tree.find(exp.Insert) is not None
        or tree.find(exp.Merge) is not None
    )


def _unsupported_statement_changes_data(tree: exp.Expression) -> bool:
    """Whether an unmodeled AST is known to mutate persisted or session state."""
    if isinstance(tree, (exp.Create, exp.Drop, exp.Alter)):
        return True
    if not isinstance(tree, exp.Command):
        return False
    command = str(tree.this or "").strip().upper()
    return command in {
        "ALTER",
        "CACHE",
        "CREATE",
        "DROP",
        "EXPORT",
        "IMPORT",
        "LOAD",
        "MSCK",
        "REFRESH",
        "UNCACHE",
    }


def _apply_projection_write(
    statement: dict,
    tree: exp.Expression,
    task_name: str,
    schema,
    target_metadata,
    states: _StateBuilder,
    statement_lineage: dict[str, object],
    gaps: list[dict],
    script_local: dict[str, list[str]] | None = None,
    *,
    regex_columns_enabled: bool = True,
    partition_overwrite_mode_observed: bool = False,
    declared_overwrite_mode: "str | None" = None,
    dynamic_partition_overwrite: bool = False,
    redact_comments: bool = True,
) -> None:
    # Known inverted edge (scope -> contract), whitelisted by the dependency-direction
    # architecture test and kept at the v1 retirement (WI-12, 0.3.0): statement_lineage
    # entries ARE the task contract's payload, so assembling them through the statement
    # converter is this module's job; re-homing the converter would only trade this
    # documented edge for a scope<->serialize package cycle.
    from ..contract.lineage import to_lineage_dict

    result = parse_scope_lineage(
        tree.sql(dialect=DIALECT),
        task_name=f"{task_name}#{statement['statement_index']}",
        # Not `dict(schema or {})`: a SchemaMap carries column types and comments on an
        # attribute, and a dict() copy keeps the keys while silently dropping it — every
        # nested statement then reports null type/comment for columns v1 documents fully.
        # Nothing on the parse path mutates the mapping, so handing it over is safe.
        schema=schema,
        target_metadata=target_metadata,
        # Hand over the AST parsed from the original script. Re-parsing the generated SQL
        # loses a WITH carried by an individual UNION branch and degrades the whole
        # statement to an unqualified parse (ROUNDTRIP-001).
        tree=tree,
        regex_columns_enabled=regex_columns_enabled,
        # E1: the tree was masked when this module parsed it, but the schema metadata
        # this statement is described against was not -- and `parse_scope_lineage` is
        # where `related_metadata` is built.
        redact_comments=redact_comments,
    )
    statement_id = statement["statement_id"]
    # The nested v1 document self-describes the join key it is filed under: parsing went
    # through the tree= entry, which cannot know the script position, but this caller does.
    result.statement_id = statement_id
    result.statement_index = statement["statement_index"]
    statement["model_status"] = "modeled"
    statement["target_table"] = result.target_table
    # Parsed alone, an INSERT cannot know that the script made its target a temporary table.
    if result.stmt_kind != "CTAS" and result.target_table in states.session_relations:
        result.is_session_scoped_relation = True
    if script_local is not None:
        script_local_schema(schema, script_local, result)
    statement["target_field_binding"] = _target_binding_observation(
        result.target_field_binding,
        metadata_requested=target_metadata is not None,
        absence_reason=result.target_binding_absence,
    )
    previous = None if result.stmt_kind == "CTAS" else states.current(
        result.target_table
    )
    written_values, written_missing_reasons = _write_projection_facts(result, states)
    state_missing_reasons = _projection_state_missing_reasons(
        result,
        written_values,
    )
    if "projection_wildcard_unexpanded" in state_missing_reasons:
        # The relation-level reason is the contract's canonical explanation for this
        # placeholder.  Statement end-to-end also carries the lower-level
        # ``star_not_expanded`` reason; keeping both on the task row said the same missing
        # fact twice and changed the established task-level meaning.
        written_missing_reasons.pop("*", None)
        gaps.append({
            "gap_type": "projection_wildcard_unexpanded",
            "statement_id": statement_id,
            "target_table": result.target_table,
            "root_impact": True,
            "needed_fact": "source schema for wildcard expansion",
        })
    undescribed = _undescribed_source_states(states, written_values)
    if undescribed:
        state_missing_reasons = list(dict.fromkeys([
            *state_missing_reasons,
            "source_state_columns_unknown",
        ]))
        gaps.append({
            "gap_type": "source_state_columns_unknown",
            "statement_id": statement_id,
            "target_table": result.target_table,
            "root_impact": True,
            "needed_fact": (
                "columns of the script-local relations read here: "
                + ", ".join(undescribed)
            ),
        })
    effect = _write_effect(
        result,
        dynamic_partition_overwrite=dynamic_partition_overwrite,
        target_metadata=target_metadata,
    )
    overwrite_mode_source = _partition_overwrite_mode_source(
        result,
        observed=partition_overwrite_mode_observed,
        target_metadata=target_metadata,
    )
    # Only where the source is reported, and only when the script did not say it itself:
    # a script SET is already `observed`, and adding what a deployment declared beside it
    # would say two things about one decision. Carries the value rather than a flag --
    # for a no-PARTITION write the artifact is otherwise identical either way, so a stale
    # declaration would leave no trace of what it claimed.
    declared_value = (
        declared_overwrite_mode
        if overwrite_mode_source == "assumed_default" and declared_overwrite_mode
        else None
    )
    if (
        effect in {"APPEND", "MERGE", "REPLACE_PARTITION"}
        and previous is not None
        and not previous.columns_known
    ):
        state_missing_reasons = list(dict.fromkeys([
            *state_missing_reasons,
            *previous.missing_reasons,
        ]))
    merge_unresolved: list[str] = []
    merge_conditions = (
        _merge_condition_sources(
            tree,
            target_table=result.target_table,
            result=result,
            statement_id=statement_id,
            gaps=gaps,
            states=states,
            unresolved=merge_unresolved,
        )
        if isinstance(tree, exp.Merge)
        else []
    )
    if merge_unresolved:
        gaps.append(_row_condition_gap(statement_id, result.target_table, merge_unresolved))
    if effect in {"APPEND", "REPLACE_PARTITION"} and previous is not None:
        value_sources = _merge_value_sources(
            _prior_values_for_written_columns(previous, written_values),
            written_values,
        )
    elif effect == "MERGE" and previous is not None:
        value_sources = _merge_value_sources(
            _prior_values_for_written_columns(previous, written_values),
            written_values,
        )
    else:
        value_sources = written_values
    if effect in {"APPEND", "MERGE", "REPLACE_PARTITION"} and previous is not None:
        column_missing_reasons = _merge_column_missing_reasons(
            previous.column_missing_reasons,
            written_missing_reasons,
        )
    else:
        column_missing_reasons = written_missing_reasons
    columns_known = not state_missing_reasons and (
        bool(value_sources)
        or (previous.columns_known if previous is not None else False)
    ) and not any(column_missing_reasons.values())
    row_membership_sources = (
        list(previous.row_membership_sources)
        if effect in {"APPEND", "MERGE", "REPLACE_PARTITION"}
        and previous is not None
        else []
    )
    if effect == "MERGE":
        row_membership_sources = _dedupe_dicts([
            *row_membership_sources,
            *merge_conditions,
        ])
    else:
        row_membership_sources = _dedupe_dicts([
            *row_membership_sources,
            *_query_row_conditions(result, statement_id, gaps, states),
        ])
    value_condition_sources = (
        {
            column: list(sources)
            for column, sources in previous.value_condition_sources.items()
        }
        if effect in {"APPEND", "MERGE", "REPLACE_PARTITION"}
        and previous is not None
        else {}
    )
    if effect == "MERGE":
        for column in written_values:
            value_condition_sources[column] = _dedupe_dicts([
                *value_condition_sources.get(column, []),
                *merge_conditions,
            ])
    window_context_sources = _write_window_context_sources(result, states)
    state = states.transition(
        previous,
        table=result.target_table,
        statement_id=statement_id,
        effect=effect,
        session_scoped=result.is_session_scoped_relation,
        known_empty=False,
        value_sources=value_sources,
        row_membership_sources=row_membership_sources,
        value_condition_sources=value_condition_sources,
        window_context_sources=window_context_sources,
        columns_known=columns_known,
        missing_reasons=state_missing_reasons,
        column_missing_reasons=column_missing_reasons,
    )
    statement["input_states"] = (
        [previous.state_id] if previous is not None else []
    )
    statement["output_state"] = state.state_id
    statement["effect"] = {
        "rowset_effect": {
            "operation": effect,
            **(
                {"partition_overwrite_mode_source": overwrite_mode_source}
                if overwrite_mode_source
                else {}
            ),
            **(
                {"partition_overwrite_mode_declared": declared_value}
                if declared_value
                else {}
            ),
            **(
                {"membership_sources": merge_conditions}
                if effect == "MERGE"
                else {}
            ),
        },
        "column_effect": {"value_mode": "WRITE_PROJECTION"},
    }
    statement_lineage[statement_id] = to_lineage_dict(result)


def _apply_delete(
    statement: dict,
    tree: exp.Delete,
    states: _StateBuilder,
    gaps: list[dict],
) -> None:
    table = _table_name(tree.this)
    previous = states.current(table)
    where = tree.args.get("where")
    predicate = where.this if isinstance(where, exp.Where) else None
    unresolved: list[str] = []
    membership_sources = _named_sources(_expression_field_sources(
        predicate, target_table=table, target_alias=tree.this.alias,
        states=states, unresolved=unresolved,
    ))
    if unresolved:
        gaps.append(_row_condition_gap(statement["statement_id"], table, unresolved))
    deletes_all_rows = predicate is None
    all_membership = _dedupe_dicts([
        *previous.row_membership_sources,
        *membership_sources,
    ])
    state = states.transition(
        previous,
        table=table,
        statement_id=statement["statement_id"],
        effect="RESET" if deletes_all_rows else "ANTI_FILTER",
        known_empty=deletes_all_rows or previous.known_empty,
        value_sources=(
            _empty_column_values(previous)
            if deletes_all_rows
            else {
                column: list(sources)
                for column, sources in previous.value_sources.items()
            }
        ),
        row_membership_sources=all_membership,
        value_condition_sources=previous.value_condition_sources,
        columns_known=previous.columns_known,
        missing_reasons=previous.missing_reasons,
        column_missing_reasons=previous.column_missing_reasons,
    )
    statement.update({
        "model_status": "modeled",
        "target_table": table,
        "input_states": [previous.state_id],
        "output_state": state.state_id,
        "effect": {
            "rowset_effect": {
                "operation": (
                    "DELETE_ALL_ROWS"
                    if deletes_all_rows
                    else "DELETE_MATCHED_ROWS"
                ),
                "predicate_expression": (
                    predicate.sql(dialect=DIALECT) if predicate is not None else None
                ),
                "membership_sources": membership_sources,
            },
            "column_effect": {
                "value_mode": (
                    "NO_SURVIVING_ROWS"
                    if deletes_all_rows
                    else "PASSTHROUGH_SURVIVING_ROWS"
                ),
                "value_changed_columns": [],
                "row_membership_affected_columns": ["*"],
            },
        },
    })
    if not previous.columns_known:
        gaps.append(_schema_passthrough_gap(statement, table))


def _is_modeled_drop(tree: exp.Expression) -> bool:
    """Whether this DROP removes one named relation, which is a state this tool can state.

    TABLE and VIEW only. `DROP DATABASE` removes relations this document never names, and
    `DROP FUNCTION` removes no relation at all; both stay `unsupported_data_change`, which
    is the honest answer for a change whose extent the document cannot describe.
    """
    if not isinstance(tree, exp.Drop):
        return False
    kind = str(tree.args.get("kind") or "").strip().upper()
    return kind in {"TABLE", "VIEW"} and bool(_table_name(tree.this))


def _apply_drop(
    statement: dict,
    tree: exp.Drop,
    states: _StateBuilder,
) -> None:
    """Record the relation's removal as a state of its own.

    The dropped state carries no columns and no value sources: the relation is gone, so a
    later CREATE or INSERT on the same name inherits nothing, and the drop stays in the
    history rather than being replaced by it -- the composition TRUNCATE-then-INSERT
    already has. `IF EXISTS` is not recorded: whether the relation was there beforehand
    changes nothing about the state this statement leaves behind.
    """
    table = _table_name(tree.this)
    previous = states.current(table)
    state = states.transition(
        previous,
        table=table,
        statement_id=statement["statement_id"],
        effect="DROP",
        known_empty=True,
        known_dropped=True,
        value_sources={},
        # Known to be none, rather than unknown: a dropped relation has no columns, so
        # this must not raise a schema-passthrough gap for the statements after it.
        columns_known=True,
    )
    statement.update({
        "model_status": "modeled",
        "target_table": table,
        "input_states": [previous.state_id],
        "output_state": state.state_id,
        "effect": {
            "rowset_effect": {
                "operation": "DROP_RELATION",
                "membership_sources": [],
            },
            "column_effect": {
                "schema_preserved": False,
                "value_mode": "RELATION_REMOVED",
                "value_changed_columns": [],
                "row_membership_affected_columns": ["*"],
            },
        },
    })


def _apply_truncate(
    statement: dict,
    tree: exp.TruncateTable,
    states: _StateBuilder,
) -> None:
    tables = list(tree.args.get("expressions") or [])
    table = _table_name(tables[0]) if tables else ""
    previous = states.current(table)
    partition = tree.args.get("partition")
    partition_only = isinstance(partition, exp.Partition)
    membership_sources = _expression_field_sources(
        partition if partition_only else None,
        target_table=table,
    )
    state = states.transition(
        previous,
        table=table,
        statement_id=statement["statement_id"],
        effect="RESET_PARTITION" if partition_only else "RESET",
        known_empty=previous.known_empty if partition_only else True,
        value_sources=(
            {
                column: list(sources)
                for column, sources in previous.value_sources.items()
            }
            if partition_only
            else _empty_column_values(previous)
        ),
        row_membership_sources=_dedupe_dicts([
            *previous.row_membership_sources,
            *membership_sources,
        ]),
        value_condition_sources=previous.value_condition_sources,
        columns_known=previous.columns_known,
        missing_reasons=previous.missing_reasons,
        column_missing_reasons=previous.column_missing_reasons,
    )
    statement.update({
        "model_status": "modeled",
        "target_table": table,
        "input_states": [previous.state_id],
        "output_state": state.state_id,
        "effect": {
            "rowset_effect": {
                "operation": (
                    "RESET_PARTITION" if partition_only else "RESET_ALL_ROWS"
                ),
                "partition_expression": (
                    partition.sql(dialect=DIALECT) if partition_only else None
                ),
                "membership_sources": membership_sources,
            },
            "column_effect": {
                "schema_preserved": True,
                "value_mode": (
                    "PASSTHROUGH_UNAFFECTED_PARTITIONS"
                    if partition_only
                    else "NO_SURVIVING_ROWS"
                ),
                "row_membership_affected_columns": ["*"],
            },
        },
    })


def _partition_drop_table(tree: exp.Expression) -> str:
    if isinstance(tree, exp.Alter):
        return _table_name(tree.this)
    parts = str(getattr(tree, "this", "") or "").split()
    for i, tok in enumerate(parts):
        if tok.upper() == "TABLE" and i + 1 < len(parts):
            return parts[i + 1].strip("`;")
    return ""


def _apply_partition_drop(statement: dict, tree: exp.Expression, states: _StateBuilder) -> None:
    """ALTER DROP PARTITION deletes rows, not columns.

    Category is already row_mutation; apply the state so the whole task is not marked
    partial. Scheduler parameters keep the tree as Command, so the partition expression
    is not recovered here.
    """
    table = _partition_drop_table(tree)
    if not table:
        statement["model_status"] = "ignored"
        return
    previous = states.current(table)
    state = states.transition(
        previous,
        table=table,
        statement_id=statement["statement_id"],
        effect="RESET_PARTITION",
        known_empty=previous.known_empty,
        value_sources={
            column: list(sources) for column, sources in previous.value_sources.items()
        },
        row_membership_sources=list(previous.row_membership_sources),
        value_condition_sources=previous.value_condition_sources,
        columns_known=previous.columns_known,
        missing_reasons=previous.missing_reasons,
        column_missing_reasons=previous.column_missing_reasons,
    )
    statement.update({
        "model_status": "modeled",
        "target_table": table,
        "input_states": [previous.state_id],
        "output_state": state.state_id,
        "effect": {
            "rowset_effect": {
                "operation": "RESET_PARTITION",
                "partition_expression": None,
                "membership_sources": [],
            },
            "column_effect": {
                "schema_preserved": True,
                "value_mode": "PASSTHROUGH_UNAFFECTED_PARTITIONS",
                "row_membership_affected_columns": ["*"],
            },
        },
    })


def _apply_update(
    statement: dict,
    tree: exp.Update,
    states: _StateBuilder,
    gaps: list[dict],
) -> None:
    table = _table_name(tree.this)
    previous = states.current(table)
    where = tree.args.get("where")
    predicate = where.this if isinstance(where, exp.Where) else None
    condition_unresolved: list[str] = []
    condition_sources = _named_sources(_expression_field_sources(
        predicate, target_table=table, target_alias=tree.this.alias,
        states=states, unresolved=condition_unresolved,
    ))
    unresolved = list(condition_unresolved)
    column_missing_reasons = {
        column: list(reasons)
        for column, reasons in previous.column_missing_reasons.items()
    }
    changed: list[str] = []
    assignments: list[dict] = []
    value_sources = {
        column: list(sources)
        for column, sources in previous.value_sources.items()
    }
    value_conditions = {
        column: list(sources)
        for column, sources in previous.value_condition_sources.items()
    }
    for assignment in tree.expressions:
        if not isinstance(assignment, exp.EQ) or not isinstance(
            assignment.this, exp.Column
        ):
            continue
        column = assignment.this.name
        changed.append(column)
        value_unresolved: list[str] = []
        expression_sources = _expression_field_sources(
            assignment.expression,
            target_table=table,
            target_alias=tree.this.alias,
            states=states,
            unresolved=value_unresolved,
        )
        if value_unresolved:
            # The assigned value has a source nobody could name. An unnamed condition
            # source is only the gap: trace_complete answers whether the values were
            # traced, the same as for an INSERT condition.
            column_missing_reasons[column] = list(dict.fromkeys([
                *column_missing_reasons.get(column, []), _ROW_CONDITION_UNRESOLVED,
            ]))
            unresolved.extend(name for name in value_unresolved if name not in unresolved)
        value_sources[column] = _dedupe_dicts([
            *value_sources.get(
                column,
                [_prior_state_source(previous.state_id, table, column)],
            ),
            *[
                {
                    "source_kind": "physical_field",
                    **source,
                    "transform": "EXPRESSION",
                }
                for source in expression_sources
            ],
        ])
        value_conditions[column] = _dedupe_dicts([
            *value_conditions.get(column, []),
            *condition_sources,
        ])
        assignments.append({
            "column": column,
            "expression": assignment.expression.sql(dialect=DIALECT),
            "value_sources": expression_sources,
        })
    state = states.transition(
        previous,
        table=table,
        statement_id=statement["statement_id"],
        effect="CONDITIONAL_UPDATE",
        known_empty=previous.known_empty,
        value_sources=value_sources,
        row_membership_sources=previous.row_membership_sources,
        value_condition_sources=value_conditions,
        columns_known=previous.columns_known,
        missing_reasons=previous.missing_reasons,
        column_missing_reasons=column_missing_reasons,
    )
    if unresolved:
        gaps.append(_row_condition_gap(statement["statement_id"], table, unresolved))
    statement.update({
        "model_status": "modeled",
        "target_table": table,
        "input_states": [previous.state_id],
        "output_state": state.state_id,
        "effect": {
            "rowset_effect": {"operation": "PRESERVE_ROWS"},
            "column_effect": {
                "value_mode": "CONDITIONAL_ASSIGNMENT",
                "value_changed_columns": changed,
                "value_passthrough_columns": [
                    column
                    for column in previous.value_sources
                    if column not in set(changed)
                ],
            },
            "predicate_expression": (
                predicate.sql(dialect=DIALECT) if predicate is not None else None
            ),
            "condition_sources": condition_sources,
            "assignments": assignments,
        },
    })
    if not previous.columns_known:
        gaps.append(_schema_passthrough_gap(statement, table))


def _partition_overwrite_mode_source(
    result,
    *,
    observed: bool,
    target_metadata=None,
) -> str | None:
    """Say whether this write's blast radius rests on an observed SET or on Spark's default.

    Only for a write whose answer actually turns on the setting. Keyed on `result.stmt_kind`
    rather than on the effect: a partitioned CTAS also yields REPLACE with a fully dynamic
    spec, and its answer does not depend on the setting at all (`statement_sequence` spells
    that kind `INSERT`, so the effect's own neighbours cannot be used for this).

    Two shapes qualify. A fully dynamic spec is the obvious one. An overwrite with no
    PARTITION clause at all is the other: on a partitioned table Spark treats it as a
    dynamic-partition insert too, and since an absent field here reads as "this answer does
    not depend on the setting", staying silent there would be a false claim rather than a
    neutral omission.
    """
    if result.stmt_kind != "INSERT_OVERWRITE":
        return None
    mode = result.target_partition_mode
    if mode == "dynamic":
        pass
    elif mode == "none":
        metadata = (
            lookup_target_table_metadata(target_metadata, result.target_table)
            if target_metadata is not None
            else None
        )
        if not (metadata and metadata.partition_columns):
            return None
    else:
        # A valued or mixed spec bounds the overwrite whatever the mode is.
        return None
    return "observed" if observed else "assumed_default"


def _write_effect(
    result,
    *,
    dynamic_partition_overwrite: bool = False,
    target_metadata=None,
) -> str:
    if result.stmt_kind == "INSERT":
        return "APPEND"
    if (
        result.stmt_kind == "INSERT_OVERWRITE"
        and _replaces_only_named_partitions(
            result.target_partition_mode,
            dynamic_partition_overwrite=dynamic_partition_overwrite,
            target_is_partitioned=_target_is_partitioned(result, target_metadata),
        )
    ):
        return "REPLACE_PARTITION"
    if result.stmt_kind in {"INSERT_OVERWRITE", "CTAS"}:
        return "REPLACE"
    if result.stmt_kind == "MERGE":
        return "MERGE"
    return "WRITE"


def _target_is_partitioned(result, target_metadata) -> bool:
    """Does the target's DDL declare partition columns? False when we were not told."""
    if target_metadata is None:
        return False
    metadata = lookup_target_table_metadata(target_metadata, result.target_table)
    return bool(metadata and metadata.partition_columns)


def _replaces_only_named_partitions(
    partition_mode: str,
    *,
    dynamic_partition_overwrite: bool,
    target_is_partitioned: bool = False,
) -> bool:
    """Does this INSERT OVERWRITE leave the rest of the table standing?

    A spec that names values (``PARTITION(dt='20260101')``, or a static prefix in a mixed
    spec) bounds the overwrite to those partitions, so the rest of the table survives whatever
    the overwrite mode is. A fully dynamic spec (``PARTITION(dt)``) does not: under Spark's
    default STATIC mode every existing partition is dropped first, and only an explicit
    DYNAMIC mode limits the replacement to the partitions actually written (PARTOVR-001).
    """
    if partition_mode in {"static", "mixed"}:
        return True
    if partition_mode == "dynamic":
        return dynamic_partition_overwrite
    if partition_mode == "none":
        # No PARTITION clause on a partitioned table is a dynamic-partition insert too,
        # so DYNAMIC bounds it the same way. Gated on the target actually being
        # partitioned: without that check a whole-table overwrite of an unpartitioned
        # table comes back partition-scoped, and every existing test still passes.
        return dynamic_partition_overwrite and target_is_partitioned
    return False


def _partition_overwrite_mode_setting(tree: exp.Expression) -> bool | None:
    """True/False when this statement sets partitionOverwriteMode, None when it does not."""
    if not isinstance(tree, exp.Set):
        return None
    for item in tree.args.get("expressions") or []:
        text = item.sql(dialect=DIALECT).replace("`", "").replace('"', "")
        key, _, value = text.partition("=")
        if key.strip().lower().endswith("partitionoverwritemode"):
            cleaned = value.strip().strip("'").lower()
            # Spark's SQLConf accepts only STATIC/DYNAMIC. Reading anything else as
            # "observed static" was harmless while static was the only default, but it
            # discards a declared deployment value and stamps the result `observed` --
            # the most authoritative label the contract has. `nonstrict` is the
            # neighbouring Hive key's value and a predictable mix-up. Same rule as
            # quoted_regex_column_names_setting: an unusable value leaves the setting
            # as it was.
            if cleaned in {"static", "dynamic"}:
                return cleaned == "dynamic"
            return None
    return None


def _target_binding_observation(
    binding: dict,
    *,
    metadata_requested: bool,
    absence_reason: str | None = None,
) -> dict:
    if not binding:
        # Read the classification rather than re-deriving it. `metadata_requested` cannot
        # tell a CTAS from a table missing from the DDL -- both arrive with no binding --
        # which is why this used to call every one of them target_table_not_found, the one
        # value that means the binding should have happened. The old derivation stays as a
        # fallback so the field remains unconditionally present for any caller that did
        # not run the classifier.
        return {
            "status": "absent",
            "reason_code": absence_reason or (
                "target_table_not_found"
                if metadata_requested
                else "metadata_not_provided"
            ),
        }
    issues = list(binding.get("issues") or [])
    reason_code = None
    if binding.get("status") == "fallback":
        reason_code = _binding_reason_code(issues)
    return {
        **dict(binding),
        **({"reason_code": reason_code} if reason_code else {}),
    }


def _binding_reason_code(issues: list[str]) -> str:
    if any(item.startswith("target_metadata_invalid:") for item in issues):
        return "metadata_unusable"
    if any(item.startswith("projection_target_count_mismatch:") for item in issues):
        return "column_count_mismatch"
    if any(item.startswith("insert_partition_not_in_target_metadata:") for item in issues):
        return "partition_alignment_mismatch"
    if "target_column_names_not_unique" in issues:
        return "ddl_schema_conflict"
    return "binding_not_applicable"


def _write_window_context_sources(
    result,
    states: _StateBuilder | None = None,
) -> dict[str, list[dict]]:
    """Window PARTITION BY / ORDER BY fields per written column, stamped like value sources.

    An entry naming a relation the script wrote says which state it read and whether that
    relation lives only in the session, so the fold can resolve a temp view's partition
    column to the table behind it instead of leaving the view's name behind (C2.3-1).
    """
    from .end_to_end import build_end_to_end_lineage

    context: dict[str, list[dict]] = {}
    for item in build_end_to_end_lineage(result):
        entries = item.get("window_context_sources") or []
        if entries:
            context[item["column"]] = [
                {**entry, **_source_state(states, str(entry.get("table") or ""))}
                for entry in entries
            ]
    return context


def _undescribed_source_states(
    states: _StateBuilder,
    written_values: dict[str, list[dict]],
) -> list[str]:
    """Script-local relations these sources read whose own columns were never resolved.

    Incompleteness already propagates from the previous state of the table being written. It
    did not propagate from the relations being *read*, which is the same question asked of a
    different edge: a temporary relation built from an unexpanded `SELECT *` has one row keyed
    on `*`, and a statement selecting named columns out of it claimed a complete trace resting
    on a relation nobody could describe (TRACE-002).

    The test is whether the relation's own columns stayed a wildcard, and deliberately not
    `state.columns_known`. That flag is false for *any* missing reason: a valued-partition
    overwrite needs the table's prior state, and when the target is absent from the supplied
    schema that state carries `schema_missing_for_state_passthrough` -- so keying on it
    reported "the columns of this relation are unknown" about relations whose columns were
    named in the producing projection and listed in the document. The columns of a relation
    the script built are known from the script; external metadata has nothing to say about
    them, and waiting for it is the wrong question.

    That combination is worse than a wrong flag. A consumer folding the hop looks for the
    source column's row, finds only `*`, and gets an empty result reading as "no lineage" --
    with `trace_complete: true` sitting beside it, contradicting nothing.
    """
    undescribed: list[str] = []
    for sources in written_values.values():
        for source in sources:
            state_id = source.get("source_state")
            if not state_id:
                continue
            state = states.states.get(state_id)
            if state is None:
                continue
            # The one shape this is about: the relation's own projection stayed a wildcard, so
            # its single row is keyed on `*` and no named column can ever be found in it.
            if set(state.value_sources) != {"*"}:
                continue
            # Reading `*` from such a relation is `COUNT(*)`, whose star is the row rather than
            # an unknown column list -- the same distinction `_projection_state_missing_reasons`
            # warns about, approached from the other side. Rowset refs now say so
            # explicitly (`rowset: true`); the bare-star check stays as the fallback for
            # value-source dicts built before the flag existed.
            if source.get("rowset") or source.get("column") == "*":
                continue
            undescribed.append(state_id)
    return sorted(dict.fromkeys(undescribed))


def _source_state(states: _StateBuilder | None, table: str) -> dict:
    """Which state of `table` this read sees, when the script itself produced one.

    A value source names a table, and after STATE-ID-001 a table can hold more than one state
    in a script. Two reads of a redefined relation were then indistinguishable, so a consumer
    resolving that hop by name folded both to whichever definition was recorded last
    (STATE-ID-002).

    `end_to_end_lineage` walks the state each table is in when the script *ends*, so the row
    for an earlier definition is not in the document and cannot be without changing what the
    field means. Naming the state is what makes that survivable rather than dangerous: the
    consumer looks for that state, finds no row, and knows the hop cannot be folded here --
    instead of folding it to the wrong answer.

    Nothing is stamped for a table the script never wrote. It is in the state it had before
    the script began, and there is no second candidate to confuse it with.
    """
    if states is None:
        return {}
    state = states.current_by_table.get(table)
    if state is None or state.ordinal < 1:
        return {}
    stamped = {"source_state": state.state_id}
    if state.session_scoped:
        # Said on the edge itself. The producing statement already carries
        # `is_session_scoped_relation`, but the edges a consumer acts on are here, and making
        # them join the two objects to find out is the whole complaint (TEMPVIEW-003). This is
        # a new optional key, not a `source_kind` value: a filter that does not know it keeps
        # exactly the behaviour it had.
        stamped["session_scoped"] = True
    return stamped


def _write_projection_facts(
    result,
    states: _StateBuilder | None = None,
) -> tuple[dict[str, list[dict]], dict[str, list[str]]]:
    from .end_to_end import build_end_to_end_lineage

    values: dict[str, list[dict]] = {}
    missing_reasons: dict[str, list[str]] = {}
    for item in build_end_to_end_lineage(result):
        sources = [
            {
                "source_kind": "physical_field",
                "table": source["table"],
                "column": source["column"],
                "transform": source.get("transform", item.get("transform", "DIRECT")),
                **_source_state(states, source["table"]),
            }
            for source in item.get("physical_sources", [])
        ]
        for generated in item.get("generated_sources", []):
            sources.append({
                "source_kind": "generated",
                **dict(generated),
            })
        # F4: `COUNT(*)` reads no column, only the rows of a relation. The statement
        # document says so with `source_kind: rowset`; dropping it here left the task row
        # with no source at all while it still read `trace_complete: true`.
        for rowset in item.get("rowset_sources") or []:
            for table in _relation_tables(result, str(rowset.get("scope") or "")):
                sources.append({
                    "source_kind": "rowset",
                    "table": table,
                    "transform": item.get("transform", "AGGREGATE"),
                    "expression": rowset.get("expression"),
                    **_source_state(states, table),
                })
        values[item["column"]] = _dedupe_dicts(sources)
        reasons = [
            str(reason)
            for reason in item.get("trace_incomplete_reasons") or []
            if reason
        ]
        if reasons:
            missing_reasons[item["column"]] = list(dict.fromkeys(reasons))
    return values, missing_reasons


def _relation_tables(result, relation: str, seen: frozenset = frozenset()) -> list[str]:
    """The physical tables whose rows ``relation`` -- a table or a scope -- is made of."""
    scope = result.scopes.get(relation)
    if scope is None:
        return [relation] if relation else []
    tables: list[str] = []
    for item in scope.depends_on or []:
        if item in seen:
            continue
        for table in _relation_tables(result, item, seen | {relation}):
            if table not in tables:
                tables.append(table)
    return tables


# The logic blocks whose fields decide which rows a query returns. GROUP BY is not one:
# its keys are the output's values, and a grouping keeps a group for every key present.
_ROW_CONDITION_LOGIC_TYPES = frozenset({"filter", "join", "having", "qualify"})


def _query_row_conditions(
    result: ScopeLineageResult,
    statement_id: str,
    gaps: list[dict],
    states: _StateBuilder | None = None,
) -> list[dict]:
    """F5: the physical fields a written query's conditions read, as row-membership sources.

    Walked from ROOT through the relations each scope reads (``depends_on``: FROM, JOIN,
    UNION branch, CTE), so a scalar subquery in the SELECT list -- which decides a value,
    not which rows exist -- stays out, while a subquery in a WHERE is already among its
    parent's filter fields. A field whose scope cannot be traced to a physical column is a
    fact gap, never a guessed name; one traced only to literals or system values is
    closed and names nothing.
    """
    sources: list[dict] = []
    visited: set[str] = set()
    pending = ["ROOT"] if "ROOT" in result.scopes else []
    while pending:
        scope_id = pending.pop(0)
        if scope_id in visited:
            continue
        visited.add(scope_id)
        scope = result.scopes[scope_id]
        pending.extend(item for item in scope.depends_on or [] if item in result.scopes)
        for block in scope.logic_blocks or []:
            if block.logic_type not in _ROW_CONDITION_LOGIC_TYPES:
                continue
            for ref in block.fields or []:
                sources.extend(
                    _row_condition_fields(
                        result, ref.scope, ref.column, statement_id, gaps, states,
                        condition=(scope_id, block),
                    )
                )
    return _dedupe_dicts(sources)


def _row_condition_fields(
    result: ScopeLineageResult,
    relation: str,
    column: str,
    statement_id: str,
    gaps: list[dict],
    states: _StateBuilder | None = None,
    condition: tuple[str, Any] | None = None,
) -> list[dict]:
    """The physical fields behind one condition field, or a gap naming the condition.

    ``relation`` and ``column`` are the field read; ``condition`` is the scope and logic
    block that read it -- the gap's ``scope_id`` is the relation, so without these a
    reader cannot tell which WHERE / JOIN to look at.
    """
    if not relation or not column or column == "*":
        return []
    if relation in _PLACEHOLDER_RELATIONS:
        # Core could not bind the column to one relation (two joined tables both have
        # it, or none is known to). A placeholder is no field this read was traced to:
        # like any other condition field that reaches no physical column, it gets no
        # name and is a gap. Published as a table, it sat beside trace_complete: true.
        gaps.append(_condition_field_gap(statement_id, relation, column, condition))
        return []
    if relation not in result.scopes:
        # A relation the script itself wrote is stamped like a value source: which state
        # was read, and whether it lives only in the session -- so the fold can resolve a
        # temp view's column to the table behind it instead of naming the view.
        return [{"table": relation, "column": column, **_source_state(states, relation)}]
    fields, generated, incomplete_reasons, rowset = _scope_column_roots(
        result, relation, column
    )
    if _closed_without_physical(fields, generated, incomplete_reasons, rowset):
        return []
    if incomplete_reasons or not fields:
        gaps.append(_condition_field_gap(statement_id, relation, column, condition))
        return []
    return [{"table": field["table"], "column": field["column"]} for field in fields]


_PLACEHOLDER_RELATIONS = frozenset({"UNKNOWN", AMBIGUOUS_SCOPE_ID})


def _condition_field_gap(
    statement_id: str,
    relation: str,
    column: str,
    condition: tuple[str, Any] | None,
) -> dict:
    gap = {
        "gap_type": "row_condition_source_unresolved",
        "statement_id": statement_id,
        "scope_id": relation,
        "column": column,
        "root_impact": True,
        "needed_fact": "physical field behind a query condition",
    }
    if condition is not None:
        condition_scope_id, block = condition
        gap.update({
            "condition_scope_id": condition_scope_id,
            "logic_block_id": block.logic_block_id,
            "logic_type": block.logic_type,
            "expression": block.raw_expression,
        })
    return gap


def _only_literal_or_system(generated: list[dict]) -> bool:
    """Whether every generated source is a literal or a system value."""
    return bool(generated) and all(
        source.get("source_type") in {CONSTANT_SCOPE_ID, SYSTEM_SCOPE_ID}
        for source in generated
    )


def _closed_without_physical(
    fields: list, generated: list, incomplete_reasons: list, rowset: list
) -> bool:
    """Traced to a closed source that has no physical field to name (F5).

    A literal, a system value, or a row set (``COUNT(*)``) is already a complete
    trace. Reading "no physical field" as "not traced" is the hole this closes.
    """
    if fields or incomplete_reasons:
        return False
    return _only_literal_or_system(generated) or bool(rowset)


def _merge_column_missing_reasons(
    *mappings: dict[str, list[str]],
) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for mapping in mappings:
        for column, reasons in mapping.items():
            merged = result.setdefault(column, [])
            for reason in reasons:
                if reason not in merged:
                    merged.append(reason)
    return result


def _projection_state_missing_reasons(
    result,
    written_values: dict[str, list[dict]],
) -> list[str]:
    # ``*`` carries two opposite meanings here. A projection that stayed a wildcard names
    # its target column "*" and its source carries EXPAND_ALL — the columns are genuinely
    # unknown. COUNT(*) also records the source column as "*", but that star is the row
    # itself: its lineage is resolved and the entry is not a hole. Rowset refs now carry
    # `rowset: true` as the authoritative discriminator; the EXPAND_ALL transform check
    # keeps identifying the genuinely-unknown wildcard family, and rowset refs are
    # excluded explicitly rather than by transform inference.
    if "*" in written_values or any(
        source.get("column") == "*"
        and source.get("transform") == "EXPAND_ALL"
        and not source.get("rowset")
        for sources in written_values.values()
        for source in sources
    ):
        return ["projection_wildcard_unexpanded"]
    if not written_values:
        return ["projection_has_no_resolved_target_fields"]
    return []


def _prior_values_for_written_columns(
    previous: _State,
    written: dict[str, list[dict]],
) -> dict[str, list[dict]]:
    result = {
        column: list(sources)
        for column, sources in previous.value_sources.items()
    }
    # Nothing survives a drop. The fallback below exists for a column the previous state
    # never named but which plainly had a value there; after a DROP the relation itself
    # was gone, so claiming a passthrough from it would point the trace at a state that
    # holds nothing (DROP-001).
    # Nor was there one in a temporary table the script created and has not filled.
    if previous.known_dropped or (previous.known_empty and previous.session_scoped):
        return result
    for column in written:
        result.setdefault(
            column,
            [_prior_state_source(previous.state_id, previous.table, column)],
        )
    return result


def _merge_value_sources(*mappings) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for mapping in mappings:
        for column, sources in mapping.items():
            result[column] = _dedupe_dicts([
                *result.get(column, []),
                *sources,
            ])
    return result


def _empty_column_values(previous: _State) -> dict[str, list[dict]]:
    return {column: [] for column in previous.value_sources}


def _expression_field_sources(
    expression: exp.Expression | None,
    *,
    target_table: str,
    target_alias: str | None = None,
    states: "_StateBuilder | None" = None,
    unresolved: list[str] | None = None,
) -> list[dict]:
    """Physical fields a predicate reads, resolved from the expression alone.

    There is deliberately no alias-map parameter: mapping a statement's aliases to
    tables here is guesswork, and MERGE — the one caller that needed it — now resolves
    its aliases through the built scopes instead (MERGE-CTE-002).

    A bare column in a query over several tables is bound by the schema when exactly one
    of them has it and every other is known not to. Otherwise it is published as
    ``UNKNOWN`` and its name added to ``unresolved``, so the caller can report the gap
    rather than pass the placeholder off as traced (WP3q). A qualifier no enclosing query
    and not the written table (``target_alias``, else its name) declares is the same
    case. A condition caller drops the placeholder with ``_named_sources`` (a condition
    field that reaches no physical column gets no name); an UPDATE assignment keeps it
    beside an incomplete row, because there it is a value.
    """
    if expression is None:
        return []
    target_names = _target_qualifiers(target_table, target_alias)
    sources: list[dict] = []
    for column in expression.find_all(exp.Column):
        select = column.find_ancestor(exp.Select)
        if column.table:
            table = _qualified_column_table(column, select, target_table, target_names)
        else:
            table = _unqualified_column_table(column.name, select, target_table, states)
        if table == "UNKNOWN" and unresolved is not None and column.name not in unresolved:
            unresolved.append(column.name)
        sources.append({"table": table, "column": column.name})
    return _dedupe_dicts(sources)


def _named_sources(sources: list[dict]) -> list[dict]:
    """Condition sources without the ``UNKNOWN`` placeholder.

    Like an INSERT's row condition (``_row_condition_fields``): a condition field no table
    can be proven to own is the ``row_condition_source_unresolved`` gap, not a field.
    ``trace_complete`` keeps answering only whether the values were traced.
    """
    return [source for source in sources if source["table"] != "UNKNOWN"]


def _direct_tables(select: exp.Select) -> list[exp.Table]:
    return [
        item
        for item in select.find_all(exp.Table)
        if item.find_ancestor(exp.Select) is select
    ]


def _target_qualifiers(target_table: str, target_alias: str | None) -> set[str]:
    """The names a predicate can qualify the written table by.

    With an alias, only the alias; without one, the table's own name, bare or qualified.
    """
    if target_alias:
        return {target_alias.lower()}
    return {target_table.lower(), target_table.rsplit(".", 1)[-1].lower()}


def _qualified_column_table(
    column: exp.Column,
    select: exp.Select | None,
    target_table: str,
    target_names: set[str],
) -> str:
    """The table a qualified predicate column names, or ``UNKNOWN``.

    The qualifier is looked up the way Spark resolves it: the query the column sits in,
    then each enclosing query (a correlated reference), then the written table. A
    qualifier none of them declares used to be published as the table name itself -- a
    correlated ``t.id`` against ``DELETE FROM mart.t t`` became table ``t``, and a
    qualifier naming nothing became a table of that name.
    """
    qualifier = column.table.lower()
    full = ".".join(part for part in (column.db, column.table) if part).lower()
    scope = select
    while scope is not None:
        # Each query's alias map stays local to that query: an alias declared in one
        # nested query never names a table for a column outside it.
        for item in _direct_tables(scope):
            name = _table_name(item)
            if column.db:
                if not item.alias and name.lower() == full:
                    return name
            elif (item.alias_or_name or "").lower() == qualifier:
                return name
        scope = scope.find_ancestor(exp.Select)
    if qualifier in target_names or full in target_names:
        return target_table
    return "UNKNOWN"


def _unqualified_column_table(
    column: str,
    select: exp.Select | None,
    target_table: str,
    states: "_StateBuilder | None",
) -> str:
    """The table a bare predicate column belongs to, looked up the way Spark does.

    The query the column sits in first: its one table, or the one of its tables the schema
    proves to own it. When every table there is known not to have it, the enclosing query
    (an outer reference), and finally the written table unless it too is known not to
    have it (then ``UNKNOWN``: no table owns it). Outside every query the column is the
    written table's, as it always was. A query in FROM is not correlated, so the search
    stops at it. Without metadata saying otherwise, a one-table query keeps the column, as
    it always did.
    """
    scope = select
    while scope is not None:
        tables = _direct_tables(scope)
        known = [_known_table_columns(_table_name(table), states) for table in tables]
        if any(columns is None or column.lower() in columns for columns in known):
            if len(tables) == 1:
                return _table_name(tables[0])
            return _sole_table_with_column(tables, column, states)
        if _is_derived_table(scope):
            return "UNKNOWN"
        scope = scope.find_ancestor(exp.Select)
    if select is None:
        return target_table
    columns = _known_table_columns(target_table, states)
    if columns is None or column.lower() in columns:
        return target_table
    return "UNKNOWN"


def _is_derived_table(select: exp.Select) -> bool:
    subquery = select.parent
    return isinstance(subquery, exp.Subquery) and isinstance(
        subquery.parent, (exp.From, exp.Join)
    )


def _sole_table_with_column(
    tables: list[exp.Table], column: str, states: "_StateBuilder | None",
) -> str:
    """The one table known to have ``column`` while every other is known not to, else
    ``UNKNOWN``."""
    owners = []
    for table in tables:
        columns = _known_table_columns(_table_name(table), states)
        if columns is None:
            return "UNKNOWN"
        if column.lower() in columns:
            owners.append(_table_name(table))
    return owners[0] if len(owners) == 1 else "UNKNOWN"


def _known_table_columns(table: str, states: "_StateBuilder | None") -> set[str] | None:
    if states is None or not table:
        return None
    state = states.current_by_table.get(table)
    if state is not None and state.columns_known:
        return {name.lower() for name in state.value_sources}
    columns = states.schema_provider.get_columns(table)
    return {name.lower() for name in columns} if columns is not None else None


_ROW_CONDITION_UNRESOLVED = "row_condition_source_unresolved"


def _row_condition_gap(statement_id: str, table: str, columns: list[str]) -> dict:
    return {
        "gap_type": _ROW_CONDITION_UNRESOLVED,
        "statement_id": statement_id,
        "target_table": table,
        "column": columns[0] if len(columns) == 1 else None,
        "columns": list(columns),
        "root_impact": True,
        "needed_fact": "which source table owns an unqualified predicate column",
    }


def _merge_condition_expressions(
    tree: exp.Merge,
) -> "list[tuple[exp.Expression | None, bool]]":
    """Each MERGE condition paired with whether its clause can see the source relation.

    A NOT MATCHED BY SOURCE clause is evaluated on target rows that no source row
    matched, so Spark resolves its condition against the target alone. Reading such a
    condition through the USING scope publishes a physical field the branch cannot
    reference -- the same fabricated edge this function's docstring already records for
    a different shape.
    """
    expressions: "list[tuple[exp.Expression | None, bool]]" = [(tree.args.get("on"), False)]
    whens = tree.args.get("whens")
    if whens is not None:
        expressions.extend(
            (
                when.args.get("condition"),
                not bool(when.args.get("matched")) and bool(when.args.get("source")),
            )
            for when in getattr(whens, "expressions", [])
        )
    return expressions


def _merge_condition_sources(
    tree: exp.Merge,
    *,
    target_table: str,
    result: ScopeLineageResult,
    statement_id: str,
    gaps: list[dict],
    states: "_StateBuilder | None" = None,
    unresolved: list[str] | None = None,
) -> list[dict]:
    """Row-membership sources for a MERGE, resolved through Core's scope facts.

    ``row_membership_sources`` claims a physical field decided whether a target row
    exists, so every entry has to be one. Deriving the USING alias's table from the raw
    AST cannot do that: a CTE-backed USING published the CTE name, a UNION published the
    literal string ``UNKNOWN``, and a condition naming a column the USING relation does
    not expose published that column anyway — all as if they were proven physical fields
    (MERGE-CTE-002). Core has already resolved the USING scope; trace through it, and
    where the trace cannot finish, emit a fact gap instead of a name.
    """
    target = tree.this
    target_alias = (
        (target.alias_or_name or target.name).lower()
        if isinstance(target, exp.Table)
        else ""
    )
    using = tree.args.get("using")
    using_alias = (
        (using.alias_or_name or "source").lower()
        if isinstance(using, exp.Expression)
        else ""
    )

    sources: list[dict] = []
    for expression, by_source in _merge_condition_expressions(tree):
        if expression is None:
            continue
        for column in expression.find_all(exp.Column):
            if column.find_ancestor(exp.Select) is not None:
                # A column inside a nested query belongs to that query's own sources,
                # not to either MERGE alias.
                sources.extend(_named_sources(_expression_field_sources(
                    column,
                    target_table=target_table,
                    target_alias=target.alias if isinstance(target, exp.Table) else None,
                    states=states,
                    unresolved=unresolved,
                )))
                continue
            qualifier = column.table.lower()
            if not qualifier or qualifier == target_alias:
                sources.append({"table": target_table, "column": column.name})
                continue
            if qualifier != using_alias or by_source:
                # ``by_source``: the qualifier names the USING relation, but this clause
                # cannot see it, so the reference resolves to nothing in Spark. A gap is
                # the honest answer; a source field would be a claim we know is false.
                gaps.append(
                    _merge_condition_gap(statement_id, column.table, column.name)
                )
                continue
            physical_fields, generated, incomplete_reasons, rowset = (
                _merge_condition_physical_fields(result, column.name, states)
            )
            if _closed_without_physical(
                physical_fields, generated, incomplete_reasons, rowset
            ):
                continue
            if incomplete_reasons or not physical_fields:
                gaps.append(
                    _merge_condition_gap(statement_id, column.table, column.name)
                )
                continue
            sources.extend(physical_fields)
    return _dedupe_dicts(sources)


def _merge_condition_physical_fields(
    result: ScopeLineageResult,
    column_name: str,
    states: _StateBuilder | None = None,
) -> tuple[list[dict], list[dict], list[str], list[dict]]:
    """The USING relation's fields behind one MERGE condition column.

    Stamped like ``_row_condition_fields`` does: a USING relation that is a temp view
    otherwise reached ``row_membership_sources`` as a bare ``{table, column}`` that no
    fold could recognise, and the view's name outlived the view (X3).
    """
    if not result.merge_using_scope_id:
        return [], [], ["merge_using_scope_missing"], []
    fields, generated, incomplete_reasons, rowset = _scope_column_roots(
        result, result.merge_using_scope_id, column_name
    )
    return (
        [
            {
                "table": field["table"],
                "column": field["column"],
                **_source_state(states, field["table"]),
            }
            for field in fields
        ],
        generated,
        incomplete_reasons,
        rowset,
    )


def _merge_condition_gap(statement_id: str, source_alias: str, column: str) -> dict:
    return {
        "gap_type": "merge_condition_source_unresolved",
        "statement_id": statement_id,
        "source_alias": source_alias,
        "column": column,
        "root_impact": True,
        "needed_fact": "MERGE condition source scope and physical field",
    }


def _table_name(table: exp.Expression | None) -> str:
    return _qualified_table(table) if isinstance(table, exp.Table) else ""


def _state_id(table: str, ordinal: int) -> str:
    return f"state:{table}:{ordinal:03d}"


def _prior_state_source(state_id: str, table: str, column: str) -> dict:
    return {
        "source_kind": "prior_table_state",
        "state_id": state_id,
        "table": table,
        "column": column,
    }


def _schema_passthrough_gap(statement: dict, table: str) -> dict:
    return {
        "gap_type": "schema_missing_for_state_passthrough",
        "statement_id": statement["statement_id"],
        "target_table": table,
        "root_impact": True,
        "needed_fact": "target table columns",
    }


def _missing_source_tables(
    metadata_coverage: Mapping[str, object],
    statement_lineage: Mapping[str, object],
) -> list[str]:
    """Source tables this run could not describe.

    Restricted to sources on purpose: a target with no schema entry is an ordinary shape,
    since target DDL is supplied through its own input, and it is never why a source-side
    reference failed to resolve.
    """
    missing = {str(table) for table in metadata_coverage.get("missing_tables") or []}
    if not missing:
        return []
    sources: set[str] = set()
    for lineage in statement_lineage.values():
        if isinstance(lineage, dict):
            sources.update(str(table) for table in lineage.get("source_tables") or [])
    return sorted(missing & sources)


def _analysis_blocking_reasons(
    syntax_status: str,
    unsupported_data_changes: int,
    unsupported_statements: int,
    gaps: list[dict],
    statements: list[dict],
    missing_source_tables: list[str] | None = None,
    *,
    input_incomplete: bool = False,
) -> list[str]:
    """Name the causes, and put a cause ahead of the symptom it explains.

    A reader takes the first reason as the headline. Gaps produced because a referenced
    table's columns were never supplied were headlined ``lineage_fact_gap``, which reads as
    a statement about the SQL — so the cause is listed first when it applies
    (METADATA-003).
    """
    reasons: list[str] = []
    if syntax_status != "strict_ok":
        reasons.append("syntax_recovered")
    if unsupported_data_changes:
        reasons.append("unsupported_data_change")
    if unsupported_statements:
        reasons.append("unsupported_statement")
    if input_incomplete:
        # The cause of its own gap, so it heads the list like metadata_incomplete.
        reasons.append("input_incomplete")
    if gaps:
        # Only alongside gaps: incomplete metadata with nothing unresolved blocks nothing,
        # and the warning already records it.
        if missing_source_tables:
            reasons.append("metadata_incomplete")
        reasons.append("lineage_fact_gap")
    if any(item["model_status"] == "failed" for item in statements):
        reasons.append("statement_failed")
    return reasons


def _unbound_table_parameter_gaps(statement_lineage: Mapping[str, object]) -> list[dict]:
    """One gap per statement and table whose name holds an unbound run parameter."""
    gaps = []
    for statement_id, lineage in statement_lineage.items():
        if not isinstance(lineage, Mapping):
            continue
        tables = [lineage.get("target_table") or "", *(lineage.get("source_tables") or [])]
        for table in dict.fromkeys(tables):
            parameters = unbound_table_parameters(str(table))
            if parameters:
                gaps.append({
                    "gap_type": "table_name_parameter_unbound",
                    "statement_id": statement_id,
                    "table": table,
                    "parameters": parameters,
                    "root_impact": True,
                    "needed_fact": "value of each run parameter in the table name",
                })
    return gaps


def _statement_fact_gaps(
    statement_lineage: Mapping[str, object],
    task_level_gaps: list[dict] | None = None,
) -> list[dict]:
    # The statement contract now records its own projection_wildcard_unexpanded gap
    # (STARGAP-001), and this task already emitted one per statement for the same
    # condition — lifting the nested copy would report one stuck star twice. Only that
    # type is deduplicated: two gaps of another type in one statement can be two facts.
    already_starred = {
        gap.get("statement_id")
        for gap in (task_level_gaps or [])
        if gap.get("gap_type") == "projection_wildcard_unexpanded"
    }
    result: list[dict] = []
    for statement_id, lineage in statement_lineage.items():
        if not isinstance(lineage, dict):
            continue
        diagnostics = lineage.get("diagnostics") or {}
        for gap in diagnostics.get("lineage_fact_gaps") or []:
            if not isinstance(gap, dict):
                continue
            if (
                gap.get("gap_type") == "projection_wildcard_unexpanded"
                and statement_id in already_starred
            ):
                continue
            result.append({"statement_id": statement_id, **dict(gap)})
    return result


def _metadata_coverage(
    states: _StateBuilder,
    statement_lineage: dict[str, object],
    statements: list[dict],
    schema,
    script_local: dict[str, list[str]] | None = None,
) -> dict:
    """Which referenced tables the analysis could describe, and which it could not.

    A table the script creates counts as covered rather than missing. Its columns are
    proved by the statement that built it, and it exists nowhere else — listing it as
    missing metadata asks the operator to supply a schema for a table the warehouse
    does not have.
    """
    referenced: set[str] = set(states.current_by_table)
    for lineage in statement_lineage.values():
        referenced.update(lineage.get("source_tables") or [])
        target = lineage.get("target_table")
        if target:
            referenced.add(target)
    for statement in statements:
        effect = statement.get("effect") or {}
        rowset = effect.get("rowset_effect") or {}
        for source in rowset.get("membership_sources") or []:
            table = source.get("table")
            if table and table != "UNKNOWN":
                referenced.add(table)
    script_local = script_local or {}
    covered = sorted(
        table
        for table in referenced
        if states.schema_provider.get_columns(table) is not None
        or table in script_local
    )
    # A name with an unbound run parameter is no table yet: asking for its schema would
    # send the operator after a database named like the parameter.
    unbound = sorted(table for table in set(referenced) - set(covered) if unbound_table_parameters(table))
    missing = sorted(set(referenced) - set(covered) - set(unbound))
    return {
        "referenced_table_count": len(referenced),
        "covered_table_count": len(covered),
        "missing_table_count": len(missing),
        "covered_tables": covered,
        "missing_tables": missing,
        # Only when present, so a task without one keeps its bytes.
        **({"unbound_parameter_tables": unbound} if unbound else {}),
        "schema_source_count": getattr(schema, "metadata_source_count", 0)
        if schema is not None
        else 0,
        "metadata_conflicts": [
            dict(item)
            # A conflict about a table this task never reads is noise, so table-scoped ones are
            # filtered to the referenced set. A *file-level* rejection carries no table -- it is
            # recorded precisely because the file could not be read far enough to name one -- and
            # filtering on an empty table dropped every one of them, so a rejected metadata file
            # was recorded and then never shown (META-ISOLATION-001).
            for item in getattr(schema, "metadata_conflicts", [])
            if not item.get("table") or item.get("table") in referenced
        ],
    }


def _dedupe_dicts(items: Iterable[dict]) -> list[dict]:
    return dedupe_sources(items)
