"""usage: recheck_finish.py RUN  (S8): finish the prepared recheck tables that are done.
A table is finished only when (1) it is `fixed` in a status this script computes itself (a status.json written
before prepare would say `fixed` for a table nobody has rechecked: review-v8 L1) and (2) reviews/<table>.md was
written after recheck_prepare. Then: .prior.md -> reviews_prev/, note -> upstream/done/, state -> done."""
import json, os, subprocess, sys, tempfile, time
run = sys.argv[1]; path = f"{run}/upstream/state.json"; st = json.load(open(path))
todo = [t for t, s in st.items() if s["state"] == "prepared"]
stages = {}
if todo:
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([os.path.join(os.path.dirname(sys.executable), "scope-lineage"), "semantic", "status", run, "--json", f"{d}/s.json", "--only", *todo], capture_output=True)
        stages = {e["table"]: e["stage"] for e in json.load(open(f"{d}/s.json"))["tables"]}
os.makedirs(f"{run}/upstream/done", exist_ok=True); os.makedirs(f"{run}/reviews_prev", exist_ok=True)
fin, waiting = [], {}
for t in todo:
    s = st[t]; review = f"{run}/reviews/{t}.md"
    if stages.get(t) != "fixed": waiting[t] = f"stage {stages.get(t)}"; continue
    if not os.path.exists(review) or os.path.getmtime(review) <= s.get("prepared_at", 0):
        waiting[t] = "no review written after recheck_prepare"; continue
    if os.path.exists(f"{run}/reviews/{t}.prior.md"):
        os.replace(f"{run}/reviews/{t}.prior.md", f"{run}/reviews_prev/{t}.{time.strftime('%Y%m%d%H%M%S')}.recheck-prior.md")
    os.replace(f"{run}/upstream/{t}.md", f"{run}/upstream/done/{t}.md"); s["state"] = "done"; fin.append(t)
json.dump(st, open(path, "w"), indent=1, ensure_ascii=False)
print(json.dumps({"finished": fin, "waiting": waiting}, ensure_ascii=False))
