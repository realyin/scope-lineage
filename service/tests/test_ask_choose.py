"""``choose``: before its first check_sql the agent says what each plan item uses and which
candidates it set aside; the service places the candidates on tables and returns leads."""

from __future__ import annotations

from scope_lineage.render.catalog_view import CatalogView

from scope_lineage_service.ask.choose import check_choice, ref_columns

EVENT, WIDE, ORG = "d.event_df", "d.wide_df", "d.org_df"
DOC = {
    "concepts": [
        {"id": "concept:ev", "name": "事件", "attributes": [
            {"id": "attr:ev.amt", "name": "金额"}, {"id": "attr:ev.org", "name": "出资机构"}]},
        {"id": "concept:w", "name": "宽表对象", "attributes": [
            {"id": "attr:w.amt", "name": "本金"}, {"id": "attr:w.ins_cd", "name": "保险公司代码"}]},
        {"id": "concept:o", "name": "机构", "attributes": [{"id": "attr:o.ins_cd", "name": "保险公司代码"}]},
    ],
    "representations": [
        {"table": EVENT, "concept": "concept:ev", "bindings": [
            {"column": "amt", "to": "attribute", "ref": "attr:ev.amt"},
            {"column": "org", "to": "attribute", "ref": "attr:ev.org"}]},
        {"table": WIDE, "concept": "concept:w", "bindings": [
            {"column": "amt", "to": "attribute", "ref": "attr:w.amt"},
            {"column": "ins_cd", "to": "attribute", "ref": "attr:w.ins_cd"}]},
        {"table": ORG, "concept": "concept:o", "bindings": [
            {"column": "ins_cd", "to": "attribute", "ref": "attr:o.ins_cd"}]},
    ],
    "identifiers": [], "code_sets": [], "metrics": [], "terms": [], "relations": [], "constraints": [],
}
PLAN = [{"id": "E1", "category": "度量", "phrase": "本金合计"}, {"id": "E2", "category": "筛选", "phrase": "保险标识"}]
searched: list = []


def _search(words, kinds, limit, tables):
    searched.append((words, tuple(kinds), tuple(tables)))
    return {"hits": [{"id": "attr:o.ins_cd", "name": "保险公司代码", "where": ORG + ".ins_cd"}]}


def _choice(e2_verdict="近似", candidates=None, tables=(EVENT,)):
    return {"tables": [{"table": t} for t in tables], "items": [
        {"item": "E1", "verdict": "找到", "use": [EVENT + ".amt"], "candidates": [{"ref": "attr:w.amt", "status": "近似"}]},
        {"item": "E2", "verdict": e2_verdict, "use": [EVENT + ".org"],
         "candidates": candidates if candidates is not None else [{"ref": "attr:w.ins_cd", "status": "不在所选表上"}]}]}


def test_a_candidate_set_aside_for_its_table_points_at_a_table_that_also_holds_the_measure() -> None:
    text, data = check_choice(CatalogView(DOC), _search, PLAN, _choice())
    (pointer,) = data["items"]["E2"]["pointers"]
    assert (pointer["candidate"], pointer["table"], pointer["measure"]) == ("attr:w.ins_cd", WIDE, ["amt"])
    assert "候选 attr:w.ins_cd 在 d.wide_df.ins_cd 上" in text and "只是线索" in text


def test_no_lead_for_a_wrong_meaning_a_found_item_or_a_column_already_chosen() -> None:
    view = CatalogView(DOC)
    _, wrong = check_choice(view, _search, PLAN, _choice(candidates=[{"ref": "attr:w.ins_cd", "status": "含义不对"}]))
    assert wrong["items"]["E2"]["pointers"] == []
    text, found = check_choice(view, _search, PLAN, _choice(e2_verdict="找到"))
    assert found["items"]["E2"].get("suppressed") and "没有发现" in text
    _, chosen = check_choice(view, _search, PLAN, _choice(tables=(EVENT, WIDE)))
    assert chosen["items"]["E2"]["pointers"] == []


def test_a_candidate_on_tables_without_the_measure_gets_a_reverse_search_there() -> None:
    searched.clear()
    text, data = check_choice(CatalogView(DOC), _search, PLAN,
                              _choice(candidates=[{"ref": "attr:o.ins_cd", "status": "不在所选表上"}]))
    # ORG has ins_cd but no amt and no same-named column: search the measure's words on ORG
    assert searched == [("本金合计", ("metric", "attribute"), (ORG,))]
    assert data["items"]["E2"]["reverse"] and "在这些表里搜「本金合计」" in text


def test_a_column_of_the_same_name_counts_and_says_so() -> None:
    doc = {**DOC, "representations": DOC["representations"] + [
        {"table": "d.other_df", "concept": "concept:o", "bindings": [
            {"column": "ins_cd", "to": "attribute", "ref": "attr:o.ins_cd"},
            {"column": "amt", "to": "technical"}]}]}
    text, data = check_choice(CatalogView(doc), _search, PLAN,
                              _choice(candidates=[{"ref": "attr:o.ins_cd", "status": "近似"}]))
    same = [p for p in data["items"]["E2"]["pointers"] if p["table"] == "d.other_df"]
    assert same and same[0]["same_name"] and "同名列，目录未证明同义" in text


def test_references_resolve_to_columns_and_unknown_ones_are_named() -> None:
    view = CatalogView(DOC)
    assert ref_columns(view, "attr:w.ins_cd") == {(WIDE, "ins_cd")}
    assert ref_columns(view, "D.Wide_df.INS_CD") == {(WIDE, "ins_cd")}
    text, data = check_choice(view, _search, PLAN, _choice(candidates=[{"ref": "attr:nope.x", "status": "其他"}]))
    assert data["unknown_refs"] == ["attr:nope.x"] and "目录里找不到这些引用：attr:nope.x" in text


def test_tables_aggregates_and_notes_are_read_as_what_they_name() -> None:
    from scope_lineage_service.ask.choose import clean_ref
    assert clean_ref("SUM(d.wide_df.amt)") == "d.wide_df.amt"
    assert clean_ref("COUNT(DISTINCT d.wide_df.amt)") == "d.wide_df.amt"
    assert clean_ref("attr:w.amt（d.wide_df.amt）") == "attr:w.amt"
    assert clean_ref("db:d.wide_df.amt") == "d.wide_df.amt"
    choice = _choice()
    choice["items"][0]["use"] = [EVENT, "SUM(d.event_df.amt)"]
    _, data = check_choice(CatalogView(DOC), _search, PLAN, choice)
    assert data["unknown_refs"] == []
