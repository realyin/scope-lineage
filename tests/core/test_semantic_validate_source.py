"""``semantic validate`` on a source document (``kind: "source"``) against a source packet.

A source table has no processing: no rules, no upstream, no lineage sources, no proven
grain. Its facts come from its metadata (``comment`` / ``metadata``), the owner
(``confirmed``) or how its readers read it (``inferred``) -- never ``sql`` / ``task``,
and its own scope never from its readers. Its readers' SQL is no evidence for a code.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage.semantics.validate import check_file

from .table_semantics_demo import (
    DEMO_TABLE,
    copy_corpus,
    example,
    pack,
    packet_of,
    parse_corpus,
)

SOURCE = "demo_ods.ods_core_customer_df"


@pytest.fixture(scope="module")
def packets(tmp_path_factory) -> Path:
    work = tmp_path_factory.mktemp("validate-source")
    corpus = copy_corpus(work / "corpus")
    lineage = parse_corpus(corpus, work / "lineage")
    assert pack(corpus, lineage, work / "packets", "--only", SOURCE, DEMO_TABLE) == 0
    return work / "packets"


def source_document(packet: dict) -> dict:
    document = example()
    for key in ("task", "tasks", "steps", "concept"):
        document.pop(key, None)
    document.update(kind="source", table=SOURCE, packet_digest=packet["packet_digest"], rules=[])
    summary = document["summary"]
    summary.update(
        what="核心系统导出的客户注册记录。",
        row={"text": "一条客户注册记录。", "grain_columns": ["cust_no", "dt"],
             "grain_source": "inferred", "unique": "unknown", "sources": ["inferred"]},
        refresh={"cycle": "daily", "time": "snapshot", "sources": ["metadata"],
                 "how_to_read": "按 dt 分区读某一天。"},
        scope=[], upstream=[],
        downstream=[{"task": "dwd_party_customer_info_daily", "table": DEMO_TABLE}],
        watch=[], questions=[],
    )
    document["columns"] = [
        {"column": column["name"], "meaning": column["comment"] or column["name"],
         "category": "time" if column["name"] == "dt" else "descriptive",
         "derivation": "", "sources": ["metadata"], "confidence": "medium"}
        for column in packet["target"]["columns"]
    ]
    return document


def _failures(document: dict, packet: dict) -> list[tuple[str, str]]:
    entry = check_file(document, packet, "x.json")
    assert entry["schema_errors"] == [], entry["schema_errors"]
    return [(item["at"], item["message"]) for item in entry["failures"]]


def test_a_clean_source_document_passes(packets) -> None:
    packet = packet_of(packets, SOURCE)
    assert _failures(source_document(packet), packet) == []


def test_a_written_tables_document_on_a_source_packet_is_a_kind_mismatch(packets) -> None:
    packet = packet_of(packets, SOURCE)
    document = example(packets)
    document["table"] = SOURCE
    failures = _failures(document, packet)
    assert [at for at, _ in failures] == ["kind"]
    assert "源表" in failures[0][1]


def test_a_source_document_on_a_written_tables_packet_is_a_kind_mismatch(packets) -> None:
    packet = packet_of(packets, DEMO_TABLE)
    document = source_document(packet_of(packets, SOURCE))
    document.update(table=DEMO_TABLE, packet_digest=packet["packet_digest"])
    assert [at for at, _ in _failures(document, packet)] == ["kind"]


def _changed(packets, change) -> list[tuple[str, str]]:
    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    change(document)
    return _failures(document, packet)


def test_rules_upstream_source_columns_and_proven_each_fail_once(packets) -> None:
    def rules(d):
        d["rules"] = [{"id": "r1", "kind": "filter", "text": "只读当天", "sources": ["inferred"]}]

    def upstream(d):
        d["summary"]["upstream"] = [{"table": "demo_ods.x", "role": "main", "provides": "全部",
                                     "sources": ["inferred"]}]

    def lineage(d):
        d["columns"][0]["source_columns"] = ["demo_ods.x.cust_no"]

    def proven(d):
        d["summary"]["row"]["grain_source"] = "proven"

    for change, at in ((rules, "rules[0]"), (upstream, "summary.upstream[0]"),
                       (lineage, "columns[0].source_columns[0]"),
                       (proven, "summary.row.grain_source")):
        failures = _changed(packets, change)
        assert [a for a, _ in failures] == [at], (at, failures)
        assert "源表" in failures[0][1]


def test_a_source_document_sources_nothing_from_sql_or_a_task(packets) -> None:
    def sql(d):
        d["columns"][0]["sources"] = ["sql"]

    def task(d):
        d["summary"]["refresh"]["sources"] = ["task", "metadata"]

    assert [a for a, _ in _changed(packets, sql)] == ["columns[0].sources"]
    assert [a for a, _ in _changed(packets, task)] == ["summary.refresh.sources"]


def test_a_source_tables_scope_is_never_inferred_from_its_readers(packets) -> None:
    def scope(d):
        d["summary"]["scope"] = [{"text": "只有当天分区。", "rule_refs": [], "sources": ["inferred"]}]

    failures = _changed(packets, scope)
    assert [a for a, _ in failures] == ["summary.scope[0].sources"]
    assert "读者" in failures[0][1]


def test_a_code_only_a_reader_compares_needs_unconfirmed(packets) -> None:
    """The reader filters ``dt = '${bizdate}'``: that literal is no meaning of a code."""
    def code(d):
        d["columns"][2]["code_values"] = [{"value": "${bizdate}", "meaning": "当天",
                                           "sources": ["inferred"]}]

    assert [a for a, _ in _changed(packets, code)] == ["columns[2].code_values[0]"]

    def unconfirmed(d):
        code(d)
        d["columns"][2]["code_values"][0]["unconfirmed"] = True

    assert _changed(packets, unconfirmed) == []


def test_a_written_tables_document_is_validated_as_before(packets) -> None:
    packet = packet_of(packets, DEMO_TABLE)
    before = check_file(example(packets), packet, "x.json")
    assert copy.deepcopy(before)["failures"] == before["failures"]
    assert all(item["at"] != "kind" for item in before["failures"])
