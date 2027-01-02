"""W3: the reasoning view of an answered turn -- computed from the recorded SQL and brief,
stored with the turn, read back by run; the checklist verdicts and their aggregate."""

from __future__ import annotations

import json
import shutil
import threading

import pytest
from service_paths import ONTOLOGY, SEMANTICS
from test_ask_cases import _ask, _service
from test_service_http import _request

from scope_lineage_service.ask import reasoning
from scope_lineage_service.ask.service import AskError
from scope_lineage_service.ask.store import Store
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

INFO = "demo_dwd.dwd_party_customer_info_df"
LOAN = "demo_dwd.dwd_lending_loan_df"
BORROWER = "demo_dwd.dwd_lending_borrower_df"
FALLBACK = "这一步的写法还不能自动翻成中文（原文见详情）"


@pytest.fixture(scope="module")
def catalog() -> reasoning.Catalog:
    inputs = CatalogState(str(ONTOLOGY), semantics=str(SEMANTICS)).inputs()
    return reasoning.Catalog(inputs.document, inputs.semantics)


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]), pending=str(inputs["pending"]))


def _turn(sql, question="客户数", conditions=(), joins=(), statements=(), number=1, block_status="ok"):
    return {"turn": number, "question": question, "today": "2026-12-13", "view": {"sql": sql},
            "block_status": block_status, "tools": [{"name": "search_catalog"}, {"name": "query_catalog"}],
            "block": {"conclusion": "按 verify_status 数", "conditions": list(conditions), "joins": list(joins),
                      "statements": list(statements), "params": ["gender_cd 取全部值"], "pending": [],
                      "check": "错误 0，警告 0"}}


def _rows(view):
    return [row for block in view["blocks"] for row in block["rows"]]


def _row(view, start):
    return next(row for row in _rows(view) if row["s"].startswith(start))


# ------------------------------------------------------------------ the rules


def test_one_table_reads_as_sentences_with_their_sources(catalog) -> None:
    sql = (f"SELECT t.gender_cd, COUNT(*) AS n FROM {INFO} t "
           f"WHERE t.dt = (SELECT MAX(dt) FROM {INFO} WHERE dt <= '20261212') AND t.verify_status = '1' "
           "AND t.register_time IS NOT NULL GROUP BY t.gender_cd ORDER BY n DESC LIMIT 10")
    view = reasoning.build([_turn(sql, "各性别已认证客户数，看前10",
                                  ["t.verify_status = '1' — 目录「范围」", "loan_status = '9' — 注意"])], 1, catalog)
    assert view["blocks"][0]["title"] == "最后一部分（用到：客户主表）"
    assert _row(view, "用截至")["s"] == "用截至 2026 年 12 月 12 日最新的一份数据（今天 12 月 13 日的前一天）"
    status = _row(view, "只算「认证状态」")
    assert status["cat"] == "cat" and "（1）" in status["s"]  # the code value's meaning, the raw value in brackets
    # a WHERE condition the answer never mentioned is still a row: 答案没写依据, never dropped
    assert _row(view, "只算「注册时间」有值的")["cat"] == "none"
    assert _row(view, "只取排在最前的 10 行")["quote"] == [1, "看前10"]
    assert _row(view, "按「性别」分组")["cat"] == "you"
    assert view["blocks"][0]["listed"] == ["性别"]
    # a condition row no piece matched is listed, not lost
    assert view["unmatched"] == ["loan_status = '9' — 注意"]
    # the open question on gender_cd is pending; the number may be used with care
    assert [(u["kind"], u["ref"]) for u in view["unconfirmed"]] == [("question", f"q:{INFO}:q1")]
    assert view["tier"] == "go" and view["counts"] == {"fallback": 0, "lost": 0}


def test_a_join_names_both_sides_and_is_never_taken_as_written(catalog) -> None:
    sql = (f"SELECT SUM(l.principal_amt) AS p FROM {LOAN} l JOIN {INFO} c ON l.customer_id = c.customer_id "
           "WHERE c.gender_cd = 'F'")
    view = reasoning.build([_turn(sql, joins=["l.customer_id = c.customer_id — 两表关联"])], 1, catalog)
    join = _row(view, "用「客户号」把")
    assert join["s"] == "用「客户号」把「dwd_lending_loan_df（目录未起中文名）」和「客户主表」对上"
    assert join["cat"] == "maybe" and join["strength"] == "weak"


def test_row_number_dedup_is_one_row_in_the_part_that_reads_the_result(catalog) -> None:
    sql = (f"WITH x AS (SELECT l.loan_no, l.principal_amt, ROW_NUMBER() OVER (PARTITION BY l.loan_no "
           f"ORDER BY l.dt DESC) AS rn FROM {LOAN} l) SELECT SUM(x.principal_amt) AS p FROM x WHERE x.rn = 1")
    view = reasoning.build([_turn(sql)], 1, catalog)
    assert [b["title"] for b in view["blocks"]] == ["第 1 部分（用到：dwd_lending_loan_df（目录未起中文名））",
                                                   "最后一部分（用到：第 1 部分的结果）"]
    assert _row(view, "每个「借据号」只留一条")
    assert not any("排序号" in row["s"] for row in _rows(view))


def test_union_branches_are_labelled(catalog) -> None:
    sql = (f"SELECT customer_id FROM {INFO} WHERE gender_cd = 'F' UNION ALL "
           f"SELECT customer_id FROM {BORROWER} WHERE gender_cd = 'M'")
    view = reasoning.build([_turn(sql)], 1, catalog)
    assert view["blocks"][0]["title"].endswith("，分 2 段算再合在一起")
    assert [row["branch_label"] for row in _rows(view)] == ["第 1 段", "第 2 段"]
    # an inferred grain on a table the answer read is pending too
    assert f"grain:{BORROWER}" in [u["ref"] for u in view["unconfirmed"]]


def test_what_no_template_takes_falls_back_on_its_own_row(catalog) -> None:
    view = reasoning.build([_turn(f"SELECT SUM(l.principal_amt * l.penalty_amt) AS p FROM {LOAN} l")], 1, catalog)
    assert [row["s"] for row in _rows(view)] == [FALLBACK] and view["counts"]["fallback"] == 1


def test_a_placeholder_with_an_assumed_value_may_be_used_once_confirmed(catalog) -> None:
    sql = f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.loan_status = /* 待确认：哪个状态算逾期 */ '2'"
    view = reasoning.build([_turn(sql)], 1, catalog)
    assert view["tier"] == "go"
    (item,) = [u for u in view["unconfirmed"] if u["kind"] == "tentative"]
    assert item["name"] == "借据状态" and "overdue" in item["text"]


def test_a_placeholder_stops_the_number_and_no_sql_has_no_view(catalog) -> None:
    view = reasoning.build([_turn(f"SELECT COUNT(*) FROM {INFO} t WHERE t.customer_id IN ('待确认')")], 1, catalog)
    assert view["tier"] == "stop"
    assert reasoning.build([_turn("SELEC garbage FROM")], 1, catalog) is None
    assert reasoning.build([{**_turn("x"), "view": {}}], 1, catalog) is None


def test_a_statement_with_its_expression_is_quoted_as_the_askers_words(catalog) -> None:
    statement = {"turn": 1, "quote": "只看女性", "expr": "c.gender_cd = 'F'", "topic": 1, "tables": []}
    view = reasoning.build([_turn(f"SELECT COUNT(*) AS n FROM {INFO} c WHERE c.gender_cd = 'F'",
                                  statements=[statement])], 1, catalog)
    assert _row(view, "只算「性别」")["quote"] == [1, "只看女性"]


# ------------------------------------------------------------------ recorded with the turn, verdicts


def test_a_finished_answer_keeps_its_view_and_the_checklist_answers(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    read = service.reasoning(conv.id, run.id)
    view = read["reasoning"]
    assert read["turn"] == 1 and not read["pending"] and view["format"] == reasoning.FORMAT
    assert view["blocks"] and view["question"] == "客户数"
    ref = f"q:{INFO}:q1"
    view["unconfirmed"].append({"kind": "question", "ref": ref, "name": "性别", "table": INFO, "question": "q1",
                                "text": "（测试）"})  # make sure there is an item to answer
    with pytest.raises(AskError) as refused:
        service.verdict(conv.id, run.id, ref, "ok")  # a question takes answer or unsure
    assert refused.value.status == 400
    with pytest.raises(AskError) as gone:
        service.verdict(conv.id, run.id, "q:nope:q9", "unsure")
    assert gone.value.status == 404
    service.verdict(conv.id, run.id, ref, "unsure")
    kept = service.verdict(conv.id, run.id, ref, "answer", note="按客户号唯一")["verdicts"][ref]
    assert kept["verdict"] == "answer" and kept["note"] == "按客户号唯一" and kept["catalog_version"]
    again = _service(state, Store(tmp_path / "s"))  # kept across a restart, newest wins
    assert again.reasoning(conv.id, run.id)["verdicts"][ref]["verdict"] == "answer"
    challenged = again.challenged()
    assert challenged["total"] == 1 and challenged["items"][0]["counts"] == {"answer": 1}
    assert challenged["items"][0]["entries"][0]["catalog"] in ("same", "changed", "gone")


def test_the_aggregate_says_when_the_catalog_text_changed(state, inputs, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    record = conv.turns[0]
    item = {"kind": "question", "ref": f"q:{INFO}:q1", "name": "性别", "table": INFO, "question": "q1"}
    path = next(p for p in inputs["semantics"].glob("*.json") if p.name.startswith(INFO))
    document = json.loads(path.read_text(encoding="utf-8"))
    item["text"] = document["summary"]["questions"][0]["text"]
    record["reasoning"]["unconfirmed"].append(item)
    service.verdict(conv.id, run.id, item["ref"], "unsure")
    assert service.challenged()["items"][0]["entries"][0]["catalog"] == "same"
    # only the table's semantics document is rewritten: the ontology (catalog version) is the same
    document["summary"]["questions"][0]["text"] = "改过的问题"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    entry = service.challenged()["items"][0]["entries"][0]
    assert entry["catalog"] == "changed" and entry["text_now"] == "改过的问题"
    document["summary"]["questions"] = []
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    assert service.challenged()["items"][0]["entries"][0]["catalog"] == "gone"
    # deleted conversations leave the aggregate (trash); moved back by hand they come back
    service.delete(conv.id)
    assert service.challenged()["total"] == 0
    from scope_lineage_service.ask.store import TRASH
    trashed = next((tmp_path / "s" / TRASH).glob("*.json"))
    shutil.move(str(trashed), str(tmp_path / "s" / trashed.name))
    assert _service(state, Store(tmp_path / "s")).challenged()["total"] == 1


def test_without_semantics_the_catalog_cannot_be_compared() -> None:
    assert reasoning.catalog_text(None, f"q:{INFO}:q1") == ("not_loaded", None)
    assert reasoning.catalog_text({}, f"grain:{INFO}") == ("not_loaded", None)


def test_the_endpoints_and_the_remote_rule(state, tmp_path) -> None:
    service = _service(state, Store(tmp_path / "s"))
    conv, run = _ask(service, "客户数")
    httpd = make_server(state, port=0, quiet=True, ask=service)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    try:
        status, _, body = _request(httpd, "GET", f"/api/ask/reasoning?conversation={conv.id}&run={run.id}")
        assert status == 200 and json.loads(body)["reasoning"]["blocks"]
        assert _request(httpd, "GET", "/api/ask/challenged")[0] == 200
        status, _, _ = _request(httpd, "POST", "/api/ask/verdict", json.dumps(
            {"conversation": conv.id, "run": run.id, "ref": "nope", "verdict": "unsure"}).encode(),
            {"Content-Type": "application/json"})
        assert status == 404
    finally:
        httpd.shutdown()
        httpd.server_close()
    remote = make_server(state, port=0, quiet=True, ask=service, allow_hosts=["box.example"])
    threading.Thread(target=remote.serve_forever, args=(0.05,), daemon=True).start()
    try:
        assert _request(remote, "GET", f"/api/ask/reasoning?conversation={conv.id}&run={run.id}")[0] == 403
        assert _request(remote, "GET", "/api/ask/challenged")[0] == 403
        assert _request(remote, "POST", "/api/ask/verdict", b"{}", {"Content-Type": "application/json"})[0] == 403
    finally:
        remote.shutdown()
        remote.server_close()


# ------------------------------------------------------------------ the prototype's constructed cases (test_e2e)

DT = f"c.dt = (SELECT MAX(dt) FROM {INFO} WHERE dt <= '20261130')"
CASES = {
    "count_forms": ("每个性别有几个客户、几条记录",
                    f"SELECT c.gender_cd, COUNT(DISTINCT c.customer_id) AS n_c, COUNT(*) AS n_rows FROM {INFO} c WHERE {DT} GROUP BY c.gender_cd",
                    (), lambda rows: "算「不重复的客户号个数」" in rows and "算「行数」" in rows),
    "in_sub": ("只看有逾期借据的客户",
               f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND c.customer_id IN (SELECT l.customer_id FROM {LOAN} l WHERE l.loan_status = '9')",
               (), lambda rows: any("在这份名单里的" in s for s in rows)),
    "having": ("客户超过 10 个的性别",
               f"SELECT c.gender_cd, COUNT(*) AS n FROM {INFO} c WHERE {DT} GROUP BY c.gender_cd HAVING COUNT(*) > 10",
               (), lambda rows: any(s.startswith("汇总后只留") and "10" in s for s in rows)),
    "not_like": ("客户号不以 T 开头的",
                 f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND c.customer_id NOT LIKE 'T%'",
                 (), lambda rows: "排除「客户号」以「T」开头的" in rows),
    "offset": ("第 21 到 30 名",
               f"SELECT c.gender_cd, COUNT(*) AS n FROM {INFO} c WHERE {DT} GROUP BY c.gender_cd ORDER BY n DESC LIMIT 10 OFFSET 20",
               (), lambda rows: "跳过排在最前的 20 行，再取 10 行" in rows),
    "window_share": ("各性别占比",
                     f"SELECT c.gender_cd, COUNT(*) / SUM(COUNT(*)) OVER () AS share FROM {INFO} c WHERE {DT} GROUP BY c.gender_cd",
                     (), lambda rows: rows.count(FALLBACK) == 1 and not any("排序号" in s for s in rows)),
    "not_exists": ("没有借据的客户",
                   f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND NOT EXISTS (SELECT 1 FROM {LOAN} l WHERE l.customer_id = c.customer_id AND l.loan_status = '9')",
                   (), lambda rows: rows.count(FALLBACK) == 1 and not any("借据" in s for s in rows)),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_constructed_cases(catalog, name) -> None:
    question, sql, conditions, check = CASES[name]
    view = reasoning.build([_turn(sql, question, conditions)], 1, catalog)
    rows = [row["s"] for row in _rows(view)]
    assert check(rows), rows
    assert view["counts"]["lost"] == 0


# the equality test: the answer's condition counts as written only when it is the same condition
EQUAL = {
    "opposite": ("c.verify_status <> '1'", "verify_status = '1' — 目录「范围」", False),
    "negated": ("c.verify_status = '1'", "不加 verify_status = '1' 的限制 — 注意", False),
    "either": ("c.verify_status = '1'", "verify_status = '1' 或 verify_status = '0' 都保留 — 注意", False),
    "changed": ("c.verify_status = '1'", "原先 verify_status = '1'，本轮改为 verify_status = '0' — 注意", False),
    "other_value": ("c.verify_status = '1'", "verify_status = '0' — 注意", False),
    "same": ("c.verify_status = '1'", "verify_status = '1' — 目录「范围」", True),
    "tentative": ("c.verify_status = '1'", "verify_status = '1' — 暂定，目录没有说明", None),
}


@pytest.mark.parametrize("name", sorted(EQUAL))
def test_a_condition_is_written_only_when_it_is_the_same(catalog, name) -> None:
    where, condition, written = EQUAL[name]
    view = reasoning.build([_turn(f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND {where}", "看客户数", [condition])], 1, catalog)
    row = next(r for r in _rows(view) if "认证状态" in r["s"])
    if written is None:
        assert row["cat"] == "tent"  # the answer itself says it is provisional
        assert any(u["kind"] == "tentative" for u in view["unconfirmed"])
    else:
        assert (row["cat"] == "cat") is written, row


def test_the_askers_dont_care_is_not_quoted_as_asking_for_it(catalog) -> None:
    view = reasoning.build([_turn(f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND c.verify_status = '1'",
                                  "认证状态不用管，看客户数")], 1, catalog)
    assert next(r for r in _rows(view) if "认证状态" in r["s"])["quote"] is None


def test_a_row_number_inside_a_case_falls_back_and_is_not_counted_twice(catalog) -> None:
    sql = (f"WITH x AS (SELECT l.loan_no, CASE WHEN l.loan_no IS NULL THEN 1 ELSE ROW_NUMBER() OVER "
           f"(PARTITION BY l.loan_no ORDER BY l.dt DESC) END AS rn FROM {LOAN} l) SELECT COUNT(*) AS n FROM x WHERE x.rn = 1")
    view = reasoning.build([_turn(sql)], 1, catalog)
    assert FALLBACK in [row["s"] for row in _rows(view)]
    assert view["counts"]["lost"] == 0


def test_a_where_column_named_like_its_select_alias_stays_the_source_column(catalog) -> None:
    # sqlglot's qualify expands a WHERE column into a same-named SELECT alias; Spark never does
    sql = (f"WITH s AS (SELECT MAX(dt) AS dt FROM {INFO} WHERE dt <= '20261130') "
           f"SELECT COUNT(*) AS n FROM {INFO} c JOIN s ON c.dt = s.dt")
    view = reasoning.build([_turn(sql)], 1, catalog)
    rows = _rows(view)
    assert FALLBACK not in [row["s"] for row in rows]
    assert not any(piece.startswith("MAX(") and "<=" in piece for row in rows for piece in row["sql"])
    assert any(piece.endswith("dt <= '20261130'") for row in rows for piece in row["sql"])
    assert view["counts"]["lost"] == 0


# Shapes real answers fell back on before these templates existed; each shape below
# is written on the demo catalog
L_DT = f"l.dt = (SELECT MAX(dt) FROM {LOAN} WHERE dt <= '20261130')"
SHAPES = {
    "case_sum": (f"SELECT SUM(CASE WHEN l.loan_status = '2' THEN l.principal_amt ELSE 0 END) AS p FROM {LOAN} l WHERE {L_DT}",
                 "算「本金」合计，只加「借据状态」等于「overdue」（2）的"),
    "if_sum": (f"SELECT SUM(IF(l.loan_status = '2', l.principal_amt, 0)) AS p FROM {LOAN} l WHERE {L_DT}",
               "算「本金」合计，只加「借据状态」等于「overdue」（2）的"),
    "case_count_rows": (f"SELECT SUM(CASE WHEN l.loan_status = '2' THEN 1 ELSE 0 END) AS n FROM {LOAN} l WHERE {L_DT}",
                        "算行数，只数「借据状态」等于「overdue」（2）的"),
    "count_case": (f"SELECT COUNT(CASE WHEN l.loan_status IN ('2', '3') AND l.principal_amt > 0 THEN 1 END) AS n FROM {LOAN} l WHERE {L_DT}",
                   "算行数，只数「借据状态」是「overdue」（2）、「settled」（3）之一且「本金」大于 0 的"),
    "count_distinct_case": (f"SELECT COUNT(DISTINCT CASE WHEN l.loan_status = '2' THEN l.loan_no END) AS n FROM {LOAN} l WHERE {L_DT}",
                            "算不重复的「借据号」个数，只数「借据状态」等于「overdue」（2）的"),
    "count_one": (f"SELECT COUNT(1) AS n FROM {LOAN} l WHERE {L_DT}", "算「行数」"),
    "or": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE {L_DT} AND (l.loan_status <> '3' OR l.loan_status IS NULL)",
           "只算满足下面任一种的：「借据状态」不等于「settled」（3）；或「借据状态」为空"),
    "or_of_ands": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE {L_DT} AND ((l.loan_status = '2' AND l.principal_amt > 0) "
                   f"OR (NOT l.loan_status IN ('1', '3')))",
                   "只算满足下面任一种的：「借据状态」等于「overdue」（2）且「本金」大于 0；或「借据状态」不是「normal」（1）、「settled」（3）"),
    "latest_in": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt IN (SELECT MAX(dt) FROM {LOAN} WHERE dt <= '20261130')",
                  "用截至 2026 年 11 月 30 日最新的一份数据"),
    "latest_more": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt = (SELECT MAX(dt) FROM {LOAN} WHERE dt <= '20261130' AND loan_status = '1')",
                    "用截至 2026 年 11 月 30 日、有「借据状态」等于「normal」（1）的行的最新一天的数据"),
    "latest_per_group": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt IN (SELECT MAX(dt) FROM {LOAN} WHERE dt <= '20261130' GROUP BY loan_status)",
                         "只算「dt」是各「借据状态」截至 2026 年 11 月 30 日的最新一天之一的"),
    "substring_compare": (f"SELECT COUNT(*) AS n FROM {INFO} c WHERE {DT} AND SUBSTRING(c.register_time, 1, 10) <= '2026-10-31'",
                          "只算「注册时间」的前 10 位不晚于 2026 年 10 月 31 日 的"),
    "negate": (f"SELECT -SUM(l.penalty_amt) AS p FROM {LOAN} l WHERE {L_DT}", "算「逾期罚息合计」，取负数"),
    "group_coalesce": (f"SELECT COALESCE(c.gender_cd, '未知') AS g, COUNT(*) AS n FROM {INFO} c WHERE {DT} GROUP BY COALESCE(c.gender_cd, '未知')",
                       "按「性别」分组（空值记作「未知」）"),
    "paren_literal": (f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE {L_DT} AND l.loan_status <> ('2')",
                      "只算「借据状态」不等于「overdue」（2）的"),
}


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_the_shapes_w0_fell_back_on_read_as_sentences(catalog, name) -> None:
    sql, sentence = SHAPES[name]
    view = reasoning.build([_turn(sql)], 1, catalog)
    rows = [row["s"] for row in _rows(view)]
    assert sentence in rows, rows
    assert FALLBACK not in rows and view["counts"]["fallback"] == 0 and view["counts"]["lost"] == 0


@pytest.mark.parametrize("sql", [
    # a condition inside the aggregate that no template takes, and a value the aggregate cannot name
    f"SELECT SUM(CASE WHEN l.loan_status LIKE '%2%' OR UPPER(l.loan_no) = 'X' THEN 1 ELSE 0 END) AS n FROM {LOAN} l",
    f"SELECT SUM(CASE WHEN l.loan_status = '2' THEN l.principal_amt * 2 ELSE 0 END) AS n FROM {LOAN} l",
    f"SELECT SUM(CASE WHEN l.loan_status = '2' THEN l.principal_amt ELSE l.penalty_amt END) AS n FROM {LOAN} l",
    f"SELECT SUM(CASE WHEN l.loan_status = '2' THEN 1 WHEN l.loan_status = '3' THEN 2 ELSE 0 END) AS n FROM {LOAN} l",
    # an OR with one side no template takes
    f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.loan_status = '2' OR UPPER(l.loan_no) = 'X'",
    # a latest-day subquery on another table, or over another column
    f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt IN (SELECT MAX(dt) FROM {INFO})",
    f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt IN (SELECT MAX(loan_no) FROM {LOAN})",
])
def test_a_shape_a_template_cannot_take_whole_still_falls_back(catalog, sql) -> None:
    view = reasoning.build([_turn(sql)], 1, catalog)
    assert view["counts"]["fallback"] >= 1 and view["counts"]["lost"] == 0


def test_a_coalesce_says_the_value_it_fills_in(catalog) -> None:
    sql = f"SELECT COALESCE(c.gender_cd, '未知') AS g, COALESCE(c.verify_status, 0) AS v FROM {INFO} c WHERE {DT}"
    rows = [row["s"] for row in _rows(reasoning.build([_turn(sql)], 1, catalog))]
    assert "「性别」，空值记作「未知」" in rows and "「认证状态」，空值当 0" in rows, rows


def test_a_comment_after_a_condition_is_not_read_as_a_placeholder(catalog) -> None:
    sql = f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.loan_status = '2' /* 待确认：还要不要算 3 */ AND l.dt = '20261130'"
    rows = [row["s"] for row in _rows(reasoning.build([_turn(sql)], 1, catalog))]
    assert any("「借据状态」等于「overdue」（2）" in r for r in rows) and not any("占位" in r for r in rows), rows


def test_max_of_a_column_says_it_takes_the_largest(catalog) -> None:
    sql = f"SELECT MAX(l.dt) AS dt FROM {LOAN} l"
    rows = [row["s"] for row in _rows(reasoning.build([_turn(sql)], 1, catalog))]
    assert "取「dt」的最大值" in rows, rows


def test_a_comment_after_a_constant_is_not_read_into_the_value(catalog) -> None:
    sql = f"SELECT COUNT(*) AS n FROM {LOAN} l WHERE l.dt >= '20261010' /* 分区放宽 30 天 */"
    rows = [row["s"] for row in _rows(reasoning.build([_turn(sql)], 1, catalog))]
    assert not any("/*" in r or "放宽" in r for r in rows), rows
