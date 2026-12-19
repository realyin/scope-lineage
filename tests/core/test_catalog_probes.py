"""``catalog probes``: what is generated from the catalog, what the SQL computes on rows,
what ``record`` refuses, and what build and validate make of the observations."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.probes import (
    COLUMNS,
    TableFacts,
    generate,
    identifier_columns,
    plan,
    resolve,
)
from scope_lineage.cli import main
from scope_lineage.cli_catalog_probes import observation_of, static_failures, table_facts
from scope_lineage.semantics.probes import Sensitive

from .probe_catalog import DATES, DAY, FACTS, built, files, representation, run, write_catalog

INT, TEXT = "INTEGER", "TEXT"


@pytest.fixture()
def document(tmp_path: Path) -> dict:
    return built(tmp_path / "catalog")


def _probes(document: dict, facts=FACTS, dates=DATES, **options):
    probes, skipped = generate(document, facts, dates, **options)
    return {(p.target.kind, p.target.about["table"], p.target.about.get("column")): p
            for p in probes}, skipped


def _reasons(skipped) -> dict:
    return {(s["kind"], s["about"]["table"], s["about"].get("column")): s["reason"]
            for s in skipped}


# ------------------------------------------------------------------ generation


def test_every_probe_passes_the_query_checks_and_outputs_no_identifier(document) -> None:
    probes, _ = _probes(document)
    assert {key[0] for key in probes} == {"code_values", "reference", "fanout", "grain"}
    identifiers = identifier_columns(document)
    for probe in probes.values():
        item = probe.item()
        assert static_failures(item, FACTS, DATES, Sensitive(), identifiers) == []
        assert item["columns"] == list(COLUMNS[item["kind"]])


def test_a_query_that_breaks_a_check_is_caught(document) -> None:
    probes, _ = _probes(document)
    item = probes[("code_values", "demo_dwd.t_a", "status")].item()
    item["sql"] = item["sql"].replace("status AS value", "a_no AS value").replace(
        "GROUP BY status", "GROUP BY a_no")
    failures = static_failures(item, FACTS, DATES, Sensitive(), identifier_columns(document))
    assert any(f.startswith("C5") for f in failures)


def test_reference_reads_the_identifiers_own_snapshot_tables_on_the_same_day(document) -> None:
    probes, skipped = _probes(document)
    probe = probes[("reference", "demo_dwd.t_b", "a_no")]
    assert probe.target.about["reference"] == [{"table": "demo_dwd.t_a", "column": "a_no", "by": []}]
    assert {(p["table"], p["want"]) for p in probe.partitions} == {
        ("demo_dwd.t_b", "${dt}"), ("demo_dwd.t_a", "${dt}")}
    reasons = _reasons(skipped)
    assert reasons[("reference", "demo_dwd.t_b", "x_no")] == "no_table_for_identified_concept"


def test_ids_depend_on_the_sql_inputs_only(tmp_path: Path, document) -> None:
    before, _ = _probes(document)

    def unrelated(found):  # a claim, not an input: the cardinality of the relation
        found["relations.json"]["relations"][2]["cardinality"]["to"] = "0..1"

    after, _ = _probes(built(tmp_path / "other", files(unrelated)))
    assert {k: p.target.id for k, p in before.items()} == {k: p.target.id for k, p in after.items()}


def test_an_identifier_unique_only_per_another_concept_is_not_compared_alone(tmp_path) -> None:
    def per(found):
        representation(found, "demo_dwd.t_b")["bindings"].append(
            {"column": "c_no", "to": "foreign_identifier", "ref": "id:c_no"})

    facts = dict(FACTS, **{"demo_dwd.t_b": TableFacts(
        {**FACTS["demo_dwd.t_b"].columns, "c_no": "string"}, frozenset({"dt"}))})
    probes, skipped = _probes(built(tmp_path, files(per)), facts)
    # a reference on it compares it with its parent's column on both sides (second version;
    # the first skipped it as identifier_scoped_per)
    about = probes[("reference", "demo_dwd.t_b", "c_no")].target.about
    assert about["per"] == ["a_no"] and about["reference"][0]["per"] == ["a_no"]
    # a grain on it takes its parent's column
    assert probes[("grain", "demo_dwd.t_c", None)].target.about["columns"] == ["a_no", "c_no"]


def test_reference_tables_must_be_snapshots(tmp_path) -> None:
    def incremental(found):
        representation(found, "demo_dwd.t_a")["time"] = "incremental"

    _, skipped = _probes(built(tmp_path, files(incremental)))
    assert _reasons(skipped)[("reference", "demo_dwd.t_b", "a_no")] == \
        "reference_tables_not_snapshot"


@pytest.mark.parametrize(("held", "reason"), [
    ("decimal(10,2)", "key_types_incomparable"),
    ("double", "key_types_incomparable"),
    ("timestamp", "key_types_incomparable"),
    (None, "column_type_unknown"),
    ("char(8)", "key_types_incomparable"),  # pads with spaces: would not meet a string
])
def test_keys_of_types_that_do_not_compare_are_skipped(document, held, reason) -> None:
    facts = dict(FACTS, **{"demo_dwd.t_b": TableFacts(
        {**FACTS["demo_dwd.t_b"].columns, "a_no": held}, frozenset({"dt"}))})
    _, skipped = _probes(document, facts)
    assert _reasons(skipped)[("reference", "demo_dwd.t_b", "a_no")] == reason


def test_same_typed_keys_are_not_cast_and_integer_meets_text_as_text(document) -> None:
    probes, _ = _probes(document)
    assert "CAST" not in probes[("reference", "demo_dwd.t_c", "a_no")].sql  # bigint, bigint
    mixed = probes[("reference", "demo_dwd.t_b", "a_no")].sql  # string holder, bigint reference
    assert "CAST(a_no AS STRING) AS k FROM demo_dwd.t_a" in mixed
    assert "SELECT a_no AS k, COUNT(*)" in mixed


def test_fanout_only_where_a_carried_relation_says_one_holder_per_key(tmp_path, document) -> None:
    probes, skipped = _probes(document)
    assert ("fanout", "demo_dwd.t_b", "a_no") in probes
    assert _reasons(skipped)[("fanout", "demo_dwd.t_c", "a_no")] == "no_one_holder_claim"

    def many(found):
        found["relations.json"]["relations"][0]["cardinality"]["from"] = "0..*"

    probes, skipped = _probes(built(tmp_path, files(many)))
    assert ("fanout", "demo_dwd.t_b", "a_no") not in probes
    assert _reasons(skipped)[("fanout", "demo_dwd.t_b", "a_no")] == "no_one_holder_claim"


def test_grain_skips_proven_and_unresolved(tmp_path) -> None:
    def change(found):
        representation(found, "demo_dwd.t_a")["grain"]["source"] = "proven"
        representation(found, "demo_dwd.t_b_his")["grain"]["extra"] = ["one row per change"]

    _, skipped = _probes(built(tmp_path, files(change)))
    reasons = _reasons(skipped)
    assert reasons[("grain", "demo_dwd.t_a", None)] == "grain_proven"
    assert reasons[("grain", "demo_dwd.t_b_his", None)] == "grain_extra_not_column"


def test_code_values_not_for_identifier_columns(tmp_path) -> None:
    def coded_key(found):
        representation(found, "demo_dwd.t_a")["bindings"][0]["code_sets"] = ["code:status"]

    probes, skipped = _probes(built(tmp_path, files(coded_key)))
    assert _reasons(skipped)[("code_values", "demo_dwd.t_a", "a_no")] == "identifier_column"
    assert ("code_values", "demo_dwd.t_a", "status") in probes


def test_partitions(document) -> None:
    facts = dict(FACTS)
    facts["demo_dwd.t_a"] = TableFacts(FACTS["demo_dwd.t_a"].columns, frozenset())
    facts["demo_dwd.t_c"] = TableFacts(FACTS["demo_dwd.t_c"].columns, frozenset({"src"}))
    facts.pop("demo_dwd.t_b")
    probes, skipped = _probes(document, facts)
    assert "WHERE" not in probes[("code_values", "demo_dwd.t_a", "status")].sql
    reasons = _reasons(skipped)
    assert reasons[("grain", "demo_dwd.t_c", None)] == "no_date_partition"
    assert reasons[("grain", "demo_dwd.t_b", None)] == "partitions_unknown"
    his = probes[("grain", "demo_dwd.t_b_his", None)]
    assert his.reads_all == [{"table": "demo_dwd.t_b_his", "column": "src"}]


def test_per_column_placeholders(document) -> None:
    probes, _ = _probes(document, dates={"dt": "bizdate"})
    assert "dt = '${bizdate}'" in probes[("grain", "demo_dwd.t_a", None)].sql


# ------------------------------------------------------------------ what the SQL computes


def _ref_tables(held_rows, ref_rows, held_type=TEXT):
    return {
        "demo_dwd.t_b": ({"b_no": TEXT, "a_no": held_type, "x_no": TEXT, "amt": TEXT, "dt": TEXT},
                         held_rows),
        "demo_dwd.t_a": ({"a_no": INT, "status": TEXT, "kind_name": TEXT, "dict_cd": TEXT,
                          "dt": TEXT}, ref_rows),
    }


def _b(b_no, a_no, dt=DAY):
    return (b_no, a_no, None, None, dt)


def _a(a_no, dt=DAY):
    return (a_no, "K1", None, None, dt)


def test_reference_counts(document) -> None:
    sql = _probes(document)[0][("reference", "demo_dwd.t_b", "a_no")].sql
    held = [_b("b1", "1"), _b("b2", "1"), _b("b3", "2"), _b("b4", "9"), _b("b5", None),
            _b("b6", "3", dt="20240130")]
    # the reference repeats key 1 (it must not multiply rows) and holds 3 only another day
    refs = [_a(1), _a(1), _a(2), _a(7), _a(3, dt="20240130")]
    row = run(sql, _ref_tables(held, refs))[0]
    assert row == {"rows": 5, "non_null": 4, "keys": 3, "matched_keys": 2, "matched_rows": 3,
                   "ref_keys": 3}


def test_reference_on_an_empty_reference_says_so(document) -> None:
    sql = _probes(document)[0][("reference", "demo_dwd.t_b", "a_no")].sql
    row = run(sql, _ref_tables([_b("b1", "1")], [_a(1, dt="20240130")]))[0]
    assert row["ref_keys"] == 0 and row["matched_keys"] == 0 and row["keys"] == 1


def test_reference_compares_within_the_scope_columns(tmp_path) -> None:
    def by_src(found):
        found["identifiers.json"]["identifiers"][0]["scope"] = {"by": [{"column": "src"}]}
        for table in ("demo_dwd.t_a", "demo_dwd.t_b"):
            representation(found, table)["bindings"].append({"column": "src", "to": "technical"})

    facts = dict(FACTS)
    for table in ("demo_dwd.t_a", "demo_dwd.t_b"):
        facts[table] = TableFacts({**FACTS[table].columns, "src": "string"}, frozenset({"dt"}))
    probe = _probes(built(tmp_path, files(by_src)), facts)[0][("reference", "demo_dwd.t_b", "a_no")]
    tables = {
        "demo_dwd.t_b": ({"b_no": TEXT, "a_no": TEXT, "x_no": TEXT, "amt": TEXT, "dt": TEXT,
                          "src": TEXT},
                         [("b1", "1", None, None, DAY, "s1"), ("b2", "1", None, None, DAY, "s2")]),
        "demo_dwd.t_a": ({"a_no": INT, "status": TEXT, "kind_name": TEXT, "dict_cd": TEXT,
                          "dt": TEXT, "src": TEXT}, [(1, "K1", None, None, DAY, "s1")]),
    }
    row = run(probe.sql, tables)[0]
    assert (row["keys"], row["matched_keys"], row["ref_keys"]) == (2, 1, 1)


def test_fanout_counts_instances_not_rows(document) -> None:
    sql = _probes(document)[0][("fanout", "demo_dwd.t_b", "a_no")].sql
    columns = {"b_no": TEXT, "a_no": TEXT, "x_no": TEXT, "amt": TEXT, "dt": TEXT}
    # b1 has three rows for key 1; key 2 is held by b2 and b3; another day is not read
    rows = [("b1", "1", "x", "1", DAY), ("b1", "1", "y", "2", DAY), ("b1", "1", None, "3", DAY),
            ("b2", "2", None, None, DAY), ("b3", "2", None, None, DAY),
            (None, "4", None, None, DAY), ("b4", None, None, None, DAY),
            ("b5", "1", None, None, "20240130")]
    row = run(sql, {"demo_dwd.t_b": (columns, rows)})[0]
    assert row == {"keys": 2, "shared_keys": 1}


def test_fanout_skips_tables_that_keep_history(tmp_path, document) -> None:
    _, skipped = _probes(document)
    # a state history: one key passing from one instance to the next is no contradiction
    assert _reasons(skipped)[("fanout", "demo_dwd.t_b_his", "a_no")] == "holder_table_keeps_history"

    def zipper(found):
        representation(found, "demo_dwd.t_b")["time"] = "zipper"

    probes, skipped = _probes(built(tmp_path, files(zipper)))
    assert ("fanout", "demo_dwd.t_b", "a_no") not in probes
    assert _reasons(skipped)[("fanout", "demo_dwd.t_b", "a_no")] == "holder_table_keeps_history"


def test_grain_counts_null_keys_apart_and_partitions_read_whole(document) -> None:
    sql = _probes(document)[0][("grain", "demo_dwd.t_b_his", None)].sql
    columns = {"b_no": TEXT, "a_no": TEXT, "seq": INT, "dt": TEXT, "src": TEXT}
    rows = [("b1", "1", 1, DAY, "s"), ("b1", "1", 1, DAY, "t"),  # repeats across src only
            ("b2", "1", 1, DAY, "s"), ("b2", "1", 1, DAY, "s"),  # repeats inside src s
            ("b3", "1", 1, DAY, "s"), (None, "1", 1, DAY, "s"), (None, "1", 1, DAY, "s"),
            ("b9", "1", 1, "20240130", "s")]
    row = run(sql, {"demo_dwd.t_b_his": (columns, rows)})[0]
    assert row == {"rows": 7, "null_key_rows": 2, "keys": 3, "duplicate_keys": 2,
                   "partition_duplicate_keys": 1}


def test_code_values_lists_values_and_null(document) -> None:
    sql = _probes(document)[0][("code_values", "demo_dwd.t_a", "status")].sql
    columns = {"a_no": INT, "status": TEXT, "kind_name": TEXT, "dict_cd": TEXT, "dt": TEXT}
    rows = [(1, "K1", None, None, DAY), (2, "K1", None, None, DAY), (3, "K9", None, None, DAY),
            (4, None, None, None, DAY), (5, "K8", None, None, "20240130")]
    found = {r["value"]: r["cnt"] for r in run(sql, {"demo_dwd.t_a": (columns, rows)})}
    assert found == {"K1": 2, "K9": 1, None: 1}


# ------------------------------------------------------------------ record, build, validate


def _generate(tmp_path: Path, catalog: Path) -> tuple[Path, dict]:
    out = tmp_path / "build"
    assert main(["catalog", "build", str(catalog), "--out", str(out)]) == 0
    packets = tmp_path / "packets"
    for table, found in FACTS.items():
        (packets / table).mkdir(parents=True)
        packet = {"target": {"table": table, "columns": [
            {"name": c, "type": t, "partition": c in found.partitions}
            for c, t in found.columns.items()]}}
        (packets / table / "packet.json").write_text(json.dumps(packet), encoding="utf-8")
    probes = tmp_path / "probes.json"
    assert main(["catalog", "probes", "generate", str(out / "ontology.json"), "--packets",
                 str(packets), "--date-partition", "dt", "--out", str(probes)]) == 0
    return probes, json.loads(probes.read_text(encoding="utf-8"))


def _item(probes: dict, kind: str, table: str, column: str | None = None) -> dict:
    return next(i for i in probes["items"] if i["kind"] == kind
                and i["about"]["table"] == table and i["about"].get("column") == column)


def _result(tmp_path: Path, item: dict, rows, *, day=DAY, sql=None, name="r.json",
            on="2024-02-01", columns=None) -> Path:
    executed = sql or item["sql"].replace("${dt}", day)
    path = tmp_path / name
    path.write_text(json.dumps({
        "sql_id": item["id"], "status": "ok", "run_on": on, "bizdate": day,
        "sql_executed": executed, "columns": columns or item["columns"], "rows": rows,
        "note": None}), encoding="utf-8")
    return path


def _record(catalog: Path, probes: Path, *results: Path) -> int:
    return main(["catalog", "probes", "record", str(catalog), "--probes", str(probes),
                 "--by", "tester", *map(str, results)])


def _warnings(catalog: Path) -> list:
    return [w for w in validate_catalog(load_catalog(catalog)).warnings
            if w.rule.startswith("observ")]


def test_known_answer_an_unlisted_code_is_reported_and_listed_ones_and_null_are_not(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "code_values", "demo_dwd.t_a", "status")
    rows = [["K1", 10], ["K2", 9], ["K3", 8], ["K4", 1], ["K9", 7], [None, 3]]
    assert _record(catalog, probes_path, _result(tmp_path, item, rows)) == 0
    warnings = _warnings(catalog)
    assert [w.rule for w in warnings] == ["observed_code_unlisted"]
    assert "'K9' (7 row(s))" in warnings[0].message
    for listed in ("'K1'", "'K2'", "'K3'", "'K4'", "None", "NULL"):
        assert listed not in warnings[0].message


def test_codes_held_as_meanings_or_looked_up_are_not_judged(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    results = [
        _result(tmp_path, _item(probes, "code_values", "demo_dwd.t_a", "kind_name"),
                [["one", 3], ["two", 1]], name="a.json"),
        _result(tmp_path, _item(probes, "code_values", "demo_dwd.t_a", "dict_cd"),
                [["Z", 3]], name="b.json"),
    ]
    assert _record(catalog, probes_path, *results) == 0
    assert _warnings(catalog) == []


def test_fixing_the_catalog_keeps_the_observation_current(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "code_values", "demo_dwd.t_a", "status")
    assert _record(catalog, probes_path, _result(tmp_path, item, [["K9", 2]])) == 0
    found = json.loads((catalog / "code_sets.json").read_text(encoding="utf-8"))
    found["code_sets"][0]["values"].append({"value": "K9", "meaning": "k9"})
    (catalog / "code_sets.json").write_text(json.dumps(found), encoding="utf-8")
    assert _warnings(catalog) == []
    document = build_ontology(load_catalog(catalog))
    assert [o["state"] for o in document["observations"]] == ["current"]


def test_no_match_only_when_both_sides_have_keys(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    none = _result(tmp_path, item, [[10, 10, 8, 0, 0, 5]], name="a.json", on="2024-02-01")
    assert _record(catalog, probes_path, none) == 0
    assert [w.rule for w in _warnings(catalog)] == ["observed_no_match"]
    partial = _result(tmp_path, item, [[10, 10, 8, 1, 1, 5]], name="b.json", on="2024-02-02")
    assert _record(catalog, probes_path, partial) == 0
    assert _warnings(catalog) == []  # the latest run matches one key: no threshold


def test_cardinality_contradicted_names_the_relation(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "fanout", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[5, 2]])) == 0
    warnings = _warnings(catalog)
    assert [(w.rule, w.at) for w in warnings] == [("observed_cardinality_contradicted", "rel:b_of_a")]
    item = _item(probes, "fanout", "demo_dwd.t_b", "a_no")
    shared_none = _result(tmp_path, item, [[5, 0]], name="b.json", on="2024-02-02")
    assert _record(catalog, probes_path, shared_none) == 0
    assert _warnings(catalog) == []


def test_grain_repeats_only_across_partitions_read_whole_are_a_rule_of_their_own(tmp_path):
    """The catalog's grain leaves partition columns out: a key repeating across the src
    partitions only is no duplicate of the grain, and says what it may mean."""
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "grain", "demo_dwd.t_b_his")
    assert item["reads_all"] == [{"table": "demo_dwd.t_b_his", "column": "src"}]
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 9, 1, 0]])) == 0
    warnings = _warnings(catalog)
    assert [w.rule for w in warnings] == ["observed_grain_repeats_across_partitions"]
    message = warnings[0].message
    assert "1 of 9 key(s) of (b_no, seq) repeat across the partitions of src" in message
    assert "never inside one" in message and "scope.by" in message


def test_grain_duplicates_are_the_repeats_inside_one_partition(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "grain", "demo_dwd.t_b_his")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 7, 3, 1]])) == 0
    warnings = _warnings(catalog)
    assert [w.rule for w in warnings] == ["observed_grain_duplicates"]
    assert "1 of 7 key(s) of (b_no, seq) are on more than one row of one partition" in \
        warnings[0].message
    assert "2 more repeat only across partitions read whole" in warnings[0].message


def test_a_grain_read_with_no_partition_column_whole_repeats_inside_the_partition(tmp_path, capsys):
    """t_a reads no partition column whole: a repeat can only be inside the day read."""
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "grain", "demo_dwd.t_a")
    assert item["reads_all"] == []
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 9, 1, 0]])) == 1
    assert "no partition column is read whole" in capsys.readouterr().err
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 9, 1, 1]])) == 0
    assert [w.rule for w in _warnings(catalog)] == ["observed_grain_duplicates"]


def test_a_changed_input_makes_the_observation_stale(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 10, 8, 0, 0, 5]])) == 0
    path = catalog / "mapping" / "d.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["representations"][0]["grain"]["identifiers"] = []  # t_a no longer in grain: tier moves
    found["representations"][0]["kind"] = "extension"
    found["representations"].append({
        "table": "demo_dwd.t_a2", "concept": "concept:c_a", "kind": "core",
        "grain": {"identifiers": ["id:a_no"], "source": "inferred"}, "time": "snapshot",
        "table_status": "active", "bindings": [{"column": "a_no", "to": "identifier",
                                                "ref": "id:a_no"}]})
    path.write_text(json.dumps(found), encoding="utf-8")
    assert [w.rule for w in _warnings(catalog)] == ["observation_stale"]
    document = build_ontology(load_catalog(catalog))
    assert document["observations"][0]["state"] == "stale"


@pytest.mark.parametrize(("change", "why"), [
    (dict(sql="SELECT 1"), "not the probe's SQL"),
    (dict(rows=[[10, 10, 11, 0, 0, 5]]), "keys does not fit"),
    (dict(rows=[[10, 10, 8, 9, 9, 5]]), "matched_keys"),
    (dict(rows=[[10, 10, 8, 0, 0, 0]]), "ref_keys is 0"),
    (dict(rows=[[None, 10, 8, 0, 0, 5]]), "is null"),
    (dict(rows=[[0, 0, 0, 0, 0, 5]]), "rows must be at least 1"),
    (dict(columns=["a", "b", "c", "d", "e", "f"]), "columns"),
])
def test_record_refuses(tmp_path, capsys, change, why):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    options = {"rows": [[10, 10, 8, 1, 1, 5]], **change}
    rows = options.pop("rows")
    assert _record(catalog, probes_path, _result(tmp_path, item, rows, **options)) == 1
    assert why in capsys.readouterr().err
    assert not (catalog / "observations.json").exists()


def test_record_refuses_contact_shapes(tmp_path, capsys):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "code_values", "demo_dwd.t_a", "status")
    phone = _result(tmp_path, item, [["13800138000x", 1]], name="a.json")
    assert _record(catalog, probes_path, phone) == 1
    assert "contact shape" in capsys.readouterr().err


def test_each_date_column_has_its_placeholder_and_all_read_one_day(document):
    facts = dict(FACTS, **{"demo_dwd.t_a": TableFacts(
        {**FACTS["demo_dwd.t_a"].columns, "pt_dt": "string"}, frozenset({"pt_dt"}))})
    probes, _ = _probes(document, facts, dates={"dt": "dt", "pt_dt": "pt_dt"})
    item = probes[("reference", "demo_dwd.t_b", "a_no")].item()
    assert "pt_dt = '${pt_dt}'" in item["sql"] and "dt = '${dt}'" in item["sql"]

    def result(pt_dt):
        executed = item["sql"].replace("${pt_dt}", pt_dt).replace("${dt}", DAY)
        return {"sql_id": item["id"], "status": "ok", "run_on": "2024-02-01", "bizdate": DAY,
                "sql_executed": executed, "columns": item["columns"],
                "rows": [[10, 10, 8, 1, 1, 5]], "note": None}

    same = observation_of({item["id"]: item}, result("2024-01-31"), "t", "tester")
    assert {p["value"] for p in same["partitions"]} == {DAY, "2024-01-31"}
    other = observation_of({item["id"]: item}, result("2024-01-30"), "t", "tester")
    assert "every table is read the same day" in other


def test_record_once_per_probe_partition_and_day(tmp_path, capsys):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "fanout", "demo_dwd.t_b", "a_no")
    first = _result(tmp_path, item, [[5, 0]], name="a.json")
    assert _record(catalog, probes_path, first) == 0
    text = (catalog / "observations.json").read_text(encoding="utf-8")
    assert _record(catalog, probes_path, first) == 0  # the same again: kept once
    assert (catalog / "observations.json").read_text(encoding="utf-8") == text
    other = _result(tmp_path, item, [[5, 1]], name="b.json")
    assert _record(catalog, probes_path, other) == 1  # another result, same run: refused
    assert "already recorded with another result" in capsys.readouterr().err
    stored = json.loads(text)["observations"][0]
    assert stored["sql"] == item["sql"].replace("${dt}", DAY)
    assert stored["partitions"] == [{"table": "demo_dwd.t_b", "column": "dt", "value": DAY}]


# ------------------------------------------------------------------ nothing else changes


def _outputs(tmp_path: Path, catalog: Path) -> tuple[bytes, str]:
    out = tmp_path / "out"
    assert main(["catalog", "build", str(catalog), "--out", str(out)]) == 0
    report = validate_catalog(load_catalog(catalog)).to_dict()
    return (out / "ontology.json").read_bytes(), json.dumps(report, sort_keys=True)


def test_no_file_and_an_empty_file_build_and_validate_byte_identical(tmp_path):
    demo = Path(__file__).resolve().parents[2] / "examples" / "catalog-demo"
    import shutil

    catalog = tmp_path / "catalog"
    shutil.copytree(demo, catalog)
    without = _outputs(tmp_path / "a", catalog)
    (catalog / "observations.json").write_text('{"observations": []}\n', encoding="utf-8")
    assert _outputs(tmp_path / "b", catalog) == without
    document = json.loads(without[0])
    assert "observations" not in document
    assert set(document["counts"]) == {
        "domains", "identifiers", "code_sets", "concepts", "relations", "constraints",
        "metrics", "terms", "representations", "attributes", "derived_relations", "bindings"}


def test_all_stale_differs_only_by_the_observations_and_their_warnings(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    before_build, before_report = _outputs(tmp_path / "a", catalog)
    item = _item(probes, "code_values", "demo_dwd.t_a", "status")
    assert _record(catalog, probes_path, _result(tmp_path, item, [["K1", 1]])) == 0
    path = catalog / "mapping" / "d.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["representations"][0]["bindings"] = [
        b for b in found["representations"][0]["bindings"] if b["column"] != "status"]
    path.write_text(json.dumps(found), encoding="utf-8")
    base = tmp_path / "base"
    write_catalog(base)
    (base / "mapping" / "d.json").write_text(json.dumps(found), encoding="utf-8")
    without_build, without_report = _outputs(tmp_path / "c", base)
    with_build, with_report = _outputs(tmp_path / "d", catalog)
    stale = json.loads(with_build)
    assert [o["state"] for o in stale.pop("observations")] == ["stale"]
    assert stale == json.loads(without_build)
    report, plain = json.loads(with_report), json.loads(without_report)
    extra = [w for w in report["warnings"] if w not in plain["warnings"]]
    assert [w["rule"] for w in extra] == ["observation_stale"]
    report["warnings"] = [w for w in report["warnings"] if w not in extra]
    assert report == plain
    assert before_build != without_build  # the binding really went


def test_plan_and_resolve_agree(document) -> None:
    targets, _ = plan(document)
    for target in targets:
        assert resolve(document, target.kind, target.about) == target.about


def test_no_match_is_not_read_from_an_empty_reference_written_by_hand(tmp_path):
    """record refuses ref_keys 0; a file written another way still proves nothing by it."""
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 10, 8, 0, 0, 5]])) == 0
    path = catalog / "observations.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["observations"][0]["result"]["ref_keys"] = 0
    path.write_text(json.dumps(found), encoding="utf-8")
    assert _warnings(catalog) == []


# ------------------------------------------------------------------ review round 2


def _packet(root: Path, table: str, columns: list[dict], source: str | None, inputs=()) -> None:
    (root / table).mkdir(parents=True)
    target = {"table": table, "columns": columns,
              **({"metadata_source": source} if source else {})}
    (root / table / "packet.json").write_text(
        json.dumps({"target": target, "inputs": list(inputs)}), encoding="utf-8")


def test_partitions_are_known_only_where_metadata_says_them(tmp_path, document) -> None:
    """Not knowing is not "not partitioned": a target read from lineage with no partition
    column, an input marked partitioned with no column named and a table only the catalog
    knows (its partition bindings need not be all) are unknown, and skipped."""
    packets = tmp_path / "packets"
    plain = [{"name": "a_no", "type": "bigint"}, {"name": "status", "type": "string"},
             {"name": "kind_name", "type": "string"}, {"name": "dict_cd", "type": "string"},
             {"name": "dt", "type": "string"}]
    _packet(packets, "demo_dwd.t_a", plain, "lineage", inputs=[
        {"table": "demo_dwd.t_b", "partitioned": True, "partition_columns": [],
         "columns": [{"name": "b_no", "type": "string"}]},
        {"table": "demo_dwd.t_q", "partitioned": False, "partition_columns": [],
         "columns": [{"name": "q", "type": "string"}]},
        {"table": "demo_dwd.t_r", "partitioned": None, "partition_columns": ["dt"],
         "columns": [{"name": "dt", "type": "string"}]},
    ])
    _packet(packets, "demo_dwd.t_c", [{"name": "c_no", "type": "string"},
                                      {"name": "dt", "type": "string"}], "schema")
    _packet(packets, "demo_dwd.t_d", [{"name": "d", "type": "string"},
                                      {"name": "dt", "type": "string", "partition": True}],
            "fields")
    found = json.loads(json.dumps(document))
    representation({"mapping/d.json": {"representations": found["representations"]}},
                   "demo_dwd.t_b_his")["bindings"][-1]["time_role"] = "partition"
    facts, sources = table_facts(packets, found)
    assert facts["demo_dwd.t_a"].partitions is None  # lineage, no partition column
    assert facts["demo_dwd.t_c"].partitions == frozenset()  # the schema says none
    assert facts["demo_dwd.t_d"].partitions == frozenset({"dt"})  # its INSERT names it
    assert facts["demo_dwd.t_b"].partitions is None and sources["demo_dwd.t_b"] == "input"
    assert facts["demo_dwd.t_q"].partitions == frozenset()
    assert facts["demo_dwd.t_r"].partitions == frozenset({"dt"})
    # only the catalog: a dt binding with time_role partition does not say src is none
    assert sources["demo_dwd.t_b_his"] == "catalog"
    assert facts["demo_dwd.t_b_his"].partitions is None
    _, skipped = generate(found, facts, DATES)
    reasons = _reasons(skipped)
    assert reasons[("grain", "demo_dwd.t_a", None)] == "partitions_unknown"
    assert reasons[("grain", "demo_dwd.t_b_his", None)] == "partitions_unknown"


def _make_grain_stale(catalog: Path) -> None:
    """t_a's grain gains a column: its grain probe reads other columns now."""
    path = catalog / "mapping" / "d.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["representations"][0]["grain"]["extra"] = ["status"]
    path.write_text(json.dumps(found), encoding="utf-8")


def test_a_stale_observation_is_superseded_by_a_current_one_of_the_same_check(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path / "one", catalog)
    item = _item(probes, "grain", "demo_dwd.t_a")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 10, 0, 0]])) == 0
    _make_grain_stale(catalog)
    assert [w.rule for w in _warnings(catalog)] == ["observation_stale"]
    # as the warning says: generate again, run the new probe, record it
    probes_path, probes = _generate(tmp_path / "two", catalog)
    item = _item(probes, "grain", "demo_dwd.t_a")
    assert item["about"]["columns"] == ["a_no", "status"]
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 0, 10, 0, 0]],
                                                 name="b.json")) == 0
    assert _warnings(catalog) == []
    states = [o["state"] for o in build_ontology(load_catalog(catalog))["observations"]]
    assert sorted(states) == ["current", "stale"]  # the old one is kept, not read


def test_drop_stale_removes_the_stale_observations_only(tmp_path, capsys):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    grain = _result(tmp_path, _item(probes, "grain", "demo_dwd.t_a"), [[10, 0, 10, 0, 0]],
                    name="a.json")
    codes = _result(tmp_path, _item(probes, "code_values", "demo_dwd.t_a", "status"),
                    [["K1", 1]], name="b.json")
    assert _record(catalog, probes_path, grain, codes) == 0
    _make_grain_stale(catalog)
    capsys.readouterr()
    drop = ["catalog", "probes", "drop-stale", str(catalog)]
    assert main(drop) == 0
    out = capsys.readouterr().out
    assert "dropped grn_" in out and "1 stale observation(s) dropped, 1 kept" in out
    kept = json.loads((catalog / "observations.json").read_text(encoding="utf-8"))
    assert [o["kind"] for o in kept["observations"]] == ["code_values"]
    assert "state" not in kept["observations"][0]
    assert _warnings(catalog) == []
    text = (catalog / "observations.json").read_text(encoding="utf-8")
    assert main(drop) == 0  # nothing stale: the file is not rewritten
    assert (catalog / "observations.json").read_text(encoding="utf-8") == text


def test_a_contradicted_cardinality_names_the_other_relations_the_column_may_carry(tmp_path):
    """t_b.a_no names no relation; when a second relation between the two concepts fits it,
    which one the column carries is not written, and the warning says so."""
    def second(found):
        found["relations.json"]["relations"].append(
            {"id": "rel:b_joins_a", "kind": "association", "from": "concept:c_b",
             "to": "concept:c_a", "name": "joins",
             "cardinality": {"from": "0..*", "to": "0..*"}})

    catalog = write_catalog(tmp_path / "catalog", files(second))
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "fanout", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[5, 2]])) == 0
    warnings = _warnings(catalog)
    assert [(w.rule, w.at) for w in warnings] == [("observed_cardinality_contradicted",
                                                   "rel:b_of_a")]
    assert "may carry rel:b_joins_a (concept:c_b: 0..*) instead" in warnings[0].message


def test_one_relation_named_or_fitting_says_nothing_more(tmp_path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "fanout", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[5, 2]])) == 0
    assert "may carry" not in _warnings(catalog)[0].message


def test_the_latest_observation_is_the_latest_day_whatever_its_format(tmp_path):
    """20240101 sorts after 2024-01-31 as text; as a day it is earlier."""
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    early = _result(tmp_path, item, [[10, 10, 8, 0, 0, 5]], day="20240101", name="a.json")
    late = _result(tmp_path, item, [[10, 10, 8, 1, 1, 5]], day="2024-01-31", name="b.json")
    assert _record(catalog, probes_path, early, late) == 0
    assert _warnings(catalog) == []  # the latest day matched a key


def test_a_scope_by_written_for_other_tables_only_is_skipped(tmp_path) -> None:
    def by_elsewhere(found):
        found["identifiers.json"]["identifiers"][0]["scope"] = {
            "by": [{"table": "demo_dwd.t_a", "column": "src"}]}

    _, skipped = _probes(built(tmp_path, files(by_elsewhere)))
    reasons = _reasons(skipped)
    assert reasons[("reference", "demo_dwd.t_b", "a_no")] == "scope_columns_missing"
    assert reasons[("fanout", "demo_dwd.t_b", "a_no")] == "scope_columns_missing"


def test_date_placeholders_must_hold_a_day(document):
    item = _probes(document)[0][("reference", "demo_dwd.t_b", "a_no")].item()
    result = {"sql_id": item["id"], "status": "ok", "run_on": "2024-02-01", "bizdate": DAY,
              "sql_executed": item["sql"].replace("${dt}", "abc"), "columns": item["columns"],
              "rows": [[10, 10, 8, 1, 1, 5]], "note": None}
    assert "holds no digit" in observation_of({item["id"]: item}, result, "t", "tester")


def test_the_note_and_the_runner_are_kept_only_without_a_contact_shape(tmp_path, capsys):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    path = _result(tmp_path, _item(probes, "fanout", "demo_dwd.t_b", "a_no"), [[5, 0]])
    found = json.loads(path.read_text(encoding="utf-8"))
    found["note"] = "ask me at someone@example.com"
    path.write_text(json.dumps(found), encoding="utf-8")
    assert _record(catalog, probes_path, path) == 1
    assert "the note has a contact shape" in capsys.readouterr().err
    found["note"] = "ran after the load"
    path.write_text(json.dumps(found), encoding="utf-8")
    assert main(["catalog", "probes", "record", str(catalog), "--probes", str(probes_path),
                 "--by", "someone@example.com", str(path)]) == 2
    assert "--by has a contact shape" in capsys.readouterr().err
    assert not (catalog / "observations.json").exists()


def test_the_two_observation_schemas_agree() -> None:
    """ontology-v3 repeats the observations.json entry, plus its state."""
    from scope_lineage.catalog.structure import packaged_schema

    own = packaged_schema("catalog-observations")["definitions"]
    built_ = packaged_schema("ontology-v3")["definitions"]
    entry = json.loads(json.dumps(built_["observation"]).replace(
        "#/definitions/observation_counts", "#/definitions/counts"))
    entry["required"].remove("state")
    del entry["properties"]["state"], entry["properties"]["stale_because"]
    assert entry == own["observation"]
    assert built_["observation_counts"] == own["counts"]
