"""The values a platform read, from the profile to the answer: a list the exporter cut short is
kept and says so, the fetch pack shows what was read, a value's meaning says whose word it is,
and a search or a lookup leads from a piece or a meaning to the stored value."""

from __future__ import annotations

from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence
from scope_lineage.render.catalog_query import query_catalog, render_query_text
from scope_lineage.catalog.build import ontology_findings
from scope_lineage.render.catalog_search import render_search_text, search_catalog
from scope_lineage.render.catalog_sql_check import check_sql
from scope_lineage.scope.query_facts import query_facts
from tests.core.test_catalog_profile_evidence import _profile
from tests.core.test_catalog_value_usage import COLUMN, WAIVER, _demo

KEY = f"{WAIVER}.{COLUMN}"


@pytest.fixture
def plain(tmp_path: Path) -> dict:
    return build_ontology(load_catalog(_demo(tmp_path)))


def _read(document, items, *, complete=False, rows=1000, nulls=100, glossary=None, **column):
    profile = _profile(WAIVER)
    profile["probe"]["rows"] = rows
    profile["columns"] = [{"column": COLUMN, "type": "string", "null_rows": nulls, "empty_rows": 0, "flags": [],
                           "distinct": 217, "distinct_exact": False,
                           "values": {"complete": complete, "items": [{"value": v, "count": n} for v, n in items]},
                           **column}]
    found = attach_profile_evidence(document, {WAIVER: profile}, **({"glossary": glossary} if glossary else {}))
    assert ontology_findings(found, "ontology.json") == []
    return found


def _seen(document):
    return document["evidence"]["bindings"].get(KEY, {}).get("seen_values")


# ------------------------------------------------------------ a list cut short


def test_a_cut_list_that_covers_most_rows_is_kept_and_says_it_is_cut(plain) -> None:
    seen = _seen(_read(plain, [("AXSHOP", 600), ("BXSHOP", 200)]))
    assert seen["complete"] is False
    assert (seen["distinct"], seen["distinct_exact"], seen["coverage"]) == (217, False, 0.8889)
    assert [v["value"] for v in seen["values"]] == ["AXSHOP", "BXSHOP"]


def test_a_cut_list_that_covers_few_rows_is_left_out(plain) -> None:
    assert _seen(_read(plain, [("AXSHOP", 300), ("BXSHOP", 200)])) is None
    assert _seen(_read(plain, [("AXSHOP", 300)], rows=None)) is None


@pytest.mark.parametrize("values", [
    ["100000000000001", "100000000000002"],
    ["0f343b0931126a20f133d67c2b018a3b", "9e107d9d372bb6826bd81d3542a419d6"],
    ["xA9vQm3LkPz7TtYw1uBc0g==", "pL8mNq2RsVx6ZzAa4dEf5w=="],
])
def test_a_cut_list_of_keys_or_ciphertext_is_left_out(plain, values) -> None:
    assert _seen(_read(plain, [(v, 450) for v in values])) is None


def test_a_cut_list_the_platform_masked_is_left_out(plain) -> None:
    document = _read(plain, [("AXSHOP", 900)], values={
        "complete": False, "masked_rows": 3, "items": [{"value": "AXSHOP", "count": 900}]})
    assert _seen(document) is None


def test_a_complete_list_is_filed_as_before(plain) -> None:
    assert set(_seen(_read(plain, [("a1", 5)], complete=True))) <= {"complete", "covers", "premise", "as_of", "values"}


def test_a_value_missing_from_a_cut_list_is_no_finding(plain) -> None:
    document = _read(plain, [("AXSHOP", 900)])
    sql = f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} = 'ZZSHOP'"
    assert "value_not_seen" not in {f["rule"] for f in check_sql(document, query_facts(sql))["findings"]}


# ------------------------------------------------------------ the fetch pack


def _pack(document):
    pack = context_pack(document, None, columns=[KEY])
    return pack["columns"][0]["catalog"], render_context_text(pack)


def test_the_pack_shows_what_was_read_and_how_much_of_it(plain) -> None:
    catalog, text = _pack(_read(plain, [("AXSHOP", 600), ("BXSHOP", 200)]))
    assert catalog["seen_values"]["complete"] is False
    assert "'AXSHOP' 600 行、'BXSHOP' 200 行" in text
    assert "没有列全" in text and "约 217 个不同值" in text and "88.9%" in text


def test_the_pack_shows_the_first_values_and_says_how_many_are_left(plain) -> None:
    catalog, text = _pack(_read(plain, [(f"kind{n:02d}", 100 - n) for n in range(40)], complete=True))
    assert len(catalog["seen_values"]["values"]) == 30 and catalog["seen_values"]["more"] == 10
    assert "'kind29'" in text and "'kind30'" not in text
    assert "另有 10 个" in text and "query value" in text


# ------------------------------------------------------------ whose word a meaning is

LOCKS = {"group": "1", "layer": "dwd", "name": "退单码"}
GLOSSARY = {"doc_format": "glossary-json/1", "dictionary_applied": {
    "bound": [], "by_meaning": [{"column_ref": KEY, "set": LOCKS, "overlap": "1/3",
                                 "values": [{"value": "RX_门店退单", "codes": ["RX"]}]}],
    "by_pieces": []}}
GUESS = {"meanings": {"values": {"RX_门店退单": "伙伴退单（RX）", "K9": "批量文件退单", "": "空"},
                      "source": "exporter_inference", "model": None, "confidence": None, "evidence": None}}
CLOSED = [("RX_门店退单", 500), ("K9", 300), ("人工补录", 100)]


@pytest.fixture
def closed(plain) -> dict:
    return _read(plain, CLOSED, complete=True, glossary=GLOSSARY, candidates=GUESS)


def test_each_value_keeps_its_strongest_meaning_and_whose_word_it_is(closed) -> None:
    assert closed["evidence"]["bindings"][KEY]["value_meanings"] == [
        {"value": "RX_门店退单", "meaning": "RX_门店退单", "basis": "dictionary", "set": "1 dwd 退单码", "codes": ["RX"]},
        {"value": "K9", "meaning": "批量文件退单", "basis": "exporter_inference"}]


def test_a_dimension_says_whether_the_platform_declared_it(plain) -> None:
    for linked_by, basis in (("declared", "dimension"), ("inferred", "dimension_inferred")):
        document = _read(plain, CLOSED, complete=True, candidates=GUESS, dimension={
            "table": "db.dim_rsn", "code_column": "c", "name_column": "n", "linked_by": linked_by,
            "meanings": {"K9": "批量退单"}})
        meant = {m["value"]: m for m in document["evidence"]["bindings"][KEY]["value_meanings"]}
        assert meant["K9"] == {"value": "K9", "meaning": "批量退单", "basis": basis, "table": "db.dim_rsn"}


def test_a_dimension_of_a_same_named_column_explains_the_values_and_is_found_by_its_words(plain) -> None:
    other = _profile("db.other")
    other["columns"] = [{"column": COLUMN, "type": "string", "null_rows": 0, "empty_rows": 0, "flags": [],
                         "values": {"complete": False, "items": []}, "dimension": {
                             "table": "db.dim_rsn", "code_column": "c", "name_column": "n", "linked_by": "inferred",
                             "meanings": {}, "other_meanings": {"K9": "批量退单", "K8": "门店退单"}}}]
    mine = _profile(WAIVER)
    mine["columns"] = [{"column": COLUMN, "type": "string", "null_rows": 0, "empty_rows": 0, "flags": [],
                        "values": {"complete": True, "items": [{"value": "K9", "count": 5}, {"value": "K8", "count": 4}]}}]
    document = attach_profile_evidence(plain, {WAIVER: mine, "db.other": other})
    assert ontology_findings(document, "ontology.json") == []
    meant = document["evidence"]["bindings"][KEY]["value_meanings"]
    assert [(m["value"], m["basis"], m["from"]) for m in meant] == [
        ("K9", "dimension_same_name", f"db.other.{COLUMN}"), ("K8", "dimension_same_name", f"db.other.{COLUMN}")]
    assert "可能是" in render_search_text(search_catalog(document, "批量退单有多少", kinds=["attribute"]))


def test_codes_bound_in_the_dictionary_explain_values_and_pieces(plain) -> None:
    applied = {"bound": [{"column_ref": KEY, "set": LOCKS, "values": [{"value": "K9", "meaning": "冻结"}]}],
               "by_pieces": [{"column_ref": KEY, "set": LOCKS, "delimiter": "|", "overlap": "2/2",
                              "pieces": [{"value": "QA", "meaning": "超期取消"}], "unknown_pieces": []}]}
    document = _read(plain, [("K9", 5), ("|QA|K9|", 4)], complete=True, glossary={"dictionary_applied": applied})
    assert document["evidence"]["bindings"][KEY]["value_meanings"] == [
        {"value": "K9", "meaning": "冻结", "basis": "dictionary", "set": "1 dwd 退单码"},
        {"value": "QA", "meaning": "超期取消", "basis": "dictionary", "set": "1 dwd 退单码", "piece_of": "|"}]


def test_a_meaning_the_catalog_already_gives_is_not_repeated(tmp_path) -> None:
    coded = {"id": "code:branch_name", "name": "b", "status": "drafted", "source": "llm", "values": [
        {"value": "K9", "meaning": "known"}, {"value": "K8", "meaning": "", "unconfirmed": True}]}
    document = build_ontology(load_catalog(_demo(tmp_path, coded, code_set="code:branch_name")))
    guess = {"meanings": {**GUESS["meanings"], "values": {"K9": "a", "K8": "b"}}}
    found = _read(document, [("K9", 5), ("K8", 4)], complete=True, candidates=guess)
    assert [m["value"] for m in found["evidence"]["bindings"][KEY]["value_meanings"]] == ["K8"]


def test_the_pack_separates_the_dictionary_from_a_guess(closed) -> None:
    catalog, text = _pack(closed)
    assert len(catalog["value_meanings"]) == 2
    assert "字典「1 dwd 退单码」：'RX_门店退单'（码 RX）" in text
    assert "导出方推断（没有确认，不能单凭它定条件）：'K9'=批量文件退单" in text


# ------------------------------------------------------------ from words to the stored value


def _named(document, text):
    hits = search_catalog(document, text, kinds=["attribute"])["hits"]
    return next((h for h in hits if KEY in (h.get("where") or "")), {})


def test_the_words_inside_a_value_lead_to_the_whole_value(closed) -> None:
    hit = _named(closed, "门店退单的合同有多少")
    assert hit["values_named"] == ["RX_门店退单"]
    assert hit["id"] == search_catalog(closed, "门店退单的合同有多少")["hits"][0]["id"]


def test_a_meaning_in_the_text_leads_to_the_value_and_says_whose_word(closed) -> None:
    hit = _named(closed, "批量文件退单有多少笔")
    assert hit["values_meant"] == [{"value": "K9", "meaning": "批量文件退单", "basis": "exporter_inference"}]
    text = render_search_text(search_catalog(closed, "批量文件退单有多少笔"))
    assert "「批量文件退单」可能是它的取值 'K9'（导出方推断，没有确认）" in text


def test_a_column_found_without_a_value_shows_what_it_stores(closed) -> None:
    hit = _named(closed, "客户自己退单的网点")
    assert "values_named" not in hit
    read = {k: v for k, v in hit["values_read"].items() if k != "near"}
    assert read == {"values": [v for v, _ in CLOSED], "total": 3, "complete": True}
    assert "读到过的取值（共 3 个）：" in render_search_text(search_catalog(closed, "客户自己退单的网点"))


def test_a_lookup_by_part_code_or_meaning_finds_the_stored_value(closed) -> None:
    for word, by in (("门店退单", "part"), ("RX", "code"), ("批量文件退单", "meaning")):
        (match,) = query_catalog(closed, "value", word)["matches"]
        assert match["matched_by"] == by
        assert match["columns"][0]["column"] == COLUMN
    assert "'RX_门店退单'" in render_query_text(query_catalog(closed, "value", "门店退单"))
    assert "导出方推断，没有确认" in render_query_text(query_catalog(closed, "value", "批量文件退单"))


def test_a_code_inside_a_cell_of_several_says_it_is_not_the_whole_value(plain) -> None:
    document = _read(plain, [("|QA|QB|", 5), ("|QA|", 4), ("x", 1)], complete=True)
    (match,) = query_catalog(document, "value", "QA")["matches"]
    assert match["columns"][0]["stored"] == ["|QA|QB|", "|QA|"]
    assert "不是整个取值" in render_query_text(query_catalog(document, "value", "QA"))


def test_build_reads_the_glossary_only_beside_the_profiles(tmp_path, capsys) -> None:
    import json

    from scope_lineage.cli import main

    root = _demo(tmp_path)
    glossary = tmp_path / "glossary.json"
    glossary.write_text(json.dumps(GLOSSARY), encoding="utf-8")
    assert main(["catalog", "build", str(root), "--out", str(tmp_path / "o"), "--glossary", str(glossary)]) == 2
    assert "--table-profiles" in capsys.readouterr().err
    profile = _profile(WAIVER)
    profile["columns"] = [{"column": COLUMN, "type": "string", "null_rows": 0, "empty_rows": 0, "flags": [],
                           "distinct": 1, "distinct_exact": True, "min": None, "max": None, "negative_rows": 0,
                           "values": {"complete": True, "items": [{"value": "RX_门店退单", "count": 5}]}}]
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / f"{WAIVER}.json").write_text(json.dumps(profile), encoding="utf-8")
    assert main(["catalog", "build", str(root), "--out", str(tmp_path / "o"), "--glossary", str(glossary),
                 "--table-profiles", str(tmp_path / "p")]) == 0, capsys.readouterr().err
    built = json.loads((tmp_path / "o" / "ontology.json").read_text(encoding="utf-8"))
    assert built["evidence"]["bindings"][KEY]["value_meanings"][0]["codes"] == ["RX"]


def test_a_longer_meaning_in_the_text_hides_the_shorter_inside_it(plain) -> None:
    guess = {"meanings": {**GUESS["meanings"], "values": {"5111": "甲乙购小额卡", "1104": "甲乙购（小额）"}}}
    document = _read(plain, [("5111", 5), ("1104", 4)], complete=True, candidates=guess)
    assert [m["value"] for m in _named(document, "甲乙购小额卡的笔数")["values_meant"]] == ["5111"]
    assert [m["value"] for m in _named(document, "甲乙购的笔数")["values_meant"]] == ["1104"]


PIECES = {"dictionary_applied": {"by_pieces": [{
    "column_ref": KEY, "set": LOCKS, "delimiter": "|", "overlap": "2/2", "unknown_pieces": [],
    "pieces": [{"value": "QA", "meaning": "QA_超期取消"}, {"value": "QB", "meaning": "退回货款但不取消会员资格"}]}]}}


def test_a_code_inside_a_cell_is_named_by_its_meaning(plain) -> None:
    document = _read(plain, [("|QA|QB|", 5), ("|QA|", 4)], complete=True, glossary=PIECES)
    hit = _named(document, "超期取消的有几个")
    assert [(m["value"], m["piece_of"]) for m in hit["values_meant"]] == [("QA", "|")]
    text = render_search_text(search_catalog(document, "超期取消的有几个"))
    assert "「QA_超期取消」对应它的取值里的 'QA'（字典「1 dwd 退单码」；一格存多个码，用 '|' 分隔）" in text


def test_without_a_match_the_nearest_values_come_first_with_their_meaning(closed, plain) -> None:
    assert _named(closed, "人工文件退单吗")["values_read"]["near"] == [
        {"value": "K9", "meaning": "批量文件退单", "basis": "exporter_inference"},
        {"value": "RX_门店退单", "meaning": "RX_门店退单", "basis": "dictionary", "set": "1 dwd 退单码"},
        {"value": "人工补录"}]
    document = _read(plain, [("|QA|QB|", 5), ("|QA|", 4)], complete=True, glossary=PIECES)
    assert _named(document, "想取消资格的")["values_read"]["near"][0]["value"] == "QB"
    text = render_search_text(search_catalog(document, "想取消资格的"))
    assert "没有直接对应的取值，字面相近的（是不是要问提问者）：'QB'=退回货款但不取消会员资格（字典「1 dwd 退单码」" in text


def test_one_of_several_words_of_a_value_does_not_name_it(plain) -> None:
    document = _read(plain, [("甲乙购-专项现金", 5), ("K1", 4)], complete=True)
    assert "values_named" not in _named(document, "甲乙购有多少笔")
    assert _named(document, "甲乙购-专项现金有多少笔")["values_named"] == ["甲乙购-专项现金"]


def test_a_concepts_name_makes_no_value_near(plain) -> None:
    concept = next(c for c in plain["concepts"] if c["id"] == "concept:customer")
    concept["name"] = "顾客"
    document = _read(plain, [("顾客资料文件", 5), ("K1", 4)], complete=True)
    assert "near" not in _named(document, "网点的顾客")["values_read"]


def test_free_text_is_found_by_its_words_and_still_not_for_equality(tmp_path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path, free_text=True)))
    document = _read(document, [("地址不全", 500), ("改日再送", 400)], complete=True)
    assert _named(document, "地址不全的有多少笔")["values_named"] == ["地址不全"]
    _, text = _pack(document)
    assert "'地址不全' 500 行" in text and "人工随意填写" in text
    sql = f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} = '别的话'"
    rules = {f["rule"] for f in check_sql(document, query_facts(sql))["findings"]}
    assert "free_text_compared" in rules and "value_not_seen" not in rules


def test_the_word_before_a_serial_number_does_not_name_the_value(plain) -> None:
    document = _read(plain, [("供货商-005601", 5), ("0002_超期取消", 4)], complete=True)
    assert "values_named" not in _named(document, "这两个供货商的网点")
    assert _named(document, "供货商-005601的网点")["values_named"] == ["供货商-005601"]
    assert _named(document, "超期取消的网点")["values_named"] == ["0002_超期取消"]
