"""Plan v8 prototype: which old catalog tables to retire / rewrite / recheck after a later batch.

usage: classify.py PREV_RUN NEW_RUN [--lists OUT_DIR]
A run directory (built by build_run.sh) holds tasks/, artifacts/<task>/lineage.json, corpus/tables.json, packets/, parse.log,
inputs/ (copies of schema, patch, ddl, overrides, domain profile) and inputs.json.

  writers  = lineage.json final_table_states (INSERT, MERGE, DELETE, UPDATE, TRUNCATE ...)
  readers  = tables.json consumed_by  UNION  every known table a task's SQL names (sqlglot tokens, comments dropped,
             string literals included) that its lineage.json mentions outside the SQL-text fields
             (catches reads inside DELETE / UPDATE subqueries: membership_sources)
  STOP     = a known table the SQL names that the tool did not model at all (lineage.json mentions it only in SQL text):
             the tool could not see that reference (INSERT ... TABLE t, IDENTIFIER('t'), ...)
  changed  = tables.json corpus.lineage_digests per task
  doc fit  = packet_digest
"""
import argparse, glob, hashlib, json, os, re, sys
from sqlglot.dialects.spark import Spark
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from inputs_lib import LOADERS, canon
import version_lib as V

SQL_TEXT_KEYS = {"raw_sql", "normalized_sql", "sql", "task_sql", "task_meta", "script_comments", "statement_comments", "header_comments"}

def stop(kind, detail): print(json.dumps({"STOP": kind, "detail": detail}, ensure_ascii=False, default=sorted)); sys.exit(2)

def task_doc(f):
    d = json.load(open(f))
    if not isinstance(d, dict): stop("task_format", f"{f}: top level is not an object")
    m = d["meta"] if isinstance(d.get("meta"), dict) else d
    name = m.get("task_name") or m.get("task_id") or os.path.splitext(os.path.basename(f))[0]
    return name, m.get("task_id") or name, m

def named_tables(text):
    """Dotted identifiers ('db.t' -> 'db.t'; a bare 't' -> '.t') and dotted names inside string literals, from the
    Spark tokenizer (comments are not tokens). None when the text does not tokenize."""
    try: toks = Spark().tokenize(text or "")
    except Exception: return None
    out, parts, want_name = set(), [], True
    def flush():
        if parts: out.add(canon(".".join(parts)) if len(parts) > 1 else "." + parts[0].lower().replace("`", ""))
        parts.clear()
    for tk in toks:
        ty = tk.token_type.name
        if ty == "STRING":
            flush(); want_name = True
            for m in re.findall(r"[\w`]+(?:\.[\w`]+)+", tk.text): out.add(canon(m))
        elif ty == "DOT" and parts: want_name = True
        elif want_name and (ty in ("VAR", "IDENTIFIER") or (parts and re.fullmatch(r"\w+", tk.text))):
            parts.append(tk.text); want_name = False
        else:
            flush(); want_name = True
            if ty in ("VAR", "IDENTIFIER"): parts.append(tk.text); want_name = False
    flush()
    return out

def write_targets(text):
    """Tables the SQL writes, by statement role (INSERT [OVERWRITE|INTO] [TABLE] t, MERGE INTO t, UPDATE t, DELETE FROM t,
    TRUNCATE TABLE t), from the Spark tokenizer; IDENTIFIER('db.t') yields db.t plus the marker 'IDENTIFIER'
    (review-v9 B4: a write the tool did not model is a writer it cannot see). None when the text does not tokenize."""
    try: toks = Spark().tokenize(text or "")
    except Exception: return None
    n, out = len(toks), set()
    T = lambda k: toks[k].text.upper() if k < n else ""
    for i in range(n):
        u, j = T(i), None
        if u == "INSERT" and T(i + 1) in ("OVERWRITE", "INTO"): j = i + 3 if T(i + 2) == "TABLE" else i + 2
        elif u == "MERGE" and T(i + 1) == "INTO": j = i + 2
        elif u == "UPDATE" and T(i + 1) != "SET": j = i + 1
        elif u == "DELETE" and T(i + 1) == "FROM": j = i + 2
        elif u == "TRUNCATE" and T(i + 1) == "TABLE": j = i + 2
        if j is None or j >= n or T(j) in ("DIRECTORY", "LOCAL"): continue
        if T(j) == "IDENTIFIER" and T(j + 1) == "(" and j + 2 < n and toks[j + 2].token_type.name == "STRING":
            name = toks[j + 2].text; out.add("IDENTIFIER")
            out.add(canon(name) if "." in name else "." + name.lower()); continue
        parts, k = [toks[j].text], j
        while T(k + 1) == "." and k + 2 < n: parts.append(toks[k + 2].text); k += 2
        out.add(canon(".".join(parts)) if len(parts) > 1 else "." + parts[0].lower().replace("`", ""))
    return out

def cte_names(text):
    """CTE names of one statement, from sqlglot (review-v10 minor 2); the regex is the fallback when it does not parse."""
    try:
        import sqlglot
        from sqlglot import exp
        out = set()
        for tree in sqlglot.parse(text or "", read="spark"):
            if tree is not None: out |= {"." + c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
        return out
    except Exception:
        return {"." + x.lower() for x in re.findall(r"(?:\bWITH\b|,)\s*`?(\w+)`?\s+AS\s*\(", text or "", re.I)}

def strings_outside_sql(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            if k not in SQL_TEXT_KEYS: strings_outside_sql(v, acc)
    elif isinstance(o, list):
        for v in o: strings_outside_sql(v, acc)
    elif isinstance(o, str): acc.append(o.lower())
    return acc

# The packet paths that change on every export of an unchanged task (measured on the two real exports): the digest of
# the packet itself, each task's run date and the platform's neighbour lists. Dropped by path, not by key name at any
# depth, so a partition column called create_time still counts (review-v9 minor 4).
PACKET_TASK_NOISE = {"expect_date", "upstream_tasks", "downstream_tasks", "upstream_unmatched"}
def strip_packet(doc):
    # reader_filters: how other tasks filter the table (4.4.1), outside packet_digest -- a reader that moves its filter, or
    # a tool that starts listing them, changes nothing the table's document must follow
    d = {k: v for k, v in doc.items() if k not in ("packet_digest", "reader_filters")}
    d["tasks"] = [{k: v for k, v in t.items() if k not in PACKET_TASK_NOISE} for t in doc.get("tasks") or []]
    if isinstance(d.get("lineage"), dict): d["lineage"] = {k: v for k, v in d["lineage"].items() if k != "upstream_tasks"}
    return d
def dir_digest(p):                                  # the same digest build_run.sh records in inputs.json (digest_scheme 2)
    if not os.path.exists(p): return None
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(p)):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for f in sorted(x for x in files if not x.startswith(".")):
            h.update(os.path.relpath(os.path.join(root, f), p).encode()); h.update(open(os.path.join(root, f), "rb").read())
    return h.hexdigest()
def note(msg): print(f"classify: note: {msg}", file=sys.stderr)
def sha(o): return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]

class Run:
    def __init__(self, d):
        self.d = d; self.inputs = json.load(open(f"{d}/inputs.json"))
        res = lambda k: os.path.join(d, self.inputs[k]) if self.inputs.get(k) else None
        self.tasks, self.text, self.ver, self.stmts = {}, {}, {}, {}
        instance_sql = "--instance-sql" in (self.inputs.get("parse_args") or [])
        for f in glob.glob(f"{d}/tasks/**/*.json", recursive=True) + glob.glob(f"{d}/tasks/**/*.sql", recursive=True):
            try: m, wrapped = V.read(f); ident, name = V.identity(m, f); v = V.version(m, wrapped, instance_sql)
            except ValueError as e: stop("task_format", f"{f}: {e}")
            self.tasks[name] = ident; self.ver[ident] = v
            self.text[ident] = v["sql"] if isinstance(v["sql"], str) else ""; self.stmts[ident] = [self.text[ident]]
        t = json.load(open(f"{d}/corpus/tables.json"))
        self.readers = {}
        for x in t["tables"]:
            for c in x["consumed_by"]:
                k = c if isinstance(c, str) else c.get("task")
                self.readers.setdefault(canon(x["table"]), set()).add(self.tasks.get(k, k))
        self.writers, self.outputs, self.modeled, self.partial, self.member_reads = {}, {}, {}, set(), {}
        self.lineages = glob.glob(f"{d}/artifacts/**/lineage.json", recursive=True)
        self.lineage_ids = []; self.normalized = {}
        for f in self.lineages:
            L = json.load(open(f)); ident = (L.get("task_meta") or {}).get("task_id") or self.tasks.get(L["task_id"], L["task_id"])
            self.lineage_ids.append(ident)
            for tbl in L.get("final_table_states") or {}:
                self.writers.setdefault(canon(tbl), set()).add(ident); self.outputs.setdefault(ident, set()).add(canon(tbl))
            names = set()
            for x in strings_outside_sql(L, []):
                for m in re.findall(r"[\w`]+(?:\.[\w`]+)+", x):
                    p = [q for q in m.replace("`", "").split(".") if q]
                    names.update(canon(f"{p[i]}.{p[i + 1]}") for i in range(len(p) - 1))
            self.modeled[ident] = names
            def sources(o):                                  # every membership_sources / value_sources table the tool recorded:
                if isinstance(o, dict):                      # DELETE / MERGE predicates, UPDATE SET subqueries (review-v7 finding 1)
                    for k, v in o.items():
                        if k in ("membership_sources", "value_sources") and isinstance(v, list):
                            for m in v:
                                if isinstance(m, dict) and m.get("table"): self.member_reads.setdefault(canon(m["table"]), set()).add(ident)
                        else: sources(v)
                elif isinstance(o, list):
                    for v in o: sources(v)
            sources([x.get("effect") for x in L.get("statement_sequence") or []]); sources(L.get("end_to_end_lineage"))
            # name-scan the SQL the tool parsed (table-name parameters already bound); a statement without normalized_sql
            # (not parsed) falls back to the raw task text
            seq = L.get("statement_sequence") or []
            if seq and all(isinstance(x.get("normalized_sql"), str) for x in seq):
                self.text[ident] = "\n;\n".join(x["normalized_sql"] for x in seq); self.stmts[ident] = [x["normalized_sql"] for x in seq]
                self.normalized[ident] = list(self.stmts[ident])
            if (L.get("analysis_status") or {}).get("status") == "partial" or L.get("parse_status") == "failed": self.partial.add(ident)
        self.packets = {}
        for p in glob.glob(f"{d}/packets/*/packet.json"):
            doc = json.load(open(p)); self.packets[canon(doc["table"])] = sha(strip_packet(doc))
        self.tables_by_input = {k: {t: json.dumps(v, sort_keys=True, ensure_ascii=False, default=str) for t, v in LOADERS[k](res(k)).items()}
                                for k in ("schema", "ddl", "patch")}
        # the parse summary is the last line holding tasks=..., wherever it sits (review-v10 I4: a line appended after it
        # used to hide it and switch off both the parse check and the lineage count)
        found = [l for l in open(f"{d}/parse.log").read().splitlines() if re.search(r"\btasks=\d+", l)]
        self.summary = found[-1] if found else None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("prev"); ap.add_argument("new"); ap.add_argument("--lists"); ap.add_argument("--no-templates", action="store_true"); ap.add_argument("--full-names", action="store_true", help="key the answer by full table name (classify_docs.py; review-v23 I4)")
    ap.add_argument("--drop", help="file: old tables the owner leaves out of this batch on purpose")
    ap.add_argument("--accept-instance", action="append", default=[])
    o = ap.parse_args()
    # the artifacts belong to the tasks beside them (review-v11 minor 5), checked before anything in the run is read
    # (review-v13 minor 6: a broken packet.json used to raise first)
    for d, label in ((o.prev, "previous"), (o.new, "new")):
        inp = json.load(open(f"{d}/inputs.json")); ds = inp.get("digest_scheme")
        if ds not in (2, 3):          # review-v12 minor 4: say so instead of skipping in silence
            note(f"{label} run {d} predates the stale-artifact digests: its tasks/, artifacts/, packets/ and corpus/ are not checked against each other; rebuild it to check")
        else:
            for k, sub in (("tasks_sha256", "tasks"), ("artifacts_sha256", "artifacts"), ("packets_sha256", "packets")) + ((("corpus_sha256", "corpus"),) if ds == 3 else ()):
                if inp.get(k) != dir_digest(f"{d}/{sub}"):
                    stop("lineage_incomplete", {label: f"{sub}/ changed after the run was built: rebuild the run"})
            if ds == 2: note(f"{label} run {d} has digest scheme 2: corpus/ is not checked")
        if not os.path.exists(f"{d}/inputs/history.json"): note(f"{label} run {d} carries no history")
    P, N = Run(o.prev), Run(o.new)
    if o.no_templates: note("--no-templates is for the demo corpus only; a real run carries its platform declaration (review-v12 minor 7)")
    # --- stops
    for k in ("tool_version", "parse_args", "catalog_prefixes"):
        if P.inputs.get(k) != N.inputs.get(k): stop("run_inputs", {k: [P.inputs.get(k), N.inputs.get(k)]})
    if bool(P.inputs.get("no_templates")) != bool(N.inputs.get("no_templates")):   # review-v11 I4 (X13): declared once
        stop("run_inputs", {"no_templates": [P.inputs.get("no_templates"), N.inputs.get("no_templates")]})
    for k in ("overrides", "domain_profile"):
        if P.inputs.get("sha256", {}).get(k) != N.inputs.get("sha256", {}).get(k): stop("run_inputs", {k: "content differs: rebuild the previous run with the new file first"})
    for R, label in ((P, "previous"), (N, "new")):
        if R.summary is None: stop("lineage_incomplete", {label: "parse.log holds no summary line (tasks=...): the parse did not finish or the log was cut"})
    bad = {k: int(v) for k, v in re.findall(r"(failed|input_failed|unsupported_mutations)=(\d+)", N.summary) if int(v)}
    if bad: stop("parse", bad)
    # lineage artifacts must be complete: one lineage.json per parsed task (review-v9 I3: an empty artifacts/ read as
    # "no writers", every old table retired, exit 0)
    # compared task by task, not by count (review-v10 I4): every task in tasks/ has exactly one lineage.json, and
    # every lineage.json belongs to a task in tasks/
    for R, label in ((P, "previous"), (N, "new")):
        m = re.search(r"\btasks=(\d+)", R.summary)
        ids = R.lineage_ids
        lacking = sorted(set(R.ver) - set(ids)); extra = sorted(set(ids) - set(R.ver))
        twice = sorted({i for i in ids if ids.count(i) > 1})
        if not ids or lacking or extra or twice or (m and len(ids) != int(m.group(1))):
            stop("lineage_incomplete", {label: {"lineage_json": len(ids), "summary": m.group(0) if m else None,
                 "tasks_without_lineage": lacking[:10], "lineage_without_task": extra[:10], "lineage_twice": twice[:10]}})
    # form: which SQL field the parser reads, from the parser's own reader (review-v9 B1, B3). Decided before any
    # comparison, both directions; never from what the SQL or the parameter values look like.
    hist = json.load(open(f"{N.d}/inputs/history.json")) if os.path.exists(f"{N.d}/inputs/history.json") else {}
    phist = json.load(open(f"{P.d}/inputs/history.json")) if os.path.exists(f"{P.d}/inputs/history.json") else {}
    p_acc = {i for i, h in (phist.get("tasks") or {}).items() if h.get("instance_accepted")}
    # an accepted instance task that now arrives with its template is a change, not a form flip (review-v12 I1)
    upgraded = {i for i in set(P.ver) & set(N.ver) if i in p_acc and P.ver[i]["form"] == "instance" and N.ver[i]["form"] == "template"}
    flip = sorted(i for i in set(P.ver) & set(N.ver) if P.ver[i]["form"] != N.ver[i]["form"] and i not in upgraded)
    if flip:
        ex = flip[0]
        stop("form_changed", {"tasks": flip[:10], "count": len(flip), "e.g.": f"{ex}: {P.ver[ex]['form']} -> {N.ver[ex]['form']}",
             "why": "rebuild the previous run from a template-form export (task_sql + task_parameters) first, then add the batch"})
    n_acc = {i: h.get("instance_accepted") for i, h in (hist.get("tasks") or {}).items() if h.get("instance_accepted")}
    inst = V.instance_tasks(N.ver, o.no_templates or N.inputs.get("no_templates"), set(n_acc) | set(o.accept_instance))
    if inst:          # any task, not only an all-instance export (review-v10 I2)
        stop("instance_export", {"tasks": inst[:10], "count": len(inst), "why": "these tasks are read from their instance SQL, "
             "which carries run values, so they would compare changed at every batch. Export task_sql + task_parameters (D10), "
             "or build the runs with NO_TEMPLATES=1 / pass --no-templates when this platform's exports have no templates"})
    pairs = {i: (P.ver[i], N.ver[i]) for i in set(P.ver) & set(N.ver) if i not in upgraded}
    # review-v13 I6: the tool's own answer to "same SQL apart from layout and case" is its normalized_sql (regenerated
    # from the syntax tree). The merge runs before the parse and cannot read it; here both answers are at hand, and a
    # disagreement is reported, before any stop (review-v14 minor 2). Tasks whose parameters changed are left out: the
    # tool binds table-name parameters, so its SQL differs where the template does not (review-v14 minor 1)
    comparable = [i for i in pairs if P.normalized.get(i) is not None and N.normalized.get(i) is not None
                  and P.ver[i]["parameters"] == N.ver[i]["parameters"]]
    lex_only = sorted(i for i in comparable if P.ver[i]["tokens"] == N.ver[i]["tokens"] and P.normalized[i] != N.normalized[i])
    tree_only = sorted(i for i in comparable if P.ver[i]["tokens"] != N.ver[i]["tokens"] and P.normalized[i] == N.normalized[i])
    if lex_only: note(f"{len(lex_only)} task(s) read the same to the lexeme comparison but not in the tool's normalized_sql (comments?): {lex_only[:10]}")
    if tree_only: note(f"{len(tree_only)} task(s) differ to the lexeme comparison but not in the tool's normalized_sql (an equivalent rewrite?): {tree_only[:10]}")
    # draft 23 (shape 二): no export-level change checks here either; the batch's files are always taken
    # a task changed when its code changed (form, SQL, parameter definitions); a change of only the fields the packet
    # shows (name, project, schedule, description) rewrites that table's document through the packet and starts nothing
    # downstream (review-v9 I4 / D9)
    changed = {i for i in set(P.ver) | set(N.ver) if (P.ver.get(i) or {}).get("code") != (N.ver.get(i) or {}).get("code")}
    newly_partial = sorted(i for i in N.partial if i in changed or i not in P.partial)
    if newly_partial: stop("parse_partial", newly_partial)          # unchanged, already-partial tasks are carried (S1 tolerates them)
    if N.inputs.get("packet_exit") not in (None, 0): stop("packet", {"semantic packet exit": N.inputs.get("packet_exit")})
    shorts = {k.split(".")[-1] for k in P.packets}
    bare = sorted(t for t in N.writers if "." not in t and t in shorts)   # a known table written without its database
    if bare: stop("unqualified_writer", bare)                # e.g. USE db; INSERT INTO t — the tool keys it as `t`
    drop = {canon(x) for x in open(o.drop).read().split()} if o.drop else set()
    missing = sorted(t for t in P.packets if N.writers.get(t) and t not in N.packets and t not in drop)
    if missing: stop("packet_missing", {"tables": missing, "why": "the new run built no packet for an old table that still has a writer; "
                     "build it (--only), or list it in --drop if the owner leaves it out of this batch on purpose"})
    gained = {t: sorted(N.writers.get(t, set()) - w) for t, w in P.writers.items() if N.writers.get(t, set()) - w}
    if gained: stop("conflict", gained)
    known = set(P.writers) | set(N.writers) | set(P.readers) | set(N.readers) | set(P.packets) | set(N.packets)
    readers = {t: set(v) for t, v in P.readers.items()}
    for t, v in N.readers.items(): readers.setdefault(t, set()).update(v)
    for R in (P, N):
        for t, v in R.member_reads.items(): readers.setdefault(t, set()).update(i for i in v if i not in R.writers.get(t, set()))
    by_bare = {}
    for k in known: by_bare.setdefault("." + k.split(".")[-1], []).append(k)
    resolve = lambda n: n if n in known else (by_bare[n][0] if len(by_bare.get(n, [])) == 1 else None)
    hidden = {}
    for ident in sorted(changed & set(N.text)):
        outs = N.outputs.get(ident, set())
        tg = write_targets(N.text[ident])
        if tg is None: hidden[ident] = ["(the SQL does not tokenize: write targets unknown)"]; continue   # review-v10 minor 1a
        miss = sorted(t for t in (resolve(x) for x in tg - {"IDENTIFIER"}) if t and t not in outs)
        ident_out = sorted(t for t in outs if t.split(".")[-1] == "identifier")
        if "IDENTIFIER" in tg or ident_out or miss:       # name only what is unmodeled (review-v10 minor 1b)
            hidden[ident] = miss or ident_out or ["IDENTIFIER(...)"]
    if hidden: stop("unmodeled_write", {"tasks": hidden, "why": "a changed task writes a table the tool did not model as written "
                    "(IDENTIFIER(...) or a target missing from final_table_states): that table has a writer nobody sees"})
    unmodeled = {}
    for R in (P, N):
        for ident in R.text:
            names = set()
            for stmt in R.stmts.get(ident) or []:            # per statement: a CTE hides a name only in its own statement
                got = None if os.environ.get("ABLATE_NAMESCAN") else named_tables(stmt)
                if got is not None: names |= got - cte_names(stmt)   # a CTE named like a known table is not that table
            hits = {n for n in names if n in known} | {by_bare[n][0] for n in names if len(by_bare.get(n, [])) == 1}
            for t in hits:                                   # bare names (after USE db) count when they name one known table
                if ident in R.writers.get(t, set()): continue
                readers.setdefault(t, set()).add(ident)      # named in the SQL = reads it, modelled or not (conservative)
                if t not in R.modeled.get(ident, set()) and R is N and ident in changed:
                    unmodeled.setdefault(ident, set()).add(t)   # a new or changed task whose read the tool did not model
    if unmodeled: stop("unmodeled_reference", {k: sorted(v) for k, v in unmodeled.items()})
    # --- origins. A table's packet is everything its writer is shown. When the table has a packet in both runs, a task
    # or input-entry change counts only if that packet changed (owner, update_time, a DDL comment the tool does not use
    # change nothing the writer sees). A writer-set change always counts. Tables without a packet (sources) count on
    # any change of their own entry.
    def packet_moved(t): return t not in P.packets or t not in N.packets or P.packets[t] != N.packets[t]
    origins = {t for t in set(P.writers) | set(N.writers) if P.writers.get(t, set()) != N.writers.get(t, set())}
    origins |= {t for t in set(P.writers) | set(N.writers) if (P.writers.get(t, set()) | N.writers.get(t, set())) & changed}
    for k in ("schema", "ddl", "patch"):
        a, b = P.tables_by_input[k], N.tables_by_input[k]
        origins |= {t for t in set(a) | set(b) if a.get(t) != b.get(t) and packet_moved(t)}
    # --- downstream closure, keeping every predecessor (a table can have several origins upstream)
    outputs = {}
    for R in (P, N):
        for i, ts in R.outputs.items(): outputs.setdefault(i, set()).update(ts)
    preds, frontier, seen = {}, list(origins), set(origins)
    while frontier:
        t = frontier.pop()
        for i in readers.get(t, ()):
            for u in outputs.get(i, ()):
                if u == t: continue
                preds.setdefault(u, set()).add(t)
                if u not in seen: seen.add(u); frontier.append(u)
    down = set(preds)
    res, lists = {}, {"rewrite": [], "recheck": [], "retired": []}
    for t in sorted(P.packets):
        acts = []
        if t in drop: acts.append("excluded")
        elif not N.writers.get(t): acts.append("retire")
        else:
            if t in origins or N.packets.get(t) != P.packets[t]: acts.append("rewrite")
            if t in down: acts.append("recheck")
        for a in acts: lists.setdefault({"retire": "retired"}.get(a, a), []).append(t)
        res[t if o.full_names else t.split(".")[-1]] = "+".join(acts) or "fixed"
    if o.lists:
        os.makedirs(o.lists, exist_ok=True)
        for name, ts in (("new", sorted(t for t in N.packets if t not in P.packets)), *lists.items()):
            open(f"{o.lists}/tables.{name}.txt", "w").write("".join(f"{t}\n" for t in ts))
        def upstream_origins(t):
            out, stack, seen2 = set(), [t], {t}
            while stack:
                u = stack.pop()
                for p in preds.get(u, ()):
                    if p in origins: out.add(p)
                    if p not in seen2: seen2.add(p); stack.append(p)
            return sorted(out)
        json.dump({"origins": sorted(origins), "changed_tasks": sorted(changed),
                   "predecessors": {k: sorted(v) for k, v in preds.items()},
                   "recheck_origins": {t: upstream_origins(t) for t in lists["recheck"]},
                   "carried_partial": sorted(N.partial)}, open(f"{o.lists}/upstream.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(res))

main()
