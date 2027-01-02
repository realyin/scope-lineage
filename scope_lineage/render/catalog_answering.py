"""What the fetch pack says of a measure nobody settled: its other names, how it differs from the
measures it is taken for, and where adding it up counts one number twice.

Three optional facts of the catalog, each shown with whether somebody confirmed it:

- ``synonyms`` and ``contrasts`` belong to the attribute. A contrast is written on one of the
  two measures and shown on both; on the other one ``said_by`` names where it was written,
  because its sentence speaks from that side.
- ``repeats_over`` belongs to one table's column: rows that differ only in those columns store
  the same number. None at all means nobody looked, and nothing is said; an empty list means
  somebody looked and no number repeats. That was read along the grain columns, so where rows
  are known to share the whole grain (counted on the platform, else the table's semantics says
  ``unique: no``) the empty list is not shown as leave to add the rows up. A value that is never
  added (``non_additive``: days, rates) is told to be read once, not to be read once and added.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from .catalog_view import CatalogView

__all__ = [
    "answering_fields", "answering_lines", "grain_not_unique", "measure_repeats", "measure_repeat_lines", "table_repeats",
    "table_repeat_lines",
]

DRAFTED = "（目录草拟，未经确认）"
CHECKED = "已核对：不同的行存的不是同一笔数"
# How many a brief pack shows; the rest are counted.
_BRIEF_NAMES, _BRIEF_CONTRASTS, _BRIEF_COLUMNS = 5, 3, 10


def _unconfirmed(obj: Mapping) -> bool:
    return obj.get("status") != "confirmed"


def _mark(unconfirmed: bool) -> str:
    return DRAFTED if unconfirmed else ""


def grain_not_unique(view: CatalogView, table: str, document: Optional[Mapping]) -> Optional[dict]:
    """What says that rows of ``table`` share its whole grain; None when nothing does. The
    platform's count of the grain key decides where there is one, the document's word where not."""
    measured = view.rep_evidence(table).get("key_uniqueness") or {}
    if measured.get("status") == "unique":
        return None
    if measured.get("duplicate_groups"):
        return {"from": "measured", "duplicate_groups": measured["duplicate_groups"]}
    row = ((document or {}).get("summary") or {}).get("row") or {}
    return {"from": "table semantics"} if row.get("unique") == "no" else None


def _never_added(view: CatalogView, binding: Mapping) -> bool:
    return view.attributes[binding["ref"]][0].get("additivity") == "non_additive" \
        if binding.get("ref") in view.attributes else False


def answering_fields(
    view: CatalogView, binding: Mapping, brief: bool = False, not_unique: Optional[Mapping] = None
) -> dict:
    """The three fields of one column, with ``unconfirmed`` naming those nobody confirmed;
    empty when the catalog says none of them. ``not_unique`` is ``grain_not_unique`` of its table."""
    found: dict = {}
    drafted = []
    ref = binding.get("ref")
    if ref in view.attributes:
        attribute = view.attributes[ref][0]
        names = list(attribute.get("synonyms") or [])
        if names:
            _cut(found, "synonyms", names, _BRIEF_NAMES if brief else None)
            drafted += ["synonyms"] if _unconfirmed(attribute) else []
        contrasts = [_contrast(view, c["with"], c["how"], attribute) for c in attribute.get("contrasts") or []]
        contrasts += [
            {**_contrast(view, other_id, c["how"], other), "said_by": other_id}
            for other_id, other in view.contrasted_by(ref) for c in other["contrasts"] if c["with"] == ref
        ]
        if contrasts:
            _cut(found, "contrasts", contrasts, _BRIEF_CONTRASTS if brief else None)
    if "repeats_over" in binding:
        found["repeats_over"] = list(binding["repeats_over"])
        drafted += ["repeats_over"] if _unconfirmed(binding) else []
        if found["repeats_over"] and _never_added(view, binding):
            found["repeats_additivity"] = "non_additive"
        if not found["repeats_over"] and not_unique:
            found["grain_not_unique"] = dict(not_unique)
    return {**found, "unconfirmed": drafted} if drafted else found


def _cut(found: dict, key: str, items: list, limit: Optional[int]) -> None:
    found[key] = items[:limit]
    if len(items) > len(found[key]):
        found[f"{key}_more"] = len(items) - len(found[key])


def _contrast(view: CatalogView, other: str, how: str, said_on: Mapping) -> dict:
    return {"with": {"id": other, "name": view.name(other)}, "how": how,
            **({"unconfirmed": True} if _unconfirmed(said_on) else {})}


def answering_lines(catalog: Mapping) -> list[str]:
    """A column's lines: its other names, its contrasts, and whether its number repeats."""
    drafted, lines = catalog.get("unconfirmed") or [], []
    if catalog.get("synonyms"):
        more = f"；另有 {catalog['synonyms_more']} 个" if catalog.get("synonyms_more") else ""
        lines.append(f"  - 别名：{'、'.join(catalog['synonyms'])}{more}{_mark('synonyms' in drafted)}")
    for contrast in catalog.get("contrasts") or []:
        where = "（写在对方上）" if contrast.get("said_by") else ""
        lines.append(f"  - 与 {contrast['with']['name']}（{contrast['with']['id']}）的区别{where}：{contrast['how']}"
                     f"{_mark(bool(contrast.get('unconfirmed')))}")
    if catalog.get("contrasts_more"):
        lines.append(f"  - 另有 {catalog['contrasts_more']} 条区别没有列出（去掉 --brief 看）")
    if "repeats_over" in catalog:
        said = _repeat_text(catalog["repeats_over"], catalog.get("repeats_additivity"), catalog.get("grain_not_unique"))
        lines.append(f"  - {said}{_mark('repeats_over' in drafted)}")
    return lines


def _repeat_text(columns: list, additivity: Optional[str] = None, not_unique: Optional[Mapping] = None) -> str:
    if not columns and not_unique:
        groups = not_unique.get("duplicate_groups")
        by = f"实测有 {groups} 组重复" if groups else "表语义写明"
        return (f"按粒度列看没有重复存，但这张表的粒度列不唯一（{by}）：粒度相同的几行是不是同一笔数没有证明，"
                "弄清之前不要直接相加")
    if not columns:
        return CHECKED
    if additivity == "non_additive":
        return f"只在 {'、'.join(columns)} 上不同的几行存的是同一个值：取其中一行，这个值本来就不能相加"
    return (f"只在 {'、'.join(columns)} 上不同的几行存的是同一笔数，直接相加会重复：先按粒度里其余的列每组取一行再加")


def table_repeats(view: CatalogView, rep: Mapping, not_unique: Optional[Mapping] = None) -> list[dict]:
    """A table's measures by the columns they repeat over, each group once."""
    groups: dict[tuple, dict] = {}
    for binding in rep["bindings"]:
        if "repeats_over" not in binding:
            continue
        over = list(binding["repeats_over"])
        never = bool(over) and _never_added(view, binding)
        group = groups.setdefault((never, *(c.casefold() for c in over)), {
            "repeats_over": over, "columns": [], **({"additivity": "non_additive"} if never else {}),
            **({"grain_not_unique": dict(not_unique)} if not_unique and not over else {})})
        group["columns"].append(binding["column"])
        if _unconfirmed(binding):
            group.setdefault("unconfirmed", []).append(binding["column"])
    return list(groups.values())


def table_repeat_lines(groups: list, brief: bool = False) -> list[str]:
    lines = []
    for group in groups:
        drafted = set(group.get("unconfirmed") or [])
        for unconfirmed in (False, True):
            columns = [c for c in group["columns"] if (c in drafted) == unconfirmed]
            shown = columns[:_BRIEF_COLUMNS] if brief else columns
            if not columns:
                continue
            more = f" 等 {len(columns)} 列" if len(columns) > len(shown) else ""
            said = _repeat_text(group["repeats_over"], group.get("additivity"), group.get("grain_not_unique"))
            lines.append(f"- 度量 {'、'.join(shown)}{more} {said}{_mark(unconfirmed)}")
    return lines


def measure_repeats(view: CatalogView, measure: str) -> list[dict]:
    """The columns of a metric's measure whose number repeats within their table."""
    return [
        {"column": f"{rep['table']}.{binding['column']}", "repeats_over": list(binding["repeats_over"]),
         **({"additivity": "non_additive"} if _never_added(view, binding) else {}),
         **({"unconfirmed": True} if _unconfirmed(binding) else {})}
        for rep, binding in view.bindings_of(measure) if binding.get("repeats_over")
    ]


def measure_repeat_lines(measure: Mapping) -> list[str]:
    return [f"  - {item['column']} {_repeat_text(item['repeats_over'], item.get('additivity'))}{_mark(bool(item.get('unconfirmed')))}"
            for item in measure.get("repeats") or []]
