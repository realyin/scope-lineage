"""Two ``catalog validate`` warnings about what the catalog's relations and attributes rest on.

``fk_without_relation``: a column holding another concept's identifier (a foreign
identifier, no ``relation`` named) while no relation of any kind -- an event's
participation included -- joins its table's concept to that concept. Both concepts have a
table. Ends are widened only the way the catalog already widens them: a role's table binds
its player's identifiers as its own, and an identifier names the roles its concept plays.
A column naming another instance of its own concept is another check's business; an event
holding a concept's identifier is ``catalog_check``'s ``missing_participant`` /
``event_reference_without_relation``. One warning per pair of concepts, listing the columns.

``duplicate_attribute_name``: two attributes of one concept whose names are the same after
NFKC and trimming. One warning per group, listing ids, tables, and whether the definitions
are the same. Report only.

The "does this binding carry this relation" judgement is written three times -- here, in
the standard-library ``catalog_check.py`` (``relation_without_carrier``), and in the concept
page's carrier columns (``CatalogView.relation_carriers``, over the built document). A shared
fixture locks the three to the same answers.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.index import binding_carries, build_index

from scope_lineage.render.catalog_view import CatalogView

from .catalog_demo import DEMO, copy_demo, item, mutate

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
)
LOAN_TABLE = "demo_dwd.dwd_lending_loan_df"
ACCOUNT_MAP = "demo_dwd.dwd_party_account_map_df"


def _warnings(root: Path, rule: str) -> list:
    return [w for w in validate_catalog(load_catalog(root)).warnings if w.rule == rule]


def _drop_relation(root: Path, relation_id: str) -> None:
    mutate(root, "relations.yaml", lambda d: d["relations"].remove(item(d["relations"], relation_id)))


def _add_binding(root: Path, file: str, table: str, binding: dict) -> None:
    mutate(root, file, lambda d: item(d["representations"], "table", table)["bindings"].append(binding))


# --------------------------------------------------------------- fk_without_relation


def test_the_demo_has_no_unrelated_foreign_identifier() -> None:
    assert _warnings(DEMO, "fk_without_relation") == []


def test_a_foreign_identifier_no_relation_joins_is_warned(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _drop_relation(root, "rel:customer_holds_app_account")
    [warning] = _warnings(root, "fk_without_relation")
    assert warning.at == "concept:app_account ↔ concept:customer"
    assert f"{ACCOUNT_MAP}.customer_id" in warning.message


def test_a_relation_through_the_role_its_player_plays_joins_them(tmp_path: Path) -> None:
    """The loan table holds customer_id; the relation runs from the borrower role."""
    root = copy_demo(tmp_path)
    assert _warnings(root, "fk_without_relation") == []
    _drop_relation(root, "rel:borrower_owes_loan")
    [warning] = _warnings(root, "fk_without_relation")
    assert warning.at == "concept:customer ↔ concept:loan"


def test_one_warning_per_pair_lists_every_column(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _drop_relation(root, "rel:customer_holds_app_account")
    _add_binding(root, "mapping/party.yaml", ACCOUNT_MAP,
                 {"column": "opener_customer_id", "to": "foreign_identifier", "ref": "id:customer_id"})
    [warning] = _warnings(root, "fk_without_relation")
    assert "customer_id" in warning.message and "opener_customer_id" in warning.message


def test_a_binding_naming_a_relation_is_not_warned(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    mutate(root, "relations.yaml", lambda d: d["relations"].append({
        "id": "rel:app_account_opened_by_customer", "kind": "association",
        "from": "concept:app_account", "to": "concept:customer", "name": "is opened by",
        "cardinality": {"from": "0..*", "to": "1"},
        "definition": "The customer who opened the account.", "status": "drafted", "source": "sql",
    }))
    mutate(root, "mapping/party.yaml", lambda d: item(
        item(d["representations"], "table", ACCOUNT_MAP)["bindings"], "column", "customer_id"
    ).update(relation="rel:app_account_opened_by_customer"))
    report = validate_catalog(load_catalog(root))
    assert report.errors == []
    assert [w for w in report.warnings if w.rule == "fk_without_relation"] == []


def test_an_events_participation_joins_them(tmp_path: Path) -> None:
    """The loan table holding a repayment's number: the repayment lists the loan."""
    root = copy_demo(tmp_path)
    _add_binding(root, "mapping/lending.yaml", LOAN_TABLE,
                 {"column": "last_repay_txn_no", "to": "foreign_identifier", "ref": "id:repayment_txn_no"})
    assert _warnings(root, "fk_without_relation") == []

    def drop_loan(data: dict) -> None:
        event = item(data["concepts"], "concept:repayment")
        event["participants"] = [p for p in event["participants"] if p["concept"] != "concept:loan"]

    mutate(root, "concepts/lending.yaml", drop_loan)
    [warning] = _warnings(root, "fk_without_relation")
    assert warning.at == "concept:loan ↔ concept:repayment"


def test_an_event_holding_an_identifier_is_not_warned(tmp_path: Path) -> None:
    """The repayment table holds loan_no; with the loan dropped from its participants that
    is ``missing_participant`` in ``catalog_check``, not this warning."""
    root = copy_demo(tmp_path)

    def drop_loan(data: dict) -> None:
        event = item(data["concepts"], "concept:repayment")
        event["participants"] = [p for p in event["participants"] if p["concept"] != "concept:loan"]

    mutate(root, "concepts/lending.yaml", drop_loan)
    assert _warnings(root, "fk_without_relation") == []


def test_a_column_naming_its_own_concept_is_not_this_warning(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _drop_relation(root, "rel:loan_renews_loan")
    assert _warnings(root, "fk_without_relation") == []


def test_a_concept_without_a_table_is_not_warned(tmp_path: Path) -> None:
    """The account map holds channel_code; the channel has no table of its own."""
    root = copy_demo(tmp_path)
    assert "concept:channel" not in {r["concept"] for _f, r in load_catalog(root).records("mapping")}
    _drop_relation(root, "rel:app_account_opened_in_channel")
    assert _warnings(root, "fk_without_relation") == []


# --------------------------------------------------------- duplicate_attribute_name


def _add_attribute(root: Path, concept_id: str, attribute: dict) -> None:
    mutate(root, "concepts/lending.yaml",
           lambda d: item(d["concepts"], concept_id)["attributes"].append(attribute))


def test_the_demo_has_no_duplicate_attribute_name() -> None:
    assert _warnings(DEMO, "duplicate_attribute_name") == []


@pytest.mark.parametrize("name", ["本金", " 本金 ", "本金　"])
def test_two_attributes_of_one_concept_with_one_name_are_warned(tmp_path: Path, name: str) -> None:
    root = copy_demo(tmp_path)
    _add_attribute(root, "concept:loan", {
        "id": "attr:loan.principal_amt", "name": name, "definition": "The amount lent.",
        "category": "measure", "type": "decimal(18,2)",
    })
    [warning] = _warnings(root, "duplicate_attribute_name")
    assert warning.at == "concept:loan"
    assert "attr:loan.principal" in warning.message and "attr:loan.principal_amt" in warning.message
    assert LOAN_TABLE in warning.message
    assert "definitions are the same" in warning.message


def test_full_width_letters_count_as_the_same_name(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _add_attribute(root, "concept:repayment", {
        "id": "attr:repayment.amount_b", "name": "还款金额",
        "definition": "Another amount.", "category": "measure", "type": "decimal(18,2)",
    })
    _add_attribute(root, "concept:repayment", {
        "id": "attr:repayment.amount_c", "name": "还款金额",
        "definition": "Another amount.", "category": "measure", "type": "decimal(18,2)",
    })
    [warning] = _warnings(root, "duplicate_attribute_name")
    assert "definitions differ" in warning.message
    assert warning.message.count("attr:repayment.amount") == 3


def test_names_differing_in_brackets_are_not_warned(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _add_attribute(root, "concept:loan", {
        "id": "attr:loan.principal_cny", "name": "本金（元）", "definition": "The amount lent.",
        "category": "measure", "type": "decimal(18,2)",
    })
    assert _warnings(root, "duplicate_attribute_name") == []


def test_one_name_on_two_concepts_is_not_warned(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    _add_attribute(root, "concept:repayment", {
        "id": "attr:repayment.principal", "name": "本金", "definition": "Principal repaid.",
        "category": "measure", "type": "decimal(18,2)",
    })
    assert _warnings(root, "duplicate_attribute_name") == []


# ---------------------------------- one judgement of "this binding carries that relation"


def _script():
    spec = importlib.util.spec_from_file_location("catalog_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_check_and_validate_agree_on_which_binding_carries_which_relation(
    tmp_path: Path,
) -> None:
    """Every foreign identifier of the demo against every relation between two different
    concepts, with the demo's role (borrower, played by the customer) in play."""
    root = copy_demo(tmp_path)
    catalog = load_catalog(root)
    index = build_index(catalog)
    document = {
        "concepts": [entry.obj for _key, entry in index.of_type("concept")],
        "identifiers": [entry.obj for _key, entry in index.of_type("identifier")],
    }
    script = _script()
    holders, named = script._end_widening(document)
    view = CatalogView(build_ontology(catalog))
    relations = [entry.obj for _key, entry in index.of_type("relation")]
    relations += [  # every pair of concepts, so each binding meets a relation it carries
        {"id": f"rel:{a}-{b}", "from": a, "to": b}
        for a, _ in index.of_type("concept") for b, _ in index.of_type("concept") if a != b
    ]
    compared = carried = 0
    for _file, representation in catalog.records("mapping"):
        for binding in representation["bindings"]:
            if binding["to"] != "foreign_identifier":
                continue
            for relation in relations:
                ends = relation["from"], relation["to"]
                if ends[0] == ends[1]:
                    continue
                ours = binding_carries(index, representation["concept"], binding["ref"], *ends)
                theirs = script._carries(
                    (representation["concept"], named(binding["ref"]), False, None),
                    relation["id"], *ends, holders,
                )
                assert ours == theirs, (representation["table"], binding["column"], relation["id"])
                page = f"{representation['table']}.{binding['column']}" in view.relation_carriers(
                    {"id": relation["id"], "from": ends[0], "to": ends[1]}
                )
                assert ours == page, (representation["table"], binding["column"], relation["id"])
                compared += 1
                carried += ours
    assert compared > 100 and 0 < carried < compared
