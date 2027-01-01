"""Numbers of four digits or more in a question: the words beside one and the values the columns
store tell a code from a year, an amount or a count; what they do not tell is said, not guessed."""

from __future__ import annotations

from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_number_codes import names_column, numbers_in
from scope_lineage.render.catalog_search import render_search_text, search_catalog
from tests.core.test_catalog_read_values import _named, _read
from tests.core.test_catalog_value_usage import _demo


def _verdicts(text: str) -> dict:
    return {n.number: n.verdict for n in numbers_in(text)}


@pytest.mark.parametrize("text, codes", [
    ("6103的笔数", {"6103"}), ("产品6103和6110的笔数", {"6103", "6110"}),
    ("6103、6110,6120/6130的笔数", {"6103", "6110", "6120", "6130"}),
    ("产品编码：６１０３", {"6103"}), ("prod_cd=6103 的笔数", {"6103"}), ("602144渠道的笔数", {"602144"}),
    ("0100的笔数", {"0100"}), ("10000000的笔数", {"10000000"}),  # no amount is written so
    ("2008", {"2008"}), ("'2008'的笔数", {"2008"}), ("编码2008的笔数", {"2008"}), ("代码为5000", {"5000"}),
    # the unit's character opens another word
    ("6103个人客户", {"6103"}), ("6103分期产品", {"6103"}), ("6103日均余额", {"6103"}),
    ("6103月末余额", {"6103"}), ("6103余额", {"6103"}), ("6103多少笔", {"6103"}), ("6103年化利率", {"6103"}),
    ("最近6103产品", {"6103"}), ("放款6103产品的笔数", {"6103"}), ("6103笔均金额", {"6103"}),
])
def test_a_number_that_stands_as_a_code(text: str, codes: set) -> None:
    assert _verdicts(text) == dict.fromkeys(codes, "code")


@pytest.mark.parametrize("text", [
    "2024年的笔数", "2024-01-31", "5000元的订单", "5000 元", "5000万", "5000块", "5000.00", "1.2345", "¥5000",
    "5000rmb", "5000 RMB", "大于5000的订单", "超过5000的", "不低于5000", ">=5000", "5000以上的", "5000及以上",
    "5000左右", "5000多的", "1000到5000的", "1000-5000的", "1000~5000", "1000元至5000元", "5000和8000元的",
    "金额5000的订单", "金额为5000", "余额等于5000的", "放款5000的订单", "5000笔", "5000个网点", "5000人", "5000天",
    "5000%", "123产品", "A6103产品", "6103A产品", "x_6103",
])
def test_a_measured_or_dated_number_is_no_code(text: str) -> None:
    assert not {"code", "amount", "date"} & set(_verdicts(text).values())


@pytest.mark.parametrize("text, verdict", [
    ("5000的订单", "amount"), ("订单5000", "amount"), ("2024的笔数", "date"), ("截至20240131的笔数", "date"),
    ("202401的笔数", "date"), ("2001产品", "date"), ("5000产品", "amount"),
])
def test_what_the_text_alone_does_not_tell(text: str, verdict: str) -> None:
    assert list(_verdicts(text).values()) == [verdict]


@pytest.mark.parametrize("text, name", [
    ("2001产品", "产品编码"), ("2001产品", "申请产品代码"), ("2001 产品的笔数", "产品编号（马上）"), ("产品2001", "产品号"),
    ("产品编码2001", "产品代码"), ("产品号为2001", "产品编码"), ("2001号产品", "产品编码"), ("2001这个产品", "产品编码"),
    ("2001、2002这两个合作方", "合作方ID"), ("渠道2002和2001的笔数", "二级渠道"), ("5000产品", "产品编码"),
    ("1000人群", "人群编码"),
])
def test_the_word_beside_it_names_the_column(text: str, name: str) -> None:
    assert all(names_column(n, [name]) for n in numbers_in(text))


@pytest.mark.parametrize("text, name", [
    ("2001产品", "二级渠道"), ("2001的产品", "产品编码"), ("2001年产品", "产品编码"), ("1000个产品", "产品编码"),
    ("产品5000元", "产品编码"), ("超过5000产品", "产品编码"), ("6103产品5000的订单", "产品编码"),
    ("5000客户", "客户类型"), ("2001", "编码"),
])
def test_it_does_not(text: str, name: str) -> None:
    assert not names_column(numbers_in(text)[-1], [name])


# ------------------------------------------------------------ in a search


@pytest.fixture
def numbered(tmp_path: Path) -> dict:
    """The column stores a plain code, one that reads as an amount and one that reads as a year."""
    document = build_ontology(load_catalog(_demo(tmp_path, name="退单编码")))
    return _read(document, [("6103", 500), ("5000", 300), ("2001", 100), ("610", 50), ("1", 9)], complete=True)


@pytest.mark.parametrize("text, value", [
    ("6103的有多少笔", "6103"), ("2001退单有多少笔", "2001"), ("5000退单有多少笔", "5000"),
    ("退单编码2001有多少笔", "2001"), ("2001年的6103有多少笔", "6103"),
])
def test_the_code_names_its_column_and_ranks_it_first(numbered, text: str, value: str) -> None:
    hit = _named(numbered, text)
    result = search_catalog(numbered, text)
    assert hit["values_named"] == [value] and "values_read" not in hit
    assert hit["id"] == result["hits"][0]["id"] and "numbers_unclear" not in result


@pytest.mark.parametrize("text", ["2001年退单有多少", "退单超过5000元的", "610退单", "1退单", "61030退单", "2024退单",
                                  "8000的退单"])
def test_other_numbers_name_no_value_and_raise_no_question(numbered, text: str) -> None:
    assert "values_named" not in _named(numbered, text)
    assert "numbers_unclear" not in search_catalog(numbered, text)


@pytest.mark.parametrize("text, number, reads_as, word", [
    ("5000的合同", "5000", "amount", "金额"), ("2001的合同", "2001", "date", "年份或日期")])
def test_a_stored_number_the_text_leaves_open_is_asked_about(numbered, text, number, reads_as, word) -> None:
    result = search_catalog(numbered, text)
    (unclear,) = result["numbers_unclear"]
    assert (unclear["number"], unclear["reads_as"]) == (number, reads_as)
    assert [c["name"] for c in unclear["stored_in"]] == ["退单编码"]
    assert not any(h.get("values_named") for h in result["hits"])
    line = next(x for x in render_search_text(result).splitlines() if f"「{number}」" in x)
    assert word in line and "退单编码" in line and "问提问者" in line


def test_the_named_column_keeps_the_others_out(numbered) -> None:
    code_set = numbered["code_sets"][0]
    code_set["values"][0]["value"] = "2001"
    hits = search_catalog(numbered, "2001退单的笔数", limit=50)["hits"]
    assert [h["name"] for h in hits if h.get("values_named")] == ["退单编码"]


def test_a_listed_code_names_its_code_set(tmp_path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path)))
    code_set = document["code_sets"][0]
    code_set["values"][0]["value"] = "6103"
    hits = search_catalog(document, "6103的笔数", kinds=["code_set"])["hits"]
    assert [(h["id"], h["values_named"]) for h in hits][:1] == [(code_set["id"], ["6103"])]
