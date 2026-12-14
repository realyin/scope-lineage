"""What a task's version is, and the export-level checks, for merge.py, classify.py and build_run.sh alike (plan v13).

A version is what the parser reads and what the semantic packet shows, read through the tool:
  code = form (cli._task_template decides template vs instance), that SQL, the definitions of the parameters the SQL
         uses (semantics.packet_context.parameter_counts: a definition nothing in the SQL uses is shown nowhere and
         reaches no data, review-v11 minor 2), and the cadence (render.table_cards.refresh_cadence, case-folded)
  meta = the task fields the packet's task entry shows, read through scope.task_lineage.normalize_task_meta (which maps
         project_name / project_code to project), plus the descriptions of the parameters the SQL uses, plus (draft 17,
         review-v16 B1) the registered upstream / downstream task names, as sets, when the task registers any.
         The packet's expect_date is a run value and source_file a path label: neither is in the version.
  The version labels a task (duplicate / changed) and decides what is re-reviewed. Keeping a task at its previous
  version (merge --keep-previous) reuses its whole previous file, so that is judged on read_view(): everything the
  tool reads from the task document, not on the version (review-v16 B1).
"""
import hashlib, json, os, re
from scope_lineage.cli import _task_template, _task_dependencies
from scope_lineage.scope.task_lineage import normalize_task_meta
from scope_lineage.render.table_cards import refresh_cadence, refresh_from_task_meta
from scope_lineage.semantics.packet_context import parameter_counts, date_literals   # review-v21 I1: the tool's own date reader
from scope_lineage.semantics.packet_meaning import _leading_comments   # review-v20 I2: the tool's own header reader

# The history's "scheme" names the hash rules, not the draft (review-v13 I2): the rules last changed in draft 12 (only
# used parameters count); drafts 12 and 13 wrote "v12" / "v13" for the same hashes (measured on every run here: 599/599
# equal, the one difference is a run whose task was edited on purpose). Draft 11's hashes differ (unused parameters).
SCHEME = "h17"
SAME_HASH = {"h17"}
# draft 17 added the registered upstream / downstream tasks to the version, only for a task that registers any: a
# history of these schemes hashes every task WITHOUT registrations as h17 does. merge and runprep accept one only while
# no task they read registers any (current files, the batch and the stored older documents); otherwise REHASH=1.
COMPAT = {"h12", "v12", "v13"}
_SALT = os.environ.get("VERSION_HASH_TEST_SALT")      # tests only: a real change of the hash rules, for REHASH cases
if _SALT: SCHEME, SAME_HASH, COMPAT = "h17-test", {"h17-test"}, set()
# tests only (review-v14 I3): the tool changed what one of its functions returns, the label stays. Neither hook goes into the tool.
_TOOL_SALT = os.environ.get("VERSION_TOOL_TEST_SALT")
# tests only (review-v15 I3): another tool version string with no salt, for a tool change a sitecustomize shim makes in
# one function (only the tasks that function touches hash differently)
_TOOL_LABEL = os.environ.get("VERSION_TOOL_TEST_LABEL")
def tool_version():
    """The tool version a run records (inputs.json tool_version); the hash also depends on the tool's own functions."""
    # the package THIS interpreter imports, which is what the hash uses -- not whatever `scope-lineage` is first on PATH
    # (draft 15: a global older install answered for merge.py run outside build_run.sh). Same string as `scope-lineage --version`.
    import sqlglot
    from scope_lineage.cli import _package_version
    from scope_lineage.corpus_cache import _code_digest
    v = f"scope-lineage {_package_version()} (sqlglot {sqlglot.__version__}, source {_code_digest()[:12]})"
    return v + (f" +test:{_TOOL_SALT}" if _TOOL_SALT else "") + (f" +label:{_TOOL_LABEL}" if _TOOL_LABEL else "")
PACKET_TASK_FIELDS = ("task_name", "project", "schedule", "schedule_cycle", "description")

def read(path):
    if path.endswith(".sql"): return {"sql": open(path, encoding="utf-8").read()}, False
    d = json.load(open(path, encoding="utf-8"))
    if not isinstance(d, dict): raise ValueError("top level is not an object")
    return (d["meta"], True) if isinstance(d.get("meta"), dict) else (d, False)

def identity(m, path):
    name = m.get("task_name") or m.get("task_id") or os.path.splitext(os.path.basename(path))[0]
    return m.get("task_id") or name, name

def cadence(m):
    c = refresh_cadence(refresh_from_task_meta(m))
    return c.strip().casefold() if isinstance(c, str) else c

def code(m, wrapped, instance_sql=False):
    template, params, descr = _task_template(m) if wrapped else (None, {}, {})
    if template is not None and not instance_sql:
        used = parameter_counts(template)
        return ({"form": "template", "sql": template, "parameters": {k: v for k, v in params.items() if k in used},
                 "cadence": cadence(m)}, {k: v for k, v in descr.items() if k in used})
    return {"form": "instance", "sql": m.get("sql"), "parameters": None, "cadence": cadence(m)}, {}

LIST_FIELDS = ("upstream_tasks", "downstream_tasks")
def registrations(m):
    """{field: sorted names} of the registered upstream / downstream tasks, as the packet shows them (names, deduplicated);
    empty when the task registers none. Order is not a change (review-v16: 4 of 6 real differences were order only)."""
    shown = normalize_task_meta(m) or {}
    return {k: sorted(shown[k]) for k in LIST_FIELDS if shown.get(k)}

def meta(m, descriptions):
    shown = normalize_task_meta(m) or {}
    reg = registrations(m)
    return {**{k: shown.get(k) for k in PACKET_TASK_FIELDS}, "parameter_descriptions": descriptions or {},
            **({"registrations": reg} if reg else {})}

# what a keep may leave at the previous file without losing anything (review-v16 B1): expect_date is the run's date,
# which goes with the run's literals; source_file is the file's path, and a kept task keeps its file
RUN_FIELDS = ("expect_date", "source_file")
def read_view(m, wrapped, descriptions):
    """Everything the tool reads from a task document besides its SQL text and parameter values (those are compared
    by tokens and named run values): normalize_task_meta (owner and task_id included, nothing masked) without
    RUN_FIELDS, the declared dependency records cli._task_dependencies builds (every field it reads, order aside), and
    the descriptions of the parameters the SQL uses. A difference here means a keep would lose it."""
    shown = dict(normalize_task_meta(m, redact=False) or {})
    for k in RUN_FIELDS: shown.pop(k, None)
    for k in LIST_FIELDS:
        if k in shown: shown[k] = sorted(shown[k])
    deps = _task_dependencies({"meta": m} if wrapped else m, "")
    recs = {d.split("_")[0]: sorted(json.dumps({k: v for k, v in r.items() if k != "dependency_id"}, sort_keys=True, ensure_ascii=False, default=str)
                                    for r in deps.get(d) or []) for d in ("upstream_tasks", "downstream_tasks")}
    return {**shown, "dependency_records": recs, "parameter_descriptions": descriptions or {}}

def shown_changes(a, b):
    """What the tool reads besides the SQL that differs between two versions, the dependency records split by side
    (review-v18 I2: an upstream-only registration change leaves the tables as they are; the packet drops the task
    entry's lists and carries downstream registrations as lineage.downstream)."""
    ra, rb = a["read"], b["read"]
    out = sorted(k for k in set(ra) | set(rb) if k != "dependency_records" and ra.get(k) != rb.get(k))
    da, db = ra.get("dependency_records") or {}, rb.get("dependency_records") or {}
    out += [f"{s} records" for s in ("upstream", "downstream") if da.get(s) != db.get(s)]
    return out

def sha(o): return hashlib.sha256(((_SALT or "") + (_TOOL_SALT or "") + json.dumps(o, sort_keys=True, ensure_ascii=False, default=str)).encode()).hexdigest()[:16]

def version(m, wrapped, instance_sql=False):
    c, descr = code(m, wrapped, instance_sql)
    return {"code": sha(c), "meta": sha(meta(m, descr)), "form": c["form"], "parameters": c["parameters"],
            "sql": c["sql"], "cadence": c["cadence"], "tokens": tokens(c["sql"]), "shape": shape(c["sql"]),
            "read": read_view(m, wrapped, descr), "comments": comments(c["sql"]), "registers": bool(registrations(m)),
            "head": _leading_comments(c["sql"]), "dates": dates(m, c)}   # not hashed: the version hash is sha([code, meta])

def dates(m, c):
    """What the packet shows of the SQL's date literals measured from the run's expected date (review-v21 I1):
    packet_sections._task_entry keeps days_from_expect_date for an instance SQL and drops it for a template (nothing in
    a template was replaced by a run value), so None for the template form. Instance form: [(literal-count,
    days_from_expect_date)] in the tool's order, from packet_context.date_literals on the SQL and the expect_date
    normalize_task_meta gives (what the tool reads). The literal texts themselves are compared with the SQL."""
    if c["form"] == "template": return None
    exp = (normalize_task_meta(m, redact=False) or {}).get("expect_date")
    return [(d["count"], d["days_from_expect_date"]) for d in date_literals(c["sql"], exp)]

def doc_sha(entry, instance_sql=False):
    """The version hash of a stored older version ({"wrapped": bool, "doc": task meta}) under the current tool and rules
    (review-v15 I3: the history keeps older versions' documents, so they can be recomputed)."""
    v = version(entry["doc"], entry["wrapped"], instance_sql)
    return sha([v["code"], v["meta"]])

def _lexemes(sql):
    """The Spark tokenizer's reading with what an exporter may rewrite folded away (review-v12 I4, Z10): comments and
    layout are not tokens; keywords compare upper-case; names (bare or backtick-quoted) compare lower-case, since Spark
    resolves them case-insensitively, except a ${name} parameter, whose name is case-sensitive; trailing semicolons
    drop. String and number literals stay as written. None when the text does not tokenize."""
    if not isinstance(sql, str): return None
    try:
        from sqlglot.dialects.spark import Spark
        toks = Spark().tokenize(sql)
    except Exception:
        return None
    out = []
    for k, t in enumerate(toks):
        ty = t.token_type.name
        in_param = (k >= 2 and toks[k - 2].token_type.name == "PARAMETER" and toks[k - 1].token_type.name == "L_BRACE") or \
                   (k >= 1 and toks[k - 1].token_type.name == "PARAMETER")      # ${name} and bare $name (review-v13 minor 7)
        if ty.endswith("STRING") or ty == "NUMBER" or in_param: out.append((ty, t.text))   # raw, hex, national strings too
        elif ty in ("VAR", "IDENTIFIER"): out.append(("NAME", t.text.lower()))
        else: out.append((ty, t.text.upper()))
    while out and out[-1][0] == "SEMICOLON": out.pop()
    return out

def comments(sql):
    """The SQL's comments in order, each as [[gap, k], text]. gap = how many tokens come before the comment in the text
    (found by scanning the text between tokens, which holds only whitespace and comments; a hint's body is its own
    token, gap = that token's index); k = the index of the token the Spark tokenizer attaches it to (one on the same
    line as the token before it goes with that token, one that starts a line goes with the next token); text as the
    tokenizer gives it. Both halves are compared: the tool's parser hangs a comment on the expression of the token it
    is attached to (review-v18 I1: a comment moved to the next line without crossing a token hangs elsewhere), and the
    tool also rewrites the text by character position before parsing, which sees which gap a comment sits in
    (review-v19 I2: FROM-first multi-table INSERT drops the shared FROM part with its comments). Indexes are raw token
    indexes: closing semicolons are not merged (review-v19 I2: which of two closing semicolons carries a comment changes
    the statement sequence). None when the text does not tokenize or the scan does not match the tokenizer's comments
    (keep_reason then refuses)."""
    if not isinstance(sql, str): return None
    try:
        from sqlglot.dialects.spark import Spark
        toks = Spark().tokenize(sql)
    except Exception:
        return None
    scanned = []                                   # (gap, body) in text order
    for i in range(len(toks) + 1):
        if i and toks[i - 1].token_type.name == "HINT":
            t = toks[i - 1]; scanned.append((i - 1, t.text[3:-2] if t.text.startswith("/*+") and t.text.endswith("*/") else None))
        a = toks[i - 1].end + 1 if i else 0
        b = toks[i].start if i < len(toks) else len(sql)
        g, p = sql[a:b], 0
        while p < len(g):
            if g[p].isspace(): p += 1
            elif g.startswith("--", p):
                e = g.find("\n", p); e = len(g) if e < 0 else e
                scanned.append((i, g[p + 2:e])); p = e
            elif g.startswith("/*", p):                 # bracketed comments nest, as in Spark and the tokenizer
                d, e = 1, p + 2
                while d and e < len(g):
                    if g.startswith("/*", e): d, e = d + 1, e + 2
                    elif g.startswith("*/", e): d, e = d - 1, e + 2
                    else: e += 1
                if d: return None
                scanned.append((i, g[p + 2:e - 2])); p = e
            else: return None                      # something that is neither a token nor a comment
    attached = [(k, c) for k, t in enumerate(toks) for c in t.comments or []]
    if len(scanned) != len(attached): return None
    out = []
    for (g, body), (k, c) in zip(scanned, attached):
        if body is None or c not in (body, body.rstrip("\r"), body[1:] if body.startswith("+") else None): return None   # a hint out of place reads as a comment without its +
        out.append([[g, k], c])
    return out

def tokens(sql):
    """sha of the folded lexemes: equal = the same SQL to Spark, layout, comments and case aside. None: no tokenize."""
    lx = _lexemes(sql)
    return None if lx is None else sha(lx)

def shape(sql):
    """sha of the folded lexemes with every string and number literal masked: equal shapes with unequal tokens = only
    literal values changed (an instance export's run dates, review-v12 I4 Z2). None when the text does not tokenize."""
    lx = _lexemes(sql)
    return None if lx is None else sha([(ty, "?" if _literal(ty) else x) for ty, x in lx])

def _literal(ty): return ty.endswith("STRING") or ty == "NUMBER"

def _kind(ty): return "number" if ty == "NUMBER" else "string"

def literal_positions(sql_a, sql_b):
    """Every literal position of two SQL texts of the same shape: [(kind, old, new)], unchanged ones included.
    kind is 'string' or 'number' (review-v15 I1: '1' and 1 are not one pair)."""
    a, b = _lexemes(sql_a) or [], _lexemes(sql_b) or []
    return [(_kind(x[0]), x[1], y[1]) for x, y in zip(a, b) if _literal(x[0])]

def literal_changes(sql_a, sql_b):
    """The (kind, old, new) literal pairs between two SQL texts of the same shape."""
    return sorted({p for p in literal_positions(sql_a, sql_b) if p[1] != p[2]})

def literal_counts(sql_a, sql_b):
    """{(kind, old, new): places} for the changed pairs (review-v15 I1: the report shows 'task(3)')."""
    out = {}
    for p in literal_positions(sql_a, sql_b):
        if p[1] != p[2]: out[p] = out.get(p, 0) + 1
    return out

# ---- run-value lines (review-v15 I1, I2, minor 2): values are JSON, so empty strings, blanks, ' -> ' and newlines
# survive; a string literal is a JSON string, a number literal is bare; a parameter is named with its new value.
def pv(v): return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
def lit_value(kind, v): return json.dumps(v, ensure_ascii=False) if kind == "string" else v
def lit_line(kind, o, n): return f"literal {lit_value(kind, o)} -> {lit_value(kind, n)}"
# review-v16 I2 (L2): a parameter is named with its old AND new value, so two tasks that reached one new value from
# different old ones are two lines
def param_line(k, o, n): return f"parameter {k} = {pv(o)} -> {pv(n)}"

def read_lines(path):
    """The lines of an owner's list file (review-v16 minor 3): UTF-8 with or without a BOM, split at newlines only
    (U+2028 / U+0085 inside a value stay in it), ASCII blanks trimmed at both ends, empty lines and '#' lines skipped."""
    text = open(path, encoding="utf-8-sig").read()
    return [l.strip(" \t\r") for l in text.split("\n") if l.strip(" \t\r") and not l.strip(" \t\r").startswith("#")]
_NUM = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[A-Za-z]{0,2}")
def _read_value(s):
    """(kind, value, rest) from the start of s."""
    if s.startswith('"'):
        v, end = json.JSONDecoder().raw_decode(s)
        if not isinstance(v, str): raise ValueError("a string value must be a JSON string")
        return "string", v, s[end:]
    m = _NUM.match(s)
    if not m: raise ValueError('a value is a JSON string ("...") or a number')
    return "number", m.group(0), s[m.end():]

def instance_tasks(versions, no_templates, accepted=()):
    """Tasks read from their instance SQL, minus the platform declaration (no_templates, made once at the first batch)
    and minus the tasks the owner accepted by name (review-v11 I4)."""
    return [] if no_templates else sorted(i for i, v in versions.items() if v["form"] == "instance" and i not in set(accepted))

THRESHOLDS = {"same_value": 2, "param_only_tasks": 3, "same_literal": 2, "literal_only_tasks": 3, "layout_only": 2,
              "shown_fields_only": 3, "mass_change": 3}
TASK_KINDS = ("literal_run_values", "layout_only", "shown_fields_only", "mass_change")   # released by task name, per kind

def export_checks(pairs, n_prev, accept_params=(), releases=None, upgraded=(), kept=()):
    """Export-level stops shared by merge and classify (review-v10 I3 I8, review-v11 I2 I3, review-v12 I3 I4, review-v13 I3 I4).
    pairs: {identity: (old_version, new_version)} of the tasks delivered again.
    Every threshold is counted over ALL re-delivered tasks (review-v13 I3: naming 16 of 17 used to leave 1, under the
    threshold, and pass all 17). A kind that fires stops while any task it lists is not released for THAT kind:
      releases = {kind: {identity, ...}} for the kinds in TASK_KINDS (merge --accept-task KIND:ID); parameter_run_values
      is released by parameter name only (accept_params), and a release of one kind never releases another.
    Returns {kind: detail}; detail lists every task ("tasks") and the ones still unreleased ("unreleased").
      parameter_run_values  template tasks whose SQL reads the same (folded lexemes) but whose parameter definitions
                            changed, accepted parameters left out: (a) one parameter to the same value in >= 2 tasks;
                            (b) >= 3 such tasks. The detail shows every new value and its tasks (review-v13 minor 4).
      literal_run_values    instance tasks whose SQL differs only in literal values: (a) the same old->new literal in >= 2
                            tasks; (b) >= 3 such tasks. The detail counts the tasks per old->new pair and names the
                            "distinct" tasks: those with a pair no other task shares (an actual edit hidden
                            among run dates).
      layout_only           >= 2 tasks whose SQL text differs but whose folded lexemes are equal.
      shown_fields_only     >= 3 tasks changed only the fields the packet shows.
      mass_change           backstop: >= 3 tasks changed code and they are more than half of the previous run's tasks.
                            Not counted: tasks whose only change is accepted parameters (same cadence). Counted:
                            accepted instance tasks now delivered with their template (upgraded, D10).
    kept: tasks the owner keeps at the previous version (merge --keep-previous; keep_reason() is None for them): they count for
    the two run-value kinds (and release them there), and leave the other kinds, since they do not change.
    Thresholds are set, not measured on two template exports (D14, D16, X9)."""
    rel = {k: set(v) for k, v in (releases or {}).items()}
    for k in ("parameter_run_values", "literal_run_values", "layout_only"): rel.setdefault(k, set()).update(kept)
    out, acc = {}, set(accept_params)
    def put(kind, tasks, **detail):
        tasks = sorted(set(tasks)); left = [i for i in tasks if i not in rel.get(kind, set())]
        if left: out[kind] = {"tasks": tasks, "count": len(tasks), "unreleased": left, **detail}
    param_changed, only_accepted = {}, set()
    for i, (a, b) in pairs.items():
        if a["form"] != "template" or b["form"] != "template" or not a["tokens"] or a["tokens"] != b["tokens"]: continue
        allk = {k for k in set(a["parameters"]) | set(b["parameters"]) if a["parameters"].get(k) != b["parameters"].get(k)}
        if allk and allk <= acc and a["cadence"] == b["cadence"]: only_accepted.add(i)
        ks = allk - acc
        if ks: param_changed[i] = {k: b["parameters"].get(k) for k in ks}
    rv = {}
    same = {}
    for i, ks in param_changed.items():
        for k, v in ks.items(): same.setdefault((k, json.dumps(v, ensure_ascii=False, default=str)), set()).add(i)
    for (k, v), ts in same.items():
        if len(ts) >= THRESHOLDS["same_value"]: rv.setdefault(k, {"rules": set(), "tasks": set()}); rv[k]["rules"].add("same_value"); rv[k]["tasks"] |= ts
    if len(param_changed) >= THRESHOLDS["param_only_tasks"]:
        for i, ks in param_changed.items():
            for k in ks: rv.setdefault(k, {"rules": set(), "tasks": set()}); rv[k]["rules"].add("param_only_tasks"); rv[k]["tasks"].add(i)
    if rv and any(set(x["tasks"]) - rel["parameter_run_values"] for x in rv.values()):
        out["parameter_run_values"] = {k: {"rules": sorted(x["rules"]), "tasks": sorted(x["tasks"]),
                                           "values": {v: sorted(ts) for (kk, v), ts in sorted(same.items()) if kk == k}}
                                       for k, x in sorted(rv.items())}
    lit = {i: literal_changes(a["sql"], b["sql"]) for i, (a, b) in pairs.items()
           if a["form"] == "instance" and b["form"] == "instance" and a["shape"] and a["shape"] == b["shape"] and a["tokens"] != b["tokens"]}
    by_pair = {}
    for i, ps in lit.items():
        for p in ps: by_pair.setdefault(p, set()).add(i)
    hit = set().union(*[ts for ts in by_pair.values() if len(ts) >= THRESHOLDS["same_literal"]] or [set()])
    if len(lit) >= THRESHOLDS["literal_only_tasks"]: hit |= set(lit)
    if hit:
        distinct = sorted(i for i in hit if any(len(by_pair[p]) == 1 for p in lit[i]))
        put("literal_run_values", hit, pairs={lit_line(*p): {"count": len(ts), "tasks": sorted(ts)[:10]} for p, ts in sorted(by_pair.items(), key=lambda x: -len(x[1]))[:20]},
            distinct=distinct, distinct_pairs={i: [lit_line(*p) for p in lit[i] if len(by_pair[p]) == 1] for i in distinct[:10]})
    # review-v15 minor 1: layout is counted over every re-delivered task, as the other checks; a kept task is released
    # for it (keeping 2 of 3 layout-only tasks stops on the third, as naming 2 of 3 does)
    lay = [i for i, (a, b) in pairs.items() if a["sql"] != b["sql"] and a["tokens"] and a["tokens"] == b["tokens"] and a["form"] == b["form"]]
    if len(lay) >= THRESHOLDS["layout_only"]: put("layout_only", lay)
    pairs = {i: p for i, p in pairs.items() if i not in set(kept)}
    shown = [i for i, (a, b) in pairs.items() if a["code"] == b["code"] and a["meta"] != b["meta"]]
    if len(shown) >= THRESHOLDS["shown_fields_only"]: put("shown_fields_only", shown)
    code_changed = {i for i, (a, b) in pairs.items() if a["code"] != b["code"] and i not in only_accepted} | set(upgraded)
    if len(code_changed) >= THRESHOLDS["mass_change"] and len(code_changed) * 2 > n_prev: put("mass_change", code_changed, of=n_prev)
    return out

def _comments_follow(old, new, lits):
    """True when every comment is unchanged or changed only by the named run values' text (a run date in a comment
    moves with the run). Per comment, so a short value ('1') does not have to move in an unchanged comment."""
    if old is None or new is None or len(old) != len(new): return old == new
    if [g for g, _ in old] != [g for g, _ in new]: return False          # review-v17/v18/v19 I1/I2: a moved comment (gap or token) is a change
    import itertools
    by_old = {}
    for _, o, n in lits: by_old.setdefault(str(o), set()).add(str(n))
    if not by_old: return old == new
    pat = re.compile("|".join(re.escape(o) for o in sorted(by_old, key=len, reverse=True)))
    olds = sorted(by_old)
    # one pass, longest value first (a short value is not replaced inside a longer one already replaced); an old value
    # named with two new values tries each (at most 64 combinations)
    choices = list(itertools.islice(itertools.product(*[sorted(by_old[o]) for o in olds]), 64))
    def follows(x, y):
        return any(pat.sub(lambda m, c=dict(zip(olds, ch)): c[m.group(0)], x) == y for ch in choices)
    return all(x == y or follows(x, y) for (_, x), (_, y) in zip(old, new))

DATES_REASON = ("the days between its date literals and the expected date changed (packet_context.date_literals: the "
                "instance packet shows them in its rules table), review-v21 I1")
HEAD_REASON = ("its script head as the tool reads it line by line changed (packet_meaning._leading_comments: the header facts in "
               "this table's packet and in its readers' packets), review-v20 I2")
def keep_reason(a, b, run_params=(), run_literals=()):
    """None when a re-delivered task may stay at its previous version (merge --keep-previous reuses its whole previous
    file, review-v14 B1/I1). Draft 17 (review-v16 B1): everything the tool reads from the two documents must be equal,
    except (1) layout outside comments: whitespace, case, quoting (folded lexemes equal; each comment equal as
    written, in the same gap and on the same token: comments(), review-v18 I1, review-v19 I2; and the script head the
    tool reads line by line equal, run values aside: head, review-v20 I2 -- so layout of the head lines is a change),
    (2) run values the owner named: run_params {(name, old-json, new-json)}, run_literals {(kind, old, new)}, and
    (3) RUN_FIELDS (expect_date, source_file), as long as an instance SQL's date literals keep their distance from the
    expected date (dates, review-v21 I1). Otherwise the reason it may not; the task then takes the batch's file."""
    if a["cadence"] != b["cadence"]: return f"its cadence changed too ({a['cadence']} -> {b['cadence']})"
    diff = sorted(k for k in set(a["read"]) | set(b["read"]) if a["read"].get(k) != b["read"].get(k))
    if diff: return f"what the tool reads besides the SQL changed too: {diff}"
    if a["form"] != b["form"]: return "its form changed"
    if not a["tokens"] or not b["tokens"]: return "its SQL does not tokenize"
    named_lits = set(run_literals)
    if a["form"] == "template":
        if a["tokens"] != b["tokens"]: return "its template SQL changed beyond layout"
        ks = sorted(k for k in set(a["parameters"]) | set(b["parameters"]) if a["parameters"].get(k) != b["parameters"].get(k))
        # review-v16 I3 (A4): a definition that appears or disappears is not a run value
        gone = [k for k in ks if k not in a["parameters"] or k not in b["parameters"]]
        if gone: return f"parameter definitions added or removed: {gone[:3]}"
        # review-v15 I2, review-v16 I2 (L2): named with name, old and new value
        named = set(run_params)
        un = [param_line(k, a["parameters"].get(k), b["parameters"].get(k)) for k in ks
              if (k, pv(a["parameters"].get(k)), pv(b["parameters"].get(k))) not in named]
        if un: return f"parameter values not named as run values: {un[:3]}"
        if a["comments"] is None or b["comments"] is None: return "its comments could not be placed (review-v19 I2)"
        if a["comments"] != b["comments"]: return "its comments changed (the tool keeps comments; the packet shows header comments)"
        # review-v20 I2: the packet reads the script head line by line (packet_meaning._leading_comments: producer_header
        # in the readers' packets, header_facts); the instance SQL is this template rendered, so the template's lines
        if a["head"] != b["head"]: return HEAD_REASON
        return None
    if a["tokens"] != b["tokens"]:
        if not a["shape"] or a["shape"] != b["shape"]: return "its SQL changed beyond literal values"
        pos = literal_positions(a["sql"], b["sql"])
        un = [lit_line(*p) for p in sorted({p for p in pos if p[1] != p[2]}) if p not in named_lits]
        if un: return f"literal changes not named as run values: {un[:3]}"
        # review-v15 I1 (K9), review-v16 I2 (L1), minor 1: for EVERY named pair whose old value this task holds (same
        # kind), each place that held it moved to a new value named for it; a place left at the old value means the
        # value was not this task's run value everywhere (two named new values for one old value are allowed)
        for k, o, n in sorted(named_lits):
            held = [p for p in pos if p[0] == k and p[1] == o]
            if not held: continue
            ok = sum(1 for p in held if p[2] != o and (k, o, p[2]) in named_lits)
            if ok != len(held): return f"{lit_line(k, o, n)} is named, but {len(held) - ok} of the {len(held)} places that held {lit_value(k, o)} did not move to a named value"
    if a["comments"] is None or b["comments"] is None: return "its comments could not be placed (review-v19 I2)"
    if not _comments_follow(a["comments"], b["comments"], named_lits):
        return "its comments changed beyond the named run values (the tool keeps comments; the packet shows header comments)"
    if not _comments_follow([(0, x) for x in a["head"]], [(0, x) for x in b["head"]], named_lits): return HEAD_REASON
    # review-v21 I1: the expected date is a RUN_FIELD, but the instance packet measures each date literal from it; the
    # same literals at another distance (expect_date moved and a literal did not, or the other way round) is a change
    if a["dates"] != b["dates"]: return DATES_REASON
    return None

def _read_json(s):
    v, end = json.JSONDecoder().raw_decode(s)
    return v, s[end:]

def parse_run_values(items, files):
    """--run-value ITEM and --run-values FILE; an item is a line of the report's run_value_candidates:
    'parameter NAME = OLD -> NEW' (values as JSON) or 'literal OLD -> NEW' (a string as a JSON string, a number bare).
    -> (set of (name, old-json, new-json), set of (kind, old, new)); ValueError on anything else."""
    lines = list(items)
    for f in files or []: lines += read_lines(f)
    params, lits = set(), set()
    for l in lines:
        word, _, rest = l.lstrip().partition(" ")
        try:
            if word == "parameter":
                name, sep, val = rest.partition(" = ")
                if not sep or not name.strip(): raise ValueError("write 'parameter NAME = OLD -> NEW', the values as the report writes them")
                o, r = _read_json(val)
                if not r.startswith(" -> "): raise ValueError("write 'parameter NAME = OLD -> NEW' (draft 17 names the old value too)")
                n, r = _read_json(r[4:])
                if r.strip(): raise ValueError(f"text after the new value: {r!r}")
                params.add((name.strip(), pv(o), pv(n)))
            elif word == "literal":
                k1, o, r = _read_value(rest)
                if not r.startswith(" -> "): raise ValueError("write 'literal OLD -> NEW'")
                k2, n, r = _read_value(r[4:])
                if r.strip(): raise ValueError(f"text after the new value: {r!r}")
                if k1 != k2: raise ValueError("old and new are not the same kind of literal")
                lits.add((k1, o, n))
            else: raise ValueError("a line starts with 'parameter' or 'literal'")
        except ValueError as e:      # json errors are ValueErrors too
            raise ValueError(f"run value {l!r}: {e}")
    return params, lits

def run_value_candidates(pairs):
    """Every parameter value and literal pair the re-delivered tasks changed, most tasks first: what the owner looks at
    before naming run values. {line: {task: places}} with line as parse_run_values reads it (a parameter has 1 place;
    review-v15 I1: a task with fewer places than the others shows). Draft 17: a task whose SQL keeps a place of a
    listed old value unchanged is listed under that line with 0 places (review-v16 I2 L1)."""
    cand = {}
    for i, (a, b) in pairs.items():
        if a["form"] != b["form"] or a["code"] == b["code"]: continue
        if a["form"] == "template":
            for k in set(a["parameters"]) | set(b["parameters"]):
                if a["parameters"].get(k) != b["parameters"].get(k):
                    cand.setdefault(param_line(k, a["parameters"].get(k), b["parameters"].get(k)), {})[i] = 1
        elif a["shape"] and a["shape"] == b["shape"]:
            for p, c in literal_counts(a["sql"], b["sql"]).items(): cand.setdefault(lit_line(*p), {})[i] = c
    lit_lines = {l for l in cand if l.startswith("literal ")}
    for i, (a, b) in pairs.items():
        if a["form"] != "instance" or b["form"] != "instance" or not a["shape"] or a["shape"] != b["shape"] or a["tokens"] == b["tokens"]: continue
        pos = literal_positions(a["sql"], b["sql"])
        olds = {(p[0], p[1]) for p in pos if p[1] == p[2]}
        for l in lit_lines:
            if i in cand[l]: continue
            k, o, _ = _parse_lit(l)
            if (k, o) in olds: cand[l][i] = 0
    return {k: dict(sorted(v.items())) for k, v in sorted(cand.items(), key=lambda x: (-sum(1 for c in x[1].values() if c), x[0]))}

def _parse_lit(line):
    k, o, r = _read_value(line[len("literal "):]); _, n, _ = _read_value(r[4:]); return k, o, n

def parse_releases(items, files):
    """--accept-task KIND:ID and --accept-tasks FILE (lines 'KIND ID') -> {kind: {ids}}; ValueError on an unknown kind."""
    pairs = [x.split(":", 1) for x in items]
    for f in files or []:
        pairs += [l.split(None, 1) for l in read_lines(f)]
    out = {}
    for p in pairs:
        if len(p) != 2 or p[0] not in TASK_KINDS: raise ValueError(f"release {' '.join(p)!r}: write KIND ID with KIND one of {', '.join(TASK_KINDS)}")
        out.setdefault(p[0], set()).add(p[1].strip(" \t\r"))
    return out
