"""A temporary table filled after it is created is still a session relation.

``CREATE TEMPORARY TABLE t AS SELECT`` said so on the one statement that creates and fills it.
The other common way -- declare the columns, then INSERT -- has no such statement: the CREATE
is not modelled and the INSERT looks like a write to a stored table. A second INSERT into a
table created with ``AS SELECT`` lost the marker the same way.
"""

from __future__ import annotations

import json

import pytest

from scope_lineage import fold_session_scoped
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.contract.validation import validate_lineage_document
from scope_lineage.scope.task_lineage import parse_task_lineage
from scope_lineage.session_relations import session_reads, unresolved_session_reads

SCHEMA = {
    "ods.a": ["id", "keep"],
    "ods.b": ["id", "keep"],
    "ods.c": ["id", "keep"],
}


def _document(sql: str, schema=SCHEMA) -> dict:
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t", schema=schema))
    validate_lineage_document(document)
    return document


def _marked(document: dict) -> list[str]:
    return [
        step["statement_id"]
        for step in document["statement_sequence"]
        if step.get("is_session_scoped_relation")
    ]


def _sources(document: dict, table: str) -> list[dict]:
    return [
        source
        for row in document["end_to_end_lineage"]
        if row["table"] == table
        for source in row["value_sources"]
    ]


@pytest.mark.parametrize("create", [
    "CREATE TEMPORARY TABLE pool (id bigint)",
    "CREATE TEMPORARY TABLE IF NOT EXISTS pool (id bigint) STORED AS ORC",
    "CREATE TEMPORARY TABLE pool LIKE ods.a",
])
@pytest.mark.parametrize("write", ["INSERT OVERWRITE TABLE pool", "INSERT INTO pool"])
def test_a_write_to_a_declared_temporary_table_is_marked(create: str, write: str) -> None:
    document = _document(
        f"{create}; {write} SELECT id FROM ods.a; "
        "INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;"
    )

    assert _marked(document) == ["stmt:002"]
    assert document["statement_lineage"]["stmt:002"]["is_session_scoped_relation"] is True
    assert "is_session_scoped_relation" not in document["statement_lineage"]["stmt:003"]
    assert [source.get("session_scoped") for source in _sources(document, "dm.t")] == [True]
    warning = [
        item for item in document_warnings(document) if item == "session_scoped_relations_present"
    ]
    assert warning


def document_warnings(document: dict) -> list[str]:
    diagnostics = document["diagnostics"]
    return [item["type"] for item in diagnostics.get("warnings") or []]


def test_every_write_to_a_temporary_table_keeps_the_marker() -> None:
    document = _document(
        """
CREATE TEMPORARY TABLE pool AS SELECT id FROM ods.a;
INSERT INTO pool SELECT id FROM ods.b;
DELETE FROM pool WHERE id = 1;
UPDATE pool SET id = 2 WHERE id = 3;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
TRUNCATE TABLE pool;
"""
    )

    assert _marked(document) == ["stmt:001", "stmt:002", "stmt:003", "stmt:004", "stmt:006"]
    assert [source.get("session_scoped") for source in _sources(document, "dm.t")] == [True]


def test_a_name_is_free_again_once_the_temporary_table_is_dropped() -> None:
    document = _document(
        """
CREATE TEMPORARY TABLE pool (id bigint);
DROP TABLE pool;
CREATE TABLE pool (id bigint);
INSERT OVERWRITE TABLE pool SELECT id FROM ods.a;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
"""
    )

    assert _marked(document) == []
    assert not any(source.get("session_scoped") for source in _sources(document, "dm.t"))


@pytest.mark.parametrize("before", [
    "CREATE TABLE pool (id bigint)",
    "CACHE TABLE pool",
    "CREATE TEMPORARY FUNCTION pool AS 'x.Y'",
])
def test_a_stored_table_is_not_marked(before: str) -> None:
    document = _document(
        f"{before}; INSERT OVERWRITE TABLE pool SELECT id FROM ods.a; "
        "INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;"
    )

    assert _marked(document) == []


def test_a_write_before_the_temporary_table_exists_is_to_the_stored_table() -> None:
    document = _document(
        """
INSERT OVERWRITE TABLE pool SELECT id FROM ods.a;
CREATE TEMPORARY TABLE pool (id bigint);
INSERT OVERWRITE TABLE pool SELECT id FROM ods.b;
"""
    )

    assert _marked(document) == ["stmt:003"]


def test_a_temporary_table_lives_in_the_current_database() -> None:
    document = _document(
        """
USE work;
CREATE TEMPORARY TABLE pool (id bigint);
INSERT INTO pool SELECT id FROM ods.a;
INSERT OVERWRITE TABLE dm.t SELECT id FROM work.pool;
"""
    )

    assert _marked(document) == ["stmt:003"]
    assert [source.get("session_scoped") for source in _sources(document, "dm.t")] == [True]


APPENDED = """
CREATE TEMPORARY TABLE pool (id bigint);
INSERT INTO pool SELECT id FROM ods.a;
INSERT INTO pool SELECT id FROM ods.b WHERE keep = 1;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
"""


def test_the_tables_behind_an_appended_table_are_those_of_every_write() -> None:
    document = _document(APPENDED)

    assert session_reads(document)["stmt:004"] == {"pool": ["ods.b", "ods.a"]}
    assert unresolved_session_reads(document) == {}


def test_an_overwrite_of_a_temporary_table_leaves_out_what_it_replaced() -> None:
    document = _document(APPENDED.replace("INSERT INTO pool SELECT id FROM ods.b",
                                          "INSERT OVERWRITE TABLE pool SELECT id FROM ods.b"))

    assert session_reads(document)["stmt:004"] == {"pool": ["ods.b"]}


def test_many_appends_are_no_deep_chain() -> None:
    appends = "".join(f"INSERT INTO pool SELECT id FROM ods.s{n};" for n in range(40))
    document = _document(
        f"CREATE TEMPORARY TABLE pool (id bigint); {appends}"
        "INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;"
    )

    assert set(session_reads(document)["stmt:042"]["pool"]) == {f"ods.s{n}" for n in range(40)}
    assert unresolved_session_reads(document) == {}


def test_an_append_reads_each_view_as_it_stood_then() -> None:
    document = _document(
        """
CREATE TEMPORARY TABLE pool (id bigint);
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.a;
INSERT INTO pool SELECT id FROM picked;
CREATE OR REPLACE TEMPORARY VIEW picked AS SELECT id FROM ods.b;
INSERT INTO pool SELECT id FROM picked;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
"""
    )

    assert set(session_reads(document)["stmt:006"]["pool"]) == {"ods.a", "ods.b"}


@pytest.mark.parametrize("schema", [SCHEMA, {**SCHEMA, "pool": ["id"]}, None])
def test_a_value_folds_through_a_filled_temporary_table(schema) -> None:
    folded = fold_session_scoped(_document(APPENDED, schema))

    row = next(row for row in folded["end_to_end_lineage"] if row["table"] == "dm.t")
    assert {source["table"] for source in row["value_sources"]} == {"ods.a", "ods.b"}
    assert row["value_sources_folded"] is True, row
    assert "pool" not in folded["final_table_states"]
    assert "pool" not in json.dumps(folded["end_to_end_lineage"])


def test_a_count_through_an_appended_table_counts_every_write() -> None:
    folded = fold_session_scoped(_document(
        APPENDED.replace("SELECT id FROM pool", "SELECT count(*) AS n FROM pool")
    ))

    row = next(row for row in folded["end_to_end_lineage"] if row["table"] == "dm.t")
    assert {source["table"] for source in row["value_sources"]} == {"ods.a", "ods.b"}
    assert {"table": "ods.b", "column": "keep"} in row["row_membership_sources"]


def test_a_new_temporary_table_starts_empty_whatever_its_name_held() -> None:
    document = _document(
        """
INSERT OVERWRITE TABLE pool SELECT id FROM ods.a;
CREATE TEMPORARY TABLE pool (id bigint);
CREATE TEMPORARY TABLE IF NOT EXISTS pool (id bigint);
INSERT INTO pool SELECT id FROM ods.b;
CREATE TEMPORARY TABLE IF NOT EXISTS pool (id bigint);
INSERT INTO pool SELECT id FROM ods.c;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
"""
    )

    assert set(session_reads(document)["stmt:007"]["pool"]) == {"ods.b", "ods.c"}
    assert [source["table"] for source in _sources(document, "pool")] == ["ods.b", "ods.c"]
    states = [node["state_id"] for node in document["table_state_graph"]["nodes"]]
    assert len(states) == len(set(states))
