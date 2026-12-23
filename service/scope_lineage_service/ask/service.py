"""Conversations and runs for the ask endpoints, in server memory (and on disk with a store).

A conversation is keyed by an unguessable id (``secrets.token_urlsafe``) and holds its
questions' runs and the brief the next question carries. It lives in this process: a
restart loses it, and so does a conversation idle longer than the age limit, or the
least recently used idle one when the count limit is reached. One question runs at a
time per conversation, on its own thread; a cancel stops it at the next model event or
before the next tool call. The page polls a run's events (``events``), waiting on the
run for the next one, so it sees each step as it happens.

The service holds a set of models (``models.ModelSet``): one from ``--ask-model``, or the
list from ``--ask-models``. A question names the model by id (none: the default); a
follow-up may name another one. A model whose provider refuses its credentials is taken
out of the set for the rest of the process; the others keep answering.

With ``trace`` (``--ask-trace DIR``, a ``trace.Tracer``) every run is recorded as it goes,
read-only: the run, its events and its answer are the same with or without it.

Memory (``memory.py``): every question's message starts with today's date (``now``, read
for each question; ``--ask-today`` fixes it for tests) and the conversation's state card,
which replaces the previous question's brief. The finished answer updates the card (only
when the run ends ``done``), and the guard's and the budget's lines are added to the answer
shown. Each question is a numbered turn; the model has a ``recall`` tool bound to this
conversation that returns an earlier turn from the record. With ``store`` (``--ask-store
DIR``, a ``store.Store``) the record is written to disk after every change, so a
conversation dropped from memory or lost in a restart is read back when its id is next used
(a question running at the restart is ``interrupted`` and never touches the card). Without
it the record lives in memory, as conversations always did. At most ``MAX_TURNS`` questions
a conversation.
"""

from __future__ import annotations

import getpass
import logging
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from scope_lineage.cli_catalog_answers import CatalogAnswerError

from . import compare as compare_turns
from . import history_search, memory, reasoning
from .loop import Limits, Model, Run, final_brief, run_question
from .models import ModelEntry, ModelSet
from .store import MAX_TURNS, Store, not_saved, summary
from .store import SCHEMA as STORE_SCHEMA
from .tools import ConversationTools, ToolBox, placeholders_of
from . import steps
from .walk import system_blocks

LOG = logging.getLogger(__name__)

# Long enough for a pasted SQL to review or fix; a longer paste is refused (400) and the
# page asks for it in parts.
MAX_QUESTION_CHARS = 20_000
MAX_RUNS_KEPT = 20
MAX_WAIT = 25.0
MAX_TITLE_CHARS = 80
MAX_NOTE_CHARS = 200
MARK_LEVELS = ("helpful", "confirmed")
# checklist answers on a reasoning view's unconfirmed items (W3): what each kind of item takes
VERDICTS_FOR = {"grain": ("ok", "doubt", "unsure"), "question": ("answer", "unsure"),
                "tentative": ("keep", "change", "unsure")}
VERDICTS = ("ok", "doubt", "unsure", "answer", "keep", "change")
LEVEL_TEXT = {"confirmed": "已确认", "helpful": "提问者认可，未确认"}
MAX_CASES = 3
MAX_SEARCH_HITS = 50


class AskError(Exception):
    """A request the ask service refuses: ``status`` and ``kind`` for the HTTP answer."""

    def __init__(self, status: int, kind: str, message: str) -> None:
        super().__init__(message)
        self.status, self.kind, self.message = status, kind, message


@dataclass
class Conversation:
    id: str
    created: float
    used: float
    brief: str | None = None
    runs: list = field(default_factory=list)
    # the full record: one dict a question (see store.py), and the state card's state
    turns: list = field(default_factory=list)
    state: dict = field(default_factory=memory.new_state)
    started_at: str | None = None
    read_only: bool = False
    title: str | None = None
    owner: str | None = None
    # the record file's size and mtime after this process last read or wrote it: another
    # process (the page's server, an MCP server) that changed it since is read back first
    disk_key: tuple | None = None

    @property
    def running(self) -> Run | None:
        return next((run for run in self.runs if not run.done), None)


class AskService:
    """Asking over one catalog with one model (``model``, None when it cannot work and
    ``reason`` says why) or several (``models``). When no model can answer, the browse page
    and every other endpoint keep working."""

    def __init__(
        self,
        tools: ToolBox,
        model: Model | None = None,
        *,
        reason: str | None = None,
        models: ModelSet | None = None,
        limits: Limits = Limits(),
        max_conversations: int = 20,
        max_idle_seconds: float = 3600.0,
        clock: Callable[[], float] = time.monotonic,
        trace=None,
        now: Callable[[], datetime] | None = None,
        card_budget: int = memory.DEFAULT_CARD_BUDGET,
        store: Store | None = None,
        via: str = "page",
    ) -> None:
        self.tools = tools
        self.models = models if models is not None else ModelSet.single(model, reason)
        self.page_models = None
        self._reasoning_catalog: tuple | None = None  # (catalog inputs, reasoning.Catalog)  # ask.page_models.PageModels, set when started with --ask-models
        self.limits = limits
        self.max_conversations = max_conversations
        self.max_idle_seconds = max_idle_seconds
        self.clock = clock
        self.trace = trace
        self.now = now or (lambda: datetime.now().astimezone())
        self.card_budget = card_budget
        self.store = store
        self.via = via
        self.system = system_blocks(tools.pending, via)
        self._lock = threading.Lock()
        self._conversations: dict[str, Conversation] = {}

    # ------------------------------------------------------------------ status

    @property
    def model(self) -> Model | None:
        """The default model (what a question without a model id gets)."""
        return self.models.default.model

    @property
    def reason(self) -> str | None:
        return self.models.reason

    def status(self) -> dict:
        model = self.model
        return {
            "available": self.models.available,
            "reason": self.models.reason,
            "fake": self.models.fake,
            # the default model, as before several models could be listed
            "model": getattr(model, "name", None),
            "effort": getattr(model, "effort", None),
            "fallback": getattr(model, "fallback", None),
            "default": self.models.default_id,
            "models": self.models.public(),
            "pending": self.tools.pending,
            "executes_sql": False,
            "max_question_chars": MAX_QUESTION_CHARS,
            "limits": self.limits.as_dict(),
            "conversations": {
                "max": self.max_conversations, "max_idle_seconds": self.max_idle_seconds,
                "kept_in_memory": self.store is None, "stored": self.store is not None,
                "max_turns": MAX_TURNS, "card_budget": self.card_budget,
            },
        }

    # ------------------------------------------------------------------ asking

    def ask(self, question: str, conversation_id: str | None = None,
            model_id: str | None = None) -> tuple[Conversation, Run]:
        if not self.models.available:
            raise AskError(503, "ask_unavailable", self.models.reason or "asking is not available")
        try:
            entry = self.models.resolve(model_id)
        except LookupError:
            raise AskError(400, "unknown_model", f"no model {model_id!r} on this server; "
                                                 "GET /api/ask/status lists them") from None
        except ValueError as unavailable:
            raise AskError(409, "model_unavailable",
                           f"model {model_id!r} cannot answer now: {unavailable}") from None
        question = question.strip()
        if not question:
            raise AskError(400, "bad_input", "question is empty")
        if len(question) > MAX_QUESTION_CHARS:
            raise AskError(400, "bad_input", f"question is longer than {MAX_QUESTION_CHARS} characters; "
                           "send it in parts (请分段贴)")
        with self._lock:
            if conversation_id is None:
                self._expire()
                conversation = self._new_conversation()
            else:
                conversation = self._get(conversation_id)
            if conversation.read_only:
                raise AskError(409, "read_only", "this conversation's record has an older format: "
                                                 "it can be read, not continued; start a new one")
            if conversation.running is not None:
                raise AskError(409, "busy", "a question is still running in this conversation; "
                                            "wait for it or cancel it")
            if self.store is not None and self.store.running_elsewhere(conversation.id):
                raise AskError(409, "busy", "another process (the page's server or an MCP server) is "
                                            "answering in this conversation; wait for it there")
            if len(conversation.turns) >= MAX_TURNS:
                raise AskError(409, "conversation_full", f"this conversation has {MAX_TURNS} questions, "
                                                         "the most one keeps; start a new one")
            number = len(conversation.turns) + 1
            now = self.now()
            catalog = memory.catalog_version(self.tools.state.ontology_path)
            card = memory.render_card(conversation.state, turn=number, catalog=catalog)
            run = Run(secrets.token_urlsafe(12), question, conversation.brief,
                      model_id=entry.id, model_label=entry.label, clock=self.clock, follow_up=number > 1,
                      prelude=memory.today_line(now) + "\n" + card)
            if self.trace is not None:
                run.observer = self.trace.observer(conversation.id, run)
            record = {"turn": number, "run": run.id, "status": "running", "question": question,
                      "model": entry.id, "today": now.date().isoformat(), "started": now.isoformat(),
                      "card_chars": len(card), "catalog": catalog, "via": self.via}
            run.on_answer = self._memory_hook(conversation, run, record, catalog, len(card))
            run.on_finish = self._commit_hook(conversation, run, record)
            conversation.turns.append(record)
            conversation.runs.append(run)
            del conversation.runs[:-MAX_RUNS_KEPT]
            conversation.used = self.clock()
            self._save(conversation)
            if self.store is not None:
                self.store.mark_running(conversation.id, run.id)
        tools = ConversationTools(self.tools, self._recall_for(conversation), self.cases_for(conversation.id),
                                  asker=lambda: "\n".join(str(t.get("question") or "") for t in conversation.turns))
        thread = threading.Thread(target=self._answer, args=(conversation, run, entry, tools, record),
                                  daemon=True, name=f"ask-{run.id}")
        thread.start()
        return conversation, run

    def _answer(self, conversation: Conversation, run: Run, entry: ModelEntry,
                tools: ConversationTools, record: dict) -> None:
        try:
            run_question(run, entry.model, tools, self.system, self.limits)
        except Exception as error:  # noqa: BLE001 -- a bug must still end the run for the page
            if not run.done:
                run.finish("error", reason="internal", detail=f"{type(error).__name__}: {error}",
                           usage=None)
        last = run.events[-1] if run.events else {}
        if last.get("reason") == "credentials":
            self.models.mark_unavailable(
                entry.id, f"the model provider refused the credentials: {last.get('detail')}")

    def _commit_hook(self, conversation: Conversation, run: Run, record: dict):
        """What the run calls as it finishes, before it is done and emits ``finished``: the
        brief and the turn's record, under the lock, so a follow-up asked the moment the page
        sees ``finished`` reads the state this answer left."""

        def hook(status: str) -> None:
            with self._lock:
                conversation.used = self.clock()
                if run.answer is not None:
                    conversation.brief = run.answer["brief"]
                run.store_problem = self._finish_record(conversation, run, record, status)
                if self.store is not None:
                    self.store.clear_running(conversation.id, run.id)

        return hook

    def events(self, conversation_id: str, run_id: str, after: int, wait: float) -> dict:
        with self._lock:
            run = self._run(conversation_id, run_id)
        events, done = run.wait_events(max(0, after), min(max(0.0, wait), MAX_WAIT))
        return {"run": run.id, "status": run.status, "done": done, "events": events,
                "next": after + len(events)}

    def cancel(self, conversation_id: str) -> dict:
        with self._lock:
            conversation = self._get(conversation_id)
            run = conversation.running
        if run is None:
            return {"conversation": conversation_id, "cancelled": None}
        run.cancel()
        return {"conversation": conversation_id, "cancelled": run.id}

    def conversation(self, conversation_id: str) -> dict:
        with self._lock:
            conversation = self._get(conversation_id)
            return {
                "conversation": conversation.id,
                "brief": conversation.brief,
                "runs": [{"run": run.id, "question": run.question, "status": run.status,
                          "follow_up": run.is_follow_up, "model": run.model_id,
                          "model_label": run.model_label} for run in conversation.runs],
                "turns": [_turn_summary(item) for item in conversation.turns],
                "memory": memory.view(conversation.state),
                "read_only": conversation.read_only,
                "stored": self.store is not None,
                "title": summary(self._document(conversation))["title"],
            }

    # ------------------------------------------------------------------ the history

    def conversations(self) -> dict:
        """Every conversation, newest first: the store's records, or (without a store) the
        ones in memory. A conversation answering now says so (``running``)."""
        with self._lock:
            if self.store is not None:
                rows = self.store.list()
            else:
                rows = sorted((summary({**self._document(c), "schema": STORE_SCHEMA})
                               for c in self._conversations.values()),
                              key=lambda row: str(row["updated"] or ""), reverse=True)
            running = {c.id for c in self._conversations.values() if c.running is not None}
            if self.store is not None:
                running |= self.store.running_ids()
            return {"conversations": [{**row, "running": row["conversation"] in running} for row in rows],
                    "stored": self.store is not None}

    def rename(self, conversation_id: str, title: str) -> dict:
        title = (title or "").strip()
        if not 1 <= len(title) <= MAX_TITLE_CHARS:
            raise AskError(400, "bad_input", f"a title takes 1 to {MAX_TITLE_CHARS} characters")
        with self._lock:
            conversation = self._get(conversation_id)
            if conversation.read_only:
                raise AskError(409, "read_only", "this conversation's record has an older format: "
                                                 "it can be read, not renamed")
            conversation.title = title
            self._save_or_refuse(conversation)
            return {**summary({**self._document(conversation), "schema": STORE_SCHEMA}),
                    "running": conversation.running is not None}

    def delete(self, conversation_id: str) -> dict:
        """Forget a conversation: its record goes to the store's trash (never removed)."""
        with self._lock:
            conversation = self._conversations.get(conversation_id or "")
            if conversation is not None and conversation.running is not None:
                raise AskError(409, "busy", "a question is still running in this conversation; "
                                            "wait for it or cancel it")
            if self.store is not None and self.store.running_elsewhere(conversation_id or ""):
                raise AskError(409, "busy", "another process is answering in this conversation; "
                                            "wait for it")
            try:
                moved = self.store.delete(conversation_id or "") if self.store is not None else False
            except OSError as error:
                raise AskError(503, "not_saved", not_saved(error).replace("这次的改动没有存进历史", "没有删掉")) from error
            if conversation is None and not moved:
                raise AskError(404, "conversation_gone", "no such conversation")
            self._conversations.pop(conversation_id, None)
            return {"conversation": conversation_id, "deleted": True,
                    "trash": moved}

    # ------------------------------------------------------------------ marks and search

    def mark(self, conversation_id: str, run_id: str, level: str | None, note: str | None = None) -> dict:
        """Mark one answer 有用 (``helpful``) or 已确认 (``confirmed``, with an optional note),
        or clear its mark (``None``). Only a finished answer is marked."""
        if level is not None and level not in MARK_LEVELS:
            raise AskError(400, "bad_input", "level takes helpful, confirmed or null")
        note = (note or "").strip()
        if len(note) > MAX_NOTE_CHARS:
            raise AskError(400, "bad_input", f"a note takes at most {MAX_NOTE_CHARS} characters")
        with self._lock:
            conversation = self._get(conversation_id)
            if conversation.read_only:
                raise AskError(409, "read_only", "this conversation's record has an older format: "
                                                 "it can be read, not marked")
            record = next((item for item in conversation.turns if item.get("run") == run_id), None)
            if record is None:
                raise AskError(404, "run_gone", "no such answer in this conversation")
            if record.get("status") != "done" or not record.get("answer"):
                raise AskError(409, "not_answered", "only a finished answer can be marked")
            if level is None:
                record.pop("mark", None)
            else:
                record["mark"] = {"level": level, "at": self.now().isoformat(), "by": _local_user(),
                                  **({"note": note} if note else {})}
            self._save_or_refuse(conversation)
            return {"conversation": conversation.id, "run": run_id, "turn": record.get("turn"),
                    "mark": record.get("mark")}

    def _documents(self) -> list[dict]:
        """Every conversation's record: the store's, or (without a store) the ones in memory."""
        if self.store is not None:
            return self.store.records()
        return [self._document(c) for c in self._conversations.values()]

    def search(self, text: str, *, cases_only: bool = False, limit: int = 20) -> dict:
        """Turns of every conversation that share words with ``text``, best first."""
        text = (text or "").strip()
        if not text:
            raise AskError(400, "bad_input", "q is empty")
        with self._lock:
            found = history_search.entries(self._documents(), lambda d: summary({**d, "schema": STORE_SCHEMA})["title"])
        if cases_only:
            found = [entry for entry in found if isinstance(entry.record.get("mark"), dict)]
        ranked = history_search.rank(found, text)
        hits = [{
            "conversation": entry.conversation, "title": entry.title, "turn": entry.record.get("turn"),
            "run": entry.record.get("run"), "question": entry.record.get("question"),
            "snippet": history_search.snippet(entry.record, text), "mark": entry.record.get("mark"),
            "updated": entry.record.get("finished") or entry.updated, "score": round(score, 3),
        } for score, entry in ranked[:max(1, min(limit, MAX_SEARCH_HITS))]]
        return {"hits": hits, "total": len(ranked), "stored": self.store is not None}

    def page_documents(self) -> list[dict]:
        """Every conversation's record with its ``title``, for the browsing pages (W6)."""
        with self._lock:
            documents = list(self._documents())
        return [{**d, "title": summary({**d, "schema": STORE_SCHEMA})["title"]} for d in documents]

    def cases_for(self, conversation_id: str):
        """``search_cases`` bound to a conversation: marked answers of the other ones."""
        def cases(text: str) -> tuple[bool, str, dict]:
            with self._lock:
                found = history_search.entries(self._documents(), lambda d: "")
            found = [entry for entry in found if entry.conversation != conversation_id
                     and isinstance(entry.record.get("mark"), dict)
                     and entry.record["mark"].get("level") in MARK_LEVELS and history_search.turn_sql(entry.record)]
            ranked = history_search.rank(found, text)[:MAX_CASES]
            if not ranked:
                return True, "没有相近的参考案例（只查被标为「已确认」或「有用」的回答）。", {"cases": []}
            now = memory.catalog_version(self.tools.state.ontology_path)
            lines = ["参考案例（只是线索：表、列、条件都要在本轮材料里重新核对、找到依据，SQL 照样过 check_sql；"
                     "和本轮材料不符就按本轮写，并在答案里说明和案例哪里不同）："]
            data = []
            for number, (_, entry) in enumerate(ranked, 1):
                record, mark = entry.record, entry.record["mark"]
                level = mark.get("level")
                when = str(mark.get("at") or record.get("finished") or "")[:10]
                lines.append(f"{number}. [{LEVEL_TEXT[level]}] 问题：{record.get('question')}（{when}"
                             + (f"；依据：{mark['note']}" if mark.get("note") else "") + "）")
                if level == "helpful":
                    lines.append("   未经确认：不能单独作为某个口径的依据。")
                then = record.get("catalog")
                if not then:
                    lines.append(f"   目录版本：当时没有记录，现在 {now}——按目录已变对待，逐项重新核对。")
                elif then != now:
                    lines.append(f"   目录版本：当时 {then}，现在 {now}——目录已变，表、列、口径要逐项重新核对。")
                else:
                    lines.append(f"   目录版本：{now}（和现在相同）。")
                lines.append("   当时的 SQL：\n```sql\n" + history_search.turn_sql(record).strip() + "\n```")
                data.append({"conversation": entry.conversation, "turn": record.get("turn"), "level": level,
                             "question": record.get("question"), "catalog": then, "same_catalog": then == now})
            return True, "\n".join(lines), {"cases": data}
        return cases

    # ------------------------------------------------------------------ memory

    def _check(self, sql: str) -> tuple:
        try:
            return self.tools.state.check_sql(sql).result, None
        except CatalogAnswerError as error:
            return None, error.message
        except Exception as error:  # noqa: BLE001 -- a refused check is a card line, not a crash
            return None, f"{type(error).__name__}: {error}"

    def _memory_hook(self, conversation: Conversation, run: Run, record: dict, catalog: str,
                     card_chars: int):
        """What the loop calls with the finished answer: the card's next state (kept on the
        run, committed only when the run ends ``done``) and what the answer shows."""
        number = record["turn"]

        def hook(text: str, segments: list) -> dict:
            with self._lock:
                messages = {item["turn"]: item["question"] for item in conversation.turns}
                state = conversation.state
            outcome = memory.apply_turn(state, turn=number, question=record["question"], answer=text,
                                        segments=segments, user_messages=messages, check=self._check,
                                        catalog=catalog, plan=steps.plan_of(run.events))
            state, archived, card_next = memory.compact(outcome["state"], turn=number + 1,
                                                        budget=self.card_budget)
            notices = list(outcome["guard"])
            switch = outcome.get("table_switch")
            if switch and switch["line"]:
                notices.append(switch["line"])
            if outcome["statements_over"]:
                notices.append(outcome["statements_over"])
            archived_line = memory.archive_notice(state, archived)
            if archived_line:
                notices.append(archived_line)
            if state.get("missing_streak", 0) >= 2:
                notices.append(f"（连续 {state['missing_streak']} 轮没有交回可用的增量块：这个模型可能不适合"
                               "多轮对话，状态卡里由模型给的字段停在更早的版本。）")
            outcome.update(state=state, archived=archived, card_next=card_next)
            event = {
                "turn": number, "topic": outcome["topic"], "topic_name": outcome["topic_name"],
                "version": outcome["version"], "new_version": outcome["new_version"],
                "block": outcome["block_status"], "problems": outcome["problems"],
                "sql_missing": outcome["sql_missing"],
                "segments": [{k: v for k, v in item.items() if k != "sql"} for item in outcome["segments"]],
                "notices": notices, "guard": outcome["guard"], "archived": archived,
                "table_switch": switch,
                "gaps": [{k: gap[k] for k in ("missing", "column", "proposed", "turn")}
                         for gap in outcome["gaps"]],
                "view": memory.view(state),
                "asks": [{**item, "check": memory._check_summary(item["check"], item["check_error"]),
                          "placeholders": placeholders_of(item["check"] or {})} for item in outcome["asks"]],
            }
            run.note("memory", turn=number, block=outcome["block_status"], problems=outcome["problems"],
                     sql_missing=outcome["sql_missing"], card_chars=card_chars,
                     card_chars_next=len(card_next), archived=archived, guard=outcome["guard"],
                     statements_over=bool(outcome["statements_over"]), table_switch=switch,
                     notices=notices)
            return {"sql": outcome["sql"], "check": outcome["check"], "check_error": outcome["check_error"],
                    "notices": notices, "event": event, "outcome": outcome}

        return hook

    def _recall_for(self, conversation: Conversation):
        """``recall`` bound to this conversation: the model passes turn, topic, version only."""
        def recall(turn: int | None = None, topic: int | None = None, version: int | None = None):
            with self._lock:
                turns = list(conversation.turns)
            return memory.recall(turns, turn=turn, topic=topic, version=version)
        return recall

    # ------------------------------------------------------------------ the record

    def _finish_record(self, conversation: Conversation, run: Run, record: dict,
                       status: str | None = None) -> str | None:
        """With the lock held: the turn's record once its run ended (``status``, by default the
        run's); the card moves only on done."""
        status = status or run.status
        record["status"] = status
        record["finished"] = self.now().isoformat()
        hits = {e.get("id"): (e.get("data") or {}).get("hit_ids") for e in run.events
                if e.get("type") == "tool_result"}
        record["tools"] = [{"name": e.get("name"), "input": e.get("input"),
                            **({"hits": hits[e.get("id")]} if hits.get(e.get("id")) is not None else {})}
                           for e in run.events if e.get("type") == "tool_call"]
        if status == "done" and run.answer is not None:
            record["answer"] = run.answer["text"]
            record["view"] = _answer_view(run)
            outcome = (run.memory or {}).get("outcome")
            if outcome is not None:
                conversation.state = outcome["state"]
                record.update(segments=outcome["segments"], block=outcome["block"],
                              block_status=outcome["block_status"], problems=outcome["problems"],
                              topic=outcome["topic"], version=outcome["version"],
                              card_after=outcome["card_next"], notices=(run.memory or {}).get("notices"),
                              table_switch=outcome.get("table_switch"))
            else:
                record.update(segments=[{"index": i, "sql": sql, "role": None, "version": None, "topic": None}
                                        for i, sql in enumerate(memory.sql_segments(run.answer["text"]), 1)],
                              block_status="unread")
            record["reasoning"] = self._reasoning(conversation, record)
            record["steps"] = self._steps(run, record)
        return self._save(conversation)

    def _steps(self, run: Run, record: dict) -> dict | None:
        """The turn's four-step view (``steps.build``) from this run's events, the parsed
        block and the catalog loaded now. None when it cannot be drawn; the answer stands."""
        try:
            sql = (run.answer or {}).get("sql")
            check = (run.memory or {}).get("check")
            if check is None and sql:
                check, _ = self._check(sql)
            return steps.build(run.events, record.get("block"), record.get("answer") or "", sql, check,
                               self.tools.state, ((run.memory or {}).get("outcome") or {}).get("asks"))
        except Exception:  # noqa: BLE001 -- a view the rules cannot draw is left out, logged
            logging.getLogger(__name__).exception("steps view failed for turn %s", record.get("turn"))
            return None

    def _reasoning(self, conversation: Conversation, record: dict) -> dict | None:
        """The turn's reasoning view, computed once from the catalog loaded now (never
        replayed later: the catalog may change). None when there is no SQL to read or the
        rules fail -- the answer itself is unaffected."""
        try:
            inputs = self.tools.state.inputs()
            if self._reasoning_catalog is None or self._reasoning_catalog[0] is not inputs:
                self._reasoning_catalog = (inputs, reasoning.Catalog(inputs.document, inputs.semantics))
            # what the model read: its catalog_context calls run again on the same catalog
            texts = [self.tools.call("catalog_context", call.get("input") or {}).text
                     for call in record.get("tools") or [] if call.get("name") == "catalog_context"]
            return reasoning.build(list(conversation.turns), record["turn"], self._reasoning_catalog[1],
                                   sources=reasoning.context_sections(texts))
        except Exception:  # noqa: BLE001 -- a view the rules cannot draw is left out, logged
            logging.getLogger(__name__).exception("reasoning view failed for turn %s", record.get("turn"))
            return None

    def reasoning(self, conversation_id: str, run_id: str) -> dict:
        """A turn's stored reasoning view and the checklist verdicts given on it
        (``pending``: the run has not been recorded as finished yet -- ask again)."""
        with self._lock:
            conversation = self._get(conversation_id)
            record = next((item for item in conversation.turns if item.get("run") == run_id), None)
            if record is None:
                raise AskError(404, "run_gone", "no such answer in this conversation")
            turns = list(conversation.turns)
            return {"conversation": conversation.id, "turn": record.get("turn"), "run": run_id,
                    "question": record.get("question"),
                    "pending": record.get("status") == "running",
                    "reasoning": record.get("reasoning"), "steps": record.get("steps"),
                    "verdicts": record.get("verdicts") or {},
                    "compare": compare_turns.compare(turns, record),
                    "compare_asks": compare_turns.compare_asks(turns, record),
                    "topic_label": compare_turns.topic_label(turns, record),
                    "latest": record is turns[-1],
                    "answered_by": next((t.get("question") for t in turns
                                         if (t.get("turn") or 0) == (record.get("turn") or 0) + 1), None),
                    "read_only": conversation.read_only}

    def verdict(self, conversation_id: str, run_id: str, ref: str, verdict: str | None,
                note: str | None = None) -> dict:
        """One checklist answer on a turn's unconfirmed item (``ref`` from its reasoning view):
        kept per (turn, ref), the newest wins; None clears it. The catalog text the item showed,
        the catalog version and the table document's digest are kept with it, so a later
        change of the catalog can be told."""
        if verdict is not None and verdict not in VERDICTS:
            raise AskError(400, "bad_input", "verdict takes " + ", ".join(VERDICTS) + " or null")
        note = (note or "").strip()
        if len(note) > MAX_NOTE_CHARS:
            raise AskError(400, "bad_input", f"a note takes at most {MAX_NOTE_CHARS} characters")
        with self._lock:
            conversation = self._get(conversation_id)
            if conversation.read_only:
                raise AskError(409, "read_only", "this conversation's record has an older format: it can be read only")
            record = next((item for item in conversation.turns if item.get("run") == run_id), None)
            if record is None:
                raise AskError(404, "run_gone", "no such answer in this conversation")
            item = next((u for u in ((record.get("reasoning") or {}).get("unconfirmed") or []) if u.get("ref") == ref), None)
            if item is None:
                raise AskError(404, "ref_gone", "no such item in this answer's checklist")
            if verdict not in (None, *VERDICTS_FOR.get(item.get("kind"), ())):
                raise AskError(400, "bad_input", f"a {item.get('kind')} item takes "
                                                 + ", ".join(VERDICTS_FOR.get(item.get("kind"), ())))
            verdicts = dict(record.get("verdicts") or {})
            if verdict is None:
                verdicts.pop(ref, None)
            else:
                table = item.get("table")
                document = ((self.tools.state.inputs().semantics or {}).get(table) if table else None)
                verdicts[ref] = {"verdict": verdict, "at": self.now().isoformat(), "by": _local_user(),
                                 "kind": item.get("kind"), "name": item.get("name"), "table": table,
                                 "question": item.get("question"),
                                 "text": item.get("source") if item.get("kind") == "grain" else item.get("text"),
                                 "catalog_version": record.get("catalog"),
                                 "semantics_digest": _digest(document) if document else None,
                                 **({"note": note} if note else {})}
            record["verdicts"] = verdicts
            self._save_or_refuse(conversation)
            return {"conversation": conversation.id, "run": run_id, "turn": record.get("turn"),
                    "verdicts": verdicts}

    def challenged(self) -> dict:
        """Every checklist answer other than 「没问题 / 就这样算」, grouped by catalog item,
        each with the turns it came from and whether the catalog has changed since."""
        semantics = self.tools.state.inputs().semantics
        with self._lock:
            documents = self._documents()
        groups: dict = {}
        for document in documents:
            for record in document.get("turns") or []:
                if not isinstance(record, dict):
                    continue
                for ref, item in (record.get("verdicts") or {}).items():
                    if not isinstance(item, dict) or item.get("verdict") in ("ok", "keep"):
                        continue
                    group = groups.setdefault(ref, {"ref": ref, "kind": item.get("kind"), "name": item.get("name"),
                                                    "table": item.get("table"), "question": item.get("question"),
                                                    "counts": {}, "entries": []})
                    group["counts"][item["verdict"]] = group["counts"].get(item["verdict"], 0) + 1
                    if item.get("kind") == "tentative":
                        state, now = "not_catalog", None
                    else:
                        state, now = reasoning.catalog_text(semantics, ref)
                    if state == "found":
                        state = "same" if now == item.get("text") else "changed"
                    group["entries"].append({
                        "conversation": document.get("conversation"), "turn": record.get("turn"),
                        "run": record.get("run"), "question_asked": record.get("question"),
                        "verdict": item.get("verdict"), "note": item.get("note"), "at": item.get("at"),
                        "text": item.get("text"), "catalog": state, "text_now": now if state == "changed" else None})
        items = sorted(groups.values(), key=lambda g: (-len(g["entries"]), g["ref"]))
        for group in items:
            group["entries"].sort(key=lambda e: e.get("at") or "", reverse=True)
        return {"items": items, "total": sum(len(g["entries"]) for g in items)}

    def _document(self, conversation: Conversation) -> dict:
        document = {"conversation": conversation.id, "created": conversation.started_at,
                    "updated": self.now().isoformat(), "state": conversation.state,
                    "turns": conversation.turns}
        if conversation.title:
            document["title"] = conversation.title
        if conversation.owner:
            document["owner"] = conversation.owner
        return document

    def _save(self, conversation: Conversation) -> str | None:
        """Write the record; a line for the asker when it could not be written."""
        if self.store is None or conversation.read_only:
            return None
        now = self.store.stat_key(conversation.id)
        if conversation.disk_key is not None and now is not None and now != conversation.disk_key:
            self._merge_from_disk(conversation)
        problem = self.store.save(self._document(conversation))
        conversation.disk_key = self.store.stat_key(conversation.id)
        return problem

    def _save_or_refuse(self, conversation: Conversation) -> None:
        """For a change the asker made by hand (a title, a mark): say so when it was not written."""
        problem = self._save(conversation)
        if problem:
            raise AskError(503, "not_saved", problem)

    def _merge_from_disk(self, conversation: Conversation) -> None:
        """Another process changed the record while this one held it (only while a question
        ran here): keep what only the page writes -- marks, checklist verdicts and the title --
        before writing."""
        document = self.store.peek(conversation.id) if self.store is not None else None
        if not document:
            return
        disk_verdicts = {item.get("run"): item.get("verdicts") for item in document.get("turns") or []
                         if isinstance(item, dict) and item.get("run") and isinstance(item.get("verdicts"), dict)}
        for item in conversation.turns:
            theirs = disk_verdicts.get(item.get("run")) or {}
            ours = dict(item.get("verdicts") or {})
            for ref, value in theirs.items():
                mine = ours.get(ref)
                if isinstance(value, dict) and (not isinstance(mine, dict)
                                                or str(value.get("at") or "") > str(mine.get("at") or "")):
                    ours[ref] = value
            if ours:
                item["verdicts"] = ours
        marks = {item.get("run"): item.get("mark") for item in document.get("turns") or []
                 if isinstance(item, dict) and item.get("run")}
        for item in conversation.turns:
            theirs, ours = marks.get(item.get("run")), item.get("mark")
            if isinstance(theirs, dict) and (not isinstance(ours, dict)
                                             or str(theirs.get("at") or "") > str(ours.get("at") or "")):
                item["mark"] = theirs
        if isinstance(document.get("title"), str) and document["title"]:
            conversation.title = document["title"]

    # ------------------------------------------------------------------ the conversations

    def _new_conversation(self) -> Conversation:
        self._make_room()
        now = self.clock()
        conversation = Conversation(secrets.token_urlsafe(24), now, now,
                                    started_at=self.now().isoformat(), owner=_local_user())
        self._conversations[conversation.id] = conversation
        return conversation

    def _make_room(self) -> None:
        if len(self._conversations) >= self.max_conversations:
            idle = [c for c in self._conversations.values() if c.running is None]
            if not idle:
                raise AskError(503, "too_many_conversations",
                               "every conversation this server keeps is answering a question")
            oldest = min(idle, key=lambda c: c.used)
            del self._conversations[oldest.id]

    def _get(self, conversation_id: str) -> Conversation:
        self._expire()
        conversation = self._conversations.get(conversation_id or "")
        if (conversation is not None and self.store is not None and conversation.running is None
                and not conversation.read_only
                and self.store.stat_key(conversation.id) != conversation.disk_key):
            # another process wrote the record since: read it back
            del self._conversations[conversation.id]
            conversation = None
        if conversation is None and self.store is not None:
            conversation = self._load(conversation_id or "")
        if conversation is None:
            where = ("it is not in the store either" if self.store is not None
                     else "conversations live in server memory only, unless the server has --ask-store")
            raise AskError(404, "conversation_gone",
                           f"no such conversation: it expired, or the server restarted ({where})")
        return conversation

    def _load(self, conversation_id: str) -> Conversation | None:
        document = self.store.load(conversation_id)
        if document is None:
            return None
        self._make_room()
        now = self.clock()
        state = memory.new_state()
        if isinstance(document.get("state"), dict):
            state.update(document["state"])
        turns = [item for item in document.get("turns") or [] if isinstance(item, dict)]
        read_only = bool(document.get("read_only"))
        try:
            memory.render_card(state, turn=len(turns) + 1, catalog="")
            memory.view(state)
        except Exception as error:  # noqa: BLE001 -- a record of another shape is read, not continued
            LOG.warning("ask store: %s has a state this build cannot read (%s: %s); opened read-only",
                        conversation_id, type(error).__name__, error)
            state, read_only = memory.new_state(), True
        conversation = Conversation(conversation_id, now, now, turns=turns[-MAX_TURNS:], state=state,
                                    started_at=document.get("created"), read_only=read_only,
                                    title=_text_or_none(document.get("title")),
                                    owner=_text_or_none(document.get("owner")))
        conversation.disk_key = self.store.stat_key(conversation_id)
        self._conversations[conversation.id] = conversation
        return conversation

    def _run(self, conversation_id: str, run_id: str) -> Run:
        conversation = self._get(conversation_id)
        run = next((run for run in conversation.runs if run.id == run_id), None)
        if run is None:
            raise AskError(404, "run_gone", "no such run in this conversation")
        return run

    def _expire(self) -> None:
        now = self.clock()
        for conversation in list(self._conversations.values()):
            if conversation.running is None and now - conversation.used > self.max_idle_seconds:
                del self._conversations[conversation.id]


def _turn_summary(record: dict) -> dict:
    """A turn as the page lists it (a conversation read back from the store has no runs).
    ``view`` is what the page draws the answer from, as it drew it live (``_answer_view``);
    a turn recorded before the view was kept gets the SQL and the brief read from its text;
    a turn with no answer has none."""
    return {"turn": record.get("turn"), "question": record.get("question"), "status": record.get("status"),
            "topic": record.get("topic"), "version": record.get("version"), "answer": record.get("answer"),
            "notices": record.get("notices") or [], "run": record.get("run"), "mark": record.get("mark"),
            "view": record.get("view") or _view_from_text(record)}


# What of the answer event the record keeps: what the page needs to draw the answer again.
_VIEW_KEYS = ("sql", "brief", "brief_missing", "placeholders", "process", "memory")


def _answer_view(run: Run) -> dict | None:
    """The run's last answer event, cut to what the page draws, with the run's usage."""
    answers = [event for event in run.events if event.get("type") == "answer"]
    if not answers:
        return None
    view = {key: answers[-1].get(key) for key in _VIEW_KEYS}
    view["usage"] = run.usage
    return view


def _view_from_text(record: dict) -> dict | None:
    """A view for a turn recorded before ``view`` was kept: the brief read from the answer
    text as the loop reads it, and the first SQL segment (as the loop shows when no state
    card was read). No process view, memory or usage: those were never recorded."""
    text = record.get("answer")
    if not text:
        return None
    brief = final_brief(text)
    segments = [item.get("sql") for item in record.get("segments") or [] if item.get("sql")]
    return {"sql": segments[0] if segments else None, "brief": brief or "", "brief_missing": brief is None,
            "placeholders": None, "process": None, "memory": None, "usage": None}


def _digest(document) -> str:
    import hashlib
    import json

    return hashlib.sha256(json.dumps(document, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def _local_user() -> str | None:
    try:
        return getpass.getuser() or None
    except Exception:  # noqa: BLE001 -- no user name (no LOGNAME, no pwd entry) is not an error
        return None


def _text_or_none(value) -> str | None:
    return value if isinstance(value, str) and value else None
