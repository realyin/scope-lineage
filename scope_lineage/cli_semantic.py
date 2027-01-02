"""The ``scope-lineage semantic`` subcommands: ``packet``, ``validate``, ``confirm``, ``facts``,
``render``, ``status`` / ``fixed`` / ``digest`` (in :mod:`scope_lineage.cli_semantic_status`)
and ``probes check`` (in :mod:`scope_lineage.cli_semantic_probes`).

Kept out of ``cli.py`` like ``tables`` and ``catalog``. This module is where the inputs
are loaded -- the lineage walk ``describe`` uses, the task JSON reader ``parse`` uses,
the schema loaders behind ``--schema`` / ``--schema-fallback`` -- and handed to
:mod:`scope_lineage.semantics` as plain data, so that package reads contract-derived
views only. ``cli`` is imported inside the runners so this module can be imported from
``cli`` without a cycle.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .cli_only import add_directory, add_only, take_back_directory
from .cli_semantic_probes import add_probes_parser, run_probes
from .cli_semantic_status import add_status_parsers, run_digest, run_fixed, run_status
from .domain_profile import (
    DOMAIN_PROFILE_ENV,
    FLAG,
    DomainProfile,
    DomainProfileError,
    load_domain_profile,
)
from .metadata.metadata_patch import (
    MetadataPatch,
    MetadataPatchError,
    apply_metadata_patch_to_document,
    load_metadata_patch,
)
from .metadata.schema_metadata import (
    column_descriptions_for_table,
    column_details_for_table,
    load_schema_sources,
    partition_columns_for_table,
    table_details_for_table,
)
from .scope.sql_comments import blank_comments, redact_comments_in_sql
from .semantics import (
    CONFIRMATIONS_FORMAT,
    DOC_FORMAT,
    PacketRefused,
    apply_confirmations,
    build_packets,
    render_packet_markdown,
    render_semantic_pages,
    render_validation_text,
    schema_errors,
    validation_report,
)
from .semantics.confirmed import (
    Confirmations,
    ConfirmationsError,
    read_confirmations,
    render_facts,
)
from .semantics.digests import document_digest
from .semantics.names import bare_table
from .semantics.checks_documented import QUALIFIER_TERMS
from .semantics.packet import PACKET_FORMAT
from .semantics.review_notes import parse_review, with_fix_record
from .semantics.status import NEXT_FORMAT, STATUS_FORMAT, document_flags, review_verdict
from .semantics.validate import REPORT_FORMAT, check_file, report_flags

CONFIRMATIONS_DIRECTORY = "confirmations"

# The toolchain's own documents that may sit beside the ones `validate` checks; a status
# report of the previous format is still one of them.
_OTHER_FORMATS = frozenset({
    CONFIRMATIONS_FORMAT, PACKET_FORMAT, REPORT_FORMAT, STATUS_FORMAT,
    "table-semantics-status/1", NEXT_FORMAT,
})


def add_semantic_parser(subcommands) -> None:
    semantic = subcommands.add_parser(
        "semantic",
        help=(
            "Table semantics: build material packets, validate written documents, apply "
            "confirmations, render pages, report a run's progress"
        ),
    )
    actions = semantic.add_subparsers(dest="semantic_command", required=True)
    _add_packet_parser(actions)
    validate = actions.add_parser(
        "validate",
        help="Check table-semantics/1 documents against their schema and their packets",
    )
    add_directory(validate, "directory", "Directory of table-semantics/1 JSON documents")
    validate.add_argument("--packets", required=True, help="The --out of `semantic packet`")
    validate.add_argument(
        "--json", action="store_true",
        help="Print the table-semantics-validation/1 report instead of the text summary",
    )
    add_only(
        validate,
        "Only the documents of these tables (db.table, a catalog prefix is ignored); "
        "files that are unreadable or name no table are passed over",
    )
    add_domain_profile(
        validate,
        "its qualifier_terms are added to check 12's generic qualifiers (税 / 增值税 / "
        "手续费 / 测试)",
    )
    add_confirmations_option(validate, "confirmations/ beside the directory")
    confirm =actions.add_parser(
        "confirm",
        help=(
            "Apply semantic-confirmations/1 files to table-semantics documents; replaying "
            "the same confirmations changes nothing"
        ),
    )
    add_directory(confirm, "directory", "Directory of table-semantics/1 JSON documents")
    confirm.add_argument(
        "--confirmations", required=True,
        help=(
            "A semantic-confirmations/1 file, or a directory: every *.json in it whose "
            "doc_format is semantic-confirmations/1, in file-name order"
        ),
    )
    confirm.add_argument(
        "--out", help="Write the confirmed documents here instead of rewriting them in place"
    )
    confirm.add_argument(
        "--reviews",
        help=(
            "The run's reviews (default: reviews/ beside the directory, when it exists): a "
            "table whose review accepted the document keeps that acceptance -- its fix "
            "record (fixed_doc_digest) moves to the confirmed document when only answers to "
            "its questions changed it. Not with --out"
        ),
    )
    confirm.add_argument(
        "--require-asked", action="store_true",
        help=(
            "A question: entry without asked is unmatched, not applied: after a rewrite its "
            "id may name another question (every replay of a run passes this)"
        ),
    )
    add_only(
        confirm,
        "Only the documents of these tables, and only their confirmations (db.table, a "
        "catalog prefix is ignored): the replay after one table was written",
    )
    _add_facts_parser(actions)
    _add_render_parser(actions)
    add_status_parsers(actions)
    add_probes_parser(actions)


def _add_facts_parser(actions) -> None:
    facts = actions.add_parser(
        "facts",
        help="Print the facts the owner confirmed for tables, one per line (a prompt's {FACTS})",
    )
    facts.add_argument(
        "--confirmations", required=True,
        help=(
            "A semantic-confirmations/1 file, or a directory of them (a run's "
            "confirmations/); a directory holding none prints 无 for every table"
        ),
    )
    facts.add_argument(
        "--table", required=True, action="append", metavar="TABLE",
        help="A table (db.table, a catalog prefix is ignored); repeatable, printed in this order",
    )
    facts.add_argument(
        "--documents", metavar="DIR",
        help=(
            "A directory of table-semantics/1 documents: an observed row's line then says "
            "when the columns the query counted are not the document's grain columns"
        ),
    )


def add_confirmations_option(parser, default: str) -> None:
    """``--confirmations`` of every command that validates documents."""
    parser.add_argument(
        "--confirmations", metavar="PATH",
        help=(
            "The owner's confirmations checks 3 and 4 hold the documents to: a "
            "semantic-confirmations/1 file, or a directory of them (default: "
            f"{default}, when it exists). Read ones are announced on stderr"
        ),
    )


def load_confirmations(args: argparse.Namespace, default: Path) -> Confirmations | None | int:
    """``--confirmations``, else ``default`` when it is a directory: the confirmations
    read (an empty state when the directory holds no confirmations file), None when there
    is no path, or 2 (reported) when they cannot be read.

    Confirmations files that were read are announced on stderr with where they came from,
    as a domain profile is: they change a verdict, so they must never do it unnoticed. With
    no file, nothing is printed and every output of a document without observations is what
    it was without them; an observation such a document claims has nothing behind it.
    """
    path, source = getattr(args, "confirmations", None), "--confirmations"
    if not path:
        if not default.is_dir():
            return None
        path, source = default, "default"
    try:
        confirmations = read_confirmations(path)
    except ConfirmationsError as error:
        for message in error.messages:
            print(message, file=sys.stderr)
        return 2
    if confirmations.files:
        print(
            f"confirmations: {confirmations.path} ({len(confirmations.files)} file(s), "
            f"{len(confirmations.entries)} entry(ies), from {source})",
            file=sys.stderr,
        )
    return confirmations


def _add_render_parser(actions) -> None:
    render = actions.add_parser(
        "render", help="Write one markdown page per table-semantics/1 document and an index.md"
    )
    render.add_argument("directory", help="Directory of table-semantics/1 JSON documents")
    render.add_argument("--out", required=True, help="Directory for index.md and <db.table>.md")
    render.add_argument(
        "--validation",
        help="A table-semantics-validation/1 report (`semantic validate --json`): mark failures",
    )
    render.add_argument(
        "--ontology",
        help=(
            "An ontology.json from `catalog build`: domain and concept per table, linked to "
            "../concepts/<slug>.md (put --out beside the `catalog render` pages)"
        ),
    )
    add_packets_option(render)
    add_confirmations_option(render, "confirmations/ beside the directory")


def _add_packet_parser(actions) -> None:
    packet = actions.add_parser(
        "packet",
        help="Write one material packet (packet.md + packet.json) per target table",
    )
    packet.add_argument(
        "--lineage", required=True,
        help="One lineage.json file, or a directory searched recursively for lineage.json",
    )
    packet.add_argument(
        "--tasks", required=True,
        help="Directory of the task JSON files the lineage was parsed from (for their SQL)",
    )
    packet.add_argument("--schema", help="Schema metadata, as `parse --schema` reads it")
    packet.add_argument(
        "--schema-fallback", action="append", default=[],
        help="Additional schema source for tables absent from --schema; repeatable",
    )
    packet.add_argument(
        "--tables",
        help="A tables.json from `scope-lineage tables`; default: cards built from --lineage",
    )
    packet.add_argument(
        "--only", nargs="+", action="extend", default=None, metavar="TABLE",
        help="Only these target tables (db.table, a catalog prefix is ignored)",
    )
    packet.add_argument(
        "--glossary",
        help=(
            "A glossary.json from `scope-lineage glossary`: every target and input column "
            "then lists the value meanings confirmed in it (confirmed_values)"
        ),
    )
    packet.add_argument(
        "--metadata-patch", action="append", default=[],
        help=(
            "A reviewed metadata-patch/1 file, laid over the lineage and --schema comments "
            "in memory; the patched comments are marked comment_source: patch. Repeatable"
        ),
    )
    packet.add_argument(
        "--table-profiles", metavar="DIR",
        help=(
            "A directory of table-profile/1 files (one a table, as the ontology skill's "
            "table_detail_to_profile.py writes them): each named table's packet gains section 7, "
            "the platform's measurements, and profile.json beside it; only the conclusions "
            "enter packet_digest"
        ),
    )
    packet.add_argument("--out", required=True, help="Directory for <db.table>/packet.{md,json}")
    add_domain_profile(
        packet,
        "its table_name_convention says which table-name suffixes mark a full-snapshot or "
        "an incremental table (each input's name_convention, and check 9's full_snapshot); "
        "without one no suffix means anything",
    )


def add_domain_profile(parser, what: str) -> None:
    """The one flag every command that reads a ``domain-profile/1`` file takes."""
    parser.add_argument(
        "--domain-profile", metavar="FILE",
        help=(
            f"A domain-profile/1 file of the caller's business vocabulary and naming rules: "
            f"{what}. Defaults to ${DOMAIN_PROFILE_ENV} when that is set and non-empty."
        ),
    )


def read_domain_profile(args: argparse.Namespace) -> DomainProfile | int:
    """The ``--domain-profile`` file, else the one ``SCOPE_LINEAGE_DOMAIN_PROFILE`` names,
    an empty profile when neither is given, or exit 2.

    The file read is announced on stderr with where it came from: a setting left over in
    the environment must not change a command's output unnoticed.
    """
    path, source = getattr(args, "domain_profile", None), FLAG
    if not path:
        path, source = os.environ.get(DOMAIN_PROFILE_ENV, ""), DOMAIN_PROFILE_ENV
    if not path:
        return DomainProfile()
    try:
        profile = load_domain_profile(path, source)
    except DomainProfileError as error:
        print(str(error), file=sys.stderr)
        return 2
    print(f"domain profile: {path} (from {source})", file=sys.stderr)
    return profile


def run_semantic(args: argparse.Namespace) -> int:
    if args.semantic_command == "packet":
        return _run_packet(args)
    if args.semantic_command == "validate":
        return _run_validate(args)
    if args.semantic_command == "render":
        return _run_render(args)
    if args.semantic_command == "status":
        return run_status(args)
    if args.semantic_command == "fixed":
        return run_fixed(args)
    if args.semantic_command == "digest":
        return run_digest(args)
    if args.semantic_command == "facts":
        return _run_facts(args)
    if args.semantic_command == "probes":
        return run_probes(args)
    return _run_confirm(args)


# ------------------------------------------------------------------ packet


def _run_packet(args: argparse.Namespace) -> int:
    from .cli import (
        _discover_lineage_documents,
        _load_contract_documents,
        _load_corpus_document,
        _patch_report,
    )
    from .render.glossary import DOC_FORMAT as GLOSSARY_DOC_FORMAT
    from .render.table_cards import DOC_FORMAT as TABLES_DOC_FORMAT

    profile = read_domain_profile(args)
    if isinstance(profile, int):
        return profile
    glossary = _load_corpus_document(args.glossary, "--glossary", GLOSSARY_DOC_FORMAT)
    if isinstance(glossary, int):
        return glossary
    try:
        patch = load_metadata_patch(args.metadata_patch)
    except MetadataPatchError as error:
        print(str(error), file=sys.stderr)
        return 2
    table_profiles = None
    if args.table_profiles:
        from .semantics.packet_profile import ProfileError, load_table_profiles

        try:
            table_profiles = load_table_profiles(args.table_profiles)
        except ProfileError as error:
            print(str(error), file=sys.stderr)
            return 2
    found = _discover_lineage_documents(args.lineage)
    if isinstance(found, int):
        return found
    paths, base, single_file = found
    if args.only and not single_file:
        paths = _related_paths(paths, args.only, input_producers=not args.tables)
    loaded = _load_contract_documents(paths, base, single_file, None, "semantic packet")
    if isinstance(loaded, int):
        return loaded
    cards = _load_corpus_document(args.tables, "--tables", TABLES_DOC_FORMAT)
    tasks = _task_records(args.tasks, _templates_parsed(loaded.documents))
    # The confirmed comments, applied in memory the way `describe --metadata-patch`
    # applies them: the lineage on disk is never rewritten.
    for item in loaded.documents:
        apply_metadata_patch_to_document(item.document, patch)
    documents = [(item.document, item.diagnostics) for item in loaded.documents]
    metadata = metadata_lookup(args, _tables_described(documents, args.only), patch)
    for value in (cards, tasks, metadata):
        if isinstance(value, int):
            return value
    units: dict[str, list] = {}
    try:
        packets = build_packets(
            documents,
            tasks=tasks, metadata=metadata, cards=cards, only=args.only,
            glossary=glossary, patched=_patched_comments(patch),
            name_convention=profile.name_convention, table_profiles=table_profiles,
            unit_evidence=units,
        )
    except PacketRefused as error:
        print(str(error), file=sys.stderr)
        return 1
    _write_packets(Path(args.out), packets, table_profiles or {}, units)
    missing = sum(1 for p in packets for task in p["tasks"] if task["sql"] is None)
    sources = [p["table"] for p in packets if p.get("kind") == "source"]
    print(
        f"Packed {len(packets)} table(s) from {len(loaded.documents)} task(s) "
        f"(tasks_without_sql={missing}, {loaded.counters()}{_patch_report(patch)}"
        f"{f', source_tables={len(sources)}' if sources else ''})"
    )
    for packet in packets:
        if packet.get("kind") != "source":
            continue
        why = ("no task in this corpus was parsed writing it" if packet["readers"]
               else "no task in this corpus reads or writes it: metadata only")
        print(f"  source table: {packet['table']} ({why})")
    return 0


def _related_paths(paths: list[Path], only: list[str], *, input_producers: bool) -> list[Path]:
    """The lineage documents an ``--only`` run needs, found without profiling the corpus.

    A document that writes or reads a table names it, so a byte search for the table's
    last name segment finds every candidate (identifiers are lower-case in the contract);
    only those are parsed. The producers and the readers are kept: 4.4.1 quotes the readers'
    conditions. With ``--tables`` the cards already hold the input producers. Without it
    the cards are built from what is kept: every document that names the table, and,
    found by a second search, the producers of the producers' input tables.
    """
    from .semantics.packet import document_reads, document_writes

    wanted = {bare_table(name) for name in only}
    first = _parsed(_mentioning(paths, wanted))
    producers = {path: doc for path, doc in first.items() if document_writes(doc) & wanted}
    readers = {path for path, doc in first.items() if document_reads(doc) & wanted}
    if not input_producers:
        return sorted({*producers, *readers})
    inputs = set().union(*(document_reads(doc) for doc in producers.values())) - wanted
    rest = [path for path in paths if path not in first]
    second = _parsed(_mentioning(rest, inputs))
    upstream = [path for path, doc in second.items() if document_writes(doc) & inputs]
    return sorted([*first, *upstream])


def _mentioning(paths: list[Path], tables: set[str]) -> list[Path]:
    needles = {table.rsplit(".", 1)[-1].encode("utf-8") for table in tables}
    if not needles:
        return []
    found = []
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            found.append(path)  # unreadable: the walk reports it, not this filter
            continue
        if any(needle in data for needle in needles):
            found.append(path)
    return found


def _parsed(paths: list[Path]) -> dict[Path, dict]:
    parsed = {}
    for path in paths:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            document = {}
        parsed[path] = document if isinstance(document, dict) else {}
    return parsed


def _write_packets(out: Path, packets: list[dict], table_profiles: dict | None = None,
                   units: dict | None = None) -> None:
    from .semantics.packet_profile import SIDE_FILE, side_file

    for packet in packets:
        directory = out / packet["table"]
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "packet.json").write_text(
            json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        profile = (table_profiles or {}).get(packet["table"])
        side = side_file(profile, (units or {}).get(packet["table"])) if profile else None
        side_path = directory / SIDE_FILE
        if side is not None:
            side_path.write_text(json.dumps(side, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif side_path.exists():
            side_path.unlink()  # a profile dropped since the last run must not linger
        (directory / "packet.md").write_text(render_packet_markdown(packet, side), encoding="utf-8")


def _templates_parsed(documents) -> dict[str, dict[str, int]]:
    """``{task name or source file: bound parameters}`` of every task ``parse`` read from its
    template -- what each lineage's ``task_template_sql_used`` warning says. A task absent
    here was parsed from its run instance."""
    from .scope.task_template import bound_parameters

    found: dict[str, dict[str, int]] = {}
    for item in documents:
        bound = bound_parameters((item.diagnostics or {}).get("warnings"))
        if bound is None:
            continue
        document = item.document
        source = (document.get("task_meta") or {}).get("source_file")
        for key in (document.get("task_id"), f"file:{source}" if source else None):
            if key:
                found.setdefault(str(key), bound)
    return found


def _task_records(directory: str, templates: dict[str, dict[str, int]] | None = None):
    """``{name, source_file, sql}`` per task JSON under ``directory``, or the exit code.

    Read with ``parse``'s own task reader, so a task is found under the name ``parse``
    gave it; the SQL's comments are masked the way ``parse`` masks them by default.

    ``templates`` (:func:`_templates_parsed`) names the tasks whose lineage was read from
    the template. For those the SQL is the template with the same table-name parameters
    bound -- the text the lineage came from -- and the record carries
    ``scheduling_parameters``; every other task gets its run instance, as before.
    """
    from .cli import _load_task_inputs

    root = Path(directory)
    if not root.is_dir():
        print(f"--tasks directory does not exist: {root}", file=sys.stderr)
        return 2
    records = []
    for path in sorted(root.rglob("*.json")):
        try:
            found = _load_task_inputs(path, root, None)
        except (OSError, ValueError) as error:
            print(f"{path}: not a task JSON, skipped ({error})", file=sys.stderr)
            continue
        for label, error in found.failures:
            print(f"{label}: skipped ({error})", file=sys.stderr)
        for task in found.without_sql:
            print(f"{path}: {task['task_name']}: no SQL, skipped", file=sys.stderr)
        records.extend(
            _task_record(item, path.relative_to(root).as_posix(), templates or {})
            for item in found.tasks
        )
    return records


def _task_record(item, source_file: str, templates: dict[str, dict[str, int]]) -> dict:
    """One task's record. A workflow's subtasks share one file, so its path names none of
    them: theirs carries the task's name too, and only the name finds it."""
    from .scope.task_template import substitute_parameters

    if item.workflow_name is not None:
        source_file = f"{source_file}#{item.task_name}"
    bound = templates.get(item.task_name)
    if bound is None:
        bound = templates.get(f"file:{source_file}")
    record = {"name": item.task_name, "source_file": source_file}
    if bound is None or item.template_sql is None:
        return {**record, "sql": redact_comments_in_sql(item.sql), "code": blank_comments(item.sql)}
    values = {name: item.parameters[name] for name in bound if name in item.parameters}
    sql, _ = substitute_parameters(item.template_sql, values)
    return {
        **record,
        "sql": redact_comments_in_sql(sql),
        "code": blank_comments(sql),
        "scheduling_parameters": {
            "definitions": dict(item.parameters),
            "descriptions": dict(item.parameter_descriptions),
            "bound": dict(bound),
        },
    }


def _tables_described(documents: list, only) -> set[str] | None:
    """With ``--only``, the tables a packet describes -- the targets and their inputs --
    and those its readers read, whose metadata judges the readers' partition conditions."""
    from .semantics.packet import document_reads, document_writes

    if not only:
        return None
    wanted = {bare_table(name) for name in only}
    near = [doc for doc, _ in documents if (document_writes(doc) | document_reads(doc)) & wanted]
    return wanted.union(*(document_reads(doc) for doc in near))


def metadata_lookup(
    args: argparse.Namespace, tables: set[str] | None = None, patch: MetadataPatch | None = None
):
    """``db.table -> {comment, description, layer, domain, columns, partition facts}``,
    None, or the exit code. ``tables`` narrows a metadata directory to the files naming
    them, so an ``--only`` run does not parse every table's DDL.

    ``patch`` is laid over what the schema says, because the schema wins over the profile
    in a packet: a confirmed comment patched into the lineage alone would lose to the very
    comment it corrects. A table the schema does not know stays unknown here -- its
    comments come from the lineage, which the patch has already reached."""
    paths = [path for path in [args.schema, *args.schema_fallback] if path]
    if not paths:
        return None
    try:
        schema = load_schema_sources(paths, only_tables=tables)
    except (OSError, ValueError) as error:
        print(f"--schema: {error}", file=sys.stderr)
        return 2

    # A table outside `tables` (a comment's `[db.table.col]` reference) is read on demand,
    # so an `--only` packet says what a full run says about it.
    narrowed = tables is not None and any(Path(path).is_dir() for path in paths)
    more: dict[str, object] = {}

    def source(table: str):
        if not narrowed or table in tables:
            return schema
        if table not in more:
            try:
                more[table] = load_schema_sources(paths, only_tables={table})
            except (OSError, ValueError):
                more[table] = None
        return more[table]

    def lookup(table: str) -> dict | None:
        found = source(table)
        if found is None:
            return None
        columns = column_details_for_table(found, table)
        details = table_details_for_table(found, table)
        if not columns and not details:
            return None
        if patch:
            columns, details = _patched_schema(patch, table, columns, details)
        described = column_descriptions_for_table(found, table)
        columns = [{**column, "description": described[column["name"]]} if column["name"] in described
                   else column for column in columns]
        name, description = details.get("table_name_cn"), details.get("table_desc")
        return {
            "comment": name or description,
            "description": description if name and description != name else None,
            "layer": details.get("table_label_layer"),
            "domain": details.get("domain"),
            "partitioned": details.get("is_partitioned"),
            "partition_columns": partition_columns_for_table(found, table),
            "columns": columns,
        }

    return lookup


def _patched_schema(patch: MetadataPatch, table: str, columns: list, details: dict):
    """One table's schema columns and details with the patch's answers over them.

    The same merge ``apply_metadata_patch`` makes on a lineage document -- the table's
    patched facts over its own, a patched comment over a column's -- and matched under
    the same keys, so the unmatched report counts an answer the schema carried to the
    packet as used.
    """
    key = patch.key_for(table)
    patched = patch.table_detail(table)
    if patched:
        details = {**details, **patched}
        patch.mark_matched(key)
    merged = []
    for column in columns:
        comment = patch.column_comment(table, str(column.get("name")))
        if comment is not None:
            column = {**column, "comment": comment}
            patch.mark_matched((key, str(column.get("name")).lower()))
        merged.append(column)
    return merged, details


def _patched_comments(patch: MetadataPatch) -> dict | None:
    """The patch's answers as plain data for the packet, which marks the comments they gave.

    A table answers with its name or its description, whichever the packet shows as its
    comment (the lookup's own mapping); a column with its comment.
    """
    if not patch:
        return None
    return {
        "tables": {
            table: [detail[key] for key in ("table_name_cn", "table_desc") if detail.get(key)]
            for table, detail in patch.tables.items()
        },
        "columns": {f"{table}.{column}": text for (table, column), text in patch.columns.items()},
    }


# ------------------------------------------------------------------ validate


def _run_validate(args: argparse.Namespace) -> int:
    take_back_directory(args)
    profile = read_domain_profile(args)
    if isinstance(profile, int):
        return profile
    terms = tuple(dict.fromkeys(QUALIFIER_TERMS + profile.qualifier_terms))
    directory, packets = Path(args.directory), Path(args.packets)
    for path, flag in ((directory, "directory"), (packets, "--packets")):
        if not path.is_dir():
            print(f"{flag} does not exist: {path}", file=sys.stderr)
            return 2
    confirmations = load_confirmations(args, directory.parent / CONFIRMATIONS_DIRECTORY)
    if isinstance(confirmations, int):
        return confirmations
    files = sorted(directory.rglob("*.json"))
    if not files:
        print(f"no JSON document under {directory}", file=sys.stderr)
        return 1
    if args.only:
        files = _only_files(files, args.only)
        if files is None:
            return 1
    checked = [_check_path(path, directory, packets, terms, confirmations) for path in files]
    entries = [entry for entry in checked if entry is not None]
    report = validation_report(entries, confirmations)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_validation_text(report), end="")
    # A failed check is a failed validation: a caller reading only the exit code must not
    # take a FAIL for a pass. Warnings alone still exit 0.
    summary = report["summary"]
    return 1 if summary["tables_with_schema_errors"] or summary["tables_with_failures"] else 0


def _only_files(files: list[Path], only: list[str]) -> list[Path] | None:
    """The files whose document names one of ``only``; None (reported) when one has none.

    A file that is not readable JSON or names no table is passed over, not reported:
    writers checking their own tables in parallel must not fail on each other's
    half-written files.
    """
    wanted = {bare_table(name) for name in only}
    chosen, found = [], set()
    for path in files:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        table = document.get("table") if isinstance(document, dict) else None
        if isinstance(table, str) and table and bare_table(table) in wanted:
            chosen.append(path)
            found.add(bare_table(table))
    missing = sorted(wanted - found)
    if missing:
        print(f"--only: no document for {', '.join(missing)}", file=sys.stderr)
        return None
    return chosen


def _check_path(
    path: Path, directory: Path, packets: Path, terms: tuple[str, ...] = QUALIFIER_TERMS,
    confirmations: Confirmations | None = None,
) -> dict | None:
    """One file's report entry; None for this toolchain's other documents.

    A confirmations file kept beside the documents it answers is skipped rather than
    reported as a broken document; any other JSON -- a model that wrote the wrong
    ``doc_format`` included -- is checked, and fails the schema.
    """
    file = path.relative_to(directory).as_posix()
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return check_file(None, None, file, unreadable=f"not a readable JSON document ({error})")
    if isinstance(document, dict) and document.get("doc_format") in _OTHER_FORMATS:
        return None
    table = document.get("table") if isinstance(document, dict) else None
    return check_file(document, _read_packet(packets, table), file, qualifier_terms=terms,
                      confirmations=confirmations)


def _read_packet(packets: Path, table) -> dict | None:
    if not isinstance(table, str) or not table:
        return None
    from .semantics.packet_profile import attach

    path = packets / bare_table(table) / "packet.json"
    try:
        return attach(json.loads(path.read_text(encoding="utf-8")), path.parent)
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ confirm


def _run_confirm(args: argparse.Namespace) -> int:
    take_back_directory(args)
    directory = Path(args.directory)
    if not directory.is_dir():
        print(f"directory does not exist: {directory}", file=sys.stderr)
        return 2
    if args.out and args.reviews:
        print("--reviews is read only when the documents are confirmed in place, not with --out",
              file=sys.stderr)
        return 2
    try:
        read = read_confirmations(args.confirmations)
    except ConfirmationsError as error:
        for message in error.messages:
            print(message, file=sys.stderr)
        return 2
    confirmations = read.entries
    documents, files = _semantic_documents(directory)
    if args.only:
        wanted = {bare_table(name) for name in args.only}
        missing = sorted(wanted - set(documents))
        if missing:
            print(f"--only: no document for {', '.join(missing)}", file=sys.stderr)
            return 1
        documents = {table: documents[table] for table in wanted}
        confirmations = [entry for entry in confirmations
                         if bare_table(entry.get("table")) in wanted]
    before = {table: document_digest(document) for table, document in documents.items()}
    result = apply_confirmations(documents, confirmations, require_asked=args.require_asked)
    out = Path(args.out) if args.out else directory
    for table in sorted(result.documents if args.out else result.changed):
        target = out / files[table]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(result.documents[table], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    skipped = f", skipped={len(result.skipped)}" if result.skipped else ""
    print(
        f"Applied {len(result.applied)} confirmation(s) to {len(result.changed)} table(s) "
        f"(unmatched={len(result.unmatched)}{skipped})"
    )
    for item in result.unmatched:
        print(f"  unmatched: {item['table']} {item['target']}: {item['reason']}")
    for item in result.skipped:
        print(f"  skipped: {item['table']} {item['target']}: {item['reason']}")
    if not args.out:
        reviews = Path(args.reviews) if args.reviews else directory.parent / "reviews"
        _carry_fix_records(reviews, result, before)
    return 0


def _carry_fix_records(reviews: Path, result, before: dict[str, str]) -> None:
    """Move each accepted table's fix record to its confirmed document, when only answers
    changed it.

    Answers to a table's questions are not a revision a fixer has to look at: a table whose
    review accepted the document as it was before the confirmations (``review_verdict``
    says ``fixed``) stays accepted when every entry that changed it was a ``question:``
    target -- its ``fixed_doc_digest`` is now the confirmed document's. A confirmed row,
    column meaning or code values can leave the prose around them saying otherwise, so such
    a table's record is not carried: ``semantic status`` hands it to one revision
    (``reviewed fix_unconfirmed``; ``valid review_stale`` when the review had no high or
    medium finding), which replays the confirmations before ``semantic fixed`` records it.
    A table the review did not accept keeps its review untouched -- its fix still has to be
    made.
    """
    from .cli_semantic_status import _reviews

    found = _reviews(reviews)
    for table in sorted(result.changed):
        if table not in found:
            continue
        path, text = found[table]
        review = parse_review(text)
        document = result.documents[table]
        accepted = review is not None and review_verdict(
            review, before[table], document.get("packet_digest")
        )[0] == "fixed"
        if not accepted:
            continue
        slots = [target for target in result.changed_by.get(table, [])
                 if not target.startswith("question:")]
        if slots:
            print(f"  {table}  fix record not carried: {', '.join(dict.fromkeys(slots))} "
                  "changed; revise the prose against them")
            continue
        digest = document_digest(document)
        path.write_bytes(with_fix_record(text, digest).encode("utf-8"))
        print(f"  {table}  fixed_doc_digest {digest}  {path}")


def _semantic_documents(directory: Path) -> tuple[dict, dict]:
    documents, files = {}, {}
    for path in sorted(directory.rglob("*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(document, dict) and document.get("doc_format") == DOC_FORMAT:
            table = bare_table(document.get("table"))
            documents[table] = document
            files[table] = path.relative_to(directory)
    return documents, files


# ------------------------------------------------------------------ facts


def _run_facts(args: argparse.Namespace) -> int:
    """Print the confirmed facts of each ``--table``; 2 when the confirmations cannot be read."""
    try:
        confirmations = read_confirmations(args.confirmations)
    except ConfirmationsError as error:
        for message in error.messages:
            print(message, file=sys.stderr)
        return 2
    grains = None
    if args.documents:
        if not Path(args.documents).is_dir():
            print(f"--documents does not exist: {args.documents}", file=sys.stderr)
            return 2
        documents, _ = _semantic_documents(Path(args.documents))
        grains = {table: list(document["summary"]["row"]["grain_columns"])
                  for table, document in documents.items()
                  if isinstance((document.get("summary") or {}).get("row"), dict)
                  and isinstance(document["summary"]["row"].get("grain_columns"), list)}
    print(render_facts(confirmations, args.table, grains=grains), end="")
    return 0


# ------------------------------------------------------------------ render


def _run_render(args: argparse.Namespace) -> int:
    """Pages for every legal document; exit 1 when one was skipped or none was found.

    The report and the ontology are read before anything is written, so a mistyped
    flag leaves no half-written output.
    """
    from .cli import _load_corpus_document
    from .render.catalog_view import ONTOLOGY_FORMAT

    directory = Path(args.directory)
    if not directory.is_dir():
        print(f"directory does not exist: {directory}", file=sys.stderr)
        return 2
    validation = _load_corpus_document(args.validation, "--validation", REPORT_FORMAT)
    ontology = _load_corpus_document(args.ontology, "--ontology", ONTOLOGY_FORMAT)
    packets = packets_directory(args)
    for value in (validation, ontology, packets):
        if isinstance(value, int):
            return value
    confirmations = load_confirmations(args, directory.parent / CONFIRMATIONS_DIRECTORY)
    if isinstance(confirmations, int):
        return confirmations
    documents, skipped = _renderable_documents(directory)
    if not documents:
        print(f"no table-semantics/1 document to render under {directory}", file=sys.stderr)
        return 1
    pages = render_semantic_pages(documents, validation=validation, ontology=ontology)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, body in pages.items():
        (out / name).write_text(body, encoding="utf-8")
    print(f"Rendered {len(documents)} table page(s) and index.md (skipped={skipped}) -> {out}")
    warn_unfit(documents, packets, validation, confirmations)
    return 1 if skipped else 0


_UNFIT = {
    "packet_stale": "written against another packet: rewrite it whole",
    "invalid": "fails a check of `semantic validate`",
    "no_packet": "no packet for the table",
}


def add_packets_option(parser) -> None:
    """``--packets`` of ``semantic render`` and ``catalog digest``: what the warning reads."""
    parser.add_argument(
        "--packets",
        help=(
            "The --out of `semantic packet` (default: packets/ beside the directory, when it "
            "exists): name on stderr the documents that are packet_stale or invalid; the "
            "output and the exit code do not change"
        ),
    )


def packets_directory(args: argparse.Namespace) -> Path | None | int:
    """The packets the warning reads: ``--packets``, else ``packets/`` beside the
    documents when it exists, else None; 2 (reported) when ``--packets`` is no directory."""
    if args.packets:
        path = Path(args.packets)
        if not path.is_dir():
            print(f"--packets does not exist: {path}", file=sys.stderr)
            return 2
        return path
    beside = Path(args.directory).parent / "packets"
    return beside if beside.is_dir() else None


def warn_unfit(
    documents: list[dict], packets: Path | None, validation: dict | None = None,
    confirmations: Confirmations | None = None,
) -> None:
    """Name on stderr the tables whose document is not fit to publish.

    Judged against the packets when there are any (``status``'s rules, with the same
    ``confirmations``), else read from a validation report; with neither, say that
    nothing was checked. One line per flag.
    """
    tables = sorted(bare_table(document["table"]) for document in documents)
    if packets is not None:
        flags = {
            bare_table(document["table"]): document_flags(
                document, _read_packet(packets, document["table"]), confirmations
            )
            for document in documents
        }
    elif validation is not None:
        reported = {bare_table(table): found for table, found in report_flags(validation).items()}
        flags = {table: reported.get(table, []) for table in tables}
    else:
        print(
            "warning: not checked against packets (no --packets, no packets/ beside the "
            "documents): a packet_stale or invalid document is not named",
            file=sys.stderr,
        )
        return
    for flag, meaning in _UNFIT.items():
        named = [table for table in tables if flag in flags.get(table, [])]
        if named:
            print(f"warning: {flag} ({meaning}): {', '.join(named)}", file=sys.stderr)


def _renderable_documents(directory: Path) -> tuple[list[dict], int]:
    """The schema-valid documents under ``directory`` and how many were skipped.

    The toolchain's other documents are passed over silently, as ``validate`` does; any
    other JSON is a document that does not fit the schema, reported on stderr.
    """
    documents, skipped = [], 0
    for path in sorted(directory.rglob("*.json")):
        file = path.relative_to(directory).as_posix()
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"{file}: not a readable JSON document ({error}), skipped", file=sys.stderr)
            skipped += 1
            continue
        if isinstance(document, dict) and document.get("doc_format") in _OTHER_FORMATS:
            continue
        errors = schema_errors(document, DOC_FORMAT)
        if errors:
            first = errors[0]
            print(
                f"{file}: not a legal {DOC_FORMAT} document "
                f"({first['at'] or '(document)'}: {first['message']}), skipped",
                file=sys.stderr,
            )
            skipped += 1
            continue
        documents.append(document)
    return documents, skipped
