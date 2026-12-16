"""How much work the catalog's reverse lookups cost.

A large catalog spent seconds of CPU on each ``questions`` call that carried a pending
file's text, empty or not: the pending report built the full search index, and the index
asked ``attributes_coded_by`` of every code set, each call walking every attribute and its
bindings again (attributes times code sets rule-R1 reads). The service's question board
makes many such calls for one page.

These tests count the work instead of timing it: rule-R1 reads that grow with the attributes,
not with attributes times code sets, and no search index for a pending report with nothing in it.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage import cli_catalog_answers as answers
from scope_lineage.catalog.index import attribute_code_set_ids
from scope_lineage.render import catalog_pending, catalog_view
from scope_lineage.render.catalog_search import named_finder
from scope_lineage.render.catalog_view import CatalogView

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"


@pytest.fixture(scope="module")
def document() -> dict:
    return answers.load_ontology(str(ONTOLOGY))


def _count_rule_r1(monkeypatch) -> list[int]:
    calls = [0]

    def counted(attribute, bindings):
        calls[0] += 1
        return attribute_code_set_ids(attribute, bindings)

    monkeypatch.setattr(catalog_view, "attribute_code_set_ids", counted)
    return calls


def test_the_search_index_reads_attributes_code_sets_once_not_once_per_code_set(
    document, monkeypatch
) -> None:
    calls = _count_rule_r1(monkeypatch)
    attributes = len(CatalogView(document).attributes)
    assert len(document["code_sets"]) > 1  # else once per attribute proves nothing

    named_finder(document)

    # once for the reverse index, once for the attribute's own search entry; before, every
    # code set re-read every attribute (162 reads here)
    assert calls[0] <= 2 * attributes


def test_reverse_lookups_answer_as_a_scan_of_the_catalog_does(document) -> None:
    doc = copy.deepcopy(document)
    first, second = sorted(s["id"] for s in doc["code_sets"])[:2]
    own = {a["id"] for c in doc["concepts"] for a in c.get("attributes") or [] if a.get("code_set")}
    bindings = [b for rep in doc["representations"] for b in rep["bindings"]]
    # an attribute without its own code set takes its columns' (rule R1); a column naming
    # the same code set twice is still one column of it
    by_column = next(b for b in bindings if b["to"] == "attribute" and b["ref"] not in own)
    by_column["code_sets"] = [first, second, first]
    technical = next(b for b in bindings if b["to"] == "technical")
    technical["code_sets"] = [second]
    view = CatalogView(doc)
    assert view.attributes_coded_by(first) and len(view.columns_translated_by(second)) == 2

    for code_set_id in [*view.code_sets, "code:not_in_the_catalog"]:
        assert view.attributes_coded_by(code_set_id) == [
            a for a, _ in view.attributes.values()
            if code_set_id in view.attribute_code_set_ids(a)
        ]
        assert view.columns_translated_by(code_set_id) == [
            (view.representations[table], b)
            for table in sorted(view.representations)
            for b in view.representations[table]["bindings"]
            if code_set_id in (b.get("code_sets") or [])
        ]


def test_a_pending_report_with_no_lines_builds_no_search_index(document, monkeypatch) -> None:
    def refuse(_document):
        raise AssertionError("named_finder built for an empty pending file")

    monkeypatch.setattr(catalog_pending, "named_finder", refuse)

    report = catalog_pending.pending_report([], [], document=document)

    assert report["items"] == []
