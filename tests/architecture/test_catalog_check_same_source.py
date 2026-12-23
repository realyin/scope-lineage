"""``same_source_bound_apart`` in the catalog completeness check.

Two columns of different tables that the lineage takes as they are from one column of one
upstream table hold the same values. A catalog that binds them to two identifiers cannot join
the two tables. The names and comments of the columns do not show it, the lineage does
(``artifacts/**/lineage.json``, read with ``--lineage``). Two attributes of one concept, or an
identifier here and an attribute there, are only listed for a person.
``<db.table.column> source skip: <reason>`` in ``catalog_changes.md`` leaves a column out.

The tests run the script as the runbook does, on a made-up lending catalog.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
KIND = "same_source_bound_apart"
LOAN, REPAY, BRANCH = "demo_dwd.loan_det", "demo_dwd.repayment_det", "demo_ods.branch_info"


def _field(table: str, column: str, transform: str = "DIRECT", **more) -> dict:
    return {"source_kind": "physical_field", "table": f"lake.{table}", "column": column,
            "transform": transform, **more}


def _row(table: str, column: str, *sources: dict, conditions: tuple = (), **more) -> dict:
    return {"table": f"lake.{table}", "column": column, "value_sources": list(sources),
            "value_condition_sources": list(conditions), "trace_complete": True, **more}


def _prior(table: str, column: str) -> dict:
    return {"source_kind": "prior_table_state", "table": f"lake.{table}", "column": column}


def _bind(column: str, ref: str, to: str | None = None, **more) -> dict:
    kind = to or ("foreign_identifier" if ref.startswith("id:") else "attribute")
    return {"column": column, "to": kind, "ref": ref, **more}


def _catalog(loan: list[dict], repay: list[dict]) -> dict:
    """Two entities with a table each; ``loan`` / ``repay``: the bindings under test."""
    def attrs(concept: str, *names: str) -> list[dict]:
        return [{"id": f"attr:{concept}.{n}", "name": n} for n in names]

    return {
        "doc_format": "ontology-json/3",
        "concepts": [
            {"id": "concept:loan", "kind": "entity", "attributes": attrs("loan", "remark", "opened", "started")},
            {"id": "concept:repayment", "kind": "entity", "attributes": attrs("repayment", "remark", "opened")},
        ],
        "identifiers": [{"id": i} for i in ("id:branch", "id:org", "id:region")],
        "relations": [],
        "representations": [
            {"table": LOAN, "concept": "concept:loan", "bindings": loan},
            {"table": REPAY, "concept": "concept:repayment", "bindings": repay},
        ],
    }


def _run(tmp_path: Path, catalog: dict, rows: dict[str, list[dict]] | None, changes: str = ""):
    """Run the check; ``rows``: task -> its ``end_to_end_lineage`` (``None``: no ``--lineage``)."""
    (tmp_path / "ontology.json").write_text(json.dumps(catalog), encoding="utf-8")
    (tmp_path / "changes.md").write_text(changes, encoding="utf-8")
    argv = [sys.executable, str(SCRIPT), str(tmp_path / "ontology.json"), "--changes", str(tmp_path / "changes.md")]
    if rows is not None:
        artifacts = tmp_path / "artifacts"
        artifacts.mkdir()
        for task, lineage in rows.items():
            (artifacts / task).mkdir()
            (artifacts / task / "lineage.json").write_text(
                json.dumps({"schema_version": "2.0", "end_to_end_lineage": lineage}), encoding="utf-8")
        argv += ["--lineage", str(artifacts)]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8")


def _found(done) -> list[str]:
    assert done.returncode in (0, 1), done.stderr
    return [line for line in done.stdout.splitlines() if line.startswith(KIND)]


APART = ([_bind("branch_code", "id:branch")], [_bind("org_code", "id:org")])
ROWS = {
    "loan_det": [_row(LOAN, "branch_code", _prior(LOAN, "branch_code"), _field(BRANCH, "code"))],
    "repayment_det": [_row(REPAY, "org_code", _field(BRANCH, "code"))],
}


def test_one_source_column_bound_to_two_identifiers_is_a_finding(tmp_path):
    done = _run(tmp_path, _catalog(*APART), ROWS)
    (line,) = _found(done)
    for said in (f"{BRANCH}.code", f"{LOAN}.branch_code", f"{REPAY}.org_code", "id:branch", "id:org", "source skip"):
        assert said in line
    assert done.returncode == 1 and done.stdout.rstrip().endswith("1 finding(s)")


def test_the_same_identifier_is_not_a_finding(tmp_path):
    catalog = _catalog([_bind("branch_code", "id:branch")], [_bind("org_code", "id:branch")])
    done = _run(tmp_path, catalog, ROWS)
    assert _found(done) == [] and done.returncode == 0


@pytest.mark.parametrize("cardinality, found", [("one_to_one", 0), ("many_to_one", 1)])
def test_identifiers_mapped_one_to_one_can_be_joined(tmp_path, cardinality, found):
    catalog = _catalog(*APART)
    catalog["identifiers"][1]["maps_to"] = [{"identifier": "id:branch", "cardinality": cardinality}]
    assert len(_found(_run(tmp_path, catalog, ROWS))) == found


@pytest.mark.parametrize("row", [
    _row(REPAY, "org_code", _field(BRANCH, "code", "EXPRESSION")),
    _row(REPAY, "org_code", _field(BRANCH, "code"), _field("demo_ods.org_info", "code")),
    _row(REPAY, "org_code", _field(BRANCH, "code"), {"source_kind": "generated", "transform": "CONSTANT"}),
    _row(REPAY, "org_code", _field(BRANCH, "code"), conditions=({"table": BRANCH, "column": "kind"},)),
    _row(REPAY, "org_code", _field(BRANCH, "code"), trace_complete=False),
    _row(REPAY, "org_code", _field(BRANCH, "code", session_scoped=True)),
    _row(REPAY, "org_code", _field(BRANCH, "region_code")),
], ids=["expression", "two sources", "or a constant", "conditional", "incomplete", "temp view", "other column"])
def test_a_column_not_taken_as_it_is_from_that_one_column_is_not_compared(tmp_path, row):
    assert _found(_run(tmp_path, _catalog(*APART), {**ROWS, "repayment_det": [row]})) == []


def test_a_column_two_tasks_write_from_different_sources_is_not_compared(tmp_path):
    rows = {**ROWS, "repayment_fix": [_row(REPAY, "org_code", _field("demo_ods.org_info", "code"))]}
    assert _found(_run(tmp_path, _catalog(*APART), rows)) == []
    # nor when the second task does not take it as it is
    (tmp_path / "b").mkdir()
    rows["repayment_fix"] = [_row(REPAY, "org_code", _field(BRANCH, "code", "EXPRESSION"))]
    assert _found(_run(tmp_path / "b", _catalog(*APART), rows)) == []


def test_two_columns_of_one_table_are_told_apart_on_purpose(tmp_path):
    """A table that joins one lookup table twice (a branch and its region) binds the two
    columns apart; the other table binding one of them the same way changes nothing."""
    catalog = _catalog(
        [_bind("branch_code", "id:branch"), _bind("region_code", "id:region")], [_bind("org_code", "id:region")])
    rows = {**ROWS, "loan_det": [_row(LOAN, "branch_code", _field(BRANCH, "code")),
                                 _row(LOAN, "region_code", _field(BRANCH, "code"))]}
    assert _found(_run(tmp_path, catalog, rows)) == []


def test_names_are_compared_without_catalog_prefix_or_case(tmp_path):
    rows = {**ROWS, "repayment_det": [_row(REPAY.upper(), "ORG_CODE", _field(BRANCH.upper(), "CODE"))]}
    assert len(_found(_run(tmp_path, _catalog(*APART), rows))) == 1


def test_a_skip_line_on_either_column_clears_it(tmp_path):
    for n, at in enumerate((f"{LOAN}.branch_code", f"`{REPAY}.org_code`")):
        (tmp_path / str(n)).mkdir()
        done = _run(tmp_path / str(n), _catalog(*APART), ROWS, changes=f"- {at} source skip: 两级机构共用一张维度表\n")
        assert _found(done) == [] and done.returncode == 0


def _attributes(tmp_path, repay_concept: str, ref: str, changes: str = ""):
    catalog = _catalog([_bind("opened_at", "attr:loan.opened")], [_bind("start_at", ref)])
    catalog["representations"][1]["concept"] = repay_concept
    source = "demo_ods.loan_apply"
    return _run(tmp_path, catalog, {
        "loan_det": [_row(LOAN, "opened_at", _field(source, "open_time"))],
        "repayment_det": [_row(REPAY, "start_at", _field(source, "open_time"))],
    }, changes)


def test_two_attributes_of_one_concept_are_listed_but_not_counted(tmp_path):
    done = _attributes(tmp_path, "concept:loan", "attr:loan.started")
    assert _found(done) == [] and done.returncode == 0
    assert "供人看（不计入）：1 组" in done.stdout
    assert "attr:loan.opened" in done.stdout and "attr:loan.started" in done.stdout
    (tmp_path / "b").mkdir()
    done = _attributes(tmp_path / "b", "concept:loan", "attr:loan.started", f"{REPAY}.start_at source skip: 口径不同")
    assert "attr:loan.started" not in done.stdout


def test_attributes_of_two_concepts_are_each_its_own(tmp_path):
    """A fact table keeping a copy of another object's value is ordinary."""
    assert "attr:repayment.opened" not in _attributes(tmp_path, "concept:repayment", "attr:repayment.opened").stdout


def test_an_identifier_here_and_an_attribute_there_is_listed(tmp_path):
    catalog = _catalog([_bind("branch_code", "id:branch")], [_bind("org_code", "attr:repayment.remark")])
    done = _run(tmp_path, catalog, ROWS)
    assert _found(done) == []
    assert "供人看（不计入）：1 组" in done.stdout and "attr:repayment.remark" in done.stdout


def test_without_lineage_it_says_nothing_was_compared(tmp_path):
    done = _run(tmp_path, _catalog(*APART), None)
    assert _found(done) == [] and "没查" in done.stdout and "--lineage" in done.stdout


def test_a_table_without_lineage_is_named(tmp_path):
    done = _run(tmp_path, _catalog(*APART), {"loan_det": ROWS["loan_det"]})
    (line,) = [line for line in done.stdout.splitlines() if "没有血缘" in line]
    assert REPAY in line and LOAN not in line


def test_a_folder_with_no_lineage_is_refused(tmp_path):
    done = _run(tmp_path, _catalog(*APART), {})
    assert done.returncode == 2 and "lineage.json" in done.stderr and "finding(s)" not in done.stdout
    (tmp_path / "artifacts").rmdir()
    done = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "ontology.json"), "--lineage",
                           str(tmp_path / "artifacts")], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 2


def test_the_runbook_passes_the_lineage_and_the_drafter_is_told_to_compare_sources():
    references = REPO / "skills" / "scope-lineage-ontology" / "references"
    step = (references / "steps" / "S10g.md").read_text(encoding="utf-8")
    assert '--lineage "$RUN/artifacts" "${PD[@]}"' in step and KIND in step and "source skip" in step
    template = (references / "templates" / "T5.md").read_text(encoding="utf-8")
    assert KIND in template and "`derivation`" in template
