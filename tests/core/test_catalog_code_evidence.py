"""``catalog build / validate --table-profiles``: measured code values beside the catalog.

A platform's export lists, for a low-cardinality column, every value it saw with its rows,
and the column's NULL and empty-string rows. For a bound column whose values are codes the
build files that measurement beside the binding (``evidence.bindings[...].measured``): each
value with its rows and share and whether the column's code sets list it, the values they do
not list, the listed values no row holds -- "none" only when every value was seen and the
measurement speaks of the whole table, otherwise "none in the partition read" -- and the
cells that split into several codes. NULL and empty rows are filed for any bound column.

``catalog validate`` then reports ``code_value_form_mismatch`` (error) when every value was
seen over the whole table and not one of them is a value the code sets list: the column
stores another form (meanings, say) than the catalog's codes. ``catalog context`` carries
the measurement into the column's fetch pack as facts.
"""

from __future__ import annotations

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence, profile_findings

from .catalog_demo import DEMO
from .test_packet_table_profiles import profile

LOAN = "demo_dwd.dwd_lending_loan_df"


def _values(name, values, complete=True, nulls=0, empty=0):
    return {"column": name, "type": "string", "null_rows": nulls, "empty_rows": empty, "distinct": len(values),
            "distinct_exact": True, "flags": [],
            "values": {"complete": complete, "items": [{"value": v, "count": n} for v, n in values]}}


def _document(*columns, partitions=("dt",), snapshot=True, units=True):
    doc = profile(LOAN, partitions=partitions)
    doc["probe"]["rows"] = 100
    doc["columns"] = list(columns)
    ontology = build_ontology(load_catalog(DEMO))
    if not snapshot:
        next(r for r in ontology["representations"] if r["table"] == LOAN)["time"] = "incremental"
    if not units:
        for attribute in (a for c in ontology["concepts"] for a in c.get("attributes") or []):
            attribute.pop("unit", None)
    return attach_profile_evidence(ontology, {LOAN: doc})


def _measured(document, column="loan_status"):
    return document["evidence"]["bindings"][f"{LOAN}.{column}"]["measured"]


def test_a_code_column_measurement_is_filed_beside_its_binding() -> None:
    measured = _measured(_document(_values("loan_status", [("1", 80), ("2", 15), ("7", 5)], nulls=3)))
    assert measured["code_sets"] == ["code:loan_status"]
    assert (measured["complete"], measured["covers"], measured["premise"]) == (True, "whole_table", "snapshot")
    assert measured["values"][0] == {"value": "1", "rows": 80, "share": 0.8, "listed": True}
    assert measured["unlisted_values"] == ["7"]
    assert measured["not_seen"] == {"values": ["3", "9"], "scope": "none"}
    assert (measured["null_rows"], measured["empty_rows"]) == (3, 0)


def test_unseen_values_are_none_only_where_the_measurement_speaks_of_the_whole_table() -> None:
    partial = _measured(_document(_values("loan_status", [("1", 80)]), snapshot=False))
    assert partial["covers"] == "partition_only"
    assert partial["not_seen"]["scope"] == "none_in_partition"
    topn = _measured(_document(_values("loan_status", [("1", 80)], complete=False)))
    assert "not_seen" not in topn and topn["unlisted_values"] == []


def test_nulls_are_filed_for_any_bound_column() -> None:
    document = _document({"column": "principal_amt", "type": "decimal", "null_rows": 4, "empty_rows": 0})
    assert document["evidence"]["bindings"][f"{LOAN}.principal_amt"]["nulls"] == {
        "null_rows": 4, "empty_rows": 0, "rows": 100, "covers": "whole_table", "premise": "snapshot",
        "as_of": profile(LOAN)["probe"]["data_date"]}


def _column_page(*columns, **more) -> str:
    return render_context_text(context_pack(_document(*columns, **more), {}, columns=[f"{LOAN}.principal_amt"]))


def test_a_blank_column_is_said_to_be_blank_with_the_rows_read() -> None:
    blank = {"column": "principal_amt", "type": "decimal", "null_rows": 60, "empty_rows": 40}
    page = _column_page(blank)
    assert "实测全空" in page and "共 100 行，NULL 60 行、空串 40 行" in page and "覆盖全表，按目录声明为快照" in page
    assert "别的分区没看" in _column_page(blank, snapshot=False)
    page = _column_page({**blank, "empty_rows": 39})
    assert "实测全空" not in page and "实测空值：NULL 60 行、空串 39 行，共 100 行" in page


def test_a_guessed_unit_is_shown_as_a_candidate_only_where_the_catalog_has_none() -> None:
    guess = {"value": "元", "source": "exporter_inference", "confidence": "high", "evidence": "本金"}
    column = {"column": "principal_amt", "type": "decimal", "null_rows": 0, "empty_rows": 0,
              "candidates": {"unit": guess}}
    assert "单位候选：元（导出方按列名、注释推测，没有确认）" in _column_page(column, units=False)
    assert "单位候选" not in _column_page(column)


def test_cells_holding_several_codes_are_counted() -> None:
    measured = _measured(_document(_values("loan_status", [("1", 50), ("2", 30), ("1|2", 15), ("1|8", 5)])))
    assert measured["multi_code"] == {"delimiter": "|", "values": 2, "pieces": 4, "pieces_known": 3,
                                      "unknown_pieces": ["8"]}


def test_a_column_storing_another_form_than_the_codes_is_an_error() -> None:
    document = _document(_values("loan_status", [("normal", 70), ("overdue", 30)]))
    [(level, finding)] = [f for f in profile_findings(document) if f[1].rule == "code_value_form_mismatch"]
    assert level == "error" and finding.at == f"{LOAN}.loan_status"
    assert "2 个与码值集的含义相同" in finding.message
    partial = _document(_values("loan_status", [("normal", 70)]), snapshot=False)
    assert not [f for f in profile_findings(partial) if f[1].rule == "code_value_form_mismatch"]
    overlap = _document(_values("loan_status", [("normal", 70), ("1", 30)]))
    assert not [f for f in profile_findings(overlap) if f[1].rule == "code_value_form_mismatch"]
    # digits like the codes, just not listed: an unlisted value, not another form
    same_form = _document(_values("loan_status", [("5", 70), ("6", 30)]))
    assert not [f for f in profile_findings(same_form) if f[1].rule == "code_value_form_mismatch"]


def test_the_fetch_pack_carries_the_measurement() -> None:
    document = _document(_values("loan_status", [("1", 80), ("2", 15), ("7", 5)], nulls=3))
    pack = context_pack(document, None, columns=[f"{LOAN}.loan_status"])
    [column] = pack["columns"]
    assert column["catalog"]["measured"]["unlisted_values"] == ["7"]
    text = render_context_text(pack)
    assert "实测（20260101，覆盖全表，按目录声明为快照）：'1' 80 行（80.0%）" in text
    assert "码值集没有的值（含义未知）：'7'" in text
    assert "码值集有、数据中没有：'3'、'9'" in text
    assert "NULL 3 行" in text


def test_the_pack_names_the_code_whose_meaning_a_stored_value_spells() -> None:
    document = _document(_values("loan_status", [("normal", 70), ("weird", 30)]))
    text = render_context_text(context_pack(document, None, columns=[f"{LOAN}.loan_status"]))
    assert "码值集没有、写的是码值集里的含义：'normal'（= '1'）" in text
    assert "码值集没有的值（含义未知）：'weird'" in text


def test_without_profiles_the_pack_says_nothing_measured() -> None:
    pack = context_pack(build_ontology(load_catalog(DEMO)), None, columns=[f"{LOAN}.loan_status"])
    assert "measured" not in pack["columns"][0]["catalog"]
    assert "实测" not in render_context_text(pack)
