"""The date shape (``yyyyMMdd`` / ``yyyy-MM-dd``) of a column's values as a table-semantics
document writes them: ``check-sql`` warns when a query writes another shape, and ``context``
says the shape on the partition line. Read from the values the document writes for the
column -- the literals it is compared with, and the partition a profile read, which is
written unquoted (``dt=20240105``) -- when they all share one shape; with no such value (it
is a scheduler parameter), from the one date pattern the column's own entry names."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Optional

__all__ = ["DATE_SHAPES", "date_shape", "semantic_date_shape"]

DATE_SHAPES = (("yyyyMMdd", re.compile(r"\d{8}")), ("yyyy-MM-dd", re.compile(r"\d{4}-\d{2}-\d{2}")))


def date_shape(value: str) -> Optional[str]:
    """The shape of one literal, or None when it is not a date in a known shape."""
    return next((name for name, pattern in DATE_SHAPES if pattern.fullmatch(value)), None)


def semantic_date_shape(document: Optional[Mapping], column: str) -> Optional[tuple[str, str]]:
    """``(shape, an example)`` every value ``document`` writes for ``column`` shares, else
    None (no document, no value, or more than one shape). A value shows what the column
    holds, so it outranks a pattern the text names."""
    if not document:
        return None
    text = json.dumps(document, ensure_ascii=False)
    name = rf"(?<![\w.]){re.escape(column)}\s*"
    pattern = re.compile(
        rf"{name}(?:(?:=|>=|<=|>|<)\s*'([^']*)'|=\s*(\d{{8}}|\d{{4}}-\d{{2}}-\d{{2}})(?![\w-]))",
        re.IGNORECASE)
    shapes: dict[str, str] = {}
    for match in pattern.finditer(text):
        value = match.group(1) or match.group(2) or ""
        shape = date_shape(value)
        if shape:
            shapes.setdefault(shape, value)
    if shapes:
        return next(iter(shapes.items())) if len(shapes) == 1 else None
    return _named_shape(document, column)


# a date pattern written out in words; one followed by a time of day is a timestamp, not a date
_NAMED = re.compile(r"yyyy(-?)MM\1dd(?!\s*HH)")


def _names(text: str) -> set:
    return {("yyyy-MM-dd" if m.group(1) else "yyyyMMdd") for m in _NAMED.finditer(text)}


def _named_shape(document: Mapping, column: str) -> Optional[tuple[str, str]]:
    """The one date pattern (``yyyyMMdd`` / ``yyyy-MM-dd``) the document names for the column,
    when no literal shows the shape (the value is written as a parameter): from the column's
    own entry, else from the sentences that name the column. None when they name none, or
    more than one."""
    entries = [c for c in document.get("columns") or []
               if isinstance(c, Mapping) and str(c.get("column") or "").casefold() == column.casefold()]
    names = _names(json.dumps(entries, ensure_ascii=False))
    if not names:
        # the format is often said where the document explains the partition: a sentence that
        # names the column and the parameter it is set to
        mention = re.compile(rf"(?<![\w.]){re.escape(column)}(?![\w])", re.IGNORECASE)
        sentences = re.split(r"[。；;\n]", json.dumps(document, ensure_ascii=False))
        names = _names(" ".join(s for s in sentences if mention.search(s)))
    if len(names) != 1:
        return None
    name = names.pop()
    return name, name  # no value is written, so the example is the pattern itself
