#!/usr/bin/env python3
"""Write which person owns the task that writes each table: ``owners.json`` for the 问数 pages.

The lineage contracts of a run (``$RUN/artifacts/*/lineage.json``) carry the scheduling
task's ``task_meta.owner``. The context packs never carry it (``names.scrub`` takes person
names out), and the catalog does not either; the browsing page shows it as 「任务负责人」 when
the service is started with ``--owners FILE`` on this machine only.

  export_owners.py RUN [--out FILE]

Writes ``{"<db.table>": ["<owner>", ...]}``: every table a task writes (its final table
states), named by its last two dotted parts (a ``catalog.db.table`` name loses the catalog),
each with the owners of the tasks that write it, de-duplicated, in order of first appearance.
A task without an owner is counted and left out. Default output ``$RUN/owners.json``; the
counts go to stderr. Exit 0; exit 2 when RUN has no ``artifacts`` directory. Read-only apart
from the output file; standard library only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def table_name(name: str) -> str:
    """``catalog.db.table`` -> ``db.table``; a two-part name is kept."""
    parts = [part for part in str(name).strip().split(".") if part]
    return ".".join(parts[-2:]).lower()


def collect(run: Path) -> tuple[dict[str, list[str]], dict[str, int]]:
    owners: dict[str, list[str]] = {}
    counts = {"contracts": 0, "unreadable": 0, "no_owner": 0}
    for path in sorted((run / "artifacts").glob("*/lineage.json")):
        counts["contracts"] += 1
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            counts["unreadable"] += 1
            continue
        owner = str(((document.get("task_meta") or {}).get("owner")) or "").strip()
        if not owner:
            counts["no_owner"] += 1
            continue
        for table in (document.get("final_table_states") or {}):
            names = owners.setdefault(table_name(table), [])
            if owner not in names:
                names.append(owner)
    return dict(sorted(owners.items())), counts


def main(argv: list[str]) -> int:
    args = list(argv)
    out = None
    if "--out" in args:
        at = args.index("--out")
        if at + 1 >= len(args):
            print("usage: export_owners.py RUN [--out FILE]", file=sys.stderr)
            return 2
        out = Path(args[at + 1])
        del args[at:at + 2]
    if len(args) != 1:
        print("usage: export_owners.py RUN [--out FILE]", file=sys.stderr)
        return 2
    run = Path(args[0])
    if not (run / "artifacts").is_dir():
        print(f"{run}: no artifacts directory (the lineage contracts live in $RUN/artifacts/)",
              file=sys.stderr)
        return 2
    owners, counts = collect(run)
    target = out or run / "owners.json"
    target.write_text(json.dumps(owners, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    people = {name for names in owners.values() for name in names}
    print(f"wrote {target}: {len(owners)} table(s), {len(people)} owner(s) from "
          f"{counts['contracts']} lineage contract(s); without an owner {counts['no_owner']}, "
          f"unreadable {counts['unreadable']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
