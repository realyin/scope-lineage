"""``semantic validate``: a table-semantics document held against its packet.

The example document is clean against the demo packet; each failing fixture is that
example (or its packet) with exactly one thing changed, and the test names the one
cross check that must catch it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.semantics import CHECKS, render_semantic_pages, validate_document

from .table_semantics_demo import (
    DEMO_TABLE,
    demo_packets,
    example,
    packet_of,
    run,
    write_json,
)


@pytest.fixture(scope="module")
def packets(tmp_path_factory) -> Path:
    return demo_packets(tmp_path_factory.mktemp("demo"))


@pytest.fixture(scope="module")
def packet(packets: Path) -> dict:
    return packet_of(packets)


@pytest.fixture
def document(packets: Path) -> dict:
    return example(packets)


def _problems(report: dict, check: str, status: str = "fail") -> list[dict]:
    return [f for f in report["failures"] if f["check"] == check and f["status"] == status]


def _column(document: dict, name: str) -> dict:
    return next(column for column in document["columns"] if column["column"] == name)


def test_the_example_passes_every_check(document: dict, packet: dict) -> None:
    report = validate_document(document, packet)
    assert report["failures"] == []
    assert report["pass_rate"] == 1.0
    # The demo table has no join, no CASE and no header lifecycle: checks 10-13 find
    # nothing to look at there and have their own fixtures (test_semantic_validate_meaning).
    assert set(CHECKS[:9]) <= set(report["checks"]) <= set(CHECKS)
    assert all(counts["pass"] for counts in report["checks"].values())


# 1 ------------------------------------------------------------------- coverage


def test_a_missing_column_fails_coverage(document: dict, packet: dict) -> None:
    del document["columns"][1]
    (problem,) = _problems(validate_document(document, packet), "coverage")
    assert "verified_customer_no" in problem["message"]


def test_columns_out_of_table_order_fail_coverage(document: dict, packet: dict) -> None:
    columns = document["columns"]
    columns[0], columns[1] = columns[1], columns[0]
    problems = _problems(validate_document(document, packet), "coverage")
    assert {p["at"] for p in problems} == {"columns[0]", "columns[1]"}


def test_an_extra_column_fails_coverage(document: dict, packet: dict) -> None:
    document["columns"].append({**copy.deepcopy(document["columns"][0]), "column": "ghost"})
    (problem,) = _problems(validate_document(document, packet), "coverage")
    assert "ghost" in problem["message"]


# 2 ------------------------------------------------------------------- source columns


def test_a_source_column_outside_the_lineage_fails(document: dict, packet: dict) -> None:
    _column(document, "customer_id")["source_columns"] = ["demo_ods.ods_other_df.cust_no"]
    (problem,) = _problems(validate_document(document, packet), "source_columns")
    assert problem["at"] == "columns[0].source_columns[0]"


def test_a_source_column_only_in_input_metadata_warns(document: dict, packet: dict) -> None:
    _column(document, "customer_id")["source_columns"].append(
        "demo_ods.ods_core_customer_df.update_ts"
    )
    report = validate_document(document, packet)
    assert _problems(report, "source_columns") == []
    (warning,) = _problems(report, "source_columns", "warn")
    assert "update_ts" in warning["message"]


def _with_lookup_key(packet: dict, column: str, key: str) -> dict:
    """``packet`` with ``key`` among the lookup keys of ``column``'s producers: the physical
    join key choosing which row of a constant row set (an inline dictionary) is read."""
    keyed = copy.deepcopy(packet)
    for entry in keyed["lineage"]["columns"]:
        if entry["column"] == column:
            for producer in entry["producers"]:
                producer["lookup_keys"] = [key]
    return keyed


def test_a_source_column_that_is_the_columns_lookup_key_passes(document: dict, packet: dict) -> None:
    """A value read off an inline dictionary has no physical source; the key deciding which
    row is read is the physical column a writer can name, and it is in the lineage."""
    key = "demo_ods.ods_core_customer_df.update_ts"
    _column(document, "customer_id")["source_columns"].append(key.upper())
    report = validate_document(document, _with_lookup_key(packet, "customer_id", key))

    assert _problems(report, "source_columns") == []
    assert _problems(report, "source_columns", "warn") == []


def test_another_columns_lookup_key_still_warns(document: dict, packet: dict) -> None:
    key = "demo_ods.ods_core_customer_df.update_ts"
    _column(document, "customer_id")["source_columns"].append(key)
    report = validate_document(document, _with_lookup_key(packet, "verified_customer_no", key))

    (warning,) = _problems(report, "source_columns", "warn")
    assert "update_ts" in warning["message"]


def _upper_case_inputs(packet: dict) -> dict:
    """``packet`` with its input metadata spelt the way an upper-case schema export has it."""
    shouted = copy.deepcopy(packet)
    for item in shouted["inputs"]:
        item["table"] = item["table"].upper()
        for column in item["columns"]:
            column["name"] = column["name"].upper()
    return shouted


def test_a_source_column_only_in_upper_case_input_metadata_warns(
    document: dict, packet: dict
) -> None:
    _column(document, "customer_id")["source_columns"].append(
        "demo_ods.ods_core_customer_df.update_ts"
    )
    report = validate_document(document, _upper_case_inputs(packet))
    assert _problems(report, "source_columns") == []
    (warning,) = _problems(report, "source_columns", "warn")
    assert "update_ts" in warning["message"]


def test_an_upper_case_lineage_source_matches_its_reference(document: dict, packet: dict) -> None:
    shouted = copy.deepcopy(packet)
    for entry in shouted["lineage"]["columns"]:
        for producer in entry["producers"]:
            producer["sources"] = [source.upper() for source in producer["sources"]]
    report = validate_document(document, shouted)
    assert _problems(report, "source_columns") == []
    assert _problems(report, "source_columns", "warn") == []


# 3 ------------------------------------------------------------------- code values


def test_a_code_value_neither_comment_nor_sql_mentions_fails(document: dict, packet: dict) -> None:
    _column(document, "gender_cd")["code_values"].append(
        {"value": "X", "meaning": "其他", "sources": ["inferred"]}
    )
    (problem,) = _problems(validate_document(document, packet), "code_values")
    assert "X" in problem["message"]


def test_an_unconfirmed_code_value_is_not_held_to_the_text(document: dict, packet: dict) -> None:
    _column(document, "gender_cd")["code_values"].append(
        {"value": "X", "meaning": "其他", "sources": ["inferred"], "unconfirmed": True}
    )
    assert _problems(validate_document(document, packet), "code_values") == []


def _code_value_case(packet: dict, comment: str, sql: str, header: str = "") -> dict:
    """The packet with verify_flag's comment, every task's SQL and header replaced."""
    packet = copy.deepcopy(packet)
    for column in packet["inputs"][0]["columns"]:
        if column["name"] == "verify_flag":
            column["comment"] = comment
    for task in packet["tasks"]:
        task["sql"], task["header_comments"] = sql, [header] if header else []
    return packet


def _code_value_problems(document: dict, packet: dict, value: str) -> list[dict]:
    index = next(i for i, c in enumerate(document["columns"]) if c["column"] == "verify_status")
    codes = document["columns"][index]["code_values"]
    codes.append({"value": value, "meaning": "回访", "sources": ["comment"]})
    at = f"columns[{index}].code_values[{len(codes) - 1}]"
    return [p for p in _problems(validate_document(document, packet), "code_values") if p["at"] == at]


@pytest.mark.parametrize("comment, header", [
    ("类型 1普通2VIP回访3退订", ""),
    ("类型", "-- 类型 1普通2VIP回访3退订"),
])
def test_a_number_code_followed_by_letters_in_a_comment_is_found(
    document: dict, packet: dict, comment: str, header: str
) -> None:
    case = _code_value_case(packet, comment, "SELECT verify_flag FROM t", header)
    assert _code_value_problems(document, case, "2") == []


@pytest.mark.parametrize("value, comment", [
    ("W", "状态__W_处理中__S_回访"), ("S", "状态__W_处理中__S_回访"), ("W", "W_处理中_S_回访")])
def test_a_code_set_off_by_underscores_in_a_comment_is_found(
    document: dict, packet: dict, value: str, comment: str
) -> None:
    case = _code_value_case(packet, comment, "SELECT verify_flag FROM t")
    assert _code_value_problems(document, case, value) == []


@pytest.mark.parametrize("value, description, found", [
    ("S", "还款类型（C 客户还款 S 回访）", True),
    ("S", "S=回访，C=客户还款", True),
    ("S", "S（ 回访 ）", True),
    ("S", "本表存 S 级数据，含回访", False),  # the code and the meaning, not the pair
    ("S", "VIPS 回访", False),
    ("1", "1. 回访；2. 客户还款", False),  # a numbered list, not a code
])
def test_a_code_the_tables_own_description_spells_with_its_meaning_is_found(
    document: dict, packet: dict, value: str, description: str, found: bool
) -> None:
    """The description is about the whole table, so a letter alone in it grounds nothing."""
    case = _code_value_case(packet, "类型", "SELECT verify_flag FROM t")
    case["target"]["description"] = description
    assert (_code_value_problems(document, case, value) == []) is found


@pytest.mark.parametrize("value, comment", [
    ("2", "编号 12 与 2026"), ("A", "类型 ABC"), ("A", "字段 flag_A_说明"), ("A", "类型 A_TYPE")])
def test_a_code_inside_a_longer_number_or_word_is_still_not_found(
    document: dict, packet: dict, value: str, comment: str
) -> None:
    case = _code_value_case(packet, comment, "SELECT verify_flag FROM t")
    (problem,) = _code_value_problems(document, case, value)
    assert repr(value) in problem["message"]


def test_the_sql_keeps_the_strict_boundary_for_a_number_code(
    document: dict, packet: dict
) -> None:
    case = _code_value_case(packet, "类型", "SELECT * FROM t WHERE k = '2fe0a1'")
    assert len(_code_value_problems(document, case, "2")) == 1


# 4 ------------------------------------------------------------------- grain


def test_a_grain_column_the_table_does_not_have_fails(document: dict, packet: dict) -> None:
    document["summary"]["row"]["grain_columns"] = ["customer_no"]
    (problem,) = _problems(validate_document(document, packet), "grain")
    assert "customer_no" in problem["message"]


def test_a_proven_grain_without_a_proven_key_fails(document: dict, packet: dict) -> None:
    unproven = copy.deepcopy(packet)
    for key in unproven["lineage"]["keys"]:
        key.update(key_confidence="candidate", proven=False)
    (problem,) = _problems(validate_document(document, unproven), "grain")
    assert problem["at"] == "summary.row.grain_source"


def test_a_proven_grain_on_other_columns_than_the_proof_warns(document: dict, packet: dict) -> None:
    document["summary"]["row"]["grain_columns"] = ["customer_id", "gender_cd"]
    report = validate_document(document, packet)
    assert _problems(report, "grain") == []
    assert _problems(report, "grain", "warn")


# 5 ------------------------------------------------------------------- rules


def test_a_non_partition_filter_no_rule_cites_fails(document: dict, packet: dict) -> None:
    document["rules"] = [rule for rule in document["rules"] if rule["id"] != "r3"]
    for scope in document["summary"]["scope"]:
        scope["rule_refs"] = [ref for ref in scope.get("rule_refs", []) if ref != "r3"]
    (problem,) = _problems(validate_document(document, packet), "rules")
    assert "rn = 1" in problem["message"]


def test_rule_sql_that_is_not_in_the_task_sql_fails(document: dict, packet: dict) -> None:
    document["rules"][0]["sql"] = "WHERE dt >= '${bizdate}'"
    problems = _problems(validate_document(document, packet), "rules")
    assert [p["at"] for p in problems] == ["rules[0].sql"]


def test_a_scope_citing_an_unknown_rule_fails(document: dict, packet: dict) -> None:
    document["summary"]["scope"][0]["rule_refs"] = ["r9"]
    (problem,) = _problems(validate_document(document, packet), "rules")
    assert problem["at"] == "summary.scope[0].rule_refs[0]"


# 6 ------------------------------------------------------------------- neighbours


def test_an_upstream_table_the_lineage_never_reads_fails(document: dict, packet: dict) -> None:
    document["summary"]["upstream"][0]["table"] = "demo_ods.ods_app_account_df"
    (problem,) = _problems(validate_document(document, packet), "neighbours")
    assert problem["at"] == "summary.upstream[0].table"


def test_a_downstream_task_nobody_declared_fails(document: dict, packet: dict) -> None:
    document["summary"]["downstream"].append({"task": "ads_unknown_daily"})
    (problem,) = _problems(validate_document(document, packet), "neighbours")
    assert "ads_unknown_daily" in problem["message"]


def test_a_downstream_table_that_task_does_not_write_fails(document: dict, packet: dict) -> None:
    document["summary"]["downstream"][0]["table"] = "demo_dws.dws_lending_loan_summary_1d"
    (problem,) = _problems(validate_document(document, packet), "neighbours")
    assert problem["at"] == "summary.downstream[0].table"


# 7 ------------------------------------------------------------------- sources


def test_an_item_with_no_source_fails(document: dict, packet: dict) -> None:
    document["columns"][2]["sources"] = []
    document["rules"][1]["sources"] = []
    problems = _problems(validate_document(document, packet), "sources")
    assert [p["at"] for p in problems] == ["columns[2].sources", "rules[1].sources"]


def _questions(count: int) -> list[dict]:
    return [{"id": f"q{index}", "text": "?", "status": "open"} for index in range(1, count + 1)]


def test_more_than_eight_questions_fail(document: dict, packet: dict) -> None:
    document["summary"]["questions"] = _questions(9)
    (problem,) = _problems(validate_document(document, packet), "sources")
    assert problem["at"] == "summary.questions"
    assert "最多 8 个，现在 9 个" in problem["message"]


@pytest.mark.parametrize("count", [5, 6, 8])
def test_up_to_eight_questions_pass(document: dict, packet: dict, count: int) -> None:
    document["summary"]["questions"] = _questions(count)
    assert _problems(validate_document(document, packet), "sources") == []


# 8 ------------------------------------------------------------------- digest


def test_a_document_written_against_another_packet_is_stale(document: dict, packet: dict) -> None:
    document["packet_digest"] = "0000000000000000"
    (problem,) = _problems(validate_document(document, packet), "digest")
    assert "stale" in problem["message"]


def test_a_stale_document_is_told_to_be_rewritten_whole(document: dict, packet: dict) -> None:
    """Copying the new digest in is no fix: the message offers a rewrite and nothing else."""
    document["packet_digest"] = "0000000000000000"
    (problem,) = _problems(validate_document(document, packet), "digest")
    assert "整份重写" in problem["message"]
    assert ".prior.md" in problem["message"] and ".prior.json" in problem["message"]
    assert "核对后更新" not in problem["message"]


# 9 ------------------------------------------------------------------- time


def test_incremental_over_full_snapshots_with_no_date_filter_fails(
    document: dict, packet: dict
) -> None:
    document["summary"]["refresh"]["time"] = "incremental"
    (problem,) = _problems(validate_document(document, packet), "time")
    assert problem["at"] == "summary.refresh.time"
    assert "demo_ods.ods_core_customer_df" in problem["message"]


def test_incremental_is_accepted_when_an_input_is_read_incrementally(
    document: dict, packets: Path
) -> None:
    loan = packet_of(packets, "demo_dwd.dwd_lending_loan_df")
    document["summary"]["refresh"]["time"] = "incremental"
    report = validate_document(document, loan)
    assert _problems(report, "time") == []


def test_snapshot_over_a_business_date_window_warns(document: dict, packet: dict) -> None:
    dated = copy.deepcopy(packet)
    dated["inputs"][0]["date_filters"] = [
        {"column": "register_ts", "expression": "register_ts >= '${bizdate}'"}
    ]
    report = validate_document(document, dated)
    assert _problems(report, "time") == []
    (warning,) = _problems(report, "time", "warn")
    assert "register_ts" in warning["message"]


# ------------------------------------------------------------------- the command


def _write_example(tmp_path: Path, document: dict) -> Path:
    directory = tmp_path / "semantics"
    write_json(directory / f"{DEMO_TABLE}.json", document)
    return directory


def test_the_command_passes_the_example_and_prints_a_summary(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets) == 0
    out = capsys.readouterr().out
    assert f"{DEMO_TABLE}: " in out
    assert "100.0%" in out


def test_content_failures_are_reported_and_fail_the_command(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    del document["columns"][1]
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 1
    report = json.loads(capsys.readouterr().out)
    assert report["doc_format"] == "table-semantics-validation/1"
    (table,) = report["tables"]
    assert table["table"] == DEMO_TABLE
    assert table["schema_errors"] == []
    assert 0 < table["pass_rate"] < 1
    assert [f["check"] for f in table["failures"]] == ["coverage"]
    assert report["summary"]["tables_with_failures"] == 1


def test_a_failure_in_the_text_report_fails_the_command_too(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    document["summary"]["refresh"]["time"] = "incremental"
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets) == 1
    assert "1 with failures" in capsys.readouterr().out


def test_warnings_alone_do_not_fail_the_command(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    _column(document, "customer_id")["source_columns"].append(
        "demo_ods.ods_core_customer_df.update_ts"
    )
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 0
    summary = json.loads(capsys.readouterr().out)["summary"]
    assert (summary["tables_with_failures"], summary["tables_with_warnings_only"]) == (0, 1)


def test_a_schema_error_fails_the_command(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    document["columns"][0]["category"] = "key"
    directory = _write_example(tmp_path, document)
    write_json(directory / "demo_dwd.other.json", {"doc_format": "something-else/1"})
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 1
    report = json.loads(capsys.readouterr().out)
    errors = {table["file"]: table["schema_errors"] for table in report["tables"]}
    assert [e["at"] for e in errors[f"{DEMO_TABLE}.json"]] == ["columns[0].category"]
    assert errors["demo_dwd.other.json"]


def test_confirmations_beside_the_documents_are_skipped_and_bad_json_is_reported(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    from .table_semantics_demo import CONFIRMATIONS

    directory = _write_example(tmp_path, document)
    (directory / "confirmations.json").write_bytes(CONFIRMATIONS.read_bytes())
    (directory / "half.json").write_text("{", encoding="utf-8")
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 1
    tables = json.loads(capsys.readouterr().out)["tables"]
    assert [table["file"] for table in tables] == [f"{DEMO_TABLE}.json", "half.json"]
    assert "not a readable JSON document" in tables[1]["schema_errors"][0]["message"]


def test_a_document_without_a_packet_is_reported(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    document["table"] = "demo_dwd.dwd_no_such_table"
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 1
    (table,) = json.loads(capsys.readouterr().out)["tables"]
    assert [f["check"] for f in table["failures"]] == ["digest"]
    assert "no packet" in table["failures"][0]["message"]


def test_missing_inputs_are_usage_errors(tmp_path: Path, packets: Path) -> None:
    assert run("semantic", "validate", tmp_path / "nope", "--packets", packets) == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run("semantic", "validate", empty, "--packets", tmp_path / "nope") == 2


def test_the_text_report_lists_failures_as_a_rewrite_prompt(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    document["summary"]["refresh"]["time"] = "incremental"
    directory = _write_example(tmp_path, document)
    run("semantic", "validate", directory, "--packets", packets)
    out = capsys.readouterr().out
    assert "[9 time] summary.refresh.time" in out


# numbers and checks with nothing to check ----------------------------------------------


def test_every_failure_carries_its_check_number(document: dict, packet: dict) -> None:
    del document["columns"][1]
    document["summary"]["refresh"]["time"] = "incremental"
    failures = validate_document(document, packet)["failures"]
    assert {item["check"] for item in failures} == {"coverage", "time"}
    assert all(item["number"] == CHECKS.index(item["check"]) + 1 for item in failures)
    assert {item["number"] for item in failures} == {1, 9}


def test_checks_with_nothing_to_check_are_listed_by_number(document: dict, packet: dict) -> None:
    report = validate_document(document, packet)
    reported = set(report["checks"])
    # 15 (profile) runs only beside a packet built with --table-profiles: not listed here.
    assert report["not_reported"] == [
        {"number": number, "check": name}
        for number, name in enumerate(CHECKS, 1) if name not in reported and name != "profile"
    ]
    # The demo table has no join, no CASE output and no header lifecycle.
    assert {"fan_out", "derived_codes", "header_facts"} <= {
        item["check"] for item in report["not_reported"]
    }


def test_a_report_lists_no_check_as_unreported_when_none_ran(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    document["table"] = "demo_dwd.dwd_no_such_table"
    directory = _write_example(tmp_path, document)
    write_json(directory / "demo_dwd.other.json", {"doc_format": "something-else/1"})
    run("semantic", "validate", directory, "--packets", packets, "--json")
    tables = json.loads(capsys.readouterr().out)["tables"]
    assert [table["not_reported"] for table in tables] == [[], []]
    assert tables[1]["failures"] == [] and tables[1]["schema_errors"]


def test_the_text_report_names_the_checks_with_nothing_to_check(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    directory = _write_example(tmp_path, document)
    run("semantic", "validate", directory, "--packets", packets, "--json")
    (table,) = json.loads(capsys.readouterr().out)["tables"]
    run("semantic", "validate", directory, "--packets", packets)
    lines = capsys.readouterr().out.splitlines()
    names = "、".join(f"{item['number']} {item['check']}" for item in table["not_reported"])
    assert lines[1] == f"  无可查条目：{names}"
    assert lines[0].startswith(f"{DEMO_TABLE}: ")


# --only ---------------------------------------------------------------------------


OTHER_TABLE = "demo_dwd.dwd_lending_borrower_df"


def _two_documents(tmp_path: Path, document: dict) -> Path:
    directory = _write_example(tmp_path, document)
    write_json(directory / f"{OTHER_TABLE}.json", {**document, "table": OTHER_TABLE})
    return directory


def test_only_checks_the_named_tables_and_counts_only_them(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    directory = _two_documents(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets, "--json",
               "--only", f"spark_catalog.{DEMO_TABLE}") == 0
    report = json.loads(capsys.readouterr().out)
    assert [table["table"] for table in report["tables"]] == [DEMO_TABLE]
    assert report["summary"]["tables_with_failures"] == 0

    # The copy is written against the demo table's packet: it fails its own.
    assert run("semantic", "validate", directory, "--packets", packets, "--json") == 1
    full = json.loads(capsys.readouterr().out)
    assert len(full["tables"]) == 2
    (same,) = [table for table in full["tables"] if table["table"] == DEMO_TABLE]
    assert report["tables"] == [same]


def test_only_a_table_with_no_document_is_reported_and_fails(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    directory = _write_example(tmp_path, document)
    assert run("semantic", "validate", directory, "--packets", packets,
               "--only", DEMO_TABLE, "demo_dwd.dwd_no_such_table") == 1
    err = capsys.readouterr().err
    assert "--only: no document for demo_dwd.dwd_no_such_table" in err


def test_only_passes_over_files_it_cannot_read_or_place(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    directory = _write_example(tmp_path, document)
    (directory / "half.json").write_text("{", encoding="utf-8")
    write_json(directory / "tableless.json", {"doc_format": "table-semantics/1"})
    assert run("semantic", "validate", directory, "--packets", packets, "--json",
               "--only", DEMO_TABLE) == 0
    (table,) = json.loads(capsys.readouterr().out)["tables"]
    assert table["file"] == f"{DEMO_TABLE}.json"
    assert table["schema_errors"] == []


# --only before the directory ------------------------------------------------------


def _validate_output(capsys, *argv) -> tuple[int, str]:
    code = run("semantic", "validate", *argv)
    return code, capsys.readouterr().out


@pytest.mark.parametrize("tail", [
    pytest.param(lambda d: ["--only", DEMO_TABLE, d], id="one-table"),
    pytest.param(lambda d: ["--only", DEMO_TABLE, OTHER_TABLE, d], id="two-tables"),
    pytest.param(lambda d: ["--only", DEMO_TABLE, "--", d], id="double-dash"),
])
def test_only_before_the_directory_reads_as_the_directory_first(
    tmp_path: Path, packets: Path, document: dict, capsys, tail
) -> None:
    """``--only`` takes every word after it; the directory it swallowed is taken back."""
    directory = _two_documents(tmp_path, document)
    tables = [arg for arg in tail(directory) if arg not in (directory, "--", "--only")]
    expected = _validate_output(capsys, directory, "--packets", packets, "--json",
                                "--only", *tables)
    got = _validate_output(capsys, "--packets", packets, "--json", *tail(directory))
    assert got == expected
    assert expected[0] == (1 if OTHER_TABLE in tables else 0)  # the copy fails


def test_only_swallowing_a_word_that_is_no_directory_is_an_error(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    _write_example(tmp_path, document)
    with pytest.raises(SystemExit) as raised:
        run("semantic", "validate", "--packets", packets, "--only", DEMO_TABLE, "semantics_typo")
    assert raised.value.code == 2
    err = capsys.readouterr().err
    assert "--only takes every word after it" in err
    assert "put directory before --only" in err


def test_only_with_nothing_but_the_directory_is_an_error(
    tmp_path: Path, packets: Path, document: dict, capsys
) -> None:
    """``--only <dir>`` names no table: it is not read as every table."""
    directory = _write_example(tmp_path, document)
    with pytest.raises(SystemExit) as raised:
        run("semantic", "validate", "--packets", packets, "--only", directory)
    assert raised.value.code == 2
    assert "--only takes every word after it" in capsys.readouterr().err


def test_no_directory_and_no_only_is_the_usual_error(packets: Path, capsys) -> None:
    with pytest.raises(SystemExit) as raised:
        run("semantic", "validate", "--packets", packets)
    assert raised.value.code == 2
    assert "the following arguments are required: directory" in capsys.readouterr().err


# 9, continued ------------------------------------------- several copies in one partition


def _with_copies(document: dict, copies: str = "many", column: str = "register_time", **more) -> dict:
    document["summary"]["refresh"]["inner_snapshot"] = {
        "column": column, "copies": copies, "sources": ["inferred"], **more}
    document["summary"]["refresh"]["how_to_read"] += "一个 dt 里按 register_time 叠了多份，加总前先限定它的一个值。"
    return document


def _asked(document: dict) -> dict:
    document["summary"]["questions"].append(
        {"id": "q9", "text": "一个 dt 分区里 register_time 有几个取值？", "status": "open"})
    return document


def test_a_document_may_say_which_column_tells_the_copies_apart(document: dict, packet: dict) -> None:
    assert validate_document(_with_copies(document), packet)["failures"] == []


@pytest.mark.parametrize("column", ["ghost", "dt", "DT"])
def test_the_copy_column_is_a_column_other_than_the_partition(document: dict, packet: dict, column: str) -> None:
    (problem,) = _problems(validate_document(_with_copies(document, column=column), packet), "time")
    assert problem["at"] == "summary.refresh.inner_snapshot"
    assert column in problem["message"]


def test_a_table_whose_metadata_marks_no_partition_is_only_asked_about(document: dict, packet: dict) -> None:
    packet = copy.deepcopy(packet)
    for column in packet["target"]["columns"]:
        column["partition"] = False
    (problem,) = _problems(validate_document(_with_copies(document), packet), "time", "warn")
    assert "分区" in problem["message"]


def test_copies_nobody_could_settle_want_a_question(document: dict, packet: dict) -> None:
    _with_copies(document, "unknown")
    (problem,) = _problems(validate_document(document, packet), "time", "warn")
    assert "register_time" in problem["message"]
    assert _problems(validate_document(_asked(document), packet), "time", "warn") == []
    document["summary"]["questions"][-1].update(status="answered", answer="只问到了行数", answered_by="甲")
    (problem,) = _problems(validate_document(document, packet), "time", "warn")
    assert "open" in problem["message"]


def test_many_copies_want_the_reader_told_in_how_to_read(document: dict, packet: dict) -> None:
    how = document["summary"]["refresh"]["how_to_read"]
    _with_copies(document)["summary"]["refresh"]["how_to_read"] = how
    (problem,) = _problems(validate_document(document, packet), "time", "warn")
    assert "how_to_read" in problem["message"]


def test_one_copy_wants_neither(document: dict, packet: dict) -> None:
    how = document["summary"]["refresh"]["how_to_read"]
    _with_copies(document, "one")["summary"]["refresh"]["how_to_read"] = how
    assert validate_document(document, packet)["failures"] == []


def test_the_copy_statement_names_where_it_comes_from(document: dict, packet: dict) -> None:
    _with_copies(document, sources=[])
    (problem,) = _problems(validate_document(document, packet), "sources")
    assert problem["at"] == "summary.refresh.inner_snapshot.sources"


@pytest.mark.parametrize("copies, words", [
    ("many", "一个分区里有多份快照"), ("unknown", "可能有多份快照"), ("one", "只有一份快照")])
def test_the_page_says_how_many_copies_a_partition_holds(document: dict, copies: str, words: str) -> None:
    def rendered(shown: dict) -> str:
        return render_semantic_pages([shown])[f"{DEMO_TABLE}.md"]

    plain = rendered(document)
    page = rendered(_with_copies(copy.deepcopy(document), copies))
    assert words in page and "`register_time`" in page
    assert words not in plain
    assert page.count("加总前先限定") <= 1
