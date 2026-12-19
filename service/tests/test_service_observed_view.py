"""Recorded data checks (ontology.json ``observations``) on the browsing pages' answers.

The server answers what the core answers: with no observation every endpoint the pages read
is byte for byte what it was, with observations each only gains ``observed`` keys, and a
stale one is never in an answer. The page words them with ``static/checks.js``, held to the
same wording cases as ``scope_lineage.catalog.observed`` (tests/architecture); node is
required under CI. Every figure here is invented."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from importlib import resources

import pytest
from test_service_http import _get

from scope_lineage.catalog.observed import fanout_text, reference_text, when_text
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

HELD = "demo_dwd.dwd_lending_repayment_di"
LOAN = "demo_dwd.dwd_lending_loan_df"


def _entry(probe, kind, about, result, state="current"):
    return {"probe": probe, "kind": kind, "about": about, "sql": "SELECT 1",
            "partitions": [{"table": about["table"], "column": "dt", "value": "20240131"}],
            "reads_all": [{"table": about["table"], "column": "src"}], "on": "2024-02-01",
            "by": "tester", "tool": "x", "result": result, "note": None, "state": state}


OBSERVATIONS = [
    _entry("ref_000000000001", "reference",
           {"table": HELD, "column": "loan_no", "identifier": "id:loan_no", "by": [],
            "reference": [{"table": LOAN, "column": "loan_no", "by": []}]},
           {"rows": 10, "non_null": 9, "keys": 8, "matched_keys": 6, "matched_rows": 7,
            "ref_keys": 20}),
    _entry("fan_000000000001", "fanout",
           {"table": HELD, "column": "loan_no", "identifier": "id:loan_no", "by": [],
            "holder": {"identifier": "id:repayment_txn_no", "columns": ["repayment_txn_no"]}},
           {"keys": 8, "shared_keys": 0}),
    _entry("grn_000000000001", "grain", {"table": LOAN, "columns": ["loan_no"]},
           {"rows": 12, "null_key_rows": 1, "keys": 9, "duplicate_keys": 2,
            "partition_duplicate_keys": 0}),
    # stale: never in an answer
    _entry("ref_000000000002", "reference",
           {"table": HELD, "column": "customer_id", "identifier": "id:customer_id", "by": [],
            "reference": [{"table": "demo_dwd.dwd_party_customer_info_df",
                           "column": "customer_id", "by": []}]},
           {"rows": 10, "non_null": 10, "keys": 10, "matched_keys": 0, "matched_rows": 0,
            "ref_keys": 20}, state="stale"),
]

REQUESTS = [
    ("/api/graph", {}),
    ("/api/neighbourhood", {"concept": "concept:loan"}),
    ("/api/neighbourhood", {"concept": "concept:repayment"}),
    ("/api/context", {"table": HELD, "brief": "true"}),
    ("/api/context", {"table": LOAN}),
    ("/api/query", {"kind": "table", "term": HELD}),
    ("/api/query", {"kind": "table", "term": LOAN}),
    ("/api/query", {"kind": "concept", "term": "concept:loan"}),
    ("/api/search", {"text": "loan"}),
    ("/api/browse", {}),
    ("/api/list", {"kind": "tables"}),
]


def _answers(inputs, observations) -> list[bytes]:
    document = json.loads(inputs["ontology"].read_text(encoding="utf-8"))
    document.pop("observations", None)
    if observations is not None:
        document["observations"] = observations
    inputs["ontology"].write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    state = CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]))
    httpd = make_server(state, port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    try:
        found = []
        for path, params in REQUESTS:
            status, _, body = _get(httpd, path, **params)
            assert status == 200, (path, body)
            found.append(body)
        return found
    finally:
        httpd.shutdown()
        httpd.server_close()


def _strip(value):
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k != "observed"}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def test_the_pages_answers_are_unchanged_without_and_only_gain_with(inputs) -> None:
    plain = _answers(inputs, None)
    assert _answers(inputs, []) == plain
    # only stale ones: nothing to show
    assert _answers(inputs, [OBSERVATIONS[-1]]) == plain
    shown = _answers(inputs, OBSERVATIONS)
    changed = [path for (path, _), old, new in zip(REQUESTS, plain, shown) if old != new]
    assert changed == ["/api/graph", "/api/neighbourhood", "/api/neighbourhood", "/api/context",
                       "/api/context", "/api/query", "/api/query"]
    for old, new in zip(plain, shown):
        assert _strip(json.loads(new)) == json.loads(old)
    context = json.loads(shown[3])
    [join] = [j for j in context["tables"][0]["joins"] if j["column"] == "loan_no"]
    assert set(join["observed"]) == {"reference", "fanout"}
    assert "customer_id" not in json.dumps([j.get("observed") for j in
                                            context["tables"][0]["joins"]])
    assert json.loads(shown[4])["tables"][0]["grain"]["observed"][0]["duplicate_keys"] == 2


# ------------------------------------------------------------------ the page's words

NODE = shutil.which("node")


def _js(script: str):
    static = resources.files("scope_lineage_service") / "static"
    module = static.joinpath("checks.js").as_uri()
    done = subprocess.run([NODE, "--input-type=module", "-e",
                           f"import * as c from '{module}';\n{script}"],
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_page_words_a_relation_key_from_the_answer_as_the_pack_does(inputs) -> None:
    """Each wording is held to the shared cases on both sides (tests/architecture); this
    holds the page's join lines to the answer the server sends: lists, and the holder's
    concept name the graph edge carries."""
    if NODE is None:
        if os.environ.get("CI"):
            pytest.fail("node is required under CI to check static/checks.js")
        pytest.skip("node is not on PATH")
    shown = _answers(inputs, OBSERVATIONS)
    graph = json.loads(shown[0])
    keys = [key for edge in graph["edges"] for key in edge.get("keys") or []
            if key.get("observed")]
    assert keys and all(key["observed"].get("holder") for key in keys)
    said = _js(f"console.log(JSON.stringify({json.dumps([k['observed'] for k in keys], ensure_ascii=False)}"
               ".map((o) => c.joinCheckLines(o))));")
    expected = [[f"{reference_text(s)}（{when_text(s)}）" for s in key["observed"].get("reference") or []]
                + [f"{fanout_text(s, key['observed']['holder'])}（{when_text(s)}）"
                   for s in key["observed"].get("fanout") or []] for key in keys]
    assert said == expected
    assert any("持有" in line and "（按 repayment_txn_no 计）" in line for lines in said for line in lines)
