"""The page's pure JavaScript functions, run with node when it is on PATH.

There is no JavaScript test framework here and nothing is installed: node runs a small
module that imports the page's own files and prints JSON, and the assertions are Python.
The map's grouping and packing, relation groups, the column filter of a wide table, the
table sorts offered and the document title are pure functions, so their geometry and text
can be checked without a browser.
What a browser does with them (drawing, clicking, scrolling) is not exercised here.
Skipped where node is not available.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources

import pytest

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not on PATH")


def _run(script: str):
    static = resources.files("scope_lineage_service") / "static"
    base = static.joinpath("dom.js").as_uri().rsplit("/", 1)[0]
    module = script.replace("STATIC", base)
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", module], capture_output=True, text=True, timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _edge(id_, source, target, name):
    return {"id": id_, "kind": "association", "from": source, "to": target, "name": name}


def test_the_title_names_the_view_shown_and_the_site_once() -> None:
    titles = _run(
        "import { pageTitle } from 'STATIC/dom.js';\n"
        "console.log(JSON.stringify([pageTitle('本体目录：样例', '本体目录', false),"
        " pageTitle('db.t', '表', false), pageTitle(null, '待确认问题', false),"
        " pageTitle(null, '概念', true), pageTitle(null, '本体目录', true),"
        " pageTitle(null, null, false)]));"
    )

    assert titles == [
        "本体目录：样例", "db.t · 本体目录", "待确认问题 · 本体目录", "正在加载：概念 · 本体目录",
        "正在加载 · 本体目录", "本体目录",
    ]


COLUMNS = [
    {"column": "cust_id", "to": "identifier", "ref": "id:customer", "ref_name": "客户号"},
    {"column": "amt", "to": "attribute", "ref": "attr:x.amount", "ref_name": "金额"},
    {"column": "status_cd", "to": "attribute", "ref": "attr:x.status", "ref_name": "状态",
     "code_map": {"1": "正常"}},
    {"column": "fee", "to": "attribute", "ref": "attr:x.fee", "ref_name": "费用",
     "derivation": "两项相加"},
    {"column": "etl_ts", "to": "technical"},
    {"column": "misc", "to": "unmapped"},
]
UNITS = [["amt", {"column": "amt", "text": "材料未给"}]]


def _filter(needle, binding=None):
    return _run(
        "import { filterColumns } from 'STATIC/views.js';\n"
        f"const columns = {json.dumps(COLUMNS, ensure_ascii=False)};\n"
        f"const units = new Map({json.dumps(UNITS, ensure_ascii=False)});\n"
        f"console.log(JSON.stringify(filterColumns(columns, {json.dumps(needle, ensure_ascii=False)},"
        f" {json.dumps(binding)}, units)));"
    )


def test_the_column_filter_looks_in_names_targets_codes_derivations_and_units() -> None:
    assert _filter("") == [0, 1, 2, 3, 4, 5]
    assert _filter("  CUST ") == [0]
    assert _filter("金额") == [1]
    assert _filter("正常") == [2]
    assert _filter("两项") == [3]
    assert _filter("材料未给") == [1]
    assert _filter("技术列") == [4]
    assert _filter("", "attribute") == [1, 2, 3]
    assert _filter("费", "attribute") == [3]
    assert _filter("nothing") == []


def test_the_binding_choices_count_each_kind() -> None:
    counts = _run(
        "import { bindingCounts } from 'STATIC/views.js';\n"
        f"console.log(JSON.stringify(bindingCounts({json.dumps(COLUMNS, ensure_ascii=False)})));"
    )
    assert counts == [["identifier", 1], ["attribute", 3], ["technical", 1], ["unmapped", 1]]


def test_a_table_name_may_wrap_only_after_a_dot_or_an_underscore() -> None:
    segments = _run(
        "import { nameSegments } from 'STATIC/dom.js';\n"
        "console.log(JSON.stringify([nameSegments('demo_dwd.dwd_lending_loan_df'),"
        " nameSegments('plain')]));"
    )
    assert segments == [["demo_", "dwd.", "dwd_", "lending_", "loan_", "df"], ["plain"]]


def test_the_wide_lists_give_every_column_a_width_class() -> None:
    classes = _run(
        "import { TABLE_LIST_CLASSES } from 'STATIC/views.js';\n"
        "import { COLUMN_CLASSES } from 'STATIC/views/table.js';\n"
        "console.log(JSON.stringify([TABLE_LIST_CLASSES, COLUMN_CLASSES]));"
    )
    # table view of the list page: 表, 承载概念, 表的角色, 时间形态, 列, 待确认
    # (the by-table columns after them are short too)
    assert classes[0] == ["col-title", "short", "short", "short", "num", "num"]
    # a table's columns: 列, 含义, 绑定 with the lineage under it, the detail button
    assert classes[1] == ["col-name", "col-prose", "col-bind", "short"]


def test_the_table_sorts_offered_are_the_ones_the_server_takes() -> None:
    from scope_lineage.render.catalog_browse import TABLE_SORTS

    choices = _run(
        "import { TABLE_SORT_CHOICES } from 'STATIC/views.js';\n"
        "console.log(JSON.stringify(TABLE_SORT_CHOICES));"
    )
    values = [value for value, _ in choices]
    assert values[0] == ""
    assert {value.lstrip("-") for value in values[1:]} == set(TABLE_SORTS)
    assert len(values) == len(set(values))


# ------------------------------------------------------------- observations

_EVIDENCE = {"query": "probe_1", "on": "2026-11-20", "rows": 120,
             "partition": {"column": "dt", "values": ["20261119"]}}
_RANGE = {**_EVIDENCE, "partition": {"column": "dt", "from": "20261116", "to": "20261122", "count": 7},
          "requested": "20261123", "filter": "src = 'a'"}
_ROW = {**_EVIDENCE, "grain_columns": ["customer_id"], "unique": "yes", "within": "each_partition",
        "keys": 120, "duplicate_keys": 0}
_INPUT = {**_RANGE, "table": "db.t", "columns": ["k"], "unique": "no", "within": "all_observed",
          "keys": 100, "duplicate_keys": 3}
_COLUMN = {"column": "c", "observed_values": {
    **_EVIDENCE, "values": [{"value": "F", "count": 60}, {"value": "", "count": 10}],
    "complete": True, "absent": ["U"], "distinct": 2, "nulls": 0, "observed_on": "db.t.c"}}


def _observed_words():
    args = json.dumps([_ROW, _INPUT, _COLUMN], ensure_ascii=False)
    return _run(
        "import { observedRowText, observedInputText, observedValuesText, rowUniqueText } "
        "from 'STATIC/views.js';\n"
        f"const [row, input, column] = {args};\n"
        "console.log(JSON.stringify({row: observedRowText(row), input: observedInputText(input),\n"
        "  values: observedValuesText(column),\n"
        "  observed: rowUniqueText({grain_source: 'observed', unique: 'yes', observed: row}),\n"
        "  bare: rowUniqueText({grain_source: 'observed', unique: 'yes'}),\n"
        "  declared: rowUniqueText({grain_source: 'declared', unique: 'yes'})}));"
    )


def test_an_observation_reads_as_the_table_page_says_it_never_as_unique() -> None:
    from scope_lineage.observation_words import (
        observed_input_text,
        observed_row_text,
        observed_values_text,
    )

    words = _observed_words()
    # an observed column is compared with its code list only on the page, which has it
    assert words["row"] == observed_row_text(_ROW)
    assert words["input"] == observed_input_text(_INPUT)
    assert words["values"] == observed_values_text(_COLUMN)
    assert "''（空串）（10 行）" in words["values"]
    assert words["observed"] == words["row"]
    for key in ("row", "input", "values", "observed", "bare"):
        assert "唯一" not in words[key], words[key]
    assert "dt=20261119" in words["row"] and "2026-11-20" in words["row"]
    assert words["declared"] == "全表唯一"


# ------------------------------------------------------------------ W5: interactive graph, map


def _map_graph(domains: int, per: int) -> dict:
    nodes, edges = [], []
    for d in range(domains):
        for i in range(per):
            nodes.append({"id": f"d{d}c{i}", "name": f"业务域{d}里的概念{i}号", "kind": "entity",
                          "tables": 2, "domain": {"id": f"dom{d}", "name": f"业务域{d}"}, "open": 0, "metrics": 0})
    for k in range(len(nodes)):
        edges.append(_edge(f"m{k}", nodes[k]["id"], nodes[(k * 7 + 3) % len(nodes)]["id"], "关联"))
    return {"domains": [{"id": f"dom{d}", "name": f"业务域{d}"} for d in range(domains)],
            "nodes": nodes, "edges": edges}


def test_the_map_list_counts_relations_tables_metrics_and_open_and_filters() -> None:
    graph = _map_graph(2, 2)
    graph["nodes"][0]["kind"] = "event"
    graph["nodes"][0]["open"] = 3
    rows = _run(
        "import { mapRows } from 'STATIC/views.js';\n"
        f"const graph = {json.dumps(graph, ensure_ascii=False)};\n"
        "console.log(JSON.stringify([mapRows(graph), mapRows(graph, {kind: 'event'}),"
        " mapRows(graph, {domain: 'dom1'})]));"
    )
    every, events, second = rows
    assert [r["id"] for r in every] == ["d0c0", "d0c1", "d1c0", "d1c1"]
    degree = {n["id"]: sum(1 for e in graph["edges"] if n["id"] in (e["from"], e["to"])) for n in graph["nodes"]}
    assert {r["id"]: r["relations"] for r in every} == degree
    assert every[0]["open"] == 3 and every[0]["tables"] == 2
    assert [r["id"] for r in events] == ["d0c0"]
    assert [r["id"] for r in second] == ["d1c0", "d1c1"]


# ------------------------------------------------------------------ W6: page pieces


def _views(call: str):
    return _run("import * as v from 'STATIC/views.js';\n" f"console.log(JSON.stringify({call}));")


def _attrs(n, category, prefix):
    return [{"id": f"attr:c.{prefix}{i}", "name": f"{prefix}{n - i:02d}", "category": category} for i in range(n)]


def test_key_attributes_come_first_and_big_groups_fold() -> None:
    attributes = _attrs(12, "descriptive", "d") + _attrs(3, "measure", "m") + [
        {"id": "attr:c.status", "name": "状态", "category": "state"}]
    tiers = _views(f"v.attributeTiers({json.dumps(attributes, ensure_ascii=False)},"
                   " new Set(['attr:c.m0', 'attr:c.status']))")

    assert sorted(a["id"] for a in tiers["key"]) == ["attr:c.m0", "attr:c.status"]
    assert tiers["emptyKey"] is False and tiers["filter"] is False
    groups = {g["category"]: g for g in tiers["groups"]}
    assert list(groups) == ["descriptive", "measure"]
    assert groups["descriptive"]["folded"] is True and len(groups["descriptive"]["items"]) == 12
    assert groups["measure"]["folded"] is False and len(groups["measure"]["items"]) == 2


def test_with_no_key_attribute_every_group_opens_sorted_with_a_filter() -> None:
    attributes = _attrs(40, "descriptive", "d") + _attrs(7, "time", "t")
    tiers = _views(f"v.attributeTiers({json.dumps(attributes, ensure_ascii=False)}, new Set())")

    assert tiers["key"] == [] and tiers["emptyKey"] is True and tiers["filter"] is True
    assert all(group["folded"] is False for group in tiers["groups"])
    names = [a["name"] for a in tiers["groups"][0]["items"]]
    assert names == sorted(names)


def test_the_status_says_how_many_questions_are_open() -> None:
    assert _views("[v.statusText('drafted', 3), v.statusText('drafted', 0), v.statusText('confirmed', 1)]") == [
        "草拟 · 待确认 3", "草拟", "已确认 · 待确认 1"]


def _module(name: str, expression: str):
    return _run(f"import * as m from 'STATIC/views/{name}.js';\n"
                f"console.log(JSON.stringify({expression}));")


def test_a_table_is_named_by_its_description_and_twins_get_their_last_segment() -> None:
    rows = [{"table": "db.a_fact_df", "about": "应收明细"}, {"table": "db.b_fact_df", "about": "应收明细"},
            {"table": "db.c_df", "about": "合同"}, {"table": "db.d_df", "about": ""},
            {"table": "plain"}]
    names = _module("shared", f"[...m.tableNames({json.dumps(rows, ensure_ascii=False)})]")
    assert dict(names) == {"db.a_fact_df": "应收明细（a_fact_df）", "db.b_fact_df": "应收明细（b_fact_df）",
                           "db.c_df": "合同", "db.d_df": "d_df", "plain": "plain"}


def test_relations_between_the_same_two_concepts_are_one_group() -> None:
    edges = [{"from": "a", "to": "b", "kind": "association", "name": "签订"},
             {"from": "b", "to": "a", "kind": "association", "name": "签订"},
             {"from": "a", "to": "b", "kind": "participation", "name": "payer"},
             {"from": "a", "to": "b", "kind": "participation", "name": "payee"},
             {"from": "a", "to": "c", "kind": "participation", "name": "x"},
             {"from": "c", "to": "d", "kind": "association", "name": ""}]
    groups = _module("shared", f"m.groupRelations({json.dumps(edges, ensure_ascii=False)})"
                     ".map((g) => [g.from, g.to, g.rels.length, m.groupVerb(g)])")
    assert groups == [["a", "b", 4, "签订、以 2 种身份参与"], ["a", "c", 1, "参与"], ["c", "d", 1, "关联"]]


def test_cardinalities_read_as_words() -> None:
    got = _module("shared", "['0..1', '1', '1..1', '0..*', '1..*', '2..5', null].map(m.cardWords)")
    assert got == ["最多对应 1 个", "对应恰好 1 个", "对应恰好 1 个", "可以对应多个", "对应至少 1 个",
                   "对应 2..5 个", ""]


def test_domain_pairs_count_relations_across_domains_only() -> None:
    graph = {"nodes": [{"id": "a", "domain": {"id": "d1"}}, {"id": "b", "domain": {"id": "d2"}},
                       {"id": "c", "domain": {"id": "d2"}}, {"id": "e"}],
             "edges": [{"from": "a", "to": "b"}, {"from": "c", "to": "a"}, {"from": "b", "to": "c"},
                       {"from": "a", "to": "e"}]}
    got = _module("shared", f"(() => {{ const p = m.domainPairs({json.dumps(graph)});"
                  " return [[...p], m.domainLinks(p, 'd2'), m.domainLinks(p, 'd3')]; })()")
    assert got == [[["d1|d2", 2]], [["d1", 2]], []]


def test_the_panorama_is_drawn_only_when_it_says_something() -> None:
    got = _module("home", "[m.panoramaWorthDrawing([1, 2], new Map([['a|b', 1]])),"
                  " m.panoramaWorthDrawing([1, 2, 3], new Map()),"
                  " m.panoramaWorthDrawing([1, 2, 3], new Map([['a|b', 1]]))]")
    assert got == [False, False, True]


def test_panorama_circles_stay_inside_and_grow_with_concepts() -> None:
    domains = [{"id": f"d{i}", "concepts": n} for i, n in enumerate([1, 4, 9, 0, 16, 2, 3, 30])]
    spots = _module("home", f"m.panoramaLayout({json.dumps(domains)}, 720, 360)")
    assert [s["id"] for s in spots] == [d["id"] for d in domains]
    for spot in spots:
        assert spot["r"] <= spot["x"] <= 720 - spot["r"] / 2 and 0 <= spot["y"] <= 360
    assert spots[7]["r"] > spots[4]["r"] > spots[0]["r"] > spots[3]["r"] == 22


def test_the_progress_bar_parts_are_shares_of_the_whole() -> None:
    got = _module("home", "[m.progressParts({open: 3, unwritten: 1, written: 0, set_aside: 0}),"
                  " m.progressParts({})]")
    assert [(p["key"], p["count"], p["share"]) for p in got[0]] == [
        ("open", 3, 0.75), ("unwritten", 1, 0.25), ("written", 0, 0), ("set_aside", 0, 0)]
    assert all(p["share"] == 0 for p in got[1])


def test_a_domain_lists_its_own_relations_before_those_that_leave_it() -> None:
    edges = [{"from": "a", "to": "b"}, {"from": "a", "to": "x"}, {"from": "x", "to": "y"}]
    got = _module("domain", f"(() => {{ const r = m.relationRows({json.dumps(edges)},"
                  " (id) => ['a', 'b'].includes(id)); return [r.own.length, r.out.length,"
                  " r.out[0].to]; })()")
    assert got == [1, 1, "x"]


def test_recently_seen_keeps_the_newest_first_without_repeats() -> None:
    got = _views("v.rememberIn([{kind: 'concept', id: 'a'}, {kind: 'table', id: 'b'}],"
                 " {kind: 'table', id: 'b', name: 'b'}, 2)")
    assert got == [{"kind": "table", "id": "b", "name": "b"}, {"kind": "concept", "id": "a"}]


# ------------------------------------------------------------------ W7: queue


def test_the_queue_says_each_impact_number_and_shows_progress_parts() -> None:
    got = _views("[v.impactText({metrics: 2, downstream: 0, key: 1}),"
                 " v.progressParts({open: 6, unwritten: 1, written: 2, set_aside: 1}),"
                 " v.progressParts({}), v.aboutChoices({about: {column: 3, rule: 1, summary: 0, other: 2}}),"
                 " v.aboutChoices(null)]")
    impact, parts, empty, choices, plain = got
    assert impact == "指标 2 · 下游表 0 · 粒度/标识列 是"
    assert [(p["key"], p["count"], p["percent"]) for p in parts] == [
        ("open", 6, 60), ("unwritten", 1, 10), ("written", 2, 20), ("set_aside", 1, 10)]
    assert all(p["percent"] == 0 for p in empty)
    assert choices[1] == ["column", "列（3）"] and choices[0] == ["", "全部类型"]
    assert plain[1] == ["column", "列"]
    # no 「我的」 filter (D6): only the four about kinds and 全部
    assert [c[0] for c in choices] == ["", "column", "rule", "summary", "other"]


def test_related_columns_share_a_word_with_the_questions_column() -> None:
    got = _views("v.relatedColumns([{column: 'act_sign_date'}], [{column: 'contract_sign_tm'},"
                 " {column: 'amt'}, {column: 'plan_sign_date'}])")
    assert got == ["contract_sign_tm", "plan_sign_date"]


# ------------------------------------------------------------------ W4: model manager


def test_the_model_manager_offers_only_what_the_page_may_do() -> None:
    view = {"writable": True, "connections": [{"id": "c1", "name": "大模型"}], "models": [
        {"id": "big", "label": "大", "model": "m", "connection": "c1", "page": False, "stale": False,
         "default": True, "available": True},
        {"id": "mid", "label": "中", "model": "m2", "connection": "c1", "page": True, "stale": False,
         "default": False, "available": True},
        {"id": "old", "label": "旧", "model": "m3", "connection": None, "page": True, "stale": True,
         "default": False, "available": False}]}
    rows = _run("import { managerRows } from 'STATIC/ask.js';\n"
                f"console.log(JSON.stringify([managerRows({json.dumps(view, ensure_ascii=False)}),"
                f" managerRows({{...{json.dumps(view, ensure_ascii=False)}, writable: false}})]));")
    writable, read_only = rows
    big, mid, old = writable
    assert (big["canEdit"], big["canDelete"], big["canDefault"]) == (False, False, False)
    assert (mid["canEdit"], mid["canDelete"], mid["canDefault"], mid["connection"]) == (True, True, True, "大模型")
    assert (old["canEdit"], old["canDelete"], old["canDefault"], old["connection"]) == (False, True, False, "连接已不在启动文件")
    assert not any(r["canEdit"] or r["canDelete"] or r["canDefault"] for r in read_only)


def test_challenged_counts_are_said_in_a_fixed_order() -> None:
    said = _run(
        "import { challengeCounts } from 'STATIC/views.js';\n"
        "console.log(JSON.stringify([challengeCounts({unsure: 1, doubt: 2}), challengeCounts({})]));"
    )
    assert said == ["有疑问 2 · 不清楚 1", ""]


def test_each_domain_keeps_one_colour_and_the_ninth_starts_again() -> None:
    got = _run(
        "import { domainClass, DOMAIN_COLOURS } from 'STATIC/dom.js';\n"
        "console.log(JSON.stringify({n: DOMAIN_COLOURS, "
        "seq: [0, 1, 7, 8, 9, 16].map(domainClass), "
        "odd: [-1, null, undefined, 1.5].map(domainClass)}));"
    )
    assert got["n"] == 8
    assert got["seq"] == ["d0", "d1", "d7", "d0", "d1", "d0"]
    assert got["odd"] == ["dx", "dx", "dx", "dx"]


# ------------------------------------------------------------------ P2: concept, table, metric


def test_a_concept_lists_each_pair_of_concepts_once_including_a_relation_to_itself() -> None:
    edges = [{"id": "r1", "from": "a", "to": "b"}, {"id": "r2", "from": "b", "to": "a"},
             {"id": "r3", "from": "a", "to": "a"}, {"id": "r4", "from": "b", "to": "c"},
             {"id": "r5", "from": "c", "to": "a"}]
    got = _module("concept", f"m.conceptRelations({json.dumps(edges)}, 'a')"
                  ".map((g) => [g.from, g.to, g.rels.map((r) => r.id)])")
    assert got == [["a", "b", ["r1", "r2"]], ["a", "a", ["r3"]], ["c", "a", ["r5"]]]


def test_an_attribute_is_found_in_every_column_bound_to_it() -> None:
    matches = [{"table": "db.t1", "columns": [
        {"column": "amt", "to": "attribute", "ref": "attr:c.amount", "code_sets": []},
        {"column": "st", "to": "attribute", "ref": "attr:c.state", "code_sets": [{"name": "状态码"}]},
        {"column": "cid", "to": "identifier", "ref": "id:c"}, {"column": "x", "to": "technical"}]},
        {"table": "db.t2", "columns": [{"column": "amount", "to": "attribute", "ref": "attr:c.amount"}]}]
    got = _module("concept", f"[...m.attributePlaces({json.dumps(matches, ensure_ascii=False)})]")
    assert got == [
        ["attr:c.amount", [{"table": "db.t1", "column": "amt", "code_sets": []},
                           {"table": "db.t2", "column": "amount", "code_sets": []}]],
        ["attr:c.state", [{"table": "db.t1", "column": "st", "code_sets": ["状态码"]}]]]


def test_the_columns_tab_merges_the_catalog_and_the_semantics_columns() -> None:
    catalog = [{"column": "id", "to": "identifier"}, {"column": "amt", "to": "attribute"},
               {"column": "etl_time", "to": "technical"}, {"column": "memo", "to": "unmapped"}]
    semantics = [{"column": "amt", "meaning": "金额"}, {"column": "extra", "meaning": "只在文档里"},
                 {"column": "dt", "category": "technical"}]
    got = _module("table", f"m.mergedColumns({json.dumps(catalog)}, {json.dumps(semantics, ensure_ascii=False)})"
                  ".map((c) => [c.name, c.kind, Boolean(c.catalog), c.semantics ? c.semantics.meaning || null : null])")
    assert got == [["id", "bound", True, None], ["amt", "bound", True, "金额"],
                   ["etl_time", "technical", True, None], ["memo", "unbound", True, None],
                   ["extra", "unbound", False, "只在文档里"], ["dt", "technical", False, None]]


def test_the_column_filter_keeps_a_kind_and_looks_in_both_sources() -> None:
    catalog = [{"column": "id", "to": "identifier"}, {"column": "amt", "to": "attribute", "ref_name": "收款金额"},
               {"column": "etl_time", "to": "technical"}]
    semantics = [{"column": "id", "meaning": "主键"}, {"column": "note", "meaning": "备注说明"}]
    call = (f"const cs = m.mergedColumns({json.dumps(catalog, ensure_ascii=False)}, "
            f"{json.dumps(semantics, ensure_ascii=False)}); "
            "return [m.keptColumns(cs, '', 'all'), m.keptColumns(cs, '', 'bound'), m.keptColumns(cs, '', 'technical'),"
            " m.keptColumns(cs, '金额', 'all'), m.keptColumns(cs, '主键', 'all'), m.keptColumns(cs, '说明', 'unbound'),"
            " m.keptColumns(cs, 'ETL', 'bound')];")
    got = _module("table", f"(() => {{ {call} }})()")
    assert got == [[0, 1, 2, 3], [0, 1], [2], [1], [0], [3], []]


def test_a_table_is_titled_by_its_readable_name_or_its_last_segment() -> None:
    got = _module("table", "(() => { const names = new Map([['db.a', '应收明细']]);"
                  " return [m.tableTitle(names, 'db.a'), m.tableTitle(names, 'db.dim_dict', true),"
                  " m.tableTitle(names, 'db.only_doc'), m.tableTitle(null, 'x')]; })()")
    assert got == ["应收明细", "码值表（dim_dict）", "only_doc", "x"]


def test_a_measure_column_splits_into_its_table_and_column() -> None:
    got = _module("metric", "[m.splitColumn('db.t.amount'), m.splitColumn('t.c'), m.splitColumn('solo')]")
    assert got == [{"table": "db.t", "column": "amount"}, {"table": "t", "column": "c"},
                   {"table": "", "column": "solo"}]


def test_a_relation_reads_as_two_sentences_and_says_where_it_was_seen() -> None:
    rel = {"from": "a", "to": "b", "kind": "association", "cardinality": {"from": "1", "to": "0..*"},
           "joins": {"count": 3, "on": []}, "source_joins": {"count": 1, "on": []}}
    got = _module("shared", f"(() => {{ const n = (id) => ({{a: '合同', b: '收款'}})[id];"
                  f" const r = {json.dumps(rel)};"
                  " return [m.cardinalityLine(r, n), m.cardinalityLine({...r, kind: 'participation'}, n),"
                  " m.cardinalityLine({...r, cardinality: null}, n), m.evidenceLine(r),"
                  " m.evidenceLine({joins: null, source_joins: {count: 2}}), m.evidenceLine({})]; })()")
    assert got == ["每个合同可以对应多个收款；每个收款对应恰好 1 个合同", None, None,
                   "加工 SQL 里目录表之间关联过 3 次，生产任务内关联过 1 次", "加工 SQL 里生产任务内关联过 2 次",
                   "加工 SQL 里没有见到这条关联，是从字段含义推出来的"]


# ------------------------------------------------------------------ P3: the map on Cytoscape

_RANDOM_CATALOG = """
let seed = 20261213;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const groups = Array.from({length: 20}, (_, g) => ({id: `d${g}`, members: []}));
const sizes = {};
for (let i = 0; i < 200; i++) {
  // uneven domains: a few large, many small
  const g = Math.min(19, Math.floor(rnd() * rnd() * 20));
  groups[g].members.push(`c${i}`);
  sizes[`c${i}`] = 64 + Math.floor(rnd() * 200);
}
const links = [];
for (let i = 0; i < 400; i++) links.push({from: `c${Math.floor(rnd() * 200)}`, to: `c${Math.floor(rnd() * 200)}`});
const input = {groups, sizes, links};
"""


def _map(expression: str, prelude: str = ""):
    return _run(f"import * as m from 'STATIC/map.js';\n{prelude}\n"
                f"console.log(JSON.stringify({expression}));")


def test_the_domain_boxes_never_overlap_and_hold_their_concepts() -> None:
    result = _map(
        "(() => { const out = m.packLayout(input, 1.6); const boxes = Object.entries(out.boxes);"
        " const clash = []; for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {"
        "  const [, a] = boxes[i]; const [, b] = boxes[j];"
        "  if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h) clash.push([boxes[i][0], boxes[j][0]]); }"
        " const outside = []; for (const g of input.groups) for (const id of g.members) {"
        "  const p = out.positions[id]; const b = out.boxes[g.id];"
        "  if (!(p.x > b.x && p.x < b.x + b.w && p.y > b.y && p.y < b.y + b.h)) outside.push(id); }"
        " return {boxes: boxes.length, used: input.groups.filter((g) => g.members.length).length,"
        "  placed: Object.keys(out.positions).length, clash, outside}; })()",
        _RANDOM_CATALOG)
    assert result["boxes"] == result["used"]
    assert result["placed"] == 200
    assert result["clash"] == []
    assert result["outside"] == []


def test_the_same_catalog_is_always_laid_out_the_same_way() -> None:
    first, second, reordered_links = _map(
        "[m.packLayout(input, 1.6), m.packLayout(JSON.parse(JSON.stringify(input)), 1.6),"
        " m.packLayout({...input, links: [...input.links]}, 1.6)]", _RANDOM_CATALOG)
    assert first == second == reordered_links


def test_the_row_width_is_the_one_that_shows_the_picture_largest() -> None:
    # three equal one-concept domains: a wide frame puts them in one row, a tall one in a column
    groups = [{"id": f"d{i}", "members": [f"c{i}"]} for i in range(3)]
    wide, tall = _map(f"[m.packLayout({{groups: {json.dumps(groups)}}}, 4), m.packLayout({{groups: {json.dumps(groups)}}}, 0.25)]")
    assert len({round(b["y"]) for b in wide["boxes"].values()}) == 1
    assert len({round(b["x"]) for b in tall["boxes"].values()}) == 1


def test_a_domain_starts_with_its_busiest_concept_and_places_neighbours_next() -> None:
    groups = [{"id": "d", "members": ["a", "b", "c", "hub", "e"]}]
    links = [{"from": "hub", "to": x} for x in "abce"] + [{"from": "e", "to": "a"}]
    out = _map(f"m.packLayout({{groups: {json.dumps(groups)}, links: {json.dumps(links)}}})")
    order = sorted(out["positions"], key=lambda k: (out["positions"][k]["y"], out["positions"][k]["x"]))
    assert order[0] == "hub"
    assert order[1] in {"a", "e"}  # the two with a second link to what is placed


def test_closed_domains_draw_as_one_box_and_their_lines_add_up() -> None:
    graph = {"nodes": [
        {"id": "a1", "name": "甲一", "kind": "entity", "domain": {"id": "A"}},
        {"id": "a2", "name": "甲二", "kind": "event", "domain": {"id": "A"}},
        {"id": "b1", "name": "乙一", "kind": "entity", "domain": {"id": "B"}},
        {"id": "x", "name": "无域", "kind": "role"}],
        "edges": [{"id": "r1", "from": "a1", "to": "b1", "name": "属于"}, {"id": "r2", "from": "a2", "to": "b1", "name": "关联"},
                  {"id": "r3", "from": "a1", "to": "a2", "name": "包含"}, {"id": "r4", "from": "x", "to": "a1", "name": "承担"}]}
    domains = [{"id": "A", "name": "甲", "cls": "d0"}, {"id": "B", "name": "乙", "cls": "d1"}]
    open_all, closed_a = _map(
        f"(() => {{ const g = {json.dumps(graph, ensure_ascii=False)}; const d = {json.dumps(domains, ensure_ascii=False)};"
        " const pick = (els) => els.map((e) => [e.data.id, e.data.parent || null, e.data.label, e.classes || '']);"
        " return [pick(m.mapElements(g, d)), pick(m.mapElements(g, d, {expanded: new Set(['B', 'none'])}))]; })()")
    ids = [row[0] for row in open_all]
    assert {"grp:A", "grp:B", "grp:none", "a1", "a2", "b1", "x"} <= set(ids)
    assert ["a1", "grp:A", "甲一", ""] in open_all
    assert any(row[0] == "e:a1|b1" and "across" in row[3] for row in open_all)
    assert any(row[0] == "e:a1|a2" and row[3] == "" for row in open_all)
    closed_ids = [row[0] for row in closed_a]
    assert "a1" not in closed_ids and "a2" not in closed_ids
    assert ["grp:A", None, "甲\n2 个概念", "closed"] in closed_a
    sums = {row[0]: row[2] for row in closed_a if row[0].startswith("s:")}
    assert sums == {"s:b1|grp:A": "2 条关系", "s:grp:A|x": "1 条关系"}


def test_a_closed_box_label_grows_with_the_box() -> None:
    assert _map("[m.boxFont(100, 60), m.boxFont(600, 400), m.boxFont(5000, 5000)]") == [16, 44, 56]


def test_a_concepts_neighbours_come_with_the_relations_among_them() -> None:
    graph = {"nodes": [{"id": i} for i in "abcd"],
             "edges": [{"from": "a", "to": "b"}, {"from": "c", "to": "a"}, {"from": "b", "to": "c"}, {"from": "c", "to": "d"}]}
    got = _module("concept", f"m.neighbours({json.dumps(graph)}, 'a')")
    assert [n["id"] for n in got["nodes"]] == ["a", "b", "c"]
    assert len(got["edges"]) == 3


def test_the_map_module_loads_without_a_browser() -> None:
    # node imports it for the tests above: nothing at the top may touch window or the library
    assert _map("[typeof m.library, m.COLLAPSE_ABOVE]") == ["function", 80]


# ----------------------------------------------------------------- reports


def test_a_reports_card_says_which_rows_add_up_and_what_each_column_is() -> None:
    report = {
        "views": [{
            "fix": {"data_type": "org"}, "dimensions": [],
            "additive_rows": [{"name": "organisations", "column": "org_name", "condition": "org_name NOT IN ('Total')"}],
            "other_rows": [{"column": "org_name", "values": ["Total", None], "covers": "organisations"}],
        }],
        "measures": [
            {"column": "q1_amt", "metric": {"id": "metric:disbursed", "name": "disbursed amount"},
             "slice": {"period": "Q1"}, "unit": "CNY"},
            {"column": "q1_rate", "unmapped": "no such metric"},
        ],
    }
    text = _run(
        "const node = (tag) => ({ tag, children: [], style: {}, dataset: {}, classList: { add() {} },"
        " setAttribute() {}, addEventListener() {},"
        " append(...xs) { this.children.push(...xs); }, appendChild(x) { this.children.push(x); return x; } });\n"
        "globalThis.document = { createElement: node, createTextNode: (t) => String(t) };\n"
        "globalThis.Node = Object;\n"
        "const { reportCards } = await import('STATIC/views/table.js');\n"
        "const text = (n) => typeof n === 'string' ? n : n == null ? '' : (n.textContent || '')"
        " + (n.children || []).map(text).join('');\n"
        f"console.log(JSON.stringify(text(reportCards({json.dumps(report)}))));"
    )
    assert "先固定 data_type = 'org'" in text
    assert "可以相加「organisations」：org_name NOT IN ('Total')" in text
    assert "org_name 为 「Total」、（空）（是「organisations」的合计）" in text
    assert "q1_amt disbursed amount，Q1，单位 CNY" in text and "没有对应的指标（no such metric）" in text
