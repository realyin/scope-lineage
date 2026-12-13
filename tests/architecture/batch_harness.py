"""Helpers for the batch-scripts tests (``skills/scope-lineage-ontology/scripts/batch``).

Runs are built with ``build_run.sh`` from the demo fixtures in ``fixtures/batch`` (three demo tables; task set A, and
batch B = A with the fix task's DELETE changed, so loan is rewritten and repayment, which reads loan, rechecked). The
documents and reviews are the fixture ones, put on a run's packets the way the S-steps leave them (``seed``): the body
names the run it was written in, the review records this document, this packet and this run.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "skills" / "scope-lineage-ontology" / "scripts" / "batch"
FIX = Path(__file__).resolve().parent / "fixtures" / "batch"
L = "demo_dwd.dwd_lending_loan_df"
RP = "demo_dwd.dwd_lending_repayment_di"
CU = "demo_dwd.dwd_party_customer_info_df"
DEMO = [L, RP, CU]
BIN = Path(sys.executable).parent


def env(**extra: str) -> dict[str, str]:
    e = {k: v for k, v in os.environ.items() if k not in ("TOOL", "HISTORY", "FIRST_BATCH", "NO_TEMPLATES", "REBUILD_DROPS_DOCS")}
    e["PATH"] = f"{BIN}{os.pathsep}{e.get('PATH', '')}"
    e.update(extra)
    return e


def py(script: str, *args: object, check: bool = False, **kw) -> subprocess.CompletedProcess:
    r = subprocess.run([sys.executable, str(BATCH / script), *map(str, args)], capture_output=True, text=True, env=env(), **kw)
    if check and r.returncode:
        raise AssertionError(f"{script} {args}: rc {r.returncode}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r


def out(script: str, *args: object, **kw) -> dict:
    r = py(script, *args, **kw)
    try:
        return {**json.loads(r.stdout), "_rc": r.returncode}
    except ValueError:
        return {"_rc": r.returncode, "_stdout": r.stdout, "_stderr": r.stderr}


def tasks_a(tmp: Path) -> Path:
    d = tmp / "src_a"
    if not d.exists():
        shutil.copytree(FIX / "tasks_a", d)
    return d


def tasks_b(tmp: Path) -> Path:
    d = tmp / "src_b"
    if not d.exists():
        shutil.copytree(FIX / "tasks_a", d)
        shutil.copyfile(FIX / "fix_b.json", d / "fix.json")
    return d


def schema(tmp: Path, comment: str | None = None) -> Path:
    """The fixture schema, or (comment) one where a column comment of an upstream ods table reads differently."""
    if comment is None:
        return FIX / "schema.json"
    s = json.loads((FIX / "schema.json").read_text(encoding="utf-8"))
    for t in s["tables"]:
        if t["table_name"] == "demo_ods.ods_loan_contract_df":
            next(c for c in t["schema"] if c["columnName"] == "cust_no")["columnComment"] += comment
    p = tmp / "schema_changed.json"
    p.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    return p


_BUILT: dict[str, Path] = {}


def _key(sources: Path, tables, schema_path: Path, first: bool, history: Path | None, extra: dict) -> str:
    h = hashlib.sha256()
    for p in sorted(sources.iterdir()):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    h.update(json.dumps([list(tables), first, sorted(extra.items())]).encode())
    h.update(schema_path.read_bytes())
    if history is not None:
        h.update(history.read_bytes())
    return h.hexdigest()


def build(run: Path, sources: Path, tables=DEMO, schema_path: Path = FIX / "schema.json", first: bool = True,
          history: Path | None = None, check: bool = True, **extra: str) -> subprocess.CompletedProcess:
    """build_run.sh RUN; a run built before from the same inputs is copied instead (same files, same identity: a run
    is known by its content, not its path), unless RUN exists (a rebuild is always a real one)"""
    key = _key(sources, tables, schema_path, first, history, extra)
    if not run.exists() and key in _BUILT and _BUILT[key].is_dir():
        shutil.copytree(_BUILT[key], run, symlinks=True)
        return subprocess.CompletedProcess([], 0, "", "")
    e = env(SCHEMA=str(schema_path), NO_TEMPLATES="1" if first else "", **extra)
    if first:
        e["FIRST_BATCH"] = "1"
    if history is not None:
        e["HISTORY"] = str(history)
    files = sorted(str(p) for p in sources.iterdir())
    r = subprocess.run(["bash", str(BATCH / "build_run.sh"), str(run), " ".join(tables), *files], capture_output=True, text=True, env=e)
    if check and r.returncode:
        raise AssertionError(f"build {run}: rc {r.returncode}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    if r.returncode == 0 and not extra:
        keep = Path(tempfile.mkdtemp(prefix="batch_built_")) / "run"
        shutil.copytree(run, keep, symlinks=True)
        _BUILT[key] = keep
    return r


def merge(prev: Path, batch: Path, tmp: Path, name: str, *flags: str) -> tuple[Path, Path, dict]:
    outdir, hist = tmp / f"merged_{name}", tmp / f"history_{name}.json"
    rep = out("merge.py", prev, batch, outdir, "--history-out", hist, *flags)
    return outdir, hist, rep


def next_batch(prev: Path, run: Path, tmp: Path, batch: Path | None = None, schema_path: Path = FIX / "schema.json") -> Path:
    """merge batch B (or BATCH) onto PREV and build RUN from the merged set"""
    outdir, hist, rep = merge(prev, batch or tasks_b(tmp), tmp, run.name)
    assert rep["_rc"] == 0, rep
    build(run, outdir, schema_path=schema_path, first=False, history=hist)
    return run


def run_id(run: Path, live: bool = True) -> str | None:
    sys.path.insert(0, str(BATCH))
    import doc_runs  # noqa: E402

    return doc_runs.run_id(str(run), live=live)


def body_digest(doc_path: Path) -> str:
    sys.path.insert(0, str(BATCH))
    import doc_runs  # noqa: E402

    return doc_runs.body(json.loads(doc_path.read_text(encoding="utf-8")))


def _validate(run: Path, table: str) -> str:
    r = subprocess.run([str(BIN / "scope-lineage"), "semantic", "validate", "docs", "--packets", "packets", "--only", table],
                       cwd=run, capture_output=True, text=True, env=env())
    return r.stdout + r.stderr


def seed(run: Path, tables=DEMO, as_run: str | None = None, note: str = "", mark: bool = True) -> None:
    """put the fixture documents and reviews on RUN's packets, as the S-steps leave them; then mark them"""

    (run / "docs").mkdir(exist_ok=True)
    (run / "reviews").mkdir(exist_ok=True)
    rid = run_id(run)
    for t in tables:
        f = run / "docs" / f"{t}.json"
        shutil.copyfile(FIX / "docs" / f"{t}.json", f)
        shutil.copyfile(FIX / "reviews" / f"{t}.md", run / "reviews" / f"{t}.md")
        doc = json.loads(f.read_text(encoding="utf-8"))
        pk = json.loads((run / "packets" / t / "packet.json").read_text(encoding="utf-8"))
        task = next(x for x in pk["tasks"] if x["name"] == doc["task"]["name"])
        m = re.search(r"dt = '(\d{8})'", task.get("sql") or "")
        text = json.dumps(pk, ensure_ascii=False)
        for rule in doc["rules"]:
            if m and "${bizdate}" in rule["sql"]:
                rule["sql"] = rule["sql"].replace("${bizdate}", m.group(1))
        doc["summary"]["downstream"] = [x for x in doc["summary"].get("downstream") or [] if f'"{x["task"]}"' in text]
        for k in ("upstream_tasks", "downstream_tasks"):
            doc["task"][k] = list(task.get(k) or [])
        doc["packet_digest"] = pk["packet_digest"]
        k0 = next(k for k, v in doc["summary"].items() if isinstance(v, str))
        doc["summary"][k0] += f"（写于 {as_run or run.name}）{note}"   # two runs never write the same body by chance
        f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        for x in re.findall(r"过滤 (.+?)（.*?）没有被任何 rules\[\]\.sql 引用", _validate(run, t)):
            doc["rules"].append({"id": f"r{len(doc['rules']) + 1}", "kind": "filter", "text": f"过滤 {x}。", "sql": x,
                                 "sources": ["sql"], "confidence": "high"})
        f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        review(run, t, rid)
    if mark:
        r = py("doc_runs.py", "mark", run, *tables)
        assert r.returncode == 0, r.stdout + r.stderr


def review(run: Path, table: str, rid: str | None = None) -> None:
    """(re)write TABLE's review in RUN as a review done there: this document, this packet, this run"""
    from scope_lineage.semantics.digests import document_digest

    rid = rid or run_id(run)
    doc = json.loads((run / "docs" / f"{table}.json").read_text(encoding="utf-8"))
    pk = json.loads((run / "packets" / table / "packet.json").read_text(encoding="utf-8"))
    p = run / "reviews" / f"{table}.md"
    s = p.read_text(encoding="utf-8")
    s = re.sub(r"reviewed_doc_digest: \S+", f"reviewed_doc_digest: {document_digest(doc)}", s)
    s = re.sub(r"reviewed_packet_digest: \S+", f"reviewed_packet_digest: {pk['packet_digest']}", s)
    s = re.sub(r"\n(high|medium): \d+", r"\n\1: 0", s)
    if "reviewed_run_id:" in s:
        s = re.sub(r"reviewed_run_id: \S+", f"reviewed_run_id: {rid}", s)
    else:
        s = s.replace(f"reviewed_packet_digest: {pk['packet_digest']}", f"reviewed_packet_digest: {pk['packet_digest']}\nreviewed_run_id: {rid}", 1)
    p.write_text(s, encoding="utf-8")


def set_packet_digest(run: Path, *tables: str) -> None:
    for t in tables:
        f = run / "docs" / f"{t}.json"
        doc = json.loads(f.read_text(encoding="utf-8"))
        doc["packet_digest"] = json.loads((run / "packets" / t / "packet.json").read_text(encoding="utf-8"))["packet_digest"]
        f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def rewrite(run: Path, table: str, note: str = "（重写）") -> None:
    """an agent's rewrite: the body changes, packet_digest is this run's, the review is redone here"""
    f = run / "docs" / f"{table}.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    k0 = next(k for k, v in doc["summary"].items() if isinstance(v, str))
    doc["summary"][k0] += note
    doc["packet_digest"] = json.loads((run / "packets" / table / "packet.json").read_text(encoding="utf-8"))["packet_digest"]
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    review(run, table)


def drop_run_lines(run: Path) -> None:
    """reviews written before this scheme: no reviewed_run_id line"""
    for p in (run / "reviews").glob("*.md"):
        p.write_text("".join(x for x in p.read_text(encoding="utf-8").splitlines(True) if not x.startswith("reviewed_run_id")), encoding="utf-8")


def drop_digests(run: Path, batch: bool = False) -> None:
    """a run built before this scheme: inputs.json records no digests (and, batch, no batch either)"""
    f = run / "inputs.json"
    i = json.loads(f.read_text())
    for k in ("tasks_sha256", "artifacts_sha256", "packets_sha256", "corpus_sha256", "digest_scheme") + (("batch",) if batch else ()):
        i.pop(k, None)
    f.write_text(json.dumps(i, indent=1))
    if batch:
        h = run / "inputs" / "history.json"
        d = json.loads(h.read_text())
        d.pop("batch", None)
        h.write_text(json.dumps(d, indent=1))


def handbook_layout(run: Path) -> None:
    """a run as the current handbook builds it: no inputs.json, inputs/ or tasks/"""
    for k in ("inputs.json",):
        (run / k).unlink()
    shutil.rmtree(run / "inputs")
    shutil.rmtree(run / "tasks")


def classify(run: Path, *flags: str) -> dict:
    return out("classify_docs.py", run, "--no-templates", *flags)


def work(c: dict) -> dict:
    return {t.split(".")[1]: w for t, w in (c.get("work") or {}).items()}


def mark(run: Path, *tables: str) -> dict:
    return out("doc_runs.py", "mark", run, *(tables or ["--all"]))


def carry_stopped_at(prev: Path, new: Path, at: int) -> None:
    """carry_over.py interrupted at its AT-th copy (1: after the record, before any copy)"""
    code = (
        "import runpy, shutil, sys\n"
        "n = [0]; real = shutil.copyfile\n"
        "def cf(a, b):\n"
        f"    n[0] += 1\n    if n[0] == {at}: raise KeyboardInterrupt\n    return real(a, b)\n"
        f"shutil.copyfile = cf; sys.argv = ['carry_over.py', {str(prev)!r}, {str(new)!r}]\n"
        f"try: runpy.run_path({str(BATCH / 'carry_over.py')!r}, run_name='__main__')\n"
        "except KeyboardInterrupt: pass\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, env=env())
