"""The browse page: its static files and the endpoints it calls.

The page is a fixed set of packaged files served at fixed paths; the browse endpoints
answer what ``scope_lineage.cli_catalog_answers`` answers, a page at a time. Each test
starts the server on an ephemeral port of 127.0.0.1; nothing leaves the machine.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import threading
from importlib import resources
from urllib.parse import urlencode

import pytest
from service_paths import CUSTOMER, LOAN
from synthetic import synthetic_catalog, synthetic_semantics

from scope_lineage import cli_catalog_answers as answers
from scope_lineage_service.http_server import STATIC_FILES, make_server
from scope_lineage_service.state import CatalogState


def _start(state: CatalogState):
    httpd = make_server(state, host="127.0.0.1", port=0, quiet=True)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    return httpd


@pytest.fixture
def server(inputs):
    state = CatalogState(
        str(inputs["ontology"]), semantics=str(inputs["semantics"]), pending=str(inputs["pending"])
    )
    httpd = _start(state)
    yield httpd
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def bare_server(inputs):
    httpd = _start(CatalogState(str(inputs["ontology"])))
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _request(httpd, method, path, body=None, headers=None):
    host, port = httpd.server_address[:2]
    connection = http.client.HTTPConnection(host, port, timeout=30)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def _get(httpd, endpoint, **params):
    query = urlencode(params, doseq=True)
    return _request(httpd, "GET", f"{endpoint}?{query}" if query else endpoint)


def _json(httpd, endpoint, **params):
    status, _, body = _get(httpd, endpoint, **params)
    return status, json.loads(body)


def _static_dir():
    return resources.files("scope_lineage_service") / "static"


# ------------------------------------------------------------------ static files


def test_the_page_is_served_at_the_root_with_a_strict_policy(server) -> None:
    status, headers, body = _get(server, "/")

    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    policy = headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "script-src 'self'" in policy and "'unsafe-inline'" not in policy
    assert "frame-ancestors 'none'" in policy
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert b'src="app.js"' in body


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/app.css", "text/css; charset=utf-8"),
        ("/app.js", "text/javascript; charset=utf-8"),
        ("/dom.js", "text/javascript; charset=utf-8"),
        ("/views.js", "text/javascript; charset=utf-8"),
        ("/ask.js", "text/javascript; charset=utf-8"),
        ("/askview.js", "text/javascript; charset=utf-8"),
        ("/map.js", "text/javascript; charset=utf-8"),
        ("/views/lists.js", "text/javascript; charset=utf-8"),
        ("/views/questions.js", "text/javascript; charset=utf-8"),
        ("/views/search.js", "text/javascript; charset=utf-8"),
        ("/vendor/cytoscape-3.35.1.min.js", "text/javascript; charset=utf-8"),
        ("/vendor/cytoscape-3.35.1.LICENSE.txt", "text/plain; charset=utf-8"),
    ],
)
def test_each_static_file_has_its_content_type(server, path, content_type) -> None:
    status, headers, body = _get(server, path)

    assert status == 200 and headers["Content-Type"] == content_type
    assert body == (_static_dir() / path.lstrip("/")).read_bytes()
    assert "Content-Security-Policy" in headers


def _packaged(folder, prefix=""):
    for item in folder.iterdir():
        if item.is_file():
            yield prefix + item.name
        elif item.is_dir() and item.name != "__pycache__":
            yield from _packaged(item, prefix + item.name + "/")


def test_the_served_set_is_exactly_the_packaged_files() -> None:
    assert {name for name, _ in STATIC_FILES.values()} == set(_packaged(_static_dir()))


# Third-party files, copied unchanged: replacing one means changing its hash here, after
# checking the new file against test_the_page_runs_no_inline_code_and_writes_no_markup_from_data
# (it keeps only its licence and credit links) and the stylesheet id below.
VENDORED = {
    "vendor/cytoscape-3.35.1.min.js":
        "01f8eb13651e2ab576d59b3757006707a916e460828707de37a34b40b7a0ff06",
    "vendor/cytoscape-3.35.1.LICENSE.txt":
        "eb319c6e6f233607f71e8e2f450391751883cfc0eeb3ca7ef574c13d1d9c2203",
}
# Cytoscape adds a <style> to the page (refused by the CSP) unless an element with this id
# already exists; the page's own stylesheet link carries it.
CYTOSCAPE_STYLE_ID = "__________cytoscape_stylesheet"


def test_vendored_files_are_the_pinned_copies() -> None:
    vendored = {name for name in _packaged(_static_dir()) if name.startswith("vendor/")}
    assert vendored == set(VENDORED)
    for name, digest in VENDORED.items():
        assert hashlib.sha256((_static_dir() / name).read_bytes()).hexdigest() == digest, name


def test_the_graph_library_finds_the_pages_stylesheet_and_adds_none() -> None:
    library = (_static_dir() / "vendor/cytoscape-3.35.1.min.js").read_text(encoding="utf-8")
    assert library.count(CYTOSCAPE_STYLE_ID) == 1
    html = (_static_dir() / "index.html").read_text(encoding="utf-8")
    assert re.search(rf'<link rel="stylesheet" href="app.css" id="{CYTOSCAPE_STYLE_ID}">', html)
    # the class the library would have styled is styled by the page itself
    css = (_static_dir() / "app.css").read_text(encoding="utf-8")
    assert ".__________cytoscape_container { position: relative; }" in css


def test_only_vendored_files_may_be_cached(server) -> None:
    for path in ("/vendor/cytoscape-3.35.1.min.js", "/", "/app.js", "/api"):
        host, port = server.server_address[:2]
        connection = http.client.HTTPConnection(host, port, timeout=30)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            response.read()
            status = response.status
            values = [v for k, v in response.getheaders() if k.lower() == "cache-control"]
        finally:
            connection.close()
        assert status == 200, path
        assert len(values) == 1, (path, values)
        if path.startswith("/vendor/"):
            assert values[0] == "public, max-age=31536000, immutable"
        else:
            assert values[0] == "no-store", path


@pytest.mark.parametrize(
    "path",
    [
        "/index.html", "/static/app.js", "/../app.js", "/%2e%2e/app.js", "/app.js/",
        "/APP.JS", "/app.js%00", "/favicon.ico", "/state.py", "/__init__.py",
        "/static/../http_server.py",
    ],
)
def test_anything_else_is_404(server, path) -> None:
    status, headers, body = _request(server, "GET", path)

    assert status == 404
    assert json.loads(body)["error"]["kind"] == "not_found"


def test_a_static_file_takes_no_parameters(server) -> None:
    assert _get(server, "/app.js", v="1")[0] == 400
    assert _request(server, "POST", "/", body=b"", headers={"Content-Length": "0"})[0] == 405


def test_the_page_is_refused_to_a_foreign_host(server) -> None:
    status, _, _ = _request(server, "GET", "/", headers={"Host": "evil.example"})
    assert status == 403


def test_the_page_runs_no_inline_code_and_writes_no_markup_from_data() -> None:
    html = (_static_dir() / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), "inline script"
    assert not re.search(r"\son\w+\s*=", html), "inline event handler"
    assert not re.search(r"\sstyle\s*=", html) and "<style" not in html
    assert not re.search(r"https?://", html), "the page loads nothing from elsewhere"
    for name, _ in STATIC_FILES.values():
        if name.endswith(".js") and name not in VENDORED:
            code = (_static_dir() / name).read_text(encoding="utf-8")
            # the SVG namespace is a name, not a place anything is loaded from
            code = code.replace('"http://www.w3.org/2000/svg"', "SVG_NAMESPACE")
            for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                           "eval(", "new Function", "setAttribute(\"style\"", "http://",
                           "https://"):
                assert unsafe not in code, f"{name} uses {unsafe}"


def test_the_shell_has_its_landmarks_and_keeps_the_read_only_note() -> None:
    html = (_static_dir() / "index.html").read_text(encoding="utf-8")
    for part in ('id="side"', 'id="nav"', 'id="nav-domains"', 'id="search"', 'id="search-text"',
                 'id="main"', 'aria-controls="side"', 'aria-expanded="false"',
                 'href="#main"', 'aria-keyshortcuts="/"'):
        assert part in html, part
    # the old footer's promise moved into the navigation, word for word
    assert "不执行 SQL，也不改目录" in html and "<footer" not in html


def test_the_width_rules_of_the_wide_lists_are_in_the_stylesheet() -> None:
    """Short columns never wrap their cells, a table name is capped and wraps at the <wbr>
    the page puts after "." and "_", prose and lineage keep a minimum width. Whether a
    browser then fits the list in its box is not checked here."""
    css = re.sub(r"\s+", " ", (_static_dir() / "app.css").read_text(encoding="utf-8"))
    for rule in (
        "td.short, td.short code { white-space: nowrap; }",
        "th.short { white-space: normal; min-width: 4em; }",
        "td.col-name a.name { display: inline-block; max-width: 17em;",
        "td.col-prose { min-width: 10em; }",
        "th.col-expr, td.col-expr { min-width: 16em; }",
    ):
        assert rule in css, rule
    # the table view of the list page: the physical name is a copyable technical line,
    # which wraps anywhere (``.v2 .mono, .v2 .copy { overflow-wrap: anywhere; }``)
    assert ".v2 .mono, .v2 .copy { overflow-wrap: anywhere; }" in css
    lists = (_static_dir() / "views" / "lists.js").read_text(encoding="utf-8")
    assert "copyable(rep.table)" in lists
    assert "TABLE_LIST_CLASSES.concat(columns.map(() => \"short\"))" in lists


def test_a_hidden_group_of_the_answer_form_stays_hidden() -> None:
    """The answer form toggles its field groups with ``hidden``; a group that is also an
    ``.answer-actions`` flex row must not be shown by that class's ``display: flex``."""
    css = re.sub(r"\s+", " ", (_static_dir() / "app.css").read_text(encoding="utf-8"))
    assert ".answer-form [hidden] { display: none !important; }" in css
    views = (_static_dir() / "views" / "questions.js").read_text(encoding="utf-8")
    for group in ("rowPart.hidden", "columnPart.hidden", "meaning.hidden", "codesPart.hidden"):
        assert group in views


# ------------------------------------------------------------------ endpoints


def test_the_endpoint_list_names_the_browse_endpoints(server) -> None:
    listing = json.loads(_get(server, "/api")[2])
    paths = {(item["method"], item["path"]) for item in listing["endpoints"]}
    for path in ("/api/browse", "/api/list", "/api/neighbourhood", "/api/semantics",
                 "/api/units", "/api/questions"):
        assert ("GET", path) in paths


def _facade_bytes(answer) -> bytes:
    return (answer.json_text() + "\n").encode("utf-8")


def test_browse_is_the_core_answer(server, bare_server, inputs) -> None:
    document = answers.load_ontology(str(inputs["ontology"]))
    semantics = answers.load_semantics(str(inputs["semantics"]))
    status, headers, body = _get(server, "/api/browse")

    assert status == 200
    assert body == _facade_bytes(answers.browse_index(document, semantics))
    assert headers["X-Scope-Lineage-Exit-Code"] == "0"
    assert _get(bare_server, "/api/browse")[2] == _facade_bytes(answers.browse_index(document))


def _index_summary(page: str) -> list[list[str]]:
    section = page.split("## 用之前先看", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ")][2:]
    return [[cell.strip() for cell in row.strip("|").split(" | ")] for row in rows]


def test_the_home_summary_is_what_catalog_render_prints(server, bare_server, inputs, tmp_path):
    from scope_lineage.cli import main

    for httpd, docs in ((server, ["--docs", str(inputs["semantics"])]), (bare_server, [])):
        out = tmp_path / ("with" if docs else "without")
        assert main(["catalog", "render", str(inputs["ontology"]), "--out", str(out), *docs]) == 0
        page = (out / "index.md").read_text(encoding="utf-8")
        _, index = _json(httpd, "/api/browse")
        rows = [[row["name"], row["value"]] for row in index["use_first"]["rows"]]
        assert rows == _index_summary(page)
        for note in index["use_first"]["notes"]:
            assert f"\n{note}\n" in page
    assert "唯一键有血缘证据的表" not in json.dumps(_json(bare_server, "/api/browse")[1],
                                                   ensure_ascii=False)


def test_a_table_list_with_semantics_is_the_core_answer(server, bare_server, inputs) -> None:
    document = answers.load_ontology(str(inputs["ontology"]))
    semantics = answers.load_semantics(str(inputs["semantics"]))
    for params in ({}, {"sort": "-measures"}, {"sort": "unmapped", "text": "dwd", "limit": "3"}):
        request = {"offset": 0, "limit": 50, **params}
        request["limit"] = int(request["limit"])
        status, _, body = _get(server, "/api/list", kind="tables", **params)
        assert status == 200
        assert body == _facade_bytes(answers.browse_list(document, "tables", semantics, **request))
    _, page = _json(server, "/api/list", kind="tables")
    assert page["by_table"]["covered"] == 1 and "by_table" in page["items"][0]
    _, bare = _json(bare_server, "/api/list", kind="tables")
    assert "by_table" not in bare and "by_table" not in bare["items"][0]


def test_a_sort_is_over_the_whole_list_not_a_page(server) -> None:
    _, whole = _json(server, "/api/list", kind="tables", sort="-measures", limit=200)
    paged = []
    for offset in range(0, whole["total"], 2):
        _, page = _json(server, "/api/list", kind="tables", sort="-measures", offset=offset,
                        limit=2)
        paged += [item["table"] for item in page["items"]]
    measures = [item["by_table"]["measures"] for item in whole["items"]]
    assert paged == [item["table"] for item in whole["items"]]
    assert measures == sorted(measures, reverse=True)


def test_sorting_by_a_by_table_column_needs_semantics(bare_server) -> None:
    status, body = _json(bare_server, "/api/list", kind="tables", sort="measures")
    assert status == 400 and "--semantics" in body["error"]["message"]
    status, page = _json(bare_server, "/api/list", kind="tables", sort="-table", limit=200)
    assert status == 200
    names = [item["table"] for item in page["items"]]
    assert names == sorted(names, reverse=True)


def test_a_filtered_list_with_facets_is_the_core_answer(server, inputs) -> None:
    document = answers.load_ontology(str(inputs["ontology"]))
    semantics = answers.load_semantics(str(inputs["semantics"]))
    domains = [d["id"] for d in document["domains"]][:2]
    status, _, body = _request(
        server, "GET",
        "/api/list?" + urlencode([("kind", "tables"), ("domain", domains[0]), ("domain", domains[1]),
                                  ("table_kind", "core"), ("table_kind", "summary"),
                                  ("facets", "1"), ("sort", "-open")]),
    )
    assert status == 200
    expected = answers.browse_list(document, "tables", semantics, domain=domains,
                                   filters={"table_kind": ["core", "summary"]}, facets=True,
                                   sort="-open", offset=0, limit=50)
    assert body == _facade_bytes(expected)
    page = json.loads(body)
    assert set(page["facets"]) == {"domain", "table_kind", "table_status", "status"}
    assert all("open_questions" in item for item in page["items"])


def test_a_single_domain_answers_as_before(server) -> None:
    domain = _json(server, "/api/browse")[1]["domains"][0]["id"]
    _, one = _json(server, "/api/list", kind="concepts", domain=domain)
    assert one["query"]["domain"] == domain and "facets" not in one


@pytest.mark.parametrize(("params", "says"), [
    ({"kind": "tables", "aggregation": "sum"}, "tables filter by"),
    ({"kind": "metrics", "status": "lost"}, "status takes"),
    ({"kind": "tables", "facets": "maybe"}, "facets takes true or false"),
    ({"kind": "metrics", "sort": "measures"}, "for metrics"),
    ({"kind": "tables", "colour": "red"}, "unknown parameter"),
])
def test_a_list_filter_it_cannot_apply_is_400(server, params, says) -> None:
    status, body = _json(server, "/api/list", **params)
    assert status == 400 and says in body["error"]["message"], body


def test_metrics_sort_by_name(server) -> None:
    status, page = _json(server, "/api/list", kind="metrics", sort="name", limit=200)
    assert status == 200
    names = [(item["name"], item["id"]) for item in page["items"]]
    assert names == sorted(names)


def test_the_units_of_a_table(server, bare_server, inputs) -> None:
    document = answers.load_ontology(str(inputs["ontology"]))
    semantics = answers.load_semantics(str(inputs["semantics"]))
    status, _, body = _get(server, "/api/units", table=LOAN)
    assert status == 200 and body == _facade_bytes(answers.table_units(document, semantics, LOAN))
    assert [c["column"] for c in json.loads(body)["columns"]] == ["principal_amt", "penalty_amt"]
    _, bare = _json(bare_server, "/api/units", table=LOAN)
    assert bare["checked"] is False and all("material_unit" not in c for c in bare["columns"])
    status, missing = _json(server, "/api/units", table="nowhere.nothing")
    assert status == 404 and missing["in_catalog"] is False


def test_list_pages_tables(server, inputs) -> None:
    status, first = _json(server, "/api/list", kind="tables", limit=3)
    _, second = _json(server, "/api/list", kind="tables", limit=3, offset=3)

    assert status == 200
    assert first["total"] == second["total"] == 9
    assert len(first["items"]) == 3
    assert not {i["table"] for i in first["items"]} & {i["table"] for i in second["items"]}


def test_list_filters(server) -> None:
    _, of_customer = _json(server, "/api/list", kind="tables", concept="concept:customer")
    _, party = _json(server, "/api/list", kind="concepts", domain="domain:party")
    _, texted = _json(server, "/api/list", kind="tables", text="loan")

    assert CUSTOMER in [item["table"] for item in of_customer["items"]]
    assert {item["domain"]["id"] for item in party["items"]} == {"domain:party"}
    assert all("loan" in item["table"] for item in texted["items"])


def test_an_empty_page_is_still_200(server) -> None:
    status, page = _json(server, "/api/list", kind="tables", text="no-such-table")
    assert status == 200 and page["items"] == [] and page["total"] == 0


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/list", {}),
        ("/api/list", {"kind": "rows"}),
        ("/api/list", {"kind": "tables", "limit": "0"}),
        ("/api/list", {"kind": "tables", "limit": "201"}),
        ("/api/list", {"kind": "tables", "offset": "-1"}),
        ("/api/list", {"kind": "tables", "offset": "x"}),
        ("/api/list", {"kind": "tables", "sort": "name"}),
        ("/api/list", {"kind": "tables", "sort": "score"}),
        ("/api/list", {"kind": "tables", "sort": "--measures"}),
        ("/api/list", {"kind": "tables", "sort": ["measures", "watch"]}),
        ("/api/list", {"kind": "concepts", "sort": "table"}),
        ("/api/units", {}),
        ("/api/units", {"table": LOAN, "format": "text"}),
        ("/api/units", {"table": LOAN, "column": "x"}),
        ("/api/list", {"kind": "tables", "format": "text"}),
        ("/api/list", {"kind": ["tables", "concepts"]}),
        ("/api/neighbourhood", {}),
        ("/api/neighbourhood", {"concept": "concept:loan", "limit": "0"}),
        ("/api/semantics", {}),
        ("/api/semantics", {"table": CUSTOMER, "path": "/etc/passwd"}),
        ("/api/questions", {"status": "closed"}),
        ("/api/questions", {"source": "mail"}),
        ("/api/questions", {"limit": "1000"}),
        ("/api/browse", {"x": "1"}),
    ],
)
def test_bad_browse_requests_are_400(server, path, params) -> None:
    status, body = _json(server, path, **params)
    assert status == 400 and body["error"]["kind"] == "bad_input"


def test_the_neighbourhood_of_a_concept(server) -> None:
    status, graph = _json(server, "/api/neighbourhood", concept="借据", limit=3)

    assert status == 200
    assert graph["centre"] == "concept:loan"
    assert len(graph["nodes"]) == 4 and graph["truncated"] > 0


def test_no_concept_no_neighbourhood_is_404(server) -> None:
    status, graph = _json(server, "/api/neighbourhood", concept="nothing")
    assert status == 404 and graph["centre"] is None


def test_semantics_of_a_table(server, inputs) -> None:
    status, answer = _json(server, "/api/semantics", table=CUSTOMER)
    assert status == 200 and answer["document"]["table"] == CUSTOMER

    status, answer = _json(server, "/api/semantics", table=LOAN)
    assert status == 404 and answer["document"] is None and answer["in_catalog"] is True


def test_the_questions_board_takes_the_pending_file(server) -> None:
    status, board = _json(server, "/api/questions")
    assert status == 200
    assert board["checked"] == {"semantics": True, "pending": True}
    assert [item["source"] for item in board["items"]] == ["semantics"]

    request = {"question": "一个问题", "missing": "从没定义过的口径", "tables": [LOAN]}
    _request(server, "POST", "/api/pending", body=json.dumps(request).encode("utf-8"),
             headers={"Content-Type": "application/json"})
    _, board = _json(server, "/api/questions", table=LOAN)

    (item,) = board["items"]
    assert item["source"] == "pending" and item["in_catalog"] is False
    assert item["concepts"][0]["id"] == "concept:loan"


def test_the_board_without_a_pending_file(bare_server) -> None:
    status, board = _json(bare_server, "/api/questions")
    assert status == 200
    assert board["checked"] == {"semantics": False, "pending": False}
    assert board["items"] == []


def test_the_browse_endpoints_write_nothing(server, inputs) -> None:
    before = {p: p.read_bytes() for p in inputs["semantics"].rglob("*.json")}
    ontology = inputs["ontology"].read_bytes()
    for path, params in (
        ("/", {}), ("/api/browse", {}), ("/api/list", {"kind": "tables"}),
        ("/api/neighbourhood", {"concept": "concept:loan"}),
        ("/api/semantics", {"table": CUSTOMER}), ("/api/questions", {"status": "all"}),
        ("/api/units", {"table": LOAN}), ("/api/list", {"kind": "tables", "sort": "-watch"}),
    ):
        _get(server, path, **params)
    assert not inputs["pending"].exists()
    assert inputs["ontology"].read_bytes() == ontology
    assert {p: p.read_bytes() for p in inputs["semantics"].rglob("*.json")} == before


# ------------------------------------------------------------------ scale


@pytest.fixture
def large_server(tmp_path):
    tables = 3000
    ontology = tmp_path / "ontology.json"
    document = synthetic_catalog(tables, measures=3, lineage=True)
    ontology.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    semantics = tmp_path / "semantics"
    synthetic_semantics(tables, semantics, measures=3)
    httpd = _start(CatalogState(str(ontology), semantics=str(semantics)))
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_a_large_catalog_is_answered_a_page_at_a_time(large_server) -> None:
    sizes = {}
    for name, path, params in (
        ("index", "/api/browse", {}),
        ("domain", "/api/list", {"kind": "concepts", "domain": "domain:d01"}),
        ("tables", "/api/list", {"kind": "tables", "concept": "concept:c0001"}),
        ("all_tables", "/api/list", {"kind": "tables"}),
        ("sorted_tables", "/api/list", {"kind": "tables", "sort": "-watch_conflicts"}),
        ("graph", "/api/neighbourhood", {"concept": "concept:c0001"}),
        ("board", "/api/questions", {}),
    ):
        status, _, body = _get(large_server, path, **params)
        assert status == 200, name
        sizes[name] = len(body)

    _, page = _json(large_server, "/api/list", kind="tables")
    assert page["total"] == 3000 and len(page["items"]) == 50
    assert page["by_table"]["covered"] == 1000
    _, index = _json(large_server, "/api/browse")
    assert [row["value"] for row in index["use_first"]["rows"]][-2:] == [
        "1500/3000；其中表语义说不唯一的 166 张（只数表语义覆盖到的 1000 张表）",
        "200/600",
    ]
    # the last page of a sort by a document's number holds tables without a document
    _, last = _json(large_server, "/api/list", kind="tables", sort="-watch", offset=2950)
    assert all(item["by_table"]["watch"] is None for item in last["items"])
    _, first = _json(large_server, "/api/list", kind="tables", sort="-watch")
    assert all(item["by_table"]["watch"] == 2 for item in first["items"])
    _, board = _json(large_server, "/api/questions")
    assert board["total"] == 1000 and len(board["items"]) == 50
    assert all(size < 64_000 for size in sizes.values()), sizes


def test_no_list_filter_shares_a_name_with_another_list_parameter() -> None:
    from scope_lineage_service.http_server import _list_filter_params

    names = {name for name, _, _ in _list_filter_params()}
    assert not names & {"kind", "domain", "concept", "text", "sort", "offset", "limit", "facets",
                        "format"}
