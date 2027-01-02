"""``scope-lineage catalog digest`` and ``catalog merge``: drafting a catalog from table semantics.

``digest`` condenses a directory of ``table-semantics/1`` documents into the material a
drafter reads (``digest.md`` + ``digest.json``), with ``--catalog`` names the tables
and columns the catalog does not cover yet, and with ``--lineage`` adds to each column
the joined inputs its value is read through (``render.value_lookups``), and with
``--tables`` each column's physical type from the table cards. ``merge`` copies
a catalog and merges ``catalog-fragment/1`` files into the copy, then validates it and
reports coverage.

Exit codes. digest: 0 written; 1 no legal document, a document was skipped, an
``--only`` table has no document, ``--lineage`` holds no lineage.json, or ``--tables``
declares another format; 2 an input
could not be read, or ``--schema`` was given without ``--lineage``. merge: 0 merged and
valid (warnings allowed); 1 a fragment fails its schema or the base catalog its schemas
(nothing written), or the merge found conflicts or unknown concepts, or the merged
catalog has validation errors (written, so the errors can be read in place -- unless
``--atomic``, which writes nothing then); 2 an input could not be read, or ``--out`` is the
base (without ``--in-place``), inside it, or not empty.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from .catalog import (
    CatalogError,
    base_problems,
    build_ontology,
    check_fragment,
    digest_tables,
    load_catalog,
    merge_fragments,
    render_coverage,
    render_digest_markdown,
    render_summary,
    table_coverage,
    validate_catalog,
    write_documents,
)
from .catalog.answering_leads import (
    answering_leads, column_comments_of, columns_without_a_number, render_leads_markdown,
)
from .catalog.digest import column_types_of
from .catalog.merge import KINDS
from .cli_only import add_directory, add_only, take_back_directory
from .cli_semantic import add_confirmations_option, add_packets_option
from .semantics.names import bare_table

DIGEST_JSON = "digest.json"
DIGEST_MD = "digest.md"
PROFILE_DIGEST_JSON = "profile-digest.json"
PROFILE_DIGEST_MD = "profile-digest.md"
LEADS_JSON = "answer-leads.json"
LEADS_MD = "answer-leads.md"


def add_draft_parsers(actions) -> None:
    digest = actions.add_parser(
        "digest",
        help=(
            "Condense table-semantics/1 documents into catalog-drafting material "
            f"({DIGEST_MD} + {DIGEST_JSON}); with --catalog, name what it does not cover"
        ),
    )
    add_directory(digest, "directory", "Directory of table-semantics/1 JSON documents")
    digest.add_argument(
        "--catalog",
        help="A catalog directory: list tables with no representation and columns with no binding",
    )
    add_only(digest, "Only these tables (db.table, a catalog prefix is ignored)")
    digest.add_argument(
        "--lineage",
        help=(
            "One lineage.json, or a directory searched recursively for lineage.json: add to "
            "each column the joined inputs its value is read through, their constant "
            "conditions, the order a fallback reads them in, and the lookups a column is "
            "the join key of"
        ),
    )
    digest.add_argument(
        "--schema",
        help=(
            "Schema metadata, as `parse --schema` reads it: with --lineage, which columns are "
            "partition columns (without it, the lineage's partitioned flag and the dt/ds/pt "
            "name rule decide)"
        ),
    )
    digest.add_argument(
        "--tables",
        help=(
            "A tables.json written by `scope-lineage tables`: add to each column the physical "
            "type its table card declares (columns of unknown type are left as they are)"
        ),
    )
    digest.add_argument("--out", required=True, help=f"Directory for {DIGEST_MD} and {DIGEST_JSON}")
    digest.add_argument(
        "--table-profiles",
        help=(
            "A directory of table-profile/1 files (a platform's export): also write "
            f"{PROFILE_DIGEST_MD} and {PROFILE_DIGEST_JSON} -- the platform's joins sorted by what "
            "the catalog already says, joins to tables outside the run, differently spelled key "
            "columns, columns whose every value was seen, values a code set does not list, cells "
            "that may hold several codes, and each source's rows. Without it nothing changes"
        ),
    )
    digest.add_argument(
        "--glossary",
        help="With --table-profiles: a glossary.json; adds its dictionary meanings and attribute families",
    )
    digest.add_argument(
        "--dictionary",
        help="With --table-profiles: a code-dictionary/1 file; adds the owner's condition definitions",
    )
    digest.add_argument(
        "--leads",
        action="store_true",
        help=(
            f"With --catalog: also write {LEADS_MD} and {LEADS_JSON} -- other wordings of an "
            "attribute, measures of one name nothing tells apart, and facts on whether a measure "
            "repeats over a table's rows, for drafting synonyms, contrasts and repeats_over. "
            "--tables adds the column comments, --lineage the JOINs. The digest is unchanged"
        ),
    )
    add_packets_option(digest)
    add_confirmations_option(digest, "confirmations/ beside the directory")
    merge = actions.add_parser(
        "merge",
        help=(
            "Merge catalog-fragment/1 files into a copy of a catalog, report conflicts, "
            "validate the result and report coverage; exit 1 on conflicts or errors"
        ),
    )
    merge.add_argument("base", help="The catalog directory to start from (holds catalog.yaml)")
    merge.add_argument("fragments", nargs="+", help="catalog-fragment/1 JSON files, merged in order")
    target = merge.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", help="A new or empty directory for the merged catalog")
    target.add_argument(
        "--in-place", action="store_true", help="Write the merge into the base catalog itself"
    )
    merge.add_argument(
        "--atomic",
        action="store_true",
        help=(
            "Merge into a staging copy and validate it there; write nothing unless there are "
            "no conflicts, unknown concepts or validation errors (default: write, so the "
            "errors can be read in place)"
        ),
    )


# ------------------------------------------------------------------ digest


def run_digest(args: argparse.Namespace) -> int:
    from .cli_semantic import (
        CONFIRMATIONS_DIRECTORY,
        _renderable_documents,
        load_confirmations,
        packets_directory,
        warn_unfit,
    )

    take_back_directory(args)
    directory = Path(args.directory)
    if not directory.is_dir():
        print(f"directory does not exist: {directory}", file=sys.stderr)
        return 2
    catalog = None
    if args.catalog:
        try:
            catalog = load_catalog(args.catalog)
        except CatalogError as error:
            print(f"--catalog: {error}", file=sys.stderr)
            return 2
    if args.schema and not args.lineage:
        print("--schema is read only with --lineage", file=sys.stderr)
        return 2
    if args.leads and not args.catalog:
        print("--leads needs --catalog: a lead is about an attribute or a binding", file=sys.stderr)
        return 2
    packets = packets_directory(args)
    if isinstance(packets, int):
        return packets
    confirmations = load_confirmations(args, directory.parent / CONFIRMATIONS_DIRECTORY)
    if isinstance(confirmations, int):
        return confirmations
    lookups = _value_lookups(args.lineage, args.schema) if args.lineage else None
    if isinstance(lookups, int):
        return lookups
    cards = _table_cards(args.tables)
    if isinstance(cards, int):
        return cards
    column_types = column_types_of(cards) if cards is not None else None
    extra = _profile_inputs(args)
    if isinstance(extra, int):
        return extra
    documents, skipped = _renderable_documents(directory)
    if not documents:
        print(f"no table-semantics/1 document under {directory}", file=sys.stderr)
        return 1
    if args.only:
        documents = _only(documents, args.only)
        if isinstance(documents, int):
            return documents
    digest = digest_tables(documents, catalog, lookups=lookups, column_types=column_types,
                           column_texts=_column_texts(documents, packets, extra))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / DIGEST_JSON).write_text(
        json.dumps(digest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / DIGEST_MD).write_text(render_digest_markdown(digest), encoding="utf-8")
    print(f"Digested {len(digest['tables'])} table(s) (skipped={skipped}) -> {out}")
    if extra is not None:
        ontology = build_ontology(catalog) if catalog is not None else None
        write_profile_digest(out, [entry["table"] for entry in digest["tables"]], ontology, *extra)
    if args.leads:
        measured = measured_keys(catalog, extra[0]) if extra is not None else None
        _write_leads(out, answering_leads(digest, documents, catalog, column_comments_of(cards or {}), measured,
                                          columns_without_a_number(extra[0]) if extra is not None else None))
    warn_unfit(documents, packets, confirmations=confirmations)
    if lookups is not None:
        written = lookups["tables"]
        sources = [entry["table"] for entry in digest["tables"] if entry.get("kind") == "source"]
        unwritten = [entry["table"] for entry in digest["tables"]
                     if entry["table"] not in written and entry["table"] not in sources]
        print(
            f"  lineage: {len(unwritten)} table(s) with no writing statement in the lineage"
            + (f" ({', '.join(unwritten)})" if unwritten else "")
        )
        # A source document over a table the lineage now writes (a later batch added its
        # task) is stale, not expected: it says no task writes the table.
        stale = [table for table in sources if table in written]
        sources = [table for table in sources if table not in written]
        if sources:
            print(f"  source tables: {len(sources)} (read only, expected: {', '.join(sources)})")
        if stale:
            print(f"  source documents over written tables: {len(stale)} ({', '.join(stale)}): "
                  "the lineage writes them now; rewrite each from its new packet")
    if "catalog" in digest:
        gaps = digest["catalog"]
        unbound = sum(len(columns) for columns in gaps["columns_without_binding"].values())
        print(
            f"  catalog {gaps['name']}: {len(gaps['tables_without_representation'])} table(s) "
            f"without a representation, {unbound} column(s) without a binding"
            + (f", {len(gaps['code_set_sources'])} code-set source table(s)"
               if gaps["code_set_sources"] else "")
        )
    return 1 if skipped else 0


def _column_texts(documents: list[dict], packets: Path | None, extra) -> dict:
    """``{db.table: {column: [text, ...]}}``: each column's comment and long description, from the
    packets and the platform's profiles."""
    from .cli_semantic import _read_packet

    found: dict[str, dict[str, list[str]]] = {}
    for table in (bare_table(document["table"]) for document in documents):
        said = found.setdefault(table, {})
        packet = (_read_packet(packets, table) if packets is not None else None) or {}
        profile = next((p for t, p in (extra[0] if extra else {}).items() if bare_table(t) == table), {})
        for column in [*((packet.get("target") or {}).get("columns") or []), *(profile.get("columns") or [])]:
            name = str(column.get("name") or column.get("column") or "").lower()
            said.setdefault(name, []).extend(column[k] for k in ("comment", "description") if column.get(k))
    return found


def _profile_inputs(args: argparse.Namespace):
    """``(profiles, glossary, dictionary)`` for --table-profiles, None without it, or exit 2."""
    from .semantics.packet_profile import ProfileError, load_table_profiles
    from .semantics.schema import CODE_DICTIONARY_FORMAT, schema_errors

    if not args.table_profiles:
        if args.glossary or args.dictionary:
            print("--glossary and --dictionary are read only with --table-profiles", file=sys.stderr)
            return 2
        return None
    try:
        profiles = load_table_profiles(args.table_profiles)
    except ProfileError as error:
        print(str(error), file=sys.stderr)
        return 2
    loaded = []
    for flag, path in (("--glossary", args.glossary), ("--dictionary", args.dictionary)):
        if not path:
            loaded.append(None)
            continue
        try:
            loaded.append(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError) as error:
            print(f"{flag}: {error}", file=sys.stderr)
            return 2
    if loaded[1] is not None:
        errors = schema_errors(loaded[1], CODE_DICTIONARY_FORMAT)
        if errors:
            print(f"--dictionary: not {CODE_DICTIONARY_FORMAT}: {errors[0]}", file=sys.stderr)
            return 2
    return profiles, loaded[0], loaded[1]


def measured_keys(catalog, profiles) -> dict:
    """``{db.table: key_uniqueness}``: what the platform measured of each grain of ``catalog``."""
    from .render.catalog_profile_evidence import attach_profile_evidence

    evidence = attach_profile_evidence(build_ontology(catalog), profiles).get("evidence") or {}
    return {bare_table(table): entry["key_uniqueness"] for table, entry in (evidence.get("representations") or {}).items()
            if entry.get("key_uniqueness")}


def write_profile_digest(out: Path, tables, ontology, profiles, glossary, dictionary) -> None:
    """``profile-digest.json`` / ``.md`` of ``tables`` against the built ``ontology`` (or None)."""
    from .render.profile_digest import profile_digest, render_profile_digest

    found = profile_digest(tables, profiles, ontology=ontology, glossary=glossary, dictionary=dictionary)
    (out / PROFILE_DIGEST_JSON).write_text(json.dumps(found, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / PROFILE_DIGEST_MD).write_text(render_profile_digest(found), encoding="utf-8")
    counts = {kind: sum(1 for c in found["relation_candidates"] if c["class"] == kind)
              for kind in ("direct", "self", "via", "gap", "unmapped")}
    print(
        f"  profile digest: {len(found['profiles_matched'])} of {len(tables)} table(s) profiled; "
        + ", ".join(f"{kind} {n}" for kind, n in counts.items())
        + f"; missing tables {len(found['missing_tables'])}, codeable columns {len(found['codeable_columns'])}, "
        f"unlisted values in {len(found['unlisted_values'])} column(s), "
        f"multi-code cells {len(found['multi_code_cells'])}"
    )


def _write_leads(out: Path, leads: dict) -> None:
    (out / LEADS_JSON).write_text(json.dumps(leads, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / LEADS_MD).write_text(render_leads_markdown(leads), encoding="utf-8")
    print(
        f"  leads: {len(leads['names'])} attribute(s) worded otherwise, {len(leads['alike'])} name(s) shared by "
        f"measures, {len(leads['repeats'])} table(s) whose measures may repeat -> {out / LEADS_MD}"
    )


def _table_cards(path: str | None):
    """The ``--tables`` document, None without it, or the exit code."""
    from .cli import _load_corpus_document
    from .render.table_cards import DOC_FORMAT as TABLES_DOC_FORMAT

    return _load_corpus_document(path, "--tables", TABLES_DOC_FORMAT)


def _value_lookups(lineage: str, schema_path: str | None):
    """What ``--lineage`` adds to the digest's columns, or the exit code of a bad flag.

    The corpus walk is the one every corpus command uses. Which constant comparisons pick
    partitions is the packet's rule (``partition_column``): the schema's partition
    columns first; failing that, a ``dt``/``ds``/``pt``/``p_date`` comparison on a table
    the schema -- or, without ``--schema``, the lineage -- marks partitioned.
    """
    from .cli import _discover_lineage_documents, _load_contract_documents
    from .metadata.schema_metadata import (
        load_schema_sources,
        partition_columns_for_table,
        table_details_for_table,
    )
    from .render.value_lookups import column_lookups, partitioned_tables
    from .semantics.packet_facts import partition_column

    found = _discover_lineage_documents(lineage)
    if isinstance(found, int):
        return found
    loaded = _load_contract_documents(*found, None, "catalog digest")
    if isinstance(loaded, int):
        return loaded
    documents = [item.document for item in loaded.documents]
    schema = None
    if schema_path:
        try:
            schema = load_schema_sources([schema_path])
        except (OSError, ValueError) as error:
            print(f"--schema: {error}", file=sys.stderr)
            return 2
    flags = partitioned_tables(documents)

    def metadata(table: str) -> dict:
        if schema is not None:
            columns = partition_columns_for_table(schema, table)
            details = table_details_for_table(schema, table)
            if columns or details:
                return {"partition_columns": columns, "partitioned": details.get("is_partitioned")}
        return {"partitioned": flags.get(table)}

    def is_partition(reference: str, conjunct: str) -> bool:
        return partition_column(reference, conjunct, metadata)[0] is True

    return column_lookups(documents, is_partition=is_partition)


def _only(documents: list[dict], only: list[str]):
    wanted = {bare_table(name) for name in only}
    found = {bare_table(document["table"]) for document in documents}
    missing = sorted(wanted - found)
    if missing:
        print(f"--only: no document for {', '.join(missing)}", file=sys.stderr)
        return 1
    return [document for document in documents if bare_table(document["table"]) in wanted]


# ------------------------------------------------------------------ merge


def run_merge(args: argparse.Namespace) -> int:
    fragments = _read_fragments(args.fragments)
    if isinstance(fragments, int):
        return fragments
    base = Path(args.base)
    try:
        catalog = load_catalog(base)
    except CatalogError as error:
        print(f"catalog merge: {error}", file=sys.stderr)
        return 2
    out = base if args.in_place else Path(args.out)
    if not args.in_place and _refuse_out(base, out):
        return 2
    problems = base_problems(catalog)
    if problems:
        for finding in problems:
            print(f"error   {finding.render()}", file=sys.stderr)
        print("catalog merge: nothing merged -- fix the base catalog first", file=sys.stderr)
        return 1
    result = merge_fragments(catalog, fragments)
    if getattr(args, "atomic", False):
        return _merge_atomically(catalog, base, out, result, len(fragments))
    if out != base:
        shutil.copytree(base, out, ignore=shutil.ignore_patterns(".*"), dirs_exist_ok=True)
    write_documents(catalog, out, result.changed)
    print(_merge_summary(len(fragments), out, result))
    return _report_merged(load_catalog(out), result)


def _report_merged(merged, result) -> int:
    report = validate_catalog(merged)
    print(render_summary(report))
    print(render_coverage(table_coverage(merged, result.tables)))
    return 0 if result.ok and report.ok else 1


def _merge_atomically(catalog, base: Path, out: Path, result, count: int) -> int:
    """D4: merge into a staging copy beside ``out``, validate it, and only a clean result
    reaches ``out`` -- the changed files replaced one by one for ``--in-place``, the whole
    staged directory moved for ``--out``. Anything less writes nothing at all."""
    out_parent = out.resolve().parent
    out_parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{out.name}.merge-", dir=out_parent))
    try:
        shutil.copytree(base, stage, ignore=shutil.ignore_patterns(".*"), dirs_exist_ok=True)
        write_documents(catalog, stage, result.changed)
        print(_merge_summary(count, out, result))
        code = _report_merged(load_catalog(stage), result)
        if code != 0:
            print(f"catalog merge: --atomic: nothing written to {out}", file=sys.stderr)
            return code
        if out == base:
            for file in sorted(result.changed):
                (out / file).parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / file, out / file)
        else:
            if out.exists():
                out.rmdir()  # `_refuse_out` already proved it empty
            os.replace(stage, out)
        return code
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _read_fragments(paths: list[str]):
    """``[(file, fragment)]`` in order, or the exit code: 2 unreadable, 1 not the schema."""
    fragments = []
    for name in paths:
        try:
            fragments.append((name, json.loads(Path(name).read_text(encoding="utf-8"))))
        except (OSError, ValueError) as error:
            print(f"catalog merge: {name}: not a readable JSON document ({error})", file=sys.stderr)
            return 2
    findings = [finding for name, data in fragments for finding in check_fragment(data, name)]
    for finding in findings:
        print(f"error   {finding.render()}", file=sys.stderr)
    if findings:
        print("catalog merge: nothing merged -- fix the fragment(s) first", file=sys.stderr)
        return 1
    return fragments


def _refuse_out(base: Path, out: Path) -> bool:
    base_path, out_path = base.resolve(), out.resolve()
    if out_path == base_path:
        message = "--out is the base catalog; pass --in-place to write into it"
    elif base_path in out_path.parents:
        message = "--out is inside the base catalog; choose a directory outside it"
    elif out.exists() and (not out.is_dir() or any(out.iterdir())):
        message = f"--out {out} is not empty; choose a new or empty directory"
    else:
        return False
    print(f"catalog merge: {message}", file=sys.stderr)
    return True


def _merge_summary(count: int, out: Path, result) -> str:
    added = ", ".join(f"{kind}={result.added[kind]}" for kind in KINDS if result.added[kind])
    lines = [
        f"Merged {count} fragment(s) into {out}: added {added or 'nothing'}; "
        f"{result.unchanged} unchanged; {len(result.conflicts)} conflict(s), "
        f"{len(result.errors)} unknown concept(s)"
    ]
    if result.changed:
        lines.append(f"  files written: {', '.join(sorted(result.changed))}")
    lines += [f"conflict {finding.render()}" for finding in result.conflicts]
    lines += [f"error   {finding.render()}" for finding in result.errors]
    lines += [f"note    ({group}) {note}" for group, note in result.notes]
    return "\n".join(lines)
