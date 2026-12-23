"""The runbook's next-step driver (``skills/scope-lineage-ontology/scripts/next_step.py``).

An orchestrator that loses track of where a run stands skips steps, re-runs finished ones,
or stops at the key-fold ``ontology`` and calls it done. The driver reads only the files a
run directory already holds and prints the S0–S13 checklist, the current step, why it is
current, and -- while table semantics is in progress -- each table's next action from the
runbook's appendix A. It never recomputes a table's stage: it reads the ``status.json`` that
``semantic status --json`` wrote, and asks for a fresh one when that file is missing or
older than the documents, reviews and packets it summarises.

The tests run it as the runbook does -- a subprocess over a directory -- and pin the
mistakes a wrong answer would cause: a step reported done before its files exist, a stale
status read as current, a table's next action taken from the wrong row of appendix A, and a
first review with a high finding let through without its one re-review.

Every table here is made up (``demo_dwd.t1``, ``demo_dwd.t2``).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "next_step.py"
T1 = "demo_dwd.t1"
T2 = "demo_dwd.t2"


def _drive(run: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True, encoding="utf-8"
    )


def _write(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _current(output: str) -> str:
    line = next(line for line in output.splitlines() if line.startswith("当前："))
    return line.removeprefix("当前：").split()[0]


def _status(run: Path, rows: list[dict]) -> Path:
    """Write status.json in the shape ``semantic status --json`` writes, newer than every input."""
    tables = []
    for row in rows:
        review = None
        if "high" in row:
            review = {"high": row["high"], "medium": row.get("medium", 0), "low": 0}
        tables.append({"table": row["table"], "stage": row["stage"], "flags": row.get("flags", []), "review": review})
    path = _write(run / "status.json", json.dumps({"doc_format": "table-semantics-status/2", "tables": tables}))
    later = time.time() + 5
    os.utime(path, (later, later))
    return path


@pytest.fixture
def run(tmp_path: Path) -> Path:
    """A run directory finished through S0."""
    directory = tmp_path / "run"
    _write(directory / "env.sh", "export Q=\n")
    _write(directory / "TOOL_VERSION", "scope-lineage 0.9.0\n")
    _write(directory / "ledger.md", "# ledger\n")
    return directory


def _through_s3(run: Path, tables: tuple[str, ...] = (T1, T2)) -> None:
    _write(run / "artifacts" / "task_a" / "lineage.json", "{}")
    _write(run / "corpus" / "tables.json", "{}")
    _write(run / "corpus" / "glossary.json", "{}")
    _write(run / "tables.txt", "".join(t + "\n" for t in tables))
    for table in tables:
        _write(run / "packets" / table / "packet.json", "{}")


def _through_s9(run: Path) -> None:
    _through_s3(run)
    _status(run, [{"table": T1, "stage": "rendered"}, {"table": T2, "stage": "rendered"}])


def test_a_missing_run_directory_exits_2(tmp_path):
    result = _drive(tmp_path / "nowhere")
    assert result.returncode == 2
    assert "nowhere" in result.stderr


def test_an_empty_run_directory_is_at_s0(tmp_path):
    directory = tmp_path / "run"
    directory.mkdir()
    result = _drive(directory)
    assert result.returncode == 0
    assert _current(result.stdout) == "S0"


def test_the_checklist_marks_done_steps_and_the_current_one(run):
    _write(run / "artifacts" / "task_a" / "lineage.json", "{}")
    out = _drive(run).stdout
    assert "[x] S0" in out
    assert "[x] S1" in out
    assert "[ ] S2" in out and "← 当前" in out.split("[ ] S2", 1)[1].splitlines()[0]
    assert "[ ] S3" in out
    assert _current(out) == "S2"


def test_s1_is_not_done_until_a_lineage_json_exists(run):
    (run / "artifacts" / "task_a").mkdir(parents=True)
    assert _current(_drive(run).stdout) == "S1"


def test_s1_is_done_when_parse_mirrored_a_nested_task_directory(run):
    """``parse --input-dir`` keeps each task's sub-directory: ``artifacts/<layer>/<task>/``."""
    _write(run / "artifacts" / "dws" / "task_a" / "lineage.json", "{}")
    assert _current(_drive(run).stdout) == "S2"


def test_s3_is_not_done_while_a_table_in_tables_txt_has_no_packet(run):
    _through_s3(run)
    (run / "packets" / T2 / "packet.json").unlink()
    out = _drive(run).stdout
    assert _current(out) == "S3"
    assert T2 in out


def test_table_semantics_without_a_status_file_asks_for_one(run):
    _through_s3(run)
    out = _drive(run).stdout
    assert _current(out) == "刷新状态"
    assert "semantic status" in out and "--json" in out
    # Without a status nothing between S4 and S9 is known: none is marked done or current.
    assert "[?] S4" in out and "[?] S9" in out
    assert "← 当前" not in out


def test_a_status_file_older_than_a_document_is_not_trusted(run):
    _through_s3(run)
    status = _status(run, [{"table": T1, "stage": "valid"}, {"table": T2, "stage": "valid"}])
    doc = _write(run / "docs" / f"{T1}.json", "{}")
    newer = status.stat().st_mtime + 10
    os.utime(doc, (newer, newer))
    out = _drive(run).stdout
    assert "status.json" in out and "旧" in out
    assert _current(out) == "刷新状态"


def test_a_status_file_written_before_rendering_is_not_trusted(run):
    # S9 runs status for its gate, then renders: the pages move every table to rendered.
    _through_s3(run)
    status = _status(run, [{"table": T1, "stage": "fixed"}, {"table": T2, "stage": "fixed"}])
    page = _write(run / "site" / "semantics" / f"{T1}.md")
    newer = status.stat().st_mtime + 10
    os.utime(page, (newer, newer))
    out = _drive(run).stdout
    assert "status.json" in out and "旧" in out
    assert _current(out) == "刷新状态"


def test_each_table_gets_its_appendix_a_action(run):
    _through_s3(run)
    _status(run, [{"table": T1, "stage": "packet"}, {"table": T2, "stage": "reviewed", "high": 0, "medium": 1}])
    out = _drive(run).stdout
    assert _current(out) == "S4"
    lines = {line.split()[0]: line for line in out.splitlines() if line.startswith("  demo_dwd.")}
    assert "S4" in lines[T1] and "T1" in lines[T1]
    assert "S7" in lines[T2] and "T4" in lines[T2]


def test_a_rewrite_needs_its_preparation_first(run):
    _through_s3(run, (T1,))
    _status(run, [{"table": T1, "stage": "drafted", "flags": ["packet_stale"]}])
    line = next(line for line in _drive(run).stdout.splitlines() if line.startswith(f"  {T1}"))
    assert "重写准备" in line


def test_a_valid_table_with_an_old_review_gets_the_rewrite_first_review(run):
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.prior.md")
    _status(run, [{"table": T1, "stage": "valid"}])
    line = next(line for line in _drive(run).stdout.splitlines() if line.startswith(f"  {T1}"))
    assert "S6" in line and "重写后首审" in line


def test_a_fixed_table_whose_first_review_had_a_high_finding_needs_one_re_review(run):
    _through_s3(run, (T1,))
    _status(run, [{"table": T1, "stage": "fixed", "high": 1}])
    out = _drive(run).stdout
    assert _current(out) == "S8"
    line = next(line for line in out.splitlines() if line.startswith(f"  {T1}"))
    assert "T3" in line and "round1" in line


def test_a_re_reviewed_table_is_not_sent_back_to_s8(run):
    _through_s3(run, (T1,))
    _write(run / "reviews_prev" / f"{T1}.round1.md")
    _status(run, [{"table": T1, "stage": "fixed", "high": 0}])
    assert _current(_drive(run).stdout) == "S9"


def _two_passes(run: Path) -> None:
    _write(run / "env.sh", "export Q=\nexport REVIEW_PASSES=2   # 审读遍数\n")


FIRST_PASS = "---\nreviewed_doc_digest: 0123456789abcdef\nhigh: 0\nmedium: 1\nlow: 0\n---\n## 本轮发现\n"
MERGED = FIRST_PASS.replace("## 本轮发现", "## 两遍审读合并\n\n## 本轮发现")


def _line(run: Path, table: str = T1) -> str:
    return next(line for line in _drive(run).stdout.splitlines() if line.startswith(f"  {table}"))


def test_with_two_passes_a_reviewed_table_gets_the_second_review_before_the_fix(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "reviewed", "high": 0, "medium": 1}])
    out = _drive(run).stdout
    assert _current(out) == "S6"
    line = _line(run)
    assert "补审" in line and "T9" in line and "pass1" in line


def test_with_two_passes_a_table_the_first_pass_found_clean_still_gets_the_second(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS.replace("medium: 1", "medium: 0"))
    _status(run, [{"table": T1, "stage": "fixed", "high": 0}])
    assert _current(_drive(run).stdout) == "S6"
    assert "补审" in _line(run)


def test_a_merged_review_goes_on_to_the_fix(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", MERGED)
    _write(run / "reviews_prev" / f"{T1}.pass1.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "reviewed", "high": 0, "medium": 1}])
    assert _current(_drive(run).stdout) == "S7"


def test_a_first_pass_copied_aside_but_not_yet_merged_still_needs_the_second_review(run):
    """The second reviewer was interrupted: the copy exists, the review is still the first pass."""
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS)
    _write(run / "reviews_prev" / f"{T1}.pass1.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "reviewed", "high": 0, "medium": 1}])
    assert "补审" in _line(run)


def test_a_table_already_fixed_or_re_reviewed_is_not_sent_back_for_a_second_review(run):
    _two_passes(run)
    _through_s3(run, (T1, T2))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS.replace("high: 0", "fixed_doc_digest: fedcba9876543210\nhigh: 0"))
    _write(run / "reviews" / f"{T2}.md", FIRST_PASS)
    _write(run / "reviews_prev" / f"{T2}.round1.md")
    _status(run, [{"table": T1, "stage": "fixed", "high": 0}, {"table": T2, "stage": "fixed", "high": 0}])
    out = _drive(run).stdout
    assert _current(out) == "S9" and "补审" not in out


def test_an_unparsed_or_unconfirmed_review_is_handled_before_any_second_review(run):
    _two_passes(run)
    _through_s3(run, (T1, T2))
    _write(run / "reviews" / f"{T1}.md", "no front matter\n")
    _write(run / "reviews" / f"{T2}.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "reviewed", "flags": ["review_unparsed"]},
                  {"table": T2, "stage": "reviewed", "flags": ["fix_unconfirmed"], "high": 0, "medium": 1}])
    out = _drive(run).stdout
    assert "补审" not in out


def test_a_review_with_windows_line_endings_still_gets_its_second_review(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    (run / "reviews").mkdir()
    (run / "reviews" / f"{T1}.md").write_bytes(("\ufeff" + FIRST_PASS).replace("\n", "\r\n").encode("utf-8"))
    _status(run, [{"table": T1, "stage": "reviewed", "high": 0, "medium": 1}])
    assert "补审" in _line(run)


def test_a_merged_review_with_a_high_finding_goes_on_to_the_re_review_once_fixed(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", MERGED.replace("high: 0", "fixed_doc_digest: fedcba9876543210\nhigh: 1"))
    _status(run, [{"table": T1, "stage": "fixed", "high": 1}])
    assert _current(_drive(run).stdout) == "S8"


def test_a_rendered_table_is_never_sent_back_for_a_second_review(run):
    _two_passes(run)
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "rendered"}])
    assert "补审" not in _drive(run).stdout


def test_one_pass_is_the_default_and_an_old_env_keeps_it(run):
    _through_s3(run, (T1,))
    _write(run / "reviews" / f"{T1}.md", FIRST_PASS)
    _status(run, [{"table": T1, "stage": "reviewed", "high": 0, "medium": 1}])
    out = _drive(run).stdout
    assert _current(out) == "S7" and "补审" not in out


def test_a_misfiled_document_stops_the_run(run):
    _through_s3(run, (T1,))
    _status(run, [{"table": T1, "stage": "valid", "flags": ["doc_misfiled"]}])
    line = next(line for line in _drive(run).stdout.splitlines() if line.startswith(f"  {T1}"))
    assert "doc_misfiled" in line and "停" in line


def test_blocked_tables_are_left_out(run):
    _through_s3(run, (T1,))
    _write(run / "blocked.txt", f"{T2}\n")
    _status(run, [{"table": T1, "stage": "rendered"}])
    out = _drive(run).stdout
    assert T2 not in [line.split()[0] for line in out.splitlines() if line.startswith("  demo_dwd.")]
    assert _current(out) == "S10a"


def test_all_tables_rendered_moves_to_the_catalog(run):
    _through_s9(run)
    out = _drive(run).stdout
    assert "[x] S9" in out
    assert _current(out) == "S10a"


def test_catalog_steps_follow_their_files(run):
    _through_s9(run)
    _write(run / "catalog" / "catalog.json", "{}")
    assert _current(_drive(run).stdout) == "S10b"
    _write(run / "digest" / "digest.md")
    assert _current(_drive(run).stdout) == "S10c"
    _write(run / "catalog_plan.md", "# 片段分组方案\n\n## 组 main\n\n## 组 party\n\n## 跨组属性\n")
    _write(run / "fragments" / "main.json", "{}")
    out = _drive(run).stdout
    assert _current(out) == "S10d"
    assert "party" in out
    _write(run / "fragments" / "party.json", "{}")
    assert _current(_drive(run).stdout) == "S10e"
    _write(run / "merged" / "catalog.json", "{}")
    _write(run / "merge_report.txt")
    assert _current(_drive(run).stdout) == "S10f"
    _write(run / "catalog_changes.md")
    assert _current(_drive(run).stdout) == "S10g"
    _write(run / "onto" / "ontology.json", "{}")
    _write(run / "site" / "concepts" / "c.md")
    out = _drive(run).stdout
    assert _current(out) == "S10g" and "catalog_check.txt" in out      # the omission check is part of S10g
    _write(run / "catalog_check.txt", "0 finding(s)\n")
    assert _current(_drive(run).stdout) == "S13"


def test_skip_lines_the_drafter_wrote_before_the_merge_do_not_finish_s10f(run):
    """T5 may open catalog_changes.md at S10c (rule skip lines, incremental changes); S10f is
    done only once the file was written after the merge."""
    _through_s9(run)
    _write(run / "catalog" / "catalog.json", "{}")
    _write(run / "digest" / "digest.md")
    _write(run / "catalog_plan.md", "## 组 main\n")
    _write(run / "fragments" / "main.json", "{}")
    changes = _write(run / "catalog_changes.md", "- demo_dwd.t1#r1 skip: 只限定分区\n")
    _write(run / "merged" / "catalog.json", "{}")
    report = _write(run / "merge_report.txt")
    past = report.stat().st_mtime - 60
    os.utime(changes, (past, past))
    assert _current(_drive(run).stdout) == "S10f"
    _write(changes, changes.read_text(encoding="utf-8") + "无改动\n")
    assert _current(_drive(run).stdout) == "S10g"


def _through_s10(run: Path) -> None:
    _through_s9(run)
    _write(run / "catalog" / "catalog.json", "{}")
    _write(run / "digest" / "digest.md")
    _write(run / "catalog_plan.md", "## 组 main\n")
    _write(run / "fragments" / "main.json", "{}")
    _write(run / "merged" / "catalog.json", "{}")
    _write(run / "merge_report.txt")
    _write(run / "catalog_changes.md")
    _write(run / "onto" / "ontology.json", "{}")
    _write(run / "site" / "concepts" / "c.md")
    _write(run / "catalog_check.txt", "0 finding(s)\n")


def test_without_a_question_set_s11_is_skipped(run):
    _through_s10(run)
    out = _drive(run).stdout
    assert "[-] S11" in out
    assert _current(out) == "S13"


def test_with_a_question_set_s11_waits_for_a_score(run):
    _through_s10(run)
    _write(run / "env.sh", "export Q=/abs/questions   # 回归题集\n")
    assert _current(_drive(run).stdout) == "S11"
    _write(run / "round1" / "score" / "score.json", "{}")
    assert _current(_drive(run).stdout) == "S13"


def test_rounds_that_were_scored_count_even_when_env_names_no_question_set(run):
    """Two question sets cannot both sit in ``Q``; a run that scored its rounds did S11."""
    _through_s10(run)
    _write(run / "round1" / "score" / "score.json", "{}")
    _write(run / "round2" / "score" / "score.json", "{}")
    out = _drive(run).stdout
    assert "[x] S11 " in out and "[-] S11 " not in out
    assert _current(out) == "S13"


def test_a_round_without_a_score_keeps_s11_current_and_is_named(run):
    _through_s10(run)
    _write(run / "round1" / "score" / "score.json", "{}")
    _write(run / "round2" / "sheet.md")
    out = _drive(run).stdout
    assert _current(out) == "S11"
    assert "round2" in out


def test_a_delivered_run_is_done(run):
    _through_s10(run)
    _write(run / "RESULT.md")
    out = _drive(run).stdout
    assert "[x] S13" in out
    assert _current(out) == "完成"


def test_the_current_step_names_the_step_file_to_read(run):
    out = _drive(run).stdout
    assert str(SCRIPT.parent.parent / "references" / "steps" / "S1.md") in out
    assert "S1 血缘解析" in out


def test_an_env_written_before_the_skills_split_gets_the_two_lines_that_fix_it(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "env.sh").write_text("export SKILL='/x/skills/scope-lineage'   # skill 目录\n. \"$SKILL/scripts/runlib.sh\"\n",
                                encoding="utf-8")
    out = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    skill = SCRIPT.resolve().parent.parent
    assert f"export SKILL='{skill}'" in out.stdout and f"export LINEAGE_SKILL='{skill.parent / 'scope-lineage'}'" in out.stdout


def test_a_current_env_gets_no_fix(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "env.sh").write_text("export SKILL='/x'\nexport LINEAGE_SKILL='/y'\n", encoding="utf-8")
    out = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True)
    assert "先改 env.sh" not in out.stdout


# ------------------------------------------------------------------ S2a (domain profile)


def _through_s2(run: Path) -> None:
    _write(run / "artifacts" / "task_a" / "lineage.json", "{}")
    _write(run / "corpus" / "tables.json", "{}")
    _write(run / "corpus" / "glossary.json", "{}")


def test_without_a_profile_or_a_decision_s2a_follows_s2(run):
    _through_s2(run)
    out = _drive(run).stdout
    assert _current(out) == "S2a"
    assert "steps/S2a.md" in out


def test_a_decision_file_skips_s2a(run):
    _through_s2(run)
    _write(run / "profile" / "DECISION", "skipped 不需要\n")
    out = _drive(run).stdout
    assert _current(out) == "S3"
    assert "[x] S2a" in out


def test_a_profile_given_at_s0_skips_s2a(run, tmp_path):
    profile = _write(tmp_path / "domain-profile.json", "{}")
    _write(run / "env.sh", f"export Q=\nexport DOMAIN_PROFILE='{profile}'   # 领域配置\n")
    _through_s2(run)
    out = _drive(run).stdout
    assert _current(out) == "S3"
    assert "[-] S2a" in out


def test_a_run_whose_packets_were_built_does_not_go_back_to_s2a(run):
    _through_s3(run)
    _status(run, [{"table": T1, "stage": "packet"}, {"table": T2, "stage": "packet"}])
    out = _drive(run).stdout
    assert _current(out) == "S4"
    assert "[-] S2a" in out


def test_a_profile_newer_than_the_packets_sends_the_run_back_to_s3(run):
    _through_s3(run)
    _status(run, [{"table": T1, "stage": "packet"}, {"table": T2, "stage": "packet"}])
    profile = _write(run / "profile" / "domain-profile.json", "{}")
    _write(run / "env.sh", f"export Q=\nexport DOMAIN_PROFILE='{profile}'\n")
    later = time.time() + 60
    os.utime(profile, (later, later))
    out = _drive(run).stdout
    assert _current(out) == "S3"
    assert "重建" in out


# ------------------------------------------------------------------ confirmations


def test_a_run_without_a_confirmations_directory_is_told_to_make_one(run):
    """FACTS and the replay after every write read $RUN/confirmations: S0 makes it, a run
    started before that is told the one command."""
    _through_s3(run)
    out = _drive(run).stdout
    assert 'mkdir -p "$RUN/confirmations"' in out
    (run / "confirmations").mkdir()
    assert "confirmations" not in _drive(run).stdout


@pytest.mark.parametrize("flags, stage", [(["fix_unconfirmed"], "reviewed"), (["review_stale"], "valid")])
def test_a_table_whose_slots_were_just_confirmed_gets_one_revision_not_a_bare_fix_record(run, flags, stage):
    _through_s3(run, (T1,))
    _status(run, [{"table": T1, "stage": stage, "flags": flags, "high": 1}])
    line = next(line for line in _drive(run).stdout.splitlines() if line.strip().startswith(T1))
    assert "确认回写" in line and "T4 核对" in line and "FACTS" in line
    assert "semantic fixed" not in line
    if stage == "valid":    # a review without high or medium findings: status alone cannot route it
        assert "--next fix 不列出" in line and "不审读" in line


# ------------------------------------------------------------------ digest after confirmation
#
# S12 writes answers into docs/ in place. The digest is the drafter's only input: one built
# before the answers neither lists them (``- Answered qN``) nor drops their ``- Open`` lines.
# S10b is deterministic (no model), so a digest older than a document of the run's tables
# is rebuilt; the catalog is not re-drafted (no S10c) but edited by hand in S10f.

RENDERED = [{"table": T1, "stage": "rendered"}, {"table": T2, "stage": "rendered"}]


def _later(path: Path, seconds: float) -> Path:
    moment = time.time() + seconds
    os.utime(path, (moment, moment))
    return path


def _confirmed_after_the_catalog(run: Path, table: str = T1) -> None:
    """A finished catalog, then S12 rewrote ``table``'s document and S9 re-rendered."""
    _through_s10(run)
    _write(run / "digest" / "digest.json", "{}")
    _write(run / "RESULT.md")
    _later(_write(run / "docs" / f"{table}.json", "{}"), 2)
    _status(run, RENDERED)


def test_a_document_newer_than_the_digest_sends_the_run_back_to_s10b(run):
    _confirmed_after_the_catalog(run)
    out = _drive(run).stdout
    assert _current(out) == "S10b"
    assert f"docs/{T1}.json" in out
    assert "不回 S10c" in out


def test_a_digest_rebuilt_after_the_documents_is_current(run):
    _confirmed_after_the_catalog(run)
    for name in ("digest.md", "digest.json"):
        _later(run / "digest" / name, 3)
    assert _current(_drive(run).stdout) != "S10b"


def test_either_digest_file_older_than_a_document_is_stale(run):
    _confirmed_after_the_catalog(run)
    _later(run / "digest" / "digest.md", 3)       # json still from before the confirmation
    assert _current(_drive(run).stdout) == "S10b"


def test_documents_of_tables_outside_the_run_do_not_make_the_digest_stale(run):
    _through_s10(run)
    _write(run / "RESULT.md")
    _later(_write(run / "docs" / "demo_dwd.other.json", "{}"), 2)
    _write(run / "blocked.txt", f"{T2}\n")
    _later(_write(run / "docs" / f"{T2}.json", "{}"), 2)
    _status(run, RENDERED)
    assert _current(_drive(run).stdout) == "完成"


def _digest_rebuilt(run: Path, answered: list | None = None) -> None:
    _confirmed_after_the_catalog(run)
    tables = [{"table": T1, "answered_questions": answered or []}, {"table": T2}]
    for name, text in (("digest.md", "x\n"), ("digest.json", json.dumps({"tables": tables}))):
        _later(_write(run / "digest" / name, text), 3)


def test_after_the_digest_is_rebuilt_the_catalog_is_edited_by_hand_not_redrafted(run):
    answer = {"id": "q2", "text": "编号跨来源唯一吗？", "answer": "只在来源内唯一。"}
    _digest_rebuilt(run, [answer])
    out = _drive(run).stdout
    assert _current(out) == "S10f"
    assert f"{T1} q2: 编号跨来源唯一吗？ -> 只在来源内唯一。" in out


def test_s10f_after_the_rebuild_is_done_once_catalog_changes_is_newer_than_the_digest(run):
    _digest_rebuilt(run)
    changes = run / "catalog_changes.md"
    _later(_write(changes, changes.read_text(encoding="utf-8") + "确认后无改动\n"), 4)
    out = _drive(run).stdout
    assert _current(out) == "S10g"           # the hand edits are rebuilt and checked again
    for name in ("onto/ontology.json", "catalog_check.txt"):
        _later(run / name, 5)
    assert _current(_drive(run).stdout) == "完成"


# A run built for later batches (appendix E: build_run.sh writes inputs.json) records, before S9, which run each
# document was written and reviewed in (doc_runs.py mark). A run that skips it has every table rewritten next batch.


def _batch_run_at_s9(run: Path) -> None:
    _through_s3(run)
    _write(run / "inputs.json", "{}")
    _status(run, [{"table": T1, "stage": "fixed"}, {"table": T2, "stage": "fixed"}])


def _marked(run: Path, tables: dict[str, Path]) -> None:
    _write(run / "doc_runs.json", json.dumps({t: {"run": os.path.realpath(r)} for t, r in tables.items()}))


def test_a_batch_run_reaching_s9_is_told_to_mark_first(run):
    _batch_run_at_s9(run)
    out = _drive(run).stdout
    assert _current(out) == "S9"
    assert "doc_runs.py\" mark \"$RUN\" --all" in out
    assert "appendix-E.md" in out and f"{T1}、{T2}" in out


def test_a_batch_run_whose_tables_are_all_marked_here_gets_no_mark_line(run):
    _batch_run_at_s9(run)
    _marked(run, {T1: run, T2: run})
    assert "doc_runs.py" not in _drive(run).stdout


def test_a_table_recorded_in_another_run_still_needs_its_mark(run, tmp_path):
    _batch_run_at_s9(run)
    _marked(run, {T1: run, T2: tmp_path / "older-run"})
    out = _drive(run).stdout
    line = next(line for line in out.splitlines() if "还没记在这次运行上" in line)
    assert T2 in line and T1 not in line


def test_a_run_without_inputs_json_gets_no_mark_line(run):
    _through_s3(run)
    _status(run, [{"table": T1, "stage": "fixed"}, {"table": T2, "stage": "fixed"}])
    assert "doc_runs.py" not in _drive(run).stdout


def test_a_batch_run_still_writing_documents_gets_no_mark_line_yet(run):
    _through_s3(run)
    _write(run / "inputs.json", "{}")
    _status(run, [{"table": T1, "stage": "fixed"}, {"table": T2, "stage": "valid"}])
    out = _drive(run).stdout
    assert _current(out) != "S9" and "doc_runs.py" not in out


# ---- 已确认的句子（S12 的确认核对） ----------------------------------------------------

def _marked_sentence(run: Path, table: str) -> None:
    _write(run / "docs" / f"{table}.json",
           json.dumps({"table": table, "columns": [{"column": "a", "watch": "有重复（已确认）。"}]}))


def test_marked_sentences_nobody_judged_are_named_from_s9_on(run):
    _through_s3(run)
    _marked_sentence(run, T1)
    _status(run, [{"table": T1, "stage": "fixed"}, {"table": T2, "stage": "drafted"}])
    assert "「已确认」的句子" not in _drive(run).stdout          # T2 is still being written
    _status(run, RENDERED)
    out = _drive(run).stdout
    assert f"{T1}  还没核对" in out and "steps/S12.md" in out
    assert _current(out) == "S10a"                               # a reminder, not a step


def test_no_marks_and_unreadable_documents_say_nothing(run):
    _through_s3(run)
    _write(run / "docs" / f"{T1}.json", "not json\n")
    _write(run / "docs" / f"{T2}.json", json.dumps({"table": T2}))
    _status(run, RENDERED)
    result = _drive(run)
    assert result.returncode == 0, result.stderr
    assert "「已确认」的句子" not in result.stdout


def test_material_a_document_was_not_read_against_is_shown_and_moves_no_step(run):
    _through_s9(run)
    before = _current(_drive(run).stdout)
    path = run / "status.json"
    report, times = json.loads(path.read_text(encoding="utf-8")), path.stat()
    report["tables"][0].update(flags=["leads_unread"], unread_leads={
        "dates": [{"column": "week_date", "distinct": 5}], "units": ["loan_amt"]})
    _write(path, json.dumps(report))
    os.utime(path, (times.st_atime, times.st_mtime))
    out = _drive(run).stdout
    assert _current(out) == before
    line = next(line for line in out.splitlines() if line.startswith(f"  {T1}  "))
    assert "week_date（5 个取值）" in line and "loan_amt" in line and T2 not in line
    _write(run / "blocked.txt", T1 + "\n")
    os.utime(run / "blocked.txt", (times.st_atime - 60, times.st_mtime - 60))
    assert "leads_unread" not in _drive(run).stdout
