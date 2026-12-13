"""build_run.sh step 1, before anything is parsed (plan v14; review-v13 I2 minor 2 5; review-v11 I1 I4 minor 7, review-v12 I1 I2 minor 1 5 6).
usage: runprep.py RUN_DIR SOURCE...   env: HISTORY FIRST_BATCH NO_TEMPLATES ACCEPT_INSTANCE REHASH PARSE_EXTRA
RUN_DIR is the temporary directory build_run.sh builds in (the target is replaced only when the run succeeds).
Decides the run's history and writes RUN_DIR/inputs/history.json, or exits 2 with "runprep: <reason code>: ...":
  * HISTORY=FILE        the merge's history: must exist, parse, carry this scheme and the history shape
  * sources inside a run's tasks/ (that directory, or below it)   that run's own inputs/history.json (a rebuild keeps
                        its history; this wins over a .batch-merge marker copied in with the tasks, review-v12 minor 5)
  * REHASH=1 with sources inside one run's tasks/   the hash rules changed: that run's history, written under other
                        hash rules, with each active task's current version recomputed from its file; older versions
                        cannot be recomputed and are dropped (disclosed, and carried in the history), so the
                        older-version check restarts from here for those tasks (review-v12 I2, Y9). Refused when the
                        history's hash rules are this tool's (nothing to recompute: REHASH would only clear the
                        older-version check, review-v13 I2 R2), and when the run's tasks/ no longer match the digest
                        the run recorded when it was built (an edited tasks/ would become the current version, R3)
  * a .batch-merge marker in any directory above a source   refused: give the merge's history (review-v12 minor 1)
  * otherwise           only with FIRST_BATCH=1 (a first batch is declared, never inferred)
Then the history must match the tasks exactly, and every instance-form task must be covered by the platform
declaration or accepted by name. A first batch's NO_TEMPLATES=1 is refused when the batch holds template-form tasks,
and ACCEPT_INSTANCE naming a template-form task is refused (review-v12 I1, Y6, I2)."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import version_lib as V
run, sources = sys.argv[1], sys.argv[2:]
E = os.environ.get
def stop(code, msg): print(f"runprep: {code}: {msg}", file=sys.stderr); sys.exit(2)
def ancestors(p):                    # real paths: a symbolic link does not hide a marker (review-v13 minor 5, R6)
    p = os.path.realpath(p if os.path.isdir(p) else os.path.dirname(os.path.realpath(p)))
    while True:
        yield p
        q = os.path.dirname(p)
        if q == p: return
        p = q
def run_of(p):                       # the run directory whose tasks/ holds p, else None
    for a in ancestors(p):
        if os.path.basename(a) == "tasks" and os.path.exists(os.path.join(a, "..", "inputs.json")): return os.path.dirname(a)
    return None
def marker_of(p):
    for a in ancestors(p):
        if os.path.exists(os.path.join(a, ".batch-merge")): return a
    return None
def check_shape(H, where):
    ok = isinstance(H, dict) and isinstance(H.get("tasks"), dict) and all(
        isinstance(h, dict) and isinstance(h.get("versions"), list) and h.get("status") in ("active", "retired") for h in H["tasks"].values())
    if not ok: stop("history_shape", f"{where} is not a history (needs scheme, batch and tasks: {{id: {{versions: [...], status}}}})")
runs = {run_of(s) for s in sources}
from_run = sorted(r for r in runs if r)
mixed = None in runs and bool(from_run)
markers = sorted({m for s in sources if run_of(s) is None for m in [marker_of(s)] if m})
first, rehash = E("FIRST_BATCH") == "1", E("REHASH") == "1"
hfile = E("HISTORY") or ""
if first and (hfile or markers or from_run):
    stop("first_batch_conflict", "FIRST_BATCH=1, but " + ("HISTORY= was given" if hfile else f"the sources sit inside the run {from_run[0]}"
         if from_run else f"{markers[0]}/.batch-merge marks the sources as merged tasks (a merge output directory, or one above them)"))
if rehash and (hfile or first or len(from_run) != 1 or mixed): stop("rehash_sources", "REHASH=1 takes the tasks/ of one run and nothing else")
if hfile:
    if not os.path.isfile(hfile): stop("history_missing", f"HISTORY={hfile} does not exist")
    try: H = json.load(open(hfile))
    except ValueError: stop("history_shape", f"HISTORY={hfile} is not JSON")
    check_shape(H, hfile)
elif len(from_run) == 1 and not mixed:
    p = os.path.join(from_run[0], "inputs", "history.json")
    if not os.path.exists(p): stop("history_missing", f"{from_run[0]} has no inputs/history.json: it was built before history was kept")
    H = json.load(open(p)); check_shape(H, p); print(f"runprep: history taken from the run {from_run[0]}")
elif from_run: stop("mixed_sources", "tasks from a run directory mixed with other sources: give HISTORY=")
elif markers: stop("merged_without_history", f"{markers[0]} holds merged tasks (.batch-merge): give the merge's history as HISTORY=")
elif first:
    H = {"scheme": V.SCHEME, "batch": 1, "no_templates": E("NO_TEMPLATES") == "1", "tasks": {}}
else: stop("no_history", "no HISTORY=: declare FIRST_BATCH=1 for a first batch, or give the merge's history")
if rehash:
    run_inputs = json.load(open(os.path.join(from_run[0], "inputs.json")))
    tool_now, tool_then = V.tool_version(), run_inputs.get("tool_version")
    if "no_templates" not in H:          # review-v14 H5: draft 11 kept the declaration in inputs.json only
        H["no_templates"] = bool(run_inputs.get("no_templates")); print(f"runprep: REHASH: platform declaration taken from {from_run[0]}/inputs.json")
    if run_inputs.get("digest_scheme") in (2, 3):
        def digest(p):
            import hashlib
            h = hashlib.sha256()
            for root, dirs, files in sorted(os.walk(p)):
                dirs[:] = sorted(x for x in dirs if not x.startswith("."))
                for f in sorted(x for x in files if not x.startswith(".")):
                    h.update(os.path.relpath(os.path.join(root, f), p).encode()); h.update(open(os.path.join(root, f), "rb").read())
            return h.hexdigest()
        if digest(os.path.join(from_run[0], "tasks")) != run_inputs.get("tasks_sha256"):
            stop("rehash_tasks_changed", f"{from_run[0]}/tasks/ differs from what the run was built from: the history cannot vouch for these files")
    else: print(f"runprep: REHASH: {from_run[0]} predates the digests; its tasks/ cannot be checked against the build")
if not rehash and H.get("scheme") not in V.SAME_HASH | V.COMPAT:
    stop("history_scheme", f"history scheme {H.get('scheme')} is not {V.SCHEME}: the hash rules changed; rebuild from the run's "
         "tasks/ with REHASH=1 (keeps statuses and declarations, restarts the older-version check)")
if not first and E("NO_TEMPLATES") and (E("NO_TEMPLATES") == "1") != bool(H.get("no_templates")):
    stop("declaration_differs", "NO_TEMPLATES differs from the platform declaration the first batch made (kept in the history)")
instance_sql = "--instance-sql" in (E("PARSE_EXTRA") or "").split()
vers = {}
for f in sorted(glob.glob(f"{run}/tasks/**/*.json", recursive=True) + glob.glob(f"{run}/tasks/**/*.sql", recursive=True)):
    try: m, wrapped = V.read(f); i, name = V.identity(m, f); v = V.version(m, wrapped, instance_sql)
    except ValueError as e: stop("task_format", f"{f}: {e}")
    if i in vers: stop("duplicate_identity", f"two task files with identity {i}")
    vers[i] = (V.sha([v["code"], v["meta"]]), name, v)
# review-v16 I1: the stored older documents are recomputed on every build, not only at REHASH and merge: a rebuild in
# place after a tool change used to pass, record the new tool, and leave every later merge stuck
doc_bad = sorted(i for i, h in H["tasks"].items() for s_, e in (h.get("docs") or {}).items() if V.doc_sha(e, instance_sql) != s_)
cur_bad = sorted(i for i in set(vers) & set(H["tasks"]) if H["tasks"][i]["status"] == "active" and H["tasks"][i]["versions"]
                 and H["tasks"][i]["versions"][-1] != vers[i][0])
reg = sorted({i for i, x in vers.items() if x[2]["registers"]} |
             {i for i, h in H["tasks"].items() for e in (h.get("docs") or {}).values() if V.registrations(e["doc"])})
if rehash:
    # review-v14 I3, review-v16 I1: REHASH is needed when the rules, the tool, or any stored hash recomputes differently
    if H.get("scheme") in V.SAME_HASH and tool_then == tool_now and not doc_bad and not cur_bad:
        stop("rehash_not_needed", f"the history's hash rules ({H.get('scheme')}) are this tool's ({V.SCHEME}), the run was built by "
             f"this tool ({tool_now}) and every stored version recomputes as recorded: nothing to recompute; REHASH=1 would only "
             "clear the older-version check")
elif H.get("scheme") in V.COMPAT and reg:
    # review-v17 minor 4: a merge's history (HISTORY=) has no run to rehash yet; the way out is the previous run
    where = ("this history comes from a merge, which has no run to rehash: rebuild the previous run from its own tasks/ with "
             "REHASH=1, then merge this batch again with that run as the previous run" if hfile else "rebuild from the run's tasks/ with REHASH=1")
    stop("history_scheme", f"history scheme {H.get('scheme')} hashes tasks without the registered upstream / "
         f"downstream tasks a task's version now includes; {len(reg)} task(s) register some (e.g. {reg[:3]}): {where}")
elif doc_bad:
    stop("history_mismatch", f"the history's older versions of {doc_bad[:5]} do not recompute as recorded: the tool changed how these "
         "tasks read since they were stored; rebuild from the run's own tasks/ with REHASH=1")
if not rehash and H.get("scheme") in V.SAME_HASH | V.COMPAT: H["scheme"] = V.SCHEME
# review-v17 minor 3: a rebuild in place under another tool records the new tool, and a later merge then sees no tool
# change; older versions stored without a document (before draft 16) cannot be recomputed, so they are marked here
if not rehash and len(from_run) == 1 and not mixed:
    t_prev = json.load(open(os.path.join(from_run[0], "inputs.json"))).get("tool_version")
    if t_prev and t_prev != V.tool_version():
        marked = 0
        for i, h in H["tasks"].items():
            nodoc = [x for x in h["versions"][:-1] if x not in (h.get("docs") or {})]
            if nodoc: h["unverified"] = sorted(set(h.get("unverified") or []) | set(nodoc)); marked += len(nodoc)
        if marked: print(f"runprep: note: {from_run[0]} was built by {t_prev}, this is {V.tool_version()}; {marked} older version(s) "
                          "have no stored document and are marked unverified (each later batch that changes their task says so)")
if rehash:
    active = {i for i, h in H["tasks"].items() if h["status"] == "active"}
    if active != set(vers): stop("rehash_mismatch", f"the run's history and its tasks/ name different tasks: {sorted(active ^ set(vers))[:5]}")
    # review-v15 I3: every version is recomputed where its document is stored (the current one from tasks/, older ones
    # from the history's docs, draft 16 on); an older version with no document cannot be, and is counted, not hidden
    changed, old_changed, unverified = [], 0, 0
    for i, h in H["tasks"].items():
        if h["status"] != "active": h["versions"] = []; h.pop("docs", None); continue   # retired: name and status only
        if not h["versions"] or h["versions"][-1] != vers[i][0]: changed.append(i)
        docs, older, new_docs = h.get("docs") or {}, [], {}
        for s_ in h["versions"][:-1]:
            if s_ in docs:
                ns = V.doc_sha(docs[s_], instance_sql); older.append(ns); new_docs[ns] = docs[s_]; old_changed += ns != s_
            else: older.append(s_); unverified += 1; h["unverified"] = sorted(set(h.get("unverified") or []) | {s_})
        h["versions"] = older + [vers[i][0]]
        if new_docs: h["docs"] = new_docs
        else: h.pop("docs", None)
    H.update(scheme=V.SCHEME, rehashed_from=H.get("scheme"), rehash_batch=H.get("batch"), rehash_changed_tasks=sorted(changed),
             rehash_older_changed=old_changed, rehash_unverified_versions=unverified, hash_tool=tool_now)
    H.pop("rehash_dropped_versions", None)
    print(f"runprep: REHASH: history moved to scheme {V.SCHEME}; {len(changed)} task(s) hash differently now {sorted(changed)[:10]}; "
          f"older versions recomputed from their stored documents: {old_changed} changed"
          + (f"; {unverified} older version(s) have no stored document (built before draft 16) and were kept as they were: "
             "a rollback to one of them may not be recognised" if unverified else ""))
if first:
    acc = set((E("ACCEPT_INSTANCE") or "").split())
    if E("ACCEPT_INSTANCE_FILE"):     # review-v15 minor 6: one identity per line, spaces kept
        acc |= set(V.read_lines(E("ACCEPT_INSTANCE_FILE")))
    templ = sorted(i for i, x in vers.items() if x[2]["form"] == "template")

    unknown = sorted(acc - set(vers))
    if unknown: stop("accept_unknown", f"ACCEPT_INSTANCE names {unknown}, which are not tasks of this batch")
    not_inst = sorted(i for i in acc if vers[i][2]["form"] != "instance")
    if not_inst: stop("accept_not_instance", f"ACCEPT_INSTANCE names {not_inst}, which carry template SQL")
    for i, (s, name, v) in vers.items():
        H["tasks"][i] = {"versions": [s], "status": "active", "name": name, **({"instance_accepted": H["batch"]} if i in acc else {})}
templ_all = sorted(i for i, x in vers.items() if x[2]["form"] == "template")
if H.get("no_templates") and templ_all:     # every batch, not only the first (review-v13 minor 2)
    stop("declaration_contradicted", f"the platform is declared without templates (NO_TEMPLATES=1, first batch), but {len(templ_all)} "
         f"task(s) carry template SQL (e.g. {templ_all[:3]})")
active = {i for i, h in H["tasks"].items() if h["status"] == "active"}
lacking = sorted(active - set(vers)); extra = sorted(set(vers) - active)
wrong = sorted(i for i in set(vers) & active if H["tasks"][i]["versions"][-1] != vers[i][0])
hint = ""
if wrong and len(from_run) == 1 and os.path.exists(os.path.join(from_run[0], "inputs.json")):    # review-v15 I3 (H7)
    t_then = json.load(open(os.path.join(from_run[0], "inputs.json"))).get("tool_version")
    if t_then != V.tool_version(): hint = f"; the run was built by {t_then}, this is {V.tool_version()}: if the tool changed how tasks read, rebuild with REHASH=1"
if lacking or extra or wrong: stop("history_mismatch", f"the history does not match these tasks: no task for {lacking[:5]}, not in history {extra[:5]}, other version {wrong[:5]}{hint}")
inst = V.instance_tasks({i: x[2] for i, x in vers.items()}, H.get("no_templates"),
                        [i for i, h in H["tasks"].items() if h.get("instance_accepted")])
if inst: stop("instance_export", f"{inst[:5]} are read from instance SQL; export task_sql + task_parameters, declare NO_TEMPLATES=1 on the "
              "first batch of a platform without templates, or accept the tasks by name (ACCEPT_INSTANCE / merge --accept-instance)")
json.dump(H, open(f"{run}/inputs/history.json", "w"), indent=1, ensure_ascii=False)
