"""Facts for choosing tables (S3) when platform table profiles were given.

    python3 table_candidates.py <profiles dir> <corpus tables.json>

Prints three tab-separated sections:

- ``## 语料表``: each table the corpus writes or reads -- ``table, written|source,
  platform downstream tasks`` (``-`` when no profile) -- most-used first;
- ``## 维表候选``: dimension tables the profiles read code meanings from -- ``table,
  columns using it, those columns``;
- ``## 缺表候选``: tables the profiled tables are joined to on the platform that the corpus
  neither writes nor reads -- ``table, tasks, joined from`` -- most tasks first.

Facts only: which tables to choose stays with the owner's list and S3's rules.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def bare(name: str) -> str:
    parts = name.lower().split(".")
    return ".".join(parts[-2:])


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    profiles = {}
    for path in sorted(Path(argv[0]).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        profiles[bare(doc["table"])] = doc
    corpus = json.loads(Path(argv[1]).read_text(encoding="utf-8"))["tables"]
    known = {bare(t["table"]) for t in corpus}

    rows = []
    for t in corpus:
        name = bare(t["table"])
        if not (t.get("produced_by") or t.get("consumed_by")):
            continue
        tasks = ((profiles.get(name) or {}).get("usage") or {}).get("consumer_tasks")
        rows.append((name, "written" if t.get("produced_by") else "source", tasks))
    rows.sort(key=lambda r: (-(r[2] or -1), r[0]))
    print("## 语料表")
    for name, kind, tasks in rows:
        print(f"{name}\t{kind}\t{'-' if tasks is None else tasks}")

    dims: dict[str, list[str]] = {}
    missing: dict[str, dict] = {}
    for name, doc in sorted(profiles.items()):
        for column in doc.get("columns") or []:
            dim = column.get("dimension")
            if dim:
                dims.setdefault(bare(dim["table"]), []).append(f"{name}.{column['column']}")
        for join in (doc.get("usage") or {}).get("joins") or []:
            target = bare(join["target"])
            if target in known or target == name:
                continue
            entry = missing.setdefault(target, {"tasks": set(), "from": set()})
            entry["tasks"].update(f"{name}:{t}" for t in join["task_ids"])
            entry["from"].add(name)
    print("## 维表候选")
    for table, cols in sorted(dims.items(), key=lambda d: (-len(d[1]), d[0])):
        print(f"{table}\t{len(cols)}\t{','.join(sorted(cols))}")
    print("## 缺表候选")
    for table, entry in sorted(missing.items(), key=lambda m: (-len(m[1]["tasks"]), m[0])):
        print(f"{table}\t{len(entry['tasks'])}\t{','.join(sorted(entry['from']))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
