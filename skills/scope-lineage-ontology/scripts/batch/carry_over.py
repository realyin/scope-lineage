"""usage: carry_over.py PREV_RUN NEW_RUN [--carry-blocked] : copy what a later batch keeps from the previous run
(documents, reviews, confirmations, and -- draft 23 -- doc_runs.json, the run each document was written against).
Refuses while a recheck is still prepared. A prepared table that S5 blocked (blocked/<table>.validate.txt) can be
carried with --carry-blocked: its note, state entry and old review go to the new run, which offers the recheck again
once the owner unblocks it (review-v8 L2). Never copies other reviews/*.prior.* nor the rest of upstream/.
Draft 31: carried_from.json records the runs carried from and each document copied with its body digest -- no chain
of source runs (drafts 29, 30): nothing reads it, since where a document came from is no longer inferred from runs
beside a run. Written atomically. Erratum 31 (review-v31 I1): written BEFORE anything is copied, with each document's body
digest taken from the previous run's file, so a carry that stops half way leaves "recorded, not copied" (the next run
of this script copies the rest; the documents stay rewrites), never "copied, not recorded" (a later run of this
script copies nothing new and the documents would pass for written here).""" 
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
prev, new = sys.argv[1:3]; carry = "--carry-blocked" in sys.argv
path = f"{prev}/upstream/state.json"; st = json.load(open(path)) if os.path.exists(path) else {}
prepared = [t for t, s in st.items() if s["state"] == "prepared"]
blocked = [t for t in prepared if os.path.exists(f"{prev}/blocked/{t}.validate.txt")]
other = [t for t in prepared if t not in blocked]
if other or (blocked and not carry):
    print(json.dumps({"refused": "previous run has unfinished rechecks", "prepared": other, "blocked": blocked,
                      "hint": "finish them (S6-S8), or for blocked tables pass --carry-blocked"}, ensure_ascii=False)); sys.exit(2)
# draft 24 (review-v23 I3): copy only what NEW_RUN does not hold yet, so running this again never puts the previous
# run's document back over one rewritten here. Draft 25 (review-v24 I2): no carried.json -- mark tells a carried review
# by the run it records (reviewed_run_id), not by bytes
todo, copied = [], {}                            # draft 27 (review-v26 I1): which documents come from PREV_RUN, as they are there
for d in ("docs", "reviews", "reviews_prev", "confirmations", "blocked"):
    if not os.path.isdir(f"{prev}/{d}"): continue
    for root, _dirs, files in os.walk(f"{prev}/{d}"):
        for n in files:
            if d == "reviews" and ".prior." in n: continue
            src = os.path.join(root, n); rel = os.path.relpath(src, prev); dst = os.path.join(new, rel)
            if os.path.exists(dst): continue
            todo.append((src, dst))
            if d == "docs" and root == f"{prev}/docs" and n.endswith(".json"): copied[n[:-5]] = src
# draft 23: the record of which run each document was written against goes with the documents, unchanged; an entry the
# new run already holds (a document written there) wins
import doc_runs as DR
cf = f"{new}/carried_from.json"                  # draft 26 (review-v25 I1): mark wants a classification of a run documents were carried into
c = DR.carried(new) or {"from": [], "docs": {}}  # draft 27 (review-v26 I1): and each document copied, with its body digest -- the rewrite baseline
def _body(p):
    try: return DR.body(json.load(open(p, encoding="utf-8")))
    except (OSError, ValueError, AttributeError, TypeError) as e:   # erratum 31 supplement (review-v31e minor 4): say which file
        print(json.dumps({"refused": f"{p} does not read as a document ({type(e).__name__}: {e}): fix or remove it in {prev}, then run this again; nothing was written or copied"}, ensure_ascii=False)); sys.exit(2)
# erratum 31 supplement (review-v31e I1): a document copied now is recorded with the body it is copied with -- the
# previous run's file as it is now -- over an entry an earlier stopped run of this script left ("recorded, not copied");
# documents already here are not in `copied`, so their entries stay as they were
docs = {**c["docs"], **{t: _body(p) for t, p in copied.items()}}   # a file that does not read stops here, before anything is copied
os.makedirs(new, exist_ok=True)
DR.dump_atomic({"from": sorted(set(c["from"] + [os.path.realpath(prev)])), "docs": docs}, cf, indent=1, sort_keys=True)   # erratum 31: the record first
for src, dst in todo:
    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst)
if os.path.exists(f"{prev}/doc_runs.json"):
    DR.save(new, {**DR.load(prev), **DR.load(new)})
if blocked:
    os.makedirs(f"{new}/upstream", exist_ok=True)
    carried = {t: {**st[t], "carried_from": os.path.abspath(prev)} for t in blocked}
    have0 = json.load(open(f"{new}/upstream/state.json")) if os.path.exists(f"{new}/upstream/state.json") else {}
    for t in blocked:
        if t in have0: continue                      # the new run already prepared / updated this table's note
        shutil.copyfile(f"{prev}/upstream/{t}.md", f"{new}/upstream/{t}.md")
        if os.path.exists(f"{prev}/reviews/{t}.prior.md"): shutil.copyfile(f"{prev}/reviews/{t}.prior.md", f"{new}/reviews/{t}.prior.md")
    # merged into what the new run already holds (review-v10 minor 4: a re-run used to overwrite the new batch's own
    # prepared tables and the notes I6 appended); an entry the new run already has is kept as it is
    np = f"{new}/upstream/state.json"; have = json.load(open(np)) if os.path.exists(np) else {}
    for t in blocked:
        if t in have: carried.pop(t)
    json.dump({**carried, **have}, open(np, "w"), indent=1, ensure_ascii=False)
print(json.dumps({"ok": True, "carried_blocked": blocked}, ensure_ascii=False))
