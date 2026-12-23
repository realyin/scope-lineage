"""``semantic packet --only <source table>``: a packet for a table the corpus only reads.

A source table has no producing task: its packet carries its metadata and how its
readers read it (``readers``), every other section is empty, and ``kind`` says so. A
written table's packet is byte for byte what it was, whatever else ``--only`` names.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .table_semantics_demo import DEMO_TABLE, copy_corpus, pack, parse_corpus, read_json

SOURCE = "demo_ods.ods_core_customer_df"


@pytest.fixture(scope="module")
def demo(tmp_path_factory) -> tuple[Path, Path]:
    work = tmp_path_factory.mktemp("source")
    corpus = copy_corpus(work / "corpus")
    return corpus, parse_corpus(corpus, work / "lineage")


def _packed(demo, out: Path, *only: str, schema: bool = True) -> tuple[int, Path]:
    corpus, lineage = demo
    extra = ["--only", *only] if only else []
    if not schema:
        from .table_semantics_demo import run

        code = run("semantic", "packet", "--lineage", lineage, "--tasks", corpus / "tasks",
                   "--out", out, *extra)
        return code, out
    return pack(corpus, lineage, out, *extra), out


def test_a_source_table_gets_a_packet_of_kind_source(demo, tmp_path) -> None:
    code, out = _packed(demo, tmp_path / "p", SOURCE)
    assert code == 0
    packet = read_json(out / SOURCE / "packet.json")
    written = read_json(_packed(demo, tmp_path / "w", DEMO_TABLE)[1] / DEMO_TABLE / "packet.json")
    assert packet["kind"] == "source"
    assert set(packet) == set(written) - {"reader_filters"} | {"kind", "readers"}
    assert set(packet["lineage"]) >= {"columns", "rules", "keys", "upstream_tables"}
    assert packet["tasks"] == [] and packet["inputs"] == []
    assert packet["lineage"]["rules"] == [] and packet["lineage"]["upstream_tables"] == []
    assert [c["name"] for c in packet["target"]["columns"]][:2] == ["cust_no", "verified_no"]
    assert packet["target"]["metadata_source"] == "schema"


def test_the_readers_say_how_each_reading_task_reads_it(demo, tmp_path) -> None:
    packet = read_json(_packed(demo, tmp_path / "p", SOURCE)[1] / SOURCE / "packet.json")
    (reader,) = packet["readers"]
    assert reader["task"] == "dwd_party_customer_info_daily"
    assert reader["tables"] == [DEMO_TABLE]
    # The filter on the table itself is kept; `rn = 1` reads the subquery, not the table.
    expressions = [rule["expression"] for rule in reader["rules"]]
    assert any("dt" in text and "bizdate" in text for text in expressions)
    assert not any("rn" in text for text in expressions)
    assert all("id" not in rule for rule in reader["rules"])
    # Column lineage goes through the subquery: the reader's column and where it comes from.
    by_source = {item["source"]: item for item in reader["columns"]}
    assert by_source["cust_no"]["column"] == f"{DEMO_TABLE}.customer_id"
    assert by_source["gender"]["column"] == f"{DEMO_TABLE}.gender_cd"


def test_the_packet_markdown_says_it_is_a_source_table(demo, tmp_path) -> None:
    out = _packed(demo, tmp_path / "p", SOURCE)[1]
    text = (out / SOURCE / "packet.md").read_text(encoding="utf-8")
    assert "源表：这份语料里没有解析到写入它的任务" in text
    assert "dwd_party_customer_info_daily" in text


def test_a_table_the_corpus_does_not_know_is_refused(demo, tmp_path, capsys) -> None:
    code, _ = _packed(demo, tmp_path / "p", "demo_ods.no_such_table")
    assert code == 1
    assert "the corpus neither writes nor reads a table named demo_ods.no_such_table" in (
        capsys.readouterr().err)


def test_a_source_table_without_metadata_is_refused(demo, tmp_path, capsys) -> None:
    code, _ = _packed(demo, tmp_path / "p", SOURCE, schema=False)
    assert code == 1
    assert f"no metadata for source table {SOURCE}" in capsys.readouterr().err


def test_a_table_a_task_writes_but_the_lineage_misses_is_refused(demo, tmp_path, capsys) -> None:
    corpus, lineage = demo
    other = copy_corpus(tmp_path / "corpus")
    task = {"meta": {"task_name": "unparsed_writer", "sql": (
        f"INSERT OVERWRITE TABLE {SOURCE} PARTITION (dt = '${{bizdate}}') SELECT 1")}}
    (other / "tasks" / "unparsed_writer.json").write_text(json.dumps(task), encoding="utf-8")
    code = pack(other, lineage, tmp_path / "p", "--only", SOURCE)
    assert code == 1
    assert f"{SOURCE} is written by task unparsed_writer but its lineage has no write" in (
        capsys.readouterr().err)


def test_naming_a_source_table_too_leaves_the_written_tables_packet_alone(demo, tmp_path) -> None:
    alone = _packed(demo, tmp_path / "a", DEMO_TABLE)[1]
    mixed = _packed(demo, tmp_path / "m", DEMO_TABLE, SOURCE)[1]
    for name in ("packet.json", "packet.md"):
        assert (mixed / DEMO_TABLE / name).read_bytes() == (alone / DEMO_TABLE / name).read_bytes()


def test_without_only_no_source_table_is_packed(demo, tmp_path) -> None:
    out = _packed(demo, tmp_path / "p")[1]
    assert not (out / SOURCE).exists()
    assert all(read_json(path).get("kind") is None for path in out.glob("*/packet.json"))


def test_the_summary_line_counts_and_names_the_source_tables(demo, tmp_path, capsys) -> None:
    _packed(demo, tmp_path / "p", DEMO_TABLE, SOURCE)
    out = capsys.readouterr().out
    assert "source_tables=1" in out
    assert f"source table: {SOURCE}" in out


def test_with_table_cards_the_readers_lineage_is_still_loaded(demo, tmp_path) -> None:
    """S3 passes ``--tables``: then only producers were loaded, and a source table had none."""
    from .table_semantics_demo import run

    corpus, lineage = demo
    assert run("tables", "--lineage", lineage, "--out", tmp_path / "cards") == 0
    out = tmp_path / "p"
    assert pack(corpus, lineage, out, "--tables", tmp_path / "cards" / "tables.json",
                "--only", SOURCE) == 0
    (reader,) = read_json(out / SOURCE / "packet.json")["readers"]
    assert reader["rules"] and reader["columns"]


@pytest.mark.parametrize("sql", [
    f"-- INSERT OVERWRITE TABLE {SOURCE} SELECT 1\nSELECT 1",
    f"/* 旧逻辑: INSERT INTO {SOURCE} SELECT 1 */ SELECT 1",
    f"SELECT 'insert into {SOURCE}' AS note",
    f"CREATE TABLE IF NOT EXISTS {SOURCE} (id string)",
])
def test_a_commented_quoted_or_ddl_only_mention_is_no_write(demo, tmp_path, sql) -> None:
    _corpus, lineage = demo
    other = copy_corpus(tmp_path / "corpus")
    task = {"meta": {"task_name": "mentions_it", "sql": sql}}
    (other / "tasks" / "mentions_it.json").write_text(json.dumps(task), encoding="utf-8")
    assert pack(other, lineage, tmp_path / "p", "--only", SOURCE) == 0


def test_a_column_computed_from_the_source_says_so(demo, tmp_path) -> None:
    packet = read_json(_packed(demo, tmp_path / "p", SOURCE)[1] / SOURCE / "packet.json")
    by_source = {item["source"]: item for item in packet["readers"][0]["columns"]}
    assert by_source["register_ts"]["transform"] != "DIRECT"


def test_create_table_as_select_is_a_write(demo, tmp_path, capsys) -> None:
    _corpus, lineage = demo
    other = copy_corpus(tmp_path / "corpus")
    task = {"meta": {"task_name": "ctas", "sql": (
        f"CREATE TABLE {SOURCE} STORED AS PARQUET AS SELECT 1 AS id")}}
    (other / "tasks" / "ctas.json").write_text(json.dumps(task), encoding="utf-8")
    assert pack(other, lineage, tmp_path / "p", "--only", SOURCE) == 1
    assert "written by task ctas" in capsys.readouterr().err


def test_a_join_that_picks_the_source_tables_partition_is_a_partition_filter(demo, tmp_path) -> None:
    """``JOIN src cr ON ... AND cr.dt = '${bizdate}'`` reads one partition of the source
    table, as the written table's packet already says (``partition_reads``); the reader's
    rule says the same, and so does ``packet.md``."""
    source = "demo_ods.ods_credit_limit_df"
    out = _packed(demo, tmp_path / "p", source)[1]
    (reader,) = read_json(out / source / "packet.json")["readers"]
    (join,) = [rule for rule in reader["rules"] if rule["kind"] == "join"]
    assert "cr.dt" in join["expression"].replace("`", "")
    assert join["partition_filter"] is True
    text = (out / source / "packet.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| join |"))
    assert row.endswith("| 是 | — |")


def test_a_where_on_the_source_tables_partition_column_is_judged_by_its_metadata(demo, tmp_path) -> None:
    out = _packed(demo, tmp_path / "p", SOURCE)[1]
    (reader,) = read_json(out / SOURCE / "packet.json")["readers"]
    (dt,) = [rule for rule in reader["rules"]
             if rule["kind"] == "filter" and rule["columns"] == [f"{SOURCE}.dt"]]
    assert dt["partition_filter"] is True


def test_a_ranking_says_in_words_that_it_keeps_one_row(demo, tmp_path) -> None:
    """The ROW_NUMBER alone does not say the reader keeps ``rn = 1``; the step's words do,
    without the subquery's task-local name, and ``packet.md`` shows them."""
    out = _packed(demo, tmp_path / "p", SOURCE)[1]
    (reader,) = read_json(out / SOURCE / "packet.json")["readers"]
    (dedup,) = [rule for rule in reader["rules"] if rule["kind"] == "dedup"]
    assert "rn = 1" in dedup["text"] and "subq:" not in dedup["text"]
    text = (out / SOURCE / "packet.md").read_text(encoding="utf-8")
    assert "rn = 1" in next(line for line in text.splitlines() if line.startswith("| dedup |"))


def test_a_reader_column_fed_by_two_source_columns_prints_its_summary_once() -> None:
    from scope_lineage.semantics.packet_markdown import _reader_column_rows

    item = {"column": "w.t.c", "transform": "EXPRESSION", "summary": "长摘要"}
    rows = _reader_column_rows([{**item, "source": "a"}, {**item, "source": "b"},
                                {**item, "source": "c", "column": "w.t.d"}])
    assert [row.count("长摘要") for row in rows] == [1, 0, 1]
    assert "同上" in rows[1]


def test_a_table_only_the_metadata_knows_is_a_metadata_only_source(tmp_path, capsys) -> None:
    """The owner's list may name a table no task reads (an ontology input of its own): it
    is packed from its metadata alone, and the summary says so, so a misspelt name the
    schema happens to have is seen at once."""
    from .table_semantics_demo import write_json

    corpus = copy_corpus(tmp_path / "corpus")
    schema = read_json(corpus / "schema_info.json")
    orphan = {**schema["tables"][0], "table_name": "demo_ods.ods_orphan_df"}
    schema["tables"].append(orphan)
    write_json(corpus / "schema_info.json", schema)
    lineage = parse_corpus(corpus, tmp_path / "lineage")
    capsys.readouterr()
    assert pack(corpus, lineage, tmp_path / "p", "--only", "demo_ods.ods_orphan_df") == 0
    out = capsys.readouterr().out
    assert ("source table: demo_ods.ods_orphan_df (no task in this corpus reads or writes it: "
            "metadata only)") in out
    packet = read_json(tmp_path / "p" / "demo_ods.ods_orphan_df" / "packet.json")
    assert packet["kind"] == "source" and packet["readers"] == []
    assert [c["name"] for c in packet["target"]["columns"]][:2] == ["cust_no", "verified_no"]
    text = (tmp_path / "p" / "demo_ods.ods_orphan_df" / "packet.md").read_text(encoding="utf-8")
    assert "语料里没有任务读它" in text
    assert "也没有任务读它" in text


def test_a_table_its_card_says_another_batch_writes_is_no_source_table(tmp_path, capsys) -> None:
    """Table cards merged over two batches name the producing task; the lineage given is the
    other batch, which only reads the table. Packing it as a source would say no task
    writes it."""
    from .table_semantics_demo import run

    full = copy_corpus(tmp_path / "full")
    cards = tmp_path / "cards"
    assert run("tables", "--lineage", parse_corpus(full, tmp_path / "full-lineage"), "--out", cards) == 0
    batch = copy_corpus(tmp_path / "batch")
    (batch / "tasks" / "dwd_lending_loan_daily.json").unlink()
    lineage = parse_corpus(batch, tmp_path / "batch-lineage")
    table = "demo_dwd.dwd_lending_loan_df"
    assert pack(batch, lineage, tmp_path / "p", "--tables", cards / "tables.json", "--only", table) == 1
    err = capsys.readouterr().err
    assert f"{table} is written by task dwd_lending_loan_daily according to its table card" in err


def test_with_table_cards_a_written_tables_packet_is_unchanged_by_naming_sources_too(demo, tmp_path) -> None:
    """S3 always packs with --tables: a written table's packet is the same whatever else
    --only names."""
    from .table_semantics_demo import run

    corpus, lineage = demo
    cards = tmp_path / "cards"
    assert run("tables", "--lineage", lineage, "--out", cards) == 0
    alone = tmp_path / "alone"
    mixed = tmp_path / "mixed"
    assert pack(corpus, lineage, alone, "--tables", cards / "tables.json", "--only", DEMO_TABLE) == 0
    assert pack(corpus, lineage, mixed, "--tables", cards / "tables.json",
                "--only", DEMO_TABLE, SOURCE, "demo_ods.ods_credit_limit_df") == 0
    for name in ("packet.json", "packet.md"):
        assert (alone / DEMO_TABLE / name).read_bytes() == (mixed / DEMO_TABLE / name).read_bytes()


CTE_READER_SQL = """INSERT OVERWRITE TABLE demo_dwd.x_female_df
WITH f AS (
  SELECT cust_no, gender, verify_flag FROM demo_ods.ods_core_customer_df
  WHERE dt = '${bizdate}' AND gender = 'F'
)
SELECT f.cust_no AS customer_id,
       CASE WHEN f.verify_flag = '1' THEN 'verified' ELSE 'other' END AS seg,
       COUNT(1) AS n
FROM f
WHERE f.verify_flag IN ('0','1')
GROUP BY f.cust_no, CASE WHEN f.verify_flag = '1' THEN 'verified' ELSE 'other' END"""


def test_a_reader_through_a_cte_keeps_its_own_filters_and_says_what_it_computes(tmp_path) -> None:
    """The CTE's filters on the source are the source's rows (dt is a partition filter);
    the outer filter reads a column the CTE passes through unchanged, so it filters the
    source's rows too; a CASE over a source column is computed."""
    from .table_semantics_demo import write_json

    corpus = copy_corpus(tmp_path / "corpus")
    write_json(corpus / "tasks" / "x_female_daily.json", {"meta": {
        "task_id": "demo-task-9001", "task_name": "x_female_daily", "task_type": "Spark SQL",
        "schedule": "0 0 2 * * ?", "schedule_cycle": "day", "description": "d",
        "sql": CTE_READER_SQL}})
    lineage = parse_corpus(corpus, tmp_path / "lineage")
    assert pack(corpus, lineage, tmp_path / "p", "--only", SOURCE) == 0
    readers = {r["task"]: r for r in read_json(tmp_path / "p" / SOURCE / "packet.json")["readers"]}
    reader = readers["x_female_daily"]
    by_expression = {rule["expression"].replace("`", ""): rule for rule in reader["rules"]}
    assert by_expression["ods_core_customer_df.dt = '${bizdate}'"]["partition_filter"] is True
    assert by_expression["ods_core_customer_df.gender = 'F'"]["partition_filter"] is False
    outer = [rule for text, rule in by_expression.items() if "IN (" in text]
    assert len(outer) == 1 and outer[0]["columns"] == ["demo_ods.ods_core_customer_df.verify_flag"]
    transforms = {item["column"].rsplit(".", 1)[1]: item["transform"] for item in reader["columns"]}
    assert transforms["customer_id"] == "DIRECT"
    assert transforms["seg"] == "CONDITIONAL"


@pytest.mark.parametrize("sql, writes", [
    ("-- INSERT INTO demo_ods.ods_core_customer_df SELECT 1", False),
    ("-- don't\nINSERT INTO demo_ods.ods_core_customer_df SELECT 1", True),
    ("/* INSERT INTO demo_ods.ods_core_customer_df */ SELECT 1", False),
])
def test_without_code_the_sql_has_its_comments_blanked_here(sql, writes) -> None:
    """A caller that hands no ``code`` (the CLI does) still has comments read as comments."""
    from scope_lineage.semantics.packet import _unparsed_writer

    found = _unparsed_writer(SOURCE, [{"task_name": "t", "sql": sql}])
    assert (found is not None) is writes


def test_a_registered_upstream_task_named_after_the_source_table_is_shown(tmp_path) -> None:
    """The reader's schedule registers an upstream task named after the table (the usual
    sign of the task that lands it) though the corpus has no SQL for it: the packet says
    so, and still calls the table a source -- no write was parsed."""
    from .table_semantics_demo import write_json

    corpus = copy_corpus(tmp_path / "corpus")
    path = corpus / "tasks" / "dwd_party_customer_info_daily.json"
    task = read_json(path)
    task["meta"]["upstream_tasks"] = ["ods_core_customer_df", "dwd_other_daily"]
    write_json(path, task)
    lineage = parse_corpus(corpus, tmp_path / "lineage")
    assert pack(corpus, lineage, tmp_path / "p", "--only", SOURCE) == 0
    (reader,) = read_json(tmp_path / "p" / SOURCE / "packet.json")["readers"]
    assert reader["registered_writers"] == ["ods_core_customer_df"]
    text = (tmp_path / "p" / SOURCE / "packet.md").read_text(encoding="utf-8")
    assert "登记的上游任务里有按本表命名的：`ods_core_customer_df`" in text


def test_without_such_a_registration_the_reader_has_no_registered_writers(demo, tmp_path) -> None:
    (reader,) = read_json(_packed(demo, tmp_path / "p", SOURCE)[1] / SOURCE / "packet.json")["readers"]
    assert "registered_writers" not in reader


@pytest.mark.parametrize("text, said", [
    ("按 k 分组；subq:t4 以 rn = 1 消费", "按 k 分组；子查询 以 rn = 1 消费"),
    ("按 k 分组；subq:latest 以 rn = 1 消费", "按 k 分组；子查询 以 rn = 1 消费"),
    ("cte:base 以 rn = 1 消费", "CTE 以 rn = 1 消费"),
])
def test_a_steps_words_drop_the_readers_own_scope_names(text, said) -> None:
    """Any alias, not only the tool's t<n>: a reader's rename shifts no row."""
    from scope_lineage.semantics.packet import _SCOPE_WORDS, _SUBQUERY

    assert _SUBQUERY.sub(lambda m: _SCOPE_WORDS[m.group(1)] + " ", text) == said


def test_an_unparsed_writer_is_named_before_the_table_is_called_unknown(tmp_path, capsys) -> None:
    """Nothing reads the table and the metadata does not know it, but a task's SQL writes
    it: the reason is the task that did not parse, not a spelling."""
    from .table_semantics_demo import write_json

    corpus = copy_corpus(tmp_path / "corpus")
    lineage = parse_corpus(corpus, tmp_path / "lineage")
    write_json(corpus / "tasks" / "x_unparsed.json", {"meta": {
        "task_id": "x", "task_name": "x_unparsed", "task_type": "Spark SQL",
        "sql": "INSERT OVERWRITE TABLE demo_ods.ods_new_df SELECT 1"}})
    assert pack(corpus, lineage, tmp_path / "p", "--only", "demo_ods.ods_new_df") == 1
    assert "demo_ods.ods_new_df is written by task x_unparsed" in capsys.readouterr().err
