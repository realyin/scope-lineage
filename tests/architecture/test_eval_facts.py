"""The input-facts table (``skills/scope-lineage-ontology/scripts/eval_facts.py``).

A catalog can pass every check and still be built on the wrong inputs: tables with a writing
task left out, a dictionary that bound nothing, code values nobody can explain. The script
states those numbers and judges none of them. What it must never do is print 0 for something
it could not read. All data here is made up.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "skills/scope-lineage-ontology/scripts/eval_facts.py"


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _card(name: str, writers=(), readers=()) -> dict:
    return {
        "table": f"cat.{name}",
        "produced_by": [{"task": t, "statement_id": "stmt:001"} for t in writers],
        "consumed_by": [{"task": t, "statement_id": "stmt:001"} for t in readers],
    }


@pytest.fixture
def run(tmp_path: Path) -> Path:
    _write(tmp_path / "tables.txt", "demo_dwd.loan_df\ndemo_ods.channel\n")
    _write(tmp_path / "corpus/tables.json", {"tables": [
        _card("demo_dwd.loan_df", writers=["t_loan"]),
        _card("demo_ods.channel", readers=["t_loan"]),
        _card("demo_dwd.repay_di", writers=["t_repay"]),
        _card("demo_ods.loan_src", readers=["t_loan"]),
        _card("demo_ods.repay_src", readers=["t_repay"]),
    ]})
    _write(tmp_path / "corpus/glossary.json", {"dictionary_applied": {
        "source": {"file": "codes.csv", "rows": 9}, "summary": {"bound": 0, "unbound": 3}}})
    _write(tmp_path / "onto/ontology.json", {
        "code_sets": [{"id": "code:s", "values": [
            {"value": "1", "meaning": "normal", "unconfirmed": False},
            {"value": "2", "meaning": "", "unconfirmed": True}]},
            {"id": "code:branch", "value_kind": "label", "values": [
                {"value": "North", "meaning": "", "kind": "label", "unconfirmed": False}, {"value": "7", "meaning": "", "unconfirmed": True},
                {"value": "South", "meaning": "", "kind": "label", "unconfirmed": True}]}],
        "concepts": [{"id": "concept:loan", "attributes": [
            {"id": "attr:loan.amt", "category": "measure", "notes": "待 owner 确认：单位"},
            {"id": "attr:loan.fee", "category": "measure", "unit": "CNY"},
            {"id": "attr:loan.name", "category": "descriptive"}]}],
        "metrics": [{"id": "metric:a", "dimensions": []}, {"id": "metric:b", "dimensions": ["concept:loan"]}],
        "representations": [
            {"table": "demo_dwd.loan_df", "grain": {"source": "proven"}},
            {"table": "demo_ods.channel", "grain": {"source": "inferred"}}],
    })
    _write(tmp_path / "catalog_changes.md",
           "## 说明\n\n格式：`<概念 id> states skip: <理由>`\n- concept:loan states skip: no life cycle\n- demo_dwd.loan_df#r1 skip: load window\n")
    return tmp_path


def _facts(run: Path) -> str:
    done = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout


def _row(text: str, label: str) -> str:
    rows = [line for line in text.splitlines() if line.startswith("|") and label in line]
    assert len(rows) == 1, (label, text)
    return rows[0]


def test_a_table_with_a_writer_left_out_is_named(run):
    text = _facts(run)
    assert "有写入任务却没收的表 | 1 张" in text
    assert "- `demo_dwd.repay_di`（写它的任务 1 个）" in text


def test_tables_only_read_are_counted_and_ranked_by_reads_of_the_selected_tasks(run):
    text = _facts(run)
    assert "只被读、这批任务里没有写它的、没收的表 | 2 张" in text
    assert "其中 1 张只被没收的任务读到" in text
    assert "`demo_ods.loan_src`（1）" in text
    assert "demo_ods.repay_src" not in text


def test_the_second_layer_names_at_most_twenty_tables(run):
    cards = [_card(f"demo_ods.src_{n:02d}", readers=["t_loan"]) for n in range(30)]
    _write(run / "corpus/tables.json", {"tables": [_card("demo_dwd.loan_df", writers=["t_loan"]), *cards]})
    text = _facts(run)
    assert text.count("`demo_ods.src_") == 20
    assert "其余 10 张" in text


def test_how_many_selected_tables_have_a_writing_task(run):
    assert "| 1 张有，1 张没有 |" in _row(_facts(run), "收进来的表有没有加工 SQL")


def test_a_selected_table_without_a_card_is_unknown_not_source(run):
    _write(run / "tables.txt", "demo_dwd.loan_df\ndemo_dwd.gone\n")
    row = _row(_facts(run), "收进来的表有没有加工 SQL")
    assert "1 张有，0 张没有" in row and "1 张表卡里找不到" in row


def test_the_catalog_numbers(run):
    text = _facts(run)
    assert "| 3 / 5 |" in _row(text, "码值含义未知")  # a name needs no meaning; a code beside it does
    assert "| 1 / 2 |" in _row(text, "度量单位待确认")
    assert "| 1 / 2 |" in _row(text, "粒度未证明")
    assert "| 1 / 2 |" in _row(text, "没写维度的指标")


def test_skip_lines_do_not_count_the_line_that_explains_the_format(run):
    assert "| 2 行 |" in _row(_facts(run), "跳过")


@pytest.mark.parametrize("line,counted", [
    ("- demo_dwd.a demo_dwd.b candidate skip: different keys", True),
    ("- demo_dwd.a.repay_no missing participant skip: an event", True),
    ("## states skip", False),
    ("以下规则记为 skip：", False),
    ("- demo_dwd.a#r1 skip:", False),
])
def test_what_counts_as_a_skip_line(run, line, counted):
    _write(run / "catalog_changes.md", line + "\n")
    assert f"| {int(counted)} 行 |" in _row(_facts(run), "跳过")


def test_a_dictionary_that_bound_nothing_comes_first(run):
    rows = [line for line in _facts(run).splitlines() if line.startswith("|")]
    assert "字典绑定" in rows[2] and "| 0 列 |" in rows[2]


def test_a_dictionary_that_bound_something_does_not_jump_the_queue(run):
    _write(run / "corpus/glossary.json", {"dictionary_applied": {"summary": {"bound": 4}}})
    text = _facts(run)
    rows = [line for line in text.splitlines() if line.startswith("|")]
    assert "字典绑定" not in rows[2] and "| 4 列 |" in _row(text, "字典绑定")


def test_no_dictionary_given_is_not_zero(run):
    _write(run / "corpus/glossary.json", {"terms": []})
    assert "| 没给字典 |" in _row(_facts(run), "字典绑定")


@pytest.mark.parametrize("name,labels", [
    ("corpus/tables.json", ["有写入任务却没收的表", "只被读、这批任务里没有写它的、没收的表", "收进来的表有没有加工 SQL"]),
    ("tables.txt", ["有写入任务却没收的表", "只被读、这批任务里没有写它的、没收的表", "收进来的表有没有加工 SQL"]),
    ("corpus/glossary.json", ["字典绑定"]),
    ("onto/ontology.json", ["码值含义未知", "度量单位待确认", "粒度未证明", "没写维度的指标"]),
    ("catalog_changes.md", ["跳过"]),
])
@pytest.mark.parametrize("damage", ["missing", "broken"])
def test_what_cannot_be_read_says_so(run, name, labels, damage):
    if damage == "missing":
        (run / name).unlink()
    elif name.endswith(".json"):
        (run / name).write_text("{not json", encoding="utf-8")
    else:
        (run / name).write_bytes(b"\xff\xfe\x00bad")
    text = _facts(run)
    for label in labels:
        assert "| 读不到 |" in _row(text, label), label


def test_a_section_missing_from_the_catalog_is_unreadable_not_zero(run):
    _write(run / "onto/ontology.json", {"code_sets": []})
    text = _facts(run)
    assert "| 0 / 0 |" in _row(text, "码值含义未知")
    assert "| 读不到 |" in _row(text, "没写维度的指标")


def test_every_number_names_its_source_file(run):
    for line in _facts(run).splitlines():
        if line.startswith("| ") and "---" not in line and "读自" not in line:
            assert "`" in line.split("|")[3], line


def test_a_missing_run_directory_exits_2(tmp_path):
    done = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "no")], capture_output=True, text=True)
    assert done.returncode == 2


def test_units_neither_written_nor_flagged_are_counted_apart(tmp_path):
    run = tmp_path / "run"
    _write(run / "onto/ontology.json", {"concepts": [{"id": "concept:x", "attributes": [
        {"id": "attr:x.a", "category": "measure", "unit": "元"}, {"id": "attr:x.b", "category": "measure"},
        {"id": "attr:x.c", "category": "measure", "notes": "待 owner 确认：单位"}]}], "metrics": [{"id": "metric:m"}]})
    done = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True, encoding="utf-8")
    assert "| 度量没写单位也没标待确认（个 / 度量总数） | 1 / 3 |" in done.stdout
    assert "| 指标没写单位也没标待确认（个 / 指标总数） | 1 / 1 |" in done.stdout


def test_the_table_can_be_written_in_utf8_whatever_the_console(tmp_path):
    run = tmp_path / "run"
    _write(run / "onto/ontology.json", {})
    out = run / "evaluation" / "facts.md"
    done = subprocess.run([sys.executable, str(SCRIPT), str(run), "--out", str(out)],
                          env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}, capture_output=True)
    assert done.returncode == 0, done.stderr
    assert out.read_text(encoding="utf-8").startswith("# 输入事实表")


UPSTREAM = "上游任务，这批里没有它的 SQL"


def _parsed(run: Path, task: str, *upstream: tuple[str | None, str | None], folder: str = "") -> None:
    _write(run / "artifacts" / folder / task / "lineage.json", {"task_id": task, "task_dependencies": {
        "upstream_tasks": [{"task_id": number, "task_name": name} for number, name in upstream]}})


def test_an_upstream_task_the_scheduler_knows_but_the_run_lacks_is_named(run):
    """Only tables with SQL in the run count as written; the scheduler may know more writers."""
    _parsed(run, "t_loan", ("11", "t_loan_src"), ("12", "t_repay"), ("13", None), folder="sub")
    _parsed(run, "t_repay", ("14", "t_repay_src"))
    text = _facts(run)
    assert "| 2 个 |" in _row(text, UPSTREAM)  # t_repay is here; t_repay_src feeds a table that was not selected
    assert "`t_loan_src`（1）" in text and "`13`（1）" in text and "t_repay_src" not in text


def test_no_registered_upstream_is_not_zero_missing(run):
    _parsed(run, "t_loan")
    assert "没有登记上游任务" in _row(_facts(run), UPSTREAM)


@pytest.mark.parametrize("damage", ["missing", "broken"])
def test_upstream_tasks_that_cannot_be_read_say_so(run, damage):
    if damage == "broken":
        _write(run / "artifacts/t_loan/lineage.json", "{")
    assert "读不到" in _row(_facts(run), UPSTREAM)


def test_a_table_only_read_is_not_said_to_have_no_writer(run):
    """Its writer may exist outside the tasks this run was given."""
    assert "这批任务里没有写它的" in _facts(run)
