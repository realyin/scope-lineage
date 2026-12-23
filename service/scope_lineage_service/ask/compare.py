"""W2: how a follow-up's shown SQL differs from the turn it follows.

Pure over stored turn records (no model, no catalog): computed when the page reads a turn.

* Against what: the last earlier turn of the same topic that had a shown SQL (``view.sql``, or
  the SQL of the segment that turn gave the topic as another ask),
  when this turn's brief named its topic; otherwise -- no brief, or a brief without a topic
  line -- the turn right before, and the title says so. A turn that opened a new topic, or
  where either side has no shown SQL, has no comparison.
* The SQL is compared after both sides are parsed and printed the same way (sqlglot, one
  clause per line, keywords upper-cased), so a change of layout alone shows no difference;
  a side that does not parse is compared with its whitespace pressed, and said so.
* Placeholders are compared apart, from each turn's ``view.placeholders``: printing drops
  the comment inside ``IN (/* 待确认：… */ …)``, so a turn that only changed a placeholder
  would otherwise read as unchanged.
"""

from __future__ import annotations

import difflib
import re

import sqlglot

FORMAT = 1


def normalised(sql: str) -> tuple[list[str], bool]:
    """The SQL's lines as compared, and whether it parsed (False: whitespace pressed only)."""
    try:
        trees = [tree for tree in sqlglot.parse(sql, read="spark") if tree is not None]
        if not trees:
            raise ValueError("empty")
        text = ";\n".join(tree.sql(dialect="spark", pretty=True) for tree in trees)
        return [line.rstrip() for line in text.splitlines() if line.strip()], True
    except Exception:  # noqa: BLE001 -- any parser failure falls back to the raw text
        lines = [re.sub(r"\s+", " ", line).strip() for line in sql.splitlines()]
        return [line for line in lines if line], False


def sql_diff(before: str, after: str) -> dict:
    """``lines``: [[op, text]] with op " " (same), "-" (only before) or "+" (only after)."""
    old, old_ok = normalised(before)
    new, new_ok = normalised(after)
    lines = [[item[0], item[2:]] for item in difflib.ndiff(old, new) if item[:1] in (" ", "-", "+")]
    return {"lines": lines, "changed": any(op != " " for op, _ in lines),
            "normalised": old_ok and new_ok}


def placeholder_diff(before, after) -> dict | None:
    """Added, removed and kept placeholders; None when either turn did not record them."""
    if before is None or after is None:
        return None
    def said(items):  # a recorded placeholder is {text, table, column, ...}; compared by its text
        return list(dict.fromkeys(str(p.get("text") if isinstance(p, dict) else p) for p in items))
    old, new = said(before), said(after)
    return {"added": [p for p in new if p not in old], "removed": [p for p in old if p not in new],
            "same": [p for p in new if p in old]}


def _sql(record: dict) -> str | None:
    return ((record.get("view") or {}).get("sql") or None) if record.get("status") == "done" else None


def _on_topic(record: dict, topic) -> dict | None:
    """What the turn showed for ``topic``: ``{sql, placeholders}`` of its shown SQL, or of the
    segment another ask of that turn has (role 另一问). None when it has no such topic."""
    if record.get("topic") == topic:
        return {"sql": _sql(record), "placeholders": (record.get("view") or {}).get("placeholders")}
    segment = next((s for s in record.get("segments") or []
                    if s.get("topic") is not None and s.get("topic") == topic), None)
    return segment and {"sql": segment.get("sql"), "placeholders": segment.get("placeholders")}


def _named_topic(record: dict) -> bool:
    block = record.get("block")
    return isinstance(block, dict) and bool(block.get("topic")) and record.get("topic") is not None


def topic_label(turns: list[dict], record: dict) -> str:
    """追问（话题 #k）, 新话题, or 话题未知 (no brief naming the topic)."""
    if not _named_topic(record):
        return "话题未知"
    earlier = [t for t in turns if (t.get("turn") or 0) < record["turn"] and _on_topic(t, record["topic"])
               and t.get("status") == "done"]
    return f"追问（话题 #{record['topic']}）" if earlier else "新话题"


def compare_asks(turns: list[dict], record: dict) -> list[dict]:
    """The same comparison for each other ask this turn changed (role 另一问), each against its
    own topic's last SQL; one asked for the first time has none."""
    found = []
    for segment in record.get("segments") or []:
        if segment.get("role") != "另一问" or segment.get("topic") is None:
            continue
        # the ask as a turn of its own: its SQL, its topic, no notice of the first ask's
        own = {"turn": record.get("turn"), "status": record.get("status"), "topic": segment["topic"],
               "block": {"topic": {"id": segment["topic"]}}, "segments": [{**segment, "role": "当前版",
                             "note": (segment.get("note") or "").replace(";", "；").partition("；")[2].strip()}],
               "view": {"sql": segment.get("sql"), "placeholders": segment.get("placeholders")}}
        cmp = compare(turns, own)
        if cmp is not None:
            found.append({**cmp, "title": f"#{segment['topic']} {segment.get('topic_name') or ''}".rstrip()
                                          + f"：{cmp['title']}"})
    return found


def compare(turns: list[dict], record: dict) -> dict | None:
    """This turn against the one it follows, or None (first turn, new topic, no SQL)."""
    number = record.get("turn") or 0
    earlier = sorted((t for t in turns if (t.get("turn") or 0) < number and t.get("status") == "done"),
                     key=lambda t: t["turn"])
    label = topic_label(turns, record)
    if _named_topic(record):
        same = [(t, _on_topic(t, record["topic"])) for t in earlier if _on_topic(t, record["topic"])]
        if not same:
            return None  # a new topic: nothing to compare with
        previous, before = next(((t, held) for t, held in reversed(same) if held["sql"]), (None, None))
        adjacent = False
    else:
        previous, adjacent = (earlier[-1] if earlier else None), True
        before = previous and _on_topic(previous, previous.get("topic"))
    now = _sql(record)
    if previous is None or now is None or not before["sql"]:
        return None
    current = next((s for s in record.get("segments") or [] if s.get("role") == "当前版"), None)
    switch = record.get("table_switch")
    switch_line = (switch or {}).get("line") or next(
        (n for n in record.get("notices") or [] if isinstance(n, str) and n.startswith("这一版换了表")), None)
    diff = sql_diff(before["sql"], now)
    places = placeholder_diff(before["placeholders"],
                              (record.get("view") or {}).get("placeholders"))
    return {
        "format": FORMAT, "turn": number, "against": previous["turn"], "adjacent": adjacent, "label": label,
        "title": f"与第 {previous['turn']} 轮的 SQL 相比" + ("（本轮没有话题信息，按上一轮比较）" if adjacent else ""),
        "role_note": (current or {}).get("note") or None, "table_switch": switch_line,
        "sql": diff, "placeholders": places,
        "unchanged": not diff["changed"] and not (places and (places["added"] or places["removed"])),
        "previous": {"turn": previous["turn"], "question": previous.get("question"),
                     "answer": previous.get("answer"), "sql": before["sql"]},
    }
