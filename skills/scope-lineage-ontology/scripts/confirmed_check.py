#!/usr/bin/env python3
"""The sentences a document marks 已确认, beside the answers they rest on.

``confirmed_check.py RUN TABLE`` prints what template T10 judges: each field with a mark, whole, its marks numbered
【C1】, 【C2】 …, then every confirmation of the table. ``confirmed_check.py RUN --pending`` lists the tables whose
present sentences nobody has judged: the verdict ``RUN/confirmed/<table>.md`` carries the ``items_digest`` it was
written for, so a later edit of a marked sentence or of an answer asks for a new one. Exit 0: nothing to do; 1: tables
are listed; 2: wrong arguments. It compares no meanings.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

MARK = re.compile(r"[（(]已确认[^（）()]*[）)]|(?<![未待])已确认")
# The answers themselves, and what the tool writes from them.
SKIPPED = {"questions", "observed", "observed_values", "observed_inputs"}


def _fields(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in SKIPPED:
                name = node.get("column") if path.startswith("columns[") and "." not in path else None
                yield from _fields(value, f"columns.{name}.{key}" if name else f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _fields(value, f"{path}[{index}]")
    elif isinstance(node, str) and MARK.search(node):
        yield path, node


def _answers(run, table):
    found = []
    for path in sorted((run / "confirmations").glob("*.json")):
        for entry in json.loads(path.read_text(encoding="utf-8")).get("confirmations", []):
            if entry.get("table") == table:
                found.append((path.name, entry))
    return found


def _items(run, table):
    document = json.loads((run / "docs" / f"{table}.json").read_text(encoding="utf-8"))
    fields, answers = list(_fields(document)), _answers(run, table)
    text = json.dumps([fields, [entry for _, entry in answers]], ensure_ascii=False, sort_keys=True)
    return fields, answers, hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _show(run, table):
    fields, answers, digest = _items(run, table)
    if not fields:
        return [f"{table}：没有带「已确认」的句子，不用核对。"]
    count = 0

    def number(match):
        nonlocal count
        count += 1
        return f"{match.group(0)}【C{count}】"

    lines = [f"items_digest: {digest}", "", "带标记的字段（整段原文）：", ""]
    lines += [f"- {path}：{MARK.sub(number, text)}" for path, text in fields]
    lines += ["", "这张表的确认条目（同一个目标有几条时，后面的代替前面的）：", ""]
    for name, entry in answers:
        value = entry.get("value")
        value = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        lines.append(f"- {entry.get('target')}（{name}）")
        if entry.get("asked"):
            lines.append(f"  问：{entry['asked']}")
        lines.append(f"  答：{value}")
    return lines if answers else [*lines, "（没有）"]


def _verdict(run, table):
    """The verdict's front matter as {digest, over, premise}, None without a file, {} when it cannot be read."""
    path = run / "confirmed" / f"{table}.md"
    if not path.is_file():
        return None
    head = re.match(r"---\n(.*?)\n---", path.read_text(encoding="utf-8"), re.S)
    pairs = dict(re.findall(r"^(\w+): *(\S+) *$", head.group(1), re.M)) if head else {}
    try:
        return {"digest": pairs["items_digest"], "over": int(pairs["over"]), "premise": int(pairs["premise"])}
    except (KeyError, ValueError):
        return {}


def pending(run):
    """(tables to judge or narrow, tables whose answers rest on an unproven premise), a line each."""
    todo, told = [], []
    for table in sorted(path.stem for path in (run / "docs").glob("*.json")):
        fields, _, digest = _items(run, table)
        if not fields:
            continue
        verdict = _verdict(run, table)
        if verdict is None:
            todo.append(f"{table}  还没核对")
        elif not verdict:
            todo.append(f"{table}  confirmed/{table}.md 的开头读不出 items_digest、over、premise：重新核对")
        elif verdict["digest"] != digest:
            todo.append(f"{table}  核对之后，带标记的句子或确认条目又改过：重新核对")
        elif verdict["over"]:
            todo.append(f"{table}  有 {verdict['over']} 处要收窄")
        elif verdict["premise"]:
            told.append(f"{table}  有 {verdict['premise']} 条确认带着没核实的前提：告诉 owner")
    return todo, told


def main(argv):
    if len(argv) != 3 or not (Path(argv[1]) / "docs").is_dir():
        print("用法：confirmed_check.py RUN <库.表> 或 confirmed_check.py RUN --pending（RUN 下要有 docs/）", file=sys.stderr)
        return 2
    run = Path(argv[1])
    if argv[2] == "--pending":
        todo, told = pending(run)
        print("\n".join([*todo, *told, f"{len(todo)} 张表要核对或收窄"]))
        return 1 if todo else 0
    if not (run / "docs" / f"{argv[2]}.json").is_file():
        print(f"没有这份文档：docs/{argv[2]}.json", file=sys.stderr)
        return 2
    print("\n".join(_show(run, argv[2])))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
