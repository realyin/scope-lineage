"""One question: model turns and catalog tool calls until an answer, a stop or a cap.

A manual loop rather than the SDK's tool runner, for four reasons: every step is reported
to the page as it happens (an event per turn, tool call and result); a cancel or the wall
clock can stop a turn in flight, and the tool-call cap can refuse single calls while the
model still gets to answer; the fallback boundary rule decides which blocks are echoed and
which tool calls run; and the loop talks to the model through one small seam (``Model``),
so it is tested without the SDK or a network and the SDK is imported only by the class
that implements the seam (``anthropic_model``).

The seam takes ``{"system", "tools", "messages", "max_tokens"}`` and returns the turn as
plain data: ``{"content": [blocks as dicts], "stop_reason", "stop_details", "usage",
"model"}``. It raises ``Cancelled`` when ``should_stop()`` turned true mid-turn,
``InvalidToolInput`` when a streamed tool input was not JSON (the turn is asked again,
at most twice in a row), and ``ModelError`` for anything else the provider or the SDK
reports.

Each request's ``max_tokens`` is the per-turn limit, what is left of the question's output
cap, and the model's own ``max_tokens`` when it has one (privately hosted models often take
far fewer per request). A turn may say ``usage_estimated`` (an endpoint that reported no
usage); the turn event and the question's total then say so.

Stop reasons: ``tool_use`` runs the calls (in order, all results back in one user
message, a failed call as ``is_error``); ``end_turn`` is the answer; ``pause_turn`` sends
the turn back to be continued; ``refusal`` stops the question; ``max_tokens`` drops that
turn (its calls are not run: a cut-off input may still parse) and asks it once more with
``CONCISE`` added to the last user message (a ``retry`` event, reason ``max_tokens``); a
second ``max_tokens`` in the question stops it.

A follow-up question starts a fresh message list holding the previous question's brief
and the new question -- the walk's multi-turn rule (carry the brief, not the transcript),
which also keeps every replayed thinking block inside the conversation that produced it.
On the service a run carries a ``prelude`` instead of the brief: today's date and the state
card (``memory.py``), so each question's message starts with ``今天：…``. Its ``on_answer``
hook turns the finished answer into the card's next state: it picks the SQL segment marked
当前版 (not simply the first), runs its check and returns the guard's lines, which are added
to the answer shown. Without a prelude and a hook the run is what it always was.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .memory import block_text, sql_segments
from .process import build_process
from .tools import ToolBox, placeholders_of

LOG = logging.getLogger(__name__)

MIN_TURN_TOKENS = 1024
MAX_BRIEF_CHARS = 16_000
JSON_RETRIES = 2
PLAN_REFUSALS = 2
CHOOSE_REFUSALS = 2
EMPTY_RETRIES = 1
# the stop reasons a reply without tool calls may end with and still be the answer; None is a
# gateway that reports none (its text is taken as given)
_ANSWER_STOPS = {None, "end_turn", "stop_sequence", "tool_use"}
CONCISE = ("（上一次回答超出了输出上限，什么也没交回。这次请简洁作答：SQL 写完整，"
           "说明缩短，不重复已经写过的内容。）")
USAGE_FIELDS = (
    "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
)
# blocks of a declined attempt that may be echoed before the last fallback block
_ECHO_BEFORE_FALLBACK = {"text", "fallback"}


class Cancelled(Exception):
    """The turn was stopped because ``should_stop()`` became true."""


class InvalidToolInput(Exception):
    """A streamed tool input was not JSON; the turn holds no call to answer, so ask again."""


class ModelError(Exception):
    """The provider or the SDK refused or failed; ``kind`` is a short machine word."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind, self.message = kind, message


class Model(Protocol):
    name: str

    def turn(self, request: dict, should_stop: Callable[[], bool]) -> dict: ...


@dataclass(frozen=True)
class Limits:
    max_turns: int = 30
    max_tool_calls: int = 40
    max_output_tokens: int = 128_000
    max_seconds: float = 900.0
    max_tokens_per_turn: int = 64_000

    def as_dict(self) -> dict:
        return {
            "max_turns": self.max_turns, "max_tool_calls": self.max_tool_calls,
            "max_output_tokens": self.max_output_tokens, "max_seconds": self.max_seconds,
        }


@dataclass
class Run:
    """One question's run: the events the page polls, numbered from 1."""

    id: str
    question: str
    brief: str | None = None
    model_id: str | None = None
    model_label: str | None = None
    clock: Callable[[], float] = time.monotonic
    events: list = field(default_factory=list)
    status: str = "running"
    answer: dict | None = None
    # Optional: called with every event, and with the notes the events leave out (``note``);
    # what --ask-trace records (``trace.py``). It never changes the events or the run.
    observer: Callable[[dict], None] | None = field(default=None, repr=False, compare=False)
    # Optional, set by the service: the text before the question (today's date and the state
    # card), and the hook that reads the finished answer into the conversation's memory.
    prelude: str | None = field(default=None, repr=False)
    on_answer: Callable[[str, list], dict | None] | None = field(default=None, repr=False, compare=False)
    memory: dict | None = field(default=None, repr=False, compare=False)
    # Set by the service from the turn number: the brief is kept in memory only, so after a
    # restart a follow-up has none. Without it, a run is a follow-up when it carries a brief.
    follow_up: bool | None = None

    @property
    def is_follow_up(self) -> bool:
        return self.follow_up if self.follow_up is not None else bool(self.brief)
    # Optional, set by the service: called with the final status before the run is done and
    # ``finished`` is emitted (it commits the turn's record), so no one sees the run done
    # before its record is.
    on_finish: Callable[[str], None] | None = field(default=None, repr=False, compare=False)
    # The usage the run ends with, set by ``finish`` before ``on_finish`` runs, so the turn's
    # record can keep it.
    usage: dict | None = field(default=None, repr=False, compare=False)
    # set by on_finish when the record could not be written: the finished event carries it
    store_problem: str | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.started = self.clock()
        self._changed = threading.Condition()
        self._cancel = threading.Event()

    def emit(self, kind: str, status: str | None = None, **data) -> dict:
        """Add an event; with ``status``, the run's status changes in the same step, so no
        poll sees the run done without its ``finished`` event."""
        with self._changed:
            event = {"seq": len(self.events) + 1, "type": kind,
                     "t": round(self.clock() - self.started, 1), **data}
            if status is not None:
                event["status"] = status
                self.status = status
            self.events.append(event)
            self._changed.notify_all()
        self._observe(event)
        return event

    def note(self, kind: str, **data) -> None:
        """Tell the observer something the page's events do not carry; no event is added."""
        if self.observer is not None:
            self._observe({"type": kind, **data})

    def _observe(self, item: dict) -> None:
        if self.observer is None:
            return
        try:
            self.observer(item)
        except Exception as error:  # noqa: BLE001 -- recording never stops the run
            LOG.warning("ask trace: observer failed on %s: %s", item.get("type"), error)

    def finish(self, status: str, **data) -> None:
        self.usage = data.get("usage")
        if self.on_finish is not None:
            try:
                self.on_finish(status)
            except Exception as error:  # noqa: BLE001 -- the page must still see the end
                LOG.warning("ask: committing the run's record failed: %s", error)
        if self.store_problem:
            data["store_problem"] = self.store_problem
        self.emit("finished", status=status, model_id=self.model_id, **data)

    @property
    def done(self) -> bool:
        return self.status != "running"

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def wait_events(self, after: int, timeout: float) -> tuple[list, bool]:
        """The events after number ``after``, waiting up to ``timeout`` seconds for one."""
        with self._changed:
            if len(self.events) <= after and not self.done and timeout > 0:
                self._changed.wait_for(lambda: len(self.events) > after or self.done, timeout)
            return list(self.events[after:]), self.done


def question_text(question: str, brief: str | None, prelude: str | None = None) -> str:
    if prelude:
        return f"{prelude}\n\n问题：{question}"
    if not brief:
        return f"问题：{question}"
    return f"上一题的简报：\n```text\n{brief}\n```\n\n问题：{question}"


def echo_content(content: list) -> list:
    """The assistant content to send back: before the last ``fallback`` block only its text
    and fallback blocks (the declined attempt's thinking and calls are left out, the boundary
    stays where it was); everything after it as it came."""
    boundary = _last_fallback(content)
    if boundary < 0:
        return list(content)
    return [b for b in content[:boundary] if b.get("type") in _ECHO_BEFORE_FALLBACK] + content[boundary:]


def _last_fallback(content: list) -> int:
    for index in range(len(content) - 1, -1, -1):
        if content[index].get("type") == "fallback":
            return index
    return -1


def _text_of(content: list) -> str:
    return "".join(block.get("text") or "" for block in content
                   if block.get("type") == "text" and isinstance(block.get("text") or "", str))


def thinking_of(result: dict) -> dict:
    """How much the model thought in this turn, never the thinking itself: ``blocks``, the
    ``chars`` of their text, and ``hidden`` (blocks that came without any: redacted, or left
    out by the provider). An adapter that drops the thinking says its ``thinking_chars``."""
    blocks = [b for b in result["content"] if b.get("type") in ("thinking", "redacted_thinking")]
    sizes = [len(b.get("thinking") or "") for b in blocks]
    dropped = int(result.get("thinking_chars") or 0)
    return {"blocks": len(blocks) + bool(dropped), "chars": sum(sizes) + dropped, "hidden": sizes.count(0)}


def _model_name(value) -> str | None:
    return value.get("model") if isinstance(value, dict) else value


def final_sql(answer: str) -> str | None:
    return next(iter(sql_segments(answer)), None)


def final_brief(answer: str) -> str | None:
    """The answer's last ```text block that starts with 话题 or 问题 (the brief, or the
    increment block it now is), cut to ``MAX_BRIEF_CHARS``."""
    brief = block_text(answer)
    return brief[:MAX_BRIEF_CHARS] if brief else None


class _Question:
    """The state of one run_question call."""

    def __init__(self, run: Run, model: Model, tools: ToolBox, system: list, limits: Limits):
        self.run, self.model, self.tools, self.system, self.limits = run, model, tools, system, limits
        self.definitions = tools.definitions()
        self.messages: list = [{"role": "user", "content": [
            {"type": "text", "text": question_text(run.question, run.brief, run.prelude)}]}]
        self.usage = dict.fromkeys(USAGE_FIELDS, 0)
        self.estimated = False
        self.turns = self.tool_calls = self.json_retries = self.strikes = 0
        self.nameless = self.empties = 0
        self.concise = False
        self.deadline = run.started + limits.max_seconds
        # the plan tool, when offered, comes first; after PLAN_REFUSALS refused turns the
        # question goes on without one (a model that never calls it must still answer)
        self.planning = any(tool.get("name") == "plan" for tool in self.definitions)
        self.planned = False
        self.plan_refusals = 0
        # choose, when offered, comes before the first catalog_context or check_sql (the tables are
        # chosen there); either is refused at most CHOOSE_REFUSALS times
        self.choosing = any(tool.get("name") == "choose" for tool in self.definitions)
        self.chose = False
        self.choose_refusals = 0

    def expired(self) -> bool:
        return self.run.clock() > self.deadline

    def should_stop(self) -> bool:
        return self.run.cancelled or self.expired()

    def totals(self) -> dict:
        totals = {**self.usage, "turns": self.turns, "tool_calls": self.tool_calls}
        if self.estimated:
            totals["estimated"] = True
        return totals

    def stop(self, status: str, reason: str | None = None, detail=None) -> None:
        self.run.finish(status, reason=reason, detail=detail, usage=self.totals())

    def interrupted(self) -> bool:
        if self.run.cancelled:
            self.stop("cancelled")
            return True
        if self.expired():
            self.stop("cap_reached", "seconds")
            return True
        return False

    # ------------------------------------------------------------------ steps

    def next_turn(self) -> dict | None:
        """One model turn, or None when the question has stopped."""
        if self.interrupted():
            return None
        if self.turns >= self.limits.max_turns:
            self.stop("cap_reached", "turns")
            return None
        remaining = self.limits.max_output_tokens - self.usage["output_tokens"]
        if remaining < MIN_TURN_TOKENS:
            self.stop("cap_reached", "output_tokens")
            return None
        cap = min(self.limits.max_tokens_per_turn, remaining)
        per_model = getattr(self.model, "max_tokens", None)
        if isinstance(per_model, int) and per_model > 0:
            cap = min(cap, per_model)  # private models often take far fewer per request
        request = {
            "system": self.system, "tools": self.definitions, "messages": self.messages,
            "max_tokens": cap,
        }
        self.run.note("request", messages=self.messages)
        try:
            result = self.model.turn(request, self.should_stop)
        except Cancelled:
            if not self.interrupted():
                self.stop("cancelled")
            return None
        except InvalidToolInput as error:
            self.json_retries += 1
            if self.json_retries > JSON_RETRIES:
                self.stop("error", "invalid_tool_input", str(error))
                return None
            self.run.emit("retry", reason="invalid_tool_input")
            return self.next_turn()
        except ModelError as error:
            self.stop("error", error.kind, error.message)
            return None
        self.json_retries = 0
        self.turns += 1
        if result.get("usage_estimated"):
            self.estimated = True
        usage = result.get("usage") or {}
        for name in USAGE_FIELDS:
            self.usage[name] += int(usage.get(name) or 0)
        return result

    def again(self, reason: str, count: str, limit: int, detail: str) -> bool:
        """Ask the turn again (a ``retry`` event) unless ``count`` already reached ``limit``,
        then stop the question with ``reason``. True when it is asked again."""
        setattr(self, count, getattr(self, count) + 1)
        if getattr(self, count) > limit:
            self.stop("error", reason, detail)
            return False
        self.run.emit("retry", reason=reason)
        return True

    def ask_concisely(self) -> None:
        """The turn hit the output cap: drop it and ask again, once, for a shorter answer."""
        self.concise = True
        note = {"type": "text", "text": CONCISE}
        last = self.messages[-1]
        if last["role"] != "user":  # after a pause_turn the list ends with the assistant
            self.messages.append({"role": "user", "content": [note]})
        else:
            content = last["content"]
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            last["content"] = [*content, note]
        self.run.emit("retry", reason="max_tokens")

    def report_turn(self, result: dict) -> None:
        content = result["content"]
        for block in content:
            if block.get("type") == "fallback":
                self.run.emit("fallback", **{"from": _model_name(block.get("from")),
                                             "to": _model_name(block.get("to"))})
        self.run.note("thinking", **thinking_of(result))
        extra = {"usage_estimated": True} if result.get("usage_estimated") else {}
        self.run.emit(
            "turn", turn=self.turns, stop_reason=result.get("stop_reason"),
            model=result.get("model"), text=_text_of(content),
            usage={name: int((result.get("usage") or {}).get(name) or 0) for name in USAGE_FIELDS},
            **extra,
        )

    def run_tools(self, calls: list) -> list:
        results, refused = [], False
        for block in calls:
            if self.run.cancelled:
                break
            self.run.emit("tool_call", id=block["id"], name=block["name"], input=block.get("input"))
            if self.planning and not self.planned and block["name"] != "plan" \
                    and self.plan_refusals < PLAN_REFUSALS:
                # the approach comes first: refused without running, not counted against the cap
                message = ("先调用 plan 写下这题的类型、思路和要找的东西（每项的编号、类别、提问者原话、"
                           "要找什么、检索词），再检索。这次调用没有执行。")
                self.run.note("tool_output", id=block["id"], chars=len(message))
                self.run.emit("tool_result", id=block["id"], name=block["name"], ok=False,
                              exit_code=None, data={"plan_first": True}, error=message)
                results.append({"type": "tool_result", "tool_use_id": block["id"],
                                "content": message, "is_error": True})
                continue
            if self.choosing and not self.chose and block["name"] in ("catalog_context", "check_sql") \
                    and self.choose_refusals < CHOOSE_REFUSALS:
                self.choose_refusals += 1
                message = ("取数包和检查 SQL 之前先调用 choose：每一项打算用什么、看过没用的候选（各带状态）、"
                           f"打算读哪些表。这次 {block['name']} 没有执行。")
                self.run.note("tool_output", id=block["id"], chars=len(message))
                self.run.emit("tool_result", id=block["id"], name=block["name"], ok=False,
                              exit_code=None, data={"choose_first": True}, error=message)
                results.append({"type": "tool_result", "tool_use_id": block["id"],
                                "content": message, "is_error": True})
                continue
            if block["name"] in ("plan", "choose"):
                outcome = self.tools.call(block["name"], block.get("input"))
                if block["name"] == "plan":
                    self.planned = self.planned or outcome.ok
                else:
                    self.chose = self.chose or outcome.ok
                self.run.note("tool_output", id=block["id"], chars=len(outcome.text))
                self.run.emit("tool_result", id=block["id"], name=block["name"], ok=outcome.ok,
                              exit_code=outcome.exit_code, data=outcome.data,
                              error=None if outcome.ok else outcome.text)
                item = {"type": "tool_result", "tool_use_id": block["id"], "content": outcome.text}
                if not outcome.ok:
                    item["is_error"] = True
                results.append(item)
                continue
            if self.tool_calls >= self.limits.max_tool_calls:
                refused = True
                message = (f"本题的工具调用已到上限（{self.limits.max_tool_calls} 次），这次没有执行；"
                           "用已有的材料作答。")
                self.run.note("tool_output", id=block["id"], chars=len(message))
                self.run.emit("tool_result", id=block["id"], name=block["name"], ok=False,
                              exit_code=None, data={}, error=message)
                results.append({"type": "tool_result", "tool_use_id": block["id"],
                                "content": message, "is_error": True})
                continue
            self.tool_calls += 1
            outcome = self.tools.call(block["name"], block.get("input"))
            self.run.note("tool_output", id=block["id"], chars=len(outcome.text))
            self.run.emit("tool_result", id=block["id"], name=block["name"], ok=outcome.ok,
                          exit_code=outcome.exit_code, data=outcome.data,
                          error=None if outcome.ok else outcome.text)
            item = {"type": "tool_result", "tool_use_id": block["id"], "content": outcome.text}
            if not outcome.ok:
                item["is_error"] = True
            results.append(item)
        self.strikes = self.strikes + 1 if refused else 0
        if self.planning and not self.planned and any(
                (r.get("content") or "").startswith("先调用 plan") for r in results):
            self.plan_refusals += 1
        return results

    def answer(self, text: str) -> None:
        segments = sql_segments(text)
        brief = final_brief(text)
        missing = brief is None
        if missing:
            brief = (f"问题：{self.run.question}\n结论：（模型没有交回简报；下面是答案的开头）\n"
                     + text[:4000])
        memory = None
        if self.run.on_answer is not None:
            try:
                memory = self.run.on_answer(text, segments)
            except Exception as error:  # noqa: BLE001 -- memory never loses the answer
                LOG.warning("ask memory: could not read the answer: %s", error)
                memory = None
        extra: dict = {}
        if memory is not None:
            sql = memory.get("sql")
            check, problem = memory.get("check"), memory.get("check_error")
            placeholders = placeholders_of(check) if check else []
            notices = [line for line in memory.get("notices") or [] if line]
            shown = text + ("\n\n" + "\n".join(notices) if notices else "")
            extra["memory"] = memory.get("event")
            self.run.memory = memory
        else:
            sql, shown = (segments[0] if segments else None), text
            placeholders, problem = [], None
            if sql:
                try:
                    placeholders = placeholders_of(self.tools.state.check_sql(sql).result)
                except Exception as error:  # noqa: BLE001 -- any refusal only hides the list
                    problem = str(getattr(error, "message", error))
        process = self.process(text, sql, memory)
        self.run.answer = {"text": shown, "sql": sql, "brief": brief}
        self.run.emit("answer", text=shown, sql=sql, brief=brief, brief_missing=missing,
                      placeholders=placeholders, placeholder_check_error=problem, process=process, **extra)

    def process(self, text: str, sql: str | None, memory: dict | None) -> dict | None:
        """The process view of this run (``process.py``), or None when it cannot be built --
        it never costs the answer."""
        try:
            tables: list = []
            check = (memory or {}).get("check")
            if check is None and sql:
                check = self.tools.state.check_sql(sql).result
            for item in (check or {}).get("tables") or []:
                tables.append(item.get("table") if isinstance(item, dict) else item)
            return build_process(self.run.events, text, sql, [t for t in tables if t])
        except Exception as error:  # noqa: BLE001 -- the view is extra; the answer stands
            LOG.warning("ask process: could not build the process view: %s", error)
            return None


def run_question(run: Run, model: Model, tools: ToolBox, system: list, limits: Limits) -> None:
    """Answer ``run.question``; every step is an event on ``run``, the last one ``finished``."""
    job = _Question(run, model, tools, system, limits)
    run.emit("started", question=run.question, follow_up=run.is_follow_up,
             model=getattr(model, "name", None), model_id=run.model_id,
             model_label=run.model_label, limits=limits.as_dict())
    while True:
        result = job.next_turn()
        if result is None:
            return
        job.report_turn(result)
        content = result["content"]
        stop = result.get("stop_reason")
        if stop == "refusal":
            job.stop("refused", "refusal", result.get("stop_details"))
            return
        if stop == "max_tokens":
            if job.concise:
                job.stop("max_tokens", "max_tokens", _text_of(content))
                return
            job.ask_concisely()
            continue
        if stop == "pause_turn":
            job.messages.append({"role": "assistant", "content": echo_content(content)})
            continue
        boundary = _last_fallback(content)
        calls = [b for b in content[boundary + 1:] if b.get("type") == "tool_use"]
        if not calls:
            text = _text_of(content)
            if stop not in _ANSWER_STOPS:
                # cut off by something other than the output cap (the context window, a
                # provider's own limit): what came back is not a whole answer
                job.stop("error", "stop_reason", f"{stop}: {text[:500]}")
                return
            if not text.strip():
                # nothing to show: a reasoning model that only thought, or an empty reply
                if job.again("empty_reply", "empties", EMPTY_RETRIES, f"stop_reason {stop}"):
                    continue
                return
            job.answer(text)
            job.stop("done")
            return
        if any(not isinstance(b.get("name"), str) or not b["name"] for b in calls):
            if job.again("invalid_tool_input", "nameless", JSON_RETRIES, "a tool call has no name"):
                continue
            return
        for number, block in enumerate(calls, 1):
            if not block.get("id"):  # some gateways leave it out; the result must name one
                block["id"] = f"toolu_{job.turns}_{number}"
        job.messages.append({"role": "assistant", "content": echo_content(content)})
        results = job.run_tools(calls)
        if run.cancelled:
            job.stop("cancelled")
            return
        job.messages.append({"role": "user", "content": results})
        if job.strikes >= 2:
            job.stop("cap_reached", "tool_calls")
            return
