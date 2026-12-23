"""The ``scope-lineage glossary`` subcommand: parser and runner.

Kept out of ``cli.py`` for the same reason ``cli_tables`` is: ``glossary``'s unit of work
is the *corpus*, not the document. It reads every ``lineage.json`` under one root, builds
one semantic profile per task, and publishes what the tasks together say about each
column name -- the comments the warehouse carries for it and the constants the SQL
compares it against. The shared walk (``cli._discover_lineage_documents`` /
``cli._load_contract_documents``) is imported inside the runner so this module can be
imported from ``cli`` without a cycle.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .render.glossary_dictionary import apply_dictionary
from .corpus_cache import add_incremental_arguments, open_cache, project_profile
from .render.glossary import (
    PROFILE_FIELDS_READ,
    build_glossary,
    render_glossary_markdown,
)
from .render.glossary_template import (
    TEMPLATE_TOP_DEFAULT,
    build_overrides_template,
    render_overrides_template_markdown,
)


def add_glossary_parser(subcommands) -> None:
    glossary_cmd = subcommands.add_parser(
        "glossary",
        help=(
            "Aggregate a corpus of Core artifacts into one term / value dictionary: "
            "glossary.json and glossary.md"
        ),
    )
    glossary_cmd.add_argument(
        "--lineage",
        required=True,
        help="One lineage.json file, or a directory searched recursively for lineage.json",
    )
    glossary_cmd.add_argument(
        "--out",
        help=(
            "Directory for glossary.json and glossary.md. Required, including with "
            "--template: the form is ranked from the dictionary written here"
        ),
    )
    glossary_cmd.add_argument(
        "--overrides",
        help=(
            "A reviewed glossary.overrides.json: confirmed meanings for column names "
            "and for column='VALUE' pairs. Keys that match nothing are reported under "
            "overrides_applied.unmatched rather than dropped"
        ),
    )
    glossary_cmd.add_argument(
        "--ontology",
        help=(
            "An ontology.json written by `scope-lineage ontology`. Optional, and "
            "additive: the dictionary then also publishes concept_terms[] (one entry "
            "per concept attribute, its term facts merged across the concept's "
            "representation tables), accepts the overrides key "
            "concept:<id>.<attribute>=<value>, and asks one form section per concept "
            "attribute instead of one per table. Without it nothing changes"
        ),
    )
    glossary_cmd.add_argument(
        "--dictionary",
        help=(
            "An owner's code dictionary (code-dictionary/1, e.g. written by the ontology "
            "skill's enum_csv_to_dictionary.py). Optional, and additive: the glossary then "
            "also publishes dictionary_applied -- which set explains which column, bound "
            "by shared values, with ties, misses and conflicts listed. No value's meaning "
            "changes. Without it nothing changes"
        ),
    )
    glossary_cmd.add_argument(
        "--table-profiles",
        help=(
            "A directory of table-profile/1 files. Only read with --dictionary: a "
            "column's measured values count as known values when binding a set"
        ),
    )
    glossary_cmd.add_argument(
        "--template",
        help=(
            "Also write a fill-in glossary.overrides.template.md at this path, plus the "
            "same-named .json: the corpus's most-used unexplained values, with an empty "
            "meaning each. Fill it in and pass the .json back as --overrides. Needs "
            "--out as well -- the form is a ranking OF the dictionary, not a "
            "replacement for it. A path ending in .json names the data file and the "
            "form goes beside it as .md"
        ),
    )
    glossary_cmd.add_argument(
        "--template-top",
        type=int,
        default=TEMPLATE_TOP_DEFAULT,
        help=(
            "How many values the --template form asks about; 0 asks about every "
            f"askable value (default: {TEMPLATE_TOP_DEFAULT})"
        ),
    )
    glossary_cmd.add_argument(
        "--format",
        default="json,md",
        help="Comma-separated output formats: json, md (default: json,md)",
    )
    add_incremental_arguments(glossary_cmd)


def formats(value: str | None) -> set[str]:
    return {name.strip() for name in (value or "json,md").split(",") if name.strip()}


def load_overrides(path: str | None, flag: str = "--overrides", label: str = "overrides"):
    """The reviewed overrides document, or the exit code when it cannot be read.

    ``flag`` is the argument the path came from, so a corpus with two reviewed files --
    ``--overrides`` for the table level and ``--concept-overrides`` for the concept
    layer -- says which of the two a reviewer mistyped. ``label`` names what the file
    was supposed to be, for the one message that has to say it (N6 reads an
    ``ontology.json`` through the same three checks).
    """
    if not path:
        return None
    source = Path(path)
    if not source.is_file():
        print(f"{flag} file does not exist: {source}", file=sys.stderr)
        return 2
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except ValueError as error:
        print(f"{source}: not valid JSON ({error})", file=sys.stderr)
        return 2
    if not isinstance(document, dict):
        print(f"{source}: {label} must be a JSON object", file=sys.stderr)
        return 2
    return document


def run_glossary(args: argparse.Namespace) -> int:
    from .cli import _discover_lineage_documents, _load_contract_documents

    if not getattr(args, "out", None):
        print(
            "--out is required: glossary writes glossary.json and glossary.md there, "
            "and --template ranks its form from that dictionary",
            file=sys.stderr,
        )
        return 2
    if _template_over_the_dictionary(args):
        return 2
    overrides = load_overrides(getattr(args, "overrides", None))
    if isinstance(overrides, int):
        return overrides
    ontology = load_overrides(
        getattr(args, "ontology", None), "--ontology", "an ontology document"
    )
    if isinstance(ontology, int):
        return ontology
    dictionary = _load_dictionary(args)
    if isinstance(dictionary, int):
        return dictionary
    found = _discover_lineage_documents(args.lineage)
    if isinstance(found, int):
        return found
    loaded = _load_contract_documents(*found, args.out, "glossary builder")
    if isinstance(loaded, int):
        return loaded
    documents = loaded.documents

    out_dir, root = Path(args.out), str(Path(args.lineage))
    # Q7: the corpus path is deliberately not in the digest. ``artifact_root`` lands on
    # the corpus-level document, which is rebuilt every run; the per-task facts under it
    # are the same facts wherever the task was parsed, which is what lets a second corpus
    # borrow them (``--cache-from``).
    options = [overrides, ontology, args.format, args.template, args.template_top]
    if dictionary is not None:
        options.append(dictionary)
    cache = open_cache(args, out_dir, found[1], "glossary", options, fields=[PROFILE_FIELDS_READ])
    try:
        glossary = build_glossary(
            [item.document for item in documents],
            artifact_root=root,
            overrides=overrides,
            profiles=_profiles(documents, cache),
            ontology=ontology,
        )
    except ValueError as error:
        print(f"{args.lineage}: {error}", file=sys.stderr)
        return 1
    if dictionary is not None:
        apply_dictionary(glossary, dictionary[0], dictionary[1])
    chosen = formats(args.format)
    _write(out_dir, glossary, chosen)
    template = _write_template(glossary, args)
    cache.commit([f"glossary.{name}" for name in sorted(chosen)])
    _report(glossary, template, args, loaded.counters() + cache.counters())
    return 0


def _load_dictionary(args: argparse.Namespace):
    """``(dictionary, [profiles])`` for --dictionary, None without it, or the exit code."""
    from .semantics.packet_profile import ProfileError, load_table_profiles
    from .semantics.schema import schema_errors

    path = getattr(args, "dictionary", None)
    if getattr(args, "table_profiles", None) and not path:
        print("--table-profiles is only read with --dictionary", file=sys.stderr)
        return 2
    if not path:
        return None
    document = load_overrides(path, "--dictionary", "a code dictionary")
    if isinstance(document, int):
        return document
    errors = schema_errors(document, "code-dictionary/1")
    if errors:
        for error in errors[:5]:
            print(f"{path}: {error['at'] or '(document)'}: {error['message']}", file=sys.stderr)
        return 2
    profiles: list[dict] = []
    if getattr(args, "table_profiles", None):
        try:
            loaded = load_table_profiles(args.table_profiles)
        except ProfileError as error:
            print(str(error), file=sys.stderr)
            return 2
        profiles = [loaded[table] for table in sorted(loaded)]
    return document, profiles


def _profiles(documents, cache) -> list[dict]:
    """One semantic profile per document, from the fact cache when it is unchanged.

    The dictionary reads the profile the *document alone* proves, without diagnostics --
    the same profile ``build_glossary`` builds for itself -- so what is cached here is
    not interchangeable with what ``tables`` caches. The index's ``command`` says so.

    P2: what the builder is handed is the profile projected through
    ``glossary.PROFILE_FIELDS_READ``, cached or not, so a reused task and a recomputed
    one are the same shape and the two runs cannot drift apart.
    """
    from .render.semantic_profile import build_semantic_profile

    def build(item) -> dict:
        profile = build_semantic_profile(item.document)
        return {"profile": project_profile(profile, PROFILE_FIELDS_READ)}

    return [cache.facts(item, lambda item=item: build(item))["profile"] for item in documents]


def _report(
    glossary: dict,
    template: dict | None,
    args: argparse.Namespace,
    counters: str,
) -> None:
    applied = glossary["overrides_applied"]
    print(
        f"Collected {len(glossary['terms'])} term(s) and {len(glossary['values'])} "
        f"value observation(s) from {glossary['corpus']['task_count']} task(s) "
        f"(overrides terms={applied['terms']}, values={applied['values']}, "
        f"blank={applied['blank']}, unmatched={len(applied['unmatched'])}, "
        f"rejected={len(applied['rejected'])}, "
        f"ignored_fields={len(applied['ignored_fields'])}, "
        f"{counters})"
    )
    if "concept_terms" in glossary:
        summary = glossary["concept_terms_summary"]
        print(
            f"Hung {summary['attributes']} concept attribute(s) on "
            f"{summary['concepts']} placed concept(s), "
            f"{summary['attributes_spanning_multiple_tables']} of them spanning "
            f"2+ tables "
            f"(concept overrides applied_to="
            f"{sum(item['applied_to'] for item in applied['concept_expansions'])}, "
            f"unmatched={len(applied['concept_unmatched'])})"
        )
    if "dictionary_applied" in glossary:
        summary = glossary["dictionary_applied"]["summary"]
        print(
            f"Code dictionary: bound {summary['bound']} column(s), ambiguous "
            f"{summary['ambiguous']}, unbound {summary['unbound']}, name only "
            f"{summary['name_only']}; conflicts with the owner {summary['conflicts']}, "
            f"families {summary['families']}"
        )
        if not (summary["bound"] or summary["ambiguous"]):
            print(
                "warning: no set of the code dictionary shares a value with a column that its name "
                "matches: is this the dictionary of these tables?",
                file=sys.stderr,
            )
    if template is not None:
        print(
            f"Wrote a fill-in template of {template['generated']['value_count']} value(s) "
            f"across {template['generated']['column_count']} column(s) to {args.template}"
        )


def _write_template(glossary: dict, args: argparse.Namespace) -> dict | None:
    """WI-2.9 item C: the 取值含义 form, beside the dictionary it was ranked from.

    Two files under one ``--template`` path, because they are one artifact read two ways:
    the markdown is what a person fills in, the same-named JSON is what
    ``glossary --overrides`` reads back.
    """
    path = getattr(args, "template", None)
    if not path:
        return None
    markdown, data = _template_paths(Path(path))
    template = build_overrides_template(
        glossary, top=getattr(args, "template_top", TEMPLATE_TOP_DEFAULT)
    )
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(
        render_overrides_template_markdown(template, glossary), encoding="utf-8"
    )
    data.write_text(
        json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return template


def _template_over_the_dictionary(args: argparse.Namespace) -> bool:
    """Refuse a ``--template`` whose files are the dictionary's own (exit 2, nothing written).

    ``--template <out>/glossary.md`` wrote the form's data over ``<out>/glossary.json``, and
    ``<out>/glossary.json`` the form over ``glossary.md``. Compared resolved and without
    case, since a case-insensitive disk holds ``GLOSSARY.JSON`` and ``glossary.json`` as one.
    """
    path = getattr(args, "template", None)
    if not path:
        return False
    out_dir = Path(args.out).resolve()
    own = {str(out_dir / name).lower() for name in ("glossary.json", "glossary.md")}
    clash = [
        str(item) for item in _template_paths(Path(path)) if str(item.resolve()).lower() in own
    ]
    if clash:
        print(
            f"--template {path} would overwrite the dictionary's own {', '.join(clash)}; "
            "name the form something else",
            file=sys.stderr,
        )
    return bool(clash)


def _template_paths(path: Path) -> tuple[Path, Path]:
    """``(markdown, json)`` for a ``--template`` path; the two are never the same file.

    A path ending in ``.json`` names the data file, so the form goes beside it as ``.md``;
    writing the form to the path first let the JSON overwrite it. The suffix is compared
    without case, since ``T.JSON`` and ``T.json`` are one file on a case-insensitive disk.
    """
    if path.suffix.lower() == ".json":
        return path.with_suffix(".md"), path.with_suffix(".json")
    return path, path.with_suffix(".json")


def _write(out_dir: Path, glossary: dict, selected: set) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if "json" in selected:
        (out_dir / "glossary.json").write_text(
            json.dumps(glossary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if "md" in selected:
        (out_dir / "glossary.md").write_text(
            render_glossary_markdown(glossary), encoding="utf-8"
        )
