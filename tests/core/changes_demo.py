"""A run directory over the demo catalog, and the change documents its tests apply to it."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scope_lineage.catalog import load_catalog
from scope_lineage.cli import main

from .catalog_demo import DEMO

RELATION = {
    "id": "rel:loan_lent_through_channel",
    "kind": "association",
    "from": "concept:loan",
    "to": "concept:channel",
    "name": "is lent through",
    "cardinality": {"from": "0..*", "to": "0..1"},
    "definition": "The channel the loan was applied for in.",
}
REL = {"kind": "relation", "id": RELATION["id"]}
LOAN = {"kind": "concept", "id": "concept:loan"}
WAIVER = {"kind": "code_set", "id": "code:waiver_type"}
INSTALLMENT = {"kind": "concept", "id": "concept:installment_loan"}


def make_run(tmp_path: Path, name: str = "run") -> Path:
    run = tmp_path / name
    shutil.copytree(DEMO, run / "merged")
    return run


def remerge(run: Path) -> None:
    """What S10e does: throw ``merged/`` away and merge it again from the drafts."""
    shutil.rmtree(run / "merged")
    shutil.copytree(DEMO, run / "merged")


def change(*ops: dict, basis: str = "owner", **more) -> dict:
    document = {"doc_format": "catalog-changes/1", "by": "demo-owner", "reason": "the owner said so",
                "basis": basis, "ops": list(ops), **more}
    if basis == "material":
        document.setdefault("evidence", ["demo_dwd.dwd_lending_loan_df"])
    return document


def add(target: dict, item: dict) -> dict:
    return {"op": "add", "target": target, "item": item}


def update(target: dict, field: str, **how) -> dict:
    return {"op": "update", "target": target, "field": field, **how}


def remove(target: dict) -> dict:
    return {"op": "remove", "target": target}


def merge_ops(target: dict, into: str) -> dict:
    return {"op": "merge", "target": target, "into": into}


def write_change(run: Path, document: dict) -> Path:
    path = run / "draft.json"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def changes(action: str, run: Path, *argv) -> int:
    return main(["catalog", "changes", action, str(run), *[str(arg) for arg in argv]])


def apply(run: Path, *ops: dict, **more) -> int:
    return changes("apply", run, write_change(run, change(*ops, **more)))


def undo(run: Path, seq: int, *argv) -> int:
    return changes("undo", run, seq, "--by", "demo-owner", "--reason", "taken back", "--basis", "owner", *argv)


def replay(run: Path, *argv) -> int:
    return changes("replay", run, "--by", "demo-editor", *argv)


def snapshot(root: Path) -> dict[str, bytes]:
    """Every file under ``root`` the catalog reads (hidden ones aside), byte for byte."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(root).parts)
    }


def content(run: Path) -> dict[str, object]:
    """The parsed catalog, for tests about meaning rather than about bytes."""
    return {document.file: document.data for document in load_catalog(run / "merged").documents}


def found(run: Path, kind: str, key: str, value: str) -> dict | None:
    return next((item for _file, item in load_catalog(run / "merged").records(kind)
                 if item.get(key) == value), None)


def concept(run: Path, concept_id: str = "concept:loan") -> dict:
    item = found(run, "concepts", "id", concept_id)
    assert item is not None
    return item


def ledger(run: Path) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted((run / "changes").glob("*.json"))]
