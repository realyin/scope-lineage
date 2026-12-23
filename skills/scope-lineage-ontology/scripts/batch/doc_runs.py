"""Draft 31 (shape 二): which run each table's document was written against.
usage: doc_runs.py mark RUN (TABLE ... | --all)   after a document is written, rewritten or rechecked in RUN
       doc_runs.py adopt RUN --written-here [--first-batch]   the owner says a first-batch run built and documented before
                                                    this scheme wrote its documents itself: recorded as said (draft 26, 27, 31)
       doc_runs.py show RUN                         the record, and the runs it still needs (keep those directories)
       doc_runs.py run-id RUN                       the run's identity, for the review's reviewed_run_id
RUN/doc_runs.json = {table: {"run": <real path>, "run_id": <that run's identity>, "run_parts": <what the identity is made of>,
"packet_digest": <that run's packet digest for the table>}}.
A run is known by its identity, the path only locates it (review-v23 I1). Draft 25 (review-v24 I1): the identity is
everything classify.py reads of a run as content -- tasks/, artifacts/, packets/ (inputs.json tasks_sha256, artifacts_sha256,
packets_sha256), corpus/tables.json, and the schema / DDL / patch inputs (inputs.json sha256) -- so two runs that would
classify differently never share one. Left out: corpus/glossary.json and the overrides / domain profile files, which
classify.py does not read (the run_inputs stop compares them; what they change in a packet is in packets/).
When the path no longer holds that run, the run directories in the same directory are searched (each counted once by
its real path: review-v24 minor 2) for exactly one that does; none or several -> the record does not hold. The run found
is checked against its own files (the stored digests could be stale).
mark (review-v23 I2, review-v24 I2) takes a table only with proof that the work was done in RUN: the document is
written against RUN's packet, RUN/reviews/TABLE.md records this document's digest, this packet's digest and this run's
identity (reviewed_run_id: the review step writes it; doc_runs.py show prints it) -- a review carried over records the
run it was written in, so it never passes (draft 25: a recheck writes its review here too -- recheck_finish.py only takes a
review written after recheck_prepare.py -- so no exception for rechecks) -- and semantic status says fixed.
Draft 26 (review-v25 I1): and the work the classification asked for was done. When documents were carried into RUN
(carry_over.py writes carried_from.json; or the record names another run) mark wants RUN/classify_docs.json, the
classification of RUN as it is now (classify_docs.py writes it, with each document's digest when classified); then a
table to recheck needs its recheck finished here (upstream/state.json 'done': only recheck_finish.py writes it), a table to rewrite needs a
document other than the one classified, and a fixed table (restamp / move_record) goes through restamp.py -- unless its
document was rewritten here anyway. A table already marked in RUN as it is now passes this step.
Draft 27 (review-v26 I1): step 5 comes first among the document's checks, so a refusal names the work the
classification asks before anything else; a table the classification does not list passes only when its document did
not come from another run by record (carry_over.py lists each document it copied in carried_from.json, with its body
digest; or the record names another run): a classification made before the documents arrived does not cover them. No
classification passes only in a first-batch run (inputs.json batch 1) nothing was carried into. A rewrite is a document
whose body (packet_digest and the two registration lists restamp.py copies left out) differs from the baseline: the
body when carry_over.py copied it, or when a classification first saw it -- a classification run again keeps it, so the
baseline never moves to the rewritten document.
Draft 29 (review-v28 minor 1): a classification that stopped leaves classify_docs.json pending (its baseline and seen
kept): mark and adopt refuse until it is run again.
Draft 31: where a document came from is known only from what is recorded (doc_runs.json, carried_from.json, the review's
reviewed_run_id, the classification's baseline and seen). Nothing is inferred from runs beside RUN: drafts 27-30 looked
for a run beside holding the same body (a hand copy) and tried to tell which way the copy went by identity, path, batch
or a chain of carries; every rule had a counterexample, because a copy made by hand leaves no trace of its direction.
A document with no record owes the work the classification gives a document with no record (rewrite); one written in
RUN (a first batch, or a table that was not there at the first classification) owes nothing more than its review here.
A document copied by hand and then reviewed in RUN is RUN's work: the review is the check, as for one written here.
adopt (review-v25 I2): a first-batch run built before this scheme has no digests and its reviews no reviewed_run_id.
adopt stores the digests from the files as they are (nothing older to compare with: the run is taken as it stands),
then takes each document that passes the proof except the reviewed_run_id line, writes that line into its review and
records it. Refused for a run documents were carried into, or one that already has records. Draft 27
(review-v26 I2): only a first-batch run (inputs.json / inputs/history.json batch 1; neither readable -> only with
--first-batch, the owner's word, and the output says so); a review that records another run is not adopted (it was
reviewed there) and its line is left as it is; nothing is written before every check passed; a run without inputs.json
gets a sentence it can act on. Draft 31: adopt checks nothing about where the documents came from -- it records the
owner's word (--written-here, required) that the run's documents were written and reviewed in it. A first batch that
took its documents by hand from another run is the owner's to answer for; without --written-here adopt only says what
the flag asserts. Erratum 31: adopt writes nothing (digests, records) until every document was looked at, so an adopt that takes nothing, or is stopped half way, leaves inputs.json as it was (a review it already stamped is taken by the next adopt).
--all applies the same proof to every document. carry_over.py copies the record unchanged;
restamp.py moves an entry; nothing else writes it."""
import glob, hashlib, json, os, re, sys
from scope_lineage.semantics.digests import canonical_digest, document_digest
from scope_lineage.semantics.packet import packet_digest as digest      # the tool's own: it leaves out what is no fact of the table
def sha(path): return hashlib.sha256(open(path, "rb").read()).hexdigest()
def load(run):
    p = f"{run}/doc_runs.json"
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
def save(run, rec): dump_atomic(rec, f"{run}/doc_runs.json", indent=1, ensure_ascii=False, sort_keys=True)
def dir_digest(p):
    """build_run.sh's digest of a run's directory or input file (relative paths in, dot files out: digest scheme 3)"""
    if not p or not os.path.exists(p): return None
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(p)) if os.path.isdir(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]:
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for f in sorted(x for x in files if not x.startswith(".")):
            h.update(os.path.relpath(os.path.join(root, f), p if os.path.isdir(p) else os.path.dirname(p)).encode())
            h.update(open(os.path.join(root, f), "rb").read())
    return h.hexdigest()
def inputs(run):
    """erratum 31 (review-v31 I2): inputs.json as a JSON object, or None (missing, does not read, or not an object)"""
    try: i = json.load(open(f"{run}/inputs.json"))
    except (OSError, ValueError): return None
    return i if isinstance(i, dict) else None
def run_parts(run, live=False):
    """what classify.py reads of the run as content (review-v24 I1); live: from the files, not from inputs.json"""
    i = inputs(run)
    if i is None: return None
    s = i.get("sha256") or {}
    p = {k: (dir_digest(f"{run}/{k}") if live else i.get(f"{k}_sha256")) for k in ("tasks", "artifacts", "packets")}
    p["tables"] = dir_digest(f"{run}/corpus/tables.json")
    for k in ("schema", "ddl", "patch"): p[k] = (dir_digest(os.path.join(run, i[k])) if live and i.get(k) else s.get(k)) or ("-" if not i.get(k) else None)
    return p if all(p.values()) else None
def no_digests(run):
    """draft 31: built before this scheme -- inputs.json records none of the tasks / artifacts / packets digests (a run built by
    this scheme's build_run.sh records them even when a part is missing)"""
    i = inputs(run)
    return i is not None and not any(i.get(f"{k}_sha256") for k in ("tasks", "artifacts", "packets"))
def run_id(run, live=False):
    p = run_parts(run, live)
    return "r25:" + hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest() if p else None
def packet(run, t):
    try: return json.load(open(f"{run}/packets/{t}/packet.json", encoding="utf-8"))
    except (OSError, ValueError): return None
def batch(run):
    """draft 27 (review-v26 I1, I2): the batch build_run.sh recorded, or None"""
    for p in (f"{run}/inputs.json", f"{run}/inputs/history.json"):
        try: b = json.load(open(p)).get("batch")
        except (OSError, ValueError, AttributeError): continue
        if b is not None: return b
    return None
def dump_atomic(obj, path, **kw):
    """draft 30 (review-v29 minor 4): written to a temporary file beside it, then renamed over it; draft 31: a write
    that fails leaves the old file and no temporary file"""
    tmp = f"{path}.tmp{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f: json.dump(obj, f, **kw)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp): os.remove(tmp)
        raise
def carried(run):
    """draft 27: carried_from.json as {"from": [runs], "docs": {table: body digest of the document carry_over.py copied}}"""
    p = f"{run}/carried_from.json"
    if not os.path.exists(p): return None
    try: c = json.load(open(p))
    except ValueError: return {"from": ["?"], "docs": {}}
    return {"from": c, "docs": {}} if isinstance(c, list) else {"from": c.get("from") or [], "docs": c.get("docs") or {}}
def body(doc):
    """draft 27 (review-v26 minor 1): the document without packet_digest and the registration lists restamp.py copies"""
    d = {k: v for k, v in doc.items() if k != "packet_digest"}
    if isinstance(d.get("task"), dict): d["task"] = {k: v for k, v in d["task"].items() if k not in ("upstream_tasks", "downstream_tasks")}
    return canonical_digest(d)
NO_INPUTS = ("the run has no inputs.json it can read (missing, not JSON, or not a JSON object): it was not built by this scheme's build_run.sh (the current handbook's layout, no tasks/ and "
             "no inputs/), so its identity cannot be computed and neither mark nor adopt can take it. Its documents can still be "
             "carried into the next run with carry_over.py; they have no record there, so the next batch rewrites them. A way in "
             "without that rewrite is not designed yet")
def written_here(run, t, seen):
    """draft 28, 31: a document with no record that was written in RUN, by what is recorded only: not carried
    (carried_from.json), and RUN is a first batch (inputs.json batch 1) or the document was not there when RUN was first
    classified (seen). Not inferred from runs beside RUN (draft 31). Such a document owes no rewrite; mark takes it once
    its review records this run. One present at the first classification of a later batch, with no record, is rewritten."""
    cf = carried(run)
    if cf is not None and t in cf["docs"]: return False
    return batch(run) == 1 or (seen is not None and t not in seen)
def holds(run, e, t):
    pk = packet(run, t)
    return bool(run_id(run)) and run_id(run) == e.get("run_id") and pk is not None and pk.get("packet_digest") == e.get("packet_digest")
def resolve(e, t):
    """(the run directory the entry names, None) or (None, why not). Never guesses between several."""
    if not isinstance(e, dict) or not e.get("run") or not e.get("run_id"): return None, "no record of the run the document was written against"
    if holds(e["run"], e, t): found = [os.path.realpath(e["run"])]
    else:
        root = os.path.dirname(e["run"])
        found = sorted({os.path.realpath(d) for d in glob.glob(f"{root}/*") if os.path.isdir(d) and holds(d, e, t)})
    if len(found) == 1:
        if run_id(found[0], live=True) != e["run_id"]: return None, f"the run {found[0]} changed after it was built (its files are not its recorded digests): rebuild it"
        return found[0], None
    if not os.path.exists(f"{e['run']}/inputs.json"): where = "is gone"
    else:
        now, was = run_parts(e["run"]) or {}, e.get("run_parts") or {}
        diff = sorted(k for k in set(now) | set(was) if now.get(k) != was.get(k)) if was else []
        where = "now holds another run" + (f" (differs in: {', '.join(diff)})" if diff else " (rebuilt, or the path reused)")
    return None, f"the run {e['run']} {where}; " + ("no run beside it holds the recorded one" if not found else f"{len(found)} runs beside it do: not guessed")
def order(run, t):
    """draft 26 (review-v25 I1), 27 (review-v26 I1): None when the work the classification asked of t in RUN was done, else why not"""
    rec, real, rid = load(run), os.path.realpath(run), run_id(run, live=True)
    e = rec.get(t)
    if isinstance(e, dict) and e.get("run") == real and e.get("run_id") == rid:                    # marked here already
        return None
    cf = carried(run)
    foreign = any(isinstance(x, dict) and x.get("run_id") != rid for x in rec.values())       # a copy of the same run shares its identity
    came = (cf is not None and t in cf["docs"]) or (isinstance(e, dict) and e.get("run_id") != rid)
    cp = f"{run}/classify_docs.json"
    if not os.path.exists(cp):
        b = batch(run)
        if b == 1 and cf is None and not foreign: return None       # draft 27: a first-batch run nothing was carried into
        return (f"this run is batch {b!r}" + (" and documents were carried into it" if cf is not None or foreign else "") +
                " and it was not classified: run classify_docs.py (after carry_over.py), then do what it asks of the table" +
                ("" if b == 1 else "; a document already here when it is first classified, with no record of coming from"
                 " another run, is classified rewrite (draft 31: where a document came from is read from records only)"))  # erratum 31 (review-v31 minor 1)
    try: cj = json.load(open(cp, encoding="utf-8"))
    except ValueError: return "classify_docs.json does not read: classify again"
    if cj.get("pending"): return "the last classification of this run did not finish (stopped or interrupted): classify again, then do what it asks"   # draft 29
    if cj.get("new_run") != real or cj.get("new_run_id") != rid: return "classify_docs.json is not the classification of this run as it is now (rebuilt or moved since): classify again"
    w = (cj.get("work") or {}).get(t)
    if w is None:
        if came: return "the document came from another run after the classification was made (carried or copied after classify_docs.py ran): classify again, then do what it asks"
        return None                                             # not among the documents classified, and not carried: written here
    parts = set(w.split("+"))
    if "recheck" in parts:
        try: st = json.load(open(f"{run}/upstream/state.json")).get(t) or {}
        except (OSError, ValueError): st = {}
        if st.get("state") != "done":          # done only by recheck_finish.py here (carry_over.py carries no finished state)
            return f"the classification asks to recheck it and no recheck of it finished here (recheck_prepare.py, then recheck_finish.py; state {st.get('state')!r})"
    if parts & {"rewrite", "restamp", "move_record"}:
        base = (cf["docs"].get(t) if cf else None) or (cj.get("baseline") or {}).get(t)
        if not base: return "the classification records no baseline for the document: classify again"
        same = body(json.load(open(f"{run}/docs/{t}.json", encoding="utf-8"))) == base
        if same and "rewrite" in parts: return "the classification asks to rewrite it and the document is still the one it classified (packet_digest and registration lists aside): rewrite the document, review it, then mark"
        if same: return f"the classification calls it fixed ({w}): restamp.py --review moves its record; mark is for a document written or rechecked here"
    return None
def adopt(run, first=False, declared=False):
    run = os.path.realpath(run)
    def refuse(m): print(json.dumps({"refused": m}, ensure_ascii=False)); sys.exit(2)
    if inputs(run) is None: refuse(NO_INPUTS)                                                       # draft 27 (review-v26 I2); erratum 31: also [] or not readable
    if not declared: refuse("adopt records, on the owner's word, that this first-batch run's documents were written and reviewed in it; it does "
                            "not check where they came from. Pass --written-here only when the owner says so; a document copied in by hand "
                            "from another run is the owner's to answer for. Otherwise rebuild the run, or carry its documents into the next "
                            "run with carry_over.py (no record there: the next batch rewrites them)")                    # draft 31
    b = batch(run)
    if b is None and not first: refuse("the run records no batch (inputs.json, inputs/history.json): adopt takes only a first-batch run; pass --first-batch only when the owner says this run is the first batch")
    if b is not None and b != 1: refuse(f"the run is batch {b}: adopt takes only a first-batch run. A later run's documents may owe work it cannot see (written in an earlier run, carried the old way); leave it as it is: carried into the next run they have no record, so the next batch rewrites them")
    if os.path.exists(f"{run}/carried_from.json") or load(run):
        refuse("documents were carried into this run, or it has records already: adopt is for a run built and documented before this scheme")
    # draft 31: a classification of the run is not read. A first batch with no records and nothing carried can only be
    # classified "written here" (batch 1) or "no record: rewrite" (no batch recorded) -- the absence of records adopt
    # supplies on the owner's word -- so reading it gave two answers for one state (review-v30 I3)
    i = inputs(run); had = run_id(run)
    if had and had != run_id(run, live=True): refuse("the run's files are not its recorded digests (changed after it was built): adopt takes a run as it was built")
    missing = [k for k in ("tasks", "artifacts", "packets", "corpus/tables.json") if not os.path.exists(f"{run}/{k}")] + [i[k] for k in ("schema", "ddl", "patch") if i.get(k) and not os.path.exists(os.path.join(run, i[k]))]
    if missing: refuse(f"the run is missing {', '.join(missing)}: adopt cannot compute its identity (a rebuild would be another run)")   # draft 27 (review-v26 I2 c): checked before anything is written
    for k in ("tasks", "artifacts", "packets"): i[f"{k}_sha256"] = i.get(f"{k}_sha256") or dir_digest(f"{run}/{k}")
    i["sha256"] = {**{k: dir_digest(os.path.join(run, i[k])) for k in ("schema", "ddl", "patch") if i.get(k)}, **(i.get("sha256") or {})}
    rid = run_id(run, live=True)                 # erratum 31 (review-v31 minor 3): from the files; inputs.json is written with the records, at the end
    rec, bad = {}, {}
    for t in sorted(os.path.basename(f)[:-5] for f in glob.glob(f"{run}/docs/*.json")):
        why = proof(run, t, adopting=True)
        if why: bad[t] = why; continue
        rp = f"{run}/reviews/{t}.md"; text = open(rp, encoding="utf-8").read()
        m = re.search(r"reviewed_run_id: (\S+)", text)
        if m and m.group(1) != rid: bad[t] = f"the review records another run ({m.group(1)}): it was reviewed there, not here; left as it is"; continue   # draft 27 (review-v26 I2 b)
        if not m: open(rp, "w", encoding="utf-8").write(text.rstrip("\n") + "\n" + f"reviewed_run_id: {rid}" + "\n")
        rec[t] = entry(run, t)
    if rec:                                       # erratum 31: an adopt stopped half way has written no digests, so the run still stops classify (no_identity)
        dump_atomic(i, f"{run}/inputs.json", indent=1, ensure_ascii=False); save(run, rec)
    print(json.dumps({"adopted": sorted(rec), "not_adopted": bad, "run_id": rid, "written_here": "on the owner's word (--written-here): where the documents came from was not checked", **({"first_batch": "on the owner's word (--first-batch)"} if b is None else {})}, ensure_ascii=False))
def entry(run, t): return {"run": os.path.realpath(run), "run_id": run_id(run, live=True), "run_parts": run_parts(run, live=True), "packet_digest": packet(run, t)["packet_digest"]}
def proof(run, t, adopting=False):
    """None when the work on t was done in RUN, else why not. adopting: without the run line and the classification."""
    dp, rp = f"{run}/docs/{t}.json", f"{run}/reviews/{t}.md"
    if inputs(run) is None: return NO_INPUTS                                                       # draft 27 (review-v26 I2), erratum 31
    rid = run_id(run, live=True)
    if not rid: return "the run has no corpus/tables.json or a recorded input is missing: rebuild it"
    if not run_id(run) and not adopting:
        b = batch(run)
        if b is not None and b != 1:               # erratum 31 (review-v31 minor 2): one sentence with classify_docs and adopt
            return (f"the run records no tasks / artifacts / packets digests (built before digest scheme 3) and is batch {b}: neither mark nor "
                    "adopt takes it. Leave it as it is: carried into the next run with carry_over.py its documents have no record, so the "
                    "next batch rewrites them")
        return ("the run records no tasks / artifacts / packets digests (built before digest scheme 3): if the owner says its documents were "
                "written in it, adopt it (doc_runs.py adopt RUN --written-here); a rebuild would drop them")     # draft 26 (review-v25 I2)
    if not adopting and rid != run_id(run): return "the run's files are not its recorded digests (changed after it was built): rebuild it"
    if not os.path.exists(dp): return "no document"
    why5 = None if adopting else order(run, t)      # draft 27 (review-v26 I1 fix 4): what the classification asks comes first
    def why24():
        pk = packet(run, t)
        if pk is None: return "no packet for the table in this run"
        if digest(pk) != pk.get("packet_digest"): return "the packet's stated digest is not its content's"
        doc = json.load(open(dp, encoding="utf-8"))
        if doc.get("packet_digest") != pk["packet_digest"]: return "the document's packet_digest is not this run's packet"
        if not os.path.exists(rp): return "no review of the document in this run"
        text = open(rp, encoding="utf-8").read()
        dd = document_digest(doc)                  # the document reviewed, or the one a fix after the review finished with (S7)
        if (f"reviewed_doc_digest: {dd}" not in text and f"fixed_doc_digest: {dd}" not in text) or f"reviewed_packet_digest: {pk['packet_digest']}" not in text:
            return "the review does not record this document and this packet"
        if not adopting and "reviewed_run_id:" not in text and not load(run) and not os.path.exists(f"{run}/carried_from.json"):
            return ("the review records no run (written before this scheme): if this run's documents were written in it, adopt it "
                    "(doc_runs.py adopt RUN --written-here, on the owner's word); otherwise review it again here")                                 # draft 26 (review-v25 I2)
        if not adopting and f"reviewed_run_id: {rid}" not in text:
            return ("the review does not record this run (reviewed_run_id: " + rid + "): it was written in another run (carried over, or copied) "
                    "-- a review or recheck done here records this run")
        return None
    why = why24()
    if why5: return why5 + (f" (and: {why})" if why else "")
    if why: return why
    import subprocess, tempfile                     # the review passed: the tool's own status says fixed (as recheck_finish.py asks)
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([os.path.join(os.path.dirname(sys.executable), "scope-lineage"), "semantic", "status", run, "--json", f"{td}/s.json", "--only", t], capture_output=True)
        try: stage = [x for x in json.load(open(f"{td}/s.json"))["tables"] if x["table"] == t][0]["stage"]
        except (OSError, ValueError, IndexError, KeyError): stage = None
    if stage != "fixed": return f"semantic status says {stage!r}, not 'fixed'"
    return None
def mark(run, tables):
    rec, bad = load(run), {}
    for t in tables:
        why = proof(run, t)
        if why: bad[t] = why
        else: rec[t] = entry(run, t)
    if bad: print(json.dumps({"refused": bad}, ensure_ascii=False)); sys.exit(2)
    save(run, rec); print(json.dumps({"marked": sorted(tables), "run": os.path.realpath(run)}, ensure_ascii=False))
if __name__ == "__main__":
    cmd, run = sys.argv[1:3]
    if cmd == "mark":
        ts = sorted(os.path.basename(f)[:-5] for f in glob.glob(f"{run}/docs/*.json")) if "--all" in sys.argv[3:] else sys.argv[3:]
        if not ts: print(json.dumps({"refused": "no table named"})); sys.exit(2)
        mark(run, ts)
    elif cmd == "adopt": adopt(run, first="--first-batch" in sys.argv[3:], declared="--written-here" in sys.argv[3:])
    elif cmd == "run-id":                         # the review step's reviewed_run_id (appendix E)
        rid = run_id(run, live=True)
        if not rid: sys.exit("no identity: the run was not built by build_run.sh, or a part of it is missing")
        print(rid)
    elif cmd == "show":
        rec = load(run); print(json.dumps({"run_id": run_id(run, live=True), "tables": rec, "runs_needed": sorted({e["run"] for e in rec.values()})}, ensure_ascii=False, indent=1))
    else: sys.exit(__doc__)
