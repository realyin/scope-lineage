"""``catalog context`` on a source table: a table the corpus only reads.

With a ``kind: "source"`` semantics document the pack says so: no upstream to look for,
its readers instead. A table with no document gets its readers from the lineage evidence.
A written table with a document reads exactly as before.
"""

from __future__ import annotations

import copy
import json

import pytest

from scope_lineage.render.catalog_context import context_pack, render_context_text

from .table_semantics_demo import DEMO_TABLE, EXAMPLE, SOURCE_TABLE, source_document
from .test_catalog_context import ONTOLOGY, _table

PACKET = {"packet_digest": "0" * 16, "target": {"columns": [
    {"name": "cust_no", "comment": "Customer number"},
    {"name": "gender", "comment": "Gender code"},
    {"name": "dt", "comment": "Partition date"},
]}}


@pytest.fixture(scope="module")
def document() -> dict:
    ontology = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    ontology["representations"].append({
        "table": SOURCE_TABLE, "concept": "concept:customer", "kind": "extension",
        "grain": {"identifiers": ["id:customer_id"], "extra": [], "source": "declared"},
        "time": "snapshot", "scope": [], "refresh": "daily", "table_status": "active",
        "bindings": [{"column": "cust_no", "to": "identifier", "ref": "id:customer_id",
                      "status": "drafted", "source": "comment", "evidence": []}],
    })
    ontology["evidence"]["representations"][SOURCE_TABLE] = {"downstream_tables": [DEMO_TABLE]}
    return ontology


@pytest.fixture(scope="module")
def semantics() -> dict:
    written = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    written["rules"].append({"id": "r4", "kind": "filter", "text": "只要男女",
                             "sql": "WHERE gender IN ('F', 'M')", "sources": ["sql"]})
    return {DEMO_TABLE: written, SOURCE_TABLE: source_document(PACKET)}


def test_a_source_table_says_no_task_writes_it_and_lists_its_readers(document, semantics) -> None:
    pack = context_pack(document, semantics, tables=[SOURCE_TABLE])
    entry = _table(pack, SOURCE_TABLE)
    assert entry["source"] is True and entry["upstream"] == []
    text = render_context_text(pack)
    assert "源表：这份语料里没有解析到写入它的任务，上游不知道。" in text
    assert "血缘证据和表语义都没有记录本表的上游表" not in text
    assert f"dwd_party_customer_info_daily → {DEMO_TABLE}" in text


def test_a_table_with_no_document_lists_its_readers_from_the_lineage(document, semantics) -> None:
    pack = context_pack(document, {DEMO_TABLE: semantics[DEMO_TABLE]}, tables=[SOURCE_TABLE])
    entry = _table(pack, SOURCE_TABLE)
    assert "source" not in entry
    assert entry["downstream_tables"] == [DEMO_TABLE]
    text = render_context_text(pack)
    assert "这份血缘证据里没有写入它的任务。" in text
    assert "## 下游" in text and f"- {DEMO_TABLE}（血缘）" in text


def test_a_written_table_with_a_document_gains_no_source_keys(document, semantics) -> None:
    plain = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    before = context_pack(plain, {DEMO_TABLE: semantics[DEMO_TABLE]}, tables=[DEMO_TABLE])
    entry = _table(before, DEMO_TABLE)
    assert "source" not in entry and "downstream_tables" not in entry


def test_a_source_column_without_codes_shows_how_its_readers_test_it(document, semantics) -> None:
    pack = context_pack(document, semantics, columns=[f"{SOURCE_TABLE}.gender"])
    (column,) = pack["columns"]
    assert [item["table"] for item in column["same_source"]] == [DEMO_TABLE]
    text = render_context_text(pack)
    assert "读本表的表这样用本列（只作参考，含义以注释与确认为准）" in text
    assert "共同上游" not in text


def test_the_same_source_text_of_a_written_table_is_unchanged(document, semantics) -> None:
    texts = copy.deepcopy(semantics)
    texts[SOURCE_TABLE] = None
    del texts[SOURCE_TABLE]
    from scope_lineage.render.catalog_context import _same_source_lines

    lines = _same_source_lines([{"table": "t", "rule": "r1", "sql": "x = 'a'", "upstream": "u"}])
    assert lines[0].startswith("- 同源用法（本表没给取值；读同一上游的其他表这样用同名列")
    assert "；共同上游 u" in lines[1]
