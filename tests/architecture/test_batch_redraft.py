"""``redraft_set.py``: in a later batch, which tables S10 drafts again and which keep the previous catalog's
representation. A table is drafted again when it is new (no document carried), when its document's body changed
since it was carried, or when the starting catalog has no representation of it; a representation of a table no
longer in ``tables.txt`` is stripped too. Everything else keeps what the owner already confirmed."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts" / "batch"))
import doc_runs as DR  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts" / "batch" / "redraft_set.py"
KEPT, CHANGED, NEW, UNMAPPED, GONE = "d.kept_df", "d.changed_df", "d.new_df", "d.unmapped_df", "d.gone_df"
OTHER = "o.other_domain_df"  # in the catalog, never in this owner's tables.txt


def _doc(table: str, says: str) -> dict:
    return {"table": table, "packet_digest": "p-" + says, "summary": {"what": says},
            "task": {"upstream_tasks": [says], "id": "t"}}


def _run(tmp: Path) -> tuple[Path, Path]:
    run, prev = tmp / "run", tmp / "prev"
    start = prev / "merged"
    (run / "docs").mkdir(parents=True)
    (start / "mapping").mkdir(parents=True)
    (prev / "tables.txt").write_text("\n".join([KEPT, CHANGED, UNMAPPED, GONE]) + "\n", encoding="utf-8")
    (prev / "catalog_changes.md").write_text("\n".join([
        f"{KEPT}#r1 skip: only picks the partition",
        f"{CHANGED}#r2 skip: drafted again, so this line goes",
        f"{CHANGED}.code_col code skip: drafted again, so this line goes",
        "concept:x states skip: no state column in this batch",
        "attr:y.amount repeats skip: bound by a table drafted again, so this line goes",
        "concept:other empty skip: only a participant",
        "constraints.json con:x suggest: not a skip line",
        f"{GONE}#r1 skip: retired, so this line goes"]) + "\n", encoding="utf-8")
    (run / "tables.txt").write_text("\n".join([KEPT, CHANGED, NEW, UNMAPPED]) + "\n", encoding="utf-8")
    carried = {}
    for table in (KEPT, CHANGED, UNMAPPED):
        doc = _doc(table, "as carried")
        carried[table] = DR.body(doc)
        # a carried document restamped here: its packet digest and registrations change, its body does not
        doc = {**doc, "packet_digest": "p-here", "task": {**doc["task"], "upstream_tasks": ["restamped"]}}
        if table == CHANGED:
            doc["summary"] = {"what": "rewritten here"}
        (run / "docs" / f"{table}.json").write_text(json.dumps(doc), encoding="utf-8")
    (run / "docs" / f"{NEW}.json").write_text(json.dumps(_doc(NEW, "new")), encoding="utf-8")
    (run / "carried_from.json").write_text(json.dumps({"from": [str(tmp / "prev")], "docs": carried}), encoding="utf-8")
    reps = [{"table": t, "concept": "concept:x" if t == KEPT else "concept:y", "bindings": []} for t in (KEPT, GONE, OTHER)]
    reps.append({"table": CHANGED.upper(), "concept": "concept:y",
                 "bindings": [{"column": "amount", "to": "attribute", "ref": "attr:y.amount"}]})
    (start / "mapping" / "main.json").write_text(json.dumps({"representations": reps}), encoding="utf-8")
    return run, prev


def _call(*args) -> tuple[int, dict]:
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)


def test_only_tables_written_or_changed_here_are_drafted_again(tmp_path: Path) -> None:
    run, start = _run(tmp_path)
    code, out = _call(run, start)
    assert code == 0 and out["ok"] is True
    assert out["redraft"] == {CHANGED: "changed", NEW: "new", UNMAPPED: "no_representation"}
    assert out["keep"] == [KEPT]
    # retired: in the previous batch's tables.txt and not in this one; a table the catalog maps that neither batch
    # listed belongs to someone else (another domain, an earlier owner) and keeps its representation
    assert out["retired"] == [GONE]
    assert out["outside"] == [OTHER]
    assert (run / "classify" / "tables.redraft.txt").read_text(encoding="utf-8").split() == [CHANGED, NEW, UNMAPPED]
    # stripped from the starting catalog: what is drafted again and has a representation there, and what is retired
    assert (run / "classify" / "tables.strip.txt").read_text(encoding="utf-8").split() == [CHANGED, GONE]
    assert (run / "classify" / "tables.keep.txt").read_text(encoding="utf-8").split() == [KEPT, OTHER]
    # the previous batch's skip lines come along, except those naming a table drafted again or retired
    assert (run / "classify" / "skips.carried.txt").read_text(encoding="utf-8").splitlines() == [
        f"{KEPT}#r1 skip: only picks the partition", "concept:x states skip: no state column in this batch",
        "concept:other empty skip: only a participant"]


def test_a_run_that_carried_nothing_is_not_a_later_batch(tmp_path: Path) -> None:
    run, start = _run(tmp_path)
    (run / "carried_from.json").unlink()
    code, out = _call(run, start)
    assert code == 2 and out["stop"] == "not_a_later_batch"


def test_a_table_with_no_document_stops(tmp_path: Path) -> None:
    run, start = _run(tmp_path)
    (run / "docs" / f"{NEW}.json").unlink()
    code, out = _call(run, start)
    assert code == 2 and out["stop"] == "no_document" and out["tables"] == [NEW]


def test_a_starting_catalog_without_json_mapping_stops(tmp_path: Path) -> None:
    run, start = _run(tmp_path)
    (start / "merged" / "mapping" / "main.json").unlink()
    (start / "merged" / "mapping" / "main.yaml").write_text("representations: []\n", encoding="utf-8")
    code, out = _call(run, start)
    assert code == 2 and out["stop"] == "start_catalog"


GUARD = SCRIPT.with_name("confirmed_kept.py")


def _catalog(root: Path, *, concept: dict, constraint: dict, reps: list) -> Path:
    (root / "concepts").mkdir(parents=True)
    (root / "mapping").mkdir()
    (root / "catalog.json").write_text(json.dumps({"doc_format": "catalog-yaml/1", "name": "x"}), encoding="utf-8")
    (root / "concepts" / "main.json").write_text(json.dumps({"concepts": [concept]}), encoding="utf-8")
    (root / "constraints.json").write_text(json.dumps({"constraints": [constraint]}), encoding="utf-8")
    (root / "mapping" / "main.json").write_text(json.dumps({"representations": reps}), encoding="utf-8")
    return root


CONCEPT = {"id": "concept:x", "name": "X", "status": "confirmed", "source": "owner", "definition": "owner said",
           "attributes": [{"id": "attr:x.a", "name": "A", "status": "confirmed", "source": "owner"},
                          {"id": "attr:x.b", "name": "B"}]}
CONSTRAINT = {"id": "con:x", "status": "confirmed", "source": "owner", "rules": ["r1"], "notes": "n"}
REP = {"table": KEPT, "concept": "concept:x", "bindings": [{"column": "a", "to": "attribute", "ref": "attr:x.a"}]}


def _guard(tmp: Path, concept=CONCEPT, constraint=CONSTRAINT, reps=(REP,)) -> tuple[int, dict]:
    prev = _catalog(tmp / "prev", concept=CONCEPT, constraint=CONSTRAINT, reps=[REP])
    now = _catalog(tmp / "now", concept=concept, constraint=constraint, reps=list(reps))
    keep = tmp / "keep.txt"
    keep.write_text(KEPT + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(GUARD), str(prev), str(now), "--keep", str(keep)],
                       capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)


def test_what_the_owner_confirmed_and_kept_tables_come_through_unchanged(tmp_path: Path) -> None:
    # a new attribute on a confirmed concept, an unconfirmed attribute changed, a new table's representation: fine
    grown = {**CONCEPT, "attributes": [CONCEPT["attributes"][0], {"id": "attr:x.b", "name": "B2"},
                                       {"id": "attr:x.c", "name": "C"}]}
    code, out = _guard(tmp_path, concept=grown, reps=(REP, {"table": NEW, "concept": "concept:x"}))
    assert code == 0 and out["ok"] is True and out["confirmed"] == 3


def test_a_note_appended_to_a_confirmed_entry_is_reported(tmp_path: Path) -> None:
    code, out = _guard(tmp_path, constraint={**CONSTRAINT, "notes": "n; drafted words", "rules": ["r1", "r9"]})
    assert code == 1 and out["ok"] is False
    assert [(f["file"], f["entry"], f["what"]) for f in out["findings"]] == [("constraints.json", "con:x", "changed")]
    assert out["findings"][0]["fields"] == ["notes"]


def test_a_list_that_only_grew_on_a_confirmed_entry_is_listed_not_reported(tmp_path: Path) -> None:
    # T5 may point a confirmed constraint at a new table's rule: every old element is still there
    code, out = _guard(tmp_path, constraint={**CONSTRAINT, "rules": ["r1", "r9"]})
    assert code == 0 and out["findings"] == []
    assert out["appended"] == [{"file": "constraints.json", "entry": "con:x", "fields": ["rules"]}]
    code, out = _guard(tmp_path / "2", constraint={**CONSTRAINT, "rules": ["r9"]})
    assert code == 1 and out["findings"][0]["fields"] == ["rules"]


def test_a_confirmed_attribute_or_entry_gone_and_a_kept_representation_changed_are_reported(tmp_path: Path) -> None:
    lost = {**CONCEPT, "attributes": [CONCEPT["attributes"][1]]}
    rebound = {**REP, "bindings": []}
    code, out = _guard(tmp_path, concept=lost, reps=(rebound,))
    assert code == 1
    assert sorted((f["entry"], f["what"]) for f in out["findings"]) == [
        ("attr:x.a", "missing"), (KEPT, "kept_representation_changed")]


def test_a_previous_run_without_its_table_list_stops(tmp_path: Path) -> None:
    run, prev = _run(tmp_path)
    (prev / "tables.txt").unlink()
    code, out = _call(run, prev)
    assert code == 2 and out["stop"] == "previous_run"


def _reports(root: Path, *reports: dict) -> None:
    (root / "reports").mkdir(exist_ok=True)
    (root / "reports" / "main.json").write_text(json.dumps({"reports": list(reports)}), encoding="utf-8")


def test_a_table_known_only_as_a_report_is_kept_or_stripped_like_a_represented_one(tmp_path: Path) -> None:
    run, prev = _run(tmp_path)
    _reports(prev / "merged", {"table": UNMAPPED.upper()}, {"table": GONE})
    code, out = _call(run, prev)
    assert code == 0 and out["redraft"] == {CHANGED: "changed", NEW: "new"}
    assert out["keep"] == [KEPT, UNMAPPED]
    assert GONE in (run / "classify" / "tables.strip.txt").read_text(encoding="utf-8").split()


def test_a_kept_report_changed_or_gone_is_reported(tmp_path: Path) -> None:
    prev = _catalog(tmp_path / "prev", concept=CONCEPT, constraint=CONSTRAINT, reps=[])
    now = _catalog(tmp_path / "now", concept=CONCEPT, constraint=CONSTRAINT, reps=[])
    _reports(prev, {"table": KEPT, "refresh": "daily"}, {"table": NEW, "refresh": "daily"})
    keep = tmp_path / "keep.txt"
    keep.write_text(KEPT + "\n", encoding="utf-8")
    for reports, what in (([{"table": KEPT, "refresh": "weekly"}], "kept_report_changed"), ([], "kept_report_missing")):
        _reports(now, *reports)
        r = subprocess.run([sys.executable, str(GUARD), str(prev), str(now), "--keep", str(keep)],
                           capture_output=True, text=True)
        assert r.returncode == 1
        assert [(f["entry"], f["what"]) for f in json.loads(r.stdout)["findings"]] == [(KEPT, what)]
