"""``check-sql``: a SUM over a table whose rows repeat one figure.

The demo's borrower table gets a second grain column here, ``quota_group``: one borrower has a
row per group. ``repeats_over`` on the credit limit says the rows that differ only in the group
store one and the same limit, so adding them counts it once a group. Without the key nobody
knows, and the check may at most say so.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.render.catalog_sql_check import check_sql, render_check_sql_text
from scope_lineage.scope.query_facts import query_facts

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
BORROWER = "demo_dwd.dwd_lending_borrower_df"
REPAYMENT = "demo_dwd.dwd_lending_repayment_di"
DAY = "b.dt = '2024-01-31'"
REPEATED, UNCHECKED = "measure_repeated", "measure_repeat_unchecked"


def _document(**measure) -> dict:
    """The demo with the borrower table one row a borrower and group; ``measure`` is added to
    the binding of the credit limit."""
    document = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    rep = _rep(document)
    rep["bindings"].append({"column": "quota_group", "to": "attribute", "ref": "attr:customer.gender"})
    rep["grain"]["extra"] = ["quota_group"]
    _binding(document, "credit_limit").update(measure)
    return document


def _rep(document: dict) -> dict:
    return next(r for r in document["representations"] if r["table"] == BORROWER)


def _binding(document: dict, column: str) -> dict:
    return next(b for b in _rep(document)["bindings"] if b["column"] == column)


@pytest.fixture(scope="module")
def known() -> dict:
    return _document(repeats_over=["QUOTA_GROUP"])


@pytest.fixture(scope="module")
def unknown() -> dict:
    return _document()


def _found(document: dict, sql: str) -> list[str]:
    result = check_sql(document, query_facts(sql))
    return [f["rule"] for f in result["findings"] if f["rule"] in (REPEATED, UNCHECKED)]


# ------------------------------------------------- the catalog says the rows repeat


def test_adding_up_the_repeats_is_a_warning_that_names_the_column(known: dict) -> None:
    result = check_sql(known, query_facts(f"SELECT SUM(b.credit_limit) FROM {BORROWER} b WHERE {DAY}"))
    (finding,) = [f for f in result["findings"] if f["rule"] == REPEATED]
    assert finding["severity"] == "warning"
    assert (finding["table"], finding["column"]) == (BORROWER, "credit_limit")
    assert finding["catalog"] == {"repeats_over": ["quota_group"], "grain": ["customer_id", "quota_group"]}
    assert "quota_group" in finding["message"] and "同一笔数" in finding["message"]
    assert "SUM(b.credit_limit)" in finding["message"]
    assert "警告 [measure_repeated]" in render_check_sql_text(result)


@pytest.mark.parametrize("sql", [
    "SELECT b.customer_id, SUM(b.credit_limit) FROM {t} b WHERE {day} GROUP BY b.customer_id",
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group IN ('A', 'B')",
    "WITH x AS (SELECT * FROM {t} b WHERE {day}) SELECT SUM(x.credit_limit) FROM x",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.quota_group, b.credit_limit FROM {t} b WHERE {day}) x",
    # leaving the group out of a subquery removes no row
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.credit_limit FROM {t} b WHERE {day}) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.credit_limit FROM {t} b WHERE {day}"
    " UNION ALL SELECT b.customer_id, b.credit_limit FROM {t} b WHERE b.dt = '2024-01-30') x",
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT * FROM {t} b WHERE {day}) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.customer_id, b.quota_group, b.credit_limit"
    " FROM {t} b WHERE {day}) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.quota_group, b.credit_limit FROM {t} b"
    " WHERE {day} GROUP BY b.customer_id, b.quota_group, b.credit_limit) x",
])
def test_the_repeats_are_still_added_up(known: dict, sql: str) -> None:
    assert _found(known, sql.format(t=BORROWER, day=DAY)) == [REPEATED]


@pytest.mark.parametrize("sql", [
    # held to one group, or kept apart by it
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group = 'A'",
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group IN ('A')",
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group = (SELECT MIN(g.code) FROM demo_dim.g g)",
    "SELECT SUM(CASE WHEN b.quota_group = 'A' THEN b.credit_limit END) FROM {t} b WHERE {day}",
    "SELECT b.quota_group, SUM(b.credit_limit) FROM {t} b WHERE {day} GROUP BY b.quota_group",
    "WITH x AS (SELECT * FROM {t} b WHERE {day} AND b.quota_group = 'A') SELECT SUM(x.credit_limit) FROM x",
    # reduced to one row a borrower first
    "SELECT SUM(x.lim) FROM (SELECT b.customer_id, MAX(b.credit_limit) AS lim FROM {t} b WHERE {day}"
    " GROUP BY b.customer_id) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.credit_limit FROM {t} b WHERE {day}"
    " GROUP BY b.customer_id, b.credit_limit) x",
    # a DISTINCT without the group leaves one row a borrower too
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.customer_id, b.credit_limit FROM {t} b WHERE {day}) x",
    "SELECT SUM(y.credit_limit) FROM (SELECT DISTINCT * FROM (SELECT b.customer_id, b.credit_limit FROM {t} b"
    " WHERE {day}) x) y",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.credit_limit FROM {t} b WHERE {day}"
    " UNION SELECT b.customer_id, b.credit_limit FROM {t} b WHERE b.dt = '2024-01-30') x",
    # nothing is added up
    "SELECT MAX(b.credit_limit) FROM {t} b WHERE {day}",
    "SELECT b.customer_id, b.credit_limit FROM {t} b WHERE {day}",
    "SELECT SUM(DISTINCT b.credit_limit) FROM {t} b WHERE {day}",
    "SELECT COUNT(DISTINCT b.customer_id) FROM {t} b WHERE {day}",
])
def test_a_query_that_counts_the_figure_once_is_silent(known: dict, sql: str) -> None:
    assert _found(known, sql.format(t=BORROWER, day=DAY)) == []


@pytest.mark.parametrize("sql", [
    # numbered before the DISTINCT, so every row is a different one
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.customer_id, b.credit_limit, ROW_NUMBER() OVER"
    " (PARTITION BY b.customer_id ORDER BY b.quota_group) AS rn FROM {t} b WHERE {day}) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT b.customer_id, b.credit_limit, ROW_NUMBER() OVER"
    " (PARTITION BY b.customer_id ORDER BY b.quota_group) AS rn FROM {t} b WHERE {day}) x WHERE x.rn = 1",
    "SELECT SUM(b.credit_limit) FROM {t} b JOIN demo_dim.g g ON g.code = b.quota_group WHERE {day}",
    "SELECT SUBSTR(b.quota_group, 1, 1), SUM(b.credit_limit) FROM {t} b WHERE {day}"
    " GROUP BY SUBSTR(b.quota_group, 1, 1)",
])
def test_what_cannot_be_settled_is_a_note_not_a_warning(known: dict, sql: str) -> None:
    assert _found(known, sql.format(t=BORROWER, day=DAY)) == [UNCHECKED]


def test_every_listed_column_has_to_be_settled() -> None:
    document = _document(repeats_over=["quota_group", "gender_cd"])
    one = f"SELECT SUM(b.credit_limit) FROM {BORROWER} b WHERE {DAY} AND b.quota_group = 'A'"
    (finding,) = [f for f in check_sql(document, query_facts(one))["findings"] if f["rule"] == REPEATED]
    assert "gender_cd" in finding["message"] and "把 quota_group" not in finding["message"]
    assert _found(document, one + " AND b.gender_cd = 'F'") == []


# ------------------------------------------------------- the catalog says nothing


def test_an_unstated_measure_is_one_note_that_says_what_a_row_is(unknown: dict) -> None:
    sql = f"SELECT SUM(b.credit_limit), SUM(b.credit_limit) / 2 FROM {BORROWER} b WHERE {DAY}"
    (finding,) = [f for f in check_sql(unknown, query_facts(sql))["findings"]
                  if f["rule"] in (REPEATED, UNCHECKED)]
    assert (finding["rule"], finding["severity"]) == (UNCHECKED, "info")
    assert "一行是 customer_id、quota_group" in finding["message"]
    assert "材料没有确认过" in finding["message"]


def test_the_note_gives_the_other_way_to_add_up(unknown: dict) -> None:
    """Saying "it may repeat" leaves the asker with one number that may be wrong: the note hands
    over the statement that counts each figure once, to stand beside the plain SUM."""
    (finding,) = [f for f in check_sql(unknown, query_facts(SUM))["findings"] if f["rule"] == UNCHECKED]

    assert "两段 SQL" in finding["message"]
    assert "GROUP BY customer_id" in finding["message"] and "MAX(credit_limit)" in finding["message"]
    assert "MIN 和 MAX 不相等" in finding["message"]  # how the data settles it
    assert finding["catalog"]["keys"] == ["customer_id"]


def test_the_other_way_to_add_up_is_itself_silent(unknown: dict) -> None:
    other = (f"SELECT SUM(x.hi), SUM(CASE WHEN x.lo <> x.hi THEN 1 ELSE 0 END) FROM (SELECT b.customer_id,"
             f" MAX(b.credit_limit) AS hi, MIN(b.credit_limit) AS lo FROM {BORROWER} b WHERE {DAY}"
             " GROUP BY b.customer_id) x")
    assert _found(unknown, other) == []


def test_a_long_grain_is_cut_in_the_message_and_whole_in_the_finding() -> None:
    document = _document()
    names = [f"kind_{n}" for n in range(9)]
    for name in names:
        _rep(document)["bindings"].append({"column": name, "to": "attribute", "ref": "attr:customer.gender"})
    _rep(document)["grain"]["extra"] = names
    (finding,) = [f for f in check_sql(document, query_facts(SUM))["findings"] if f["rule"] == UNCHECKED]

    assert finding["catalog"]["open"] == names
    assert "kind_5 等 9 列" in finding["message"] and "kind_8" not in finding["message"]


@pytest.mark.parametrize("sql", [
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group = 'A'",
    # the writer has dealt with the column: nothing to remind of
    "SELECT SUM(b.credit_limit) FROM {t} b WHERE {day} AND b.quota_group IN ('A', 'B')",
    "SELECT b.quota_group, SUM(b.credit_limit) FROM {t} b WHERE {day} GROUP BY b.quota_group",
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.customer_id, b.credit_limit FROM {t} b WHERE {day}) x",
    "SELECT COUNT(b.credit_limit) FROM {t} b WHERE {day}",
])
def test_the_note_is_left_out_when_the_column_is_dealt_with(unknown: dict, sql: str) -> None:
    assert _found(unknown, sql.format(t=BORROWER, day=DAY)) == []


SUM = f"SELECT SUM(b.credit_limit) FROM {BORROWER} b WHERE {DAY}"


def _without(change) -> dict:
    document = _document()
    change(document)
    return document


@pytest.mark.parametrize("change", [
    lambda d: _rep(d)["grain"].update(extra=[]),  # one row a borrower
    lambda d: _rep(d)["grain"].update(identifiers=[]),  # a row is no finer than an object
    lambda d: _binding(d, "quota_group").update(to="technical"),
    lambda d: _binding(d, "quota_group").update(time_role="event_time"),
    lambda d: _binding(d, "quota_group").update(ref="attr:customer.registered_at"),  # a time
    lambda d: _binding(d, "quota_group").update(ref="attr:loan.principal"),  # an amount: no breakdown
    lambda d: (_binding(d, "credit_limit").update(repeats_over=[]),  # known: repeats over nothing
               _rep(d)["grain"].update(source="proven")),
    lambda d: _attribute(d, "attr:borrower.credit_limit").update(additivity="additive"),
    lambda d: _attribute(d, "attr:borrower.credit_limit").update(additivity="semi_additive"),
    lambda d: d["metrics"].append({"id": "metric:limit", "name": "授信总额", "on": "role:borrower",
                                   "measure": "attr:borrower.credit_limit", "aggregation": "sum",
                                   "status": "confirmed"}),
])
def test_the_note_is_left_out_when_the_catalog_settles_it(change) -> None:
    assert _found(_without(change), SUM) == []


@pytest.mark.parametrize("source, uniqueness, doubted", [
    ("inferred", None, True),
    ("declared", "untested", True),
    ("proven", "duplicates", True),  # what was measured outweighs what was read off the SQL
    ("proven", "keys_null", True),
    ("inferred", "unique", False),
    ("proven", "untested", False),
])
def test_repeats_over_nothing_is_only_as_good_as_the_grain(source, uniqueness, doubted) -> None:
    document = _document(repeats_over=[], status="drafted")
    _rep(document)["grain"]["source"] = source
    if uniqueness:
        document.setdefault("evidence", {}).setdefault("representations", {}).setdefault(BORROWER, {})[
            "key_uniqueness"] = {"columns": ["customer_id", "quota_group"], "status": uniqueness}
    assert _found(document, SUM) == ([UNCHECKED] if doubted else [])


def test_repeats_over_nothing_that_somebody_confirmed_is_taken_as_said() -> None:
    document = _document(repeats_over=[], status="confirmed")
    _rep(document)["grain"]["source"] = "inferred"
    assert _found(document, SUM) == []


def test_a_drafted_additivity_is_a_guess_and_settles_nothing() -> None:
    document = _without(lambda d: _attribute(d, "attr:borrower.credit_limit").update(
        additivity="additive", status="drafted"))
    assert _found(document, SUM) == [UNCHECKED]


def _attribute(document: dict, attribute_id: str) -> dict:
    return next(a for c in document["concepts"] for a in c["attributes"] if a["id"] == attribute_id)


@pytest.mark.parametrize("measure, rule", [({"repeats_over": ["quota_group"]}, REPEATED), ({}, UNCHECKED)])
def test_a_table_the_catalog_spells_in_capitals_is_judged_the_same(measure: dict, rule: str) -> None:
    document = _document(**measure)
    _rep(document)["table"] = BORROWER.upper()
    assert _found(document, SUM) == [rule]


def test_the_demo_without_the_key_reports_nothing_new() -> None:
    document = json.loads(ONTOLOGY.read_text(encoding="utf-8"))
    before = copy.deepcopy(document)
    assert _found(document, SUM) == []
    assert _found(document, f"SELECT r.customer_id, SUM(r.repay_amt) FROM {REPAYMENT} r GROUP BY r.customer_id") == []
    assert document == before


# ------------------------------------------------- the data shows the row key repeats


def _measured(status: str = "duplicates", groups: int = 1200, **measure) -> dict:
    """One row a borrower, says the catalog, and the platform counted ``groups`` borrowers
    with more than one."""
    document = _document(**measure)
    _rep(document)["grain"]["extra"] = []
    document.setdefault("evidence", {}).setdefault("representations", {}).setdefault(BORROWER, {})[
        "key_uniqueness"] = {"columns": ["customer_id"], "status": status, "duplicate_groups": groups,
                             "covers": "whole_table", "premise": "snapshot", "as_of": "20240131", "partitions": {}}
    return document


def test_a_row_key_the_data_repeats_is_told_with_both_readings() -> None:
    (finding,) = [f for f in check_sql(_measured(), query_facts(SUM))["findings"] if f["rule"] == UNCHECKED]
    message = finding["message"]

    assert finding["severity"] == "info"
    assert finding["catalog"] == {"open": [], "keys": ["customer_id"], "duplicate_groups": 1200,
                                  "grain": ["customer_id"]}
    assert "customer_id" in message and "1200 组" in message and "20240131" in message
    # a grain that lacks a column makes the plain SUM right, and one row a key too low
    assert "粒度漏了一列" in message and "每键取一行会少算" in message
    assert "两段 SQL" in message and "GROUP BY customer_id" in message and "MIN 和 MAX 不相等" in message


@pytest.mark.parametrize("sql", [
    "SELECT b.gender_cd, SUM(b.credit_limit) FROM {t} b WHERE {day} GROUP BY b.gender_cd",
    "WITH x AS (SELECT b.credit_limit FROM {t} b WHERE {day}) SELECT SUM(x.credit_limit) FROM x",
    "WITH x AS (SELECT * FROM {t} b WHERE {day}) SELECT SUM(x.credit_limit) FROM x",
])
def test_a_repeated_row_key_is_told_wherever_the_rows_arrive_as_they_are(sql: str) -> None:
    assert _found(_measured(), sql.format(t=BORROWER, day=DAY)) == [UNCHECKED]


@pytest.mark.parametrize("sql", [
    "SELECT SUM(x.hi) FROM (SELECT b.customer_id, MAX(b.credit_limit) AS hi FROM {t} b WHERE {day}"
    " GROUP BY b.customer_id) x",
    "SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.customer_id, b.credit_limit FROM {t} b WHERE {day}) x",
    "SELECT MAX(b.credit_limit), COUNT(*) FROM {t} b WHERE {day}",
])
def test_a_query_that_reduced_the_rows_hears_nothing_of_the_key(sql: str) -> None:
    assert _found(_measured(), sql.format(t=BORROWER, day=DAY)) == []


@pytest.mark.parametrize("document", [
    _measured("unique", 0),
    _measured("untested", 0),
    _measured("keys_null", 900),  # rows without a key fall into one group: no proof of a repeat
    _measured(repeats_over=[], status="confirmed"),
])
def test_only_a_measured_repeat_nobody_settled_is_told(document: dict) -> None:
    assert _found(document, SUM) == []


def test_a_breakdown_and_a_repeated_key_make_one_note() -> None:
    document = _measured()
    _rep(document)["grain"]["extra"] = ["quota_group"]
    document["evidence"]["representations"][BORROWER]["key_uniqueness"]["columns"] = ["customer_id", "quota_group"]
    (finding,) = [f for f in check_sql(document, query_facts(SUM))["findings"] if f["rule"] == UNCHECKED]

    assert finding["catalog"]["open"] == ["quota_group"] and finding["catalog"]["duplicate_groups"] == 1200
    assert "把不同 quota_group 的行加在一起" in finding["message"] and "1200 组" in finding["message"]


# One row a key was kept: right when a figure is stored twice, too low when the grain lacks a column.
KEPT_ONE = ("SELECT SUM(x.credit_limit) FROM (SELECT b.credit_limit, {rank}() OVER (PARTITION BY {by}"
            " ORDER BY b.gender_cd) AS rn FROM {t} b WHERE {day}) x WHERE x.rn = 1")


@pytest.mark.parametrize("by", ["b.customer_id", "b.dt, b.customer_id"])
def test_one_row_kept_of_a_key_the_data_repeats_is_told(by: str) -> None:
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by=by, t=BORROWER, day=DAY)
    document = _measured()
    _binding(document, "dt")["time_role"] = "partition"  # one partition is read: it tells no rows apart
    (finding,) = [f for f in check_sql(document, query_facts(sql))["findings"] if f["rule"] == UNCHECKED]

    assert finding["severity"] == "info"
    assert finding["catalog"] == {"open": [], "keys": ["customer_id"], "duplicate_groups": 1200,
                                  "kept_one_row": True, "grain": ["customer_id"]}
    assert "每键只取了一行" in finding["message"] and "会少算" in finding["message"]
    assert "两段 SQL" in finding["message"] and "MIN 和 MAX 不相等" in finding["message"]


@pytest.mark.parametrize(("rank", "by"), [
    ("ROW_NUMBER", "b.customer_id, b.quota_group"),  # a column that may tell the rows apart
    ("COUNT", "b.customer_id"),                      # counts, keeps every row
])
def test_a_window_that_does_not_go_by_the_key_alone_is_left_alone(rank: str, by: str) -> None:
    sql = KEPT_ONE.format(rank=rank, by=by, t=BORROWER, day=DAY)
    assert _found(_measured(), sql.replace("COUNT()", "COUNT(*)")) == []


def test_one_row_kept_of_a_key_nobody_saw_repeat_is_left_alone() -> None:
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by="b.customer_id", t=BORROWER, day=DAY)
    assert _found(_measured("unique", 0), sql) == []


def test_the_note_warns_against_merging_what_a_breakdown_keeps_apart() -> None:
    (finding,) = [f for f in check_sql(_document(), query_facts(SUM))["findings"] if f["rule"] == UNCHECKED]

    assert "哪些本来就把数分开" in finding["message"]
    assert "直接相加就对" in finding["message"] and "漏写分开数的列" in finding["message"]


def test_one_row_kept_is_seen_on_a_table_the_catalog_spells_in_capitals() -> None:
    document = _measured()
    _rep(document)["table"] = BORROWER.upper()
    evidence = document["evidence"]["representations"]
    evidence[BORROWER.upper()] = evidence.pop(BORROWER)
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by="b.customer_id", t=BORROWER, day=DAY)

    assert _found(document, SUM) == [UNCHECKED]
    assert _found(document, sql) == [UNCHECKED]


def test_rows_a_union_deduplicated_hear_nothing_of_the_key() -> None:
    branch = f"SELECT b.customer_id, b.credit_limit FROM {BORROWER} b WHERE {DAY}"
    sql = "SELECT SUM(x.credit_limit) FROM ({0} {1} {0}) x"
    assert _found(_measured(), sql.format(branch, "UNION")) == []
    assert _found(_measured(), sql.format(branch, "UNION ALL")) == [UNCHECKED]


# One row kept by another column: it takes that column for the real row key, which nobody measured.
@pytest.mark.parametrize("by", ["b.gender_cd", "b.dt, b.gender_cd"])
def test_one_row_kept_by_another_column_of_a_repeated_key_is_told(by: str) -> None:
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by=by, t=BORROWER, day=DAY)
    document = _measured()
    _binding(document, "dt")["time_role"] = "partition"
    (finding,) = [f for f in check_sql(document, query_facts(sql))["findings"] if f["rule"] == UNCHECKED]

    assert finding["catalog"] == {"open": [], "keys": ["customer_id"], "duplicate_groups": 1200,
                                  "kept_by": ["gender_cd"], "grain": ["customer_id"]}
    assert "按 gender_cd 编号" in finding["message"] and "每键只取了一行" not in finding["message"]
    assert "两段 SQL" in finding["message"] and "GROUP BY customer_id" in finding["message"]


@pytest.mark.parametrize("sql", [
    # numbered by an expression, or reduced another way as well: cannot tell what one row stands for
    KEPT_ONE.format(rank="ROW_NUMBER", by="CONCAT(b.gender_cd, x.n)", t=BORROWER, day=DAY)
    .replace(f"FROM {BORROWER} b WHERE", f"FROM {BORROWER} b JOIN (SELECT COUNT(*) AS n FROM demo_dim.g) x WHERE"),
    f"SELECT SUM(x.credit_limit) FROM (SELECT DISTINCT b.credit_limit, ROW_NUMBER() OVER (PARTITION BY b.gender_cd"
    f" ORDER BY b.dt) AS rn FROM {BORROWER} b WHERE {DAY}) x WHERE x.rn = 1",
])
def test_rows_numbered_by_what_cannot_be_told_are_left_alone(sql: str) -> None:
    assert _found(_measured(), sql) == []


def _asked(about: list, status: str = "open") -> dict:
    """The table's semantics document with one question, as ``check-sql --semantics`` hands it over."""
    return {BORROWER: {"table": BORROWER, "summary": {"questions": [
        {"id": "q1", "text": "一个客户有几行，是各记一部分还是重复？", "about": about, "status": status}]}}}


def _note(document: dict, semantics, sql: str = SUM) -> dict:
    (finding,) = [f for f in check_sql(document, query_facts(sql), semantics)["findings"] if f["rule"] == UNCHECKED]
    return finding


ROW = ["column:customer_id", "column:quota_group"]


@pytest.fixture
def two_open() -> dict:
    """A table whose row key has two columns beside the object that nobody settled."""
    document = _document()
    _rep(document)["bindings"].append({"column": "term_no", "to": "attribute", "ref": "attr:customer.gender"})
    _rep(document)["grain"]["extra"] = ["quota_group", "term_no"]
    return document


@pytest.mark.parametrize("about", [ROW, ["CUSTOMER_ID", "quota_group"], ["summary.row", *ROW]])
def test_a_row_the_material_itself_asks_about_is_not_settled_by_a_columns_name(two_open: dict, about: list) -> None:
    finding = _note(two_open, _asked(about))
    message = finding["message"]

    assert finding["catalog"]["questions"] == ["q1"]
    assert "待确认问题 q1" in message and "两段 SQL 都要给" in message
    assert "全是这样的，直接相加就对" not in message
    # left to put the GROUP BY together, answers dropped the instalment number, or nothing at all
    assert "去掉 quota_group 就是 GROUP BY customer_id、term_no" in message
    assert "去掉 term_no 就是 GROUP BY customer_id、quota_group" in message
    assert "期次这类序号列不能去掉" in message and "一列都不去掉等于直接相加" in message
    assert "再加上本来就把数分开的列" not in message


@pytest.mark.parametrize("semantics", [
    _asked(["summary.row"]),  # names no column: nothing says which one to leave out
    _asked(["column:quota_group"]),  # what its values mean, not how rows are told apart
    _asked(["column:customer_id", "column:gender_cd"]),
    _asked(["rule:r1"]),
    _asked(ROW, status="answered"),
    _asked(ROW, status="set_aside"),
    {BORROWER: {"table": BORROWER, "summary": {}}},
    {}, None,
])
def test_without_such_an_open_question_the_note_is_what_it_was(two_open: dict, semantics) -> None:
    assert _note(two_open, semantics) == _note(two_open, None)
    assert "questions" not in _note(two_open, semantics)["catalog"]


def test_one_open_column_keeps_the_note_as_it_was(unknown: dict) -> None:
    """Leaving the only column out may merge the instalments."""
    assert _note(unknown, _asked(ROW)) == _note(unknown, None)


def test_a_row_key_the_data_repeats_keeps_the_note_as_it_was(two_open: dict) -> None:
    """Its rows are told apart by something the key lacks: one figure a key would lose rows."""
    two_open["evidence"]["representations"][BORROWER]["key_uniqueness"] = {
        **_measured()["evidence"]["representations"][BORROWER]["key_uniqueness"],
        "columns": ["customer_id", "quota_group", "term_no"]}
    asked = _note(two_open, _asked(ROW))
    assert asked == _note(two_open, None) and "1200 组" in asked["message"]


def test_the_note_on_another_row_key_says_only_what_the_catalog_lacks() -> None:
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by="b.gender_cd", t=BORROWER, day=DAY)
    message = _note(_measured(), None, sql)["message"]
    assert "目录没有登记" in message and "没有实测过" not in message


# One row ties two objects of one kind (a loan and the loan it was turned into): the figure may
# belong to either, and the other key's rows repeat it.
@pytest.fixture
def linked() -> dict:
    document = _document()
    rep = _rep(document)
    rep["bindings"][-1:] = [
        {"column": "merged_into_id", "to": "foreign_identifier", "ref": "id:customer_id", "self_reference": True},
        {"column": "src", "to": "technical"}]
    rep["grain"]["extra"] = ["merged_into_id", "src"]
    return document


def test_a_row_that_ties_two_objects_of_one_kind_asks_whose_figure_it_is(linked: dict) -> None:
    finding = _note(linked, None)
    message = finding["message"]

    assert finding["severity"] == "info"
    assert finding["catalog"] == {"open": [], "linked": ["merged_into_id"], "keys": ["merged_into_id", "src"],
                                  "grain": ["customer_id", "merged_into_id", "src"]}
    assert "customer_id" in message and "没有记录" in message and "两段 SQL" in message
    assert "GROUP BY merged_into_id、src" in message and "MIN 和 MAX" in message
    assert "整个行键" in message  # where the answers looked, and found nothing


@pytest.mark.parametrize("sql", [
    f"SELECT b.merged_into_id, SUM(b.credit_limit) FROM {BORROWER} b WHERE {DAY} GROUP BY b.merged_into_id",
    f"SELECT SUM(b.credit_limit) FROM {BORROWER} b WHERE {DAY} AND b.merged_into_id = '7'",
    f"SELECT SUM(x.m) FROM (SELECT b.merged_into_id, MAX(b.credit_limit) AS m FROM {BORROWER} b WHERE {DAY}"
    " GROUP BY b.merged_into_id) x",
    f"SELECT SUM(DISTINCT b.credit_limit) FROM {BORROWER} b WHERE {DAY}",
])
def test_a_query_that_speaks_of_the_other_object_hears_nothing(linked: dict, sql: str) -> None:
    assert _found(linked, sql) == []


def test_a_reference_to_another_kind_of_object_is_left_alone(linked: dict) -> None:
    """Whose figure it is then usually shows: a customer's or a contract's."""
    del _binding(linked, "merged_into_id")["self_reference"]
    assert _found(linked, SUM) == []


def test_a_self_reference_outside_the_row_key_is_left_alone(linked: dict) -> None:
    _rep(linked)["grain"]["extra"] = ["src"]
    assert _found(linked, SUM) == []


@pytest.mark.parametrize("measure", [{"repeats_over": []}, {"repeats_over": ["customer_id"]}])
def test_what_the_catalog_says_of_the_figure_comes_first(linked: dict, measure: dict) -> None:
    _binding(linked, "credit_limit").update(measure)
    found = check_sql(linked, query_facts(SUM))["findings"]
    assert not [f for f in found if "linked" in (f.get("catalog") or {})]


def test_a_column_that_breaks_the_object_down_stays_in_the_grouping(linked: dict) -> None:
    _rep(linked)["bindings"].append({"column": "quota_group", "to": "attribute", "ref": "attr:customer.gender"})
    _rep(linked)["grain"]["extra"].append("quota_group")
    finding = _note(linked, None)
    assert finding["catalog"]["open"] == ["quota_group"]
    assert "GROUP BY merged_into_id、src、quota_group" in finding["message"]


@pytest.mark.parametrize(("by", "told"), [
    ("b.customer_id, b.merged_into_id, b.src", True),  # one row a pair: the other object's rows all stay
    ("b.merged_into_id", False),                       # one row of the other object
    ("b.customer_id", False),                          # cannot tell how many of its rows stay
])
def test_one_row_kept_of_the_whole_key_still_repeats_the_other_objects_figure(linked: dict, by: str, told: bool) -> None:
    sql = KEPT_ONE.format(rank="ROW_NUMBER", by=by, t=BORROWER, day=DAY)
    assert _found(linked, sql) == ([UNCHECKED] if told else [])


def test_a_later_dedup_by_the_other_object_counts(linked: dict) -> None:
    pairs = KEPT_ONE.format(rank="ROW_NUMBER", by="b.customer_id, b.merged_into_id", t=BORROWER, day=DAY)
    inner = pairs[pairs.index("FROM"):]
    assert _found(linked, f"SELECT SUM(y.m) FROM (SELECT MAX(x.credit_limit) AS m {inner} GROUP BY x.src) y") == []
