"""``catalog build / validate --table-profiles``: a platform's joins and key measurements as
evidence for relations and grains.

The catalog says which tables represent which concept and how concepts relate; a platform's
export says how its other SQL joins the tables and which key sets are unique in the probed
data. This evidence is filed beside the catalog (``evidence``), never into it, and each
relation's basis is told facet by facet -- link, cardinality, meaning -- so a JOIN the
platform runs never makes a verb like "owes" a fact.

A measurement speaks of the whole table only when the table has no partitions, or the
catalog declares the representation a snapshot (said as a premise); anything else is an
observation inside one partition and drives no error.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.cli import main
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence, profile_findings

from .catalog_demo import DEMO, copy_demo, item, mutate
from .test_packet_table_profiles import profile
from .table_semantics_demo import write_json

LOAN = "demo_dwd.dwd_lending_loan_df"
BORROWER = "demo_dwd.dwd_lending_borrower_df"
OWES = "rel:borrower_owes_loan"
RENEWS = "rel:loan_renews_loan"


def _join(target, pairs, tasks, unresolved=(), self_join=False):
    return {"target": target, "pairs": [list(p) for p in pairs], "join_type": "LEFT OUTER",
            "self_join": self_join, "task_ids": list(tasks), "unresolved_task_ids": list(unresolved)}


def _profile(table, *, partitions=("dt",), grain=(), joins=()):
    doc = profile(table, partitions=partitions)
    doc["grain_tests"] = [
        {"columns": list(columns), "duplicate_groups": dup, "duplicate_rows": dup * 2,
         "keys_have_null_or_empty": nulls}
        for columns, dup, nulls in grain
    ]
    doc["usage"]["joins"] = list(joins)
    return doc


def _profiles(borrower_dup=0, borrower_partitions=()):
    loan = _profile(LOAN, grain=[(["loan_no"], 0, False)], joins=[
        _join(BORROWER, [("customer_id", "customer_id"), ("dt", "dt")], [1, 2, 3], unresolved=[9]),
        _join(LOAN, [("orig_loan_no", "loan_no")], [5], self_join=True),
        _join(LOAN, [("loan_no", "loan_no")], [6], self_join=True),
    ])
    borrower = _profile(BORROWER, partitions=borrower_partitions,
                        grain=[(["customer_id"], borrower_dup, False)],
                        joins=[_join(LOAN, [("customer_id", "customer_id")], [2, 3, 4])])
    return {LOAN: loan, BORROWER: borrower}


def _document(root=DEMO, **kwargs):
    return attach_profile_evidence(build_ontology(load_catalog(root)), _profiles(**kwargs))


def _drafted(tmp_path, cardinality=None) -> Path:
    root = copy_demo(tmp_path)

    def change(data):
        relation = item(data["relations"], OWES)
        relation["status"] = "drafted"
        if cardinality:
            relation["cardinality"] = cardinality

    mutate(root, "relations.yaml", change)
    return root


# --------------------------------------------------------------------- evidence


def test_without_profiles_nothing_is_added() -> None:
    document = build_ontology(load_catalog(DEMO))
    assert attach_profile_evidence(document, {}) == document


def test_platform_joins_are_counted_once_per_task_and_key_pair() -> None:
    joins = _document()["evidence"]["relations"][OWES]["platform_joins"]
    assert joins == {
        "tasks": 4,
        "by_pair": [{"from_column": f"{BORROWER}.customer_id", "to_column": f"{LOAN}.customer_id",
                     "tasks": 4, "join_types": ["LEFT OUTER"]}],
        "unresolved_tasks": 1,
    }


def test_a_self_relation_counts_only_joins_on_its_self_referencing_column() -> None:
    joins = _document()["evidence"]["relations"][RENEWS]["platform_joins"]
    assert joins["tasks"] == 1
    assert joins["by_pair"][0]["from_column"] == f"{LOAN}.orig_loan_no"


def test_key_uniqueness_says_whether_it_covers_the_whole_table() -> None:
    reps = _document(borrower_dup=5)["evidence"]["representations"]
    loan = reps[LOAN]["key_uniqueness"]
    assert (loan["status"], loan["covers"], loan["premise"]) == ("unique", "whole_table", "snapshot")
    borrower = reps[BORROWER]["key_uniqueness"]
    assert (borrower["status"], borrower["covers"], borrower["duplicate_groups"]) == (
        "duplicates", "whole_table", 5)
    assert "premise" not in borrower


def test_a_partial_probe_still_counts_and_an_empty_one_does_not() -> None:
    profiles = _profiles()
    profiles[LOAN]["probe"]["status"] = "partial"          # some measurements not collected
    document = attach_profile_evidence(build_ontology(load_catalog(DEMO)), profiles)
    assert document["evidence"]["representations"][LOAN]["key_uniqueness"]["status"] == "unique"
    profiles[LOAN]["probe"]["status"] = "empty"
    document = attach_profile_evidence(build_ontology(load_catalog(DEMO)), profiles)
    assert "key_uniqueness" not in document["evidence"]["representations"].get(LOAN, {})


def test_a_grain_no_test_matches_is_untested() -> None:
    reps = _document()["evidence"]["representations"]
    assert "key_uniqueness" not in reps.get("demo_dwd.dwd_lending_loan_status_his", {})
    profiles = _profiles()
    profiles["demo_dwd.dwd_lending_loan_status_his"] = _profile(
        "demo_dwd.dwd_lending_loan_status_his", grain=[(["loan_no"], 0, False)])
    document = attach_profile_evidence(build_ontology(load_catalog(DEMO)), profiles)
    untested = document["evidence"]["representations"]["demo_dwd.dwd_lending_loan_status_his"]
    assert untested["key_uniqueness"] == {"columns": ["loan_no", "start_date"], "status": "untested"}


def test_basis_is_told_facet_by_facet(tmp_path) -> None:
    confirmed = _document()["evidence"]["relations"][OWES]["basis"]
    assert confirmed == {"link": "owner", "cardinality": "owner", "meaning": "owner"}
    drafted = _document(_drafted(tmp_path))["evidence"]["relations"][OWES]["basis"]
    assert drafted == {"link": "platform_sql", "cardinality": "measured", "meaning": "inferred"}
    duplicated = _document(_drafted(tmp_path / "b"), borrower_dup=5)["evidence"]["relations"][OWES]
    assert duplicated["basis"]["cardinality"] == "carried"


def test_two_relations_between_one_pair_the_join_cannot_tell_apart_are_unassigned(tmp_path) -> None:
    root = copy_demo(tmp_path)

    def change(data):
        twin = copy.deepcopy(item(data["relations"], OWES))
        twin["id"], twin["name"] = "rel:borrower_guarantees_loan", "guarantees"
        data["relations"].append(twin)

    mutate(root, "relations.yaml", change)
    evidence = _document(root)["evidence"]
    assert "platform_joins" not in evidence["relations"][OWES]
    (pair,) = evidence["relation_pairs_unassigned"]
    assert pair["concepts"] == ["concept:borrower", "concept:loan"] and pair["tasks"] == 4


# --------------------------------------------------------------------- findings


def _rules(document) -> dict[str, list]:
    found: dict[str, list] = {}
    for level, finding in profile_findings(document):
        found.setdefault(finding.rule, []).append((level, finding.at))
    return found


def test_a_whole_table_grain_measured_not_unique_is_an_error() -> None:
    rules = _rules(_document(borrower_dup=5))
    assert rules["grain_not_unique_measured"] == [("error", BORROWER)]


def test_a_partition_only_measurement_drives_no_error(tmp_path) -> None:
    root = copy_demo(tmp_path)
    mutate(root, "mapping/lending.yaml",
           lambda data: item(data["representations"], "table", BORROWER).update(time="incremental"))
    rules = _rules(_document(root, borrower_dup=5, borrower_partitions=("dt",)))
    assert "grain_not_unique_measured" not in rules


def test_a_many_end_on_a_measured_unique_key_is_an_error(tmp_path) -> None:
    root = _drafted(tmp_path, cardinality={"from": "0..*", "to": "1..*"})
    rules = _rules(_document(root))
    assert rules["relation_cardinality_measured"] == [("error", OWES)]


def test_a_single_end_on_a_measured_duplicate_key_is_only_noted(tmp_path) -> None:
    rules = _rules(_document(_drafted(tmp_path), borrower_dup=5))
    assert rules["relation_cardinality_measured_weak"] == [("warning", OWES)]
    assert "relation_cardinality_measured" not in rules


def test_tables_without_a_matching_test_are_listed_once() -> None:
    profiles = _profiles()
    profiles["demo_dwd.dwd_lending_loan_status_his"] = _profile(
        "demo_dwd.dwd_lending_loan_status_his", grain=[(["loan_no"], 0, False)])
    document = attach_profile_evidence(build_ontology(load_catalog(DEMO)), profiles)
    assert _rules(document)["grain_not_measured"] == [("warning", None)]


# --------------------------------------------------------------------- the commands


def _write_profiles(directory: Path, profiles: dict) -> Path:
    for table, doc in profiles.items():
        write_json(directory / f"{table}.json", doc)
    return directory


def test_build_and_validate_take_the_profiles(tmp_path, capsys) -> None:
    profiles = _write_profiles(tmp_path / "profiles", _profiles(borrower_dup=5))
    assert main(["catalog", "build", str(DEMO), "--out", str(tmp_path / "o"),
                 "--table-profiles", str(profiles)]) == 0
    document = json.loads((tmp_path / "o" / "ontology.json").read_text(encoding="utf-8"))
    assert document["evidence"]["relations"][OWES]["platform_joins"]["tasks"] == 4
    assert main(["catalog", "validate", str(DEMO)]) == 0
    capsys.readouterr()
    assert main(["catalog", "validate", str(DEMO), "--json", "--table-profiles", str(profiles)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert [e["rule"] for e in report["errors"]] == ["grain_not_unique_measured"]


@pytest.mark.parametrize("flag", ["--table-profiles"])
def test_a_bad_profiles_directory_stops_before_anything_is_written(tmp_path, flag) -> None:
    assert main(["catalog", "build", str(DEMO), "--out", str(tmp_path / "o"),
                 flag, str(tmp_path / "missing")]) == 2
    assert not (tmp_path / "o").exists()



def test_a_measured_cardinality_replaces_the_reversed_warning_on_the_same_relation() -> None:
    from scope_lineage.catalog.model import Finding
    from scope_lineage.render.catalog_profile_evidence import superseded

    measured = [Finding("relation_cardinality_measured", None, OWES, "m")]
    warnings = [Finding("relation_cardinality_reversed", "relations.yaml", OWES, "r"),
                Finding("relation_cardinality_reversed", "relations.yaml", RENEWS, "r")]
    assert [w.at for w in superseded(warnings, measured)] == [RENEWS]


def test_the_concept_page_tells_the_basis_facet_by_facet(tmp_path) -> None:
    from scope_lineage.render.catalog_pages import render_catalog_pages

    pages = render_catalog_pages(_document(_drafted(tmp_path)))
    page = next(text for path, text in pages.items() if path.endswith("borrower.md"))
    assert "依据：连接 平台 SQL 4 个任务；基数 实测（20260101，" in page
    assert "含义 推断" in page
    plain = render_catalog_pages(build_ontology(load_catalog(DEMO)))
    assert not any("依据：连接" in text for text in plain.values())


# --------------------------------------------------------------------- counted joins


def _checked(*, unique=(False, True), whole=False, pairs=(("customer_id", "customer_id"), ("dt", "dt"))):
    """The loan table's join to the borrower, its keys counted on both sides."""
    profiles = _profiles(borrower_partitions=() if whole else ("dt",))
    profiles[BORROWER]["grain_tests"] = []
    kinds = {(False, True): "many_to_one", (True, True): "one_to_one", (False, False): "many_to_many"}
    profiles[LOAN]["join_checks"] = {"not_verified": [], "verified": [{
        "target": BORROWER, "pairs": [list(p) for p in pairs], "cardinality": kinds[unique],
        "own_unique": unique[0], "target_unique": unique[1], "own_null_keys": 0, "target_null_keys": 0,
        "own_partition": "20260101", "target_partition": None if whole else "20260102",
        "target_whole_table": whole, "checked_at": "20260103"}]}
    return profiles


def _counted(root, **kwargs):
    return attach_profile_evidence(build_ontology(load_catalog(root)), _checked(**kwargs))


def test_a_counted_join_is_filed_with_its_partitions_and_raises_no_basis(tmp_path) -> None:
    entry = _counted(_drafted(tmp_path))["evidence"]["relations"][OWES]
    (check,) = [p["cardinality_check"] for p in entry["platform_joins"]["by_pair"] if "cardinality_check" in p]
    assert check == {"from_unique": True, "to_unique": False,
                     "covers": {"from": "partition_only", "to": "partition_only"},
                     "partitions": {"from": "20260102", "to": "20260101"}, "as_of": "20260103"}
    assert entry["basis"]["cardinality"] != "measured"


def test_a_side_read_whole_and_unique_measures_the_cardinality(tmp_path) -> None:
    entry = _counted(_drafted(tmp_path), whole=True, pairs=(("customer_id", "customer_id"),))["evidence"]["relations"][OWES]
    assert entry["basis"]["cardinality"] == "measured"


def test_a_check_on_more_keys_says_nothing_of_one_of_them(tmp_path) -> None:
    entry = _counted(_drafted(tmp_path), pairs=(("customer_id", "customer_id"), ("loan_no", "loan_ref")))
    assert "cardinality_check" not in json.dumps(entry["evidence"]["relations"][OWES])


def test_a_counted_join_against_the_declared_cardinality_is_a_warning_with_its_scope(tmp_path) -> None:
    document = _counted(_drafted(tmp_path), unique=(False, False))
    found = [(level, f) for level, f in profile_findings(document)
             if f.at == OWES and f.rule.startswith("relation_cardinality_measured")]
    assert [level for level, _ in found] == ["warning"]
    assert found[0][1].rule == "relation_cardinality_measured_weak"
    assert "分区 20260102 内" in found[0][1].message and "不是全表结论" in found[0][1].message
    fits = _counted(_drafted(tmp_path / "fits"))
    assert OWES not in [at for _, at in _rules(fits).get("relation_cardinality_measured_weak", [])]


def test_the_concept_page_tells_a_counted_join_with_its_partition(tmp_path) -> None:
    from scope_lineage.render.catalog_pages import render_catalog_pages

    pages = render_catalog_pages(_counted(_drafted(tmp_path)))
    page = next(text for path, text in pages.items() if path.endswith("borrower.md"))
    assert "在分区 20260102 内无重复" in page and "只是该分区的观察" in page
