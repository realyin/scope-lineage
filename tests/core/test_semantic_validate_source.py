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
    SOURCE_TABLE as SOURCE,
    copy_corpus,
    example,
    pack,
    packet_of,
    parse_corpus,
    source_document,
)


@pytest.fixture(scope="module")
def packets(tmp_path_factory) -> Path:
    work = tmp_path_factory.mktemp("validate-source")
    corpus = copy_corpus(work / "corpus")
    lineage = parse_corpus(corpus, work / "lineage")
    assert pack(corpus, lineage, work / "packets", "--only", SOURCE, DEMO_TABLE) == 0
    return work / "packets"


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


def _confirmed_empty(validate_with_codes: bool, packets) -> list[tuple[str, str]]:
    from scope_lineage.semantics.confirmed import Confirmations, Fact, TableConfirmed

    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    if validate_with_codes:
        document["columns"][2]["code_values"] = [
            {"value": "", "meaning": "未填", "sources": ["confirmed"]}]
    state = TableConfirmed(codes={"gender": {"": Fact("未填", "demo-reviewer", "2026-12-13")}})
    confirmations = Confirmations(path="c", files=[], entries=[], tables={SOURCE: state})
    entry = check_file(document, packet, "x.json", confirmations=confirmations)
    return [(item["at"], item["message"]) for item in entry["failures"]]


def test_an_empty_code_the_owner_confirmed_passes_on_a_source_table(packets) -> None:
    """No SQL writes a source table's values, so a confirmed '' contradicts nothing."""
    assert _confirmed_empty(True, packets) == []
    failures = _confirmed_empty(False, packets)
    assert [at for at, _ in failures] == ["columns[2].code_values"]
    assert "SQL" not in failures[0][1]


def test_an_empty_code_nobody_confirmed_needs_unconfirmed(packets) -> None:
    def empty(d):
        d["columns"][2]["code_values"] = [{"value": "", "meaning": "未填", "sources": ["inferred"]}]

    failures = _changed(packets, empty)
    assert [a for a, _ in failures] == ["columns[2].code_values[0]"]
    assert "4.1" not in failures[0][1] and "unconfirmed" in failures[0][1]

    def unconfirmed(d):
        empty(d)
        d["columns"][2]["code_values"][0]["unconfirmed"] = True

    assert _changed(packets, unconfirmed) == []


def test_a_missing_source_on_a_source_table_names_only_the_allowed_ones(packets) -> None:
    def bare(d):
        d["columns"][0]["sources"] = []

    ((at, message),) = _changed(packets, bare)
    assert at == "columns[0].sources"
    assert "sql" not in message and "task" not in message and "metadata" in message


def test_a_kind_mismatch_reads_as_a_stale_packet(packets) -> None:
    from scope_lineage.semantics.validate import report_flags

    packet = packet_of(packets, SOURCE)
    document = example(packets)
    document["table"] = SOURCE
    entry = check_file(document, packet, "x.json")
    assert report_flags({"tables": [entry]}) == {SOURCE: ["packet_stale"]}


def test_the_published_source_example_passes(packets) -> None:
    """``examples/table-semantics-source/<SOURCE>.json`` is what the docs point a writer at."""
    import json

    from .table_semantics_demo import EXAMPLES

    packet = packet_of(packets, SOURCE)
    document = json.loads((EXAMPLES.parent / "table-semantics-source" / f"{SOURCE}.json").read_text(encoding="utf-8"))
    entry = check_file(document, packet, "x.json")
    assert entry["schema_errors"] == [] and entry["failures"] == []
