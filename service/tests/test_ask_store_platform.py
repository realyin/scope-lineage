"""The ask store on a platform without POSIX file-descriptor calls (Windows).

0.23.0's ``Store.save`` called ``os.fchmod``, which Windows' ``os`` does not have: every
save raised ``AttributeError`` (not the ``OSError`` it catches), so every question failed
with ``internal`` and a 0-byte ``.tmp-*.json`` was left behind. And ``_alive`` probed another
process's marker with ``os.kill(pid, 0)``, which on Windows is not a probe: signal 0 is
``CTRL_C_EVENT`` there, and any other number terminates the process.
"""

from __future__ import annotations

import os
import stat
import sys

import pytest

from scope_lineage_service.ask import store as store_module
from scope_lineage_service.ask.store import Store


def _document(conversation: str = "c1") -> dict:
    return {"conversation": conversation, "created": "t", "updated": "t", "turns": []}


def test_save_works_without_fchmod(tmp_path, monkeypatch):
    monkeypatch.delattr(os, "fchmod", raising=False)
    store = Store(tmp_path / "ask")
    store.save(_document())
    assert (tmp_path / "ask" / "c1.json").is_file()
    assert store.load("c1")["conversation"] == "c1"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_a_saved_conversation_is_readable_by_its_owner_only(tmp_path):
    store = Store(tmp_path / "ask")
    store.save(_document())
    assert stat.S_IMODE((tmp_path / "ask" / "c1.json").stat().st_mode) == 0o600


@pytest.mark.parametrize("error", [OSError("disk full"), AttributeError("no such call")])
def test_a_failed_save_leaves_no_temporary_file(tmp_path, monkeypatch, error):
    store = Store(tmp_path / "ask")

    def broken_write(fd, data):
        raise error

    monkeypatch.setattr(store_module.os, "write", broken_write)
    if isinstance(error, OSError):
        store.save(_document())          # logged, not raised
    else:
        with pytest.raises(AttributeError):
            store.save(_document())
    assert sorted(p.name for p in (tmp_path / "ask").iterdir()) == []


def test_on_windows_liveness_never_sends_a_signal(monkeypatch):
    def no_kill(pid, sig):
        raise AssertionError("os.kill must not be used on Windows")

    asked = []
    monkeypatch.setattr(store_module.os, "name", "nt")
    monkeypatch.setattr(store_module.os, "kill", no_kill)
    monkeypatch.setattr(store_module, "_windows_process_alive", lambda pid: asked.append(pid) or pid == 41)
    assert store_module._alive(41) is True
    assert store_module._alive(42) is False
    assert asked == [41, 42]


def test_on_posix_liveness_still_probes_with_signal_zero(monkeypatch):
    sent = []
    monkeypatch.setattr(store_module.os, "name", "posix")
    monkeypatch.setattr(store_module.os, "kill", lambda pid, sig: sent.append((pid, sig)))
    assert store_module._alive(424242) is True
    assert sent == [(424242, 0)]


class _FakeKernel32:
    """Stands in for kernel32 so the Windows lookup runs here (CI has no Windows runner)."""

    def __init__(self, handle: int, exit_code: int = 259, last_error: int = 0) -> None:
        self.handle, self.exit_code, self.last_error, self.closed = handle, exit_code, last_error, []
        self.OpenProcess = self._function(lambda access, inherit, pid: self.handle)
        self.GetExitCodeProcess = self._function(self._exit_code)
        self.CloseHandle = self._function(lambda handle: self.closed.append(handle) or 1)

    @staticmethod
    def _function(body):
        class Function:
            argtypes = restype = None

            def __call__(self, *args):
                return body(*args)

        return Function()

    def _exit_code(self, handle, reference):
        reference._obj.value = self.exit_code
        return 1


@pytest.mark.parametrize(
    ("kernel", "alive"),
    [
        (_FakeKernel32(handle=7, exit_code=259), True),          # still active
        (_FakeKernel32(handle=7, exit_code=0), False),           # exited
        (_FakeKernel32(handle=0, last_error=87), False),         # no such process
        (_FakeKernel32(handle=0, last_error=5), True),           # someone else's
    ],
    ids=["running", "exited", "missing", "access_denied"],
)
def test_the_windows_lookup_reads_the_exit_code(monkeypatch, kernel, alive):
    import ctypes

    monkeypatch.setattr(ctypes, "WinDLL", lambda name, use_last_error=False: kernel, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: kernel.last_error, raising=False)
    assert store_module._windows_process_alive(1234) is alive
    assert kernel.closed == ([7] if kernel.handle else [])
