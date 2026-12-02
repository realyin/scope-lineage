"""INLINE / STACK over literals is a constant row set, like a multi-row VALUES (L3-c).

``SELECT INLINE(ARRAY(STRUCT(...), ...)) AS (c1, c2)`` used as an inline dictionary lost
its lineage: the multi-alias projection took only column references as sources, found
none, and minted every column with an empty source list, so a field reading it had
``root_source_fields == []``. ``LATERAL VIEW INLINE(...)`` kept a source, but the whole
call as one constant for every column, and an unaliased ``SELECT INLINE(...)`` became one
column named by its expression. Each spelling now gives one column per struct field with
that field's per-row constants, the expression ``(<row 1>, <row 2>, ...)`` and the VALUES
classification rule; ``STACK(n, ...)`` the same, and a JOIN filter narrows them (L3-b).
"""

from __future__ import annotations

import pytest

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage

SCHEMA = {"src.t_a": ["id", "status"], "dw.t_out": ["id", "status_label"]}
ROWS = (
    "STRUCT('k1', 'TypeA', '0', 'Zero'), STRUCT('k2', 'TypeA', '1', 'One'),"
    " STRUCT('k3', 'TypeB', '0', 'Nil')"
)
STACK = "STACK(3, 'k1', 'TypeA', '0', 'Zero', 'k2', 'TypeA', '1', 'One', 'k3', 'TypeB', '0', 'Nil')"
DICTS = {
    "inline_from_subquery": (
        f"SELECT * FROM (SELECT INLINE(ARRAY({ROWS})) AS (id, kind, code, label))"
    ),
    "inline_select": f"SELECT INLINE(ARRAY({ROWS})) AS (id, kind, code, label)",
    "lateral_view_inline": (
        "SELECT t.id, t.kind, t.code, t.label FROM (SELECT 1 AS x) s "
        f"LATERAL VIEW INLINE(ARRAY({ROWS})) t AS id, kind, code, label"
    ),
    "inline_named_struct": (
        "SELECT INLINE(ARRAY("
        "NAMED_STRUCT('id', 'k1', 'kind', 'TypeA', 'code', '0', 'label', 'Zero'),"
        " NAMED_STRUCT('id', 'k2', 'kind', 'TypeA', 'code', '1', 'label', 'One'),"
        " NAMED_STRUCT('id', 'k3', 'kind', 'TypeB', 'code', '0', 'label', 'Nil')))"
    ),
    "stack_select": f"SELECT {STACK} AS (id, kind, code, label)",
    "stack_from_subquery": f"SELECT * FROM (SELECT {STACK} AS (id, kind, code, label))",
    "lateral_view_stack": (
        f"SELECT t.id, t.kind, t.code, t.label FROM (SELECT 1 AS x) s "
        f"LATERAL VIEW {STACK} t AS id, kind, code, label"
    ),
    "values": (
        "SELECT * FROM VALUES ('k1', 'TypeA', '0', 'Zero'), ('k2', 'TypeA', '1', 'One'),"
        " ('k3', 'TypeB', '0', 'Nil') AS t(id, kind, code, label)"
    ),
}
PINNED = "LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'"
UNPINNED = "LEFT JOIN dict g ON a.status = g.code"


def _sql(dictionary: str, join: str, label: str = "label") -> str:
    return (
        f"WITH dict AS ({dictionary}) INSERT OVERWRITE TABLE dw.t_out "
        f"SELECT a.id, g.{label} AS status_label FROM src.t_a a {join}"
    )


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))


def _roots(document: dict) -> list[str]:
    chain = next(
        c for c in document["field_mapping_chains"]
        if c["target_field"].split(".")[-1] == "status_label"
    )
    return chain["root_source_fields"]


def _generated(document: dict) -> list[str]:
    row = next(r for r in document["end_to_end_lineage"] if r["column"] == "status_label")
    return [source["value"] for source in row.get("generated_sources") or []]


def _row_set_column(document: dict, name: str) -> dict:
    for scope in document["scopes"].values():
        for output in scope["outputs"]:
            if output["name"] == name and output["expression"].startswith("("):
                return output
    raise AssertionError(f"no row-set column {name}")


@pytest.mark.parametrize("spelling", sorted(DICTS))
def test_every_spelling_traces_to_every_row(spelling):
    document = _document(_sql(DICTS[spelling], UNPINNED))
    assert _roots(document) == ["CONSTANT.'Zero'", "CONSTANT.'One'", "CONSTANT.'Nil'"]
    assert _generated(document) == ["'Zero'", "'One'", "'Nil'"]
    assert next(
        r for r in document["end_to_end_lineage"] if r["column"] == "status_label"
    )["trace_complete"] is True


@pytest.mark.parametrize("spelling", sorted(DICTS))
def test_every_spelling_lists_its_rows_like_values(spelling):
    document = _document(_sql(DICTS[spelling], UNPINNED))
    label = _row_set_column(document, "label")
    assert label["transform"] == "CONSTANT"
    assert label["expression"] == "('Zero', 'One', 'Nil')"
    assert [s["column"] for s in label["sources"]] == ["'Zero'", "'One'", "'Nil'"]
    kind = _row_set_column(document, "kind")
    assert kind["expression"] == "('TypeA', 'TypeA', 'TypeB')"
    assert [s["column"] for s in kind["sources"]] == ["'TypeA'", "'TypeB'"]


@pytest.mark.parametrize("spelling", sorted(DICTS))
def test_a_join_filter_narrows_every_spelling(spelling):
    document = _document(_sql(DICTS[spelling], PINNED))
    assert _roots(document) == ["CONSTANT.'Zero'", "CONSTANT.'One'"]


def test_an_unaliased_inline_takes_the_struct_field_names():
    document = _document(_sql(f"SELECT INLINE(ARRAY({ROWS}))", UNPINNED, "col4"))
    assert _roots(document) == ["CONSTANT.'Zero'", "CONSTANT.'One'", "CONSTANT.'Nil'"]


def test_an_unaliased_stack_takes_spark_default_names():
    document = _document(_sql(f"SELECT {STACK}", UNPINNED, "col3"))
    assert _roots(document) == ["CONSTANT.'Zero'", "CONSTANT.'One'", "CONSTANT.'Nil'"]


def test_a_mixed_column_is_an_expression_whatever_the_row_order():
    document = _document(_sql(
        "SELECT INLINE(ARRAY(STRUCT('k1', MD5('x')), STRUCT('k2', 'One'))) AS (code, label)",
        UNPINNED,
    ))
    assert _row_set_column(document, "label")["transform"] == "EXPRESSION"


def test_a_single_row_inline_is_one_constant():
    document = _document(_sql(
        "SELECT INLINE(ARRAY(STRUCT('0', 'Zero'))) AS (code, label)", UNPINNED
    ))
    label = next(
        o for o in document["scopes"]["cte:dict"]["outputs"] if o["name"] == "label"
    )
    assert label["expression"] == "'Zero'"
    assert [s["column"] for s in label["sources"]] == ["'Zero'"]


@pytest.mark.parametrize(
    "dictionary",
    [
        # reads a column: not a constant row set, the old resolution stands
        "SELECT INLINE(ARRAY(STRUCT(s.x, 'Zero'))) AS (code, label) FROM (SELECT '0' AS x) s",
        # a STACK whose values do not fill its rows (Spark pads with NULL)
        "SELECT STACK(2, '0', 'Zero', '1') AS (code, label)",
    ],
    ids=["column_reference", "stack_with_padding"],
)
def test_what_is_not_a_plain_constant_row_set_keeps_the_old_shape(dictionary):
    document = _document(_sql(dictionary, UNPINNED))
    label = next(
        o for o in document["scopes"]["cte:dict"]["outputs"] if o["name"] == "label"
    )
    assert label["transform"] == "EXPRESSION"
    assert not label["expression"].startswith("(")


def test_an_explode_over_a_column_is_unchanged():
    document = _document(
        "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, e.v AS status_label FROM src.t_a a "
        "LATERAL VIEW EXPLODE(SPLIT(a.status, ',')) e AS v"
    )
    assert _roots(document) == ["src.t_a.status"]
