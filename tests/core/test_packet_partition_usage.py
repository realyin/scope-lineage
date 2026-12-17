"""h4-usage: §3's ``partition_filter`` usage is decided by the packet's own rules, the ones
4.2 and ``partition_filters`` read -- metadata first, one conjunct at a time, and an ON's
partition read of its right table. The profile's usage is the lineage's whole-WHERE name
rule: ``dt = x AND st = 0`` failed it, and it knows no metadata. The type-comparison
findings the packet quotes leave a partition filter out by the same judgment (review-v1
I1). All names are synthetic.
"""

from __future__ import annotations

import json

import pytest

from scope_lineage import build_semantic_profile, parse_task_lineage
from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.metadata.schema_metadata import load_schema
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics import packet_facts as facts
from scope_lineage.semantics.packet import build_packets

HEAD = "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') "
SCHEMA = {
    "demo_ods.t_src": ["k", "st", "src", "d", "dt"],
    "demo_ods.t_dim": ["k", "dt"],
    "demo_ods.t_day": ["k", "st", "dt", "p_day"],
    "demo_dwd.t_out": ["k", "dt"],
}
PARTITIONS = {"demo_ods.t_src": ["dt", "src"], "demo_ods.t_dim": ["dt"], "demo_ods.t_day": ["p_day"],
              "demo_dwd.t_out": ["dt"]}


def _metadata(partitions=PARTITIONS):
    def lookup(table):
        if table not in SCHEMA:
            return None
        return {"columns": [{"name": n, "type": "string"} for n in SCHEMA[table]], "partitioned": True,
                **({"partition_columns": partitions[table]} if partitions.get(table) else {})}
    return lookup


def _packet(sql: str, metadata=None, **kwargs) -> dict:
    document = to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=metadata or _metadata(), **kwargs)
    return packet


def _usages(packet: dict, table: str) -> dict[str, list[str]]:
    (entry,) = [i for i in packet["inputs"] if i["table"] == table]
    return {c["name"]: c["usages"] for c in entry["columns"] if c.get("usages")}


def _partition_columns_of_filters(packet: dict, table: str) -> set[str]:
    (entry,) = [i for i in packet["inputs"] if i["table"] == table]
    return {name for name in SCHEMA[table] for text in entry["partition_filters"]
            if f"`{name}`" in text}


def test_a_partition_condition_beside_another_is_a_partition_filter_in_section_3() -> None:
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0")
    assert _usages(packet, "demo_ods.t_src")["dt"] == ["filter", "partition_filter"]
    assert _usages(packet, "demo_ods.t_src")["st"] == ["filter"]
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert rule["partition_filter"] is True


def test_a_partition_column_outside_the_name_list_counts_when_the_metadata_says_so() -> None:
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND src = 'x' AND st = 0")
    usages = _usages(packet, "demo_ods.t_src")
    assert usages["src"] == ["filter", "partition_filter"]
    assert usages["st"] == ["filter"]


def test_a_listed_name_the_metadata_says_is_no_partition_is_not_a_partition_filter() -> None:
    # The whole WHERE is `dt` alone, so the lineage's name rule says partition; the
    # metadata says the table is partitioned by p_day, and 4.2 says no. §3 follows 4.2.
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_day WHERE dt = '20260101'")
    assert _usages(packet, "demo_ods.t_day")["dt"] == ["filter"]
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_day"]
    assert entry["partition_read"] == "none" and entry["partition_filters"] == []


def test_an_on_partition_read_marks_the_right_tables_column() -> None:
    packet = _packet(HEAD + "SELECT b.k FROM demo_ods.t_src b JOIN demo_ods.t_dim h "
                            "ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101'")
    assert _usages(packet, "demo_ods.t_dim")["dt"] == ["partition_filter", "join_condition"]
    assert '"_column"' not in json.dumps(packet)


@pytest.mark.parametrize("where", [
    "dt = '20260101' AND st = 0",
    "dt = '20260101'",
    "src = 'x' OR dt = '20260101'",
    "st = 0",
])
@pytest.mark.parametrize("metadata", ["full", "flag_only", "none"])
def test_section_3_and_the_partition_filters_never_disagree(where, metadata) -> None:
    lookup = {"full": _metadata(), "flag_only": _metadata({}), "none": lambda table: None}[metadata]
    packet = _packet(HEAD + f"SELECT k FROM demo_ods.t_src WHERE {where}", metadata=lookup)
    marked = {name for name, usages in _usages(packet, "demo_ods.t_src").items() if "partition_filter" in usages}
    assert marked == _partition_columns_of_filters(packet, "demo_ods.t_src")


def test_a_condition_after_a_ranking_stays_a_plain_filter() -> None:
    # Guard: the nearest case that reads the partition column in a WHERE but is not the
    # table's filter (h3-subq) -- no partition_filter, as before.
    packet = _packet(HEAD + "SELECT h.k FROM (SELECT k, dt, ROW_NUMBER() OVER (PARTITION BY k ORDER BY d DESC) AS rn "
                            "FROM demo_ods.t_src) h WHERE h.dt = '20260101' AND h.rn = 1")
    assert "partition_filter" not in _usages(packet, "demo_ods.t_src").get("dt", [])


def test_a_source_packets_readers_say_it_the_same_way() -> None:
    packet = _packet(HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = '20260101' AND st = 0",
                     only=["demo_ods.t_src"])
    (reader,) = packet["readers"]
    read = {c["name"]: c["usages"] for c in reader["read_columns"]}
    assert read["dt"] == ["filter", "partition_filter"] and read["st"] == ["filter"]


def _marked(packet: dict, table: str) -> set[str]:
    return {name for name, usages in _usages(packet, table).items() if "partition_filter" in usages}


# --- review-v1 I3: the ON half's nearest cases ----------------------------------------


@pytest.mark.parametrize("join", ["RIGHT JOIN", "FULL OUTER JOIN"])
def test_an_on_condition_of_a_join_that_keeps_every_right_row_reads_no_partition(join) -> None:
    # A RIGHT / FULL join's ON removes no right row, so `h.dt = …` there selects nothing.
    packet = _packet(HEAD + f"SELECT b.k FROM demo_ods.t_src b {join} demo_ods.t_dim h "
                            "ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101'")
    assert "partition_filter" not in _usages(packet, "demo_ods.t_dim").get("dt", [])
    assert _marked(packet, "demo_ods.t_dim") == _partition_columns_of_filters(packet, "demo_ods.t_dim")


@pytest.mark.parametrize("right", [
    "(SELECT k, dt FROM demo_ods.t_dim) h",
    "(SELECT k, dt, ROW_NUMBER() OVER (PARTITION BY k ORDER BY dt DESC) AS rn FROM demo_ods.t_dim) h",
])
def test_an_on_condition_on_a_derived_right_side_reads_no_partition(right) -> None:
    # The packet counts an ON partition read only on a physical right table; a plain
    # pass-through (the remaining h4-on inconsistency) and a ranking alike read none.
    packet = _packet(HEAD + f"SELECT b.k FROM demo_ods.t_src b JOIN {right} "
                            "ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101'")
    assert "partition_filter" not in _usages(packet, "demo_ods.t_dim").get("dt", [])
    assert _marked(packet, "demo_ods.t_dim") == _partition_columns_of_filters(packet, "demo_ods.t_dim")


def test_a_self_join_read_by_a_where_and_an_on_marks_the_column_once() -> None:
    packet = _packet(HEAD + "SELECT a.k FROM demo_ods.t_src a JOIN demo_ods.t_src b "
                            "ON a.k = b.k AND b.dt = '20260101' WHERE a.dt = '20260101' AND a.st = 0")
    assert _usages(packet, "demo_ods.t_src")["dt"].count("partition_filter") == 1
    assert _marked(packet, "demo_ods.t_src") == {"dt"}


def test_an_on_condition_on_a_table_the_metadata_says_is_unpartitioned_reads_no_partition() -> None:
    lookup = _metadata()

    def metadata(table):
        meta = lookup(table)
        if table == "demo_ods.t_dim":
            return {"columns": meta["columns"], "partitioned": False}
        return meta
    packet = _packet(HEAD + "SELECT b.k FROM demo_ods.t_src b JOIN demo_ods.t_dim h "
                            "ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101'", metadata=metadata)
    assert "partition_filter" not in _usages(packet, "demo_ods.t_dim").get("dt", [])
    assert _marked(packet, "demo_ods.t_dim") == _partition_columns_of_filters(packet, "demo_ods.t_dim")


def test_an_on_partition_read_behind_an_intermediate_write_leaks_no_private_key() -> None:
    # The ON read is a feeder statement's (the input's `via`); its private column key is
    # dropped with the feeder's rules as with the target's own.
    sql = ("INSERT OVERWRITE TABLE demo_dwd.t_mid PARTITION (dt='20260101') SELECT b.k FROM demo_ods.t_src b "
           "JOIN demo_ods.t_dim h ON b.k = h.k AND h.dt = '20260101' WHERE b.dt = '20260101';\n"
           "INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt='20260101') SELECT k FROM demo_dwd.t_mid "
           "WHERE dt = '20260101';\n")
    schema = {**SCHEMA, "demo_dwd.t_mid": ["k", "dt"]}
    document = to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=schema))
    meta = {t: {"columns": [{"name": n, "type": "string"} for n in c], "partitioned": True,
                "partition_columns": ["dt"]} for t, c in schema.items()}
    (packet,) = build_packets([(document, None)], tasks=[{"name": "t0", "sql": sql}],
                              metadata=meta.get, only=["demo_dwd.t_out"])
    (entry,) = [i for i in packet["inputs"] if i["table"] == "demo_ods.t_dim"]
    assert entry.get("via")
    assert "partition_filter" in _usages(packet, "demo_ods.t_dim")["dt"]
    assert '"_column"' not in json.dumps(packet)


# --- review-v1 I4: one walk behind 4.2 and §3 -----------------------------------------


def test_section_3_reads_the_same_conditions_as_the_partition_filters_for_every_rule_kind() -> None:
    # Every kind a packet rule has, each flagged; the two answers come from one walk.
    rules = [{"kind": kind, "expression": f"`{kind}`.`dt` = 1", "partition_filter": True,
              "tables": ["demo_ods.t_src"], "columns": ["demo_ods.t_src.dt"]}
             for kind in ("filter", "join", "case", "merge_when", "dedup", "union", "window")]
    rules.append({"kind": "join", "expression": "j", "partition_filter": False, "tables": [],
                  "columns": [], "partition_reads": [
                      {"table": "demo_ods.t_src", "expression": "h.src = 'x'", facts.READ_COLUMN: "src"}]})
    listed = [rule for _, rule in facts.partition_filter_rules("demo_ods.t_src", rules)]
    assert listed == rules
    assert facts.partition_read_columns("demo_ods.t_src", rules) == {"dt", "src"}
    assert facts.partition_read_columns("demo_ods.t_src", [{**r, "partition_filter": False} for r in rules[:-1]]) == set()


# --- review-v1 I1: the type-comparison findings judge a partition filter as 4.2 does --


TYPED = {"tables": [
    {"table_name": table, "schema": [
        {"columnName": name, "columnType": "string", "columnIndex": index,
         **({"isPartition": True} if name in PARTITIONS[table] else {})}
        for index, name in enumerate(columns)]}
    for table, columns in SCHEMA.items()]}


def _typed_document(sql: str, tmp_path) -> dict:
    path = tmp_path / "schema.json"
    path.write_text(json.dumps(TYPED), encoding="utf-8")
    return to_lineage_dict(parse_scope_lineage(sql, "t", schema=load_schema(str(path))))


def _type_findings(findings) -> list[dict]:
    return [f for f in findings or [] if f["kind"] in ("numeric_compare_on_string", "string_compare_on_numeric")]


MIXED = HEAD + "SELECT k FROM demo_ods.t_src WHERE dt = 20260101 AND k = 'a'"


def test_a_partition_filter_beside_another_condition_is_no_type_finding_in_the_packet(tmp_path) -> None:
    # The lineage's flag says no (the WHERE has `k` too); the metadata says `dt` is the
    # partition and 4.2 says so -- the finding the packet quotes agrees with 4.2.
    (packet,) = build_packets([(_typed_document(MIXED, tmp_path), None)], metadata=_metadata())
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert rule["partition_filter"] is True
    assert _type_findings(packet["lineage"].get("findings")) == []


def test_without_metadata_the_packet_keeps_the_lineages_flag_and_the_finding(tmp_path) -> None:
    # Guard: with nothing to judge by, 4.2 keeps the lineage's "no" and so does the finding.
    (packet,) = build_packets([(_typed_document(MIXED, tmp_path), None)], metadata=lambda table: None)
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert rule["partition_filter"] is False
    (finding,) = _type_findings(packet["lineage"]["findings"])
    assert finding["rules"] == [rule["id"]]


def test_the_profile_on_its_own_is_unchanged(tmp_path) -> None:
    # `describe` has no packet judgment: its finding reads the contract's flag, as before.
    profile = build_semantic_profile(_typed_document(MIXED, tmp_path))
    assert len(_type_findings(profile["confidence"]["findings"])) == 1


def test_a_listed_name_the_metadata_says_is_no_partition_is_a_type_finding(tmp_path) -> None:
    # The other direction: `dt` alone passes the lineage's name rule, but `t_day` is
    # partitioned by `p_day`; 4.2 says no partition filter, and the finding is kept.
    sql = HEAD + "SELECT k FROM demo_ods.t_day WHERE dt = 20260101"
    (packet,) = build_packets([(_typed_document(sql, tmp_path), None)], metadata=_metadata())
    (rule,) = [r for r in packet["lineage"]["rules"] if "`dt`" in r["expression"]]
    assert rule["partition_filter"] is False
    (finding,) = _type_findings(packet["lineage"]["findings"])
    assert finding["rules"] == [rule["id"]]
    assert len(_type_findings(build_semantic_profile(_typed_document(sql, tmp_path))["confidence"]["findings"])) == 0


@pytest.mark.parametrize("where", [
    "dt = 20260101 AND k = 'a'", "dt = 20260101", "src = 1 AND st = 'x'", "st = 0 AND dt = '20260101'"])
@pytest.mark.parametrize("metadata", ["full", "flag_only", "none"])
def test_no_type_finding_names_a_rule_4_2_calls_a_partition_filter(where, metadata, tmp_path) -> None:
    lookup = {"full": _metadata(), "flag_only": _metadata({}), "none": lambda table: None}[metadata]
    sql = HEAD + f"SELECT k FROM demo_ods.t_src WHERE {where}"
    (packet,) = build_packets([(_typed_document(sql, tmp_path), None)], metadata=lookup)
    partition = {r["id"] for r in packet["lineage"]["rules"] if r.get("partition_filter")}
    for finding in _type_findings(packet["lineage"].get("findings")):
        assert not set(finding.get("rules") or []) & partition
