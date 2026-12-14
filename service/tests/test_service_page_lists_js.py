"""The pure functions of the list, search and question pages, run with node.

The list pages and the question workbench keep their filters in the address; the search
page groups the server's hits and works out where each opens. These are pure functions of
their input, so the round trips and the grouping are checked here without a browser. The
clicking, the arrow keys and what the page draws were checked in a browser (see the
page's verification notes); they are not exercised here. Skipped where node is not on PATH.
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


# ------------------------------------------------------------------ address parameters


def test_param_pairs_repeat_a_key_per_value_and_drop_empty_values() -> None:
    pairs = _run(
        "import { paramPairs } from 'STATIC/dom.js';\n"
        "console.log(JSON.stringify(paramPairs({ domain: ['domain:a', 'domain:b'], text: '',"
        " sort: null, page: 2, view: undefined })));"
    )
    assert pairs == [["domain", "domain:a"], ["domain", "domain:b"], ["page", "2"]]


def test_a_list_state_survives_the_address_round_trip() -> None:
    out = _run(
        "import { readListState, listParams, TABLE_FACETS } from 'STATIC/views/lists.js';\n"
        "import { paramPairs } from 'STATIC/dom.js';\n"
        "const params = new URLSearchParams('domain=domain%3Aa&domain=domain%3Ab&domain=domain%3Aa"
        "&table_kind=core&text=%20x%20&sort=-open&view=table&page=3');\n"
        "const state = readListState(params, TABLE_FACETS);\n"
        "const back = readListState(new URLSearchParams(paramPairs(listParams(state))), TABLE_FACETS);\n"
        "const plain = readListState(new URLSearchParams('page=0&view=odd'), TABLE_FACETS);\n"
        "console.log(JSON.stringify({ state, back, plain }));"
    )
    assert out["state"] == {
        "chosen": {"domain": ["domain:a", "domain:b"], "table_kind": ["core"], "table_status": []},
        "text": "x", "sort": "-open", "view": "table", "page": 3,
    }
    assert out["back"] == out["state"]
    assert out["plain"]["page"] == 1 and out["plain"]["view"] == "cards"


def test_a_list_page_asks_the_server_for_its_slice_with_facet_counts() -> None:
    pairs = _run(
        "import { readListState, requestPairs, TABLE_FACETS } from 'STATIC/views/lists.js';\n"
        "const state = readListState(new URLSearchParams('domain=d1&domain=d2&page=2&sort=-columns'),"
        " TABLE_FACETS);\n"
        "console.log(JSON.stringify(requestPairs('table', state)));"
    )
    assert pairs == [["kind", "table"], ["facets", "1"], ["domain", "d1"], ["domain", "d2"],
                     ["sort", "-columns"], ["offset", "50"], ["limit", "50"]]


def test_facet_options_keep_a_chosen_value_the_server_did_not_count() -> None:
    out = _run(
        "import { facetOptions } from 'STATIC/views/lists.js';\n"
        "console.log(JSON.stringify([facetOptions({ b: 2, a: 5, c: 2 }, ['z']),"
        " facetOptions({ summary: 1, core: 4 }, [], ['core', 'summary'])]));"
    )
    assert out[0] == [["a", 5], ["b", 2], ["c", 2], ["z", 0]]
    assert out[1] == [["core", 4], ["summary", 1]]


def test_a_board_state_survives_the_address_round_trip() -> None:
    out = _run(
        "import { readBoardState, boardParams, boardRequest } from 'STATIC/views/questions.js';\n"
        "import { paramPairs } from 'STATIC/dom.js';\n"
        "const params = new URLSearchParams('status=unwritten&domain=d1&concept=concept%3Ac"
        "&source=pending&about=column&table=db.t&text=q&sort=table&page=2&focus=db.t%23q1');\n"
        "const state = readBoardState(params);\n"
        "const back = readBoardState(new URLSearchParams(paramPairs(boardParams(state))));\n"
        "const odd = readBoardState(new URLSearchParams('status=nope&sort=nope'));\n"
        "console.log(JSON.stringify({ state, back, odd, request: paramPairs(boardRequest(odd)) }));"
    )
    assert out["back"] == out["state"]
    assert out["state"]["status"] == "unwritten" and out["state"]["focus"] == "db.t#q1"
    # an unknown tab is 未答, an unknown sort is 影响大的在前
    assert out["odd"]["status"] == "open" and out["odd"]["sort"] == "impact"
    request = dict(out["request"])
    assert request["queue"] == "1" and request["facets"] == "1" and request["status"] == "open"


# ------------------------------------------------------------------ the question workbench


def test_progress_of_puts_a_question_in_its_tab() -> None:
    out = _run(
        "import { progressOf, itemKey } from 'STATIC/views/questions.js';\n"
        "console.log(JSON.stringify([\n"
        "  progressOf({ status: 'open' }),\n"
        "  progressOf({ status: 'answered', written: false }),\n"
        "  progressOf({ status: 'answered' }),\n"
        "  progressOf({ status: 'set_aside', written: false }),\n"
        "  itemKey({ source: 'semantics', table: 'db.t', id: 'q2' }),\n"
        "  itemKey({ source: 'pending', missing: 'm' })]));"
    )
    assert out == ["open", "unwritten", "written", "set_aside", "db.t#q2", "pending:m"]


def test_impact_and_conflict_words() -> None:
    out = _run(
        "import { impactWords, conflictText, pendingReplyCommand }"
        " from 'STATIC/views/questions.js';\n"
        "console.log(JSON.stringify([impactWords({ metrics: 3, downstream: 2 }), impactWords({}),"
        " conflictText({ record: { by: '某人' } }), conflictText({}),"
        " pendingReplyCommand('某个定义')]));"
    )
    assert "3 个指标" in out[0] and "2 张下游表" in out[0]
    assert out[2] == "这题刚被 某人 改过，已显示最新内容。"
    assert "某人" not in out[3] and out[3]
    assert out[4].startswith("scope-lineage catalog pending reply ")
    assert '--missing "某个定义"' in out[4]


# ------------------------------------------------------------------ search


def test_where_names_the_owner_concept_and_the_bound_columns() -> None:
    out = _run(
        "import { whereOwner, whereColumns } from 'STATIC/views/search.js';\n"
        "const where = '借据（concept:loan）；db.loan_df.balance、db.loan_hist_df.balance';\n"
        "console.log(JSON.stringify([whereOwner(where), whereColumns(where),"
        " whereOwner('no owner'), whereColumns('借据（concept:loan）')]));"
    )
    assert out[0] == {"name": "借据", "id": "concept:loan"}
    assert out[1] == [{"table": "db.loan_df", "column": "balance"},
                      {"table": "db.loan_hist_df", "column": "balance"}]
    assert out[2] is None and out[3] == []


def test_search_groups_keep_their_order_and_derive_the_column_rows() -> None:
    out = _run(
        "import { searchGroups, hitTarget } from 'STATIC/views/search.js';\n"
        "const hits = [\n"
        "  { kind: 'attribute', id: 'attribute:loan.balance', name: '余额', matched_in: ['column'],"
        "    where: '借据（concept:loan）；db.loan_df.balance、db.loan_df.balance_cny' },\n"
        "  { kind: 'table', id: 'db.loan_df', name: 'loan' },\n"
        "  { kind: 'concept', id: 'concept:loan', name: '借据' },\n"
        "  { kind: 'attribute', id: 'attribute:loan.rate', name: '利率', matched_in: ['name'],"
        "    where: '借据（concept:loan）；db.loan_df.rate' },\n"
        "  { kind: 'code_set', id: 'code_set:x', name: '码' }];\n"
        "const groups = searchGroups(hits, 'balance_cny');\n"
        "console.log(JSON.stringify({ kinds: groups.map((g) => g.kind),"
        " columns: groups.find((g) => g.kind === 'column').hits.map((h) => h.id),"
        " targets: [hitTarget(hits[0]), hitTarget(groups.find((g) => g.kind === 'column').hits[0]),"
        " hitTarget(hits[4])] }));"
    )
    assert out["kinds"] == ["concept", "table", "attribute", "column", "code_set"]
    # only the bound column that carries the words; an attribute matched by name gives none
    assert out["columns"] == ["db.loan_df.balance_cny"]
    assert out["targets"][0].startswith("#/concept/") and "tab=attributes" in out["targets"][0]
    assert out["targets"][1].startswith("#/table/") and "tab=columns" in out["targets"][1]
    assert out["targets"][2] is None


def test_a_request_that_nothing_answered_is_said_in_the_pages_words() -> None:
    out = _run(
        "import { failureText } from 'STATIC/dom.js';\n"
        "console.log(JSON.stringify([failureText(new TypeError('Failed to fetch')),"
        " failureText(new TypeError('NetworkError when attempting to fetch resource.')),"
        " failureText(new TypeError('Load failed')),"
        " failureText(new Error('no concept concept:x')),"
        " failureText(new TypeError('x is not a function'))]));"
    )
    gone = "连不上服务：它可能已经停止，或者网络断开了。"
    assert out[:3] == [gone, gone, gone]
    # the server's own message, and a page bug, are shown as they are
    assert out[3] == "no concept concept:x" and out[4] == "x is not a function"


def test_a_pending_item_says_whether_it_is_a_word_or_a_definition() -> None:
    words = _run(
        "import { pendingWord } from 'STATIC/views/questions.js';\n"
        "console.log(JSON.stringify([pendingWord({ source: 'pending', gap_type: 'term' }),"
        " pendingWord({ source: 'pending' })]));")
    assert words == ["待确认的说法", "待确认的定义"]
