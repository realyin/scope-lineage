"""问题的各项: after ``choose``, the panel's ``check_sql`` says which plan items the SQL left out.

A 筛选 or 时间 item the asker gave is a condition of the main SQL; a 分组 item is in its GROUP
BY. The service knows what each item uses (``choose``) and what the SQL reads where
(``query_facts``), so it lists the items whose columns are not where they belong, before the
answer is written. It judges only what it can: an item with nothing found (a placeholder),
one kept from the last answer, one whose references name no column, or a SQL that does not
parse are left out. A column counts by its name on any table: the agent often settles on the
same column of another table after choose, and a missed item is worth naming, a false one is
noise. What is listed may still be a column swapped for another one, so the note asks for
either the condition or the column used instead."""

from __future__ import annotations

from collections.abc import Mapping

from scope_lineage.render.catalog_view import CatalogView
from scope_lineage.scope.query_facts import QueryFactsError, query_facts

from .choose import ref_columns

# The plan categories this checks, and where in the SQL each one belongs.
WHERE = {"筛选": "condition", "时间": "condition", "分组": "group"}
CONDITION_CLAUSES = ("where", "join", "having")
_SAID = {"condition": "不在条件里（WHERE、JOIN ON、HAVING、CASE WHEN 的条件）",
         "group": "不在 GROUP BY 里"}


def items_not_in_sql(view: CatalogView, plan_items: list[dict], choice: Mapping, sql: str) -> list[dict]:
    """The plan items the SQL leaves out: ``{item, category, phrase, use, where}`` each."""
    try:
        statements = query_facts(sql)
    except QueryFactsError:
        return []
    places = _places(statements)
    by_item = {entry.get("item"): entry for entry in choice.get("items") or []}
    missing = []
    for item in plan_items:
        where = WHERE.get(item.get("category"))
        entry = by_item.get(item.get("id"))
        if where is None or entry is None or entry.get("verdict") == "没找到":
            continue
        columns = set().union(*(ref_columns(view, ref) for ref in entry.get("use") or [])) \
            if entry.get("use") else set()
        if not columns or _placed(columns, places[where]):
            continue
        missing.append({"item": item["id"], "category": item["category"], "phrase": item.get("phrase") or "",
                        "use": list(entry.get("use") or []), "where": where})
    return missing


def render_items(missing: list[dict]) -> str:
    if not missing:
        return ""
    lines = [f"- {m['item']}（{m['category']}「{m['phrase']}」）选的 {'、'.join(m['use'])}{_SAID[m['where']]}。"
             for m in missing]
    return ("\n问题的各项：\n" + "\n".join(lines)
            + "\n提问者给的限定，主写法里要有对应的条件或分组；不加它只能是备选写法。"
              "漏了就补上；改用了别的列，在答案里写用的是哪一列；确实不该加的，在答案里说为什么。\n")


def _places(statements: list[dict]) -> dict[str, set]:
    """The column names the SQL puts in each place: as written, and the physical column each
    reaches."""
    found = {"condition": set(), "group": set()}
    for statement in statements:
        for scope in statement["scopes"]:
            grouped = {id(ref) for ref in scope.get("group_by") or []}
            for ref in scope["refs"]:
                if ref["clause"] in CONDITION_CLAUSES or ref.get("condition"):
                    _add(found["condition"], ref)
                if ref["clause"] == "group" or id(ref) in grouped:
                    _add(found["group"], ref)
    return found


def _add(place: set, ref: Mapping) -> None:
    place.add(str(ref["column"]).lower())
    for target in ref.get("targets") or []:
        place.add(target["column"].lower())


def _placed(columns: set, place: set) -> bool:
    return any(column in place for _table, column in columns)
