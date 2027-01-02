"""Schema metadata helpers for expanding physical-table ``SELECT *``.

The parser consumes a lightweight ``{table_name: [column_names...]}`` mapping.
This module keeps loading and normalization in one place so local mock metadata
and the target environment's metadata provider can feed the same contract.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Protocol

from ..table_identity import (
    DEFAULT_CATALOG_PREFIXES as DEFAULT_CATALOG_PREFIXES,
    canonical_table_name,
    catalog_prefixes as catalog_prefixes,
    same_table,
    strip_catalog_prefix as strip_catalog_prefix,
    table_bucket,
)


def _raise_csv_field_size_limit() -> None:
    """Business metadata CSVs can carry very long field values (a huge column comment or a
    pasted expression). Python's default 131072-char field limit raises
    `_csv.Error: field larger than field limit`, aborting the whole load. Raise it to the
    platform max (guarded: sys.maxsize overflows the C long on some platforms)."""
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit = int(limit // 2)


_raise_csv_field_size_limit()


def _sniff_delimiter(f) -> str:
    """Detect tab vs comma from the header without consuming the stream. Business metadata is
    sometimes tab-separated; a comma DictReader on a tab file loads 0 usable rows silently."""
    position = f.tell()
    header = f.readline()
    f.seek(position)
    return "\t" if header.count("\t") > header.count(",") else ","


def _dict_reader(f) -> csv.DictReader:
    return csv.DictReader(f, delimiter=_sniff_delimiter(f))


def metadata_dict_reader(f) -> csv.DictReader:
    """Return a public delimiter-sniffing reader for generic metadata CSV/TSV files."""
    return _dict_reader(f)


class SchemaMap(dict):
    """Parser-ready table -> column names map with optional column details."""

    def __init__(
        self,
        *args,
        column_details: Mapping[str, list[dict]] | None = None,
        table_details: Mapping[str, dict] | None = None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.column_details = {
            normalize_table_name(table): [_normalize_column_detail(item) for item in details]
            for table, details in (column_details or {}).items()
        }
        self.table_details = {
            normalize_table_name(table): _normalize_table_detail(table, detail, include_table_name=False)
            for table, detail in (table_details or {}).items()
        }
        # Partition columns the metadata *states*, per table: a column flagged
        # ``isPartition`` or named by ``PARTITIONED BY``. Kept beside the column details
        # rather than inside them, so the details the contract publishes do not change;
        # a table the metadata said nothing about has no entry at all.
        self.partition_columns: dict[str, list[str]] = {}
        # A column's long description (``columnDesc``), per table and column, beside the
        # details for the same reason: the contract publishes those, and does not know it.
        # A column the metadata describes no further has no entry.
        self.column_descriptions: dict[str, dict[str, str]] = {}
        self.table_detail_provider = None
        self.metadata_conflicts: list[dict] = []
        self.metadata_source_count = 1


class SchemaProvider(Protocol):
    """Minimal interface for runtime metadata providers."""

    def get_columns(self, table_name: str) -> list[str] | None:
        """Return column names for ``table_name`` or ``None`` when unknown."""


class DictSchemaProvider:
    """Schema provider backed by an in-memory mapping.

    Useful for tests, mock metadata, and adapters that have already fetched all
    needed table schemas from an external catalog.
    """

    def __init__(self, schema: Mapping[str, Iterable[str]] | None = None):
        self.schema = normalize_schema_map(schema or {})

    def get_columns(self, table_name: str) -> list[str] | None:
        return lookup_columns(self.schema, table_name)


def normalize_table_name(name: str) -> str:
    """Normalize a table name for metadata lookup: :func:`canonical_table_name` (WP5).

    Quotes dropped and lower case, because sqlglot normalizes unquoted identifiers to
    lower case; a leading catalog dropped only when ``SCOPE_LINEAGE_CATALOG_PREFIXES``
    names it. A three-part name used to lose its first segment unconditionally, which
    merged two catalogs' ``ods.t`` into one table's columns. A spelling that differs from
    the metadata's key only by a catalog is still found, by :func:`schema_table_key`.
    """
    return canonical_table_name(name)


def schema_table_key(schema: Mapping, table_name: str) -> str:
    """The key ``schema`` holds ``table_name`` under, or its normalized name when none.

    The normalized name when the schema has it; otherwise the one key the table identity's
    suffix rule relates it to -- ``lake.ods.t`` finds an export keyed ``ods.t``, and
    ``ods.t`` finds one keyed ``lake.ods.t`` -- with two segments at least on both sides,
    so a bare ``t`` borrows nothing. Two candidates (``cat1.ods.t`` and ``cat2.ods.t``
    against an ``ods.t`` read) find neither: whose columns they are is unknown.
    """
    key = normalize_table_name(table_name)
    if not key or key in schema or key.count(".") < 1:
        return key
    found = [
        item for item in _schema_buckets(schema).get(table_bucket(key), ())
        if item.count(".") >= 1 and same_table(key, item)
    ]
    return found[0] if len(found) == 1 else key


def _schema_keys(schema: Mapping) -> set:
    keys = set(schema)
    keys.update(getattr(schema, "column_details", {}) or {})
    keys.update(getattr(schema, "table_details", {}) or {})
    return keys


def _schema_buckets(schema: Mapping) -> dict[str, list[str]]:
    """``last segment -> keys``, cached on a :class:`SchemaMap` until it changes size."""
    stamp = (
        len(schema),
        len(getattr(schema, "column_details", {}) or {}),
        len(getattr(schema, "table_details", {}) or {}),
    )
    cached = getattr(schema, "_identity_buckets", None)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    buckets: dict[str, list[str]] = {}
    for item in sorted(_schema_keys(schema)):
        buckets.setdefault(table_bucket(item), []).append(item)
    if isinstance(schema, SchemaMap):
        schema._identity_buckets = (stamp, buckets)
    return buckets


def normalize_schema_map(schema: Mapping[str, Iterable[str]]) -> SchemaMap:
    """A parser-ready map of an inline ``{table: columns}`` mapping.

    WP5: two spellings that normalize to one key -- two configured catalogs' ``ods.t`` --
    are two tables' columns that cannot both be this one. The first spelling is kept
    whole and the clash is a ``catalog_collision`` in ``metadata_conflicts``; merging the
    two column lists described no real table, and said nothing about it.
    """
    normalized: SchemaMap = SchemaMap()
    spelled: dict[str, str] = {}
    for table, columns in schema.items():
        key = normalize_table_name(table)
        if not key:
            continue
        if key in spelled and spelled[key] != str(table):
            normalized.metadata_conflicts.append({
                "table": key,
                "reason": "catalog_collision",
                "kept_spelling": spelled[key],
                "dropped_spelling": str(table),
                "resolution": "kept_first",
            })
            continue
        spelled[key] = str(table)
        # An inline mapping may describe the table as well as its columns; the same keys
        # a rich JSON document uses, read by the same normalizer.
        _append_table_detail(normalized, key, columns if isinstance(columns, Mapping) else None)
        details = _column_details_from_columns(columns)
        normalized[key] = _dedupe_columns(detail["name"] for detail in details)
        _merge_column_details(normalized, key, details)
        _record_column_descriptions(normalized, key, columns)
    return normalized


def lookup_columns(schema: Mapping[str, Iterable[str]], table_name: str) -> list[str] | None:
    """Lookup columns with both exact and normalized table names."""

    if table_name in schema:
        return list(schema[table_name])
    cols = schema.get(schema_table_key(schema, table_name))
    return list(cols) if cols is not None else None



class MetadataFileError(ValueError):
    """A metadata file cannot be read as the loaders expect.

    Its own class because the caller's response differs from a normal ValueError: metadata is
    loaded once, before any task is parsed and outside the per-task error boundary, so a bad
    file fails the whole batch at once. The message has to say which file, where, and what to
    do — `_csv.Error: line contains NUL` says none of those (META-001).
    """


# NUL bytes in a metadata export are the failure we have actually seen. Python's csv module
# raised "line contains NUL" up to 3.10 and stopped in 3.11, so the same file crashes the batch
# on 3.9/3.10 and silently admits \x00 into column names and types on 3.11+. Neither is
# acceptable, and neither is discoverable from the default error, so the check is explicit and
# version-independent.
def _describe_nul_bytes(raw: bytes, limit: int = 5) -> list[str]:
    positions = [index for index, byte in enumerate(raw) if byte == 0]
    described = [
        f"byte {offset:,} (~line {raw[:offset].count(10) + 1:,})"
        for offset in positions[:limit]
    ]
    if len(positions) > limit:
        described.append(f"... and {len(positions) - limit:,} more")
    return described


@dataclass(frozen=True)
class MetadataReadResult:
    text: str
    provenance: dict[str, object]


def _read_metadata_file(
    path: str | Path,
    *,
    sanitize_nul: bool,
    role: str,
    require_header: bool,
) -> MetadataReadResult:
    path = Path(path)
    if not path.exists():
        raise MetadataFileError(f"元数据文件不存在: {path}")
    original = path.read_bytes()
    if not original.strip():
        raise MetadataFileError(f"元数据文件为空: {path}")
    positions = [index for index, byte in enumerate(original) if byte == 0]
    described_positions = _describe_nul_bytes(original)
    if positions and not sanitize_nul:
        raise MetadataFileError(
            f"元数据文件含 NUL 字节,无法安全读取: {path}\n"
            f"  位置: {'; '.join(described_positions)}\n"
            f"  说明: Python ≤3.10 会在此直接报 'line contains NUL';3.11+ 不报错,"
            f"但会把 \\x00 混进列名/类型/注释,更难发现。两种情况都不该继续。\n"
            f"  处理: 修复导出流程或源文件(推荐);确需临时容忍时显式加 "
            f"--sanitize-metadata-nul,该选项会记入运行命令与 provenance。"
        )
    raw = original.replace(b"\x00", b"") if positions else original
    if positions:
        print(
            f"警告: 已从元数据文件剔除 {len(positions):,} 个 NUL 字节: {path}"
            f" (位置: {'; '.join(described_positions)});这是显式容错,不代表源文件已修复",
            file=sys.stderr,
        )
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MetadataFileError(
            f"元数据文件不是合法 UTF-8: {path}\n  位置: byte {exc.start:,}\n"
            f"  处理: 按 UTF-8 重新导出,或先转码后再传入"
        ) from exc
    # Checked again after decoding: a file of only a BOM (or only NULs) is not empty as
    # bytes, and an empty text has no first line to read a header from.
    if not text:
        raise MetadataFileError(f"元数据文件为空: {path}")
    lines = text.splitlines()
    if require_header and (not lines or not lines[0].strip()):
        raise MetadataFileError(f"元数据文件缺少表头: {path}")
    return MetadataReadResult(
        text=text,
        provenance={
            "role": role,
            "path": str(path.resolve()),
            "file_name": path.name,
            "format": path.suffix.lower().lstrip("."),
            "size_bytes": len(original),
            "sha256": hashlib.sha256(original).hexdigest(),
            "sanitize_nul_requested": sanitize_nul,
            "nul_count_detected": len(positions),
            "nul_byte_offsets": positions,
            "nul_count_removed": len(positions) if sanitize_nul else 0,
            "sanitized_in_memory": bool(positions and sanitize_nul),
        },
    )


def check_metadata_file(
    path: str | Path,
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
    role: str = "metadata",
) -> str:
    """Read a metadata file and return its text, failing loudly on what CSV cannot represent.

    Runs before the CSV reader so the diagnosis names the file and the offending offsets rather
    than surfacing a parser-internal error from somewhere inside a very large file.
    """
    result = _read_metadata_file(
        path,
        sanitize_nul=sanitize_nul,
        role=role,
        require_header=True,
    )
    if provenance is not None:
        provenance.append(dict(result.provenance))
    return result.text


def _open_metadata_csv(
    path: str | Path,
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
    role: str = "metadata",
) -> io.StringIO:
    """The single reading path for every metadata CSV, so the diagnosis cannot vary by loader."""
    return io.StringIO(
        check_metadata_file(
            path,
            sanitize_nul=sanitize_nul,
            provenance=provenance,
            role=role,
        ),
        newline="",
    )


def load_schema(
    path: str | Path,
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
    only_tables: Iterable[str] | None = None,
) -> SchemaMap:
    """Load source-table schema metadata from CSV, JSON, or a rich-JSON directory.

    Supported CSV shape:
      - rows with ``table_name`` and ``column_name``
      - optional ``type``/``column_type`` and ``comment``/``column_comment`` columns

    Supported JSON shapes:
      - rich table metadata with ``table_name``, ``schema[]``, and optional ``ddl``
      - a directory containing one rich table-metadata JSON document per table
      - ``{"db.table": ["c1", "c2"]}``
      - ``{"db.table": [{"name": "c1", "type": "string", "comment": "..."}]}``
      - ``{"db.table": {"column_details": [{"name": "c1"}]}}``
      - ``[{"table_name": "db.table", "column_name": "c1"}]``
      - ``{"tables": [{"table_name": "db.table", "columns": ["c1"]}]}``

    ``only_tables`` narrows a rich-JSON *directory* to the files naming one of those
    tables; a single file is read whole either way.
    """

    path = Path(path)
    if path.is_dir():
        return _raise_if_nothing_loaded(
            _load_schema_metadata_directory(
                path, sanitize_nul=sanitize_nul, provenance=provenance,
                only_tables=only_tables,
            )
        )
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_schema_csv(
            path, sanitize_nul=sanitize_nul, provenance=provenance
        )
    if suffix == ".json":
        return load_schema_json(
            path, sanitize_nul=sanitize_nul, provenance=provenance
        )
    raise ValueError(f"Unsupported schema metadata file type: {path}")


def load_schema_sources(
    paths: Iterable[str | Path],
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
    only_tables: Iterable[str] | None = None,
) -> SchemaMap:
    """Load ordered schema sources, keeping the first table definition as authoritative.

    Later sources fill tables missing from earlier sources. A conflicting definition for an
    already-covered table is recorded instead of being silently merged or overwriting DDL order.
    """
    loaded: list[SchemaMap] = []
    for path in paths:
        try:
            loaded.append(
                load_schema(
                    path, sanitize_nul=sanitize_nul, provenance=provenance,
                    only_tables=only_tables,
                )
            )
        except MetadataFileError as exc:
            # One source yielding nothing costs that source. On-demand loading passes a
            # computed list of paths, so raising here would put the original failure back:
            # one unusable file among the fifty a task needs would leave it with nothing
            # (METADATA-001). A batch that produced no table at all still raises, below.
            rejected = SchemaMap()
            rejected.metadata_conflicts.append({
                "table": "",
                "source_file": Path(path).name,
                "reason": "metadata_rejected",
                "issues": [str(exc).splitlines()[-1].strip()],
            })
            loaded.append(rejected)
    if not loaded:
        return SchemaMap()
    result = SchemaMap(
        loaded[0],
        column_details=getattr(loaded[0], "column_details", {}),
        table_details=getattr(loaded[0], "table_details", {}),
    )
    result.table_detail_provider = getattr(
        loaded[0],
        "table_detail_provider",
        None,
    )
    result.partition_columns = dict(getattr(loaded[0], "partition_columns", {}))
    result.column_descriptions = {
        table: dict(found) for table, found in getattr(loaded[0], "column_descriptions", {}).items()
    }
    # Rejected tables are carried across every source: a table whose metadata was supplied
    # and refused is a different problem from one nobody supplied, and only this list can
    # tell the two apart downstream.
    for source in loaded:
        for conflict in getattr(source, "metadata_conflicts", []):
            if conflict not in result.metadata_conflicts:
                result.metadata_conflicts.append(dict(conflict))
    for source_index, fallback in enumerate(loaded[1:], start=1):
        for table, columns in fallback.items():
            if table not in result:
                result[table] = list(columns)
                details = getattr(fallback, "column_details", {}).get(table)
                if details is not None:
                    result.column_details[table] = [
                        dict(item) for item in details
                    ]
                partitions = getattr(fallback, "partition_columns", {}).get(table)
                if partitions:
                    result.partition_columns[table] = list(partitions)
                continue
            if list(result[table]) != list(columns):
                result.metadata_conflicts.append({
                    "table": table,
                    "authoritative_columns": list(result[table]),
                    "fallback_columns": list(columns),
                    "fallback_source_index": source_index,
                    "resolution": "kept_authoritative",
                })
    _merge_fallback_table_details(result, loaded[1:])
    _merge_fallback_descriptions(result, loaded[1:])
    result.metadata_source_count = len(loaded)
    return _raise_if_nothing_loaded(result)


def _merge_fallback_table_details(result: SchemaMap, fallbacks: Iterable[SchemaMap]) -> None:
    """Authoritative first, fill what is missing -- per fact, not per table.

    Columns cannot be merged across sources (a half-authoritative column set describes no
    real table), but table-level facts are independent of each other: a catalog export that
    knows only the business domain and an authoritative one that knows only the Chinese name
    together describe the table better than either, and neither contradicts the other.
    """
    for fallback in fallbacks:
        for table, detail in getattr(fallback, "table_details", {}).items():
            if table not in result:
                continue
            result.table_details[table] = {
                **dict(detail),
                **result.table_details.get(table, {}),
            }


def _merge_fallback_descriptions(result: SchemaMap, fallbacks: Iterable[SchemaMap]) -> None:
    """A description a later source has of a column the table has and nobody described yet.

    Like a table's facts and unlike its column list, one column's description stands on its
    own; one of a column the authoritative list lacks describes nothing here."""
    for fallback in fallbacks:
        for table, found in getattr(fallback, "column_descriptions", {}).items():
            known = set(result.get(table, ()))
            for name, text in found.items():
                if name in known:
                    result.column_descriptions.setdefault(table, {}).setdefault(name, text)


def _raise_if_nothing_loaded(schema: SchemaMap) -> SchemaMap:
    """Partial success is normal; producing no table at all is not.

    An empty schema returned quietly reads the same as "these tables have no metadata",
    so the one case that still raises is the one where nothing could be loaded.
    """
    if schema or not schema.metadata_conflicts:
        return schema
    # Name why each one was refused: "nothing loaded" alone tells an operator to look,
    # not what to fix.
    rejected = "; ".join(
        f"{item.get('source_file') or item.get('table')}: "
        f"{', '.join(item.get('issues') or ['unknown_validation_error'])}"
        for item in schema.metadata_conflicts[:3]
    )
    raise MetadataFileError(
        f"源表权威 JSON 元数据全部无效，未能加载任何表\n  {rejected}"
    )


def load_schema_csv(
    path: str | Path,
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
) -> SchemaMap:
    schema: SchemaMap = SchemaMap()
    with _open_metadata_csv(
        path,
        sanitize_nul=sanitize_nul,
        provenance=provenance,
        role="schema",
    ) as f:
        for row in _dict_reader(f):
            table = row.get("table_name") or row.get("table") or ""
            column = row.get("column_name") or row.get("column") or row.get("name") or ""
            detail = {
                "name": column,
                "type": row.get("type") or row.get("data_type") or row.get("column_type"),
                "comment": row.get("comment") or row.get("column_comment"),
                **{key: row[key] for key in (*_COLUMN_PARTITION_KEYS, *_COLUMN_DESCRIPTION_KEYS) if row.get(key)},
            }
            _append_schema_column(schema, table, detail)
    return schema


def load_schema_json(
    path: str | Path,
    *,
    sanitize_nul: bool = False,
    provenance: list[dict] | None = None,
) -> SchemaMap:
    result = _read_metadata_file(
        path,
        sanitize_nul=sanitize_nul,
        role="schema",
        require_header=False,
    )
    try:
        data = json.loads(result.text)
    except json.JSONDecodeError as exc:
        # As MetadataFileError, so load_schema_sources' per-file guard catches it. Raw
        # JSONDecodeError slipped past that guard, which is why one bad file still cost the
        # whole batch long after 0.1.6 set the rule that it should not (META-ISOLATION-001).
        raise MetadataFileError(
            f"源表 schema 元数据不是合法 JSON: {path}\n"
            f"  位置: line {exc.lineno}, column {exc.colno}\n"
            f"  原因: {exc.msg}"
        ) from exc
    if provenance is not None:
        provenance.append(dict(result.provenance))
    return _raise_if_nothing_loaded(_schema_from_json_value(data, source_path=path))


def materialize_schema(provider: SchemaProvider, tables: Iterable[str]) -> SchemaMap:
    """Fetch a parser-ready schema map from a provider for selected tables."""

    schema: SchemaMap = SchemaMap()
    for table in tables:
        columns = provider.get_columns(table)
        if columns:
            key = normalize_table_name(table)
            details = _column_details_from_columns(columns)
            schema[key] = _dedupe_columns(detail["name"] for detail in details)
            _merge_column_details(schema, key, details)
            _record_column_descriptions(schema, key, columns)
    return schema


def _schema_from_json_value(
    data,
    *,
    source_path: str | Path = "<schema-json>",
) -> SchemaMap:
    schema: SchemaMap = SchemaMap()

    if _is_rich_table_metadata_document(data):
        _append_rich_table_schema(schema, data, Path(source_path))
        return schema

    if isinstance(data, dict) and isinstance(data.get("tables"), list):
        _append_table_list(schema, data["tables"], Path(source_path))
        return schema

    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            table = item.get("table_name") or item.get("table") or ""
            column = {
                "name": item.get("column_name") or item.get("column") or item.get("name") or "",
                "type": item.get("type") or item.get("data_type") or item.get("column_type"),
                "comment": item.get("comment") or item.get("column_comment"),
                **{key: item[key] for key in _COLUMN_DESCRIPTION_KEYS if item.get(key)},
            }
            _append_schema_column(schema, table, column)
        return schema

    if isinstance(data, dict):
        _append_table_keyed_map(schema, data)
        return schema

    raise ValueError("Unsupported JSON schema metadata shape")


def _append_table_list(schema: SchemaMap, items: list, source_path: Path) -> None:
    """The aggregate ``{"tables": [...]}`` shape: rich documents and lightweight entries alike."""
    for item in items:
        if not isinstance(item, dict):
            continue
        if _is_rich_table_metadata_document(item):
            _append_rich_table_schema(schema, item, source_path)
            continue
        table = item.get("table_name") or item.get("table") or item.get("name") or ""
        columns = item.get("column_details") or item.get("columns") or []
        # The entry describes the table as well as its columns: the same table-level keys
        # a rich document carries, read by the same normalizer.
        _append_table_detail(schema, table, item)
        for column in _iter_column_details(columns):
            _append_schema_column(schema, table, column)
        _record_column_descriptions(schema, table, columns)


def _append_table_keyed_map(schema: SchemaMap, data: dict) -> None:
    """The ``{"db.table": [...] | {...}}`` shorthand, whose value may also describe the table."""
    for table, columns in data.items():
        if table == "tables":
            continue
        if isinstance(columns, dict):
            _append_table_detail(schema, table, columns)
            columns = columns.get("column_details") or columns.get("columns") or columns.get("fields") or []
        for column in _iter_column_details(columns):
            _append_schema_column(schema, table, column)
        _record_column_descriptions(schema, table, columns)


def _load_schema_metadata_directory(
    path: Path,
    *,
    sanitize_nul: bool,
    provenance: list[dict] | None,
    only_tables: Iterable[str] | None = None,
) -> SchemaMap:
    # Import lazily because the target metadata module uses the shared file-reading
    # helpers above. Rich table metadata is deliberately one contract for source
    # star expansion and target positional binding.
    from .target_table_metadata import load_target_table_metadata

    metadata = load_target_table_metadata(
        path,
        sanitize_nul=sanitize_nul,
        provenance=provenance,
        provenance_role="schema",
        only_tables=only_tables,
    )
    schema = SchemaMap()
    for item in metadata.values():
        _append_loaded_table_schema(schema, item, path / item.source_file)
    return schema


def _is_rich_table_metadata_document(data: object) -> bool:
    return (
        isinstance(data, dict)
        and bool(data.get("table_name") or data.get("full_table_name"))
        and ("schema" in data or "ddl" in data)
    )


def _append_rich_table_schema(
    schema: SchemaMap,
    document: dict,
    source_path: Path,
) -> None:
    from .target_table_metadata import _target_table_metadata_from_document

    item = _target_table_metadata_from_document(document, source_path)
    _append_loaded_table_schema(schema, item, source_path)


def _append_loaded_table_schema(schema: SchemaMap, item, source_path: Path) -> None:
    """Record one table's columns, or record why it could not be used.

    Rejection costs this table and nothing else, whether the caller named a directory or a
    list of files. On-demand loading passes a computed list of paths, so a rule that raised
    for named files would put the original failure straight back: one unusable file among
    the fifty a task needs would again leave that task with no metadata at all
    (METADATA-001).
    """
    if not item.usable:
        schema.metadata_conflicts.append({
            "table": item.table_name or item.full_table_name,
            "source_file": source_path.name,
            "reason": "metadata_rejected",
            "issues": list(item.validation_issues) or ["unknown_validation_error"],
        })
        return
    table = item.table_name or item.full_table_name
    _append_table_detail(schema, table, item.table_detail)
    _record_partition_columns(schema, table, item.partition_columns)
    # One merge for the whole table: merging column by column rebuilt the table's detail
    # index once per column, quadratic in its width.
    _append_schema_columns(
        schema,
        table,
        [
            {"name": column.name, "type": column.data_type, "comment": column.comment}
            for column in item.columns
        ],
    )
    _record_column_descriptions(
        schema, table,
        [{"name": column.name, "description": column.description} for column in item.columns],
    )


def _iter_column_details(columns) -> Iterable[dict]:
    if isinstance(columns, dict):
        columns = columns.get("column_details") or columns.get("columns") or columns.get("fields") or []
    if not isinstance(columns, list):
        return []

    details = []
    for column in columns:
        if isinstance(column, str):
            details.append(_normalize_column_detail({"name": column}))
        elif isinstance(column, dict):
            details.append(_normalize_column_detail(column))
    return details


def _append_schema_columns(schema: SchemaMap, table: str, columns: list[dict]) -> None:
    table_key = normalize_table_name(table)
    details = [_normalize_column_detail(column) for column in columns]
    details = [detail for detail in details if detail["name"]]
    if not table_key or not details:
        return
    cols = schema.setdefault(table_key, [])
    seen = set(cols)
    for detail in details:
        if detail["name"] not in seen:
            cols.append(detail["name"])
            seen.add(detail["name"])
    _merge_column_details(schema, table_key, details)


def _append_schema_column(schema: SchemaMap, table: str, column: str | dict) -> None:
    table_key = normalize_table_name(table)
    detail = _normalize_column_detail(column)
    column_name = detail["name"]
    if not table_key or not column_name:
        return
    if isinstance(column, Mapping) and _column_partition_flag(column):
        _record_partition_columns(schema, table_key, [column_name])
    _record_column_descriptions(schema, table_key, [column])
    cols = schema.setdefault(table_key, [])
    if column_name not in cols:
        cols.append(column_name)
    _merge_column_details(schema, table_key, [detail])


# The spellings a column entry states "I am a partition column" with.
_COLUMN_PARTITION_KEYS = ("isPartition", "is_partition", "partition")


def _column_partition_flag(column: Mapping) -> bool:
    for key in _COLUMN_PARTITION_KEYS:
        value = column.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if value is not None and str(value).strip():
            return str(value).strip().lower() in _TRUE_TEXT
    return False


def _record_partition_columns(schema: SchemaMap, table: str, columns: Iterable[str]) -> None:
    table_key = normalize_table_name(table)
    names = [str(name).strip().strip("`").lower() for name in columns if str(name).strip()]
    if not table_key or not names:
        return
    known = schema.partition_columns.setdefault(table_key, [])
    known.extend(name for name in names if name not in known)


def partition_columns_for_table(schema: Mapping, table_name: str) -> list[str] | None:
    """The partition columns the metadata states for a table, or None when it states none.

    None is "the metadata does not say", never "the table has no partitions": most
    exports flag nothing, and a reader must fall back rather than conclude.
    """
    known = getattr(schema, "partition_columns", {}).get(schema_table_key(schema, table_name))
    return list(known) if known else None


# The spellings a column entry carries its long description under.
_COLUMN_DESCRIPTION_KEYS = ("columnDesc", "column_desc", "description")


def column_description(column: Mapping) -> str | None:
    """A column entry's long description, whichever spelling carries one."""
    return next((text for key in _COLUMN_DESCRIPTION_KEYS
                 if (text := _blank_to_none(column.get(key))) is not None), None)


def _record_column_descriptions(schema: SchemaMap, table: str, columns) -> None:
    """Keep the descriptions of ``columns``, entries as the document spells them; the first
    one of a column stands."""
    table_key = normalize_table_name(table)
    if isinstance(columns, Mapping):
        columns = columns.get("column_details") or columns.get("columns") or columns.get("fields") or []
    for column in columns if table_key and isinstance(columns, list) else ():
        text = column_description(column) if isinstance(column, Mapping) else None
        name = _normalize_column_detail(column)["name"] if text else ""
        if name:
            schema.column_descriptions.setdefault(table_key, {}).setdefault(name, text)


def column_descriptions_for_table(schema: Mapping, table_name: str) -> dict[str, str]:
    """``column -> long description`` as the metadata words it, unmasked: a caller masks it
    (:func:`scope_lineage.redaction.redact`) as it masks the comments before publishing."""
    known = getattr(schema, "column_descriptions", {}).get(schema_table_key(schema, table_name))
    return dict(known or {})


def _column_details_from_columns(columns) -> list[dict]:
    return list(_iter_column_details(columns))


def _normalize_column_detail(column: str | Mapping | None) -> dict:
    if isinstance(column, str):
        raw = {"name": column}
    elif isinstance(column, Mapping):
        raw = dict(column)
    else:
        raw = {}

    name = (
        raw.get("column_name")
        or raw.get("columnName")
        or raw.get("name")
        or raw.get("column")
        or ""
    )
    col_type = (
        raw.get("type") or raw.get("data_type") or raw.get("column_type")
        or raw.get("columnType")
    )
    comment = raw.get("comment") or raw.get("column_comment") or raw.get("columnComment")
    return {
        # Lower-cased for the same reason normalize_table_name lower-cases: sqlglot's qualify
        # normalizes unquoted identifiers to lower case, so every column reference reaching the
        # resolver is lower-case. Table names were normalized and column names were not, so an
        # upper-case metadata export matched nothing -- SELECT * then copied the schema's casing
        # into scope columns while references stayed lower-case, breaking source chains to
        # UNKNOWN with no warning (SCHEMA-CASE-001).
        "name": (name or "").strip().strip("`").lower(),
        "type": _blank_to_none(col_type),
        "comment": _blank_to_none(comment),
    }


# The table-level facts an export may carry, each with the spellings seen in the wild, most
# specific first. The canonical name is always the first alias, so normalizing an already
# normalized detail is a no-op -- rich JSON is normalized once at load and again whenever a
# SchemaMap is rebuilt from another, and a lossy round trip would quietly drop facts.
#
# Deliberately absent: `tbl_pic` (a contact email), every timestamp, and quality rates. They
# are not facts about what the table *is*, and the first is PII that must not travel into any
# published artifact.
_TABLE_DETAIL_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("table_name_cn", ("table_name_cn", "name_cn", "table_alias", "table_comment", "comment")),
    ("table_desc", ("table_desc", "description", "desc", "comment")),
    ("domain", ("domain", "buzi_domain", "业务域")),
    ("domain_path", ("domain_path", "buzi_domain_tree_names")),
    ("project", ("project", "project_name")),
    ("project_code", ("project_code",)),
    ("owner", ("owner", "owner_name")),
    ("table_label_layer", ("table_label_layer", "layer", "data_layer", "data_level")),
    ("physical_type", ("physical_type", "table_physical_type")),
)

_PARTITION_FLAG_KEYS = ("is_partitioned", "is_partition")
_TRUE_TEXT = frozenset({"1", "true", "yes", "y"})
_FALSE_TEXT = frozenset({"0", "false", "no", "n"})


#: Why a table fact holding ``@`` was refused, as the warning and the patch report say it.
PRIVACY_REFUSED_REASON = "contains @, refused by privacy rule"


def _table_fact(
    raw: Mapping, keys: Iterable[str], refused: list[str] | None = None
) -> str | None:
    """The first spelling that carries a usable value.

    A value containing ``@`` is refused wherever it appears rather than only under the key
    the export is known to put an address in: an owner field that turns out to hold a
    mailbox is the same disclosure as ``tbl_pic``, and the artifacts are published.
    ``refused`` collects the keys whose value was refused -- the key, never the value --
    so a caller can say a fact was supplied and dropped instead of dropping it silently.
    """
    for key in keys:
        value = _blank_to_none(raw.get(key))
        if value is None:
            continue
        if "@" not in value:
            return value
        if refused is not None and key not in refused:
            refused.append(key)
    return None


def _partition_flag(raw: Mapping) -> bool | None:
    """``True``/``False`` when the export states it, ``None`` when it does not.

    ``0`` is a fact -- "this table is not partitioned" -- so it must not be folded into
    absence the way a blank string is.
    """
    for key in _PARTITION_FLAG_KEYS:
        value = raw.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        text = _blank_to_none(value)
        if text is None:
            continue
        if text.lower() in _TRUE_TEXT:
            return True
        if text.lower() in _FALSE_TEXT:
            return False
    return None


def _normalize_table_detail(
    table: str,
    detail: Mapping | None,
    *,
    include_table_name: bool = True,
    refused: list[str] | None = None,
) -> dict:
    raw = dict(detail or {})
    result = {}
    for name, keys in _TABLE_DETAIL_KEYS:
        value = _table_fact(raw, keys, refused)
        if value is not None:
            result[name] = value
    partitioned = _partition_flag(raw)
    if partitioned is not None:
        result["is_partitioned"] = partitioned
    if include_table_name:
        result["table_name"] = (table or raw.get("table_name") or raw.get("table") or "").strip().strip("`")
    return result


def _append_table_detail(schema: SchemaMap, table: str, raw: Mapping | None) -> None:
    """Record one table's table-level facts, merging with what an earlier document gave.

    Silent when the document carries none: an empty ``table_metadata`` in the contract
    would read as "the metadata describes this table and says nothing", which is a
    different claim from "no metadata described it".
    """
    table_key = normalize_table_name(table)
    if not table_key or not isinstance(raw, Mapping):
        return
    refused: list[str] = []
    detail = _normalize_table_detail(
        table_key, raw, include_table_name=False, refused=refused
    )
    _record_privacy_refusal(schema, table_key, refused)
    if not detail:
        return
    schema.table_details[table_key] = {
        **schema.table_details.get(table_key, {}),
        **detail,
    }


def _record_privacy_refusal(schema: SchemaMap, table_key: str, refused: list[str]) -> None:
    """D7: a table fact refused for holding ``@`` is said, not dropped in silence.

    The rule stays as strict as it is -- ``快照表 @每日零点`` is refused although it is no
    address -- but the diagnostics now carry one warning per table naming the refused
    keys. The value is never quoted: it may be the very address the rule protects.
    """
    if not refused:
        return
    warning = {
        "table": table_key,
        "reason": "privacy_refused",
        "issues": [f"{key} {PRIVACY_REFUSED_REASON}" for key in refused],
    }
    if warning not in schema.metadata_conflicts:
        schema.metadata_conflicts.append(warning)


def _merge_column_details(schema: SchemaMap, table_key: str, details: Iterable[dict]) -> None:
    existing = {item["name"]: item for item in schema.column_details.get(table_key, [])}
    ordered_names = [item["name"] for item in schema.column_details.get(table_key, [])]
    for detail in details:
        name = detail.get("name")
        if not name:
            continue
        if name not in existing:
            ordered_names.append(name)
            existing[name] = {"name": name, "type": None, "comment": None}
        existing[name] = {
            "name": name,
            "type": detail.get("type"),
            "comment": detail.get("comment"),
        }
    schema.column_details[table_key] = [existing[name] for name in ordered_names]


def column_details_for_table(schema: Mapping[str, Iterable[str]], table_name: str) -> list[dict]:
    """Return column metadata details for a table, defaulting type/comment to null."""
    key = schema_table_key(schema, table_name)
    details_by_table = getattr(schema, "column_details", {})
    details = details_by_table.get(key)
    if details is not None:
        return [dict(item) for item in details]

    cols = lookup_columns(schema, table_name) or []
    return [{"name": col, "type": None, "comment": None} for col in cols]


def table_details_for_table(schema: Mapping[str, Iterable[str]], table_name: str) -> dict:
    """Return table-level metadata for a table, if attached to the schema."""
    key = schema_table_key(schema, table_name)
    details_by_table = getattr(schema, "table_details", {})
    detail = details_by_table.get(key)
    if detail is not None:
        return dict(detail)
    provider = getattr(schema, "table_detail_provider", None)
    provided = provider(table_name) if callable(provider) else None
    return dict(provided) if isinstance(provided, Mapping) else {}


def _blank_to_none(value) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _dedupe_columns(columns: Iterable[str]) -> list[str]:
    result = []
    seen = set()
    for column in columns:
        name = (column or "").strip().strip("`")
        if not name or name in seen:
            continue
        seen.add(name)
        result.append(name)
    return result
