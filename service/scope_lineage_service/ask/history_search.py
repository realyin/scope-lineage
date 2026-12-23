"""Search over past questions and answers: every turn of every conversation the store keeps.

The panel's history search (``/api/ask/search``) and the model's ``search_cases`` tool both
rank turns here. A turn's text is its question, its SQL (the segment the turn marked current,
or every segment) and the first ``ANSWER_CHARS`` of its answer, cut into the tokens the
catalog search uses (two-character windows over CJK runs, words over letters and digits, the
words that only frame a question left out of the query). A token counts by how rare it is
across the turns (``log(1 + N / df)``), three times in the question, twice in the SQL, once in
the answer. No index is kept between searches: the store caches the records it read, and a
few thousand turns -- one person's history -- are ranked in well under a second.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scope_lineage.render.catalog_search import _query_tokens, _tokens

ANSWER_CHARS = 2000
SNIPPET_CHARS = 80
WEIGHTS = {"question": 3.0, "sql": 2.0, "answer": 1.0}


@dataclass
class Entry:
    conversation: str
    title: str
    record: dict
    updated: str
    fields: dict  # field name -> token set


def turn_sql(record: dict) -> str:
    """The SQL a turn ended with: its current segment, else every segment."""
    segments = [item for item in record.get("segments") or [] if isinstance(item, dict) and item.get("sql")]
    current = [item["sql"] for item in segments if item.get("role") in ("当前版", "另一问")]
    return "\n\n".join(current or [item["sql"] for item in segments])


def entries(documents: list[dict], title_of) -> list[Entry]:
    found = []
    for document in documents:
        conversation = document.get("conversation")
        if not isinstance(conversation, str):
            continue
        title = title_of(document)
        for record in document.get("turns") or []:
            if not isinstance(record, dict) or not record.get("question"):
                continue
            fields = {
                "question": _tokens(record.get("question")),
                "sql": _tokens(turn_sql(record)),
                "answer": _tokens(str(record.get("answer") or "")[:ANSWER_CHARS]),
            }
            found.append(Entry(conversation, title, record,
                               str(document.get("updated") or document.get("created") or ""), fields))
    return found


def rank(found: list[Entry], text: str) -> list[tuple[float, Entry]]:
    """The entries that share a token with ``text``, best first (ties: the newer first)."""
    query = _query_tokens(text)
    if not query or not found:
        return []
    total = len(found)
    frequency = {token: sum(1 for entry in found if any(token in tokens for tokens in entry.fields.values()))
                 for token in query}
    scored = []
    for entry in found:
        score = 0.0
        for token in query:
            if not frequency[token]:
                continue
            weight = max((WEIGHTS[name] for name, tokens in entry.fields.items() if token in tokens), default=0.0)
            score += weight * math.log(1 + total / frequency[token])
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda item: (-item[0], _negate(item[1].updated)))
    return scored


def _negate(text: str) -> tuple:
    return tuple(-ord(ch) for ch in text)


def snippet(record: dict, text: str) -> str:
    """A short piece of the answer around the first query token found in it (else its start)."""
    answer = " ".join(str(record.get("answer") or "").split())
    if not answer:
        return ""
    folded = answer.casefold()
    at = min((folded.find(token) for token in _query_tokens(text) if folded.find(token) >= 0), default=0)
    start = max(0, at - SNIPPET_CHARS // 3)
    piece = answer[start:start + SNIPPET_CHARS]
    return ("…" if start else "") + piece + ("…" if start + SNIPPET_CHARS < len(answer) else "")
