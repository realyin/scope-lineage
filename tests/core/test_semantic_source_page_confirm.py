"""A source document (``kind: "source"``) on its page and under ``semantic confirm``."""

from __future__ import annotations

import pytest

from scope_lineage.semantics import DOC_FORMAT, apply_confirmations, render_semantic_pages, schema_errors

from .table_semantics_demo import (
    SOURCE_TABLE,
    copy_corpus,
    pack,
    packet_of,
    parse_corpus,
    source_document,
)


@pytest.fixture(scope="module")
def document(tmp_path_factory) -> dict:
    work = tmp_path_factory.mktemp("source-page")
    corpus = copy_corpus(work / "corpus")
    lineage = parse_corpus(corpus, work / "lineage")
    assert pack(corpus, lineage, work / "packets", "--only", SOURCE_TABLE) == 0
    return source_document(packet_of(work / "packets", SOURCE_TABLE))


def test_the_page_of_a_source_table_says_no_task_writes_it(document) -> None:
    page = render_semantic_pages([document])[f"{SOURCE_TABLE}.md"]
    assert "源表：这份语料里没有解析到写入它的任务" in page
    assert "产出任务" not in page


def test_a_source_document_takes_confirmations(document) -> None:
    entry = {"table": SOURCE_TABLE, "target": "column:cust_no.meaning", "value": "客户号",
             "by": "demo-reviewer", "date": "2026-12-13"}
    result = apply_confirmations({SOURCE_TABLE: document}, [entry])
    assert result.unmatched == []
    confirmed = result.documents[SOURCE_TABLE]
    column = next(c for c in confirmed["columns"] if c["column"] == "cust_no")
    assert column["meaning"] == "客户号" and column["sources"][-1] == "confirmed"
    assert schema_errors(confirmed, DOC_FORMAT) == []
