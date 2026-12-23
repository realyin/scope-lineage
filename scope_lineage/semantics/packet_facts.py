"""What one statement of the semantic profile contributes to a packet.

The semantic profile (``describe``'s builder) is the source of every lineage fact here:
a field's physical sources and derivation steps, the statement's rules, its grain and
keys, its inputs and how each is read. This module only re-shapes those facts per target
column and per input table; it derives nothing the profile has not already settled,
except the two time readings check 9 needs (how each input's partitions are read, and
which filters touch a business date).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from ..render.semantic_text import (
    NULLABLE_LEFT_JOIN_TYPES,
    aggregate_functions,
    describe_merge_when,
)
from .names import (
    _COMMENT_OR_STRING,
    bare_column,
    bare_table,
    normalize_sql,
    strip_leading_keyword,
)
from .packet_meaning import (
    PASS_THROUGH_STEPS,
    case_outputs,
    code_expression,
    join_facts,
    literal_outputs,
    union_segments,
)

# A MERGE WHEN condition (`merge_when`, decision 2.2) keeps its own kind: it selects the
# branch a row takes and is not a record range of the table, which `filter` rows are.
_RULE_KINDS = {"filter": "filter", "having": "filter", "join_condition": "join",
               "case_branch": "case", "merge_when": "merge_when"}
# Stage actions that say how rows are merged or de-duplicated; the profile's rules only
# hold predicates, joins and CASE branches.
_STAGE_RULE_ACTIONS = {"window": "dedup", "distinct": "dedup", "union": "union"}

# A warehouse's naming convention for what one partition of a table holds is the
# warehouse's, not the package's: it comes from the caller (`semantic packet
# --domain-profile`, `table_name_convention`) as `{"full": (suffix, ...), "incremental":
# (...)}`. Without one no name means anything and every input is `unknown`. With one it
# is still a convention, not a fact: published as `name_convention` so a reader sees
# what the check assumed.
NameConvention = Mapping[str, Sequence[str]]
_DATE_NAME = re.compile(r"(^|_)(date|dt|day|time|ts|month)$")
_DATE_TYPE = re.compile(r"^(date|timestamp|datetime)")
_DATE_COMMENT = re.compile(r"(date|time|日期|时间)", re.IGNORECASE)


def column_producer(task: str, statement: dict, field: dict) -> dict:
    """How one statement writes one target column.

    Besides the profile's own facts it carries, each only when there is some: the name the
    SQL gave a value a positional write filed under another column (``sql_alias``), the
    physical keys that choose the row of a constant row set it reads (``lookup_keys``),
    the author's comments on the value (``sql_comments``), and for a column whose last
    step is DIRECT, what its chain computes on the way (``computed_by``).
    """
    sources = []
    for source in field.get("sources") or []:
        reference = bare_column(f"{source.get('table')}.{source.get('column')}")
        if reference not in sources:
            sources.append(reference)
    producer = {
        "task": task,
        "statement_id": statement.get("statement_id"),
        "transform": field.get("transform"),
        "role": field.get("structural_role"),
        "expression": field.get("expression"),
        "sources": sources,
        "steps": [text for text in map(step_text, field.get("derivation") or []) if text],
        "case_outputs": case_outputs(code_expression(field)),
    }
    computed = computed_by(field) if str(field.get("transform")) == "DIRECT" else []
    derivation = field.get("derivation") or []
    literals, constant_only = literal_outputs(field)
    extra = {
        "computed_by": computed,
        "sql_alias": field.get("sql_alias"),
        "lookup_keys": list(dict.fromkeys(bare_column(key) for key in field.get("lookup_keys") or [])),
        "sql_comments": [str(text) for text in field.get("sql_comments") or []],
        "literal_outputs": literals,
        "constant_only": constant_only,
        "union_segments": _segments_over_steps(derivation),
        _LABEL: field.get("column_label"),
    }
    producer.update({key: value for key, value in extra.items() if value})
    return producer


def _segments_over_steps(derivation: list[dict]) -> list[dict]:
    """:func:`union_segments` with ranges over the producer's ``steps``, which leave out a
    step with no words: 4.1 cuts ``steps`` by branch with them (packet_markdown)."""
    kept = [0]
    for step in derivation:
        kept.append(kept[-1] + (1 if step_text(step) else 0))

    def over_steps(segment: dict) -> dict:
        moved = dict(segment, **{"from": kept[segment["from"]], "to": kept[segment["to"]]})
        if "segments" in segment:
            moved["segments"] = [over_steps(part) for part in segment["segments"]]
        return moved

    return [over_steps(segment) for segment in union_segments(derivation)]


# The profile's name for a field, kept only while MERGE branches are folded.
_LABEL = "_label"


def step_text(step: dict) -> str | None:
    """A derivation step as words; its expression when no words fit; ``None`` when neither.

    The profile leaves ``text`` empty for an expression its vocabulary cannot word (a
    UDF, ``MD5(...)``); the expression itself is then the fact, as ``describe`` shows it.
    """
    if step.get("text"):
        return str(step["text"])
    return f"表达式 {step['expression']}" if step.get("expression") else None


def computed_by(field: dict) -> list[str]:
    """The kinds of computation a field's chain makes, in order, pass-throughs left out.

    The contract's ``transform`` is the last step's: a column that is a SUM two scopes
    down and then projected is DIRECT. An aggregate names its functions.
    """
    kinds: list[str] = []
    for step in field.get("derivation") or []:
        kind = str(step.get("step_type") or "")
        if not kind or kind in PASS_THROUGH_STEPS:
            continue
        if kind == "aggregate":
            names = sorted(aggregate_functions(step.get("expression")))
            kind = f"aggregate({','.join(names)})" if names else kind
        if kind not in kinds:
            kinds.append(kind)
    return kinds


def fold_branches(producers: list[dict]) -> list[dict]:
    """One producer for MERGE branches of one statement that write the same thing.

    A MERGE's UPDATE SET and INSERT branches each write the column; when everything but
    the spelling of the expression (identifier quotes, whitespace, case) is the same,
    they are one fact, and ``branches`` lists the profile's names of the branches folded.
    Branches writing different values (``coalesce(target.c, source.c)`` against
    ``source.c``) stay two producers.
    """
    folded: list[dict] = []
    for producer in producers:
        same = next((kept for kept in folded if _same_content(kept, producer)), None)
        if same is None:
            folded.append(producer)
            continue
        same.setdefault("_folded", [same.get(_LABEL)]).append(producer.get(_LABEL))
    for producer in folded:
        labels = [str(label) for label in producer.pop("_folded", []) if label]
        producer.pop(_LABEL, None)
        if len(labels) > 1:
            producer["branches"] = labels
    return folded


def _same_content(left: dict, right: dict) -> bool:
    ignored = {"expression", _LABEL, "_folded"}
    return (
        {key: value for key, value in left.items() if key not in ignored}
        == {key: value for key, value in right.items() if key not in ignored}
        and _spelling(left.get("expression")) == _spelling(right.get("expression"))
    )


def _spelling(expression) -> str:
    """Quotes and whitespace out, lower case: qualifiers stay, so ``t.c`` is not ``s.c``."""
    return re.sub(r"\s+", "", str(expression or "").replace("`", "")).lower()


def statement_rules(task: str, statement: dict) -> list[dict]:
    """The statement's filters, joins and CASE branches, then its dedup, window and union steps.

    Every rule row a packet has is made here, before the rules are numbered (README 裁决
    12): the notes that name a rule by its number come after. A window in a stage that
    does not dedup -- a ranking nobody filters to ``= 1``, a LEAD -- is a ``window`` row
    (C-P4): the profile's text says what it computes and that nothing keeps one row.
    """
    rules = [_profile_rule(task, statement, rule) for rule in statement.get("rules") or []]
    for stage in statement.get("stages") or []:
        for action in stage.get("actions") or []:
            kind = _STAGE_RULE_ACTIONS.get(str(action.get("type")))
            if kind == "dedup" and action.get("type") == "window" and stage.get("role") != "dedup":
                kind = WINDOW
            if kind:
                rules.append(_stage_rule(task, statement, stage, action, kind))
    return rules


def _profile_rule(task: str, statement: dict, rule: dict) -> dict:
    entry = {
        "kind": _RULE_KINDS.get(str(rule.get("kind")), str(rule.get("kind"))),
        "task": task,
        "statement_id": statement.get("statement_id"),
        "scope": rule.get("scope_id"),
        "expression": rule.get("expression"),
        "partition_filter": bool(rule.get("is_partition_filter")),
        "partition_basis": "lineage",
        "tables": _tables_of(rule.get("fields")),
        "columns": _columns_of(rule.get("fields")),
    }
    written_as: dict[str, list[str]] = {}
    for item in rule.get("scope_fields") or []:
        for reference in _columns_of(item.get("renamed_from")):
            names = written_as.setdefault(reference, [])
            if str(item.get("column")) not in names:
                names.append(str(item.get("column")))
    if written_as:
        entry[WRITTEN_AS] = written_as
    if entry["kind"] == "filter" and _on_no_table(rule):
        entry[ON_NO_TABLE] = True
    if rule.get("after_row_selection_fields"):
        # review-v2 I1: what the condition reads of a table through a row-selecting
        # layer; `tables` stays empty, for the condition is not that table's filter.
        entry["columns_after_row_selection"] = _columns_of(rule["after_row_selection_fields"])
    if rule.get("join_type"):
        entry["join_type"] = rule["join_type"]
    if rule.get("outer_branches"):
        # `decided_by` names profile rules until the packet numbers them.
        entry["outer_branches"] = dict(rule["outer_branches"])
    if entry["kind"] == "merge_when":
        entry["text"] = describe_merge_when(
            rule.get("clause"), rule.get("action"), rule.get("expression"))
    if rule.get("consumed") is False:
        entry["consumed"] = False
    if rule.get("sql_comments"):
        entry["sql_comments"] = [str(text) for text in rule["sql_comments"]]
    if rule.get("commented_out_sql"):
        # C-P2: SQL switched off beside the condition -- kept, and said to have no effect.
        entry["commented_out_sql"] = [str(text) for text in rule["commented_out_sql"]]
    # Read by the findings and the MERGE block, which name a profile rule or logic block;
    # dropped before the packet is written.
    entry[PROFILE_RULE] = rule.get("rule_id")
    entry[LOGIC_BLOCK] = rule.get("evidence")
    if entry["kind"] == "join":
        entry.update(join_facts(statement, rule))
        # The ON's other conjuncts, read by `mark_partition_filters` and dropped before
        # the packet is written: they are the profile's to publish, not the packet's.
        entry[EXTRA_CONDITIONS] = [str(text) for text in rule.get("extra_conditions") or []]
        if not entry["tables"]:
            # A transitional fallback: an ON whose only equality has more than one column
            # on a side (`IF(COALESCE(a.x, '') = '', a.y, a.x) = d.k`) has no key pair in
            # the lineage, so the rule's `fields` are empty. Name the tables its
            # conditions touch and the right side; once the lineage pairs such an
            # equality, `fields` answers and this never runs.
            entry["tables"] = sorted(
                set(_tables_of(rule.get("extra_condition_fields"))) | set(entry["right_tables"])
            )
    return entry


def is_filter(rule: Mapping) -> bool:
    """Whether a profile rule is a WHERE / HAVING conjunct."""
    return _RULE_KINDS.get(str(rule.get("kind"))) == "filter"


def _on_no_table(rule: Mapping) -> bool:
    """Whether a profile filter conjunct is shown to be on no table: it names no column at
    all (`1 = 1`, `'${flag}' = '1'`); every column it names is one the lineage resolves to
    generated values alone, a subquery's or CTE's `'20260101' AS dt` (the profile's
    ``scope_fields[].generated``, h7-cteconst); or it names
    one column, of a subquery or CTE, that the lineage reads above a ranking / LIMIT layer
    (`after_row_selection_fields` is only ever written for such a reference, so with one
    reference it is that one).

    Anything else keeps the lineage's flag: a column the lineage could not trace (a
    UNION's or a ``SELECT *``'s output, an unqualified name two tables have), and a
    conjunct with several references, which the lineage does not say one by one.
    """
    if rule.get("fields"):
        return False
    items = rule.get("scope_fields") or []
    scoped = {(str(item.get("scope")), str(item.get("column"))) for item in items}
    if not scoped or all(item.get("generated") for item in items):
        return True
    return len(scoped) == 1 and bool(rule.get("after_row_selection_fields"))


def _stage_rule(task: str, statement: dict, stage: dict, action: dict, kind: str) -> dict:
    return {
        "kind": kind,
        "task": task,
        "statement_id": statement.get("statement_id"),
        "scope": stage.get("scope_id"),
        "expression": action.get("expression"),
        "partition_filter": False,
        "partition_basis": "lineage",
        "tables": _tables_of(action.get("fields")) or sorted(
            bare_table(table) for table in stage.get("upstream_physical_tables") or []
        ),
        "text": action.get("text"),
        # The action's logic block, which a finding's evidence may name (A-M4), and its
        # intent, which tells a ranking nobody filters; both dropped before writing.
        LOGIC_BLOCK: action.get("evidence"),
        INTENT: action.get("intent"),
    }


def _tables_of(fields) -> list[str]:
    return sorted({bare_table(item.get("table")) for item in fields or [] if item.get("table")})


def _columns_of(fields) -> list[str]:
    columns = []
    for item in fields or []:
        reference = bare_column(f"{item.get('table')}.{item.get('column')}")
        if item.get("table") and reference not in columns:
            columns.append(reference)
    return columns


def statement_keys(task: str, statement: dict, grain_columns=()) -> dict:
    """The statement's grain and keys, and whether the profile proves them.

    ``proven`` is false on a MERGE whatever its confidence: the profile proves the batch
    the MERGE writes, while a reader of this row asks about the table (A-M1).

    ``grain_keys`` are the logical keys' names, columns of the scope that decides the
    grain. ``grain_columns`` (round 3 M1) is the profile's ``grain_key_columns``, the
    target column each key lands on (``[{logical, column?, via, pinned?}]``); it is kept
    only when some key does not land on a column of its own name, so a missing key means
    every grain key is its target column.
    """
    shape = statement.get("output_shape") or {}
    grain = shape.get("grain") or {}
    confidence = shape.get("key_confidence")
    names = [str(key.get("name")) for key in grain.get("keys") or []]
    columns = [dict(item) for item in grain_columns]
    differs = len(columns) == len(names) and any(
        item.get("column") != name for item, name in zip(columns, names))
    return {
        "task": task,
        "statement_id": statement.get("statement_id"),
        "shape": shape.get("shape"),
        "grain_basis": grain.get("basis"),
        "grain_keys": names,
        **({"grain_columns": columns} if differs else {}),
        "candidate_keys": list(shape.get("candidate_keys") or []),
        "key_confidence": confidence,
        "proven": confidence == "proven" and not shape.get("merge"),
    }


MERGE_ROW_VALUES = "merge_row_values"
# The profile's mode for a write with no PARTITION clause into a partitioned target.
NO_CLAUSE = "no_clause"
_CLAUSE_FREE_WRITES = frozenset({"INSERT", "INSERT_OVERWRITE"})


def statement_partition(task: str, statement: dict, table_partitions=()) -> dict:
    """How the statement writes partitions: its PARTITION clause, or a MERGE's rows (A-M6),
    or an INSERT with no clause (``no_clause``).

    A MERGE has no PARTITION clause, so the lineage names no partition column for it; each
    written row lands in the partition its own values name. ``table_partitions`` are the
    target table's partition columns the metadata states; a MERGE then writes them as
    ``merge_row_values``, with the constants its INSERT writes into them.

    An INSERT with no clause into a partitioned target writes every partition column
    dynamically from its own place in the SELECT. The profile reads it as ``no_clause``
    once the fields were bound to the target (``binding`` says how: by position or by the
    INSERT's column list), so each partition column is the field of its name. Not bound,
    the fields keep the SELECT's own aliases and no value can be told: every partition
    column is listed in ``unbound_columns``.
    """
    partition = (statement.get("task") or {}).get("partition") or {}
    spec = partition.get("spec") or {}
    entry = {
        "task": task,
        "statement_id": statement.get("statement_id"),
        "columns": list(partition.get("columns") or []),
        "mode": partition.get("mode"),
        "spec": spec,
    }
    dynamic = [name for name, value in spec.items() if value is None]
    fields = statement.get("fields") or []
    merging = (statement.get("output_shape") or {}).get("merge")
    if entry["mode"] == NO_CLAUSE:
        # The profile read the clause-free write with the metadata's partition columns,
        # after the fields were bound to the target: each is the field of its own name.
        dynamic = list(entry["columns"])
        if partition.get("binding"):
            entry["binding"] = partition["binding"]
    elif (not merging and not entry["columns"] and not entry["mode"] and table_partitions
            and str((statement.get("task") or {}).get("stmt_kind") or "") in _CLAUSE_FREE_WRITES):
        # Clause-free too, but the fields were not bound to the target: a field's name is
        # the SELECT's own alias, so no partition column's value can be told.
        entry["columns"], entry["mode"] = list(table_partitions), NO_CLAUSE
        entry["unbound_columns"] = list(table_partitions)
    if merging and not entry["mode"] and table_partitions:
        entry["columns"], entry["mode"], dynamic = list(table_partitions), MERGE_ROW_VALUES, list(
            table_partitions)
        # The value an inserted row lands with is the INSERT's; an UPDATE keeps the row.
        fields = [field for field in fields if _NOT_MATCHED.search(str(field.get("column_label")))]
    values = _select_values(fields, dynamic)
    if values:
        entry["select_values"] = values
    if entry["mode"] == MERGE_ROW_VALUES:
        entry["merge_columns"] = merge_columns(merging, entry["columns"])
    return entry


_NOT_MATCHED = re.compile(r"merge:not_matched\s")
MERGE_UPDATE_NONE = "none"
MERGE_UPDATE_KEEPS = "keeps"
MERGE_UPDATE_WRITES = "writes"


def merge_columns(merge: dict, columns: list[str]) -> dict[str, dict]:
    """What a MERGE's UPDATE does to each partition column (round 3 M3).

    ``{column: {update, key, pinned?}}``, read off the profile's merge block:

    - ``update`` -- ``none`` when no WHEN clause updates, ``keeps`` when the column is
      among ``insert_only_columns`` or, for a MERGE that only updates, missing from
      ``update_columns`` (an updated row stays in its partition), ``writes`` otherwise
      (an updated row moves when its value changes);
    - ``key`` -- the column is a merge key's target column: ON keeps it equal on every
      matched row;
    - ``pinned`` -- the value every matched WHEN pins the column to
      (``matched_target_pins``): only rows of that partition are updated.
    """
    whens = merge.get("whens") or []
    updates = any(str(when.get("action")) == "update" for when in whens)
    keys = {str(pair.get("target")).lower() for pair in merge.get("merge_keys") or []}
    kept = {str(name).lower() for name in merge.get("insert_only_columns") or []}
    only_updated = merge.get("update_columns")
    written = {str(name).lower() for name in only_updated or []}
    pins = {str(name).lower(): value for name, value in (merge.get("matched_target_pins") or {}).items()}
    found: dict[str, dict] = {}
    for column in columns:
        name = str(column).lower()
        if not updates:
            update = MERGE_UPDATE_NONE
        elif name in kept or (only_updated is not None and name not in written):
            update = MERGE_UPDATE_KEEPS
        else:
            update = MERGE_UPDATE_WRITES
        state: dict = {"update": update, "key": name in keys}
        if name in pins:
            state["pinned"] = pins[name]
        found[str(column)] = state
    return found


def _select_values(fields: list[dict], dynamic: list[str]) -> dict[str, list[str]]:
    """The constants a SELECT writes into each dynamic partition column, when only constants.

    ``PARTITION (dt)`` is dynamic whatever the SELECT feeds it, so the spec has no value;
    when the field the SELECT writes to that column reads no source column and is built
    from constants alone (``'${bizdate}' AS dt``, one per UNION branch), those constants
    are the partition values. A column fed from a source keeps no entry.
    """
    fields = {str(field.get("column")): field for field in fields}
    values: dict[str, list[str]] = {}
    for name in dynamic:
        field = fields.get(str(name)) or {}
        generated = field.get("generated_sources") or []
        if field.get("sources") or not generated or any(
                str(item.get("source_type")) != "CONSTANT" for item in generated):
            continue
        values[str(name)] = list(dict.fromkeys(str(item.get("value")) for item in generated))
    return values


# ------------------------------------------------------------------ partition filters

# Names a warehouse gives its date partition column: read for a table the metadata marks
# partitioned without saying which column is the partition, and as the day column of an
# input whose partition columns include one (:func:`date_partition_columns`).
_PARTITION_NAMES = frozenset({"dt", "ds", "pt", "p_date"})
_CONSTANT = r"('[^']*'|\d+|\$\{[a-z0-9_.\-]+\})"
_COMPARISON = re.compile(rf"^[a-z0-9_]+(=|<=|>=|<|>){_CONSTANT}$")
_BETWEEN = re.compile(rf"^[a-z0-9_]+between{_CONSTANT}and{_CONSTANT}$")


EXTRA_CONDITIONS = "_extra_conditions"
PROFILE_RULE = "_profile_rule"
LOGIC_BLOCK = "_logic_block"
INTENT = "_intent"
# h6-srcrule42: set on a filter conjunct shown to be on no table (:func:`_on_no_table`).
ON_NO_TABLE = "_on_no_table"
# `partition_basis` of such a conjunct.
NO_TABLE = "no_table"
# The column an ON partition read compares; read by `partition_read_columns`, dropped
# before the packet is written.
READ_COLUMN = "_column"
# h7-casecutoff: per input column ``table.column``, the names a filter writes it under
# through a renaming subquery or CTE (the profile's ``scope_fields[].renamed_from``).
WRITTEN_AS = "_written_as"
WINDOW = "window"
_QUALIFIED = re.compile(r"^([a-z_][a-z0-9_]*)\.([a-z0-9_]+)((?:=|<=|>=|<|>|between).*)$")


def mark_partition_filters(rules: list[dict], metadata) -> None:
    """Decide per filter conjunct whether it selects partitions, metadata first.

    The lineage's flag is a name rule over a whole WHERE clause, so ``dt = x AND
    status = 0`` marks neither conjunct. Here each conjunct is judged alone: a filter
    whose columns are all partition columns the metadata states (``isPartition``,
    ``PARTITIONED BY``) is a partition filter; failing that, a comparison with a constant
    on a ``dt``/``ds``/``pt``/``p_date`` column of a table the metadata marks partitioned
    is one; with neither, the lineage's flag stands. A conjunct shown to be on no table
    (:func:`_on_no_table`) is none (``no_table``), recorded only where the lineage's flag
    said it was. ``partition_basis`` says which.

    A JOIN's ON reads partitions too (:func:`_join_partition_reads`); what it reads is
    published on the rule as ``partition_reads``, only when there is some.
    """
    for rule in rules:
        if rule["kind"] == "join":
            reads = _join_partition_reads(rule, metadata)
            if reads:
                rule["partition_reads"] = reads
            continue
        if rule["kind"] != "filter":
            continue
        if rule.get(ON_NO_TABLE):
            # h6-srcrule42: the lineage's flag is a name rule over the whole WHERE, so
            # `1 = 1 AND dt = x`, and `h.dt = x` over `(… LIMIT 10) h`, carried it. Such a
            # conjunct picks no table's partitions; no input's 第 3 节 or
            # `partition_filters` lists it, and 4.2 says what they say. A rule the flag
            # already denied is left as it was.
            if rule["partition_filter"]:
                rule["partition_filter"], rule["partition_basis"] = False, NO_TABLE
            continue
        verdict, basis = judged_partition_filter(rule["columns"], rule["expression"], metadata)
        if verdict is not None:
            rule["partition_filter"], rule["partition_basis"] = verdict, basis


def judged_partition_filter(columns, expression, metadata) -> tuple:
    """``(is a partition filter, basis)`` of one filter conjunct reading ``columns``
    (``db.table.column``); ``(None, "lineage")`` when the metadata does not decide every
    column, and the lineage's flag stands.

    The one judgment the packet makes: :func:`mark_partition_filters` applies it to the
    packet's rules, :func:`profile_partition_verdict` to the profile rules whose findings
    the packet quotes, so 4.2 and a finding never give one condition two answers.
    """
    decided = [partition_column(ref, expression, metadata) for ref in columns or []]
    if not decided or any(verdict is None for verdict, _ in decided):
        return None, "lineage"
    bases = {basis for _, basis in decided}
    return (all(verdict for verdict, _ in decided),
            "metadata" if bases == {"metadata"} else "partition_name")


def profile_partition_verdict(metadata):
    """A profile rule -> the packet's partition verdict for it, or ``None`` to keep the
    lineage's flag (``semantic_profile`` ``partition_verdict``).

    Only a rule the packet judges, a filter (WHERE or HAVING conjunct), gets one, read
    from the same columns the packet's rule lists (``_columns_of``).
    """
    def verdict(rule: Mapping) -> bool | None:
        if _RULE_KINDS.get(str(rule.get("kind"))) != "filter":
            return None
        if _on_no_table(rule):
            return False
        return judged_partition_filter(
            _columns_of(rule.get("fields")), rule.get("expression"), metadata)[0]
    return verdict


def _join_partition_reads(rule: dict, metadata) -> list[dict]:
    """The ON conditions that pick partitions of the JOIN's right table.

    ``LEFT JOIN t c ON a.k = c.k AND c.dt = '…'`` reads one partition of ``t`` as surely
    as a WHERE would: the right rows outside it never match. A condition counts when it
    compares a column of the right side, qualified by the name the ON calls it, with a
    constant; the right side is one physical table; the column is a partition column
    (:func:`partition_column`); and the join does not keep every right row -- a RIGHT or
    FULL OUTER join's ON never removes a right row, so it reads them all.
    """
    table = rule.get("right")
    reads = []
    for expression, column in right_side_comparisons(rule):
        verdict, basis = partition_column(f"{table}.{column}", expression, metadata)
        if verdict:
            reads.append({"table": table, "expression": expression, "basis": basis,
                          READ_COLUMN: column})
    return reads


def right_side_comparisons(rule: dict) -> list[tuple[str, str]]:
    """``(ON condition, column)`` of each comparison of the JOIN's right table with a constant
    that decides which of its rows can match (see :func:`_join_partition_reads`)."""
    if rule.get("join_type") in NULLABLE_LEFT_JOIN_TYPES:
        return []
    table = rule.get("right")
    aliases = {str(name).lower() for name in rule.get("right_aliases") or []}
    if not table or rule.get("right_tables") != [table]:
        return []
    reads = []
    for expression in rule.get(EXTRA_CONDITIONS) or []:
        text = re.sub(r"\s+", "", strip_leading_keyword(expression).lower().replace("`", ""))
        match = _QUALIFIED.match(text)
        if not match or match.group(1) not in aliases:
            continue
        text = f"{match.group(2)}{match.group(3)}"
        if not (_COMPARISON.match(text) or _BETWEEN.match(text)):
            continue
        reads.append((expression, match.group(2)))
    return reads


def drop_private(rules: list[dict]) -> None:
    """Take out what the rules carried for this package only."""
    for rule in rules:
        for key in (EXTRA_CONDITIONS, PROFILE_RULE, LOGIC_BLOCK, INTENT, ON_NO_TABLE, WRITTEN_AS):
            rule.pop(key, None)
        for read in rule.get("partition_reads") or []:
            read.pop(READ_COLUMN, None)


def partition_column(reference: str, expression, metadata) -> tuple:
    """``(is a partition column, basis)``; ``(None, "lineage")`` when nothing says."""
    table, column = reference.rsplit(".", 1)
    meta = metadata(table) or {}
    if meta.get("partition_columns"):
        return column in meta["partition_columns"], "metadata"
    text = normalize_sql(expression)
    if (meta.get("partitioned") and column in _PARTITION_NAMES
            and (_COMPARISON.match(text) or _BETWEEN.match(text))):
        return True, "partition_name"
    return None, "lineage"


# ------------------------------------------------------------------ input time facts


def partition_filter_rules(table: str, rules: list[dict]) -> list[tuple[str, dict]]:
    """``(expression, rule)`` of every condition reading ``table``'s partitions, in rule order.

    A partition filter of its own, then the partition conditions a JOIN's ON puts on its
    right table. ``partition_filters`` is the expressions; ``packet.md`` also names the
    rules, so one condition written in several subqueries is listed once (C-P5).
    """
    return [(expression, rule) for expression, rule, _ in _partition_reads_of(table, rules)]


def _partition_reads_of(table: str, rules: list[dict]):
    """``(expression, rule, columns of table it reads partitions by)`` -- the one walk
    behind :func:`partition_filter_rules` (4.2's ``partition_filters``) and
    :func:`partition_read_columns` (§3's ``partition_filter`` usage), so the two select
    the same conditions by construction (review-v1 I4)."""
    for rule in rules:
        if rule["partition_filter"] and table in rule["tables"]:
            yield rule["expression"], rule, [
                column.rsplit(".", 1)[1] for column in rule.get("columns") or []
                if column.rsplit(".", 1)[0] == table]
    for rule in rules:
        for read in rule.get("partition_reads") or []:
            if read["table"] == table:
                yield read["expression"], rule, [read[READ_COLUMN]] if read.get(READ_COLUMN) else []


def partition_read_columns(table: str, rules: list[dict]) -> set[str]:
    """The columns of ``table`` a condition reads its partitions by (h4-usage).

    Read from the conditions :func:`partition_filter_rules` lists, after
    :func:`mark_partition_filters`: a partition filter's own columns of ``table``, and the
    column an ON's partition read compares. §3 marks these, and only these, with the
    ``partition_filter`` usage, so it says what 4.2 and ``partition_filters`` say -- the
    profile's usage is the lineage's whole-WHERE name rule, which ``dt = x AND st = 0``
    fails and which knows no metadata.
    """
    return {column for _, _, columns in _partition_reads_of(table, rules) for column in columns}


PARTITION_USAGE = "partition_filter"


def judged_statement_rules(task: str, statement: dict, metadata) -> list[dict]:
    """One profile statement's rules (:func:`statement_rules`) with the packet's partition
    judgment (:func:`mark_partition_filters`) applied: what a source table's readers and
    ``tables --schema`` read, so neither judges a partition read a second way."""
    rules = statement_rules(task, statement)
    mark_partition_filters(rules, metadata)
    return rules


def judge_partition_usages(task: str, statement: dict, metadata) -> None:
    """h5-cards: each input's ``used_columns`` with ``partition_filter`` on exactly the
    columns the statement's judged rules read that input's partitions by
    (:func:`partition_read_columns`), as a packet's §3 marks them; every other usage is
    kept. Rewrites ``statement`` in place; a column only a partition read names is added.
    """
    rules = judged_statement_rules(task, statement, metadata)
    for item in statement.get("inputs") or []:
        used = [column for column in item.get("used_columns") or [] if isinstance(column, dict)]
        judged = with_partition_usages(
            {str(column.get("name")): list(column.get("usages") or []) for column in used},
            partition_read_columns(bare_table(item.get("table")), rules),
        )
        by_name = {str(column.get("name")): column for column in used}
        item["used_columns"] = [
            {**(by_name.get(name) or {"name": name}), "usages": usages}
            for name, usages in judged.items()
        ]


def with_partition_usages(used: Mapping[str, list], columns: set[str]) -> dict[str, list]:
    """``used`` (column -> usages) with ``partition_filter`` on exactly ``columns``
    (:func:`partition_read_columns`), placed where the usage order puts it: after
    ``filter``, before the rest. Every other usage is kept as it was."""
    result = {}
    for name in [*used, *sorted(set(columns) - set(used))]:
        usages = [usage for usage in used.get(name) or [] if usage != PARTITION_USAGE]
        if name in columns:
            at = usages.index("filter") + 1 if "filter" in usages else 0
            usages.insert(at, PARTITION_USAGE)
        result[name] = usages
    return result


def input_time_facts(
    table: str, rules: list[dict], columns: list[dict], convention: NameConvention | None = None,
    *, partition_known: bool = True,
) -> dict:
    """How one input's partitions are read, and its non-partition business-date filters.

    ``convention`` is the caller's table-name convention; a table is a ``full`` snapshot
    -- and an equality read of one partition a ``full_snapshot`` -- only by it.
    ``partition_known`` is False when the metadata says nothing about the input's
    partitioning (:func:`partition_known`); see :func:`read_facts`.
    """
    found = read_facts(table, rules, columns, partition_known=partition_known)
    named = _name_convention(table, convention)
    return {
        **found,
        "name_convention": named,
        "full_snapshot": found["partition_read"] == "equality" and named == "full",
    }


def time_columns(declared: list[dict], used: Sequence[str], partition_columns) -> list[dict]:
    """``[{name, type, comment, partition}]`` of one input: its declared columns in order,
    then each column read that the declaration lacks. The column list the time readings
    (:func:`read_facts`) judge a date column by, built one way for the packet and for
    ``domain-profile evidence``."""
    names = [str(column.get("name")) for column in declared]
    every = list(declared) + [{"name": name} for name in used if name not in names]
    partitions = {str(name) for name in partition_columns or ()}
    return [
        {"name": str(column.get("name")), "type": column.get("type"),
         "comment": column.get("comment"), "partition": str(column.get("name")) in partitions}
        for column in every
    ]


def partition_known(meta: dict | None) -> bool:
    """Whether the metadata says anything about a table's partitioning: its partition
    columns, or a partitioned flag either way. False for a table it does not know."""
    meta = meta or {}
    return bool(meta.get("partition_columns")) or meta.get("partitioned") is not None


def read_facts(
    table: str, rules: list[dict], columns: list[dict], *, partition_known: bool = True
) -> dict:
    """How one input's partitions are read (``partition_read``, ``partition_filters``) and
    its non-partition business-date filters (``date_filters``), each with its ``shape``.

    ``rules`` are the statement's rules (:func:`statement_rules`) after
    :func:`mark_partition_filters`; ``columns`` is :func:`time_columns`. Shared by the
    packet's inputs and by ``domain-profile evidence``, so both read a table one way.

    ``partition_known`` False -- the metadata says nothing of the input's partitioning --
    lets a filter that is one column equal to one scheduling parameter be a
    ``parameter_equality`` (:data:`DATE_PARAMETER_EQUALITY`): without metadata nobody can
    say whether it reads a partition, and the parameter's day is the scheduler's.
    """
    partition = [expression for expression, _rule in partition_filter_rules(table, rules)]
    by_name = {column["name"]: column for column in columns}
    dated = [
        {"column": name, "expression": rule["expression"], "statement_id": rule["statement_id"]}
        for rule in rules
        if rule["kind"] == "filter" and not rule["partition_filter"] and table in rule["tables"]
        for name in _filter_columns(rule, table)
        if _is_date_column(by_name.get(name) or {"name": name})
        # A condition on a partition column reads partitions -- inside an IN subquery or an
        # OR the partition rule cannot split it off, but it is no business-date filter.
        and not (by_name.get(name) or {}).get("partition")
        and _compared_with_a_value(
            rule["expression"], name, (rule.get(WRITTEN_AS) or {}).get(f"{table}.{name}"))
    ]
    days = date_partition_columns(columns)
    _mark_date_shapes(dated, _batch_values(partition, days), parameter_equality=not partition_known)
    return {
        "partition_read": _partition_read(partition, days),
        "partition_filters": partition,
        "date_filters": dated,
    }


_PREDICATES = (exp.EQ, exp.NEQ, exp.NullSafeEQ, exp.LT, exp.LTE, exp.GT, exp.GTE,
               exp.Between, exp.In, exp.Like, exp.ILike, exp.RegexpLike, exp.Is)


def _compared_with_a_value(expression, column: str, written_as=None) -> bool:
    """Whether the condition holds ``column`` against a value: a literal, a run parameter,
    the current date, a day computed from those, or a subquery -- not against another
    column. ``a.start_dt = b.end_dt``, ``a.finish_dt > a.start_dt`` or two row hashes
    compared select no rows by a date and are no date filter on ``column``.

    Each place the column is written counts by the predicate around it: compared there with
    an operand that reads no column outside a subquery, or under no comparison at all
    (``IS NULL``, a bare flag), it is held against a value. A condition that does not
    parse keeps its date filter.

    ``written_as`` are the names the condition writes ``column`` under through a renaming
    subquery or CTE (h7-casecutoff): those places are judged as the column's own. Before,
    a renamed column was judged by the whole condition, so ``CASE WHEN t.code IN (…) THEN
    t.d < c.d …`` took ``code``'s comparison with a list for the renamed date's.
    """
    tree = _condition(expression)
    if tree is None:
        return True
    wanted = {str(column).lower(), *(str(name).lower() for name in written_as or [])}
    written = [node for node in tree.find_all(exp.Column) if node.name.lower() in wanted]
    # Read through a renaming subquery the profile does not name (an older profile), the
    # column is written under another name: the condition as a whole is judged then.
    return any(_held_against_a_value(node) for node in written or tree.find_all(exp.Column))


def _held_against_a_value(node: exp.Column) -> bool:
    """The predicate around one written column compares it with a value, or with nothing."""
    child, parent = node, node.parent
    while parent is not None and not isinstance(parent, _PREDICATES):
        child, parent = parent, parent.parent
    if parent is None or isinstance(parent, exp.Is):
        return True
    operands = [item for value in parent.args.values()
                for item in (value if isinstance(value, list) else [value])
                if isinstance(item, exp.Expression) and item is not child]
    # BETWEEN holds it against two bounds; one bound that is a value is enough.
    if isinstance(parent, exp.Between) and child is parent.this:
        return not all(_reads_a_column(item) for item in operands)
    return not any(_reads_a_column(item) for item in operands)


def _reads_a_column(node: exp.Expression) -> bool:
    """A column of the row the condition filters: one outside any subquery in ``node``."""
    return any(column.find_ancestor(exp.Select, exp.Subquery) is None
               for column in node.find_all(exp.Column))


# The shapes a business-date filter takes. Only a window -- a day-level comparison with the
# batch: the input's partition value, a run parameter, the current date -- selects a
# batch's rows by date; an as-of pair keeps the rows valid on one day, an upper bound alone
# keeps all history up to a day, a NULL check looks at no date at all, a cutoff bounds by
# a fixed literal (history from a year on), a period takes the batch's year, quarter or
# month (this year against last). A parameter equality -- one column equal to one
# scheduling parameter, on an input whose partitioning the metadata does not state --
# takes the one slice the parameter names; whether that is a partition, and which day the
# parameter is, the tool does not know.
DATE_WINDOW = "window"
DATE_PARAMETER_EQUALITY = "parameter_equality"
DATE_CUTOFF = "cutoff"
DATE_PERIOD = "period"
DATE_SNAPSHOT_PICK = "snapshot_pick"
_FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "<>": "<>"}
_SIDE = r"(?P<side>.+?)"
_OPERATOR = r"(?P<op><=|>=|<>|=|<|>)"
_BOUND = re.compile(rf"^{_SIDE}{_OPERATOR}(?P<constant>{_CONSTANT})$")
_BOUND_FLIPPED = re.compile(rf"^(?P<constant>{_CONSTANT}){_OPERATOR}{_SIDE}$")
_NULL_CHECK = re.compile(r"is(not)?null$")
_UPPER, _LOWER = ("<", "<="), (">", ">=")


_PARAMETER = r"('\$\{\w+\}'|\"\$\{\w+\}\"|\$\{\w+\})"
_COLUMN = r"[a-z_][a-z0-9_]*"
_PARAMETER_EQUALITY = re.compile(rf"^(?:{_COLUMN}={_PARAMETER}|{_PARAMETER}={_COLUMN})$")


def _equals_a_parameter(expression) -> bool:
    """``col = '${p}'``, quoted or not, either side: the whole condition, nothing computed."""
    return bool(_PARAMETER_EQUALITY.match(normalize_sql(expression)))


def _mark_date_shapes(
    dated: list[dict], batch: frozenset = frozenset(), *, parameter_equality: bool = False
) -> None:
    """Give each date filter its ``shape``.

    ``X <= C`` (or ``<``) with ``Y > C`` (or ``>=``) on another column, in the same
    statement, with the same constant, is an as-of pair: both are ``as_of``. An upper bound
    left alone is ``upper_bound``; ``IS [NOT] NULL`` is ``null_check``. Anything else --
    ``=``, ``>=``, ``>``, BETWEEN, a shape not recognised -- is a ``window`` when it compares
    with the batch (``batch``: the input's partition values) at day level, a ``period``
    when it takes the batch's year, quarter or month, and a ``cutoff`` when it names no
    batch at all.
    """
    bounds = [_bound(item["expression"]) for item in dated]
    for item, bound in zip(dated, bounds):
        if parameter_equality and _equals_a_parameter(item["expression"]):
            item["shape"] = DATE_PARAMETER_EQUALITY
            continue
        if bound is None:
            null = _NULL_CHECK.search(normalize_sql(item["expression"]))
            item["shape"] = "null_check" if null else _selecting_shape(item["expression"], batch)
            continue
        side, operator, constant = bound
        upper = operator in _UPPER
        if upper or operator in _LOWER:
            wanted = _LOWER if upper else _UPPER
            paired = any(
                other is not None and other[1] in wanted and other[2] == constant
                and other[0] != side and peer["statement_id"] == item["statement_id"]
                for peer, other in zip(dated, bounds)
            )
            if paired:
                item["shape"] = "as_of"
                continue
        item["shape"] = "upper_bound" if upper else _selecting_shape(item["expression"], batch)


_RUN_DATE = re.compile(r"\$\{|current_date|current_timestamp|\bnow\(|sysdate|unix_timestamp\(")
_PERIOD = re.compile(
    r"(substr(ing)?\(.*?,\d+,[1-7]\))|\b(year|quarter|month|weekofyear)\(|"
    r"trunc\(.*,'(mm|mon|month|yy|yyyy|year|q|quarter)'\)|"
    r"date_format\(.*,'(yyyy|yyyymm|yyyy-mm|mm|q)'\)|date_trunc\('(month|year|quarter)'"
)
_LITERALS = re.compile(r"'([^']*)'")


def _batch_values(partition: list[str], days: frozenset = _PARTITION_NAMES) -> frozenset:
    """The batch values (literals and run parameters, not computed days) an input's
    partition conditions fix on its day columns (:func:`date_partition_columns`), as
    digits (``20261018``)."""
    values = set()
    for text in partition:
        if set(partition_values_by_column([text]) or ()) <= days:
            values |= {re.sub(r"\D", "", value.strip("'")) for value in partition_values(text) or []}
    return frozenset(value for value in values if len(value) >= 8)


def _selecting_shape(expression: str, batch: frozenset) -> str:
    """``window``, ``period``, ``snapshot_pick`` or ``cutoff`` of a filter that selects by date."""
    if _picks_a_computed_day(expression):
        return DATE_SNAPSHOT_PICK
    text = normalize_sql(expression)
    digits = [re.sub(r"\D", "", literal) for literal in _LITERALS.findall(text)]
    names_day = bool(_RUN_DATE.search(text)) or any(value in batch for value in digits)
    names_period = any(
        len(value) in (4, 6) and any(day.startswith(value) for day in batch) for value in digits
    )
    if names_day:
        return DATE_PERIOD if _PERIOD.search(text) else DATE_WINDOW
    return DATE_PERIOD if names_period else DATE_CUTOFF


def _picks_a_computed_day(expression: str) -> bool:
    """``col = <CASE ...>`` or ``col = (SELECT ...)``: one day a rule chooses, not the batch's."""
    try:
        tree = sqlglot.parse_one(strip_leading_keyword(expression), read="spark")
    except (SqlglotError, ValueError, RecursionError):
        return False
    if not isinstance(tree, exp.EQ):
        return False
    for side, other in ((tree.this, tree.expression), (tree.expression, tree.this)):
        if isinstance(side.unnest(), exp.Column) and other.find(exp.Case, exp.Select):
            return True
    return False


def _bound(expression) -> tuple | None:
    """``(side, operator, constant)`` of ``side <op> constant``, constant-first flipped."""
    text = normalize_sql(expression)
    match = _BOUND.match(text)
    if match:
        return match["side"], match["op"], match["constant"]
    match = _BOUND_FLIPPED.match(text)
    if match:
        return match["side"], _FLIP[match["op"]], match["constant"]
    return _computed_bound(expression)


_COMPARISONS = {exp.LT: "<", exp.LTE: "<=", exp.GT: ">", exp.GTE: ">=", exp.EQ: "=", exp.NEQ: "<>"}


def _computed_bound(expression) -> tuple | None:
    """``side <op> X`` where ``X`` reads no column -- ``< DATE_ADD('2026-10-18', 1)``, a CASE."""
    try:
        tree = sqlglot.parse_one(strip_leading_keyword(str(expression or "")), read="spark")
    except (SqlglotError, ValueError, RecursionError):
        return None
    operator = _COMPARISONS.get(type(tree))
    if operator is None:
        return None
    left, right = tree.this, tree.expression
    if left.find(exp.Column) and not right.find(exp.Column):
        return normalize_sql(left.sql("spark")), operator, normalize_sql(right.sql("spark"))
    if right.find(exp.Column) and not left.find(exp.Column):
        return normalize_sql(right.sql("spark")), _FLIP[operator], normalize_sql(left.sql("spark"))
    return None


def _filter_columns(rule: dict, table: str) -> list[str]:
    prefix = f"{table}."
    return [ref[len(prefix):] for ref in rule.get("columns") or [] if ref.startswith(prefix)]


def _partition_read(expressions: list[str], days: frozenset = _PARTITION_NAMES) -> str:
    """``none``, ``equality``, ``multi_equality`` (C-P7) or ``range``.

    Every filter an equality (a bare partition column equal to a literal, a run parameter or
    a day computed from constants alone), an IN list of literals, or equalities on one
    column joined by OR: the values are gathered per column
    (:func:`partition_values_by_column`). A day column (``days``,
    :func:`date_partition_columns`) fixed to more than one value is ``multi_equality`` --
    several fixed days, not a range (``dt IN ('20250101', '20260101')``, ``dt =
    '20250101' OR dt = '20260101'``, or ``dt = '${d2}'`` in one subquery and ``dt =
    '${d1}'`` in another). Several values of a partition column that is not the day (a
    source slice) still read one day: ``equality``. Anything else (a bound, BETWEEN, a
    subquery, NOT, a function around the column, IS NULL, LIKE, another column in the OR)
    is ``range``. All judged on the parsed condition, not on its characters.
    """
    if not expressions:
        return "none"
    found = partition_values_by_column(expressions)
    if found is None:
        return "range"
    return "multi_equality" if any(len(found.get(day, ())) > 1 for day in days) else "equality"


def date_partition_columns(columns: Sequence[Mapping]) -> frozenset:
    """The partition columns of one input that carry its day, lower-cased: the axis along
    which a full table holds one copy per value.

    ``columns`` are :func:`time_columns` (or a packet input's columns); only those flagged
    ``partition`` count. Two tiers:

    1. the partition names the tool already reads as a day (``_PARTITION_NAMES``), so a
       table reads the same whether or not its metadata lists its partition columns; any
       other partition column beside one of them is a slice of that day (a source, a
       batch -- and, a known limitation, an hour);
    2. failing that, every partition column: which one is the day is not known, and a
       single partition read is then not proven. No name, type or comment picks a part.

    With no partition column flagged at all, ``_PARTITION_NAMES``.
    """
    flagged = {str(column.get("name") or "").lower()
               for column in columns if column.get("partition")}
    if not flagged:
        return _PARTITION_NAMES
    return frozenset(flagged & _PARTITION_NAMES or flagged)


def partition_values_by_column(expressions: Sequence[str]) -> dict[str, list[str]] | None:
    """``{column: values}`` the partition conditions fix, per bare column name, in order;
    ``None`` when one of them is not an equality, an IN list, or an OR of those on one
    column (:func:`_column_values`). The one reading of "which partitions" that
    ``partition_read`` and ``packet.md``'s fixed-partition text both use."""
    found: dict[str, list[str]] = {}
    for text in expressions:
        tree = _condition(text)
        if tree is None:
            return None
        branches = list(tree.flatten()) if isinstance(tree, exp.Or) else [tree]
        column = None
        for branch in branches:
            pair = _column_values(branch)
            if pair is None or column not in (None, pair[0]):
                return None
            column = pair[0]
            values = found.setdefault(column[1], [])
            values += [value for value in pair[1] if value not in values]
    return found


def _column_values(node: exp.Expression) -> tuple[tuple[str, str], list[str]] | None:
    """:func:`_fixed`, or ``col = <a day computed from constants>`` with the computation
    as its one value (``CONCAT(SUBSTRING('${dt}', 1, 6), '05')``)."""
    fixed = _fixed(node)
    if fixed is not None:
        return fixed
    node = node.unnest()
    if not isinstance(node, exp.EQ):
        return None
    for side, other in ((node.this, node.expression), (node.expression, node.this)):
        side = side.unnest()
        if isinstance(side, exp.Column) and not other.find(exp.Column, exp.Select, exp.Subquery):
            return (side.table.lower(), side.name.lower()), [other.sql("spark", comments=False)]
    return None


def _condition(expression) -> exp.Expression | None:
    """The parsed condition, brackets around it looked through; ``None`` when it does not
    parse."""
    # Comments out, strings kept: a `/* note */` before WHERE or after the value is no part
    # of the condition (the lineage keeps the script's comments beside it).
    text = _COMMENT_OR_STRING.sub(
        lambda match: " " if match.group(1) is not None else match.group(0),
        str(expression or ""))
    try:
        tree = sqlglot.parse_one(strip_leading_keyword(text), read="spark")
    except (SqlglotError, ValueError, RecursionError):
        return None
    return tree.unnest() if tree is not None else None


def _fixed(node: exp.Expression) -> tuple[tuple[str, str], list[str]] | None:
    """``((qualifier, column), values)`` of ``col = <literal or parameter>`` (either side) or
    ``col IN (<literals or parameters>)`` with ``col`` a bare column; ``None`` otherwise."""
    node = node.unnest()
    if isinstance(node, exp.EQ):
        pairs = [(node.this, [node.expression]), (node.expression, [node.this])]
    elif isinstance(node, exp.In) and not node.args.get("query"):
        pairs = [(node.this, list(node.expressions))]
    else:
        return None
    for side, values in pairs:
        side = side.unnest()
        if (isinstance(side, exp.Column) and values
                and all(isinstance(value, (exp.Literal, exp.Parameter)) for value in values)):
            written = [value.sql("spark", comments=False) for value in values]
            return (side.table.lower(), side.name.lower()), written
    return None


def partition_values(expression: str) -> list[str] | None:
    """The literals (or run parameters) an equality, an IN list, or an OR of those on one
    column fixes its column to; ``None`` otherwise -- another column in the OR, a bound,
    NOT, a function around the column, IS NULL, LIKE, a subquery.

    A literal is kept as written (``'${dt}'`` too); an unquoted run parameter is spelt as
    the parser writes it, ``@dt`` and ``${dt}`` both as ``${dt}`` (a known limitation: it
    changes the values listed, not the verdict).
    """
    tree = _condition(expression)
    if tree is None:
        return None
    branches = list(tree.flatten()) if isinstance(tree, exp.Or) else [tree]
    column, values = None, []
    for branch in branches:
        found = _fixed(branch)
        if found is None or column not in (None, found[0]):
            return None
        column = found[0]
        values += found[1]
    return values


def _name_convention(table: str, convention: NameConvention | None) -> str:
    """``full`` / ``incremental`` when the last name segment ends in ``_<suffix>`` of the
    caller's convention, else ``unknown``."""
    name = table.rsplit(".", 1)[-1].lower()
    for kind in ("full", "incremental"):
        if any(name.endswith(f"_{suffix}") for suffix in (convention or {}).get(kind, ())):
            return kind
    return "unknown"


def _is_date_column(column: dict) -> bool:
    return bool(
        _DATE_TYPE.match(str(column.get("type") or "").lower())
        or _DATE_NAME.search(str(column.get("name") or "").lower())
        or _DATE_COMMENT.search(str(column.get("comment") or ""))
    )
