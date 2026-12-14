"""Prototype of option 乙 (draft 21 review-v20 I1, D26; draft 22 review-v21 I2): what a tool command 'semantic restamp'
would do for a table the classification calls fixed while its packet digest changed. Not a tool change: it shows the
landing it would give, and the checks its specification needs.
usage: restamp.py RUN TABLE --verdict CLASSIFY_JSON [--digest-only] [--review]
  Draft 23 (shape 二): PREV_PACKET is the packet of the run the document was written against, as RUN/doc_runs.json
  records it (doc_runs.py; a missing or broken record refuses); RUN/packets/TABLE/packet.json is the new one;
  CLASSIFY_JSON is classify_docs.py's output for RUN ({"new_run", "verdicts": {table: verdict}, "doc_run": {table: run}});
  it must name RUN and, for TABLE, the run the record names (review-v22 minor 2 b, c). On success the record moves to RUN.
  Refused (exit 2) unless, in this order:
   1. the classification calls TABLE fixed (review-v21 I2 b: "equal with the noise left out" is also met by a start
      table whose packet does not show its change, rv8:X4_twowriter, and by tables to recheck);
   2. both packets' digests, recomputed from their content (canonical_digest of the packet without packet_digest, the
      tool's rule), equal the digest each one states (review-v21 I2 a: a packet whose digest field was edited);
   3. the document was written against PREV_PACKET (its packet_digest = PREV_PACKET's recomputed digest);
   4. the two packets are equal with the classification's noise left out (classify.strip_packet, the same code);
   5. (unless --digest-only) the document's task is exactly one task of the new packet.
  Default: copy the task's registered upstream / downstream lists from the new packet into the document's task entry,
  then set packet_digest. --digest-only: set packet_digest only (the reviewer's minimal 乙). --review: also move the
  review's reviewed_doc_digest / reviewed_packet_digest (and, draft 25, reviewed_run_id) to the restamped document, only when the review recorded this
  document and PREV_PACKET (otherwise the review stays stale).
Prints what changed."""
import ast, json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
src = open(os.path.join(H, "classify.py"), encoding="utf-8").read()           # the classification's own strip_packet
ns = {}; exec(compile(ast.Module([n for n in ast.parse(src).body if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "PACKET_TASK_NOISE" for t in n.targets))
                                  or (isinstance(n, ast.FunctionDef) and n.name == "strip_packet")], []), "classify.py", "exec"), ns)
from scope_lineage.semantics.digests import document_digest, canonical_digest
args = [a for a in sys.argv[1:] if not a.startswith("--")]; flags = {a for a in sys.argv[1:] if a.startswith("--")}
if "--verdict" in sys.argv: vi = sys.argv.index("--verdict"); verdict_p = sys.argv[vi + 1]; args.remove(verdict_p)
else: verdict_p = None
run, table = args[:2]
import doc_runs as DR
doc_p, pkt_p = f"{run}/docs/{table}.json", f"{run}/packets/{table}/packet.json"
def stop(m): print(json.dumps({"table": table, "refused": m}, ensure_ascii=False)); sys.exit(2)
if not verdict_p: stop("no classification given (--verdict): restamp only a table the classification calls fixed")
vj = json.load(open(verdict_p, encoding="utf-8"))
# review-v22 minor 2 b, c: the classification must be classify_docs.py's for this run, keyed by the full table name, and
# must say it compared from the run the record names (checked once the record is read, below)
if not isinstance(vj, dict) or vj.get("new_run") != os.path.realpath(run) or not vj.get("new_run_id") or vj.get("new_run_id") != DR.run_id(run, live=True):
    stop("the classification file is not classify_docs.py's output for this run as it is now (another run, or the run rebuilt since)")
verdict = (vj.get("verdicts") or {}).get(table)
if verdict != "fixed": stop(f"the classification calls it {verdict!r}, not 'fixed'")
rec = DR.load(run); e = rec.get(table)
# no entry: doc_runs.resolve says so ("no record of the run the document was written against")
doc_run_dir, why = DR.resolve(e, table)
if why: stop(why)
if (vj.get("doc_run") or {}).get(table) != doc_run_dir: stop("the classification did not compare from the run the record names")
prev_path = f"{doc_run_dir}/packets/{table}/packet.json"
doc, new, prev = (json.load(open(p, encoding="utf-8")) for p in (doc_p, pkt_p, prev_path))
if prev.get("packet_digest") != e.get("packet_digest"): stop("the recorded run's packet is not the recorded one (rebuilt?)")
def digest(p): return canonical_digest({k: v for k, v in p.items() if k != "packet_digest"})
for name, p in (("PREV_PACKET", prev), ("the new packet", new)):
    if digest(p) != p.get("packet_digest"): stop(f"{name}'s stated digest is not its content's")
if doc.get("packet_digest") != digest(prev): stop("the document was not written against PREV_PACKET")
if ns["strip_packet"](prev) != ns["strip_packet"](new): stop("the packet changed beyond the export date and the registration lists: rewrite")
old_doc_digest, changed = document_digest(doc), []
if "--digest-only" not in flags:
    t = [x for x in new.get("tasks") or [] if x.get("name") == (doc.get("task") or {}).get("name")]
    if len(t) != 1: stop("the document's task is not one task of the packet")
    for k in ("upstream_tasks", "downstream_tasks"):
        if doc["task"].get(k) != t[0].get(k): changed.append(k); doc["task"][k] = list(t[0].get(k) or [])
doc["packet_digest"] = digest(new)
json.dump(doc, open(doc_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
rec[table] = DR.entry(run, table); DR.save(run, rec)
rev = f"{run}/reviews/{table}.md"; moved = False
if "--review" in flags and os.path.exists(rev):
    text = open(rev, encoding="utf-8").read()
    held = [k for k in ("reviewed_doc_digest", "fixed_doc_digest") if f"{k}: {old_doc_digest}" in text]   # reviewed, or fixed after the review (S7)
    if held and f"reviewed_packet_digest: {digest(prev)}" in text:
        for k in held: text = text.replace(f"{k}: {old_doc_digest}", f"{k}: {document_digest(doc)}", 1)
        text = text.replace(f"reviewed_packet_digest: {digest(prev)}", f"reviewed_packet_digest: {digest(new)}", 1)
        import re as _re                               # draft 25 (review-v24 I2): the review now holds for this run
        line = f"reviewed_run_id: {DR.run_id(run, live=True)}"     # draft 26 (review-v25 I2): a review from before this scheme gains the line
        text = _re.sub(r"reviewed_run_id: \S+", line, text, count=1) if "reviewed_run_id:" in text else text.rstrip("\n") + "\n" + line + "\n"
        open(rev, "w", encoding="utf-8").write(text); moved = True
print(json.dumps({"table": table, "copied": changed, "packet_digest": doc["packet_digest"], "review_moved": moved}, ensure_ascii=False))
