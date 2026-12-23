"""``catalog_check.py`` on code sets: names asked about as if they were codes, and two sets that
list the same values. A made-up lending catalog, run as the runbook runs the script."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
NAMES = ["城东网点", "城西网点", "城南网点", "城北网点", "总部"]


def _set(slug: str, values: list[str], unconfirmed: bool = False, **more) -> dict:
    return {"id": f"code:{slug}", "name": slug, **more,
            "values": [{"value": v, "meaning": "x", "unconfirmed": unconfirmed} for v in values]}


def _findings(tmp_path: Path, *sets: dict, changes: str = "") -> list[str]:
    (tmp_path / "ontology.json").write_text(
        json.dumps({"doc_format": "ontology-json/3", "code_sets": list(sets)}), encoding="utf-8")
    (tmp_path / "changes.md").write_text(changes, encoding="utf-8")
    run = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "ontology.json"), "--changes",
                          str(tmp_path / "changes.md")], capture_output=True, text=True, encoding="utf-8")
    assert run.returncode in (0, 1), run.stderr
    return [line for line in run.stdout.splitlines() if line.startswith(("label_values", "code_sets_alike"))]


def test_names_asked_about_as_codes_are_reported(tmp_path: Path) -> None:
    (line,) = _findings(tmp_path, _set("branch", NAMES, True))
    assert line.startswith("label_values_unsaid  code:branch") and "5 个本身就是文字" in line
    assert _findings(tmp_path, _set("branch", NAMES, True, value_kind="code")) == []
    assert _findings(tmp_path, _set("branch", NAMES, True), changes="code:branch label skip: asked") == []
    assert _findings(tmp_path, _set("branch", NAMES)) == []
    assert _findings(tmp_path, _set("status", ["1", "2", "Y", "待核"], True)) == []


def test_two_sets_with_the_same_words_are_reported(tmp_path: Path) -> None:
    finer = _set("branch_new", [*NAMES[:4], "分部", "支行一", "支行二"])
    (line,) = _findings(tmp_path, _set("branch", NAMES), finer)
    assert "4 个相同" in line
    skip = "`code:branch_new` `code:branch` alike skip: the finer one"
    assert _findings(tmp_path, _set("branch", NAMES), finer, changes=skip) == []
    assert _findings(tmp_path, _set("branch", NAMES), {**finer, "status": "deprecated"}) == []
    other = _set("region", [*NAMES[:3], "甲区", "乙区"])
    assert _findings(tmp_path, _set("branch", NAMES), other) == []
    # flags share their values with every other flag
    assert _findings(tmp_path, _set("a", ["Y", "N", "1", "0"]), _set("b", ["Y", "N", "1", "0"])) == []
