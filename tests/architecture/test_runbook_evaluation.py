"""How the catalog evaluation (S11b) is wired into the runbook.

It is optional and never blocks a delivery. What the prompts must keep: the reviewer who writes
down what one must know has not seen the catalog, two reviewers do not see each other, and the
rules for telling the verdicts apart -- where two reviewers of one catalog used to differ most --
are spelled out the same for the reviewers and for the person who settles their differences.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from .test_next_step import _current, _drive, _through_s9, _write  # noqa: E402
from .test_runbook_fill import REFS, SHELLS, _fill  # noqa: E402
from .test_runbook_probes import run  # noqa: E402,F401  (the fixture)

JUDGE, MISSED, MODEL, SETTLE = (REFS / f"templates/T-eval-{name}.md" for name in ("judge", "missed", "model", "settle"))
STEP = REFS / "steps" / "S11b.md"


def _body(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("----8<----", 2)[1]


def _later(path: Path, seconds: float) -> Path:
    moment = time.time() + seconds
    os.utime(path, (moment, moment))
    return path


# ---- next_step.py --------------------------------------------------------------------

def test_without_an_evaluation_the_step_is_skipped_and_nothing_is_said(run):  # noqa: F811
    _through_s9(run)
    out = _drive(run).stdout
    assert "[-] S11b" in out and "eval_report.py" not in out


@pytest.mark.parametrize("report", [None, "older", "open"])
def test_an_evaluation_that_is_not_finished_says_so_without_moving_the_current_step(run, report):  # noqa: F811
    _through_s9(run)
    before = _current(_drive(run).stdout)
    _write(run / "evaluation/statements.json", "{}")
    verdicts = _write(run / "evaluation/verdicts/a.jsonl", "")
    if report:
        _write(run / "evaluation/REPORT.md", "**还没做完**：3 处，见第五节。\n" if report == "open" else "# done\n")
        _later(verdicts, 3 if report == "older" else -3)
    out = _drive(run).stdout
    assert _current(out) == before
    assert "[ ] S11b" in out and "eval_report.py\" report" in out


def test_a_finished_report_newer_than_the_verdicts_marks_the_step_done(run):  # noqa: F811
    _through_s9(run)
    _write(run / "evaluation/statements.json", "{}")
    _write(run / "evaluation/verdicts/a.jsonl", "")
    _later(_write(run / "evaluation/REPORT.md", "# done\n"), 3)
    out = _drive(run).stdout
    assert "[x] S11b" in out and "eval_report.py" not in out


# ---- the prompts ------------------------------------------------------------------------

@pytest.mark.parametrize("shell", SHELLS)
def test_the_prompts_fill(shell, tmp_path):
    directory = tmp_path / "run"
    _write(directory / "evaluation/statements.json", "")
    _write(directory / "evaluation/tables.md", "")
    out = tmp_path / "prompt.md"
    assert _fill(shell, directory, "eval-judge", out, "WHO=a").returncode == 0
    assert _fill(shell, directory, "eval-model", out, "WHO=b").returncode == 0
    assert _fill(shell, directory, "eval-missed", out, "MODE=先写", "WHO=a").returncode == 0
    assert _fill(shell, directory, "eval-missed", out, "MODE=后对", "WHO=a").returncode != 0
    _write(directory / "evaluation/missed/a.jsonl", "")
    assert _fill(shell, directory, "eval-missed", out, "MODE=后对", "WHO=a").returncode == 0
    assert _fill(shell, directory, "eval-missed", out, "MODE=先写", "WHO=a").returncode != 0
    assert _fill(shell, directory, "eval-settle", out, "MODE=定分歧").returncode != 0
    _write(directory / "evaluation/disputes.md", "")
    assert _fill(shell, directory, "eval-settle", out, "MODE=定分歧").returncode == 0


def test_the_one_who_writes_first_is_kept_away_from_the_catalog():
    first = _body(MISSED).split("**先写**", 1)[1].split("**后对**", 1)[0]
    assert "{RUN}/evaluation/tables.md" in first
    assert "不许" in first and "statements.md" in first and "{RUN}/docs" in first and "{RUN}/onto" in first


@pytest.mark.parametrize("path", [JUDGE, SETTLE])
def test_the_two_rules_reviewers_differed_on_are_spelled_out(path):
    text = _body(path)
    assert "主句" in text and "单位" in text
    assert "判「错」，不判「没依据」" in text
    assert "说宽了" in text


def test_the_third_reader_judges_by_the_same_rules():
    """What the third person says stands, so a rule only the reviewers know would be lost there."""
    def rules(path):
        return _body(path).split("容易判歪的几处，按下面来：\n", 1)[1].split("\n\n", 1)[0]
    assert rules(JUDGE) == rules(SETTLE) and rules(JUDGE).count("\n- ") >= 8


@pytest.mark.parametrize("path", [JUDGE, MISSED, MODEL])
def test_reviewers_do_not_see_each_other_and_check_their_own_file(path):
    text = _body(path)
    assert "另一位评审人" in text
    assert 'eval_report.py" check' in text


def test_the_words_the_prompts_ask_for_are_the_words_the_script_takes():
    import importlib.util

    scripts = REFS.parent / "scripts"
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("eval_report", scripts / "eval_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert all(word in _body(JUDGE) and word in _body(SETTLE) for word in module.VERDICTS)
    assert all(word in _body(MISSED) for word in (*module.ASPECTS, *module.COMPARED))
    assert all(word in _body(SETTLE) for word in module.COMPARED)


def test_the_step_is_optional_and_no_gate():
    text = STEP.read_text(encoding="utf-8")
    assert "可选" in text and "不当关卡" in text
    for name in ("eval_facts.py", "eval_list.py", "eval_report.py"):
        assert name in text
    assert "不同的人" in text


def test_the_examples_in_the_prompts_pass_the_check(tmp_path):
    """The lines a reviewer copies must be lines the script takes."""
    import json
    import re

    from eval_harness import LOAN, jsonl, make_list, make_run, script
    run = make_run(tmp_path)  # noqa: F811
    listing = make_list(run)
    rows = [json.loads(line) for line in re.findall(r"^\{.*\}$", _body(JUDGE), re.M)]
    pending = next(s["id"] for s in listing["statements"] if s["pending"])
    plain = [s["id"] for s in listing["statements"] if not s["pending"]]
    quote = [{"file": "t_loan.json", "quote": "WHERE is_test = 0"}]
    shown = {(pending if row["verdict"] == "待确认" else plain.pop(0)): row for row in rows}
    rest = [{"id": s["id"], "verdict": "对"} for s in listing["statements"] if s["id"] not in shown]
    path = jsonl(run / "evaluation/verdicts/a.jsonl", [
        *({**row, "id": key, **({"evidence": quote} if "evidence" in row else {})} for key, row in shown.items()), *rest])
    done = script("eval_report.py", "check", run, path)
    assert done.returncode == 0, done.stdout

    facts = [json.loads(line) for line in re.findall(r"^\{.*\}$", _body(MISSED), re.M) if '"aspect"' in line]
    path = jsonl(run / "evaluation/missed/a.jsonl", [{**row, "table": LOAN, **({"evidence": quote} if "evidence" in row else {})} for row in facts])
    assert all("漏了" in line for line in script("eval_report.py", "check", run, path).stdout.splitlines()[:-1])
    path = jsonl(run / "evaluation/model/a.jsonl", [json.loads(line) for line in re.findall(r"^\{.*\}$", _body(MODEL), re.M)])
    done = script("eval_report.py", "check", run, path)
    assert done.returncode == 0, done.stdout


def test_the_step_hands_over_what_was_measured_too():
    text = STEP.read_text(encoding="utf-8")
    command = next(line for line in text.splitlines() if "eval_list.py" in line and "--materials" in line)
    assert "$PROFILES" in command and "$RUN/probes" in command
    assert "eval_facts.py\" \"$RUN\" --out" in text


@pytest.mark.parametrize("path", [JUDGE, SETTLE])
def test_what_two_reviewers_read_differently_in_a_full_run_is_settled(path):
    """A condition on an upstream column, a wrong claim inside an open question, a snapshot's scope."""
    text = _body(path)
    assert "「写成条件」" in text and "来源表的列" in text
    assert "同一条里另有说法和材料相反的，判「错」" in text
    assert "唯一范围" in text and "同一份快照" in text
    assert "照样逐条判" in text


def test_a_fact_the_catalog_has_half_of_and_a_document_that_is_wrong_have_a_verdict():
    second = _body(MISSED).split("**后对**", 1)[1]
    assert "只写了一部分" in second and "按缺的那部分判" in second
    assert "写明错在文档还是目录" in second
    assert "没有报表登记的目录跳过" in second


def test_the_modelling_prompts_say_which_tables_count_and_how_opinions_merge():
    model, settle = _body(MODEL), _body(SETTLE)
    assert "没有的段跳过" in model and "上游表" in model
    merging = settle.split("**合并建模**", 1)[1]
    assert "needs_data" in merging and "题号不同" in merging and "数目不准" in merging


@pytest.mark.parametrize("path", [JUDGE, MISSED, SETTLE])
def test_a_quote_names_its_file_within_one_of_the_material_directories(path):
    assert "从哪个材料目录往下写都行" in _body(path)


def test_the_one_who_merges_uses_the_same_two_rules():
    merging = _body(SETTLE).split("**合并查漏**", 1)[1].split("**合并建模**", 1)[0]
    assert "按缺的那部分判" in merging and "只有文档写错" in merging


@pytest.mark.parametrize("path", [JUDGE, SETTLE])
def test_what_a_second_run_still_read_differently_is_settled(path):
    """An unproven claim the material settles, a half sentence with no source, and what one measured partition shows."""
    text = _body(path)
    assert "只说「没证明」「没说明」" in text and "据此把相同的说成不同" in text
    assert "夹带的半句" in text
    assert "实测只说明那一个分区" in text and "只是线索" in text


def test_what_a_full_trial_of_the_prompts_left_open_is_settled():
    for path in (JUDGE, SETTLE):  # calling two different codes one, beside "not proven": the reviewers split here
        assert "两样都有的，判「错」" in _body(path)
    assert "同一份快照里唯一" in _body(MODEL)  # both modelling reviewers raised a snapshot's ``global`` as a mistake
    assert "另一个模式的数不用报" in _body(MISSED)


@pytest.mark.parametrize("language,asks", [
    ("zh-CN", ("任务 JSON 目录：", "表元数据目录：", "其他材料：", "不看材料目录旁边", "同一个原因", "needs_data")),
    ("en", ("Task JSON directory:", "Table metadata directory:", "Other material:", "beside the material", "one cause", "needs_data"))])
def test_the_prompt_for_another_agent_says_what_a_trial_had_to_guess(language, asks):
    guide = (REFS.parents[2] / "docs" / language / "ontology-evaluation.md").read_text(encoding="utf-8")
    prompt = guide.split("```text\n", 1)[1].split("```", 1)[0]
    assert [ask for ask in asks if ask not in prompt] == []
