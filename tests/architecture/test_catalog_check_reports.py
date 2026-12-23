"""``catalog_check.py`` on reports: a report's row drafted as a business object, metrics that
differ without saying how, columns of a report nobody registered, and rules a report carries.
A made-up lending catalog, run as the runbook runs the script."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
WEEKLY = "demo_ads.ads_lending_weekly"

ONTOLOGY = {
    "doc_format": "ontology-json/3",
    "concepts": [
        {"id": "concept:loan", "kind": "entity", "attributes": [
            {"id": "attr:loan.principal", "name": "principal", "category": "measure", "unit": "CNY",
             "additivity": "additive"}]},
        {"id": "concept:weekly_row", "kind": "entity", "attributes": [{"id": "attr:weekly_row.name", "name": "name"}]},
    ],
    "identifiers": [{"id": "id:loan_no", "identifies": "concept:loan"}],
    "representations": [
        {"table": "demo_dwd.dwd_loan_df", "concept": "concept:loan", "kind": "core", "bindings": []},
        {"table": WEEKLY, "concept": "concept:weekly_row", "kind": "summary", "bindings": []},
    ],
    "metrics": [
        {"id": "metric:disbursed", "name": "disbursed", "on": "concept:loan", "measure": "attr:loan.principal",
         "aggregation": "sum", "unit": "CNY", "additivity": "additive"},
    ],
}
REPORT = {
    "table": WEEKLY, "time": {"column": "week_dt", "kind": "snapshot"}, "table_status": "active",
    "views": [{"dimensions": [{"column": "org_name"}],
               "additive_rows": [{"name": "orgs", "column": "org_name", "rest": True, "rules": [f"{WEEKLY}#r1"]}],
               "other_rows": [{"column": "org_name", "values": ["Total"], "covers": "orgs"}]}],
    "measures": [{"column": "Q1_amt", "metric": "metric:disbursed", "rules": [f"{WEEKLY}#r2"]}],
}
DIGEST = {"doc_format": "catalog-digest/1", "tables": [{
    "table": WEEKLY,
    "rules": [{"id": f"r{n}", "kind": "filter", "text": "x"} for n in (1, 2, 3)],
    "measure_columns": [{"column": "q1_amt"}, {"column": "q2_amt"}],
    "descriptive_columns": [{"column": "org_name"}],
    "technical_columns": [{"column": "etl_time"}],
}]}


def _registered() -> dict:
    """The same catalog with the report registered in place of its row's concept."""
    ontology = copy.deepcopy(ONTOLOGY)
    ontology["concepts"].pop()
    ontology["representations"].pop()
    ontology["reports"] = [copy.deepcopy(REPORT)]
    return ontology


def _findings(tmp_path: Path, ontology: dict, changes: str = "", digest: dict | None = None) -> list[str]:
    path = tmp_path / "ontology.json"
    path.write_text(json.dumps(ontology), encoding="utf-8")
    args = [sys.executable, str(SCRIPT), str(path)]
    (tmp_path / "changes.md").write_text(changes, encoding="utf-8")
    args += ["--changes", str(tmp_path / "changes.md")]
    if digest is not None:
        (tmp_path / "digest.json").write_text(json.dumps(digest), encoding="utf-8")
        args += ["--digest", str(tmp_path / "digest.json")]
    run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    assert run.returncode in (0, 1), run.stderr
    return [line for line in run.stdout.splitlines() if line.split("  ")[0].isidentifier() and "  " in line]


def test_a_concept_only_summaries_hold_and_nothing_names_is_reported(tmp_path: Path) -> None:
    (line,) = _findings(tmp_path, ONTOLOGY)
    assert line.startswith("report_row_concept  concept:weekly_row") and WEEKLY in line
    assert _findings(tmp_path, ONTOLOGY, "concept:weekly_row summary skip: a real object") == []
    assert _findings(tmp_path, _registered()) == []


@pytest.mark.parametrize("name_it", [
    lambda o: o["relations"].append({"id": "rel:x", "kind": "derivation", "from": "concept:loan", "to": "concept:weekly_row"}),
    lambda o: o["representations"][1].update(kind="core"),
    lambda o: (o["identifiers"].append({"id": "id:row", "identifies": "concept:weekly_row"}),
               o["representations"][0]["bindings"].append({"column": "row", "to": "foreign_identifier", "ref": "id:row"})),
], ids=["a relation", "a core table", "a foreign identifier"])
def test_a_concept_something_else_names_is_a_business_object(tmp_path: Path, name_it) -> None:
    ontology = {**copy.deepcopy(ONTOLOGY), "relations": []}
    name_it(ontology)
    assert not [f for f in _findings(tmp_path, ontology) if f.startswith("report_row_concept")]


def test_a_registered_report_still_held_by_its_own_concept_is_reported(tmp_path: Path) -> None:
    ontology = {**copy.deepcopy(ONTOLOGY), "reports": [REPORT]}
    ontology["representations"][1]["kind"] = "core"
    assert [f.split()[0] for f in _findings(tmp_path, ontology)] == ["report_row_concept"]


def test_metrics_that_differ_must_say_how(tmp_path: Path) -> None:
    ontology = _registered()
    twin = {**ontology["metrics"][0], "id": "metric:disbursed_card", "name": "card"}
    ontology["metrics"].append(twin)
    (line,) = _findings(tmp_path, ontology)
    assert line.startswith("metrics_differ_unsaid") and "metric:disbursed_card" in line
    assert _findings(tmp_path, ontology, "metric:disbursed_card variant skip: kept apart") == []
    twin["variant_of"] = {"metric": "metric:disbursed", "difference": "card only"}
    assert _findings(tmp_path, ontology) == []
    # two variants of one base are told apart through it
    ontology["metrics"].append({**twin, "id": "metric:disbursed_cash"})
    assert _findings(tmp_path, ontology) == []


def test_a_report_carries_rules_and_owes_a_place_for_each_column(tmp_path: Path) -> None:
    found = _findings(tmp_path, _registered(), digest=DIGEST)
    assert [f.split()[0] for f in found] == ["report_column_left_out", "unabsorbed_rule"]
    assert "q2_amt" in found[0] and "q1_amt" not in found[0] and "etl_time" not in found[0]
    assert f"{WEEKLY}#r3" in found[1]
    told = f"{WEEKLY}.q2_amt report skip: always null\n{WEEKLY}#r3 skip: picks the partition"
    assert _findings(tmp_path, _registered(), told, DIGEST) == []
