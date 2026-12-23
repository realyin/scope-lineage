"""Verify that published Core archives contain only the package and its schemas."""

from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath


FORBIDDEN_PARTS = {
    ".claude", ".claude-plugin", "dev-notes", "docs", "service", "skills", "tests", "__pycache__",
}
REQUIRED_CORE_PATHS = {
    "scope_lineage/schemas/catalog-changes.schema.json",
    "scope_lineage/schemas/catalog-code-sets.schema.json",
    "scope_lineage/schemas/catalog-concepts.schema.json",
    "scope_lineage/schemas/catalog-constraints.schema.json",
    "scope_lineage/schemas/catalog-domains.schema.json",
    "scope_lineage/schemas/catalog-fragment.schema.json",
    "scope_lineage/schemas/catalog-identifiers.schema.json",
    "scope_lineage/schemas/catalog-manifest.schema.json",
    "scope_lineage/schemas/catalog-mapping.schema.json",
    "scope_lineage/schemas/catalog-metrics.schema.json",
    "scope_lineage/schemas/catalog-relations.schema.json",
    "scope_lineage/schemas/catalog-reports.schema.json",
    "scope_lineage/schemas/catalog-terms.schema.json",
    "scope_lineage/schemas/diagnostics-v2.schema.json",
    "scope_lineage/schemas/diagnostics.schema.json",
    "scope_lineage/schemas/lineage-v2.schema.json",
    "scope_lineage/schemas/lineage.schema.json",
    "scope_lineage/schemas/ontology-v3.schema.json",
    "scope_lineage/schemas/question-grades.schema.json",
    "scope_lineage/schemas/question-probes.schema.json",
    "scope_lineage/schemas/question-set.schema.json",
    "scope_lineage/schemas/semantic-confirmations.schema.json",
    "scope_lineage/schemas/table-semantics.schema.json",
}


def _archive_names(path: Path) -> list[str]:
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            return [name for name in archive.namelist() if not name.endswith("/")]
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as archive:
            return [member.name for member in archive.getmembers() if member.isfile()]
    raise ValueError(f"unsupported distribution archive: {path}")


def _without_sdist_root(name: str, *, is_sdist: bool) -> str:
    parts = PurePosixPath(name).parts
    if is_sdist and len(parts) > 1:
        return PurePosixPath(*parts[1:]).as_posix()
    return PurePosixPath(*parts).as_posix()


def verify_archive(path: Path) -> None:
    is_sdist = path.name.endswith(".tar.gz")
    names = {
        _without_sdist_root(name, is_sdist=is_sdist)
        for name in _archive_names(path)
    }
    forbidden = sorted(
        name
        for name in names
        if FORBIDDEN_PARTS.intersection(PurePosixPath(name).parts)
    )
    missing = sorted(REQUIRED_CORE_PATHS - names)
    if forbidden or missing:
        raise AssertionError(
            f"invalid distribution {path}: forbidden={forbidden}, missing={missing}"
        )


def main(argv: list[str] | None = None) -> int:
    paths = [Path(value) for value in (argv if argv is not None else sys.argv[1:])]
    if not paths:
        raise SystemExit("usage: verify_distribution.py DIST [DIST ...]")
    for path in paths:
        verify_archive(path)
        print(f"distribution boundary ok: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
