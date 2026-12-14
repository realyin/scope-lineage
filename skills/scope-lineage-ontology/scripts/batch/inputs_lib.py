"""Read run-level inputs with the tool's own loaders (review-v7 finding 4: no re-derived readers).
Every function returns {canonical table: {column or "(表)": value}} holding only what the tool keeps."""
import dataclasses, os
from scope_lineage.table_identity import canonical_table_name
from scope_lineage.metadata.schema_metadata import load_schema
from scope_lineage.metadata.metadata_patch import load_metadata_patch
from scope_lineage.metadata.target_table_metadata import load_target_table_metadata

def canon(t):
    # the tool's spelling, then the last two parts: a catalog prefix the run did not configure is merged too (deliberate over-merge)
    return ".".join(canonical_table_name(t).split(".")[-2:])

def schema_entries(path):
    if not path or not os.path.exists(path): return {}
    s, out = load_schema(path), {}
    for t, cols in s.column_details.items():
        e = out.setdefault(canon(t), {})
        for c in cols: e[str(c.get("name")).lower()] = {k: v for k, v in c.items() if k != "name"}
    for t, d in s.table_details.items(): out.setdefault(canon(t), {})["(表)"] = d
    for t, cols in s.items():                       # shapes with names only
        for c in cols: out.setdefault(canon(t), {}).setdefault(str(c).lower(), {})
    return out

def ddl_entries(path):
    if not path or not os.path.exists(path): return {}
    out = {}
    for t, m in load_target_table_metadata(path).items():
        e = out.setdefault(canon(t), {})
        for c in m.columns: e[c.name.lower()] = {k: v for k, v in dataclasses.asdict(c).items() if k != "name"}
        rest = {k: v for k, v in dataclasses.asdict(m).items() if k not in ("columns", "table_name", "full_table_name")}
        e["(表)"] = rest
    return out

def patch_entries(path):
    if not path or not os.path.exists(path): return {}
    p, out = load_metadata_patch([path]), {}
    for t, v in p.tables.items(): out.setdefault(canon(t), {})["(表)"] = v
    for (t, c), v in p.columns.items(): out.setdefault(canon(t), {})[c.lower()] = v
    return out

LOADERS = {"schema": schema_entries, "ddl": ddl_entries, "patch": patch_entries}
