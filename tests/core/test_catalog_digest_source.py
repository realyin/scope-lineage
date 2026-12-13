"""``catalog digest`` over a source document (``kind: "source"``).

The entry says ``kind: "source"``; with ``--lineage`` a source table is not counted among
the tables no statement writes -- that is what it is -- but on its own line.
"""

from __future__ import annotations

import pytest

from scope_lineage.cli import main

from .table_semantics_demo import (
    SOURCE_TABLE,
    copy_corpus,
    example,
    pack,
    packet_of,
    parse_corpus,
    read_json,
    source_document,
    write_json,
)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    work = tmp_path_factory.mktemp("digest-source")
    corpus = copy_corpus(work / "corpus")
    lineage = parse_corpus(corpus, work / "lineage")
    assert pack(corpus, lineage, work / "packets", "--only", SOURCE_TABLE) == 0
    docs = work / "docs"
    write_json(docs / f"{SOURCE_TABLE}.json", source_document(packet_of(work / "packets", SOURCE_TABLE)))
    written = example()
    write_json(docs / f"{written['table']}.json", written)
    return docs, lineage


def test_a_source_tables_entry_says_so_and_the_count_leaves_it_out(run, tmp_path, capsys) -> None:
    docs, lineage = run
    capsys.readouterr()
    assert main(["catalog", "digest", str(docs), "--out", str(tmp_path / "d"),
                 "--lineage", str(lineage)]) == 0
    digest = read_json(tmp_path / "d" / "digest.json")
    kinds = {entry["table"]: entry.get("kind") for entry in digest["tables"]}
    assert kinds[SOURCE_TABLE] == "source"
    assert [kind for table, kind in kinds.items() if table != SOURCE_TABLE] == [None]
    out = capsys.readouterr().out
    assert "0 table(s) with no writing statement in the lineage" in out
    assert f"source tables: 1 (read only, expected: {SOURCE_TABLE})" in out
    assert "- Source table: no task in this corpus was parsed writing it" in (
        tmp_path / "d" / "digest.md").read_text(encoding="utf-8")


def test_a_source_document_over_a_table_the_lineage_writes_is_called_stale(run, tmp_path, capsys) -> None:
    """A later batch added the writing task: the document still says no task writes it."""
    docs, lineage = run
    stale = tmp_path / "docs"
    stale.mkdir()
    document = read_json(docs / f"{SOURCE_TABLE}.json")
    written = example()["table"]
    write_json(stale / f"{written}.json", {**document, "table": written})
    capsys.readouterr()
    main(["catalog", "digest", str(stale), "--out", str(tmp_path / "d"), "--lineage", str(lineage)])
    out = capsys.readouterr().out
    assert "read only, expected" not in out
    assert f"source documents over written tables: 1 ({written})" in out
