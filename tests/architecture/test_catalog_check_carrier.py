"""``relation_without_carrier`` in the catalog completeness check.

A relation between two concepts is drafted from a column of one concept's table that holds
the other concept's identifier (a foreign identifier). A relation no such column carries has
nothing in the tables behind it -- only its definition says so. The check reports an
association or composition both of whose ends have a table of their own while no foreign
identifier links them. A role's table binds its player's identifiers as its own
(``binding_owners``), and an identifier names the roles its concept plays (``_named_by``),
so a column on either side of a role counts. A self relation needs a column naming another
instance of the same concept. A binding naming the relation in ``relation`` carries it.
``<relation id> carrier skip: <reason>`` in ``catalog_changes.md`` clears one.

The tests run the script as the runbook does, on a made-up catalog.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
KIND = "relation_without_carrier"


def _attr(concept: str, name: str) -> dict:
    return {"id": f"attr:{concept}.{name}", "name": name}


def _catalog() -> dict:
    """A task table holding the queue's code: the task-queue relation is carried."""
    return {
        "doc_format": "ontology-json/3",
        "concepts": [
            {"id": "concept:queue", "kind": "entity", "attributes": [_attr("queue", "desc")]},
            {"id": "concept:task", "kind": "entity", "attributes": [_attr("task", "amount")]},
            {"id": "concept:customer", "kind": "entity", "attributes": [_attr("customer", "name")]},
            {"id": "concept:debtor", "kind": "role", "player": "concept:customer",
             "attributes": [_attr("debtor", "level")]},
        ],
        "identifiers": [
            {"id": "id:task_id", "identifies": "concept:task"},
            {"id": "id:queue_cd", "identifies": "concept:queue"},
            {"id": "id:cust_id", "identifies": "concept:customer"},
        ],
        "relations": [
            {"id": "rel:task_in_queue", "kind": "association", "from": "concept:task",
             "to": "concept:queue", "name": "排在"},
        ],
        "representations": [
            {"table": "demo_dwd.task_det", "concept": "concept:task", "bindings": [
                {"column": "task_id", "to": "identifier", "ref": "id:task_id"},
                {"column": "queue_cd", "to": "foreign_identifier", "ref": "id:queue_cd"},
                {"column": "amount", "to": "attribute", "ref": "attr:task.amount"},
            ]},
            {"table": "demo_dwd.queue_dim", "concept": "concept:queue", "bindings": [
                {"column": "queue_cd", "to": "identifier", "ref": "id:queue_cd"},
                {"column": "queue_desc", "to": "attribute", "ref": "attr:queue.desc"},
            ]},
            {"table": "demo_dwd.customer_info", "concept": "concept:customer", "bindings": [
                {"column": "cust_id", "to": "identifier", "ref": "id:cust_id"},
                {"column": "cust_name", "to": "attribute", "ref": "attr:customer.name"},
            ]},
            {"table": "demo_dwd.debtor_det", "concept": "concept:debtor", "bindings": [
                {"column": "cust_id", "to": "identifier", "ref": "id:cust_id"},
                {"column": "debtor_level", "to": "attribute", "ref": "attr:debtor.level"},
            ]},
        ],
    }


def _relation(rid: str, a: str, b: str, kind: str = "association") -> dict:
    return {"id": rid, "kind": kind, "from": a, "to": b, "name": rid}


def _rep(catalog: dict, table: str) -> dict:
    return next(r for r in catalog["representations"] if r["table"] == table)


def _run(tmp_path: Path, catalog: dict, changes: str | None = None) -> list[str]:
    path = tmp_path / "ontology.json"
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    extra = []
    if changes is not None:
        notes = tmp_path / "catalog_changes.md"
        notes.write_text(changes, encoding="utf-8")
        extra = ["--changes", str(notes)]
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *extra], capture_output=True, text=True,
        encoding="utf-8",
    )
    assert result.returncode in (0, 1), result.stderr
    return [line for line in result.stdout.splitlines() if line.startswith(KIND + " ")]


def test_a_carried_relation_passes(tmp_path):
    assert _run(tmp_path, _catalog()) == []


def test_a_relation_with_no_column_between_its_ends_is_reported(tmp_path):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:task_for_customer", "concept:task", "concept:customer"))
    (line,) = _run(tmp_path, catalog)
    assert line.startswith(f"{KIND}  rel:task_for_customer：")
    assert "concept:task" in line and "concept:customer" in line


def test_a_column_on_the_other_end_carries_it_too(tmp_path):
    catalog = _catalog()
    catalog["relations"] = [_relation("rel:queue_has_task", "concept:queue", "concept:task")]
    assert _run(tmp_path, catalog) == []


@pytest.mark.parametrize("kind", ["composition", "association"])
def test_both_kinds_are_checked(tmp_path, kind):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:x", "concept:task", "concept:customer", kind))
    assert len(_run(tmp_path, catalog)) == 1


def test_other_kinds_are_not_checked(tmp_path):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:x", "concept:debtor", "concept:customer", "generalization"))
    assert _run(tmp_path, catalog) == []


def test_an_end_without_a_table_is_not_judged(tmp_path):
    catalog = _catalog()
    catalog["concepts"].append({"id": "concept:report", "kind": "entity", "attributes": [_attr("report", "x")]})
    catalog["relations"].append(_relation("rel:report_of_task", "concept:report", "concept:task"))
    assert _run(tmp_path, catalog) == []


def test_a_role_table_holding_the_other_ends_identifier_carries_it(tmp_path):
    catalog = _catalog()
    _rep(catalog, "demo_dwd.debtor_det")["bindings"].append(
        {"column": "task_id", "to": "foreign_identifier", "ref": "id:task_id"}
    )
    catalog["relations"].append(_relation("rel:debtor_owns_task", "concept:debtor", "concept:task"))
    assert _run(tmp_path, catalog) == []


def test_a_column_naming_the_player_carries_a_relation_to_its_role(tmp_path):
    """The task table holds the customer's id; a relation from the task to the debtor role
    (played by the customer) is carried by it."""
    catalog = _catalog()
    _rep(catalog, "demo_dwd.task_det")["bindings"].append(
        {"column": "cust_id", "to": "foreign_identifier", "ref": "id:cust_id"}
    )
    catalog["relations"].append(_relation("rel:task_for_debtor", "concept:task", "concept:debtor"))
    assert _run(tmp_path, catalog) == []


def test_a_binding_naming_the_relation_carries_it(tmp_path):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:task_reopens_queue", "concept:task", "concept:queue"))
    _rep(catalog, "demo_dwd.task_det")["bindings"][1]["relation"] = "rel:task_reopens_queue"
    # the column now carries the named relation only; the other one has no carrier left
    lines = _run(tmp_path, catalog)
    assert [line.split("：", 1)[0] for line in lines] == [f"{KIND}  rel:task_in_queue"]


def test_a_self_relation_needs_a_column_naming_another_instance(tmp_path):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:task_follows_task", "concept:task", "concept:task"))
    assert len(_run(tmp_path, catalog)) == 1
    _rep(catalog, "demo_dwd.task_det")["bindings"].append(
        {"column": "prev_task_id", "to": "foreign_identifier", "ref": "id:task_id",
         "self_reference": True}
    )
    assert _run(tmp_path, catalog) == []


def test_a_skip_line_clears_it(tmp_path):
    catalog = _catalog()
    catalog["relations"].append(_relation("rel:task_for_customer", "concept:task", "concept:customer"))
    changes = "- `rel:task_for_customer` carrier skip: 两表之间只有业务约定，没有列\n"
    assert _run(tmp_path, catalog, changes) == []


def test_a_catalog_without_relations_passes(tmp_path):
    catalog = copy.deepcopy(_catalog())
    catalog.pop("relations")
    assert _run(tmp_path, catalog) == []
