"""``USE db`` is a session database for later unqualified relations."""

from __future__ import annotations

from scope_lineage.scope.task_lineage import parse_task_lineage


def _parse(sql: str):
    return parse_task_lineage(
        sql,
        task_name="t",
        schema={"db.tgt": ["id"], "db2.tgt": ["id"], "db.src": ["id"]},
    )


def test_use_qualifies_later_unqualified_write_and_read() -> None:
    sql = (
        "USE scratch_db; "
        "CREATE TABLE tmp_x AS SELECT a.id FROM db.src a; "
        "INSERT OVERWRITE TABLE db.tgt SELECT id FROM scratch_db.tmp_x;"
    )
    result = _parse(sql)

    assert result.syntax_status == "strict_ok"
    assert result.analysis_status["status"] == "complete"
    assert set(result.final_table_states) == {"scratch_db.tmp_x", "db.tgt"}
    first = result.statement_lineage["stmt:002"]
    second = result.statement_lineage["stmt:003"]
    assert first["target_table"] == "scratch_db.tmp_x"
    assert first["source_tables"] == ["db.src"]
    assert second["target_table"] == "db.tgt"
    assert second["source_tables"] == ["scratch_db.tmp_x"]
    target = next(item for item in result.end_to_end_lineage if item["table"] == "db.tgt")
    assert target["value_sources"][0]["source_state"] == "state:scratch_db.tmp_x:001"


def test_use_changes_between_statements() -> None:
    sql = (
        "USE db; INSERT OVERWRITE TABLE t SELECT id FROM src; "
        "USE db2; INSERT OVERWRITE TABLE tgt SELECT id FROM db.t;"
    )
    result = _parse(sql)

    assert set(result.final_table_states) == {"db.t", "db2.tgt"}
    assert result.statement_lineage["stmt:002"]["target_table"] == "db.t"
    assert result.statement_lineage["stmt:004"]["source_tables"] == ["db.t"]


def test_use_does_not_qualify_cte_references() -> None:
    sql = (
        "USE scratch_db; "
        "INSERT OVERWRITE TABLE db.tgt "
        "WITH c AS (SELECT a.id FROM db.src a) SELECT id FROM c;"
    )
    result = _parse(sql)

    statement = result.statement_lineage["stmt:002"]
    assert statement["source_tables"] == ["db.src"]
    assert statement["target_table"] == "db.tgt"
    target = next(item for item in result.end_to_end_lineage if item["table"] == "db.tgt")
    assert target["value_sources"] == [
        {"source_kind": "physical_field", "table": "db.src", "column": "id", "transform": "DIRECT"}
    ]


def test_use_does_not_rewrite_already_qualified_tables() -> None:
    sql = "USE db; INSERT OVERWRITE TABLE db2.tgt SELECT id FROM db.src;"
    result = _parse(sql)

    assert result.statement_lineage["stmt:002"]["target_table"] == "db2.tgt"
    assert result.statement_lineage["stmt:002"]["source_tables"] == ["db.src"]


def test_use_qualifies_complex_parameter_table_after_drop_if_exists() -> None:
    sql = (
        "USE scratch_db; "
        'DROP TABLE IF EXISTS tmp_x${clock.format("yyyyMMdd")}; '
        'CREATE TABLE tmp_x${clock.format("yyyyMMdd")} AS SELECT id FROM db.src; '
        'INSERT OVERWRITE TABLE db.tgt SELECT id FROM tmp_x${clock.format("yyyyMMdd")};'
    )
    result = _parse(sql)

    assert result.syntax_status == "strict_ok"
    expected = 'scratch_db.tmp_x${clock.format("yyyymmdd")}'
    assert set(result.final_table_states) == {expected, "db.tgt"}
    statements = {item["statement_id"]: item for item in result.statements}
    assert statements["stmt:002"]["target_table"] == expected
    assert statements["stmt:003"]["target_table"] == expected
    assert result.statement_lineage["stmt:004"]["source_tables"] == [expected]
