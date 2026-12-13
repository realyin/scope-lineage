"""Models added on the page (W4): kept in ``<FILE>.page.json`` beside the ``--ask-models``
file, which is never written.

A *connection* is everything in a model but ``id``, ``label``, ``model``, ``effort``,
``max_tokens`` and ``default``: the provider, ``base_url``, ``api_key_env``,
``allow_insecure_http`` and the provider's gateway switches. Two models of the main file
whose specs (defaults filled in) agree on all of those share a connection. The page picks
one by its number and sees only its name (the label of the first model using it) -- never
a URL or a variable name -- and fills in the rest; it cannot make a connection or change one.

The side file is ``{"page_models": 1, "models": [...], "default": "<id>" | null}``. Each
model is a whole entry (its connection's fields copied in), checked by the same per-model
check as the main file, without a ``default`` key: the default is the top-level one. On
reading: an id the main file has, or a model whose connection no main model has any more,
is skipped with a warning (the latter stays in the file and shows as 「连接已不在启动文件」,
only deletable). The default is the side file's when that model is there and can answer,
else the main file's.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import fields
from pathlib import Path
from typing import Callable

from .models import (
    ModelEntry,
    ModelSet,
    ModelsFileError,
    ModelSpec,
    _replace,
    _spec,
)

PAGE_FORMAT = 1
PER_MODEL = ("id", "label", "model", "effort", "max_tokens", "default")
CONNECTION_FIELDS = tuple(f.name for f in fields(ModelSpec) if f.name not in PER_MODEL)
# what a page request may set; anything else (a base_url, a variable name, a switch) is refused
PAGE_FIELDS = {"connection", "id", "label", "model", "effort", "max_tokens", "default"}


class PageModelsError(Exception):
    """A page request refused: ``status`` (400, 404, 409) and the sentence to show."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def page_path(models_path: str) -> Path:
    return Path(f"{models_path}.page.json")


def connection_key(spec: ModelSpec) -> tuple:
    return tuple(getattr(spec, name) for name in CONNECTION_FIELDS)


def connections(specs: list[ModelSpec]) -> list[dict]:
    """The main file's connections in order of first use: ``{id: "c1"…, name, key}``."""
    found: list[dict] = []
    for spec in specs:
        key = connection_key(spec)
        if not any(item["key"] == key for item in found):
            found.append({"id": f"c{len(found) + 1}", "name": spec.label, "key": key, "spec": spec})
    return found


def _as_item(spec: ModelSpec) -> dict:
    """A whole entry for the side file: the per-model fields and the connection's."""
    item = {"id": spec.id, "label": spec.label, "provider": spec.provider, "model": spec.model}
    for name in CONNECTION_FIELDS:
        if name == "provider":
            continue
        value = getattr(spec, name)
        if value is None:
            continue
        if name in ("fallback", "prompt_cache", "eager_input_streaming", "adaptive_thinking") and \
                spec.provider != "anthropic":
            continue
        if name in ("stream_usage", "max_tokens_field") and spec.provider != "openai-compatible":
            continue
        item[name] = value
    item["effort"] = spec.effort
    if spec.max_tokens is not None:
        item["max_tokens"] = spec.max_tokens
    return item


def parse_page_file(document) -> tuple[list[ModelSpec], str | None]:
    """The side file's models (checked one by one as the main file's are) and its default."""
    where = "the page models file"
    if not isinstance(document, dict) or document.get("page_models") != PAGE_FORMAT:
        raise ModelsFileError(f"{where} must be an object with \"page_models\": {PAGE_FORMAT}")
    unknown = sorted(set(document) - {"page_models", "models", "default"})
    if unknown:
        raise ModelsFileError(f"{where}: unknown field(s): {', '.join(unknown)}")
    items = document.get("models", [])
    if not isinstance(items, list):
        raise ModelsFileError(f"{where}: models must be a list")
    specs, seen = [], set()
    for number, item in enumerate(items, 1):
        if isinstance(item, dict) and "default" in item:
            raise ModelsFileError(f"{where}: model {number} has a default key; the default is the "
                                  "file's top-level \"default\"")
        spec = _spec(item, number)
        if spec.id in seen:
            raise ModelsFileError(f"{where}: the id {spec.id!r} is used twice")
        seen.add(spec.id)
        specs.append(spec)
    default = document.get("default")
    if default is not None and not isinstance(default, str):
        raise ModelsFileError(f"{where}: default takes a model id or null")
    return specs, default


def merge(main: list[ModelSpec], page: list[ModelSpec]) -> tuple[list[ModelSpec], list[ModelSpec], list[str]]:
    """``(kept page models, stale page models, warnings)``: a page model whose id the main
    file has is dropped; one whose connection the main file no longer has is stale."""
    ids = {spec.id for spec in main}
    keys = {connection_key(spec) for spec in main}
    kept, stale, warnings = [], [], []
    for spec in page:
        if spec.id in ids:
            warnings.append(f"page model {spec.id!r} skipped: the --ask-models file has that id")
        elif connection_key(spec) not in keys:
            warnings.append(f"page model {spec.id!r} skipped: its connection is no longer in the "
                            "--ask-models file (delete it on the page)")
            stale.append(spec)
        else:
            kept.append(spec)
    return kept, stale, warnings


class PageModels:
    """The page's models of one running service: reads the side file at start, and on each
    change writes it and puts the new list in ``models.entries`` (a running question keeps
    the model it started with)."""

    def __init__(self, models_path: str, main: list[ModelSpec], models: ModelSet,
                 load: Callable[[ModelSpec], ModelEntry]) -> None:
        self.path = page_path(models_path)
        self.main = main
        self.models = models
        self.load = load
        self.lock = threading.Lock()
        self.connections = connections(main)
        self.page: list[ModelSpec] = []
        self.stale: list[ModelSpec] = []
        self.default: str | None = None
        self.warnings: list[str] = []
        self._loaded: dict[str, ModelEntry] = {}
        if self.path.exists():
            try:
                specs, default = parse_page_file(json.loads(self.path.read_text(encoding="utf-8")))
            except (OSError, ValueError, ModelsFileError) as error:
                message = getattr(error, "message", None) or str(error)
                self.warnings.append(f"{self.path}: not read ({message}); the page models are left out")
            else:
                self.page, self.stale, warnings = merge(main, specs)
                self.warnings += warnings
                self.default = default
        self._apply()

    # ---------------------------------------------------------------- reading

    def writable(self) -> tuple[bool, str | None]:
        folder = self.path.parent
        if not os.access(folder, os.W_OK):
            return False, f"the folder of the models file ({folder}) cannot be written"
        if self.path.exists() and not os.access(self.path, os.W_OK):
            return False, f"{self.path.name} cannot be written"
        return True, None

    def view(self) -> dict:
        writable, reason = self.writable()
        default = self.models.default_id
        page_ids = {spec.id for spec in self.page}
        rows = []
        for entry in self.models.entries:
            spec = entry.spec
            rows.append({"id": entry.id, "label": entry.label, "model": spec.model if spec else None,
                         "effort": spec.effort if spec else None,
                         "max_tokens": spec.max_tokens if spec else None,
                         "connection": self._connection_of(spec), "page": entry.id in page_ids,
                         "stale": False, "available": entry.available, "reason": entry.reason,
                         "default": entry.id == default})
        for spec in self.stale:
            rows.append({"id": spec.id, "label": spec.label, "model": spec.model, "effort": spec.effort,
                         "max_tokens": spec.max_tokens, "connection": None, "page": True, "stale": True,
                         "available": False, "reason": "连接已不在启动文件", "default": False})
        return {"connections": [{"id": c["id"], "name": c["name"], "provider": c["spec"].provider}
                                for c in self.connections],
                "models": rows, "writable": writable, "reason": reason}

    def _connection_of(self, spec: ModelSpec | None) -> str | None:
        if spec is None:
            return None
        key = connection_key(spec)
        return next((c["id"] for c in self.connections if c["key"] == key), None)

    # ---------------------------------------------------------------- changing

    def add(self, payload: dict) -> dict:
        with self.lock:
            self._check_fields(payload)
            connection = next((c for c in self.connections if c["id"] == payload.get("connection")), None)
            if connection is None:
                raise PageModelsError(400, "connection takes one of "
                                      + ", ".join(c["id"] for c in self.connections))
            item = {name: payload[name] for name in ("id", "label", "model", "effort", "max_tokens")
                    if payload.get(name) is not None or (name == "effort" and "effort" in payload)}
            base = _as_item(connection["spec"])
            for name in ("id", "label", "model", "effort", "max_tokens"):
                base.pop(name, None)
            spec = self._checked({**base, **item})
            taken = {s.id for s in self.main} | {s.id for s in self.page} | {s.id for s in self.stale}
            if spec.id in taken:
                raise PageModelsError(409, f"the id {spec.id!r} is taken")
            page = [*self.page, spec]
            default = spec.id if payload.get("default") is True else self.default
            self._write(page, self.stale, default)
            return self.view()

    def update(self, payload: dict) -> dict:
        with self.lock:
            self._check_fields(payload)
            if "connection" in payload:
                raise PageModelsError(400, "a page model's connection cannot change: delete it and add it again")
            current = next((s for s in self.page if s.id == payload.get("id")), None)
            if current is None:
                raise PageModelsError(404, "only a model added on the page can be changed")
            item = _as_item(current)
            for name in ("label", "model", "effort", "max_tokens"):
                if name in payload:
                    if payload[name] is None and name != "effort":
                        item.pop(name, None)
                    else:
                        item[name] = payload[name]
            spec = self._checked(item)
            page = [spec if s.id == spec.id else s for s in self.page]
            default = self.default
            if payload.get("default") is True:
                default = spec.id
            elif payload.get("default") is False and default == spec.id:
                default = None
            self._write(page, self.stale, default)
            return self.view()

    def delete(self, model_id: str) -> dict:
        with self.lock:
            if not any(s.id == model_id for s in [*self.page, *self.stale]):
                raise PageModelsError(404, "only a model added on the page can be deleted")
            page = [s for s in self.page if s.id != model_id]
            stale = [s for s in self.stale if s.id != model_id]
            self._write(page, stale, None if self.default == model_id else self.default)
            return self.view()

    def set_default(self, model_id: str | None) -> dict:
        """Any model may become the default; None goes back to the main file's."""
        with self.lock:
            if model_id is not None and not any(e.id == model_id for e in self.models.entries):
                raise PageModelsError(404, f"no model {model_id!r}")
            self._write(self.page, self.stale, model_id)
            return self.view()

    @staticmethod
    def _check_fields(payload: dict) -> None:
        unknown = sorted(set(payload) - PAGE_FIELDS)
        if unknown:
            raise PageModelsError(400, "the page sets a model's id, label, model, effort, max_tokens "
                                  f"and default only; not {', '.join(unknown)} (a connection is "
                                  "changed in the --ask-models file)")

    @staticmethod
    def _checked(item: dict) -> ModelSpec:
        try:
            return _spec(item, 1)
        except ModelsFileError as error:
            raise PageModelsError(400, error.message.replace("--ask-models: ", "")) from None

    def _write(self, page: list[ModelSpec], stale: list[ModelSpec], default: str | None) -> None:
        writable, reason = self.writable()
        if not writable:
            raise PageModelsError(409, reason)
        document = {"page_models": PAGE_FORMAT, "models": [_as_item(s) for s in [*page, *stale]],
                    "default": default}
        parse_page_file(json.loads(json.dumps(document)))  # what is written reads back
        text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
        try:
            handle, temp = tempfile.mkstemp(prefix=".page-", suffix=".json", dir=self.path.parent)
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                out.write(text)
            os.replace(temp, self.path)
        except OSError as error:
            raise PageModelsError(409, f"cannot write {self.path.name}: {error.strerror or error}") from None
        self.page, self.stale, self.default = page, stale, default
        self._apply()

    def _apply(self) -> None:
        """The main models, then the page's, with the default the page chose when it can
        answer, else the main file's."""
        main_entries = [e for e in self.models.entries if e.spec is None or e.id in {s.id for s in self.main}]
        if not main_entries:
            main_entries = list(self.models.entries)
        page_entries = []
        for spec in self.page:
            entry = self._loaded.get(spec.id)
            if entry is None or entry.spec != spec:
                entry = self.load(_replace(spec, default=False))
                self._loaded[spec.id] = entry
            page_entries.append(entry)
        entries = [*main_entries, *page_entries]
        main_default = next((s.id for s in self.main if s.default), None)
        chosen = next((e.id for e in entries if e.id == self.default and e.available), None) or main_default
        for entry in entries:
            entry.configured_default = entry.id == chosen
        self.models.entries[:] = entries
