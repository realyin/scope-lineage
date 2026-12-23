"""``catalog query``: short answers from a built ontology.json, for a person or an agent.

Every query runs against the recorded demo document (built over the demo corpus, so the
evidence is there too) -- the same file ``test_catalog_pages`` pins byte for byte.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.cli import main
from scope_lineage.render.catalog_query import QUERY_KINDS, query_catalog, render_query_text

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(ONTOLOGY.read_text(encoding="utf-8"))


def _one(document: dict, kind: str, term: str) -> dict:
    result = query_catalog(document, kind, term)
    assert result["query"] == {"kind": kind, "term": term}
    assert len(result["matches"]) == 1, result["matches"]
    return result["matches"][0]


def test_the_query_kinds() -> None:
    assert QUERY_KINDS == (
        "concept",
        "table",
        "column",
        "identifier",
        "attribute",
        "related",
        "carriers",
        "scope",
        "readers",
        "value",
    )


# ---------------------------------------------------------------- concept


@pytest.mark.parametrize(
    ("term", "matched_by"),
    [
        ("concept:customer", "id"),
        ("客户", "name"),
        ("用户", "synonym"),
    ],
)
def test_a_concept_is_found_by_id_name_or_synonym(
    document: dict, term: str, matched_by: str
) -> None:
    match = _one(document, "concept", term)

    assert match["id"] == "concept:customer"
    assert match["matched_by"] == matched_by


def test_a_concept_is_found_by_a_term_too(document: dict) -> None:
    match = _one(document, "concept", "对客借据")

    assert match["id"] == "concept:loan"


def test_a_concept_answer_is_its_identity_attributes_and_tables(document: dict) -> None:
    match = _one(document, "concept", "客户")

    assert match["kind"] == "entity"
    assert match["domain"] == {"id": "domain:party", "name": "客户与账户"}
    assert match["identifiers"] == [
        {"id": "id:customer_id", "name": "客户号", "primary": True},
        {"id": "id:verified_customer_no", "name": "认证客户号", "primary": False},
    ]
    assert [a["id"] for a in match["attributes"]] == [
        "attr:customer.gender",
        "attr:customer.registered_at",
        "attr:customer.verification_status",
    ]
    assert match["states"] == ["未认证", "已认证"]
    assert match["tables"] == [
        {"table": "demo_dwd.dwd_party_customer_ext_df", "kind": "extension"},
        {"table": "demo_dwd.dwd_party_customer_info_df", "kind": "core"},
    ]
    assert match["page"] == "concepts/customer.md"


def test_a_concept_answer_carries_the_pages_overview(document: dict) -> None:
    from scope_lineage.render.catalog_overview import concept_overview
    from scope_lineage.render.catalog_view import CatalogView

    match = _one(document, "concept", "客户")

    assert match["overview"] == concept_overview(CatalogView(document), "concept:customer")
    assert match["overview"]["carriers"] == {"tables": 4, "domains": 2}


def test_nothing_matches_an_unknown_concept(document: dict) -> None:
    assert query_catalog(document, "concept", "供应商")["matches"] == []


# ------------------------------------------------------------------ table


def test_a_table_answer_says_what_it_carries_and_what_each_column_points_at(document: dict) -> None:
    match = _one(document, "table", "spark_catalog.demo_dwd.dwd_lending_loan_df")

    assert match["table"] == "demo_dwd.dwd_lending_loan_df"
    assert match["concept"] == {"id": "concept:loan", "name": "借据"}
    assert match["kind"] == "core"
    columns = {c["column"]: c for c in match["columns"]}
    assert {key: columns["loan_no"][key] for key in ("to", "ref", "ref_name")} == {
        "to": "identifier",
        "ref": "id:loan_no",
        "ref_name": "借据号",
    }
    assert columns["principal_amt"]["evidence"]["sources"] == [
        "demo_ods.ods_loan_contract_df.principal"
    ]
    assert columns["loan_status"]["code_map"] == {"1": "normal", "2": "overdue", "3": "settled"}
    assert columns["dt"] == {"column": "dt", "to": "technical"}
    assert match["evidence"]["producing_tasks"] == ["dwd_lending_loan_daily"]


def test_a_table_answer_carries_its_notes_comment_and_how_to_read_it(document: dict) -> None:
    loan = _one(document, "table", "demo_dwd.dwd_lending_loan_df")
    history = _one(document, "table", "demo_dwd.dwd_lending_loan_status_his")

    assert loan["notes"].startswith("A renewal loan names the loan it renews")
    assert loan["evidence"]["table_comment"] == "Loan snapshot"
    assert loan["usage"] == "按单个 dt 分区取数"
    assert history["usage"].startswith("按有效期窗口取数（start_date ≤ 查询日 < end_date")


def test_the_table_text_says_what_the_table_is_and_how_to_read_it(document: dict) -> None:
    text = render_query_text(query_catalog(document, "table", "demo_dwd.dwd_lending_loan_df"))

    assert "  时间语义：快照；按单个 dt 分区取数" in text
    assert "  说明：表注释 Loan snapshot；备注 A renewal loan" in text


def test_a_table_answer_carries_its_scope_and_the_rules_citing_it(document: dict) -> None:
    match = _one(document, "table", "demo_dwd.dwd_party_customer_info_df")
    text = render_query_text(query_catalog(document, "table", "demo_dwd.dwd_party_customer_info_df"))

    assert [c["id"] for c in match["constraints"]] == ["cons:active_customers_only"]
    assert (
        "  记录范围：only customers whose customer_status is active；"
        "注销客户不入表（is_cancelled = 1 的行被过滤）"
    ) in text
    assert "  规则：cons:active_customers_only（业务规则）customer counts read only rows" in text


def test_a_table_the_catalog_does_not_map_matches_nothing(document: dict) -> None:
    assert query_catalog(document, "table", "demo_ods.ods_loan_contract_df")["matches"] == []


# ----------------------------------------------------------------- column


def test_a_column_answer_names_the_attribute_and_its_concept(document: dict) -> None:
    match = _one(document, "column", "demo_dwd.dwd_party_customer_info_df.gender_cd")

    assert match["to"] == "attribute"
    assert match["ref"] == "attr:customer.gender"
    assert match["ref_name"] == "性别"
    assert match["concept"] == {"id": "concept:customer", "name": "客户"}
    assert match["code_map"] == {"F": "female", "M": "male", "U": "unknown"}


def test_a_column_bound_to_an_identifier(document: dict) -> None:
    match = _one(document, "column", "x.demo_dwd.dwd_lending_repayment_di.loan_no")

    assert match["table"] == "demo_dwd.dwd_lending_repayment_di"
    assert (match["to"], match["ref"]) == ("foreign_identifier", "id:loan_no")
    assert match["concept"] == {"id": "concept:loan", "name": "借据"}


def test_a_denormalised_column_names_the_other_concept_and_its_via(document: dict) -> None:
    match = _one(document, "column", "demo_dwd.dwd_lending_loan_df.customer_gender_cd")

    assert (match["to"], match["ref"], match["via"]) == (
        "foreign_attribute",
        "attr:customer.gender",
        "customer_id",
    )
    assert match["concept"] == {"id": "concept:customer", "name": "客户"}


def test_the_table_text_shows_denormalised_and_self_referencing_columns(document: dict) -> None:
    text = render_query_text(query_catalog(document, "table", "demo_dwd.dwd_lending_loan_df"))

    assert "  - customer_gender_cd → 冗余属性 性别 attr:customer.gender of 客户（经 customer_id）" in text
    assert "  - orig_loan_no → 外部标识符 借据号 id:loan_no（自关联：renews rel:loan_renews_loan）" in text


@pytest.fixture(scope="module")
def other_instance(tmp_path_factory) -> dict:
    """The demo plus ``orig_loan_status``: the renewed loan's status, via ``orig_loan_no``."""
    from scope_lineage.catalog import build_ontology, load_catalog

    from .catalog_demo import bind_another_instances_attribute, copy_demo

    root = copy_demo(tmp_path_factory.mktemp("other_instance"))
    bind_another_instances_attribute(root)
    return build_ontology(load_catalog(root))


def test_another_instances_attribute_says_so_in_the_column_answer(other_instance: dict) -> None:
    match = _one(other_instance, "column", "demo_dwd.dwd_lending_loan_df.orig_loan_status")

    assert (match["to"], match["ref"], match["via"]) == (
        "foreign_attribute",
        "attr:loan.loan_status",
        "orig_loan_no",
    )
    assert match["concept"] == {"id": "concept:loan", "name": "借据"}
    assert match["other_instance"] is True
    assert "other_instance" not in _one(
        other_instance, "column", "demo_dwd.dwd_lending_loan_df.customer_gender_cd"
    )


def test_another_instances_attribute_in_the_table_and_attribute_text(
    other_instance: dict,
) -> None:
    line = (
        "orig_loan_status → 冗余属性 借据状态 attr:loan.loan_status of 借据"
        "（同一借据的另一条记录，经 orig_loan_no）"
    )
    table = render_query_text(query_catalog(other_instance, "table", "demo_dwd.dwd_lending_loan_df"))
    attribute = render_query_text(query_catalog(other_instance, "attribute", "attr:loan.loan_status"))

    assert f"  - {line}" in table
    assert f"  - demo_dwd.dwd_lending_loan_df.{line}" in attribute
    assert "customer_gender_cd → 冗余属性 性别 attr:customer.gender of 客户（经 customer_id）" in table


def test_a_self_referencing_column_names_its_relation(document: dict) -> None:
    match = _one(document, "column", "demo_dwd.dwd_lending_loan_df.orig_loan_no")

    assert match["self_relations"] == [{"id": "rel:loan_renews_loan", "name": "renews"}]


def test_a_column_naming_its_self_relation_answers_with_that_one_only(tmp_path: Path) -> None:
    from scope_lineage.catalog import build_ontology, load_catalog

    from .catalog_demo import SECOND_SELF_RELATION, add_second_self_relation, copy_demo

    root = copy_demo(tmp_path)
    add_second_self_relation(root, root_loan_no=SECOND_SELF_RELATION)
    built = build_ontology(load_catalog(root))

    named = _one(built, "column", "demo_dwd.dwd_lending_loan_df.root_loan_no")
    unnamed = _one(built, "column", "demo_dwd.dwd_lending_loan_df.orig_loan_no")

    assert named["self_relations"] == [{"id": SECOND_SELF_RELATION, "name": "descends from"}]
    # a column naming no relation goes under every self relation, as before
    assert [r["id"] for r in unnamed["self_relations"]] == [
        SECOND_SELF_RELATION,
        "rel:loan_renews_loan",
    ]


def test_a_column_the_catalog_only_spells_is_answered_by_the_spelling(document: dict) -> None:
    match = _one(document, "column", "demo_ods.ods_core_customer_df.cust_no")

    assert match == {
        "table": "demo_ods.ods_core_customer_df",
        "column": "cust_no",
        "spelling_of": {"id": "id:customer_id", "name": "客户号"},
    }


def test_table_and_column_names_ignore_case(document: dict) -> None:
    table = _one(document, "table", " DEMO_DWD.DWD_Lending_Loan_DF ")
    column = _one(document, "column", "DEMO_DWD.DWD_PARTY_CUSTOMER_INFO_DF.GENDER_CD")
    spelled = _one(document, "column", "Demo_Ods.Ods_Core_Customer_Df.CUST_NO")

    assert table["table"] == "demo_dwd.dwd_lending_loan_df"
    assert (column["table"], column["ref"]) == (
        "demo_dwd.dwd_party_customer_info_df",
        "attr:customer.gender",
    )
    assert spelled["table"] == "demo_ods.ods_core_customer_df"
    assert spelled["spelling_of"]["id"] == "id:customer_id"
    assert _one(document, "identifier", "CUST_NO")["id"] == "id:customer_id"


# ------------------------------------------------------------- identifier


def test_an_identifier_by_name_lists_where_it_is_bound(document: dict) -> None:
    match = _one(document, "identifier", "借据号")

    assert match["id"] == "id:loan_no"
    assert match["identifies"] == {"id": "concept:loan", "name": "借据"}
    assert {
        "table": "demo_dwd.dwd_lending_repayment_di",
        "column": "loan_no",
        "to": "foreign_identifier",
    } in (match["bound_columns"])


def test_an_identifier_by_a_spelling(document: dict) -> None:
    match = _one(document, "identifier", "cust_no")

    assert match["id"] == "id:customer_id"
    assert match["matched_by"] == "spelling"


# -------------------------------------------------------------- attribute


def test_an_attribute_lists_the_table_columns_it_lands_in(document: dict) -> None:
    match = _one(document, "attribute", "性别")

    assert match["concept"] == {"id": "concept:customer", "name": "客户"}
    assert match["code_set"]["values"][0] == {
        "value": "F",
        "meaning": "female",
        "retired": False,
        "unconfirmed": False,
    }
    assert [(c["table"], c["column"], c["to"]) for c in match["columns"]] == [
        ("demo_dwd.dwd_lending_borrower_df", "gender_cd", "attribute"),
        ("demo_dwd.dwd_lending_loan_df", "customer_gender_cd", "foreign_attribute"),
        ("demo_dwd.dwd_party_customer_info_df", "gender_cd", "attribute"),
    ]


def test_an_attribute_by_a_term(document: dict) -> None:
    match = _one(document, "attribute", "罚息")

    assert match["id"] == "attr:loan.overdue_penalty"
    assert match["columns"][0]["derivation"] == "sum of the daily penalty accruals up to dt"


def test_an_attribute_text_marks_a_code_value_whose_meaning_is_not_confirmed(
    document: dict,
) -> None:
    text = render_query_text(query_catalog(document, "attribute", "借据状态"))

    assert "  码值：1=normal；2=overdue；3=settled；9（含义待确认：疑似核销）" in text


# --------------------------------------------------------------- carriers


def test_carriers_are_every_table_holding_the_concepts_identifier(document: dict) -> None:
    match = _one(document, "carriers", "渠道")

    assert match["concept"] == {"id": "concept:channel", "name": "渠道"}
    assert match["identifiers"] == [{"id": "id:channel_code", "name": "渠道编码"}]
    assert [(t["table"], t["concept"]["id"]) for t in match["tables"]] == [
        ("demo_dwd.dwd_party_account_map_df", "concept:app_account"),
        ("demo_dws.dws_lending_loan_summary_1d", "concept:loan"),
    ]
    assert match["tables"][0]["columns"] == [
        {
            "column": "channel_code",
            "identifier": {"id": "id:channel_code", "name": "渠道编码"},
            "to": "foreign_identifier",
        }
    ]


def test_a_self_referencing_carrier_column_says_so(document: dict) -> None:
    match = _one(document, "carriers", "concept:loan")

    loan = [t for t in match["tables"] if t["table"] == "demo_dwd.dwd_lending_loan_df"][0]
    assert [(c["column"], c.get("self_reference", False)) for c in loan["columns"]] == [
        ("loan_no", False),
        ("orig_loan_no", True),
    ]


def test_the_carriers_text(document: dict) -> None:
    text = render_query_text(query_catalog(document, "carriers", "渠道"))

    assert text.splitlines()[0] == "带 渠道 concept:channel 标识的表（渠道编码 id:channel_code）"
    assert (
        "  - demo_dwd.dwd_party_account_map_df（应用账户）：channel_code → 外部标识符 渠道编码"
        in text
    )


def test_a_role_has_no_carriers_of_its_own(document: dict) -> None:
    match = _one(document, "carriers", "借款人")
    text = render_query_text(query_catalog(document, "carriers", "借款人"))

    assert match["identifiers"] == [] and match["tables"] == []
    assert "角色没有自己的标识符" in text and "客户" in text


# ---------------------------------------------------------------- related


def test_related_is_the_one_hop_neighbourhood(document: dict) -> None:
    match = _one(document, "related", "借据")

    relations = {r["id"]: r for r in match["relations"]}
    assert relations["rel:borrower_owes_loan"]["reading"] == "借据 is owed by 借款人"
    assert relations["rel:borrower_owes_loan"]["other"] == {
        "id": "concept:borrower",
        "name": "借款人",
    }
    assert relations["rel:borrower_owes_loan"]["joins"] == 1
    assert [e["event"]["id"] for e in match["events"]] == [
        "concept:disbursement",
        "concept:fee_waiver",
        "concept:repayment",
    ]
    assert match["roles"] == []
    assert [t["table"] for t in match["tables"]] == [
        "demo_dwd.dwd_lending_loan_df",
        "demo_dwd.dwd_lending_loan_status_his",
        "demo_dws.dws_lending_loan_summary_1d",
    ]


def test_related_shows_joins_inside_producing_tasks_apart(document: dict) -> None:
    match = _one(document, "related", "借据")
    text = render_query_text(query_catalog(document, "related", "借据"))

    repayment = [e for e in match["events"] if e["event"]["id"] == "concept:repayment"][0]
    assert (repayment["joins"], repayment["source_joins"]) == (1, 1)
    assert all("source_joins" not in r for r in match["relations"])
    assert "还款（loan）（1 次连接；生产任务内连接 1 次）" in text


def test_related_shows_a_source_join_without_a_join_between_catalog_tables(
    document: dict,
) -> None:
    moved = json.loads(json.dumps(document))
    moved["evidence"]["relations"]["rel:fee_waiver.loan"]["source_joins"] = {
        "count": 2,
        "samples": [{"task": "t", "statement_id": "s", "column": "a.b.c", "on": "x = y"}],
    }

    text = render_query_text(query_catalog(moved, "related", "借据"))

    assert "豁免（loan）（0 次连接；生产任务内连接 2 次；同表携带：" in text


def test_related_reads_a_self_relation_both_ways(document: dict) -> None:
    match = _one(document, "related", "借据")
    text = render_query_text(query_catalog(document, "related", "借据"))

    relations = {r["id"]: r for r in match["relations"]}
    both = "借据 renews 借据 / 借据 is renewed by 借据"
    assert relations["rel:loan_renews_loan"]["reading"] == both
    assert both + "（0 次连接；" in text


def test_related_reads_a_self_relation_without_an_inverse_name_one_way(
    document: dict,
) -> None:
    one_way = {
        **document,
        "relations": [
            {k: v for k, v in r.items() if not (r["from"] == r["to"] and k == "inverse_name")}
            for r in document["relations"]
        ],
    }
    relations = {r["id"]: r for r in _one(one_way, "related", "借据")["relations"]}

    assert relations["rel:loan_renews_loan"]["reading"] == "借据 renews 借据"


def test_related_of_a_player_and_of_a_role(document: dict) -> None:
    customer = _one(document, "related", "客户")
    borrower = _one(document, "related", "借款人")

    assert customer["roles"] == [
        {
            "id": "concept:borrower",
            "name": "借款人",
            "condition": "holds at least one loan whose status is not settled",
        }
    ]
    assert borrower["player"] == {"id": "concept:customer", "name": "客户"}


def test_a_related_relation_carries_its_evidence_and_the_tables_holding_both_ends(
    document: dict,
) -> None:
    match = _one(document, "related", "渠道")
    text = render_query_text(query_catalog(document, "related", "渠道"))

    relation = match["relations"][0]
    assert relation["joins"] is None
    assert relation["carried_together"] == ["demo_dwd.dwd_party_account_map_df"]
    assert relation["evidence"] == ["demo_dwd.dwd_party_account_map_df.channel_code"]
    assert (
        "  关系：渠道 hosts 应用账户（同表携带：demo_dwd.dwd_party_account_map_df；"
        "目录证据：demo_dwd.dwd_party_account_map_df.channel_code）"
    ) in text


def test_related_lists_the_tables_carrying_the_concepts_identifier(document: dict) -> None:
    match = _one(document, "related", "渠道")
    text = render_query_text(query_catalog(document, "related", "渠道"))

    assert [t["table"] for t in match["carriers"]] == [
        "demo_dwd.dwd_party_account_map_df",
        "demo_dws.dws_lending_loan_summary_1d",
    ]
    assert (
        "  带本概念标识的表：demo_dwd.dwd_party_account_map_df（应用账户）、"
        "demo_dws.dws_lending_loan_summary_1d（借据）"
    ) in text


def test_related_of_an_event_names_its_participants(document: dict) -> None:
    match = _one(document, "related", "还款")

    assert [(p["role_name"], p["concept"]["id"]) for p in match["participants"]] == [
        ("loan", "concept:loan"),
        ("payer", "concept:customer"),
    ]


# ------------------------------------------------------------------- text


def test_the_text_answer_is_short(document: dict) -> None:
    text = render_query_text(query_catalog(document, "concept", "客户"))

    assert text.splitlines()[0] == "客户 concept:customer · 实体 · 客户与账户 · 已确认（owner）"
    assert "页面：concepts/customer.md" in text
    assert len(text.splitlines()) <= 10


def test_the_concept_text_leads_with_the_overview(document: dict) -> None:
    lines = render_query_text(query_catalog(document, "concept", "客户")).splitlines()

    assert lines[1:4] == [
        "  是什么：A person the shop has registered, whether or not they ever borrow.",
        "  怎么认出来：客户号：一开始就有，全局唯一（主标识） ✓；认证客户号：assigned when the "
        "customer pa…（进入「已认证」状态时），全局唯一",
        "  数据在哪：demo_dwd.dwd_party_customer_info_df（Customer master, one row per …） ✓；"
        "demo_dwd.dwd_party_customer_ext_df；另有 4 张表带本概念的标识，分布在 2 个域",
    ]


def test_an_event_text_says_where_it_is_recorded(document: dict) -> None:
    text = render_query_text(query_catalog(document, "concept", "还款"))

    assert "  记录在：demo_dwd.dwd_lending_repayment_di（Repayments） ✓" in text


def test_every_kind_has_a_text_answer(document: dict) -> None:
    terms = {
        "concept": "借据",
        "table": "demo_dwd.dwd_lending_loan_df",
        "column": "demo_dwd.dwd_lending_loan_df.loan_status",
        "identifier": "id:customer_id",
        "attribute": "attr:loan.principal",
        "related": "客户",
        "carriers": "客户",
        "scope": "去重",
    }
    for kind, term in terms.items():
        text = render_query_text(query_catalog(document, kind, term))
        assert text.strip(), kind
        assert "无匹配" not in text, kind


# -------------------------------------------------------------------- CLI


def test_query_prints_text(capsys) -> None:
    assert main(["catalog", "query", str(ONTOLOGY), "table", "demo_dwd.dwd_lending_loan_df"]) == 0

    out = capsys.readouterr().out
    assert out.startswith("demo_dwd.dwd_lending_loan_df · 借据 concept:loan · 核心")


def test_query_json_is_the_structured_result(document: dict, capsys) -> None:
    assert main(["catalog", "query", str(ONTOLOGY), "attribute", "本金", "--json"]) == 0

    assert json.loads(capsys.readouterr().out) == query_catalog(document, "attribute", "本金")


def test_a_query_with_no_match_exits_one(capsys) -> None:
    assert main(["catalog", "query", str(ONTOLOGY), "concept", "供应商"]) == 1

    captured = capsys.readouterr()
    assert "无匹配" in captured.out


def test_an_unknown_kind_is_an_argument_error() -> None:
    with pytest.raises(SystemExit) as raised:
        main(["catalog", "query", str(ONTOLOGY), "domain", "x"])

    assert raised.value.code == 2


def test_a_missing_ontology_exits_two(tmp_path: Path, capsys) -> None:
    assert main(["catalog", "query", str(tmp_path / "none.json"), "concept", "客户"]) == 2
    assert "does not exist" in capsys.readouterr().err


# ---------------------------------------------------------------- readers
#
# ``readers``: which catalog tables read a table, in the catalog or not, from the lineage
# evidence's ``upstream_tables``; then the catalog tables reached from those.

LOAN = "demo_dwd.dwd_lending_loan_df"
CUSTOMER = "demo_dwd.dwd_party_customer_info_df"
BORROWER = "demo_dwd.dwd_lending_borrower_df"
SUMMARY = "demo_dws.dws_lending_loan_summary_1d"
REPAYMENT = "demo_dwd.dwd_lending_repayment_di"


def test_readers_of_a_source_outside_the_catalog(document: dict) -> None:
    match = _one(document, "readers", "demo_ods.ods_core_customer_df")
    assert match["table"] == "demo_ods.ods_core_customer_df"
    assert match["in_catalog"] is False
    assert [r["table"] for r in match["readers"]] == [CUSTOMER]
    assert match["readers"][0]["concept"]["id"] == "concept:customer"
    assert [(r["table"], r["via"]) for r in match["further"]] == [
        (BORROWER, CUSTOMER), (SUMMARY, CUSTOMER),
    ]
    text = render_query_text(query_catalog(document, "readers", "demo_ods.ods_core_customer_df"))
    assert "它本身不在目录里" in text
    assert f"  - {BORROWER}（借款人），经 {CUSTOMER}" in text


def test_readers_of_a_catalog_table_also_name_those_outside_the_catalog(document: dict) -> None:
    match = _one(document, "readers", LOAN)
    assert match["in_catalog"] is True
    assert [r["table"] for r in match["readers"]] == [BORROWER, REPAYMENT, SUMMARY]
    assert match["outside_catalog"] == ["demo_ads.ads_collection_overdue_loan_df"]


def test_readers_name_the_metrics_measured_on_each_reader(document: dict) -> None:
    changed = json.loads(json.dumps(document))
    measure = next(
        b["ref"] for rep in changed["representations"] if rep["table"] == REPAYMENT
        for b in rep["bindings"] if b["to"] == "attribute"
    )
    changed["metrics"] = [{
        "id": "metric:demo_total", "name": "演示合计", "on": "concept:repayment",
        "measure": measure, "aggregation": "sum", "constraints": [], "dimensions": [],
        "status": "drafted", "source": "sql", "evidence": [],
    }]
    readers = {r["table"]: r for r in _one(changed, "readers", LOAN)["readers"]}
    assert readers[REPAYMENT]["metrics"] == [{"id": "metric:demo_total", "name": "演示合计"}]
    assert readers[BORROWER]["metrics"] == []


def test_readers_take_a_bare_table_name_when_one_table_has_it(document: dict) -> None:
    match = _one(document, "readers", "ods_core_customer_df")
    assert match["table"] == "demo_ods.ods_core_customer_df"


def test_readers_without_lineage_evidence_say_they_cannot_tell(document: dict) -> None:
    changed = json.loads(json.dumps(document))
    changed["evidence"]["inputs"].pop("lineage")
    match = _one(changed, "readers", LOAN)
    assert match["lineage"] is False and match["readers"] == []
    assert "目录没有血缘证据" in render_query_text(query_catalog(changed, "readers", LOAN))


def test_readers_of_a_table_nobody_reads_is_no_match_and_says_why(document: dict) -> None:
    result = query_catalog(document, "readers", "demo_ods.nothing_df")
    assert result["matches"] == []
    assert "不等于没人读" in render_query_text(result)


def test_query_table_takes_a_bare_name_when_one_catalog_table_has_it(document: dict) -> None:
    assert _one(document, "table", "dwd_lending_loan_df")["table"] == LOAN
    assert _one(document, "table", "DWD_LENDING_LOAN_DF")["table"] == LOAN


def test_a_bare_name_several_tables_have_lists_them(document: dict) -> None:
    changed = json.loads(json.dumps(document))
    twin = json.loads(json.dumps(next(r for r in changed["representations"] if r["table"] == LOAN)))
    twin["table"] = "demo_dws.dwd_lending_loan_df"
    changed["representations"].append(twin)
    result = query_catalog(changed, "table", "dwd_lending_loan_df")
    assert result["matches"] == []
    assert result["candidates"] == [LOAN, "demo_dws.dwd_lending_loan_df"]
    assert "带上库名再查" in render_query_text(result)


def test_the_command_answers_readers(capsys) -> None:
    assert main(["catalog", "query", str(ONTOLOGY), "readers", "demo_ods.ods_core_customer_df"]) == 0
    assert CUSTOMER in capsys.readouterr().out


# ------------------------------------------- forgiving spellings: prefix, column, nearest


def test_an_id_without_its_prefix_is_found_and_says_how(document: dict) -> None:
    result = query_catalog(document, "attribute", "loan.loan_status")
    assert [m["id"] for m in result["matches"]] == ["attr:loan.loan_status"]
    assert result["resolved"] == {"term": "attr:loan.loan_status", "how": "prefix"}
    assert "按 attr:loan.loan_status 查到" in render_query_text(result)
    concept = query_catalog(document, "concept", "customer")
    assert [m["id"] for m in concept["matches"]] == ["concept:customer"]
    assert concept["resolved"]["how"] == "prefix"


def test_a_physical_column_name_finds_the_attribute_bound_to_it(document: dict) -> None:
    result = query_catalog(document, "attribute", "loan_status")
    assert [m["id"] for m in result["matches"]] == ["attr:loan.loan_status"]
    assert result["resolved"] == {"term": "loan_status", "how": "column"}
    assert "按列名 loan_status 查到" in render_query_text(result)


def test_no_match_lists_the_nearest_without_answering_for_them(document: dict) -> None:
    result = query_catalog(document, "attribute", "loan.loan_statuz")
    assert result["matches"] == []
    assert "attr:loan.loan_status" in [n["id"] for n in result["nearest"]]
    text = render_query_text(result)
    assert text.startswith("无匹配") and "最像的是" in text and "attr:loan.loan_status" in text


def test_an_exact_match_is_unchanged_and_carries_no_resolution(document: dict) -> None:
    result = query_catalog(document, "attribute", "attr:loan.loan_status")
    assert "resolved" not in result and "nearest" not in result
