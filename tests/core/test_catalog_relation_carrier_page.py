"""A concept page says what each association or composition rests on in the tables.

A relation is drafted from a column of one end's table holding the other end's identifier
(a foreign identifier). The relation row's evidence cell ends with those columns
(「承载列：…（n 个）」), or says there are none -- the relation then rests only on its
definition -- or that an end has no table, so nothing can be said (once: with lineage the
JOIN part already says 「一端无表现表」). The judgement is the
validator's (``binding_carries``): a role's table binds its player's identifiers, an
identifier names the roles its concept plays, and a column naming one relation carries only
that one. Generalizations and relations from a concept to itself (whose columns the far-end
cell already names) are left as they were.

Every case runs on the recorded demo ontology, changed where a case needs it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.render.catalog_concept_page import render_concept_page
from scope_lineage.render.catalog_view import CatalogView

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
ACCOUNT_MAP = "demo_dwd.dwd_party_account_map_df"
LOAN_TABLE = "demo_dwd.dwd_lending_loan_df"
NONE_BETWEEN = "两端之间没有外部标识列，关系只有定义里的说法"


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(ONTOLOGY.read_text(encoding="utf-8"))


def _row(document: dict, concept_id: str, relation_id: str) -> str:
    page = render_concept_page(CatalogView(document), concept_id)
    return next(line for line in page.splitlines() if f"`{relation_id}`" in line and line.startswith("|"))


def _bindings(document: dict, table: str) -> list[dict]:
    return next(r for r in document["representations"] if r["table"] == table)["bindings"]


def test_the_column_carrying_a_relation_is_named(document: dict) -> None:
    row = _row(document, "concept:app_account", "rel:customer_holds_app_account")
    assert f"承载列：`{ACCOUNT_MAP}.customer_id`（1 个）" in row


def test_a_column_naming_the_player_carries_a_relation_of_its_role(document: dict) -> None:
    row = _row(document, "concept:loan", "rel:borrower_owes_loan")
    assert f"`{LOAN_TABLE}.customer_id`" in row and "承载列：" in row


def test_a_relation_no_column_carries_says_so(document: dict) -> None:
    changed = copy.deepcopy(document)
    bindings = _bindings(changed, ACCOUNT_MAP)
    bindings[:] = [b for b in bindings if b["column"] != "customer_id"]
    row = _row(changed, "concept:app_account", "rel:customer_holds_app_account")
    assert NONE_BETWEEN in row and "承载列" not in row


def test_a_column_naming_another_relation_does_not_carry_this_one(document: dict) -> None:
    changed = copy.deepcopy(document)
    for binding in _bindings(changed, ACCOUNT_MAP):
        if binding["column"] == "customer_id":
            binding["relation"] = "rel:some_other_relation"
    assert NONE_BETWEEN in _row(changed, "concept:customer", "rel:customer_holds_app_account")


def test_an_end_without_a_table_is_said_once(document: dict) -> None:
    """The channel has no table of its own. With lineage the JOIN part says so already."""
    row = _row(document, "concept:app_account", "rel:app_account_opened_in_channel")
    assert "一端无表现表" in row and "没有表" not in row
    plain = copy.deepcopy(document)
    plain["evidence"]["inputs"].pop("lineage")
    plain["evidence"].pop("relations", None)
    assert "对端概念没有表" in _row(plain, "concept:app_account", "rel:app_account_opened_in_channel")
    assert "本概念没有表" in _row(plain, "concept:channel", "rel:app_account_opened_in_channel")


def test_many_columns_are_counted_and_three_shown(document: dict) -> None:
    changed = copy.deepcopy(document)
    bindings = _bindings(changed, ACCOUNT_MAP)
    for n in range(4):
        bindings.append({"column": f"extra_customer_id_{n}", "to": "foreign_identifier",
                         "ref": "id:customer_id"})
    row = _row(changed, "concept:app_account", "rel:customer_holds_app_account")
    assert "（5 个）" in row
    assert row.count(f"`{ACCOUNT_MAP}.") == 3 + row.count("同表携带两端：`" + ACCOUNT_MAP)


def test_generalization_and_self_relations_are_left_alone(document: dict) -> None:
    for relation_id in ("rel:installment_loan_is_a_loan", "rel:loan_renews_loan"):
        row = _row(document, "concept:loan", relation_id)
        assert "承载列" not in row and NONE_BETWEEN not in row and "没有表" not in row
