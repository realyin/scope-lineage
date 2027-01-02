"""``catalog_check.py`` on answers the drafter owes: values read in the data that a code set lacks,
dimension tables with no concept, and skip reasons that point at nothing. Made-up lending data."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
KINDS = ("measured_values_unlisted", "dimension_without_concept", "skip_reason_unfounded")
LOAN = "demo_dwd.dwd_loan_df"


def _findings(tmp_path: Path, ontology: dict, digest: dict | None = None, changes: str = "") -> list[str]:
    (tmp_path / "ontology.json").write_text(json.dumps({"doc_format": "ontology-json/3", **ontology}), encoding="utf-8")
    (tmp_path / "digest.json").write_text(
        json.dumps({"doc_format": "catalog-digest/1", "tables": [], **(digest or {})}), encoding="utf-8")
    (tmp_path / "changes.md").write_text(changes, encoding="utf-8")
    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "ontology.json"), "--digest", str(tmp_path / "digest.json"),
         "--changes", str(tmp_path / "changes.md")], capture_output=True, text=True, encoding="utf-8")
    assert run.returncode in (0, 1), run.stderr
    return [line for line in run.stdout.splitlines() if line.startswith(KINDS)]


def _measured(unlisted: list[str], holds: list[str] | None = None, **code_set) -> dict:
    binding = {"column": "status", "to": "attribute", "ref": "attr:loan.status", **({"holds": holds} if holds else {})}
    return {
        "code_sets": [{"id": "code:status", "name": "s", "values": [{"value": "1", "meaning": "正常"}], **code_set}],
        "representations": [{"table": LOAN, "concept": "concept:loan", "bindings": [binding]}],
        "evidence": {"representations": {}, "bindings": {f"{LOAN}.status": {"measured": {
            "code_sets": ["code:status"], "values": [{"value": v, "rows": 7} for v in unlisted],
            "unlisted_values": unlisted}}}}}


def test_a_few_values_a_set_lacks_are_asked_about_one_by_one(tmp_path: Path) -> None:
    (line,) = _findings(tmp_path, _measured(["2", "", "正常"]))
    assert "code:status" in line and "'2' 7 行" in line and "正常" not in line
    assert _findings(tmp_path, _measured(["", "正常"])) == []
    assert _findings(tmp_path, _measured(["2"]), changes="`code:status` values skip: test rows") == []
    assert _findings(tmp_path, _measured(["逾期"], holds=["meaning"])) == []
    assert _findings(tmp_path, _measured(["2"], status="deprecated")) == []


def test_a_set_that_lacks_many_only_has_to_name_their_table(tmp_path: Path) -> None:
    many = [str(n) for n in range(100, 121)]
    (line,) = _findings(tmp_path, _measured(many))
    assert "21 个值" in line and "lookup" in line and "120" not in line
    assert _findings(tmp_path, _measured(many, lookup={"table": "demo_dim.dim_status", "code_column": "cd"})) == []
    # a lookup does not excuse the few
    assert len(_findings(tmp_path, _measured(["2"], lookup={"table": "d.t", "code_column": "cd"}))) == 1


def _dimension(to: str) -> tuple[dict, dict]:
    return (
        {"representations": [{"table": LOAN, "concept": "concept:loan", "bindings": [
            {"column": "branch_cd", "to": to, "ref": "x"}]}]},
        {"dimension_references": [{"table": "dim.dim_branch", "spellings": ["dim.dim_branch", "dim.dim_brnach"],
                                   "columns": [f"{LOAN}.branch_cd", "demo_dwd.dwd_repay_di.branch"], "tables": 2}]})


def test_a_dimension_several_tables_name_wants_a_concept_or_an_answer(tmp_path: Path) -> None:
    ontology, digest = _dimension("attribute")
    (line,) = _findings(tmp_path, ontology, digest)
    assert line.startswith("dimension_without_concept  dim.dim_branch") and f"{LOAN}.branch_cd" in line
    assert _findings(tmp_path, *_dimension("foreign_identifier")) == []
    for name in ("dim.dim_branch", "`dim.dim_brnach`"):
        assert _findings(tmp_path, ontology, digest, f"{name} concept skip: a shared code") == []


def _rules(derivation: bool = False, mark: bool = True) -> dict:
    return {"tables": [{
        "table": LOAN, "scope": ["只含有效借据"],
        "rules": [{"id": "r1", "kind": "filter", "text": "只含有效借据", **({"in_scope": True} if mark else {})},
                  {"id": "r2", "kind": "filter", "text": "右侧只取当天分区"},
                  {"id": "r3", "kind": "derive", "text": "status：空串写成 NULL"}],
        "state_columns": [{"column": "status", "meaning": "状态", **({"derivation": "nullif(s, '')"} if derivation else {})}],
        "descriptive_columns": [{"column": "note", "meaning": "备注", "derivation": "原样取"}]}]}


def _skips(*lines: tuple[str, str]) -> str:
    return "".join(f"`{LOAN}#{rule}` skip: {reason}\n" for rule, reason in lines)


def _reasons(tmp_path: Path, digest: dict, *lines: tuple[str, str]) -> list[str]:
    return [f for f in _findings(tmp_path, {}, digest, _skips(*lines)) if f.startswith("skip_reason")]


def test_a_reason_naming_the_scope_is_held_against_the_scope(tmp_path: Path) -> None:
    (line,) = _reasons(tmp_path, _rules(), ("r1", "已在 scope 中说明"), ("r2", "已在 scope 中说明"))
    assert "r2 的 skip 理由" in line and "r1" not in line
    assert _reasons(tmp_path, _rules(), ("r2", "只决定右侧读哪个分区")) == []
    # a digest written before rules were marked: any scope will do
    assert _reasons(tmp_path, _rules(mark=False), ("r2", "已在 scope 中说明")) == []


def test_a_reason_naming_the_derivation_wants_one_on_the_rules_column(tmp_path: Path) -> None:
    (line,) = _reasons(tmp_path, _rules(), ("r3", "在绑定 derivation 里写"))
    assert "derivation" in line and "r3" in line
    assert _reasons(tmp_path, _rules(derivation=True), ("r3", "在绑定 derivation 里写")) == []
    # a load time has no definition anybody would look for
    technical = _rules()
    technical["tables"][0]["rules"][2]["text"] = "etl_time：取任务运行时间"
    technical["tables"][0]["technical_columns"] = ["etl_time"]
    assert _reasons(tmp_path, technical, ("r3", "在绑定 derivation 里写")) == []
