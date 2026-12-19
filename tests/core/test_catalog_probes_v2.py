"""``catalog probes``, second version: ``overlap``, ``lookup`` and ``agreement``, identifiers
``scope.per`` another in ``reference`` and ``fanout``, and the targets listed skipped only
(``unique`` constraints, attributes sharing a name). Every SQL shape is run on rows; every
warning is shown firing on contradicting rows and silent on consistent ones."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.probes import COLUMNS, TableFacts, generate, identifier_columns, plan, \
    resolve
from scope_lineage.cli import main
from scope_lineage.cli_catalog_probes import static_failures
from scope_lineage.semantics.probes import Sensitive

from .probe_catalog import DATES, DAY, V2_FACTS, built, files, representation, run, v2_change, \
    write_catalog
from .probe_catalog import _attribute as _attribute_of

INT, TEXT, NUM = "INTEGER", "TEXT", "NUMERIC"
EARLIER, LATER = "20240130", "20240201"


def _v2(change=None) -> dict:
    def both(found):
        v2_change(found)
        if change is not None:
            change(found)

    return files(both)


@pytest.fixture()
def document(tmp_path: Path) -> dict:
    return built(tmp_path / "catalog", _v2())


def _probes(document: dict, facts=V2_FACTS, dates=DATES, **options):
    probes, skipped = generate(document, facts, dates, **options)
    return {(p.target.kind, p.target.about["table"], p.target.about.get("column")): p
            for p in probes}, skipped


def _reasons(skipped) -> dict:
    return {(s["kind"], s["about"].get("table"), s["about"].get("column")): s["reason"]
            for s in skipped}


# ------------------------------------------------------------------ generation


def test_every_new_probe_passes_the_query_checks(document) -> None:
    probes, _ = _probes(document)
    kinds = {key[0] for key in probes}
    assert {"overlap", "lookup", "agreement"} <= kinds
    identifiers = identifier_columns(document)
    for probe in probes.values():
        item = probe.item()
        assert static_failures(item, V2_FACTS, DATES, Sensitive(), identifiers) == []
        assert item["columns"] == list(COLUMNS[item["kind"]])


def test_plan_and_resolve_agree(document) -> None:
    targets, _ = plan(document)
    assert {t.kind for t in targets} >= {"overlap", "lookup", "agreement"}
    for target in targets:
        assert resolve(document, target.kind, target.about) == target.about


def test_overlap_only_for_a_column_spelled_otherwise_than_the_reference_tables(document) -> None:
    probes, _ = _probes(document)
    about = probes[("overlap", "demo_dwd.t_a3", "a_key")].target.about
    assert about["reference"] == [{"table": "demo_dwd.t_a", "column": "a_no", "by": []}]
    # t_a spells it as its reference tables do (it is one): nothing to compare
    assert ("overlap", "demo_dwd.t_a", "a_no") not in probes


def test_two_reference_tables_spelling_it_two_ways_are_each_compared_with_the_other(tmp_path):
    def core(found):
        representation(found, "demo_dwd.t_a3")["kind"] = "core"

    probes, _ = _probes(built(tmp_path, _v2(core)))
    assert probes[("overlap", "demo_dwd.t_a3", "a_key")].target.about["reference"][0]["table"] == \
        "demo_dwd.t_a"
    assert probes[("overlap", "demo_dwd.t_a", "a_no")].target.about["reference"][0]["table"] == \
        "demo_dwd.t_a3"


def test_reference_on_an_identifier_unique_per_another_reads_both_parents(document) -> None:
    probe = _probes(document)[0][("reference", "demo_dwd.t_b", "c_no")]
    assert probe.target.about["per"] == ["a_no"]
    assert probe.target.about["reference"] == [
        {"table": "demo_dwd.t_c", "column": "c_no", "by": [], "per": ["a_no"]}]
    # t_c.a_no is bigint, t_b.a_no string: the parent compares as text
    assert "CAST(a_no AS STRING) AS p1" in probe.sql


@pytest.mark.parametrize(("change", "reason"), [
    # t_c names its c_a by nothing: no parent column there
    (lambda f: representation(f, "demo_dwd.t_c")["bindings"].pop(1), "parent_column_unresolved"),
    # t_c names it by another identifier of c_a than t_b does
    (lambda f: (f["identifiers.json"]["identifiers"].append(
        {"id": "id:a_alt", "name": "a2", "identifies": "concept:c_a", "scope": "global"}),
        f["concepts/d.json"]["concepts"][0]["identifiers"].append("id:a_alt"),
        representation(f, "demo_dwd.t_c")["bindings"][1].update(ref="id:a_alt")),
     "parent_identifiers_differ"),
])
def test_a_parent_not_read_alike_on_both_sides_is_skipped(tmp_path, change, reason) -> None:
    _, skipped = _probes(built(tmp_path, _v2(change)))
    assert _reasons(skipped)[("reference", "demo_dwd.t_b", "c_no")] == reason


def test_lookup_reads_the_dictionary_through_the_day_with_its_filter(document) -> None:
    probe = _probes(document)[0][("lookup", "demo_dwd.t_a", "dict_cd")]
    assert probe.target.about["lookup"] == [
        {"table": "demo_dwd.t_dict", "column": "cd", "filter": {"grp": "G1"}}]
    assert "FROM demo_dwd.t_dict WHERE dt <= '${dt}' AND cd IS NOT NULL AND grp = 'G1'" in probe.sql
    assert "FROM demo_dwd.t_a WHERE dt = '${dt}'" in probe.sql
    assert {"table": "demo_dwd.t_dict", "column": "dt", "want": "${dt}", "op": "<="} in \
        probe.partitions


def _set_binding(table: str, column: str, **fields):
    def change(found):
        next(b for b in representation(found, table)["bindings"] if b["column"] == column) \
            .update(fields)
    return change


@pytest.mark.parametrize(("change", "reason"), [
    (_set_binding("demo_dwd.t_a", "dict_cd", holds=["meaning"]), "holds_not_code"),
    (_set_binding("demo_dwd.t_a", "dict_cd", code_map={"x": "y"}), "code_map"),
    (_set_binding("demo_dwd.t_a", "dict_cd", code_sets=["code:dict", "code:status"]),
     "code_sets_not_all_looked_up"),
    (lambda f: f["code_sets.json"]["code_sets"][2]["lookup"].update(filter={"grp": "it's"}),
     "lookup_not_plain"),
])
def test_a_lookup_not_holding_plain_codes_is_skipped(tmp_path, change, reason) -> None:
    _, skipped = _probes(built(tmp_path, _v2(change)))
    assert _reasons(skipped)[("lookup", "demo_dwd.t_a", "dict_cd")] == reason


@pytest.mark.parametrize(("code", "reason"), [
    ("bigint", "code_types_differ"),  # one value missing is reported: no cast to text
    (None, "column_type_unknown"),
])
def test_a_lookup_comparing_other_types_is_skipped(document, code, reason) -> None:
    facts = dict(V2_FACTS, **{"demo_dwd.t_dict": TableFacts(
        {**V2_FACTS["demo_dwd.t_dict"].columns, "cd": code}, frozenset({"dt"}))})
    _, skipped = _probes(document, facts)
    assert _reasons(skipped)[("lookup", "demo_dwd.t_a", "dict_cd")] == reason


def test_a_whole_number_filter_on_an_integer_column_is_no_text(tmp_path) -> None:
    def number(found):
        found["code_sets.json"]["code_sets"][2]["lookup"]["filter"] = {"grp": "7"}

    facts = dict(V2_FACTS, **{"demo_dwd.t_dict": TableFacts(
        {**V2_FACTS["demo_dwd.t_dict"].columns, "grp": "int"}, frozenset({"dt"}))})
    sql = _probes(built(tmp_path, _v2(number)), facts)[0][("lookup", "demo_dwd.t_a", "dict_cd")].sql
    assert "AND grp = 7)" in sql
    d = [("A", "a", 7, DAY), ("B", "b", 8, DAY)]
    a = [_a(1, "K1", dict_cd="A"), _a(2, "K1", dict_cd="B")]
    row = run(sql, {"demo_dwd.t_a": (A_COLUMNS, a),
                    "demo_dwd.t_dict": ({"cd": TEXT, "nm": TEXT, "grp": INT, "dt": TEXT}, d)})[0]
    assert (row["keys"], row["matched_keys"], row["ref_keys"]) == (2, 1, 1)


def test_a_dictionary_with_no_facts_is_skipped(document) -> None:
    facts = {k: v for k, v in V2_FACTS.items() if k != "demo_dwd.t_dict"}
    _, skipped = _probes(document, facts)
    assert _reasons(skipped)[("lookup", "demo_dwd.t_a", "dict_cd")] == "partitions_unknown"


def test_agreement_targets(document) -> None:
    probes, skipped = _probes(document)
    status = probes[("agreement", "demo_dwd.t_a3", "status")].target.about
    assert status == {"table": "demo_dwd.t_a3", "column": "status", "attribute": "attr:c_a.status",
                      "key": ["a_key"], "against": {"table": "demo_dwd.t_a", "column": "status",
                                                    "key": ["a_no"]}}
    # t_a is the core table: the one compared with, comparing nothing itself
    assert ("agreement", "demo_dwd.t_a", "status") not in probes
    foreign = probes[("agreement", "demo_dwd.t_b", "a_status")].target.about
    assert foreign["key"] == ["a_no"] and foreign["against"]["table"] == "demo_dwd.t_a"
    # bal: decimal(10,2) against decimal(12,4), compared by value
    assert ("agreement", "demo_dwd.t_a3", "bal") in probes


@pytest.mark.parametrize(("held", "reason"), [
    ("double", "value_types_inexact"),
    ("bigint", "value_types_incomparable"),  # text against a number: not cast
    ("char(4)", "value_types_incomparable"),  # pads
    (None, "column_type_unknown"),
])
def test_agreement_on_values_that_do_not_compare_is_skipped(document, held, reason) -> None:
    facts = dict(V2_FACTS, **{"demo_dwd.t_a3": TableFacts(
        {**V2_FACTS["demo_dwd.t_a3"].columns, "status": held}, frozenset({"dt"}))})
    _, skipped = _probes(document, facts)
    assert _reasons(skipped)[("agreement", "demo_dwd.t_a3", "status")] == reason


@pytest.mark.parametrize(("change", "reason"), [
    (lambda f: representation(f, "demo_dwd.t_a3").update(time="incremental"),
     "table_not_snapshot"),
    (lambda f: representation(f, "demo_dwd.t_a3")["grain"].update(extra=["dt"]),
     "not_one_row_per_instance"),
    (_set_binding("demo_dwd.t_a3", "status", holds=["meaning"]), "stored_another_way"),
])
def test_agreement_needs_one_row_per_instance_stored_alike(tmp_path, change, reason) -> None:
    _, skipped = _probes(built(tmp_path, _v2(change)))
    assert _reasons(skipped)[("agreement", "demo_dwd.t_a3", "status")] == reason


def test_unique_constraints_and_shared_names_are_listed_skipped(tmp_path, document) -> None:
    _, skipped = _probes(document)
    unique = {s["about"]["constraint"]: s["reason"] for s in skipped if s["kind"] == "unique"}
    assert unique == {"cons:a_unique": "identifier_read_by_grain",
                      "cons:status_unique": "no_key_columns"}

    def composite(found):
        # b_no is a grain alone only in t_b; with t_b gone it is only in t_b_his, with seq
        found["mapping/d.json"]["representations"].remove(representation(found, "demo_dwd.t_b"))
        found["constraints.json"]["constraints"] += [
            {"id": "cons:b_unique", "kind": "unique", "on": "id:b_no", "expression": "one b",
             "strength": "hard"},
            {"id": "cons:x_unique", "kind": "unique", "on": "id:x_no", "expression": "one x",
             "strength": "hard"}]

    _, skipped = _probes(built(tmp_path / "composite", _v2(composite)))
    unique = {s["about"]["constraint"]: s["reason"] for s in skipped if s["kind"] == "unique"}
    # a grain read with another column, or no table at all: no probe reads it alone
    assert unique["cons:b_unique"] == unique["cons:x_unique"] == "identifier_not_a_grain_alone"

    def same_name(found):
        found["concepts/d.json"]["concepts"][1]["attributes"].append(
            {"id": "attr:c_b.status", "name": "status", "definition": "status",
             "category": "state", "type": "string"})

    _, skipped = _probes(built(tmp_path / "other", _v2(same_name)))
    named = [s for s in skipped if s["about"].get("name") == "status"]
    assert named == [{"kind": "agreement", "about": {
        "name": "status", "attributes": ["attr:c_a.status", "attr:c_b.status"]},
        "reason": "different_attributes_by_the_catalog"}]
    # --table keeps only probes about the tables named
    _, skipped = _probes(document, tables=["demo_dwd.t_a"])
    assert not [s for s in skipped if s["kind"] == "unique"]


def test_reference_tables_that_are_not_snapshots_stay_skipped(tmp_path) -> None:
    def incremental(found):
        representation(found, "demo_dwd.t_a")["time"] = "incremental"
        representation(found, "demo_dwd.t_a3")["time"] = "incremental"

    _, skipped = _probes(built(tmp_path, _v2(incremental)))
    assert _reasons(skipped)[("reference", "demo_dwd.t_b", "a_no")] == \
        "reference_tables_not_snapshot"


# ------------------------------------------------------------------ what the SQL computes


def _a(a_no, status="K1", dict_cd=None, bal=None, dt=DAY):
    return (a_no, status, None, dict_cd, dt, bal)


A_COLUMNS = {"a_no": INT, "status": TEXT, "kind_name": TEXT, "dict_cd": TEXT, "dt": TEXT, "bal": NUM}
A3_COLUMNS = {"a_key": INT, "status": TEXT, "bal": NUM, "dt": TEXT}
B_COLUMNS = {"b_no": TEXT, "a_no": TEXT, "x_no": TEXT, "amt": TEXT, "dt": TEXT, "c_no": TEXT,
             "a_status": TEXT}


def _b(b_no, a_no, c_no=None, a_status=None, dt=DAY):
    return (b_no, a_no, None, None, dt, c_no, a_status)


def test_overlap_counts(document) -> None:
    sql = _probes(document)[0][("overlap", "demo_dwd.t_a3", "a_key")].sql
    a3 = [(1, None, None, DAY), (2, None, None, DAY), (2, None, None, DAY), (9, None, None, DAY),
          (None, None, None, DAY), (3, None, None, EARLIER)]
    a = [_a(1), _a(1), _a(2), _a(7), _a(3, dt=EARLIER)]
    row = run(sql, {"demo_dwd.t_a3": (A3_COLUMNS, a3), "demo_dwd.t_a": (A_COLUMNS, a)})[0]
    assert row == {"rows": 5, "non_null": 4, "keys": 3, "matched_keys": 2, "matched_rows": 3,
                   "ref_keys": 3}


def test_a_parent_itself_unique_only_per_another_is_skipped(tmp_path) -> None:
    """One level only: a parent unique per a third concept would need its own parent too."""
    def nested(found):
        identifier = next(i for i in found["identifiers.json"]["identifiers"] if i["id"] == "id:a_no")
        identifier["scope"] = {"per": ["concept:c_x"]}

    _, skipped = _probes(built(tmp_path, _v2(nested)))
    reasons = _reasons(skipped)
    assert reasons[("reference", "demo_dwd.t_b", "c_no")] == "parent_scoped_per"
    assert reasons[("fanout", "demo_dwd.t_b", "c_no")] == "parent_scoped_per"


def test_two_columns_of_one_per_identifier_in_a_row_are_not_compared_with_its_parent(tmp_path):
    """Roles: two columns naming instances of one per identifier cannot both be under the
    row's parent; which one is, the catalog does not say."""
    def roles(found):
        representation(found, "demo_dwd.t_b")["bindings"].append(
            {"column": "c_no2", "to": "foreign_identifier", "ref": "id:c_no"})

    probes, skipped = _probes(built(tmp_path, _v2(roles)))
    reasons = _reasons(skipped)
    for column in ("c_no", "c_no2"):
        assert reasons[("reference", "demo_dwd.t_b", column)] == "parent_not_of_this_column"
        assert reasons[("fanout", "demo_dwd.t_b", column)] == "parent_not_of_this_column"
    # a key not scoped per another is still compared, however many columns hold it
    assert ("reference", "demo_dwd.t_b", "a_no") in probes


def test_a_per_probe_says_how_its_key_is_read(document) -> None:
    probes, _ = _probes(document)
    per = probes[("reference", "demo_dwd.t_b", "c_no")].item()["how_to_read"]
    plain = probes[("reference", "demo_dwd.t_b", "a_no")].item()["how_to_read"]
    assert per.startswith(plain) and "parent column(s) (about.per)" in per
    assert "parent" not in plain


def test_reference_per_counts_a_key_with_its_parent(document) -> None:
    sql = _probes(document)[0][("reference", "demo_dwd.t_b", "c_no")].sql
    c_columns = {"c_no": TEXT, "a_no": INT, "dt": TEXT}
    # child 1 exists under parents 1 and 2; child 2 under parent 1 only
    c = [("1", 1, DAY), ("1", 2, DAY), ("2", 1, DAY), ("3", 5, EARLIER)]
    b = [_b("b1", "1", "1"), _b("b2", "2", "1"), _b("b3", "2", "2"),  # (2, 2) is no child
         _b("b4", None, "1"),  # no parent: no key
         _b("b5", "1", None), _b("b6", "5", "3")]  # (5, 3) only another day
    row = run(sql, {"demo_dwd.t_b": (B_COLUMNS, b), "demo_dwd.t_c": (c_columns, c)})[0]
    assert row == {"rows": 6, "non_null": 4, "keys": 4, "matched_keys": 2, "matched_rows": 2,
                   "ref_keys": 3}


def test_fanout_per_counts_a_key_with_its_parent(tmp_path) -> None:
    probes, _ = _probes(built(tmp_path, _v2()))
    probe = probes[("fanout", "demo_dwd.t_b", "c_no")]
    assert probe.target.about["per"] == ["a_no"]
    # child 1 under parent 1 held by b1 and b2: shared; child 1 under parent 2 by b3 only
    b = [_b("b1", "1", "1"), _b("b2", "1", "1"), _b("b3", "2", "1"), _b("b3", "2", "1"),
         _b("b4", None, "1"), _b("b5", "1", "1", dt=EARLIER)]
    row = run(probe.sql, {"demo_dwd.t_b": (B_COLUMNS, b)})[0]
    assert row == {"keys": 2, "shared_keys": 1}


def test_lookup_counts(document) -> None:
    sql = _probes(document)[0][("lookup", "demo_dwd.t_a", "dict_cd")].sql
    d_columns = {"cd": TEXT, "nm": TEXT, "grp": TEXT, "dt": TEXT}
    d = [("D1", "x", "G1", DAY), ("D1", "x", "G1", EARLIER),  # one code, two days
         ("D2", "y", "G1", EARLIER),  # only an earlier day: still a code
         ("D3", "z", "G1", LATER),  # only a later day: not yet
         ("D4", "w", "G2", DAY),  # another code set's row
         (None, "v", "G1", DAY)]
    a = [_a(1, dict_cd="D1"), _a(2, dict_cd="D1"), _a(3, dict_cd="D2"), _a(4, dict_cd="D3"),
         _a(5, dict_cd="D4"), _a(6, dict_cd=None), _a(7, dict_cd="D9", dt=EARLIER)]
    row = run(sql, {"demo_dwd.t_a": (A_COLUMNS, a), "demo_dwd.t_dict": (d_columns, d)})[0]
    assert row == {"rows": 6, "non_null": 5, "keys": 4, "matched_keys": 2, "matched_rows": 3,
                   "ref_keys": 2}


def test_agreement_counts_and_what_equal_means(document) -> None:
    probes, _ = _probes(document)
    a = [_a(1, "K1", bal=1.5), _a(2, "K2", bal=2), _a(3, None, bal=None), _a(4, "K4"),
         _a(5, "K5"), _a(5, "K5"),  # key 5 repeats in t_a: not compared
         _a(6, "k6"), _a(7, "K7", dt=EARLIER)]
    a3 = [(1, "K1", 1.50, DAY), (2, "K9", 2.0, DAY), (3, None, None, DAY), (4, None, None, DAY),
          (5, "K5", None, DAY), (6, "K6", None, DAY),  # case is a difference
          (7, "K7", None, DAY), (None, "K1", None, DAY), (8, "K8", None, DAY)]
    tables = {"demo_dwd.t_a": (A_COLUMNS, a), "demo_dwd.t_a3": (A3_COLUMNS, a3)}
    status = run(probes[("agreement", "demo_dwd.t_a3", "status")].sql, tables)[0]
    assert status == {"rows": 5, "both_null": 1, "one_null": 1, "equal": 1, "differ": 2}
    bal = run(probes[("agreement", "demo_dwd.t_a3", "bal")].sql, tables)[0]
    # 1.5 and 1.50, 2 and 2.0 are equal numbers; 3, 4 and 6 have no balance on either side
    assert bal == {"rows": 5, "both_null": 3, "one_null": 0, "equal": 2, "differ": 0}


def test_agreement_of_a_foreign_attribute_counts_rows(document) -> None:
    sql = _probes(document)[0][("agreement", "demo_dwd.t_b", "a_status")].sql
    a = [_a(1, "K1"), _a(2, "K2")]
    b = [_b("b1", "1", a_status="K1"), _b("b2", "1", a_status="K1"), _b("b3", "2", a_status="K1"),
         _b("b4", "9", a_status="K1"), _b("b5", None, a_status="K1")]
    row = run(sql, {"demo_dwd.t_a": (A_COLUMNS, a), "demo_dwd.t_b": (B_COLUMNS, b)})[0]
    assert row == {"rows": 3, "both_null": 0, "one_null": 0, "equal": 2, "differ": 1}


# ------------------------------------------------------------------ record, build, validate


def _generate(tmp_path: Path, catalog: Path, facts=V2_FACTS) -> tuple[Path, dict]:
    out = tmp_path / "build"
    assert main(["catalog", "build", str(catalog), "--out", str(out)]) == 0
    packets = tmp_path / "packets"
    for table, found in facts.items():
        (packets / table).mkdir(parents=True)
        packet = {"target": {"table": table, "metadata_source": "schema", "columns": [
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


def _result(tmp_path: Path, item: dict, rows, *, name="r.json", on="2024-02-01") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({
        "sql_id": item["id"], "status": "ok", "run_on": on, "bizdate": DAY,
        "sql_executed": item["sql"].replace("${dt}", DAY), "columns": item["columns"],
        "rows": rows, "note": None}), encoding="utf-8")
    return path


def _record(catalog: Path, probes: Path, *results: Path) -> int:
    return main(["catalog", "probes", "record", str(catalog), "--probes", str(probes),
                 "--by", "tester", *map(str, results)])


def _warnings(catalog: Path) -> list:
    return [w for w in validate_catalog(load_catalog(catalog)).warnings
            if w.rule.startswith("observ")]


@pytest.fixture()
def recorded(tmp_path: Path):
    catalog = write_catalog(tmp_path / "catalog", _v2())
    probes_path, probes = _generate(tmp_path, catalog)

    runs = []

    def record(kind: str, table: str, column: str, rows) -> list:
        """Record a run, a day after the one before; the warnings validate gives after."""
        item = _item(probes, kind, table, column)
        runs.append(rows)
        path = _result(tmp_path, item, rows, name=f"r{len(runs)}.json",
                       on=f"2024-02-{len(runs):02d}")
        assert _record(catalog, probes_path, path) == 0
        return _warnings(catalog)

    record.catalog, record.probes_path, record.probes = catalog, probes_path, probes
    return record


def test_spellings_disjoint_only_when_no_key_is_shared(recorded) -> None:
    #                 rows non_null keys matched_keys matched_rows ref_keys
    warnings = recorded("overlap", "demo_dwd.t_a3", "a_key", [[10, 10, 8, 0, 0, 5]])
    assert [(w.rule, w.at) for w in warnings] == [("observed_spellings_disjoint", "demo_dwd.t_a3.a_key")]
    assert "which bind id:a_no under another name" in warnings[0].message
    # both readings: a wrong binding, or tables holding disjoint instances
    assert "or the tables hold disjoint instances of it" in warnings[0].message
    assert "this alone is no contradiction" in warnings[0].message
    # the latest run shares a key: consistent, no warning; nor when all are shared
    assert recorded("overlap", "demo_dwd.t_a3", "a_key", [[10, 10, 8, 1, 1, 5]]) == []
    assert recorded("overlap", "demo_dwd.t_a3", "a_key", [[10, 10, 8, 8, 10, 9]]) == []


def test_reference_per_no_match_is_the_first_version_rule(recorded) -> None:
    warnings = recorded("reference", "demo_dwd.t_b", "c_no", [[10, 10, 8, 0, 0, 5]])
    assert [w.rule for w in warnings] == ["observed_no_match"]
    assert "each key compared with its parent demo_dwd.t_b.a_no alongside" in warnings[0].message
    assert recorded("reference", "demo_dwd.t_b", "c_no", [[10, 10, 8, 3, 3, 5]]) == []


def test_code_not_in_lookup_on_any_value_missing_and_never_when_all_are_codes(recorded) -> None:
    warnings = recorded("lookup", "demo_dwd.t_a", "dict_cd", [[10, 9, 4, 3, 7, 6]])
    assert [(w.rule, w.at) for w in warnings] == [("observed_code_not_in_lookup",
                                                   "demo_dwd.t_a.dict_cd")]
    message = warnings[0].message
    assert "1 of its 4 value(s) (2 row(s)) are no code of demo_dwd.t_dict.cd where grp = 'G1'" \
        in message
    assert "demo_dwd.t_dict.dt<=20240131" in message
    assert "only when each partition is whole or none has been removed" in message
    assert recorded("lookup", "demo_dwd.t_a", "dict_cd", [[10, 9, 4, 4, 9, 6]]) == []
    stored = json.loads((recorded.catalog / "observations.json").read_text(encoding="utf-8"))
    assert {"table": "demo_dwd.t_dict", "column": "dt", "value": DAY, "op": "<="} in \
        stored["observations"][0]["partitions"]


def test_a_lookup_read_on_an_empty_dictionary_is_refused(tmp_path, capsys) -> None:
    catalog = write_catalog(tmp_path / "catalog", _v2())
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "lookup", "demo_dwd.t_a", "dict_cd")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 9, 4, 0, 0, 0]])) == 1
    assert "ref_keys is 0" in capsys.readouterr().err


def test_no_lookup_warning_is_read_from_an_empty_dictionary_written_by_hand(recorded) -> None:
    """record refuses ref_keys 0; a file written another way still proves nothing by it."""
    assert recorded("lookup", "demo_dwd.t_a", "dict_cd", [[10, 9, 4, 4, 9, 6]]) == []
    path = recorded.catalog / "observations.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["observations"][0]["result"].update(matched_keys=0, matched_rows=0, ref_keys=0)
    path.write_text(json.dumps(found), encoding="utf-8")
    assert _warnings(recorded.catalog) == []


def test_values_disagree_only_when_none_is_equal_and_only_on_stable_attributes(recorded) -> None:
    #                rows both_null one_null equal differ
    warnings = recorded("agreement", "demo_dwd.t_a3", "status", [[6, 1, 1, 0, 4]])
    assert [(w.rule, w.at) for w in warnings] == [("observed_attribute_values_disagree",
                                                   "demo_dwd.t_a3.status")]
    assert "equals demo_dwd.t_a.status on none of the 6 row(s)" in warnings[0].message
    assert "values of different moments" in warnings[0].message
    assert "unit" not in warnings[0].message
    # consistent: all equal; some equal and some not (a late load); NULL on one side only
    assert recorded("agreement", "demo_dwd.t_a3", "status", [[6, 0, 0, 6, 0]]) == []
    assert recorded("agreement", "demo_dwd.t_a3", "status", [[6, 0, 0, 1, 5]]) == []
    assert recorded("agreement", "demo_dwd.t_a3", "status", [[6, 2, 4, 0, 0]]) == []
    # bal is a measure: two loads hours apart may disagree on every balance
    assert recorded("agreement", "demo_dwd.t_a3", "bal", [[6, 0, 0, 0, 6]]) == []


@pytest.mark.parametrize(("rows", "why"), [
    ([[6, 1, 1, 1, 1]], "do not add up to rows"),
    ([[0, 0, 0, 0, 0]], "rows must be at least 1"),
])
def test_record_refuses_agreement_counts_that_do_not_fit(tmp_path, capsys, rows, why) -> None:
    catalog = write_catalog(tmp_path / "catalog", _v2())
    probes_path, probes = _generate(tmp_path, catalog)
    item = _item(probes, "agreement", "demo_dwd.t_a3", "status")
    assert _record(catalog, probes_path, _result(tmp_path, item, rows)) == 1
    assert why in capsys.readouterr().err


def test_a_changed_anchor_or_filter_makes_the_observations_stale(recorded) -> None:
    assert recorded("agreement", "demo_dwd.t_a3", "status", [[6, 0, 0, 6, 0]]) == []
    assert recorded("lookup", "demo_dwd.t_a", "dict_cd", [[10, 9, 4, 4, 9, 6]]) == []
    assert recorded("agreement", "demo_dwd.t_a3", "bal", [[6, 0, 0, 6, 0]]) == []
    catalog = recorded.catalog
    path = catalog / "code_sets.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["code_sets"][2]["lookup"]["filter"] = {"grp": "G2"}  # another filter: another SQL
    path.write_text(json.dumps(found), encoding="utf-8")
    path = catalog / "mapping" / "d.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    mapping = {"mapping/d.json": found}
    representation(mapping, "demo_dwd.t_a3")["kind"] = "core"  # t_a3 is compared with now
    representation(mapping, "demo_dwd.t_a")["kind"] = "extension"
    path.write_text(json.dumps(found), encoding="utf-8")
    warnings = _warnings(catalog)
    assert sorted((w.rule, w.message.split(" no longer")[0]) for w in warnings) == [
        ("observation_stale", "the agreement probe on demo_dwd.t_a3.bal"),
        ("observation_stale", "the agreement probe on demo_dwd.t_a3.status"),
        ("observation_stale", "the lookup probe on demo_dwd.t_a.dict_cd")]
    states = {o["kind"] for o in build_ontology(load_catalog(catalog))["observations"]
              if o["state"] == "stale"}
    assert states == {"agreement", "lookup"}


def test_the_generated_file_fits_its_schema(recorded) -> None:
    from scope_lineage.catalog.structure import schema_findings

    assert schema_findings("catalog-probes", recorded.probes, "probes.json") == []
    kinds = {s["kind"] for s in recorded.probes["skipped"]}
    assert "unique" in kinds


# ------------------------------------------------------------------ running agreements in batches


def test_agreements_of_one_table_pair_are_adjacent(tmp_path) -> None:
    def interleaved(found):
        # t_a4 binds status (compared with t_a), nick (only t_a3 has it too) and bal (t_a)
        concept = next(c for c in found["concepts/d.json"]["concepts"] if c["id"] == "concept:c_a")
        concept["attributes"].append(_attribute_of("c_a", "nick"))
        representation(found, "demo_dwd.t_a3")["bindings"].append(
            {"column": "nick", "to": "attribute", "ref": "attr:c_a.nick"})
        found["mapping/d.json"]["representations"].append(
            {"table": "demo_dwd.t_a4", "concept": "concept:c_a", "kind": "extension",
             "grain": {"identifiers": ["id:a_no"], "source": "inferred"}, "time": "snapshot",
             "table_status": "active", "bindings": [
                 {"column": "a_no", "to": "identifier", "ref": "id:a_no"},
                 {"column": "status", "to": "attribute", "ref": "attr:c_a.status"},
                 {"column": "nick", "to": "attribute", "ref": "attr:c_a.nick"},
                 {"column": "bal", "to": "attribute", "ref": "attr:c_a.bal"}]})

    targets, _ = plan(built(tmp_path, _v2(interleaved)))
    pairs = [(t.about["table"], t.about["column"], t.about["against"]["table"]) for t in targets
             if t.kind == "agreement"]
    assert [(t, a) for t, _, a in pairs] == sorted((t, a) for t, _, a in pairs)
    assert ("demo_dwd.t_a4", "nick", "demo_dwd.t_a3") in pairs
    # t_a4's two probes against t_a next to each other, the one against t_a3 after them
    assert [c for t, c, _ in pairs if t == "demo_dwd.t_a4"] == ["status", "bal", "nick"]
    # after every other kind
    kinds = [t.kind for t in targets]
    assert kinds[-len(pairs):] == ["agreement"] * len(pairs)


def test_agreements_never_warned_on_are_counted_and_can_be_left_out(tmp_path, capsys) -> None:
    catalog = write_catalog(tmp_path / "catalog", _v2())
    _, probes = _generate(tmp_path, catalog)
    # bal is a measure: compared, recorded, never warned on
    assert "agreement 3 (1 recorded only, never warned on)" in capsys.readouterr().out
    agreements = {i["about"]["column"] for i in probes["items"] if i["kind"] == "agreement"}
    assert agreements == {"status", "bal", "a_status"}
    out = tmp_path / "judged.json"
    assert main(["catalog", "probes", "generate", str(tmp_path / "build" / "ontology.json"),
                 "--packets", str(tmp_path / "packets"), "--date-partition", "dt",
                 "--attribute-category", "descriptive", "--attribute-category", "time",
                 "--out", str(out)]) == 0
    judged = json.loads(out.read_text(encoding="utf-8"))
    assert {i["about"]["column"] for i in judged["items"] if i["kind"] == "agreement"} == \
        {"status", "a_status"}
    assert "agreement 2)" in capsys.readouterr().out
    # other kinds are kept
    assert {i["kind"] for i in judged["items"]} == {i["kind"] for i in probes["items"]}
