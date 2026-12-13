"""Draft 23 (shape 二) prototype of the merge step.

usage: merge.py PREV_RUN NEW_BATCH OUT_TASKS --history-out FILE [--retire FILE] [--accept-instance IDENTITY ...]
                [--accept-older IDENTITY ...] [--confirm-export]
                [--prev-schema P --batch-schema P --out-schema P]
PREV_RUN is a run directory built by build_run.sh: its tasks/, its inputs.json and its inputs/history.json, which every run
carries from the first batch on (review-v10 I5). A task directory is not accepted.
Identity = task_id, else task_name, else file stem. Every task the batch delivers is taken from the batch, changed or
not (draft 23, shape 二): the merge never keeps a previous file for a re-delivered task, so it has nothing to judge
about what a change is. Which tables need their documents rewritten is decided afterwards, by classify_docs.py, from
the run each document was written against. The merge stops only on what makes the merged set unsound: an unreadable
or doubled task, a history that does not match, an older version or a recreated identity, a retired task delivered
again, a form flip (owner D10), an instance-form task nobody declared (D12), a file name clash, a bad schema; and (draft 24) suspect_export, a batch that looks like an export artifact or a bulk change,
shown to the owner before the rewrites (--confirm-export).
Prints a JSON report; exit 2 on any stop, and then writes nothing.
"""
import argparse, glob, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_lib as V
a = argparse.ArgumentParser()
for x in ("prev", "batch", "out"): a.add_argument(x)
for x in ("--history-out", "--retire", "--prev-schema", "--batch-schema", "--out-schema"): a.add_argument(x)
a.add_argument("--accept-instance", action="append", default=[], help="identity read from instance SQL the owner accepts for this batch")
a.add_argument("--confirm-export", action="store_true", help="the owner looked at a suspect_export batch: take it as it is (nothing is kept either way; draft 24, review-v23 I5)")
a.add_argument("--accept-older", action="append", default=[], help="identity the owner deliberately rolls back")
o = a.parse_args()
R = {"new": [], "duplicate": [], "changed": [], "retired": [], "schema_changed": [], "notes": [], "stop": []}
def halt():
    print(json.dumps(R, ensure_ascii=False)); sys.exit(2)

# directories: OUT must be new and must neither contain nor sit inside PREV or the batch (review-v8 M4, M4b)
A = lambda p: os.path.abspath(p).rstrip(os.sep)
inside = lambda a, b: a == b or a.startswith(b + os.sep)
out_abs, prev_abs, batch_abs = A(o.out), A(o.prev), A(o.batch)
for other, label in ((prev_abs, "PREV_RUN"), (batch_abs, "NEW_BATCH")):
    if inside(out_abs, other) or inside(other, out_abs):
        R["stop"].append(f"OUT_TASKS {out_abs} overlaps {label} {other}: give a new directory beside them"); halt()
if os.path.exists(o.out) and os.listdir(o.out): R["stop"].append(f"OUT_TASKS {out_abs} exists and is not empty"); halt()
if not o.history_out: R["stop"].append("--history-out is required"); halt()
# the previous version is a run directory and nothing else (review-v10 I5): its history travels inside it
run_hist = os.path.join(o.prev, "inputs", "history.json")
if not os.path.exists(os.path.join(o.prev, "inputs.json")):
    # review-v15 minor 3 (Rd5): a build_run.sh killed while replacing this run left it as .old.NAME.PID beside it
    # review-v16 minor 4: only this run's own leftovers, .old.NAME.<digits> (not .old.NAME.y.<digits>, a run "NAME.y")
    pre = os.path.join(os.path.dirname(prev_abs), f".old.{os.path.basename(prev_abs)}.")
    left = sorted(g for g in glob.glob(glob.escape(pre) + "*") if g[len(pre):].isdigit())
    R["stop"].append(f"{prev_abs} is not a run directory (no inputs.json): give the previous run built by build_run.sh, not a task directory"
                     + (f"; {left[0]} looks like this run, left by a build_run.sh killed while replacing it: move it back first" if left else "")); halt()
if not os.path.exists(run_hist):
    R["stop"].append(f"{prev_abs} carries no inputs/history.json: it was built before history was kept; rebuild it with build_run.sh "
                     "(a first batch writes its own history)"); halt()
H = json.load(open(run_hist))
if not (isinstance(H, dict) and isinstance(H.get("tasks"), dict) and all(isinstance(h, dict) and isinstance(h.get("versions"), list) for h in H["tasks"].values())):
    R["stop"].append(f"{run_hist} is not a history (scheme, batch, tasks)"); halt()
if H.get("scheme") not in V.SAME_HASH | V.COMPAT:
    R["stop"].append(f"history scheme {H.get('scheme') if isinstance(H, dict) else '?'} is not {V.SCHEME}: the hash rules changed; "
                     "rebuild the previous run from its own tasks/ with REHASH=1 before merging (review-v12 I2)"); halt()
prev_inputs = json.load(open(os.path.join(o.prev, "inputs.json")))
instance_sql = "--instance-sql" in (prev_inputs.get("parse_args") or [])        # review-v10 minor 3
no_templates = bool(H.get("no_templates"))     # the platform declaration, made once at the first batch (review-v11 I4)
prev_tasks = os.path.join(o.prev, "tasks")

def load(d, where):
    by_id = {}
    for f in sorted(glob.glob(f"{d}/**/*.json", recursive=True) + glob.glob(f"{d}/**/*.sql", recursive=True)):
        try: m, wrapped = V.read(f); ident, name = V.identity(m, f); ver = V.version(m, wrapped, instance_sql)
        except ValueError as e:
            R["stop"].append(f"{where} {f}: " + ("top level is not an object" if "top level" in str(e) else f"not JSON or not a task ({e})")); continue
        by_id.setdefault(ident, []).append({"file": f, "name": name, "sha": V.sha([ver["code"], ver["meta"]]), "ver": ver,
                                            "updated": m.get("update_time"), "form": ver["form"], "doc": m, "wrapped": wrapped})
    return by_id

prev, batch = load(prev_tasks, "previous"), load(o.batch, "batch")
for i, vs in prev.items():
    if len(vs) > 1: R["stop"].append(f"previous tasks have {len(vs)} files with identity {i}: {[v['file'] for v in vs]}")
for i, vs in batch.items():
    if len({v["sha"] for v in vs}) > 1: R["stop"].append(f"two versions of {i} in the batch: {[v['file'] for v in vs]}")
hist = H["tasks"]
for i, vs in prev.items():
    if i not in hist or hist[i]["status"] != "active" or hist[i]["versions"][-1] != vs[0]["sha"]:
        R["stop"].append(f"history does not match the previous tasks for {i}")
# review-v15 I3: the history keeps each older version's document (draft 16 on); recomputed here, a tool change that
# moves only an older version's hash shows as a mismatch instead of a rollback taken for a change
for i, h in hist.items():
    for s_, e in sorted((h.get("docs") or {}).items()):
        if V.doc_sha(e, instance_sql) != s_: R["stop"].append(f"history does not match an older version of {i} (number {h['versions'].index(s_) + 1 if s_ in h['versions'] else '?'})")
# draft 17: a history of the draft-12 rules hashes a task with no registered upstream / downstream tasks as now; one
# that registers any hashes differently, so the history is taken only while nothing read here registers any
if H.get("scheme") in V.COMPAT:
    reg = sorted({i for d in (prev, batch) for i, vs in d.items() if vs[0]["ver"]["registers"]}
                 | {i for i, h in hist.items() for e in (h.get("docs") or {}).values() if V.registrations(e["doc"])})
    if reg:
        R["stop"].append(f"history scheme {H['scheme']} hashes tasks before draft 17, which added the registered upstream / downstream "
                         f"tasks to a task's version; {len(reg)} task(s) here register some (e.g. {reg[:3]}): rebuild the previous run "
                         "from its own tasks/ with REHASH=1 before merging"); halt()
tool_then = prev_inputs.get("tool_version")
undoc = sorted(i for i, h in hist.items() if any(s_ not in (h.get("docs") or {}) for s_ in h["versions"][:-1]))
if tool_then != V.tool_version() and undoc:
    R["notes"].append(f"the previous run was built by {tool_then}, this is {V.tool_version()}: {len(undoc)} task(s) have older versions "
                      f"with no stored document (from before draft 16), e.g. {undoc[:3]}; a rollback to one of them may not be recognised")
if any(s.startswith("history does not match") for s in R["stop"]):
    # review-v16 I1: also when the previous run was rebuilt in place by this tool (its inputs.json then names this tool,
    # but the older versions were hashed by the one before)
    R["stop"].append((f"the previous run was built by {tool_then}, this is {V.tool_version()}" if tool_then != V.tool_version()
                      else "the previous run names this tool, but the history's hashes were made by another (rebuilt in place after a tool change?)")
                     + ": when the tool changed how a task reads, rebuild the previous run from its own tasks/ with REHASH=1 (review-v14 I3)")
pname = {vs[0]["name"]: i for i, vs in prev.items()}
hname = {h.get("name"): i for i, h in hist.items()}            # retired tasks keep their names (review-v8 M3)
retire = set(V.read_lines(o.retire)) if o.retire else set()   # review-v15 minor 6, review-v16 minor 3: whole lines
# form (owner D10, review-v10 I2): decided on the merged task set before anything else is compared
flip_all = sorted(i for i, vs in batch.items() if i in prev and prev[i][0]["form"] != vs[0]["form"])
# an instance task the owner accepted by name that now arrives with its template is what the instance_export advice
# asks for: a change, not a flip of the platform's form; its acceptance ends (review-v12 I1)
upgraded = [i for i in flip_all if hist.get(i, {}).get("instance_accepted") and prev[i][0]["form"] == "instance"
            and batch[i][0]["form"] == "template"]
flip = [i for i in flip_all if i not in upgraded]
if flip:
    R["stop"].append(f"form_changed: {len(flip)} task(s) the batch delivers again are read from a different SQL field than before "
                     f"(e.g. {flip[0]}: {prev[flip[0]][0]['form']} -> {batch[flip[0]][0]['form']}): re-export the first batch with "
                     "task_sql and task_parameters, rebuild the previous run, then merge")
merged_ver = {**{i: vs[0]["ver"] for i, vs in prev.items() if i not in retire}, **{i: vs[0]["ver"] for i, vs in batch.items()}}
# a task read from instance SQL passes only by the platform declaration or by name (D12, review-v11 I4); an accepted
# one whose code changed is taken like any other change (draft 23: the classification decides its tables)
accepted_inst = ({i for i, h in hist.items() if h.get("instance_accepted")} - set(upgraded)) | set(o.accept_instance)
inst = V.instance_tasks(merged_ver, no_templates, accepted_inst)
for i in o.accept_instance:
    if i not in merged_ver or merged_ver[i]["form"] != "instance": R["stop"].append(f"--accept-instance names {i}, which is not an instance-form task of the merged set")
if inst and not flip:
    R["stop"].append(f"instance_export: {len(inst)} task(s) of the merged set are read from their instance SQL (e.g. {inst[:5]}): "
                     "their run values would compare changed at every batch. Export task_sql + task_parameters (D10), or pass "
                     "accept them by name with --accept-instance (a platform without templates is declared once, NO_TEMPLATES=1 at its first batch)")
redelivered = {i: (prev[i][0]["ver"], vs[0]["ver"]) for i, vs in batch.items() if i in prev and i not in upgraded}
# draft 23: no export-level change checks (run values, layout, shown fields, mass change) and no instance_changed stop:
# they existed so the owner could keep a run-value-only change at the previous file, which shape 二 never does. What
# changed is still counted, for the owner's look before the rewrites start (classify_docs.py says how many tables).
# draft 24 (review-v23 I5): one stop that has nothing to do with keeping -- a batch that looks like an export artifact
# or a bulk rewrite is shown to the owner before the agents rewrite every table it touches. Thresholds as D14 / D16
# set them for layout_only and mass_change. Instance-form tasks on both sides are left out of the bulk count: their run
# values change at every batch and the owner accepted rewriting them (D28). Released as a whole (--confirm-export).
lay_all = sorted(i for i, (a_, b_) in redelivered.items() if a_["sql"] != b_["sql"] and a_["tokens"] and a_["tokens"] == b_["tokens"] and a_["form"] == b_["form"])
# draft 25 (review-v24 minor 3 b): a comment changed is a person's edit, not an export artifact: only layout / line
# endings / case count toward the artifact stop; comment-only changes are counted on their own (and as code changes)
def _nc(c): return [(pos, " ".join(str(x).split())) for pos, x in c] if isinstance(c, list) else c   # draft 26 (review-v25 minor 2): whitespace in a comment is layout
cmt = [i for i in lay_all if _nc(redelivered[i][0]["comments"]) != _nc(redelivered[i][1]["comments"])]
lay = [i for i in lay_all if i not in cmt]
bulk = sorted({i for i, (a_, b_) in redelivered.items() if a_["code"] != b_["code"] and not (a_["form"] == b_["form"] == "instance")} | set(upgraded))
R["changed_kinds"] = {"code": sum(1 for a_, b_ in redelivered.values() if a_["code"] != b_["code"]), "layout_only": len(lay), "comments_only": len(cmt),
                      "shown_fields_only": sum(1 for a_, b_ in redelivered.values() if a_["code"] == b_["code"] and a_["meta"] != b_["meta"])}
sus = {}
if len(lay) >= V.THRESHOLDS["layout_only"]: sus["layout_only"] = lay
if len(bulk) >= V.THRESHOLDS["mass_change"] and len(bulk) * 2 > len(prev): sus["bulk_change"] = bulk
if sus and not o.confirm_export:
    R["stop"].append(f"suspect_export: {json.dumps({k: {'count': len(v), 'e.g.': v[:5]} for k, v in sus.items()}, ensure_ascii=False)} of {len(prev)} previous "
                     "tasks: this looks like an export artifact (only layout / line endings / case changed) or a bulk change, and every table these tasks "
                     "write will be rewritten. Look at a few diffs; re-export if it is an artifact" + ("; accepted instance tasks now carry their templates: "
                     "when the whole first batch is exported with templates, rebuild it from that export (D10)" if upgraded else "")
                     + ". Nothing is kept either way: --confirm-export takes the batch as it is")
if upgraded:     # review-v13 minor 1: also when only part of the first batch arrives with templates
    R["notes"].append(f"{len(upgraded)} accepted instance task(s) now arrive with their templates and count as changes (their tables "
                      "are rewritten). If the platform now exports templates for every task, rebuild the first batch from a template "
                      "export (D10) instead of upgrading task by task")
templ_new = sorted(i for i, vs in batch.items() if vs[0]["form"] == "template")
if no_templates and templ_new:   # review-v13 minor 2: the platform declaration holds for every batch
    R["stop"].append(f"declaration_contradicted: the platform was declared without templates (NO_TEMPLATES=1 at its first batch), "
                     f"but {len(templ_new)} task(s) of this batch carry template SQL (e.g. {templ_new[:3]})")
for i, vs in batch.items():
    v = vs[0]
    if i in flip: continue
    if i in hist and hist[i]["status"] == "retired": R["stop"].append(f"{i} was retired earlier; the batch delivers it again")
    elif i in hist and v["sha"] != hist[i]["versions"][-1] and v["sha"] in hist[i]["versions"][:-1] and i not in o.accept_older:
        R["stop"].append(f"{i}: the batch delivers an older version (number {hist[i]['versions'].index(v['sha']) + 1} of "
                         f"{len(hist[i]['versions'])}), not the current one; pass --accept-older {i} if the owner rolls it back on purpose")
    elif i in prev and v["updated"] and prev[i][0]["updated"] and str(v["updated"]) < str(prev[i][0]["updated"]) and i not in o.accept_older:
        R["stop"].append(f"{i}: the batch's update_time {v['updated']} is older than the current version's {prev[i][0]['updated']} (an older version?)")
    elif i not in prev and v["name"] in pname: R["stop"].append(f"{v['name']}: same task name as previous task {pname[v['name']]} under a new identity {i} (recreated?)")
    elif i not in hist and v["name"] in hname: R["stop"].append(f"{v['name']}: same task name as {hname[v['name']]} ({hist[hname[v['name']]]['status']}) under a new identity {i} (recreated?)")
for i in o.accept_older:
    if i not in batch or i not in hist or not hist[i]["versions"] or batch[i][0]["sha"] == hist[i]["versions"][-1] \
            or batch[i][0]["sha"] not in hist[i]["versions"][:-1]:          # review-v14 H4: a retired task has no versions
        R["stop"].append(f"--accept-older names {i}, which the batch does not deliver as an older version")
for i in sorted(retire - set(prev)): R["stop"].append(f"--retire names {i}, which is not a current previous task")
for i in sorted(retire & set(batch)): R["stop"].append(f"{i} is retired but the batch delivers it")
if R["stop"]: halt()
# review-v16 minor 5: an older version whose hash was not recomputed after a tool or rules change stays marked, and
# every batch that delivers that task changed says so (draft 16 said it once)
for i, vs in batch.items():
    h = hist.get(i) or {}
    unv = [s_ for s_ in h.get("unverified") or [] if s_ in h.get("versions", [])[:-1]]
    if unv and vs[0]["sha"] != h["versions"][-1]:
        R["notes"].append(f"{i}: {len(unv)} older version(s) were recorded before draft 16 and not recomputed after a tool or "
                          "rules change: if the batch rolls back to one of them, it shows as a change")
if tool_then != V.tool_version():
    for i in undoc:
        h = hist[i]; h["unverified"] = sorted(set(h.get("unverified") or []) | {s_ for s_ in h["versions"][:-1] if s_ not in (h.get("docs") or {})})

plan, used = [], set()
for i, vs in prev.items():
    rel = os.path.relpath(vs[0]["file"], prev_tasks)
    if i in retire: R["retired"].append(i); hist[i]["status"] = "retired"; continue
    src = vs[0]["file"]
    if i in batch:
        src = batch[i][0]["file"]                    # always the batch's file (draft 23, shape 二)
        if batch[i][0]["sha"] == vs[0]["sha"]: R["duplicate"].append(i)
        else:
            R["changed"].append(i); hist[i]["versions"].append(batch[i][0]["sha"]); hist[i]["name"] = batch[i][0]["name"]
            hist[i].setdefault("docs", {})[vs[0]["sha"]] = {"wrapped": vs[0]["wrapped"], "doc": vs[0]["doc"]}   # review-v15 I3
        if i in upgraded: hist[i].pop("instance_accepted", None); R["notes"].append(f"{i}: accepted instance task now delivered with its template; acceptance ended")
    plan.append((src, rel)); used.add(rel)
for i, vs in batch.items():
    if i in prev: continue
    rel = os.path.basename(vs[0]["file"])
    if rel in used: R["stop"].append(f"file name {rel} already used by a previous task")
    plan.append((vs[0]["file"], rel)); used.add(rel); R["new"].append(i)
    hist[i] = {"versions": [vs[0]["sha"]], "status": "active", "name": vs[0]["name"]}
for i in o.accept_instance:
    if i in hist: hist[i]["instance_accepted"] = (H.get("batch") or 1) + 1     # the batch it was (re)named in
def schema_tables(p):
    if os.path.isdir(p):
        out = {}
        for f in sorted(glob.glob(f"{p}/**/*.json", recursive=True)):
            d = json.load(open(f))
            if not (isinstance(d, dict) and d.get("table_name")): raise ValueError(f"{f}: not a one-table document with table_name")
            out[d["table_name"]] = (os.path.relpath(f, p), d)
        return out
    try: d = json.load(open(p))
    except ValueError: raise ValueError(f"{p}: not JSON (CSV and other shapes the tool reads cannot be merged here)")
    if not (isinstance(d, dict) and isinstance(d.get("tables"), list)): raise ValueError(f"{p}: only {{'tables': [...]}} or a one-file-per-table directory can be merged")
    return {t["table_name"]: (None, t) for t in d["tables"]}
if o.out_schema:
    try: ps = schema_tables(o.prev_schema); bs = schema_tables(o.batch_schema) if o.batch_schema else {}
    except (ValueError, KeyError, TypeError) as e: R["stop"].append(f"schema: {e}")
if R["stop"]: halt()
for src, rel in plan:
    os.makedirs(os.path.dirname(os.path.join(o.out, rel)) or o.out, exist_ok=True); shutil.copyfile(src, os.path.join(o.out, rel))
nb = (H.get("batch") or 1) + 1
carry = {k: H[k] for k in ("rehashed_from", "rehash_dropped_versions", "rehash_batch", "rehash_changed_tasks", "rehash_older_changed", "rehash_unverified_versions", "hash_tool") if k in H}   # review-v13 I2: the record lives on
json.dump({"scheme": V.SCHEME, "batch": nb, "no_templates": no_templates, **carry, "tasks": hist},
          open(o.history_out, "w"), indent=1, ensure_ascii=False)
R["next_run"] = {"HISTORY": os.path.abspath(o.history_out)}
open(os.path.join(o.out, ".batch-merge"), "w").write(f"history: {os.path.abspath(o.history_out)}\n")   # not *.json: parse ignores it

if o.out_schema:                                   # schema: per table, the batch's entry wins (checked above, before any write)
    R["schema_changed"] = sorted(k for k in bs if k in ps and bs[k][1] != ps[k][1])
    merged = {**ps, **bs}
    if os.path.isdir(o.prev_schema):
        os.makedirs(o.out_schema, exist_ok=True)
        for k, (rel, t) in merged.items(): json.dump(t, open(os.path.join(o.out_schema, rel or f"{k}.json"), "w"), ensure_ascii=False, indent=1)
    else:
        json.dump({**json.load(open(o.prev_schema)), "tables": [t for _, t in merged.values()]}, open(o.out_schema, "w"), ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False))
