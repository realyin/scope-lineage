"""What the browsing pages need beyond the catalog answers (W6): which attributes the
metrics use (the 「关键」 attributes of a concept page), the home page's featured concepts,
and, from the ask records, the tables and metrics answers used most and the marked answers
that used a concept's, a table's or a metric's tables (常见问法).

A turn's tables are the ones ``check_sql`` finds in its SQL (the server's own parse, in the
catalog); a turn without SQL falls back to the 「表」 lines of its block (the ``db.table`` before
each 「—」). A turn's metrics are the ``metric:`` ids its answer names. Only finished answers
count. Nothing here writes.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from scope_lineage.semantics.names import bare_table

from .ask import history_search

FEATURED_AUTO = 6
COMMON_LIMIT = 5
USAGE_LIMIT = 5
MARK_LEVELS = ("helpful", "confirmed")

_METRIC_ID = re.compile(r"metric:[A-Za-z0-9_.\-]+")
_TABLE_LINE = re.compile(r"([A-Za-z0-9_]+\.[A-Za-z0-9_]+)\s*[—-]")


class FeaturedFileError(Exception):
    """A --featured file the server refuses: ``message`` says why."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def read_featured(path: str) -> list[str]:
    """Concept ids, one per line (blank lines and ``#`` lines skipped) or a JSON array."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise FeaturedFileError(f"--featured: cannot read {path}: {error.strerror or error}") from None
    stripped = text.strip()
    if stripped.startswith("["):
        try:
            ids = json.loads(stripped)
        except json.JSONDecodeError as error:
            raise FeaturedFileError(f"--featured: {path} is not valid JSON: {error.msg}") from None
        if not all(isinstance(item, str) for item in ids):
            raise FeaturedFileError(f"--featured: {path} must list concept ids (strings)")
    else:
        ids = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    return list(dict.fromkeys(item.strip() for item in ids if item.strip()))


def metric_attributes(document: Mapping) -> list[str]:
    """The attribute ids some metric measures or groups by."""
    found: set[str] = set()
    for metric in document.get("metrics") or []:
        measure = metric.get("measure")
        if isinstance(measure, str) and measure.startswith("attr:"):
            found.add(measure)
        for dimension in metric.get("dimensions") or []:
            if isinstance(dimension, str) and dimension.startswith("attr:"):
                found.add(dimension)
    return sorted(found)


def state_attributes(document: Mapping) -> list[str]:
    """The attribute each concept's 状态 (``states.attribute``) is kept in."""
    found = set()
    for concept in document.get("concepts") or []:
        states = concept.get("states")
        if isinstance(states, Mapping) and isinstance(states.get("attribute"), str):
            found.add(states["attribute"])
    return sorted(found)


def featured(document: Mapping, ids: Optional[list[str]]) -> dict:
    """``{concepts, auto, unknown}``: the listed concepts (those the catalog has, in the
    file's order), or, with no list, the ``FEATURED_AUTO`` with the most relations
    (``auto`` true). ``unknown`` names listed ids the catalog does not have."""
    concepts = {c["id"]: c for c in document.get("concepts") or []}
    domains = {d["id"]: d.get("name") or d["id"] for d in document.get("domains") or []}

    def ref(concept_id: str) -> dict:
        concept = concepts[concept_id]
        domain = concept.get("domain")
        return {"id": concept_id, "name": concept.get("name") or concept_id, "kind": concept.get("kind"),
                "definition": concept.get("definition") or "",
                "domain": {"id": domain, "name": domains.get(domain, domain)} if domain else None}

    if ids:
        return {"concepts": [ref(i) for i in ids if i in concepts], "auto": False,
                "unknown": [i for i in ids if i not in concepts]}
    degree: Counter = Counter()
    for relation in document.get("relations") or []:
        for end in {relation.get("from"), relation.get("to")}:
            if end in concepts:
                degree[end] += 1
    for concept in concepts.values():
        if concept.get("player") in concepts:
            degree[concept["id"]] += 1
            degree[concept["player"]] += 1
    order = list(concepts)
    chosen = sorted(order, key=lambda i: (-degree[i], order.index(i)))[:FEATURED_AUTO]
    return {"concepts": [ref(i) for i in chosen], "auto": True, "unknown": []}


# ------------------------------------------------------------------ from the ask records

def finished_turns(documents: Iterable[Mapping]) -> list[tuple[str, str, dict]]:
    """``(conversation, title, turn)`` for every finished answer, in the stores' order."""
    found = []
    for document in documents:
        conversation = document.get("conversation")
        if not isinstance(conversation, str):
            continue
        title = str(document.get("title") or "")
        for record in document.get("turns") or []:
            if isinstance(record, dict) and record.get("status") == "done" and record.get("answer"):
                found.append((conversation, title, record))
    return found


def turn_tables(record: Mapping, check: Callable[[str], Mapping], cache: dict) -> list[str]:
    """The catalog tables a turn's SQL reads (``check``: SQL -> a check_sql answer), or, with
    no SQL, the tables its block's 「表」 lines name. Lower-cased ``db.table``; cached by run."""
    key = record.get("run")
    if key and key in cache:
        return cache[key]
    sql = history_search.turn_sql(dict(record))
    tables: list[str] = []
    if sql:
        try:
            answer = check(sql)
        except Exception:  # noqa: BLE001 -- a SQL the checker refuses still counts by its block
            answer = {}
        tables = [bare_table(item["table"]).lower() for item in answer.get("tables") or []
                  if isinstance(item, dict) and item.get("in_catalog") and item.get("table")]
    if not sql or not tables:
        block = record.get("block") if isinstance(record.get("block"), dict) else {}
        for line in block.get("tables") or []:
            for part in str(line).split("；"):
                match = _TABLE_LINE.search(part)
                if match:
                    tables.append(bare_table(match.group(1)).lower())
    tables = list(dict.fromkeys(tables))
    if key:
        cache[key] = tables
    return tables


def turn_metrics(record: Mapping) -> list[str]:
    return list(dict.fromkeys(_METRIC_ID.findall(str(record.get("answer") or ""))))


def usage(documents: Iterable[Mapping], check, cache: dict, names: Mapping[str, str]) -> dict:
    """``{answered, tables: [{table, count}], metrics: [{id, name, count}]}``: the
    ``USAGE_LIMIT`` tables and metrics finished answers used most (count desc, then first
    seen). A metric id the catalog does not have is left out."""
    turns = finished_turns(documents)
    tables: Counter = Counter()
    metrics: Counter = Counter()
    first: dict[str, int] = {}
    for index, (_, _, record) in enumerate(turns):
        for table in turn_tables(record, check, cache):
            tables[table] += 1
            first.setdefault(table, index)
        for metric in turn_metrics(record):
            if metric in names:
                metrics[metric] += 1
                first.setdefault(metric, index)
    order = lambda counter: sorted(counter, key=lambda k: (-counter[k], first[k]))[:USAGE_LIMIT]  # noqa: E731
    return {
        "answered": len(turns),
        "tables": [{"table": t, "count": tables[t]} for t in order(tables)],
        "metrics": [{"id": m, "name": names[m], "count": metrics[m]} for m in order(metrics)],
    }


def common_questions(documents: Iterable[Mapping], check, cache: dict, *,
                     tables: Optional[set[str]] = None, metric: Optional[str] = None,
                     limit: int = COMMON_LIMIT) -> list[dict]:
    """Marked (有用 / 已确认) finished answers that used one of ``tables`` or named ``metric``;
    confirmed first, then the newest."""
    wanted = {t.lower() for t in tables or set()}
    found = []
    for conversation, title, record in finished_turns(documents):
        mark = record.get("mark")
        if not isinstance(mark, dict) or mark.get("level") not in MARK_LEVELS:
            continue
        hit = bool(wanted & set(turn_tables(record, check, cache))) or \
            (metric is not None and metric in turn_metrics(record))
        if hit:
            found.append({"conversation": conversation, "title": title, "run": record.get("run"),
                          "turn": record.get("turn"), "question": record.get("question"),
                          "level": mark.get("level"), "at": mark.get("at") or record.get("finished") or ""})
    found.sort(key=lambda item: (item["level"] != "confirmed", _negated(item["at"])))
    return found[:limit]


def _negated(text: str) -> tuple:
    return tuple(-ord(ch) for ch in text)
