"""Turn an owner's code dictionary CSV into ``code-dictionary/1``.

    python3 enum_csv_to_dictionary.py <dictionary.csv> <out.json>

The CSV has the header ``序号,表分层,分类,ods枚举值,枚举说明``: a group number, a layer
(``ods表`` / ``dwd表``; the trailing ``表`` is dropped), a category name, a stored value
and its meaning. Each group and layer becomes one set; the dictionary says nothing about
which table or column a set belongs to (binding is a later step). Rows with a blank value
and exact duplicate rows are dropped and counted. A set any of whose values is a
condition (``a = 'x'``, ``in (...)``, ``is null``, ``like``, ``<>``...) is not a code
set: it is kept as a definition, its rows as conditions. A value given two meanings
keeps both. Exit 2 when the header is not the expected one.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path

HEADER = ["序号", "表分层", "分类", "ods枚举值", "枚举说明"]
CONDITION = re.compile(r"=|<>|<|>|\bin\s*\(|\bis\s+(?:not\s+)?null\b|\blike\b", re.IGNORECASE)


def is_condition(text: str) -> bool:
    return bool(CONDITION.search(text))


def _group_key(group: str):
    return (0, int(group), "") if group.isdigit() else (1, 0, group)


def convert(path: Path) -> dict:
    data = path.read_bytes()
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    if not rows or [cell.strip() for cell in rows[0][:5]] != HEADER:
        raise ValueError(f"{path.name}: the header is not {','.join(HEADER)}")
    body = [row + [""] * (5 - len(row)) for row in rows[1:] if any(cell.strip() for cell in row)]
    seen: set = set()
    blank = duplicate = 0
    groups: dict = {}
    for row in body:
        group, layer, name, value, meaning = (cell.strip() for cell in row[:5])
        if not value:
            blank += 1
            continue
        key = (group, layer, name, value, meaning)
        if key in seen:
            duplicate += 1
            continue
        seen.add(key)
        layer = layer[:-1] if layer.endswith("表") else layer
        groups.setdefault((group, layer), {"name": name, "rows": []})["rows"].append((value, meaning))
    sets, definitions = [], []
    for (group, layer) in sorted(groups, key=lambda k: (_group_key(k[0]), k[1])):
        entry = groups[(group, layer)]
        if any(is_condition(value) for value, _ in entry["rows"]):
            conditions = [{"text": v, "meaning": m} if m else {"text": v} for v, m in entry["rows"]]
            definitions.append({"group": group, "layer": layer, "name": entry["name"], "conditions": conditions})
            continue
        values: dict = {}
        for value, meaning in entry["rows"]:
            item = values.setdefault(value, {"value": value})
            if not meaning:
                continue
            if "meaning" not in item:
                item["meaning"] = meaning
            else:
                item.setdefault("other_meanings", []).append(meaning)
        sets.append({"group": group, "layer": layer, "name": entry["name"], "values": list(values.values())})
    return {
        "doc_format": "code-dictionary/1",
        "source": {"file": path.name, "sha256": hashlib.sha256(data).hexdigest(), "rows": len(body),
                   "blank_value_rows": blank, "duplicate_rows": duplicate},
        "sets": sets,
        "definitions": definitions,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        doc = convert(Path(argv[0]))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    Path(argv[1]).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
