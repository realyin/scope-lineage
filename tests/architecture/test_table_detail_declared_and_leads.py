"""``table_detail_to_profile.py``: what the platform declares and what the exporter suspects.

Descriptions, key marks and quality checks are declarations; the category, additivity,
grain choice, pitfalls and join advice are the exporter's candidates, each with its source;
a mark that holds no boolean, and whatever else is left out, is named under ``dropped``."""

from __future__ import annotations

import json

import pytest
from jsonschema import Draft7Validator

from scope_lineage.metadata.schema_metadata import column_descriptions_for_table, load_schema
from scope_lineage.redaction import redact

from .test_table_detail_to_profile import (  # noqa: F401  (module is a fixture)
    SCHEMA,
    column,
    export,
    field,
    load,
    measure,
    module,
    run,
)


def converted(module, tmp_path, doc) -> dict:  # noqa: F811
    code, path = run(module, tmp_path, doc)
    assert code == 0
    profile = load(path)
    assert list(Draft7Validator(SCHEMA).iter_errors(profile)) == []
    return profile


def dropped(profile, what) -> list[str]:
    return [d["reason"] for d in profile["dropped"] if what in d["what"]]


def with_field(name="status", dtype="string", **over) -> dict:
    return {**field(name), "type": dtype, **over}


def inferred(**inferences) -> dict:
    return {"model": "some-model", "inferences": inferences}


# ------------------------------------------------------------------ declarations


def test_descriptions_are_kept_and_masked(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[
        with_field(description="order status: 1 paid, 2 closed; see demo_dim.d_code[code_type=STATUS]"),
        with_field("note", description="ask Someone, a@b.com or 13800001111"), with_field("bare")])
    doc["platform"]["table_desc"] = "grain: one row an order\nowner Someone +8613800001111"
    profile = converted(module, tmp_path, doc)
    assert column(profile, "status")["description"].endswith("demo_dim.d_code[code_type=STATUS]")
    assert column(profile, "note")["description"] == "ask <person>, <email> or <phone>"
    assert "description" not in column(profile, "bare")
    assert profile["platform"]["description"] == "grain: one row an order\nowner <person> <phone>"


@pytest.mark.parametrize("text", [
    "a@b.com", "13800001111", "+8613800001111", "110101199003070011", "130503670401001",
    "order 123456789012345", "20260101", "2026-01-01 amount 1500000", "T+1 20260802"])
def test_the_scripts_masking_says_what_the_packages_does(module, text) -> None:  # noqa: F811
    assert module.masked(text) == redact(text)


def test_a_table_description_of_empty_headings_is_dropped_with_its_reason(module, tmp_path) -> None:  # noqa: F811
    doc = export()
    doc["platform"]["table_desc"] = "范围:\n粒度：\n\n使用说明:\n"
    profile = converted(module, tmp_path, doc)
    assert "description" not in profile["platform"]
    assert dropped(profile, "table description")


def test_only_booleans_are_accepted_as_platform_marks(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[
        with_field("order_no", platform_constraint={"isPk": "true", "isUnique": "false", "isNull": False, "isEnum": ""}),
        with_field("status", platform_constraint={"isPk": "", "isUnique": "ENUM", "isNull": "ENUM", "isEnum": "SET"}),
        with_field("kind", platform_constraint={"isNull": "ENUM"}), with_field("bare", platform_constraint={})])
    profile = converted(module, tmp_path, doc)
    assert column(profile, "order_no")["declared"] == {
        "is_unique": False, "is_null": False}
    assert profile["platform"]["primary_key"] == ["order_no"]
    for name in ("status", "kind", "bare"):
        assert "declared" not in column(profile, name)
    assert dropped(profile, "platform mark isNull of kind, status") == ["holds 'ENUM', not true or false"]
    assert dropped(profile, "platform mark isUnique of status") == ["holds 'ENUM', not true or false"]
    assert dropped(profile, "platform mark isEnum of status") == ["holds 'SET', not true or false"]


def test_quality_checks_keep_what_is_checked_and_the_partitions_expected(module, tmp_path) -> None:  # noqa: F811
    task = {"taskOwner": "someone@example.com", "ownerName": "Someone", "name": "dqc_private_name",
            "description": "uniqueness, set by Someone",
            "partitionExpression": "dt=${yyyyMMdd}/src_sys=[b,a]",
            "taskList": [{"partitionExpression": "dt=${yyyyMMdd}/src_sys=[c]", "createBy": "x@example.com",
                          "dependenceTaskOwner": "y@example.com"}]}
    doc = export(quality_tasks=[task, dict(task), {"description": "", "partitionExpression": "dt=[20260101]/src_sys="}])
    profile = converted(module, tmp_path, doc)
    assert profile["quality_checks"] == [
        {"description": "uniqueness, set by <person>", "expected_partitions": {"src_sys": ["a", "b", "c"]}}]
    assert dropped(profile, "quality check (1)") == ["it repeats another one, word for word"]
    assert "dqc_private_name" not in json.dumps(profile) and "example.com" not in json.dumps(profile)


# ------------------------------------------------------------------ measured against declared


def test_the_source_conflict_is_kept_as_lists(module, tmp_path) -> None:  # noqa: F811
    doc = export()
    doc["overview"]["source_conflict"] = "质量任务期望来源 ['a', 'z']，实测 ['a', 'b']；缺失=['z']，额外=['b']"
    assert converted(module, tmp_path, doc)["source_conflict"] == {
        "column": "src_sys", "expected": ["a", "z"], "measured": ["a", "b"], "missing": ["z"], "unexpected": ["b"]}


def test_a_source_conflict_in_other_words_is_dropped_and_said(module, tmp_path) -> None:  # noqa: F811
    doc = export()
    doc["overview"]["source_conflict"] = "sources differ"
    profile = converted(module, tmp_path, doc)
    assert "source_conflict" not in profile and dropped(profile, "source conflict")


def test_grain_tests_say_who_proposed_them_and_the_choice_is_a_candidate(module, tmp_path) -> None:  # noqa: F811
    doc = export()
    base = {"dup_rows": 0, "keys_have_null_or_empty": False, "sql": ""}
    doc["overview"]["grain"] = {
        "tested": [{**base, "source": "平台PK", "cols": ["order_no"], "dup_groups": 2},
                   {**base, "source": "下游join键#3", "cols": ["cust_no"], "dup_groups": 1},
                   {**base, "source": "LLM推断候选", "cols": ["order_no", "status"], "dup_groups": 0},
                   {**base, "source": "another way", "cols": ["status"], "dup_groups": 9}],
        "chosen": {"cols": ["order_no", "status"], "source": "LLM推断候选"}}
    profile = converted(module, tmp_path, doc)
    assert [t["source"] for t in profile["grain_tests"]] == [
        "platform_key", "downstream_join_key", "exporter_inference", "another way"]
    assert profile["candidates"]["grain"] == {"columns": ["order_no", "status"], "source": "exporter_inference"}


def test_snapshot_risks_are_counts_and_their_repeats_among_the_risks_are_dropped(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[field("order_no"), field("etl_time"), with_field("phone_time", sensitivity_level="s"), field("bad")])
    row = {"distinct_count": 3, "max_value": "2026-01-01", "rows_total": 10, "rows_max_snapshot": 9, "stats_ok": True}
    doc["overview"]["snapshot_risks"] = [
        {"column": "etl_time", **row}, {"column": "phone_time", **row},
        {"column": "bad", **row, "stats_ok": False, "rows_max_snapshot": None}]
    doc["overview"]["risks"] = ["possible_snapshot_column: column=etl_time, distinct=3", "SQL uses CURRENT_DATE, ask a@b.com"]
    profile = converted(module, tmp_path, doc)
    assert profile["snapshot_leads"] == [
        {"column": "etl_time", "latest": "2026-01-01", "rows_at_latest": 9, "rows": 10, "distinct": 3}]
    assert profile["risks"] == ["SQL uses CURRENT_DATE, ask <email>"]
    assert dropped(profile, "snapshot risk of phone_time") and dropped(profile, "snapshot risk of bad")
    assert dropped(profile, "possible_snapshot_column")


# ------------------------------------------------------------------ candidates


def test_a_category_is_a_candidate_with_its_evidence_or_the_rule_that_gave_it(module, tmp_path) -> None:  # noqa: F811
    doc = export(
        fields=[with_field("cust_no", category="外键", category_source="llm"),
                with_field("is_new", category="描述", category_source="rule"),
                with_field("odd", category="brand new word", category_source="llm"), with_field("bare")],
        llm=inferred(categories={"cust_no": {"category": "外键", "confidence": "high", "evidence": "joins d_cust, says Someone"},
                                 "odd": {"category": "brand new word", "confidence": "high", "evidence": "x"}}))
    profile = converted(module, tmp_path, doc)
    assert column(profile, "cust_no")["candidates"]["category"] == {
        "value": "foreign_key", "source": "exporter_inference", "model": "some-model", "confidence": "high",
        "evidence": "joins d_cust, says <person>"}
    assert column(profile, "is_new")["candidates"]["category"] == {
        "value": "description", "source": "exporter_rule", "model": None, "confidence": None, "evidence": None}
    assert "candidates" not in column(profile, "odd") and "candidates" not in column(profile, "bare")
    assert dropped(profile, "category of odd")


@pytest.mark.parametrize("said, value", [
    ("可加", "additive"), ("不可加", "not_additive"), ("同 dt 可加，跨 dt 不可加", "within_partition")])
def test_additivity_is_a_candidate(module, tmp_path, said, value) -> None:  # noqa: F811
    guess = {"unit": "元", "addability": said, "confidence": "medium", "evidence": "by name"}
    doc = export(fields=[{**measure(), "unit_llm": guess, "unit_addability": "元（LLM推断）；" + said}], llm=inferred())
    assert column(converted(module, tmp_path, doc), "amount")["candidates"]["additivity"] == {
        "value": value, "source": "exporter_inference", "model": "some-model", "confidence": "medium",
        "evidence": "by name"}


def test_the_exporters_rule_gives_a_unit_and_additivity_where_no_model_spoke(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[
        {**measure("fee"), "unit_llm": None, "unit_addability": "元（推断 C）；可加（无 dt 分区，需按快照判断）"},
        {**measure("qty"), "unit_llm": None, "unit_addability": "数值（推断 E）；可加性按业务口径确认"}])
    profile = converted(module, tmp_path, doc)
    fee = column(profile, "fee")["candidates"]
    assert fee["unit"]["value"] == "元" and fee["unit"]["source"] == "exporter_rule"
    assert fee["additivity"]["value"] == "additive" and fee["additivity"]["source"] == "exporter_rule"
    assert "candidates" not in column(profile, "qty") and dropped(profile, "additivity of qty")


def test_business_dates_and_sensitive_columns_are_marked_on_the_column(module, tmp_path) -> None:  # noqa: F811
    found = {**field("phone"), "profile": {**field("phone")["profile"], "top_values": [{"value": "v1", "count": 9}]}}
    doc = export(fields=[field("pay_date"), found, with_field("card", sensitivity_level="s", sensitivity_sources=["rule"])],
                 llm=inferred(business_date_candidates=["pay_date", "gone"], sensitive_candidates=["phone"]))
    profile = converted(module, tmp_path, doc)
    assert column(profile, "pay_date")["candidates"] == {
        "business_date": {"sources": ["exporter_inference"], "model": "some-model"}}
    assert column(profile, "phone")["candidates"] == {
        "sensitive": {"sources": ["exporter_inference"], "model": "some-model"}}
    assert "top_values" not in column(profile, "phone")  # suspected is enough to take no value
    assert column(profile, "card")["candidates"] == {"sensitive": {"sources": ["exporter_rule"], "model": None}}


def test_pitfalls_and_join_advice_are_candidates_and_quote_no_sensitive_column(module, tmp_path) -> None:  # noqa: F811
    doc = export(
        fields=[field("order_no"), with_field("card", sensitivity_level="s")],
        llm=inferred(pitfalls=[
            {"text": "order_no repeats, ask Someone", "severity": "high", "fact_refs": ["grain"]},
            {"text": "card holds the undefined value 777", "severity": "low", "fact_refs": ["enum_conflict"]},
            {"text": "card is all NULL", "severity": "low", "fact_refs": ["all_null"]}],
            join_advice=["join on order_no", "filter card = '777'"]))
    profile = converted(module, tmp_path, doc)
    signed = {"source": "exporter_inference", "model": "some-model"}
    assert profile["candidates"] == {
        "pitfalls": [{"text": "order_no repeats, ask <person>", "severity": "high", "about": ["grain"], **signed},
                     {"text": "card is all NULL", "severity": "low", "about": ["all_null"], **signed}],
        "join_advice": [{"text": "join on order_no", **signed}]}
    assert "777" not in json.dumps(profile)
    assert dropped(profile, "pitfall") and dropped(profile, "join advice")


def test_an_empty_probe_keeps_declarations_and_drops_what_rests_on_rows(module, tmp_path) -> None:  # noqa: F811
    doc = export(
        fields=[with_field("order_no", description="long words", platform_constraint={"isPk": "true"})],
        llm=inferred(pitfalls=[{"text": "no rows", "severity": "low", "fact_refs": ["all_null"]}]))
    doc["overview"].update(
        stats_status="empty", row_count=0, source_conflict="质量任务期望来源 ['a']，实测 []；缺失=['a']，额外=[]",
        snapshot_risks=[{"column": "order_no", "distinct_count": 1, "max_value": "x", "rows_total": 1,
                         "rows_max_snapshot": 1, "stats_ok": True}])
    doc["overview"]["grain"]["chosen"] = {"cols": ["order_no"], "source": "平台PK"}
    profile = converted(module, tmp_path, doc)
    assert column(profile, "order_no")["description"] == "long words"
    assert profile["platform"]["primary_key"] == ["order_no"]
    assert not {"candidates", "source_conflict", "snapshot_leads"} & set(profile)
    for what in ("pitfalls", "grain choice", "source conflict", "snapshot risks"):
        assert dropped(profile, what) == ["the probe read no rows"]


def test_an_export_without_any_of_it_converts_as_before(module, tmp_path) -> None:  # noqa: F811
    profile = converted(module, tmp_path, export())
    assert not {"candidates", "source_conflict", "snapshot_leads", "risks", "quality_checks"} & set(profile)
    assert all(not {"description", "declared"} & set(c) for c in profile["columns"])


def test_schema_out_carries_the_column_description(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[with_field(description="1 paid, call 13800001111"), field("cust_no")])
    run(module, tmp_path, doc)
    out = tmp_path / "schema"
    assert module.main([str(tmp_path / "in"), str(tmp_path / "out"), "--schema-out", str(out)]) == 0
    written = load(out / "demo_dwd.t_order_df.json")["schema"]
    assert written[0]["description"] == "1 paid, call <phone>" and "description" not in written[1]
    assert column_descriptions_for_table(load_schema(out), "demo_dwd.t_order_df") == {"status": "1 paid, call <phone>"}
