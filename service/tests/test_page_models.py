"""W4: models added, changed and deleted on the page, kept in <FILE>.page.json."""

from __future__ import annotations

import json
import os
import threading

import pytest
from test_service_http import _request

from scope_lineage_service.ask.fake_model import FakeModel
from scope_lineage_service.ask.models import ModelEntry, ModelSet, parse_models
from scope_lineage_service.ask.page_models import (
    PageModels,
    PageModelsError,
    connection_key,
    parse_page_file,
    page_path,
)
from scope_lineage_service.ask.service import AskService
from scope_lineage_service.ask.tools import ToolBox
from scope_lineage_service.http_server import make_server
from scope_lineage_service.state import CatalogState

MAIN = {"models": [
    {"id": "big", "label": "大模型", "provider": "anthropic", "model": "claude-opus-5-5",
     "base_url": "https://gw.example.com/v1", "api_key_env": "GW_KEY", "prompt_cache": False},
    {"id": "small", "label": "小模型", "provider": "anthropic", "model": "claude-haiku-5-5",
     "base_url": "https://gw.example.com/v1", "api_key_env": "GW_KEY", "prompt_cache": False},
    {"id": "other", "label": "另一个网关", "provider": "openai-compatible", "model": "m1",
     "base_url": "https://other.example.com/v1", "api_key_env": "OTHER_KEY", "stream_usage": False},
]}


@pytest.fixture
def state(inputs) -> CatalogState:
    return CatalogState(str(inputs["ontology"]), semantics=str(inputs["semantics"]))


def _setup(tmp_path, state, main=None):
    path = tmp_path / "models.json"
    path.write_text(json.dumps(main or MAIN, ensure_ascii=False), encoding="utf-8")
    specs = parse_models(json.loads(path.read_text(encoding="utf-8")))

    def load(spec):
        return ModelEntry(spec.id, spec.label, spec.provider, FakeModel(state, name=spec.id), None,
                          spec.default, spec)

    models = ModelSet([load(spec) for spec in specs])
    return path, specs, models, PageModels(str(path), specs, models, load)


def test_connections_are_named_by_their_first_model_and_hide_urls(tmp_path, state) -> None:
    _, _, _, manager = _setup(tmp_path, state)
    view = manager.view()
    assert view["connections"] == [{"id": "c1", "name": "大模型", "provider": "anthropic"},
                                   {"id": "c2", "name": "另一个网关", "provider": "openai-compatible"}]
    text = json.dumps(view, ensure_ascii=False)
    assert "example.com" not in text and "GW_KEY" not in text and "OTHER_KEY" not in text


def test_a_page_model_inherits_its_connection_and_works_at_once(tmp_path, state) -> None:
    path, _, models, manager = _setup(tmp_path, state)
    before = path.read_bytes()
    manager.add({"connection": "c1", "id": "mid", "label": "中模型", "model": "claude-sonnet-5-5",
                 "effort": "medium", "max_tokens": 8000})
    added = next(e for e in models.entries if e.id == "mid")
    assert added.spec.base_url == "https://gw.example.com/v1" and added.spec.prompt_cache is False
    assert connection_key(added.spec) == connection_key(models.entries[0].spec)
    assert models.resolve("mid").id == "mid"  # usable without a restart
    assert path.read_bytes() == before  # the main file is never written
    specs, default = parse_page_file(json.loads(page_path(str(path)).read_text(encoding="utf-8")))
    assert [s.id for s in specs] == ["mid"] and default is None
    public = json.dumps(models.public(), ensure_ascii=False)
    assert "example.com" not in public and "GW_KEY" not in public


@pytest.mark.parametrize("extra", [{"base_url": "https://evil.example.com"}, {"api_key_env": "X"},
                                   {"allow_insecure_http": True}, {"prompt_cache": True}])
def test_the_page_cannot_set_a_connection_field(tmp_path, state, extra) -> None:
    path, _, _, manager = _setup(tmp_path, state)
    with pytest.raises(PageModelsError) as refused:
        manager.add({"connection": "c1", "id": "x", "model": "m", **extra})
    assert refused.value.status == 400
    assert not page_path(str(path)).exists()


def test_an_unknown_connection_or_a_bad_model_writes_nothing(tmp_path, state) -> None:
    path, _, _, manager = _setup(tmp_path, state)
    for payload in ({"connection": "c9", "id": "x", "model": "m"},
                    {"connection": "c1", "id": "Bad Id", "model": "m"},
                    {"connection": "c1", "id": "x", "model": "m", "effort": "huge"},
                    {"connection": "c1", "id": "big", "model": "m"}):
        with pytest.raises(PageModelsError):
            manager.add(payload)
    assert not page_path(str(path)).exists()


def test_exactly_one_default_and_the_page_default_falls_back(tmp_path, state) -> None:
    path, specs, models, manager = _setup(tmp_path, state)
    assert models.default_id == "big"  # the main file's first, no default marked
    manager.add({"connection": "c1", "id": "mid", "model": "m2", "default": True})
    assert models.default_id == "mid" and sum(e.configured_default for e in models.entries) == 1
    manager.set_default("small")  # any model may be made the default
    assert models.default_id == "small"
    manager.set_default("mid")
    manager.delete("mid")  # the page default deleted: back to the main file's
    assert models.default_id == "big"
    document = json.loads(page_path(str(path)).read_text(encoding="utf-8"))
    assert document == {"page_models": 1, "models": [], "default": None}
    assert parse_page_file(document) == ([], None)
    # read again at start: same
    again = PageModels(str(path), specs, ModelSet([e for e in models.entries]), manager.load)
    assert again.view()["models"][0]["default"] is True


def test_only_page_models_change_and_the_side_file_reads_back_at_start(tmp_path, state) -> None:
    path, specs, models, manager = _setup(tmp_path, state)
    for call in (lambda: manager.update({"id": "big", "label": "x"}), lambda: manager.delete("big")):
        with pytest.raises(PageModelsError) as refused:
            call()
        assert refused.value.status == 404
    manager.add({"connection": "c2", "id": "o2", "model": "m2"})
    manager.update({"id": "o2", "label": "改过", "default": True})
    fresh = ModelSet([e for e in models.entries if e.id in {"big", "small", "other"}])
    started = PageModels(str(path), specs, fresh, manager.load)
    row = next(r for r in started.view()["models"] if r["id"] == "o2")
    assert row["label"] == "改过" and row["page"] and row["default"] and row["connection"] == "c2"
    assert next(e for e in fresh.entries if e.id == "o2").spec.stream_usage is False


def test_prompt_cache_true_and_left_out_are_one_connection(tmp_path, state) -> None:
    main = {"models": [
        {"id": "a", "provider": "anthropic", "model": "m", "prompt_cache": True},
        {"id": "b", "provider": "anthropic", "model": "m"},
    ]}
    _, _, _, manager = _setup(tmp_path, state, main)
    assert [c["id"] for c in manager.view()["connections"]] == ["c1"]


def test_a_side_model_whose_connection_left_the_main_file_is_kept_but_skipped(tmp_path, state) -> None:
    path, _, _, manager = _setup(tmp_path, state)
    manager.add({"connection": "c2", "id": "o2", "model": "m2"})
    changed = {"models": [m for m in MAIN["models"] if m["id"] != "other"]}
    path.write_text(json.dumps(changed), encoding="utf-8")
    _, specs, models, again = _setup(tmp_path, state, changed)
    assert any("o2" in w and "no longer" in w for w in again.warnings)
    assert all(e.id != "o2" for e in models.entries)
    stale = next(r for r in again.view()["models"] if r["id"] == "o2")
    assert stale["stale"] and stale["reason"] == "连接已不在启动文件"
    again.delete("o2")
    assert json.loads(page_path(str(path)).read_text(encoding="utf-8"))["models"] == []


def test_a_side_model_with_a_main_id_is_skipped(tmp_path, state) -> None:
    path, _, _, manager = _setup(tmp_path, state)
    page_path(str(path)).write_text(json.dumps({"page_models": 1, "default": None, "models": [
        {"id": "big", "provider": "anthropic", "model": "m", "base_url": "https://gw.example.com/v1",
         "api_key_env": "GW_KEY", "prompt_cache": False}]}), encoding="utf-8")
    _, _, models, again = _setup(tmp_path, state)
    assert any("'big'" in w for w in again.warnings) and [e.id for e in models.entries].count("big") == 1


def test_the_side_file_refuses_a_default_key_in_a_model() -> None:
    from scope_lineage_service.ask.models import ModelsFileError

    with pytest.raises(ModelsFileError):
        parse_page_file({"page_models": 1, "models": [{"id": "a", "provider": "anthropic", "model": "m",
                                                       "default": True}]})
    assert parse_page_file({"page_models": 1, "models": [], "default": "a"}) == ([], "a")


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="permissions")
def test_a_folder_that_cannot_be_written_is_a_409_and_read_only(tmp_path, state) -> None:
    _, _, _, manager = _setup(tmp_path, state)
    os.chmod(tmp_path, 0o555)
    try:
        view = manager.view()
        assert view["writable"] is False and view["reason"]
        with pytest.raises(PageModelsError) as refused:
            manager.add({"connection": "c1", "id": "x", "model": "m"})
        assert refused.value.status == 409
    finally:
        os.chmod(tmp_path, 0o755)


def _server(state, manager, models, **options):
    service = AskService(ToolBox(state, max_sql=8192), models=models)
    service.page_models = manager
    httpd = make_server(state, port=0, quiet=True, ask=service, **options)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    return httpd


def _post(httpd, path, payload):
    status, _, body = _request(httpd, "POST", path, json.dumps(payload).encode("utf-8"),
                               {"Content-Type": "application/json"})
    return status, json.loads(body)


def test_the_http_guards_and_a_round_trip(tmp_path, state) -> None:
    path, _, models, manager = _setup(tmp_path, state)
    httpd = _server(state, manager, models)
    try:
        for extra in ({"base_url": "https://x.example.com"}, {"api_key_env": "X"}, {"allow_insecure_http": True}):
            status, _ = _post(httpd, "/api/ask/models/add", {"connection": "c1", "id": "x", "model": "m", **extra})
            assert status == 400
        assert _post(httpd, "/api/ask/models/add", {"connection": "nope", "id": "x", "model": "m"})[0] == 400
        assert not page_path(str(path)).exists()
        status, view = _post(httpd, "/api/ask/models/add", {"connection": "c1", "id": "mid", "model": "m"})
        assert status == 200 and any(r["id"] == "mid" and r["page"] for r in view["models"])
        status, view = _post(httpd, "/api/ask/models/default", {"id": "mid"})
        assert next(r for r in view["models"] if r["default"])["id"] == "mid"
        assert json.loads(_request(httpd, "GET", "/api/ask/status")[2])["default"] == "mid"
        status, view = _post(httpd, "/api/ask/models/delete", {"id": "mid"})
        assert status == 200 and all(r["id"] != "mid" for r in view["models"])
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_server_other_machines_reach_refuses_with_403(tmp_path, state) -> None:
    _, _, models, manager = _setup(tmp_path, state)
    httpd = _server(state, manager, models, allow_hosts=["box.example"])
    try:
        assert _request(httpd, "GET", "/api/ask/models")[0] == 403
        assert _post(httpd, "/api/ask/models/add", {"connection": "c1", "id": "x", "model": "m"})[0] == 403
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_without_ask_models_the_endpoints_say_not_configured(state) -> None:
    service = AskService(ToolBox(state, max_sql=8192), FakeModel(state, delay=0))
    httpd = make_server(state, port=0, quiet=True, ask=service)
    threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
    try:
        assert _request(httpd, "GET", "/api/ask/models")[0] == 404
    finally:
        httpd.shutdown()
        httpd.server_close()
