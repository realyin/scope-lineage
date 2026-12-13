"""Task owners (W8): ``export_owners.py`` writes them from a run's lineage contracts, the
http server answers them at ``/api/owners`` on this machine only, and the page shows them as
「任务负责人」 -- information, not who to ask (D6). Every name here is made up."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from service_paths import CUSTOMER, LOAN
from test_service_http import _get
from test_service_page_js import NODE, _run

from scope_lineage_service.cli import _owners, _parser, main
from scope_lineage_service.http_server import make_server
from scope_lineage_service.owners import OwnersFileError, read_owners
from scope_lineage_service.state import CatalogState

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "export_owners.py"


def _contract(run: Path, task: str, owner, *tables: str) -> None:
    folder = run / "artifacts" / task
    folder.mkdir(parents=True)
    document = {"task_meta": {"task_name": task, "owner": owner},
                "final_table_states": {table: f"state:{table}:001" for table in tables}}
    (folder / "lineage.json").write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def test_the_script_names_each_written_table_with_its_tasks_owners(tmp_path) -> None:
    run = tmp_path / "run"
    _contract(run, "t1", "甲某", "cat.demo_dwd.dwd_a_df")
    _contract(run, "t2", "乙某", "cat.demo_dwd.dwd_a_df", "demo_dwd.dwd_b_df")
    _contract(run, "t3", "甲某", "demo_dwd.DWD_A_DF")
    _contract(run, "t4", "", "demo_dwd.dwd_c_df")
    done = subprocess.run([sys.executable, str(SCRIPT), str(run)], capture_output=True, text=True,
                          encoding="utf-8")

    assert done.returncode == 0, done.stderr
    written = json.loads((run / "owners.json").read_text(encoding="utf-8"))
    assert written == {"demo_dwd.dwd_a_df": ["甲某", "乙某"], "demo_dwd.dwd_b_df": ["乙某"]}
    assert "without an owner 1" in done.stderr
    assert read_owners(run / "owners.json") == written


def test_the_script_needs_a_run_directory(tmp_path) -> None:
    done = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    assert done.returncode == 2 and "artifacts" in done.stderr


@pytest.mark.parametrize("document", [[], {"no_dot": ["甲"]}, {"a.b": [1]}, {"a.b": [" "]}])
def test_a_bad_owners_file_is_refused(tmp_path, document) -> None:
    path = tmp_path / "owners.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(OwnersFileError):
        read_owners(path)


def _file(tmp_path, document) -> Path:
    path = tmp_path / "owners.json"
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.mark.parametrize("where", [["--allow-host", "proxy.example"], ["--host", "0.0.0.0"]])
def test_owners_serve_this_machine_only(inputs, tmp_path, capsys, where) -> None:
    path = _file(tmp_path, {CUSTOMER: ["甲某"]})
    assert main(["http", str(inputs["ontology"]), "--owners", str(path), *where]) == 2
    assert "this machine only" in capsys.readouterr().err
    with pytest.raises(ValueError):
        make_server(CatalogState(str(inputs["ontology"])), port=0, quiet=True,
                    allow_hosts=["proxy.example"], owners={CUSTOMER: ["甲某"]})


def test_mcp_takes_no_owners(inputs, tmp_path) -> None:
    with pytest.raises(SystemExit):
        main(["mcp", str(inputs["ontology"]), "--owners", str(_file(tmp_path, {}))])


def test_tables_the_catalog_does_not_carry_are_warned_about(inputs, tmp_path) -> None:
    path = _file(tmp_path, {CUSTOMER: ["甲某"], "demo_dwd.not_in_catalog": ["乙某"]})
    owners, warning = _owners(_parser().parse_args(["http", str(inputs["ontology"]), "--owners", str(path)]))

    assert owners[CUSTOMER] == ["甲某"]
    assert warning and "demo_dwd.not_in_catalog" in warning and CUSTOMER not in warning


def _serve(inputs, owners):
    httpd = make_server(CatalogState(str(inputs["ontology"])), port=0, quiet=True, owners=owners)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    return httpd


def test_the_endpoint_answers_only_with_owners(inputs) -> None:
    for owners, status in ((None, 404), ({LOAN: ["甲某", "乙某"]}, 200)):
        httpd = _serve(inputs, owners)
        try:
            code, _, body = _get(httpd, "/api/owners")
            listed = [item["path"] for item in json.loads(_get(httpd, "/api")[2])["endpoints"]]
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert code == status
        assert ("/api/owners" in listed) == (owners is not None)
        if owners:
            assert json.loads(body) == {"tables": {LOAN: ["甲某", "乙某"]}}
        else:
            assert json.loads(body)["error"]["kind"] == "not_configured"


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
def test_the_page_names_core_table_owners_and_says_when_there_is_no_core_table() -> None:
    owners = {"d.core1": ["甲某"], "d.core2": ["乙某", "甲某"], "d.ext": ["丙某"]}
    cases = {
        "core": [{"table": "d.core1", "kind": "core"}, {"table": "D.CORE2", "kind": "core"},
                 {"table": "d.ext", "kind": "extension"}],
        "no_core": [{"table": "d.ext", "kind": "extension"}],
        "no_owner": [{"table": "d.other", "kind": "core"}],
        "no_tables": [],
    }
    out = _run(
        "import { conceptOwners, ownersText } from 'STATIC/views.js';\n"
        f"const owners = {json.dumps(owners, ensure_ascii=False)};\n"
        f"const cases = {json.dumps(cases)};\n"
        "const out = {}; for (const [k, v] of Object.entries(cases)) out[k] = ownersText(conceptOwners(v, owners));\n"
        "out.off = ownersText(conceptOwners(cases.core, null));\n"
        "console.log(JSON.stringify(out));")

    assert out == {"core": "甲某、乙某", "no_core": "无核心表；它的其他表：丙某",
                   "no_owner": None, "no_tables": None, "off": None}
