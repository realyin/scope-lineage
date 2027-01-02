"""The four-step view of one answer: how the question was understood, what the catalog
search found, why the table, and how the SQL is built -- with one closing line on whether
the SQL can be run as it is.

Every step reads what was written while the question was answered, never prose read back
afterwards: the ``plan`` tool's input (step 1), the ``item`` each catalog call was made for
and its results (step 2), the answer block's ``发现`` / ``选表`` / ``没选`` / ``取`` / ``算`` /
``条件`` / ``没加`` lines (steps 2-4). What the catalog itself says -- which columns of a
table carry an attribute, what a row is, how the table is read, whether a measure adds up
-- is filled in here from the catalog, not taken from the model.

The rules look only at the structure of the question, the catalog's objects and the SQL:
no business word, no threshold fitted to a sample.
"""

from __future__ import annotations

import re

from .memory import _split_basis
from .reasoning import table_label
from .tools import CLARIFY_FIRST

MISSED_PER_ITEM = 2  # trial: 27 of 106 judged relevant, falling with rank (35%, 24%, 16%)
MAX_CANDIDATES = 4
SHORT = 80
MISSED_KINDS = ("attribute", "metric", "identifier", "code_set")
ORIGINS = (("问题", "问题要求的"), ("提问者", "问题要求的"), ("口径", "口径规则要求的"),
           ("取数", "取数需要的"), ("假设", "模型的假设"))
VERDICTS = ("找到", "近似", "没找到")
_ITEM = re.compile(r"\bE\d+\b")
_TABLE_COL = re.compile(r"\b([A-Za-z_][\w]*\.[A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\b")
_TABLE = re.compile(r"\b([A-Za-z_][\w]*\.[A-Za-z_][\w]*)\b")
_OBJECT = re.compile(r"\b(?:attr|metric|id|code|concept|cons):[\w.]+")
_SUM = re.compile(r"\bSUM\s*\(", re.IGNORECASE)


# ------------------------------------------------------------------ the run's record

def _calls(events) -> list[dict]:
    """Each tool call of the run with its input, item and result data, in order."""
    calls, by_id = [], {}
    for event in events or []:
        if event.get("type") == "tool_call":
            args = event.get("input") if isinstance(event.get("input"), dict) else {}
            call = {"n": len(calls) + 1, "tool": event.get("name"), "input": args,
                    "item": str(args.get("item") or "").strip() or None, "ok": None, "data": {}}
            calls.append(call)
            by_id[event.get("id")] = call
        elif event.get("type") == "tool_result" and event.get("id") in by_id:
            call = by_id[event["id"]]
            call["ok"] = bool(event.get("ok"))
            call["data"] = event.get("data") or {}
    return calls


def plan_of(events) -> dict | None:
    """The last ``plan`` call that the service accepted, or None."""
    accepted = [c for c in _calls(events) if c["tool"] == "plan" and c["ok"]]
    return accepted[-1]["input"] if accepted else None


# ------------------------------------------------------------------ the catalog

def _columns(evidence) -> list[str]:
    """The db.table.column entries of an evidence list; an entry that names a table (db.table)
    or anything else is not a column."""
    return [e.lower() for e in evidence or [] if isinstance(e, str) and _TABLE_COL.fullmatch(e.strip())]


def _object_id(text: str) -> str:
    match = _OBJECT.search(text or "")
    return match.group(0) if match else ""


class _Catalog:
    def __init__(self, state) -> None:
        inputs = state.inputs()
        document, semantics = inputs.document, inputs.semantics or {}
        self.objects: dict = {}
        for concept in document.get("concepts") or []:
            self.objects[concept["id"]] = {"name": concept.get("name"), "columns": []}
            for attr in concept.get("attributes") or []:
                self.objects[attr["id"]] = {"name": attr.get("name"), "additivity": attr.get("additivity"),
                                            "columns": _columns(attr.get("evidence"))}
        for metric in document.get("metrics") or []:
            measure = self.objects.get(metric.get("measure") or "", {})
            self.objects[metric["id"]] = {
                "name": metric.get("name"), "additivity": metric.get("additivity"),
                "columns": sorted(set(_columns(metric.get("evidence"))) | set(measure.get("columns") or []))}
        for ident in document.get("identifiers") or []:
            self.objects[ident["id"]] = {"name": ident.get("name"),
                                         "columns": _columns(ident.get("evidence"))}
        for code in document.get("code_sets") or []:  # a code set's evidence is the columns it is read from
            self.objects[code["id"]] = {"name": code.get("name"),
                                        "columns": _columns(code.get("evidence"))}
        self.reps = {r["table"].lower(): r for r in document.get("representations") or []}
        for table, rep in self.reps.items():
            for binding in rep.get("bindings") or []:
                ref = binding.get("ref")
                if ref in self.objects:
                    column = f"{table}.{binding['column'].lower()}"
                    if column not in self.objects[ref]["columns"]:
                        self.objects[ref]["columns"].append(column)
        self.reports = {r["table"].lower(): r for r in document.get("reports") or []}
        for table, report in self.reports.items():
            held = [(m["column"], m.get("metric")) for m in report["measures"]]
            held += [(d["column"], d.get("ref")) for view in report["views"] for d in view["dimensions"]]
            for column, ref in held:
                place = f"{table}.{column.lower()}"
                if ref in self.objects and place not in self.objects[ref]["columns"]:
                    self.objects[ref]["columns"].append(place)
        self.docs = {d["table"].lower(): d for d in semantics.values() if isinstance(d, dict) and d.get("table")}

    def columns_of(self, table: str) -> set:
        doc = self.docs.get(table) or {}
        return {str(c.get("column") or "").lower() for c in doc.get("columns") or []}

    def label(self, table: str) -> str:
        doc = self.docs.get(table)
        return (table_label(doc) if doc else None) or (self.reports.get(table) or {}).get("name") \
            or table.split(".")[-1]

    def facts(self, table: str) -> dict:
        doc = self.docs.get(table) or {}
        summary = doc.get("summary") or {}
        row = summary.get("row") or {}
        rep = self.reps.get(table) or {}
        text = row.get("text") or ""
        first = re.split(r"[。；：:]", text, maxsplit=1)[0].strip()
        unique = row.get("unique")
        refresh = summary.get("refresh") or {}
        report = self.reports.get(table)
        time = refresh.get("time") or rep.get("time") or (report["time"]["kind"] if report else None)
        if report and not rep:  # its rows are not instances of one thing: no grain to state
            first, unique = "登记为报表，没有粒度", None
        how = re.split(r"[。；]", refresh.get("how_to_read") or "", maxsplit=1)[0].strip()
        return {"row": _short(first, SHORT) or None,
                "unique": {"yes": "已证明唯一", "no": "不唯一", "unknown": "唯一性未证明"}.get(str(unique), None),
                "time": {"snapshot": "快照（每个分区是一份全量）", "incremental": "增量（每个分区是当期新增）"}.get(str(time), time),
                "read": _short(how, SHORT) or None}

    def resolve(self, ref: str) -> tuple[str | None, list[str]]:
        """``(name, [db.table.column, ...])`` for an object id or a db.table.column."""
        ref = ref.strip()
        if ref in self.objects:
            return self.objects[ref].get("name"), list(self.objects[ref].get("columns") or [])
        match = _TABLE_COL.fullmatch(ref)
        if match:
            return None, [ref.lower()]
        return None, []


# ------------------------------------------------------------------ the block lines

def _parts(line: str) -> list[str]:
    return [p.strip() for p in re.split(r"[；;]", line) if p.strip()]


def _list(value: str) -> list[str]:
    """``a、b（x、y）、c`` -> [a, b（x、y）, c]: split on 、 outside brackets."""
    items, depth, cur = [], 0, ""
    for ch in value:
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(0, depth - 1)
        if ch in "、," and depth == 0:
            if cur.strip():
                items.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        items.append(cur.strip())
    return items


def parse_finding(line: str) -> dict:
    """``E2 — 近似；相关：a、b；不相关：x（为什么）；搜过：w、v``."""
    head, rest = _split_basis(line)
    parts = _parts(rest) if rest else _parts(head)[1:]
    ids = _ITEM.findall(head)
    found = {"item": ids[0] if ids else None, "verdict": None, "related": [], "unrelated": [],
             "searched": [], "note": []}
    for part in ([rest.split("；")[0]] if rest else []) + parts:
        key, sep, value = part.partition("：")
        if not sep:
            key, sep, value = part.partition(":")
        key = key.strip()
        if key == "相关":
            found["related"] = _list(value)
        elif key == "不相关":
            found["unrelated"] = _list(value)
        elif key == "搜过":
            found["searched"] = _list(value)
        elif found["verdict"] is None and part.strip() in VERDICTS:
            found["verdict"] = part.strip()
        elif part not in found["note"] and not sep:
            found["note"].append(part)
    if found["verdict"] is None:
        word = next((v for v in VERDICTS if v in head + rest[:6]), None)
        found["verdict"] = word
    found["note"] = [n for n in found["note"] if n not in VERDICTS]
    return found


def _origin(basis: str) -> tuple[str, str | None]:
    text = basis.strip()
    for lead, group in ORIGINS:
        if text.startswith(lead):
            return group, (_ITEM.findall(text[:12]) or [None])[0]
    return "没写来由", (_ITEM.findall(text) or [None])[0]


def _pair(line: str) -> dict:
    head, basis = _split_basis(line)
    return {"what": head, "why": basis}


# ------------------------------------------------------------------ build

def build(events, block: dict | None, answer: str, sql: str | None, check: dict | None, state,
          asks: list[dict] | None = None) -> dict | None:
    """The four-step view, or None when the run has neither a plan nor any new block line
    (an answer written in the older format keeps the older view). ``asks``: the SQL of the
    message's other asks (``memory.apply_turn``); the plan and the block's findings cover
    every ask, so their tables, placeholders and check errors count too."""
    asks = asks or []
    block = block or {}
    calls = _calls(events)
    plan = plan_of(events)
    new_lines = any(block.get(k) for k in ("findings", "choices", "takes", "calcs", "without", "elements"))
    if plan is None and not new_lines:
        return None
    catalog = _Catalog(state)
    items = _items(plan, block)
    block_text = "\n".join(str(v) for k in ("findings", "choices", "unchosen", "takes", "calcs",
                                             "conditions", "without", "tables")
                           for v in (block.get(k) or []))
    findings = {}
    for line in block.get("findings") or []:
        found = parse_finding(line)
        if found["item"]:
            findings[found["item"]] = found

    # step 2: per item, what was found and what came back but was never mentioned
    found_view = []
    searches = [c for c in calls if c["tool"] == "search_catalog" and c["ok"]]
    for item in items:
        found = findings.get(item["id"]) or {"verdict": None, "related": [], "unrelated": [],
                                             "searched": [], "note": []}
        related, shown = [], set()
        for ref in found["related"]:
            obj = _OBJECT.search(ref) or _TABLE_COL.search(ref)
            name, columns = catalog.resolve(obj.group(0)) if obj else (None, [])
            key = (name or ref, tuple(columns))
            if key in shown or (name is None and columns and any(columns[0] in r["columns"] for r in related)):
                continue  # the same object, or a column an object above already names
            shown.add(key)
            related.append({"text": ref, "name": name, "columns": columns[:6], "more": max(0, len(columns) - 6),
                            "id": obj.group(0) if obj and name else None})
        unrelated = []
        for ref in found["unrelated"]:
            obj = _OBJECT.search(ref)
            name = catalog.resolve(obj.group(0))[0] if obj else None
            why = re.search(r"[（(](.*)[）)]\s*$", ref)
            unrelated.append({"text": ref, "name": name, "why": why.group(1) if why else None})
        mine = [c for c in searches if c["item"] == item["id"]] or \
               [c for c in searches if c["item"] is None and _about(c["input"].get("text"), item)]
        known = [catalog.resolve(m.group(0))[0] or "" for ref in found["related"] + found["unrelated"]
                 for m in [_OBJECT.search(ref)] if m]
        known = [k for k in known if k]
        missed: dict = {}
        for call in mine:
            for rank, hit in enumerate(call["data"].get("hits") or []):
                ident = str(hit.get("id") or "")
                if hit.get("kind") not in MISSED_KINDS or not ident:
                    continue
                name = str(hit.get("name") or "")
                if ident in block_text or (name and name in block_text):
                    continue
                if name and any(name.startswith(k) or k.startswith(name) for k in known):
                    continue  # another record of something already named
                entry = missed.setdefault(ident, {"id": ident, "name": name, "where": hit.get("where"),
                                                  "call": call["n"], "times": 0, "rank": rank})
                entry["times"] += 1
                entry["rank"] = min(entry["rank"], rank)
        # what came back most often, then highest, across this item's searches
        ranked = sorted(missed.values(), key=lambda e: (-e["times"], e["rank"], e["call"]))
        found_view.append({"item": item["id"], "verdict": found["verdict"], "related": related,
                           "unrelated": unrelated, "searched": found["searched"] or item.get("terms") or [],
                           "note": found["note"], "missed": ranked[:MISSED_PER_ITEM],
                           "calls": len(mine)})

    # step 3: requirements x candidate tables, filled from the catalog
    sql_tables = [str(t.get("table") if isinstance(t, dict) else t).lower()
                  for result in [check, *(ask.get("check") for ask in asks)]
                  for t in (result or {}).get("tables") or []]
    chosen = [_TABLE.search(c).group(1).lower() for c in block.get("choices") or [] if _TABLE.search(c)]
    chosen = chosen or [t for t in sql_tables if t]
    unchosen = [_TABLE.search(c).group(1).lower() for c in block.get("unchosen") or [] if _TABLE.search(c)]
    carriers: dict = {}
    for view in found_view:
        for rel in view["related"]:
            for column in rel["columns"]:
                table = column.rsplit(".", 1)[0]
                carriers.setdefault(table, set()).add(view["item"])
    candidates = list(dict.fromkeys(chosen + unchosen))
    for table, _ in sorted(carriers.items(), key=lambda kv: -len(kv[1])):
        if len(candidates) >= MAX_CANDIDATES:
            break
        if table not in candidates:
            candidates.append(table)
    tables = []
    for table in candidates:
        own = catalog.columns_of(table)
        cells = {}
        for view in found_view:
            columns = [c.rsplit(".", 1)[1] for rel in view["related"] for c in rel["columns"]
                       if c.rsplit(".", 1)[0] == table]
            anywhere = any(rel["columns"] for rel in view["related"])
            cells[view["item"]] = sorted(set(columns)) if anywhere else None
        measure = [rel for view, item in zip(found_view, items) if item["category"] == "度量"
                   for rel in view["related"]]
        additivity = next((catalog.objects.get(_object_id(r["text"]), {}).get("additivity")
                           for r in measure if any(c.rsplit(".", 1)[0] == table for c in r["columns"])), None)
        tables.append({"table": table, "label": catalog.label(table), "chosen": table in chosen,
                       "known": bool(own) or table in catalog.reps or table in catalog.reports, "cells": cells,
                       "facts": {**catalog.facts(table), "additivity": additivity}})
    choice = {"tables": tables,
              "reasons": [_pair(c) for c in block.get("choices") or []],
              "unchosen": [_pair(c) for c in block.get("unchosen") or []]}

    # step 4: table, fields, calculation, conditions by why they are there
    groups: dict = {}
    for line in block.get("conditions") or []:
        head, basis = _split_basis(line)
        group, item = _origin(basis)
        groups.setdefault(group, []).append({"what": head, "why": basis, "item": item})
    method = {"tables": [_pair(c) for c in block.get("choices") or []] or [{"what": t, "why": ""} for t in sql_tables],
              "joins": list(block.get("joins") or []),
              "takes": [_pair(c) for c in block.get("takes") or []],
              "calcs": [_pair(c) for c in block.get("calcs") or []],
              "conditions": [{"group": g, "lines": groups[g]} for g in
                             ("问题要求的", "口径规则要求的", "取数需要的", "模型的假设", "没写来由") if g in groups],
              "without": [_pair(c) for c in block.get("without") or []],
              "assumptions": list(block.get("params") or [])}

    view = {"plan": _plan_view(plan, block, items), "found": found_view, "choice": choice, "method": method,
            "searches": len([c for c in calls if c["tool"] in ("search_catalog", "query_catalog", "catalog_context")]),
            "untagged": len([c for c in calls if c["tool"] in ("search_catalog", "query_catalog", "catalog_context")
                             and c["item"] is None])}
    view["verdict"] = _verdict(view, items, check, sql, block, asks)
    view["format"] = _format(plan, block, items, findings, sql)
    return view




def _items(plan: dict | None, block: dict) -> list[dict]:
    items = []
    for item in (plan or {}).get("items") or []:
        if isinstance(item, dict) and item.get("id"):
            items.append({"id": str(item["id"]), "category": str(item.get("category") or ""),
                          "phrase": str(item.get("phrase") or ""), "find": str(item.get("find") or ""),
                          "terms": [str(t) for t in item.get("terms") or []], "carry": item.get("carry")})
    if not items:
        for line in block.get("elements") or []:
            parts = [p.strip() for p in line.split("｜")]
            if len(parts) >= 4:
                items.append({"id": parts[0], "category": parts[1], "phrase": parts[2], "find": parts[3],
                              "terms": _list(parts[4]) if len(parts) > 4 else [],
                              "carry": parts[5] if len(parts) > 5 else None})
    return items


def _plan_view(plan: dict | None, block: dict, items: list) -> dict:
    kind = (plan or {}).get("kind")
    approach = (plan or {}).get("approach")
    if plan is None and block.get("approach"):
        first, _, rest = block["approach"].partition("；")
        kind, approach = (first.strip(), rest.strip()) if rest else (None, first.strip())
    return {"kind": kind, "approach": approach, "items": items, "from": "plan" if plan else "block"}


def _about(text, item: dict) -> bool:
    text = str(text or "").lower()
    words = [item.get("phrase") or ""] + list(item.get("terms") or [])
    return any(len(w) >= 2 and w.lower() in text for w in words)


def _stops(owner: str, check: dict) -> list[dict]:
    """Why one checked SQL cannot run as it is: a placeholder with no value behind it or on a
    column the table does not have, a parameter nobody replaced, and check errors."""
    stop = []
    for holder in check.get("placeholders") or []:
        if _missing_column(check, holder):
            stop.append({"text": f"{owner}还没定：" + _short(holder.get("text"), 60),
                         "effect": "占位列表里没有，查询会报错"})
        elif _unfilled(check, holder):
            stop.append({"text": f"{owner}还没定：" + _short(holder.get("text"), 60),
                         "effect": "填上取值之前取不到行（写成排除时是没有排除）"})
    for finding in check.get("findings") or []:
        if finding.get("rule") == "unreplaced_parameter":
            values = list(dict.fromkeys(p["value"] for p in finding.get("parameters") or []))
            stop.append({"text": f"{owner}还有没替换的参数：" + _short("、".join(values), 60),
                         "effect": "换成具体值之前取不到行，或直接报错"})
    for finding in check.get("findings") or []:
        if finding.get("severity") == "error" and not any(
                finding.get("column") == h.get("column") for h in check.get("placeholders") or []):
            stop.append({"text": owner + _short(finding.get("message"), 80), "effect": "查询会报错"})
    return stop


def _assumed(owner: str, check: dict) -> list[dict]:
    """The placeholders followed by a real value: the SQL runs, on an assumption."""
    return [{"text": f"{owner}按假设写的：" + _short(holder.get("text"), 60),
             "effect": "不是这样的话，要改这一处，数会变"}
            for holder in check.get("placeholders") or []
            if not _missing_column(check, holder) and not _unfilled(check, holder)]


def _verdict(view: dict, items: list, check: dict | None, sql: str | None, block: dict,
             asks: list[dict]) -> dict:
    """The closing line: can the SQL run as it is, what is still open, what it does to the
    number. Fixed order: a placeholder left without a value, an unreplaced parameter or a
    check error stops it; a placeholder written with an assumed value, an item found only
    approximately or not at all, a sum over a table whose rows are not proven unique, or a
    question waiting for the asker asks for a confirmation. With several asks each line says
    whose SQL it is about."""
    confirm: list = []
    checked = [("当前版：" if asks else "", check or {})]
    checked += [(f"#{ask['topic']} {ask['topic_name']}：", ask.get("check") or {}) for ask in asks]
    stops = [_stops(owner, result) for owner, result in checked]
    stop = [line for lines in stops for line in lines]
    confirm += [line for owner, result in checked for line in _assumed(owner, result)]
    held = any(result.get("placeholders") for _, result in checked)
    sql = "\n".join(text for text in [sql, *(ask.get("sql") for ask in asks)] if text)
    if sql:
        for found, item in zip(view["found"], items):
            if item["category"] in ("口径偏好",):
                continue
            if found["verdict"] == "近似":
                # which object the answer used is in step 2; the first related one is not always it
                confirm.append({"item": item["id"], "text": f"「{item['phrase']}」目录里没有完全对得上的，答案用了近似的做法（见第 2 步 {item['id']}）",
                                "effect": "对应错了，数就不对"})
            elif found["verdict"] == "没找到" and not held:
                # with a placeholder in the SQL, the placeholder line above already says it
                confirm.append({"item": item["id"], "text": f"「{item['phrase']}」目录里没找到",
                                "effect": "查询没有按它处理"})
        if _SUM.search(sql):
            for table in view["choice"]["tables"]:
                facts = table["facts"]
                if table["chosen"] and (facts.get("unique") == "唯一性未证明" or facts.get("additivity") == "semi_additive"):
                    why = "，".join(x for x in (facts.get("row") and f"一行是{_strip_row(facts['row'])}",
                                                facts.get("unique") if facts.get("unique") == "唯一性未证明" else None,
                                                "度量是半可加的" if facts.get("additivity") == "semi_additive" else None) if x)
                    confirm.append({"text": f"对「{table['label']}」直接求和：{why}", "effect": "同一笔重复时合计偏大"})
    waiting = bool(block.get("open_question"))  # the question card above the steps asks it
    if stop:
        level, head = "stop", "不能直接跑" if all(stops) else "有的 SQL 不能直接跑"
    elif confirm:
        level, head = "confirm", f"能跑，先确认 {len(confirm)} 处"
    elif waiting:
        level, head = "confirm", "能跑，先回答上面那个问题"
    else:
        level, head = "ok", "能跑，没有留空的地方"
    if not sql:
        level, head = "none", "这次没有写 SQL"
        if view["plan"].get("kind") == CLARIFY_FIRST and waiting:
            level, head = "confirm", "先回答上面这个问题"
    if waiting and level != "none":
        head += "（上面还有一个问题等你回答）" if level != "confirm" or confirm else ""
    return {"level": level, "head": head, "stop": stop, "confirm": confirm}


def _format(plan, block: dict, items: list, findings: dict, sql: str | None) -> list[str]:
    missing = []
    if plan is None:
        missing.append("没有先写思路（plan）")
    if items and len(findings) < len(items):
        missing.append(f"{len(items) - len(findings)} 项没写「发现」")
    if sql and not block.get("choices"):
        missing.append("没写「选表」")
    if sql and block.get("conditions") and any(
            _origin(_split_basis(c)[1])[0] == "没写来由" for c in block["conditions"]):
        missing.append("有条件没写来由")
    return missing


def _missing_column(check: dict, holder: dict) -> bool:
    return any(f.get("rule") == "unknown_column" and f.get("column") == holder.get("column")
               for f in check.get("findings") or [])


def _unfilled(check: dict, holder: dict) -> bool:
    """Whether the placeholder's column is still compared with the filler, no value of it."""
    column = holder.get("column") or str(holder.get("written") or "").rpartition(".")[2]
    return any(f.get("rule") == "placeholder_value_compared"
               and str(f.get("column") or "").lower() == column.lower()
               and holder.get("table") in (None, f.get("table"))
               and f.get("statement") == holder.get("statement")
               for f in check.get("findings") or [])


def _strip_row(text: str) -> str:
    return re.sub(r"^一行是[：:]?\s*", "", text or "")


def _short(text, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"
