"""The runbook's scripts and the change ledger (``RUN/changes/``, ``catalog changes``).

A catalog merged again from its drafts has lost every recorded change until they are
replayed. Each script that says a run is done, carries a catalog into the next batch, or
compares two catalogs has to notice. The ledgers here are written by the real command, so
the scripts' own small reader is held against the format the command writes; a run without
``changes/`` is covered by each script's own tests, which know nothing of a ledger.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scope_lineage.catalog import load_catalog
from scope_lineage.catalog.changes import check_draft
from scope_lineage.cli import main
from tests.core.catalog_demo import DEMO

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts"
LOAN = {"kind": "concept", "id": "concept:loan"}
RELATION = {"id": "rel:loan_lent_through_channel", "kind": "association", "from": "concept:loan",
            "to": "concept:channel", "cardinality": {"from": "0..*", "to": "1"}}
ADD = {"op": "add", "target": {"kind": "relation", "id": RELATION["id"]}, "item": RELATION}
RENAME = {"op": "update", "target": LOAN, "field": "name", "value": "贷款"}


def _script(name: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def _write(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _apply(run: Path, *ops: dict) -> None:
    draft = _write(run.parent / "draft.json", json.dumps({
        "doc_format": "catalog-changes/1", "by": "demo-owner", "reason": "said so", "basis": "owner", "ops": list(ops)}))
    assert main(["catalog", "changes", "apply", str(run), str(draft)]) == 0


def _undo(run: Path, seq: int) -> None:
    assert main(["catalog", "changes", "undo", str(run), str(seq), "--by", "demo-owner", "--reason", "back",
                 "--basis", "owner"]) == 0


def _replay(run: Path) -> None:
    assert main(["catalog", "changes", "replay", str(run), "--by", "demo-editor"]) == 0


def _remerge(run: Path) -> None:
    shutil.rmtree(run / "merged")
    shutil.copytree(DEMO, run / "merged")


def _age(root: Path, seconds: float) -> None:
    """Everything written so far happened ``seconds`` ago."""
    for path in root.rglob("*"):
        if path.is_file():
            then = path.stat().st_mtime - seconds
            os.utime(path, (then, then))


# --- next_step.py --------------------------------------------------------------------------


@pytest.fixture
def run(tmp_path: Path) -> Path:
    """A run finished through S10g, before anyone recorded a change."""
    run = tmp_path / "run"
    _write(run / "env.sh", "export Q=\n")
    for name in ("TOOL_VERSION", "ledger.md", "artifacts/t/lineage.json", "corpus/tables.json",
                 "corpus/glossary.json", "profile/DECISION", "packets/demo_dwd.t1/packet.json",
                 "docs/demo_dwd.t1.json", "catalog/catalog.json", "digest/digest.md"):
        _write(run / name, "{}")
    _write(run / "tables.txt", "demo_dwd.t1\n")
    _write(run / "catalog_plan.md", "## 组 main\n")
    _write(run / "fragments" / "main.json", "{}")
    shutil.copytree(DEMO, run / "merged", copy_function=shutil.copy)
    _write(run / "status.json", json.dumps({"tables": [{"table": "demo_dwd.t1", "stage": "rendered"}]}))
    for name in ("merge_report.txt", "catalog_changes.md"):
        _write(run / name)
    _built(run)
    _age(run, 1000)
    return run


def _built(run: Path) -> None:
    for name in ("onto/ontology.json", "site/concepts/c.md", "catalog_check.txt"):
        _write(run / name)


def _merged_again(run: Path) -> None:
    _remerge(run)
    _write(run / "merge_report.txt")
    _write(run / "catalog_changes.md", "无改动\n")


def _step(run: Path) -> tuple[str, str]:
    out = _script("next_step.py", run).stdout
    return next(line for line in out.splitlines() if line.startswith("当前：")).split("：")[1].split()[0], out


def test_without_a_ledger_the_finished_catalog_goes_on(run: Path) -> None:
    assert _step(run)[0] == "S13"


def test_a_recorded_change_asks_for_a_rebuild(run: Path) -> None:
    _apply(run, ADD)
    assert _step(run)[0] == "S10g"
    _age(run, 10)
    _built(run)
    assert _step(run)[0] == "S13"


def test_a_catalog_merged_again_is_sent_to_replay_before_anything_else(run: Path) -> None:
    _apply(run, ADD)
    _merged_again(run)
    _built(run)
    step, out = _step(run)
    assert step == "S10f" and "catalog changes replay" in out
    _age(run, 10)
    _replay(run)
    assert _step(run)[0] == "S10g"
    _built(run)
    assert _step(run)[0] == "S13"


def test_a_change_after_the_merge_signs_s10f_off_and_a_replay_does_not(run: Path) -> None:
    _apply(run, ADD)
    _age(run, 10)
    _remerge(run)
    _write(run / "merge_report.txt")
    _age(run, 10)
    _replay(run)
    assert _step(run)[0] == "S10f"
    _apply(run, RENAME)
    assert _step(run)[0] == "S10g"


def test_an_interrupted_change_is_finished_first(run: Path) -> None:
    _apply(run, ADD)
    (run / "changes" / ".txn").mkdir()
    step, out = _step(run)
    assert step == "S10f" and "catalog changes log" in out


def test_a_starting_catalog_without_its_ledger_goes_back_to_s10a(run: Path) -> None:
    _apply(run, ADD)
    shutil.copy(run / "merged" / ".changes-applied", run / "catalog" / ".changes-applied")
    shutil.rmtree(run / "changes")
    step, out = _step(run)
    assert step == "S10a" and "changes/" in out


# --- catalog_check.py ----------------------------------------------------------------------


def _build(run: Path) -> Path:
    shutil.rmtree(run / "onto", ignore_errors=True)
    assert main(["catalog", "build", str(run / "merged"), "--out", str(run / "onto")]) == 0
    return run / "onto" / "ontology.json"


def _missing(run: Path) -> list[str]:
    done = _script("catalog_check.py", _build(run), "--ledger", run / "changes")
    assert done.returncode in (0, 1), done.stderr
    return [line for line in done.stdout.splitlines() if line.startswith("ledger_change_missing")]


def test_a_catalog_built_without_replaying_is_reported(run: Path) -> None:
    gone = {"op": "remove", "target": {"kind": "relation", "id": "rel:installment_loan_is_a_loan"}}
    _apply(run, ADD, gone)
    assert _missing(run) == []
    _remerge(run)
    found = _missing(run)
    assert len(found) == 2 and "rel:installment_loan_is_a_loan" in found[0] and RELATION["id"] in found[1]
    _replay(run)
    _undo(run, 1)
    assert _missing(run) == []  # an undone change asks for nothing


def test_a_ledger_that_is_not_there_or_not_readable_stops_the_check(run: Path) -> None:
    ontology = _build(run)
    assert _script("catalog_check.py", ontology, "--ledger", run / "changes").returncode == 2
    _write(run / "changes" / "0002-change.json", "{}")
    assert _script("catalog_check.py", ontology, "--ledger", run / "changes").returncode == 2


# --- redraft_set.py ------------------------------------------------------------------------


def _json_demo(target: Path) -> None:
    """The demo catalog as a run's ``merged/`` holds it: all JSON, which is what these scripts read."""
    _write(target / "catalog.json", json.dumps({"doc_format": "catalog-yaml/1", "name": "demo"}))
    for document in load_catalog(DEMO).documents:
        _write((target / document.file).with_suffix(".json"), json.dumps(document.data, ensure_ascii=False, default=str))


@pytest.fixture
def batch(tmp_path: Path) -> tuple[Path, Path]:
    run, prev = tmp_path / "run", tmp_path / "prev"
    _json_demo(prev / "merged")
    _write(prev / "tables.txt", "d.new_df\n")
    _write(run / "tables.txt", "d.new_df\n")
    _write(run / "docs" / "d.new_df.json", "{}")
    _write(run / "carried_from.json", json.dumps({"from": [str(prev)], "docs": {}}))
    return run, prev


def _redraft(run: Path, prev: Path) -> tuple[int, dict]:
    done = _script("batch/redraft_set.py", run, prev)
    return done.returncode, json.loads(done.stdout)


def test_the_next_batch_takes_the_ledger_along(batch: tuple[Path, Path]) -> None:
    run, prev = batch
    assert "changes" not in _redraft(run, prev)[1] and not (run / "changes").exists()
    _apply(prev, ADD)
    for _ in range(2):  # the second time it is already there
        code, out = _redraft(run, prev)
        assert code == 0 and out["changes"] == 1
    assert [p.name for p in (run / "changes").iterdir()] == ["0001-change.json"]


def test_a_ledger_that_cannot_be_carried_stops_the_batch(batch: tuple[Path, Path]) -> None:
    run, prev = batch
    _apply(prev, ADD)
    (prev / "changes" / ".txn").mkdir()
    assert _redraft(run, prev)[1]["stop"] == "ledger"
    (prev / "changes" / ".txn").rmdir()
    _write(run / "changes" / "0001-change.json", "{}")
    assert _redraft(run, prev)[1]["stop"] == "ledger"
    shutil.rmtree(run / "changes")
    shutil.rmtree(prev / "merged")
    _json_demo(prev / "merged")
    code, out = _redraft(run, prev)
    assert code == 2 and "replay" in out["hint"] and not (run / "changes").exists()


# --- confirmed_kept.py ---------------------------------------------------------------------


def _kept(prev: Path, run: Path, *more) -> tuple[int, dict]:
    done = _script("batch/confirmed_kept.py", prev / "merged", run / "merged", *more)
    return done.returncode, json.loads(done.stdout)


@pytest.fixture
def carried(batch: tuple[Path, Path]) -> tuple[Path, Path]:
    """The next batch, its merge holding what the first one confirmed."""
    run, prev = batch
    _apply(prev, RENAME, ADD)
    shutil.copytree(prev / "merged", run / "merged")
    shutil.copytree(prev / "changes", run / "changes")
    return run, prev


def test_what_this_batch_recorded_on_purpose_is_told_apart_from_drift(carried: tuple[Path, Path]) -> None:
    run, prev = carried
    _apply(run, {**RENAME, "value": "借款"}, {"op": "remove", "target": ADD["target"]})
    assert _kept(prev, run)[0] == 1
    code, out = _kept(prev, run, "--ledger", run / "changes")
    assert code == 0 and out["findings"] == []
    assert {(e["entry"], tuple(e["changes"])) for e in out["by_change"]} == {
        ("concept:loan", (2,)), (RELATION["id"], (2,))}


def test_a_confirmed_report_is_held_apart_from_the_table_of_its_name(batch: tuple[Path, Path]) -> None:
    run, prev = batch
    target = {"kind": "report", "table": "demo_dwd.dwd_lending_loan_df"}
    _apply(prev, {"op": "add", "target": target, "item": {
        "table": target["table"], "time": {"kind": "unknown"}, "table_status": "active", "views": [{}],
        "measures": [{"column": "principal", "unmapped": "no metric yet"}]}})
    shutil.copytree(prev / "merged", run / "merged")
    shutil.copytree(prev / "changes", run / "changes")
    _apply(run, {"op": "update", "target": target, "field": "name", "value": "Loans"})
    code, out = _kept(prev, run)
    assert code == 1 and [f["entry"] for f in out["findings"]] == [f"report {target['table']}"]
    assert _kept(prev, run, "--ledger", run / "changes")[0] == 0


def test_a_difference_the_ledger_does_not_account_for_is_still_reported(carried: tuple[Path, Path]) -> None:
    run, prev = carried
    _apply(run, {**RENAME, "value": "借款"})
    for path in (run / "merged" / "concepts").glob("*.json"):
        path.write_text(path.read_text(encoding="utf-8").replace("借款", "drafted"), encoding="utf-8")
    code, out = _kept(prev, run, "--ledger", run / "changes")
    assert code == 1 and out["findings"][0]["fields"] == ["name"]


def test_a_binding_changed_on_purpose_explains_a_kept_table(carried: tuple[Path, Path]) -> None:
    run, prev = carried
    table = binding = None
    for path in sorted((prev / "merged" / "mapping").glob("*.json")):
        for rep in json.loads(path.read_text(encoding="utf-8"))["representations"]:
            for item in rep.get("bindings") or []:
                table, binding = table or rep["table"], binding or item
    assert table and binding
    _apply(run, {"op": "update", "target": {"kind": "binding", "table": table, "column": binding["column"]},
                 "field": "notes", "value": "checked"})
    keep = _write(run / "keep.txt", table + "\n")
    assert _kept(prev, run, "--keep", keep)[0] == 1
    code, out = _kept(prev, run, "--keep", keep, "--ledger", run / "changes")
    assert code == 0 and out["by_change"] == [
        {"file": out["by_change"][0]["file"], "entry": table, "fields": ["bindings"], "changes": [2]}]


def test_the_run_map_knows_the_ledger(run: Path) -> None:
    _apply(run, ADD)
    line = next(line for line in _script("run_map.py", run).stdout.splitlines() if line.startswith("| `changes/`"))
    assert "S10f" in line and "1 个文件" in line


@pytest.mark.parametrize("page", [
    "docs/en/catalog-changes.md", "skills/scope-lineage-ontology/references/steps/S10f.md"])
def test_the_change_shown_to_the_reader_is_a_valid_one(page: str) -> None:
    text = (SCRIPTS.parents[2] / page).read_text(encoding="utf-8")
    shown = re.search(r"```json\n(.*?)```", text, re.S)
    assert shown is not None and check_draft(json.loads(shown.group(1))) == []
