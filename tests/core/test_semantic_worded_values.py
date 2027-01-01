"""A stored value written in words says what it is: a document states it as the value reads,
without asking, and a list the exporter cut short is never called the column's whole list."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from .table_semantics_demo import CORPUS, example, parse_corpus
from .test_packet_table_profiles import packed, profile, validate

UNKNOWN = "含义未知（只在实测里出现）"


@pytest.fixture(scope="module")
def lineage(tmp_path_factory) -> Path:
    return parse_corpus(CORPUS, tmp_path_factory.mktemp("lineage") / "lineage")


def _results(tmp_path, lineage, codes, *, complete=True, **said) -> dict:
    measured = profile()
    column = next(c for c in measured["columns"] if c["column"] == "gender_cd")
    column["values"] = {"complete": complete, "items": [
        {"value": v, "count": 9} for v in ("F", "M", "RX_门店退单", "超期取消")]}
    packets = packed(tmp_path, lineage, measured)
    document = copy.deepcopy(example(packets))
    written = next(c for c in document["columns"] if c["column"] == "gender_cd")
    written["code_values"] = codes
    written.update(said)
    return validate(tmp_path, packets, document)


def _messages(report, check, status) -> str:
    return "\n".join(r["message"] for r in report["failures"] if r["check"] == check and r["status"] == status)


@pytest.mark.parametrize("value, meaning", [
    ("超期取消", "超期取消"), ("RX_门店退单", "RX_门店退单"), ("RX_门店退单", "门店退单")])
def test_a_worded_value_may_say_what_it_reads(tmp_path, lineage, value, meaning) -> None:
    report = _results(tmp_path, lineage, [{"value": value, "meaning": meaning, "sources": ["profile"]}])
    assert value not in _messages(report, "code_values", "fail")


@pytest.mark.parametrize("code", [
    {"value": "超期取消", "meaning": "客户自己退的", "sources": ["profile"]},
    {"value": "超期取消", "meaning": "超期取消", "sources": ["comment"]},
    {"value": "没读到的词", "meaning": "没读到的词", "sources": ["profile"]},
    {"value": "QZ", "meaning": "QZ", "sources": ["profile"]}])
def test_anything_the_value_does_not_say_still_needs_a_ground(tmp_path, lineage, code) -> None:
    assert code["value"] in _messages(_results(tmp_path, lineage, [code]), "code_values", "fail")


def test_a_worded_value_called_unknown_is_pointed_out_once_a_column(tmp_path, lineage) -> None:
    codes = [{"value": v, "meaning": UNKNOWN, "unconfirmed": True, "sources": ["profile"]}
             for v in ("F", "超期取消", "RX_门店退单")]
    lines = [m for m in _messages(_results(tmp_path, lineage, codes), "profile", "warn").splitlines() if "本身就是文字" in m]
    assert len(lines) == 1 and "超期取消、RX_门店退单" in lines[0] and "F" not in lines[0]


@pytest.mark.parametrize("text, warned", [
    ("实测完整取值 4 个", True), ("实测全量取值分散", True), ("不是全量取值，只列了前几个", False)])
def test_a_cut_list_called_complete_is_pointed_out(tmp_path, lineage, text, warned) -> None:
    report = _results(tmp_path, lineage, [], complete=False, watch=text)
    assert ("没有列全" in _messages(report, "profile", "warn")) is warned


def test_a_complete_list_may_be_called_complete(tmp_path, lineage) -> None:
    report = _results(tmp_path, lineage, [], watch="实测完整取值 4 个")
    assert "没有列全" not in _messages(report, "profile", "warn")
