"""Adding a later batch of tables to a delivered run (``skills/scope-lineage-ontology/scripts/batch``).

A later batch is a new run: merge the batch onto the previous run's tasks, build the new run, carry the documents over,
classify each document from the run it was written against, do the work the classification asks, then mark. These
tests hold the rules the runbook relies on (appendix E): where a document came from is read from records only, the
work a classification asks cannot be skipped by marking, and a run, a classification and an adopt give one answer for
one state. The runs are the three demo tables of ``fixtures/batch``.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from tests.architecture import batch_harness as H
from tests.architecture.batch_harness import CU, DEMO, L, RP


@pytest.fixture(scope="module")
def first(tmp_path_factory) -> Path:
    """A first batch, documented and marked (read-only for the tests: copy it before changing it)"""
    root = tmp_path_factory.mktemp("batch_first")
    a = root / "a"
    H.build(a, H.tasks_a(root))
    H.seed(a)
    return a


def _own_first(tmp: Path, name: str = "a", mark: bool = True) -> Path:
    a = tmp / name
    H.build(a, H.tasks_a(tmp))
    H.seed(a, mark=mark)
    return a


# ---- building a run ------------------------------------------------------------------------------------------------


def test_a_built_run_records_its_inputs_and_identity(first: Path):
    i = json.loads((first / "inputs.json").read_text())
    assert i["batch"] == 1 and i["schema"] == "inputs/schema.json"
    assert all(i.get(f"{k}_sha256") for k in ("tasks", "artifacts", "packets", "corpus"))
    assert any((first / "artifacts").rglob("lineage.json"))
    assert (first / "inputs" / "history.json").is_file()
    assert H.run_id(first) == H.run_id(first, live=False) and H.run_id(first).startswith("r25:")


def test_a_rebuild_over_documents_asks_to_confirm_and_keeps_the_bookkeeping(tmp_path: Path):
    a = _own_first(tmp_path)
    (a / "env.sh").write_text("export RUN=x\n")
    (a / "ledger.md").write_text("# ledger\n")
    r = H.build(a, H.tasks_a(tmp_path), check=False)
    assert r.returncode == 2 and "REBUILD_DROPS_DOCS" in r.stderr
    assert (a / "docs" / f"{L}.json").is_file()
    H.build(a, H.tasks_a(tmp_path), REBUILD_DROPS_DOCS="1")
    assert not list((a / "docs").glob("*.json"))
    assert (a / "env.sh").read_text() == "export RUN=x\n" and (a / "ledger.md").is_file()


def test_a_run_is_built_from_a_tables_file(tmp_path: Path):
    tables = tmp_path / "tables.txt"
    tables.write_text(f"{RP}\n\n{CU}\n")
    r = H.build(tmp_path / "t", H.tasks_a(tmp_path), tables=[str(tables)])
    assert r.returncode == 0
    assert sorted(p.name for p in (tmp_path / "t" / "packets").iterdir()) == sorted([RP, CU])


# ---- the main flow -------------------------------------------------------------------------------------------------


def test_a_later_batch_classifies_from_the_run_each_document_was_written_in(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path)
    assert json.loads((b / "inputs.json").read_text())["batch"] == 2
    assert H.out("carry_over.py", first, b)["ok"] is True
    lists = tmp_path / "lists"
    c = H.classify(b, "--lists", lists)
    assert H.work(c) == {"dwd_lending_loan_df": "rewrite", "dwd_lending_repayment_di": "recheck", "dwd_party_customer_info_df": "move_record"}
    # nothing done yet: mark refuses each table with the work its classification asks
    m = H.mark(b)
    assert m["_rc"] == 2
    assert "rewrite" in m["refused"][L] and "recheck" in m["refused"][RP] and "fixed" in m["refused"][CU]
    # the fixed table: restamp moves its record here
    r = H.out("restamp.py", b, CU, "--verdict", b / "classify_docs.json", "--review")
    assert r["_rc"] == 0, r
    assert json.loads((b / "doc_runs.json").read_text())[CU]["run"] == str(b.resolve())
    # reviewing again is not the rewrite
    H.set_packet_digest(b, L)
    H.review(b, L)
    assert "still the one it classified" in H.mark(b, L)["refused"][L]
    # the rewrite and the recheck, done here
    H.rewrite(b, L)
    assert H.mark(b, L)["_rc"] == 0
    groups = json.loads((lists / "groups.json").read_text())
    for run, g in groups.items():
        if g["dir"]:
            H.py("recheck_prepare.py", b, run, b, g["dir"], check=True)
    state = json.loads((b / "upstream" / "state.json").read_text())
    assert state[RP]["state"] == "prepared" and L in (b / "upstream" / f"{RP}.md").read_text(encoding="utf-8")
    assert "no recheck of it finished" in H.mark(b, RP)["refused"][RP]
    assert not (b / "reviews" / f"{RP}.md").exists()        # recheck only: the old review is put aside as .prior.md
    shutil.copyfile(b / "reviews" / f"{RP}.prior.md", b / "reviews" / f"{RP}.md")
    H.set_packet_digest(b, RP)
    H.review(b, RP)
    later = time.time() + 2
    os.utime(b / "reviews" / f"{RP}.md", (later, later))
    assert H.out("recheck_finish.py", b)["finished"] == [RP]
    assert H.mark(b)["_rc"] == 0
    # done: classified again, every table is recorded here
    assert set(H.work(H.classify(b)).values()) == {"move_record"}


def test_a_batch_that_changes_nothing_only_moves_the_records(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path, batch=H.tasks_a(tmp_path))
    H.py("carry_over.py", first, b, check=True)
    c = H.classify(b)
    assert set(H.work(c).values()) == {"move_record"}
    for t in DEMO:
        assert H.out("restamp.py", b, t, "--verdict", b / "classify_docs.json", "--review")["_rc"] == 0
    assert H.mark(b)["_rc"] == 0


def test_a_document_carried_after_the_classification_is_refused_until_classified_again(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path)
    c = H.classify(b)
    assert c.get("note", "").startswith("no documents in this run yet")
    H.py("carry_over.py", first, b, check=True)
    for t in DEMO:
        H.set_packet_digest(b, t)
        H.review(b, t)
    m = H.mark(b)
    assert m["_rc"] == 2 and all("came from another run after the classification" in v for v in m["refused"].values())


def test_a_review_carried_from_another_run_is_not_a_review_here(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path, batch=H.tasks_a(tmp_path))
    H.py("carry_over.py", first, b, check=True)
    H.classify(b)
    H.set_packet_digest(b, CU)       # what restamp would do, by hand, without the review
    m = H.mark(b, CU)
    assert m["_rc"] == 2 and "does not record this run" in m["refused"][CU] or "fixed" in m["refused"][CU]


def test_a_record_naming_a_run_that_is_gone_rewrites(tmp_path: Path):
    a = _own_first(tmp_path)
    b = H.next_batch(a, tmp_path / "b", tmp_path)
    H.py("carry_over.py", a, b, check=True)
    shutil.rmtree(a)
    c = H.classify(b)
    assert set(H.work(c).values()) == {"rewrite"} and all("is gone" in v for v in c["doc_run_problems"].values())


def test_a_new_table_written_after_the_first_classification_counts_as_written_here(tmp_path: Path):
    a = tmp_path / "a"
    H.build(a, H.tasks_a(tmp_path), tables=[RP, CU])
    H.seed(a, tables=[RP, CU])
    b = tmp_path / "b"
    outdir, hist, rep = H.merge(a, H.tasks_a(tmp_path), tmp_path, "b")
    H.build(b, outdir, first=False, history=hist)
    H.py("carry_over.py", a, b, check=True)
    c = H.classify(b)
    assert L not in c["work"]
    H.seed(b, tables=[L], mark=False)
    c = H.classify(b)
    assert c["written_here"] == [L]
    assert H.mark(b, L)["_rc"] == 0


def test_a_new_table_written_before_the_first_classification_is_rewritten(tmp_path: Path):
    a = tmp_path / "a"
    H.build(a, H.tasks_a(tmp_path), tables=[RP, CU])
    H.seed(a, tables=[RP, CU])
    b = tmp_path / "b"
    outdir, hist, rep = H.merge(a, H.tasks_a(tmp_path), tmp_path, "b")
    H.build(b, outdir, first=False, history=hist)
    H.py("carry_over.py", a, b, check=True)
    H.seed(b, tables=[L], mark=False)
    c = H.classify(b)
    assert c["work"][L] == "rewrite" and c["written_here"] == []


def test_a_classification_left_pending_is_refused(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path, batch=H.tasks_a(tmp_path))
    H.py("carry_over.py", first, b, check=True)
    H.classify(b)
    p = b / "classify_docs.json"
    p.write_text(json.dumps({**json.loads(p.read_text()), "pending": "stopped"}))
    m = H.mark(b)
    assert m["_rc"] == 2 and all("did not finish" in v for v in m["refused"].values())


# ---- carrying the documents ----------------------------------------------------------------------------------------


def _handbook_run(tmp: Path, name: str = "old") -> Path:
    """a run in the current handbook's layout with three reviewed documents (no inputs.json, no records)"""
    old = tmp / name
    H.build(old, H.tasks_a(tmp))
    H.seed(old, mark=False)
    H.drop_run_lines(old)
    H.handbook_layout(old)
    return old


def test_a_carry_stopped_after_its_record_copies_with_the_body_it_records(tmp_path: Path):
    old = _handbook_run(tmp_path)
    a = tmp_path / "a"
    H.build(a, H.tasks_a(tmp_path), schema_path=H.schema(tmp_path, " (changed)"))
    H.carry_stopped_at(old, a, 1)
    assert (a / "carried_from.json").is_file() and not list((a / "docs").glob("*.json"))
    f = old / "docs" / f"{CU}.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    k = next(k for k, v in doc["summary"].items() if isinstance(v, str))
    doc["summary"][k] += "（旧运行里改过一句）"
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    H.py("carry_over.py", old, a, check=True)
    carried = json.loads((a / "carried_from.json").read_text())["docs"]
    assert carried[CU] == H.body_digest(a / "docs" / f"{CU}.json")
    c = H.classify(a)
    assert set(H.work(c).values()) == {"rewrite"} and c["written_here"] == []
    H.set_packet_digest(a, *DEMO)
    for t in DEMO:
        H.review(a, t)
    assert "still the one it classified" in H.mark(a, CU)["refused"][CU]
    assert len(H.mark(a)["refused"]) == 3


def test_a_carry_stopped_half_way_and_run_again_leaves_every_document_a_rewrite(tmp_path: Path):
    old = _handbook_run(tmp_path)
    a = tmp_path / "a"
    H.build(a, H.tasks_a(tmp_path))
    H.carry_stopped_at(old, a, 2)
    assert len(list((a / "docs").glob("*.json"))) == 1
    H.py("carry_over.py", old, a, check=True)
    assert len(json.loads((a / "carried_from.json").read_text())["docs"]) == 3
    c = H.classify(a)
    assert set(H.work(c).values()) == {"rewrite"} and c["written_here"] == []


def test_a_carry_names_a_document_that_does_not_read_and_writes_nothing(tmp_path: Path):
    old = _handbook_run(tmp_path)
    (old / "docs" / "demo_dwd.broken_table.json").write_text('{"half": ')
    a = tmp_path / "a"
    H.build(a, H.tasks_a(tmp_path))
    r = H.py("carry_over.py", old, a)
    assert r.returncode == 2 and "demo_dwd.broken_table.json" in r.stdout and "Traceback" not in r.stderr
    assert not (a / "carried_from.json").exists() and not list((a / "docs").glob("*.json"))


# ---- runs built otherwise: one answer each ---------------------------------------------------------------------------


@pytest.mark.parametrize("content", [None, "[]", "{"])
def test_a_run_with_no_readable_inputs_json_gets_one_answer(tmp_path: Path, content):
    old = _handbook_run(tmp_path)
    if content is not None:
        (old / "inputs.json").write_text(content)
    c = H.classify(old)
    assert c["_rc"] == 2 and c["stops"][0]["STOP"] == "no_inputs" and not (old / "classify_docs.json").exists()
    m = H.mark(old)
    assert m["_rc"] == 2 and all("has no inputs.json" in v for v in m["refused"].values())
    a = H.out("doc_runs.py", "adopt", old, "--written-here", "--first-batch")
    assert a["_rc"] == 2 and "has no inputs.json" in a["refused"]


def _pre_scheme_first_batch(tmp: Path, nobatch: bool = False) -> Path:
    a = _own_first(tmp, mark=False)
    H.drop_run_lines(a)
    H.drop_digests(a, batch=nobatch)
    return a


def test_a_first_batch_built_before_the_digests_is_adopted_on_the_owners_word(tmp_path: Path):
    a = _pre_scheme_first_batch(tmp_path)
    before = (a / "inputs.json").read_bytes()
    c = H.classify(a)
    assert c["stops"][0]["STOP"] == "no_identity" and "--written-here" in c["stops"][0]["action"]
    assert not (a / "classify_docs.json").exists()
    refused = H.out("doc_runs.py", "adopt", a)
    assert refused["_rc"] == 2 and "owner" in refused["refused"]
    assert (a / "inputs.json").read_bytes() == before and not (a / "doc_runs.json").exists()
    adopted = H.out("doc_runs.py", "adopt", a, "--written-here")
    assert sorted(adopted["adopted"]) == sorted(DEMO) and "not checked" in adopted["written_here"]
    assert H.mark(a)["_rc"] == 0


def test_with_no_digests_and_no_batch_mark_points_at_adopt(tmp_path: Path):
    a = _pre_scheme_first_batch(tmp_path, nobatch=True)
    m = H.mark(a)
    assert m["_rc"] == 2 and all("adopt RUN --written-here" in v and "neither" not in v for v in m["refused"].values())
    assert H.out("doc_runs.py", "adopt", a, "--written-here")["_rc"] == 2          # no batch recorded: the owner's word
    assert len(H.out("doc_runs.py", "adopt", a, "--written-here", "--first-batch")["adopted"]) == 3


def test_a_later_batch_with_no_digests_is_taken_by_neither_mark_nor_adopt(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path)
    H.py("carry_over.py", first, b, check=True)
    H.drop_digests(b)
    c = H.classify(b)
    assert "neither mark nor adopt" in c["stops"][0]["action"]
    m = H.mark(b)
    assert all("neither mark nor adopt" in v for v in m["refused"].values())
    a = H.out("doc_runs.py", "adopt", b, "--written-here")
    assert a["_rc"] == 2 and "batch 2" in a["refused"]


def test_an_adopt_stopped_half_way_writes_nothing(tmp_path: Path):
    a = _pre_scheme_first_batch(tmp_path)
    before = (a / "inputs.json").read_bytes()
    code = (
        f"import sys; sys.path.insert(0, {str(H.BATCH)!r}); import doc_runs as D\n"
        "n = [0]; real = D.entry\n"
        "def e(r, t):\n    n[0] += 1\n    if n[0] == 2: raise KeyboardInterrupt\n    return real(r, t)\n"
        f"D.entry = e\ntry: D.adopt({str(a)!r}, declared=True)\nexcept KeyboardInterrupt: pass\n"
    )
    import subprocess

    subprocess.run([sys.executable, "-c", code], check=True, env=H.env(), capture_output=True)
    assert (a / "inputs.json").read_bytes() == before and not (a / "doc_runs.json").exists()
    assert H.classify(a)["stops"][0]["STOP"] == "no_identity"
    assert len(H.out("doc_runs.py", "adopt", a, "--written-here")["adopted"]) == 3


def test_an_adopt_that_takes_nothing_leaves_inputs_json_as_it_was(tmp_path: Path):
    a = _pre_scheme_first_batch(tmp_path)
    for p in (a / "reviews").glob("*.md"):
        p.write_text(p.read_text(encoding="utf-8") + "reviewed_run_id: r25:another\n", encoding="utf-8")
    before = (a / "inputs.json").read_bytes()
    r = H.out("doc_runs.py", "adopt", a, "--written-here")
    assert r["adopted"] == [] and len(r["not_adopted"]) == 3
    assert (a / "inputs.json").read_bytes() == before and not (a / "doc_runs.json").exists()


def test_adopt_refuses_a_later_batch_and_a_run_documents_were_carried_into(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path)
    H.py("carry_over.py", first, b, check=True)
    assert H.out("doc_runs.py", "adopt", b, "--written-here")["_rc"] == 2
    assert "adopt is for" in H.out("doc_runs.py", "adopt", first, "--written-here")["refused"]


# ---- the pieces ------------------------------------------------------------------------------------------------------


def test_the_merge_stops_on_a_batch_that_looks_like_an_export_artifact(first: Path, tmp_path: Path):
    batch = tmp_path / "crlf"
    shutil.copytree(H.tasks_a(tmp_path), batch)
    for name in ("dwd_lending_loan_daily.json", "dwd_lending_repayment_daily.json"):
        p = batch / name
        d = json.loads(p.read_text(encoding="utf-8"))
        d["meta"]["sql"] = d["meta"]["sql"].replace("\n", "\r\n")
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    _, _, rep = H.merge(first, batch, tmp_path, "crlf")
    assert rep["_rc"] == 2 and any(s.startswith("suspect_export") for s in rep["stop"])
    assert not (tmp_path / "merged_crlf").exists()
    _, _, rep = H.merge(first, batch, tmp_path, "crlf2", "--confirm-export")
    assert rep["_rc"] == 0 and len(rep["changed"]) == 2


def test_a_changed_upstream_input_changes_the_run_identity(first: Path, tmp_path: Path):
    b = H.next_batch(first, tmp_path / "b", tmp_path, batch=H.tasks_a(tmp_path), schema_path=H.schema(tmp_path, " (changed)"))
    assert H.run_id(first) != H.run_id(b)
    a_in, b_in = (json.loads((r / "inputs.json").read_text()) for r in (first, b))
    assert a_in["tasks_sha256"] == b_in["tasks_sha256"] and a_in["sha256"]["schema"] != b_in["sha256"]["schema"]
    H.py("carry_over.py", first, b, check=True)
    w = H.work(H.classify(b))
    assert w["dwd_lending_repayment_di"] in ("recheck", "rewrite") and w["dwd_party_customer_info_df"] == "move_record"


def test_the_atomic_write_leaves_the_old_file_and_no_temporary_one(tmp_path: Path):
    sys.path.insert(0, str(H.BATCH))
    import doc_runs

    p = tmp_path / "x.json"
    p.write_text('{"old": 1}')
    with pytest.raises(TypeError):
        doc_runs.dump_atomic({"bad": object()}, str(p))
    assert json.loads(p.read_text()) == {"old": 1} and [x.name for x in tmp_path.iterdir()] == ["x.json"]


# ---- a document revised after its review (S7): the review's fix record --------------------------------------------


def _revise(run: Path, table: str) -> None:
    """S7 on TABLE: the review found something (high 1), the document was revised, semantic fixed recorded the fix"""
    from scope_lineage.semantics.digests import document_digest
    from scope_lineage.semantics.review_notes import with_fix_record

    f = run / "docs" / f"{table}.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    k = next(k for k, v in doc["summary"].items() if isinstance(v, str))
    doc["summary"][k] += "（按审读修订）"
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    p = run / "reviews" / f"{table}.md"
    text = p.read_text(encoding="utf-8").replace("\nhigh: 0", "\nhigh: 1", 1)
    p.write_text(with_fix_record(text, document_digest(doc)), encoding="utf-8")


def _registration_batch(tmp: Path) -> Path:
    d = tmp / "src_reg"
    shutil.copytree(H.tasks_a(tmp), d)
    p = d / "dwd_lending_loan_daily.json"
    t = json.loads(p.read_text(encoding="utf-8"))
    t["meta"].setdefault("upstream_tasks", []).append({"task_name": "demo-ingest-new", "task_id": "demo-ingest-new", "project_name": "demo"})
    p.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def test_a_document_revised_after_its_review_is_marked_by_its_fix_record(tmp_path: Path):
    a = _own_first(tmp_path, mark=False)
    _revise(a, L)
    assert H.mark(a)["_rc"] == 0


def test_restamp_moves_the_fix_record_with_the_document(tmp_path: Path):
    a = _own_first(tmp_path, mark=False)
    _revise(a, L)
    assert H.mark(a)["_rc"] == 0
    b = H.next_batch(a, tmp_path / "b", tmp_path, batch=_registration_batch(tmp_path))
    H.py("carry_over.py", a, b, check=True)
    assert H.work(H.classify(b))["dwd_lending_loan_df"] == "restamp"
    r = H.out("restamp.py", b, L, "--verdict", b / "classify_docs.json", "--review")
    assert r["_rc"] == 0 and r["review_moved"] is True
    assert H.mark(b, L)["_rc"] == 0


def test_the_review_step_reads_the_run_identity_from_run_id(first: Path):
    r = H.py("doc_runs.py", "run-id", first, check=True)
    assert r.stdout.strip() == H.run_id(first)


def test_runlib_gives_the_review_step_the_identity_only_in_a_batch_run(first: Path, tmp_path: Path):
    import subprocess

    lib = H.ROOT / "skills" / "scope-lineage-ontology" / "scripts" / "runlib.sh"
    skill = H.ROOT / "skills" / "scope-lineage-ontology"
    plain = tmp_path / "plain"
    plain.mkdir()
    for run, want in ((first, H.run_id(first)), (plain, "")):
        r = subprocess.run(["bash", "-c", f'export TOOL= SKILL="{skill}" RUN="{run}"; . "{lib}"; batch_run_id'], capture_output=True, text=True, env=H.env())
        assert r.stdout.strip() == want, r.stderr


def _reader_filters_by(tmp: Path, name: str, value: str) -> Path:
    """task set A whose repayment task filters the loan table by STATUS"""
    d = tmp / name
    shutil.copytree(H.FIX / "tasks_a", d)
    p = d / "dwd_lending_repayment_daily.json"
    t = json.loads(p.read_text(encoding="utf-8"))
    t["meta"]["sql"] = t["meta"]["sql"].replace("WHERE r.dt", f"WHERE l.loan_status <> '{value}' AND r.dt", 1)
    p.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def test_a_reader_that_moves_its_filter_does_not_rewrite_the_table_it_reads(tmp_path: Path):
    a = tmp_path / "a"
    H.build(a, _reader_filters_by(tmp_path, "src_1", "Z"))
    H.seed(a)
    b = H.next_batch(a, tmp_path / "b", tmp_path, batch=_reader_filters_by(tmp_path, "src_2", "W"))
    before, after = (json.loads((r / "packets" / L / "packet.json").read_text(encoding="utf-8")) for r in (a, b))
    assert before["reader_filters"] != after["reader_filters"]      # 4.4.1 shows the reader's new condition
    H.py("carry_over.py", a, b, check=True)
    c = H.classify(b)
    assert H.work(c)["dwd_lending_repayment_di"] == "rewrite"
    assert H.work(c)["dwd_lending_loan_df"] == "move_record"
