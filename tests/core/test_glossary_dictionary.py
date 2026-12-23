"""`glossary --dictionary`: an owner's code dictionary bound to columns by their values.

A dictionary (`code-dictionary/1`) names its sets by a business word, never by a table or
column. A column is a candidate for a set when one of its comments contains the set's name;
the set is bound only by the column's known values -- SQL literals and, with
`--table-profiles`, the measured values. Nothing is decided by a threshold: the set with
strictly the most values in common wins; a tie binds only when every tied set says the
same thing about those values.
"""

from __future__ import annotations

import copy

from scope_lineage.render.glossary_dictionary import apply_dictionary


def _set(group, layer, name, pairs):
    return {"group": group, "layer": layer, "name": name,
            "values": [{"value": v, "meaning": m} for v, m in pairs]}


DICTIONARY = {
    "doc_format": "code-dictionary/1",
    "source": {"file": "codes.csv", "sha256": "0" * 64, "rows": 9,
               "blank_value_rows": 0, "duplicate_rows": 0},
    "sets": [
        _set("9", "dwd", "交易场景", [("S01", "免息消费"), ("S02", "现金分期"), ("S07", "账单转分期")]),
        _set("48", "dwd", "交易场景", [("S01", "免息消费"), ("S02", "现金分期（分期）")]),
        _set("48", "ods", "交易场景", [("Cash", "取现")]),
        _set("5", "dwd", "出资模式", [("1", "自有"), ("2", "联合")]),
        _set("6", "dwd", "是否标志", [("是", "是"), ("否", "否")]),
        _set("7", "dwd", "渠道", [("A", "甲"), ("B", "乙")]),
        _set("8", "dwd", "渠道", [("A", "丙"), ("B", "乙")]),
    ],
    "definitions": [],
}


def _term(column, *comments):
    return {"column": column, "comments": [
        {"text": text, "tables": list(tables), "count": len(tables)} for text, tables in comments
    ]}


def _value(ref, value, meaning=None):
    column = ref.rpartition(".")[2]
    return {"column_ref": ref, "column": column, "value": value,
            "meaning": {"text": meaning} if meaning else None}


def _glossary():
    return {
        "doc_format": "glossary-json/1",
        "terms": [
            _term("trade_scene", ("交易场景", ["db.loan"])),
            _term("trade_sence", ("交易场景编码", ["db.bill"])),
            _term("capital_mode", ("出资模式", ["db.bill"])),
            _term("is_x", ("是否标志位", ["db.bill"])),
            _term("chan", ("渠道", ["db.bill"])),
            _term("note", ("交易场景说明", ["db.empty"])),
        ],
        "values": [
            _value("db.loan.trade_scene", "S01"),
            _value("db.loan.trade_scene", "S02", "现金分期"),
            _value("db.bill.trade_sence", "S01"),
            _value("db.bill.trade_sence", "S07"),
            _value("db.bill.capital_mode", "自有出资"),
            _value("db.bill.is_x", "Y"),
            _value("db.bill.is_x", "N"),
            _value("db.bill.chan", "A"),
            _value("db.bill.chan", "B"),
            {"column_ref": "subq:t1.trade_scene", "logical": True, "column": "trade_scene",
             "value": "S99", "meaning": None},
        ],
    }


def _applied(glossary=None, profiles=None):
    glossary = glossary or _glossary()
    apply_dictionary(glossary, copy.deepcopy(DICTIONARY), profiles or [])
    return glossary["dictionary_applied"]


def _bound(applied, ref):
    return next(item for item in applied["bound"] if item["column_ref"] == ref)


def test_the_set_with_strictly_most_shared_values_is_bound() -> None:
    bound = _bound(_applied(), "db.bill.trade_sence")
    assert (bound["set"]["group"], bound["set"]["layer"]) == ("9", "dwd")
    assert bound["overlap"] == "2/2"
    assert bound["values"] == [
        {"value": "S01", "meaning": "免息消费"}, {"value": "S07", "meaning": "账单转分期"},
    ]
    assert "agreeing" not in bound and bound["unlisted_values"] == []


def test_a_tie_whose_sets_agree_after_folding_is_bound_and_names_each_set() -> None:
    bound = _bound(_applied(), "db.loan.trade_scene")
    assert bound["set"]["group"] == "9" and bound["overlap"] == "2/2"
    assert bound["agreeing"] == [{"group": "48", "layer": "dwd", "name": "交易场景"}]


def test_a_tie_whose_sets_disagree_is_ambiguous_with_every_reading() -> None:
    applied = _applied()
    assert all(item["column_ref"] != "db.bill.chan" for item in applied["bound"])
    (item,) = [i for i in applied["ambiguous"] if i["column_ref"] == "db.bill.chan"]
    assert [(c["group"], c["meanings"]["A"]) for c in item["candidates"]] == [("7", "甲"), ("8", "丙")]


def test_no_shared_value_is_unbound_with_the_known_values() -> None:
    refs = {item["column_ref"]: item for item in _applied()["unbound"]}
    assert refs["db.bill.is_x"]["known_values"] == ["N", "Y"]
    assert refs["db.bill.is_x"]["candidates"] == [{"group": "6", "layer": "dwd", "name": "是否标志"}]
    assert "db.bill.capital_mode" in refs


def test_a_column_with_no_known_value_is_name_only() -> None:
    assert [item["column_ref"] for item in _applied()["name_only"]] == ["db.empty.note"]


def test_measured_values_count_and_values_outside_the_set_are_unlisted() -> None:
    profile = {"table": "db.loan", "columns": [{"column": "trade_scene", "values": {
        "complete": True, "items": [{"value": "S01", "count": 9}, {"value": "S20", "count": 1},
                                     {"value": "", "count": 4}]}}]}
    bound = _bound(_applied(profiles=[profile]), "db.loan.trade_scene")
    assert bound["overlap"] == "2/3" and bound["unlisted_values"] == ["S20"]


def test_a_dictionary_meaning_the_owner_contradicts_is_a_conflict_not_dropped() -> None:
    glossary = _glossary()
    glossary["values"][2]["meaning"] = {"text": "免息消费"}
    glossary["values"][3]["meaning"] = {"text": "账单分期"}
    assert _applied(glossary)["conflicts"] == [{
        "column_ref": "db.bill.trade_sence", "value": "S07",
        "dictionary": "账单转分期", "owner": "账单分期",
    }]


def test_one_group_bound_on_several_tables_is_a_family() -> None:
    (family,) = [f for f in _applied()["families"] if f["group"] == "9"]
    assert [c["column_ref"] for c in family["columns"]] == [
        "db.bill.trade_sence", "db.loan.trade_scene"]


def test_logical_columns_are_never_bound() -> None:
    applied = _applied()
    every = [item["column_ref"] for key in ("bound", "unbound", "ambiguous", "name_only")
             for item in applied[key]]
    assert not any(ref.startswith("subq:") for ref in every)


def test_the_block_records_the_dictionary_and_counts() -> None:
    applied = _applied()
    assert applied["source"]["file"] == "codes.csv"
    assert applied["summary"] == {"bound": 2, "ambiguous": 1, "unbound": 2, "name_only": 1,
                                  "conflicts": 0, "families": 1}


def test_the_same_inputs_give_the_same_block() -> None:
    assert _applied() == _applied()


def test_a_catalog_prefix_does_not_split_a_column_from_its_measurement() -> None:
    glossary = _glossary()
    for term in glossary["terms"]:
        for comment in term["comments"]:
            comment["tables"] = [f"cat.{table}" for table in comment["tables"]]
    for value in glossary["values"]:
        if not value.get("logical"):
            value["column_ref"] = f"cat.{value['column_ref']}"
    profile = {"table": "db.loan", "columns": [{"column": "trade_scene", "values": {
        "complete": True, "items": [{"value": "S20", "count": 1}]}}]}
    bound = _bound(_applied(glossary, [profile]), "db.loan.trade_scene")
    assert bound["overlap"] == "2/3" and bound["unlisted_values"] == ["S20"]


# ---------------------------------------------------------------- the command and the page

import json  # noqa: E402
from pathlib import Path  # noqa: E402

from scope_lineage.cli import main  # noqa: E402
from scope_lineage.render.glossary_markdown import render_glossary_markdown  # noqa: E402

from .table_semantics_demo import demo_packets  # noqa: E402


def _demo_dictionary(path: Path) -> Path:
    document = copy.deepcopy(DICTIONARY)
    document["sets"].append(_set("70", "dwd", "Gender", [("F", "female"), ("M", "male")]))
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def test_the_command_publishes_the_block_and_nothing_else_changes(tmp_path) -> None:
    work = tmp_path / "demo"
    demo_packets(work)
    plain, with_dict = tmp_path / "plain", tmp_path / "dict"
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", str(plain)]) == 0
    dictionary = _demo_dictionary(tmp_path / "codes.json")
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", str(with_dict),
                 "--dictionary", str(dictionary)]) == 0
    before = json.loads((plain / "glossary.json").read_text(encoding="utf-8"))
    after = json.loads((with_dict / "glossary.json").read_text(encoding="utf-8"))
    applied = after.pop("dictionary_applied")
    assert after == before
    assert list(applied)[:2] == ["source", "bound"]


def test_a_dictionary_that_explains_no_column_is_questioned(tmp_path, capsys) -> None:
    work = tmp_path / "demo"
    demo_packets(work)
    foreign = tmp_path / "codes.json"
    foreign.write_text(json.dumps({**DICTIONARY, "sets": [_set("1", "dwd", "仓库", [("W1", "甲仓")])]}), encoding="utf-8")
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", str(tmp_path / "o"),
                 "--dictionary", str(foreign)]) == 0
    assert "is this the dictionary of these tables" in capsys.readouterr().err


def test_profiles_need_the_dictionary_and_a_bad_dictionary_stops(tmp_path, capsys) -> None:
    work = tmp_path / "demo"
    demo_packets(work)
    out = str(tmp_path / "o")
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", out,
                 "--table-profiles", str(tmp_path)]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"doc_format": "code-dictionary/1"}), encoding="utf-8")
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", out,
                 "--dictionary", str(bad)]) == 2
    assert "bad.json" in capsys.readouterr().err


def test_the_page_lists_the_dictionary_only_when_it_was_read(tmp_path) -> None:
    work = tmp_path / "demo"
    demo_packets(work)
    assert main(["glossary", "--lineage", str(work / "lineage"), "--out", str(tmp_path / "g")]) == 0
    glossary = json.loads((tmp_path / "g" / "glossary.json").read_text(encoding="utf-8"))
    assert "码值字典" not in render_glossary_markdown(glossary)
    glossary["dictionary_applied"] = _applied()
    page = render_glossary_markdown(glossary)
    assert "## 码值字典" in page
    assert "`db.bill.trade_sence` | 9 dwd 交易场景 | 2/2" in page
    assert "`db.bill.chan`" in page and "同名分类说法不一" in page
    assert "| 9 交易场景 | dwd |" in page
