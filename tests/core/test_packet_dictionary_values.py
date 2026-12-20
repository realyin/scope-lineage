"""A glossary built with ``--dictionary`` lays the bound sets beside the packet's columns.

``dictionary_values`` is the owner's code dictionary, bound to the column by shared values
(``glossary-json/1`` ``dictionary_applied.bound``). It ranks below what the owner confirmed
for this very column, so a value already in ``confirmed_values`` is not repeated; it is a
basis for a code value (check 3), and a value it explains should not stay 待确认 (check 12,
a warning: the binding is the tool's reading of the dictionary, not the owner's word).
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage.semantics import validate_document
from scope_lineage.semantics.packet_confirmed import Confirmed

from .catalog_demo import CORPUS
from .table_semantics_demo import DEMO_TABLE, demo_packets, example, pack, packet_of, write_json

LOAN = "demo_dwd.dwd_lending_loan_df"
SOURCE = "demo_ods.ods_core_customer_df"
SET = {"group": "9", "layer": "dwd", "name": "贷款状态"}


def _bound(ref: str, pairs, **extra) -> dict:
    return {"column_ref": ref, "set": SET, "overlap": f"{len(pairs)}/{len(pairs)}",
            "values": [{"value": v, "meaning": m} for v, m in pairs],
            "unlisted_values": [], **extra}


GLOSSARY = {
    "doc_format": "glossary-json/1",
    "values": [{"column_ref": f"{LOAN}.loan_status", "column": "loan_status", "value": "2",
                "meaning": {"text": "Overdue (owner)"}}],
    "dictionary_applied": {
        "source": {"file": "codes.csv"},
        "bound": [
            _bound(f"{LOAN}.loan_status", [("1", "Normal"), ("2", "Overdue"), ("3", "")]),
            _bound(f"{DEMO_TABLE}.gender_cd", [("X", "Other")]),
            _bound(f"{SOURCE}.verify_flag", [("0", "Not verified")]),
        ],
        "ambiguous": [], "unbound": [], "name_only": [], "conflicts": [], "families": [],
        "summary": {},
    },
}


def test_bound_values_reach_the_column_below_the_owners() -> None:
    confirmed = Confirmed(GLOSSARY)
    assert confirmed.dictionary(LOAN, "Loan_Status") == {"dictionary_values": [
        {"value": "1", "meaning": "Normal", "set": "9 dwd 贷款状态"},
    ]}
    assert confirmed.dictionary("demo_dwd.other", "loan_status") == {}  # 3: no meaning to give
    assert Confirmed({"values": []}).dictionary(LOAN, "loan_status") == {}


@pytest.fixture(scope="module")
def work(tmp_path_factory) -> Path:
    work = tmp_path_factory.mktemp("dictionary")
    demo_packets(work)
    write_json(work / "glossary.json", GLOSSARY)
    assert pack(CORPUS, work / "lineage", work / "dict", "--glossary", work / "glossary.json") == 0
    return work


def test_the_packet_and_its_markdown_carry_the_dictionary(work: Path) -> None:
    target = packet_of(work / "dict", LOAN)["target"]
    status = next(c for c in target["columns"] if c["name"] == "loan_status")
    assert status["dictionary_values"] == [{"value": "1", "meaning": "Normal", "set": "9 dwd 贷款状态"}]
    text = (work / "dict" / LOAN / "packet.md").read_text(encoding="utf-8")
    assert "字典码值" in text and "1=Normal（9 dwd 贷款状态）" in text
    assert "sources` 写 `dictionary`" in text


def test_without_the_block_no_key_appears(work: Path) -> None:
    plain = copy.deepcopy(GLOSSARY)
    del plain["dictionary_applied"]
    write_json(work / "plain.json", plain)
    assert pack(CORPUS, work / "lineage", work / "plain", "--glossary", work / "plain.json") == 0
    assert "dictionary_values" not in (work / "plain" / LOAN / "packet.json").read_text(encoding="utf-8")


@pytest.fixture
def packet(work: Path) -> dict:
    return copy.deepcopy(packet_of(work / "dict"))


def _doc_column(document: dict, name: str) -> dict:
    return next(column for column in document["columns"] if column["column"] == name)


def _issues(report: dict, check: str, status: str) -> list[dict]:
    return [f for f in report["failures"] if f["check"] == check and f["status"] == status]


def test_a_dictionary_value_is_a_basis_for_a_code_value(work: Path, packet: dict) -> None:
    document = example(work / "packets")
    _doc_column(document, "gender_cd")["code_values"].append(
        {"value": "X", "meaning": "Other", "sources": ["dictionary"]})
    assert _issues(validate_document(document, packet), "code_values", "fail") == []
    bare = copy.deepcopy(packet)
    for column in bare["target"]["columns"]:
        column.pop("dictionary_values", None)
    assert len(_issues(validate_document(document, bare), "code_values", "fail")) == 1


def test_a_value_the_dictionary_explains_left_pending_warns(work: Path, packet: dict) -> None:
    document = example(work / "packets")
    _doc_column(document, "verify_status")["code_values"][1].update(meaning="待确认", unconfirmed=True)
    (warning,) = _issues(validate_document(document, packet), "documented_meaning", "warn")
    assert "码值字典" in warning["message"] and "0 = Not verified" in warning["message"]
    assert "sources 写 dictionary" in warning["message"]
