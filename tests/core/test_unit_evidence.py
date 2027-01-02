"""Candidate units (``semantics/units``, ``unit_flow``, ``unit_evidence``) on synthetic orders.

What a comment states is carried along the SQL, converted by its constants, and compared
with the exporter's guess and the measured numbers. Agreement is a suggestion, conflict a
question, and neither numbers nor a bare constant ever name a unit on their own.
"""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest

from scope_lineage.semantics.unit_evidence import all_zero
from scope_lineage.semantics.units import Unit, converted, stated_units, unit_name, unit_of_word

from .table_semantics_demo import pack, packet_of, parse_corpus, read_json, write_json
from .test_packet_table_profiles import profile

TARGET = "demo_ads.ads_order_week"
SOURCE = "demo_dwd.dwd_order_plan"
OTHER = "demo_dwd.dwd_order_fact"


# ---------------------------------------------------------------- words


@pytest.mark.parametrize("text, amount, expected", [
    ("计划金额，单位：万元", True, ["万元"]),
    ("订单计划（金额类字段单位为万）", True, ["万元"]),
    ("金额（元）", True, ["元"]),
    ("以分为单位", True, ["分"]),
    ("amount, unit: yuan", True, ["元"]),
    ("折扣率(%)", False, ["%"]),
    ("金额，单位元", True, ["元"]),
    ("所属单位分类", True, []),
    ("单位名称", True, []),
    ("万元以上的订单", True, []),
    ("元旦活动金额", True, []),
    (None, True, []),
])
def test_only_wording_that_states_a_unit_counts(text, amount, expected) -> None:
    assert [unit_name(unit) for unit in stated_units(text, amount)] == expected


def test_a_bare_multiplier_or_fen_is_money_only_for_an_amount() -> None:
    assert unit_of_word("万", True) == unit_of_word("万元")
    assert unit_of_word("万").family != unit_of_word("万元").family
    assert unit_of_word("分").family != "money" and unit_of_word("分", True).family == "money"


def test_a_value_times_the_unit_is_in_the_base_unit() -> None:
    wan, yuan = unit_of_word("万元"), unit_of_word("元")
    assert converted(wan, Fraction(10000)) == yuan
    assert converted(yuan, Fraction(1, 10000)) == wan
    assert unit_name(converted(unit_of_word("分", True), Fraction(1, 100))) == "元"
    assert unit_name(converted(yuan, Fraction(10000))) is None  # the wrong way round
    assert converted(unit_of_word("天"), Fraction(100)) is None
    assert unit_name(converted(Unit("ratio", Fraction(1)), Fraction(100))) == "%"


def test_all_zero_is_a_numeric_column_whose_only_value_is_zero() -> None:
    assert all_zero({"type": "decimal(18,2)", "min": "0.00", "max": "0.00"})
    assert not all_zero({"type": "string", "min": "0", "max": "0"})
    assert not all_zero({"type": "int", "min": "0", "max": "1"})
    assert not all_zero({"type": "int"})


# ---------------------------------------------------------------- the evidence, end to end


def _column(name, kind="decimal(18,2)", comment="", partition=False, desc="") -> dict:
    return {"columnName": name, "columnType": kind, "columnComment": comment, "isPartition": partition,
            **({"columnDesc": desc} if desc else {})}


def _table(name, desc, *columns) -> dict:
    return {"table_name": name, "table_desc": desc, "schema": [
        {**column, "columnIndex": i} for i, column in enumerate(columns)]}


def _measured(name, *, unit=None, low="0.00", high="1000000.00", spread=None, kind="decimal(18,2)") -> dict:
    column = {"column": name, "type": kind, "null_rows": 0, "empty_rows": 0, "distinct": 50,
              "distinct_exact": True, "flags": [], "min": low, "max": high}
    if spread:
        column["distribution"] = spread
    if unit:
        column["candidates"] = {"unit": {"value": unit, "source": "exporter_llm", "model": None,
                                         "confidence": "medium", "evidence": "计划金额"}}
    return column


def _profile(table, *columns, **over) -> dict:
    usage = {"consumer_tasks": 0, "projects": [], "joins": [], "filters": [], "dedup_before_join_tasks": 0,
             "filters_unattributed": 0, "downstream_tables": []}
    return profile(table, grain_tests=[], source_coverage=[], columns=list(columns), usage=usage, **over)


def _units(tmp_path: Path, select: str, *profiles, plan_comment="", table_comment="订单计划", target_comment="",
           prelude="", target_desc="订单周报", column="plan_amt", source_column="plan_amt", target_long="", plan_long="") -> dict:
    corpus = tmp_path / "corpus"
    sql = f"{prelude}INSERT OVERWRITE TABLE {TARGET} PARTITION (dt='${{bdp.system.bizdate}}')\n{select}"
    write_json(corpus / "tasks" / "ads_order_week.json",
               {"meta": {"task_id": 1, "task_name": "ads_order_week", "sql": sql}})
    write_json(corpus / "schema_info.json", {"tables": [
        _table(TARGET, target_desc, _column("order_type", "string"), _column(column, comment=target_comment, desc=target_long),
               _column("dt", "string", partition=True)),
        _table(SOURCE, table_comment, _column("order_type", "string"), _column(source_column, comment=plan_comment, desc=plan_long),
               _column("factor", "decimal(10,4)"), _column("dt", "string", partition=True)),
        _table(OTHER, "订单事实", _column("order_type", "string"), _column("pay_amt"),
               _column("dt", "string", partition=True)),
    ]})
    lineage = parse_corpus(corpus, tmp_path / "lineage")
    directory = tmp_path / "profiles"
    for item in profiles or (_profile(TARGET, _measured(column)),):
        write_json(directory / f"{item['table']}.json", item)
    assert pack(corpus, lineage, tmp_path / "packets", "--table-profiles", directory) == 0
    side = read_json(tmp_path / "packets" / TARGET / "profile.json")
    return {entry["column"]: entry for entry in side.get("unit_evidence") or []}


def _kinds(entry) -> list[str]:
    return [item["kind"] for item in entry["evidence"]]


SUM_TIMES = f"SELECT order_type, SUM(plan_amt) * 10000 AS plan_amt FROM {SOURCE} GROUP BY order_type"


def test_a_source_in_wan_times_ten_thousand_is_suggested_in_yuan(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES, table_comment="订单计划（金额类字段单位为万）")["plan_amt"]
    assert (entry["status"], entry["unit"], entry["confidence"]) == ("suggested", "元", "medium")
    assert _kinds(entry) == ["sql"]
    text = entry["evidence"][0]["text"]
    assert SOURCE in text and "×10000" in text and "单位为万" in text


def test_a_source_in_yuan_divided_by_ten_thousand_is_suggested_in_wan(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES.replace("* 10000", "/ 10000"), plan_comment="计划金额，单位：元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("suggested", "万元")
    assert "÷10000" in entry["evidence"][0]["text"]


def test_the_constant_alone_is_only_a_low_confidence_lead(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES)["plan_amt"]
    assert (entry["status"], entry["unit"], entry["confidence"]) == ("candidate", "元", "low")
    assert _kinds(entry) == ["conversion"]


def test_the_constant_and_a_guess_that_agree_are_still_no_suggestion(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES, _profile(TARGET, _measured("plan_amt", unit="元")))["plan_amt"]
    assert entry["status"] == "candidate" and _kinds(entry) == ["conversion", "guess"]


def test_a_conversion_the_wrong_way_is_a_conflict(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES, plan_comment="单位：元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("conflict", None)


def test_the_sql_and_a_guess_that_differ_are_a_conflict_with_both_sides(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES.replace(" * 10000", ""), _profile(TARGET, _measured("plan_amt", unit="元")),
                   plan_comment="单位：万元")["plan_amt"]
    assert entry["status"] == "conflict" and entry["unit"] is None
    assert [item["unit"] for item in entry["evidence"]] == ["万元", "元"]


def test_the_columns_own_comment_outranks_a_guess(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES, _profile(TARGET, _measured("plan_amt", unit="元")),
                   target_comment="计划金额（万元）", plan_comment="")["plan_amt"]
    assert (entry["status"], entry["unit"], entry["confidence"]) == ("suggested", "万元", "high")
    assert any("以注释为准" in note for note in entry["notes"])


def test_a_columns_long_description_states_a_unit_as_its_comment_does(tmp_path) -> None:
    entry = _units(tmp_path / "own", SUM_TIMES, target_comment="计划额", target_long="计划金额，单位：元")["plan_amt"]
    assert (entry["status"], entry["unit"], entry["confidence"]) == ("suggested", "元", "high")
    assert "列长说明「计划金额，单位：元」" in entry["evidence"][0]["text"]
    entry = _units(tmp_path / "source", SUM_TIMES, plan_comment="计划额", plan_long="计划金额，单位：万元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("suggested", "元")
    entry = _units(tmp_path / "both", SUM_TIMES, target_comment="计划额（单位：万元）", target_long="单位：元")["plan_amt"]
    assert entry["status"] == "conflict" and entry["unit"] is None


def test_two_comments_that_differ_after_conversion_are_a_conflict(tmp_path) -> None:
    entry = _units(tmp_path, SUM_TIMES, target_comment="计划金额（万元）", plan_comment="单位：万元")["plan_amt"]
    assert entry["status"] == "conflict" and _kinds(entry) == ["column_comment", "sql"]


def test_a_zero_branch_of_a_union_adds_nothing_and_an_unstated_one_leaves_a_candidate(tmp_path) -> None:
    union = ("SELECT order_type, SUM(x.plan_amt) * 10000 AS plan_amt FROM (\n"
             f"SELECT order_type, plan_amt FROM {SOURCE}\nUNION ALL\n"
             "SELECT order_type, {other} AS plan_amt FROM " + OTHER + ") x GROUP BY order_type")
    zero = _units(tmp_path / "zero", union.format(other="0"), plan_comment="单位：万元")["plan_amt"]
    assert (zero["status"], zero["unit"]) == ("suggested", "元")
    mixed = _units(tmp_path / "mixed", union.format(other="pay_amt"), plan_comment="单位：万元")["plan_amt"]
    assert (mixed["status"], mixed["unit"], mixed["confidence"]) == ("candidate", "元", "low")
    assert any(OTHER in note for note in mixed["notes"])


def test_only_the_written_value_counts_not_what_a_condition_reads(tmp_path) -> None:
    entry = _units(tmp_path, f"SELECT order_type, SUM(CASE WHEN factor > 0 THEN plan_amt ELSE 0 END) AS plan_amt "
                   f"FROM {SOURCE} GROUP BY order_type", plan_comment="单位：万元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("suggested", "万元") and "notes" not in entry


def test_a_temporary_table_in_between_is_followed(tmp_path) -> None:
    prelude = (f"CREATE TEMPORARY VIEW tmp_plan AS SELECT order_type, plan_amt * 10000 AS amt FROM {SOURCE};\n")
    entry = _units(tmp_path, "SELECT order_type, SUM(amt) AS plan_amt FROM tmp_plan GROUP BY order_type",
                   prelude=prelude, plan_comment="单位：万元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("suggested", "元")


@pytest.mark.parametrize("value, status", [("plan_amt * 1.06", "suggested"), ("plan_amt * factor", None),
                                           ("COUNT(plan_amt)", None)])
def test_other_arithmetic_is_noted_or_not_followed(tmp_path, value, status) -> None:
    group = " GROUP BY order_type" if "COUNT" in value else ""
    found = _units(tmp_path, f"SELECT order_type, {value} AS plan_amt FROM {SOURCE}{group}",
                   plan_comment="单位：万元")
    if status is None:
        assert found == {}
    else:
        assert found["plan_amt"]["status"] == status and "1.06" in found["plan_amt"]["notes"][0]


# ---------------------------------------------------------------- the measured numbers


PLAIN = f"SELECT order_type, plan_amt FROM {SOURCE}"
TINY = {"p25": 0.004, "p50": 0.03, "p95": 40.0, "mean": 5.0}


def test_a_unit_guessed_by_rule_is_not_called_an_inference(tmp_path) -> None:
    measured = _measured("plan_amt", unit="元")
    measured["candidates"]["unit"].update(source="exporter_rule", model=None, confidence=None, evidence=None)
    text = _units(tmp_path, SUM_TIMES, _profile(TARGET, measured))["plan_amt"]["evidence"][-1]["text"]
    assert text == "导出方按规则猜为 元"


def test_values_below_the_smallest_coin_speak_against_a_guess(tmp_path) -> None:
    entry = _units(tmp_path, PLAIN, _profile(TARGET, _measured("plan_amt", unit="元", high="900.00", spread=TINY)))
    assert entry["plan_amt"]["status"] == "conflict" and entry["plan_amt"]["unit"] is None
    assert _kinds(entry["plan_amt"]) == ["guess", "magnitude"]


def test_the_numbers_alone_never_name_a_unit(tmp_path) -> None:
    assert _units(tmp_path, PLAIN, _profile(TARGET, _measured("plan_amt", high="900.00", spread=TINY))) == {}


def test_the_same_values_fit_the_larger_unit(tmp_path) -> None:
    entry = _units(tmp_path, PLAIN, _profile(TARGET, _measured("plan_amt", high="900.00", spread=TINY)),
                   plan_comment="单位：万元")["plan_amt"]
    assert (entry["status"], entry["unit"]) == ("suggested", "万元")


def test_a_same_named_column_thousands_of_times_larger_is_a_hint(tmp_path) -> None:
    mine = _profile(TARGET, _measured("plan_amt", unit="元", high="900.00"))
    same = _units(tmp_path / "same", PLAIN, mine, _profile(
        "demo_dwd.dwd_plan_fact", _measured("plan_amount", unit="元", high="9000000.00")))["plan_amt"]
    assert same["status"] == "conflict" and "10,000 倍" in same["evidence"][-1]["text"]
    silent = _units(tmp_path / "silent", PLAIN, mine, _profile(
        "demo_dwd.dwd_plan_fact", _measured("plan_amount", high="9000000.00")))["plan_amt"]
    assert silent["status"] == "candidate" and _kinds(silent) == ["guess", "peer"]
    source = _units(tmp_path / "source", PLAIN, mine, _profile(
        SOURCE, _measured("plan_amt", unit="元", high="9000000.00")))["plan_amt"]
    assert "peer" not in _kinds(source)  # a sum and its parts are not compared


def test_percentages_that_look_like_fractions_are_a_conflict(tmp_path) -> None:
    spread = {"p25": 0.2, "p50": 0.5, "p95": 1.0, "mean": 0.5}
    measured = _profile(TARGET, _measured("share_rate", high="1.00", spread=spread))
    entry = _units(tmp_path, f"SELECT order_type, share_rate FROM {SOURCE}", measured, column="share_rate",
                   source_column="share_rate", plan_comment="分摊比例(%)")["share_rate"]
    assert entry["status"] == "conflict" and _kinds(entry) == ["sql", "magnitude"]


# ---------------------------------------------------------------- the packet


def test_unit_evidence_reaches_the_page_and_the_side_file_but_not_the_digest(tmp_path) -> None:
    tame = _profile(TARGET, _measured("plan_amt", unit="元", high="900.00"))
    wild = _profile(TARGET, _measured("plan_amt", unit="元", high="900.00", spread=TINY))
    digests = []
    for name, item in (("tame", tame), ("wild", wild)):
        _units(tmp_path / name, PLAIN, item)
        packet = packet_of(tmp_path / name / "packets", TARGET)
        assert "unit" not in str(packet["profile"])
        digests.append(packet["packet_digest"])
    assert digests[0] == digests[1]
    page = (tmp_path / "wild" / "packets" / TARGET / "packet.md").read_text(encoding="utf-8")
    section = page.split("### 7.7 单位", 1)[1]
    assert "**冲突" in section and "- `plan_amt`" in section and "一分钱" in section
    assert "标「候选」的是导出方" in page
