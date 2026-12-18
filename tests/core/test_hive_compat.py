"""Hive compatibility repairs exercised by real Zeuss/BI scripts."""

from __future__ import annotations

from scope_lineage.scope.hive_window_functions import repair_two_arg_window_functions
from scope_lineage.scope.hive_variables import substitute_hive_variables
from scope_lineage.scope.task_lineage import parse_task_lineage


def _parse(sql: str, schema=None):
    return parse_task_lineage(sql, task_name="hive_compat", schema=schema or {})


def test_hive_session_and_metadata_control_statements_are_ignored() -> None:
    sql = (
        "ADD JAR hdfs://ns/udf.jar; "
        "ADD FILE helper.py; "
        "CREATE TEMPORARY FUNCTION sha256 AS 'com.example.Udf'; "
        "SET hive.exec.dynamic.partition=true; "
        "MSCK REPAIR TABLE db.src; "
        "ANALYZE TABLE db.src COMPUTE STATISTICS; "
        "ALTER TABLE db.src ADD IF NOT EXISTS PARTITION (d='2026-01-01'); "
        "USE db; "
        "INSERT OVERWRITE TABLE t SELECT id FROM db.src;"
    )
    result = _parse(sql, schema={"db.t": ["id"], "db.src": ["id"]})

    assert result.parse_status == "ok"
    assert result.syntax_status == "strict_ok"
    assert result.analysis_status == {"status": "complete", "blocking_reasons": []}
    assert result.final_table_states == {"db.t": "state:db.t:001"}
    assert result.statement_lineage["stmt:009"]["target_table"] == "db.t"
    assert [w["type"] for w in result.diagnostics["warnings"]] == []


def test_set_variables_resolve_table_names_in_statement_order() -> None:
    sql = (
        "SET tardb = first_db; "
        "SET tartablename = tgt; "
        "INSERT OVERWRITE TABLE ${tardb}.${tartablename} SELECT id FROM db.src; "
        "SET tardb = second_db; "
        "INSERT OVERWRITE TABLE ${tardb}.${tartablename} SELECT id FROM db.src;"
    )
    result = _parse(sql, schema={"first_db.tgt": ["id"], "second_db.tgt": ["id"], "db.src": ["id"]})

    assert result.parse_status == "ok"
    assert result.syntax_status == "strict_ok"
    assert result.analysis_status == {"status": "complete", "blocking_reasons": []}
    assert set(result.final_table_states) == {"first_db.tgt", "second_db.tgt"}
    assert result.statement_lineage["stmt:003"]["target_table"] == "first_db.tgt"
    assert result.statement_lineage["stmt:005"]["target_table"] == "second_db.tgt"
    assert any(
        w["type"] == "hive_variables_substituted" and "tardb" in w["msg"]
        for w in result.diagnostics["warnings"]
    )


def test_unknown_scheduler_parameters_are_not_treated_as_session_variables() -> None:
    sql = (
        "SET tardb = db; "
        "INSERT OVERWRITE TABLE ${tardb}.tgt "
        "SELECT id FROM db.src WHERE d = '${clock.format(\"yyyy-MM-dd\")}';"
    )
    result = _parse(sql, schema={"db.tgt": ["id"], "db.src": ["id"]})

    assert result.statement_lineage["stmt:002"]["target_table"] == "db.tgt"
    assert "${clock.format" in result.statements[1]["normalized_sql"]


def test_two_argument_hive_window_functions_are_normalized_for_parsing() -> None:
    sql = (
        "INSERT OVERWRITE TABLE db.tgt "
        "SELECT last_value(odate, false) OVER (PARTITION BY uid ORDER BY ts) AS lv, "
        "first_value(odate, true) OVER (PARTITION BY uid ORDER BY ts) AS fv "
        "FROM db.src;"
    )
    result = _parse(sql, schema={"db.tgt": ["lv", "fv"], "db.src": ["odate", "uid", "ts"]})

    assert result.parse_status == "ok"
    assert result.syntax_status == "strict_ok"
    assert result.analysis_status == {"status": "complete", "blocking_reasons": []}
    columns = {item["column"] for item in result.end_to_end_lineage}
    assert columns == {"lv", "fv"}
    assert any(
        w["type"] == "hive_window_arguments_normalized_for_parse"
        for w in result.diagnostics["warnings"]
    )


def test_window_function_repair_ignores_strings_and_comments() -> None:
    sql = (
        "SELECT 'last_value(odate, false)' AS s, "
        "last_value(odate, false) OVER (ORDER BY ts) AS v -- first_value(ts, true)\n"
        "FROM db.src"
    )
    repaired, names = repair_two_arg_window_functions(sql)

    assert names == ("last_value",)
    assert "'last_value(odate, false)'" in repaired
    assert "last_value(odate) OVER" in repaired
    assert "-- first_value(ts, true)" in repaired


def test_hive_variable_substitution_leaves_unrelated_parameters_alone() -> None:
    sql, names = substitute_hive_variables(
        "SET db = mart; SELECT * FROM ${db}.t WHERE dt = '${clock.format(\"yyyyMMdd\")}'"
    )

    assert names == ("db",)
    assert "FROM mart.t" in sql
    assert "${clock.format(\"yyyyMMdd\")}" in sql
