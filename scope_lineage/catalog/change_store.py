"""The ledger on disk: ``RUN/changes/``, and how a change and its record are written together.

::

    RUN/
      merged/                    the catalog; replaced as one directory by every change
        .changes-applied         which change it contains (hidden: no catalog file)
      changes/
        0001-change.json         catalog-changes/1, one a change; never rewritten
        0002-undo.json
        0003-replay.json
        .lock                    held while a change is written
        .txn/                    a change being put in place (gone when it is done)

The mark travels with the directory it describes: copying an old ``merged/`` to start a new
round copies it, and merging drafts into a new ``merged/`` leaves it behind (``catalog
merge`` skips hidden files) -- which is exactly when the changes have to be replayed.

Writing: the whole new catalog and the record are prepared and flushed beside the ledger,
then renamed to ``.txn`` -- from that moment the change is decided -- and put in place by
renames. A process that dies before that rename leaves the old catalog and a leftover; after
it, the next command finishes the job. Between the two directory renames ``merged/`` is
briefly absent; it is never half of one change.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from .change_replay import ReplayReport
from .change_replay import replay as replay_in_memory
from .change_targets import Tree
from .changes import CHANGES_FORMAT, Report, apply_ops, check_change, check_draft
from .changes import undo as undo_in_memory
from .loader import load_catalog
from .merge import write_documents
from .model import Catalog, CatalogError
from .validate import validate_catalog

CHANGES_DIR = "changes"
MERGED_DIR = "merged"
START_DIR = "catalog"  # the round's starting catalog (S10a); its mark says what it contained
MARK = ".changes-applied"
LOCK = ".lock"
TXN = ".txn"
LOCK_WAIT_SECONDS = 20.0
_RECORD = re.compile(r"^(\d{4,})-(change|undo|replay)\.json$")


class LedgerError(CatalogError):
    """The ledger or the catalog beside it cannot be read or written as it is."""


@dataclass
class Outcome:
    """What a command did (``seq``: the record written, None when none was) or would do."""

    report: Report
    seq: int | None = None
    document: dict | None = None
    refusal: str | None = None  # the catalog and the ledger do not go together right now
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.refusal is None and self.report.ok


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _rename(source: Path, target: Path) -> None:
    os.replace(source, target)


# --- reading -----------------------------------------------------------------------------


def read_ledger(run: Path) -> list[dict]:
    """Every record in order. A gap, a broken file or a wrong number makes it unusable: what
    the catalog contains could no longer be told."""
    directory = run / CHANGES_DIR
    records = []
    names = sorted(p.name for p in directory.glob("*.json") if not p.name.startswith(".")) if directory.is_dir() else []
    for expected, name in enumerate(sorted(names, key=_number), 1):
        path = directory / name
        if _number(name) != expected:
            raise LedgerError(f"{path}: expected change {expected:04d} here; the ledger must run 0001, 0002, ... without a gap")
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise LedgerError(f"{path}: not readable as JSON ({error})") from None
        findings = check_change(document, name)
        if findings:
            raise LedgerError(f"{path}: {findings[0].render()}")
        if document.get("seq") != expected:
            raise LedgerError(f"{path}: says it is change {document.get('seq')}")
        records.append(document)
    return records


def _number(name: str) -> int:
    match = _RECORD.match(name)
    if match is None:
        raise LedgerError(f"{CHANGES_DIR}/{name}: not a record of the ledger (NNNN-change|undo|replay.json)")
    return int(match.group(1))


def _digest(record: dict) -> str:
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def read_mark(directory: Path) -> dict | None:
    """``{"through": N, "head": digest of change N}`` of a catalog directory, or None."""
    path = directory / MARK
    if not path.is_file():
        return None
    try:
        mark = json.loads(path.read_text(encoding="utf-8"))
        return {"through": int(mark["through"]), "head": str(mark["head"])}
    except (OSError, ValueError, KeyError, TypeError):
        raise LedgerError(f"{path}: not readable; it says which change the catalog contains") from None


def _mark_text(records: list[dict]) -> str:
    return json.dumps({"through": len(records), "head": _digest(records[-1])}) + "\n"


def _foreign(mark: dict, records: list[dict], directory: str) -> str | None:
    """Why the mark is not one of this ledger's, or None."""
    through = mark["through"]
    if through > len(records):
        return (f"{directory}/ contains the changes through #{through}, and {CHANGES_DIR}/ holds only {len(records)}: "
                f"copy the {CHANGES_DIR}/ directory of the run it came from")
    if through and _digest(records[through - 1]) != mark["head"]:
        return f"{directory}/ contains another ledger's changes: its #{through} is not the one in {CHANGES_DIR}/"
    return None


def _not_current(run: Path, records: list[dict]) -> str | None:
    """Why ``merged/`` cannot take the next change: it does not contain all recorded ones."""
    mark = read_mark(run / MERGED_DIR)
    if mark is not None and (foreign := _foreign(mark, records, MERGED_DIR)):
        return foreign
    if records and (mark is None or mark["through"] < len(records)):
        have = f"only through #{mark['through']}" if mark else "none"
        return (f"{MERGED_DIR}/ was merged again and contains {have} of the {len(records)} recorded change(s); "
                f"put them back first: scope-lineage catalog changes replay {run} --by <who>")
    return None


# --- the lock ----------------------------------------------------------------------------


@contextlib.contextmanager
def locked(run: Path) -> Iterator[None]:
    """One writer at a time. The system releases the lock when its process ends, however it ends."""
    directory = run / CHANGES_DIR
    directory.mkdir(exist_ok=True)
    with open(directory / LOCK, "a+b") as handle:
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise LedgerError(f"{directory}: another command is writing a change; try again when it is done")
            time.sleep(0.05)
        try:
            yield
        finally:
            _unlock(handle)


def _try_lock(handle) -> bool:
    try:
        if os.name == "nt":  # pragma: no cover - exercised on Windows only
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(handle) -> None:
    if os.name == "nt":  # pragma: no cover - exercised on Windows only
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined]
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


# --- writing -----------------------------------------------------------------------------


def fingerprint(directory: Path) -> str:
    """The content of a directory as one digest, to notice that somebody else changed it."""
    digest = hashlib.sha256()
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        name = path.relative_to(directory).as_posix().encode("utf-8")
        body = path.read_bytes()
        digest.update(b"%d %s %d " % (len(name), name, len(body)))
        digest.update(body)
    return digest.hexdigest()


def _flush(directory: Path) -> None:
    """Everything under ``directory`` onto the disk, so a power cut cannot leave empty files
    behind a rename that did reach it."""
    for path in directory.rglob("*"):
        if path.is_file():
            with open(path, "rb+") as handle:
                os.fsync(handle.fileno())
    _flush_names([directory, *(p for p in directory.rglob("*") if p.is_dir())])


def _flush_names(directories: list[Path]) -> None:
    if os.name == "nt":  # a directory cannot be opened there; renames are journalled by NTFS
        return
    for directory in directories:
        handle = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)


def _commit(run: Path, tree: Tree, records: list[dict], document: dict, before: str) -> None:
    """The new catalog and its record, together or not at all."""
    merged, ledger = run / MERGED_DIR, run / CHANGES_DIR
    kind = "replay" if "replay" in document else "undo" if "undoes" in document else "change"
    stage = Path(tempfile.mkdtemp(prefix=f"{TXN}-", dir=ledger))
    try:
        shutil.copytree(merged, stage / "catalog")
        write_documents(tree.catalog, stage / "catalog", tree.changed)
        (stage / "catalog" / MARK).write_text(_mark_text([*records, document]), encoding="utf-8")
        written = load_catalog(stage / "catalog")
        errors = validate_catalog(written).errors
        if errors:
            raise LedgerError(f"the catalog as written does not validate: {errors[0].render()}")
        (stage / "record.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (stage / "plan.json").write_text(
            json.dumps({"record": f"{document['seq']:04d}-{kind}.json", "before": before}), encoding="utf-8")
        _flush(stage)
        _rename(stage, ledger / TXN)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    _flush_names([ledger])
    try:
        _put_in_place(run)
    except OSError:
        _take_back(run)
        raise


def _put_in_place(run: Path) -> str | None:
    """Finish the decided change in ``.txn``, from wherever it stopped. Returns why it was
    dropped instead, or None."""
    merged, ledger = run / MERGED_DIR, run / CHANGES_DIR
    txn = ledger / TXN
    plan = json.loads((txn / "plan.json").read_text(encoding="utf-8"))
    if (txn / "catalog").exists():
        if merged.exists():
            if fingerprint(merged) != plan["before"]:
                shutil.rmtree(txn)
                return (f"an interrupted change was dropped: {MERGED_DIR}/ was written by something else since; "
                        "apply it again if it is still wanted")
            _rename(merged, txn / "old")
        _rename(txn / "catalog", merged)
    if (txn / "record.json").exists():
        _rename(txn / "record.json", ledger / plan["record"])
    _flush_names([run, ledger])
    shutil.rmtree(txn)
    return None


def _take_back(run: Path) -> None:
    """A rename failed while the new catalog was not in place yet: put the old one back."""
    merged, txn = run / MERGED_DIR, run / CHANGES_DIR / TXN
    if (txn / "catalog").exists():
        if not merged.exists() and (txn / "old").exists():
            _rename(txn / "old", merged)
        shutil.rmtree(txn, ignore_errors=True)


def _recover(run: Path) -> list[str]:
    """What an interrupted command left: a decided change is finished, a leftover is removed."""
    ledger = run / CHANGES_DIR
    for left in ledger.glob(f"{TXN}-*"):
        shutil.rmtree(left, ignore_errors=True)
    if not (ledger / TXN).exists():
        return []
    if not (ledger / TXN / "plan.json").exists():  # done but for the clearing away
        shutil.rmtree(ledger / TXN)
        return []
    dropped = _put_in_place(run)
    return [dropped or "finished a change an earlier command had begun to write"]


@contextlib.contextmanager
def opened(run: Path, *, writing: bool) -> Iterator[tuple[list[dict], list[str]]]:
    """The run's ledger, with anything interrupted settled first; locked when there is a
    ledger or one is about to be written."""
    if not run.is_dir():
        raise LedgerError(f"{run}: not a directory")
    if not writing and not (run / CHANGES_DIR).is_dir():
        yield [], []
        return
    with locked(run):
        notes = _recover(run)
        yield read_ledger(run), notes


def _load(run: Path) -> tuple[Catalog, str]:
    merged = run / MERGED_DIR
    if merged.is_symlink():
        raise LedgerError(f"{merged} is a link; a change replaces the directory itself, so it must be a real one")
    if not merged.is_dir():
        raise LedgerError(f"{merged}: not a directory; {MERGED_DIR}/ holds the catalog the changes are made to")
    before = fingerprint(merged)
    catalog = load_catalog(merged)
    if catalog.problems:
        raise LedgerError(f"{merged}: {catalog.problems[0].render()}")
    return catalog, before


# --- the commands ------------------------------------------------------------------------


def run_change(run: Path, draft: dict, *, preview: bool = False, measure=None) -> Outcome:
    """Apply a drafted change (or, for a preview, say what that would do). ``measure``: what
    the platform measured of each table's key (``changes.apply_ops``)."""
    findings = check_draft(draft)
    if findings:
        return Outcome(Report(problems=[finding.render() for finding in findings]))
    _load(run)  # a run without a catalog gets no ledger
    with opened(run, writing=not preview) as (records, notes):
        catalog, before = _load(run)
        refusal = _not_current(run, records)
        if refusal:
            return Outcome(Report(), refusal=refusal, notes=notes)
        tree, report = apply_ops(catalog, draft, measure)
        outcome = Outcome(report, notes=notes)
        if report.ok and not preview:
            more = {"redirects": report.redirects} if report.redirects else {}
            document = _record(records, draft, report, ops=draft["ops"], **more)
            _commit(run, tree, records, document, before)
            outcome.seq, outcome.document = document["seq"], document
        return outcome


def run_undo(run: Path, seq: int, said: dict, *, preview: bool = False) -> Outcome:
    """Take change ``seq`` back by a further change; ``said`` is its by, reason, basis, evidence."""
    _load(run)
    with opened(run, writing=not preview) as (records, notes):
        catalog, before = _load(run)
        refusal = _not_current(run, records)
        if refusal:
            return Outcome(Report(), refusal=refusal, notes=notes)
        tree, report = undo_in_memory(catalog, records, seq, said["basis"])
        outcome = Outcome(report, notes=notes)
        document = _record(records, said, report, ops=report.ops, undoes=seq)
        report.problems += [finding.render() for finding in check_change(document)] if report.ok else []
        if report.ok and not preview:
            _commit(run, tree, records, document, before)
            outcome.seq, outcome.document = document["seq"], document
        return outcome


def run_replay(
    run: Path, said: dict, take_ledger: list[str], take_base: list[str], *, preview: bool = False,
) -> Outcome:
    """Put the recorded changes back onto a ``merged/`` that was merged again."""
    _load(run)
    with opened(run, writing=not preview and (run / CHANGES_DIR).is_dir()) as (records, notes):
        catalog, before = _load(run)
        start, refusal = _start(run, records)
        if refusal:
            return Outcome(Report(), refusal=refusal, notes=notes)
        tree, report = replay_in_memory(catalog, records, start, take_ledger, take_base)
        outcome = Outcome(report, notes=notes)
        if not report.ok or preview or not records:
            return outcome
        if report.effects or report.decisions:
            document = _record(records, said, report, ops=report.ops,
                               replay={"start": start, "decisions": report.decisions,
                                       **({"redirects": report.stages} if report.stages else {})})
            _commit(run, tree, records, document, before)
            outcome.seq, outcome.document = document["seq"], document
        elif read_mark(run / MERGED_DIR) is None or read_mark(run / MERGED_DIR)["through"] < len(records):  # type: ignore[index]
            fresh = run / MERGED_DIR / f"{MARK}-new"
            fresh.write_text(_mark_text(records), encoding="utf-8")
            os.replace(fresh, run / MERGED_DIR / MARK)
        return outcome


def _start(run: Path, records: list[dict]) -> tuple[int, str | None]:
    """The change ``merged/`` started from: its own mark, else the starting catalog's."""
    for name in (MERGED_DIR, START_DIR):
        mark = read_mark(run / name) if (run / name).is_dir() else None
        if mark is not None:
            return mark["through"], _foreign(mark, records, name)
    return 0, None


def _record(records: list[dict], said: dict, report: Report, **more) -> dict:
    seq = len(records) + 1
    kept = {name: said[name] for name in ("by", "at", "reason", "basis", "evidence") if said.get(name)}
    kept.setdefault("at", now())
    document = {"doc_format": CHANGES_FORMAT, "seq": seq, "id": f"chg-{seq:04d}"}
    document.update({name: kept[name] for name in ("by", "at", "reason", "basis", "evidence") if name in kept})
    return {**document, **more, "effects": report.effects}


__all__ = [
    "CHANGES_DIR", "LedgerError", "MARK", "MERGED_DIR", "Outcome", "ReplayReport", "fingerprint", "locked",
    "opened", "read_ledger", "read_mark", "run_change", "run_replay", "run_undo",
]
