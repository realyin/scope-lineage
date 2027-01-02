"""How much a table is read (``--table-profiles``: ``usage.consumer_tasks``): the tables a search
hit names come most read first and say how many downstream tasks read them, and a table the
platform profiled but the catalog leaves out is named as left out."""

from __future__ import annotations

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_context import _brief_tail, _join_lines, context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence
from scope_lineage.render.catalog_search import render_search_text, search_catalog
from scope_lineage.render.catalog_sql_check import check_sql, render_check_sql_text
from scope_lineage.scope.query_facts import query_facts

from .catalog_demo import DEMO
from .test_packet_table_profiles import profile

LOAN = "demo_dwd.dwd_lending_loan_df"
LEFT_OUT = "demo_dwd.dwd_lending_writeoff_df"


def _built(readers: dict[str, int], comments: dict[str, str] | None = None) -> dict:
    profiles = {}
    for table, count in readers.items():
        doc = profile(table)
        doc["usage"]["consumer_tasks"] = count
        doc["platform"]["table_alias"] = (comments or {}).get(table)
        profiles[table] = doc
    return attach_profile_evidence(build_ontology(load_catalog(DEMO)), profiles)


def _tables_of(document: dict, concept: str) -> list[str]:
    return sorted(r["table"] for r in document["representations"] if r["concept"] == concept)


def _busy_concept(document: dict) -> tuple[dict, list[str]]:
    """A concept with at least two tables in use, and those tables by name."""
    for concept in document["concepts"]:
        tables = sorted(r["table"] for r in document["representations"]
                        if r["concept"] == concept["id"] and r["kind"] != "intermediate"
                        and r.get("table_status") != "deprecated" and r.get("status") != "deprecated")
        if len(tables) > 1:
            return concept, tables
    raise AssertionError("the demo has no concept with two tables")


def _hit(result: dict, ident: str) -> dict:
    return next(h for h in result["hits"] if h["id"] == ident)


def test_a_hit_names_its_most_read_table_first_and_says_by_how_many() -> None:
    concept, tables = _busy_concept(build_ontology(load_catalog(DEMO)))
    last = tables[-1]
    document = _built({tables[0]: 2, last: 40})
    hit = _hit(search_catalog(document, concept["name"], limit=50), concept["id"])
    assert hit["where"].split("、")[0] == last
    assert list(hit["readers"].items())[:2] == [(last, 40), (tables[0], 2)]
    assert f"{last} 40" in render_search_text(search_catalog(document, concept["name"], limit=50))


def test_without_counts_the_search_says_what_it_said() -> None:
    document = build_ontology(load_catalog(DEMO))
    concept, tables = _busy_concept(document)
    hit = _hit(search_catalog(document, concept["name"], limit=50), concept["id"])
    assert "readers" not in hit
    assert [t for t in hit["where"].split("、") if t in tables] == tables


def test_an_intermediate_table_comes_after_the_tables_to_ask() -> None:
    document = build_ontology(load_catalog(DEMO))
    concept, tables = _busy_concept(document)
    for rep in document["representations"]:
        if rep["table"] == tables[0]:
            rep["kind"] = "intermediate"
    profiles = {t: profile(t) for t in tables}
    profiles[tables[0]]["usage"]["consumer_tasks"] = 99
    document = attach_profile_evidence(document, profiles)
    hit = _hit(search_catalog(document, concept["name"], limit=50), concept["id"])
    assert hit["where"].split("、")[-1] == tables[0]


def test_tables_that_match_equally_come_most_read_first() -> None:
    plain = search_catalog(build_ontology(load_catalog(DEMO)), "demo_dwd", kinds=["table"], limit=50)["hits"]
    tied = [h["id"] for h in plain if h["score"] == plain[0]["score"]]
    assert len(tied) > 1
    found = search_catalog(_built({tied[-1]: 7, tied[0]: 1}), "demo_dwd", kinds=["table"], limit=50)["hits"]
    assert found[0]["id"] == tied[-1]


def test_a_pack_says_how_many_downstream_tasks_read_the_table() -> None:
    text = render_context_text(context_pack(_built({LOAN: 12}), None, tables=[LOAN]))
    assert "平台上 12 个下游任务读它" in text
    text = render_context_text(context_pack(_built({LOAN: 0}), None, tables=[LOAN]))
    assert "平台上 0 个下游任务读它" in text
    assert "下游任务读它" not in render_context_text(
        context_pack(build_ontology(load_catalog(DEMO)), None, tables=[LOAN]))


# ------------------------------------------------- profiled, not in the catalog


def test_a_profiled_table_the_catalog_leaves_out_is_named_apart_from_the_hits() -> None:
    document = _built({LOAN: 3, LEFT_OUT: 50}, {LEFT_OUT: "核销流水表"})
    assert document["evidence"]["unmapped_tables"] == [
        {"table": LEFT_OUT, "comment": "核销流水表", "readers": 50}]
    result = search_catalog(document, "核销流水")
    assert [t["table"] for t in result["unmapped"]] == [LEFT_OUT]
    assert LEFT_OUT not in [h["id"] for h in result["hits"]]
    text = render_search_text(result)
    assert "没进目录" in text and LEFT_OUT in text


def test_many_left_out_tables_are_named_only_when_the_text_is_about_them() -> None:
    others = {f"demo_dwd.other_{n}_df": n for n in range(6)}
    document = _built({LEFT_OUT: 50, **others}, {LEFT_OUT: "核销流水表"})
    assert [t["table"] for t in search_catalog(document, "核销金额")["unmapped"]] == [LEFT_OUT]
    assert [t["table"] for t in search_catalog(document, "看 other_3_df")["unmapped"]] == ["demo_dwd.other_3_df"]
    assert "unmapped" not in search_catalog(document, "客户 demo_dwd")


def test_few_left_out_tables_are_not_named_when_the_text_is_about_something_else() -> None:
    document = _built({LEFT_OUT: 50}, {LEFT_OUT: "核销流水表"})
    assert "unmapped" not in search_catalog(document, "客户有多少个")
    assert [t["table"] for t in search_catalog(document, f"看 {LEFT_OUT}")["unmapped"]] == [LEFT_OUT]


def test_a_word_the_catalog_uses_itself_does_not_bring_a_left_out_table() -> None:
    """One such word says nothing; the comment written out, or most of it, does."""
    document = _built({LEFT_OUT: 50}, {LEFT_OUT: "还款核销流水表"})
    assert "unmapped" not in search_catalog(document, "每个客户的还款金额")
    assert search_catalog(document, "还款核销流水")["unmapped"]
    worded = _built({LEFT_OUT: 50}, {LEFT_OUT: "还款金额"})
    assert search_catalog(worded, "还款金额")["unmapped"], "every word of it is in the text"


def test_a_left_out_table_is_told_from_one_nobody_knows() -> None:
    document = _built({LOAN: 3, LEFT_OUT: 50}, {LEFT_OUT: "核销流水表"})
    for table, known in ((LEFT_OUT, True), ("demo_dwd.nobody_df", False)):
        pack = render_context_text(context_pack(document, None, tables=[table]))
        checked = render_check_sql_text(check_sql(document, query_facts(f"SELECT a FROM {table}")))
        assert ("平台上有这张表" in pack) is known, table
        assert ("平台上有这张表" in checked) is known, table


def test_every_profiled_table_mapped_leaves_no_such_list() -> None:
    assert "unmapped_tables" not in _built({LOAN: 3})["evidence"]


# ------------------------------------------------------------- a shorter brief


def test_a_brief_pack_says_one_column_to_many_tables_in_one_line() -> None:
    join = {"column": "cust_no", "identifier": {"name": "客户号"}, "concept": None, "seen": [],
            "to": [{"table": f"demo_dwd.t{n}", "column": "customer_id" if n == 5 else "cust_no"} for n in range(6)]}
    lines = _join_lines("demo_dwd.loan", join, brief=True)
    assert lines[1:] == [
        "  - demo_dwd.loan.cust_no = 这 5 张表的 cust_no：demo_dwd.t0、demo_dwd.t1、demo_dwd.t2、demo_dwd.t3、demo_dwd.t4",
        "  - demo_dwd.loan.cust_no = demo_dwd.t5.customer_id",
    ]
    assert len(_join_lines("demo_dwd.loan", join)) == 7


def test_a_brief_pack_names_the_first_readers_and_counts_the_rest() -> None:
    readers = [{"task": f"t{n}", "table": f"demo_ads.r{n}"} for n in range(12)]
    (line, *_) = _brief_tail({"downstream": readers, "columns": []})
    assert line == ("- 共 12 个，只列前 10 个（全部的名字去掉 --brief 看）："
                    + "、".join(f"demo_ads.r{n}" for n in range(10)))
    (line, *_) = _brief_tail({"downstream": readers[:10], "columns": []})
    assert line == "- 共 10 个：" + "、".join(f"demo_ads.r{n}" for n in range(10))
