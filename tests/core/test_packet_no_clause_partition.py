"""4.3 分区写入 for an INSERT with no PARTITION clause into a partitioned target.

Spark binds such a write's SELECT to the target's columns by position (or by the INSERT's
column list), every partition column taken dynamically from its own place. The lineage
records the clause as written (``none``, no columns) and names no partition column; the
packet hands the target metadata's partition columns to the profile, which reads the
write as ``mode: no_clause`` -- only once the fields were bound to the target
(``target_field_binding.status == applied``). The same columns are then the
``partition`` role of their producers, and are kept out of the candidate keys as a
dynamic clause's are. A write the binding did not reach says the values are unknown and
takes none by alias.

Every name is synthetic.
"""

from __future__ import annotations

from scope_lineage import TargetColumnMetadata, TargetMetadataMap, TargetTableMetadata
from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.render.semantic_profile import build_semantic_profile
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_markdown import render_packet_markdown

SCHEMA = {"demo_ods.s": ["k", "v", "src", "dt"]}
# demo_dwd.t_mid keeps its partition column in the middle, as an Iceberg table may.
TARGETS = {
    "demo_dwd.t_end": (["k", "v", "dt", "src"], ["dt", "src"]),
    "demo_dwd.t_mid": (["k", "dt", "v"], ["dt"]),
    "demo_dwd.t_flat": (["k", "v", "dt"], []),
}


def _target_metadata() -> TargetMetadataMap:
    items = {}
    for full, (names, partitions) in TARGETS.items():
        name = full.split(".")[1]
        items[name] = TargetTableMetadata(
            table_name=name, full_table_name=full,
            columns=[TargetColumnMetadata(name=column, ordinal=i)
                     for i, column in enumerate(names)],
            partition_columns=list(partitions), ddl="", source_file="synthetic",
            structure_source="schema")
    return TargetMetadataMap(items)


def _metadata(table: str):
    if table not in TARGETS:
        return None
    names, partitions = TARGETS[table]
    return {"columns": [{"name": name, "type": "string"} for name in names],
            "partitioned": bool(partitions), "partition_columns": partitions}


def _pack(sql: str, *, bind: bool = True) -> dict:
    document = to_lineage_dict(parse_scope_lineage(
        sql, "t", schema=SCHEMA, target_metadata=_target_metadata() if bind else None))
    (packet,) = build_packets([(document, None)], metadata=_metadata)
    return packet


def _line(packet: dict) -> str:
    (line,) = [line for line in render_packet_markdown(packet).splitlines()
               if line.startswith("- 分区写入")]
    return line


def _roles(packet: dict) -> dict:
    return {column["column"]: [p.get("role") for p in column.get("producers") or []]
            for column in packet["lineage"]["columns"]}


def test_the_constants_a_clause_free_write_puts_in_its_partition_columns_are_its_values() -> None:
    packet = _pack("INSERT OVERWRITE TABLE demo_dwd.t_end"
                   " SELECT k, v, '${d}' AS dt, 'p1' AS src FROM demo_ods.s WHERE dt = '${d}'")
    (partition,) = packet["lineage"]["partition"]
    assert (partition["columns"], partition["mode"]) == (["dt", "src"], "no_clause")
    assert partition["select_values"] == {"dt": ["'${d}'"], "src": ["'p1'"]}
    line = _line(packet)
    assert "无 PARTITION 子句" in line and "无分区值" not in line
    assert "dt = `'${d}'`" in line and "src = `'p1'`" in line


def test_the_value_is_read_by_position_not_by_alias() -> None:
    # The constant sits where demo_dwd.t_mid declares dt, under another alias.
    packet = _pack(
        "INSERT OVERWRITE TABLE demo_dwd.t_mid SELECT k, '${d}' AS day_x, v FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert partition["select_values"] == {"dt": ["'${d}'"]}


def test_a_partition_column_fed_by_a_column_is_said_row_by_row() -> None:
    packet = _pack(
        "INSERT INTO TABLE demo_dwd.t_end SELECT k, v, '${d}' AS dt, src FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert partition["select_values"] == {"dt": ["'${d}'"]}
    assert "src 按行取值" in _line(packet)


def test_an_unbound_partition_column_is_said_unknown() -> None:
    # Without target binding the fields keep the SELECT's names: dt is not among them.
    packet = _pack(
        "INSERT OVERWRITE TABLE demo_dwd.t_mid SELECT k, '${d}' AS day_x, v FROM demo_ods.s",
        bind=False)
    (partition,) = packet["lineage"]["partition"]
    assert partition["unbound_columns"] == ["dt"]
    assert "select_values" not in partition
    assert "取值未知" in _line(packet)


def test_an_unbound_write_takes_no_value_by_alias() -> None:
    # By position dt is '${d}'; an alias that happens to be named dt elsewhere is no value.
    packet = _pack("INSERT OVERWRITE TABLE demo_dwd.t_mid SELECT k, '${d}' AS day_x, 'zzz' AS dt"
                   " FROM demo_ods.s", bind=False)
    (partition,) = packet["lineage"]["partition"]
    assert partition["unbound_columns"] == ["dt"]
    assert "select_values" not in partition
    line = _line(packet)
    assert "取值未知" in line and "zzz" not in line


def test_a_binding_that_failed_takes_no_value() -> None:
    # Two columns for a three-column target: the binding falls back, nothing is positional.
    packet = _pack("INSERT OVERWRITE TABLE demo_dwd.t_mid SELECT k, 'zzz' AS dt FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert partition["unbound_columns"] == ["dt"] and "select_values" not in partition


def test_the_partition_columns_role_is_partition() -> None:
    packet = _pack("INSERT OVERWRITE TABLE demo_dwd.t_end"
                   " SELECT k, SUM(1) AS v, '${d}' AS dt, src FROM demo_ods.s GROUP BY k, src")
    roles = _roles(packet)
    assert roles["dt"] == ["partition"] and roles["src"] == ["partition"]


def test_a_merge_names_its_partition_columns_role_too() -> None:
    # A MERGE has no clause either: its 4.3 line already reads the metadata, so its roles do.
    packet = _pack("MERGE INTO demo_dwd.t_end t USING (SELECT k, v, dt, src FROM demo_ods.s) s"
                   " ON t.k = s.k WHEN MATCHED THEN UPDATE SET t.v = s.v"
                   " WHEN NOT MATCHED THEN INSERT *")
    (partition,) = packet["lineage"]["partition"]
    assert partition["mode"] == "merge_row_values"
    roles = _roles(packet)
    assert set(roles["dt"]) == {"partition"} and set(roles["src"]) == {"partition"}


def test_a_profile_without_metadata_is_unchanged() -> None:
    # Guard: every caller that hands no partition lookup (describe, tables, catalog) keeps
    # the lineage's own reading; the lineage digest is the document's either way.
    document = to_lineage_dict(parse_scope_lineage(
        "INSERT OVERWRITE TABLE demo_dwd.t_end"
        " SELECT k, v, '${d}' AS dt, 'p1' AS src FROM demo_ods.s",
        "t", schema=SCHEMA, target_metadata=_target_metadata()))
    plain = build_semantic_profile(document)
    assert plain["task"]["partition"] == {"columns": [], "mode": None, "spec": None}
    looked = build_semantic_profile(document, target_partitions=lambda _table: ["dt", "src"])
    assert looked["task"]["partition"]["columns"] == ["dt", "src"]
    assert looked["lineage_digest"] == plain["lineage_digest"]


def test_an_unpartitioned_target_still_has_no_partition() -> None:
    # Guard: the same clause-free write, into a table the metadata says is not partitioned.
    packet = _pack(
        "INSERT OVERWRITE TABLE demo_dwd.t_flat SELECT k, v, '${d}' AS dt FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert (partition["columns"], partition["mode"], partition["spec"]) == ([], None, {})
    assert _line(packet).endswith("—，—，无分区值")


def test_a_partition_clause_is_still_read_from_the_clause() -> None:
    # Guard: a write that has a clause keeps the clause's columns and mode.
    packet = _pack("INSERT OVERWRITE TABLE demo_dwd.t_end PARTITION (dt = '${d}', src)"
                   " SELECT k, v, 'p1' AS src FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert (partition["columns"], partition["mode"]) == (["dt", "src"], "mixed")


def test_a_column_list_says_it_binds_by_the_list() -> None:
    # The INSERT names its columns, so the value is read off the list, not by position.
    packet = _pack(
        "INSERT INTO demo_dwd.t_mid (k, v, dt) SELECT k, v, '${d}' AS zz FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert partition["select_values"] == {"dt": ["'${d}'"]}
    assert partition["binding"] == "insert_column_list"
    line = _line(packet)
    assert "按 INSERT 列清单对应" in line and "位置对应" not in line


def test_a_positional_binding_says_position() -> None:
    packet = _pack(
        "INSERT OVERWRITE TABLE demo_dwd.t_mid SELECT k, '${d}' AS day_x, v FROM demo_ods.s")
    (partition,) = packet["lineage"]["partition"]
    assert partition["binding"] == "schema_position"
    assert "位置对应推定" in _line(packet)


def test_no_clause_and_a_dynamic_clause_give_the_same_candidate_keys() -> None:
    # A partition column is metadata, not an inferred key, with or without the clause.
    group = " FROM demo_ods.s GROUP BY k, dt"
    clause_free = _pack(
        "INSERT OVERWRITE TABLE demo_dwd.t_end SELECT k, sum(v) AS v, dt, 'p1' AS src" + group)
    clause = _pack("INSERT OVERWRITE TABLE demo_dwd.t_end PARTITION (dt, src)"
                   " SELECT k, sum(v) AS v, dt, 'p1' AS src" + group)
    (free_keys,) = clause_free["lineage"]["keys"]
    (clause_keys,) = clause["lineage"]["keys"]
    assert free_keys["candidate_keys"] == clause_keys["candidate_keys"] == ["k"]
