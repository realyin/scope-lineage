"""``skills/scope-lineage-ontology/scripts/table_detail_to_profile.py``: a platform's
per-table export (``表语义_<db.table>.json`` and its ``实测/downstream_join/`` files)
becomes ``table-profile/1``: platform facts and measurements kept, inference and people
left out, join conditions kept only where the alias shows they belong to the table."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "scope-lineage-ontology" / "scripts" / "table_detail_to_profile.py"
SCHEMA = json.loads((ROOT / "scope_lineage" / "schemas" / "table-profile.schema.json").read_text(encoding="utf-8"))
ZW = "\u200d\u200c\u200b"


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location("table_detail_to_profile", SCRIPT)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def field(name, values=None, null_count=0, **enum):
    profile = {"null_count": null_count, "empty_count": 0, "distinct_approx": len(values or []),
               "min": None, "max": None, "negative_count": 0, "flags": [], "date_checks": None,
               "distinct_exact": True}
    e = None
    if values is not None:
        e = {"total_distinct": len(values), "total_distinct_approx": False, "high_card": False,
             "truncated": False, "forced_topn": False, "repair_pending": False, "error": None,
             "count_failed": False, "empty_reason": None, "kind": "enum", "meaning_source": "llm",
             "llm_evidence": "comment says so", "comment_only_codes": [],
             "values": [{"value": v, "count": c, "platform_masked": False} for v, c in values]}
        e.update(enum)
    return {"name": name, "type": "string", "comment": "", "description": "", "profile": profile,
            "enum": e, "dictionary": None, "unit_llm": "yuan"}


def export(**over):
    doc = {
        "schema_version": "1.1",
        "generated_at": "2026-01-02 03:04:05",
        "table": {"db": "demo_dwd", "table": "t_order_df", "full_name": "cat.demo_dwd.t_order_df",
                  "dt_col": "dt", "partition_cols": ["dt"]},
        "platform": {"table_alias": "orders", "table_desc": "desc", "owner_name": "someone@example.com",
                     "lifecycle": 90, "data_level": "L2", "sensitive_level": "internal",
                     "ddl": "CREATE TABLE t (order_no string)"},
        "overview": {"row_count": 10, "data_date": "20260101", "partition_cols": ["dt"],
                     "stats_status": "ok", "stats_mode": "full", "not_collected": [],
                     "write_mode": "insert_overwrite", "probe_errors": [],
                     "grain": {"tested": [{"source": "x", "cols": ["order_no"], "dup_groups": 0,
                                           "dup_rows": 0, "keys_have_null_or_empty": False, "sql": ""}]},
                     "source_coverage": [{"src_sys": "a", "cnt": 6}, {"src_sys": "b", "cnt": 4}]},
        "fields": [field("order_no"), field("status", [("1", 7), ("2", 3)]), field("cust_no")],
        "joins": {"consumer_task_count": 3, "summary": [], "per_task": {}},
        "llm": {"inferences": {"enum_meanings": {"status": {"1": "paid"}}}},
        "quality_tasks": [{"taskOwner": "someone@example.com", "ownerName": "Someone"}],
    }
    doc.update(over)
    return doc


def task_join(on, filters, own, target, other="demo_dim.d_cust", **extra):
    join = {"join_type": "LEFT OUTER", "on": on, "condition_filters": filters,
            "key_pairs": [{"own_col": own, "target_col": target}], "other_tables": [other],
            "self_join": False, "pairs_unresolved": False, "trace_status": "complete"}
    join.update(extra)
    return join


def run(module, tmp_path, doc, extra_files=None):
    src = tmp_path / "in" / "demo_dwd.t_order_df"
    src.mkdir(parents=True, exist_ok=True)
    (src / "表语义_demo_dwd.t_order_df.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    for name, data in (extra_files or {}).items():
        path = src / "实测" / "downstream_join" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    code = module.main([str(tmp_path / "in"), str(out)])
    return code, out / "demo_dwd.t_order_df.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def column(profile, name):
    return next(c for c in profile["columns"] if c["column"] == name)


def test_one_table_becomes_a_valid_profile(module, tmp_path) -> None:
    code, path = run(module, tmp_path, export())
    assert code == 0
    profile = load(path)
    assert list(Draft7Validator(SCHEMA).iter_errors(profile)) == []
    assert profile["table"] == "demo_dwd.t_order_df"
    assert profile["probe"] == {"status": "ok", "mode": "full", "rows": 10, "data_date": "20260101",
                                "partitions": {"dt": "20260101"}, "not_collected": []}
    assert profile["grain_tests"] == [{"columns": ["order_no"], "duplicate_groups": 0, "duplicate_rows": 0,
                                       "keys_have_null_or_empty": False, "source": "x"}]
    assert profile["source_coverage"] == [{"column": "src_sys", "value": "a", "rows": 6},
                                          {"column": "src_sys", "value": "b", "rows": 4}]
    assert column(profile, "status")["values"]["items"] == [{"value": "1", "count": 7}, {"value": "2", "count": 3}]
    assert profile["platform"]["write_mode"] == "insert_overwrite"


def test_people_and_inference_are_left_out(module, tmp_path) -> None:
    _, path = run(module, tmp_path, export())
    text = path.read_text(encoding="utf-8")
    assert "someone@example.com" not in text and "Someone" not in text
    assert "paid" not in text and "yuan" not in text and "comment says so" not in text


def test_an_empty_probe_keeps_no_measurement(module, tmp_path) -> None:
    doc = export()
    doc["overview"].update(row_count=0, stats_status="empty")
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert profile["probe"]["status"] == "empty"
    assert profile["grain_tests"] == [] and profile["source_coverage"] == []
    assert all(set(c) <= {"column", "type"} for c in profile["columns"])
    assert any(d["what"] == "measurements" for d in profile["dropped"])


def test_watermark_characters_are_removed_and_their_counts_merged(module, tmp_path) -> None:
    doc = export(fields=[field("flag", [("N", 5), ("N" + ZW, 2), ("Y", 1)])])
    _, path = run(module, tmp_path, doc)
    assert column(load(path), "flag")["values"]["items"] == [{"value": "N", "count": 7}, {"value": "Y", "count": 1}]


def test_the_string_null_is_sql_null_only_when_its_count_is_the_null_count(module, tmp_path) -> None:
    doc = export(fields=[field("a", [("null", 4), ("x", 6)], null_count=4),
                         field("b", [("null", 4), ("x", 6)], null_count=0)])
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert column(profile, "a")["values"]["items"] == [{"value": "x", "count": 6}]
    assert column(profile, "a")["null_rows"] == 4
    assert {"value": "null", "count": 4} in column(profile, "b")["values"]["items"]


def test_a_value_counted_in_no_row_was_not_seen(module, tmp_path) -> None:
    doc = export(fields=[field("a", [("01", 3), ("null", 0)], null_count=7)])
    _, path = run(module, tmp_path, doc)
    assert column(load(path), "a")["values"]["items"] == [{"value": "01", "count": 3}]


@pytest.mark.parametrize("flag", ["high_card", "truncated", "total_distinct_approx", "forced_topn"])
def test_values_are_complete_only_when_nothing_was_cut(module, tmp_path, flag) -> None:
    doc = export(fields=[field("ok", [("1", 1)]), field("cut", [("1", 1)], **{flag: True})])
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert column(profile, "ok")["values"]["complete"] is True
    assert column(profile, "cut")["values"]["complete"] is False


def test_a_value_list_shorter_than_the_distinct_count_is_not_complete(module, tmp_path) -> None:
    doc = export(fields=[field("c", [("1", 1)], total_distinct=5)])
    _, path = run(module, tmp_path, doc)
    assert column(load(path), "c")["values"]["complete"] is False


def test_a_failed_value_count_is_dropped_on_a_partial_probe(module, tmp_path) -> None:
    doc = export(fields=[field("good", [("1", 1)]), field("bad", [("1", 1)], error="timeout")])
    doc["overview"]["stats_status"] = "partial"
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert "values" in column(profile, "good") and "values" not in column(profile, "bad")
    assert {"what": "values of bad", "reason": "the exporter reports an error"} in profile["dropped"]


def test_comment_only_codes_and_masked_rows_are_kept(module, tmp_path) -> None:
    f = field("s", [("1", 3), ("secret", 2)], comment_only_codes=["9"])
    f["enum"]["values"][1]["platform_masked"] = True
    _, path = run(module, tmp_path, export(fields=[f]))
    values = column(load(path), "s")["values"]
    assert values["items"] == [{"value": "1", "count": 3}]
    assert values["masked_rows"] == 2 and values["comment_only"] == ["9"]


def test_the_rest_of_a_dimension_is_kept_apart_from_the_values_read(module, tmp_path) -> None:
    f = field("prod", [("P1", 3)], kind="dictionary", meaning_source="dim_table")
    f["dictionary"] = {"dim_table": "demo_dim.d_misc", "code_col": "v", "name_col": "n", "llm_ref": True,
                       "filter": {"kind": "Goods", "src": "src"},
                       "meanings": {"P1": "one", "P2": "two" + ZW, "P3": "", "kind": "Goods", "src": "src]"}}
    _, path = run(module, tmp_path, export(fields=[f]))
    dimension = column(load(path), "prod")["dimension"]
    assert dimension["meanings"] == {"P1": "one"}
    assert dimension["other_meanings"] == {"P2": "two"}
    assert dimension["filter"] == {"kind": "Goods", "src": "src"}


def test_dimension_meanings_are_kept_for_seen_values_only(module, tmp_path) -> None:
    f = field("prod", [("P1", 3), ("P2" + ZW, 1)], kind="dictionary", meaning_source="dim_table")
    f["dictionary"] = {"dim_table": "demo_dim.d_prod", "code_col": "prod", "name_col": "prod_name",
                       "llm_ref": True, "meanings": {"P1": "first", "P2" + ZW: "second", "P3": "third"}}
    _, path = run(module, tmp_path, export(fields=[f]))
    assert column(load(path), "prod")["dimension"] == {
        "table": "demo_dim.d_prod", "code_column": "prod", "name_column": "prod_name",
        "linked_by": "inferred", "meanings": {"P1": "first", "P2": "second"},
        "other_meanings": {"P3": "third"}}


def test_date_checks_are_copied(module, tmp_path) -> None:
    f = field("d")
    f["profile"]["date_checks"] = {"min": "1970-01-01", "max": "2026-01-01", "sentinel_present": False,
                                   "future_count": 0, "format_invalid_count": 2, "mixed_format": False,
                                   "has_future_date": False}
    _, path = run(module, tmp_path, export(fields=[f]))
    assert column(load(path), "d")["dates"] == {"min": "1970-01-01", "max": "2026-01-01", "sentinel_present": False,
                                                "future_rows": 0, "format_invalid_rows": 2, "mixed_format": False}


def per_task(*joins_by_task):
    return {"per_task": {f"t{i}": {"task_id": i, "task_name": f"t{i}", "joins": joins}
                         for i, joins in enumerate(joins_by_task, 1)}}


def test_a_filter_belongs_to_the_table_when_the_alias_says_so(module, tmp_path) -> None:
    on = "`a`.`cust_no` = `b`.`customer_id`"
    doc = export()
    doc["joins"].update(per_task(
        [task_join(on, ["`a`.`status` = '1'", "`a`.`order_no` > '20260101'", "`b`.`flag` = 'Y'"],
                   "cust_no", "customer_id")],
        [task_join(on.replace("a", "x").replace("b", "y"), ["`x`.`status` = '1'"], "cust_no", "customer_id")]))
    _, path = run(module, tmp_path, doc)
    usage = load(path)["usage"]
    assert usage["filters"] == [{"condition": "`status` = '1'", "tasks": 2},
                                {"condition": "`order_no` > '<date>'", "tasks": 1}]


def test_same_name_keys_leave_the_filter_unattributed(module, tmp_path) -> None:
    doc = export()
    doc["joins"].update(per_task([task_join("`a`.`cust_no` = `b`.`cust_no`", ["`a`.`status` = '1'"],
                                            "cust_no", "cust_no")]))
    _, path = run(module, tmp_path, doc)
    usage = load(path)["usage"]
    assert usage["filters"] == [] and usage["filters_unattributed"] == 1


def test_a_derived_column_counts_as_dedup_not_as_a_filter(module, tmp_path) -> None:
    doc = export()
    doc["joins"].update(per_task([task_join("`a`.`cust_no` = `b`.`customer_id`", ["`a`.`rn` = 1"],
                                            "cust_no", "customer_id")]))
    _, path = run(module, tmp_path, doc)
    usage = load(path)["usage"]
    assert usage["filters"] == [] and usage["dedup_before_join_tasks"] == 1 and usage["filters_unattributed"] == 0


def test_other_filters_beside_a_derived_column_are_unattributed(module, tmp_path) -> None:
    doc = export()
    doc["joins"].update(per_task([task_join("`a`.`cust_no` = `b`.`customer_id`", ["`a`.`rn` = 1", "`a`.`status` = '1'"],
                                            "cust_no", "customer_id")]))
    _, path = run(module, tmp_path, doc)
    usage = load(path)["usage"]
    assert usage["filters"] == [] and usage["dedup_before_join_tasks"] == 1 and usage["filters_unattributed"] == 1


def test_an_alias_reading_a_column_the_table_lacks_is_a_subquery(module, tmp_path) -> None:
    on = "`a`.`cust_no` = `b`.`customer_id` AND `a`.`dep` = `b`.`dep`"
    doc = export()
    doc["joins"].update(per_task([task_join(on, ["`a`.`status` = '1'"], "cust_no", "customer_id")]))
    _, path = run(module, tmp_path, doc)
    usage = load(path)["usage"]
    assert usage["filters"] == [] and usage["filters_unattributed"] == 1 and usage["dedup_before_join_tasks"] == 0


def test_joins_are_grouped_with_their_tasks(module, tmp_path) -> None:
    on = "`a`.`cust_no` = `b`.`customer_id`"
    doc = export()
    doc["joins"].update(per_task(
        [task_join(on, [], "cust_no", "customer_id")],
        [task_join(on, [], "cust_no", "customer_id", trace_status="partial")],
        [task_join("`a`.`order_no` = `c`.`order_no`", [], "order_no", "order_no",
                   other="demo_dwd.t_order_df", self_join=True)]))
    _, path = run(module, tmp_path, doc)
    joins = load(path)["usage"]["joins"]
    assert {"target": "demo_dim.d_cust", "pairs": [["cust_no", "customer_id"]], "join_type": "LEFT OUTER",
            "self_join": False, "task_ids": [1], "unresolved_task_ids": [2]} in joins
    assert any(j["self_join"] and j["target"] == "demo_dwd.t_order_df" for j in joins)


def test_projects_and_downstream_tables_come_from_the_side_files(module, tmp_path) -> None:
    tt = {"count": 3, "tasks": [{"projectName": "p1", "taskOwnerEmail": "x@example.com"}, {"projectName": "p1"},
                                {"projectName": "p2"}]}
    analysis = {"per_task": {"t1": {"joins": [{"statement_target": "demo_ads.a1"}, {"statement_target": "demo_ads.a1"}]},
                             "t2": {"joins": [{"statement_target": "demo_ads.a1"}]}}}
    _, path = run(module, tmp_path, export(), {"_tt.json": tt, "_join_analysis.json": analysis})
    usage = load(path)["usage"]
    assert usage["consumer_tasks"] == 3
    assert usage["projects"] == [{"name": "p1", "tasks": 2}, {"name": "p2", "tasks": 1}]
    assert usage["downstream_tables"] == [{"table": "demo_ads.a1", "tasks": 2}]
    assert "x@example.com" not in path.read_text(encoding="utf-8")


def test_without_side_files_the_usage_lists_are_empty(module, tmp_path) -> None:
    _, path = run(module, tmp_path, export())
    usage = load(path)["usage"]
    assert usage["consumer_tasks"] == 3 and usage["projects"] == [] and usage["downstream_tables"] == []


def test_an_unknown_export_version_stops_with_exit_two(module, tmp_path, capsys) -> None:
    code, path = run(module, tmp_path, export(schema_version="9.0"))
    assert code == 2 and not path.exists()
    assert "9.0" in capsys.readouterr().err


def test_the_output_is_the_same_bytes_twice(module, tmp_path) -> None:
    doc = export()
    doc["joins"].update(per_task([task_join("`a`.`cust_no` = `b`.`customer_id`", ["`a`.`status` = '1'"],
                                            "cust_no", "customer_id")]))
    _, first = run(module, tmp_path, doc)
    once = first.read_bytes()
    _, second = run(module, tmp_path, copy.deepcopy(doc))
    assert second.read_bytes() == once


def test_watermarks_are_removed_from_every_text(module, tmp_path) -> None:
    f = field("days")
    f["profile"].update(min="0" + ZW, max="9" + ZW)
    _, path = run(module, tmp_path, export(fields=[f]))
    assert column(load(path), "days")["min"] == "0" and column(load(path), "days")["max"] == "9"


def test_an_address_in_the_ddl_is_masked(module, tmp_path) -> None:
    doc = export()
    doc["platform"]["ddl"] = "CREATE TABLE t (a string) TBLPROPERTIES ('owner'='first.last01@example.com')"
    _, path = run(module, tmp_path, doc)
    ddl = load(path)["platform"]["ddl"]
    assert "example.com" not in ddl and "'owner'='<email>'" in ddl


def test_a_numeric_platform_level_becomes_text(module, tmp_path) -> None:
    doc = export()
    doc["platform"].update(sensitive_level=2, data_level=3)
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert profile["platform"]["sensitive_level"] == "2" and profile["platform"]["data_level"] == "3"
    assert list(Draft7Validator(SCHEMA).iter_errors(profile)) == []


def test_schema_out_writes_a_structure_the_schema_loader_reads(module, tmp_path) -> None:
    """``--schema-out``: the export's column list becomes rich table metadata, usable as
    ``--schema-fallback`` for a table the schema file lacks."""
    from scope_lineage.metadata.schema_metadata import load_schema

    doc = export()
    doc["fields"][0]["comment"] = "order number"
    src = tmp_path / "in" / "demo_dwd.t_order_df"
    src.mkdir(parents=True)
    (src / "表语义_demo_dwd.t_order_df.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    schema_dir = tmp_path / "schema"
    assert module.main([str(tmp_path / "in"), str(tmp_path / "out"), "--schema-out", str(schema_dir)]) == 0
    written = load(schema_dir / "demo_dwd.t_order_df.json")
    assert "someone@example.com" not in json.dumps(written)
    schema = load_schema(schema_dir)
    columns = list(schema["demo_dwd.t_order_df"])
    assert columns[:3] == ["order_no", "status", "cust_no"] and "dt" in columns


# ------------------------------------------------ distributions, candidates, join checks


def measure(name="amount", dtype="decimal(18,2)", **profile):
    f = field(name)
    f["type"] = dtype
    f["unit_llm"] = None
    f["profile"].update({"min": "0.00", "max": "90.00", "p25": 1.5, "p50": 8.0, "p95": 80.25, "avg": 12.34,
                         "top_values": [{"value": "0.00", "count": 4}, {"value": "8.00", "count": 2},
                                        {"value": "9.00", "count": 1}]})
    f["profile"].update(profile)
    return f


def join_check(status="verified", own=False, target=True, reason=None, table="demo_dim.d_cust", **over):
    pairs = [{"own_col": "cust_no", "target_col": "customer_id"}]
    check = {"status": status, "verified": status == "verified", "label": "x", "reason": reason,
             "own_unique": own, "target_unique": target, "own_null_keys": 2, "target_null_keys": 0,
             "scope": {"own_dt": "20260101", "target_dt": "20260102", "note": "current_dt_only_no_task_filters"},
             "key_pairs": pairs, "queries": [{"sql": "SELECT 1"}], "checked_at": "2026-01-02 00:00:00"}
    check.update(over)
    return {"target_table": table, "key_pairs": pairs, "join_type": "LEFT OUTER", "self_join": False,
            "tasks": [], "cardinality_check": check}


def valid(profile):
    return list(Draft7Validator(SCHEMA).iter_errors(profile)) == []


def test_numeric_columns_keep_their_distribution_and_repeated_values(module, tmp_path) -> None:
    _, path = run(module, tmp_path, export(fields=[measure(), field("order_no")]))
    profile = load(path)
    amount = column(profile, "amount")
    assert amount["distribution"] == {"p25": 1.5, "p50": 8.0, "p95": 80.25, "mean": 12.34}
    # A value seen once is a row, not a frequent value.
    assert amount["top_values"] == [{"value": "0.00", "count": 4}, {"value": "8.00", "count": 2}]
    assert "distribution" not in column(profile, "order_no")
    assert valid(profile)


def test_frequent_values_leave_out_what_values_hold_and_what_is_sensitive(module, tmp_path) -> None:
    top = [{"value": "a", "count": 5}]
    listed = field("listed", [("a", 5)])
    plain, secret, masked, many = field("plain"), field("secret"), field("masked"), field("many")
    for f in (listed, plain, secret, masked, many):
        f["profile"]["top_values"] = copy.deepcopy(top)
        f["profile"]["distinct_approx"] = 3
    secret["sensitivity_level"] = "candidate"
    masked["profile"]["platform_masked"] = True
    many["profile"]["distinct_approx"] = 5000
    _, path = run(module, tmp_path, export(fields=[listed, plain, secret, masked, many]))
    profile = load(path)
    assert column(profile, "plain")["top_values"] == top
    for name in ("listed", "secret", "masked", "many"):
        assert "top_values" not in column(profile, name)


def test_an_inferred_unit_is_a_candidate_with_its_source(module, tmp_path) -> None:
    f = measure()
    f["unit_llm"] = {"unit": "元", "addability": "x", "confidence": "medium",
                     "evidence": "name amount; asked Someone, someone@example.com"}
    doc = export(fields=[f])
    doc["llm"]["model"] = "m1"
    doc["platform"]["owner_name"] = "Someone"
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert column(profile, "amount")["candidates"] == {"unit": {
        "value": "元", "source": "exporter_inference", "model": "m1", "confidence": "medium",
        "evidence": "name amount; asked <person>, <email>"}}
    assert valid(profile)


@pytest.mark.parametrize("unit", ["unknown", "", None, "日期", "无"])
def test_an_inference_that_names_no_unit_is_left_out(module, tmp_path, unit) -> None:
    f = measure()
    f["unit_llm"] = {"unit": unit, "confidence": "high", "evidence": "x"}
    _, path = run(module, tmp_path, export(fields=[f]))
    assert "candidates" not in column(load(path), "amount")


def test_inferred_meanings_are_candidates_for_seen_values_that_say_something(module, tmp_path) -> None:
    f = field("status", [("1", 7), ("2", 3), ("已付", 1), ("已退", 1), ("已关", 1)])
    doc = export(fields=[f])
    doc["llm"] = {"model": "m1", "inferences": {"enum_meanings": {"status": {
        "meanings": {"1": "paid", "2": "2", "9": "never seen", "已付": "字段取值为“已付”的订单", "已退": "退款完成",
                     "已关": "状态为已关"},
        "evidence": "comment"}}}}
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert column(profile, "status")["candidates"] == {"meanings": {
        "values": {"1": "paid", "已退": "退款完成"}, "source": "exporter_inference", "model": "m1",
        "confidence": None, "evidence": "comment"}}
    assert valid(profile)
    f["sensitivity_level"] = "candidate"
    _, path = run(module, tmp_path, doc)
    assert set(column(load(path), "status")["candidates"]) == {"sensitive"}


def test_checked_joins_and_unchecked_ones_are_kept_apart(module, tmp_path) -> None:
    doc = export()
    doc["joins"]["summary"] = [join_check(), join_check(), join_check("skipped", None, None, "table_too_large",
                                                                      "demo_dim.d_big"),
                               join_check("failed", None, None, "query_error", "demo_dim.d_bad")]
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert profile["join_checks"] == {
        "verified": [{"target": "demo_dim.d_cust", "pairs": [["cust_no", "customer_id"]],
                      "cardinality": "many_to_one", "own_unique": False, "target_unique": True,
                      "own_null_keys": 2, "target_null_keys": 0, "own_partition": "20260101",
                      "target_partition": "20260102", "target_whole_table": False,
                      "checked_at": "2026-01-02 00:00:00"}],
        "not_verified": [
            {"target": "demo_dim.d_bad", "pairs": [["cust_no", "customer_id"]], "status": "failed",
             "reason": "query_error"},
            {"target": "demo_dim.d_big", "pairs": [["cust_no", "customer_id"]], "status": "skipped",
             "reason": "table_too_large"}],
    }
    assert valid(profile) and "SELECT 1" not in path.read_text(encoding="utf-8")


def test_an_unpartitioned_target_is_checked_whole(module, tmp_path) -> None:
    doc = export()
    check = join_check()
    check["cardinality_check"]["scope"] = {"own_dt": "20260101", "target_dt": None,
                                           "note": "unpartitioned_target_full_table"}
    doc["joins"]["summary"] = [check]
    _, path = run(module, tmp_path, doc)
    assert load(path)["join_checks"]["verified"][0]["target_whole_table"] is True


def test_a_self_join_names_the_table_and_an_empty_probe_verifies_nothing(module, tmp_path) -> None:
    doc = export()
    own = join_check("skipped", None, None, "self_join", "本表自关联")
    own["self_join"] = True
    doc["joins"]["summary"] = [own, join_check()]
    _, path = run(module, tmp_path, doc)
    checks = load(path)["join_checks"]
    assert [c["target"] for c in checks["not_verified"]] == ["demo_dwd.t_order_df"]
    assert len(checks["verified"]) == 1
    doc["overview"].update(row_count=0, stats_status="empty")
    doc["fields"] = [measure()]
    doc["fields"][0]["unit_llm"] = {"unit": "元", "confidence": "high", "evidence": "x"}
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert profile["join_checks"]["verified"] == []
    # No row was read: the distribution goes, a guess from names never needed one.
    assert set(column(profile, "amount")) == {"column", "type", "candidates"}


def test_a_profile_without_the_new_fields_is_still_valid(module, tmp_path) -> None:
    _, path = run(module, tmp_path, export())
    profile = load(path)
    profile.pop("join_checks", None)
    for c in profile["columns"]:
        for key in ("distribution", "top_values", "candidates"):
            c.pop(key, None)
    assert valid(profile)


def test_a_grain_test_that_failed_is_dropped_and_said(module, tmp_path) -> None:
    path = export()
    tested = path["overview"]["grain"]["tested"]
    tested.append({"cols": ["a", "b"], "error": "query error", "source": "x", "sql": "s"})
    _, out = run(module, tmp_path, path)
    assert len(load(out)["grain_tests"]) == len(tested) - 1
    assert {"what": "grain test a+b", "reason": "the exporter reports an error"} in load(out)["dropped"]
