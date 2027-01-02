"""``relation_candidate_unanswered`` in the catalog completeness check (``--profile-digest``).

``catalog digest --table-profiles`` lists the platform's joins that could be a relation the
catalog lacks: a ``direct`` candidate (two concepts joined on one's identifier) and a
``self`` candidate (one concept joined to itself). Each needs an answer once the catalog is
drafted: a relation between the two concepts the candidate's tables represent, or a line
``<db.table> <db.table> candidate skip: <reason>`` in ``catalog_changes.md``. A path through a
third concept (``via``) needs none. Without ``--profile-digest`` nothing is checked.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
KIND = "relation_candidate_unanswered"
ACCT, APPLY, BILL = "dwd.acct_info", "dwd.credit_apply", "dwd.loanbill"


def _ontology(relations=()):
    return {
        "doc_format": "ontology-json/3",
        "concepts": [{"id": f"concept:{c}", "kind": "entity", "attributes": []} for c in ("account", "apply", "loan")],
        "identifiers": [],
        "relations": list(relations),
        "representations": [{"table": t, "concept": c, "bindings": []}
                             for t, c in ((ACCT, "concept:account"), (APPLY, "concept:apply"), (BILL, "concept:loan"))],
    }


DIGEST = {"doc_format": "profile-digest/1", "relation_candidates": [
    {"class": "direct", "tables": [ACCT, APPLY], "tasks": 17, "pairs": [
        {"columns": [f"{ACCT}.apply_no", f"{APPLY}.apply_no"], "tasks": 11, "join_types": ["INNER"]}]},
    {"class": "self", "tables": [ACCT, ACCT], "tasks": 2, "pairs": [
        {"columns": [f"{ACCT}.master_contr_no", f"{ACCT}.contr_no"], "tasks": 2, "join_types": ["INNER"]}]},
    {"class": "via", "tables": [ACCT, BILL], "tasks": 3, "pairs": [
        {"columns": [f"{ACCT}.unique_id", f"{BILL}.unique_id"], "tasks": 3, "join_types": ["INNER"]}]},
]}


def _run(tmp_path: Path, ontology: dict, changes: str = "", digest=DIGEST) -> list[str]:
    paths = {}
    for name, data in (("ontology.json", ontology), ("profile-digest.json", digest)):
        paths[name] = tmp_path / name
        paths[name].write_text(json.dumps(data), encoding="utf-8")
    notes = tmp_path / "catalog_changes.md"
    notes.write_text(changes, encoding="utf-8")
    args = [str(paths["ontology.json"]), "--changes", str(notes)]
    if digest is not None:
        args += ["--profile-digest", str(paths["profile-digest.json"])]
    result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode in (0, 1), result.stderr
    return [line for line in result.stdout.splitlines() if line.startswith(KIND + " ")]


def test_each_direct_and_self_candidate_without_a_relation_is_reported(tmp_path):
    lines = _run(tmp_path, _ontology())
    assert len(lines) == 2
    assert ACCT in lines[0] and APPLY in lines[0] and "17 个任务" in lines[0] and "apply_no" in lines[0]
    assert "master_contr_no" in lines[1]


def test_a_relation_between_the_concepts_or_a_skip_line_answers_it(tmp_path):
    relations = [{"id": "rel:a", "kind": "association", "from": "concept:apply", "to": "concept:account"},
                 {"id": "rel:s", "kind": "association", "from": "concept:account", "to": "concept:account"}]
    assert _run(tmp_path, _ontology(relations)) == []
    skips = f"{APPLY} {ACCT} candidate skip: 申请号只是来源记录\n`{ACCT}` `{ACCT}` candidate skip: 主子合同另有表\n"
    assert _run(tmp_path, _ontology(), skips) == []


def test_without_the_profile_digest_nothing_is_checked(tmp_path):
    assert _run(tmp_path, _ontology(), digest=None) == []



def _gap(left, right, tasks=3) -> dict:
    return {"doc_format": "profile-digest/1", "relation_candidates": [
        {"class": "gap", "tables": [ACCT, BILL], "tasks": tasks, "pairs": [
            {"columns": [f"{ACCT}.{left}", f"{BILL}.{right}"], "tasks": tasks, "join_types": ["INNER"]}]}]}


def _findings(tmp_path, ontology, changes="", digest=None, kind="join_key_unbound"):
    (tmp_path / "o.json").write_text(json.dumps(ontology), encoding="utf-8")
    (tmp_path / "d.json").write_text(json.dumps(digest), encoding="utf-8")
    (tmp_path / "c.md").write_text(changes, encoding="utf-8")
    out = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "o.json"), "--changes", str(tmp_path / "c.md"),
                          "--profile-digest", str(tmp_path / "d.json")],
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode in (0, 1), out.stderr
    return [line for line in out.stdout.splitlines() if line.startswith(kind + " ")], out.stdout


def _with_bindings() -> dict:
    ontology = _ontology()
    for rep, (column, to, ref) in zip(ontology["representations"], (
            ("acct_no", "identifier", "id:acct_no"), ("apply_no", "identifier", "id:apply_no"),
            ("src_no", "attribute", "attr:loan.src_no"))):
        rep["bindings"] = [{"column": column, "to": to, "ref": ref}]
    return ontology


def test_a_key_joined_to_a_column_not_bound_as_one_needs_an_answer(tmp_path):
    lines, _ = _findings(tmp_path, _with_bindings(), digest=_gap("acct_no", "src_no"))
    assert len(lines) == 1 and f"{ACCT}.acct_no" in lines[0] and f"{BILL}.src_no" in lines[0]
    skip = f"{BILL} {ACCT} candidate skip: 只是同名流水\n"
    assert _findings(tmp_path, _with_bindings(), skip, _gap("acct_no", "src_no"))[0] == []


def test_a_join_of_two_plain_columns_or_of_no_resolved_task_needs_none(tmp_path):
    assert _findings(tmp_path, _with_bindings(), digest=_gap("open_date", "src_no"))[0] == []
    assert _findings(tmp_path, _with_bindings(), digest=_gap("acct_no", "src_no", tasks=0))[0] == []


def test_a_digest_made_before_the_tables_were_mapped_is_reported(tmp_path):
    digest = _gap("acct_no", "src_no")
    digest["relation_candidates"][0]["class"] = "unmapped"
    lines, _ = _findings(tmp_path, _with_bindings(), digest=digest, kind="profile_digest_stale")
    assert len(lines) == 1 and "onto/profile-digest.json" in lines[0]


def test_tables_often_joined_but_not_held_are_suggested_and_not_counted(tmp_path):
    digest = {"doc_format": "profile-digest/1", "relation_candidates": [], "missing_tables": [
        {"table": "dwd.cust_info", "tasks": 12, "from_tables": [ACCT], "columns": ["cust_id"],
         "identifier": "id:cust_id", "relations": ["rel:a"]},
        {"table": "tmp.one_off", "tasks": 1, "from_tables": [ACCT], "columns": ["x"]}]}
    _, out = _findings(tmp_path, _with_bindings(), digest=digest)
    _, without = _findings(tmp_path, _with_bindings(), digest={**digest, "missing_tables": []})
    assert "dwd.cust_info" in out and "rel:a" in out and "tmp.one_off" not in out
    assert out.splitlines()[-1] == without.splitlines()[-1]          # the count is the same
