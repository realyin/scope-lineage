"""A JOIN ON / WHERE that pins a constant row set's columns filters its rows (L3-b).

Since a multi-row VALUES keeps every row, a field reading the dictionary traced to every
row, including rows its JOIN condition rules out. Only top-level AND conjuncts of the
shape ``<alias>.<col> = <literal>`` / ``<alias>.<col> IN (<literals>)`` filter, only on a
side the join does not preserve, and anything not decidable statically keeps every row.
A condition no row satisfies keeps every row with a warning instead of emptying lineage.
"""

from __future__ import annotations

import pytest

from scope_lineage import build_semantic_profile
from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage

SCHEMA = {
    "src.t_a": ["id", "status", "kind"],
    "src.t_b": ["code", "kind", "label"],
    "dw.t_out": ["id", "status_label", "other_label"],
}
DICT = (
    "WITH dict AS ("
    " SELECT * FROM VALUES ('k1', 'TypeA', '0', 'Zero'), ('k2', 'TypeA', '1', 'One'),"
    " ('k3', 'TypeB', '0', 'Nil') AS t(id, kind, code, label)) "
)
ALL_ROWS = {"CONSTANT.'Zero'", "CONSTANT.'One'", "CONSTANT.'Nil'"}


def _document(sql: str) -> dict:
    return to_lineage_dict(parse_scope_lineage(sql, "t", schema=SCHEMA))


def _read(join: str, select: str = "g.label AS status_label") -> str:
    return (
        DICT + "INSERT OVERWRITE TABLE dw.t_out "
        f"SELECT a.id, {select} FROM src.t_a a {join}"
    )


def _roots(document: dict, field: str = "status_label") -> set[str]:
    for chain in document["field_mapping_chains"]:
        if chain["target_field"].split(".")[-1] == field:
            return set(chain["root_source_fields"])
    raise AssertionError(f"no chain for {field}")


def _generated(document: dict, field: str = "status_label") -> set[str]:
    row = next(r for r in document["end_to_end_lineage"] if r["column"] == field)
    return {source["value"] for source in row.get("generated_sources") or []}


def _root_output(document: dict, field: str = "status_label") -> dict:
    return next(o for o in document["scopes"]["ROOT"]["outputs"] if o["name"] == field)


def _warnings(document: dict) -> list[dict]:
    return [
        warning for warning in document["diagnostics"]["warnings"]
        if warning["type"] == "constant_row_filter_matches_no_row"
    ]


def test_the_root_and_end_to_end_lineage_keep_only_the_matching_rows():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'"))
    assert _roots(document) == {"CONSTANT.'Zero'", "CONSTANT.'One'"}
    assert _generated(document) == {"'Zero'", "'One'"}
    output = _root_output(document)
    resolution = output["expression_resolution"]
    assert {s["value"] for s in resolution["generated_sources"]} == {"'Zero'", "'One'"}
    assert resolution["expanded_expression"] == "('Zero', 'One')"
    assert output["sources"][0]["row_filter"] == {
        "scope": "udtf:t", "rows": [1, 2], "conditions": ["g.kind = 'TypeA'"],
    }


def test_the_row_set_itself_keeps_every_row():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'"))
    label = next(o for o in document["scopes"]["udtf:t"]["outputs"] if o["name"] == "label")
    assert label["expression"] == "('Zero', 'One', 'Nil')"
    assert {s["column"] for s in label["sources"]} == {"'Zero'", "'One'", "'Nil'"}


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("'TypeA' = g.kind", {"'Zero'", "'One'"}),
        ("g.kind IN ('TypeB')", {"'Nil'"}),
        ("g.code IN ('0', '9')", {"'Zero'", "'Nil'"}),
        ("g.kind = 'TypeA' AND g.code = '1'", {"'One'"}),
        ("(g.kind = 'TypeA')", {"'Zero'", "'One'"}),
    ],
    ids=["literal_left", "in_list", "in_list_with_absent_value", "two_pins", "parenthesized"],
)
def test_literal_equality_and_in_filter(condition, expected):
    document = _document(_read(f"LEFT JOIN dict g ON a.status = g.id AND {condition}"))
    assert _generated(document) == expected


def test_one_remaining_row_expands_to_that_cell():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.id AND g.kind = 'TypeB'"))
    assert _root_output(document)["expression_resolution"]["expanded_expression"] == "'Nil'"


@pytest.mark.parametrize(
    "join",
    [
        "LEFT JOIN dict g ON a.status = g.code AND g.kind <> 'TypeB'",
        "LEFT JOIN dict g ON a.status = g.code AND (g.kind = 'TypeA' OR a.id = 'x')",
        "LEFT JOIN dict g ON a.status = g.code AND g.kind = a.kind",
        "LEFT JOIN dict g ON a.status = g.code AND g.kind = UPPER('typea')",
        "LEFT JOIN dict g ON a.status = g.code AND NOT g.kind IN ('TypeB')",
        "LEFT JOIN dict g ON a.status = g.code AND g.kind IN (SELECT kind FROM src.t_b)",
        # the cells are strings: Spark would cast, so a number decides nothing here
        "LEFT JOIN dict g ON a.status = g.code AND g.code = 1",
        # the dictionary is the preserved side of these joins
        "RIGHT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'",
        "FULL JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'",
    ],
    ids=[
        "not_equal", "or", "column_to_column", "function", "not_in", "in_subquery",
        "cross_type", "right_join", "full_join",
    ],
)
def test_conditions_that_cannot_be_decided_keep_every_row(join):
    document = _document(_read(join))
    assert _roots(document) == ALL_ROWS
    assert "row_filter" not in _root_output(document)["sources"][0]


def test_an_on_pin_on_the_preserved_left_side_does_not_filter_it():
    document = _document(
        DICT + "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, g.label AS status_label "
        "FROM dict g LEFT JOIN src.t_a a ON a.status = g.code AND g.kind = 'TypeA'"
    )
    assert _roots(document) == ALL_ROWS


def test_an_inner_join_pin_filters_the_from_side_too():
    document = _document(
        DICT + "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, g.label AS status_label "
        "FROM dict g JOIN src.t_a a ON a.status = g.code AND g.kind = 'TypeA'"
    )
    assert _roots(document) == {"CONSTANT.'Zero'", "CONSTANT.'One'"}


def test_a_where_pin_filters_the_rows():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.code WHERE g.kind = 'TypeB'"))
    assert _generated(document) == {"'Nil'"}


def test_a_condition_matching_no_row_keeps_every_row_and_warns():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeC'"))
    assert _roots(document) == ALL_ROWS
    assert "row_filter" not in _root_output(document)["sources"][0]
    [warning] = _warnings(document)
    assert warning["scope"] == "ROOT"
    assert "g.kind = 'TypeC'" in warning["msg"] and "udtf:t" in warning["msg"]


def test_two_reads_of_one_dictionary_each_keep_their_own_rows():
    document = _document(
        DICT + "INSERT OVERWRITE TABLE dw.t_out "
        "SELECT a.id, g1.label AS status_label, g2.label AS other_label FROM src.t_a a "
        "LEFT JOIN dict g1 ON a.status = g1.code AND g1.kind = 'TypeA' "
        "LEFT JOIN dict g2 ON a.status = g2.code AND g2.kind = 'TypeB'"
    )
    assert _generated(document, "status_label") == {"'Zero'", "'One'"}
    assert _generated(document, "other_label") == {"'Nil'"}


def test_an_expression_over_the_read_is_filtered_too():
    document = _document(_read(
        "LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'",
        "COALESCE(g.label, 'none') AS status_label",
    ))
    # the COALESCE default is not a source of the field today, filtered or not
    assert _generated(document) == {"'Zero'", "'One'"}
    assert _roots(document) == {"CONSTANT.'Zero'", "CONSTANT.'One'"}
    resolution = _root_output(document)["expression_resolution"]
    assert {s["value"] for s in resolution["generated_sources"]} == {"'Zero'", "'One'"}
    assert resolution["expanded_expression"] == "COALESCE(('Zero', 'One'), 'none')"


def test_a_filtered_read_in_a_subquery_stays_filtered_outside_it():
    document = _document(
        DICT + "INSERT OVERWRITE TABLE dw.t_out SELECT s.id, s.status_label FROM ("
        "SELECT a.id, g.label AS status_label FROM src.t_a a "
        "LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA') s"
    )
    assert _roots(document) == {"CONSTANT.'Zero'", "CONSTANT.'One'"}
    assert _generated(document) == {"'Zero'", "'One'"}


def test_a_values_joined_inline_is_filtered():
    document = _document(
        "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, g.label AS status_label FROM src.t_a a "
        "LEFT JOIN (SELECT * FROM VALUES ('TypeA', '0', 'Zero'), ('TypeB', '0', 'Nil') "
        "AS t(kind, code, label)) g ON a.status = g.code AND g.kind = 'TypeB'"
    )
    assert _generated(document) == {"'Nil'"}


def test_a_cell_that_is_not_a_literal_keeps_its_row():
    document = _document(
        "WITH dict AS (SELECT * FROM VALUES ('TypeA', 'Zero'), (UPPER('typeb'), 'Nil')"
        " AS t(kind, label)) "
        "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, g.label AS status_label FROM src.t_a a "
        "LEFT JOIN dict g ON a.status = g.label AND g.kind = 'TypeC'"
    )
    # 'TypeA' cannot match; UPPER('typeb') is not decided here, so its row stays
    assert _generated(document) == {"'Nil'"}


def test_the_profile_restates_only_the_matching_rows():
    document = _document(_read("LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'"))
    field = next(
        f for f in build_semantic_profile(document)["fields"]
        if f["column"].split(".")[-1] == "status_label"
    )
    assert "'Nil'" not in field["summary"]
    assert all(value in field["summary"] for value in ("'Zero'", "'One'"))
    assert field.get("value_domain") is None


def test_a_pin_on_a_physical_table_changes_nothing():
    plain = (
        "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, b.label AS status_label FROM src.t_a a "
        "LEFT JOIN src.t_b b ON a.status = b.code AND b.kind = 'TypeA'"
    )
    document = _document(plain)
    assert _roots(document) == {"src.t_b.label"}
    assert "row_filter" not in _root_output(document)["sources"][0]
    assert not _warnings(document)


def test_a_single_row_values_under_a_pin_is_unchanged():
    document = _document(
        "WITH dict AS (SELECT * FROM VALUES ('TypeA', '0', 'Zero') AS t(kind, code, label)) "
        "INSERT OVERWRITE TABLE dw.t_out SELECT a.id, g.label AS status_label FROM src.t_a a "
        "LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeB'"
    )
    assert _roots(document) == {"CONSTANT.'Zero'"}
    assert "row_filter" not in _root_output(document)["sources"][0]
    assert not _warnings(document)


def test_the_row_filter_validates_against_the_schema():
    import jsonschema

    from scope_lineage.contract.validation import validate_lineage_document

    document = _document(_read("LEFT JOIN dict g ON a.status = g.code AND g.kind = 'TypeA'"))
    validate_lineage_document(document)
    document["scopes"]["ROOT"]["outputs"][1]["sources"][0]["row_filter"]["rows"] = [0]
    with pytest.raises(jsonschema.ValidationError):
        validate_lineage_document(document)
