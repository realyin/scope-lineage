"""``catalog digest --table-profiles``: what a platform's export adds to the drafting material.

``profile-digest.md`` sits beside ``digest.md`` and holds facts only -- the platform's joins
between the run's tables sorted into what they could mean for the catalog, the joins to
tables outside it, columns two sides spell differently, columns whose every value was seen,
values a code set does not list, cells that may hold several codes, attribute families and
the owner's condition definitions from a code dictionary. Which of them become catalog
objects is the drafter's call; the digest only says where each comes from.
"""

from __future__ import annotations

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.cli import main
from scope_lineage.render.profile_digest import profile_digest, render_profile_digest

from .catalog_demo import DEMO
from .table_semantics_demo import EXAMPLE, read_json, write_json
from .test_packet_table_profiles import profile

LOAN = "demo_dwd.dwd_lending_loan_df"
CUSTOMER_EXT = "demo_dwd.dwd_party_customer_ext_df"
ACCOUNT_MAP = "demo_dwd.dwd_party_account_map_df"
REPAY = "demo_dwd.dwd_lending_repayment_di"
WAIVER = "demo_dwd.dwd_collection_fee_waiver_di"
NEW = "demo_dwd.dwd_new_table_df"
OUTSIDE = "demo_ods.ods_outside_df"


def _join(target, pairs, tasks, *, unresolved=(), join_type="LEFT OUTER"):
    return {"target": target, "pairs": [list(p) for p in pairs], "join_type": join_type,
            "self_join": target is None, "task_ids": list(tasks), "unresolved_task_ids": list(unresolved)}


def _profile(table, joins=(), columns=None, coverage=()):
    doc = profile(table)
    doc["usage"]["joins"] = [dict(j, self_join=j["target"] == table) for j in joins]
    if columns is not None:
        doc["columns"] = columns
    doc["source_coverage"] = list(coverage)
    return doc


def _codes(column, values, complete=True, **over):
    return {"column": column, "type": "string", "null_rows": 0, "empty_rows": 0, "distinct": len(values),
            "distinct_exact": True, "flags": [],
            "values": {"complete": complete, "items": [{"value": v, "count": n} for v, n in values]}, **over}


ONTOLOGY = build_ontology(load_catalog(DEMO))


def _digest(profiles, tables=None, **kwargs):
    run = tables or sorted(p["table"] for p in profiles)
    return profile_digest(run, {p["table"]: p for p in profiles}, ontology=kwargs.pop("ontology", ONTOLOGY), **kwargs)


def test_joins_between_run_tables_are_sorted_by_what_the_catalog_already_says() -> None:
    digest = _digest([
        # customer <-> loan on the customer's identifier: no relation links them yet
        _profile(CUSTOMER_EXT, joins=[_join(LOAN, [("customer_id", "customer_id"), ("dt", "dt")], [1, 2, 3])]),
        _profile(LOAN, joins=[_join(CUSTOMER_EXT, [("customer_id", "customer_id")], [3, 4]),
                              # the self relation loan_renews_loan already reads this join
                              _join(LOAN, [("orig_loan_no", "loan_no")], [7])]),
        # account <-> repayment on the customer's identifier: a path through customer
        _profile(ACCOUNT_MAP, joins=[_join(REPAY, [("customer_id", "customer_id")], [5]),
                                     # account_id is bound on one side only: a binding gap
                                     _join(REPAY, [("account_id", "acct_id")], [6])]),
        _profile(REPAY),
    ])
    candidates = {c["class"]: c for c in digest["relation_candidates"]}
    direct = candidates["direct"]
    assert direct["tables"] == [LOAN, CUSTOMER_EXT]               # sorted
    assert direct["concepts"] == ["concept:loan", "concept:customer"]
    assert direct["tasks"] == 4                                   # 1, 2, 3 and 4, once each
    assert direct["pairs"][0] == {"columns": [f"{LOAN}.customer_id", f"{CUSTOMER_EXT}.customer_id"],
                                  "tasks": 4, "join_types": ["LEFT OUTER"], "identifier": "id:customer_id"}
    assert candidates["via"]["through"] == "concept:customer"
    assert candidates["gap"]["pairs"][0]["columns"] == [f"{REPAY}.acct_id", f"{ACCOUNT_MAP}.account_id"]
    assert "self" not in candidates                               # realised by rel:loan_renews_loan
    assert digest["covered_joins"] == {"relations": ["rel:loan_renews_loan"], "tasks": 1}


def test_a_candidate_pair_says_what_the_platform_counted_and_where() -> None:
    loan = _profile(LOAN, joins=[_join(CUSTOMER_EXT, [("customer_id", "customer_id")], [1])])
    loan["join_checks"] = {"not_verified": [], "verified": [{
        "target": CUSTOMER_EXT, "pairs": [["customer_id", "customer_id"]], "cardinality": "many_to_one",
        "own_unique": False, "target_unique": True, "own_null_keys": 0, "target_null_keys": 0,
        "own_partition": "20260101", "target_partition": "20260102", "target_whole_table": False,
        "checked_at": None}]}
    digest = _digest([loan, _profile(CUSTOMER_EXT)])
    (pair,) = digest["relation_candidates"][0]["pairs"]
    assert pair["key_check"] == [
        {"column": f"{LOAN}.customer_id", "unique": False, "covers": "partition_only", "partition": "20260101"},
        {"column": f"{CUSTOMER_EXT}.customer_id", "unique": True, "covers": "partition_only", "partition": "20260102"}]
    page = render_profile_digest(digest)
    assert "分区 20260101 内有重复" in page and "分区 20260102 内唯一" in page and "不是全表结论" in page


def test_without_a_representation_a_join_is_listed_by_table_and_a_self_join_still_reads_as_one() -> None:
    digest = _digest([
        _profile(NEW, joins=[_join(LOAN, [("loan_ref", "loan_no")], [1, 2]),
                             _join(NEW, [("parent_no", "contract_no")], [3])]),
        _profile(LOAN),
    ])
    classes = {(c["class"], tuple(c["tables"])) for c in digest["relation_candidates"]}
    assert ("unmapped", (LOAN, NEW)) in classes
    assert ("self", (NEW, NEW)) in classes


def test_joins_to_tables_outside_the_run_and_the_catalog_are_missing_table_candidates() -> None:
    digest = _digest([
        _profile(LOAN, joins=[_join(OUTSIDE, [("loan_no", "due_bill_no")], [1, 2])]),
        _profile(REPAY, joins=[_join(OUTSIDE, [("loan_no", "due_bill_no")], [2, 3])]),
    ])
    assert digest["missing_tables"] == [{"table": OUTSIDE, "tasks": 3, "from_tables": [LOAN, REPAY],
                                         "columns": ["due_bill_no"]}]
    assert not digest["relation_candidates"]
    aligned = digest["identifier_alignment"]
    assert aligned[0]["columns"] == [f"{LOAN}.loan_no", f"{OUTSIDE}.due_bill_no"]
    assert aligned[0]["tasks"] == 2
    assert aligned[0]["bound"] == ["id:loan_no", None]


def test_columns_whose_every_value_was_seen_and_values_a_code_set_does_not_list() -> None:
    loan = _profile(LOAN, columns=[
        _codes("loan_status", [("1", 80), ("2", 15), ("7", 5)]),         # bound to code:loan_status
        _codes("channel_type", [("APP", 60), ("H5", 40)]),                               # unbound
        _codes("remark", [("x", 1)], complete=False),                                    # top-N only
        _codes("func_cd", [("A1", 5), ("B0", 4), ("A1|B0", 3), ("A1|Z9", 1)]),
        _codes("dt", [("20260101", 100)]),                                               # partition column
    ])
    digest = _digest([loan])
    codeable = {c["column"]: c for c in digest["codeable_columns"]}
    assert set(codeable) == {f"{LOAN}.channel_type", f"{LOAN}.func_cd"}
    assert codeable[f"{LOAN}.channel_type"]["values"] == [{"value": "APP", "rows": 60}, {"value": "H5", "rows": 40}]
    assert digest["unlisted_values"] == [{"column": f"{LOAN}.loan_status", "code_set": "code:loan_status",
                                          "values": [{"value": "7", "rows": 5}]}]
    [multi] = digest["multi_code_cells"]
    assert multi == {"column": f"{LOAN}.func_cd", "delimiter": "|", "values": 2, "pieces": 4, "pieces_known": 3}


def test_a_partial_probe_still_lists_its_columns() -> None:
    loan = _profile(LOAN, columns=[_codes("channel_type", [("APP", 60)])])
    loan["probe"]["status"] = "partial"
    assert [c["column"] for c in _digest([loan])["codeable_columns"]] == [f"{LOAN}.channel_type"]


def test_the_dictionary_and_the_glossary_add_meanings_families_and_definitions() -> None:
    glossary = {"dictionary_applied": {
        "bound": [{"column_ref": f"{LOAN}.channel_type", "set": {"group": "7", "layer": "dwd", "name": "渠道类型"},
                   "overlap": "2/2", "values": [{"value": "APP", "meaning": "应用"}, {"value": "H5", "meaning": "网页"}]}],
        "families": [{"group": "7", "name": "渠道类型", "layers": ["dwd"],
                      "columns": [{"column_ref": f"{LOAN}.channel_type", "layer": "dwd"},
                                  {"column_ref": f"{REPAY}.chnl_type", "layer": "dwd"}]}],
    }}
    dictionary = {"definitions": [
        {"group": "7", "layer": "ods", "name": "渠道类型", "conditions": [{"text": "src='A'", "meaning": "应用"}]},
        {"group": "99", "layer": "ods", "name": "无关", "conditions": [{"text": "x=1"}]},
    ]}
    loan = _profile(LOAN, columns=[_codes("channel_type", [("APP", 60), ("H5", 40)])],
                    coverage=[{"column": "src", "value": "a", "rows": 60}, {"column": "src", "value": "b", "rows": 40}])
    digest = _digest([loan], glossary=glossary, dictionary=dictionary)
    [column] = digest["codeable_columns"]
    assert column["values"][0] == {"value": "APP", "rows": 60, "meaning": "应用"}
    assert column["dictionary"] == "7 dwd 渠道类型 (2/2)"
    assert digest["attribute_families"] == glossary["dictionary_applied"]["families"]
    assert [d["group"] for d in digest["definitions"]] == ["7"]
    assert digest["source_coverage"] == [{"table": LOAN, "column": "src",
                                          "values": [{"value": "a", "rows": 60}, {"value": "b", "rows": 40}]}]


def test_the_page_names_each_section_and_says_it_holds_facts() -> None:
    text = render_profile_digest(_digest([
        _profile(CUSTOMER_EXT, joins=[_join(LOAN, [("customer_id", "customer_id")], [1])]), _profile(LOAN)]))
    assert text.startswith("# 平台材料摘要")
    assert "## 关系候选" in text and "直接关系候选" in text
    assert f"`{LOAN}.customer_id` = `{CUSTOMER_EXT}.customer_id`" in text


def test_catalog_digest_writes_the_profile_digest_only_with_the_flag(tmp_path, capsys) -> None:
    docs = tmp_path / "docs"
    document = read_json(EXAMPLE)
    write_json(docs / EXAMPLE.name, document)
    profiles = tmp_path / "profiles"
    write_json(profiles / f"{document['table']}.json", _profile(document["table"]))
    plain, extra = tmp_path / "plain", tmp_path / "extra"
    assert main(["catalog", "digest", str(docs), "--out", str(plain)]) == 0
    assert sorted(p.name for p in plain.iterdir()) == ["digest.json", "digest.md"]
    assert main(["catalog", "digest", str(docs), "--out", str(extra), "--catalog", str(DEMO),
                 "--table-profiles", str(profiles)]) == 0
    assert sorted(p.name for p in extra.iterdir()) == ["digest.json", "digest.md",
                                                        "profile-digest.json", "profile-digest.md"]
    assert "profile digest" in capsys.readouterr().out
    assert main(["catalog", "digest", str(docs), "--out", str(tmp_path / "x"),
                 "--table-profiles", str(tmp_path / "nope")]) == 2
