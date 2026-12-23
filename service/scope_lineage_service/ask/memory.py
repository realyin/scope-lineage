"""A conversation's memory on the ask panel: today's date, the state card, the guard.

Three parts, all code (no extra model call):

- **Today** (``today_line``): every question's message starts with
  ``今天：YYYY-MM-DD（时区 ±HH:MM）`` from the server clock, read again for every question (a
  long conversation may cross midnight). It is in the user message, never the system prompt,
  which stays byte-identical so the provider can cache it.
- **The increment block** (``parse_block``): the walk's multi-turn brief, a ```text block at
  the end of the answer, now with ``话题``, ``SQL角色``, ``说法``, ``提议缺口`` and four optional
  lines (``撤销说法``, ``名字映射``, ``偏好``, ``未决问题``). ``check_block`` holds it to the
  conversation: the topic exists (or is new), the SQL roles number the answer's ```sql blocks,
  each ``提问者第 N 轮`` and ``原话第 N 轮`` names a turn that exists. A statement whose quote is not
  word for word in that turn's message does not invalidate the block; the whole message is kept
  as a 待定说法 instead.
- **The state card** (``apply_turn``, ``render_card``): what the next question carries instead
  of the previous brief. Code keeps the turn number, the catalog version, the topic index (turn
  range and SQL versions), the current SQL (only the segment the block marks 当前版, versioned by
  code), its check-sql result (run again by code), the placeholders, the asker's statements word
  for word (taken from the asker's message, the model only points), withdrawn statements and the
  one open question (cleared after the next question). The model's increment replaces the
  topic's 表 / 关联 / 条件 / 假设 as a whole group when it marks a new 当前版, and adds name
  mappings and preferences. A missing or invalid block leaves every model field as it was and
  the turn is counted as 缺失; the code fields still move, and code adds what it can see itself:
  the tables the turn's SQL reads (from check-sql) and the values the asker typed this turn that
  the SQL uses (``提问者给的取值``, with the turn), so a later turn does not lose an id or a code
  filter because one answer had no block. The card says when a turn's SQL was not recorded as a
  version and to ``recall`` that turn before building on it. When a new 当前版 reads other
  tables than the topic's previous version (check-sql of both), the answer gets one line
  naming the tables removed and added and the previous version, unless its prose already
  names every removed table (``table_switch``). A segment marked ``另一问（新：<名称>；…）`` or
``另一问（#n <名称>；…）`` is another ask of the same message: it becomes a new version of its own
topic (``_other_asks``), checked by code like the current one, so a follow-up on the second
ask changes that ask's SQL. The block's 表 / 条件 lines stay the current topic's. The card
carries the SQL of the topics first asked in the same turn as the current one.

**Unverified claims do not travel.** A 条件's 依据 is the model's prose about the catalog from an
earlier turn; the card shows it as 「上轮写的依据，复述前要在本轮材料里核对」 (the condition itself
stays), so a wrong explanation is checked again, not copied forward. A 依据 that only cites the
asker (``提问者第 N 轮``) or an assumption is shown as it is. The card always names the tables of
the current topic: a table the SQL reads that no 表 line names gets one from code.

**The guard** (``guard``): a statement has a scope (a topic and tables). It is checked when
this question produced a new current SQL and stays in the statement's topic, or that SQL reads
a table in scope; never for a 待定说法, a statement of this very turn, or a topic the asker said
it does not apply to. It counts as kept when its turn is cited (``提问者第 N 轮``) in a 条件,
关联 or 表 line, or when the current SQL contains the expression its 说法 line tied to it
(``；SQL：<表达式>``, compared without whitespace or case). Not kept: the answer gets
「这次没有沿用你第 N 轮说的「X」，要不要加上？」 -- once per statement. The next card says
the question was asked; the model reports the reply with ``提醒答复：第 N 轮 加上 / 不加``.
「不加」 marks the statement 不适用 in that topic; 「加上」 with the statement still not kept
in that same turn gives one more line. A message answering a guard question is never recorded
as a statement.

**Budget** (``compact``): the card has a budget (6,000 characters by default). Over it, the
least recently used topics other than the current one are archived to one index line each
(their details stay in the full record, reachable with ``recall``), then the current topic's
older SQL versions are listed by number and change note only. The asker's statements are never
archived: they have a reserve of 1,500 characters, and past it the answer lists them and asks
which to drop.

The state is a plain JSON-ready dict, so the store (``store.py``) writes it as it is.
"""

from __future__ import annotations

import copy
import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Callable

DEFAULT_CARD_BUDGET = 6_000
STATEMENT_RESERVE = 1_500
GUARD_QUOTE_CHARS = 60

BLOCK_KEYS = ("话题", "问题", "结论", "SQL角色", "SQL", "表", "关联", "条件", "假设", "说法",
              "提议缺口", "待确认", "check-sql", "撤销说法", "名字映射", "偏好", "未决问题", "提醒答复",
              "思路", "要素", "发现", "选表", "没选", "取", "算", "没加")
_KEY_PATTERN = "|".join(re.escape(key) for key in sorted(BLOCK_KEYS, key=len, reverse=True))
_BLOCK_LINE = re.compile(rf"^({_KEY_PATTERN})\s*[：:](.*)$")
# a block opens at the start of a line (a list or quote mark may lead): a model that names
# "```sql" inside a sentence opens none, and its prose must not become the SQL
_OPENS = r"^[ \t]*(?:(?:[-*>]|\d+[.)、])[ \t]*)?"
_SQL_BLOCK = re.compile(_OPENS + r"`{3,}sql[^\n]*\n(.*?)```", re.IGNORECASE | re.DOTALL | re.MULTILINE)
_TEXT_BLOCK = re.compile(_OPENS + r"`{3,}text[^\n]*\n(.*?)```", re.DOTALL | re.MULTILINE)
_ASKER_TURN = re.compile(r"提问者\s*第\s*(\d+)\s*轮")
_QUOTE_TURN = re.compile(r"原话\s*第\s*(\d+)\s*轮")
# one role: 段N=<role>(<note>); the note may hold any punctuation, the closing bracket may be lost
_ROLE = re.compile(r"^段\s*(\d+)\s*[=＝:：]\s*([^（(；;，,]*?)\s*(?:[（(](.*))?$", re.DOTALL)
_ROLE_START = re.compile(r"(?=段\s*\d+\s*[=＝:：])")
_STATEMENT_HEAD = re.compile(r"^第\s*(\d+)\s*轮\s*「", re.DOTALL)
_SCOPE_START = re.compile(r"」\s*[—–\-－]*\s*范围\s*[：:]")
_WITHDRAW = re.compile(r"^第\s*(\d+)\s*轮\s*(?:「(.*)」)?")
_REPLY = re.compile(r"第\s*(\d+)\s*轮")
_NO_WORDS = ("不加", "不适用", "不要", "不用", "否")
_TOPIC = re.compile(r"^#\s*(\d+)\s*(.*)$")
_NEW_TOPIC = re.compile(r"^新\s*[：:]?\s*(?:#\s*\d+\s*)?[：:]?\s*(.*)$")
# Words an answer uses when it takes a correction; with no 说法 line marked, the whole
# message is kept as a 待定说法 (generic words, no business term).
_CORRECTION_WORDS = ("纠正", "更正", "按你说的", "按你的说法", "按提问者")
CURRENT = "当前版"
OTHER_ASK = "另一问"


# ---------------------------------------------------------------------- today


def today_line(now: datetime) -> str:
    """``今天：2026-11-25（时区 +08:00）`` for an aware ``now``."""
    offset = now.strftime("%z") or "+0000"
    return f"今天：{now.date().isoformat()}（时区 {offset[:3]}:{offset[3:]}）"


# ---------------------------------------------------------------------- catalog version

_VERSIONS: dict = {}


def catalog_version(path) -> str:
    """What identifies the loaded ontology: the first 12 hex digits of its sha256, cached by
    the file's size and modification time."""
    try:
        file = Path(path)
        stat = file.stat()
        key = (str(file), stat.st_size, stat.st_mtime_ns)
        if key not in _VERSIONS:
            _VERSIONS.clear()
            _VERSIONS[key] = "sha256:" + hashlib.sha256(file.read_bytes()).hexdigest()[:12]
        return _VERSIONS[key]
    except OSError:
        return "unknown"


# ---------------------------------------------------------------------- the block


def sql_segments(answer: str) -> list[str]:
    """Every ```sql block of an answer, in order (segment 1 first)."""
    return [block.strip() for block in _SQL_BLOCK.findall(answer or "")]


def block_text(answer: str) -> str | None:
    """The answer's last ```text block that starts with 话题 or 问题: the increment block."""
    blocks = [block.strip() for block in _TEXT_BLOCK.findall(answer or "")
              if block.strip().startswith(("话题", "问题"))]
    return blocks[-1] if blocks else None


def _present(value: str) -> bool:
    return bool(value) and value.strip() not in ("无", "-", "（无）")


def _split_basis(value: str) -> tuple[str, str]:
    for dash in (" — ", "—", " -- "):
        if dash in value:
            head, _, tail = value.partition(dash)
            return head.strip(), tail.strip()
    return value.strip(), ""


def _items(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[；;]", value) if part.strip()]


def parse_block(text: str | None) -> dict | None:
    """The labelled lines of an increment block; a line without a label continues the one
    before it (a SQL over several lines). None when there is no block."""
    if not text:
        return None
    fields: list = []
    for line in text.splitlines():
        match = _BLOCK_LINE.match(line.strip())
        if match:
            fields.append([match.group(1), match.group(2).strip()])
        elif fields:
            fields[-1][1] += "\n" + line
    values = lambda key: [value.strip() for name, value in fields if name == key]  # noqa: E731
    one = lambda key: (values(key) or [None])[0]  # noqa: E731
    block: dict = {"topic": None, "problems": []}
    topic = one("话题")
    if topic is not None:
        old, new = _TOPIC.match(topic), _NEW_TOPIC.match(topic)
        if old:
            block["topic"] = {"id": int(old.group(1)), "name": old.group(2).strip()}
        elif new:
            block["topic"] = {"new": True, "name": new.group(1).strip()}
        else:
            block["problems"].append(f"话题行看不懂：{topic}")
    block["question"] = one("问题")
    block["conclusion"] = one("结论")
    block["roles"] = parse_roles(one("SQL角色"), block["problems"])
    block["tables"] = [v for v in values("表") if _present(v)]
    block["joins"] = [v for v in values("关联") if _present(v)]
    block["conditions"] = [v for v in values("条件") if _present(v)]
    block["params"] = [v for v in values("假设") if _present(v)]
    block["pending"] = [v for v in values("待确认") if _present(v)]
    block["check"] = one("check-sql")
    block["statements"] = [_statement(v) for v in values("说法") if _present(v)]
    block["gaps"] = [_gap(v) for v in values("提议缺口") if _present(v)]
    block["withdraw"] = []
    for value in values("撤销说法"):
        match = _WITHDRAW.match(value)
        if match:
            block["withdraw"].append({"turn": int(match.group(1)), "quote": match.group(2)})
        elif _present(value):
            block["problems"].append(f"撤销说法看不懂：{value}")
    # the four steps (思路 / 要素 only where the plan tool is not offered)
    block["approach"] = one("思路")
    block["elements"] = [v for v in values("要素") if _present(v)]
    block["findings"] = [v for v in values("发现") if _present(v)]
    block["choices"] = [v for v in values("选表") if _present(v)]
    block["unchosen"] = [v for v in values("没选") if _present(v)]
    block["takes"] = [v for v in values("取") if _present(v)]
    block["calcs"] = [v for v in values("算") if _present(v)]
    block["without"] = [v for v in values("没加") if _present(v)]
    block["mappings"] = [v for v in values("名字映射") if _present(v)]
    block["preferences"] = [v for v in values("偏好") if _present(v)]
    question = one("未决问题")
    block["open_question"] = question if question and _present(question) else None
    block["replies"] = []
    for value in values("提醒答复"):
        match = _REPLY.search(value)
        if match:
            tail = value.rsplit("」", 1)[-1]
            block["replies"].append({"turn": int(match.group(1)),
                                     "add": not any(word in tail for word in _NO_WORDS)})
        elif _present(value):
            block["problems"].append(f"提醒答复看不懂：{value}")
    return block


def parse_open_question(line: str | None) -> dict | None:
    """A ``未决问题`` line cut into its question, options and default (W1):
    ``<问题>；选项：<A>｜<B>[｜<C>]；不答按：<默认>``. The options are kept only when there are
    2 or 3 of them and none is empty (else ``options`` is []); the line without ``选项：`` is
    the older form and stays valid. ``line`` is the whole line, as the card keeps it."""
    if not line or not line.strip():
        return None
    line = line.strip()
    rest, default = line, None
    cut = re.search(r"[；;]\s*不答按[：:]", rest)
    if cut:
        rest, default = rest[:cut.start()], rest[cut.end():].strip().rstrip("。；;") or None
    options: list[str] = []
    cut = re.search(r"[；;]\s*选项[：:]", rest)
    if cut:
        rest, listed = rest[:cut.start()], rest[cut.end():]
        items = [item.strip().rstrip("。；;") for item in listed.split("｜")]
        if 2 <= len(items) <= 3 and all(items):
            options = items
    return {"text": rest.strip(), "options": options, "default": default, "line": line}


def parse_roles(value: str | None, problems: list) -> list | None:
    """The 段N=<role>（<note>） items of a SQL角色 line, split at each 段N= (a note may hold
    ；, ， or a lost closing bracket). None when the line is absent, [] for 无."""
    if value is None:
        return None
    roles: list = []
    if not _present(value) or re.match(r"^\s*无\s*($|[（(，,；;。:：])", value):
        return roles  # 无, or 无（本轮未改动 SQL）
    for item in _ROLE_START.split(value.strip()):
        item = item.strip().rstrip("；;，,。 ")
        if not item:
            continue
        match = _ROLE.match(item)
        if not match:
            # the whole line, so a trace shows the shape the model wrote
            problems.append(f"SQL角色看不懂：{item[:80]}（整行：{value.strip()[:300]}）")
            continue
        note = (match.group(3) or "").strip()
        note = re.sub(r"[）)]\s*$", "", note).strip()
        roles.append({"segment": int(match.group(1)), "role": match.group(2).strip(), "note": note})
    return roles


def _statement(value: str) -> dict:
    head = _STATEMENT_HEAD.match(value)
    if not head:
        return {"raw": value, "turn": None, "quote": None, "topic": None, "tables": [], "expr": None}
    body = value[head.end():]
    scope_at = _SCOPE_START.search(body)
    if scope_at:
        quote, scope = body[:scope_at.start()], body[scope_at.end():]
    else:
        end = body.rfind("」")
        quote, scope = (body[:end], body[end + 1:]) if end >= 0 else (body, "")
    topic = re.search(r"#\s*(\d+)", scope)
    tables: list = []
    expr = None
    for item in re.split(r"[；;]", scope):
        item = item.strip()
        if item.startswith("表"):
            tables = [t.strip() for t in re.split(r"[、,，\s]+", item[1:]) if _present(t.strip())]
        elif re.match(r"^SQL\s*[：:]", item):
            expr = re.split(r"[：:]", item, maxsplit=1)[1].strip() or None
    return {"raw": value, "turn": int(head.group(1)), "quote": quote,
            "topic": int(topic.group(1)) if topic else None, "tables": tables, "expr": expr}


def _gap(value: str) -> dict:
    missing, rest = _split_basis(value)
    parts = _items(rest)
    column = parts[0] if parts and not parts[0].startswith(("提议", "原话")) else None
    proposed = next((p.split("：", 1)[-1].split(":", 1)[-1].strip() for p in parts
                     if p.startswith("提议")), None)
    turn = _QUOTE_TURN.search(value)
    return {"raw": value, "missing": missing, "column": column if column and _present(column) else None,
            "proposed": proposed if proposed and _present(proposed) else None,
            "turn": int(turn.group(1)) if turn else None}


def cited_turns(conditions: list[str]) -> set[int]:
    """The turns the 条件 lines cite as 提问者第 N 轮."""
    return {int(n) for line in conditions for n in _ASKER_TURN.findall(line)}


def check_block(block: dict, state: dict, turn: int, segments: int) -> list[str]:
    """Why the block cannot be trusted (an empty list: it can). Not here, because they do not
    make the rest of the block wrong: a statement quote that is not word for word (it falls
    back to a 待定说法), a missing topic line (the turn stays in the current topic) and
    ``SQL角色：无`` beside a SQL block (shown SQL that is not a new version)."""
    problems = list(block.get("problems") or [])
    roles = block.get("roles")
    if roles:
        numbers = [role["segment"] for role in roles]
        if len(set(numbers)) != len(numbers):
            problems.append("SQL角色里有重复的段号")
        if any(not 1 <= n <= segments for n in numbers):
            problems.append(f"SQL角色的段号与答案里的 SQL 段数（{segments}）对不上")
        if sum(1 for role in roles if role["role"].startswith("当前")) > 1:
            problems.append("SQL角色标了不止一段当前版")
    for n in sorted(cited_turns(block.get("conditions") or [])):
        if not 1 <= n <= turn:
            problems.append(f"条件引用的第 {n} 轮不存在")
    for gap in block.get("gaps") or []:
        if gap["turn"] is not None and not 1 <= gap["turn"] <= turn:
            problems.append(f"提议缺口引用的第 {gap['turn']} 轮不存在")
    return problems


# ---------------------------------------------------------------------- the state


def new_state() -> dict:
    return {
        "catalog": None, "catalog_changed": None, "turn": 0, "current_topic": None,
        "topics": [], "statements": [], "withdrawn": [], "mappings": [], "preferences": [],
        "open_question": None, "missing_streak": 0, "last_block": None, "last_problems": [],
        "compact": False, "topic_aliases": {},
    }


def _topic(state: dict, topic_id: int | None) -> dict | None:
    return next((item for item in state["topics"] if item["id"] == topic_id), None)


def _new_topic(state: dict, name: str, turn: int) -> dict:
    topic = {"id": max((item["id"] for item in state["topics"]), default=0) + 1,
             "name": name or f"第 {turn} 轮的问题", "first": turn, "last": turn, "versions": [],
             "sql": None, "tables": [], "joins": [], "conditions": [], "params": [],
             "archived": False}
    state["topics"].append(topic)
    # an id the model used for another topic now exists on the card: it means this one
    state.get("topic_aliases", {}).pop(str(topic["id"]), None)
    return topic


MAX_TOPIC_GAPS = 5


def _keep_gaps(topic: dict, gaps: list[dict], turn: int) -> None:
    """The gaps this turn proposed, kept on the topic once per definition (the newest turn
    wins), at most ``MAX_TOPIC_GAPS``: the card shows them on the next turns so a later answer
    does not treat the same definition as settled."""
    kept = [dict(g) for g in topic.get("gaps") or []]
    for gap in gaps:
        missing = (gap.get("missing") or "").strip()
        if not missing:
            continue
        kept = [g for g in kept if g["missing"] != missing]
        kept.append({"turn": turn, "missing": missing, "column": gap.get("column")})
    topic["gaps"] = kept[-MAX_TOPIC_GAPS:]


def _dedupe(items: list) -> list:
    seen, kept = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            kept.append(item)
    return kept


def _check_summary(result: dict | None, error: str | None) -> str:
    if error:
        return f"没有通过：{error[:200]}"
    if result is None:
        return "没跑"
    counts = {"error": 0, "warning": 0, "info": 0}
    for finding in result.get("findings", []):
        counts[finding.get("severity")] = counts.get(finding.get("severity"), 0) + 1
    return f"错误 {counts['error']}，警告 {counts['warning']}，提示 {counts['info']}"


_SQL_COMMENT = re.compile(r"/\*.*?\*/|--[^\n]*", re.DOTALL)
_SQL_STRING = re.compile(r"'((?:[^']|'')*)'")
_SQL_NUMBER = re.compile(r"(?<![\w.])(\d{3,})(?![\w.])")
MAX_ASKER_VALUES = 20


def asker_values(message: str, sqls: list[str]) -> list[str]:
    """The literal values of ``sqls`` (quoted strings, numbers of three digits or more; not
    inside comments) that the asker typed in ``message`` as a whole token, in SQL order."""
    found: list[str] = []
    for sql in sqls:
        body = _SQL_COMMENT.sub(" ", sql or "")
        strings = [value.replace("''", "'").strip() for value in _SQL_STRING.findall(body)]
        numbers = _SQL_NUMBER.findall(_SQL_STRING.sub("''", body))
        for value in strings + numbers:
            if len(value) < 2 or value in found:
                continue
            if re.search(rf"(?<![0-9A-Za-z_]){re.escape(value)}(?![0-9A-Za-z_])", message or ""):
                found.append(value)
    return found


def _named_table(entry: str) -> str:
    """The table a 表 line names: its first word."""
    return re.split(r"[\s—–]+", entry.strip(), maxsplit=1)[0].lower() if entry.strip() else ""


def _unnamed_tables(topic: dict) -> list[str]:
    """The tables code read from the topic's latest SQL that no 表 line names."""
    named = [_named_table(entry) for entry in topic.get("tables") or []]
    seen = (topic.get("sql_tables") or {}).get("tables") or []
    return [table for table in seen
            if not any(name and (table == name or table.endswith("." + name) or name.endswith("." + table))
                       for name in named)]


_ASKER_BASIS = re.compile(r"^(提问者\s*第\s*\d+\s*轮|假设)")


def _condition_line(value: str) -> str:
    head, basis = _split_basis(value)
    if not basis or _ASKER_BASIS.match(basis):
        return f"条件：{value}"
    return f"条件：{head} — 上轮写的依据，复述前要在本轮材料里核对：{basis}"


def _sql_tables(result: dict | None) -> set[str]:
    return {item.get("table", "").lower() for item in (result or {}).get("tables", []) if item.get("table")}


def _in_scope(scope_tables: list[str], tables: set[str]) -> bool:
    for name in scope_tables:
        name = name.lower()
        if any(table == name or table.endswith("." + name) for table in tables):
            return True
    return False


def _corrected(answer: str, block: dict | None, turn: int) -> bool:
    if block and turn in cited_turns(block.get("conditions") or []):
        return True
    return any(word in (answer or "") for word in _CORRECTION_WORDS)


def _elements(plan: dict | None, block: dict | None) -> list[dict]:
    """The question's things to find, from the plan tool, else from the block's 要素 lines
    (``E1｜<类别>｜<原话>｜<要找什么>｜…``)."""
    items = []
    for item in (plan or {}).get("items") or []:
        if isinstance(item, dict) and item.get("id"):
            items.append({key: str(item.get(key) or "") for key in ("id", "category", "phrase", "find")})
    if not items and block:
        for line in block.get("elements") or []:
            parts = [part.strip() for part in line.split("｜")]
            if len(parts) >= 4 and parts[0]:
                items.append(dict(zip(("id", "category", "phrase", "find"), parts[:4])))
    return items


def statement_chars(state: dict, real_only: bool = False) -> int:
    """Characters the statements take on the card (``real_only``: not the 待定 ones)."""
    return sum(len(_statement_line(item)) for item in state["statements"]
               if not (real_only and item.get("pending")))


def apply_turn(
    state: dict, *, turn: int, question: str, answer: str, segments: list[str],
    user_messages: dict, check: Callable[[str], tuple], catalog: str, plan: dict | None = None,
) -> dict:
    """The state after a finished question, and what this question showed: a dict with
    ``state`` (a new dict; ``state`` is not changed), ``block`` (parsed or None),
    ``block_status`` (ok / missing / invalid), ``problems``, ``topic``, ``segments`` (each
    with its role and the version code gave the 当前版), ``sql`` (the segment to show: the
    当前版, else the first), ``check`` and ``check_error`` (of that SQL), ``guard`` (the lines
    the guard adds), ``statements_over`` (a line when the statements passed their reserve),
    ``new_statements``, ``asks`` (the other asks' SQL: topic, version, ``sql``, ``check``,
    ``check_error``, one per segment marked 另一问).

    ``plan`` is the question's last ``plan`` tool input, if any: its items become the topic's
    elements, which the next card shows so a follow-up can mark each kept, new or changed.

    ``check(sql)`` returns ``(check-sql result or None, error text or None)``;
    ``user_messages`` maps each turn number to the asker's message of that turn."""
    state = copy.deepcopy(state)
    previous_catalog = state.get("catalog")
    state["catalog_changed"] = ([previous_catalog, catalog]
                                if previous_catalog and previous_catalog != catalog else None)
    state["catalog"] = catalog
    state["turn"] = turn
    block = parse_block(block_text(answer))
    problems = check_block(block, state, turn, len(segments)) if block is not None else ["没有增量块"]
    status = "missing" if block is None else ("invalid" if problems else "ok")
    valid = status == "ok"

    # the topic of this question
    if valid and block["roles"] == [] and segments:
        problems = problems + [f"SQL角色写了无，答案里有 {len(segments)} 段 SQL：都不算新版"]
    topic, notes = _resolve_topic(state, block if valid else None, question, turn)
    problems = problems + notes
    topic["last"] = turn
    topic["archived"] = False
    state["current_topic"] = topic["id"]
    if valid:
        _keep_gaps(topic, block["gaps"], turn)
    elements = _elements(plan, block if valid else None)
    if elements:
        topic["elements"] = elements

    # the SQL: only the segment marked 当前版 becomes the current SQL
    roles = {role["segment"]: role for role in (block or {}).get("roles") or []} if valid else {}
    shown_segments = []
    current_index = next((n for n, role in roles.items() if role["role"].startswith("当前")), None)
    sql_missing = bool(segments) and (not valid or block.get("roles") is None)
    if sql_missing:
        problems = problems + ([] if not valid else ["答案里有 SQL，增量块没有标 SQL角色：当前 SQL 不更新"])
    new_version = None
    previous_sql = previous_tables = None
    if current_index is not None:
        text = segments[current_index - 1]
        current = topic.get("sql")
        if current is not None and current["text"] != text:
            previous_sql = current
            previous_tables = (set(current["tables"]) if "tables" in current
                               else _sql_tables(check(current["text"])[0]))
        new_version = _new_version(topic, text, turn, roles[current_index]["note"])
        topic["tables"] = _dedupe(block["tables"])
        topic["joins"] = _dedupe(block["joins"])
        topic["conditions"] = _dedupe(block["conditions"])
        topic["params"] = _dedupe(block["params"])
    others, asks, notes = _other_asks(state, topic, roles, segments, turn, check, elements)
    problems = problems + notes
    for index, text in enumerate(segments, start=1):
        role = roles.get(index)
        owner = topic if index == current_index else others.get(index)
        shown_segments.append({
            "index": index, "sql": text, "role": role["role"] if role else None,
            "note": role["note"] if role else None,
            "version": owner["sql"]["v"] if owner else None,
            "topic": owner["id"] if owner else None,
            **({"topic_name": owner["name"], "placeholders": [{"text": p} for p in owner["sql"]["placeholders"]]}
               if index in others else {}),
        })

    # the check-sql of the topic's current SQL, run again by code
    current_check = current_error = None
    if topic.get("sql"):
        current_check, current_error = _check_topic_sql(topic, check)
    table_switch = None
    if previous_sql is not None and new_version is not None:
        table_switch = _table_switch(previous_tables, set(topic["sql"]["tables"]), answer,
                                     topic["id"], previous_sql["v"])
    shown = segments[current_index - 1] if current_index else (segments[0] if segments else None)
    if shown is not None and topic.get("sql") and shown == topic["sql"]["text"]:
        shown_check, shown_error = current_check, current_error
    elif shown is not None:
        shown_check, shown_error = check(shown)
    else:
        shown_check = shown_error = None

    # what code sees itself, kept whatever the block says: the tables of this turn's SQL (the
    # new current version, or with no usable block the SQL shown) and, with no usable block,
    # the values the asker typed this turn that the SQL uses
    if current_index is not None and topic.get("sql"):
        seen_check = current_check
    elif not valid and shown is not None:
        seen_check = shown_check
    else:
        seen_check = None
    if _sql_tables(seen_check):
        topic["sql_tables"] = {"turn": turn, "tables": sorted(_sql_tables(seen_check))}
    if not valid and segments:
        values = topic.setdefault("asker_values", [])
        for value in asker_values(question, segments):
            if not any(item["value"] == value for item in values):
                values.append({"turn": turn, "value": value})
        del values[:-MAX_ASKER_VALUES]
    state["unrecorded_sql"] = turn if sql_missing else None

    # statements: the asker's words, taken from the message, never from the model's quote.
    # A message answering last turn's guard question is a reply, not a new statement.
    asked = state.get("last_guard") or []
    replying = bool(asked)
    added: list = []
    fallback = False
    if valid:
        added, notes, fallback = _read_statements(state, block, turn, topic["id"], user_messages, asked)
        problems = problems + notes
        state["mappings"] = _dedupe(state["mappings"] + block["mappings"])
        state["preferences"] = _dedupe(state["preferences"] + block["preferences"])
        state["open_question"] = block["open_question"]
    else:
        state["open_question"] = None
    marked = valid and bool(block["statements"])
    if not replying and (fallback or (not marked and _corrected(answer, block if valid else None, turn))):
        if not any(s["turn"] == turn and s["pending"] for s in state["statements"]):
            entry = {"turn": turn, "text": question, "topic": topic["id"], "tables": [], "pending": True}
            state["statements"].append(entry)
            added.append(entry)

    # the guard
    guard_lines, shown_now = guard(
        state, block if valid else None, turn, topic["id"],
        topic["sql"]["text"] if current_index is not None and topic.get("sql") else None,
        _sql_tables(current_check) | {t.split(" ")[0].lower() for t in topic["tables"]})
    state["last_guard"] = shown_now

    over = None
    real = [s for s in state["statements"] if not s.get("pending")]
    if any(not s.get("pending") for s in added) and statement_chars(state, real_only=True) > STATEMENT_RESERVE:
        listed = "；".join(f"第 {s['turn']} 轮「{_short(s['text'])}」" for s in real)
        over = (f"你给过的说法已经很多（{len(real)} 条，超过 {STATEMENT_RESERVE} 字的保留额度），"
                f"下面这几条我会继续沿用：{listed}。要不要撤掉哪些？")

    state["last_block"] = status
    state["last_problems"] = problems if not valid else []
    state["missing_streak"] = 0 if valid else state.get("missing_streak", 0) + 1
    return {
        "state": state, "block": block, "block_status": status, "problems": problems,
        "topic": topic["id"], "topic_name": topic["name"], "segments": shown_segments,
        "version": topic["sql"]["v"] if topic.get("sql") else None, "new_version": new_version,
        "sql_missing": sql_missing, "sql": shown, "check": shown_check, "check_error": shown_error,
        "guard": guard_lines, "statements_over": over, "new_statements": added,
        "gaps": block["gaps"] if valid else [],
        "table_switch": table_switch, "asks": asks,
    }


def _new_version(topic: dict, text: str, turn: int, note: str) -> int | None:
    """``text`` as the topic's SQL: its new version number, None when it is the same SQL."""
    if topic.get("sql") is not None and topic["sql"]["text"] == text:
        return None
    number = len(topic["versions"]) + 1
    topic["versions"].append({"v": number, "turn": turn, "note": note})
    topic["sql"] = {"v": number, "text": text, "turn": turn}
    return number


def _check_topic_sql(topic: dict, check: Callable[[str], tuple]) -> tuple:
    """The topic's SQL checked by code; what the card says of it is kept on the topic."""
    result, error = check(topic["sql"]["text"])
    topic["sql"]["check"] = _check_summary(result, error)
    topic["sql"]["placeholders"] = [p.get("text") for p in (result or {}).get("placeholders", [])]
    topic["sql"]["tables"] = sorted(_sql_tables(result))
    return result, error


def _other_asks(state: dict, main: dict, roles: dict, segments: list[str], turn: int,
                check: Callable[[str], tuple], elements: list[dict]) -> tuple[dict, list[dict], list[str]]:
    """The segments marked 另一问, each recorded on its own topic: ``{segment: topic}``, what
    the answer shows of each (``apply_turn``'s ``asks``) and notes. The role's note is ``新：<名称>`` or ``#n <名称>``, then ``；`` and what to say of the
    version. A topic this turn already wrote is not written again. The block's 表 / 关联 / 条件 /
    假设 lines are the main topic's, so a changed SQL drops the ones this topic had: the card
    then names its tables from the SQL."""
    found, asks, notes, written = {}, [], [], {main["id"]}
    for index in sorted(roles):
        if not roles[index]["role"].startswith(OTHER_ASK):
            continue
        name, _, note = re.sub(r"[；;]", "；", roles[index]["note"]).partition("；")
        name, note = name.strip(), note.strip()
        old, new = _TOPIC.match(name), _NEW_TOPIC.match(name)
        given = int(old.group(1)) if old else None
        label = (old.group(2) if old else new.group(1) if new else name).strip()
        known = _topic(state, state["topic_aliases"].get(str(given), given)) if old else None
        if known is not None and known["id"] in written:
            notes.append(f"段{index} 标的话题 #{given} 这一轮已经有 SQL：这一段没有记成新版")
            continue
        topic = known
        if topic is None:
            topic = _new_topic(state, label or f"第 {turn} 轮第 {index} 段的问题", turn)
            if old and topic["id"] != given:
                state["topic_aliases"][str(given)] = topic["id"]
        written.add(topic["id"])
        topic["last"], topic["archived"] = turn, False
        if elements:
            topic["elements"] = elements
        new_version = _new_version(topic, segments[index - 1], turn, note)
        if new_version:
            topic.update(tables=[], joins=[], conditions=[], params=[])
        result, error = _check_topic_sql(topic, check)
        topic["sql_tables"] = {"turn": turn, "tables": sorted(_sql_tables(result))}
        found[index] = topic
        asks.append({"index": index, "topic": topic["id"], "topic_name": topic["name"], "note": note,
                     "version": topic["sql"]["v"], "new_version": new_version, "sql": topic["sql"]["text"],
                     "check": result, "check_error": error})
    return found, asks, notes


def _table_switch(before: set[str], after: set[str], answer: str, topic: int,
                  version: int) -> dict | None:
    """When a new 当前版 reads other tables than the topic's previous version (both from
    check-sql): the tables removed and added and the line the answer shows. Quiet when either
    check gave no tables, when tables were only added (a lookup join), or when the answer's
    prose (outside its SQL blocks) already names every removed table -- full name or the part
    after the last dot."""
    if not before or not after or before == after:
        return None
    removed, added = sorted(before - after), sorted(after - before)
    if not removed:  # only tables added (a lookup join): the rows counted need not change
        return None
    prose = _SQL_BLOCK.sub(" ", answer).lower()
    explained = bool(removed) and all(name in prose or name.rsplit(".", 1)[-1] in prose
                                      for name in removed)
    parts = ([f"去掉 {'、'.join(removed)}"] if removed else []) + ([f"加了 {'、'.join(added)}"] if added else [])
    line = None if explained else (f"这一版换了表：{'，'.join(parts)}——取数范围可能变了，"
                                   f"上一版是 #{topic} v{version}。")
    return {"removed": removed, "added": added, "previous": version, "explained": explained, "line": line}


def _resolve_topic(state: dict, block: dict | None, question: str, turn: int) -> tuple[dict, list]:
    """This question's topic, and notes on how it was found. ``新：名称`` makes a topic. A
    ``#n`` the conversation knows (directly, or as the id the model used for a topic code
    made: ``topic_aliases``) is that topic. An unknown ``#n 名称`` makes a topic with the next
    free id and remembers ``n`` for it (the model numbered a topic code never saw, after a
    turn without a block or on the first turn). An unknown ``#n`` without a name, no topic
    line, or no valid block: the current topic (a new one named after the question when
    there is none)."""
    aliases = state.setdefault("topic_aliases", {})
    named = (block or {}).get("topic")

    def current() -> dict:
        return _topic(state, state["current_topic"]) or _new_topic(state, question.strip()[:20], turn)

    if block is None:
        return current(), []
    if named is None:
        return current(), ["没有话题行：这一轮归当前话题"]
    if named.get("new"):
        return _new_topic(state, named["name"], turn), []
    given = named["id"]
    found = _topic(state, aliases.get(str(given), given))
    if found is not None:
        if named.get("name") and not found.get("name"):
            found["name"] = named["name"]
        return found, []
    if named.get("name"):
        made = _new_topic(state, named["name"], turn)
        if made["id"] != given:
            aliases[str(given)] = made["id"]
        note = f"话题 #{given} 不存在：按名称「{named['name']}」新建为 #{made['id']}"
        return made, [note + ("" if made["id"] == given else f"，之后的 #{given} 都指它")]
    topic = current()
    return topic, [f"话题 #{given} 不存在、也没写名称：这一轮归当前话题 #{topic['id']}"]


def _read_statements(state: dict, block: dict, turn: int, topic: int, user_messages: dict,
                     asked: list) -> tuple[list, list, bool]:
    """A valid block's 说法, 提醒答复 and 撤销说法 applied to ``state``: the statements added,
    the problems, and whether a quote failed (the whole message is then kept as 待定说法). The
    words are copied from the asker's message; a question, or this turn's message when it
    answers last turn's guard question (``asked``), is not a statement."""
    added, problems, fallback = [], [], False
    for item in block["statements"]:
        if asked and item["turn"] == turn:
            problems.append(f"第 {turn} 轮是对上一轮提醒的答复，不记成说法")
            continue
        source = user_messages.get(item["turn"]) if item["turn"] else None
        if not (item["turn"] and source and item["quote"] and item["quote"] in source):
            problems.append(f"说法的原话不在第 {item['turn']} 轮的消息里：{item['raw'][:80]}")
            fallback = True
            continue
        start = source.index(item["quote"])
        words = source[start:start + len(item["quote"])]
        if words.rstrip().endswith(("？", "?")):
            problems.append(f"说法是一个问题，不记：{_short(words)}")
            continue
        known = next((s for s in state["statements"] if s["turn"] == item["turn"] and s["text"] == words), None)
        if known is not None:
            if item.get("expr") and not known.get("expr"):
                known["expr"] = item["expr"]
            continue
        entry = {"turn": item["turn"], "text": words, "topic": item["topic"] or topic,
                 "tables": item["tables"], "pending": False, "expr": item.get("expr")}
        state["statements"].append(entry)
        added.append(entry)
    for reply in block["replies"]:
        asked_topic = next((a.get("topic") for a in asked if a["turn"] == reply["turn"]), topic)
        for entry in state["statements"]:
            if entry["turn"] != reply["turn"]:
                continue
            if reply["add"]:
                entry["add_requested"] = turn
            else:
                entry["not_applicable"] = _dedupe((entry.get("not_applicable") or []) + [asked_topic])
    for item in block["withdraw"]:
        remaining = []
        for entry in state["statements"]:
            if entry["turn"] == item["turn"] and (not item["quote"] or item["quote"] in entry["text"]):
                state["withdrawn"].append({"turn": entry["turn"], "text": entry["text"], "at": turn})
            else:
                remaining.append(entry)
        state["statements"] = remaining
    return added, problems, fallback


def _short(text: str, limit: int = GUARD_QUOTE_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", str(text)).lower()


def kept(item: dict, block: dict | None, sql: str | None) -> bool:
    """Whether this answer carried the statement: its turn is cited (提问者第 N 轮) in a 条件,
    关联 or 表 line of the block, or the current SQL holds the expression the statement's 说法
    line tied to it (``；SQL：<表达式>``), compared without whitespace or case."""
    lines = [*(block or {}).get("conditions", []), *(block or {}).get("joins", []),
             *(block or {}).get("tables", [])]
    if item["turn"] in cited_turns(lines):
        return True
    expr = item.get("expr")
    return bool(expr and sql and _squash(expr) in _squash(sql))


def guard(state: dict, block: dict | None, turn: int, topic: int, sql: str | None,
          sql_tables: set[str]) -> tuple[list[str], list[dict]]:
    """The lines to add when a statement in scope was not carried into this answer, and the
    statements they ask about (the next card says they were asked). Changes ``state``: a
    statement asked about is marked, so it is asked once; a second time only when the asker's
    reply this turn asked to add it (``提醒答复：第 N 轮 加上``) and this answer still lacks it."""
    if sql is None:
        return [], []
    lines, shown, seen = [], [], set()
    for item in state["statements"]:
        if item.get("pending") or item["turn"] >= turn or topic in (item.get("not_applicable") or []):
            continue
        if item["topic"] != topic and not _in_scope(item.get("tables") or [], sql_tables):
            continue
        key = (item["turn"], item["text"])
        if key in seen:
            continue
        seen.add(key)
        requested = item.pop("add_requested", None) == turn
        if kept(item, block, sql):
            continue
        if item.get("guarded") is None:
            lines.append(f"这次没有沿用你第 {item['turn']} 轮说的「{_short(item['text'])}」，要不要加上？")
        elif requested:
            lines.append(f"你要加上第 {item['turn']} 轮说的「{_short(item['text'])}」，但这一版还没有沿用它。")
        else:
            continue
        item["guarded"] = turn
        shown.append({"turn": item["turn"], "text": item["text"], "topic": topic})
    return lines, shown


# ---------------------------------------------------------------------- the card


def _statement_line(item: dict) -> str:
    scope = f"范围：#{item['topic']}"
    if item.get("tables"):
        scope += "；表 " + "、".join(item["tables"])
    if item.get("expr"):
        scope += f"；SQL：{item['expr']}"
    head = "待定 " if item.get("pending") else ""
    tail = "（模型没有标出哪句是说法，整句存下）" if item.get("pending") else ""
    if item.get("not_applicable"):
        tail += "（提问者说不适用于 " + "、".join(f"#{n}" for n in item["not_applicable"]) + "）"
    return f"- {head}第 {item['turn']} 轮「{item['text']}」— {scope}{tail}"


def _versions(topic: dict, compact: bool) -> str:
    if not topic["versions"]:
        return "还没有 SQL"
    if compact:
        return "、".join(f"v{v['v']}" + (f" {v['note']}" if v["note"] else "") for v in topic["versions"])
    return "、".join(f"v{v['v']}（第 {v['turn']} 轮" + (f"，{v['note']}" if v["note"] else "") + "）"
                     for v in topic["versions"])


def _index_line(topic: dict, current: bool, compact: bool) -> str:
    span = f"第 {topic['first']}–{topic['last']} 轮"
    if topic["archived"]:
        final = f"最终 v{topic['sql']['v']}" if topic.get("sql") else "没有 SQL"
        return f"- #{topic['id']} {topic['name']} — {span}；{final}（已归档，详情用 recall）"
    mark = "（当前）" if current else ""
    return f"- #{topic['id']} {topic['name']}{mark} — {span}；SQL {_versions(topic, compact and current)}"


def render_card(state: dict, *, turn: int, catalog: str | None = None,
                compact: bool | None = None) -> str:
    """The card the question of number ``turn`` carries (after the date line)."""
    compact = state.get("compact", False) if compact is None else compact
    catalog = catalog or state.get("catalog") or "unknown"
    lines = [f"【对话状态卡】服务维护；本轮是第 {turn} 轮；目录版本：{catalog}"]
    if state.get("catalog") and catalog != state["catalog"]:
        lines.append(f"目录版本变了（{state['catalog']} → {catalog}）：前面的答案可能要重看，要用的表重取取数包。")
    if not state["topics"]:
        lines.append("这是对话的第一个问题，还没有话题。")
        return "\n".join(lines)
    current = _topic(state, state["current_topic"])
    lines.append("话题索引（回到旧话题、要旧版 SQL 时用 recall 按轮号或话题与版本取回）：")
    lines.extend(_index_line(topic, topic is current, compact) for topic in state["topics"])
    if current is not None:
        lines.append(f"当前话题：#{current['id']} {current['name']}")
        sql = current.get("sql")
        if sql:
            lines += [f"当前 SQL（#{current['id']} v{sql['v']}，第 {sql['turn']} 轮）：", "```sql", sql["text"], "```",
                      f"check-sql（服务对 #{current['id']} v{sql['v']} 重跑）：{sql.get('check', '没跑')}"]
            if sql.get("placeholders"):
                lines.append("待确认占位：" + "；".join(sql["placeholders"]))
        if current.get("elements"):
            lines.append("要素（上一版答案拆出的要找的东西；追问时 plan 里每项标沿用 / 新 / 改，编号沿用）：")
            lines.extend(f"- {e['id']} {e['category']}「{e['phrase']}」→ {e['find']}" for e in current["elements"])
        lines.extend(f"表：{value}" for value in current["tables"])
        seen_turn = (current.get("sql_tables") or {}).get("turn")
        lines.extend(f"表：{table}（服务从第 {seen_turn} 轮的 SQL 读出；增量块没写这张表）"
                     for table in _unnamed_tables(current))
        lines.extend(f"关联：{value}" for value in current["joins"])
        lines.extend(_condition_line(value) for value in current["conditions"])
        lines.extend(f"假设：{value}" for value in current["params"])
        gaps = current.get("gaps") or []
        if gaps:
            lines.append("这个话题里提过、目录没定的（提议缺口，提问者没同意记录前仍按没定处理）：")
            lines.extend(f"- 第 {g['turn']} 轮：{g['missing']}" + (f"（{g['column']}）" if g.get("column") else "")
                         for g in gaps)
        for item in current.get("asker_values") or []:
            lines.append(f"提问者给的取值：第 {item['turn']} 轮「{item['value']}」（服务从提问者原话和那一轮的 SQL 认出；"
                         "那一轮的增量块缺失或没通过校验，条件没入卡，接着改时要保留）")
        others = [topic for topic in state["topics"] if topic is not current and not topic["archived"]
                  and topic["first"] == current["first"] and topic.get("sql")]
        if others:
            lines.append("和当前话题同一轮一起问的（追问哪一问，就以哪一问的 SQL 为底，增量块的话题写它的号）：")
        for topic in others:
            sql = topic["sql"]
            lines += [f"#{topic['id']} {topic['name']} 的 SQL（#{topic['id']} v{sql['v']}，第 {sql['turn']} 轮；"
                      f"check-sql：{sql.get('check', '没跑')}）：", "```sql", sql["text"], "```"]
            if sql.get("placeholders"):
                lines.append("待确认占位：" + "；".join(sql["placeholders"]))
    if state["statements"]:
        lines.append("提问者的说法（逐字；落在范围内的题要沿用，条件的依据写「提问者第 N 轮」）：")
        lines.extend(_statement_line(item) for item in state["statements"])
    if state["withdrawn"]:
        lines.append("已撤销的说法（不再沿用）：")
        lines.extend(f"- 第 {item['turn']} 轮「{item['text']}」（第 {item['at']} 轮撤销）" for item in state["withdrawn"])
    lines.extend(f"名字映射：{value}" for value in state["mappings"])
    lines.extend(f"偏好：{value}" for value in state["preferences"])
    for item in state.get("last_guard") or []:
        lines.append(f"上一轮提醒过：第 {item['turn']} 轮「{_short(item['text'])}」是否加上。这轮提问者若答要加，就把它写进 SQL、"
                     f"在条件里引用「提问者第 {item['turn']} 轮」，并写「提醒答复：第 {item['turn']} 轮 加上」；若答不加，"
                     f"写「提醒答复：第 {item['turn']} 轮 不加」（之后在 #{item['topic']} 不再提醒）。这句答复本身不是新的说法。")
    if state.get("unrecorded_sql"):
        number = state["unrecorded_sql"]
        lines.append(f"第 {number} 轮答案里的 SQL 没有记成新版（卡里的当前 SQL 还是更早那一版）；"
                     f"接着那一轮改时，先用 recall(turn={number}) 取回它。")
    if state.get("open_question"):
        lines.append(f"未决问题（上一轮问的；这轮没回答就按默认做法并说明）：{state['open_question']}")
    if state.get("last_block") in ("missing", "invalid"):
        why = "；".join(state.get("last_problems") or [])[:300]
        lines.append(f"上一轮的增量块：{'缺失' if state['last_block'] == 'missing' else '没通过校验'}（{why}）；"
                     "没变的字段沿用更早的，那一轮的 SQL 没有记成新版。这轮答案末尾务必附增量块（```text 代码块，"
                     "第一行「话题：」；上一轮若开了新话题，这轮写「新：<名称>」或卡里已有的话题号）。")
    return "\n".join(lines)


def compact(state: dict, *, turn: int, budget: int = DEFAULT_CARD_BUDGET) -> tuple[dict, list[int], str]:
    """Fit the card for question ``turn`` into ``budget`` characters: archive the least
    recently used topics other than the current one, then list the current topic's SQL
    versions by number and change note only. Statements are never archived. Returns the new
    state, the topics archived now, and the card."""
    state = copy.deepcopy(state)
    state["compact"] = False
    card = render_card(state, turn=turn)
    archived: list[int] = []
    while len(card) > budget:
        candidates = sorted((t for t in state["topics"]
                             if not t["archived"] and t["id"] != state["current_topic"]),
                            key=lambda t: (t["last"], t["id"]))
        if not candidates:
            break
        candidates[0]["archived"] = True
        archived.append(candidates[0]["id"])
        card = render_card(state, turn=turn)
    if len(card) > budget:
        state["compact"] = True
        card = render_card(state, turn=turn)
    return state, archived, card


def archive_notice(state: dict, archived: list[int]) -> str | None:
    if not archived:
        return None
    names = "、".join(f"#{t['id']} {t['name']}" for t in state["topics"] if t["id"] in archived)
    return f"对话状态卡超出预算，已把话题 {names} 归档成一行索引；要回到它们时直接说，我会按轮号取回。"


def view(state: dict) -> dict:
    """What the page shows of the card: the topic, the effective assumptions and statements."""
    current = _topic(state, state["current_topic"])
    return {
        "topic": current["id"] if current else None,
        "topic_name": current["name"] if current else None,
        "version": current["sql"]["v"] if current and current.get("sql") else None,
        "conditions": list(current["conditions"]) if current else [],
        "asker_values": [dict(item) for item in current.get("asker_values") or []] if current else [],
        "params": list(current["params"]) if current else [],
        "statements": [{"turn": s["turn"], "text": s["text"], "topic": s["topic"], "pending": s["pending"]}
                       for s in state["statements"]],
        "withdrawn": [{"turn": s["turn"], "text": s["text"]} for s in state["withdrawn"]],
        "topics": [{"id": t["id"], "name": t["name"], "first": t["first"], "last": t["last"],
                    "versions": [v["v"] for v in t["versions"]], "archived": t["archived"]}
                   for t in state["topics"]],
        "open_question": parse_open_question(state.get("open_question")),
        "missing_streak": state.get("missing_streak", 0),
    }


# ---------------------------------------------------------------------- recall

MAX_RECALL_ANSWER = 20_000


def recall(turns: list[dict], *, turn: int | None = None, topic: int | None = None,
           version: int | None = None) -> tuple[bool, str, dict]:
    """One earlier turn of this conversation's record: ``(ok, text for the model, data)``.
    By ``turn``, or by ``topic`` and ``version`` (the turn that version was written in;
    ``topic`` alone: its latest version)."""
    if turn is None and topic is None:
        return False, "recall: give turn, or topic (and version)", {}
    if turn is None:
        found = None
        for record in turns:
            for segment in record.get("segments") or []:
                if segment.get("topic") == topic and (version is None or segment.get("version") == version):
                    found = record
            if version is not None and found is not None:
                break
        if found is None:
            what = f"话题 #{topic}" + (f" 的 v{version}" if version is not None else "")
            return False, f"recall: 本对话没有{what}的 SQL（看状态卡的话题索引）", {}
        turn = found["turn"]
    record = next((item for item in turns if item.get("turn") == turn), None)
    if record is None:
        last = max((item.get("turn", 0) for item in turns), default=0)
        return False, f"recall: 本对话没有第 {turn} 轮（现在到第 {last} 轮）", {}
    status = record.get("status")
    lines = [f"第 {turn} 轮（话题 #{record.get('topic')}；{STATUS_WORDS.get(status, status)}）",
             f"问题：{record.get('question')}"]
    answer = record.get("answer")
    if status == "running":
        lines.append("这一轮还在进行，没有回答。")
    elif answer:
        cut = answer if len(answer) <= MAX_RECALL_ANSWER else answer[:MAX_RECALL_ANSWER] + "\n（回答过长，后面省略）"
        lines += ["回答：", cut]
    else:
        lines.append("这一轮没有回答。")
    for segment in record.get("segments") or []:
        role = segment.get("role") or "没标角色"
        label = f"段{segment['index']}（{role}" + (f"，#{segment['topic']} v{segment['version']}"
                                                  if segment.get("version") else "") + "）"
        if version is not None and segment.get("version") == version and segment.get("topic") == topic:
            label += " ← 要取的这一版"
        lines += [label + "：", "```sql", segment.get("sql", ""), "```"]
    data = {"turn": turn, "topic": record.get("topic"), "status": status,
            "versions": [s.get("version") for s in record.get("segments") or [] if s.get("version")]}
    return True, "\n".join(lines), data


STATUS_WORDS = {"done": "完成", "running": "进行中", "interrupted": "中断（服务重启）",
                "cancelled": "已停止", "error": "出错", "cap_reached": "到达上限",
                "refused": "模型拒答", "max_tokens": "输出被截断"}
