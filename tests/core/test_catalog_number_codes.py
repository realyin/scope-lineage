"""A stored code of four digits or more, written in a question, leads to its column; a year, a
date, an amount or a count written with the same digits does not."""

from __future__ import annotations

from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_number_codes import number_codes
from scope_lineage.render.catalog_search import search_catalog
from tests.core.test_catalog_read_values import _named, _read
from tests.core.test_catalog_value_usage import _demo


@pytest.mark.parametrize("text, codes", [
    ("6103产品的笔数", {"6103"}),
    ("产品6103和6110的笔数", {"6103", "6110"}),
    ("6103、6110,6120/6130的笔数", {"6103", "6110", "6120", "6130"}),
    ("产品编码：６１０３", {"6103"}),
    ("prod_cd=6103 的笔数", {"6103"}),
    ("2024年6103产品的笔数", {"6103"}),
    ("602144渠道的笔数", {"602144"}),
    # the unit's character opens another word
    ("6103个人客户", {"6103"}), ("6103分期产品", {"6103"}), ("6103日均余额", {"6103"}),
    ("6103月末余额", {"6103"}), ("6103余额", {"6103"}), ("6103多少笔", {"6103"}), ("6103笔均金额", {"6103"}), ("6103年化利率", {"6103"}),
    ("最近6103产品", {"6103"}), ("放款6103产品的笔数", {"6103"}),
])
def test_a_number_that_stands_as_a_code(text: str, codes: set) -> None:
    assert number_codes(text) == codes


@pytest.mark.parametrize("text", [
    "2024年的笔数", "2024的笔数", "截至20240131的笔数", "202401的笔数", "2024-01-31", "20240131093000的笔数",
    "5000元的订单", "5000 元", "5000万", "5000块", "5000.00", "1.2345", "¥5000", "5000rmb", "5000 RMB",
    "大于5000的订单", "超过5000的", "不低于5000", ">=5000", "5000以上的", "5000及以上", "5000左右", "5000多的",
    "1000到5000的", "1000-5000的", "1000~5000", "1000元至5000元",
    "金额5000的订单", "金额为5000", "余额等于5000的", "放款5000的订单",
    "5000笔", "5000个网点", "5000人", "5000天", "5000%",
    "123产品", "A6103产品", "6103A产品", "x_6103",
])
def test_a_year_an_amount_or_a_count_is_no_code(text: str) -> None:
    assert number_codes(text) == set()


@pytest.mark.parametrize("text", ["2008", " 2008 ", "编码2008的笔数", "代码为2008", "'2008'的笔数", "编码=2008"])
def test_a_year_is_a_code_where_the_text_says_so(text: str) -> None:
    assert number_codes(text) == {"2008"}


@pytest.fixture
def numbered(tmp_path: Path) -> dict:
    plain = build_ontology(load_catalog(_demo(tmp_path)))
    return _read(plain, [("6103", 500), ("5000", 300), ("2024", 100), ("610", 50), ("1", 9)], complete=True)


def test_the_code_names_its_column_and_ranks_it_first(numbered) -> None:
    hit = _named(numbered, "6103的有多少笔")
    assert hit["values_named"] == ["6103"] and "values_read" not in hit
    assert hit["id"] == search_catalog(numbered, "6103的有多少笔")["hits"][0]["id"]


@pytest.mark.parametrize("text", ["2024年退单有多少", "退单超过5000元的", "610退单", "1退单", "61030退单"])
def test_other_numbers_name_no_value(numbered, text: str) -> None:
    assert "values_named" not in _named(numbered, text)


def test_a_listed_code_names_its_code_set(tmp_path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path)))
    code_set = document["code_sets"][0]
    code_set["values"][0]["value"] = "6103"
    hits = search_catalog(document, "6103的笔数", kinds=["code_set"])["hits"]
    assert [(h["id"], h["values_named"]) for h in hits][:1] == [(code_set["id"], ["6103"])]
