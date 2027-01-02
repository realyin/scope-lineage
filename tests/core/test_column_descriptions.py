"""A column's long description (``columnDesc``) reaches the packet, beside its comment.

It often says more than the comment does: what each code means, which dimension table
explains it. It is kept beside the column details, never inside them, so no lineage output
changes; the packet masks it as it masks a comment and shows it only where it says more
than the comment. Where the metadata has none, the platform profile's is taken."""

from __future__ import annotations

import json

import pytest

from scope_lineage.metadata.schema_metadata import (
    column_descriptions_for_table,
    column_details_for_table,
    load_schema,
    load_schema_sources,
    normalize_schema_map,
)

from scope_lineage.semantics.comment_values import value_labels

from .table_semantics_demo import (
    DEMO_TABLE,
    SOURCE_TABLE,
    copy_corpus,
    example,
    pack,
    packet_of,
    parse_corpus,
    read_json,
    write_json,
)
from .test_packet_table_profiles import profile, validate

TABLE = "demo_dwd.t"


def rich(*columns: dict, name=TABLE) -> dict:
    return {"table_name": name, "schema": [
        {"columnType": "string", "columnIndex": i, "isPartition": 0, **column} for i, column in enumerate(columns)]}


# ------------------------------------------------------------------ loading


@pytest.mark.parametrize("key", ["columnDesc", "column_desc", "description"])
@pytest.mark.parametrize("shape", ["rich", "aggregate", "directory", "map", "list", "inline", "csv"])
def test_every_metadata_shape_gives_the_description_and_none_changes_the_details(tmp_path, key, shape) -> None:
    def documents(extra):
        column = {"name": "Status", "type": "string", "comment": "状态", **extra}
        entry = {**column, "column_name": "Status", "table_name": TABLE}
        entry.pop("name")
        return {
            "rich": rich(column), "directory": rich(column), "aggregate": {"tables": [rich(column)]},
            "map": {TABLE: [column]}, "list": [entry], "inline": {TABLE: [column]},
            "csv": "table_name,column_name,type,comment" + "".join(f",{k}" for k in extra) + "\n"
                   + f"{TABLE},Status,string,状态" + "".join(f",{v}" for v in extra.values()) + "\n"}[shape]

    def loaded(extra, name):
        data = documents(extra)
        if shape == "inline":
            return normalize_schema_map(data)
        if shape == "csv":
            path = tmp_path / f"{name}.csv"
            path.write_text(data, encoding="utf-8")
            return load_schema(path)
        path = write_json(tmp_path / name / "t.json", data)
        return load_schema(path.parent if shape == "directory" else path)

    described, plain = loaded({key: "1-有效 2-作废"}, "described"), loaded({}, "plain")
    assert column_descriptions_for_table(described, TABLE) == {"status": "1-有效 2-作废"}
    assert column_descriptions_for_table(plain, TABLE) == {}
    assert dict(described) == dict(plain)
    assert column_details_for_table(described, TABLE) == column_details_for_table(plain, TABLE)


def test_a_fallback_gives_a_description_the_authority_lacks_and_overrides_none(tmp_path) -> None:
    first = write_json(tmp_path / "a.json", rich({"columnName": "a", "columnDesc": "authority"}, {"columnName": "b"}))
    second = write_json(tmp_path / "b.json", rich(
        {"columnName": "a", "columnDesc": "other"}, {"columnName": "b", "columnDesc": "filled"},
        {"columnName": "gone", "columnDesc": "not a column there"}))
    merged = load_schema_sources([first, second])
    assert column_descriptions_for_table(merged, TABLE) == {"a": "authority", "b": "filled"}


def test_the_description_survives_a_ddl_that_settles_the_columns(tmp_path) -> None:
    document = {**rich({"columnName": "a", "columnDesc": "words"}, {"columnName": "gone", "columnDesc": "stale"}),
                "ddl": f"CREATE TABLE {TABLE} (a STRING COMMENT 'x') PARTITIONED BY (dt STRING)"}
    schema = load_schema(write_json(tmp_path / "t.json", document))
    assert column_descriptions_for_table(schema, TABLE) == {"a": "words"}


# ------------------------------------------------------------------ the packet


def describe(corpus, table: str, **descriptions) -> None:
    """Give columns of the corpus's schema a long description, keyed by column."""
    path = corpus / "schema_info.json"
    data = read_json(path)
    for entry in data["tables"]:
        if entry["table_name"].endswith(table):
            for column in entry.get("schema") or entry.get("columns"):
                name = column.get("columnName") or column.get("name") or column.get("column_name")
                if name in descriptions:
                    column["columnDesc"] = descriptions[name]
    write_json(path, data)


def packed(tmp_path, name="p", *extra, **tables):
    corpus = copy_corpus(tmp_path / f"{name}-corpus")
    for table, descriptions in tables.items():
        describe(corpus, {"target": DEMO_TABLE, "source": SOURCE_TABLE}[table], **descriptions)
    lineage = parse_corpus(corpus, tmp_path / f"{name}-lineage")
    assert pack(corpus, lineage, tmp_path / name, *extra) == 0
    return tmp_path / name


def target_column(packet: dict, name: str) -> dict:
    return next(c for c in packet["target"]["columns"] if c["name"] == name)


def md(packets) -> str:
    return (packets / DEMO_TABLE / "packet.md").read_text(encoding="utf-8")


LONG = "性别代码：F 女、M 男，见 demo_dim.dim_code[code_type=GENDER]；问 13800001111 或 a@b.com"


def test_the_description_reaches_the_packet_masked_and_no_lineage_changes(tmp_path) -> None:
    plain, described = packed(tmp_path, "plain"), packed(tmp_path, "long", target={"gender_cd": LONG})
    packet = packet_of(described)
    column = target_column(packet, "gender_cd")
    assert column["description"] == "性别代码：F 女、M 男，见 demo_dim.dim_code[code_type=GENDER]；问 <phone> 或 <email>"
    assert column["description_refs"] == [{"ref": "demo_dim.dim_code[code_type=GENDER]", "status": "unknown"}]
    assert packet["packet_digest"] != packet_of(plain)["packet_digest"]
    assert "平台长说明" in md(described) and "性别代码：F 女、M 男" in md(described)
    assert "平台长说明" not in md(plain)

    def without_provenance(directory):
        found = {}
        for path in sorted(directory.rglob("*.json")):
            found[path.relative_to(directory).as_posix()] = path.read_text(encoding="utf-8")
        return {k: v for k, v in found.items() if "lineage" in k}

    first, second = (without_provenance(tmp_path / f"{n}-lineage") for n in ("plain", "long"))
    assert first and first == second


def test_a_description_that_says_no_more_than_the_comment_is_left_out(tmp_path) -> None:
    plain = packed(tmp_path, "plain")
    comment = target_column(packet_of(plain), "gender_cd")["comment"]
    same = packed(tmp_path, "same", target={"gender_cd": f" {comment} "})
    assert (same / DEMO_TABLE / "packet.json").read_bytes() == (plain / DEMO_TABLE / "packet.json").read_bytes()


def test_an_input_column_is_described_too(tmp_path) -> None:
    packets = packed(tmp_path, "src", source={"cust_no": "客户编号，关联 demo_dim.dim_party[party_id]"})
    entry = next(i for i in packet_of(packets)["inputs"] if i["table"] == SOURCE_TABLE)
    column = next(c for c in entry["columns"] if c["name"] == "cust_no")
    assert column["description"].startswith("客户编号") and column["description_refs"][0]["status"] == "unknown"
    assert "客户编号，关联 demo_dim.dim_party" in md(packets)


def test_the_profiles_description_fills_in_where_the_metadata_has_none(tmp_path) -> None:
    doc = profile()
    doc["platform"]["description"] = "一行一个客户，问 a@b.com"
    for column in doc["columns"]:
        if column["column"] in ("gender_cd", "verify_status"):
            column["description"] = f"profile says {column['column']}"
    write_json(tmp_path / "profiles" / "p.json", doc)
    packets = packed(tmp_path, "both", "--table-profiles", tmp_path / "profiles", target={"gender_cd": "metadata says"})
    packet = packet_of(packets)
    assert target_column(packet, "gender_cd")["description"] == "metadata says"
    assert target_column(packet, "verify_status")["description"] == "profile says verify_status"
    assert "a@b.com" not in json.dumps(packet, ensure_ascii=False)
    assert packet["target"]["description"] == "一行一个客户，问 <email>"


def test_a_code_the_description_spells_out_has_its_ground(tmp_path) -> None:
    def failures(packets) -> list[dict]:
        document = example(packets)
        column = next(c for c in document["columns"] if c["column"] == "gender_cd")
        column["code_values"] = [*(column.get("code_values") or []),
                                 {"value": "Q9", "meaning": "未说明", "sources": ["metadata"]}]
        entry = validate(tmp_path, packets, document)
        return [f for f in entry["failures"] if f["check"] == "code_values" and "Q9" in f["message"]]

    assert failures(packed(tmp_path, "plain"))
    assert not failures(packed(tmp_path, "long", target={"gender_cd": "性别：F 女，Q9 未说明"}))


def test_a_meaning_the_description_gives_is_no_open_question(tmp_path) -> None:
    packets = packed(tmp_path, "long", target={"gender_cd": "性别：F 女，Q9-未说明"})
    document = example(packets)
    column = next(c for c in document["columns"] if c["column"] == "gender_cd")
    column["code_values"] = [*(column.get("code_values") or []),
                             {"value": "Q9", "meaning": "待确认", "unconfirmed": True, "sources": ["metadata"]}]
    failures = validate(tmp_path, packets, document)["failures"]
    assert any(f["check"] == "documented_meaning" and "Q9" in f["message"] for f in failures)


@pytest.mark.parametrize("text, labels", [
    ("标志：0:未变更1:已变更", {"0": "未变更", "1": "已变更"}),
    ("结果：0:端内\\1:端外", {"0": "端内", "1": "端外"}),
    ("意向：1）RAO：同意甲2）BSAO：同意乙3）TO：超时", {"RAO": "同意甲", "BSAO": "同意乙", "TO": "超时"}),
    ("阶段（1-阶段1，2-阶段2）", {"1": "阶段1", "2": "阶段2"}),
    ("1-阶段1，2-阶段2", {"1": "阶段1", "2": "阶段2"}),
])
def test_the_number_of_the_next_item_is_no_part_of_a_meaning(text, labels) -> None:
    found = value_labels(text)
    assert {k: found[k] for k in labels} == labels
