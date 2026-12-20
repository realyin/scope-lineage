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
