"""How much the platform's tasks read a table, and the tables it profiled that the catalog
leaves out (``catalog build --table-profiles``).

A count of readers is a hint about which of several similar tables people use, never a proof
that one answers the question: it orders and is shown, and nothing is dropped for it. Without
profiles there is no count, and every order is what it was."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Optional

from .catalog_view import CatalogView, catalog_table_name

__all__ = ["by_use", "readers_of", "readers_shown", "unmapped_table", "unmapped_text", "use_key"]

_SHOWN = 5


def readers_of(view: CatalogView, table: str) -> Optional[int]:
    """The platform's downstream tasks reading the table; None when nobody counted them."""
    return view.rep_evidence(table).get("platform_readers")


def use_key(view: CatalogView, table: str) -> tuple:
    """Sorts the tables to ask before the ones not to (deprecated, or a step of producing
    another), the most read first; equal for every table when none was counted."""
    rep = view.representation(table) or {}
    aside = (rep.get("table_status") == "deprecated" or rep.get("status") == "deprecated"
             or rep.get("kind") == "intermediate")
    return aside, -(readers_of(view, table) or 0)


def by_use(view: CatalogView, places: Iterable[str]) -> list[str]:
    """Tables, or ``db.table.column``, most read table first; as given when none was counted."""
    places = list(places)
    tables = {place: _table(place) for place in places}
    if all(readers_of(view, table) is None for table in tables.values()):
        return places
    return sorted(places, key=lambda place: use_key(view, tables[place]))


def readers_shown(view: CatalogView, places: Iterable[str]) -> dict[str, int]:
    """``{table: readers}`` of the first few tables that were counted, in the order given."""
    counted = {table: count for table in dict.fromkeys(map(_table, places))
               if (count := readers_of(view, table)) is not None}
    return dict(list(counted.items())[:_SHOWN])


def unmapped_table(document: Mapping, name: str) -> Optional[dict]:
    """The entry of a table the platform profiled and the catalog leaves out, else None."""
    wanted = catalog_table_name(str(name or "").strip()).lower()
    return next((entry for entry in _unmapped(document) if entry["table"].lower() == wanted), None)


def unmapped_text(entry: Mapping) -> str:
    comment = f"「{entry['comment']}」" if entry.get("comment") else ""
    readers = f"，{entry['readers']} 个下游任务读它" if "readers" in entry else ""
    return f"平台上有这张表{comment}{readers}，但它没进目录：列、口径和关联都没有核对过，不能据此写 SQL"


def _unmapped(document: Mapping) -> list[dict]:
    return (document.get("evidence") or {}).get("unmapped_tables") or []


def _table(place: str) -> str:
    return ".".join(place.split(".")[:2])
