"""What a code set's values are (``value_kind``), where a value is stored (``catalog query
value``, ``catalog search``), and what ``check-sql`` says of values it knows only from a read.
The lending demo with branches, a free-text remark and a platform's reads added."""

from __future__ import annotations

from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_pages import render_catalog_pages
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence
from scope_lineage.render.catalog_query import query_catalog, render_query_text
from scope_lineage.render.catalog_search import render_search_text, search_catalog
from scope_lineage.render.catalog_sql_check import check_sql
from scope_lineage.render.catalog_view import CatalogView
from scope_lineage.scope.query_facts import query_facts
from tests.core.catalog_demo import DEMO, copy_demo, item, mutate, read_file, write_file
from tests.core.test_catalog_profile_evidence import LOAN, _profile
from tests.core.test_catalog_reports import WEEKLY, _catalog

BRANCHES = {"id": "code:branch_name", "name": "网点名称", "value_kind": "label",
            "members_of": "concept:customer", "status": "drafted", "source": "llm", "values": [
                {"value": "城东网点", "meaning": ""}, {"value": "城西网点", "meaning": "原名河西网点"},
                {"value": "HQ", "meaning": "", "kind": "code"}]}


WAIVER = "demo_dwd.dwd_collection_fee_waiver_di"
BRANCH, COLUMN = "attr:fee_waiver.branch", "branch_name"


def _demo(tmp_path: Path, *sets: dict, **attribute) -> Path:
    """The demo with ``sets`` added and a branch column on the fee waivers, bound to an
    attribute of its own that also says ``attribute``."""
    root = copy_demo(tmp_path)
    mutate(root, "code_sets.yaml", lambda data: data["code_sets"].extend(sets))
    changed = 0
    for path in [*sorted((root / "concepts").rglob("*.yaml")), root / "mapping" / "collection.json"]:
        data = read_file(path)
        for concept in data.get("concepts") or []:
            if concept["id"] == "concept:fee_waiver":
                concept["attributes"].append({"id": BRANCH, "name": "网点", "category": "descriptive", "type": "string", "definition": "the branch",
                                              "status": "drafted", "source": "llm", **attribute})
                changed += 1
        for rep in data.get("representations") or []:
            if rep["table"] == WAIVER:
                rep["bindings"].append({"column": COLUMN, "to": "attribute", "ref": BRANCH})
                changed += 1
        write_file(path, data)
    assert changed == 2
    return root


@pytest.fixture
def plain(tmp_path: Path) -> dict:
    return build_ontology(load_catalog(_demo(tmp_path)))


def _seen(document: dict, values: list[str], *, complete=True, column=COLUMN) -> dict:
    profile = _profile(WAIVER)
    profile["columns"] = [{"column": column, "type": "string", "null_rows": 0, "empty_rows": 0, "flags": [],
                           "values": {"complete": complete, "items": [{"value": v, "count": 5} for v in values]}}]
    return attach_profile_evidence(document, {WAIVER: profile})


def _rules(document: dict, sql: str) -> dict[str, str]:
    return {f["rule"]: f["message"] for f in check_sql(document, query_facts(sql))["findings"]}


# ------------------------------------------------------------ what the values are


def test_a_catalog_that_says_nothing_of_kinds_builds_as_before() -> None:
    document = build_ontology(load_catalog(DEMO))
    assert not any({"value_kind", "members_of"} & set(s) for s in document["code_sets"])
    assert not any("kind" in v for s in document["code_sets"] for v in s["values"])


def test_a_label_leaves_no_meaning_to_ask(tmp_path: Path) -> None:
    root = _demo(tmp_path, BRANCHES, code_set="code:branch_name")
    assert validate_catalog(load_catalog(root)).errors == []
    document = build_ontology(load_catalog(root))
    values = {v["value"]: v for v in item(document["code_sets"], "code:branch_name")["values"]}
    assert (values["城东网点"]["unconfirmed"], values["城东网点"]["kind"]) == (False, "label")
    # its own ``kind`` wins over the set's: a code with no meaning is still asked about
    assert values["HQ"]["unconfirmed"] is True and "kind" not in values["HQ"]
    asked = dict((s["id"], [v["value"] for v in vs]) for s, vs in CatalogView(document).unconfirmed_codes())
    assert asked["code:branch_name"] == ["HQ"]
    text = render_context_text(context_pack(document, None, columns=[f"{WAIVER}.{COLUMN}"]))
    assert "城东网点、城西网点=原名河西网点、HQ=（待确认）" in text
    page = "".join(render_catalog_pages(document).values())
    assert "城东网点；城西网点=原名河西网点；HQ（含义待确认）" in page


def test_a_label_flagged_unconfirmed_is_still_asked_about(tmp_path: Path) -> None:
    doubted = {**BRANCHES, "values": [{"value": "城东网点", "meaning": "", "unconfirmed": True}]}
    document = build_ontology(load_catalog(_demo(tmp_path, doubted)))
    assert item(document["code_sets"], "code:branch_name")["values"][0]["unconfirmed"] is True


def test_members_and_free_text_are_checked(tmp_path: Path) -> None:
    def rules(name, *sets, **attribute):
        return [f.rule for f in validate_catalog(load_catalog(_demo(tmp_path / name, *sets, **attribute))).errors]

    assert rules("lost", {**BRANCHES, "members_of": "concept:none"}) == ["code_set_members_of"]
    coded = {k: v for k, v in BRANCHES.items() if k != "value_kind"}
    assert rules("coded", coded) == ["code_set_members_of"]
    assert rules("both", BRANCHES, free_text=True, code_set="code:branch_name") == ["attribute_free_text"]
    assert rules("free", free_text=True) == []


# ------------------------------------------------------------ from a value to its columns


def test_a_listed_value_leads_to_the_columns_that_store_it(tmp_path: Path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path, BRANCHES, code_set="code:branch_name")))
    (match,) = query_catalog(document, "value", " 城东网点 ")["matches"]
    assert match["code_set"]["id"] == "code:branch_name" and match["member_of"]["id"] == "concept:customer"
    assert {"table": WAIVER, "column": COLUMN} in match["columns"]
    (hit, *_) = search_catalog(document, "城东网点有多少笔豁免", kinds=["attribute", "code_set"])["hits"]
    assert hit["values_named"] == ["城东网点"] and f"{WAIVER}.{COLUMN}" in hit["where"]
    assert "「城东网点」是它的取值" in render_search_text(search_catalog(document, "城东网点有多少笔豁免"))


def test_a_value_is_looked_up_by_meaning_only_when_it_is_no_value() -> None:
    document = build_ontology(load_catalog(DEMO))
    (match,) = query_catalog(document, "value", "settled")["matches"]
    assert (match["matched_by"], match["value"], match["code_set"]["id"]) == ("meaning", "3", "code:loan_status")


def test_a_short_code_is_no_word_to_search_by() -> None:
    document = build_ontology(load_catalog(DEMO))
    assert not any("values_named" in hit for hit in search_catalog(document, "F 1 2 loan", limit=50)["hits"])


def test_a_report_row_is_found_by_its_label(tmp_path: Path) -> None:
    document = build_ontology(_catalog(tmp_path))
    row = next(r for view in document["reports"][0]["views"] for r in view["other_rows"] if r.get("values"))
    (match, *_) = query_catalog(document, "value", row["values"][0])["matches"]
    assert match["report"]["table"] == WEEKLY and match["report"]["adds_up"] is False
    assert match["columns"] == [{"table": WEEKLY, "column": row["column"]}]
    assert "不能和明细行一起相加" in render_query_text(query_catalog(document, "value", row["values"][0]))


def test_a_value_only_read_says_nobody_listed_it_and_where_it_was_read(plain: dict) -> None:
    document = _seen(plain, ["城南网点", "城北网点"])
    result = query_catalog(document, "value", "城南网点")
    (match,) = result["matches"]
    assert match["matched_by"] == "seen" and match["columns"][0]["read"][0]["found"] is True
    assert "目录没有登记" in render_query_text(result) and "只读了一部分分区" in render_query_text(result)
    near = query_catalog(document, "value", "城南")
    assert near["matches"] == [] and near["nearest"][0]["id"] == "城南网点"


def test_only_complete_reads_of_plain_attributes_are_kept(tmp_path: Path, plain: dict) -> None:
    key = f"{WAIVER}.{COLUMN}"
    assert _seen(plain, ["a1"])["evidence"]["bindings"][key]["seen_values"]["values"] == [{"value": "a1", "rows": 5}]
    assert "seen_values" not in str(_seen(plain, ["a1"], complete=False)["evidence"])
    free = build_ontology(load_catalog(_demo(tmp_path / "free", free_text=True)))
    assert "seen_values" not in str(_seen(free, ["a1"])["evidence"])
    assert "seen_values" not in str(_seen(plain, ["C1"], column="waive_amt")["evidence"])


# ------------------------------------------------------------ check-sql


def test_an_unknown_code_is_still_reported_and_says_what_was_read(tmp_path: Path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path, BRANCHES, code_set="code:branch_name")))
    sql = f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} = '城南网点'"
    assert "没有它。可用的值：城东网点、" in _rules(document, sql)["code_value_unknown"]
    assert "读过的范围里也没有它" in _rules(_seen(document, ["城东网点"]), sql)["code_value_unknown"]
    assert "目录漏登记了" in _rules(_seen(document, ["城南网点"]), sql)["code_value_unknown"]
    known = f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} = '城东网点'"
    assert "code_value_unknown" not in _rules(document, known)


def test_a_value_no_read_found_is_pointed_out_with_its_partitions(plain: dict) -> None:
    sql = f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} IN ('城南网点', '城北网点')"
    document = _seen(plain, ["城北网点"])
    result = [f for f in check_sql(document, query_facts(sql))["findings"] if f["rule"] == "value_not_seen"]
    assert [f["value"] for f in result] == ["城南网点"] and result[0]["severity"] == "info"
    assert "没读的分区不知道" in result[0]["message"]
    assert "value_not_seen" not in _rules(plain, sql)
    assert "value_not_seen" not in _rules(document, f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} <> '城南网点'")


def test_free_text_is_not_to_be_compared_for_equality(tmp_path: Path) -> None:
    document = build_ontology(load_catalog(_demo(tmp_path, free_text=True)))
    assert "漏掉别的写法" in _rules(document, f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} = 'x'")["free_text_compared"]
    assert "free_text_compared" not in _rules(document, f"SELECT 1 FROM {WAIVER} WHERE {COLUMN} LIKE '%x%'")
    assert "人工随意填写" in render_query_text(query_catalog(document, "attribute", BRANCH))


def test_a_join_on_codes_nobody_confirmed_to_be_the_same(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    borrower = "demo_dwd.dwd_lending_borrower_df"
    sql = f"SELECT 1 FROM {LOAN} l JOIN {borrower} b ON l.customer_id = b.customer_id AND l.dt = b.dt"
    assert "identifier_codes_unconfirmed" not in _rules(build_ontology(load_catalog(root)), sql)
    mutate(root, "identifiers.yaml", lambda data: item(data["identifiers"], "id:customer_id")["spellings"].append(
        {"column": "customer_id", "table": borrower, "codes_unconfirmed": True}))
    assert validate_catalog(load_catalog(root)).errors == []
    document = build_ontology(load_catalog(root))
    assert f"但 {borrower}.customer_id 是否用同一套编码没有确认" in _rules(document, sql)["identifier_codes_unconfirmed"]
    itself = f"SELECT 1 FROM {borrower} a JOIN {borrower} b ON a.customer_id = b.customer_id AND a.dt = b.dt"
    assert "identifier_codes_unconfirmed" not in _rules(document, itself)
    assert "是否同一套编码未确认" in render_query_text(query_catalog(document, "identifier", "id:customer_id"))
