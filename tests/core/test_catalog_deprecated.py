"""What becomes of a deprecated concept, attribute or metric: it is no answer to a search,
an id still finds it, and wherever it is shown it sends the reader to what replaces it."""

from __future__ import annotations

from pathlib import Path

import pytest

from scope_lineage.catalog.build import build_ontology
from scope_lineage.catalog.loader import load_catalog
from scope_lineage.catalog.validate import validate_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_query import query_catalog
from scope_lineage.render.catalog_query_text import render_query_text
from scope_lineage.render.catalog_search import render_search_text, search_catalog

from tests.core.catalog_demo import copy_demo, item, mutate, read_file, write_file

OLD, NEW = "metric:principal_total", "metric:principal_outstanding"


def _file_of(root: Path, folder: str, key: str, object_id: str) -> str:
    for path in sorted((root / folder).iterdir()):
        if any(entry.get("id") == object_id for entry in read_file(path).get(key) or []):
            return str(path.relative_to(root))
    raise AssertionError(object_id)


LIVE = {
    "id": NEW, "name": "在贷本金", "on": "concept:loan", "measure": "attr:loan.principal",
    "aggregation": "sum", "filter": "loans not settled",
}
METRICS = "metrics.yaml"


def _demo(tmp_path: Path) -> Path:
    root = copy_demo(tmp_path)
    write_file(root / METRICS, {"metrics": [LIVE]})
    return root


def _retire_metric(root: Path, **more) -> None:
    """A second metric with the live one's shape, deprecated in its favour."""
    old = {**LIVE, "id": OLD, "name": "旧口径余额", "status": "deprecated", "replaced_by": NEW, **more}
    mutate(root, METRICS, lambda data: data["metrics"].append(old))


def _build(root: Path) -> dict:
    catalog = load_catalog(root)
    report = validate_catalog(catalog)
    assert not report.errors, report.errors
    return build_ontology(catalog)


def _problems(root: Path) -> list[str]:
    return [f.message for f in validate_catalog(load_catalog(root)).errors if f.rule == "replaced_by"]


def test_a_search_sets_the_deprecated_apart_and_names_its_successor(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    before = search_catalog(_build(root), "旧口径余额 在贷本金")
    assert "deprecated" not in before
    _retire_metric(root)
    found = search_catalog(_build(root), "旧口径余额 在贷本金")
    assert OLD not in [hit["id"] for hit in found["hits"]]
    assert found["hits"] == before["hits"]  # a deprecated object changes no score either
    assert found["deprecated"][0] == {
        "kind": "metric", "id": OLD, "name": "旧口径余额", "replaced_by": {"id": NEW, "name": "在贷本金"}}
    assert f"已废弃，不要用：[指标] 旧口径余额 {OLD}；改用 在贷本金 {NEW}" in render_search_text(found)


def test_an_old_name_alone_still_leads_somewhere(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    _retire_metric(root, name="zzold")
    found = search_catalog(_build(root), "zzold")
    assert found["hits"] == [] and found["deprecated"][0]["replaced_by"]["id"] == NEW
    assert f"改用 在贷本金 {NEW}" in render_search_text(found)


def test_a_deprecated_table_is_no_hit(tmp_path: Path) -> None:
    document = _build(copy_demo(tmp_path))
    old = next(r for r in document["representations"] if r["table_status"] == "deprecated")
    found = search_catalog(document, old["table"], limit=50)
    assert old["table"] not in [hit["id"] for hit in found["hits"]]
    gone = next(g for g in found["deprecated"] if g["id"] == old["table"])
    assert gone["replaced_by"]["id"] == old["replaced_by"]


def test_context_of_the_concept_leaves_the_old_metric_out(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    _retire_metric(root)
    document = _build(root)
    pack = context_pack(document, None, concepts=["concept:loan"])
    concept = pack["concepts"][0]
    assert OLD not in [m["id"] for m in concept["metrics"]]
    assert [m["id"] for m in concept["deprecated_metrics"]] == [OLD]
    assert f"不要用 旧口径余额（{OLD}）：已废弃，改用 在贷本金（{NEW}）" in render_context_text(pack)
    asked = context_pack(document, None, concepts=[OLD])
    assert asked["concepts"][0]["metrics"][0]["replaced_by"]["id"] == NEW
    assert "deprecated_metrics" not in asked["concepts"][0]
    assert f"**已废弃，改用 在贷本金（{NEW}）**" in render_context_text(asked)


def test_a_shared_name_means_the_one_in_use(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    _retire_metric(root, name="在贷本金")
    pack = context_pack(_build(root), None, concepts=["在贷本金"])
    assert [c["via_metric"]["id"] for c in pack["concepts"]] == [NEW]


def test_a_deprecated_concept_takes_its_attributes_along(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    file = _file_of(root, "concepts", "concepts", "concept:loan")

    def change(data: dict) -> None:
        item(data["concepts"], "id", "concept:loan").update(status="deprecated", replaced_by="concept:borrower")

    mutate(root, file, change)
    document = _build(root)
    found = search_catalog(document, "loan principal 借据 本金", limit=100)
    assert not [h for h in found["hits"] if h["kind"] == "attribute" and h["id"].startswith("attr:loan.")]
    assert found["deprecated"]
    text = render_query_text(query_catalog(document, "concept", "concept:loan"))
    assert "已废弃，改用 借款人（concept:borrower）" in text


def test_the_end_of_a_chain_is_what_a_reader_is_told(tmp_path: Path) -> None:
    root = _demo(tmp_path)
    _retire_metric(root)

    def change(data: dict) -> None:
        old = item(data["metrics"], "id", OLD)
        data["metrics"].append({**old, "id": "metric:older", "name": "zzolder", "replaced_by": OLD})

    mutate(root, METRICS, change)
    found = search_catalog(_build(root), "zzolder")
    assert found["deprecated"][0]["replaced_by"]["id"] == NEW


@pytest.mark.parametrize("more, says", [
    ({"replaced_by": "metric:nowhere"}, "does not exist"),
    ({"replaced_by": OLD}, "circle"),
    ({"status": "drafted"}, "only said of a deprecated object"),
])
def test_a_replacement_that_leads_nowhere_is_an_error(tmp_path: Path, more: dict, says: str) -> None:
    root = _demo(tmp_path)
    _retire_metric(root, **more)
    problems = _problems(root)
    assert len(problems) == 1 and says in problems[0]
