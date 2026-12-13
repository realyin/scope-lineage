"""The list filters the redesigned page needs: several domains at once, the per-kind
filters (``LIST_FILTERS``), their counts (``facets``) and the added sorts (tables by bound
columns or open questions, metrics by name or concept). A request without them answers
as before (test_catalog_browse's fixture comparison)."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage import cli_catalog_answers as answers
from scope_lineage.render.catalog_browse import LIST_FILTERS, MAX_LIMIT, browse_list

ROOT = Path(__file__).resolve().parents[2]
ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
SEMANTICS = ROOT / "examples" / "table-semantics"


@pytest.fixture(scope="module")
def document() -> dict:
    return answers.load_ontology(str(ONTOLOGY))


@pytest.fixture(scope="module")
def semantics() -> dict:
    return answers.load_semantics(str(SEMANTICS))


def _every(document, kind, **request):
    return browse_list(document, kind, limit=MAX_LIMIT, **request)


def _domain_of_table(document, table):
    rep = next(r for r in document["representations"] if r["table"] == table)
    return next(c for c in document["concepts"] if c["id"] == rep["concept"])["domain"]


def test_several_domains_keep_an_item_in_any_of_them(document) -> None:
    both = _every(document, "tables", domain=["domain:party", "domain:collection"])
    one = _every(document, "tables", domain="domain:party")
    other = _every(document, "tables", domain="domain:collection")
    assert {i["table"] for i in both["items"]} == {i["table"] for i in one["items"]} | {
        i["table"] for i in other["items"]}
    assert both["total"] == one["total"] + other["total"]
    assert {_domain_of_table(document, i["table"]) for i in both["items"]} == {
        "domain:party", "domain:collection"}


def test_one_domain_in_a_list_answers_as_the_single_value_does(document) -> None:
    as_list = _every(document, "concepts", domain=["domain:lending"])
    single = _every(document, "concepts", domain="domain:lending")
    assert as_list["items"] == single["items"]


@pytest.mark.parametrize(("kind", "name", "value", "field"), [
    ("tables", "table_kind", "core", "kind"),
    ("tables", "table_status", "deprecated", "table_status"),
    ("tables", "status", "drafted", "status"),
    ("concepts", "concept_kind", "event", "kind"),
    ("concepts", "status", "drafted", "status"),
])
def test_a_filter_keeps_only_its_values(document, kind, name, value, field) -> None:
    everything = _every(document, kind)["items"]
    kept = _every(document, kind, filters={name: [value]})["items"]
    assert kept and kept == [item for item in everything if item[field] == value]


def test_several_values_of_a_filter_keep_any_of_them(document) -> None:
    kept = _every(document, "tables", filters={"table_kind": ["core", "summary"]})["items"]
    assert {item["kind"] for item in kept} == {"core", "summary"}
    assert len(kept) == 3


def test_filters_combine_with_each_other_and_the_domain(document) -> None:
    kept = _every(document, "tables", domain="domain:lending",
                  filters={"table_kind": ["core", "summary"], "table_status": ["active"]})
    assert [item["table"] for item in kept["items"]] == ["demo_dwd.dwd_lending_loan_df"]
    assert kept["query"]["filters"] == {"table_kind": ["core", "summary"], "table_status": ["active"]}


def test_metrics_filter_by_aggregation_and_status(document) -> None:
    changed = copy.deepcopy(document)
    changed["metrics"] = [
        {"id": f"metric:m{i}", "name": name, "on": on, "aggregation": agg, "status": status,
         "definition": "", "measure": "attr:repayment.amount", "dimensions": [],
         "constraints": [], "source": "owner", "evidence": []}
        for i, (name, on, agg, status) in enumerate([
            ("乙", "concept:repayment", "sum", "drafted"),
            ("甲", "concept:loan", "count", "confirmed"),
            ("丙", "concept:repayment", "avg", "drafted"),
        ])
    ]
    kept = _every(changed, "metrics", filters={"aggregation": ["sum", "avg"], "status": ["drafted"]})
    assert [item["name"] for item in kept["items"]] == ["乙", "丙"]
    facets = _every(changed, "metrics", facets=True,
                    filters={"status": ["drafted"]})["facets"]
    # a filter's own counts ignore it; the others' follow it
    assert facets["status"] == {"drafted": 2, "confirmed": 1}
    assert facets["aggregation"] == {"avg": 1, "sum": 1}
    assert facets["domain"] == {"domain:lending": 2}
    by_name = _every(changed, "metrics", sort="name")["items"]
    assert [item["name"] for item in by_name] == sorted(["乙", "甲", "丙"])
    by_concept = _every(changed, "metrics", sort="concept")["items"]
    names = [(item["on"]["name"], item["name"]) for item in by_concept]
    assert names == sorted(names)
    assert [i["name"] for i in _every(changed, "metrics", sort="-name")["items"]] == sorted(
        ["乙", "甲", "丙"], reverse=True)


def test_facets_count_each_value_under_every_other_filter(document) -> None:
    answer = _every(document, "tables", domain="domain:lending", facets=True,
                    filters={"table_kind": ["core"]})
    facets = answer["facets"]
    lending = _every(document, "tables", domain="domain:lending")["items"]
    expected_kinds: dict = {}
    for item in lending:
        expected_kinds[item["kind"]] = expected_kinds.get(item["kind"], 0) + 1
    assert facets["table_kind"] == dict(sorted(expected_kinds.items(), key=lambda p: (-p[1], p[0])))
    cores = _every(document, "tables", filters={"table_kind": ["core"]})["items"]
    expected_domains: dict = {}
    for item in cores:
        home = _domain_of_table(document, item["table"])
        expected_domains[home] = expected_domains.get(home, 0) + 1
    assert facets["domain"] == dict(sorted(expected_domains.items(), key=lambda p: (-p[1], p[0])))
    # the counts of what is kept agree with the page
    assert facets["table_status"] == {"active": answer["total"]}
    assert set(facets) == {"domain", *LIST_FILTERS["tables"]}


def test_facets_are_only_given_when_asked(document) -> None:
    assert "facets" not in browse_list(document, "tables")
    assert "filters" not in browse_list(document, "tables")["query"]


def test_tables_sort_by_bound_columns_without_the_documents(document) -> None:
    items = _every(document, "tables", sort="-columns")["items"]
    columns = [item["columns"] for item in items]
    assert columns == sorted(columns, reverse=True)
    # equal counts stay in name order
    for a, b in zip(items, items[1:]):
        if a["columns"] == b["columns"]:
            assert a["table"] < b["table"]


def test_tables_sort_by_open_questions_and_carry_them_with_facets(document, semantics) -> None:
    items = _every(document, "tables", semantics=semantics, sort="-open", facets=True)["items"]
    counts = [item["open_questions"] for item in items]
    assert counts == sorted(counts, reverse=True)
    expected = {}
    for key, doc in semantics.items():
        expected[key.lower()] = sum(1 for q in (doc.get("summary") or {}).get("questions") or []
                                    if q.get("status") == "open")
    assert {i["table"].lower(): i["open_questions"] for i in items} == {
        i["table"].lower(): expected.get(i["table"].lower(), 0) for i in items}
    assert any(counts)
    with pytest.raises(ValueError, match="needs the table-semantics documents"):
        browse_list(document, "tables", sort="open")


@pytest.mark.parametrize(("kind", "filters", "says"), [
    ("tables", {"aggregation": ["sum"]}, "tables filter by"),
    ("concepts", {"table_kind": ["core"]}, "concepts filter by"),
    ("tables", {"table_kind": ["kitchen"]}, "table_kind takes"),
    ("metrics", {"status": ["drafted", "lost"]}, "status takes"),
])
def test_a_filter_it_does_not_know_is_refused(document, kind, filters, says) -> None:
    with pytest.raises(ValueError, match=says):
        browse_list(document, kind, filters=filters)
    with pytest.raises(answers.CatalogAnswerError) as refused:
        answers.browse_list(document, kind, filters=filters)
    assert refused.value.exit_code == 2
