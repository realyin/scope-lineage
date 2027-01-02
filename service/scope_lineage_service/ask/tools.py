"""The tools the model is offered: the catalog answers the walk uses, nothing else -- all
read-only (the model has no tool that writes the pending file; the asker records a gap with
the page's button).

Each tool calls one ``CatalogState`` answer -- the function the HTTP endpoint and the MCP
tool of the same name call -- with the parameters that endpoint accepts. The descriptions
are the MCP tools' own words (``service/tests/test_ask_tools.py`` holds them to
``mcp_server.py``), so the two ways a model reaches the catalog say the same thing.

A tool's result for the model is the command's text form (what it prints without
``--json``): on catalog samples it is two to four times shorter than the JSON and is
the form the walk is written against. The page gets a small structured summary of the
same answer (``data``) instead, so it can show candidates, the tables and columns taken
into the pack and each check's findings without parsing text.

Every input is checked against its tool's schema before anything runs: an unknown tool,
an unknown or mistyped argument, or SQL longer than the server's body limit is a tool
error (``is_error``), and so is an input the command itself refuses, with the command's
sentence. Model output never names a path: the paths are the ones the server started
with.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from scope_lineage.cli_catalog_answers import CatalogAnswer, CatalogAnswerError
from scope_lineage.render.catalog_query import QUERY_KINDS
from scope_lineage.render.catalog_search import SEARCH_KINDS

from ..state import CatalogState

DEFAULT_MAX_RESULT_CHARS = 200_000
SUMMARY_ITEMS = 50

_STRINGS = {"type": "array", "items": {"type": "string"}}


def _schema(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {
        "type": "object", "properties": properties, "required": list(required),
        "additionalProperties": False,
    }


# The MCP tools' descriptions (docstrings and Field descriptions), word for word.
SEARCH = {
    "name": "search_catalog",
    "description": (
        "Find the catalog's own names for the asker's words: rank concepts, metrics, "
        "attributes, identifiers, code sets and tables against the text (also matching what "
        "each table's semantics document says it is) and return the best few to choose from. "
        "Use it first, before naming any table or column. Same as `scope-lineage catalog search`."
    ),
    "input_schema": _schema({
        "text": {"type": "string",
                 "description": "A business word, a column name or a whole question"},
        "kinds": {"type": "array", "items": {"type": "string", "enum": list(SEARCH_KINDS)},
                  "description": "Only these kinds of catalog object; every kind when omitted"},
        "limit": {"type": "integer", "minimum": 1,
                  "description": "How many hits to return (default 10)"},
        "tables": {"type": "array", "items": {"type": "string"},
                   "description": "Only what lives on these tables (db.table): an attribute, identifier or code set bound to one of their columns, a metric whose measure is there, a concept represented there, the tables themselves. Use it to look for the other parts of a question on the tables that hold the measure; every table when omitted"},
        "concepts": {"type": "array", "items": {"type": "string"},
                     "description": "Only what belongs to these concepts (concept ids): the concept, its attributes and identifiers, metrics on it, code sets coding its attributes, tables representing it. With tables, what both keep; every concept when omitted"},
    }, ("text",)),
}
CONTEXT = {
    "name": "catalog_context",
    "description": (
        "Everything one question needs about a few tables, columns and concepts in one "
        "answer: keys, time columns, join targets, constraints and metrics from the catalog; "
        "how to read each table, what it is not for, what to watch and its open questions from "
        "the table-semantics documents. A table marked as a source table is one no task in the "
        "corpus was parsed writing: its facts come from its metadata and the tables that read "
        "it, and it has no upstream. Name at least one table, column or concept. Same as "
        "`scope-lineage catalog context`."
    ),
    "input_schema": _schema({
        "tables": {**_STRINGS, "description": (
            "Tables to pack, as db.table: catalog facts, how to read it, one line a column")},
        "columns": {**_STRINGS, "description": (
            "Columns to answer in full, as db.table.column: binding, code values, derivation, notes")},
        "columns_of_table": {**_STRINGS, "description": (
            "Column names looked up in every table given in tables (each item may be "
            "comma-separated; table.col pins one table), answered in full like columns")},
        "concepts": {**_STRINGS, "description": (
            "Concepts by id, name, synonym or term: their tables, constraints, metrics")},
        "brief": {"type": "boolean", "description": (
            "A short table pack: columns by name only, cited rules without their SQL")},
        "focus": {"type": "boolean", "description": (
            "Narrow the watch items, open questions and rules to the requested columns, "
            "keeping those on how a table must be read and every open question; the pack "
            "says how many were left out (needs columns or columns_of_table)")},
    }),
}
QUERY = {
    "name": "query_catalog",
    "description": (
        "Answer one exact lookup from the catalog: a concept, a table, a column, an "
        "identifier, an attribute, a concept's one-hop neighbours, or (readers) which catalog "
        "tables read a table, in the catalog or not, or (value) which columns hold a stored value. An answer with no match "
        "says so. Same as `scope-lineage catalog query`."
    ),
    "input_schema": _schema({
        "kind": {"type": "string", "enum": list(QUERY_KINDS), "description": "What the term names"},
        "term": {"type": "string", "description": (
            "An id, a name, a synonym or a term; db.table for a table or readers (the bare table "
            "name when one table has it); db.table.column for a column")},
    }, ("kind", "term")),
}
CHECK_SQL = {
    "name": "check_sql",
    "description": (
        "Check hand-written SQL against the catalog before showing it: tables the catalog "
        "does not know, columns a table does not have, joins the catalog does not record, "
        "partition filters left out, sums inflated by a one-to-many join, code values outside a "
        "code set, and 待确认 placeholders. The SQL is parsed, never run. Same as "
        "`scope-lineage catalog check-sql`."
    ),
    "input_schema": _schema({
        "sql": {"type": "string", "description": "One or more SELECT statements, as text"},
    }, ("sql",)),
}
# Panel only (not an MCP tool): an earlier turn of this conversation, from its record. The
# conversation is bound by the service, never a parameter.
RECALL = {
    "name": "recall",
    "description": (
        "Get back an earlier turn of this conversation from its full record: the asker's "
        "question, the answer shown and every SQL block with its role and version. By turn "
        "number, or by topic number and SQL version (topic alone: its latest version), as the "
        "state card's topic index lists them. Read-only; reaches no other conversation."
    ),
    "input_schema": _schema({
        "turn": {"type": "integer", "minimum": 1, "description": "The turn number (the asker's Nth message)"},
        "topic": {"type": "integer", "minimum": 1, "description": "A topic number from the card's index"},
        "version": {"type": "integer", "minimum": 1, "description": "A SQL version of that topic"},
    }),
}

# Panel only (not an MCP tool): answers the asker marked 有用 or 已确认 in other conversations,
# found by the words of the question. Bound by the service; the model passes the text only.
SEARCH_CASES = {
    "name": "search_cases",
    "description": (
        "Find reference cases: earlier answers in other conversations that the asker marked "
        "已确认 (confirmed) or 有用 (helpful, not confirmed), ranked by the words of the text. "
        "At most three, each with its question, level, date, the catalog version it was answered "
        "against and its final SQL -- never its answer text. A case is a lead, not a fact: every "
        "table, column and condition must be found again in this question's material. Read-only."
    ),
    "input_schema": _schema({
        "text": {"type": "string", "description": "The question, or its key words"},
    }, ("text",)),
}


# Panel only (not an MCP tool): the question's approach, written before any catalog lookup.
# The loop runs no other tool until it has been called once in the question.
PLAN_KINDS = ("写取数 SQL", "解释表或口径", "审查给的 SQL", "修改上一版 SQL", "先澄清", "其他")
# The one kind answered with a question and no SQL: nothing to measure and nothing named to
# look up, so its items may be empty.
CLARIFY_FIRST = "先澄清"
PLAN_CATEGORIES = ("度量", "数什么", "筛选", "时间", "分组", "排序与条数", "输出", "口径偏好", "对象")
PLAN = {
    "name": "plan",
    "description": (
        "Write down, before any catalog lookup, how this question will be answered: what kind "
        "of question it is, the approach in one sentence, and the things to find in the "
        "catalog -- each with an id (E1, E2, ...), its category, the asker's words it comes "
        "from, what to find and the search words to try (synonyms included). Call it first in "
        "every question; call it again only if the approach changes. Then pass the item id as "
        "`item` to each search_catalog, query_catalog and catalog_context call made for it."
    ),
    "input_schema": _schema({
        "kind": {"type": "string", "enum": list(PLAN_KINDS),
                 "description": "写取数 SQL (write SQL for a number or rows), 解释表或口径 (what a "
                                "table, column or definition is), 审查给的 SQL (check the asker's SQL), "
                                "修改上一版 SQL (change the previous answer's SQL), 先澄清 (only when "
                                "the question names neither a number nor a specific thing to find -- "
                                "answered with one question and 2-3 options, no SQL), 其他"},
        "approach": {"type": "string", "description": "The approach, in one sentence"},
        "items": {"type": "array", "description": "The things to find, in order", "items": {
            "type": "object", "required": ["id", "category", "phrase", "find"],
            "properties": {
                "id": {"type": "string", "description": "E1, E2, ..."},
                "category": {"type": "string", "enum": list(PLAN_CATEGORIES),
                             "description": "度量 (what number), 数什么 (what thing is counted and its "
                                            "identifier; required when counting), 筛选 (which rows), 时间, 分组, "
                                            "排序与条数, 输出 (rows or a total; which columns), "
                                            "口径偏好, 对象 (a thing asked about, for 解释表或口径 / 审查给的 SQL)"},
                "phrase": {"type": "string", "description": "The asker's words this item comes from"},
                "find": {"type": "string", "description": "What to find in the catalog"},
                "terms": {**_STRINGS, "description": "Search words to try, synonyms included"},
                "carry": {"type": "string", "enum": ["沿用", "新", "改"],
                          "description": "On a follow-up: kept from the last answer, new, or changed"},
                "ask": {"type": "integer", "minimum": 1,
                        "description": "Only when the message asks several things: which one (1, 2, ...) "
                                       "this item is for; leave it out for an item they all need"},
            }}},
    }, ("kind", "approach", "items")),
}
# Panel only (not an MCP tool): before the first check_sql, what each plan item uses and which
# candidates were looked at; the service answers with leads from the catalog (choose.py).
CHOOSE = {
    "name": "choose",
    "description": (
        "After searching and before the first catalog_context, say for every plan item what you "
        "mean to use and which candidates you looked at and set aside, and which tables you mean "
        "to read. The service places each "
        "candidate on the catalog's tables and answers with leads the choice may have missed "
        "(for example a candidate set aside because it is not on the chosen table, on a table "
        "that also holds the measure). A table a lead names can go into the same catalog_context "
        "call to be compared. Call it once before the first catalog_context; again only if the "
        "choice changes."
    ),
    "input_schema": _schema({
        "items": {"type": "array", "description": "One entry per plan item", "items": {
            "type": "object", "required": ["item", "verdict", "use"],
            "properties": {
                "item": {"type": "string", "description": "The plan item id (E1, E2, ...)"},
                "verdict": {"type": "string", "enum": ["找到", "近似", "没找到"]},
                "use": {**_STRINGS, "description": "What you mean to use for it: object ids or db.table.column; "
                                                   "沿用 for an item kept from the last answer"},
                "candidates": {"type": "array", "description": "Looked at but not used", "items": {
                    "type": "object", "required": ["ref", "status"],
                    "properties": {
                        "ref": {"type": "string", "description": "Object id or db.table.column"},
                        "status": {"type": "string", "enum": ["近似", "不在所选表上", "含义不对", "其他"],
                                   "description": "Why it was set aside: close in meaning (近似), not on the "
                                                  "chosen table, wrong meaning, or other"},
                        "why": {"type": "string"},
                    }}},
            }}},
        "tables": {"type": "array", "description": "The tables you mean to read", "items": {
            "type": "object", "required": ["table"],
            "properties": {"table": {"type": "string"}, "why": {"type": "string"}}}},
    }, ("items", "tables")),
}
# The walk's own count (step 1: each fallback tried once): on the third search for one item,
# say what is left instead of a fourth rewording.
SEARCH_NOTE_AT = 3
SEARCH_NOTE = ("\n（{item} 这一项已搜 {n} 次：改用限定表的检索（tables=度量那一项全部候选所在的表；状态、类型的说法加 "
               "kinds=[\"code_set\"]），或者按第 4 步取最有依据的写并加占位注释，不再换说法重搜。）\n")
ITEM_ARG = {"type": "string", "description": "The plan item (E1, E2, ...) this call is for"}
ASKS_ARG = {"type": "array", "items": {"type": "integer", "minimum": 1},
            "description": "Only when the message asks several things and gets several SQLs: which of them "
                           "this SQL answers, as numbered in plan's ask; only their items are then checked"}
ITEM_TOOLS = ("search_catalog", "query_catalog", "catalog_context")


def with_argument(tool: dict, name: str, spec: dict) -> dict:
    """A catalog tool's definition with one panel-only argument added."""
    schema = tool["input_schema"]
    return {**tool, "input_schema": {**schema, "properties": {**schema["properties"], name: spec}}}


@dataclass
class ToolOutcome:
    """One tool call's result: ``text`` goes to the model, ``data`` to the page."""

    ok: bool
    text: str
    data: dict = field(default_factory=dict)
    exit_code: int | None = None


def without_nulls(schema: dict, args):
    """``args`` without the optional arguments given as null: many models send ``null`` for
    a field they mean to leave out. A required argument given as null is kept (and refused)."""
    if not isinstance(args, dict):
        return args
    required = set(schema.get("required") or [])
    return {name: value for name, value in args.items() if value is not None or name in required}


def check_input(schema: dict, args) -> str | None:
    """Why ``args`` does not fit ``schema`` (the subset of JSON Schema used above), or None."""
    if not isinstance(args, dict):
        return "the input must be a JSON object"
    properties = schema["properties"]
    unknown = sorted(set(args) - set(properties))
    if unknown:
        return f"unknown argument(s): {', '.join(unknown)}"
    for name in schema["required"]:
        if name not in args:
            return f"{name} is required"
    for name, value in args.items():
        problem = _check_value(name, properties[name], value)
        if problem:
            return problem
    return None


def _check_value(name: str, spec: dict, value) -> str | None:
    kind = spec["type"]
    if kind == "string":
        if not isinstance(value, str):
            return f"{name} takes a string"
        if "enum" in spec and value not in spec["enum"]:
            return f"{name} must be one of {', '.join(spec['enum'])}, not {value!r}"
    elif kind == "boolean":
        if not isinstance(value, bool):
            return f"{name} takes true or false"
    elif kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return f"{name} takes an integer"
        if value < spec.get("minimum", value):
            return f"{name} takes an integer >= {spec['minimum']}"
    elif kind == "object":
        if not isinstance(value, dict):
            return f"{name} takes an object"
        properties = spec.get("properties") or {}
        unknown = sorted(set(value) - set(properties))
        if unknown:
            return f"{name}: unknown field(s): {', '.join(unknown)}"
        for field_name in spec.get("required") or []:
            if field_name not in value or value[field_name] is None:
                return f"{name}: {field_name} is required"
        for field_name, item in value.items():
            if item is None:
                continue
            problem = _check_value(f"{name}.{field_name}", properties[field_name], item)
            if problem:
                return problem
    elif kind == "array":
        if not isinstance(value, list):
            return f"{name} takes a list"
        for item in value:
            problem = _check_value(f"each item of {name}", spec["items"], item)
            if problem:
                return problem
    return None


class ToolBox:
    """The tools over one ``CatalogState``: all read-only. There is no ``add_pending``: a gap
    is recorded only when the asker agrees, by the page's button (``POST /api/pending``), never
    by the model. ``pending`` says whether the server has a pending file the page can write."""

    def __init__(
        self, state: CatalogState, *, max_sql: int, max_result_chars: int = DEFAULT_MAX_RESULT_CHARS
    ) -> None:
        self.state = state
        self.max_sql = max_sql
        self.max_result_chars = max_result_chars
        self.pending = state.pending_path is not None
        offered = [SEARCH, CONTEXT, QUERY, CHECK_SQL]
        self._tools = {tool["name"]: tool for tool in offered}

    def definitions(self) -> list[dict]:
        """The tool list, in one fixed order (it is part of the cached prompt prefix)."""
        return [dict(tool) for tool in self._tools.values()]

    def call(self, name: str, args) -> ToolOutcome:
        tool = self._tools.get(name)
        if tool is None:
            return ToolOutcome(False, f"no tool named {name!r}")
        note = None
        args = without_nulls(tool["input_schema"], args)
        if name == "search_catalog" and isinstance(args, dict) and "kind" in args and "kinds" not in args:
            kind = args["kind"]
            args = {**{k: v for k, v in args.items() if k != "kind"},
                    "kinds": kind if isinstance(kind, list) else [kind]}
        if name == "search_catalog" and isinstance(args, dict) and isinstance(args.get("kinds"), list):
            args, note = _search_kinds(args)
        problem = check_input(tool["input_schema"], args)
        if problem is None and name == "check_sql" and \
                len(args.get("sql") or "") > self.max_sql:
            problem = f"sql is longer than this server takes ({self.max_sql} characters)"
        if problem:
            return ToolOutcome(False, f"{name}: {problem}")
        try:
            outcome = getattr(self, "_" + name)(**args)
        except CatalogAnswerError as error:
            return ToolOutcome(False, error.message, exit_code=error.exit_code)
        if note:
            outcome.text = note + "\n" + outcome.text
            outcome.data["note"] = note
        return outcome

    # ------------------------------------------------------------------ tools

    def _search_catalog(self, text: str, kinds=None, limit: int = 10, tables=None, concepts=None) -> ToolOutcome:
        answer = self.state.search(text, kinds or None, limit, tables or None, concepts or None)
        hits = [
            {key: hit.get(key) for key in ("kind", "id", "name", "where")}
            for hit in answer.result["hits"][:SUMMARY_ITEMS]
        ]
        # every hit's id in rank order, for the record (what the model was shown, not just the
        # page's summary)
        hit_ids = [hit.get("id") for hit in answer.result["hits"]]
        return self._outcome(answer, {"text": text, "kinds": kinds or [], "hits": hits, "hit_ids": hit_ids})

    def _catalog_context(self, tables=(), columns=(), columns_of_table=(), concepts=(),
                         brief: bool = False, focus: bool = False) -> ToolOutcome:
        answer = self.state.context(
            tables=list(tables), columns=list(columns), columns_of_table=list(columns_of_table),
            concepts=list(concepts), brief=brief, focus=focus,
        )
        pack = answer.result
        data = {
            "tables": [item["table"] for item in pack["tables"]][:SUMMARY_ITEMS],
            "columns": [f"{item['table']}.{item['column']}" for item in pack["columns"]][:SUMMARY_ITEMS],
            "concepts": [item.get("id") for item in pack["concepts"]][:SUMMARY_ITEMS],
            "missing": [f"{item.get('kind')} {item.get('term')}" for item in pack["missing"]][:SUMMARY_ITEMS],
            "brief": brief, "focus": focus,
            "facts": [_table_facts(item) for item in pack["tables"]][:SUMMARY_ITEMS],
        }
        return self._outcome(answer, data)

    def _query_catalog(self, kind: str, term: str) -> ToolOutcome:
        answer = self.state.query(kind, term)
        matches = [
            match.get("id") or match.get("table") or match.get("column") or match.get("name")
            for match in answer.result["matches"][:SUMMARY_ITEMS]
        ]
        data = {"kind": kind, "term": term, "matches": matches}
        for key in ("resolved", "nearest"):
            if answer.result.get(key):
                data[key] = answer.result[key]
        return self._outcome(answer, data)

    def _check_sql(self, sql: str) -> ToolOutcome:
        answer = self.state.check_sql(sql)
        result = answer.result
        counts = {"error": 0, "warning": 0, "info": 0}
        for finding in result["findings"]:
            counts[finding["severity"]] = counts.get(finding["severity"], 0) + 1
        data = {
            "sql": sql,
            "errors": counts["error"], "warnings": counts["warning"], "infos": counts["info"],
            "findings": [
                {key: finding.get(key) for key in ("severity", "rule", "table", "column", "message")}
                for finding in result["findings"][:SUMMARY_ITEMS]
            ],
            "placeholders": placeholders_of(result),
        }
        return self._outcome(answer, data)

    def _outcome(self, answer: CatalogAnswer, data: dict) -> ToolOutcome:
        text = answer.text()
        if len(text) > self.max_result_chars:
            text = (text[: self.max_result_chars]
                    + f"\n（输出过长，只给出前 {self.max_result_chars} 个字符；用 brief、focus 或更少的表、列重跑）\n")
        data["chars"] = len(text)
        return ToolOutcome(True, text, data, answer.exit_code)


# Kinds agents ask a search for that are another kind's words.
_KIND_ALIASES = {"column": "attribute", "columns": "attribute", "field": "attribute",
                 "attributes": "attribute", "metrics": "metric", "concepts": "concept",
                 "tables": "table", "code": "code_set", "code_sets": "code_set"}


def _search_kinds(args: dict) -> tuple[dict, str | None]:
    """``search_catalog`` arguments with kinds an agent misspells straightened: a known
    alias becomes its kind (``column`` -> ``attribute``), an unknown kind is dropped, and the
    note says what was done (None when nothing was)."""
    known = SEARCH["input_schema"]["properties"]["kinds"]["items"]["enum"]
    kinds, changed, dropped = [], [], []
    for kind in args["kinds"]:
        value = str(kind).strip().lower()
        if value in known:
            target = value
        elif value in _KIND_ALIASES:
            target = _KIND_ALIASES[value]
            changed.append(f"{kind}→{target}")
        else:
            dropped.append(str(kind))
            continue
        if target not in kinds:
            kinds.append(target)
    if not changed and not dropped:
        return args, None
    parts = ([f"按 {'、'.join(changed)} 检索"] if changed else []) + \
        ([f"不认识的种类 {'、'.join(dropped)} 没有用（可用：{'、'.join(known)}）"] if dropped else [])
    return {**args, "kinds": kinds}, "（" + "；".join(parts) + "）"


def _table_facts(table: dict) -> dict:
    """What the process view says a context pack told about one table: what a row is, how
    to read its partition, and the ids of its rules, constraints and open questions."""
    semantics = table.get("semantics") or {}
    row = semantics.get("row")
    if isinstance(row, dict):
        row = row.get("text") or row.get("what")
    return {
        "table": table.get("table"),
        # a table the corpus only reads: no upstream, no rules of its own
        **({"source": True} if table.get("source") else {}),
        "row": str(row or "")[:200],
        "partition": table.get("partition"),
        "rules": [r.get("id") for r in semantics.get("rules") or [] if r.get("id")],
        "constraints": [c.get("id") for c in table.get("constraints") or [] if c.get("id")],
        "questions": [{"id": q.get("id"), "text": str(q.get("text") or "")[:120]}
                      for q in semantics.get("questions") or [] if q.get("id") and q.get("status") != "answered"],
    }


def placeholders_of(check_result: dict) -> list[dict]:
    """The 待确认 placeholders a ``check_sql`` answer found, with their table and column."""
    return [
        {key: item.get(key) for key in ("statement", "text", "written", "table", "column")}
        for item in check_result.get("placeholders", [])[:SUMMARY_ITEMS]
    ]


class ConversationTools:
    """The catalog tools plus ``recall`` (and ``search_cases``) bound to one conversation: what
    the panel offers. ``cases`` is a function of ``text`` returning ``(ok, text, data)``, bound
    by the service to leave this conversation out.

    ``recall`` is a function of ``turn``, ``topic`` and ``version`` returning ``(ok, text,
    data)``; the service binds it to the conversation, so the model cannot name another one.
    The tool list is the catalog tools in their fixed order, then ``recall``: the same on every
    request, so it stays in the cached prefix."""

    def __init__(self, toolbox: ToolBox, recall, cases=None, asker=None) -> None:
        self.toolbox = toolbox
        self.asker = asker  # what the asker wrote in this conversation, read when SQL is checked
        self.recall = recall
        self.cases = cases
        self.state = toolbox.state
        self.pending = toolbox.pending
        self.max_sql = toolbox.max_sql
        self.searches: dict[str, int] = {}  # search_catalog calls per plan item since the last plan
        self.plan_items: list[dict] = []
        self.chosen = False
        self.choice: dict = {}  # the last choose that was accepted

    def definitions(self) -> list[dict]:
        catalog = [with_argument(tool, "item", ITEM_ARG) if tool["name"] in ITEM_TOOLS
                   else with_argument(tool, "asks", ASKS_ARG) if tool["name"] == "check_sql" else tool
                   for tool in self.toolbox.definitions()]
        return ([dict(PLAN)] + catalog + [dict(CHOOSE), dict(RECALL)]
                + ([dict(SEARCH_CASES)] if self.cases else []))

    def _choose(self, args) -> ToolOutcome:
        args = without_nulls(CHOOSE["input_schema"], args)
        problem = _choose_problem(args, self.plan_items)
        if problem:
            return ToolOutcome(False, f"choose: {problem}")
        self.chosen = True
        self.choice = args
        return _choose_text(self, args)

    def call(self, name: str, args) -> ToolOutcome:
        if name == "plan":
            args = without_nulls(PLAN["input_schema"], args)
            problem = check_input(PLAN["input_schema"], args)
            if problem is None and not args.get("items") and args.get("kind") != CLARIFY_FIRST:
                problem = "items is empty: list at least one thing to find"
            if problem:
                return ToolOutcome(False, f"plan: {problem}")
            ids = [item["id"] for item in args.get("items") or []]
            self.searches = {}
            self.plan_items = list(args.get("items") or [])
            self.choice = {}  # a new plan's items are checked against a new choose only
            return ToolOutcome(True, "已记下思路和要找的东西：" + ("、".join(ids) or "（无）")
                               + "。为某一项检索时，把它的编号作为 item 传给 search_catalog、"
                               "query_catalog、catalog_context。", {"items": ids}, 0)
        if name == "choose":
            return self._choose(args)
        item = None
        if name in ITEM_TOOLS and isinstance(args, dict) and "item" in args:
            item = args.get("item")
            args = {key: value for key, value in args.items() if key != "item"}
        if name == "search_catalog" and isinstance(item, str) and item:
            self.searches[item] = self.searches.get(item, 0) + 1
            outcome = self.toolbox.call(name, args)
            if self.searches[item] == SEARCH_NOTE_AT:
                outcome = ToolOutcome(outcome.ok, outcome.text + SEARCH_NOTE.format(item=item, n=SEARCH_NOTE_AT),
                                      {**(outcome.data or {}), "search_note": True}, outcome.exit_code)
            return outcome
        if name == "search_cases" and self.cases is not None:
            args = without_nulls(SEARCH_CASES["input_schema"], args)
            problem = check_input(SEARCH_CASES["input_schema"], args)
            if problem is None and not str(args.get("text") or "").strip():
                problem = "text is empty"
            if problem:
                return ToolOutcome(False, f"search_cases: {problem}")
            ok, text, data = self.cases(args["text"])
            return ToolOutcome(ok, text, data, 0 if data.get("cases") else 1)
        if name == "check_sql":
            asks = None
            if isinstance(args, dict) and "asks" in args:
                asks = [args["asks"]] if isinstance(args["asks"], int) else args["asks"]
                args = {key: value for key, value in args.items() if key != "asks"}
                problem = _check_value("asks", ASKS_ARG, asks) if asks is not None else None
                if problem:
                    return ToolOutcome(False, f"check_sql: {problem}")
            outcome = self.toolbox.call(name, args)
            if self.asker is not None:
                outcome = _asker_values_kept(outcome, self.asker())
            return _items_checked(self, outcome, asks)
        if name != "recall":
            return self.toolbox.call(name, args)
        args = without_nulls(RECALL["input_schema"], args)
        problem = check_input(RECALL["input_schema"], args)
        if problem is None and "turn" not in args and "topic" not in args:
            problem = "give turn, or topic (and version)"
        if problem:
            return ToolOutcome(False, f"recall: {problem}")
        ok, text, data = self.recall(**args)
        return ToolOutcome(ok, text, data, 0 if ok else 1)


ASKER_VALUE_NOTE = "这个值是提问者给的、目录没登记：保留它，答案里说明并列出已登记的值请提问者确认。"


def _asker_values_kept(outcome: ToolOutcome, asker: str) -> ToolOutcome:
    """``check_sql`` with each ``code_value_unknown`` whose value the asker wrote said so: that
    value is the asker's condition, kept and confirmed, not replaced by a listed one."""
    from .memory import asker_values

    data = outcome.data or {}
    unknown = [f for f in data.get("findings") or [] if f.get("rule") == "code_value_unknown"]
    if not unknown or not asker:
        return outcome
    given = set(asker_values(asker, [data.get("sql") or ""]))
    text, findings = outcome.text, []
    for finding in data["findings"]:
        message = finding.get("message") or ""
        value = _COMPARED.search(message) if finding.get("rule") == "code_value_unknown" else None
        if value and value.group(1) in given:
            text = text.replace(message, message + ASKER_VALUE_NOTE)
            finding = {**finding, "message": message + ASKER_VALUE_NOTE, "asker_value": True}
        findings.append(finding)
    return ToolOutcome(outcome.ok, text, {**data, "findings": findings}, outcome.exit_code)


def _items_checked(tools: "ConversationTools", outcome: ToolOutcome, asks: list[int] | None = None) -> ToolOutcome:
    """``check_sql`` with 问题的各项 added once choose has run: the plan items the SQL left out.
    With ``asks``, only the items of those asks and the ones every ask shares; numbers no item
    has are ignored, so a wrong one hides nothing."""
    from scope_lineage.render.catalog_view import CatalogView

    from .items_check import items_not_in_sql, render_items

    sql = (outcome.data or {}).get("sql")
    if not tools.choice or not outcome.ok or not sql:
        return outcome
    owners = {item["ask"] for item in tools.plan_items if item.get("ask")}
    named = owners & set(asks or [])
    items = [item for item in tools.plan_items if not named or not item.get("ask") or item["ask"] in named]
    missing = items_not_in_sql(CatalogView(tools.state.inputs().document), items, tools.choice, sql)
    if not missing:
        return outcome
    return ToolOutcome(outcome.ok, outcome.text + render_items(missing) + (ASKS_NOTE if len(owners) > 1 and not named else ""),
                       {**outcome.data, "items_missing": missing}, outcome.exit_code)


ASKS_NOTE = "这次问了几件事：这段 SQL 只答其中几问时，check_sql 加上 asks（第几问），就只查那几问的项。\n"
_COMPARED = re.compile(r"与 '((?:[^']|'')*)' 比较")


def _choose_problem(args, plan_items: list[dict]) -> str | None:
    problem = check_input(CHOOSE["input_schema"], args)
    if problem:
        return problem
    given = [entry["item"] for entry in args["items"]]
    missing = [item["id"] for item in plan_items if item["id"] not in given]
    if missing:
        return "plan 里的这些项没有写：" + "、".join(missing) + "（每一项都要有一条）"
    return None


def _choose_text(tools: "ConversationTools", args) -> ToolOutcome:
    from scope_lineage.render.catalog_view import CatalogView

    from .choose import check_choice

    current = tools.state.inputs()
    text, data = check_choice(
        CatalogView(current.document),
        lambda words, kinds, limit, tables: tools.state.search(words, kinds, limit, tables).result,
        tools.plan_items, args)
    return ToolOutcome(True, text, data, 0)
