"""A small invented catalog for the ``catalog probes`` tests, the facts its tables have, and
a way to run a generated probe on rows: the Spark SQL transpiled to SQLite and executed in
process, so a test asserts the numbers the query computes, not only its text.

Concepts: ``c_a`` (identifier ``a_no``), ``c_b`` (``b_no``) holding ``a_no``, ``c_c``
(``c_no``, unique only per ``c_a``), ``c_x`` with no table. Relation ``rel:b_of_a``: one
``c_b`` per ``c_a`` at most (``from: 0..1``).
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path

import sqlglot

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.catalog.probes import TableFacts

DAY = "20240131"
DOMAIN = {"id": "domain:d", "name": "d", "description": "invented"}


def _attribute(concept: str, name: str, **extra) -> dict:
    return {"id": f"attr:{concept}.{name}", "name": name, "definition": name,
            "category": "descriptive", "type": "string", **extra}


FILES = {
    "catalog.json": {"doc_format": "catalog-yaml/1", "name": "probe-demo"},
    "domains.json": {"domains": [DOMAIN]},
    "identifiers.json": {"identifiers": [
        {"id": "id:a_no", "name": "a", "identifies": "concept:c_a", "scope": "global"},
        {"id": "id:b_no", "name": "b", "identifies": "concept:c_b", "scope": "global"},
        {"id": "id:c_no", "name": "c", "identifies": "concept:c_c",
         "scope": {"per": ["concept:c_a"]}},
        {"id": "id:x_no", "name": "x", "identifies": "concept:c_x", "scope": "global"},
    ]},
    "code_sets.json": {"code_sets": [
        {"id": "code:status", "name": "status", "values": [
            {"value": "K1", "meaning": "k1"}, {"value": "K2", "meaning": "k2"},
            {"value": "K3", "meaning": "k3"}, {"value": "K4", "meaning": "k4", "retired": True}]},
        {"id": "code:kind", "name": "kind", "values": [{"value": "1", "meaning": "one"}]},
        {"id": "code:dict", "name": "dict", "values": [],
         "lookup": {"table": "demo_dwd.t_dict", "code_column": "cd",
                    "meaning_columns": [{"column": "nm"}]}},
    ]},
    "concepts/d.json": {"concepts": [
        {"id": "concept:c_a", "kind": "entity", "name": "a", "definition": "a",
         "domain": "domain:d", "identifiers": ["id:a_no"], "primary_identifier": "id:a_no",
         "attributes": [_attribute("c_a", "status", code_set="code:status"),
                        _attribute("c_a", "kind_name", code_set="code:kind"),
                        _attribute("c_a", "dict_cd", code_set="code:dict")]},
        {"id": "concept:c_b", "kind": "entity", "name": "b", "definition": "b",
         "domain": "domain:d", "identifiers": ["id:b_no"], "primary_identifier": "id:b_no",
         "attributes": [_attribute("c_b", "amt")]},
        {"id": "concept:c_c", "kind": "entity", "name": "c", "definition": "c",
         "domain": "domain:d", "identifiers": ["id:c_no"], "primary_identifier": "id:c_no", "attributes": []},
        {"id": "concept:c_x", "kind": "entity", "name": "x", "definition": "x",
         "domain": "domain:d", "identifiers": ["id:x_no"], "primary_identifier": "id:x_no", "attributes": []},
    ]},
    "relations.json": {"relations": [
        {"id": "rel:b_of_a", "kind": "association", "from": "concept:c_b",
         "to": "concept:c_a", "name": "of", "cardinality": {"from": "0..1", "to": "1"}},
        {"id": "rel:c_of_a", "kind": "composition", "from": "concept:c_a",
         "to": "concept:c_c", "name": "has", "cardinality": {"from": "1", "to": "0..*"}},
        {"id": "rel:b_to_x", "kind": "association", "from": "concept:c_b",
         "to": "concept:c_x", "name": "to", "cardinality": {"from": "0..*", "to": "1"}},
    ]},
    "mapping/d.json": {"representations": [
        {"table": "demo_dwd.t_a", "concept": "concept:c_a", "kind": "core",
         "grain": {"identifiers": ["id:a_no"], "source": "inferred"}, "time": "snapshot",
         "table_status": "active", "bindings": [
             {"column": "a_no", "to": "identifier", "ref": "id:a_no"},
             {"column": "status", "to": "attribute", "ref": "attr:c_a.status"},
             {"column": "kind_name", "to": "attribute", "ref": "attr:c_a.kind_name",
              "holds": ["meaning"]},
             {"column": "dict_cd", "to": "attribute", "ref": "attr:c_a.dict_cd"},
             {"column": "dt", "to": "technical"}]},
        {"table": "demo_dwd.t_b", "concept": "concept:c_b", "kind": "core",
         "grain": {"identifiers": ["id:b_no"], "source": "declared"}, "time": "snapshot",
         "table_status": "active", "bindings": [
             {"column": "b_no", "to": "identifier", "ref": "id:b_no"},
             {"column": "a_no", "to": "foreign_identifier", "ref": "id:a_no"},
             {"column": "x_no", "to": "foreign_identifier", "ref": "id:x_no"},
             {"column": "amt", "to": "attribute", "ref": "attr:c_b.amt"},
             {"column": "dt", "to": "technical"}]},
        {"table": "demo_dwd.t_b_his", "concept": "concept:c_b", "kind": "state_history",
         "grain": {"identifiers": ["id:b_no"], "extra": ["seq"], "source": "inferred"},
         "time": "incremental", "table_status": "active", "bindings": [
             {"column": "b_no", "to": "identifier", "ref": "id:b_no"},
             {"column": "a_no", "to": "foreign_identifier", "ref": "id:a_no"},
             {"column": "seq", "to": "technical"},
             {"column": "dt", "to": "technical"}]},
        {"table": "demo_dwd.t_c", "concept": "concept:c_c", "kind": "dependent",
         "grain": {"identifiers": ["id:c_no"], "source": "inferred"}, "time": "snapshot",
         "table_status": "active", "bindings": [
             {"column": "c_no", "to": "identifier", "ref": "id:c_no"},
             {"column": "a_no", "to": "foreign_identifier", "ref": "id:a_no"},
             {"column": "dt", "to": "technical"}]},
    ]},
}

FACTS = {
    "demo_dwd.t_a": TableFacts({"a_no": "bigint", "status": "string", "kind_name": "string",
                                "dict_cd": "string", "dt": "string"}, frozenset({"dt"})),
    "demo_dwd.t_b": TableFacts({"b_no": "string", "a_no": "string", "x_no": "string",
                                "amt": "decimal(10,2)", "dt": "string"}, frozenset({"dt"})),
    "demo_dwd.t_b_his": TableFacts({"b_no": "string", "a_no": "string", "seq": "int",
                                    "dt": "string", "src": "string"}, frozenset({"dt", "src"})),
    "demo_dwd.t_c": TableFacts({"c_no": "string", "a_no": "bigint", "dt": "string"},
                               frozenset({"dt"})),
}
DATES = {"dt": "dt"}


def write_catalog(root: Path, files: dict | None = None) -> Path:
    for name, data in (files or FILES).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return root


def files(change=None) -> dict:
    """A deep copy of the catalog files, ``change(files)`` applied."""
    found = copy.deepcopy(FILES)
    if change is not None:
        change(found)
    return found


def representation(found: dict, table: str) -> dict:
    return next(r for r in found["mapping/d.json"]["representations"] if r["table"] == table)


def built(root: Path, found: dict | None = None) -> dict:
    return build_ontology(load_catalog(write_catalog(root, found)))


def run(sql: str, tables: dict[str, tuple[dict[str, str], list[tuple]]],
        values: dict[str, str] | None = None) -> list[dict]:
    """Rows of ``sql`` (Spark, placeholders filled with ``values``, default ``${dt}`` = DAY)
    over ``tables``: ``db.table`` -> ({column: sqlite type}, rows)."""
    for name, value in (values or {"${dt}": DAY}).items():
        sql = sql.replace(name, value)
    lite = sqlglot.transpile(sql, read="spark", write="sqlite")[0]
    connection = sqlite3.connect(":memory:")
    for database in sorted({name.split(".")[0] for name in tables}):
        connection.execute(f"ATTACH DATABASE ':memory:' AS {database}")
    for name, (columns, rows) in tables.items():
        connection.execute(f"CREATE TABLE {name} ({', '.join(f'{c} {t}' for c, t in columns.items())})")
        marks = ", ".join("?" for _ in columns)
        connection.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
    cursor = connection.execute(lite)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]
