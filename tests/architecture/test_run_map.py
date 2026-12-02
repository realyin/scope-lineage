"""The run-directory map (``skills/scope-lineage-ontology/scripts/run_map.py``).

A finished run holds thirty-odd items; the delivery report names only some. S13 writes
``RUN_MAP.md`` from the script's fixed table so whoever uses the run knows what each item is,
which step wrote it, and which three files the 问数 service needs. The map is only as good as
that table: the tests pin that every ``$RUN/<name>`` the skill mentions is in it, that items it
does not know are listed as such instead of guessed, and that the service commands it prints
work on a run that has never been asked a question (no pending file yet).

Every run directory here is made up.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "scope-lineage-ontology"
SCRIPT = SKILL / "scripts" / "run_map.py"


def _load():
    spec = importlib.util.spec_from_file_location("run_map", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _map(run: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True, encoding="utf-8"
    )


def _skill_run_names() -> set[str]:
    names: set[str] = set()
    for path in SKILL.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".py", ".sh"} and path != SCRIPT:
            text = path.read_text(encoding="utf-8")
            names.update(re.findall(r"(?:\$RUN|\{RUN\}|<RUN>)/([A-Za-z0-9_.-]+)", text))
    return names


def test_every_item_the_skill_writes_into_the_run_is_registered():
    module = _load()
    names = _skill_run_names()
    assert {"RESULT.md", "RUN_MAP.md", "onto", "docs", "round1"} <= names
    missing = sorted(name for name in names if module.entry_for(name) is None)
    assert missing == [], f"add these to ENTRIES in run_map.py: {missing}"


def test_the_map_explains_known_items_and_lists_unknown_ones(tmp_path):
    run = tmp_path / "run"
    (run / "onto").mkdir(parents=True)
    (run / "onto" / "ontology.json").write_text("{}", encoding="utf-8")
    (run / "docs").mkdir()
    (run / "docs" / "demo_dwd.t1.json").write_text("{}", encoding="utf-8")
    (run / "round1" / "score").mkdir(parents=True)
    (run / "TOOL_VERSION").write_text("0.0.0 abc123\n", encoding="utf-8")
    (run / "my_notes.txt").write_text("x", encoding="utf-8")

    done = _map(run)

    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "工具版本：0.0.0 abc123" in out
    assert "| `docs/` |" in out and "1 个文件" in out
    assert "`round1/score/`" in out
    section = out.split("## 不在流程约定里的", 1)[1]
    assert "`my_notes.txt`" in section and "docs" not in section


def test_the_ask_commands_create_a_missing_pending_file_first(tmp_path):
    run = tmp_path / "run with space"
    (run / "onto").mkdir(parents=True)
    (run / "onto" / "ontology.json").write_text("{}", encoding="utf-8")

    out = _map(run).stdout

    pending = run.resolve() / "onto" / "pending.jsonl"
    assert f"touch '{pending}'" in out
    assert "scope-lineage-service http " in out and "scope-lineage-service mcp " in out
    assert f"--pending '{pending}'" in out

    pending.write_text("", encoding="utf-8")
    assert "touch " not in _map(run).stdout


def test_before_the_build_the_map_says_asking_waits_for_it(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    out = _map(run).stdout
    assert "问数要等 S10g" in out
    assert "scope-lineage-service" not in out
    assert "没有：目录里每一项都是流程约定里的。" in out


def test_a_missing_run_directory_exits_2(tmp_path):
    done = _map(tmp_path / "nope")
    assert done.returncode == 2
    assert "not a directory" in done.stderr


def test_globs_in_the_table_match_only_what_they_mean():
    module = _load()
    assert module.entry_for("round2") is not None
    assert module.entry_for("rounding.txt") is None
    assert all(not fnmatch.fnmatchcase("RESULT.md", e[0]) for e in module.ENTRIES if e[0] != "RESULT.md")
