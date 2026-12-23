"""``--owners FILE``: who owns the task that writes each table, for the browsing page only.

The file is what ``skills/scope-lineage-ontology/scripts/export_owners.py`` writes from a
run's lineage contracts: ``{"<db.table>": ["<owner>", ...]}``. The page shows it as
「任务负责人」 -- information about who maintains the task, not who answers questions (owner
decision D6, 2026-12-13). Person names never reach the context pack, the catalog, the ask
panel's model or MCP: only ``GET /api/owners`` answers them, and only on a server other
machines cannot reach (``cli.main`` refuses to start otherwise).
"""

from __future__ import annotations

import json
from pathlib import Path

MAX_NAME = 120


class OwnersFileError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def read_owners(path: str | Path) -> dict[str, list[str]]:
    """The file's tables (lower-case ``db.table``) and their owners, de-duplicated in order.
    Raises ``OwnersFileError`` with the sentence to print when the file cannot be used."""
    where = Path(path)
    try:
        document = json.loads(where.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise OwnersFileError(f"--owners {path}: no such file") from None
    except OSError as error:
        raise OwnersFileError(f"--owners {path}: {error.strerror or error}") from None
    except ValueError as error:
        raise OwnersFileError(f"--owners {path}: not JSON ({error})") from None
    if not isinstance(document, dict):
        raise OwnersFileError(f"--owners {path}: expected an object of db.table -> [owner, ...]")
    owners: dict[str, list[str]] = {}
    for table, names in document.items():
        if not isinstance(table, str) or table.count(".") != 1 or not all(table.split(".")):
            raise OwnersFileError(f"--owners {path}: {table!r} is not a db.table name")
        if isinstance(names, str):
            names = [names]
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise OwnersFileError(f"--owners {path}: the owners of {table} must be a list of names")
        kept: list[str] = []
        for name in names:
            name = name.strip()
            if not name or len(name) > MAX_NAME or any(ord(c) < 32 for c in name):
                raise OwnersFileError(f"--owners {path}: an owner of {table} is blank, too long "
                                      "or carries a control character")
            if name not in kept:
                kept.append(name)
        if kept:
            owners.setdefault(table.lower(), [])
            owners[table.lower()] += [name for name in kept if name not in owners[table.lower()]]
    return owners


def catalog_tables(ontology_path: str | Path) -> set[str]:
    """The tables the catalog represents or registers as reports (lower-case ``db.table``)."""
    try:
        document = json.loads(Path(ontology_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(entry.get("table", "")).lower() for key in ("representations", "reports")
            for entry in document.get(key) or [] if entry.get("table")}
