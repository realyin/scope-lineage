#!/usr/bin/env python3
"""State what a run was given and what its catalog leaves unknown (evaluation, step S11b).

A catalog can pass every check and still rest on the wrong inputs: tables with a writing task
left out, a dictionary that bound nothing, code values nobody can explain. This script lists
those numbers, each with the file it was read from, and judges none of them -- whether a table
should have been taken in is a person's decision.

A number that cannot be read is printed as 「读不到」, never as 0.

  eval_facts.py RUN > "$RUN/evaluation/facts.md"

Exit 0 with the table on stdout; exit 2 when RUN is not a directory. Read-only; standard
library only.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

UNREADABLE = "读不到"
TOP = 20
PARSED = "artifacts"
CARDS, TABLES, GLOSSARY, ONTOLOGY, CHANGES = (
    "corpus/tables.json", "tables.txt", "corpus/glossary.json", "onto/ontology.json", "catalog_changes.md")
# A skip line starts with what it skips (``db.table#r1``, ``concept:x``), maybe more words, then
# ``skip: <reason>``; headings and the line explaining the format do not.
SKIP_LINE = re.compile(r"^\s*(?:[-*]\s+)?`?[A-Za-z]\w*[.:][\w.:#]+`?(?:\s+[\w.:#`]+)*?\s+skip\s*[:：]\s*\S")
UNIT_PENDING = re.compile(r"待[^。；;\n]*确认[^。；;\n]*单位|单位[^。；;\n]*待[^。；;\n]*确认")


def bare(table: str) -> str:
    """``db.table`` in lower case: table cards may carry a catalog in front."""
    return ".".join(table.lower().split(".")[-2:])


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def read_json(path: Path) -> dict | None:
    text = read_text(path)
    try:
        data = json.loads(text) if text is not None else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read_tables(run: Path) -> list[str] | None:
    text = read_text(run / TABLES)
    return None if text is None else [bare(line.strip()) for line in text.splitlines() if line.strip()]


def read_cards(run: Path) -> dict[str, dict] | None:
    cards = (read_json(run / CARDS) or {}).get("tables")
    return None if not isinstance(cards, list) else {bare(card["table"]): card for card in cards}


def tasks_of(card: dict, side: str) -> list[str]:
    return list(dict.fromkeys(item["task"] for item in card.get(side) or [] if item.get("task")))


def skip_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if SKIP_LINE.match(line)]


def _coverage(run: Path) -> tuple[list[tuple[str, str, str]], list[str]]:
    source = f"`{CARDS}`、`{TABLES}`"
    labels = ("有写入任务却没收的表", "只被读、这批任务里没有写它的、没收的表", "收进来的表有没有加工 SQL")
    selected, cards = read_tables(run), read_cards(run)
    if selected is None or cards is None:
        return [(label, UNREADABLE, source) for label in labels], []
    held = set(selected)
    left_out = {name: card for name, card in cards.items() if name not in held}
    written = {name: tasks_of(card, "produced_by") for name, card in left_out.items() if tasks_of(card, "produced_by")}
    ours = {task for name in held & set(cards) for task in tasks_of(cards[name], "produced_by")}
    read = {name: len(ours.intersection(tasks_of(card, "consumed_by")))
            for name, card in left_out.items() if name not in written}
    by_us = sorted((name for name in read if read[name]), key=lambda name: (-read[name], name))
    with_sql = [name for name in held if name in cards and tasks_of(cards[name], "produced_by")]
    unknown = sorted(held - set(cards))
    has = f"{len(with_sql)} 张有，{len(held) - len(with_sql) - len(unknown)} 张没有"
    if unknown:
        has += f"，{len(unknown)} 张表卡里找不到"
    rows = [
        (labels[0], f"{len(written)} 张", source),
        (labels[1], f"{len(read)} 张", source),
        (labels[2], has, source),
    ]
    details: list[str] = []
    if written:
        details += ["", "**有写入任务却没收的表**（逐张列）", ""]
        details += [f"- `{name}`（写它的任务 {len(tasks)} 个）" for name, tasks in sorted(written.items())]
    if read:
        others = len(read) - len(by_us)
        details += ["", "**只被读、这批任务里没有写它的、没收的表**（括号里是已收的表的任务里有几个读它）", ""]
        if by_us:
            details.append("、".join(f"`{name}`（{read[name]}）" for name in by_us[:TOP]) + "。")
        if len(by_us) > TOP:
            details.append(f"上面是被读最多的 {TOP} 张，其余 {len(by_us) - TOP} 张不列。")
        if others:
            details.append(f"其中 {others} 张只被没收的任务读到，也不列。")
    if unknown:
        details += ["", "表卡里找不到的表：" + "、".join(f"`{name}`" for name in unknown) + "。"]
    return rows, details


def _upstream(run: Path) -> tuple[tuple[str, str, str], list[str]]:
    """Tasks the scheduler registers before ours, whose SQL this run was not given.

    The table cards only know the tasks that were parsed, so a table written by any other task
    looks as if nothing wrote it. Which table such a task writes is not recorded, and not guessed.
    """
    label, source = "登记了的上游任务，这批里没有它的 SQL", f"`{PARSED}/` 的 `task_dependencies`"
    selected, cards = read_tables(run), read_cards(run)
    parsed = {path.parent.name: read_json(path) for path in sorted((run / PARSED).rglob("lineage.json"))}
    ours = {task for name in set(selected or []) & set(cards or {}) for task in tasks_of(cards[name], "produced_by")}
    read = [parsed[task] for task in sorted(ours) if parsed.get(task)]
    if not read:
        return (label, UNREADABLE, source), []
    here = {*parsed, *(str(one["task_id"]) for one in parsed.values() if one and one.get("task_id"))}
    registered, missing = 0, Counter()
    for lineage in read:
        tasks = (lineage.get("task_dependencies") or {}).get("upstream_tasks") or []
        registered += len(tasks)
        keys = [[str(key) for key in (task.get("task_name"), task.get("task_id")) if key] for task in tasks]
        missing.update({names[0] for names in keys if names and not here.intersection(names)})
    value = f"{len(missing)} 个" if registered else "没有登记上游任务"
    if len(read) < len(ours):
        value += f"（{len(ours) - len(read)} 个任务的解析结果读不到）"
    if not missing:
        return (label, value, source), []
    ranked = sorted(missing.items(), key=lambda item: (-item[1], item[0]))
    rest = f"；其余 {len(ranked) - TOP} 个不列" if len(ranked) > TOP else ""
    return (label, value, source), [
        "", f"**{label}**（括号里是已收的表的任务里有几个依赖它）", "",
        "、".join(f"`{name}`（{count}）" for name, count in ranked[:TOP]) + rest + "。它们写的表，上面可能算成「这批任务里没有写它的」。"]


def _dictionary(run: Path) -> tuple[bool, tuple[str, str, str]]:
    label, source = "字典绑定的列", f"`{GLOSSARY}` 的 `dictionary_applied`"
    glossary = read_json(run / GLOSSARY)
    if glossary is None:
        return False, (label, UNREADABLE, source)
    if not glossary.get("dictionary_applied"):
        return False, (label, "没给字典", source)
    bound = (glossary["dictionary_applied"].get("summary") or {}).get("bound")
    if not isinstance(bound, int):
        return False, (label, UNREADABLE, source)
    return bound == 0, (label, f"{bound} 列", source)


def no_meaning(value: dict) -> bool:
    """A built catalog marks every name ``kind: label``; a name needs no meaning."""
    return bool(value.get("unconfirmed")) or (value.get("kind") != "label" and not str(value.get("meaning") or "").strip())


def _no_unit(item: dict) -> bool:
    return not item.get("unit") and not UNIT_PENDING.search(item.get("notes") or "")


def _catalog(run: Path) -> list[tuple[str, str, str]]:
    ontology = read_json(run / ONTOLOGY) or {}

    def row(label: str, section: str, items, flagged) -> tuple[str, str, str]:
        if not isinstance(ontology.get(section), list):
            return label, UNREADABLE, f"`{ONTOLOGY}`"
        found = list(items(ontology[section]))
        return label, f"{sum(bool(flagged(item)) for item in found)} / {len(found)}", f"`{ONTOLOGY}`"

    return [
        row("码值含义未知（个 / 码值总数）", "code_sets",
            lambda sets: (value for one in sets for value in one.get("values") or []),
            no_meaning),
        row("度量单位待确认（个 / 度量总数）", "concepts",
            lambda concepts: (a for c in concepts for a in c.get("attributes") or [] if a.get("category") == "measure"),
            lambda attribute: not attribute.get("unit") and UNIT_PENDING.search(attribute.get("notes") or "")),
        row("度量没写单位也没标待确认（个 / 度量总数）", "concepts",
            lambda concepts: (a for c in concepts for a in c.get("attributes") or [] if a.get("category") == "measure"), _no_unit),
        row("指标没写单位也没标待确认（个 / 指标总数）", "metrics", lambda metrics: metrics, _no_unit),
        row("粒度未证明（张 / 表总数）", "representations", lambda tables: tables,
            lambda table: (table.get("grain") or {}).get("source") != "proven"),
        row("没写维度的指标（个 / 指标总数）", "metrics", lambda metrics: metrics,
            lambda metric: not metric.get("dimensions")),
    ]


def _skips(run: Path) -> tuple[str, str, str]:
    text = read_text(run / CHANGES)
    return "目录里的「跳过」说明", UNREADABLE if text is None else f"{len(skip_lines(text))} 行", f"`{CHANGES}`"


def render(run: Path) -> str:
    coverage, details = _coverage(run)
    upstream, waiting = _upstream(run)
    coverage, details = [*coverage, upstream], details + waiting
    nothing_bound, dictionary = _dictionary(run)
    rows = [*coverage, *_catalog(run), _skips(run)]
    rows.insert(0 if nothing_bound else len(coverage), dictionary)
    out = ["# 输入事实表", "", "只摆数，不判好坏；「读不到」不等于 0。", "", "| 内容 | 数 | 读自 |", "| --- | --- | --- |"]
    out += [f"| {label} | {value} | {source} |" for label, value, source in rows]
    return "\n".join(out + details) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--out"):
        print("usage: eval_facts.py RUN [--out FILE]", file=sys.stderr)
        return 2
    run = Path(argv[1])
    if not run.is_dir():
        print(f"eval_facts.py: not a directory: {run}", file=sys.stderr)
        return 2
    text = render(run)
    if len(argv) == 4:  # a redirected stdout is not UTF-8 on every console
        out = Path(argv[3])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
