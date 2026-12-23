"""``scripts/confirmed_check.py``: the sentences marked 已确认, beside the answers they rest on.

A mark says the owner or a platform query backs the sentence. Validation cannot compare meanings, so a sentence that
says more than its answer passed every check. The script finds the marked sentences and remembers, by digest, which
of them a reader has judged; the judging itself is template T10's. Tables here are made up.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology"
SCRIPT = SKILL / "scripts" / "confirmed_check.py"
TABLE = "demo_dwd.orders"


def _run(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


def _document(run: Path, note: str = "一个分区里 id 不重复（已确认），别的分区没有查。", table: str = TABLE) -> None:
    (run / "docs").mkdir(parents=True, exist_ok=True)
    (run / "docs" / f"{table}.json").write_text(json.dumps({
        "table": table,
        "summary": {"row": {"note": note, "observed": {"note": "已确认：工具写的槽位"}},
                    "questions": [{"id": "q1", "text": "id 是否唯一？", "answer": "是（已确认）"}],
                    "watch": [{"text": "口径待确认。"}, {"text": "未已确认的不算。"}]},
        "columns": [{"column": "amt", "watch": "单位是元（已确认）。含税与否已确认为含税。"}],
    }, ensure_ascii=False), encoding="utf-8")


def _confirm(run: Path, value: str = "dt=20260101 分区里 id 没有重复。", name: str = "2026-01-02.json") -> None:
    (run / "confirmations").mkdir(parents=True, exist_ok=True)
    (run / "confirmations" / name).write_text(json.dumps({
        "doc_format": "semantic-confirmations/1",
        "confirmations": [
            {"table": TABLE, "target": "question:q1", "asked": "id 是否唯一？", "value": value, "by": "o", "date": "2026-01-02"},
            {"table": "demo_dwd.other", "target": "question:q1", "asked": "别的表", "value": "别的回答"}],
    }, ensure_ascii=False), encoding="utf-8")


def _judge(run: Path, over: int = 0, premise: int = 0) -> None:
    digest = next(line.split()[1] for line in _run(run, TABLE).stdout.splitlines() if line.startswith("items_digest:"))
    (run / "confirmed").mkdir(exist_ok=True)
    (run / "confirmed" / f"{TABLE}.md").write_text(
        f"---\nitems_digest: {digest}\nover: {over}\npremise: {premise}\n---\n", encoding="utf-8")


@pytest.fixture()
def run(tmp_path: Path) -> Path:
    _document(tmp_path)
    _confirm(tmp_path)
    return tmp_path


def test_every_mark_is_numbered_in_its_whole_field(run) -> None:
    out = _run(run, TABLE)
    assert out.returncode == 0, out.stderr
    assert "summary.row.note" in out.stdout
    assert "一个分区里 id 不重复（已确认）【C1】，别的分区没有查。" in out.stdout
    assert "单位是元（已确认）【C2】。含税与否已确认【C3】为含税。" in out.stdout
    assert "C4" not in out.stdout


def test_the_answers_of_this_table_only_stand_beside_them(run) -> None:
    out = _run(run, TABLE).stdout
    assert "问：id 是否唯一？" in out and "答：dt=20260101 分区里 id 没有重复。" in out
    assert "别的回答" not in out


def test_a_table_without_marks_has_nothing_to_judge(run) -> None:
    _document(run, table="demo_dwd.plain", note="没有标记。")
    doc = run / "docs" / "demo_dwd.plain.json"
    doc.write_text(doc.read_text(encoding="utf-8").replace("已确认", "推断"), encoding="utf-8")
    assert "没有带「已确认」的句子" in _run(run, "demo_dwd.plain").stdout
    assert "demo_dwd.plain" not in _run(run, "--pending").stdout


def test_pending_lists_a_table_until_its_present_sentences_are_judged(run) -> None:
    out = _run(run, "--pending")
    assert out.returncode == 1 and f"{TABLE}  还没核对" in out.stdout
    _judge(run)
    out = _run(run, "--pending")
    assert out.returncode == 0, out.stdout
    assert "0 张表要核对" in out.stdout


@pytest.mark.parametrize("change", [
    lambda run: _document(run, note="所有分区里 id 都不重复（已确认）。"),
    lambda run: _confirm(run, value="没有查过。"),
])
def test_a_later_change_to_a_sentence_or_an_answer_asks_again(run, change) -> None:
    _judge(run)
    change(run)
    out = _run(run, "--pending")
    assert out.returncode == 1 and f"{TABLE}  核对之后" in out.stdout


def test_a_change_outside_the_marked_fields_does_not_ask_again(run) -> None:
    _judge(run)
    path = run / "docs" / f"{TABLE}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["summary"]["watch"].append({"text": "新的一句，没有标记。"})
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    assert _run(run, "--pending").returncode == 0


def test_sentences_judged_too_wide_stay_pending_and_a_premise_is_only_told(run) -> None:
    _judge(run, over=2)
    out = _run(run, "--pending")
    assert out.returncode == 1 and f"{TABLE}  有 2 处要收窄" in out.stdout
    _judge(run, premise=1)
    out = _run(run, "--pending")
    assert out.returncode == 0 and f"{TABLE}  有 1 条确认带着没核实的前提" in out.stdout


def test_an_unreadable_verdict_counts_as_not_judged(run) -> None:
    (run / "confirmed").mkdir()
    (run / "confirmed" / f"{TABLE}.md").write_text("没有 front matter\n", encoding="utf-8")
    out = _run(run, "--pending")
    assert out.returncode == 1 and "读不出" in out.stdout


def test_a_table_without_a_document_is_a_usage_error(run) -> None:
    assert _run(run, "demo_dwd.missing").returncode == 2
    assert _run(run / "nowhere", "--pending").returncode == 2
