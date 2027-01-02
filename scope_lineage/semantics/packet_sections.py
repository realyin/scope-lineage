"""The four sections of a packet: target, tasks, inputs, lineage.

Each section reads the producing statements' semantic profiles, the corpus's table cards
and, when the caller has one, the schema metadata. Metadata wins where both speak (it
holds every column, the profile only the ones the statement used), and every comment is
masked the way ``parse`` masks comments by default. What the owner already confirmed --
a patched comment, a value meaning in the glossary -- is marked on the table or column
it answers (``corpus.confirmed``), and only there.
"""

from __future__ import annotations

from ..redaction import redact
from . import packet_facts as facts
from .names import bare_table, folded_text
from .packet_comments import comment_markers
from .packet_context import date_literals, scheduling_parameters, upstream_unmatched
from .packet_leads import (
    declared_key_leads,
    marker_leads,
    merge_key_leads,
    partition_format_leads,
    state_leads,
)
from .packet_meaning import header_facts, producer_header
from .packet_notes import merge_block, statement_findings


def _comment(text) -> str | None:
    return redact(text) if text else None


def _says_more(text: str | None, than: str | None) -> bool:
    """Whether ``text`` says something ``than`` does not already say, spacing aside."""
    return bool(text) and folded_text(text) not in folded_text(than)


# ------------------------------------------------------------------ target


def target_section(table: str, statements: list, corpus) -> dict:
    meta = corpus.metadata(table) or {}
    first = (statements[0][1].get("task") or {}) if statements else {}
    columns, source = _target_columns(meta, first, statements)
    partitions = set(meta.get("partition_columns") or []) | {
        name
        for _, statement in statements
        for name in ((statement.get("task") or {}).get("partition") or {}).get("columns") or []
    }
    card = corpus.card(table)
    comment = _comment(meta.get("comment") or first.get("target_table_comment"))
    return {
        "table": table,
        "comment": comment,
        **corpus.confirmed.table_source(table, comment),
        "description": _table_description(table, comment, meta, corpus),
        "layer": meta.get("layer") or card.get("layer"),
        "domain": meta.get("domain") or card.get("domain"),
        "metadata_source": source,
        "columns": [
            _column(table, {"name": column["name"], "type": column.get("type"),
                            "comment": _comment(column.get("comment"))},
                    {"partition": column["name"] in partitions}, corpus, column.get("description"))
            for column in columns
        ],
    }


def _table_description(table: str, comment: str | None, meta: dict, corpus) -> str | None:
    """The metadata's long description, or where it has none the platform profile's."""
    if meta.get("description"):
        return _comment(meta["description"])
    told = _comment(corpus.platform_description(table))
    return told if _says_more(told, comment) else None


def _description(table: str, head: dict, described, corpus) -> dict:
    """``description`` and ``description_refs``: a column's long description, masked like
    its comment, only where it says more than the comment does. The metadata's, or where
    it has none the platform profile's: both are what the platform holds."""
    text = _comment(described) or _comment(corpus.platform_description(table, head["name"]))
    if not _says_more(text, head["comment"]):
        return {}
    refs = corpus.references.described(text)
    return {"description": text, **({"description_refs": refs} if refs else {})}


def _column(table: str, head: dict, rest: dict, corpus, described=None) -> dict:
    """One column entry: ``comment_source`` right behind the comment, confirmed values last.

    The comment's markers and table references follow it, then the long description
    (``described``) with its references, each only when there is some.
    """
    markers = comment_markers(head["comment"])
    refs = corpus.references.refs(head["comment"])
    return {
        **head,
        **corpus.confirmed.column_source(table, head["name"], head["comment"]),
        **({"comment_markers": markers} if markers else {}),
        **({"comment_refs": refs} if refs else {}),
        **_description(table, head, described, corpus),
        **rest,
        **corpus.confirmed.values(table, head["name"]),
        **corpus.confirmed.dictionary(table, head["name"]),
    }


def _target_columns(meta: dict, first: dict, statements: list) -> tuple[list[dict], str]:
    """The target's columns in table order: the schema's, the lineage's, or the fields'."""
    if meta.get("columns"):
        return list(meta["columns"]), "schema"
    if first.get("target_declared_columns"):
        return list(first["target_declared_columns"]), "lineage"
    columns: list[dict] = []
    for _, statement in statements:
        partition = ((statement.get("task") or {}).get("partition") or {}).get("columns") or []
        written = [
            {"name": f.get("column"), "type": f.get("type"), "comment": f.get("target_comment")}
            for f in statement.get("fields") or []
        ] + [{"name": name, "type": None, "comment": None} for name in partition]
        columns.extend(c for c in written if c["name"] not in {k["name"] for k in columns})
    return columns, "fields"


# ------------------------------------------------------------------ tasks


def tasks_section(table: str, statements: list, corpus, columns=()) -> list[dict]:
    """One entry per producing task; ``columns`` are the target's, for the header's ALTERs."""
    grouped: dict[str, list[dict]] = {}
    for task, statement in statements:
        grouped.setdefault(task, []).append(statement)
    return [_task_entry(table, task, group, corpus, columns) for task, group in grouped.items()]


def _task_entry(table: str, task: str, group: list[dict], corpus, columns=()) -> dict:
    info = group[0].get("task") or {}
    meta = info.get("meta") or {}
    record = corpus.tasks.find([task, meta.get("task_name")], meta.get("source_file")) or {}
    reads = corpus.task_reads(task)
    unmatched = upstream_unmatched(meta.get("upstream_tasks"), reads) if reads is not None else []
    dates = date_literals(record.get("sql"), meta.get("expect_date"))
    parameters = scheduling_parameters(record.get("sql"), record.get("scheduling_parameters"))
    # The record carries ``scheduling_parameters`` exactly when its SQL is the template
    # (``cli_semantic._task_records``), parameters left in it or not. Nothing in a template
    # was replaced by a run's value, so an offset from the expected date means nothing.
    template = record.get("scheduling_parameters") is not None
    if template:
        dates = [{"literal": item["literal"], "count": item["count"]} for item in dates]
    return {
        "name": task,
        "task_id": meta.get("task_id"),
        "description": meta.get("description"),
        "schedule": meta.get("schedule"),
        "schedule_cycle": meta.get("schedule_cycle"),
        "project": meta.get("project"),
        "upstream_tasks": list(meta.get("upstream_tasks") or []),
        **({"upstream_unmatched": unmatched} if unmatched else {}),
        "downstream_tasks": list(meta.get("downstream_tasks") or []),
        **({"expect_date": meta["expect_date"]} if meta.get("expect_date") else {}),
        **({"date_literals": dates} if dates else {}),
        **({"scheduling_parameters": parameters} if parameters else {}),
        **({"sql_from_template": True} if template else {}),
        "header_comments": list(info.get("header_comments") or []),
        "header_facts": header_facts(info.get("header_comments"), record.get("sql"),
                                     table, corpus.tables_written_by(task), columns),
        "statements": [statement.get("statement_id") for statement in group],
        # W6: a script of one write needs no numbers (and its packet keeps its digest).
        **({"writes": writes} if len(writes := corpus.task_writes(task)) > 1 else {}),
        "source_file": meta.get("source_file") or record.get("source_file"),
        "sql": record.get("sql"),
    }


# ------------------------------------------------------------------ inputs


def inputs_section(
    target: str, statements: list, rules: list[dict], corpus, feeders=(), feeder_rules=(),
) -> list[dict]:
    """Every table the target's statements read, then (G1) what the same task's earlier
    writes feeding them read: an intermediate table's sources, with ``via`` naming the
    statement and the table it writes. A feeder's roles are its own table's, not this
    one's, so they are not merged; its columns and partition reads are."""
    merged: dict[str, dict] = {}
    for _task, statement in statements:
        for item in statement.get("inputs") or []:
            table = bare_table(item.get("table"))
            entry = merged.setdefault(table, _new_input(target, table, item, corpus))
            if table in _session_read(corpus, _task, statement):
                entry["session_scoped"] = True
                if table in _session_read(corpus, _task, statement, "session_unresolved"):
                    entry["session_unresolved"] = True
            entry["roles"].extend(r for r in item.get("roles") or [] if r not in entry["roles"])
            entry["driving"] = entry["driving"] or bool(item.get("driving"))
            _merge_used(entry, item)
    for task, statement, writes in feeders:
        others = [other.get("statement_id") for other_task, other, other_writes in feeders
                  if (other_task, other_writes) == (task, writes) and other is not statement]
        for item in statement.get("inputs") or []:
            table = bare_table(item.get("table"))
            entry = merged.setdefault(table, _new_input(target, table, item, corpus))
            if table in _session_read(corpus, task, statement):
                entry["session_scoped"] = True
                if table in _session_read(corpus, task, statement, "session_unresolved"):
                    entry["session_unresolved"] = True
            via = {"task": task, "statement_id": statement.get("statement_id"), "writes": writes,
                   **_feeder_branches(statement, others)}
            if via not in entry.setdefault("via", []):
                entry["via"].append(via)
            _merge_used(entry, item)
    every = list(rules) + list(feeder_rules)
    return [_finish_input(merged[table], every, corpus) for table in sorted(merged)]


def _feeder_branches(statement: dict, others: list) -> dict:
    """What a FULL JOIN of an intermediate write keeps, beside the pointer to it -- not as
    a rule of this table, which checks 5 and 10 would hold a document to. Only a join in
    the layer that writes the intermediate table (``write_layer``): a join under a UNION
    branch, in a subquery or below a GROUP BY keeps rows of that layer, not of the table.
    ``also_written_by`` names the other statements of the task writing that table: the
    branches say nothing of their rows."""
    found = [
        {"join": rule.get("expression"),
         **{key: value for key, value in rule["outer_branches"].items()
            if key not in ("decided_by", "write_layer")},
         **({"also_written_by": list(others)} if others else {})}
        for rule in statement.get("rules") or []
        if rule.get("kind") == "join_condition"
        and (rule.get("outer_branches") or {}).get("write_layer")
    ]
    return {"outer_branches": found} if found else {}


def _merge_used(entry: dict, item: dict) -> None:
    for column in item.get("used_columns") or []:
        usages = entry["_used"].setdefault(str(column.get("name")), [])
        usages.extend(u for u in column.get("usages") or [] if u not in usages)


def _new_input(target: str, table: str, item: dict, corpus) -> dict:
    meta = corpus.metadata(table) or {}
    producers = [p.get("task") for p in corpus.card(table).get("produced_by") or []]
    comment = _comment(meta.get("comment") or item.get("comment"))
    headers = [] if table == target else _producer_headers(table, producers, corpus)
    return {
        "table": table,
        "comment": comment,
        **corpus.confirmed.table_source(table, comment),
        "layer": meta.get("layer") or item.get("layer"),
        "partitioned": meta.get("partitioned"),
        "partition_columns": list(meta.get("partition_columns") or []),
        "roles": [],
        "driving": False,
        "producers": sorted({str(task) for task in producers if task}),
        **({"producer_header": headers} if headers else {}),
        "_declared": list(meta.get("columns") or item.get("declared_columns") or []),
        "_used": {},
        "_produced": [] if table == target else list(corpus.card(table).get("produced_by") or []),
    }


def _producer_headers(table: str, producers: list, corpus) -> list[dict]:
    """What each corpus task producing ``table`` says of it in its SQL header."""
    headers = []
    for task in sorted({str(task) for task in producers if task}):
        record = corpus.tasks.find([task], None) or {}
        header = producer_header(task, record.get("sql"), table, corpus.tables_written_by(task))
        if header:
            headers.append(header)
    return headers


def _finish_input(entry: dict, rules: list[dict], corpus) -> dict:
    declared, used, produced = entry.pop("_declared"), entry.pop("_used"), entry.pop("_produced")
    used = facts.with_partition_usages(used, facts.partition_read_columns(entry["table"], rules))
    described = {str(column.get("name")): column.get("description") for column in declared}
    columns = [
        _column(entry["table"],
                {"name": column["name"], "type": column["type"],
                 "comment": _comment(column["comment"])},
                {"partition": column["partition"],
                 "used": column["name"] in used,
                 "usages": used.get(column["name"], [])},
                corpus, described.get(column["name"]))
        for column in facts.time_columns(declared, list(used), entry["partition_columns"])
    ]
    written = _producer_columns(produced, used)
    return {
        **entry,
        **({"producer_columns": written} if written else {}),
        **facts.input_time_facts(entry["table"], rules, columns, corpus.name_convention,
                                 partition_known=facts.partition_known(entry)),
        "columns": columns,
    }


# The ways of reading a column that decide which rows match or group: a writer reading a
# join or a filter on an input needs to know how its producer computes that column.
_KEYED_USAGES = frozenset({"join_key", "join_condition", "filter", "window_partition",
                           "window_order"})


def _producer_columns(produced: list[dict], used: dict[str, list]) -> list[dict]:
    """D-G5a-1: how each corpus task producing the input writes the columns read by key.

    ``[{task, statement_id, column, summary[, comment]}]`` from the table card's
    ``produced_by[].fields``, for every column this table joins, filters or windows on:
    another task's SQL, summarised, never this task's. ``comment`` is the metadata
    comment the summary opens with, so a reader can tell the two apart.
    """
    keyed = {name for name, usages in used.items() if _KEYED_USAGES & set(usages)}
    return [
        {"task": producer.get("task"), "statement_id": producer.get("statement_id"),
         "column": field.get("column"), "summary": field.get("summary"),
         **({"comment": field["comment"]} if field.get("comment") else {})}
        for producer in produced
        for field in producer.get("fields") or []
        if field.get("column") in keyed and field.get("summary")
    ]


# ------------------------------------------------------------------ lineage


def lineage_section(
    table: str, statements: list, rules: list[dict], target: dict, corpus, inputs=(),
    feeders=(), feeder_rules=(),
) -> dict:
    """Column lineage, rules, keys, partitions, neighbours and findings.

    ``findings`` are the profile's (:func:`statement_findings`), then the leads only the
    packet sees, comparing ``inputs`` (the inputs section) with what each task reads.
    """
    producers = {task for task, _ in statements}
    upstream = sorted({
        table
        for task, statement in statements
        for item in statement.get("inputs") or []
        for table in _session_read(corpus, task, statement).get(
            bare_table(item.get("table")), [bare_table(item.get("table"))])
    })
    unresolved = sorted({
        name
        for task, statement in statements
        for names in _session_read(corpus, task, statement, "session_unresolved").values()
        for name in names
    })
    partitions = [column["name"] for column in target["columns"] if column.get("partition")]
    lineage = {
        "columns": _column_lineage(target, statements),
        "rules": rules,
        "keys": [_keys(task, statement, rules, corpus) for task, statement in statements],
        "partition": [facts.statement_partition(task, statement, partitions)
                      for task, statement in statements],
        "upstream_tables": upstream,
        # review-v3 I1: the names in `upstream_tables` that are session relations left
        # unresolved, not tables (only when there is one).
        **({"unresolved_session_relations": unresolved} if unresolved else {}),
        "upstream_tasks": _upstream_tasks(upstream, statements, producers, corpus),
        "downstream": _downstream(table, statements, producers, corpus),
    }
    findings = (statement_findings(rules, statements)
                + marker_leads(table, statements, rules, list(inputs))
                + declared_key_leads(table, statements, rules, list(inputs), lineage)
                + partition_format_leads(rules, list(inputs))
                + merge_key_leads(lineage)
                + state_leads(table, statements, rules, list(inputs), feeders, feeder_rules))
    return {**lineage, **({"findings": findings} if findings else {})}


def _session_read(corpus, task: str, statement: dict, which: str = "session") -> dict[str, list[str]]:
    """``{session relation: the tables behind it}`` for what one statement reads (h3-cache):
    a CACHE TABLE or TEMP VIEW as it stood when the statement ran, read through to the
    tables its definition read (``session_relations.session_reads``). With
    ``which="session_unresolved"``, only the reads not resolved in full, each with the
    session names left in its answer (``session_relations.unresolved_session_reads``)."""
    by_task = (getattr(corpus, which, None) or {}).get(task) or {}
    return by_task.get(str(statement.get("statement_id"))) or {}


def _keys(task: str, statement: dict, rules: list[dict], corpus) -> dict:
    keys = facts.statement_keys(task, statement, corpus.grain_columns(task, statement))
    merge = merge_block(task, statement, rules)
    return {**keys, "merge": merge} if merge else keys


def _column_lineage(target: dict, statements: list) -> list[dict]:
    return [
        {
            "column": column["name"],
            "producers": facts.fold_branches([
                facts.column_producer(task, statement, field)
                for task, statement in statements
                for field in statement.get("fields") or []
                if str(field.get("column")) == column["name"]
            ]),
        }
        for column in target["columns"]
    ]


def _upstream_tasks(inputs: list[str], statements: list, producers: set, corpus) -> list[str]:
    found = {
        str(producer.get("task"))
        for table in inputs
        for producer in corpus.card(table).get("produced_by") or []
    }
    for _, statement in statements:
        found.update(((statement.get("task") or {}).get("meta") or {}).get("upstream_tasks") or [])
    return sorted(found - producers)


def _downstream(table: str, statements: list, producers: set, corpus) -> list[dict]:
    """Who reads the table: the corpus's proven consumers, then the declared ones."""
    entries: dict[str, dict] = {}
    for consumer in corpus.card(table).get("consumed_by") or []:
        task = str(consumer.get("task"))
        if task in producers:
            continue
        entry = entries.setdefault(task, _downstream_entry(task, "lineage", corpus))
        role = consumer.get("role_in_task")
        if role and role not in entry["roles"]:
            entry["roles"].append(role)
        _read_by(entry, consumer)
    for _, statement in statements:
        for task in ((statement.get("task") or {}).get("meta") or {}).get("downstream_tasks") or []:
            if task not in entries and task not in producers:
                entries[task] = _downstream_entry(task, "task_meta", corpus)
    return [entries[task] for task in sorted(entries)]


def _downstream_entry(task: str, source: str, corpus) -> dict:
    return {"task": task, "tables": corpus.tables_written_by(task), "source": source, "roles": []}


# The reads a consumer's columns carry that say how it picks this table's rows (D-G5b).
_READ_BY = ("join_key", "filter")


def _read_by(entry: dict, consumer: dict) -> None:
    """``columns``: this table's columns the consumer joins and filters on, from its card.

    A fact of this packet: the table card records how each corpus task reads the table,
    so a document can say it without quoting the consumer's own packet.
    """
    for column in consumer.get("columns") or []:
        for usage in column.get("usages") or []:
            if usage in _READ_BY:
                names = entry.setdefault("columns", {}).setdefault(usage, [])
                if column.get("name") not in names:
                    names.append(column.get("name"))
    if "columns" in entry:
        entry["columns"] = {usage: entry["columns"][usage] for usage in _READ_BY
                            if usage in entry["columns"]}
