"""Cross-task tracing: query.py trace walks lineage through multiple task artifacts.

A single lineage.json stops at the task boundary: chain ends at the task's physical
sources, impact lists direct consumers only. `trace` joins tasks by table name across a
corpus of artifacts and walks N hops upstream and/or downstream. Re-parsing 1755 docs
(~19s) per query is not acceptable, so trace maintains a routing index file at the
corpus root and refreshes it incrementally by file fingerprint.

Fixture corpus: task_a (ods.orders -> dwd.orders_clean), task_b (dwd -> dm.order_stats),
task_c (dm -> app.order_report), all catalog-qualified, produced by the real CLI.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
QUERY = REPO / "skills" / "scope-lineage" / "scripts" / "query.py"

TASK_SQL = {
    "task_a": """
INSERT INTO cat.dwd.orders_clean
SELECT o.order_id, o.amount AS amt, o.status
FROM cat.ods.orders o;
""",
    "task_b": """
INSERT INTO cat.dm.order_stats
SELECT c.order_id, SUM(c.amt) AS total_amt
FROM cat.dwd.orders_clean c
GROUP BY c.order_id;
""",
    "task_c": """
INSERT INTO cat.app.order_report
SELECT s.order_id, s.total_amt AS report_amt
FROM cat.dm.order_stats s;
""",
}


def _build_corpus(root: Path, tasks: dict[str, str]) -> Path:
    from scope_lineage.cli import main

    out = root / "artifacts"
    for name, sql in tasks.items():
        sql_path = root / f"{name}.sql"
        sql_path.write_text(sql, encoding="utf-8")
        assert main(["parse", "--sql-file", str(sql_path), "--out", str(out)]) == 0
    return out


@pytest.fixture()
def corpus(tmp_path: Path) -> Path:
    return _build_corpus(tmp_path, TASK_SQL)


def _run(*args: str) -> tuple[str, str]:
    result = subprocess.run(
        [sys.executable, str(QUERY), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout, result.stderr


# ---------------------------------------------------------------- index lifecycle


def test_trace_builds_a_reusable_index_at_the_corpus_root(corpus: Path) -> None:
    index_path = corpus / ".scope-lineage-index.json"
    assert not index_path.exists()

    _, err_first = _run("trace", "cat.dm.order_stats.total_amt", str(corpus))
    assert index_path.is_file()
    assert "index: built (3 task docs)" in err_first

    _, err_second = _run("trace", "cat.dm.order_stats.total_amt", str(corpus))
    assert "index: reused (3 task docs)" in err_second


def test_trace_index_refreshes_changed_and_new_docs_only(corpus: Path) -> None:
    _run("trace", "cat.dm.order_stats.total_amt", str(corpus))

    # rewrite one doc (content change -> fingerprint change)
    doc_path = corpus / "task_a" / "lineage.json"
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    doc_path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    # and add a brand-new task doc
    _build_corpus(
        doc_path.parents[2],
        {
            "task_d": """
INSERT INTO cat.app.order_export
SELECT r.order_id FROM cat.app.order_report r;
"""
        },
    )

    out, err = _run(
        "trace", "cat.app.order_report.order_id", str(corpus), "--downstream", "1"
    )
    assert "index: updated (+1 ~1 -0, 4 task docs)" in err
    assert "cat.app.order_export.order_id" in out


def test_trace_index_survives_doc_deletion(corpus: Path) -> None:
    _run("trace", "cat.dm.order_stats.total_amt", str(corpus))
    (corpus / "task_c" / "lineage.json").unlink()

    out, err = _run(
        "trace", "cat.dm.order_stats.total_amt", str(corpus), "--downstream", "2"
    )
    assert "index: updated (+0 ~0 -1, 2 task docs)" in err
    assert "order_report" not in out


# ---------------------------------------------------------------- upstream


def test_trace_walks_upstream_across_tasks_to_the_physical_boundary(
    corpus: Path,
) -> None:
    out, _ = _run(
        "trace", "cat.dm.order_stats.total_amt", str(corpus), "--upstream", "3"
    )
    # hop 1: inside task_b, total_amt comes from dwd.orders_clean.amt
    assert "cat.dm.order_stats.total_amt <- cat.dwd.orders_clean.amt" in out
    # hop 2: task_a produced orders_clean.amt from ods.orders.amount
    assert "cat.dwd.orders_clean.amt <- cat.ods.orders.amount" in out
    # boundary: nothing in the corpus produces ods.orders
    assert "cat.ods.orders.amount: no producing task in corpus" in out


def test_trace_upstream_depth_is_respected(corpus: Path) -> None:
    out, _ = _run(
        "trace", "cat.dm.order_stats.total_amt", str(corpus), "--upstream", "1"
    )
    assert "cat.dm.order_stats.total_amt <- cat.dwd.orders_clean.amt" in out
    assert "cat.ods.orders.amount" not in out


# ---------------------------------------------------------------- downstream


def test_trace_walks_downstream_across_tasks(corpus: Path) -> None:
    out, _ = _run(
        "trace", "cat.dwd.orders_clean.amt", str(corpus), "--downstream", "3"
    )
    # hop 1: task_b consumes amt into dm.order_stats.total_amt
    assert "cat.dwd.orders_clean.amt -> cat.dm.order_stats.total_amt" in out
    # hop 2: task_c carries it into app.order_report.report_amt
    assert "cat.dm.order_stats.total_amt -> cat.app.order_report.report_amt" in out


def test_trace_downstream_depth_is_respected(corpus: Path) -> None:
    out, _ = _run(
        "trace", "cat.dwd.orders_clean.amt", str(corpus), "--downstream", "1"
    )
    assert "cat.dm.order_stats.total_amt" in out
    assert "order_report" not in out


def test_trace_defaults_to_one_hop_each_direction(corpus: Path) -> None:
    out, _ = _run("trace", "cat.dm.order_stats.total_amt", str(corpus))
    assert "== upstream ==" in out
    assert "== downstream ==" in out
    assert "cat.dwd.orders_clean.amt" in out


def test_trace_reports_unknown_start_point(corpus: Path) -> None:
    out, _ = _run("trace", "cat.dm.no_such_table.col", str(corpus))
    assert "not found" in out.lower()


# ---------------------------------------------------------------- cycles


CYCLE_SQL = {
    "task_x": """
INSERT INTO cat.dwd.table_a
SELECT b.k, b.v AS av FROM cat.dwd.table_b b;
""",
    "task_y": """
INSERT INTO cat.dwd.table_b
SELECT a.k, a.av AS v FROM cat.dwd.table_a a;
""",
}


def test_trace_terminates_on_cross_task_cycles(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, CYCLE_SQL)
    out, _ = _run("trace", "cat.dwd.table_a.av", str(corpus), "--upstream", "10")
    assert "cat.dwd.table_a.av <- cat.dwd.table_b.v" in out
    assert "cat.dwd.table_b.v <- cat.dwd.table_a.av" in out
    # the cycle is reported once per direction, then the walk stops
    assert "[hop 3]" not in out


# ---------------------------------------------------------------- name resolution


def test_trace_resolves_underqualified_table_names(corpus: Path) -> None:
    out, _ = _run("trace", "dm.order_stats.total_amt", str(corpus), "--upstream", "1")
    assert "resolved: dm.order_stats.total_amt -> cat.dm.order_stats.total_amt" in out
    assert "cat.dm.order_stats.total_amt <- cat.dwd.orders_clean.amt" in out


def test_chain_accepts_underqualified_table_names(corpus: Path) -> None:
    out, _ = _run("chain", "dm.order_stats.total_amt", str(corpus / "task_b"))
    assert "not found" not in out.lower()
    assert "chain -> total_amt" in out
    assert "cat.dwd.orders_clean" in out


def test_impact_accepts_underqualified_table_names(corpus: Path) -> None:
    out, _ = _run("impact", "dwd.orders_clean.amt", str(corpus))
    assert "no consumers found" not in out.lower()
    assert "total_amt" in out


MIXED_QUALIFICATION_SQL = {
    "task_writer": """
INSERT INTO cat.dwd.orders_clean
SELECT o.order_id, o.amount AS amt FROM cat.ods.orders o;
""",
    # reads the same table under its 2-part hive spelling
    "task_reader": """
INSERT INTO cat.dm.order_stats
SELECT c.order_id, SUM(c.amt) AS total_amt
FROM dwd.orders_clean c
GROUP BY c.order_id;
""",
}


def test_trace_joins_tables_recorded_under_mixed_qualification(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, MIXED_QUALIFICATION_SQL)
    up, _ = _run("trace", "cat.dm.order_stats.total_amt", str(corpus), "--upstream", "3")
    # hop 1 records the source as written in the reader's SQL
    assert "cat.dm.order_stats.total_amt <- dwd.orders_clean.amt" in up
    # hop 2 must join the 2-part spelling to the 3-part producer
    assert "dwd.orders_clean.amt <- cat.ods.orders.amount" in up

    down, _ = _run(
        "trace", "cat.dwd.orders_clean.amt", str(corpus), "--downstream", "1"
    )
    assert "cat.dm.order_stats.total_amt" in down


# ------------------------------------------- whole-table edges, statement by statement


TWO_TARGETS_SQL = {
    "publish": """
INSERT OVERWRITE TABLE mart.customer_count SELECT count(1) AS n FROM ods.customer;
INSERT OVERWRITE TABLE mart.revenue SELECT sum(o.amount) AS amt FROM dwd.orders o;
""",
}


def _edges(output: str) -> set[str]:
    """``a -> b`` / ``a <- b`` of every printed edge, without hop and provenance."""
    return {
        line.split("] ", 1)[1].split("  (task", 1)[0]
        for line in output.splitlines()
        if line.startswith("  [hop") and "  (task" in line
    }


def test_whole_table_trace_links_a_target_to_its_own_statement_only(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, TWO_TARGETS_SQL)

    down, _ = _run("trace", "--downstream", "1", "dwd.orders", str(corpus))
    assert _edges(down) == {"dwd.orders -> mart.revenue"}
    up, _ = _run("trace", "--upstream", "1", "mart.customer_count", str(corpus))
    assert _edges(up) == {"mart.customer_count <- ods.customer"}


def test_whole_table_trace_keeps_what_passes_through_script_local_relations(
    tmp_path: Path,
) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "staged": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.a;
CREATE TABLE tmp.stage AS SELECT id FROM picked;
INSERT OVERWRITE TABLE dm.through SELECT id FROM tmp.stage;
INSERT OVERWRITE TABLE dm.other SELECT id FROM ods.b;
DROP TABLE tmp.stage;
"""
        },
    )

    down, _ = _run("trace", "--downstream", "1", "ods.a", str(corpus))
    assert _edges(down) == {
        "ods.a -> picked",
        "ods.a -> tmp.stage",
        "ods.a -> dm.through",
    }
    up, _ = _run("trace", "--upstream", "1", "dm.through", str(corpus))
    assert "dm.through <- ods.a" in _edges(up)
    assert "dm.through <- ods.b" not in _edges(up)


def test_whole_table_trace_follows_a_reused_name_in_script_order(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "reused": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.first;
INSERT OVERWRITE TABLE dm.one SELECT id FROM picked;
CREATE OR REPLACE TEMPORARY VIEW picked AS SELECT id FROM ods.second;
INSERT OVERWRITE TABLE dm.two SELECT id FROM picked;
""",
            "appended": """
CREATE TABLE tmp.pool AS SELECT id FROM ods.first;
INSERT INTO tmp.pool SELECT id FROM ods.second;
INSERT OVERWRITE TABLE dm.pooled SELECT id FROM tmp.pool;
""",
        },
    )

    first, _ = _run("trace", "--downstream", "1", "ods.first", str(corpus))
    assert {"ods.first -> dm.one", "ods.first -> dm.pooled"} <= _edges(first)
    assert "ods.first -> dm.two" not in _edges(first)
    second, _ = _run("trace", "--downstream", "1", "ods.second", str(corpus))
    assert {"ods.second -> dm.two", "ods.second -> dm.pooled"} <= _edges(second)
    assert "ods.second -> dm.one" not in _edges(second)


def test_a_view_name_does_not_stand_for_a_table_of_that_name(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "same_name": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.a;
INSERT OVERWRITE TABLE dm.t SELECT id FROM dwd.picked;
"""
        },
    )
    down, _ = _run("trace", "--downstream", "1", "ods.a", str(corpus))
    assert _edges(down) == {"ods.a -> picked"}


def test_whole_table_trace_reads_the_sources_of_row_mutations(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "mutations": """
DELETE FROM dm.k WHERE id IN (SELECT id FROM ods.removed);
UPDATE dm.u SET a = (SELECT max(b) FROM ods.latest);
INSERT OVERWRITE TABLE dm.t SELECT id FROM ods.a;
"""
        },
    )
    up_deleted, _ = _run("trace", "--upstream", "1", "dm.k", str(corpus))
    assert _edges(up_deleted) == {"dm.k <- ods.removed"}
    up_updated, _ = _run("trace", "--upstream", "1", "dm.u", str(corpus))
    assert _edges(up_updated) == {"dm.u <- ods.latest"}


def test_an_index_written_by_an_older_version_is_rebuilt(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, TWO_TARGETS_SQL)
    lineage = corpus / "publish" / "lineage.json"
    stat = lineage.stat()
    index_path = corpus / ".scope-lineage-index.json"
    index_path.write_text(
        json.dumps(
            {
                "index_schema_version": 1,
                "docs": {
                    "publish/lineage.json": {
                        "task": True,
                        "task_id": "publish",
                        "targets": ["mart.customer_count", "mart.revenue"],
                        "sources": ["dwd.orders", "ods.customer"],
                        "fingerprint": [stat.st_mtime_ns, stat.st_size],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    down, err = _run("trace", "--downstream", "1", "dwd.orders", str(corpus))
    assert "index: built (1 task docs)" in err
    assert _edges(down) == {"dwd.orders -> mart.revenue"}
    _, err = _run("trace", "--downstream", "1", "dwd.orders", str(corpus))
    assert "index: reused (1 task docs)" in err


# ------------------------------------------- relations that live in one task's session


SAME_VIEW_NAME_SQL = {
    "one": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.a;
INSERT OVERWRITE TABLE dm.t1 SELECT id FROM picked;
""",
    "two": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.b;
INSERT OVERWRITE TABLE dm.t2 SELECT id FROM picked;
""",
}


def test_a_temporary_view_does_not_join_two_tasks_downstream(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, SAME_VIEW_NAME_SQL)

    whole, _ = _run("trace", "--downstream", "3", "ods.a", str(corpus))
    assert _edges(whole) == {"ods.a -> picked", "ods.a -> dm.t1", "picked -> dm.t1"}
    column, _ = _run("trace", "--downstream", "3", "ods.a.id", str(corpus))
    assert _edges(column) == {"ods.a.id -> picked.id", "picked.id -> dm.t1.id"}


def test_a_temporary_view_does_not_join_two_tasks_upstream(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, SAME_VIEW_NAME_SQL)

    whole, _ = _run("trace", "--upstream", "3", "dm.t2", str(corpus))
    assert _edges(whole) == {"dm.t2 <- picked", "dm.t2 <- ods.b", "picked <- ods.b"}
    column, _ = _run("trace", "--upstream", "3", "dm.t2.id", str(corpus))
    assert _edges(column) == {"dm.t2.id <- picked.id", "picked.id <- ods.b.id"}


def test_a_task_reading_the_stored_table_is_not_joined_to_a_view_of_that_name(
    tmp_path: Path,
) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "with_view": SAME_VIEW_NAME_SQL["one"],
            "stored": "INSERT OVERWRITE TABLE dwd.picked SELECT id FROM ods.c;",
            "reader": "INSERT OVERWRITE TABLE dm.t3 SELECT id FROM dwd.picked;",
        },
    )

    for start, target in (("ods.a", "dm.t3"), ("ods.a.id", "dm.t3.id")):
        down, _ = _run("trace", "--downstream", "3", start, str(corpus))
        assert target not in down
    for start in ("dm.t3", "dm.t3.id"):
        up, _ = _run("trace", "--upstream", "3", start, str(corpus))
        assert "ods.c" in up
        assert "ods.a" not in up
    # the qualified name is the stored table and nothing else
    named, _ = _run("trace", "--downstream", "1", "dwd.picked", str(corpus))
    assert _edges(named) == {"dwd.picked -> dm.t3"}


def test_a_stored_table_still_joins_tasks_through_a_view_of_the_same_name(
    tmp_path: Path,
) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "writer": "INSERT OVERWRITE TABLE dwd.orders SELECT id FROM ods.a;",
            "reader": """
CREATE TEMPORARY VIEW orders AS SELECT id FROM dwd.orders;
INSERT OVERWRITE TABLE dm.t SELECT id FROM orders;
""",
        },
    )

    down, _ = _run("trace", "--downstream", "3", "ods.a.id", str(corpus))
    assert _edges(down) == {
        "ods.a.id -> dwd.orders.id",
        "dwd.orders.id -> orders.id",
        "orders.id -> dm.t.id",
    }
    up, _ = _run("trace", "--upstream", "3", "dm.t.id", str(corpus))
    assert _edges(up) == {
        "dm.t.id <- orders.id",
        "orders.id <- dwd.orders.id",
        "dwd.orders.id <- ods.a.id",
    }
    whole, _ = _run("trace", "--downstream", "2", "ods.a", str(corpus))
    assert "dwd.orders -> dm.t" in _edges(whole)


def test_a_column_trace_follows_a_reused_or_dropped_view_in_script_order(
    tmp_path: Path,
) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "reused": """
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.first;
INSERT OVERWRITE TABLE dm.one SELECT id FROM picked;
CREATE OR REPLACE TEMPORARY VIEW picked AS SELECT id FROM ods.second;
INSERT OVERWRITE TABLE dm.two SELECT id FROM picked;
DROP VIEW picked;
"""
        },
    )

    for suffix in ("", ".id"):
        first, _ = _run("trace", "--downstream", "2", f"ods.first{suffix}", str(corpus))
        assert f"picked{suffix} -> dm.one{suffix}" in _edges(first)
        assert "dm.two" not in first
        second, _ = _run("trace", "--upstream", "2", f"dm.two{suffix}", str(corpus))
        assert f"picked{suffix} <- ods.second{suffix}" in _edges(second)
        assert "ods.first" not in second


def test_a_name_read_outside_the_life_of_the_view_is_the_stored_table(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "mixed": """
INSERT OVERWRITE TABLE dm.before SELECT id FROM picked;
CREATE TEMPORARY VIEW picked AS SELECT id FROM ods.a;
INSERT OVERWRITE TABLE dm.during SELECT id FROM picked;
DROP VIEW picked;
INSERT OVERWRITE TABLE dm.after SELECT id FROM picked;
""",
            "writer": "INSERT OVERWRITE TABLE dwd.picked SELECT id FROM ods.c;",
        },
    )

    for suffix in ("", ".id"):
        down, _ = _run("trace", "--downstream", "2", f"ods.c{suffix}", str(corpus))
        assert _edges(down) == {
            f"ods.c{suffix} -> dwd.picked{suffix}",
            f"dwd.picked{suffix} -> dm.before{suffix}",
            f"dwd.picked{suffix} -> dm.after{suffix}",
        }


def test_rows_added_to_a_temporary_table_stay_in_its_task(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "appended": """
CREATE TEMPORARY TABLE pool AS SELECT id FROM ods.a;
INSERT INTO pool SELECT id FROM ods.b;
INSERT OVERWRITE TABLE dm.t1 SELECT id FROM pool;
DROP TABLE pool;
""",
            "other": """
CREATE TEMPORARY TABLE pool AS SELECT id FROM ods.c;
INSERT OVERWRITE TABLE dm.t2 SELECT id FROM pool;
""",
        },
    )

    for suffix in ("", ".id"):
        for source in ("ods.a", "ods.b"):
            down, _ = _run("trace", "--downstream", "3", source + suffix, str(corpus))
            assert f"pool{suffix} -> dm.t1{suffix}" in _edges(down)
            assert "dm.t2" not in down
            edge_lines = [line.split("] ", 1)[1] for line in down.splitlines() if "] " in line]
            assert len(edge_lines) == len(set(edge_lines))


def test_trace_can_start_from_a_temporary_view(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, SAME_VIEW_NAME_SQL)

    for suffix in ("", ".id"):
        out, _ = _run("trace", f"picked{suffix}", str(corpus))
        assert (
            f"resolved: picked{suffix} -> picked{suffix} (temporary in task one), "
            f"picked{suffix} (temporary in task two)"
        ) in out
        lines = {line.split("] ", 1)[1] for line in out.splitlines() if "] " in line}
        assert lines == {
            f"picked{suffix} <- ods.a{suffix}  (task one, one/lineage.json)",
            f"picked{suffix} <- ods.b{suffix}  (task two, two/lineage.json)",
            f"picked{suffix} -> dm.t1{suffix}  (task one, one/lineage.json)",
            f"picked{suffix} -> dm.t2{suffix}  (task two, two/lineage.json)",
        }


def test_concept_impact_does_not_cross_tasks_through_a_temporary_view(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, SAME_VIEW_NAME_SQL)
    ontology = tmp_path / "ontology.json"
    ontology.write_text(
        json.dumps(
            {
                "doc_format": "ontology-json/2",
                "concepts": [
                    {
                        "id": "concept:a",
                        "name": "a",
                        "tables": [{"table": "ods.a"}],
                        "attributes": [
                            {"name": "id", "sources": [{"table": "ods.a", "column": "id"}]}
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    for extra in ([], ["--attribute", "id"]):
        out, _ = _run(
            "concept-impact", "concept:a", "--ontology", str(ontology),
            "--lineage", str(corpus), "--depth", "3", "--json", *extra,
        )
        assert [row["task"] for row in json.loads(out)["downstream"]] == ["one"]


def test_an_index_that_does_not_tell_views_from_tables_is_rebuilt(tmp_path: Path) -> None:
    corpus = _build_corpus(tmp_path, SAME_VIEW_NAME_SQL)
    docs = {}
    for name, source, target in (("one", "ods.a", "dm.t1"), ("two", "ods.b", "dm.t2")):
        stat = (corpus / name / "lineage.json").stat()
        docs[f"{name}/lineage.json"] = {
            "task": True,
            "task_id": name,
            "targets": [target, "picked"],
            "sources": [source, "picked"],
            "edges": {target: [source, "picked"], "picked": [source]},
            "fingerprint": [stat.st_mtime_ns, stat.st_size],
        }
    (corpus / ".scope-lineage-index.json").write_text(
        json.dumps({"index_schema_version": 2, "docs": docs}), encoding="utf-8"
    )

    down, err = _run("trace", "--downstream", "2", "ods.a", str(corpus))
    assert "index: built (2 task docs)" in err
    assert "dm.t2" not in down


def test_a_temporary_table_filled_after_it_is_created_stays_in_its_task(tmp_path: Path) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            name: f"""
CREATE TEMPORARY TABLE pool (id bigint);
INSERT INTO pool SELECT id FROM ods.{source};
INSERT INTO pool SELECT id FROM ods.{source}2;
INSERT OVERWRITE TABLE dm.{target} SELECT id FROM pool;
"""
            for name, source, target in (("one", "a", "t1"), ("two", "b", "t2"))
        },
    )

    for suffix in ("", ".id"):
        for source in ("ods.a", "ods.a2"):
            down, _ = _run("trace", "--downstream", "3", source + suffix, str(corpus))
            assert f"pool{suffix} -> dm.t1{suffix}" in _edges(down)
            assert "dm.t2" not in down
        up, _ = _run("trace", "--upstream", "3", f"dm.t2{suffix}", str(corpus))
        assert f"pool{suffix} <- ods.b{suffix}" in _edges(up)
        assert f"pool{suffix} <- ods.b2{suffix}" in _edges(up)
        assert "ods.a" not in up


def test_a_new_temporary_table_takes_nothing_from_the_stored_table_it_hides(
    tmp_path: Path,
) -> None:
    corpus = _build_corpus(
        tmp_path,
        {
            "hides": """
INSERT OVERWRITE TABLE pool SELECT id FROM ods.a;
CREATE TEMPORARY TABLE pool (id bigint);
INSERT INTO pool SELECT id FROM ods.b;
INSERT OVERWRITE TABLE dm.t SELECT id FROM pool;
"""
        },
    )

    for suffix in ("", ".id"):
        up, _ = _run("trace", "--upstream", "3", f"dm.t{suffix}", str(corpus))
        assert f"pool{suffix} <- ods.b{suffix}" in _edges(up)
        assert "ods.a" not in up
