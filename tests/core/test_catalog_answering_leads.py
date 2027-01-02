"""``catalog digest --leads``: what the materials say about an attribute's other names, measures
of one name, and numbers that may stand on several rows -- each with its source, nothing
concluded, a filled field not listed again, and the digest itself unchanged."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.catalog import digest_tables, load_catalog
from scope_lineage.catalog.answering_leads import (
    answering_leads, column_comments_of, columns_without_a_number, render_leads_markdown,
)
from scope_lineage.cli import main

from .catalog_demo import DEMO, copy_demo, item, mutate
from .table_semantics_demo import EXAMPLE, read_json, write_json

LOAN = "demo_dwd.dwd_lending_loan_df"
BASE = "demo_dwd.dwd_lending_loan_base_df"
PRINCIPAL, PENALTY = "attr:loan.principal", "attr:loan.overdue_penalty"


def _document(table: str, grain: list[str], **principal) -> dict:
    document = copy.deepcopy(read_json(EXAMPLE))
    document["table"] = table
    document["summary"]["row"]["grain_columns"] = grain
    document["columns"] = [{"column": "principal_amt", "meaning": "放款金额：借出的钱。", "category": "measure",
                            "source_columns": [f"{BASE}.principal_amt"], **principal}]
    return document


def _catalog(tmp_path: Path, attribute=lambda a: None, binding=lambda b: None, second="本金") -> Path:
    root = copy_demo(tmp_path)

    def concepts(data):
        loan = item(data["concepts"], "concept:loan")
        item(loan["attributes"], PENALTY)["name"] = second
        attribute(item(loan["attributes"], PRINCIPAL))

    def mapping(data):
        rep = item(data["representations"], "table", LOAN)
        rep["bindings"].append({"column": "term_no", "to": "unmapped"})
        rep["bindings"].append({"column": "etl_source", "to": "technical"})
        binding(item(rep["bindings"], "column", "principal_amt"))

    mutate(root, "concepts/lending.yaml", concepts)
    mutate(root, "mapping/lending.yaml", mapping)
    return root


def _leads(root: Path, *documents: dict, comments=None, lookups=None) -> dict:
    catalog = load_catalog(root)
    digest = digest_tables(list(documents), catalog, lookups=lookups)
    return answering_leads(digest, documents, catalog, comments)


def _terms(**principal) -> dict:
    return _document(LOAN, ["loan_no", "term_no"], **principal)


def _names(leads: dict, attribute=PRINCIPAL) -> list[dict]:
    return [entry for each in leads["names"] if each["attribute"] == attribute for entry in each["written_as"]]


def test_another_wording_names_where_it_is_written(tmp_path) -> None:
    root = _catalog(tmp_path)
    assert _names(_leads(root, _terms())) == [
        {"text": "放款金额", "from": "table semantics", "columns": [f"{LOAN}.principal_amt"],
         "names_also": [{"id": "attr:disbursement.amount", "same_concept": False}]}]
    assert _names(_leads(root, _terms(), comments={LOAN: {"principal_amt": "贷款本金(元)"}})) == [
        {"text": "贷款本金(元)", "from": "column comment", "columns": [f"{LOAN}.principal_amt"]}]


def test_the_attributes_own_name_and_a_filled_list_are_no_lead(tmp_path) -> None:
    for folder, change, meaning in (("a", lambda a: None, " 本 金：x"), ("b", lambda a: a.update(synonyms=["放款"]), "别的名字")):
        (tmp_path / folder).mkdir()
        assert _names(_leads(_catalog(tmp_path / folder, change), _terms(meaning=meaning))) == []


def test_measures_of_one_name_are_listed_until_something_tells_them_apart(tmp_path) -> None:
    (tmp_path / "a").mkdir()
    (group,) = _leads(_catalog(tmp_path / "a"), _terms())["alike"]
    assert group["name"] == "本金" and {one["id"] for one in group["attributes"]} == {PRINCIPAL, PENALTY}
    assert all(one["concept"] and "columns" in one for one in group["attributes"])
    (tmp_path / "b").mkdir()
    told = _catalog(tmp_path / "b", lambda a: a.update(contrasts=[{"with": PENALTY, "how": "不含罚息"}]))
    assert _leads(told, _terms())["alike"] == []
    (tmp_path / "c").mkdir()
    assert _leads(_catalog(tmp_path / "c", second="罚息"), _terms())["alike"] == []


def _principal(leads: dict) -> dict:
    return item(item(leads["repeats"], "table", LOAN)["columns"], "column", "principal_amt")


def test_a_coarser_source_and_what_the_document_says_are_facts_on_repetition(tmp_path) -> None:
    source = _document(BASE, ["loan_no"])
    found = _principal(_leads(_catalog(tmp_path), _terms(watch="按期展开，直接相加会重复"), source))
    assert found["attribute"] == PRINCIPAL
    assert found["coarser_source"] == {"column": f"{BASE}.principal_amt", "grain": ["loan_no"]}
    assert found["says"] == [{"from": "watch", "text": "按期展开，直接相加会重复"}]


def test_a_source_of_the_same_grain_or_several_sources_say_nothing(tmp_path) -> None:
    root = _catalog(tmp_path)
    same = _leads(root, _terms(), _document(BASE, ["loan_no", "term_no"]))
    several = _leads(root, _terms(source_columns=[f"{BASE}.a", f"{BASE}.b"]), _document(BASE, ["loan_no"]))
    for leads in (same, several):
        table = item(leads["repeats"], "table", LOAN)
        assert table["columns"] == [] and "principal_amt" in table["nothing_said_of"]


def test_a_join_whose_keys_cover_the_grain_is_no_lead(tmp_path) -> None:
    root = _catalog(tmp_path)

    def leads(keys):
        hop = {"rule": "p1", "keys": keys, "fan_out": "risk"}
        return _leads(root, _terms(), lookups={"tables": {LOAN: {"principal_amt": {"joined_in": [hop]}}}})

    assert _principal(leads(["loan_no"]))["joined_in"][0]["keys"] == ["loan_no"]
    assert item(leads(["loan_no", "term_no"])["repeats"], "table", LOAN)["columns"] == []


def test_one_grain_column_beside_a_technical_one_is_no_table_that_repeats(tmp_path) -> None:
    assert _leads(_catalog(tmp_path), _document(LOAN, ["loan_no", "etl_source"]))["repeats"] == []


def test_a_column_somebody_checked_is_not_listed_again(tmp_path) -> None:
    leads = _leads(_catalog(tmp_path, binding=lambda b: b.update(repeats_over=[])), _terms(watch="相加会重复"))
    assert "principal_amt" not in json.dumps(leads["repeats"])


def test_the_text_says_it_concludes_nothing_and_names_every_source(tmp_path) -> None:
    text = render_leads_markdown(_leads(_catalog(tmp_path), _terms(watch="相加会重复"), _document(BASE, ["loan_no"])))
    assert "None is a conclusion" in text
    assert f"放款金额 [table semantics: {LOAN}.principal_amt]" in text
    assert f"read from {BASE}.principal_amt, whose table has one row per loan_no [table semantics]" in text
    assert "相加会重复 [table semantics, watch]" in text


@pytest.mark.parametrize("meaning", ["本金的", "本金（元）：x", "本金 / 本-金"])
def test_a_wording_that_says_no_more_than_the_name_is_no_lead(tmp_path, meaning) -> None:
    assert _names(_leads(_catalog(tmp_path), _terms(meaning=meaning))) == []


def test_a_date_time_is_a_time(tmp_path) -> None:
    root = _catalog(tmp_path, lambda a: a.update(name="放款时间"))
    assert _names(_leads(root, _terms(meaning="放款日期时间"))) == []


def test_a_qualifier_the_name_carries_and_the_wording_drops_is_still_a_lead(tmp_path) -> None:
    root = _catalog(tmp_path, lambda a: a.update(name="本金（账单表）"))
    assert [w["text"] for w in _names(_leads(root, _terms(meaning="本金")))] == ["本金"]


def test_a_bracket_inside_a_name_does_not_cut_it_and_two_names_are_two_wordings(tmp_path) -> None:
    texts = [w["text"] for w in _names(_leads(_catalog(tmp_path), _terms(meaning="当期（最近一期）借款金额 / 借出金额：x")))]
    assert texts == ["当期借款金额", "借出金额"]


def test_a_wording_that_names_another_attribute_says_which(tmp_path) -> None:
    """The demo's disbursement has a 放款金额 of its own; the same concept's comes first."""
    leads = _leads(_catalog(tmp_path, second="放款金额"), _terms())
    (wording,) = _names(leads)
    assert wording["names_also"] == [{"id": PENALTY, "same_concept": True},
                                     {"id": "attr:disbursement.amount", "same_concept": False}]
    assert f"already names `{PENALTY}` of the same concept" in render_leads_markdown(leads)
    (tmp_path / "x").mkdir()
    assert "names_also" not in _names(_leads(_catalog(tmp_path / "x"), _terms(meaning="借出的钱")))[0]


def _loan_rows(leads: dict) -> dict:
    return item(leads["repeats"], "table", LOAN)


def test_a_grain_said_not_to_be_unique_warns_against_the_empty_list(tmp_path) -> None:
    for answer in ("no", "yes"):
        (tmp_path / answer).mkdir()
        document = _terms()
        document["summary"]["row"]["unique"] = answer
        leads = _leads(_catalog(tmp_path / answer), document)
        assert _loan_rows(leads)["grain_unique"] == answer
        assert ("write no empty list" in render_leads_markdown(leads)) is (answer == "no")


def test_columns_without_a_source_and_values_nobody_adds_are_listed_apart(tmp_path) -> None:
    (tmp_path / "a").mkdir()
    constant = _loan_rows(_leads(_catalog(tmp_path / "a"), _terms(source_columns=[], derivation="常量 0")))
    assert constant["no_source_column"] == ["principal_amt"] and "principal_amt" not in constant["nothing_said_of"]
    (tmp_path / "b").mkdir()
    rate = _loan_rows(_leads(_catalog(tmp_path / "b", lambda a: a.update(additivity="non_additive")), _terms()))
    assert rate["not_added_up"] == ["principal_amt"] and "principal_amt" not in rate["nothing_said_of"]


def test_look_alikes_say_what_one_row_of_their_tables_is(tmp_path) -> None:
    leads = _leads(_catalog(tmp_path), _terms())
    principal = item(leads["alike"][0]["attributes"], PRINCIPAL)
    assert {"table": LOAN, "one_row_per": ["loan_no", "term_no"]} in principal["rows"]
    assert f"{LOAN} has one row per loan_no, term_no" in render_leads_markdown(leads)


def test_comments_are_read_from_the_table_cards() -> None:
    cards = {"tables": [{"table": "spark.Demo.T", "columns": [{"name": "A", "comment": " 金额 "}, {"name": "b"}]}]}
    assert column_comments_of(cards) == {"demo.t": {"a": "金额"}}


def test_the_flag_writes_two_files_beside_an_unchanged_digest(tmp_path, capsys) -> None:
    docs = tmp_path / "docs"
    write_json(docs / f"{LOAN}.json", read_json(EXAMPLE) | {"table": LOAN})
    plain, led = tmp_path / "plain", tmp_path / "led"
    assert main(["catalog", "digest", str(docs), "--catalog", str(DEMO), "--out", str(plain)]) == 0
    assert main(["catalog", "digest", str(docs), "--catalog", str(DEMO), "--leads", "--out", str(led)]) == 0
    assert {p.name for p in led.iterdir()} - {p.name for p in plain.iterdir()} == {"answer-leads.json", "answer-leads.md"}
    for name in ("digest.json", "digest.md"):
        assert (plain / name).read_bytes() == (led / name).read_bytes()
    assert json.loads((led / "answer-leads.json").read_text("utf-8"))["doc_format"] == "catalog-leads/1"
    capsys.readouterr()
    assert main(["catalog", "digest", str(docs), "--leads", "--out", str(tmp_path / "x")]) == 2
    assert "--leads needs --catalog" in capsys.readouterr().err


# ---- what the platform measured of the row key ----------------------------------------------


def _measured(root: Path, document: dict, status: str, groups: int = 0) -> tuple[dict, str]:
    catalog = load_catalog(root)
    key = {LOAN: {"columns": ["loan_no"], "status": status, "duplicate_groups": groups}}
    leads = answering_leads(digest_tables([document], catalog), [document], catalog, measured=key)
    return leads, render_leads_markdown(leads)


def test_a_key_the_data_repeats_is_told_beside_what_the_semantics_says(tmp_path) -> None:
    document = _terms()
    document["summary"]["row"]["unique"] = "yes"
    leads, text = _measured(_catalog(tmp_path), document, "duplicates", 7)
    assert _loan_rows(leads)["measured"] == {"columns": ["loan_no"], "status": "duplicates", "duplicate_groups": 7}
    assert "7 group(s)" in text and "write no empty list" in text


def test_a_key_measured_unique_allows_the_empty_list_whatever_the_semantics_says(tmp_path) -> None:
    document = _terms()
    document["summary"]["row"]["unique"] = "no"
    leads, text = _measured(_catalog(tmp_path), document, "unique")
    assert "write no empty list" not in text and _loan_rows(leads)["rows_proven"] is True


@pytest.mark.parametrize("source,proven", [("proven", True), ("declared", False), ("inferred", False)])
def test_without_a_measurement_only_a_grain_the_sql_proves_allows_it(tmp_path, source: str, proven: bool) -> None:
    root = _catalog(tmp_path)
    mutate(root, "mapping/lending.yaml", lambda data: item(
        data["representations"], "table", LOAN)["grain"].update(source=source))
    leads = _leads(root, _terms())
    assert _loan_rows(leads)["rows_proven"] is proven
    assert ("write no empty list" in render_leads_markdown(leads)) is not proven


def test_one_grain_column_the_data_repeats_is_listed_and_is_nothing_to_write(tmp_path) -> None:
    document = _document(LOAN, ["loan_no"])
    (tmp_path / "a").mkdir()
    leads, text = _measured(_catalog(tmp_path / "a"), document, "duplicates", 3)
    assert _loan_rows(leads)["grain"] == ["loan_no"]
    assert "the grain misses a column" in text
    (tmp_path / "b").mkdir()
    assert _measured(_catalog(tmp_path / "b"), document, "unique")[0]["repeats"] == []


def test_a_catalog_grain_that_differs_from_the_semantics_is_told(tmp_path) -> None:
    """``repeats_over`` is checked against the catalog's grain: a column outside it is refused."""
    leads = _leads(_catalog(tmp_path), _terms())
    assert _loan_rows(leads)["catalog_grain"] == ["loan_no", "orig_loan_no"]  # both are bound to the loan's identifier
    assert "the catalog's grain: loan_no, orig_loan_no" in render_leads_markdown(leads)
    (tmp_path / "same").mkdir()
    root = _catalog(tmp_path / "same")
    mutate(root, "mapping/lending.yaml", lambda data: item(
        data["representations"], "table", LOAN)["grain"].update(extra=["term_no"]))
    assert "catalog_grain" not in _loan_rows(_leads(root, _terms()))


def test_the_same_measure_on_a_table_of_a_coarser_grain_is_told_by_table(tmp_path) -> None:
    root = _catalog(tmp_path)
    coarse = "demo_dwd.loan_once_df"

    def mapping(data):
        rep = copy.deepcopy(item(data["representations"], "table", LOAN))
        data["representations"].append({**rep, "table": coarse})

    mutate(root, "mapping/lending.yaml", mapping)
    leads = _leads(root, _terms(), _document(coarse, ["loan_no"]))
    assert _loan_rows(leads)["coarser_tables"] == [{"table": coarse, "grain": ["loan_no"], "columns": ["principal_amt", "penalty_amt"]}]
    assert f"also on {coarse}" in render_leads_markdown(leads)


# ---- a measure that holds no number ---------------------------------------------------------


def _profile(rows: int, **column) -> dict:
    return {"probe": {"rows": rows, "partitions": {"dt": "20260101"}},
            "columns": [{"column": "principal_amt", "null_rows": 0, "min": "0.00", "max": "0.00", **column}]}


@pytest.mark.parametrize("profile,held", [
    (_profile(9), "only 0"),
    (_profile(9, null_rows=4), "only 0 or empty"),
    (_profile(9, null_rows=9, min=None, max=None), "always empty"),
    (_profile(9, null_rows=5, empty_rows=4, min=None, max=None), "always empty"),
    (_profile(9, max="3.10"), None),
    (_profile(9, min="-1", max="0"), None),
    (_profile(9, min=None, max=None), None),  # not measured: nothing known
    (_profile(0, min=None, max=None), None),  # an empty partition says nothing of the column
    (_profile(9, min="a", max="a"), None),
])
def test_what_a_profile_shows_of_a_column_without_a_number(profile, held) -> None:
    found = columns_without_a_number({LOAN: profile})
    assert found == ({LOAN: {"principal_amt": {"held": held, "partition": "dt=20260101"}}} if held else {})


def test_a_look_alike_without_a_number_is_told_with_the_partition_it_was_measured_in(tmp_path) -> None:
    """Two measures of one name, one of them 0 on every table: who picks that column gets 0."""
    catalog, document = load_catalog(_catalog(tmp_path)), _terms()
    digest = digest_tables([document], catalog)
    held = {LOAN: {"principal_amt": {"held": "only 0", "partition": "dt=20260101"}}}
    leads = answering_leads(digest, [document], catalog, without_number=held)
    one, other = leads["alike"][0]["attributes"]
    where = {"column": f"{LOAN}.principal_amt", "held": "only 0", "partition": "dt=20260101"}
    assert one["without_number"] == [where] and "without_number" not in other
    assert f"no number on 1 of {len(one['columns'])} column(s): {LOAN}.principal_amt (only 0, dt=20260101)" in (
        render_leads_markdown(leads))
    plain = answering_leads(digest, [document], catalog)
    assert "without_number" not in json.dumps(plain)
