"""Turn the owner's table list into ``$RUN/tables.txt``: one ``db.table`` a line.

    python3 tables_from_list.py <list file> > "$RUN/tables.txt"

The list says which tables are ontology input. It may be a plain list (one name a line)
or a CSV: the column headed ``table`` when there is one, else the first column whose
values look like ``db.table``. A header is a first row with no ``.`` in any cell. Blank
lines and lines starting with ``#`` are skipped; a catalog prefix (``catalog.db.table``)
is dropped; names are kept in order, each once. Tables written by a task, tables only
read, and tables no task touches (metadata only) may all be listed: S3 packs each.
Exit 1 when the list names no table.
"""

from __future__ import annotations

import csv
import sys


def table_names(path: str) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.reader(handle)
                if row and row[0].strip() and not row[0].lstrip().startswith("#")]
    if not rows:
        return []
    header = not any("." in cell for cell in rows[0])
    body = rows[1:] if header else rows
    if not body:
        return []
    heads = [cell.strip().lower() for cell in rows[0]] if header else []
    if "table" in heads:
        column = heads.index("table")
    else:
        column = next((i for i, cell in enumerate(body[0]) if "." in cell), 0)
    names = [row[column].strip() for row in body if len(row) > column and row[column].strip()]
    return list(dict.fromkeys(".".join(name.split(".")[-2:]) for name in names))


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: tables_from_list.py <list file (txt or csv)>", file=sys.stderr)
        return 2
    names = table_names(argv[0])
    if not names:
        print(f"no table named in {argv[0]}", file=sys.stderr)
        return 1
    print("\n".join(names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
