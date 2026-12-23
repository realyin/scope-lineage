"""The ask tools of the MCP server: the page's 问数 for another agent.

``scope-lineage-service mcp <O> --ask ...`` builds the same ``AskService`` the page uses
(``via="mcp"``) and offers two tools. ``ask`` starts a question (or a follow-up in a
conversation) and waits up to ``wait`` seconds; an answer that takes longer comes back as
``status=running`` with the ids, and ``ask_result`` waits for it again. Every tool call of the
run is reported as progress while waiting. A cancelled tool call (the client gave up, or the
person pressed Esc) cancels the run, so a timed-out question is never answered and paid for
twice. Runs live in this process: when the client's session ends, the process and any run
still going end with it (the record says interrupted the next time it is read).

``add_pending`` gains a form that takes ``conversation`` and ``run``: the service reads that
answer's SQL and records its 待确认 placeholders the way the page's button does (skipping a
gap the pending file already holds), so the agent never re-types them.
"""

from __future__ import annotations

import functools
import time
from typing import Annotated

import anyio
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .ask.loop import Run
from .ask.memory import parse_open_question
from .ask.process import describe_call
from .ask.service import AskError, AskService
from .ask.tools import placeholders_of

DEFAULT_WAIT = 45
MAX_WAIT = 60
SLICE = 1.5

ASKS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)

INSTRUCTIONS = """\
Answers data questions from one ontology catalog through the same service as its 问数 page:
the catalog walk, the conversation's memory (state card, earlier turns), the service's own
check-sql and marked reference answers. Use `ask` for every data question -- what a table,
column or code value means, the SQL for a number, a review of a pasted SQL -- instead of
reading the catalog yourself.
- Pass the asker's own words as `question`, copied exactly (pasted SQL included): do not
  rephrase, complete or add context -- the service keeps the conversation's memory itself,
  and its checks read that text.
- The asker never sees tool output, only your reply. Copy the answer (between its 答案开始 and
  答案结束 lines) into your reply in full: every SQL with its comments word for word, no part
  dropped, merged or rewritten, no "see above"; every 待确认 and assumption kept. Disagree
  after the copy, in a paragraph of your own; never change the service's SQL, even when the
  asker's claim differs from the answer (the answer gives its sources).
- A follow-up on the same topic passes the `conversation` the last answer gave; a new
  question passes none.
- `status=running` means the answer is still being written: call `ask_result` with the two
  ids; never ask the same question again.
- Record a gap with `add_pending(conversation, run)` only after the asker agrees to.
Nothing here runs SQL against any database. Each question calls a model on the server and
costs money."""


def add_ask_tools(server: MCPServer, service: AskService, wait_seconds: int = DEFAULT_WAIT) -> None:
    @server.tool(annotations=ASKS, structured_output=False)
    async def ask(
        question: Annotated[str, Field(description=(
            "The asker's own words, copied exactly (pasted SQL included): not rephrased, completed "
            "or given context -- the service keeps the conversation's memory. One question per call"))],
        ctx: Context,
        conversation: Annotated[str | None, Field(description=(
            "For a follow-up on the same topic: the conversation id the last answer gave. "
            "Leave it out for a new question"))] = None,
    ) -> str:
        """Ask the catalog's 问数 service one data question and wait for its answer (up to
        about 45 seconds; longer answers come back as status=running: then call ask_result).
        The answer is in the service's fixed format (conclusion, SQL, tables, conditions with
        their sources, assumptions, 待确认). The asker sees only your reply: copy the answer into it
        in full, every SQL word for word."""
        try:
            conv, run = service.ask(question, conversation)
        except AskError as error:
            raise ToolError(_refusal(error)) from None
        return await _follow(service, conv.id, run, wait_seconds, ctx)

    @server.tool(annotations=ASKS, structured_output=False)
    async def ask_result(
        conversation: Annotated[str, Field(description="The conversation id ask returned")],
        run: Annotated[str, Field(description="The run id ask returned")],
        ctx: Context,
        wait: Annotated[int | None, Field(description=(
            "Seconds to wait for the answer (default: the server's --ask-mcp-wait, 45 unless set; at most 60)"))] = None,
    ) -> str:
        """Wait again for an answer ask returned as status=running; returns the answer once it
        is done, or status=running again. Never ask the question again instead."""
        seconds = max(1, min(MAX_WAIT, wait if wait is not None else wait_seconds))
        found = _live_run(service, conversation, run)
        if found is None:
            return _stored_result(service, conversation, run)
        return await _follow(service, conversation, found, seconds, ctx)


def run_pending(service: AskService):
    """The ``add_pending`` form that takes an answer: what ``mcp_server`` calls with
    ``conversation`` and ``run``."""

    def record(conversation: str, run: str, placeholder: int | None, proposed: str | None) -> str:
        state = service.tools.state
        turn = _turn(service, conversation, run)
        sqls = _answer_sqls(turn)
        if not sqls:
            raise ToolError("that answer has no SQL, so it has no 待确认 placeholder to record")
        holes = [hole for sql in sqls for hole in placeholders_of(state.check_sql(sql).result)]
        if not holes:
            raise ToolError("that answer's SQL has no 待确认 placeholder")
        if placeholder is not None:
            if not 1 <= placeholder <= len(holes):
                raise ToolError(f"placeholder takes 1 to {len(holes)} (that answer has {len(holes)})")
            holes = [holes[placeholder - 1]]
        lines, already = [], []
        for hole in holes:
            request = {"question": str(turn.get("question") or ""), "missing": hole.get("text") or "（占位没写缺什么）"}
            if proposed and proposed.strip():
                request["proposed"] = proposed.strip()
            if hole.get("table"):
                request["tables"] = [hole["table"]]
                if hole.get("column"):
                    request["columns"] = [f"{hole['table']}.{hole['column']}"]
            added, recorded = state.pending_add_unless_recorded(**request)
            if recorded is not None:
                already.append(request["missing"])
            lines.extend(added)
        text = f"Appended {len(lines)} missing definition(s) -> {state.pending_path}\n"
        if already:
            text += "Already recorded (nothing appended): " + "；".join(already) + "\n"
        return text

    return record


# ---------------------------------------------------------------------- waiting


async def _follow(service: AskService, conversation: str, run: Run, wait: float, ctx: Context | None) -> str:
    deadline = time.monotonic() + wait
    after, steps, last = 0, 0, None
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            events, done = await anyio.to_thread.run_sync(
                functools.partial(run.wait_events, after, min(SLICE, left)), abandon_on_cancel=True)
            after += len(events)
            for event in events:
                if event.get("type") == "tool_call":
                    steps += 1
                    last = describe_call(str(event.get("name") or ""), event.get("input"))
                    if ctx is not None:
                        await ctx.report_progress(steps, None, f"第 {steps} 步 · {last}")
            if done:
                break
    except anyio.get_cancelled_exc_class():
        if not run.done:
            run.cancel()          # the client gave up: do not answer (and pay) for nobody
        raise
    return _result(service, conversation, run, steps, last)


def _live_run(service: AskService, conversation: str, run_id: str) -> Run | None:
    try:
        with service._lock:
            return service._run(conversation, run_id)
    except AskError:
        return None


# ---------------------------------------------------------------------- the result


def _head(conversation: str, run_id: str, turn: dict | None, status: str) -> str:
    number = (turn or {}).get("turn")
    follow = "是" if isinstance(number, int) and number > 1 else "否"
    return f"conversation={conversation} run={run_id} turn={number or '?'} follow_up={follow} status={status}"


RELAY = ("提问者看不到工具输出，只看得到你的回复。把「答案开始」到「答案结束」之间的全文照抄进回复："
         "每段 SQL 连同注释逐字照抄，不删段、不合并、不改写，不要写「见上面」「完整 SQL 在原始回答里」；"
         "「待确认」和假设一条不删。你有不同看法，照抄之后另起一段说；不替服务改 SQL，"
         "提问者的说法和答案不一致时也照抄答案（答案里写了依据）。")
ANSWER_START = "===== 答案开始 ====="
ANSWER_END = "===== 答案结束 ====="


def question_lines(line: str | None) -> list[str]:
    """The turn's 未决问题 as the asker should read it first (W1): the question, its numbered
    options and the default, before the answer. [] when the turn asked nothing."""
    card = parse_open_question(line)
    if card is None:
        return []
    lines = [f"这一轮有一个问题要你回答：{card['text']}"]
    lines += [f"{i}. {option}" + ("（不回答就按这个算）" if option == card["default"] else "")
              for i, option in enumerate(card["options"], 1)]
    if card["default"] and card["default"] not in card["options"]:
        lines.append(f"不回答就按：{card['default']}")
    if card["options"]:
        lines.append("回复编号或选项原文都可以。")
    return lines + [""]


def _block_question(block) -> str | None:
    return block.get("open_question") if isinstance(block, dict) else None


def _tail(conversation: str) -> str:
    return (f"照抄上面「答案开始」到「答案结束」之间的全文给提问者（SQL 逐字，注释、「待确认」不删）；"
            f"同一话题追问时带 conversation={conversation}，question 仍传提问者原话；新问题不带。")


def _result(service: AskService, conversation: str, run: Run, steps: int, last: str | None) -> str:
    turn = _turn_or_none(service, conversation, run.id)
    if not run.done:
        return "\n".join([
            _head(conversation, run.id, turn, "running"),
            f"还在答：已走 {steps} 步" + (f"，最近一步：{last}" if last else "") + "。",
            f"用 ask_result(conversation={conversation}, run={run.id}) 接着等；不要重问同一个问题。",
        ])
    answer = next((e for e in reversed(run.events) if e.get("type") == "answer"), None)
    finished = next((e for e in reversed(run.events) if e.get("type") == "finished"), {})
    lines = [_head(conversation, run.id, turn, run.status)]
    if run.status != "done":
        reason = finished.get("reason")
        detail = finished.get("detail")
        lines.append(f"没有答完：{reason or run.status}" + (f"（{detail}）" if detail and not isinstance(detail, dict) else ""))
    if answer is not None:
        asked = question_lines(_block_question(((run.memory or {}).get("outcome") or {}).get("block")))
        lines += [RELAY, "", ANSWER_START, *asked, str(answer.get("text") or ""), ANSWER_END]
    lines += ["", "—— 服务核对 ——"]
    check = (run.memory or {}).get("check")
    if isinstance(check, dict):
        severities = [f.get("severity") for f in check.get("findings") or []]
        lines.append(f"check-sql（服务重跑）：错误 {severities.count('error')}，警告 {severities.count('warning')}")
    holes = list((answer or {}).get("placeholders") or [])
    for ask in ((answer or {}).get("memory") or {}).get("asks") or []:
        lines.append(f"check-sql（服务重跑，另一问 #{ask['topic']} {ask['topic_name']}）：{ask['check']}")
        holes += ask["placeholders"]
    if holes:
        lines.append(f"待确认占位 {len(holes)} 处：要记入待确认，先问提问者，同意后用 "
                     f"add_pending(conversation={conversation}, run={run.id})")
    if finished.get("store_problem"):
        lines.append(str(finished["store_problem"]))
    usage = finished.get("usage") or {}
    if usage:
        lines.append(f"用量：输入 {usage.get('input_tokens', 0)}、输出 {usage.get('output_tokens', 0)} token，"
                     f"{usage.get('turns', '?')} 轮，用时 {finished.get('t', '?')} 秒")
    lines.append(_tail(conversation))
    return "\n".join(lines)


def _stored_result(service: AskService, conversation: str, run_id: str) -> str:
    turn = _turn(service, conversation, run_id)
    status = str(turn.get("status") or "?")
    lines = [_head(conversation, run_id, turn, status)]
    if status == "running":
        lines.append("这一题在另一个进程里答（页面的服务），这里等不到；到页面上看，或稍后再取。")
        return "\n".join(lines)
    if turn.get("answer"):
        lines += [RELAY, "", ANSWER_START, *question_lines(_block_question(turn.get("block"))),
                  str(turn["answer"]), ANSWER_END]
    else:
        lines.append("这一轮没有回答" + ("（服务重启时中断）" if status == "interrupted" else "") + "。")
    lines += ["", "—— 服务核对 ——", "（这一题已不在内存里：核对信息只在答题时可得）", _tail(conversation)]
    return "\n".join(lines)


def _turn(service: AskService, conversation: str, run_id: str) -> dict:
    turn = _turn_or_none(service, conversation, run_id, refuse=True)
    if turn is None:
        raise ToolError(f"conversation {conversation} has no answer with run {run_id}")
    return turn


def _turn_or_none(service: AskService, conversation: str, run_id: str, refuse: bool = False) -> dict | None:
    try:
        with service._lock:
            conv = service._get(conversation)
            return next((dict(item) for item in conv.turns if item.get("run") == run_id), None)
    except AskError as error:
        if refuse:
            raise ToolError(_refusal(error)) from None
        return None


def _answer_sqls(turn: dict) -> list[str]:
    """The SQL of every ask of the turn: the current one first, then the other asks', in the
    order the answer's placeholders are counted; the first segment when none is marked."""
    segments = [s for s in turn.get("segments") or [] if isinstance(s, dict) and s.get("sql")]
    current = [s for s in segments if s.get("role") == "当前版"] or segments
    others = [s for s in segments if s.get("role") == "另一问" and s.get("topic") is not None]
    return [s["sql"] for s in current[:1] + [s for s in others if s is not current[0]]] if current else []


def _refusal(error: AskError) -> str:
    if error.kind == "conversation_gone":
        return ("这个对话不在了（服务重启且没有存储，或已删除）：不带 conversation 重新问。"
                f"（{error.message}）")
    if error.kind == "busy":
        return f"这个对话还有一题在答：等它答完（ask_result）再追问。（{error.message}）"
    return error.message
