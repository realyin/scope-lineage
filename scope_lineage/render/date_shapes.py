"""The date shape (``yyyyMMdd`` / ``yyyy-MM-dd``) of a column's values as a table-semantics
document writes them: ``check-sql`` warns when a query writes another shape, and ``context``
says the shape on the partition line. Read from the literals the document compares the
column with; only when they all share one shape."""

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
    """``(shape, an example)`` every literal compared with ``column`` in ``document`` shares,
    else None (no document, no literal, or more than one shape)."""
    if not document:
        return None
    text = json.dumps(document, ensure_ascii=False)
    pattern = re.compile(rf"(?<![\w.]){re.escape(column)}\s*(?:=|>=|<=|>|<)\s*'([^']*)'", re.IGNORECASE)
    shapes: dict[str, str] = {}
    for match in pattern.finditer(text):
        shape = date_shape(match.group(1))
        if shape:
            shapes.setdefault(shape, match.group(1))
    return next(iter(shapes.items())) if len(shapes) == 1 else None
