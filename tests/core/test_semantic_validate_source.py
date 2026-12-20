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
    allowed = message.split("写明 ", 1)[1].split(" / ")
    assert "sql" not in allowed and "task" not in allowed and "metadata" in allowed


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


def test_where_the_messages_send_a_readers_reading_the_schema_takes_it(packets) -> None:
    """The rules and scope messages say where a reader's reading goes: summary.watch with
    column refs, or a column's watch. Written there, the document is clean."""
    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    document["rules"] = [{"id": "r1", "kind": "filter", "text": "x", "sql": "dt = 1", "sources": ["sql"]}]
    messages = " ".join(message for _, message in _failures(document, packet))
    assert "summary.watch" in messages and "summary.downstream" not in messages
    clean = source_document(packet)
    clean["summary"]["watch"].append({
        "text": "读者 dwd_party_customer_info_daily 只读当天分区，按客户号取最后更新的一条（读者的读法）。",
        "kind": "risk", "refs": ["column:cust_no"]})
    clean["columns"][0]["watch"] = "读者按本列分组去重（读者的读法）"
    assert _failures(clean, packet) == []


def test_a_rule_ref_on_a_source_document_is_told_to_go(packets) -> None:
    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    document["summary"]["scope"] = [{"text": "注释说只收注册客户", "rule_refs": ["r1"], "sources": ["comment"]}]
    failures = _failures(document, packet)
    assert ("summary.scope[0].rule_refs[0]", failures[0][1]) == failures[0]
    assert "删掉 rule_refs" in failures[0][1] and "改成 rules 里的编号" not in failures[0][1]


def test_a_source_column_with_a_derivation_fails(packets) -> None:
    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    document["columns"][2]["derivation"] = "CASE WHEN gender = 'F' THEN '女' END，取自上游"
    assert [at for at, _ in _failures(document, packet)] == ["columns[2].derivation"]


def test_observed_inputs_on_a_source_document_fail(packets) -> None:
    """A source table has no input to observe; its own observations go on summary.row."""
    packet = packet_of(packets, SOURCE)
    document = source_document(packet)
    document["observed_inputs"] = [{"table": "demo_ods.x", "query": "q1"}]
    entry = check_file(document, packet, "x.json")
    ats = [item["at"] for item in entry["failures"]] + [e["at"] for e in entry["schema_errors"]]
    assert any(at.startswith("observed_inputs[0]") for at in ats)
