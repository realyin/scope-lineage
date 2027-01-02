"""Measures close in meaning, side by side in ``catalog search``.

A search by words puts the column whose name reads like the question first, and that is
rarely the whole choice: the same name stands for different things on different concepts, and
the measure people use may be worded a little differently. When the text asks for a measure,
the result lists those close to it with what tells them apart, and decides nothing.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.render.catalog_search import named_objects, render_search_text, search_catalog

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
REPAID = "attr:repayment.amount"


def _document() -> dict:
    return json.loads(ONTOLOGY.read_text(encoding="utf-8"))


def _concept(document: dict, concept_id: str) -> dict:
    return next(c for c in document["concepts"] if c["id"] == concept_id)


def _add(document: dict, concept_id: str, key: str, name: str, definition: str = "", *,
         readers: int | None = None, category: str = "measure", table: str | None = None, **more) -> str:
    """One more attribute on a concept, in a table of its own; returns its id."""
    slug = concept_id.split(":", 1)[1]
    attribute_id = f"attr:{slug}.{key}"
    _concept(document, concept_id).setdefault("attributes", []).append({
        "id": attribute_id, "name": name, "definition": definition, "category": category,
        "type": "decimal(18,2)", "status": "drafted", "source": "llm", "evidence": [], **more})
    table = table or f"demo_dwd.dwd_{slug}_{key}_df"
    rep = next((r for r in document["representations"] if r["table"] == table), None)
    if rep is None:
        rep = {"table": table, "concept": concept_id, "kind": "core",
               "grain": {"identifiers": [], "extra": ["seq_no"], "source": "declared"}, "time": "snapshot",
               "scope": [], "table_status": "active", "bindings": [], "status": "drafted",
               "source": "llm", "evidence": []}
        document["representations"].append(rep)
    rep["bindings"].append({"column": key, "to": "attribute", "ref": attribute_id,
                            "status": "drafted", "source": "sql", "evidence": []})
    if readers is not None:
        evidence = document.setdefault("evidence", {}).setdefault("representations", {})
        evidence.setdefault(table, {})["platform_readers"] = readers
    return attribute_id


def _near(document: dict, text: str, **options) -> dict:
    return search_catalog(document, text, **options).get("like_measures") or {"measures": []}


def _ids(near: dict) -> list[str]:
    return [m["id"] for m in near["measures"]]


@pytest.fixture
def document() -> dict:
    return _document()


# ---------------------------------------------------------------- who is close


def test_the_same_name_on_another_concept_is_listed(document: dict) -> None:
    other = _add(document, "concept:loan", "repay_amt", "还款金额")
    near = _near(document, "上个月的还款金额一共多少")
    assert set(_ids(near)) == {REPAID, other}
    assert near["asked"] == ["还款金额"]


def test_a_name_worded_differently_is_listed_by_what_its_definition_says(document: dict) -> None:
    actual = _add(document, "concept:loan", "actual_amt", "实还金额", "该笔交易的实际还款金额。")
    near = _near(document, "上个月的还款金额一共多少")
    assert actual in _ids(near)
    why = next(m["why"] for m in near["measures"] if m["id"] == actual)
    assert why == "定义里写着「还款金额」"


def test_a_name_worded_differently_is_listed_by_the_concept_it_measures(document: dict) -> None:
    actual = _add(document, "concept:repayment", "actual_amt", "实还金额", "实际归还的数额。")
    assert actual in _ids(_near(document, "还款金额"))


def test_closeness_reads_both_ways(document: dict) -> None:
    _add(document, "concept:loan", "actual_amt", "实还金额", "该笔交易的实际还款金额。")
    assert REPAID in _ids(_near(document, "实还金额是多少"))


def test_english_names_end_in_a_word(document: dict) -> None:
    paid = _add(document, "concept:repayment", "paid", "Repayment amount (net)")
    other = _add(document, "concept:loan", "hist", "total repayment amount")
    lent = _add(document, "concept:loan", "lent", "lent amount")
    ids = _ids(_near(document, "what is the repayment amount by channel"))
    assert {paid, other} <= set(ids) and lent not in ids


def test_a_longer_name_with_the_asked_words_is_listed(document: dict) -> None:
    longer = _add(document, "concept:loan", "hist_amt", "历史累计还款金额")
    assert longer in _ids(_near(document, "还款金额"))


def test_measures_of_something_else_are_not_listed(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    days = _add(document, "concept:repayment", "late_days", "还款逾期天数")
    told = _add(document, "concept:loan", "repay_way", "还款金额说明", category="descriptive")
    ids = _ids(_near(document, "还款金额"))
    assert ids
    assert not {days, told, "attr:disbursement.amount", "attr:fee_waiver.amount", "attr:loan.principal"} & set(ids)


def test_a_bare_measure_word_needs_something_else_in_common(document: dict) -> None:
    """``金额`` says what kind of number, not which one."""
    _add(document, "concept:repayment", "fee_amt", "还款手续费金额")
    ids = _ids(_near(document, "还款的时候收的金额有多少"))
    assert ids and "attr:disbursement.amount" not in ids


def test_a_bare_word_the_catalog_names_a_concept_by_lists_all_that_measure_it(document: dict) -> None:
    concept = copy.deepcopy(_concept(document, "concept:repayment"))
    concept |= {"id": "concept:limit", "name": "额度", "attributes": []}
    document["concepts"].append(concept)
    used = _add(document, "concept:loan", "credit_lim", "信用额度", readers=90)
    ids = _ids(_near(document, "客户现在的额度一共有多少"))
    assert used in ids and "attr:borrower.credit_limit" in ids


def test_a_question_that_counts_things_lists_no_measure(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    for text in ("有多少个客户", "每个渠道有多少笔还款", "借款人", "loan_no"):
        assert "like_measures" not in search_catalog(document, text), text


def test_how_many_of_a_thing_is_not_how_much(document: dict) -> None:
    for key in ("settled", "cleared"):
        _add(document, "concept:customer", key, "入账数" + key, additivity="additive", readers=5,
             table="demo_dwd.dwd_customer_x_df")
    assert _ids(_near(document, "客户多少钱"))
    assert "like_measures" not in search_catalog(document, "客户有多少？")


def test_one_measure_alone_is_nothing_to_compare(document: dict) -> None:
    assert "like_measures" not in search_catalog(document, "还款金额")
    assert "意思相近" not in render_search_text(search_catalog(document, "还款金额"))


def test_a_deprecated_measure_is_not_offered(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    old = _add(document, "concept:loan", "old_amt", "还款金额", status="deprecated")
    assert old not in _ids(_near(document, "还款金额"))


def test_a_metric_or_a_column_name_leads_to_the_measures_like_it(document: dict) -> None:
    other = _add(document, "concept:loan", "rpy_total", "还款金额")
    assert set(_ids(_near(document, "rpy_total"))) == {REPAID, other}


def test_the_most_read_table_of_a_named_concept_offers_its_measures(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    table = "demo_dwd.dwd_lending_repaid_df"
    main = _add(document, "concept:repayment", "settled", "结算数", readers=80, table=table, additivity="additive")
    rate = _add(document, "concept:repayment", "rate", "折扣率", table=table, additivity="non_additive")
    assert main not in _ids(_near(document, "还款金额一共多少")), "nothing ties it to the text"
    document["metrics"].append({"id": "metric:settled_sum", "name": "结算合计", "on": "concept:repayment",
                                "measure": main, "aggregation": "sum", "status": "drafted"})
    near = _near(document, "还款金额一共多少")
    assert main in _ids(near) and rate not in _ids(near)
    assert next(m["why"] for m in near["measures"] if m["id"] == main) == "「还款」最常用的表上的度量，有指标用它"


def test_how_much_of_a_concept_without_a_measure_word_offers_its_measures(document: dict) -> None:
    _add(document, "concept:repayment", "settled", "结算数", additivity="additive", readers=5,
         table="demo_dwd.dwd_lending_repaid_df")
    _add(document, "concept:repayment", "cleared", "入账数", additivity="additive",
         table="demo_dwd.dwd_lending_repaid_df")
    assert len(_ids(_near(document, "上个月还款一共多少钱"))) == 2


# ------------------------------------------------------------ what is said of each


def test_each_measure_says_what_tells_it_apart(document: dict) -> None:
    other = _add(document, "concept:loan", "repay_amt", "还款金额", "借据上的还款。", readers=7)
    entry = next(m for m in _near(document, "还款金额")["measures"] if m["id"] == other)
    assert entry == {
        "id": other, "name": "还款金额", "definition": "借据上的还款。",
        "concept": {"id": "concept:loan", "name": "借据"}, "why": "同名",
        "column": "demo_dwd.dwd_loan_repay_amt_df.repay_amt", "row": "每个 seq_no 一行", "time": "snapshot",
        "readers": 7,
    }
    text = render_search_text(search_catalog(document, "还款金额"))
    assert f"还款金额 {other} — 借据上的还款。" in text
    assert "demo_dwd.dwd_loan_repay_amt_df.repay_amt（快照；7 个下游任务）；每个 seq_no 一行" in text
    assert "用得多不等于口径对" in text


def test_a_semantics_document_says_what_a_row_is(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    semantics = {"demo_dwd.dwd_loan_repay_amt_df": {"summary": {"row": {"text": "一笔借据在一天的累计还款。"}}}}
    entries = _near(document, "还款金额", semantics=semantics)["measures"]
    assert "一笔借据在一天的累计还款。" in [m.get("row") for m in entries]


def test_more_read_measures_come_first_and_the_list_says_what_it_leaves_out(document: dict) -> None:
    for n in range(14):
        _add(document, "concept:loan", f"amt_{n}", "还款金额", readers=n)
    used = _add(document, "concept:loan", "actual_amt", "实还金额", "实际还款金额。", readers=50)
    near = _near(document, "还款金额")
    assert near["total"] == 16 and len(near["measures"]) == 8 and near["more"] == 8
    assert _ids(near)[0] == "attr:loan.amt_13"
    assert used in _ids(near), "many of one name leave room for the others"
    assert "还有 8 个没列" in render_search_text(search_catalog(document, "还款金额"))
    assert near == _near(copy.deepcopy(document), "还款金额")


def test_a_name_that_adds_less_to_the_asked_word_comes_before_a_more_read_one(document: dict) -> None:
    """``提前还款手续费金额`` narrows the word asked; ``实还金额`` says it another way."""
    fee = _add(document, "concept:loan", "fee_amt", "提前还款手续费金额", readers=900)
    actual = _add(document, "concept:loan", "actual_amt", "实还金额", "实际还款金额。", readers=9)
    assert _ids(_near(document, "还款金额")) == [REPAID, actual, fee]


def test_the_words_of_its_own_concept_narrow_nothing(document: dict) -> None:
    fee = _add(document, "concept:fee_waiver", "waived", "已豁免还款金额")
    other = _add(document, "concept:loan", "hist", "历史还款金额", readers=90)
    assert _ids(_near(document, "还款金额")) == [REPAID, fee, other]


def test_a_formula_that_mentions_the_word_comes_last(document: dict) -> None:
    due = _add(document, "concept:loan", "due_fee", "应收费", "等于还款金额加剩余费用。", readers=900)
    longer = _add(document, "concept:loan", "hist_amt", "历史累计还款金额")
    assert _ids(_near(document, "还款金额")) == [REPAID, longer, due]


def test_a_particle_does_not_join_the_words_around_it(document: dict) -> None:
    _add(document, "concept:loan", "month_amt", "当月还款金额")
    _add(document, "concept:loan", "other_month", "其他月还款")
    assert _near(document, "11月的还款金额")["asked"] == ["还款金额"]
    assert _near(document, "还款的金额")["asked"] == ["还款金额"]


def test_a_scoped_search_compares_inside_the_scope(document: dict) -> None:
    a = _add(document, "concept:loan", "repay_a", "还款金额", table="demo_dwd.dwd_x_df")
    b = _add(document, "concept:loan", "repay_b", "还款金额", table="demo_dwd.dwd_x_df")
    assert set(_ids(_near(document, "还款金额", tables=["demo_dwd.dwd_x_df"]))) == {a, b}
    assert "like_measures" not in search_catalog(document, "还款金额", kinds=["table"])


# ----------------------------------------- synonyms, contrasts, repeats_over


def test_a_synonym_finds_its_attribute_as_a_concept_s_does(document: dict) -> None:
    wanted = _add(document, "concept:loan", "settled", "结算数", synonyms=["回款金额"])
    top = search_catalog(document, "回款金额", kinds=["attribute"])["hits"][0]
    assert top["id"] == wanted and "synonym" in top["matched_in"]
    assert top["named_as"] == ["回款金额"] and top["named_as_status"] == "drafted"
    assert "目录把「回款金额」登记为它的叫法（草拟，未确认）" in render_search_text(
        search_catalog(document, "回款金额"))
    assert [o["id"] for o in named_objects(document, ["回款金额"])] == [wanted]


def test_a_confirmed_synonym_is_said_without_a_mark(document: dict) -> None:
    _add(document, "concept:loan", "settled", "结算数", synonyms=["回款金额"], status="confirmed")
    assert "目录把「回款金额」登记为它的叫法\n" in render_search_text(search_catalog(document, "回款金额"))


def test_a_measure_registered_under_the_asked_name_is_compared(document: dict) -> None:
    other = _add(document, "concept:loan", "settled", "结算数", synonyms=["还款金额"])
    near = _near(document, "还款金额")
    assert next(m["why"] for m in near["measures"] if m["id"] == other) == "目录把「还款金额」登记为它的叫法（草拟，未确认）"


def test_a_registered_contrast_is_shown_and_brings_the_other_measure(document: dict) -> None:
    other = _add(document, "concept:loan", "settled", "结算数", status="confirmed")
    _add(document, "concept:loan", "repay_amt", "还款金额",
         contrasts=[{"with": other, "how": "这个含手续费，那个不含。"}])
    near = _near(document, "还款金额")
    assert other in _ids(near)
    entry = next(m for m in near["measures"] if m.get("contrasts"))
    assert entry["contrasts"] == [
        {"with": other, "name": "结算数", "how": "这个含手续费，那个不含。", "status": "drafted"}]
    text = render_search_text(search_catalog(document, "还款金额"))
    assert f"和 结算数（{other}）的区别：这个含手续费，那个不含。（草拟，未确认）" in text


def test_rows_that_repeat_one_amount_are_said(document: dict) -> None:
    _add(document, "concept:loan", "repay_amt", "还款金额")
    document["representations"][-1]["bindings"][-1]["repeats_over"] = ["term_no", "fee_type"]
    near = _near(document, "还款金额")
    entry = next(m for m in near["measures"] if "repeats_over" in m)
    assert entry["repeats_over"] == {"columns": ["term_no", "fee_type"], "status": "drafted"}
    text = render_search_text(search_catalog(document, "还款金额"))
    assert "只在 term_no、fee_type 上不同的几行存的是同一笔数，直接相加会重复（草拟，未确认）" in text


def test_without_the_new_fields_no_hit_changes(document: dict) -> None:
    plain = search_catalog(document, "罚息合计")
    _concept(document, "concept:loan")["attributes"][0]["synonyms"] = []
    assert search_catalog(document, "罚息合计") == plain
    assert "named_as_status" not in json.dumps(plain)
