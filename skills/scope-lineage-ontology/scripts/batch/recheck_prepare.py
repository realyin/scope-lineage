"""Plan v8 prototype: get the recheck tables of a new run ready for S6 「上游复核」.

usage: recheck_prepare.py RUN PREV_CLASSIFY_RUN NEW_CLASSIFY_RUN LISTS_DIR
Idempotent: a table already in $RUN/upstream/state.json with the same origins is left alone. A table carried from an
earlier batch (carried_from) or whose origins changed gets this batch's changes appended to its note and a new
prepared_at, so the reviewer reads both batches (review-v9 I6).
For each new table in tables.recheck.txt:
  - $RUN/upstream/<t>.md: every origin upstream of it (not one chain), and per origin what changed: each changed
    writing task's diff on every field the parser may read (sql, task_sql, task_parameters, others listed), writer
    set, schema / DDL / patch entries; every table on the way that has no packet in this run, with its column summaries;
  - recheck only (not also rewrite): reviews/<t>.md -> reviews/<t>.prior.md, so status says `valid`;
  - state.json: {t: {state: prepared, doc_sha256}} (S10a compares the document against it).
"""
import difflib, glob, hashlib, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from inputs_lib import LOADERS, canon
run, prev, new, lists = sys.argv[1:5]
def tasks(r):
    out = {}
    for f in glob.glob(f"{r}/tasks/**/*.json", recursive=True):
        d = json.load(open(f)); m = d["meta"] if isinstance(d.get("meta"), dict) else d
        out[m.get("task_id") or m.get("task_name") or os.path.splitext(os.path.basename(f))[0]] = m
    return out
def writers(r):
    w = {}
    for f in glob.glob(f"{r}/artifacts/**/lineage.json", recursive=True):
        L = json.load(open(f)); i = (L.get("task_meta") or {}).get("task_id") or L["task_id"]
        for t in L.get("final_table_states") or {}: w.setdefault(canon(t), set()).add(i)
    return w
def table_entries(r, key):
    inp = json.load(open(f"{r}/inputs.json")); p = inp.get(key) and os.path.join(r, inp[key])
    return LOADERS[key](p)
def diff(a, b, label):
    a = a if isinstance(a, str) else json.dumps(a, ensure_ascii=False, indent=1, sort_keys=True) if a is not None else ""
    b = b if isinstance(b, str) else json.dumps(b, ensure_ascii=False, indent=1, sort_keys=True) if b is not None else ""
    if a == b: return []
    return [f"`{label}` 的差异：", "", "```diff", *difflib.unified_diff(a.splitlines(), b.splitlines(), "上一版", "这一版", lineterm=""), "```", ""]

instance = "--instance-sql" in (json.load(open(f"{new}/inputs.json")).get("parse_args") or [])
def parsed_field(m): return "sql" if instance or not (isinstance(m.get("task_sql"), str) and m["task_sql"].strip()) else "task_sql"
up = json.load(open(f"{lists}/upstream.json"))
recheck = open(f"{lists}/tables.recheck.txt").read().split()
rewrite = set(open(f"{lists}/tables.rewrite.txt").read().split())
P, N, PW, NW = tasks(prev), tasks(new), writers(prev), writers(new)
NT = {canon(x["table"]): x for x in json.load(open(f"{new}/corpus/tables.json"))["tables"]}
entries = {k: (table_entries(prev, k), table_entries(new, k)) for k in ("schema", "ddl", "patch")}
packets = {canon(os.path.basename(p)) for p in glob.glob(f"{run}/packets/*")}
os.makedirs(f"{run}/upstream", exist_ok=True)
state_path = f"{run}/upstream/state.json"
state = json.load(open(state_path)) if os.path.exists(state_path) else {}
done = []
def note(t, origins):
    between, stack = set(), [canon(t)]                        # every table on any path from an origin to t
    while stack:
        u = stack.pop()
        for p in up["predecessors"].get(u, []):
            if p not in between: between.add(p); stack.append(p)
    L = [f"# 上游变了什么：{t}", "", f"起点 {len(origins)} 个：{', '.join(origins)}。下面逐个写变了什么；没写到的上游没有变。", ""]
    for o in origins:
        L += [f"## 起点 {o}", ""]
        for i in sorted(PW.get(o, set()) | NW.get(o, set())):
            if i in up["changed_tasks"]:
                a, b = P.get(i, {}), N.get(i, {})
                L += [f"写入任务 {i} 改了。工具解析的是 `{parsed_field(b)}`（{'--instance-sql' if instance else ('task_sql 非空' if parsed_field(b) == 'task_sql' else 'task_sql 为空')}），table 名参数取自 `task_parameters`。", ""]
                for k in ("sql", "task_sql", "task_parameters"): L += diff(a.get(k), b.get(k), k)
                for k in sorted((set(a) | set(b)) - {"sql", "task_sql", "task_parameters"}):
                    if a.get(k) != b.get(k): L.append(f"- 任务字段 `{k}`：{a.get(k)!r} → {b.get(k)!r}")
                L.append("")
        if PW.get(o, set()) != NW.get(o, set()): L += [f"- 写入任务：{sorted(PW.get(o, set()))} → {sorted(NW.get(o, set()))}", ""]
        for k, label in (("schema", "表结构"), ("ddl", "目标表 DDL"), ("patch", "metadata-patch")):
            a, b = entries[k][0].get(o, {}), entries[k][1].get(o, {})
            for c in sorted(set(a) | set(b), key=str):
                if a.get(c) != b.get(c): L.append(f"- {label} `{c}`：{json.dumps(a.get(c), ensure_ascii=False, default=str)} → {json.dumps(b.get(c), ensure_ascii=False, default=str)}")
        L.append("")
    for m in sorted(between - set(origins)) + [o for o in origins]:
        if m in packets: continue
        cols = {}                                               # this run's schema, patch comments on top, producer summaries
        for c, e in entries["schema"][1].get(m, {}).items():
            if c != "(表)" and isinstance(e, dict): cols[str(c)] = e.get("comment") or e.get("type") or ""
        for c, e in entries["patch"][1].get(m, {}).items():
            if c != "(表)" and e: cols[str(c)] = f"{e}（metadata-patch）"
        for p in (NT.get(m) or {}).get("produced_by", []):
            for f in p.get("fields", []): cols.setdefault(f["column"], f.get("summary") or f.get("comment") or "")
        L += [f"## {m}（本运行没有材料包；这一版的列说明：表结构 + metadata-patch + 产出任务摘要）", ""]
        L += [f"- `{c}`：{v}" for c, v in sorted(cols.items())] or ["- （表结构、patch、tables.json 都没有这张表的列）"]
        L.append("")
    L += ["## 要你核对的", "", f"{t} 的文档里，凡是依赖上面这些上游表的列含义、行范围、口径、关联的说法，按这一版逐条重新核对。"]
    return L

for t in recheck:
    origins = up["recheck_origins"][canon(t)]
    st = state.get(t)
    if st and not st.get("carried_from") and st.get("origins", origins) == origins: continue   # idempotent (review-v7 finding 3)
    L = note(t, origins)
    if st:                                                    # carried or new origins: keep the earlier note, append this batch
        stamp = time.strftime("%Y-%m-%d %H:%M")
        old = open(f"{run}/upstream/{t}.md").read() if os.path.exists(f"{run}/upstream/{t}.md") else ""
        L = [old.rstrip(), "", f"# 又一批（{stamp}）：在上面那一批之后，上游又变了", "",
             "上面是带过来的上一批说明，仍然有效；下面是这一批的。两批都要核对。", ""] + [("#" + x if x.startswith("#") else x) for x in L[1:]]
    open(f"{run}/upstream/{t}.md", "w").write("\n".join(L) + "\n")
    if t not in rewrite and os.path.exists(f"{run}/reviews/{t}.md"):
        os.replace(f"{run}/reviews/{t}.md", f"{run}/reviews/{t}.prior.md")
    doc = f"{run}/docs/{t}.json"
    prior = st or {}
    state[t] = {"state": "prepared", "prepared_at": time.time(), "origins": origins,
                "batches": prior.get("batches", 0) + 1, **({"carried_from_history": prior["carried_from"]} if prior.get("carried_from") else {}),
                "had_review": prior.get("had_review") or os.path.exists(f"{run}/reviews/{t}.prior.md") or os.path.exists(f"{run}/reviews/{t}.md"),
                "doc_sha256": prior.get("doc_sha256") or (hashlib.sha256(open(doc, "rb").read()).hexdigest() if os.path.exists(doc) else None),
                "also_rewrite": t in rewrite}
    done.append(t)
json.dump(state, open(state_path, "w"), indent=1, ensure_ascii=False)
print(json.dumps({"prepared": done, "already": sorted(set(recheck) - set(done))}, ensure_ascii=False))
