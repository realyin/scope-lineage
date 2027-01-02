"""``semantic packet --table-profiles``: a platform's measurements of a table (``table-profile/1``)
reach the writer as packet section 7, and only their conclusions reach ``packet_digest``.

- packet.json carries ``profile``: the conclusions a document is written from (which key
  sets are unique, which columns hold a complete low-cardinality value list and, for a
  table without partitions, the values; NULL and '' together; the exporter's flags; the
  source values; the platform's filters on the table). Counts, dates and task numbers
  live in ``profile.json`` beside it and in packet.md, never in the digest.
- A partitioned table's value sets change with the partition: they are digested apart
  (``values_digest``) and bind only a document that judges the table a full snapshot
  (``refresh.time: snapshot``, ``confidence: high``), through its ``profile_values_digest``.
- Without the option, or for a table no profile names, nothing changes.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from .table_semantics_demo import (
    CORPUS,
    DEMO_TABLE,
    SOURCE_TABLE,
    example,
    pack,
    packet_of,
    parse_corpus,
    read_json,
    run,
    write_json,
)


def profile(table=DEMO_TABLE, *, partitions=("dt",), **over) -> dict:
    doc = {
        "doc_format": "table-profile/1",
        "table": table,
        "source": {"exporter": "x", "exporter_version": "1", "generated_at": None,
                   "file": "x.json", "sha256": "0" * 64},
        "platform": {"table_alias": None, "lifecycle": None, "data_level": None, "sensitive_level": None,
                     "partition_columns": list(partitions), "write_mode": "insert_overwrite", "ddl": None},
        "probe": {"status": "ok", "mode": "full", "rows": 100, "data_date": "20260101",
                  "partitions": {"dt": "20260101"} if partitions else {}, "not_collected": []},
        "grain_tests": [{"columns": ["customer_id"], "duplicate_groups": 0, "duplicate_rows": 0,
                         "keys_have_null_or_empty": False}],
        "source_coverage": [{"column": "src", "value": "a", "rows": 60}, {"column": "src", "value": "b", "rows": 40}],
        "columns": [
            {"column": "customer_id", "type": "string", "null_rows": 0, "empty_rows": 0, "distinct": 100,
             "distinct_exact": True, "flags": []},
            {"column": "gender_cd", "type": "string", "null_rows": 2, "empty_rows": 3, "distinct": 3,
             "distinct_exact": True, "flags": [],
             "values": {"complete": True, "items": [{"value": "F", "count": 50}, {"value": "M", "count": 45}]}},
            {"column": "verify_status", "type": "string", "null_rows": 0, "empty_rows": 0, "distinct": 2,
             "distinct_exact": True, "flags": ["constant"],
             "values": {"complete": True, "items": [{"value": "1", "count": 99}, {"value": "2", "count": 1}]}},
            {"column": "register_time", "type": "string", "null_rows": 0, "empty_rows": 0,
             "dates": {"min": "1970-01-01", "max": "2026-01-01", "sentinel_present": True, "future_rows": 0,
                       "format_invalid_rows": 0, "mixed_format": False}},
        ],
        "usage": {"consumer_tasks": 7, "projects": [{"name": "p", "tasks": 7}],
                  "joins": [{"target": "demo_dwd.other", "pairs": [["customer_id", "cust_no"]], "join_type": "LEFT OUTER",
                             "self_join": False, "task_ids": [1, 2], "unresolved_task_ids": []}],
                  "filters": [{"condition": "`verify_status` = '1'", "tasks": 3}],
                  "dedup_before_join_tasks": 1, "filters_unattributed": 4,
                  "downstream_tables": [{"table": "demo_ads.x", "tasks": 2}]},
        "dropped": [],
    }
    doc.update(over)
    return doc


@pytest.fixture(scope="module")
def lineage(tmp_path_factory) -> Path:
    return parse_corpus(CORPUS, tmp_path_factory.mktemp("lineage") / "lineage")


def packed(tmp_path: Path, lineage: Path, *profiles: dict, name="packets") -> Path:
    directory = tmp_path / f"{name}-profiles"
    for item in profiles:
        write_json(directory / f"{item['table']}.json", item)
    out = tmp_path / name
    assert pack(CORPUS, lineage, out, "--table-profiles", directory) == 0
    return out


def test_without_the_option_and_without_a_profile_nothing_changes(tmp_path, lineage) -> None:
    plain = tmp_path / "plain"
    assert pack(CORPUS, lineage, plain) == 0
    other = packed(tmp_path, lineage, profile("demo_x.not_in_corpus"))
    for table in sorted(p.name for p in plain.iterdir()):
        for name in ("packet.json", "packet.md"):
            assert (other / table / name).read_bytes() == (plain / table / name).read_bytes()
        assert not (other / table / "profile.json").exists()


def test_the_packet_carries_conclusions_and_the_side_file_the_measurements(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    conclusions = packet_of(packets)["profile"]
    assert conclusions["partitioned"] is True and conclusions["status"] == "ok"
    assert conclusions["keys"] == [{"columns": ["customer_id"], "unique": True, "keys_have_null_or_empty": False}]
    assert conclusions["columns"]["gender_cd"] == {"complete_values": True, "null_and_empty": True}
    assert conclusions["columns"]["verify_status"] == {"complete_values": True, "flags": ["constant"]}
    assert conclusions["columns"]["register_time"] == {"date_issues": ["sentinel"]}
    assert conclusions["sources"] == {"src": ["a", "b"]}
    assert conclusions["filters"] == ["`verify_status` = '1'"] and conclusions["dedup_before_join"] is True
    side = read_json(packets / DEMO_TABLE / "profile.json")
    assert side["profile"]["probe"]["rows"] == 100 and side["values_digest"]
    md = (packets / DEMO_TABLE / "packet.md").read_text(encoding="utf-8")
    assert "## 7. 数据实测" in md and "dt=20260101" in md and "全平台 7 个任务" in md
    assert side["values_digest"] in md


def test_counts_dates_and_task_numbers_do_not_change_the_digest(tmp_path, lineage) -> None:
    first = packet_of(packed(tmp_path, lineage, profile(), name="a"))["packet_digest"]
    moved = profile()
    moved["probe"].update(rows=5, data_date="20260202", partitions={"dt": "20260202"})
    moved["columns"][1]["values"]["items"][0]["count"] = 1
    moved["usage"]["filters"][0]["tasks"] = 30
    moved["usage"]["consumer_tasks"] = 70
    moved["source_coverage"][0]["rows"] = 1
    assert packet_of(packed(tmp_path, lineage, moved, name="b"))["packet_digest"] == first


@pytest.mark.parametrize("change", [
    lambda p: p["grain_tests"][0].update(duplicate_groups=3),
    lambda p: p["source_coverage"].append({"column": "src", "value": "c", "rows": 1}),
    lambda p: p["usage"]["filters"].append({"condition": "`dt` = '<date>'", "tasks": 1}),
    lambda p: p["columns"][0].update(flags=["all_null"]),
])
def test_a_changed_conclusion_changes_the_digest(tmp_path, lineage, change) -> None:
    first = packet_of(packed(tmp_path, lineage, profile(), name="a"))["packet_digest"]
    changed = profile()
    change(changed)
    assert packet_of(packed(tmp_path, lineage, changed, name="b"))["packet_digest"] != first


def test_a_partitioned_tables_values_move_its_values_digest_only(tmp_path, lineage) -> None:
    a = packed(tmp_path, lineage, profile(), name="a")
    changed = profile()
    changed["columns"][1]["values"]["items"].append({"value": "U", "count": 1})
    b = packed(tmp_path, lineage, changed, name="b")
    assert packet_of(a)["packet_digest"] == packet_of(b)["packet_digest"]
    assert read_json(a / DEMO_TABLE / "profile.json")["values_digest"] != \
        read_json(b / DEMO_TABLE / "profile.json")["values_digest"]


def test_an_unpartitioned_tables_values_are_conclusions(tmp_path, lineage) -> None:
    a = packed(tmp_path, lineage, profile(partitions=()), name="a")
    assert packet_of(a)["profile"]["columns"]["gender_cd"]["values"] == ["F", "M"]
    assert read_json(a / DEMO_TABLE / "profile.json")["values_digest"] is None
    changed = profile(partitions=())
    changed["columns"][1]["values"]["items"].append({"value": "U", "count": 1})
    b = packed(tmp_path, lineage, changed, name="b")
    assert packet_of(a)["packet_digest"] != packet_of(b)["packet_digest"]


def test_an_empty_probe_concludes_nothing_but_its_status(tmp_path, lineage) -> None:
    empty = profile(grain_tests=[], source_coverage=[])
    empty["probe"]["status"] = "empty"
    empty["columns"] = [{"column": c["column"], "type": "string"} for c in empty["columns"]]
    conclusions = packet_of(packed(tmp_path, lineage, empty))["profile"]
    assert conclusions["status"] == "empty" and conclusions["keys"] == [] and conclusions["columns"] == {}


def test_a_profile_off_its_format_stops_the_packet(tmp_path, lineage, capsys) -> None:
    directory = tmp_path / "bad"
    write_json(directory / "x.json", {"doc_format": "table-profile/1", "table": DEMO_TABLE})
    assert pack(CORPUS, lineage, tmp_path / "out", "--table-profiles", directory) == 2
    assert "x.json" in capsys.readouterr().err


def test_a_source_table_gets_section_seven_too(tmp_path, lineage) -> None:
    packets = tmp_path / "src"
    directory = tmp_path / "src-profiles"
    write_json(directory / "p.json", profile(SOURCE_TABLE, columns=[], grain_tests=[]))
    assert pack(CORPUS, lineage, packets, "--only", SOURCE_TABLE, "--table-profiles", directory) == 0
    assert "## 7. 数据实测" in (packets / SOURCE_TABLE / "packet.md").read_text(encoding="utf-8")
    assert packet_of(packets, SOURCE_TABLE)["profile"]["status"] == "ok"


# ------------------------------------------------------------------ facts and candidates


def richer(partitions=("dt",)) -> dict:
    """The profile with what an exporter counted besides, and what it guessed."""
    doc = profile(partitions=partitions)
    doc["columns"][1]["candidates"] = {"meanings": {
        "values": {"F": "女", "M": "男"}, "source": "exporter_llm", "model": "m",
        "confidence": "medium", "evidence": "性别代码"}}
    numeric = {"type": "decimal(18,2)", "null_rows": 0, "empty_rows": 0, "distinct_exact": True, "flags": []}
    doc["columns"] += [
        {"column": "credit_amt", **numeric, "distinct": 90, "min": "0.00", "max": "20000000.00",
         "distribution": {"p25": 0.0, "p50": 12345678.5, "p95": 0.00123, "mean": 10.0},
         "top_values": [{"value": "0.00", "count": 7}]},
        {"column": "fee_amt", **numeric, "null_rows": 3, "distinct": 1, "min": "0.00", "max": "0.00",
         "distribution": {"p25": 0.0, "p50": 0.0, "p95": 0.0, "mean": 0.0},
         "top_values": [{"value": "0.00", "count": 97}]},
    ]
    doc["join_checks"] = {
        "verified": [{"target": "demo_dwd.other", "pairs": [["customer_id", "cust_no"]], "cardinality": "many_to_one",
                      "own_unique": False, "target_unique": True, "own_null_keys": 2, "target_null_keys": 0,
                      "own_partition": "20260101", "target_partition": "20260102", "target_whole_table": False,
                      "checked_at": "2026-01-03"}],
        "not_verified": [{"target": "demo_dwd.third", "pairs": [["customer_id", "id"]], "status": "failed",
                          "reason": "query_error"},
                         {"target": DEMO_TABLE, "pairs": [["customer_id", "parent_id"]], "status": "skipped",
                          "reason": "self_join"}],
    }
    return doc


def page(packets: Path) -> str:
    return (packets / DEMO_TABLE / "packet.md").read_text(encoding="utf-8").split("## 7. 数据实测", 1)[1]


def test_the_richer_profile_is_valid_and_leaves_the_digest_alone(tmp_path, lineage) -> None:
    from scope_lineage.semantics.schema import TABLE_PROFILE_FORMAT, schema_errors

    assert schema_errors(richer(), TABLE_PROFILE_FORMAT) == []
    plain = richer()
    plain.pop("join_checks")
    for column in plain["columns"]:
        for extra in ("candidates", "distribution", "top_values"):
            column.pop(extra, None)
    digests = [packet_of(packed(tmp_path, lineage, doc, name=name))["packet_digest"]
               for name, doc in (("rich", richer()), ("plain", plain))]
    assert digests[0] == digests[1]


def test_section_seven_keeps_what_was_counted_apart_from_what_was_guessed(tmp_path, lineage) -> None:
    text = page(packed(tmp_path, lineage, richer()))
    assert "标「候选」的是导出方按列名、注释猜的，不是事实" in text
    assert "候选含义（导出方推断，不是事实；置信度 medium，依据：性别代码）：`F`=女、`M`=男" in text
    assert "候选" not in page(packed(tmp_path, lineage, profile(), name="plain"))


@pytest.mark.parametrize("values, distinct, said", [
    ({"complete": False, "items": []}, 3, "（有 3 个不同取值，导出没有给出内容，不能当作没有值）"),
    ({"complete": False, "items": []}, None, "（导出没有给出取值内容，不能当作没有值）"),
    ({"complete": True, "items": []}, 0, "（没有非空值）"),
])
def test_values_the_export_did_not_give_are_not_called_empty(tmp_path, lineage, values, distinct, said) -> None:
    """An empty list on a cut read is a reading that was lost, not an empty column."""
    doc = profile()
    column = next(c for c in doc["columns"] if c["column"] == "gender_cd")
    column.update(values=values, distinct=distinct)
    (line,) = [x for x in page(packed(tmp_path, lineage, doc)).splitlines()
               if x.startswith("- `gender_cd`（") and "）：" in x]
    assert line.endswith("）：" + said)


def test_section_seven_shows_the_spread_and_the_frequent_values_of_a_measure(tmp_path, lineage) -> None:
    line = next(x for x in page(packed(tmp_path, lineage, richer())).splitlines() if x.startswith("- `credit_amt`"))
    assert "四分之一分位 0、中位数 12345678.5、95% 分位 0.00123、均值 10" in line
    assert "出现最多的值（不是全部取值）`0.00` 7 行" in line


@pytest.mark.parametrize("counted, said", [
    ({"distinct": 24, "distinct_exact": False}, "最晚 2026-01-01；约 24 个不同取值；有哨兵日期"),
    ({"distinct": 24}, "最晚 2026-01-01；约 24 个不同取值；有哨兵日期"),
    ({"distinct": 24, "distinct_exact": True}, "最晚 2026-01-01；24 个不同取值；有哨兵日期"),
    ({"distinct": 0, "distinct_exact": True}, "最晚 2026-01-01；有哨兵日期"),
    ({"distinct": None}, "最晚 2026-01-01；有哨兵日期"),
])
def test_a_date_column_says_how_many_values_it_holds(tmp_path, lineage, counted, said) -> None:
    doc = profile()
    dated = next(c for c in doc["columns"] if c.get("dates"))
    for key in ("distinct", "distinct_exact"):
        dated.pop(key, None)
    before = packed(tmp_path, lineage, doc, name="before")
    dated.update(counted)
    after = packed(tmp_path, lineage, doc, name="after")
    assert said in page(after)
    digests = [json.loads((d / DEMO_TABLE / "packet.json").read_text())["packet_digest"] for d in (before, after)]
    assert digests[0] == digests[1]


def test_a_measure_that_is_all_zero_says_so_of_the_partition_and_concludes_nothing(tmp_path, lineage) -> None:
    line = next(x for x in page(packed(tmp_path, lineage, richer())).splitlines() if x.startswith("- `fee_amt`"))
    assert "该分区内全为 0（另有 NULL 3 行）" in line and "不说明业务上没有发生" in line
    assert "分位" not in line and "出现最多" not in line
    whole = page(packed(tmp_path, lineage, richer(partitions=()), name="whole"))
    line = next(x for x in whole.splitlines() if x.startswith("- `fee_amt`"))
    assert "全为 0" in line and "分区" not in line


def test_section_seven_tells_a_counted_join_with_its_partitions(tmp_path, lineage) -> None:
    text = page(packed(tmp_path, lineage, richer()))
    line = next(x for x in text.splitlines() if x.startswith("- 关联基数实测"))
    assert "本表（分区 20260101）对 `demo_dwd.other`（分区 20260102）是多对一" in line
    assert "NULL 2 行" in line and "不是全表结论" in line
    failed = [x for x in text.splitlines() if x.startswith("- 关联基数没测成")]
    assert len(failed) == 1 and "demo_dwd.third" in failed[0] and "query_error" in failed[0]  # no self join


# ------------------------------------------------------------------ validate


def validate(tmp_path: Path, packets: Path, document: dict) -> dict:
    from scope_lineage.semantics.validate import check_file
    from scope_lineage.cli_semantic import _read_packet

    return check_file(document, _read_packet(packets, DEMO_TABLE), "doc.json")


def snapshot(document: dict) -> dict:
    document["summary"]["refresh"].update(time="snapshot", confidence="high")
    return document


def digest_failures(entry: dict) -> list[dict]:
    return [f for f in entry["failures"] if f["check"] == "digest"]


def test_a_snapshot_document_without_the_values_digest_is_stale(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    (failure,) = digest_failures(validate(tmp_path, packets, snapshot(example(packets))))
    assert failure["reason_code"] == "stale" and "profile_values_digest" in failure["message"]


def test_a_snapshot_document_with_the_values_digest_is_current(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    document = snapshot(example(packets))
    document["profile_values_digest"] = read_json(packets / DEMO_TABLE / "profile.json")["values_digest"]
    assert digest_failures(validate(tmp_path, packets, document)) == []


def test_a_document_that_is_no_snapshot_is_not_bound_by_the_values(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    document = example(packets)
    document["summary"]["refresh"].update(time="incremental")
    assert digest_failures(validate(tmp_path, packets, document)) == []


def profile_warnings(entry: dict) -> list[str]:
    return [f["at"] for f in entry["failures"] if f["check"] == "profile"]


def test_section_seven_warns_where_the_document_and_the_measurement_disagree(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile(partitions=()))
    document = example(packets)
    columns = {c["column"]: c for c in document["columns"]}
    gender = columns["gender_cd"]["code_values"]          # F, M, U: U is not measured
    gender[1]["observed"] = "none"                        # M is measured: the mark is wrong
    columns["verify_status"]["code_values"] = [cv for cv in columns["verify_status"]["code_values"]
                                               if cv["value"] == "1"]  # 2 measured, not written
    document["summary"]["row"]["unique"] = "no"           # customer_id measured unique, no partitions
    at = profile_warnings(validate(tmp_path, packets, document))
    gi = [c["column"] for c in document["columns"]].index("gender_cd")
    vi = [c["column"] for c in document["columns"]].index("verify_status")
    assert f"columns[{gi}].code_values[2]" in at           # U: written, not measured, not marked
    assert f"columns[{gi}].code_values[1]" in at           # M: marked unseen, yet measured
    assert f"columns[{vi}].code_values" in at              # 2: measured, not written
    assert "summary.row.unique" in at
    entry = validate(tmp_path, packets, document)
    assert all(f["status"] == "warn" for f in entry["failures"] if f["check"] == "profile")


def test_a_marked_value_quiets_its_warning_and_none_needs_a_whole_table(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())          # partitioned
    document = example(packets)
    document["summary"]["refresh"]["time"] = "incremental"  # not judged a snapshot
    gender = next(c for c in document["columns"] if c["column"] == "gender_cd")
    gender["code_values"][2]["observed"] = "none_in_partition"
    gi = document["columns"].index(gender)
    assert f"columns[{gi}].code_values[2]" not in profile_warnings(validate(tmp_path, packets, document))
    gender["code_values"][2]["observed"] = "none"           # partitioned, not judged a snapshot
    assert f"columns[{gi}].code_values[2]" in profile_warnings(validate(tmp_path, packets, document))


def test_a_unit_the_evidence_disputes_or_contradicts_warns(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    path = packets / DEMO_TABLE / "profile.json"
    side = read_json(path)
    document = example(packets)
    first, second, third = document["columns"][:3]
    side["unit_evidence"] = [
        {"column": first["column"], "status": "conflict", "unit": None, "confidence": None, "evidence": []},
        {"column": second["column"], "status": "suggested", "unit": "元", "confidence": "medium", "evidence": []},
        {"column": third["column"], "status": "candidate", "unit": "元", "confidence": "low", "evidence": []},
    ]
    write_json(path, side)
    first["unit"], second["unit"], third["unit"] = "元", "万元", "万元"
    at = profile_warnings(validate(tmp_path, packets, document))
    assert "columns[0].unit" in at and "columns[1].unit" in at and "columns[2].unit" not in at
    first["sources"], second["unit"] = ["confirmed"], "元"
    at = profile_warnings(validate(tmp_path, packets, document))
    assert "columns[0].unit" not in at and "columns[1].unit" not in at


def test_unique_yes_against_a_measured_duplicate_warns(tmp_path, lineage) -> None:
    dup = profile()
    dup["grain_tests"][0]["duplicate_groups"] = 4
    packets = packed(tmp_path, lineage, dup)
    assert "summary.row.unique" in profile_warnings(validate(tmp_path, packets, example(packets)))


def test_a_document_that_agrees_with_the_measurement_gets_one_pass(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile(partitions=()))
    document = example(packets)
    for column in document["columns"]:
        column.pop("code_values", None)
        column["category"] = "descriptive" if column["column"] == "customer_name" else "technical"
    document["summary"]["row"]["unique"] = "yes"
    entry = validate(tmp_path, packets, document)
    assert profile_warnings(entry) == []
    assert entry["checks"]["profile"]["pass"] == 1
    assert "profile" not in [item["check"] for item in entry["not_reported"]]


def test_without_a_profile_the_check_does_not_run(tmp_path, lineage) -> None:
    packets = tmp_path / "plain"
    assert pack(CORPUS, lineage, packets) == 0
    assert profile_warnings(validate(tmp_path, packets, example(packets))) == []


def test_the_new_source_tags_and_marks_are_valid(tmp_path, lineage) -> None:
    from scope_lineage.semantics.schema import DOC_FORMAT, schema_errors

    document = copy.deepcopy(example())
    document["summary"]["row"]["sources"] = ["profile", "platform_sql"]
    code = document["columns"][2]["code_values"][0]
    code.update(sources=["dictionary", "dimension"], observed="none_in_partition")
    document["profile_values_digest"] = "0" * 16
    assert schema_errors(document, DOC_FORMAT) == []
    code["observed"] = "maybe"
    assert schema_errors(document, DOC_FORMAT)


def test_status_flags_a_snapshot_document_off_the_values_digest(tmp_path, lineage) -> None:
    packets = packed(tmp_path, lineage, profile())
    docs = tmp_path / "docs"
    write_json(docs / f"{DEMO_TABLE}.json", snapshot(example(packets)))
    out = tmp_path / "status.json"
    run("semantic", "status", tmp_path, "--packets", packets, "--docs", docs, "--json", out)
    entry = next(e for e in read_json(out)["tables"] if e["table"] == DEMO_TABLE)
    assert "packet_stale" in entry["flags"]
    json.dumps(entry)
