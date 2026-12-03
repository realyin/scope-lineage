"""The ask store: every conversation's full record on disk, so it survives a restart.

On by default, in ``default_directory``: ``$SCOPE_LINEAGE_HOME/ask/<folder>-<hash>/`` (the
home is ``~/.scope-lineage`` when the variable is unset), one folder per catalog, keyed by the
absolute path of its ``ontology.json`` -- never beside the catalog, which is often in a
repository or on a shared drive, while the record holds the asker's words, pasted SQL and
pasted results. ``--ask-store DIR`` names another place, ``--no-ask-store`` keeps
conversations in memory only. The directory is created with mode 0700; each conversation
is one file, ``DIR/<conversation id>.json``, mode 0600 (on Windows, which has no such modes, the
folder's own access rights apply), rewritten whole after every change
through a temporary file and ``os.replace`` (a crash leaves the old or the new file, never half).

The file (``schema: "ask-store/1"``) holds ``conversation``, ``created``, ``updated``, the
state card's state (``memory.py``) and ``turns``: per question its number, ``status``,
``question``, ``answer`` (the text shown, guard lines included), ``segments`` (every SQL block
with its role and the version code gave the current one), ``block`` (the parsed increment
block), ``block_status``, ``topic``, ``card_after`` (the card the next question carries),
``tools`` (each call's name and arguments, never the result text), ``model``, ``started`` and
``finished``. At most ``MAX_TURNS`` questions a conversation. Two optional fields: ``title``
(set when the asker renames the conversation; the list otherwise shows the first question)
and ``owner`` (the local user who started it; recorded, not yet used to filter).

``list`` summarises every record, newest first, and ``records`` gives the records themselves
(for search); both read a file again only when its size or modification time changed. ``delete`` moves a record into ``DIR/trash/`` (mode 0700), never
removes it: emptying the trash is the person's.

A file of another schema version is read but never written: the conversation can be shown
and recalled, not continued. A question still ``running`` when the file is read (the server
stopped mid-answer) is marked ``interrupted``; it never updated the card.

Two processes may share a store (the page's server and an MCP server over the same catalog).
While a question runs, its process keeps ``DIR/<conversation id>.running`` (its pid and the
run id). A running question whose marker names a live process is not marked interrupted,
and another process refuses to ask in that conversation meanwhile; a marker whose process is
gone is removed when next read. Each turn records where it was asked (``via``: ``page`` or
``mcp``); the list shows the first turn's.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
from pathlib import Path

LOG = logging.getLogger(__name__)
SCHEMA = "ask-store/1"
MAX_TURNS = 200
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
TITLE_CHARS = 40
LAST_QUESTION_CHARS = 60
TRASH = "trash"
RUNNING = ".running"
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ACCESS_DENIED = 5
_STILL_ACTIVE = 259
# Windows refuses to replace a file another process holds open (a page or an MCP server reading
# the same record): wait and try again, about two seconds in all, before giving up.
# Read once; tests patch this rather than the process-wide ``os.name``.
_WINDOWS = os.name == "nt"
_REPLACE_TRIES = 8
_REPLACE_WAIT = 0.05


def _replace(source: Path | str, target: Path) -> None:
    """``os.replace``, tried again on Windows while the target is held open elsewhere."""
    for attempt in range(_REPLACE_TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if not _WINDOWS or attempt == _REPLACE_TRIES - 1:
                raise
            time.sleep(_REPLACE_WAIT * 2 ** attempt)


def _windows_process_alive(pid: int) -> bool:
    """Whether a process exists and has not exited, asked without touching it (Windows)."""
    import ctypes
    from ctypes import wintypes

    kernel32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:   # no such process, or one we may not open (alive, someone else's)
        return getattr(ctypes, "get_last_error")() == _ERROR_ACCESS_DENIED
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == _STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _alive(pid: int) -> bool:
    """Whether the process that wrote a ``.running`` marker still runs. On Windows
    ``os.kill`` is no probe -- signal 0 is ``CTRL_C_EVENT`` there and any other number
    terminates the process -- so the process is looked up instead."""
    if pid == os.getpid():
        return True
    if _WINDOWS:
        return _windows_process_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:   # alive, someone else's
        return True
    except OSError:
        return False
    return True


def not_saved(error: OSError) -> str:
    held = isinstance(error, PermissionError)
    why = "记录文件正被别的程序打开（另一个问数页面或 MCP 服务在读它）" if held else f"{type(error).__name__}: {error}"
    return f"这次的改动没有存进历史：{why}。服务重启前这个对话仍在内存里；下一次改动会再写一次。"


def default_directory(ontology_path: str | os.PathLike) -> Path:
    """Where a catalog's conversations go when no ``--ask-store`` is given."""
    home = os.environ.get("SCOPE_LINEAGE_HOME")
    root = Path(home) if home else Path.home() / ".scope-lineage"
    catalog = Path(ontology_path).resolve()
    folder = re.sub(r"[^\w.-]", "_", catalog.parent.name)[:40] or "catalog"
    digest = hashlib.sha256(str(catalog).encode("utf-8")).hexdigest()[:8]
    return root / "ask" / f"{folder}-{digest}"


def summary(document: dict) -> dict:
    """What the list shows of one record."""
    turns = [item for item in document.get("turns") or [] if isinstance(item, dict)]
    first = next((str(item.get("question") or "") for item in turns if item.get("question")), "")
    last = next((str(item.get("question") or "") for item in reversed(turns) if item.get("question")), "")
    title = document.get("title") if isinstance(document.get("title"), str) else None
    levels = [item["mark"].get("level") for item in turns if isinstance(item.get("mark"), dict)]
    return {
        "conversation": document.get("conversation"),
        "title": title or first[:TITLE_CHARS] or "（空对话）",
        "titled": bool(title),
        "created": document.get("created"),
        "updated": document.get("updated") or document.get("created"),
        "turns": len(turns),
        "last_question": last[:LAST_QUESTION_CHARS],
        "owner": document.get("owner") if isinstance(document.get("owner"), str) else None,
        "read_only": document.get("schema") != SCHEMA,
        "confirmed": levels.count("confirmed"),
        "helpful": levels.count("helpful"),
        "via": next((item.get("via") for item in turns if isinstance(item.get("via"), str)), None),
    }


class Store:
    """The conversation files under ``directory`` (created, mode 0700, when missing)."""

    def __init__(self, directory: str | os.PathLike) -> None:
        self.directory = Path(directory)
        if not self.directory.exists():
            self.directory.mkdir(parents=True, mode=0o700)
            os.chmod(self.directory, 0o700)
        elif not self.directory.is_dir():
            raise NotADirectoryError(f"{directory} is not a directory")
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[tuple[int, int], dict, dict]] = {}

    def path(self, conversation_id: str) -> Path | None:
        if not _SAFE_ID.fullmatch(conversation_id or ""):
            return None
        return self.directory / f"{conversation_id}.json"

    def save(self, document: dict) -> str | None:
        """Write one conversation's document whole (atomic). A failure is logged, not raised,
        and returned as a line for the asker (None when written)."""
        path = self.path(document.get("conversation", ""))
        if path is None:
            LOG.warning("ask store: not a conversation id, nothing written")
            return "这次的改动没有存进历史：对话编号不合规"
        data = json.dumps({**document, "schema": SCHEMA}, ensure_ascii=False, indent=1).encode("utf-8")
        try:
            with self._lock:
                # mkstemp creates the file readable and writable by its owner only (0600 on
                # POSIX); no os.fchmod, which Windows does not have.
                fd, temporary = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=self.directory)
                try:
                    try:
                        view = memoryview(data)
                        while view:
                            view = view[os.write(fd, view):]
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                    _replace(temporary, path)
                except BaseException:
                    with contextlib.suppress(OSError):
                        os.unlink(temporary)
                    raise
        except OSError as error:
            LOG.warning("ask store: could not write %s: %s", path.name, error)
            return not_saved(error)
        return None

    def stat_key(self, conversation_id: str) -> tuple[int, int] | None:
        """The record file's size and modification time, or None when there is none."""
        path = self.path(conversation_id)
        if path is None:
            return None
        try:
            stat = path.stat()
        except OSError:
            return None
        return (stat.st_size, stat.st_mtime_ns)

    # ------------------------------------------------------------------ running markers

    def _marker(self, conversation_id: str) -> Path | None:
        path = self.path(conversation_id)
        return path.with_suffix(RUNNING) if path is not None else None

    def mark_running(self, conversation_id: str, run_id: str) -> None:
        """Say this process is answering in the conversation (a failure is logged)."""
        marker = self._marker(conversation_id)
        if marker is None:
            return
        try:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "run": run_id, "started": time.time()}, handle)
        except OSError as error:
            LOG.warning("ask store: could not write %s: %s", marker.name, error)

    def clear_running(self, conversation_id: str, run_id: str) -> None:
        """Remove this process's marker for that run (another's is left alone)."""
        marker = self._marker(conversation_id)
        held = self._read_marker(marker)
        if held is not None and held.get("pid") == os.getpid() and held.get("run") == run_id:
            try:
                marker.unlink()
            except OSError:
                pass

    def running_elsewhere(self, conversation_id: str) -> dict | None:
        """The marker of another live process answering in the conversation, or None. A
        marker whose process is gone is removed."""
        marker = self._marker(conversation_id)
        held = self._read_marker(marker)
        if held is None or held.get("pid") == os.getpid():
            return None
        if _alive(held["pid"]):
            return held
        try:
            marker.unlink()
        except OSError:
            pass
        return None

    def running_ids(self) -> set[str]:
        """The conversations some live process (this one included) is answering in."""
        found = set()
        for marker in self.directory.glob(f"*{RUNNING}"):
            held = self._read_marker(marker)
            if held is not None and _alive(held["pid"]):
                found.add(marker.name[: -len(RUNNING)])
        return found

    @staticmethod
    def _read_marker(marker: Path | None) -> dict | None:
        if marker is None:
            return None
        try:
            held = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(held, dict) or not isinstance(held.get("pid"), int):
            return None
        return held

    # ------------------------------------------------------------------ records

    def peek(self, conversation_id: str) -> dict | None:
        """The record as it is on disk, changing nothing (None when absent or unreadable)."""
        path = self.path(conversation_id)
        if path is None or not path.is_file():
            return None
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return document if isinstance(document, dict) and document.get("conversation") == conversation_id else None

    def load(self, conversation_id: str) -> dict | None:
        """The conversation's document, or None when there is no such file (or it is
        unreadable, which is logged). ``read_only`` is true for another schema version;
        a ``running`` question is marked ``interrupted`` (and written back when writable),
        unless another live process is answering it (its running marker)."""
        path = self.path(conversation_id)
        if path is None or not path.is_file():
            return None
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            LOG.warning("ask store: could not read %s: %s", path.name, error)
            return None
        if not isinstance(document, dict) or document.get("conversation") != conversation_id:
            LOG.warning("ask store: %s is not this conversation's record", path.name)
            return None
        read_only = document.get("schema") != SCHEMA
        changed = False
        elsewhere = self.running_elsewhere(conversation_id)
        for turn in [] if elsewhere else document.get("turns") or []:
            if isinstance(turn, dict) and turn.get("status") == "running":
                turn["status"] = "interrupted"
                changed = True
        document["read_only"] = read_only
        if changed and not read_only:
            self.save({key: value for key, value in document.items() if key != "read_only"})
        return document

    def _read_all(self) -> list[tuple[dict, dict]]:
        """Every readable record with its summary; a file that cannot be read is skipped (and
        logged), one unchanged since the last read comes from the cache."""
        found = []
        seen = set()
        for path in self.directory.glob("*.json"):
            name = path.stem
            if not _SAFE_ID.fullmatch(name):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            key = (stat.st_size, stat.st_mtime_ns)
            seen.add(name)
            cached = self._cache.get(name)
            if cached is not None and cached[0] == key:
                found.append((cached[1], cached[2]))
                continue
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                LOG.warning("ask store: could not read %s: %s", path.name, error)
                continue
            if not isinstance(document, dict) or document.get("conversation") != name:
                LOG.warning("ask store: %s is not a conversation's record", path.name)
                continue
            row = summary(document)
            self._cache[name] = (key, row, document)
            found.append((row, document))
        for name in set(self._cache) - seen:
            del self._cache[name]
        return found

    def list(self) -> list[dict]:
        """Every record's summary, the most recently updated first."""
        rows = [row for row, _ in self._read_all()]
        return sorted(rows, key=lambda row: str(row.get("updated") or ""), reverse=True)

    def records(self) -> list[dict]:
        """Every readable record (shared with the cache: read, never change)."""
        return [document for _, document in self._read_all()]

    def delete(self, conversation_id: str) -> bool:
        """Move the record into the trash; False when there is no such record."""
        path = self.path(conversation_id)
        if path is None or not path.is_file():
            return False
        trash = self.directory / TRASH
        with self._lock:
            if not trash.exists():
                trash.mkdir(mode=0o700)
                os.chmod(trash, 0o700)
            target = trash / path.name
            if target.exists():
                target = trash / f"{path.stem}-{time.strftime('%Y%m%d%H%M%S')}-{os.getpid()}-{time.monotonic_ns()}.json"
            _replace(path, target)
        self._cache.pop(conversation_id, None)
        return True
