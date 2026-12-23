"""``choose``: the agent says, before checking its SQL, what it uses for each plan item and which
candidates it looked at; the service places each candidate on tables and answers with what the
choice may have missed (design: dev-notes/plans/ask-process-review/m3-v3.md).

Only filter items are checked. For one whose verdict is not 找到 it lists, candidate by
candidate, a candidate the agent set aside (not for its meaning) that sits on a table it did not
choose, whose column no chosen table has, where the measure also is -- a measure candidate on
that table, or a column of the same name. When no such table holds the measure, it searches the
measure item's words on the candidates' tables (the reverse direction). It reads the catalog
only, and never decides: each line is a lead.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from scope_lineage.render.catalog_view import CatalogView
from scope_lineage.render.report_context import report_columns

__all__ = ["CANDIDATE_STATUSES", "VERDICTS", "check_choice", "ref_columns"]

VERDICTS = ("找到", "近似", "没找到")
CANDIDATE_STATUSES = ("近似", "不在所选表上", "含义不对", "其他")
MEASURE_CATEGORIES = ("度量", "数什么")
CHECKED_CATEGORIES = ("筛选",)
REVERSE_HITS = 3
_TABLE_COLUMN = re.compile(r"[A-Za-z_]\w*\.[A-Za-z_]\w*\.[A-Za-z_]\w*")


_TABLE = re.compile(r"[A-Za-z_]\w*\.[A-Za-z_]\w*")
_NOTE = re.compile(r"[（(][^（）()]*[）)]\s*$")
_CALL = re.compile(r"^[A-Za-z_]\w*\s*\((?:\s*DISTINCT\s+)?([^()]*)\)$", re.IGNORECASE)
_PATH_PREFIX = re.compile(r"^(?:db|id):(?=[A-Za-z_]\w*\.[A-Za-z_]\w*)")


def clean_ref(ref) -> str:
    """A reference as the agent wrote it, without what is not the reference: a trailing note in
    parentheses, an aggregate around a column (``SUM(t.c)``), a ``db:`` prefix on a path."""
    ref = str(ref or "").strip()
    while _NOTE.search(ref) and not _CALL.match(ref):
        ref = _NOTE.sub("", ref).strip()
    call = _CALL.match(ref)
    if call:
        ref = call.group(1).strip()
    return _PATH_PREFIX.sub("", ref)


def is_table(ref) -> bool:
    return bool(_TABLE.fullmatch(clean_ref(ref)))


def ref_columns(view: CatalogView, ref: str) -> set[tuple[str, str]]:
    """``(table, column)`` pairs a catalog reference sits on; empty when it names none."""
    ref = clean_ref(ref)
    if _TABLE_COLUMN.fullmatch(ref):
        table, column = ref.rsplit(".", 1)
        return {(table.lower(), column.lower())}
    found: set[tuple[str, str]] = set()
    if ref.startswith(("attr:", "id:")):
        found = {(rep["table"], binding["column"]) for rep, binding in view.bindings_of(ref)}
        for spelling in (view.identifiers.get(ref) or {}).get("spellings") or []:
            if spelling.get("table") and spelling.get("column"):
                found.add((spelling["table"], spelling["column"]))
        found |= {(report["table"], d["column"]) for report in view.reports.values()
                  for each in report["views"] for d in each["dimensions"] if d.get("ref") == ref}
    elif ref.startswith("metric:"):
        metric = next((m for m in view.metrics if m.get("id") == ref), None) or {}
        found = {tuple(e.rsplit(".", 1)) for e in metric.get("evidence") or []
                 if isinstance(e, str) and e.count(".") >= 2}
        if not found and metric.get("measure"):
            found = {(rep["table"], binding["column"]) for rep, binding in view.bindings_of(metric["measure"])}
        found |= {(report["table"], measure["column"]) for report, measure in view.report_columns_of(ref)}
    elif ref.startswith("code:"):
        found = {(rep["table"], binding["column"]) for rep, binding in view.columns_translated_by(ref)}
        for attribute in view.attributes_coded_by(ref):
            found |= {(rep["table"], binding["column"]) for rep, binding in view.bindings_of(attribute["id"])}
    return {(table.lower(), column.lower()) for table, column in found}


class _Places:
    """The catalog's columns, by reference and by name, with a cache."""

    def __init__(self, view: CatalogView) -> None:
        self.view = view
        self.cache: dict[str, set] = {}
        self.on_table: dict[str, set] = {}
        for rep in view.representations.values():
            for binding in rep.get("bindings") or []:
                self.on_table.setdefault(binding["column"].lower(), set()).add(rep["table"].lower())
        for table, report in view.reports.items():
            for column in report_columns(report):
                self.on_table.setdefault(column.lower(), set()).add(table)

    def of(self, ref) -> set:
        ref = str(ref or "")
        if ref not in self.cache:
            self.cache[ref] = ref_columns(self.view, ref)
        return self.cache[ref]


def check_choice(view: CatalogView, search: Callable, plan_items: list[dict], choice: Mapping) -> tuple[str, dict]:
    """``(text for the agent, data for the page)``. ``search(text, kinds, limit, tables)``
    returns a search result dict (``hits``). ``plan_items`` are the plan's items."""
    by_id = {item["id"]: item for item in plan_items}
    entries = {entry["item"]: entry for entry in choice.get("items") or []}
    chosen = {str(t.get("table") or "").lower() for t in choice.get("tables") or [] if t.get("table")}
    places = _Places(view)
    measure, words = _measure(places, by_id, entries)
    lines: list[str] = []
    data: dict = {"items": {}, "unknown_refs": []}
    for item_id, entry in entries.items():
        refs = list(entry.get("use") or []) + [c.get("ref") for c in entry.get("candidates") or []]
        data["unknown_refs"] += [r for r in refs if r and r != "沿用" and not is_table(r) and not places.of(r)]
        if (by_id.get(item_id) or {}).get("category") in CHECKED_CATEGORIES:
            data["items"][item_id] = _check_filter(places, search, item_id, entry, chosen, measure, words, lines)
    if data["unknown_refs"]:
        lines.append("目录里找不到这些引用：" + "、".join(dict.fromkeys(data["unknown_refs"])) + "。")
    head = "已记下各项的取舍。"
    if lines:
        text = head + "下面是按目录核对出的线索（只是线索，要不要换由你判断，换了在答案里说为什么）：\n" + "\n".join(lines)
    else:
        text = head + "按目录核对没有发现要再看的地方。"
    return text, data


def _measure(places: _Places, by_id: Mapping, entries: Mapping) -> tuple[set, list[str]]:
    """The measure items' columns (what they use and every candidate not rejected for its
    meaning) and their words."""
    measure: set = set()
    words: list[str] = []
    for item_id, entry in entries.items():
        item = by_id.get(item_id) or {}
        if item.get("category") not in MEASURE_CATEGORIES:
            continue
        for ref in entry.get("use") or []:
            measure |= places.of(ref)
        for cand in entry.get("candidates") or []:
            if cand.get("status") != "含义不对":
                measure |= places.of(cand.get("ref"))
        words.append(item.get("phrase") or "")
    return measure, words


def _check_filter(places: _Places, search: Callable, item_id: str, entry: Mapping, chosen: set,
                  measure: set, words: list[str], lines: list[str]) -> dict:
    used = set().union(*(places.of(r) for r in entry.get("use") or [] if r != "沿用"))
    result: dict = {"verdict": entry.get("verdict"), "off_chosen": [], "pointers": [], "reverse": []}
    off = sorted(f"{t}.{c}" for t, c in used if chosen and t not in chosen)
    if off:
        result["off_chosen"] = off
        lines.append(f"{item_id}：用的 {'、'.join(off)} 不在所选的表上。")
    if entry.get("verdict") == "找到":
        result["suppressed"] = True
        return result
    measure_tables = {t for t, _ in measure}
    measure_names = {c for _, c in measure}
    homeless: set[str] = set()
    for cand in entry.get("candidates") or []:
        ref = cand.get("ref")
        where = places.of(ref)
        if cand.get("status") == "含义不对" or not ref or any(t in chosen for t, _ in where):
            continue  # rejected for its meaning, or already on a chosen table
        for table, column in sorted(where):
            same = table not in measure_tables
            holds = (sorted(n for n in measure_names if table in places.on_table.get(n, ())) if same
                     else sorted(c for t, c in measure if t == table))
            if holds:
                result["pointers"].append({"candidate": ref, "table": table, "column": column,
                                           "measure": holds, "same_name": same})
            else:
                homeless.add(table)
    for p in result["pointers"]:
        note = "（同名列，目录未证明同义）" if p["same_name"] else ""
        lines.append(f"{item_id}：候选 {p['candidate']} 在 {p['table']}.{p['column']} 上；"
                     f"这张表上也有度量的列 {'、'.join(p['measure'])}{note}。")
    if homeless and words and not result["pointers"]:
        hits = search(" ".join(words), ["metric", "attribute"], REVERSE_HITS, sorted(homeless))["hits"]
        result["reverse"] = [{"id": h["id"], "name": h.get("name"), "where": h.get("where")} for h in hits]
        if hits:
            lines.append(f"{item_id}：候选所在的表（{'、'.join(sorted(homeless))}）上没有度量的候选；"
                         f"在这些表里搜「{' '.join(words)}」：")
            lines += [f"  - {h['id']} {h.get('name') or ''}（在：{h.get('where') or ''}）" for h in hits]
    return result
