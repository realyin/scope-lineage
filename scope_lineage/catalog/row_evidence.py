"""Whether something shows what makes one row of a table.

A drafted ``repeats_over: []`` says no number of the column stands on several rows. It was read
against the table's grain, so it is worth only what the grain is: where rows share the whole
grain, nobody can tell one number on two rows from two numbers. What the platform measured of
the key decides; without a measurement, only a grain the SQL proves (``source: proven``) --
declared and inferred are what somebody wrote. The readers of a built catalog judge the same
way (``render.catalog_answering.nothing_repeats_doubted``; a test holds the two together).

``measured`` is a table's ``key_uniqueness`` as ``catalog build --table-profiles`` writes it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

__all__ = ["key_repeats", "rows_proven", "why_unproven"]


def rows_proven(representation: Mapping, measured: Optional[Mapping]) -> bool:
    status = (measured or {}).get("status")
    if status in ("unique", "duplicates", "keys_null"):
        return status == "unique"
    return (representation.get("grain") or {}).get("source") == "proven"


def key_repeats(measured: Optional[Mapping]) -> int:
    """How many groups of rows the platform counted that share the whole key."""
    return int((measured or {}).get("duplicate_groups") or 0)


def why_unproven(representation: Mapping, measured: Optional[Mapping]) -> str:
    """What is known instead, in words; only for a table ``rows_proven`` says no of."""
    groups = key_repeats(measured)
    if groups:
        return f"the platform counted {groups} group(s) of rows sharing the whole grain"
    if (measured or {}).get("status") == "keys_null":
        return "the platform found empty values in the grain columns"
    source = (representation.get("grain") or {}).get("source") or "not stated"
    return f"the grain is {source}, not proven by the SQL, and no measurement shows it unique"
