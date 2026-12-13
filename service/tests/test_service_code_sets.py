"""/api/code-sets: the code sets a dictionary table holds, each with its values -- what the
table page lists for a table that stores code values instead of a concept."""

from __future__ import annotations

import json
import threading

import pytest
from test_service_http import _get

from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

DICT = "demo_dim.dim_code_dict"


@pytest.fixture
def server(inputs):
    document = json.loads(inputs["ontology"].read_text(encoding="utf-8"))
    held = document["code_sets"][0]
    held["lookup"] = {"table": DICT, "code_column": "code_val", "filter": {"code_type": "Gender"}}
    inputs["ontology"].write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    httpd = make_server(CatalogState(str(inputs["ontology"])), port=0, quiet=True)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    yield httpd, held
    httpd.shutdown()
    httpd.server_close()


def test_a_dictionary_table_lists_its_code_sets_with_their_values(server) -> None:
    httpd, held = server
    status, _, body = _get(httpd, f"/api/code-sets?table={DICT}")
    found = json.loads(body)
    assert status == 200 and found["table"] == DICT
    (code_set,) = found["code_sets"]
    assert code_set["id"] == held["id"] and code_set["name"] == held["name"]
    assert code_set["values"] == held["values"]
    assert code_set["code_column"] == "code_val" and code_set["filter"] == {"code_type": "Gender"}
    assert "table" not in code_set


def test_any_spelling_of_the_table_finds_it(server) -> None:
    httpd, _ = server
    status, _, body = _get(httpd, f"/api/code-sets?table={DICT.upper()}")
    assert status == 200 and json.loads(body)["table"] == DICT


def test_a_table_holding_no_code_values_is_404_and_the_table_is_required(server) -> None:
    httpd, _ = server
    status, _, body = _get(httpd, "/api/code-sets?table=demo_dwd.dwd_lending_loan_df")
    assert status == 404 and json.loads(body)["error"]
    assert _get(httpd, "/api/code-sets")[0] == 400


def test_the_endpoint_is_listed(server) -> None:
    httpd, _ = server
    endpoints = json.loads(_get(httpd, "/api")[2])["endpoints"]
    assert any(e["path"] == "/api/code-sets" and "table" in e["params"] for e in endpoints)
