"""A change is on disk whole or not at all: crashes at every step, failures, two at once.

``merged/`` is replaced as one directory, so no reader ever sees half of a change; a
process that dies in between leaves enough behind for the next command to finish.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from scope_lineage.catalog import change_store, load_catalog, validate_catalog

from .changes_demo import LOAN, REL, RELATION, add, apply, changes, ledger, make_run, remerge, snapshot, update

OPS = (add(REL, RELATION), update(LOAN, "synonyms", add=["借条"]))   # two files


class PowerCut(BaseException):
    """Not an ``Exception``: nothing in the tool may catch it and tidy up."""


def _cut_at(monkeypatch, step: int, error) -> list:
    done: list = []
    real = change_store._rename

    def rename(source, target):
        if len(done) == step:
            raise error
        done.append((source, target))
        real(source, target)

    monkeypatch.setattr(change_store, "_rename", rename)
    return done


def _applied_result(tmp_path: Path) -> dict:
    run = make_run(tmp_path, "whole")
    assert apply(run, *OPS) == 0
    return snapshot(run / "merged")


def _hidden(run: Path) -> list[str]:
    return sorted(p.name for p in (run / "changes").iterdir() if p.name.startswith(".") and p.name != ".lock")


@pytest.mark.parametrize("step", range(4))
def test_a_power_cut_at_any_step_leaves_the_old_catalog_or_the_new_one(tmp_path, monkeypatch, capsys, step) -> None:
    run, new = make_run(tmp_path), _applied_result(tmp_path)
    old = snapshot(run / "merged")
    with monkeypatch.context() as patch:
        _cut_at(patch, step, PowerCut())
        with pytest.raises(PowerCut):
            apply(run, *OPS)

    if (run / "merged").exists():                       # never half of one
        assert snapshot(run / "merged") in (old, new)

    assert changes("log", run) == 0                     # any later command finishes or drops it
    recorded = len(ledger(run))
    assert snapshot(run / "merged") == (new if recorded else old)
    assert recorded == (0 if step == 0 else 1)
    assert _hidden(run) == []


@pytest.mark.parametrize("step", range(3))
def test_a_failed_rename_leaves_everything_as_it_was(tmp_path, monkeypatch, capsys, step) -> None:
    run = make_run(tmp_path)
    old = snapshot(run / "merged")
    real, calls = change_store._rename, []

    def rename(source, target):
        calls.append(target)
        if len(calls) == step + 1:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(change_store, "_rename", rename)
    assert apply(run, *OPS) == 2
    assert "in use" in capsys.readouterr().err
    assert snapshot(run / "merged") == old and ledger(run) == [] and _hidden(run) == []


def test_a_cut_change_is_dropped_when_the_catalog_was_merged_again_meanwhile(tmp_path, monkeypatch, capsys) -> None:
    run = make_run(tmp_path)
    with monkeypatch.context() as patch:
        _cut_at(patch, 1, PowerCut())
        with pytest.raises(PowerCut):
            apply(run, *OPS)
    remerge(run)
    (run / "merged" / "relations.yaml").write_text("relations: []\n", encoding="utf-8")
    fresh = snapshot(run / "merged")

    assert changes("log", run) == 0

    assert snapshot(run / "merged") == fresh and ledger(run) == []
    assert "dropped" in capsys.readouterr().err


def test_changes_applied_at_the_same_time_all_land(tmp_path) -> None:
    run = make_run(tmp_path)
    codes: list[int] = []
    from scope_lineage.catalog.change_store import run_change

    from .changes_demo import change

    def one(word: str) -> None:
        outcome = run_change(run, change(update(LOAN, "synonyms", add=[word])))
        codes.append(outcome.seq or 0)

    threads = [threading.Thread(target=one, args=(f"借据{n}",)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(codes) == [1, 2, 3, 4, 5, 6]
    catalog = load_catalog(run / "merged")
    loan = next(c for _f, c in catalog.records("concepts") if c["id"] == "concept:loan")
    assert set(loan["synonyms"]) == {"对客借据"} | {f"借据{n}" for n in range(6)}
    assert validate_catalog(catalog).ok and len(ledger(run)) == 6


def test_a_ledger_held_by_someone_else_is_reported_not_broken(tmp_path, monkeypatch, capsys) -> None:
    run = make_run(tmp_path)
    monkeypatch.setattr(change_store, "LOCK_WAIT_SECONDS", 0.1)
    with change_store.locked(run):
        assert apply(run, *OPS) == 2
    assert "another" in capsys.readouterr().err
    assert ledger(run) == []


def test_a_linked_catalog_directory_is_refused(tmp_path, capsys) -> None:
    run = make_run(tmp_path)
    (run / "merged").rename(tmp_path / "elsewhere")
    try:
        (run / "merged").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    except OSError:
        pytest.skip("no symlinks here")
    assert apply(run, *OPS) == 2
    assert (run / "merged").is_symlink()
