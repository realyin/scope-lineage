"""H3-8: a line repeated inside one comment block is part of the quotation."""
from scope_lineage.scope import sql_comments
from scope_lineage.scope.task_lineage import parse_task_lineage

SQL = (
    "-- create table demo_dwd.t_a\n"
    "-- (\n"
    "--  c1 STRING\n"
    "-- )\n"
    "-- partitioned by (\n"
    "-- dt STRING\n"
    "\n"
    "-- )\n"
    "-- ;\n"
    "set spark.sql.shuffle.partitions=10;\n"
    "insert overwrite table demo_dwd.t_a select s.c1 as c1 from demo_ods.s s\n"
)


def test_a_line_repeated_within_the_header_block_is_kept() -> None:
    result = parse_task_lineage(SQL, task_name="h38")
    comments = result.statement_lineage["stmt:002"]["statement_comments"]
    assert comments == [
        "create table demo_dwd.t_a", "(", "c1 STRING", ")",
        "partitioned by (", "dt STRING", ")", ";",
    ]
    assert comments.count("(") + comments.count("partitioned by (") == comments.count(")")


def test_merge_keeps_repeats_within_a_group() -> None:
    assert sql_comments.merge_comments(["(", ")", "(", ")"], []) == ["(", ")", "(", ")"]


def test_a_header_repeated_above_the_write_is_still_published_once() -> None:
    # guard: the cross-group rule the function exists for must not change
    assert sql_comments.merge_comments(["job: x", "note"], ["job: x"]) == ["job: x", "note"]
