"""``skills/scope-lineage-ontology/scripts/enum_csv_to_dictionary.py``: an owner's code
dictionary CSV (``序号,表分层,分类,ods枚举值,枚举说明``) becomes ``code-dictionary/1``."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "scope-lineage-ontology" / "scripts" / "enum_csv_to_dictionary.py"
SCHEMA = json.loads((ROOT / "scope_lineage" / "schemas" / "code-dictionary.schema.json").read_text(encoding="utf-8"))
HEADER = "序号,表分层,分类,ods枚举值,枚举说明\n"


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location("enum_csv_to_dictionary", SCRIPT)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def convert(module, tmp_path, body, header=HEADER):
    path = tmp_path / "codes.csv"
    path.write_text("\ufeff" + header + body, encoding="utf-8")
    out = tmp_path / "dictionary.json"
    code = module.main([str(path), str(out)])
    return code, (json.loads(out.read_text(encoding="utf-8")) if out.exists() else None)


def test_rows_become_one_set_per_group_and_layer(module, tmp_path) -> None:
    code, doc = convert(module, tmp_path, "1,ods表,Colour,R,red\n1,ods表,Colour,G,green\n1,dwd表,Colour,1,red\n")
    assert code == 0
    assert list(Draft7Validator(SCHEMA).iter_errors(doc)) == []
    assert doc["sets"] == [
        {"group": "1", "layer": "dwd", "name": "Colour", "values": [{"value": "1", "meaning": "red"}]},
        {"group": "1", "layer": "ods", "name": "Colour", "values": [{"value": "R", "meaning": "red"},
                                                                     {"value": "G", "meaning": "green"}]},
    ]
    assert doc["definitions"] == []


def test_blank_values_and_exact_duplicates_are_dropped_and_counted(module, tmp_path) -> None:
    _, doc = convert(module, tmp_path, "2,dwd表,Size,,\n2,dwd表,Size,S,small\n2,dwd表,Size,S,small\n")
    assert doc["sets"][0]["values"] == [{"value": "S", "meaning": "small"}]
    assert doc["source"]["blank_value_rows"] == 1 and doc["source"]["duplicate_rows"] == 1
    assert doc["source"]["rows"] == 3


def test_a_value_without_a_meaning_keeps_no_meaning_key(module, tmp_path) -> None:
    _, doc = convert(module, tmp_path, "3,dwd表,Mode,own,\n")
    assert doc["sets"][0]["values"] == [{"value": "own"}]


def test_a_set_with_a_condition_row_is_a_definition(module, tmp_path) -> None:
    body = ('4,ods表,Closed,"status=\'T\' AND paid IS NOT NULL",early\n'
            "4,ods表,Closed,status='F',normal\n"
            "4,dwd表,Closed,1,early\n")
    _, doc = convert(module, tmp_path, body)
    assert doc["definitions"] == [{"group": "4", "layer": "ods", "name": "Closed", "conditions": [
        {"text": "status='T' AND paid IS NOT NULL", "meaning": "early"},
        {"text": "status='F'", "meaning": "normal"}]}]
    assert [s["layer"] for s in doc["sets"]] == ["dwd"]


@pytest.mark.parametrize("text", ["kind in ('A','B')", "a <> 1", "x IS NULL", "y like 'Z%'"])
def test_condition_shapes_are_recognised(module, text) -> None:
    assert module.is_condition(text)


@pytest.mark.parametrize("text", ["MCEI", "S0101", "1-60", "其他", "PB_x", "|A10|"])
def test_plain_codes_are_not_conditions(module, text) -> None:
    assert not module.is_condition(text)


def test_one_value_with_two_meanings_keeps_both(module, tmp_path) -> None:
    _, doc = convert(module, tmp_path, "5,dwd表,Kind,K,first\n5,dwd表,Kind,K,second\n")
    assert doc["sets"][0]["values"] == [{"value": "K", "meaning": "first", "other_meanings": ["second"]}]


def test_a_wrong_header_stops_with_exit_two(module, tmp_path, capsys) -> None:
    code, doc = convert(module, tmp_path, "1,a,b,c,d\n", header="id,layer,name,value,meaning\n")
    assert code == 2 and doc is None
    assert "header" in capsys.readouterr().err


def test_a_quoted_value_spanning_lines_stays_one_row(module, tmp_path) -> None:
    _, doc = convert(module, tmp_path, '6,ods表,Open,"a = 1\nor b = 2",x\n6,ods表,Open,其他,y\n')
    assert doc["definitions"][0]["conditions"] == [{"text": "a = 1\nor b = 2", "meaning": "x"}, {"text": "其他", "meaning": "y"}]
    assert doc["source"]["rows"] == 2
