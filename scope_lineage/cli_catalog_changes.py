"""``scope-lineage catalog changes preview|apply|undo|log|replay``: the catalog's ledger.

``RUN/merged/`` stays the source of truth; these commands are how a person's or an agent's
correction gets into it with a record of who asked, when, why and on what basis, a way back,
and a way to survive merging the drafts again. The work is in ``catalog.changes``
(what a change does), ``catalog.change_replay`` and ``catalog.change_store`` (the files);
this module reads options and prints.

Exit codes: 0 done (preview: apply would do it; replay: nothing left to decide); 1 refused
-- the change is not valid, would break the catalog, was touched since, or has conflicts --
and nothing written (log: no change of that object); 2 an input could not be read or
written, or another command holds the ledger.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ACTIONS = ("preview", "apply", "undo", "log", "replay")


def add_changes_parser(actions) -> None:
    changes = actions.add_parser(
        "changes",
        help=(
            "Edit a run's merged catalog through a ledger (catalog-changes/1 in RUN/changes/): "
            "preview, apply, undo, log, and replay after the drafts were merged again"
        ),
    )
    steps = changes.add_subparsers(dest="changes_action", required=True)
    for name, text in (
        ("preview", "Say what a change would do and who refers to what it touches; writes nothing"),
        ("apply", "Apply a change to RUN/merged/ and record it: whole, or not at all"),
    ):
        step = steps.add_parser(name, help=text)
        _add_run(step)
        step.add_argument("change", help="A catalog-changes/1 file (by, reason, basis, ops), or - for stdin")
        step.add_argument(
            "--table-profiles", metavar="DIR",
            help="table-profile/1 files (default: RUN/inputs/profiles when there): a change on material may say that "
                 "nothing repeats (repeats_over: []) only where the key was measured unique or the SQL proves the grain",
        )
        _add_json(step)
    undo = steps.add_parser(
        "undo", help="Take one change back by a further change; refused when a later change touched the same thing",
    )
    _add_run(undo)
    undo.add_argument("seq", type=_sequence, help="The change's number, as `log` prints it")
    _add_who(undo, reason_required=True)
    undo.add_argument(
        "--basis", required=True, choices=("owner", "material"),
        help="Who or what says so; what the owner confirmed is taken back by the owner only",
    )
    undo.add_argument(
        "--evidence", action="append", default=[], metavar="TEXT",
        help="With --basis material: the document or table that shows it (repeatable)",
    )
    _add_preview(undo)
    _add_json(undo)
    log = steps.add_parser("log", help="List the changes, or those of one object: who, when, why, before and after")
    _add_run(log)
    log.add_argument(
        "object", nargs="?",
        help="An id, db.table, db.table.column, or a term: only its changes and those of what is inside it",
    )
    _add_json(log)
    replay = steps.add_parser(
        "replay",
        help=(
            "Put the recorded changes back after RUN/merged/ was merged again; lists what the "
            "new drafts say differently and writes nothing until each is decided"
        ),
    )
    _add_run(replay)
    _add_who(replay, reason_required=False)
    replay.add_argument(
        "--take-ledger", action="append", default=[], metavar="CONFLICT",
        help="Decide a listed conflict for the recorded change (repeatable; needs --reason)",
    )
    replay.add_argument(
        "--take-base", action="append", default=[], metavar="CONFLICT",
        help="Decide a listed conflict for the new drafts: the change ends there (repeatable; needs --reason)",
    )
    _add_preview(replay)
    _add_json(replay)


def _add_run(step) -> None:
    step.add_argument("run", help="The run directory: holds merged/ and, once something changed, changes/")


def _add_json(step) -> None:
    step.add_argument("--json", action="store_true", help="Print JSON instead of text")


def _add_preview(step) -> None:
    step.add_argument("--preview", action="store_true", help="Only say what would happen; writes nothing")


def _add_who(step, *, reason_required: bool) -> None:
    step.add_argument("--by", required=True, help="Who asks for it")
    step.add_argument("--reason", required=reason_required, help="Why")


def _sequence(text: str) -> int:
    """``3``, ``#3`` or ``chg-0003``."""
    try:
        return int(text.removeprefix("chg-").removeprefix("#"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a change number: {text!r}") from None


def run_changes(args: argparse.Namespace) -> int:
    from .catalog.model import CatalogError

    try:
        return {"preview": _preview, "apply": _apply, "undo": _undo, "log": _log, "replay": _replay}[
            args.changes_action
        ](args)
    except (CatalogError, OSError) as error:
        print(f"catalog changes {args.changes_action}: {error}", file=sys.stderr)
        return 2


# --- apply, preview, undo ----------------------------------------------------------------


def _draft(path: str):
    try:
        return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise OSError(f"{path}: not readable as JSON ({error})") from None


def _measure(args: argparse.Namespace):
    """Reads the platform's key measurements when asked; None when there are no profiles."""
    directory = Path(args.table_profiles) if args.table_profiles else Path(args.run) / "inputs" / "profiles"
    if not args.table_profiles and not directory.is_dir():
        return None

    def measure(catalog):
        from .cli_catalog_draft import measured_keys
        from .semantics.packet_profile import ProfileError, load_table_profiles

        try:
            return measured_keys(catalog, load_table_profiles(directory))
        except ProfileError as error:
            raise OSError(str(error)) from None

    return measure


def _preview(args: argparse.Namespace) -> int:
    from .catalog.change_store import run_change

    outcome = run_change(Path(args.run), _draft(args.change), preview=True, measure=_measure(args))
    return _tell(args, outcome, "Would change")


def _apply(args: argparse.Namespace) -> int:
    from .catalog.change_store import run_change

    return _tell(args, run_change(Path(args.run), _draft(args.change), measure=_measure(args)), "Applied")


def _undo(args: argparse.Namespace) -> int:
    from .catalog.change_store import run_undo

    said = {"by": args.by, "reason": args.reason, "basis": args.basis, "evidence": args.evidence}
    outcome = run_undo(Path(args.run), args.seq, said, preview=args.preview)
    return _tell(args, outcome, f"Undoing #{args.seq} would change" if args.preview else f"Undid #{args.seq}")


def _tell(args: argparse.Namespace, outcome, did: str) -> int:
    report = outcome.report
    for note in outcome.notes:
        print(f"note    {note}", file=sys.stderr)
    problems = [outcome.refusal] if outcome.refusal else report.problems
    if args.json:
        print(json.dumps({
            "ok": outcome.ok, "seq": outcome.seq, "effects": report.effects, "referrers": report.referrers,
            "problems": problems, **({"look_at": report.notes} if report.notes else {}),
        }, ensure_ascii=False, indent=2))
    else:
        if report.effects and (outcome.ok or did.endswith("change")):
            number = f" as #{outcome.seq}" if outcome.seq else ""
            print(f"{did}{number}: {len(report.effects)} object(s)")
            for line in _effect_lines(report.effects):
                print(line)
            for note in report.notes:
                print(f"  look at: {note}")
            if outcome.seq is None:
                for line in _referrer_lines(report.referrers):
                    print(line)
        elif outcome.seq:
            print(f"{did} as #{outcome.seq}: nothing in the catalog changes (a later change says the same)")
    if not outcome.ok:
        for problem in problems:
            print(f"refused {problem}", file=sys.stderr)
        print(f"catalog changes {args.changes_action}: nothing written", file=sys.stderr)
        return 1
    if outcome.seq and not args.json:
        print(f"  recorded in {Path(args.run) / 'changes'}; rebuild with `catalog build` to publish it")
    return 0


def _effect_lines(effects: list[dict]) -> list[str]:
    from .catalog.change_targets import canonical, label
    from .catalog.changes import short, sides

    lines = []
    for effect in effects:
        target = canonical(effect["target"])
        sign = {"added": "+", "removed": "-", "updated": "~"}[effect["change"]]
        origin = f" (was {label(canonical(effect['moved_from']))})" if "moved_from" in effect else ""
        lines.append(f"  {sign} {target['kind']} {label(target)}{origin}")
        if effect["change"] == "updated" or origin:
            for name, change in effect.get("fields", {}).items():
                before, after = sides(change)
                lines.append(f"      {name}: {short(before)} -> {short(after)}"
                             + (" (from the basis)" if change.get("mark") else ""))
        elif effect["item"].get("name") or effect["item"].get("definition"):
            lines.append(f"      {effect['item'].get('name') or effect['item'].get('definition')}")
    return lines


def _referrer_lines(referrers: list[dict]) -> list[str]:
    from .catalog.change_targets import canonical, label

    lines = [
        f"      {label(canonical(r['from']))} ({r['field']}) "
        f"{'refers to' if r['needs'] else 'mentions'} {r['to']}"
        for r in referrers
    ]
    return [f"  {len(lines)} reference(s) to what it touches:", *lines] if lines else []


# --- log ---------------------------------------------------------------------------------


def _log(args: argparse.Namespace) -> int:
    from .catalog.change_store import opened
    from .catalog.changes import ended_by, undone_by

    with opened(Path(args.run), writing=False) as (records, notes):
        pass
    for note in notes:
        print(f"note    {note}", file=sys.stderr)
    undone = undone_by(records)
    ended = ended_by(records)
    shown = [(record, _effects_of(record, args.object)) for record in records]
    if args.object:
        shown = [(record, effects) for record, effects in shown if effects or _decided(record, args.object)]
    if args.json:
        print(json.dumps({"object": args.object, "changes": [
            {**record, "effects": effects, **({"undone_by": undone[record["seq"]]} if record["seq"] in undone else {})}
            for record, effects in shown
        ]}, ensure_ascii=False, indent=2))
    elif not records:
        print("No change recorded.")
    else:
        for record, effects in shown:
            for line in _record_lines(record, effects, undone.get(record["seq"]), ended.get(record["seq"])):
                print(line)
    if args.object and not shown:
        print(f"catalog changes log: no recorded change of {args.object}", file=sys.stderr)
        return 1
    return 0


def _names(target: dict) -> set[str]:
    """What an object may be asked for by: its own names, and those of what holds it."""
    from .catalog.change_targets import canonical, label, parent_target

    out: set[str] = set()
    current: dict | None = canonical(target)
    while current is not None:
        out |= {label(current).lower(), str(current.get("term", label(current))).lower()}
        current = parent_target(current)
    return out


def _effects_of(record: dict, asked: str | None) -> list[dict]:
    return [e for e in record["effects"] if asked is None or asked.lower() in _names(e["target"])]


def _decided(record: dict, asked: str) -> bool:
    decisions = (record.get("replay") or {}).get("decisions", [])
    return any(asked.lower() in _names(decision["target"]) for decision in decisions)


def _record_lines(record: dict, effects: list[dict], undone: int | None, ended: int | None) -> list[str]:
    from .catalog.change_targets import canonical, label

    what = "replay" if "replay" in record else f"undo of #{record['undoes']}" if "undoes" in record else "change"
    basis = f", basis {record['basis']}" if "basis" in record else ""
    lines = [f"#{record['seq']} {record['at']} {what} by {record['by']}{basis}"
             + (f" -- undone by #{undone}" if undone else f" -- given up by replay #{ended}" if ended else ""), f"  why: {record['reason']}"]
    if record.get("evidence"):
        lines.append(f"  evidence: {'; '.join(record['evidence'])}")
    for redirect in record.get("redirects", []):
        lines.append(f"  {'merged' if redirect['op'] == 'merge' else 'moved'}: {redirect['from']} -> {redirect['to']}")
    for decision in (record.get("replay") or {}).get("decisions", []):
        side = "the recorded change" if decision["take"] == "ledger" else "the new drafts"
        name = label(canonical(decision["target"])) + (f"@{decision['field']}" if "field" in decision else "")
        lines.append(f"  decided for {side}: {name}")
    return lines + _effect_lines(effects)


# --- replay ------------------------------------------------------------------------------


def _replay(args: argparse.Namespace) -> int:
    from .catalog.change_store import run_replay

    if (args.take_ledger or args.take_base) and not args.reason:
        print("catalog changes replay: a decision needs --reason: why this side is right", file=sys.stderr)
        return 1
    said = {"by": args.by, "reason": args.reason or "put back after the drafts were merged again"}
    outcome = run_replay(Path(args.run), said, args.take_ledger, args.take_base, preview=args.preview)
    report = outcome.report
    for note in outcome.notes:
        print(f"note    {note}", file=sys.stderr)
    if args.json:
        print(json.dumps(_replay_json(outcome), ensure_ascii=False, indent=2))
    elif outcome.refusal is None and report.ok:
        for line in _replay_lines(outcome, args.preview):
            print(line)
    if outcome.ok:
        return 0
    if outcome.refusal:
        print(f"refused {outcome.refusal}", file=sys.stderr)
    else:
        conflicts = getattr(report, "conflicts", [])
        for conflict in conflicts:
            print(f"conflict {conflict.name}: {conflict.message}", file=sys.stderr)
        for problem in report.problems:
            print(f"refused {problem}", file=sys.stderr)
        if conflicts:
            print("  decide each: --take-ledger or --take-base with the name before the colon, and --reason",
                  file=sys.stderr)
    print("catalog changes replay: nothing written", file=sys.stderr)
    return 1


_LISTS = (
    ("applied", "put back"),
    ("restored", "restored: the new drafts had undone a change their starting catalog contained"),
    ("redirected", "merged or moved again: the new drafts used the old id"),
    ("kept_out", "kept out: removed earlier and drafted again"),
    ("suspects", "look at: may be a removed object under another name"),
    ("drifted", "look at: confirmed, and the new drafts differ in fields no change recorded"),
)


def _replay_lines(outcome, preview: bool) -> list[str]:
    report = outcome.report
    if outcome.seq:
        first = f"Replayed as #{outcome.seq}: {len(report.effects)} object(s) changed, {report.held} already as recorded"
    elif preview and report.effects:
        first = f"Would change {len(report.effects)} object(s), {report.held} already as recorded"
    else:
        first = "Nothing to put back: the catalog already contains every recorded change"
    lines = [first]
    for name, title in _LISTS:
        entries = getattr(report, name, [])
        if entries:
            lines += [f"  {title}", *[f"      {entry}" for entry in entries]]
    return lines


def _replay_json(outcome) -> dict:
    report = outcome.report
    return {
        "ok": outcome.ok, "seq": outcome.seq, "effects": report.effects,
        "conflicts": [{"name": c.name, "message": c.message} for c in getattr(report, "conflicts", [])],
        **{name: getattr(report, name, []) for name, _title in _LISTS},
        "problems": [outcome.refusal] if outcome.refusal else report.problems,
    }
