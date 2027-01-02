"""How the catalog's readers cut text into words: two-character windows over a run of CJK
characters, lower-cased words over letters and digits. No word list and no dependency, so a
business word matches inside a longer name and ``loan_no`` matches ``LOAN_NO``."""

from __future__ import annotations

import re
import unicodedata

CJK = re.compile(r"[㐀-䶿一-鿿]+")
_WORD = re.compile(r"[a-z0-9]+")
# Question scaffolding, set aside from the text only (never from the catalog): a two-character
# token made only of these characters (每个, 多少, 是否, 哪些, 有没 ...), a token holding a
# structural particle (月的, 的还, 什么 ...), and a few question verbs. A token with any other
# character stays: 还款, 个人, 一通.
_SCAFFOLDING = set("每个各哪些多少几是否有没不要会能可以怎如何和与或及并且这那都也就谁什")
PARTICLES = set("的了吗呢吧么")
_SCAFFOLDING_WORDS = {"统计", "写出", "列出", "给出", "说明", "请问", "一下", "一共"}


def folded(text) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).casefold().strip()


def tokens(text) -> set[str]:
    line = folded(text)
    found = set(_WORD.findall(line))
    for run in CJK.findall(line):
        if len(run) == 1:
            found.add(run)
        found.update(run[i : i + 2] for i in range(len(run) - 1))
    return found


def query_tokens(text) -> set[str]:
    """The text's tokens without the scaffolding of a question (see ``_SCAFFOLDING``)."""
    return {
        token for token in tokens(text)
        if token not in _SCAFFOLDING_WORDS
        and not set(token) & PARTICLES
        and not set(token) <= _SCAFFOLDING
    }
