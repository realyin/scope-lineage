"""``scope-lineage catalog probes``: ``generate`` read-only data checks of a built catalog,
``record`` what a person got back when running them.

This is where the catalog meets the material packets and the query checks: the
``catalog`` package plans the probes from the catalog alone and writes their SQL over the
table facts handed to it; the facts (columns, types, partition columns) are read here from
the packets, and every query is checked here with ``semantics.probes.check_query`` (C1
parses, C2 read-only, C3 reads only its tables, C4 partitions, C5 outputs no identifier or
sensitive column, C6 bounded) before it is written. A query that fails is not written; it
is listed in ``skipped`` as ``failed_static_check``.

``drop-stale`` removes the observations the catalog no longer resolves (``stale``).

``record`` takes each result in the form ``semantic probes`` results use (``sql_id, status,
run_on, bizdate, sql_executed, columns, rows, note``) and adds it to the catalog's
``observations.json`` only when ``sql_executed`` is the probe's SQL with its placeholders
filled -- every date placeholder with the same day, whatever its format -- the columns are
the probe's, no cell has a contact shape and the counts are consistent. Nothing is ever run.
Exit codes: 0 done, 1 a result refused, 2 an input could not be read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from .catalog.loader import load_catalog
from .catalog.model import CatalogError
from .catalog.observations import (
    OBSERVATIONS_FILE,
    add_observation,
    dump,
    entries,
    result_of,
    splits_partitions,
    stated_observations,
)
from .catalog.probes import ATTRIBUTE_CATEGORIES, KINDS, PROBES_FORMAT, SKIPPED_ONLY, \
    WARNING_CATEGORIES, TableFacts, _View, attribute_category, generate, identifier_columns, \
    tables_read
from .catalog.report_probes import REPORT_KINDS
from .catalog.structure import schema_findings
from .catalog.validate import validate_catalog
from .redaction import redact
from .semantics.names import bare_table
from .semantics.probe_results import ResultRefused, filled_placeholders, normal_sql, read_result
from .semantics.probes import QueryItem, Sensitive, check_query, parse_sensitive

PROBES_SCHEMA = "catalog-probes"
EXAMPLE_DATE = "20000101"
_DATE_PARTITION = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(?:=([A-Za-z_][A-Za-z0-9_]*))?")
_INTEGER = re.compile(r"[0-9]+")


def add_probes_parser(actions) -> None:
    probes = actions.add_parser(
        "probes",
        help="Generate read-only data checks of a built catalog; record their results",
    )
    steps = probes.add_subparsers(dest="probes_action", required=True)
    gen = steps.add_parser(
        "generate",
        help="Write catalog-probes/1: one checked SELECT per code column, foreign identifier, "
             "grain, identifier spelled another way, looked-up code column, attribute bound "
             "twice, and report row column and total the data can check (nothing is run)",
    )
    gen.add_argument("ontology", help="An ontology.json written by `catalog build`")
    gen.add_argument("--packets", required=True,
                     help="The --out of `semantic packet`: columns, types, partition columns")
    gen.add_argument(
        "--date-partition", action="append", required=True, metavar="COLUMN[=PLACEHOLDER]",
        help="A partition column holding the load date, read for one day; filtered on "
             "'${COLUMN}' (or '${PLACEHOLDER}'). Repeat per column; other partition columns "
             "are read whole")
    gen.add_argument("--kind", action="append", choices=KINDS + SKIPPED_ONLY,
                     help="Only these kinds (unique: listed in skipped only)")
    gen.add_argument("--table", action="append", help="Only probes about these tables")
    gen.add_argument("--relation", action="append",
                     help="Only reference and fanout probes of columns carrying these relations")
    gen.add_argument("--attribute-category", action="append", choices=ATTRIBUTE_CATEGORIES,
                     help="Only agreement probes of attributes of these categories (other kinds "
                          "kept); validation warns on descriptive and time only")
    gen.add_argument("--table-prefix", help="Written before every table name (a platform catalog)")
    gen.add_argument("--sensitive", help="A sensitive-column list (one name or db.table.column "
                                         "per line): never output")
    gen.add_argument("--out", required=True, help="The catalog-probes/1 file to write")
    rec = steps.add_parser(
        "record",
        help="Add platform results of catalog probes to the catalog's observations.json",
    )
    rec.add_argument("directory", help="The catalog directory (holds catalog.yaml)")
    rec.add_argument("--probes", required=True, help="The catalog-probes/1 file the queries came from")
    rec.add_argument("--by", required=True, help="Who ran the queries")
    rec.add_argument("results", nargs="+", help="Result JSON files, one result object each")
    drop = steps.add_parser(
        "drop-stale",
        help="Remove the observations the catalog no longer resolves (stale) from "
             "observations.json, listing each",
    )
    drop.add_argument("directory", help="The catalog directory (holds catalog.yaml)")


def run_probes(args: argparse.Namespace) -> int:
    if args.probes_action == "generate":
        return _generate(args)
    if args.probes_action == "drop-stale":
        return _drop_stale(args)
    return _record(args)


# ------------------------------------------------------------------ generate


def _generate(args: argparse.Namespace) -> int:
    try:
        raw = Path(args.ontology).read_bytes()
        document = json.loads(raw)
    except (OSError, ValueError) as error:
        print(f"cannot read {args.ontology}: {error}", file=sys.stderr)
        return 2
    if not isinstance(document, dict) or document.get("doc_format") != "ontology-json/3":
        print(f"{args.ontology} is not an ontology-json/3 document", file=sys.stderr)
        return 2
    packets = Path(args.packets)
    if not packets.is_dir():
        print(f"--packets does not exist: {packets}", file=sys.stderr)
        return 2
    dates = _dates(args.date_partition)
    if isinstance(dates, str):
        print(dates, file=sys.stderr)
        return 2
    sensitive = Sensitive()
    if args.sensitive:
        try:
            sensitive, problems = parse_sensitive(Path(args.sensitive).read_text(encoding="utf-8"))
        except OSError as error:
            print(f"cannot read {args.sensitive}: {error}", file=sys.stderr)
            return 2
        if problems:
            print("\n".join(f"{args.sensitive}: {p}" for p in problems), file=sys.stderr)
            return 2
    facts, sources = table_facts(packets, document)
    try:
        probes, skipped = generate(
            document, facts, dates, kinds=args.kind or KINDS + SKIPPED_ONLY, tables=args.table,
            relations=args.relation, prefix=args.table_prefix,
            categories=args.attribute_category)
    except ValueError as error:
        print(f"catalog probes: {error}", file=sys.stderr)
        return 1
    identifiers = identifier_columns(document)
    items = []
    for probe in probes:
        item = probe.item()
        failures = static_failures(item, facts, dates, sensitive, identifiers)
        if failures:
            skipped.append({"kind": item["kind"], "about": item["about"],
                            "reason": "failed_static_check", "detail": "; ".join(failures)})
            continue
        item["facts"] = {t: sources[t] for t in tables_read(item["kind"], item["about"])}
        items.append(item)
    out = {
        "doc_format": PROBES_FORMAT,
        "tool": f"scope-lineage {_version()}",
        "ontology": {"sha256": hashlib.sha256(raw).hexdigest()},
        "date_partitions": {column: f"${{{name}}}" for column, name in sorted(dates.items())},
        "table_prefix": args.table_prefix,
        "items": items,
        "skipped": skipped,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    counts: dict[str, int] = {}
    for item in items:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    view = _View(document)
    unjudged = sum(1 for item in items if item["kind"] == "agreement"
                   and attribute_category(view, item["about"]) not in WARNING_CATEGORIES)
    shown = ", ".join(f"{kind} {counts.get(kind, 0)}"
                      + (f" ({unjudged} recorded only, never warned on)"
                         if kind == "agreement" and unjudged else "")
                      for kind in KINDS
                      if kind not in REPORT_KINDS or document.get("reports"))
    print(f"Wrote {len(items)} probe(s) ({shown}), {len(skipped)} skipped -> {args.out}")
    return 0


def _version() -> str:
    from .cli import _package_version

    return _package_version()


def _dates(specs: list[str]) -> dict[str, str] | str:
    found = {}
    for spec in specs:
        match = _DATE_PARTITION.fullmatch(spec.strip())
        if match is None:
            return f"--date-partition {spec!r} is not COLUMN or COLUMN=PLACEHOLDER"
        found[match[1].lower()] = match[2] or match[1].lower()
    return found


def table_facts(packets: Path, document: dict) -> tuple[dict[str, TableFacts], dict[str, str]]:
    """Per table: columns, types and partition columns -- from its own packet, else from an
    input entry of another packet, else from the catalog (columns bound, no types).

    Partitions are known only where metadata says them: a packet target's partition columns
    (its schema's or its INSERT's), or -- when it has none -- its schema saying so (a target
    read from lineage or fields alone, with no partition column, is not known); an input's
    ``partition_columns``, or ``partitioned: false``; never from the catalog, whose
    ``time_role: partition`` bindings need not name every partition column."""
    facts: dict[str, TableFacts] = {}
    sources: dict[str, str] = {}
    inputs: dict[str, TableFacts] = {}
    for path in sorted(packets.glob("*/packet.json")):
        try:
            packet = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        target = packet.get("target") or {}
        columns = target.get("columns") or []
        table = bare_table(target.get("table") or packet.get("table"))
        partitions = frozenset(str(c["name"]).lower() for c in columns if c.get("partition"))
        if not partitions and target.get("metadata_source") != "schema":
            partitions = None  # no schema said the table is not partitioned
        facts[table] = TableFacts({str(c["name"]).lower(): c.get("type") for c in columns},
                                  partitions)
        sources[table] = "packet"
        for entry in packet.get("inputs") or []:
            name = bare_table(entry.get("table"))
            if name in inputs or not entry.get("columns"):
                continue
            listed = entry.get("partition_columns") or []
            if listed:
                known = frozenset(str(c).lower() for c in listed)
            else:  # partitioned: true with no column named says no column
                known = frozenset() if entry.get("partitioned") is False else None
            inputs[name] = TableFacts(
                {str(c["name"]).lower(): c.get("type") for c in entry["columns"]}, known)
    for name, found in inputs.items():
        if name not in facts:
            facts[name], sources[name] = found, "input"
    for representation in document.get("representations") or []:
        table = representation["table"]
        if table in facts:
            continue
        bindings = representation.get("bindings") or []
        facts[table] = TableFacts({b["column"].lower(): None for b in bindings}, None)
        sources[table] = "catalog"
    return facts, sources


def static_failures(item: dict, facts: dict[str, TableFacts], dates: dict[str, str],
                    sensitive: Sensitive, identifiers: dict[str, str]) -> list[str]:
    """The C1-C6 failures of one generated probe; [] when it passes."""
    query = QueryItem({"sql": item["sql"], "partitions": item["partitions"], "full_scan": None,
                       "shape": "value_set" if item["kind"] in ("code_values", "report_rows") else None})
    tables = {t: ({c: str(v or "string") for c, v in facts[t].columns.items()},
                  facts[t].partitions or frozenset())
              for t in tables_read(item["kind"], item["about"])}
    placeholders = {f"${{{name}}}": EXAMPLE_DATE for name in set(dates.values())}
    check_query(query, placeholders, tables, sensitive, identifiers,
                lambda names: f"{', '.join(names)} is not a table this probe reads")
    return [f"{f['check']} {f['message']}" for f in query.findings if f["level"] == "FAIL"]


# ------------------------------------------------------------------ record


def _record(args: argparse.Namespace) -> int:
    directory = Path(args.directory)
    try:
        catalog = load_catalog(directory)
    except CatalogError as error:
        print(f"catalog: {error}", file=sys.stderr)
        return 2
    try:
        raw = Path(args.probes).read_bytes()
        probes = json.loads(raw)
    except (OSError, ValueError) as error:
        print(f"cannot read {args.probes}: {error}", file=sys.stderr)
        return 2
    problems = schema_findings(PROBES_SCHEMA, probes, args.probes)
    if problems:
        for problem in problems[:5]:
            print(problem.render(), file=sys.stderr)
        return 2
    if catalog.observations is not None and schema_findings(
            "catalog-observations", catalog.observations.data, OBSERVATIONS_FILE):
        print(f"{directory / OBSERVATIONS_FILE} does not fit its schema; `catalog validate` "
              "says where", file=sys.stderr)
        return 2
    if redact(args.by) != args.by:
        print("--by has a contact shape: name who ran the queries, not how to reach them",
              file=sys.stderr)
        return 2
    items = {item["id"]: item for item in probes["items"]}
    observations = entries(catalog)
    refused = added = 0
    for path in args.results:
        try:
            result = read_result(Path(path).read_text(encoding="utf-8"))
        except (OSError, ResultRefused) as error:
            print(f"refused {path}: {error}", file=sys.stderr)
            refused += 1
            continue
        observation = observation_of(items, result, probes["tool"], args.by)
        if isinstance(observation, str):
            print(f"refused {path}: {observation}", file=sys.stderr)
            refused += 1
            continue
        try:
            observations, new = add_observation(observations, observation)
        except ValueError as error:
            print(f"refused {path}: {error}", file=sys.stderr)
            refused += 1
            continue
        added += new
        print(f"{'recorded' if new else 'already recorded'} {path}: {observation['probe']}")
    if added:
        (directory / OBSERVATIONS_FILE).write_text(dump(observations), encoding="utf-8")
    print(f"{added} observation(s) added to {directory / OBSERVATIONS_FILE}, {refused} refused")
    return 1 if refused else 0


def observation_of(items: dict[str, dict], result: dict, tool: str, by: str) -> dict | str:
    """The ``observations.json`` entry of one platform result, or why it is refused."""
    item = items.get(result["sql_id"])
    if item is None:
        return f"sql_id {result['sql_id']!r} is no probe of the probes file"
    if result["status"] != "ok":
        return f"status is {result['status']!r}: only an ok result says anything"
    values = filled_placeholders(item["sql"], result["sql_executed"])
    if values is None:
        return ("sql_executed is not the probe's SQL with its placeholders filled in: only the "
                "query generated and checked is read")
    days = {re.sub(r"[^0-9]", "", value) for value in values.values()}
    if "" in days:
        return (f"a date placeholder holds no digit ({', '.join(sorted(values.values()))}): "
                "fill it with the day read")
    if len(days) > 1:
        return ("the date placeholders hold different days "
                f"({', '.join(sorted(values.values()))}): every table is read the same day")
    if [str(c).lower() for c in result["columns"]] != item["columns"]:
        return (f"the result's columns are {', '.join(result['columns'])}; the probe outputs "
                f"{', '.join(item['columns'])}")
    for row in result["rows"]:
        for cell in row:
            if isinstance(cell, str) and not _INTEGER.fullmatch(cell) and redact(cell) != cell:
                return ("a cell has a contact shape: a result carries counts and codes, no "
                        "personal data")
    note = result["note"]
    if isinstance(note, str) and redact(note) != note:
        return "the note has a contact shape: it is kept in the catalog; write it without"
    body = result_of(item["kind"], result["rows"],
                     split=splits_partitions(item["about"], item["reads_all"]),
                     about=item["about"], columns=item["columns"])
    if isinstance(body, str):
        return body
    partitions = [{"table": p["table"], "column": p["column"],
                   "value": values.get(p["want"], p["want"]),
                   **({"op": p["op"]} if p.get("op") else {})} for p in item["partitions"]]
    return {
        "probe": item["id"], "kind": item["kind"], "about": item["about"],
        "sql": normal_sql(result["sql_executed"]), "partitions": partitions,
        "reads_all": item["reads_all"], "on": result["run_on"], "by": by, "tool": tool,
        "result": body, "note": result["note"],
    }


# ------------------------------------------------------------------ drop-stale


def _drop_stale(args: argparse.Namespace) -> int:
    """Remove the stale observations, listing each; the file is rewritten only when one
    goes. A catalog with errors is not judged: what is stale cannot be told."""
    directory = Path(args.directory)
    try:
        catalog = load_catalog(directory)
    except CatalogError as error:
        print(f"catalog: {error}", file=sys.stderr)
        return 2
    report = validate_catalog(catalog)
    if report.errors:
        print(f"the catalog has {len(report.errors)} error(s); `catalog validate` lists them. "
              "Which observation is stale is judged on a catalog without errors",
              file=sys.stderr)
        return 2
    stated = stated_observations(catalog)
    kept = [o for o in stated if o["state"] == "current"]
    dropped = [o for o in stated if o["state"] == "stale"]
    for observation in dropped:
        about = observation["about"]
        what = ".".join(part for part in (about.get("table"), about.get("column")) if part)
        print(f"dropped {observation['probe']} ({observation['kind']} on {what}, run "
              f"{observation['on']}): {observation['stale_because']}")
    if dropped:
        drop = {"state", "stale_because"}
        (directory / OBSERVATIONS_FILE).write_text(
            dump([{k: v for k, v in o.items() if k not in drop} for o in kept]), encoding="utf-8")
    print(f"{len(dropped)} stale observation(s) dropped, {len(kept)} kept in "
          f"{directory / OBSERVATIONS_FILE}")
    return 0
