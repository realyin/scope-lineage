"""A run parameter spliced into the middle of a name keeps the whole name.

``FROM db.src_${region}`` tokenizes as the word ``src_`` followed by a parameter, which
sqlglot's grammar cannot place: the strict parse failed, the lenient parse dropped the
parameter and everything after it up to the next clause, and the statement read a table
``db.src_`` -- reported as missing metadata -- while the JOINed table vanished. The
spliced name is now quoted as one identifier before parsing, so the table id keeps the
parameter (``db.src_${region}``), the table is reported as an unbound-parameter table and
the rest of the statement survives.
"""

from __future__ import annotations

import pytest

from scope_lineage.scope.spliced_parameters import quote_spliced_parameters
from scope_lineage.scope.task_lineage import parse_task_lineage

SQL = (
    "INSERT OVERWRITE TABLE db.tgt SELECT a.id, m.v "
    "FROM db.src_${region} a JOIN db.missing m ON a.id = m.id"
)
SCHEMA = {"db.tgt": ["id", "v"]}


def _parse(sql: str = SQL, schema=None):
    return parse_task_lineage(sql, task_name="t", schema=SCHEMA if schema is None else schema)


def test_the_spliced_table_keeps_its_whole_name_and_the_join_survives() -> None:
    lineage = _parse().statement_lineage["stmt:001"]

    assert sorted(lineage["source_tables"]) == ["db.missing", "db.src_${region}"]


def test_the_spliced_table_is_an_unbound_parameter_table_not_missing_metadata() -> None:
    coverage = _parse().diagnostics["metadata_coverage"]

    assert coverage["unbound_parameter_tables"] == ["db.src_${region}"]
    assert coverage["missing_tables"] == ["db.missing"]


def test_the_statement_is_not_syntax_recovered() -> None:
    result = _parse()

    assert "syntax_recovered" not in result.analysis_status["blocking_reasons"]
    assert result.analysis_status["blocking_reasons"][0] == "input_incomplete"


def test_the_quoting_is_disclosed() -> None:
    warnings = [
        w for w in _parse().diagnostics["warnings"]
        if w["type"] == "parameter_names_quoted_for_parse"
    ]

    assert len(warnings) == 1
    assert "src_${region}" in warnings[0]["msg"]


@pytest.mark.parametrize(
    "written, quoted",
    [
        ("db.src_${region}", "db.`src_${region}`"),
        ("db.${p}_src", "db.`${p}_src`"),
        ("db.a_${p}_b${q}", "db.`a_${p}_b${q}`"),
        ("${db}.t_${p}", "${db}.`t_${p}`"),
        ("src_${p}", "`src_${p}`"),
    ],
)
def test_spliced_names_are_quoted_whole(written: str, quoted: str) -> None:
    sql, names = quote_spliced_parameters(f"SELECT x FROM {written} a")

    assert sql == f"SELECT x FROM {quoted} a"
    assert names == (quoted.split(".")[-1].strip("`"),)


@pytest.mark.parametrize(
    "sql",
    [
        # A whole-part parameter already parses; leave it alone.
        "SELECT x FROM ${db}.t a",
        # A parameter inside a string is a value.
        "SELECT x FROM db.t WHERE dt = 'p_${dt}'",
        # A parameter standing alone in an expression is a value too.
        "SELECT x FROM db.t WHERE dt = ${dt}",
        # Inside a comment it is a remark.
        "SELECT x FROM db.t -- db.src_${region}\n",
        # Already quoted by the author.
        "SELECT x FROM db.`src_${region}` a",
        # Separated by whitespace: two tokens, not one name.
        "SELECT x FROM db.t WHERE a = b ${p}",
        # Outside a name position the same shape may be a value; left to the parser.
        "SELECT x FROM db.t WHERE dt = ${bizdate}01",
        "SELECT c_${x} FROM db.t",
    ],
)
def test_sentinel_what_is_not_a_spliced_name_is_untouched(sql: str) -> None:
    assert quote_spliced_parameters(sql) == (sql, ())


def test_sentinel_a_whole_part_parameter_is_reported_as_before() -> None:
    coverage = _parse(
        "INSERT OVERWRITE TABLE db.tgt SELECT a.id, m.v "
        "FROM ${src_db}.src a JOIN db.missing m ON a.id = m.id"
    ).diagnostics["metadata_coverage"]

    assert coverage["unbound_parameter_tables"] == ["${src_db}.src"]
    assert coverage["missing_tables"] == ["db.missing"]


# -- scheduler expressions inside a name (complex ${...}) ------------------

COMPLEX_SQL = (
    'CREATE TABLE tmp_x${clock.format("yyyyMMdd")} AS SELECT a.id FROM db.src a; '
    'INSERT OVERWRITE TABLE db.tgt SELECT id FROM tmp_x${clock.format("yyyyMMdd")}'
)


def test_complex_parameter_in_a_table_name_keeps_one_state_and_strict_parse() -> None:
    # The expression keeps its case: in a date format MM (month) and mm (minute) differ,
    # and the scheduler binds the expression as written.
    result = _parse(COMPLEX_SQL, schema={"db.tgt": ["id"], "db.src": ["id"]})

    assert result.syntax_status == "strict_ok"
    assert "syntax_recovered" not in result.analysis_status["blocking_reasons"]
    assert set(result.final_table_states) == {
        "db.tgt",
        'tmp_x${clock.format("yyyyMMdd")}',
    }
    first = result.statement_lineage["stmt:001"]
    second = result.statement_lineage["stmt:002"]
    assert first["target_table"] == 'tmp_x${clock.format("yyyyMMdd")}'
    assert second["source_tables"] == ['tmp_x${clock.format("yyyyMMdd")}']
    gaps = [
        gap for gap in result.diagnostics["lineage_fact_gaps"]
        if gap["gap_type"] == "table_name_parameter_unbound"
    ]
    assert {gap["table"] for gap in gaps} == {'tmp_x${clock.format("yyyyMMdd")}'}
    target = next(
        item for item in result.end_to_end_lineage if item["table"] == "db.tgt"
    )
    assert target["value_sources"] == [
        {
            "source_kind": "physical_field",
            "table": 'tmp_x${clock.format("yyyyMMdd")}',
            "column": "id",
            "transform": "DIRECT",
            "source_state": 'state:tmp_x${clock.format("yyyyMMdd")}:001',
        }
    ]


@pytest.mark.parametrize(
    "written, quoted_name, name",
    [
        (
            'db.${clock.format("yyyyMMdd")}_src',
            'db.`${clock.format("yyyyMMdd")}_src`',
            '${clock.format("yyyyMMdd")}_src',
        ),
        (
            'db.a_${clock.addDays(-1).format("yyyyMMdd")}_b',
            'db.`a_${clock.addDays(-1).format("yyyyMMdd")}_b`',
            'a_${clock.addDays(-1).format("yyyyMMdd")}_b',
        ),
        (
            'tmp_${p}${q}_x',
            '`tmp_${p}${q}_x`',
            'tmp_${p}${q}_x',
        ),
    ],
)
def test_complex_parameters_are_quoted_with_their_name(
    written: str, quoted_name: str, name: str
) -> None:
    sql, names = quote_spliced_parameters(f"SELECT x FROM {written} a")

    assert sql == f"SELECT x FROM {quoted_name} a"
    assert names == (name,)


@pytest.mark.parametrize(
    "written, quoted_name, name",
    [
        (
            'tmp_x${clock.format("yyyyMMdd")}',
            '`tmp_x${clock.format("yyyyMMdd")}`',
            'tmp_x${clock.format("yyyyMMdd")}',
        ),
        (
            'db.src_${clock.format("yyyyMMdd")}',
            'db.`src_${clock.format("yyyyMMdd")}`',
            'src_${clock.format("yyyyMMdd")}',
        ),
    ],
)
def test_complex_parameter_after_ddl_modifiers_is_quoted(
    written: str, quoted_name: str, name: str
) -> None:
    for prefix in ("DROP TABLE IF EXISTS ", "CREATE TABLE IF NOT EXISTS "):
        sql, names = quote_spliced_parameters(f"{prefix}{written};")
        assert sql == f"{prefix}{quoted_name};"
        assert names == (name,)


@pytest.mark.parametrize(
    "sql",
    [
        # A whole-part parameter already parses; leave it alone.
        "SELECT x FROM ${db}.t a",
        # Parameters inside literals, comments, and value expressions are not names.
        """SELECT x FROM db.t WHERE dt = '${clock.format("yyyyMMdd")}'""",
        """SELECT x FROM db.t WHERE dt = ${clock.format("yyyyMMdd")}01""",
        """SELECT x FROM db.t -- db.x${clock.format("yyyyMMdd")}\n""",
        # Already quoted.
        """SELECT x FROM db.`x${clock.format("yyyyMMdd")}` a""",
    ],
)
def test_complex_parameter_outside_a_name_is_untouched(sql: str) -> None:
    assert quote_spliced_parameters(sql) == (sql, ())
