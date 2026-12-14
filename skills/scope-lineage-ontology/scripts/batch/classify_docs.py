"""Draft 31 (shape 二): what each carried-over document needs in NEW_RUN, classified from the run it was written against.
usage: classify_docs.py NEW_RUN [--lists OUT_DIR] [--no-templates] [--drop FILE] [--accept-instance ID ...]
For every table with a document in NEW_RUN/docs, NEW_RUN/doc_runs.json names the run the document was written against;
doc_runs.resolve finds that run by its identity (everything classify.py reads of it: review-v24 I1, and the table's packet
digest), the path only locating it.
The tables are grouped by that run and classify.py --full-names compares each group's run with NEW_RUN (NEW_RUN itself
is a group too, checked the same way: review-v23 I1). A table whose record does not hold -- no entry, the run not
found, the document's packet_digest not the recorded one -- is rewritten when NEW_RUN still has its packet and retired
when it does not (review-v23 minor 5 d): nothing is inferred.
work per table: 'move_record' (fixed, the document's digest is NEW_RUN's packet; draft 25 renames 'nothing', which
read as a step to skip: review-v24 minor 4), 'restamp' (fixed, digest moved), otherwise the verdict (rewrite / recheck /
retire ...). Both 'move_record' and 'restamp' go through restamp.py, which also moves the record to NEW_RUN (draft 24,
review-v23 minor 1: the record converges on the latest run).
Draft 25 (review-v24 I1): NEW_RUN found as the run a record names is taken without classifying only when the record's
path is NEW_RUN itself (a record restamp.py moved here). Found elsewhere -- the recorded run deleted or its path rotated,
and NEW_RUN the one run with that identity -- the record does not hold (rewrite), so a gap in the identity can never
turn into a silent 'fixed'.
STOPs: every group is classified before any stop is reported, and all of them are reported together, each with the
run it names (review-v23 minor 1: a run-level input changed -> every named run must be rebuilt in place).
--lists: merged lists (tables.{new,rewrite,recheck,retired}.txt) and per group OUT_DIR/by_run/<n>/ (groups.json).
Draft 27 (review-v26 I1): classify_docs.json also holds each document's baseline body digest (doc_runs.body): the one
carry_over.py recorded when it copied the document, else the one the first classification of this run saw -- a
classification run again keeps it, so a rewrite done in between still counts. A batch >= 2 run with no documents gets a
note: the documents of the previous run are carried first (a classification made before them does not cover them).
Draft 28 (review-v27 I2), 31: a document with no record that doc_runs.written_here finds was written in this run, by
record only (not carried, and a first batch / not there at the first classification) is listed under written_here and
owes no work: mark takes it once reviewed here. Runs beside NEW_RUN are not looked at (draft 31). seen keeps the
documents the first classification of this run saw.
Draft 29 (review-v28 minor 1): the previous classify_docs.json is replaced at the start by a pending one that keeps the
baselines and seen; a stop or an interruption leaves it so (mark refuses on it), and the next classification reads them
from it. Only a file deleted by hand loses them.
Draft 31: a run with no identity (built before this scheme: no tasks / artifacts / packets digests) is not classified --
the owner adopts it (doc_runs.py adopt RUN --written-here) or it is rebuilt -- so classification, mark and adopt give
one answer for it; nothing is written.
Prints {"new_run", "new_run_id", "verdicts": {table: verdict}, "work", "doc_run", "doc_run_problems"}."""
import argparse, glob, json, os, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import doc_runs as DR
ap = argparse.ArgumentParser(); ap.add_argument("new"); ap.add_argument("--lists"); ap.add_argument("--no-templates", action="store_true")
ap.add_argument("--drop"); ap.add_argument("--accept-instance", action="append", default=[])
o = ap.parse_args(); new = os.path.realpath(o.new)
from scope_lineage.semantics.digests import document_digest
try: old = json.load(open(f"{new}/classify_docs.json", encoding="utf-8"))
except (OSError, ValueError): old = {}
oldbase = (old.get("baseline") or {}) if old.get("new_run") == new else {}       # draft 27 (review-v26 I1 b): the baseline does not move
oldseen = old.get("seen") if old.get("new_run") == new and isinstance(old.get("seen"), list) else None   # draft 28: documents the first classification saw
# draft 26: mark reads only this run's last classification. Draft 29 (review-v28 minor 1): the old one is not deleted but
# replaced, before anything else, by a pending one that keeps what must not move -- each document's baseline and the
# documents the first classification saw -- so a stopped or interrupted classification no longer loses them (mark
# refuses while the classification is pending)
if DR.inputs(new) is None:   # erratum 31 (review-v31 I2): no inputs.json (the current handbook's layout), or one that is not an object: the answer mark and adopt give
    print(json.dumps({"STOP": "classify", "stops": [{"STOP": "no_inputs", "doc_run": None, "tables": [], "detail": {"new": DR.NO_INPUTS},
                      "action": "build a new run with this scheme's build_run.sh (a new directory; do not rebuild this one in place), carry this run's documents into it with carry_over.py, then classify the new run (they have no record there: rewrite)"}]}, ensure_ascii=False)); sys.exit(2)
_b = DR.batch(new)
if DR.no_digests(new):       # draft 31: one answer for a run built before this scheme (a run with digests and a part missing gets classify.py's own stop)
    print(json.dumps({"STOP": "classify", "stops": [{"STOP": "no_identity", "doc_run": None, "tables": [], "detail": {"new": "the run records no tasks / artifacts / packets digests (built before this scheme)"},
                      "action": ("if the owner says its documents were written in it: doc_runs.py adopt RUN --written-here (a first batch); otherwise rebuild it, then classify"
                                 if _b in (None, 1) else f"batch {_b}: neither mark nor adopt takes it; leave it as it is -- carried into the next run with carry_over.py its documents have no record, so the next batch rewrites them")}]})); sys.exit(2)   # erratum 31 (review-v31 minor 2)
docs0 = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8")) for f in glob.glob(f"{new}/docs/*.json")}
cdocs0 = (DR.carried(new) or {"docs": {}})["docs"]
base0 = {t: cdocs0.get(t) or oldbase.get(t) or DR.body(d) for t, d in docs0.items()}
seen0 = oldseen if oldseen is not None else sorted(docs0)
DR.dump_atomic({"new_run": new, "pending": "a classification started and has not finished (stopped or interrupted): classify again",
           "baseline": {**oldbase, **base0}, "seen": seen0}, f"{new}/classify_docs.json", indent=1, ensure_ascii=False)
if DR.run_id(new) and DR.run_id(new, live=True) != DR.run_id(new):       # draft 26 (review-v25 minor 3): as classify.py does
    print(json.dumps({"STOP": "classify", "stops": [{"STOP": "lineage_incomplete", "doc_run": None, "tables": [], "detail": {"new": "the new run's files are not its recorded digests (changed after it was built): rebuild it, then classify"}, "action": "rebuild the new run, then classify"}]})); sys.exit(2)   # the name classify.py gives it, in the shape of every other stop
rec = DR.load(new)
docs = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8")) for f in glob.glob(f"{new}/docs/*.json")}
groups, problems, doc_run, here = {}, {}, {}, []
for t, doc in sorted(docs.items()):
    e = rec.get(t); r, why = DR.resolve(e, t)
    if why:
        if not isinstance(e, dict) and DR.written_here(new, t, oldseen if oldseen is not None else (sorted(docs) if DR.batch(new) != 1 else None)):
            here.append(t); continue                     # draft 28 (review-v27 I2): written here, not marked yet: no work owed
        problems[t] = why; continue
    if doc.get("packet_digest") != e.get("packet_digest"): problems[t] = "the document's packet_digest is not the recorded one (edited after it was marked?)"; continue
    if r == new and os.path.realpath(e["run"]) != new:
        problems[t] = f"the run {e['run']} is not where the record says, and the one run found with its identity is the new run itself: not taken (rewrite)"; continue
    doc_run[t] = r; groups.setdefault(r, []).append(t)
extra = (["--no-templates"] if o.no_templates else []) + (["--drop", o.drop] if o.drop else []) + [x for i in o.accept_instance for x in ("--accept-instance", i)]
verdicts, work, lists, by_run, stops = {}, {}, {"rewrite": set(), "recheck": set(), "retired": set()}, {}, []
for n, (r, ts) in enumerate(sorted(groups.items())):
    if r == new: res, gl = {t: "fixed" for t in ts}, None
    else:
        gl = os.path.join(o.lists, "by_run", str(n)) if o.lists else tempfile.mkdtemp()
        p = subprocess.run([sys.executable, f"{H}/classify.py", r, new, "--lists", gl, "--full-names"] + extra, capture_output=True, text=True)
        try: res = json.loads(p.stdout)
        except ValueError: res = {"STOP": "classify", "detail": p.stdout[-300:] + p.stderr[-300:]}
        if "STOP" in res: stops.append({"STOP": res["STOP"], "detail": res.get("detail"), "doc_run": r, "tables": ts,
                                         "action": ("rebuild this run in place (build_run.sh with its own name, task files and history, and the schema / DDL / patch "
                                                    "copies under its own inputs/; only the run-level input the detail names is new), "
                                                    "then classify again; a rebuild under another name is not this run. The rebuild replaces the "
                                                    "whole directory: its documents are in the new run already (carry_over.py ran before this), and "
                                                    "build_run.sh asks REBUILD_DROPS_DOCS=1 to confirm. If the rebuild changes what classify reads of the run "
                                                    "(artifacts, tables, a packet, the schema), the run's identity changes and its tables are rewritten" if res["STOP"] == "run_inputs" else
                                                    "see detail; --drop / --accept-instance are passed to classify.py")}); continue
        sys.stderr.write(p.stderr)
    for t in ts:
        v = res.get(t, "rewrite")       # a table the group's classification did not list: rewrite, never fixed
        verdicts[t] = v
        npk = DR.packet(new, t)
        work[t] = (("move_record" if npk and npk.get("packet_digest") == docs[t].get("packet_digest") else "restamp") if v == "fixed" else v)
        for a in v.split("+"):
            k = {"retire": "retired"}.get(a, a)
            if k in lists: lists[k].add(t)
    by_run[r] = {"dir": gl, "tables": ts}
if stops: print(json.dumps({"STOP": "classify", "stops": stops}, ensure_ascii=False, default=str)); sys.exit(2)
for t, why in problems.items():
    v = "rewrite" if DR.packet(new, t) is not None else "retire"
    verdicts[t] = v; work[t] = v; lists["rewrite" if v == "rewrite" else "retired"].add(t)
if o.lists:
    os.makedirs(o.lists, exist_ok=True)
    newt = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(f"{new}/packets/*/packet.json") if os.path.basename(os.path.dirname(p)) not in docs)
    for name, ts in (("new", newt), *((k, sorted(v)) for k, v in lists.items())):
        open(f"{o.lists}/tables.{name}.txt", "w").write("".join(f"{t}\n" for t in ts))
    for r, g in by_run.items():                       # each group's lists hold only that group's tables
        if not g["dir"]: continue
        for name in ("rewrite", "recheck", "retired"):
            f = f"{g['dir']}/tables.{name}.txt"
            keep = [t for t in open(f).read().split() if t in g["tables"]] if os.path.exists(f) else []
            open(f, "w").write("".join(f"{t}\n" for t in keep))
        up = f"{g['dir']}/upstream.json"
        if os.path.exists(up):
            u = json.load(open(up)); u["recheck_origins"] = {t: v for t, v in u.get("recheck_origins", {}).items() if t in g["tables"]}
            json.dump(u, open(up, "w"), indent=1, ensure_ascii=False)
    json.dump(by_run, open(f"{o.lists}/groups.json", "w"), indent=1, ensure_ascii=False)
cdocs = (DR.carried(new) or {"docs": {}})["docs"]
out = {"new_run": new, "new_run_id": DR.run_id(new, live=True), "verdicts": verdicts, "work": work, "doc_run": doc_run, "doc_run_problems": problems,
       "doc_digest": {t: document_digest(d) for t, d in docs.items()},
       "baseline": {t: cdocs.get(t) or oldbase.get(t) or DR.body(d) for t, d in docs.items()},
       "written_here": here, "seen": oldseen if oldseen is not None else sorted(docs)}
if not docs and (DR.batch(new) or 1) != 1:
    out["note"] = "no documents in this run yet: if the previous run has documents, run carry_over.py first, then classify (a classification made before them does not cover them)"
DR.dump_atomic(out, f"{new}/classify_docs.json", indent=1, ensure_ascii=False)   # draft 26: mark reads it (review-v25 I1)
print(json.dumps(out, ensure_ascii=False))
