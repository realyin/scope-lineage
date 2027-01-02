"""The reasoning view of one answered turn (W3): how the answer's SQL reads in plain words,
part by part, where each step came from (the asker's words, a written condition, nothing),
what is still unconfirmed in the catalog, and whether the number can be used yet.

Everything is computed by code from what the turn already recorded -- the SQL shown, the
model's brief block, the asker's questions -- and the catalog loaded now; the model writes
nothing more. It is computed once, when the answer finishes, and stored with the turn: an old
turn is never replayed against a catalog that may have changed since.

A port of the research prototype (dump14 -> rows13): the rules, their wording and their
order are the prototype's, kept as close to it as the move allowed, so the locked replay
outputs still hold. Its module-level working tables are kept too, set per call under one lock.
"""

from __future__ import annotations

import collections
import datetime
import re
import threading

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

from scope_lineage.scope.scope_builder import _restore_shielded_columns, _shield_where_alias_collisions

from ..report_tables import measure_name
from .memory import parse_open_question as _parse_open_question

FORMAT = 1
_LOCK = threading.Lock()

# ------------------------------------------------------------------ the catalog tables


def table_label(document: dict) -> str | None:
    """A table's display name: ``summary.what`` up to its first colon (a 「…」 name inside
    it when there is one), cut at a bracket or comma past 24 characters."""
    w = (document.get("summary") or {}).get("what") or ""
    head = re.split(r"[：:]", w, maxsplit=1)[0].strip()
    if not head:
        return None
    m = re.search(r"「([^」]{2,20})」", head)
    label = m.group(1) if m else head
    if len(label) > 24:
        short_ = re.split(r"[（(，,]", label)[0]
        label = short_ if 2 <= len(short_) <= 24 else label[:22] + "…"
    return label


class Catalog:
    """What the rules read of the catalog: names, bindings, code sets, grains, table labels,
    open questions by column."""

    def __init__(self, document: dict, semantics: dict | None) -> None:
        o = document
        self.ATTR = {}
        for c in o.get("concepts") or []:
            for a in c.get("attributes") or []:
                self.ATTR[a["id"]] = a
        self.NAME = {k: v.get("name") for k, v in self.ATTR.items()}
        for k in ("identifiers", "metrics"):
            for x in o.get(k) or []:
                self.NAME[x["id"]] = x.get("name")
        for c in o.get("concepts") or []:
            self.NAME[c["id"]] = c.get("name")
        self.CODES = {c["id"]: {v["value"]: v.get("meaning") for v in c.get("values") or []}
                      for c in o.get("code_sets") or []}
        # values that are names: they say themselves, so no meaning is missing
        self.LABELS = {(c["id"], v["value"]) for c in o.get("code_sets") or []
                       for v in c.get("values") or [] if v.get("kind") == "label"}
        self.BIND = {}
        self.BIND_ANY = {}
        self.GRAIN = {}
        for t in o.get("representations") or []:
            tn = t["table"].lower()
            self.GRAIN[tn] = (t.get("grain") or {}).get("source")
            for b in t.get("bindings") or []:
                self.BIND[(tn, b["column"].lower())] = b.get("ref")
                self.BIND_ANY[(tn, b["column"].lower())] = b.get("ref") or b.get("to")
        reports = {r["table"].lower(): r for r in o.get("reports") or []}
        for tn, report in reports.items():  # no grain: its rows are not instances of one thing
            for m in report["measures"]:
                name = measure_name(m, self.NAME.get(m.get("metric")))
                if name and (tn, m["column"].lower()) not in self.BIND:
                    ref = f"report:{tn}.{m['column'].lower()}"
                    self.NAME[ref] = name
                    self.BIND[(tn, m["column"].lower())] = self.BIND_ANY[(tn, m["column"].lower())] = ref
            for d in (d for view in report["views"] for d in view["dimensions"]):
                ref = d.get("ref") or d.get("concept")
                if ref:
                    self.BIND.setdefault((tn, d["column"].lower()), ref)
                    self.BIND_ANY.setdefault((tn, d["column"].lower()), ref)
        self.ALLC = sorted({n.lower() for c in o.get("concepts") or []
                            for n in [c.get("name") or ""] + list(c.get("synonyms") or []) if len(n) >= 2},
                           key=len, reverse=True)
        cname = {c["id"]: [c.get("name") or ""] + list(c.get("synonyms") or []) for c in o.get("concepts") or []}
        self.tlabels = {t["table"].lower(): [n.lower() for n in cname.get(t.get("concept"), []) if len(n) >= 2]
                        for t in o.get("representations") or []}
        self.TL = {}
        self.QS = collections.defaultdict(list)
        self.DOCS = {}
        for d in (semantics or {}).values():
            if not isinstance(d, dict) or not d.get("table"):
                continue
            tn = d["table"].lower()
            self.DOCS[tn] = d
            self.TL[tn] = table_label(d) or (reports.get(tn) or {}).get("name") or d["table"].split(".")[-1] + "（目录未起中文名）"
            for q in (d.get("summary") or {}).get("questions") or []:
                if q.get("status", "open") == "open":
                    for a in q.get("about") or []:
                        if a.startswith("column:"):
                            self.QS[(tn, a[7:].lower())].append(q)
        for t in o.get("representations") or []:  # a table with no semantics document
            tn = t["table"].lower()
            self.TL.setdefault(tn, (reports.get(tn) or {}).get("name") or t["table"].split(".")[-1] + "（目录未起中文名）")
        for tn, report in reports.items():
            self.TL.setdefault(tn, report.get("name") or tn.split(".")[-1] + "（目录未起中文名）")
        count = collections.Counter(self.TL.values())
        for k in self.TL:
            if count[self.TL[k]] > 1:
                self.TL[k] += " · " + k.split(".")[-1]
        self.CATNAMES = set(self.NAME.values()) | set(self.TL.values())


# the catalog in use for this call (set under _LOCK)
C: Catalog = None  # type: ignore[assignment]


def colname(tb, col):
    r = C.BIND.get((tb.lower(), col.lower()))
    return C.NAME.get(r) if r else None


PLACE = re.compile(r"待确认|占位|TODO|<[^>]+>|\?\?")

# ------------------------------------------------------------------ pieces (dump14)


def _computes(sel):
    if not isinstance(sel, exp.Select):
        return False
    if sel.args.get("group"):
        return True
    return any(not f.find_ancestor(exp.Window) and f.find_ancestor(exp.Select) is sel for f in sel.find_all(exp.AggFunc))


def pieces_for(sql: str, block: dict, question: str | None, today: str | None) -> list[dict] | None:  # noqa: C901 -- ported as is from the prototype; kept so the parity check holds
    """Each piece of the SQL -- SELECT items, WHERE/HAVING/JOIN ON conjuncts, GROUP BY, ORDER BY,
    LIMIT, OFFSET, DISTINCT -- with its columns resolved to base table.column, and the brief's
    rows that name the same columns (strong / weak / none). None when the SQL does not parse."""
    blk = block if isinstance(block, dict) else {}
    conds = blk.get("conditions") or []
    stmts = [s.get("expr") or "" for s in blk.get("statements") or [] if isinstance(s, dict)]
    try:
        tree = sqlglot.parse_one(sql, read="spark")
    except Exception:  # noqa: BLE001 -- unparsable SQL: no view
        return None
    if tree is None:
        return None
    aliases = {}
    for tb in tree.find_all(exp.Table):
        nm = ".".join(p for p in [tb.db, tb.name] if p).lower()
        if tb.alias:
            aliases.setdefault(nm, set()).add(tb.alias.lower())
    # sqlglot expands a WHERE column into a same-named SELECT alias (``SELECT MAX(dt) AS dt ...
    # WHERE dt <= X`` became ``MAX(dt) <= X``); Spark reads WHERE before the projection, so the
    # core package's shield keeps the source column (QUALIFY-002)
    shielded = _shield_where_alias_collisions(tree)
    try:
        tree = qualify(tree, dialect="spark", validate_qualify_columns=False, identify=False)
    except Exception:  # noqa: BLE001 -- the prototype goes on unqualified
        pass
    _restore_shielded_columns(tree, shielded, qualify_sole_source=True)
    base = {}

    def resolve(scope, tname, cname, depth=0):
        src = scope.sources.get(tname)
        if src is None or depth > 8:
            return set()
        if isinstance(src, exp.Table):
            return {(".".join(p for p in [src.db, src.name] if p).lower(), cname.lower())}
        out = set()
        for proj in src.expression.selects if hasattr(src.expression, "selects") else []:
            if proj.alias_or_name.lower() == cname.lower():
                for c in proj.find_all(exp.Column):
                    out |= resolve(src, (c.table or "").lower() or next(iter(src.sources), ""), c.name, depth + 1)
        return out

    DEFN = {}

    def defn(scope, tname, cname, depth=0):
        src = scope.sources.get(tname)
        if src is None or depth > 8 or isinstance(src, exp.Table):
            return None
        for proj in src.expression.selects if hasattr(src.expression, "selects") else []:
            if proj.alias_or_name.lower() == cname.lower():
                inner = proj.unalias() if isinstance(proj, exp.Alias) else proj
                if isinstance(inner, exp.Column):
                    return defn(src, (inner.table or "").lower() or next(iter(src.sources), ""), inner.name, depth + 1)
                return inner.sql(dialect="spark")
        return None

    try:
        scopes = list(traverse_scope(tree))
    except Exception:  # noqa: BLE001
        return None
    for sc in scopes:
        for c in sc.columns:
            base[id(c)] = resolve(sc, (c.table or "").lower(), c.name)
            DEFN[id(c)] = defn(sc, (c.table or "").lower(), c.name)
    alias = {}
    for tb in tree.find_all(exp.Table):
        name = ".".join(p for p in [tb.db, tb.name] if p).lower()
        alias[(tb.alias_or_name or tb.name).lower()] = name
    tables = set(alias.values())
    pieces = []
    for s in tree.find_all(exp.Select):
        for e in s.expressions:
            if list(e.find_all(exp.Column)) or e.find(exp.AggFunc):
                pieces.append(("SELECT", e))
        w = s.args.get("where")
        if w:
            c = w.this
            pieces += [("WHERE", x) for x in (c.flatten() if isinstance(c, exp.And) else [c])]
        h = s.args.get("having")
        if h:
            c = h.this
            pieces += [("HAVING", x) for x in (c.flatten() if isinstance(c, exp.And) else [c])]
        o_ = s.args.get("order")
        if o_:
            pieces += [("ORDER BY", x) for x in o_.expressions]
        if s.args.get("distinct") and not s.args["distinct"].args.get("on"):
            pieces.append(("DISTINCT", s.args["distinct"]))
        l_ = s.args.get("limit")
        if l_:
            pieces.append(("LIMIT", l_))
        of_ = s.args.get("offset")
        if of_:
            pieces.append(("OFFSET", of_))
        g = s.args.get("group")
        if g:
            pieces += [("GROUP BY", x) for x in g.expressions]
        for j in s.args.get("joins") or []:
            on = j.args.get("on")
            if on:
                pieces += [("JOIN", x) for x in (on.flatten() if isinstance(on, exp.And) else [on])]
    records = []
    word = lambda nm: r"(?<![\w])" + re.escape(nm) + r"(?![\w])"  # noqa: E731
    for kind, p in pieces:
        cols = [c for c in p.find_all(exp.Column) if c.name]
        if not cols and kind not in ("LIMIT", "OFFSET", "DISTINCT") and not p.find(exp.AggFunc) \
                and not isinstance(p, exp.Ordered):
            continue
        names = {c.name.lower() for c in cols}
        rows = [x for x in conds + blk.get("joins", []) + stmts if any(re.search(word(nm), x.lower()) for nm in names)]
        strong = []
        pick = rows
        if kind in ("WHERE", "JOIN", "HAVING"):
            btabs = set()
            for c in cols:
                btabs |= {b[0] for b in (base.get(id(c)) or set())}
            cnt = {}
            for tb in tables:
                for nm_ in C.tlabels.get(tb, []):
                    cnt[nm_] = cnt.get(nm_, 0) + 1

            def labels(tb, with_alias=True):
                out = {("n", tb), ("n", tb.split(".")[-1])} | {("c", nm_) for nm_ in C.tlabels.get(tb, []) if cnt.get(nm_) == 1}
                if with_alias:
                    out |= {("a", al) for al in aliases.get(tb, ())}
                return out

            def has(lab, x):
                kindl, v = lab
                if kindl == "c":
                    for longer in C.ALLC:
                        if len(longer) > len(v) and v in longer:
                            x = x.replace(longer, " " * len(longer))
                    return v in x
                if kindl == "n":
                    return re.search(r"(?<![\w.])" + re.escape(v) + r"(?![\w])", x) is not None
                return re.search(r"(?<![\w.:])" + re.escape(v) + r"\.(?=[a-z_])", x) is not None or \
                    re.search(r"表\s?" + re.escape(v) + r"(?![\w])", x) is not None

            shorts = set().union(*[labels(tb) for tb in btabs]) if btabs else set()
            others = set().union(*[labels(tb, False) for tb in tables if tb not in btabs]) if len(tables) > 1 else set()
            others -= set().union(*[labels(tb, False) for tb in btabs]) if btabs else set()
            rows = [x for x in rows if not (any(has(o, x.lower()) for o in others) and not any(has(sh, x.lower()) for sh in shorts))]
            if list(p.find_all(exp.Is)):
                rows = [x for x in rows if "null" in x.lower()]
            is_join = kind == "JOIN" or (isinstance(p, exp.EQ) and all(isinstance(e, exp.Column) for e in (p.left, p.right)))
            if is_join:
                rows = [x for x in rows if all(re.search(word(c.name.lower()), x.lower()) for c in cols)]
            lits = {l.this.lower() for l in p.find_all(exp.Literal) if len(l.this) >= 2}
            lit_tabs = set()
            for k2, p2 in pieces:
                if k2 in ("WHERE", "JOIN") and lits & {l.this.lower() for l in p2.find_all(exp.Literal)}:
                    for c2 in p2.find_all(exp.Column):
                        lit_tabs |= {bb[0] for bb in (base.get(id(c2)) or set())}
            lit_ok = len(lit_tabs) <= 1
            mine = {al for tb in btabs for al in aliases.get(tb, ())}
            colnames_all = {c.name.lower() for _, p2 in pieces for c in p2.find_all(exp.Column)}

            def unplaced(x):
                for tb in tables:
                    x = x.replace(tb, " ").replace(tb.split(".")[-1], " ")
                q = set(re.findall(r"表\s?([a-z][a-z0-9_]{0,3})(?![\w])", x)) | \
                    set(re.findall(r"(?<![\w.:])([a-z][a-z0-9_]{0,3})\.(?=[a-z_])", x))
                q = {q2 for q2 in q if not re.fullmatch(r"[qr]\d+", q2)} - \
                    (set(re.findall(r"表\s?([a-z][a-z0-9_]{0,3})(?![\w])", x)) & colnames_all)
                return any(q2 not in mine for q2 in q)

            strong = [x for x in rows if any(has(sh, x.lower()) for sh in shorts) and not unplaced(x.lower())]
            bylit = [x for x in rows if lit_ok and lits and all(l in x.lower() for l in lits) and not unplaced(x.lower())]
            if bylit:
                strong = bylit
            elif strong and len(rows) > len(strong):
                strong = []
            if is_join:
                strong = []
            pick = strong if strong else rows
        bare = kind in ("SELECT", "GROUP BY") and isinstance(p.unalias() if hasattr(p, "unalias") else p, exp.Column)
        sub = p.find_ancestor(exp.Subquery)
        internal = bool(sub and not isinstance(sub.parent, (exp.From, exp.Join, exp.CTE, exp.Union)) and sub.parent is not None)
        _s = p if isinstance(p, exp.Select) else p.find_ancestor(exp.Select)
        if _s is not None and isinstance(_s.parent, (exp.Exists, exp.In)):
            internal = True
        if _s is not None and isinstance(_s.parent, exp.Subquery) and isinstance(_s.parent.parent, (exp.Exists, exp.In)):
            internal = True
        if kind in ("WHERE", "JOIN", "HAVING"):
            strength = "strong" if strong else ("weak" if pick else "none")
            src_rows = pick
        else:
            src_rows = [x for x in conds + stmts if any(re.search(word(nm), x.lower()) for nm in names)]
            strength = "weak" if src_rows else "none"
        sel = p if isinstance(p, exp.Select) else p.find_ancestor(exp.Select)
        cte = sel.find_ancestor(exp.CTE) if sel is not None else None
        branch = None
        node = sel
        while node is not None and node.parent is not None:
            if isinstance(node.parent, exp.Union):
                top = node.parent
                while isinstance(top.parent, exp.Union):
                    top = top.parent

                def _leaves(u):
                    out = []
                    for side_ in (u.this, u.expression):
                        if isinstance(side_, exp.Union):
                            out += _leaves(side_)
                        elif isinstance(side_, exp.Subquery) and isinstance(side_.this, exp.Union):
                            out += _leaves(side_.this)
                        else:
                            out.append(side_.this if isinstance(side_, exp.Subquery) else side_)
                    return out

                leaves = _leaves(top)
                branch = next((i + 1 for i, x in enumerate(leaves) if x is sel), None)
                break
            if isinstance(node.parent, (exp.CTE,)):
                break
            node = node.parent
        subk = None
        node = p
        while node is not None:
            if isinstance(node, exp.Subquery) and isinstance(node.parent, (exp.From, exp.Join)) and _computes(node.this):
                subk = (node.alias or "sub").lower()
                break
            if isinstance(node, exp.CTE):
                break
            node = node.parent
        records.append({
            "cte": (cte.alias if cte is not None else None), "branch": branch, "sub": subk,
            "kind": kind, "sql": p.sql(dialect="spark"),
            "alias": p.alias_or_name if kind == "SELECT" else None, "bare": bare, "internal": internal,
            "cols": [[c.name.lower(), sorted(base.get(id(c)) or []), DEFN.get(id(c)), (c.table or "").lower()] for c in cols],
            "statements": blk.get("statements") or [], "conds_all": conds, "params": blk.get("params") or [],
            "pending": blk.get("pending") or [], "open_question": blk.get("open_question"), "check": blk.get("check"),
            "question": question, "today": today, "strength": strength, "rows": src_rows})
    return records


# ------------------------------------------------------------------ sentences (rows.py)


def lit0(v, attr=None):
    s = v.strip("'")
    if PLACE.search(s):
        return None
    m = re.fullmatch(r"(\d{4})-?(\d{2})-?(\d{2})", s)
    if m:
        return f"{int(m[1])} 年 {int(m[2])} 月 {int(m[3])} 日"
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return s
    if attr and C.ATTR.get(attr, {}).get("code_set"):
        mean = C.CODES.get(C.ATTR[attr]["code_set"], {}).get(s)
        if mean:
            return f"「{mean}」（{s}）"
    return f"「{s}」"


class Ctx:
    def __init__(s, x, tabs):
        s.x = x
        s.tabs = tabs
        s.cols = {}

    def ref(self, c):
        q = (c.table or "").lower()
        for e in self.x["cols"]:
            if e[0] == c.name.lower() and (not q or e[3] == q):
                return e
        for e in self.x["cols"]:
            if e[0] == c.name.lower():
                return e
        return None

    def _name0(s, c, depth=0):
        e = s.ref(c)
        if e and e[2] is None and e[1]:
            ns = {colname(t, bc) for t, bc in e[1]} - {None}
            if len(ns) == 1:
                return ns.pop(), True
        if e and e[2]:
            tb = {t for t, _ in e[1]}
            sfx = f'（{C.TL.get(next(iter(tb)), "")}）' if len(s.tabs) > 1 and len(tb) == 1 else ""
            return (short(e[2], s, depth + 1) if depth < 2 else c.name) + sfx, True
        ns = {colname(t, c.name) for t in s.tabs} - {None}
        if len(ns) == 1:
            return ns.pop(), True
        return c.name, False

    def name(self, c, depth=0):
        n, ok = self._name0(c, depth)
        if depth > 0:
            for lab in sorted(set(C.TL.values()), key=len, reverse=True):
                n = n.replace("（" + lab + "）", "")
        return n, ok

    def inner(s, c):
        ns = {colname(t, c.name) for t in s.tabs} - {None}
        return ns.pop() if len(ns) == 1 else c.name

    def attr(s, c):
        e = s.ref(c)
        if e and e[1] and e[2] is None:
            for t, bc in e[1]:
                r = C.BIND.get((t, bc))
                if r:
                    return r
        return None


def unwrap(p):
    while isinstance(p, (exp.Round, exp.Coalesce, exp.Nullif, exp.Paren, exp.Alias, exp.Cast)):
        p = p.this
    return p


def short(sql, ctx, depth=0):
    p = unwrap(sqlglot.parse_one(sql, dialect="spark"))

    def n(e):
        e = unwrap(e)
        if isinstance(e, exp.Column):
            if depth <= 1:
                r = ctx.ref(e)
                if r and r[2]:
                    return ctx.name(e, depth + 1)[0]
            return ctx.inner(e)
        return short(e.sql(dialect="spark"), ctx, depth + 1)

    if isinstance(p, exp.Sum):
        inner = n(p.this)
        return inner if inner.endswith("合计") else f"{inner}合计"
    if isinstance(p, exp.Count):
        if isinstance(p.this, exp.Star):
            return "行数"
        if isinstance(p.this, exp.Distinct):
            return "不重复的" + "、".join(n(e) for e in p.this.expressions) + "个数"
        return f"{n(p.this)}个数"
    if isinstance(p, exp.Max):
        return f"{n(p.this)}最大值"
    if isinstance(p, exp.Min):
        return f"{n(p.this)}最小值"
    if isinstance(p, exp.Avg):
        return f"{n(p.this)}平均值"
    if isinstance(p, exp.Sub):
        return f"{n(p.this)}减{n(p.expression)}"
    if isinstance(p, exp.Add):
        return f"{n(p.this)}加{n(p.expression)}"
    if isinstance(p, exp.Div) and isinstance(p.expression, exp.Literal) and not p.expression.is_string \
            and p.expression.this.replace(".0", "") in ("10000", "100000000"):
        return f'{n(p.this)}（换算成{"万" if p.expression.this.replace(".0", "") == "10000" else "亿"}）'
    if isinstance(p, exp.Div):
        return f"{n(p.this)}占{n(p.expression)}的比例"
    if isinstance(p, exp.Window):
        return "排序号"
    if isinstance(p, exp.Case):
        return "分情况算出的值"
    if isinstance(p, exp.Column):
        return ctx.inner(p)
    return "算出的值"


def is_cjk(s):
    return bool(re.search(r"[一-鿿]", s or ""))


OPS = {exp.EQ: ("等于", "等于"), exp.NEQ: ("不等于", "不等于"), exp.GT: ("晚于", "大于"),
       exp.GTE: ("不早于", "不小于"), exp.LT: ("早于", "小于"), exp.LTE: ("不晚于", "不大于")}


def isdate(attr, litv):
    t = (C.ATTR.get(attr) or {}).get("type", "")
    return "date" in t or "time" in t or bool(re.fullmatch(r"'\d{4}-?\d{2}-?\d{2}'", litv))


def sentence0(x, ctx):
    p = sqlglot.parse_one(x["sql"], dialect="spark")
    alias = x.get("alias")
    p = p.unalias() if isinstance(p, exp.Alias) else p
    k = x["kind"]
    if k == "JOIN" and isinstance(p, exp.EQ) and all(isinstance(e, exp.Column) for e in (p.this, p.expression)):
        return "join", f"用「{ctx.name(p.this)[0]}」把两边的数据对上"
    if isinstance(p, exp.Column):
        return ("list" if k == "SELECT" else "group"), ctx.name(p)[0]
    if type(p) in OPS and isinstance(p.this, exp.Column) and isinstance(p.expression, exp.Literal):
        e = ctx.ref(p.this)
        if e and e[2] and "ROW_NUMBER" in e[2].upper():
            w = sqlglot.parse_one(e[2], dialect="spark")
            ps = [ctx.name(c)[0] for c in w.args.get("partition_by") or [] if isinstance(c, exp.Column)]
            ob = [ctx.name(c)[0] for c in (w.args.get("order").expressions if w.args.get("order") else [])
                  for c in [c.find(exp.Column)] if c]
            return "dedup", f'每个「{"、".join(ps)}」只留一条（按「{"、".join(ob)}」排第一的）'
        a = ctx.attr(p.this)
        v = lit0(p.expression.sql(), a)
        n = ctx.name(p.this)[0]
        if v is None:
            return "placeholder", f"「{n}」的取值还没定（查询里是占位）"
        op = OPS[type(p)][0 if isdate(a, p.expression.sql()) else 1]
        note = ""
        if type(p) in (exp.EQ, exp.NEQ) and a and not isdate(a, p.expression.sql()) \
                and not re.fullmatch(r"'?-?\d+'?", p.expression.sql()) \
                and not (C.ATTR.get(a, {}).get("code_set") and p.expression.sql().strip("'") in C.CODES.get(C.ATTR[a]["code_set"], {})) \
                and a.startswith("attr:"):
            note = "（这个值的含义目录没登记）"
        return "compare", f'只算「{n}」{op}{v if v.startswith("「") else " " + v + " "}的{note}'
    if type(p) in OPS and isinstance(p.this, exp.Column) and isinstance(p.expression, exp.Subquery) and p.expression.find(exp.Max):
        lim = [l for l in p.expression.find_all(exp.Literal)]
        d = lit0(lim[0].sql()) if lim else None
        return "latest", f"用截至 {d} 最新的一份数据" if d else "用最新的一份数据"
    if isinstance(p, exp.Between):
        return "between", f'只算「{ctx.name(p.this)[0]}」在 {lit0(p.args["low"].sql())} 到 {lit0(p.args["high"].sql())} 之间的'
    if isinstance(p, exp.EQ) and isinstance(p.this, exp.Substring) and isinstance(p.expression, exp.Literal):
        return "prefix", f"只算「{ctx.name(p.this.this)[0]}」以 {lit0(p.expression.sql())} 开头的"
    if isinstance(p, exp.In) and isinstance(p.this, exp.Column):
        a = ctx.attr(p.this)
        return "in", f'只算「{ctx.name(p.this)[0]}」是 {"、".join(lit0(e.sql(), a) or "占位" for e in p.expressions[:6])} 之一的'
    if isinstance(p, exp.Not) and isinstance(p.this, exp.In):
        a = ctx.attr(p.this.this)
        return "in", f'排除「{ctx.name(p.this.this)[0]}」是 {"、".join(lit0(e.sql(), a) or "占位" for e in p.this.expressions[:6])} 的'
    if isinstance(p, exp.Is) or (isinstance(p, exp.Not) and isinstance(p.this, exp.Is)):
        c = p.find(exp.Column)
        return "null", f'只算「{ctx.name(c)[0]}」{"有值" if isinstance(p, exp.Not) else "为空"}的'
    if isinstance(p, exp.Like):
        return "like", f"只算「{ctx.name(p.find(exp.Column))[0]}」符合 {p.expression.sql()} 的"
    if isinstance(unwrap(p), exp.Window):
        return "rownum", None
    if isinstance(unwrap(p), exp.Case):
        return "other", None
    if isinstance(unwrap(p), exp.Column) and p.find(exp.Coalesce):
        fill = p.find(exp.Coalesce).expressions
        v = fill[0].this if fill and isinstance(fill[0], exp.Literal) else "0"
        return "calc", f"「{ctx.name(unwrap(p))[0]}」，" + ("空值当 0" if v in ("0", "0.0") else f"空值记作「{v}」")
    s = short(p.sql(dialect="spark"), ctx)
    res = f"（结果列「{alias}」）" if alias and is_cjk(alias) else ""
    zero = "，空值当 0" if p.find(exp.Coalesce) else ""
    nz = "，分母为 0 时为空" if p.find(exp.Nullif) else ""
    if isinstance(unwrap(p), (exp.Sum, exp.Count, exp.Max, exp.Min, exp.Avg, exp.Sub, exp.Add, exp.Div, exp.Case)):
        return "calc", f"算「{s}」{res}{zero}{nz}"
    return "other", None


def norm(s):
    return re.sub(r"\s+", "", re.sub(r"(?<![\w])[a-z_][\w]*\.(?=[a-z_])", "", s.lower()))


SUBST_ID = re.compile(r"(attr|concept|id|metric):[\w.]+")


def subst(text, pieces, tabs):
    """The model's text with physical names read as catalog names (A: only deterministic swaps)."""
    cmap = collections.defaultdict(set)
    amap = {}
    for x in pieces:
        for c in x["cols"]:
            for t, bc in c[1]:
                n = colname(t, bc)
                if n:
                    cmap[bc].add(n)
                if c[3]:
                    amap[(c[3], bc)] = n
    for (t, bc), ref in C.BIND.items():
        if t in tabs and C.NAME.get(ref):
            cmap[bc].add(C.NAME[ref])
    used = {bc for x in pieces for c in x["cols"] for t, bc in c[1]}

    def col(m):
        a, cn = m.group(1), m.group(2).lower()
        if a and (a[:-1].lower(), cn) in amap and amap[(a[:-1].lower(), cn)]:
            return amap[(a[:-1].lower(), cn)]
        ns = cmap.get(cn)
        if ns and len(ns) == 1 and (a or "_" in cn or cn in used):
            return next(iter(ns))
        return m.group(0)

    parts = re.split(r"(「[^」]*」)", text)
    s = "".join(p if p.startswith("「") else re.sub(r"(?<![\w.`])([a-z]\w{0,3}\.)?([a-z][a-z0-9_]*)(?![\w])", col, p) for p in parts)
    for t in tabs:
        s = s.replace(t, C.TL.get(t, t)).replace(t.split(".")[-1], C.TL.get(t, t))
    s = SUBST_ID.sub(lambda m: C.NAME.get(m.group(0)) or m.group(0), s)
    s = re.sub(r"cons:[\w.]+", "目录约束", s)
    s = re.sub(r"(?<![\w])r\d+(?![\w])", "表规则", s)
    s = re.sub(r"(?<![\w])q\d+(?![\w])", "待确认问题", s)
    s = re.sub(r"([一-鿿（）()\w]+)（\1）", r"\1", s)
    s = re.sub(r"([一-鿿（）()\w]+)(\s*[,，、]\s*\1)+(?![\w一-鿿])", r"\1", s)
    return s


# ------------------------------------------------------------------ rows (rows13.py)

CN = "一二三四五六七八九十"


def cnum(n):
    return {10: "十", 11: "十一", 12: "十二"}.get(n, CN[n - 1] if 1 <= n <= 9 else str(n))


def attr_kind(a):
    if not a:
        return None
    if a.startswith("id:"):
        return "identifier"
    return (C.ATTR.get(a) or {}).get("category")


def val(v, a):
    """One rendering of a compared value: (text, whether to add 「含义没登记」)."""
    s = v.strip("'")
    if v in ("''", '""'):
        return "空字符串", False
    if PLACE.search(s):
        return None, False
    m = re.fullmatch(r"(\d{4})-?(\d{2})-?(\d{2})", s)
    if m and attr_kind(a) in (None, "time"):
        return f"{int(m[1])} 年 {int(m[2])} 月 {int(m[3])} 日", False
    cs = (C.ATTR.get(a) or {}).get("code_set")
    if cs:
        mean = C.CODES.get(cs, {}).get(s)
        if mean:
            return f"「{mean}」（{s}）", False
        return f"「{s}」", (cs, s) not in C.LABELS
    if attr_kind(a) == "state":
        return f"「{s}」", True
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return s, False
    return f"「{s}」", False


NOTE = "（这个值的含义目录没登记）"
GROUP_NOTE = "\u0001"  # a group key's note rides on its name and is written after 「按…分组」
# per-call working tables (set under _LOCK)
PARTNO: dict = {}
AMAP: dict = {}
VIS: list = []
BLOCKCANON: set = set()
BCB: dict = {}
SELFJ: set = set()


def side(ctx, c):
    key = (ctx.x.get("cte") or "").lower()
    if ctx.x.get("sub") and (key + "/" + ctx.x["sub"]) in PARTNO:
        key = key + "/" + ctx.x["sub"]
    q = (c.table or "").lower()
    cte = AMAP.get((key, q))
    if cte and cte in PARTNO:
        return f"第 {PARTNO[cte]} 部分的结果"
    e = ctx.ref(c)
    if e and e[2]:
        return "前面算出的结果"
    tb = {t for t, _ in (e[1] if e else [])}
    return "、".join(C.TL.get(t, t) for t in sorted(tb)) or "前面算出的结果"


def _lit(e):
    return isinstance(e, exp.Literal) or (isinstance(e, exp.Neg) and isinstance(e.this, exp.Literal))


UNIT = {10000: "万", 100000000: "亿"}


def unit_of(e):
    if isinstance(e, exp.Literal) and not e.is_string:
        try:
            v = float(e.this)
        except Exception:  # noqa: BLE001
            return None
        return UNIT.get(int(v)) if v == int(v) else None
    return None


def _colish(e):
    while isinstance(e, (exp.Paren, exp.Cast)):
        e = e.this
    if isinstance(e, exp.Coalesce):
        return isinstance(e.this, exp.Column) and all(_lit(z) for z in e.expressions)
    return isinstance(e, exp.Column)


def guarded(e):
    """CASE WHEN b IS NULL OR b = 0 THEN NULL ELSE a / b END -> the division, else None."""
    if not isinstance(e, exp.Case) or len(e.args.get("ifs") or []) != 1:
        return None
    w = e.args["ifs"][0]
    cond = w.this
    then = w.args.get("true")
    els = e.args.get("default")
    if not isinstance(then, exp.Null) or els is None:
        return None
    parts = cond.flatten() if isinstance(cond, exp.Or) else [cond]
    tgt = set()
    for c in parts:
        c = c.this if isinstance(c, exp.Paren) else c
        if isinstance(c, exp.Is) and isinstance(c.this, exp.Column):
            tgt.add(c.this.sql())
        elif isinstance(c, exp.EQ) and isinstance(c.this, exp.Column) and isinstance(c.expression, exp.Literal) \
                and c.expression.this in ("0", "0.0"):
            tgt.add(c.this.sql())
        else:
            return None
    d = els
    while isinstance(d, (exp.Round, exp.Paren, exp.Cast)):
        d = d.this
    if isinstance(d, exp.Div) and unwrap(d.expression).sql() in tgt and len(tgt) == 1 and _val(d):
        return d
    return None


def _val(e):
    while isinstance(e, (exp.Round, exp.Paren, exp.Cast)):
        e = e.this
    if isinstance(e, exp.Coalesce):
        return _colish(e) or (_val(e.this) and all(_lit(z) for z in e.expressions))
    if isinstance(e, exp.Nullif):
        return _val(e.this) and all(_lit(z) for z in e.expressions)
    if isinstance(e, exp.Column):
        return True
    if isinstance(e, exp.Neg) or (isinstance(e, exp.Mul) and _minus_one(e.this)):
        return _val(e.this if isinstance(e, exp.Neg) else e.expression)
    if isinstance(e, (exp.Sum, exp.Max, exp.Min, exp.Avg)):
        return _colish(e.this)
    if isinstance(e, exp.Count):
        return isinstance(e.this, exp.Star) or (isinstance(e.this, exp.Distinct) and all(isinstance(z, exp.Column) for z in e.this.expressions)) \
            or isinstance(e.this, exp.Column)
    if isinstance(e, exp.Div) and unit_of(e.expression):
        return _val(e.this)
    if isinstance(e, (exp.Sub, exp.Add, exp.Div)):
        return not _lit(e.this) and not _lit(e.expression) and _val(e.this) and _val(e.expression)
    if isinstance(e, exp.Case):
        return guarded(e) is not None
    return False


def _minus_one(e):
    return (isinstance(e, exp.Neg) and isinstance(e.this, exp.Literal) and e.this.this == "1") or \
        (isinstance(e, exp.Literal) and e.this == "-1")


def cond_agg(e):
    """SUM / COUNT over ``CASE WHEN c THEN v [ELSE 0] END`` or ``IF(c, v, 0)`` -> (how, c, v):
    ``rows`` (v is 1, or COUNT of a constant), ``sum`` (SUM of a column), ``distinct`` (COUNT
    DISTINCT of a column), ``present`` (COUNT of a column); None for any other shape -- another
    branch, an ELSE that is not 0 or empty, COUNT with an ELSE (it counts every row)."""
    while isinstance(e, (exp.Paren, exp.Round, exp.Cast)):
        e = e.this
    if isinstance(e, exp.Coalesce) and all(_lit(z) for z in e.expressions):
        e = e.this
    distinct = isinstance(e, exp.Count) and isinstance(e.this, exp.Distinct)
    if distinct:
        if len(e.this.expressions) != 1:
            return None
        inner = e.this.expressions[0]
    elif isinstance(e, (exp.Sum, exp.Count)):
        inner = e.this
    else:
        return None
    if isinstance(inner, exp.Case):
        ifs = inner.args.get("ifs") or []
        if len(ifs) != 1:
            return None
        c, v, other = ifs[0].this, ifs[0].args.get("true"), inner.args.get("default")
    elif isinstance(inner, exp.If):
        c, v, other = inner.this, inner.args.get("true"), inner.args.get("false")
    else:
        return None
    empty = other is None or isinstance(other, exp.Null)
    if not (empty or (isinstance(other, exp.Literal) and other.this in ("0", "0.0"))):
        return None
    if isinstance(e, exp.Sum):
        if isinstance(v, exp.Literal) and v.this == "1":
            return ("rows", c, None)
        return ("sum", c, v) if _colish(v) else None
    if not empty:
        return None
    if distinct:
        return ("distinct", c, v) if isinstance(v, exp.Column) else None
    if _lit(v):
        return ("rows", c, None)
    return ("present", c, v) if isinstance(v, exp.Column) else None


def _conjuncts(c):
    c = c.this if isinstance(c, exp.Paren) else c
    return [z.this if isinstance(z, exp.Paren) else z for z in (c.flatten() if isinstance(c, exp.And) else [c])]


def cond_ok(c):
    """A condition every one of whose AND parts a WHERE template takes whole (no OR inside)."""
    return all(not isinstance(z, exp.Or) and covered(dict(kind="WHERE"), z) for z in _conjuncts(c))


def latest_more(q):
    """The latest-day forms past ``latest_shape``: ``col IN (SELECT MAX(col) ...)``, other
    conditions next to ``col <= const`` in the subquery, and (IN only) ``GROUP BY`` one column
    -> dict(col, const, extra, group); None otherwise. One table, the same column, no join."""
    if isinstance(q, exp.EQ) and isinstance(q.this, exp.Column) and isinstance(q.expression, exp.Subquery):
        sub, is_in = q.expression.this, False
    elif isinstance(q, exp.In) and isinstance(q.this, exp.Column) and q.args.get("query") is not None:
        sub, is_in = q.args["query"], True
        sub = sub.this if isinstance(sub, exp.Subquery) else sub
    else:
        return None
    if not isinstance(sub, exp.Select) or len(sub.expressions) != 1 or sub.args.get("joins"):
        return None
    m = unwrap(sub.expressions[0])
    name = q.this.name.lower()
    if not (isinstance(m, exp.Max) and isinstance(m.this, exp.Column) and m.this.name.lower() == name):
        return None
    if len(list(sub.find_all(exp.Table))) != 1:
        return None
    g = None
    if sub.args.get("group"):
        keys = sub.args["group"].expressions
        if not is_in or len(keys) != 1 or not isinstance(keys[0], exp.Column):
            return None
        g = keys[0]
    const, extra = None, []
    w = sub.args.get("where")
    for c in (_conjuncts(w.this) if w else []):
        if const is None and isinstance(c, (exp.LTE, exp.LT)) and isinstance(c.this, exp.Column) \
                and c.this.name.lower() == name and isinstance(c.expression, exp.Literal):
            const = c.expression.this
        elif not isinstance(c, exp.Or) and covered(dict(kind="WHERE"), c):
            extra.append(c)
        else:
            return None
    return dict(col=name, const=const, extra=extra, group=g, table=next(sub.find_all(exp.Table)))


def latest_shape(q):
    """col = (SELECT MAX(col) FROM one table [WHERE col <= const]) -> (col, const or None)."""
    if not (isinstance(q, exp.EQ) and isinstance(q.this, exp.Column) and isinstance(q.expression, exp.Subquery)):
        return None
    sub = q.expression.this
    if not isinstance(sub, exp.Select) or len(sub.expressions) != 1 or sub.args.get("joins") or sub.args.get("group"):
        return None
    m = unwrap(sub.expressions[0])
    if not (isinstance(m, exp.Max) and isinstance(m.this, exp.Column) and m.this.name.lower() == q.this.name.lower()):
        return None
    if len(list(sub.find_all(exp.Table))) != 1:
        return None
    w = sub.args.get("where")
    if w is None:
        return (q.this.name.lower(), None)
    c = w.this
    if isinstance(c, (exp.LTE, exp.LT)) and isinstance(c.this, exp.Column) and c.this.name.lower() == q.this.name.lower() \
            and isinstance(c.expression, exp.Literal):
        return (q.this.name.lower(), c.expression.this)
    return None


def _order_of(sql):
    return sqlglot.parse_one("SELECT 1 FROM t " + (sql if sql.upper().startswith("ORDER") else "ORDER BY " + sql),
                             dialect="spark").args["order"]


def _where_more(x, p):
    """The WHERE shapes added after the first whitelist: OR whose every side a template takes, and
    ``col IN (SELECT MAX(col) ...)`` on the outer column's table. None when ``p`` is neither."""
    if isinstance(p, exp.Or):
        return all(cond_ok(d) for d in p.flatten())
    if isinstance(p, exp.In) and latest_more(p) is not None:
        return _latest_in_same_table(x, p)
    return None


def _latest_in_same_table(x, q):
    """``col IN (SELECT MAX(col) ...)``: the subquery reads the table the outer column comes from."""
    t = latest_more(q)["table"]
    stn = ".".join(z for z in [t.db, t.name] if z).lower()
    outer = {t for c in (x.get("cols") or [])[:1] if c[0] == q.this.name.lower() for t, _ in c[1]}
    return not outer or stn in outer


def covered(x, p):
    """A template must take the piece's whole tree; what it cannot is a fallback row."""
    k = x["kind"]
    if k in ("LIMIT", "OFFSET", "DISTINCT"):
        return True
    if k == "ORDER BY":
        o = _order_of(x["sql"])
        return all(isinstance(unwrap(i.this), exp.Column) or _val(i.this) for i in o.expressions)
    if isinstance(p, exp.Alias):
        p = p.this
    if k == "GROUP BY":
        return isinstance(p, exp.Column) or (isinstance(p, exp.Coalesce) and isinstance(p.this, exp.Column)
                                             and len(p.expressions) == 1 and _lit(p.expressions[0]))
    if k == "JOIN":
        return isinstance(p, exp.EQ) and isinstance(p.this, exp.Column) and isinstance(p.expression, exp.Column)
    if k == "SELECT":
        if isinstance(p, exp.Window):
            return isinstance(p.this, exp.RowNumber)
        if cond_agg(p) is not None:
            how, c, _v = cond_agg(p)
            return cond_ok(c)
        return _lit(p) or _val(p)
    if k == "HAVING":
        return type(p) in OPS and _val(p.this) and (_lit(p.expression) or _val(p.expression))
    if k == "WHERE":
        if isinstance(p, exp.Not) and not isinstance(p.this, (exp.In, exp.Is, exp.Between)):
            return False
        q = p.this if isinstance(p, exp.Not) else p
        more = _where_more(x, p)
        if more is not None:
            return more
        if type(q) in OPS and isinstance(q.this, exp.Column) and _lit(q.expression):
            return True
        if type(q) in OPS and isinstance(q.this, exp.Column) and isinstance(q.expression, exp.Subquery):
            if not (q is p and (latest_shape(q) is not None or latest_more(q) is not None)):
                return False
            st = next(q.expression.find_all(exp.Table))
            stn = ".".join(z for z in [st.db, st.name] if z).lower()
            outer = {t for c in (x.get("cols") or [])[:1] if c[0] == q.this.name.lower() for t, _ in c[1]}
            return not outer or stn in outer
        if isinstance(q, exp.Between):
            return isinstance(q.this, exp.Column) and _lit(q.args["low"]) and _lit(q.args["high"])
        if isinstance(q, exp.In):
            if q.args.get("query") is not None:
                sq = q.args["query"]
                sq = sq.this if isinstance(sq, exp.Subquery) else sq
                if not (isinstance(sq, exp.Select) and len(sq.expressions) == 1 and isinstance(unwrap(sq.expressions[0]), exp.Column)
                        and not sq.args.get("joins") and not sq.args.get("group")):
                    return False
                w = sq.args.get("where")
                return w is None or all(covered(dict(kind="WHERE"), c) for c in (w.this.flatten() if isinstance(w.this, exp.And) else [w.this]))
            return isinstance(q.this, exp.Column) and all(_lit(e) for e in q.expressions)
        if isinstance(q, exp.Is):
            return isinstance(q.this, exp.Column)
        if isinstance(q, exp.Like):
            return isinstance(q.this, exp.Column) and _lit(q.expression)
        if isinstance(q, exp.EQ) and isinstance(q.this, exp.Substring) and isinstance(q.this.this, exp.Column) and _lit(q.expression):
            return True
        if q is p and type(q) in OPS and substring_head(q.this) is not None and _lit(q.expression):
            return True
        return False
    return False


def sentence13(x, ctx, today):  # noqa: C901 -- ported as is from the prototype; kept so the parity check holds
    if x["kind"] == "LIMIT":
        m = re.search(r"\d+", x["sql"])
        return "limit", f"只取前 {m[0]} 行" if m else "只取一部分行"
    if x["kind"] == "DISTINCT":
        return "distinct", "结果里完全相同的行只留一行"
    if x["kind"] == "OFFSET":
        m = re.search(r"\d+", x["sql"])
        return "offset", f"先跳过前 {m[0]} 行" if m else "先跳过一部分行"
    if x["kind"] == "ORDER BY":
        if not covered(x, None):
            return "fallback", None
        o = _order_of(x["sql"])
        parts = []
        for it in o.expressions:
            c = unwrap(it.this)
            nm = None
            if isinstance(c, exp.Column):
                y = next((z for z in VIS if z["kind"] == "SELECT" and (z.get("alias") or "").lower() == c.name.lower()
                          and z.get("cte") == x.get("cte") and z.get("branch") == x.get("branch") and z.get("sub") == x.get("sub")), None)
                if y is not None:
                    pe = sqlglot.parse_one(y["sql"], dialect="spark")
                    pe = pe.unalias() if isinstance(pe, exp.Alias) else pe
                    yc = Ctx(y, ctx.tabs)
                    if isinstance(unwrap(pe), exp.Column):
                        nm = yc.name(unwrap(pe))[0]
                    else:
                        try:
                            _k2, s2 = sentence13(y, yc, today)
                            m2 = re.match(r"算「(.+?)」", s2 or "")
                            m3 = re.match(r"算比例：分子「(.+?)」，分母「(.+?)」", s2 or "")
                            nm = y["alias"] if is_cjk(y["alias"]) else (
                                m2[1] if m2 else (f"{m3[1]}占{m3[2]}的比例" if m3 else short(unwrap(pe).sql(dialect="spark"), yc)))
                        except Exception:  # noqa: BLE001
                            nm = None
                if nm is None:
                    nm = ctx.name(c)[0]
            else:
                nm = short(c.sql(dialect="spark"), ctx, 1)
            parts.append(f'「{nm}」{"从大到小" if it.args.get("desc") else "从小到大"}')
        return "order", "、".join(parts)
    p = sqlglot.parse_one(x["sql"], dialect="spark")
    if any(node.comments for node in p.walk()):  # a comment is the answer's note, not part of a value
        x = dict(x, sql=p.sql(dialect="spark", comments=False))
        p = sqlglot.parse_one(x["sql"], dialect="spark")
    if not covered(x, p):
        return "fallback", None
    p = p.unalias() if isinstance(p, exp.Alias) else p
    more = sentence_more(x, p, ctx, today)
    if more is not None:
        return more
    if isinstance(p, exp.Like):
        v = p.expression.this
        n = ctx.name(p.this)[0]
        core_ = v.strip("%")
        if "%" not in core_ and "_" not in core_:
            how = (f"包含「{core_}」" if v.startswith("%") and v.endswith("%") else f"以「{core_}」开头" if v.endswith("%")
                   else f"以「{core_}」结尾" if v.startswith("%") else f"等于「{core_}」")
        else:
            how = f"符合写法 {p.expression.sql()}（% 表示任意几个字，_ 表示任意一个字）"
        return "like", (f"排除「{n}」{how}的" if p.args.get("negate") else f"只算「{n}」{how}的")
    if isinstance(p, exp.Not) and isinstance(p.this, exp.Like):
        v = p.this.expression.this
        n = ctx.name(p.this.this)[0]
        core_ = v.strip("%")
        if "%" not in core_ and "_" not in core_:
            how = (f"包含「{core_}」" if v.startswith("%") and v.endswith("%") else f"以「{core_}」开头" if v.endswith("%")
                   else f"以「{core_}」结尾" if v.startswith("%") else f"等于「{core_}」")
        else:
            how = f"符合写法 {p.this.expression.sql()}（% 表示任意几个字，_ 表示任意一个字）"
        return "like", f"排除「{n}」{how}的"
    if isinstance(p, exp.Not) and isinstance(p.this, exp.Between):
        b = p.this
        return "between", f'排除「{ctx.name(b.this)[0]}」在 {lit0(b.args["low"].sql())} 到 {lit0(b.args["high"].sql())} 之间的'
    if x["kind"] == "JOIN" and isinstance(p, exp.EQ) and all(isinstance(e, exp.Column) for e in (p.this, p.expression)):
        a, b = side(ctx, p.this), side(ctx, p.expression)
        if a == b:
            return "join", f"用「{ctx.name(p.this)[0]}」把「{a}」里的两行对上（同一份结果自己对自己）"
        return "join", f"用「{ctx.name(p.this)[0]}」把「{a}」和「{b}」对上"
    if x["kind"] == "HAVING" and type(p) in OPS:
        l_ = unwrap(p.this)
        rr = unwrap(p.expression)
        ln = short(l_.sql(dialect="spark"), ctx) if not isinstance(l_, exp.Column) else ctx.name(l_)[0]
        rv = rr.sql() if isinstance(rr, exp.Literal) else "「" + short(rr.sql(dialect="spark"), ctx) + "」"
        return "having", f"汇总后只留「{ln}」{OPS[type(p)][1]} {rv} 的组"
    if (isinstance(p, exp.In) and p.args.get("query") is not None) or \
            (isinstance(p, exp.Not) and isinstance(p.this, exp.In) and p.this.args.get("query") is not None):
        q = p.this if isinstance(p, exp.Not) else p
        sub = q.args["query"]
        sub = sub.this if isinstance(sub, exp.Subquery) else sub
        tbs = [C.TL.get(".".join(z for z in [t.db, t.name] if z).lower(), t.name) for t in sub.find_all(exp.Table)]
        sc = [unwrap(e) for e in sub.expressions]
        scn = "、".join(ctx.name(e)[0] if isinstance(e, exp.Column) else short(e.sql(dialect="spark"), ctx, 1) for e in sc)
        w = sub.args.get("where")
        conds = []
        if w:
            for cj in (w.this.flatten() if isinstance(w.this, exp.And) else [w.this]):
                try:
                    _k2, s2 = sentence13(dict(x, kind="WHERE", sql=cj.sql(dialect="spark"), alias=None), ctx, today)
                except Exception:  # noqa: BLE001
                    s2 = None
                conds.append(re.sub(r"的(（[^）]*）)?$", r"\1", re.sub(r"^只算", "", s2)) if s2 else cj.sql(dialect="spark"))
        lst = f'「{"、".join(tbs)}」中' + (f'{"、".join(conds)}的' if conds else "") + f"「{scn}」"
        n = ctx.name(q.this)[0] if isinstance(q.this, exp.Column) else short(q.this.sql(dialect="spark"), ctx, 1)
        return "insub", (f"排除「{n}」在这份名单里的：{lst}" if isinstance(p, exp.Not) else f"只算「{n}」在这份名单里的：{lst}")
    OPN = {exp.EQ: "等于", exp.NEQ: "不等于"}
    if type(p) in OPN and isinstance(p.this, exp.Column) and isinstance(p.expression, exp.Literal):
        e = ctx.ref(p.this)
        if not (e and e[2] and "ROW_NUMBER" in e[2].upper()):
            a = ctx.attr(p.this)
            v, note = val(p.expression.sql(), a)
            n = ctx.name(p.this)[0]
            if v is None:
                return "placeholder", f"「{n}」的取值还没定（查询里是占位）"
            return "compare", f'只算「{n}」{OPN[type(p)]}{v if v.startswith("「") else " " + v + " "}的' + (NOTE if note else "")
    for neg, q in ((False, p), (True, p.this if isinstance(p, exp.Not) else None)):
        if isinstance(q, exp.In) and isinstance(q.this, exp.Column) and (neg == isinstance(p, exp.Not)):
            a = ctx.attr(q.this)
            vs = [val(e.sql(), a) for e in q.expressions[:6]]
            if any(v is None for v, _ in vs):
                return "placeholder", f"「{ctx.name(q.this)[0]}」的取值还没定（查询里是占位）"
            txt = "、".join(v for v, _ in vs)
            note = NOTE if any(nn for _, nn in vs) else ""
            n = ctx.name(q.this)[0]
            if len(vs) == 1:
                return "compare", f'只算「{n}」{"不等于" if neg else "等于"}{txt}的{note}'
            return "in", (f"排除「{n}」是 {txt} 的" if neg else f"只算「{n}」是 {txt} 之一的") + note
    if x["kind"] == "SELECT" and guarded(unwrap(p)) is not None:
        d = guarded(unwrap(p))

        def nm0(e):
            while isinstance(e, (exp.Paren, exp.Round, exp.Cast)):
                e = e.this
            if isinstance(e, exp.Div) and unit_of(e.expression):
                return nm0(e.this) + "（换算成" + unit_of(e.expression) + "）"
            e2 = unwrap(e)
            if isinstance(e2, exp.Column):
                return ctx.name(e2)[0]
            if isinstance(e, exp.Coalesce) and isinstance(e.this, exp.Column):
                return ctx.name(e.this)[0]
            return short(e.sql(dialect="spark"), ctx, 1)

        return "calc", f"算比例：分子「{nm0(d.this)}」，分母「{nm0(d.expression)}」（分母为空或 0 时为空）"
    kind, s = sentence0(x, ctx)
    if kind == "latest" and s:
        lim = [l.this for l in p.find_all(exp.Literal)]
        if lim and today:
            try:
                d = datetime.datetime.strptime(lim[0].replace("-", ""), "%Y%m%d").date()
                t = datetime.date.fromisoformat(today)
                if d == t:
                    s += "（今天）"
                elif d == t - datetime.timedelta(days=1):
                    s += f"（今天 {t.month} 月 {t.day} 日的前一天）"
            except Exception:  # noqa: BLE001
                pass
        s = s.replace(" 最新", "最新")
    if kind == "calc" and s:
        u = unwrap(p)
        if isinstance(u, exp.Div) and unit_of(u.expression):
            inner = u.this
            while isinstance(inner, (exp.Paren, exp.Round, exp.Cast)):
                inner = inner.this
            s = f'算「{short(inner.sql(dialect="spark"), ctx)}」，换算成{unit_of(u.expression)}' + ("，空值当 0" if p.find(exp.Coalesce) else "")
        elif isinstance(u, exp.Div):
            num, den = unwrap(u.this), unwrap(u.expression)

            def nm(e):
                e = unwrap(e)
                if isinstance(e, exp.Column):
                    return ctx.name(e)[0]
                return short(e.sql(dialect="spark"), ctx, 1)

            s = f"算比例：分子「{nm(num)}」，分母「{nm(den)}」" + ("（分母为 0 时为空）" if p.find(exp.Nullif) else "")
        elif isinstance(u, exp.Max) and isinstance(unwrap(u.this), exp.Column) and attr_kind(ctx.attr(unwrap(u.this))) not in ("measure", "time"):
            s = f"取「{ctx.name(unwrap(u.this))[0]}」的最大值"
    if s:
        s = re.sub(r"（([^（）]+)）（\1）", r"（\1）", s)
    return kind, s


def substring_head(e):
    """SUBSTRING(col, 1, n) -> (col, n); None for any other cut."""
    if isinstance(e, exp.Substring) and isinstance(e.this, exp.Column):
        start, length = e.args.get("start"), e.args.get("length")
        if isinstance(start, exp.Literal) and start.this == "1" and isinstance(length, exp.Literal) and length.this.isdigit():
            return e.this, int(length.this)
    return None


def _gap(text):
    """A space before 的 / 且 after a value written in Latin letters or digits, as the other templates do."""
    return text + " " if re.search(r"[0-9A-Za-z]$", text) else text


def cond_phrase(c, x, ctx, today):
    """A condition as words without 「只算…的」: the AND parts joined by 且, each the WHERE
    template's sentence. None when a part reads as a placeholder or no template takes it."""
    out, note = [], False
    for z in _conjuncts(c):
        try:
            k2, s2 = sentence13(dict(x, kind="WHERE", sql=z.sql(dialect="spark"), alias=None), ctx, today)
        except Exception:  # noqa: BLE001
            return None
        if not s2 or k2 in ("fallback", "other", "placeholder"):
            return None
        if s2.endswith(NOTE):
            s2, note = s2[: -len(NOTE)], True
        m = re.fullmatch(r"只算(.+?)的(：.*)?", s2)
        n = re.fullmatch(r"排除(「[^」]+」)(.+?)的(：.*)?", s2)
        if m:
            out.append(m[1].strip() + (m[2] or ""))
        elif n:
            out.append(f"{n[1]}不{n[2].strip()}{n[3] or ''}")
        else:
            return None
    text = ""
    for part in out:
        text = (_gap(text) + "且" + part) if text else part
    # the IN template pads its value list with spaces; inside a longer sentence they read as gaps
    return re.sub(r"(?<=[\u4e00-\u9fff」）]) (?=「)|(?<=）) (?=[\u4e00-\u9fff])", "", text), note


def sentence_more(x, p, ctx, today):
    """Shapes real answers often use that the older templates fell back on:
    conditional aggregates, OR, the wider latest-day forms, a compared SUBSTRING head, a negated
    value, GROUP BY COALESCE. None when the piece is none of them."""
    k = x["kind"]
    if k == "SELECT" and cond_agg(p) is not None:
        how, c, v = cond_agg(p)
        said = cond_phrase(c, x, ctx, today)
        if said is None:
            return None
        cond, note = said
        tail = _gap(cond) + "的" + (NOTE if note else "")
        if how == "sum":
            return "calc", f"算「{ctx.name(unwrap(v))[0]}」合计，只加{tail}"
        if how == "distinct":
            return "calc", f"算不重复的「{ctx.name(v)[0]}」个数，只数{tail}"
        if how == "present":
            return "calc", f"算「{ctx.name(v)[0]}」有值的行数，只数{tail}"
        return "calc", f"算行数，只数{tail}"
    if k == "SELECT" and (isinstance(unwrap(p), exp.Neg) or (isinstance(unwrap(p), exp.Mul) and _minus_one(unwrap(p).this))):
        u = unwrap(p)
        inner = u.this if isinstance(u, exp.Neg) else u.expression
        k2, s2 = sentence13(dict(x, sql=inner.sql(dialect="spark"), alias=None), ctx, today)
        return (k2, f"{s2}，取负数") if s2 and k2 not in ("fallback", "other") else None
    if k == "GROUP BY" and isinstance(p, exp.Coalesce):
        return "group", f"{ctx.name(p.this)[0]}{GROUP_NOTE}（空值记作「{p.expressions[0].this}」）"
    if k != "WHERE":
        return None
    if isinstance(p, exp.Or):
        parts = [cond_phrase(d, x, ctx, today) for d in p.flatten()]
        if any(z is None for z in parts):
            return None
        note = NOTE if any(z[1] for z in parts) else ""
        return "or", "只算满足下面任一种的：" + "；或".join(z[0] for z in parts) + note
    if type(p) in OPS and substring_head(p.this) is not None:
        col, n = substring_head(p.this)
        v = lit0(p.expression.sql())
        if v is None:
            return "placeholder", f"「{ctx.name(col)[0]}」的取值还没定（查询里是占位）"
        op = OPS[type(p)][0 if isdate(ctx.attr(col), p.expression.sql()) else 1]
        return "compare", f"只算「{ctx.name(col)[0]}」的前 {n} 位{op} {v} 的"
    if latest_shape(p) is None and latest_more(p) is not None:
        lm = latest_more(p)
        d = lit0("'" + lm["const"] + "'") if lm["const"] else None
        if lm["group"] is not None:
            by = f"截至 {d}的" if d else ""
            return "latest2", f"只算「{ctx.name(p.this)[0]}」是各「{ctx.name(lm['group'])[0]}」{by}最新一天之一的"
        if not lm["extra"]:
            return "latest", f"用截至 {d}最新的一份数据" if d else "用最新的一份数据"
        said = cond_phrase(exp.and_(*lm["extra"]), x, ctx, today)
        if said is None:
            return None
        where = (f"截至 {d}、" if d else "") + f"有{_gap(said[0])}的行"
        return "latest2", f"用{where}的最新一天的数据" + (NOTE if said[1] else "")
    return None


def normlit(t):
    """DATE '…' / CAST('…' AS DATE|TIMESTAMP|STRING) read as a string constant; COUNT(1) as
    COUNT(*); a compared constant in brackets (``<> ('x')``) as the constant."""
    t = re.sub(r"(?i)\b(?:DATE|TIMESTAMP)\s*('[^']*')", r"\1", t)
    t = re.sub(r"(?i)\bCOUNT\(\s*1\s*\)", "COUNT(*)", t)
    t = re.sub(r"(<>|!=|<=|>=|=|<|>)\s*\(\s*('[^']*'|-?\d+(?:\.\d+)?)\s*\)", r"\1 \2", t)
    return re.sub(r"(?i)CAST\(\s*('[^']*')\s+AS\s+(?:DATE|TIMESTAMP|STRING)\s*\)", r"\1", t)


TENT = re.compile(r"占位|暂定|假设|无依据|没有依据|目录没有|目录未|未定义|没有定义|待确认|未确认|自行|猜测|推测|拍脑袋")
CJK = re.compile(r"[一-鿿]")


def canon_sql(t, keep_q=False):
    p = sqlglot.parse_one(normlit(t), dialect="spark")
    if isinstance(p, exp.Alias):
        p = p.this
    while isinstance(p, exp.Paren):
        p = p.this
    p = p.copy()
    for c in p.find_all(exp.Column):
        c.set("db", None)
        if not keep_q:
            c.set("table", None)
    if isinstance(p, exp.In) and not p.args.get("query") and len(p.expressions) == 1:
        p = exp.EQ(this=p.this, expression=p.expressions[0])
    return re.sub(r"\s+", " ", p.sql(dialect="spark").lower())


def canon_piece(x):
    k = x["kind"]
    if k == "LIMIT":
        return {("LIM", re.search(r"\d+", x["sql"])[0])}
    if k == "ORDER BY":
        o = _order_of(x["sql"])
        return {("O", unwrap(i.this).sql().strip("`").lower().split(".")[-1], "desc" if i.args.get("desc") else "asc")
                for i in o.expressions}
    if k == "GROUP BY":
        return {("G", x["sql"].split(".")[-1].strip("`").lower())}
    p = sqlglot.parse_one(x["sql"], dialect="spark")
    if k in ("WHERE", "HAVING", "JOIN"):
        ls = latest_shape(p)
        if ls:
            return {("L", ls[0], (ls[1] or "").replace("-", ""))}
        e = x["cols"][0] if x["cols"] else None
        if e and e[2] and "ROW_NUMBER" in e[2].upper():
            w = sqlglot.parse_one(e[2], dialect="spark")
            return {("D", tuple(sorted(c.name.lower() for c in w.args.get("partition_by") or [] if isinstance(c, exp.Column))))}
    return {("E", canon_sql(x["sql"])), ("E", canon_sql(x["sql"], True))}


SUFFIX = re.compile(r"（(左闭右开|row_number|[一二三四两\d]+张表)）$")


def canon_left(t, sel=False):
    """The left side of a brief row as a set of canonical forms; None when any text cannot be read."""
    t = SUFFIX.sub("", t.strip().lower()).strip()
    t = re.sub(r"^([一-鿿]{1,6}表|[两三四各]表)\s*", "", t)
    col = r"(?:[a-z]\w*\.)?([a-z_]\w*)"
    m = re.fullmatch(col + r"((?:\s*/\s*" + col + r")*)\s*=\s*不晚于\s*\'?(\d{8})\'?\s*的最近(?:一个)?分区", t)
    if m:
        cols = [m[1]] + re.findall(r"/\s*(?:[a-z]\w*\.)?([a-z_]\w*)", m[2])
        return {("L", c, m[m.lastindex]) for c in cols}
    m = re.fullmatch(col + r"\s*=\s*max\(" + col + r"\)\s*(?:<=\s*\'(\d{8})\'|（\s*" + col + r"\s*<=\s*\'(\d{8})\'\s*）)", t)
    if m and m[1] == m[2]:
        return {("L", m[1], m[3] or m[5])}
    m = re.fullmatch(col + r"\s*=\s*占位", t)
    if m:
        return {("P", m[1])}
    m = re.fullmatch(r"按\s*([a-z_][\w, ]*?)\s*去重", t)
    if m:
        return {("D", tuple(sorted(c.strip() for c in m[1].split(","))))}
    m = re.fullmatch(r"group by\s+([a-z_][\w., ]*)", t)
    if m:
        return {("G", c.strip().split(".")[-1]) for c in m[1].split(",")}
    m = re.fullmatch(r"(.+?)\s+按\s+([a-z_][\w, ]*?)\s*分组", t)
    if m:
        a = canon_left(m[1], sel)
        return None if a is None else a | {("G", c.strip()) for c in m[2].split(",")}
    if sel:
        m = re.fullmatch(r"(.+?)\s*作[一-鿿]{1,12}", t)
        if m:
            return canon_left(m[1], sel)
        m = re.fullmatch(r"[一-鿿]{1,12}\s*=\s*(.+)", t)
        if m:
            return canon_left(m[1], sel)
    if "、" in t:
        out = set()
        for z in t.split("、"):
            a = canon_left(z, sel)
            if a is None:
                return None
            out |= a
        return out
    m = re.fullmatch(col + r"\s*(>=|>)\s*(\'[^\']*\'|\d+)\s+且\s*(<=|<)\s*(\'[^\']*\'|\d+)", t)
    if m:
        t = f"{m[1]} {m[2]} {m[3]} and {m[1]} {m[4]} {m[5]}"
    t = t.replace(" 且 ", " and ")
    if CJK.search(re.sub(r"'[^']*'", "", t)):
        return None
    try:
        if t.startswith("order by"):
            q = sqlglot.parse_one("select 1 from t " + t, dialect="spark")
            out = {("O", unwrap(i.this).sql().strip("`").lower().split(".")[-1], "desc" if i.args.get("desc") else "asc")
                   for i in q.args["order"].expressions}
            if q.args.get("limit"):
                out.add(("LIM", re.search(r"\d+", q.args["limit"].sql())[0]))
            return out
        p = sqlglot.parse_one(t, dialect="spark")
    except Exception:  # noqa: BLE001
        return None
    parts = p.flatten() if isinstance(p, exp.And) else [p]
    out = set()
    for z in parts:
        try:
            out.add(("E", canon_sql(z.sql(dialect="spark"), bool(z.find(exp.Column) and any(c.table for c in z.find_all(exp.Column))))))
        except Exception:  # noqa: BLE001
            return None
    return out


PNEG = re.compile(r"不加|不限|不要|不用|排除|去掉|不含|不算|无需|别加|没加|未加|不需要")
NEG = re.compile(r"不要|排除|剔除|去掉|除了|不含|不算|不用管|不管|不限|不用看|无所谓")


def pword(w, cl):
    if not w.endswith("月"):
        return re.search(re.escape(w) + (r"(?![0-9])" if w[-1].isdigit() else "") + r"(?!之?[前后])(?!以[前后])", cl) is not None
    return re.search(r"(?<![0-9])" + re.escape(w) + r"(?:份)?(?!份)(?![0-9日号])(?!之?[前后])(?!以[前后])", cl) is not None


def tokens_in(v, cl):
    return re.search(r"(?<![0-9A-Za-z\-_])" + re.escape(v) + r"(?![0-9A-Za-z\-_])", cl) is not None


def period_words(lo, hi, today):
    """The ways of saying a single month, quarter or year range."""
    try:
        a = datetime.date.fromisoformat(lo)
        b = datetime.date.fromisoformat(hi)
    except Exception:  # noqa: BLE001
        return []
    W = []
    ty = datetime.date.fromisoformat(today).year if today else None
    if a.day == 1 and b.day == 1:
        months = (b.year - a.year) * 12 + b.month - a.month
        if months == 1:
            W += [f"{a.month}月", f"{a.month} 月", f"{cnum(a.month)}月"]
        if months == 3 and a.month in (1, 4, 7, 10):
            q = (a.month + 2) // 3
            W += [f"Q{q}", f"第{q}季度", f"{q}季度", f"第{cnum(q)}季度", f"{cnum(q)}季度"]
        if months == 12 and a.month == 1:
            W += [f"{a.year}年", f"{a.year} 年"] + (["今年"] if a.year == ty else [])
    if today:
        t = datetime.date.fromisoformat(today)
        tq = (t.month - 1) // 3
        aq = (a.month - 1) // 3
        if a.day == 1 and a.month in (1, 4, 7, 10):
            if a.year == t.year and aq == tq:
                W += ["这个季度", "本季度", "这季度"]
            if (a.year * 4 + aq) == (t.year * 4 + tq - 1):
                W += ["上季度", "上个季度"]
        if a.month == 1 and a.day == 1 and a.year == t.year and (b >= t or (b.month == 1 and b.day == 1 and b.year == t.year + 1)):
            W += ["今年"]
        if a.day == 1 and a.year == t.year and a.month == t.month:
            W += ["这个月", "本月"]
    return W


def colnames(r, tabs):
    out = []
    for x in r["x"]:
        for c in x["cols"]:
            for t, bc in c[1]:
                n = colname(t, bc)
                if n:
                    out.append(n)
    return list(dict.fromkeys(out))


def parts_info(sql):
    """Parts = CTEs + the main query + inline subqueries that aggregate (in FROM/JOIN):
    (keys in SQL order, base tables each reads, parts each uses, (part, alias) -> part)."""
    try:
        tree = sqlglot.parse_one(sql, dialect="spark")
    except Exception:  # noqa: BLE001
        return [], {}, {}, {}
    w = tree.args.get("with_") or tree.args.get("with")
    ctes = [c.alias.lower() for c in (w.expressions if w else [])]
    order = []
    direct = {}
    deps = {}
    amap = {}

    def walk(key, node):
        subs = []
        for sq in node.find_all(exp.Subquery):
            if isinstance(sq.parent, (exp.From, exp.Join)) and _computes(sq.this):
                up = sq.parent
                inner = False
                while up is not None and up is not node:
                    if isinstance(up, exp.Subquery) and isinstance(up.parent, (exp.From, exp.Join)) and _computes(up.this):
                        inner = True
                        break
                    if isinstance(up, exp.CTE):
                        inner = True
                        break
                    up = up.parent
                if not inner:
                    subs.append(sq)
        for sq in subs:
            sk = (key + "/" if key else "/") + (sq.alias or "sub").lower()
            walk(sk, sq.this)
            amap[(key, (sq.alias or "sub").lower())] = sk
            deps.setdefault(key, []).append(sk)
        d = set()
        for t in node.find_all(exp.Table):
            up = t.parent
            skip = False
            while up is not None and up is not node:
                if (isinstance(up, exp.Subquery) and any(up is x for x in subs)) or isinstance(up, exp.CTE):
                    skip = True
                    break
                up = up.parent
            if skip:
                continue
            if t.name.lower() in ctes:
                deps.setdefault(key, []).append(t.name.lower())
                amap[(key, (t.alias_or_name or t.name).lower())] = t.name.lower()
            else:
                d.add(".".join(p for p in [t.db, t.name] if p).lower())
        direct[key] = d
        order.append(key)

    for c in (w.expressions if w else []):
        walk(c.alias.lower(), c.this)
    main = tree.copy()
    main.set("with_", None)
    main.set("with", None)
    walk("", main)
    return order, direct, deps, amap


def fix_listed(L):
    ps = collections.defaultdict(set)
    for n, p in L:
        if p:
            ps[n].add(p)
    return list(dict.fromkeys(f"{n}（{p}）" if len(ps[n]) > 1 and p else n for n, p in L))


def core(k):
    return re.sub(r"合计$", "", re.sub(r"（[^）]*）", "", k))


DESCW = re.compile(r"从高到低|从大到小|降序|倒序|最高|最大|(?<!得)最多")
ASCW = re.compile(r"从低到高|从小到大|升序|最低|最小|(?<!得)最少")
LIMNEG = re.compile(r"不要|不看|除了|去掉|排除|不算")
NOTTOP = re.compile(r"(?:前|top\s*)\d+\s*(?:个?月|个?星期|个?季度?|个?小时|天|日|年|周|%|％|成)", re.I)
NOTDIR = re.compile(r"最(?:高|低|大|小|多|少)\s*(?:不超过|不低于|不高于|不少于|不多于|不到|不足|只有|才|也就|可达|达到|限额|为|是|值)")


def dirtext(t):
    return NOTDIR.sub("", t)


def order_agrees(s, qt):
    qt = dirtext(qt)
    d = DESCW.search(qt)
    a = ASCW.search(qt)
    if not d and not a:
        return False
    if d and a:
        return False
    want = "从大到小" if d else "从小到大"
    keys = re.findall(r"「([^」]+)」", s.split("排")[0])
    return want in s and any(k in qt or (len(core(k)) >= 2 and core(k) in qt) for k in keys)


def clause_hits(kind, s, lits, cn, names, words, ty, cl):
    if kind == "limit":
        cl2 = NOTTOP.sub("", cl)
        return bool(words and any(pword(w, cl2) for w in words)) and not LIMNEG.search(cl)
    if kind == "order":
        keys = re.findall(r"「([^」]+)」", s)
        cl = dirtext(cl)
        return bool((DESCW.search(cl) or ASCW.search(cl)) and any(k in cl or len(core(k)) >= 2 and core(k) in cl for k in keys))
    if kind in ("range", "between"):
        hit = (words and any(pword(w, cl) for w in words)) or \
              (lits and all(tokens_in(l, cl) for l in lits) and any(n in cl for n in cn + ["月", "季", "年"]))
    else:
        hasname = any(n in cl for n in cn)
        hit = any(n in cl for n in names) or \
            any(tokens_in(l, cl) and (hasname or not re.fullmatch(r"-?\d+(\.\d+)?", l)) for l in lits if len(l) >= 2 and l != ty) or \
            (words and any(pword(w, cl) for w in words))
    if hit and (s.startswith("只算") or s.startswith("排除")) and NEG.search(cl):
        hit = False
    return bool(hit)


def build13(turns, turn, pieces, counts):  # noqa: C901 -- ported as is from the prototype; kept so the parity check holds
    for x in pieces:
        x["sql"] = normlit(x["sql"])
    T = [t for t in turns if t["turn"] <= turn]
    today = pieces[0].get("today")
    tabs = {t for x in pieces for c in x["cols"] for t, _ in c[1]}
    stm = [(t["turn"], s) for t in T for s in ((t.get("block") or {}).get("statements") or []) if isinstance(s, dict)]
    qs = [(t["turn"], t.get("question") or "") for t in T]
    vis = [x for x in pieces if not x["internal"]]
    VIS[:] = vis
    tcur = [t for t in turns if t["turn"] == turn][0]
    order, DIRECT, deps, amap = parts_info((tcur.get("view") or {}).get("sql") or "")
    PARTNO.clear()
    AMAP.clear()
    AMAP.update(amap)
    for i, c in enumerate([k for k in order if k != ""]):
        PARTNO[c] = i + 1
    blocks = collections.OrderedDict()
    listed = collections.OrderedDict()
    nrn = 0  # row numbers read as part of the dedup sentence: shown there, not on a row of their own
    for x in vis:
        ctx = Ctx(x, tabs)
        try:
            kind, s = sentence13(x, ctx, today)
        except Exception:  # noqa: BLE001
            kind, s = "fallback", None
        if kind == "rownum":
            nrn += 1
            continue
        if kind in ("fallback", "other") or (not s and kind != "list"):
            counts["fallback"] += 1
            kind, s = "fallback", "这一步的写法还不能自动翻成中文（原文见详情）"
        key = ((x.get("cte") or "").lower() + "/" + x["sub"]) if x.get("sub") else (x.get("cte") or "").lower()
        if key not in PARTNO and key != "":
            key = (x.get("cte") or "").lower()
        if kind == "list":
            n, ok = ctx.name(exp.column(x["cols"][0][0])) if x["cols"] else (s, True)
            e = x["cols"][0] if x["cols"] else None
            if e and e[2]:
                try:
                    d = unwrap(sqlglot.parse_one(e[2], dialect="spark"))
                    if isinstance(d, (exp.Max, exp.Min)) and isinstance(unwrap(d.this), exp.Column) and len(e[1]) == 1:
                        t, bc = e[1][0]
                        a = C.BIND.get((t, bc))
                        if colname(t, bc) and attr_kind(a) not in ("measure", "time"):
                            n, ok = colname(t, bc), True
                except Exception:  # noqa: BLE001
                    pass
            m = re.match(r"\s*([A-Za-z_]\w*)\.", x["sql"])
            pk = AMAP.get((key, m[1].lower())) if m else None
            listed.setdefault(key, []).append((n if ok else f"{n}（目录未起中文名）", f"第 {PARTNO[pk]} 部分" if pk in PARTNO else None))
            continue
        rt = {t for c in x["cols"] for t, _ in c[1]}
        blocks.setdefault(key, []).append(dict(x=[x], kind=kind, s=s, branch=x.get("branch"), tables=rt))
    landed = sum(len(r["x"]) for rs in blocks.values() for r in rs)
    nlist = sum(len(v) for v in listed.values())
    counts["lost"] += len(vis) - landed - nlist - nrn
    out_blocks = []
    for key, rows in blocks.items():
        rows = sorted(rows, key=lambda r: (r["branch"] or 0))
        out = []
        for r in rows:
            prev = out[-1] if out else None
            if prev and r["kind"] == prev["kind"] == "order" and r["branch"] == prev["branch"]:
                prev["x"] += r["x"]
                prev["s"] += "、" + r["s"]
                prev["tables"] |= r["tables"]
                continue
            if prev and prev["kind"] in ("limit", "offset") and r["kind"] in ("limit", "offset") and r["branch"] == prev["branch"]:
                prev["x"] += r["x"]
                prev["s"] = prev["s"] + "，" + r["s"]
                continue
            if prev and r["kind"] == prev["kind"] == "group" and r["branch"] == prev["branch"]:
                prev["x"] += r["x"]
                prev["s"] += "、" + r["s"] if r["s"] not in prev["s"].split("、") else ""
                prev["tables"] |= r["tables"]
                continue
            if prev and r["kind"] == prev["kind"] == "compare" and r["branch"] == prev["branch"] \
                    and prev["x"][-1]["kind"] == r["x"][0]["kind"] == "WHERE":
                m1 = re.match(r"只算「(.+?)」(不早于|晚于|不小于|大于) (.+?) 的$", prev["s"])
                m2 = re.match(r"只算「(.+?)」(早于|不晚于|小于|不大于) (.+?) 的$", r["s"])
                if m1 and m2 and m1[1] == m2[1] and len(prev["x"]) == 1:
                    prev["x"] += r["x"]
                    prev["kind"] = "range"
                    prev["s"] = f"只算「{m1[1]}」{m1[2]} {m1[3]}、{m2[2]} {m2[3]} 的"
                    continue
            out.append(r)
        for r in out:
            if r["kind"] == "group":
                keys = [part.partition(GROUP_NOTE) for part in r["s"].split("、")]
                r["s"] = f'按「{"」「".join(k[0] for k in keys)}」分组' + "".join(k[2] for k in keys)
            if r["kind"] == "order":
                r["s"] = "按" + r["s"] + "排"
            if r["kind"] in ("limit", "offset"):
                hasorder = any(o["kind"] == "order" and o["branch"] == r["branch"] for o in out)
                lim = re.search(r"只取前 (\d+) 行", r["s"])
                off = re.search(r"先跳过前 (\d+) 行", r["s"])
                where = "排在最前的" if hasorder else ""
                if off and lim:
                    r["s"] = f'跳过{"排在最前的 " if hasorder else "前 "}{off[1]} 行，再取 {lim[1]} 行'
                elif lim:
                    r["s"] = f"只取{where} {lim[1]} 行" if hasorder else f"只取 {lim[1]} 行（没有排序，取到哪几行不固定）"
                elif off:
                    r["s"] = f"跳过前 {off[1]} 行"
                r["kind"] = "limit"
        branches = sorted({r["branch"] for r in out if r["branch"]})
        merged = []
        for r in out:
            same = [m for m in merged if m["s"] == r["s"] and m["tables"] == r["tables"] and r["kind"] != "fallback" and m["kind"] != "fallback"]
            if same:
                same[0]["x"] += r["x"]
                same[0]["branches"].add(r["branch"])
                continue
            r["branches"] = {r["branch"]}
            merged.append(r)
        for r in merged:
            bs = sorted(b for b in r["branches"] if b)
            r["branch_label"] = None if not branches or len(bs) == len(branches) else "、".join(f"第 {b} 段" for b in bs)
            r["branch_all"] = bool(branches) and len(bs) == len(branches) and len(branches) > 1
        tb = set().union(*[r["tables"] for r in merged]) if merged else set()
        out_blocks.append(dict(key=key, rows=merged, tables=tb, direct=DIRECT.get(key, set()),
                               listed=fix_listed(listed.get(key, [])), nbranch=len(branches)))
    for k in order:
        if k not in [b["key"] for b in out_blocks]:
            out_blocks.append(dict(key=k, rows=[], tables=set(), direct=DIRECT.get(k, set()),
                                   listed=fix_listed(listed.get(k, [])), nbranch=0))
    out_blocks.sort(key=lambda b: (b["key"] == "", PARTNO.get(b["key"], 99)))
    out_blocks = [b for b in out_blocks if b["rows"] or b["listed"] or b["key"] in PARTNO]
    for b in out_blocks:
        k = b["key"].lower()
        used = [f"第 {PARTNO[d]} 部分的结果" for d in sorted(dict.fromkeys(deps.get(k, [])), key=lambda d: PARTNO.get(d, 99)) if d in PARTNO]
        names = [C.TL.get(t, t) for t in sorted(b.get("direct") or [])] + used
        b["uses"] = used
        b["title"] = ("最后一部分" if k == "" else f'第 {PARTNO.get(k, "?")} 部分') + ("（用到：" + "、".join(names) + "）" if names else "")
        if b["nbranch"] > 1:
            b["title"] += f'，分 {b["nbranch"]} 段算再合在一起'
    for b in out_blocks:
        BC = set()
        for r0 in b["rows"]:
            for x0 in r0["x"]:
                try:
                    BC |= canon_piece(x0)
                except Exception:  # noqa: BLE001
                    pass
        for z in vis:
            if ((z.get("cte") or "").lower() + ("/" + z["sub"] if z.get("sub") else "")) == b["key"] or (z.get("cte") or "").lower() == b["key"]:
                try:
                    BC |= canon_piece(z)
                except Exception:  # noqa: BLE001
                    pass
        BLOCKCANON.clear()
        BLOCKCANON.update(BC)
        BCB.clear()
        samap = collections.defaultdict(set)
        for z in vis:
            if ((z.get("cte") or "").lower() + ("/" + z["sub"] if z.get("sub") else "")) == b["key"] or (z.get("cte") or "").lower() == b["key"]:
                try:
                    BCB.setdefault(z.get("branch"), set()).update(canon_piece(z))
                except Exception:  # noqa: BLE001
                    pass
                if z["kind"] == "JOIN":
                    for c in z["cols"]:
                        for t, _ in c[1]:
                            if c[3]:
                                samap[t].add(c[3])
        SELFJ.clear()
        SELFJ.update(t for t, a in samap.items() if len(a) > 1)
        for r in b["rows"]:
            q = None
            how = None
            for tn, s in stm:
                if all(norm(x["sql"].split(" AS ")[0]) in norm(s.get("expr") or "") for x in r["x"]):
                    q = (tn, s.get("quote"))
                    how = "statement"
                    break
            if not q and r["kind"] in ("compare", "range", "between", "in", "group", "prefix", "placeholder", "calc", "order", "limit", "having", "insub"):
                names = colnames(r, tabs) + ([n for n in re.findall(r"「([^」]{2,})」", r["s"]) if not re.search(r"合计|个数|比例|减|最大|最小|平均|（", n)]
                                             if r["kind"] == "calc" else [])
                if r["s"].startswith("算比例"):
                    names += ["占比", "比例", "比率", "达成率", "毛利率"]
                lits = [l.strip("'") for x in r["x"] for l in re.findall(r"'[^']+'|(?<![\w.'])\d+(?![\w.'])", x["sql"].split(" AS ")[0])]
                words = []
                if r["kind"] == "range":
                    ds = [l for l in lits if re.fullmatch(r"\d{4}-\d{2}-\d{2}", l)]
                    if len(ds) == 2:
                        words = period_words(min(ds), max(ds), today)
                ty = today[:4] if today else None
                if r["kind"] in ("compare", "prefix") and ty and ty in lits:
                    words = ["今年"]
                if r["kind"] == "order":
                    lits = []
                if r["kind"] == "limit":
                    m = re.search(r"(\d+) 行", r["s"])
                    lits = []
                    words = [f"前{m[1]}", f"前 {m[1]}", f"top{m[1]}", f"Top{m[1]}", f"TOP{m[1]}", f"top {m[1]}", f"Top {m[1]}"] \
                        if m and "跳过" not in r["s"] else []
                pool = qs
                if r["kind"] == "limit":
                    pool = [z for z in qs if z[0] == turn]
                if r["kind"] == "order":
                    pool = [z for z in qs if z[0] == turn and order_agrees(r["s"], z[1])]
                for tn, qt in pool:
                    for cl in re.split(r"[，。,；;？?]", qt):
                        if clause_hits(r["kind"], r["s"], lits, colnames(r, tabs), names, words, ty, cl):
                            q = (tn, cl.strip())
                            how = "question"
                            break
                    if q:
                        break
            rws = [w for x in r["x"] for w in x["rows"]]
            st = [x["strength"] for x in r["x"]]
            r["strength"] = "none" if "none" in st else ("weak" if "weak" in st else "strong")
            r["promoted"] = False
            if r["strength"] in ("weak", "strong") and (r["strength"] == "strong" or (len(DIRECT.get(b["key"], ())) == 1 and not deps.get(b["key"]))):
                pc = {c[0] for x in r["x"] for c in x["cols"]}
                tlab = " ".join(C.TL.get(t, "") for t in (r["tables"] or DIRECT.get(b["key"], ())))

                def covers(w, r=r, b=b, pc=pc, tlab=tlab):
                    left = re.split(r"\s*—\s*", w, maxsplit=1)[0].lower()
                    if any(tok not in tlab for tok in re.findall(r"([一-鿿]{1,6})表(?![一-鿿])", left)):
                        return False
                    qa = {c[3] for x in r["x"] for c in x["cols"] if c[3]}
                    al = re.findall(r"表\s*([a-z]{1,3})(?![\w])", w.lower())
                    if al and qa and not (set(al) & qa):
                        return False
                    if PNEG.search(w):
                        return False
                    cl = canon_left(re.split(r"\s*—\s*", w, maxsplit=1)[0], sel=all(x["kind"] == "SELECT" for x in r["x"]))
                    if cl is None:
                        return False
                    try:
                        want = [canon_piece(x) for x in r["x"]]
                    except Exception:  # noqa: BLE001
                        return False
                    if r["kind"] == "placeholder":
                        return {("P", c) for c in pc} <= cl
                    if not re.search(r"(?<![\w])[a-z]\w*\.[a-z_]", left) and {t for x in r["x"] for c in x["cols"] for t, _ in c[1]} & SELFJ:
                        return False
                    brs = r.get("branches") or {r["branch"]}
                    pool_ = [BCB.get(br, set()) | BCB.get(None, set()) for br in brs] if any(br is not None for br in brs) else [BLOCKCANON]
                    return all(v & cl for v in want) and all(cl <= p_ for p_ in pool_)

                cov = [w for w in rws if covers(w)]
                if cov:
                    r["promoted"] = r["strength"] == "weak"
                    r["strength"] = "strong"
                    rws = cov
                else:
                    r["strength"] = "weak"
            src = [re.split(r"\s*—\s*", w, maxsplit=1)[1].strip() for w in rws
                   if re.search(r"\s—\s|—", w) and len(re.split(r"\s*—\s*", w, maxsplit=1)) > 1]
            r["cat"] = "you" if q else ("cat" if r["strength"] == "strong" and any(x for x in src) else ("maybe" if rws else "none"))
            if r["cat"] == "cat" and any(TENT.search(w) for w in rws):
                r["cat"] = "tent"
            r["quote"] = q
            r["quote_how"] = how
            r["basis_raw"] = list(dict.fromkeys(rws))  # as the model wrote them, ids and all
            r["basis"] = [subst(w, pieces, tabs) for w in dict.fromkeys(rws)]
            phys = {c[0] for x in r["x"] for c in x["cols"]} | set(re.findall(r"「([^」]+)」", r["s"]))
            r["premises"] = [subst(p, pieces, tabs) for p in pieces[0]["params"]
                             if any(re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", p) for n in phys if len(n) >= 2)]
            r["multi"] = len(tabs) > 1
    return dict(blocks=out_blocks, tabs=tabs)


def unconfirmed13(pieces, tabs):
    U = []
    seen = set()
    for t in sorted(tabs):
        if C.GRAIN.get(t) == "inferred":
            row = ((C.DOCS.get(t) or {}).get("summary") or {}).get("row") or {}
            txt = (row.get("text") if isinstance(row, dict) else str(row)) or ""
            U.append(dict(name=C.TL.get(t, t), what="一行是什么（目录是推断的，还没核实）", kind="grain",
                          text=subst(re.split(r"(?<=。)", txt)[0], pieces, tabs), table=t, source=txt))
    for x in pieces:
        for c in x["cols"]:
            if x.get("kind") == "SELECT" and not c[2]:
                continue
            for t, bc in c[1]:
                for q in C.QS.get((t, bc), []):
                    k = (t, q["id"])
                    if k in seen:
                        continue
                    seen.add(k)
                    gl = [f"{c2} = {colname(t, c2)}" for c2 in dict.fromkeys(re.findall(r"(?<![\w.])[a-z][a-z0-9]*_[a-z0-9_]+(?![\w])", q.get("text") or ""))
                          if colname(t, c2)]
                    U.append(dict(name=colname(t, bc) or C.TL.get(t, t), what="目录里还有没答的问题", kind="question",
                                  text=q.get("text") or "", gloss="；".join(gl), table_label=C.TL.get(t, t), table=t, question=q["id"]))
    return U


def _marked(sql):
    """Whether a comment in the SQL says something is still to be confirmed."""
    return any(PLACE.search(c) for c in re.findall(r"/\*.*?\*/", sql, flags=re.S))


def tier13(pieces, U):
    x = pieces[0]
    sql = " ".join(p["sql"] for p in pieces)
    literals = " ".join(re.findall(r"'[^']*'", re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)))
    assumed = any(u["kind"] == "tentative" for u in U)  # a marked step with a value behind it is listed there
    if PLACE.search(literals) or (_marked(sql) and not assumed) or x.get("open_question") or re.search(r"错误\s*[1-9]", x.get("check") or ""):
        return "stop"
    return "go" if U else "none"


# ------------------------------------------------------------------ the view


_CONTEXT_TABLE = re.compile(r"^# 表 (\S+)\s*$", re.M)
_CITED_ID = re.compile(r"(?<![\w:])(r\d+|q\d+|cons:[a-z0-9_.]+)(?![\w])", re.I)


def context_sections(texts) -> dict[str, set[str]]:
    """{table: the rule, question and constraint ids its section shows}, from the text of the
    turn's ``catalog_context`` calls (each table's section starts ``# 表 <table>``)."""
    sections: dict[str, set[str]] = {}
    for text in texts:
        heads = list(_CONTEXT_TABLE.finditer(text or ""))
        for i, head in enumerate(heads):
            body = text[head.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            sections.setdefault(head.group(1).lower(), set()).update(m.group(1).lower() for m in _CITED_ID.finditer(body))
    return sections


def source_found(lines, sections: dict[str, set[str]] | None, row_tables=(), aliases=(), labels=None) -> bool:
    return source_hit(lines, sections, row_tables, aliases, labels) is not None


def source_hit(lines, sections: dict[str, set[str]] | None, row_tables=(), aliases=(), labels=None):
    """W1 「出处存在」: some line names a table and, after it, an id that this turn's context
    output shows in *that table's* section. A table is named by its full name, the part after
    the dot, its catalog name (``labels``), or -- only when the whole query reads exactly one
    table (``row_tables`` is then that table) -- by an alias the row's own SQL uses (「表 a」)
    or as 「表」/「本表」. An id with no table named before it on its line
    counts for nothing (rule numbers repeat across tables), and so does a table the turn did
    not read. Says only that the cited place exists, not that the reasoning is right."""
    if not sections:
        return None
    names: dict[str, list[str]] = {}
    for table in sections:
        names.setdefault(table, []).append(table)
        names.setdefault(table.rsplit(".", 1)[-1], []).append(table)
        label = (labels or {}).get(table)
        if label:
            names.setdefault(label.lower(), []).append(table)
    pattern = re.compile(r"(?<![\w.])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?![\w])")
    own = [t.lower() for t in row_tables]
    single = [own[0]] if len(own) == 1 else None
    aliases = {a.lower() for a in aliases}
    for line in lines or []:
        low = str(line).lower()
        mentions = [(m.start(), names[m.group(1)]) for m in pattern.finditer(low)]
        if single:
            for m in re.finditer(r"(本表|表)\s*([a-z_]\w*)?", low):
                word = m.group(2)
                if word and word in aliases:
                    mentions.append((m.start(), single))
                elif not word or _CITED_ID.fullmatch(word):
                    mentions.append((m.start(), single))
        mentions.sort(key=lambda item: item[0])
        for cited in _CITED_ID.finditer(low):
            before = [tables for at, tables in mentions if at < cited.start()]
            if before and len(before[-1]) == 1 and cited.group(1) in sections.get(before[-1][0], set()):
                return before[-1][0], cited.group(1), str(line)
    return None


def build(turns: list[dict], turn: int, catalog: Catalog, sources: dict[str, set[str]] | None = None) -> dict | None:
    """The reasoning view of ``turn`` (its record must be in ``turns``, with ``view.sql``).
    None when the turn shows no SQL or its SQL does not parse. ``sources``: this turn's
    context sections (``context_sections``), for the 「出处存在」 mark."""
    global C
    record = next((t for t in turns if t.get("turn") == turn), None)
    if record is None:
        return None
    sql = (record.get("view") or {}).get("sql")
    if not sql:
        return None
    with _LOCK:
        C = catalog
        block = record.get("block") if isinstance(record.get("block"), dict) else {}
        ps = pieces_for(sql, block, record.get("question"), record.get("today"))
        if not ps:
            return None
        counts = {"fallback": 0, "lost": 0}
        b = build13(turns, turn, ps, counts)
        U = unconfirmed13(ps, b["tabs"])
        for bl in b["blocks"]:
            for r in bl["rows"]:
                if r["cat"] == "tent" or (r["kind"] != "placeholder" and any(_marked(x["sql"]) for x in r["x"])):
                    nm = (re.findall(r"「([^」]+)」", r["s"]) or [r["s"][:16]])[0]
                    U.append(dict(name=nm, what="答案说这一步是暂定的", kind="tentative", text=r["s"], basis=r["basis"]))
        for n, u in enumerate(U, 1):
            u["ref"] = (f"q:{u['table']}:{u['question']}" if u["kind"] == "question"
                        else f"grain:{u['table']}" if u["kind"] == "grain" else f"tent:{n}")
        tier = tier13(ps, U)
        matched = {w for x in ps for w in x["rows"]}
        prev = [u.get("question") for u in turns if u.get("turn") == turn - 1]
        tabs = b["tabs"]

        def row_tables(r):
            parts = re.findall(r"第 \d+ 部分的结果", r["s"])
            joined_parts = r["kind"] == "join" and bool(parts)
            return (parts if joined_parts else []) + sorted(
                C.TL.get(z, z) for z in r["tables"] if not (joined_parts and len(parts) >= 2))

        return {
            "format": FORMAT, "turn": turn, "question": record.get("question"),
            "prev": prev[0] if prev else None, "tier": tier,
            "conclusion": subst(block.get("conclusion") or "", ps, tabs),
            "has_block": record.get("block_status") in (None, "ok", "valid") and bool(block),
            "open_question": block.get("open_question"),
            "open_card": _parse_open_question(block.get("open_question")),
            "check": block.get("check"),
            "statements": len(block.get("statements") or []),
            "tools": [u.get("name") for u in record.get("tools") or []],
            "tables": [C.TL.get(z, z) for z in sorted(tabs)],
            "params": [subst(p, ps, tabs) for p in ps[0]["params"]],
            "unmatched": [subst(w, ps, tabs) for w in ps[0]["conds_all"] if w not in matched],
            "unconfirmed": U,
            "counts": counts,
            "blocks": [dict(title=bl["title"], listed=bl["listed"], uses=bl.get("uses", []),
                            rows=[dict(kind=r["kind"], s=r["s"], cat=r["cat"], strength=r["strength"],
                                       quote=list(r["quote"]) if r["quote"] else None, quote_how=r["quote_how"],
                                       basis=r["basis"], premises=r["premises"], tables=row_tables(r),
                                       found=source_found(r.get("basis_raw") or [], sources,
                                                          sorted({z.lower() for z in r["tables"]}) if len(tabs) == 1 else (),
                                                          {q for x in r["x"] for q in re.findall(r"\b([a-z_]\w*)\.\w+", x["sql"].lower())},
                                                          {z.lower(): C.TL.get(z) for z in tabs if C.TL.get(z)}),
                                       branch_label=r["branch_label"], branch_all=r["branch_all"], multi=r["multi"],
                                       sql=[x["sql"] for x in r["x"]]) for r in bl["rows"]])
                       for bl in b["blocks"]],
        }


def catalog_text(semantics: dict | None, ref: str) -> tuple[str, str | None]:
    """What the catalog says now for a checklist ref: ``("same text"|..., text)`` --
    ``("found", text)``, ``("not_loaded", None)`` when no table semantics are loaded, or
    ``("gone", None)`` when they are loaded and the item is not there."""
    if not semantics:
        return "not_loaded", None
    kind, _, rest = ref.partition(":")
    if kind == "q":
        table, _, question = rest.rpartition(":")
        document = next((d for d in semantics.values() if isinstance(d, dict) and (d.get("table") or "").lower() == table), None)
        for q in ((document or {}).get("summary") or {}).get("questions") or []:
            if q.get("id") == question:
                return "found", q.get("text") or ""
        return "gone", None
    if kind == "grain":
        document = next((d for d in semantics.values() if isinstance(d, dict) and (d.get("table") or "").lower() == rest), None)
        row = ((document or {}).get("summary") or {}).get("row")
        if row is None:
            return "gone", None
        return "found", (row.get("text") if isinstance(row, dict) else str(row)) or ""
    return "gone", None
