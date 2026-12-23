"""The process view of one answered question: how the answer was reached, step by step, in
words a reader follows -- built by code from the run's events and the final answer, never by
the model.

Every tool call is one step with four parts:

- ``purpose`` -- what the step is for: a fixed sentence by tool (and query kind), followed by
  the model's own words when it wrote a line before the call;
- ``did`` -- the call in plain words ("在目录里搜「…」，只看属性");
- ``got`` -- what came back, summarised (hits, the tables' grain / partition / rules /
  open questions, check findings), never the raw output;
- ``used`` -- how the result shows in the final answer, judged by code: a table read by the
  final SQL, a column named in it, a rule / constraint / question id the answer cites, a
  partition filtered to one value, a check finding gone in the next check. Each item is
  ``{"mark": "used" | "unused" | "info", "text"}``; what was not used is said plainly, with
  no guess why.

Steps keep their order and carry a phase -- 找候选 (search, query), 读表 (context), 写 SQL
并检查 (check), 回看 (recall) -- and consecutive steps of one phase form a group. ``summary``
is one sentence over the whole run. Nothing here reads the catalog: it works on what the
events carry (``ToolBox`` puts the hits, the tables' facts and the findings in them).
"""

from __future__ import annotations

import re
from typing import Iterable

__all__ = ["build_process", "describe_call"]

PHASES = {"search_catalog": "找候选", "query_catalog": "找候选", "catalog_context": "读表",
          "check_sql": "写 SQL 并检查", "recall": "回看", "search_cases": "参考案例"}
KIND_TEXT = {"concept": "概念", "metric": "指标", "attribute": "属性", "identifier": "标识",
             "code_set": "码值集", "table": "表", "column": "列", "related": "相邻概念",
             "carriers": "带这个标识的表", "scope": "范围", "readers": "读这张表的表"}
QUERY_PURPOSE = {
    "table": "看这张表在目录里登记了什么",
    "column": "看这一列在目录里绑定的是什么",
    "attribute": "看这个属性的定义、码值和落在哪些列",
    "concept": "看这个概念的定义和它的表",
    "identifier": "看这个标识指什么、落在哪些表",
    "readers": "找哪些表读这张表（影响面）",
    "value": "看这个取值写在哪些列里、读到过没有",
    "scope": "找哪些表写了这类过滤（有效记录、删除、去重、分区）",
}
PURPOSE = {
    "search_catalog": "从问题里的词，找目录里对应的表、指标、属性",
    "catalog_context": "读这些表的粒度、分区、规则和待确认问题，决定 SQL 怎么写条件",
    "check_sql": "对照目录检查写好的 SQL",
    "recall": "取回这个对话里之前某一轮的回答",
    "search_cases": "找别的对话里被标为「已确认」或「有用」的相近问题，当线索",
}
MAX_LISTED = 5
_ID_PATTERN = r"(?<![\w:.]){}(?![\w])"


def build_process(events: Iterable[dict], answer: str, sql: str | None, sql_tables: Iterable[str]) -> dict:
    """``{summary, phases: [{title, steps: [...]}]}`` for the run's ``events``, judged against
    the final ``answer`` text, its ``sql`` and the tables that SQL reads."""
    answer = answer or ""
    sql_text = sql or ""
    read = {str(t).lower() for t in sql_tables or []}
    steps = _steps(list(events))
    checks = [s for s in steps if s["tool"] == "check_sql"]
    seen: set = set()
    for step in steps:
        step["used"] = _used(step, answer, sql_text, read, checks, seen)
    summary = _summary(steps, read)
    phases: list[dict] = []
    for step in steps:
        if phases and phases[-1]["title"] == step["phase"]:
            phases[-1]["steps"].append(step)
        else:
            phases.append({"title": step["phase"], "steps": [step]})
    for step in steps:
        step.pop("_data", None)
        step.pop("_input", None)
    return {"summary": summary, "phases": phases}


# ------------------------------------------------------------------ steps


def _steps(events: list[dict]) -> list[dict]:
    steps, by_id, note, searched = [], {}, "", 0
    for event in events:
        kind = event.get("type")
        if kind == "turn":
            note = str(event.get("text") or "").strip()
        elif kind == "tool_call":
            name = event.get("name")
            purpose = _purpose(name, event.get("input") or {}, note)
            if name == "search_catalog":
                searched += 1
                if searched > 1 and not note:
                    purpose = "前面的检索没找全，换个说法或换个范围再找"
            step = {"n": len(steps) + 1, "tool": name, "phase": PHASES.get(name, "其他"),
                    "purpose": purpose,
                    "did": _did(name, event.get("input") or {}), "got": [], "used": [],
                    "ok": None, "_input": event.get("input") or {}, "_data": {}}
            note = ""
            steps.append(step)
            by_id[event.get("id")] = step
        elif kind == "tool_result" and event.get("id") in by_id:
            step = by_id[event["id"]]
            step["ok"] = bool(event.get("ok"))
            step["_data"] = event.get("data") or {}
            step["got"] = (_got(step["tool"], step["_input"], step["_data"]) if step["ok"]
                           else [f"工具出错：{event.get('error') or '没有说明'}"])
    for number, step in enumerate([s for s in steps if s["tool"] == "check_sql"], start=1):
        step["round"] = number
        step["did"] = f"检查第 {number} 次写出的 SQL"
    return steps


def _purpose(name: str, args: dict, note: str) -> str:
    base = QUERY_PURPOSE.get(args.get("kind"), "查一个目录对象的详情") if name == "query_catalog" \
        else PURPOSE.get(name, "调用工具")
    if note:
        return f"{base}。模型的说法：{_short(note, 160)}"
    return base


def describe_call(name: str, args: dict | None) -> str:
    """One line for a tool call as it happens: its phase and what it does."""
    return f"{PHASES.get(name, name)}：{_did(name, args or {})}"


def _did(name: str, args: dict) -> str:
    if name == "search_catalog":
        kinds = [KIND_TEXT.get(k, k) for k in args.get("kinds") or []]
        return f"在目录里搜「{args.get('text', '')}」" + (f"，只看{'、'.join(kinds)}" if kinds else "")
    if name == "query_catalog":
        return f"查{KIND_TEXT.get(args.get('kind'), args.get('kind') or '')}「{args.get('term', '')}」"
    if name == "catalog_context":
        tables = [str(t) for t in args.get("tables") or []]
        columns = list(args.get("columns") or []) + [
            c.strip() for v in args.get("columns_of_table") or [] for c in str(v).split(",") if c.strip()]
        parts = [f"取 {len(tables)} 张表的取数包：{'、'.join(tables)}"] if tables else ["取取数包"]
        if columns:
            parts.append(f"只看 {len(columns)} 个列")
        if args.get("concepts"):
            parts.append(f"连同概念或指标：{'、'.join(map(str, args['concepts']))}")
        if args.get("brief"):
            parts.append("简要版")
        return "；".join(parts)
    if name == "recall":
        if args.get("turn"):
            return f"取回第 {args['turn']} 轮的回答"
        return f"取回话题 #{args.get('topic')} 的第 {args.get('version') or '最新'} 版 SQL"
    if name == "search_cases":
        return f"找相近的参考案例：{_short(args.get('text'), 60)}"
    return name or "调用工具"


def _got(name: str, args: dict, data: dict) -> list[str]:
    lines: list[str] = []
    if data.get("note"):
        lines.append(str(data["note"]).strip("（）"))
    if name == "search_catalog":
        hits = data.get("hits") or []
        if not hits:
            return lines + ["没有命中"]
        lines.append(f"命中 {len(hits)} 条，前几条：")
        lines += [f"{KIND_TEXT.get(h.get('kind'), h.get('kind'))}「{h.get('name')}」"
                  + (f"（{h.get('id')}）" if h.get("id") != h.get("name") else "")
                  + (f"，在 {_where(h)}" if _where(h) else "") for h in hits[:MAX_LISTED]]
        return lines
    if name == "query_catalog":
        matches = [_match(m) for m in data.get("matches") or []]
        if data.get("resolved"):
            lines.append(f"原样查不到，按 {data['resolved'].get('term')} 查到")
        if not matches:
            near = data.get("nearest") or []
            return lines + ["查不到" + (f"；最像的是：{'、'.join(n.get('id', '') for n in near)}" if near else "")]
        return lines + [f"查到 {len(matches)} 个：" + "、".join(
            str(m.get("name") or m.get("id") or m.get("table")) for m in matches[:MAX_LISTED])]
    if name == "catalog_context":
        for fact in data.get("facts") or []:
            lines.append(_table_fact(fact))
        for missing in data.get("missing") or []:
            lines.append(f"没找到：{missing}")
        columns = [str(c).rpartition(".")[2] for c in data.get("columns") or []]
        if columns:
            lines.append(f"取到 {len(columns)} 个列的说明：{'、'.join(columns)}")
        concepts = [str(c) for c in data.get("concepts") or [] if c]
        if concepts:
            lines.append(f"取到概念或指标的说明：{'、'.join(concepts)}（定义、它的表、指标和约束）")
        if not lines:
            lines.append("取到：" + "、".join(map(str, data.get("tables") or [])))
        return lines
    if name == "check_sql":
        lines.append(f"错误 {data.get('errors', 0)}，警告 {data.get('warnings', 0)}")
        lines += [f"{f.get('rule')}：{_short(f.get('message'), 120)}" for f in data.get("findings") or []
                  if f.get("severity") in ("error", "warning")][:MAX_LISTED]
        return lines
    if name == "recall":
        return lines + ["取回了那一轮的问题、答案和 SQL"]
    if name == "search_cases":
        cases = data.get("cases") or []
        if not cases:
            return lines + ["没有相近的参考案例"]
        return lines + [f"找到 {len(cases)} 个：" + "；".join(
            f"「{_short(c.get('question'), 40)}」（{'已确认' if c.get('level') == 'confirmed' else '有用，未确认'}"
            + ("" if c.get("same_catalog") else "，目录已变") + "）" for c in cases)]
    return lines


_ROW_LEAD = re.compile(r"^(?:在每个\s*\w+\s*分区内[，,]\s*)?一行是[：:]?\s*")


def _table_fact(fact: dict) -> str:
    row = _ROW_LEAD.sub("", str(fact.get("row") or "").strip()) or "（没写）"
    parts = [f"{fact.get('table')}" + ("（源表，语料里没有解析到写入它的任务）" if fact.get("source") else "")
             + f"：一行是{_short(row, 60)}"]
    partition = fact.get("partition") or {}
    if partition.get("reading") == "full_copy":
        shape = (partition.get("format") or {}).get("shape")
        parts.append("每个分区一份全量，只取一个分区" + (f"（格式 {shape}）" if shape else ""))
    elif partition.get("reading") == "write_batch":
        parts.append("分区是写入批次，按事件时间过滤")
    if fact.get("rules"):
        parts.append(f"规则 {len(fact['rules'])} 条")
    if fact.get("constraints"):
        parts.append(f"约束 {'、'.join(fact['constraints'])}")
    if fact.get("questions"):
        parts.append("待确认 " + "、".join(q.get("id", "") for q in fact["questions"]))
    return "；".join(parts)


def _match(match) -> dict:
    """A query match as the tool reports it: an id or table name (a string), or a dict."""
    if isinstance(match, dict):
        return match
    text = str(match)
    return {"id": text} if ":" in text else {"table": text, "id": None}


def _where(hit: dict, limit: int | None = 2) -> str:
    where = str(hit.get("where") or "")
    places = where.split("；", 1)[1] if "；" in where else ""
    if limit is None or not places:
        return places
    items = places.split("、")
    return "、".join(items[:limit]) + (f" 等 {len(items)} 处" if len(items) > limit else "")


# ------------------------------------------------------------------ used


def _cited(answer: str, ident: str) -> bool:
    return bool(re.search(_ID_PATTERN.format(re.escape(ident)), answer))


def _used(step: dict, answer: str, sql: str, read: set, checks: list, seen: set) -> list[dict]:
    if not step.get("ok"):
        return []
    data, tool = step["_data"], step["tool"]
    if tool == "search_catalog":
        return _hits_used(data.get("hits") or [], answer, sql, read, seen)
    if tool == "query_catalog":
        matches = [_match(m) for m in data.get("matches") or []]
        used = [{"mark": "used", "text": f"{m.get('id') or m.get('table')}：答案里用到了"}
                for m in matches if (m.get("id") and _cited(answer, m["id"]))
                or str(m.get("table") or "").lower() in read]
        return used or ([{"mark": "unused", "text": "查到的内容答案里没有直接用到"}] if matches else [])
    if tool == "catalog_context":
        return _context_used(data, answer, sql, read)
    if tool == "check_sql":
        return _check_used(step, checks)
    return []


def _hits_used(hits: list, answer: str, sql: str, read: set, seen: set) -> list[dict]:
    used, unused, again = [], 0, 0
    for hit in hits:
        if hit.get("id") in seen:
            again += 1
            continue
        if hit.get("kind") == "table" and str(hit.get("id") or hit.get("name") or "").lower() in read:
            used.append({"mark": "used", "text": f"表「{hit.get('name')}」→ 最终 SQL 读了这张表"})
            seen.add(hit.get("id"))
            continue
        places = []
        for place in _where(hit, None).split("、"):
            table, _, column = place.strip().rpartition(".")
            if table.lower() in read and column and re.search(rf"\b{re.escape(column)}\b", sql):
                places.append(f"{table}.{column}")
        if places:
            used.append({"mark": "used", "text": f"「{hit.get('name')}」→ 最终 SQL 用了 {'、'.join(places)}"})
            seen.add(hit.get("id"))
        elif hit.get("id") and _cited(answer, hit["id"]):
            used.append({"mark": "used", "text": f"「{hit.get('name')}」→ 答案里引用了 {hit['id']}"})
            seen.add(hit.get("id"))
        else:
            unused += 1
    if again:
        used.append({"mark": "info", "text": f"{again} 条前面的步骤已经找到过"})
    if unused:
        used.append({"mark": "unused", "text": f"另外 {unused} 条这次没用上"})
    return used


def _context_used(data: dict, answer: str, sql: str, read: set) -> list[dict]:
    used: list[dict] = []
    for concept in [str(c) for c in data.get("concepts") or [] if c]:
        used.append({"mark": "used" if _cited(answer, concept) else "info",
                     "text": f"{concept}：" + ("答案里引用了" if _cited(answer, concept) else "答案里没有直接引用（读它是为了找表）")})
    columns_in_sql, columns_unused = [], []
    for name in data.get("columns") or []:
        table, _, column = str(name).rpartition(".")
        if table.lower() in read and re.search(rf"\b{re.escape(column)}\b", sql):
            columns_in_sql.append(column)
        else:
            columns_unused.append(column)
    if columns_in_sql:
        used.append({"mark": "used", "text": f"最终 SQL 用了这些列：{'、'.join(columns_in_sql)}"})
    if columns_unused:
        used.append({"mark": "unused", "text": f"没出现在最终 SQL 里的列：{'、'.join(columns_unused)}"})
    for fact in data.get("facts") or []:
        table = str(fact.get("table") or "")
        if table.lower() in read:
            used.append({"mark": "used", "text": f"{table}：用在最终 SQL 里"})
        else:
            used.append({"mark": "unused", "text": f"{table}：最终 SQL 没用这张表"})
            continue
        cited = [i for i in list(fact.get("rules") or []) + list(fact.get("constraints") or [])
                 + [q.get("id", "") for q in fact.get("questions") or []] if i and _cited(answer, i)]
        if cited:
            used.append({"mark": "used", "text": f"答案的依据或假设里引用了 {'、'.join(cited)}"})
        partition = fact.get("partition") or {}
        if partition.get("reading") == "full_copy":
            columns = partition.get("columns") or []
            if any(re.search(rf"\b{re.escape(c)}\s*(=|IN\b)", sql, re.IGNORECASE) for c in columns):
                used.append({"mark": "used", "text": f"「只取一个分区」→ SQL 只取了一个分区（{'、'.join(columns)}）"})
            elif columns:
                used.append({"mark": "unused", "text": f"「只取一个分区」→ 最终 SQL 里没看到按 {'、'.join(columns)} 取一个分区"})
    return used


def _check_used(step: dict, checks: list) -> list[dict]:
    findings = [f for f in step["_data"].get("findings") or [] if f.get("severity") in ("error", "warning")]
    later = [c for c in checks if c.get("round", 0) > step.get("round", 0)]
    if not findings:
        return [{"mark": "info", "text": "没有问题，SQL 按这一版给出" if not later else "没有问题"}]
    nxt = later[0]["_data"].get("findings") if later else None
    out = []
    for finding in findings:
        rule = finding.get("rule")
        if nxt is not None and all(f.get("rule") != rule for f in nxt):
            out.append({"mark": "used", "text": f"{rule}：下一次检查已经没有，说明改了"})
        elif later:
            out.append({"mark": "unused", "text": f"{rule}：下一次检查还在"})
        else:
            out.append({"mark": "unused", "text": f"{rule}：留在最终 SQL 里，看答案有没有说明理由"})
    return out


# ------------------------------------------------------------------ summary


def _summary(steps: list[dict], read: set) -> str:
    searches = [s for s in steps if s["tool"] in ("search_catalog", "query_catalog")]
    contexts = [s for s in steps if s["tool"] == "catalog_context"]
    checks = [s for s in steps if s["tool"] == "check_sql"]
    parts = []
    if searches:
        counts = [(sum(1 for s in searches if s["tool"] == tool), word)
                  for tool, word in (("search_catalog", "检索"), ("query_catalog", "查询"))]
        parts.append("先在目录里" + "、".join(f"{word} {n} 次" for n, word in counts if n) + "找候选")
    if contexts:
        tables: list = []
        for step in contexts:
            for fact in (step.get("_data") or {}).get("facts") or []:
                if fact.get("table") not in tables:
                    tables.append(fact.get("table"))
        parts.append(f"读了 {len(tables) or len(contexts)} 张表的取数包")
    if read:
        parts.append(f"最终 SQL 用了 {len(read)} 张表：{'、'.join(sorted(read))}")
    if checks:
        last = checks[-1].get("_data") or {}
        clean = not last.get("errors") and not last.get("warnings")
        parts.append(f"检查 {len(checks)} 次，" + ("最后一次没有问题" if clean else
                     f"最后一次还有错误 {last.get('errors', 0)}、警告 {last.get('warnings', 0)}"))
    return " → ".join(parts) if parts else "这一问没有调用目录工具。"


def _short(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
