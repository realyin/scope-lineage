"""``variant_of`` on a metric, and the table-semantics ``rules`` a report carries: checked,
built, and shown to whoever reads the catalog. The lending demo with reports added."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage.catalog import (
    build_ontology,
    digest_tables,
    load_catalog,
    render_digest_markdown,
    validate_catalog,
)
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_pages import render_catalog_pages
from scope_lineage.render.catalog_search import search_catalog
from tests.core.catalog_demo import copy_demo, write_file
from tests.core.test_catalog_digest import EXAMPLE, read_json
from tests.core.test_catalog_reports import REPORT, WEEKLY

BASE = {"id": "metric:disbursed", "name": "disbursed amount", "on": "concept:loan",
        "measure": "attr:loan.principal", "aggregation": "sum"}
VARIANT = {**BASE, "id": "metric:disbursed_card", "name": "card disbursed",
           "variant_of": {"metric": "metric:disbursed", "difference": "only the card product"}}


def _catalog(root: Path, metrics: list[dict], report: dict = REPORT):
    demo = copy_demo(root)
    write_file(demo / "metrics.yaml", {"metrics": metrics})
    write_file(demo / "reports" / "main.yaml", {"reports": [report]})
    return load_catalog(demo)


def _errors(root: Path, metrics: list[dict]) -> list[str]:
    return [f.rule for f in validate_catalog(_catalog(root, metrics)).errors]


def test_a_variant_names_another_metric_and_goes_round_in_no_circle(tmp_path: Path) -> None:
    assert _errors(tmp_path / "ok", [BASE, VARIANT]) == []
    lost = {**VARIANT, "variant_of": {"metric": "metric:none", "difference": "x"}}
    assert _errors(tmp_path / "lost", [BASE, lost]) == ["metric_variant"]
    round_ = {**BASE, "variant_of": {"metric": "metric:disbursed_card", "difference": "x"}}
    assert set(_errors(tmp_path / "round", [round_, VARIANT])) == {"metric_variant"}
    silent = {**VARIANT, "variant_of": {"metric": "metric:disbursed"}}
    assert _errors(tmp_path / "silent", [BASE, silent]) == ["schema"]


def test_both_sides_of_a_variant_are_told_apart(tmp_path: Path) -> None:
    document = build_ontology(_catalog(tmp_path, [BASE, VARIANT]))
    text = render_context_text(context_pack(document, None, concepts=["concept:loan"]))
    assert "和 disbursed amount（metric:disbursed）的差别：only the card product" in text
    assert "另有口径不同的 card disbursed（metric:disbursed_card）：only the card product" in text
    page = next(body for path, body in render_catalog_pages(document).items() if "loan" in str(path) and "差别" in body)
    assert "only the card product" in page
    hits = search_catalog(document, "only the card product", kinds=["metric"])["hits"]
    assert hits[0]["id"] == "metric:disbursed_card"


def test_a_report_carries_rules_on_itself_its_rows_and_its_columns(tmp_path: Path) -> None:
    report = copy.deepcopy(REPORT)
    report["rules"] = [f"{WEEKLY}#r1"]
    report["views"][0]["additive_rows"][0].update(rules=[f"{WEEKLY}#r2"], definition="own branches")
    report["measures"][0]["rules"] = [f"{WEEKLY}#r3"]
    document = build_ontology(_catalog(tmp_path, [BASE], report))
    (built,) = document["reports"]
    assert built["rules"] == [f"{WEEKLY}#r1"] and built["measures"][0]["rules"] == [f"{WEEKLY}#r3"]
    page = next(body for path, body in render_catalog_pages(document).items() if str(path).endswith("reports.md"))
    assert "承接规则" in page and f"{WEEKLY}#r2" in page and "own branches" in page


@pytest.mark.parametrize("registered", [True, False])
def test_the_digest_does_not_ask_for_a_representation_of_a_report(tmp_path: Path, registered: bool) -> None:
    catalog = _catalog(tmp_path, [BASE]) if registered else load_catalog(copy_demo(tmp_path))
    digest = digest_tables([{**read_json(EXAMPLE), "table": WEEKLY}], catalog)
    assert digest["catalog"]["tables_without_representation"] == ([] if registered else [WEEKLY])
    assert ("registered as a report" in render_digest_markdown(digest)) is registered
