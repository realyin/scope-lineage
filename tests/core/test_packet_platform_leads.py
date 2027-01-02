"""Packet section 7 beside what the platform declares and what its exporter suspects.

A declared key stands next to the grain measured for it; expected sources next to those
read; the category, additivity, business dates, grain choice and pitfalls are marked 候选 or
线索 and never reach the conclusions. Only the declared keys do: they change when somebody
edits the table, not when a day passes."""

from __future__ import annotations

from pathlib import Path

import pytest

from .table_semantics_demo import CORPUS, packet_of, parse_corpus, read_json
from .test_packet_table_profiles import DEMO_TABLE, packed, page, profile

SIGNED = {"source": "exporter_inference", "model": "m", "confidence": "high", "evidence": "by its name"}
RULED = {"source": "exporter_rule", "model": None, "confidence": None, "evidence": None}


@pytest.fixture(scope="module")
def lineage(tmp_path_factory) -> Path:
    return parse_corpus(CORPUS, tmp_path_factory.mktemp("lineage") / "lineage")


def told(**over) -> dict:
    """A profile with every optional part this file is about."""
    doc = profile(**over)
    columns = {c["column"]: c for c in doc["columns"]}
    columns["customer_id"].update(declared={"is_primary_key": True, "is_unique": False}, candidates={
        "category": {"value": "identifier", **SIGNED}, "sensitive": {"sources": ["exporter_rule"], "model": None}})
    columns["gender_cd"]["candidates"] = {"category": {"value": "description", **RULED}}
    columns["register_time"]["candidates"] = {
        "category": {"value": "time", **SIGNED}, "business_date": {"sources": ["exporter_inference"], "model": "m"},
        "additivity": {"value": "not_additive", **RULED}}
    doc["columns"].append({
        "column": "credit_amt", "type": "decimal(18,2)", "null_rows": 0, "empty_rows": 0, "distinct": 9,
        "distinct_exact": True, "flags": [], "min": "1.00", "max": "9.00", "candidates": {
            "category": {"value": "measure", **SIGNED}, "additivity": {"value": "within_partition", **SIGNED}}})
    doc["grain_tests"][0]["source"] = "platform_key"
    doc.update(
        quality_checks=[{"description": "主键唯一性校验", "expected_partitions": {"src": ["a", "c"]}}],
        source_conflict={"column": "src", "expected": ["a", "c"], "measured": ["a", "b"], "missing": ["c"],
                         "unexpected": ["b"]},
        snapshot_leads=[{"column": "register_time", "latest": "2026-01-01", "rows_at_latest": 75, "rows": 100},
                        {"column": "load_date", "latest": "2026-01-02", "rows_at_latest": 100, "rows": 100},
                        {"column": "call_time", "latest": "23:59:58", "rows_at_latest": 3, "rows": 100}],
        risks=["SQL 依赖 CURRENT_DATE"],
        candidates={"grain": {"columns": ["customer_id"], "source": "platform_key"},
                    "pitfalls": [{"text": "credit_amt 有负值", "severity": "high", "about": ["negative"],
                                  "source": "exporter_inference", "model": "m"}],
                    "join_advice": [{"text": "按 customer_id 关联", "source": "exporter_inference", "model": "m"}]})
    return doc


def line(text: str, start: str) -> str:
    (found,) = [x for x in text.splitlines() if x.startswith(start)]
    return found


def test_the_new_parts_are_valid_and_a_profile_without_them_still_is(tmp_path, lineage) -> None:
    from scope_lineage.semantics.schema import TABLE_PROFILE_FORMAT, schema_errors

    assert schema_errors(told(), TABLE_PROFILE_FORMAT) == [] == schema_errors(profile(), TABLE_PROFILE_FORMAT)
    plain = page(packed(tmp_path, lineage, profile()))
    assert "7.8" not in plain and "声明" not in plain and "候选" not in plain and "提出" not in plain


@pytest.mark.parametrize("test, said", [
    ({"duplicate_groups": 0}, "实测重复组 0，该分区内唯一，与声明相符"),
    ({"duplicate_groups": 7}, "实测重复组 7，与声明不符：粒度以实测为准，冲突写进 `watch`"),
    ({"duplicate_groups": 0, "keys_have_null_or_empty": True}, "键含空值，实测不判"),
    ({"columns": ["customer_id", "dt"]}, "实测重复组 0，该分区内唯一，与声明相符"),
    ({"columns": ["gender_cd"]}, "没有测过这个列组，不能当作唯一"),
])
def test_a_declared_key_stands_next_to_the_grain_measured_for_it(tmp_path, lineage, test, said) -> None:
    doc = told()
    doc["grain_tests"][0].update(test)
    found = line(page(packed(tmp_path, lineage, doc)), "- 平台声明的主键")
    assert "`customer_id`" in found and "声明，不是实测" in found and said in found


def test_a_column_declared_unique_is_compared_too(tmp_path, lineage) -> None:
    doc = told()
    doc["columns"][1]["declared"] = {"is_unique": True}
    assert "没有测过" in line(page(packed(tmp_path, lineage, doc)), "- 平台声明唯一的列 `gender_cd`")


def test_the_choice_of_grain_and_who_proposed_each_test_are_shown(tmp_path, lineage) -> None:
    text = page(packed(tmp_path, lineage, told()))
    assert "| 列组 | 重复组 | 重复行 | 键含空值 | 谁提出测它 |" in text and "| 否 | 平台登记的主键 |" in text
    assert "未确认" in line(text, "- 候选粒度") and "`customer_id`" in line(text, "- 候选粒度")


def test_expected_sources_stand_against_measured_ones(tmp_path, lineage) -> None:
    found = line(page(packed(tmp_path, lineage, told())), "- 来源冲突")
    assert "`src`" in found and "登记了、没测到 `c`" in found and "测到了、没登记 `b`" in found and "dt=20260101" in found


def test_how_many_rows_hold_the_latest_date_is_a_lead(tmp_path, lineage) -> None:
    text = page(packed(tmp_path, lineage, told()))
    assert "最新值占 75 行（75.0%）" in line(text, "- `register_time`：最早")
    assert "最新值 2026-01-02 占 100 行（100.0%）" in line(text, "- `load_date`")
    assert "call_time" not in text and "不到一半的 1 列见 profile.json" in text


def test_candidates_are_grouped_and_marked_unconfirmed(tmp_path, lineage) -> None:
    text = page(packed(tmp_path, lineage, told()))
    section = text.split("### 7.8", 1)[1]
    assert "没有一条经过确认" in section.splitlines()[0]
    assert line(section, "- 候选标识列") == "- 候选标识列（导出方推断，置信度 high）：`customer_id`"
    assert "`credit_amt`" in line(section, "- 候选度量列")
    assert line(section, "- 候选可加性：同一分区内可加，跨分区不可加").endswith("：`credit_amt`")
    assert "`register_time`" in line(section, "- 候选业务日期")
    assert "先问能不能写" in line(section, "- 候选敏感列") and "`customer_id`" in line(section, "- 候选敏感列")
    assert "主键唯一性校验" in line(section, "- 平台登记的质量检查") and "不说明查过了" in section
    assert "credit_amt 有负值" in line(section, "- 线索（导出方推断，严重度 high）")
    assert "CURRENT_DATE" in line(section, "- 线索（导出方规则）")
    assert "1 条" in line(section, "- 连接建议") and "profile.json" in line(section, "- 连接建议")
    # a date is not added up and a description column needs no lead
    assert "不可加" not in section.replace("跨分区不可加", "") and "候选描述" not in section


def test_only_the_declared_keys_reach_the_digest(tmp_path, lineage) -> None:
    def digest(doc, name):
        return packet_of(packed(tmp_path, lineage, doc, name=name))["packet_digest"]

    base = told()
    first = digest(base, "a")
    moved = told()
    for key in ("quality_checks", "source_conflict", "snapshot_leads", "risks", "candidates"):
        moved.pop(key)
    for column in moved["columns"]:
        column.pop("candidates", None)
    moved["grain_tests"][0].pop("source")
    assert digest(moved, "b") == first
    conclusions = packet_of(packed(tmp_path, lineage, base, name="c"))["profile"]
    assert conclusions["declared_keys"] == {"primary_key": ["customer_id"]}
    undeclared = told()
    undeclared["columns"][0].pop("declared")
    assert digest(undeclared, "d") != first
    assert "declared_keys" not in packet_of(packed(tmp_path, lineage, undeclared, name="e"))["profile"]


def test_an_empty_probe_still_shows_what_is_declared(tmp_path, lineage) -> None:
    doc = told()
    doc["probe"].update(status="empty", rows=0)
    doc.update(grain_tests=[], source_coverage=[])
    for key in ("source_conflict", "snapshot_leads", "candidates"):
        doc.pop(key)
    packets = packed(tmp_path, lineage, doc)
    text = page(packets)
    assert "没有测过这个列组" in line(text, "- 平台声明的主键") and "主键唯一性校验" in text
    assert packet_of(packets)["profile"]["declared_keys"] == {"primary_key": ["customer_id"]}
    assert read_json(packets / DEMO_TABLE / "profile.json")["profile"]["quality_checks"]
