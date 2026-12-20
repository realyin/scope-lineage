"""``skills/scope-lineage-ontology/scripts/table_candidates.py``: with platform table
profiles, S3's candidate lists gain the platform's downstream task counts, the dimension
tables the profiles read meanings from, and the tables the platform joins to that the
corpus never mentions -- facts for choosing tables, no ranking rule of its own."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "scope-lineage-ontology" / "scripts" / "table_candidates.py"


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location("table_candidates", SCRIPT)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def _profile(table, tasks, joins=(), dimension=None):
    columns = [{"column": "status", "dimension": {"table": dimension, "code_column": "c", "name_column": "n",
                                                  "linked_by": "declared", "meanings": {}}}] if dimension else []
    return {"doc_format": "table-profile/1", "table": table, "columns": columns,
            "usage": {"consumer_tasks": tasks, "joins": [
                {"target": t, "pairs": [["k", "k"]], "join_type": "LEFT", "self_join": False,
                 "task_ids": list(range(n)), "unresolved_task_ids": []} for t, n in joins]}}


def test_candidates_gain_platform_facts(module, tmp_path, capsys) -> None:
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    for doc in (_profile("d.order", 40, joins=[("d.cust", 5), ("x.absent", 3), ("x.absent2", 1)], dimension="dim.status"),
                _profile("d.cust", 12), _profile("dim.status", 90)):
        (profiles / f"{doc['table']}.json").write_text(json.dumps(doc), encoding="utf-8")
    tables = {"tables": [
        {"table": "d.order", "produced_by": [{"task": "t1"}], "consumed_by": []},
        {"table": "d.cust", "produced_by": [], "consumed_by": [{"task": "t1"}]},
        {"table": "d.unprofiled", "produced_by": [{"task": "t2"}], "consumed_by": []},
    ]}
    (tmp_path / "tables.json").write_text(json.dumps(tables), encoding="utf-8")
    assert module.main([str(profiles), str(tmp_path / "tables.json")]) == 0
    out = capsys.readouterr().out
    assert "d.order\twritten\t40\n" in out
    assert "d.cust\tsource\t12\n" in out
    assert "d.unprofiled\twritten\t-\n" in out
    assert "dim.status\t1\td.order.status\n" in out            # dimension table candidate
    assert "x.absent\t3\td.order\n" in out                      # missing-table candidate
    assert out.index("x.absent\t") < out.index("x.absent2\t")
    assert "d.cust\t5" not in out.split("## 缺表候选")[1]      # in the corpus: not missing
