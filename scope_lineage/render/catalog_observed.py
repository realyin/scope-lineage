"""Recorded data checks on the catalog pages and in ``catalog context``.

What each reader adds when the built document holds a current observation of a check it
shows (``CatalogView.observed``, ``catalog.observed``); with none, every function here
returns nothing and the pages and the pack are what they were:

- a concept page: after a table's grain, what the grain check read (``grain_note``); after
  the relations, one row per carrying column checked (``relation_check_lines``);
- ``code_sets.md``: the values a column holding the set's codes was read to hold, 「清单没有」
  after a value no set of the column lists when ``catalog validate`` judges the column
  (``code_set_check``);
- ``identifiers.md``: each foreign-key column of the identifier checked (``identifier_check``);
- ``governance.md``: how many observations are current, how many checks the pages show and
  do not show, how many observations are stale (``governance_lines``);
- ``catalog context``: a table's grain and each join column carry ``observed``; the text gives
  the figures, where they were read, and only what follows from them alone -- which rows an
  INNER JOIN on those tables cannot meet, which keys meet several rows -- never what to
  write (``context_grain_lines``, ``context_join_lines``, ``link_side_note``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from ..catalog.observed import (
    along_text,
    fanout_text,
    grain_text,
    reference_text,
    values_text,
    when_text,
)
from .catalog_view import CatalogView
from .markdown_text import cell, expr_span

__all__ = ["code_set_check", "column_observed", "context_grain_lines", "context_join_lines",
           "governance_lines", "grain_note", "identifier_check", "link_side_note",
           "relation_check_lines"]


def _with_when(text: str, summary: Mapping) -> str:
    return f"{cell(text)}（{cell(when_text(summary))}）"


# ------------------------------------------------------------------ code values


def _holds_code_set(view: CatalogView, table: str, column: str, code_set_id: str) -> bool:
    rep = view.representation(table)
    for binding in (rep or {}).get("bindings") or []:
        if binding["column"].lower() != column:
            continue
        ids = list(binding.get("code_sets") or [])
        if not ids and binding.get("to") in ("attribute", "foreign_attribute"):
            attribute = (view.attributes.get(binding.get("ref")) or (None,))[0]
            ids = [attribute["code_set"]] if attribute and attribute.get("code_set") else []
        if code_set_id in ids:
            return True
    return False


def code_set_check(view: CatalogView, code_set: Mapping) -> Optional[str]:
    """The 「数据中的取值」 cell of a code set: each column checked that holds its codes."""
    observed = view.observed
    if not observed:
        return None
    parts = []
    for table, column in observed.columns("code_values"):
        if not _holds_code_set(view, table, column, code_set["id"]):
            continue
        for summary in observed.get("code_values", table, column):
            judged = "" if "unlisted" in summary else \
                "；这一列 catalog validate 不逐个对照清单（存含义、经码值映射、查表或有多个绑定）"
            parts.append(f"{expr_span(f'{table}.{column}')}：{cell(values_text(summary))}"
                         f"（{cell(when_text(summary))}{judged}）")
    return "；".join(parts) or None


def column_observed(view: CatalogView, table: str, column: str) -> Optional[dict]:
    """Every check shown of one column, by kind (``catalog query``'s columns)."""
    observed = view.observed
    if not observed:
        return None
    found = dict(observed.join(table, column) or {})
    values = observed.get("code_values", table, column)
    if values:
        found["code_values"] = values
    return found or None


# ------------------------------------------------------------------ grain, relations


def grain_note(view: CatalogView, rep: Mapping) -> str:
    """「；数据核对：…」 after a table's grain, or empty."""
    if not view.observed:
        return ""
    return "".join(
        f"；数据核对：{_with_when(grain_text(s), s)}"
        for s in view.observed.get("grain", rep["table"]))


def relation_check_lines(view: CatalogView, relations: list[Mapping]) -> list[str]:
    """One row per (relation, carrying column) with a check, under a heading; [] when none."""
    observed = view.observed
    if not observed:
        return []
    rows = []
    for relation in relations:
        for qualified in view.relation_carriers(relation):
            table, _, column = qualified.rpartition(".")
            references = observed.get("reference", table, column)
            fanouts = observed.get("fanout", table, column)
            if not references and not fanouts:
                continue
            holder = view.name((view.representation(table) or {}).get("concept") or "")
            rows.append("| " + " | ".join((
                f"{cell(relation['name'])} {expr_span(relation['id'])}",
                expr_span(qualified),
                "；".join(_with_when(reference_text(s), s) for s in references) or "—",
                "；".join(_with_when(fanout_text(s, holder or None), s) for s in fanouts) or "—",
            )) + " |")
    if not rows:
        return []
    return ["", "#### 承载列的数据核对", "",
            "只是读到的那一天（与整读的分区列）里的数字：找不到、被共用是事实，"
            "没有找不到、没有共用只说明那一次读取。", "",
            "| 关系 | 承载列 | 在参照表里找得到 | 一个键被几个持有方持有 |",
            "| --- | --- | --- | --- |", *rows]


def identifier_check(view: CatalogView, identifier: Mapping) -> Optional[str]:
    """The 「数据核对」 cell of an identifier: each foreign-key column of it checked."""
    observed = view.observed
    if not observed:
        return None
    parts = []
    for rep, binding in view.bindings_of(identifier["id"]):
        if binding["to"] != "foreign_identifier":
            continue
        for summary in observed.get("reference", rep["table"], binding["column"]):
            parts.append(f"{expr_span(rep['table'] + '.' + binding['column'])}："
                         f"{_with_when(reference_text(summary), summary)}")
    return "；".join(parts) or None


def governance_lines(view: CatalogView) -> list[str]:
    observed = view.observed
    if not (observed.current or observed.stale):
        return []
    line = (f"当前 {observed.current} 条观测，涉及 {observed.checks} 个核对，"
            "各页只显示每个核对最新的一条")
    if observed.unshown:
        line += f"；其中 {observed.unshown} 个核对页面还不显示（核对类或结果的形状页面还不认识）"
    if observed.stale:
        line += (f"；过期 {observed.stale} 条（目录改了，查询已不是目录现在会生成的那条）不显示："
                 "`catalog validate` 的 observation_stale 说明原因，`catalog probes drop-stale` 清除")
    return ["", "## 数据核对", "", line + "。"]


# ------------------------------------------------------------------ catalog context


def _read(summary: Mapping) -> str:
    """Where a check read, at the end of a line: the figures are about that read."""
    return f"（核对读的是 {when_text(summary)}）"


def context_grain_lines(table: Mapping) -> list[str]:
    """The pack's text under a table's grain line: the same facts on any table."""
    lines = []
    for summary in table["grain"].get("observed") or []:
        tail = ""
        inside = summary["partition_duplicate_keys"]
        across = summary["duplicate_keys"] - inside
        if inside:
            tail = "：这些键在一个分区里就不止一行，按粒度当作一行一个键会重复"
        elif across > 0:
            whole = _across_words(summary)
            tail = f"：读全部 {whole} 时这些键不止一行，按粒度当作一行一个键会重复" if whole else ""
        lines.append(f"  - 数据核对：{grain_text(summary)}{tail}{_read(summary)}")
    return lines


def _across_words(summary: Mapping) -> str:
    return "、".join(c for c in summary.get("read_whole") or [] if c not in summary["columns"])


# joinable columns named when a reference check read only some of them
UNCHECKED_SHOWN = 3


def context_join_lines(table: str, join: Mapping, holder: Optional[str] = None) -> list[str]:
    """The pack's text under a join column: what the reference and fanout checks read;
    ``holder`` names the table's concept."""
    observed = join.get("observed")
    if not observed:
        return []
    lines = []
    column = join["column"]
    joinable = {f"{t['table']}.{t['column']}" for t in join.get("to") or []}
    for summary in observed.get("reference") or []:
        tail = ""
        # with ``by`` columns the figures hold for a join on the key and those columns together
        along = along_text(summary)
        on = f"（按 {column} 与 {along} 一起连）" if along else " "
        if summary["matched_keys"] and summary["unmatched_rows"]:
            if len(summary["found_in"]) == 1:
                tail = (f"：在读到的分区里，这 {summary['unmatched_rows']} 行与 {summary['found_in'][0]} "
                        f"做 INNER JOIN{on}连不上")
            else:
                tail = (f"：在读到的分区里，这 {summary['unmatched_rows']} 行与其中任何一张做 INNER JOIN{on}都连不上，"
                        "只连其中一张时连不上的至少这么多")
        rest = sorted(joinable - set(summary["found_in"]))
        named = "、".join(rest[:UNCHECKED_SHOWN]) + ("等" if len(rest) > UNCHECKED_SHOWN else "")
        unchecked = f"；可关联的另外 {len(rest)} 个列（{named}）没有核对" if rest else ""
        lines.append(f"  - 数据核对：{column} {reference_text(summary)}{tail}{unchecked}{_read(summary)}")
    for summary in observed.get("fanout") or []:
        tail = ""
        if summary["shared_keys"]:
            tail = f"：从对端按 {column} 连到 {table} 时，这些键各对上不止一行"
        lines.append(f"  - 数据核对：{column} {fanout_text(summary, holder)}{tail}{_read(summary)}")
    return lines


def link_side_note(side: Mapping) -> str:
    """After a join side's 「每个关联键一行」: the grain check that says otherwise, or empty.
    The whole read counts when the side is joined on its whole grain; once its partition is
    pinned to one value, only repeats inside one partition do."""
    found = []
    for summary in side.get("observed") or []:
        inside = summary["partition_duplicate_keys"]
        if side["rows_per_key"] == "one" and summary["duplicate_keys"]:
            where = "一个分区里" if inside else "整读分区时"
            count = inside or summary["duplicate_keys"]
            found.append(f"{where}有 {count}/{summary['keys']} 个键不止一行")
        elif side["rows_per_key"] == "one_once_filtered" and inside:
            found.append(f"一个分区里有 {inside}/{summary['keys']} 个键不止一行")
    return f"（数据核对：{'；'.join(found)}，见上）" if found else ""
