"""Which columns of a measured table have material that bears on a document but binds none.

``packet_digest`` leaves out whatever moves from one export to the next, dates and units
among it, so a document written before a packet showed them stays current. Two kinds bear on
how a table may be added up or read:

- ``dates``: in the measured partition of a partitioned table, a date column other than the
  partition columns holds more than one value -- it may tell several copies apart;
- ``units``: a comment or the SQL states a unit for the column.

Only column names are kept, so that a new day's export names the same ones. A document
written against them copies their digest (``profile_leads_digest``); one that did not is
``leads_unread`` in ``semantic status``, with the columns it has not answered.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .digests import canonical_digest
from .unit_evidence import STATED

SIDE_KEY = "_profile"  # ``packet_profile.SIDE_KEY``, which imports this module


def leads(profile: Mapping, units: Iterable[Mapping] | None) -> dict[str, list[str]]:
    """``{"dates": [column], "units": [column]}``, a kind without a column left out."""
    partitions = {str(name).lower() for name in profile["platform"].get("partition_columns") or []}
    dates = [column["column"] for column in profile["columns"]
             if column.get("dates") and (column.get("distinct") or 0) > 1
             and column["column"].lower() not in partitions
             ] if partitions and profile["probe"]["status"] != "empty" else []
    stated = [entry["column"] for entry in units or []
              if any(item["kind"] in STATED for item in entry["evidence"])]
    return {kind: sorted(columns) for kind, columns in (("dates", dates), ("units", stated)) if columns}


def leads_entry(profile: Mapping, units: Iterable[Mapping] | None) -> dict:
    """What the side file carries: ``leads`` and ``leads_digest``, or nothing."""
    found = leads(profile, units)
    return {"leads": found, "leads_digest": canonical_digest(found)} if found else {}


def unread_leads(document: Mapping, packet: Mapping) -> dict[str, list]:
    """The leads ``document`` neither says it was read against nor answers, by kind.

    A stated unit is answered by the column's ``unit``; dates by ``refresh.inner_snapshot``,
    and they ask nothing of a table that is no full snapshot."""
    side = packet.get(SIDE_KEY) or {}
    if not side.get("leads") or document.get("profile_leads_digest") == side.get("leads_digest"):
        return {}
    refresh = (document.get("summary") or {}).get("refresh") or {}
    with_unit = {column["column"].lower() for column in document.get("columns") or [] if column.get("unit")}
    counts = {column["column"]: column.get("distinct") for column in side["profile"]["columns"]}
    found: dict[str, list] = {}
    if refresh.get("time") == "snapshot" and not refresh.get("inner_snapshot"):
        found["dates"] = [{"column": name, "distinct": counts.get(name)}
                          for name in side["leads"].get("dates", [])]
    found["units"] = [name for name in side["leads"].get("units", []) if name.lower() not in with_unit]
    return {kind: columns for kind, columns in found.items() if columns}


def lead_words(found: Mapping[str, list]) -> str:
    """``dates: week_date 5, units: amt``: one table's unread leads on a status line."""
    return ", ".join(
        f"{kind}: " + " ".join(f"{c['column']} {c['distinct']}" if isinstance(c, Mapping) else c for c in columns)
        for kind, columns in found.items())
