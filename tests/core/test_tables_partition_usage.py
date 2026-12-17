"""h5-cards: ``scope-lineage tables --schema`` counts a consumer's ``partition_filter``
usage the way ``semantic packet --schema`` marks it in §3 -- per condition, metadata
first, a JOIN's ON included. Without ``--schema`` the cards are what they were: the
lineage's whole-WHERE name rule. All names are synthetic.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.cli import main

TABLES = {
    "demo_ods.t_src": (["k", "st", "src", "dt"], ["dt", "src"]),
    "demo_ods.t_dim": (["k", "nm", "dt"], ["dt"]),
    "demo_ods.t_day": (["k", "st", "dt", "p_day"], ["p_day"]),
    "demo_dwd.t_out": (["k", "nm", "dt"], ["dt"]),
}
HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "


def _schema(path: Path, tables=TABLES) -> Path:
    path.write_text(json.dumps({"tables": [
        {"table_name": name, "table_desc": name, "is_partition": "1" if parts else "0", "schema": [
            {"columnName": column, "columnType": "string", "columnComment": column,
             "columnIndex": index, "isPartition": 1 if column in parts else 0}
            for index, column in enumerate(columns)
        ]}
        for name, (columns, parts) in tables.items()
    ]}), encoding="utf-8")
    return path


def _corpus(tmp_path: Path, sql: str) -> tuple[Path, Path]:
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    (tasks / "t_out.json").write_text(json.dumps({"sql": sql}), encoding="utf-8")
    schema = _schema(tmp_path / "schema.json")
    lineage = tmp_path / "lineage"
    assert main(["parse", "--input-dir", str(tasks), "--schema", str(schema), "--out", str(lineage)]) == 0
    return lineage, schema


def _cards(lineage: Path, out: Path, *schema: str) -> dict:
    assert main(["tables", "--lineage", str(lineage), *schema, "--out", str(out)]) == 0
    return json.loads((out / "tables.json").read_text(encoding="utf-8"))


def _counts(cards: dict, table: str) -> dict[str, dict]:
    (card,) = [c for c in cards["tables"] if c["table"].endswith(table)]
    return {c["name"]: c.get("consumer_usage_counts") or {} for c in card["columns"]}


def _packet_marked(lineage: Path, tasks: Path, schema: Path, out: Path, table: str) -> set[str]:
    return _packet_marks(lineage, tasks, out, "--schema", str(schema))[table]


def _packet_marks(lineage: Path, tasks: Path, out: Path, *schema: str) -> dict[str, set[str]]:
    """Per input table of the written table's packet, the columns §3 marks a partition read."""
    assert main(["semantic", "packet", "--lineage", str(lineage), "--tasks", str(tasks),
                 *schema, "--out", str(out)]) == 0
    (packet_file,) = out.rglob("packet.json")
    packet = json.loads(packet_file.read_text(encoding="utf-8"))
    return {i["table"]: {c["name"] for c in i["columns"] if "partition_filter" in (c.get("usages") or [])}
            for i in packet["inputs"]}


def _card_marks(cards: dict, table: str) -> set[str]:
    return {name for name, counts in _counts(cards, table).items() if "partition_filter" in counts}


def test_a_partition_condition_beside_another_counts_with_the_schema(tmp_path) -> None:
    lineage, schema = _corpus(tmp_path, HEAD + "SELECT k, 'x' AS nm FROM demo_ods.t_src "
                                               "WHERE dt = '20260101' AND st = 0")
    before = _counts(_cards(lineage, tmp_path / "plain"), "demo_ods.t_src")
    after = _counts(_cards(lineage, tmp_path / "judged", "--schema", str(schema)), "demo_ods.t_src")
    # The lineage's name rule fails `dt = x AND st = 0`; the packet's judgment does not.
    assert "partition_filter" not in before["dt"]
    assert after["dt"] == {"filter": 1, "partition_filter": 1}
    assert after["st"] == {"filter": 1}


def test_an_on_partition_read_and_a_partition_column_outside_the_name_list_count(tmp_path) -> None:
    lineage, schema = _corpus(tmp_path, HEAD + "SELECT b.k, h.nm FROM demo_ods.t_src b "
                                               "JOIN demo_ods.t_dim h ON b.k = h.k AND h.dt = '20260101' "
                                               "WHERE b.dt = '20260101' AND b.src = 'a'")
    cards = _cards(lineage, tmp_path / "judged", "--schema", str(schema))
    assert "partition_filter" in _counts(cards, "demo_ods.t_dim")["dt"]
    assert "partition_filter" in _counts(cards, "demo_ods.t_src")["src"]


@pytest.mark.parametrize("where", [
    "dt = '20260101' AND st = 0",
    "dt = '20260101'",
    "src = 'x' OR dt = '20260101'",
    "st = 0",
])
def test_the_card_and_the_packet_mark_the_same_columns(tmp_path, where) -> None:
    lineage, schema = _corpus(tmp_path, HEAD + f"SELECT k, 'x' AS nm FROM demo_ods.t_src WHERE {where}")
    cards = _cards(lineage, tmp_path / "judged", "--schema", str(schema))
    card = {name for name, counts in _counts(cards, "demo_ods.t_src").items() if "partition_filter" in counts}
    assert card == _packet_marked(lineage, tmp_path / "tasks", schema, tmp_path / "pk", "demo_ods.t_src")


def test_a_listed_name_the_metadata_says_is_no_partition_is_not_counted(tmp_path) -> None:
    # The whole WHERE is `dt` alone, so the lineage's name rule says partition; the
    # metadata says the table is partitioned by p_day.
    lineage, schema = _corpus(tmp_path, HEAD + "SELECT k, 'x' AS nm FROM demo_ods.t_day WHERE dt = '20260101'")
    assert "partition_filter" in _counts(_cards(lineage, tmp_path / "plain"), "demo_ods.t_day")["dt"]
    judged = _counts(_cards(lineage, tmp_path / "judged", "--schema", str(schema)), "demo_ods.t_day")
    assert "partition_filter" not in judged["dt"]


def test_a_schema_that_decides_nothing_leaves_the_cards_byte_identical(tmp_path) -> None:
    # Guard: a schema naming none of the corpus's tables lets the lineage's flag stand, so
    # the cards (tables.json, tables.md, every card page) are the ones a plain run writes.
    lineage, _ = _corpus(tmp_path, HEAD + "SELECT b.k, h.nm FROM demo_ods.t_src b "
                                         "LEFT JOIN demo_ods.t_dim h ON b.k = h.k AND h.dt = '20260101' "
                                         "WHERE b.dt = '20260101'")
    other = _schema(tmp_path / "other.json", {"demo_x.t_unrelated": (["k", "dt"], ["dt"])})
    _cards(lineage, tmp_path / "plain")
    _cards(lineage, tmp_path / "judged", "--schema", str(other))
    plain = {p.relative_to(tmp_path / "plain"): p.read_bytes()
             for p in (tmp_path / "plain").rglob("*") if p.is_file()}
    judged = {p.relative_to(tmp_path / "judged"): p.read_bytes()
              for p in (tmp_path / "judged").rglob("*") if p.is_file()}
    assert plain == judged


@pytest.mark.parametrize(("sql", "expected"), [
    # An ON condition that picks the joined table's partitions.
    ("SELECT b.k, h.nm FROM demo_ods.t_src b LEFT JOIN demo_ods.t_dim h ON b.k = h.k AND h.dt = '20260101' "
     "WHERE b.dt = '20260101' AND b.st = 0",
     {"demo_ods.t_src": {"dt"}, "demo_ods.t_dim": {"dt"}}),
    # A FULL JOIN's ON keeps the unmatched rows of both sides: neither side's partitions are picked.
    ("SELECT b.k, h.nm FROM demo_ods.t_src b FULL JOIN demo_ods.t_dim h "
     "ON b.k = h.k AND h.dt = '20260101' AND b.dt = '20260101'",
     {"demo_ods.t_src": set(), "demo_ods.t_dim": set()}),
    # A session relation: the temporary view's own WHERE reads the table's partition.
    ("SELECT k, 'x' AS nm FROM v WHERE st = 0",
     {"demo_ods.t_src": {"dt"}}),
])
def test_the_card_and_the_packet_agree_on_joins_and_session_relations(tmp_path, sql, expected) -> None:
    if sql.startswith("SELECT k, 'x' AS nm FROM v"):
        sql = ("CREATE TEMPORARY VIEW v AS SELECT k, st FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0; "
               + HEAD + sql)
    else:
        sql = HEAD + sql
    lineage, schema = _corpus(tmp_path, sql)
    cards = _cards(lineage, tmp_path / "judged", "--schema", str(schema))
    packet = _packet_marks(lineage, tmp_path / "tasks", tmp_path / "pk", "--schema", str(schema))
    for table, columns in expected.items():
        assert _card_marks(cards, table) == packet[table] == columns


def test_a_table_known_only_to_the_fallback_is_judged_as_the_packet_judges_it(tmp_path) -> None:
    lineage, _ = _corpus(tmp_path, HEAD + "SELECT k, 'x' AS nm FROM demo_ods.t_day "
                                         "WHERE p_day = '01' AND st = 0")
    primary = _schema(tmp_path / "primary.json", {"demo_dwd.t_out": TABLES["demo_dwd.t_out"]})
    fallback = _schema(tmp_path / "fallback.json", {"demo_ods.t_day": TABLES["demo_ods.t_day"]})
    options = ("--schema", str(primary), "--schema-fallback", str(fallback))
    cards = _cards(lineage, tmp_path / "judged", *options)
    packet = _packet_marks(lineage, tmp_path / "tasks", tmp_path / "pk", *options)
    assert _card_marks(cards, "demo_ods.t_day") == packet["demo_ods.t_day"] == {"p_day"}


def _written(out: Path) -> dict[str, bytes]:
    return {p.relative_to(out).as_posix(): p.read_bytes()
            for p in [out / "tables.json", out / "tables.md", *sorted((out / "tables").glob("*.md"))]}


def test_an_incremental_run_that_adds_or_drops_the_schema_recomputes(tmp_path) -> None:
    lineage, schema = _corpus(tmp_path, HEAD + "SELECT k, 'x' AS nm FROM demo_ods.t_src "
                                               "WHERE dt = '20260101' AND st = 0")
    _cards(lineage, tmp_path / "plain")
    _cards(lineage, tmp_path / "fresh", "--schema", str(schema))
    out = tmp_path / "incremental"
    _cards(lineage, out, "--incremental")
    _cards(lineage, out, "--incremental", "--schema", str(schema))
    assert _written(out) == _written(tmp_path / "fresh")
    _cards(lineage, out, "--incremental")
    assert _written(out) == _written(tmp_path / "plain")


def test_an_incremental_run_sees_a_renamed_schema_file(tmp_path) -> None:
    # A metadata directory is read by file name: `src.json.bak` is no metadata any more,
    # though its contents and its place in the sorted listing are unchanged.
    lineage, _ = _corpus(tmp_path, HEAD + "SELECT k, 'x' AS nm FROM demo_ods.t_src "
                                         "WHERE dt = '20260101' AND st = 0")
    directory = tmp_path / "meta"
    directory.mkdir()
    for name, table in (("base.json", "demo_dwd.t_out"), ("src.json", "demo_ods.t_src")):
        _schema(directory / name, {table: TABLES[table]})
        one = json.loads((directory / name).read_text(encoding="utf-8"))["tables"][0]
        (directory / name).write_text(json.dumps(one), encoding="utf-8")
    out = tmp_path / "incremental"
    first = _cards(lineage, out, "--incremental", "--schema", str(directory))
    assert "partition_filter" in _counts(first, "demo_ods.t_src")["dt"]
    (directory / "src.json").rename(directory / "src.json.bak")
    _cards(lineage, out, "--incremental", "--schema", str(directory))
    _cards(lineage, tmp_path / "fresh", "--schema", str(directory))
    assert _written(out) == _written(tmp_path / "fresh")
