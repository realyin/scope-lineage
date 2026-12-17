"""Chinese restatements of contract expressions and structures (semantic profile, R4).

One theme only: turn an expression string or a structural tuple from the lineage
contract into one short Chinese sentence. Nothing here reads a document, decides a
role, or builds a profile -- ``semantic_profile`` does that and calls in here for the
words. The ``stages`` block reuses the same templates, and the window-intent wording
lives here while the intent *decision* (R6) stays in ``semantic_profile``.

Two rules the templates never break:

- **Structural words only.** A template may name a SQL operation (聚合 / 去重 / 窗口 /
  常量 / 合并 / 过滤 / 投影) and may echo an expression verbatim; it may never name a
  business concept. Anything the vocabulary cannot restate returns ``None`` and the
  caller keeps the raw expression instead of guessing.
- **Literals come from the raw expression.** Callers pass ``raw_expression`` /
  ``expression_sql`` / the end-to-end ``expression`` -- the verbatim text, always present
  -- rather than ``display_expression``, which appears only when alias resolution changed
  the text; the templates echo what they are given, string literals keeping their case.

Identifiers are re-rendered without their backticks and a bare column is printed by its
column name alone; the qualified fact stays in the profile's ``sources[]``, so the
sentence does not have to carry it.
"""

from __future__ import annotations

import copy
import datetime
import functools
import re
from typing import Iterable, Mapping, Sequence

import sqlglot
from sqlglot import exp

from .. import function_catalog
from .markdown_text import normalize_inline as _normalize_inline


# The renderer may not import scope internals (architecture rule), so the dialect name
# is repeated here exactly as `scope/_constants.py` declares it.
DIALECT = "spark"

UDF_MARKER = "UDF 黑盒"

# A CASE with more branches than this is folded to a preview instead of listed in full.
CASE_BRANCH_PREVIEW_LIMIT = 6
CASE_BRANCH_PREVIEW_COUNT = 3

# The template families the glossary maps onto. Enumerated so a test can assert that no
# glossary entry points at a template that does not exist.
TEMPLATE_KINDS = frozenset(
    {
        "null_fill",
        "cast",
        "concat",
        "date",
        "text",
        "if",
        "round",
        "aggregate",
        "regex",
        "json",
        "explode",
        "numeric",
        "pattern",
    }
)

# The first-phase function vocabulary, explicit so tests can enumerate it and a reviewer
# can see the whole surface at once. A function outside it is never restated.
FUNCTION_GLOSSARY: dict[str, str] = {
    "COALESCE": "null_fill",
    "NVL": "null_fill",
    "IFNULL": "null_fill",
    "CAST": "cast",
    "CONCAT": "concat",
    "CONCAT_WS": "concat",
    "DATE_ADD": "date",
    "DATE_SUB": "date",
    "DATE_FORMAT": "date",
    "TO_DATE": "date",
    "DATEDIFF": "date",
    "DATE_TRUNC": "date",
    "UPPER": "text",
    "LOWER": "text",
    "TRIM": "text",
    "IF": "if",
    "ROUND": "round",
    "FLOOR": "round",
    "CEIL": "round",
    "SUM": "aggregate",
    "COUNT": "aggregate",
    "AVG": "aggregate",
    "MIN": "aggregate",
    "MAX": "aggregate",
    # WI-1d: the families the real corpus left unrestated most often.
    "REGEXP_REPLACE": "regex",
    "REGEXP_EXTRACT": "regex",
    "RLIKE": "regex",
    "LIKE": "pattern",
    "GET_JSON_OBJECT": "json",
    "FROM_JSON": "json",
    "JSON_TUPLE": "json",
    "EXPLODE": "explode",
    "POSEXPLODE": "explode",
    "SPLIT": "explode",
    "SUBSTRING": "text",
    "SUBSTR": "text",
    "LENGTH": "text",
    "REPLACE": "text",
    "UNIX_TIMESTAMP": "date",
    "FROM_UNIXTIME": "date",
    "CURRENT_TIMESTAMP": "date",
    "CURRENT_DATE": "date",
    "NULLIF": "null_fill",
    "NVL2": "null_fill",
    "ABS": "numeric",
    "GREATEST": "numeric",
    "LEAST": "numeric",
}

# The null-handling family is not all "fill a null in": NULLIF and NVL2 decide with a
# null rather than replace one, so they are named instead of being given the COALESCE
# sentence, which would state a substitution the SQL does not perform.
_NULL_DECIDING_FUNCTIONS = frozenset({"NULLIF", "NVL2"})

# The regex family, one verb each. A shared "正则" sentence would lose the difference
# between replacing, extracting and testing.
_REGEX_TEXT = {
    "REGEXP_REPLACE": "正则替换",
    "REGEXP_EXTRACT": "正则提取",
    "RLIKE": "正则匹配",
}

# Arithmetic has no function name to look up, so the node types stand in for one.
_ARITHMETIC_NODES = (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod)

# Aggregate functions whose result is a measure rather than a picked row value; used by
# the profile's structural-role rule (R5) and kept next to the glossary it belongs to.
NUMERIC_AGGREGATE_FUNCTIONS = frozenset({"SUM", "COUNT", "AVG"})
SELECTIVE_AGGREGATE_FUNCTIONS = frozenset({"MIN", "MAX"})

# WI-1f, the structural gloss a few call shapes get in parentheses after the call. The
# call itself is never replaced -- the SQL stays readable and the gloss only says which
# of two structural readings applies -- and MIN/MAX depend on the argument's declared
# type, which the caller supplies as ``column_types``. No entry names a business idea.
_TEMPORAL_SELECTIVE_TEXT = {"MAX": "最晚时间", "MIN": "最早时间"}
_SCALAR_SELECTIVE_TEXT = {"MAX": "最大值", "MIN": "最小值"}

# The declared types that make MIN/MAX a "time", reusing the profile's own prefix rule.
_TEMPORAL_TYPE_PREFIXES = ("timestamp", "date", "datetime")

# WI-1f. One fixed sentence per join type, saying what happens to the rows the join
# cannot match. It is a property of the join type and of nothing else, so it is a
# constant rather than something derived per document; a join type outside this table
# (SEMI / ANTI / a kind the parser passed through) gets no sentence at all rather than
# an approximate one.
JOIN_NULL_SEMANTICS = {
    "LEFT_OUTER": "右侧无匹配时保留左行，右侧字段为空",
    "INNER": "无匹配的行被丢弃",
    "RIGHT_OUTER": "左侧无匹配时保留右行，左侧字段为空",
    "FULL_OUTER": "任一侧无匹配都保留，对侧字段为空",
    "CROSS": "笛卡尔积",
}

# The join types whose *right* side and *left* side may come back all-NULL. Read by the
# profile's `nullable_by_join` rule, which needs the side rather than the sentence.
NULLABLE_RIGHT_JOIN_TYPES = frozenset({"LEFT_OUTER", "FULL_OUTER"})
NULLABLE_LEFT_JOIN_TYPES = frozenset({"RIGHT_OUTER", "FULL_OUTER"})


# --------------------------------------------------------------------- parsing


# Q5. One expression text is parsed by a dozen different questions of the same profile
# -- "is it an aggregate", "is it nondeterministic", "what are its CASE branches" --
# and each used to pay for its own sqlglot parse. The cache makes the text the unit of
# work instead of the question: most of what one document parses it has parsed already.
# It is keyed and bounded by text, so a corpus walk holds a fixed number of trees.
#
# Safe because nobody mutates a parsed node: every writer here (``_plain``,
# ``describe_aggregate_wrapper``) works on ``copy.deepcopy`` of it first.
_PARSE_CACHE_SIZE = 2048


@functools.lru_cache(maxsize=_PARSE_CACHE_SIZE)
def _parse_expression_cached(expression: str):
    try:
        return sqlglot.parse_one(expression, read=DIALECT)
    except Exception:  # noqa: BLE001 - sqlglot raises many parse error types; any of
        # them means "not restatable", which is a normal outcome here, not a failure.
        return None


def parse_expression(expression: str | None):
    """Parse one Spark expression, or return None when sqlglot cannot."""
    if not expression:
        return None
    return _parse_expression_cached(str(expression))


# ------------------------------------------------------------------ comment kinds

# B12. One sentence, two readers: ``semantic_profile`` writes it into
# ``output_shape.key_evidence[]`` and ``semantic_markdown`` picks it back out of that
# list to render it under the key line. The list carries unrelated notes too, so the
# suffix is the one both sides agree on rather than a second spelling of the sentence.
UPSTREAM_FAN_OUT_NOTE_SUFFIX = " 的关联放大发生在分组之前，不影响输出键唯一性"


def upstream_fan_out_note(scope: str) -> str:
    """Why a key the structure proves survives a JOIN the same document calls a risk."""
    return f"{scope}{UPSTREAM_FAN_OUT_NOTE_SUFFIX}"


def is_upstream_fan_out_note(text) -> bool:
    return str(text).endswith(UPSTREAM_FAN_OUT_NOTE_SUFFIX)


# WI-2.8 D9. Two different things arrive as one `--` comment: a note the author wrote
# for the next reader, and a line of SQL the author switched off. Only the first is a
# statement about what a column means; the second is a record of what the code used to
# do, and prefixing a field's sentence with 「注释：cast(null as string) as x」 invited a
# reader to take an abandoned expression for the current definition.
COMMENT_KIND_NOTE = "note"
COMMENT_KIND_COMMENTED_OUT_SQL = "commented_out_sql"

COMMENT_KINDS = (COMMENT_KIND_NOTE, COMMENT_KIND_COMMENTED_OUT_SQL)

# The verdict needs BOTH halves, because either alone is wrong often enough to matter.
# `金额(元)` parses as a function call and is prose; `cast 过的字段` carries a SQL word
# and is prose. Only a body that parses into a SQL SHAPE *and* spells at least one ASCII
# SQL word is called commented-out code -- everything else stays a note, which is the
# conservative side: a misread note loses a field's explanation, a misread fragment only
# leaves one line of noise where it already was.
_SQL_WORDS = frozenset(
    {
        "and",
        "as",
        "avg",
        "case",
        "cast",
        "coalesce",
        "concat",
        "count",
        "distinct",
        "else",
        "end",
        "from",
        "group",
        "if",
        "ifnull",
        "insert",
        "join",
        "lateral",
        "max",
        "min",
        "null",
        "nvl",
        "on",
        "order",
        "over",
        "overwrite",
        "partition",
        "select",
        "substr",
        "substring",
        "sum",
        "then",
        "union",
        "when",
        "where",
    }
)

_ASCII_WORD_RE = re.compile(r"[a-z_][a-z0-9_]*")


_NON_ASCII_RE = re.compile(r"[^\x00-\x7f]")
_LEADING_JOINER_RE = re.compile(r"^(?:,|(?:and|or)\b)\s*", re.IGNORECASE)
_TRAILING_JOINER_RE = re.compile(r"\s*(?:,|\b(?:and|or))$", re.IGNORECASE)
_DATE_STAMP_RE = re.compile(r"\s+\d{6,8}$")

#: A condition is code only when it names a column: ``1 = 1`` alone proves nothing.
_PREDICATE_SHAPES = (
    exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE,
    exp.In, exp.Is, exp.Like, exp.And, exp.Or, exp.Not,
)


def comment_kind(text: str | None) -> str:
    """``note`` unless the comment body IS SQL somebody commented out (WI-2.8 D9).

    C-P2: a switched-off line is rarely a whole expression. It is one line of a list --
    ``,b.x as y -- old note``, ``and s <> 'D' 20260101 删掉``, ``dt = 'x' and`` -- and the
    parser is asked about its code head (:func:`_code_head`), not the whole body.
    """
    body = str(text or "").strip().rstrip(";").strip()
    head = _code_head(body)
    if head is None:
        return COMMENT_KIND_NOTE
    code, joined = head
    node = parse_expression(code)
    if node is None or not _is_sql_shaped(node, joined):
        return COMMENT_KIND_NOTE
    return COMMENT_KIND_COMMENTED_OUT_SQL


def _code_head(body: str) -> tuple[str, bool] | None:
    """``(code, joined)``: the SQL a comment body starts with, or None for prose.

    The head ends at an inner ``--`` (the switched-off line's own note) and at the first
    non-ASCII character (a sentence written after the code). A leading comma or AND / OR
    and a trailing one are list syntax, not part of the expression, and are taken off;
    ``joined`` says a leading one was there. So is a date stamp before the sentence.

    A body cut short by a sentence counts as code only when list syntax says it is a line
    of a list: ``status = 1 表示有效`` quotes a predicate in prose, while
    ``and status = 1 删掉`` is a WHERE line with a remark after it.
    """
    head = body.split("--", 1)[0]
    prose = _NON_ASCII_RE.search(head)
    if prose:
        head = head[: prose.start()]
    head = head.strip().rstrip(";").strip()
    if not _SQL_WORDS & set(_ASCII_WORD_RE.findall(head.lower())):
        return None
    joined = bool(_LEADING_JOINER_RE.match(head))
    trailing = bool(_TRAILING_JOINER_RE.search(head))
    if prose and not (joined or trailing):
        return None
    head = _TRAILING_JOINER_RE.sub("", _LEADING_JOINER_RE.sub("", head, count=1)).strip()
    head = _DATE_STAMP_RE.sub("", head) if prose else head
    return (head, joined) if head else None


def _is_sql_shaped(node: exp.Expression, joined: bool = False) -> bool:
    """A query, a computed projection, a condition on a column, or a call.

    A bare name with a word beside it is prose (``x as y``) unless a leading comma makes
    it a projection line; a call whose name is not ASCII is prose holding parentheses.
    """
    if isinstance(node, (exp.Select, exp.Union, exp.Insert, exp.Subquery, exp.Case)):
        return True
    if isinstance(node, exp.Alias):
        return joined or not isinstance(node.this, (exp.Column, exp.Identifier, exp.Literal))
    if isinstance(node, _PREDICATE_SHAPES):
        return node.find(exp.Column) is not None
    if isinstance(node, exp.Anonymous) and _NON_ASCII_RE.search(str(node.this)):
        return False
    return isinstance(node, exp.Func)


def is_note(text: str | None) -> bool:
    """The filter every field-level comment collector applies before publishing."""
    return comment_kind(text) == COMMENT_KIND_NOTE


def _plain(node: exp.Expression) -> exp.Expression:
    """A copy with identifier quoting and column qualifiers dropped.

    The sentence is a gloss, not an identifier: ``base.customer_name`` reads as
    ``customer_name`` here, while the qualified fact stays in the profile's
    ``sources[]`` / ``fields[]`` and the verbatim SQL stays in ``expression``.

    SQL comments are dropped for the same reason: ``/* 2026 rewrite */`` is a note to
    the next engineer, not part of what the expression computes, and sqlglot would
    otherwise re-emit it into the middle of the sentence. The comment survives in the
    profile's ``sql_comments`` key; the profile's ``expression`` is the SQL as written
    minus its comments, and the contract keeps the verbatim text.

    W3: a name read under two or more qualifiers in one expression keeps its table
    qualifier -- ``a.h <> b.h`` stripped would read as ``h <> h``, a self-comparison
    the SQL never wrote.
    """
    clone = copy.deepcopy(node)
    for item in clone.walk():
        item.comments = None
    qualifiers: dict[str, set[str]] = {}
    for column in clone.find_all(exp.Column):
        qualifiers.setdefault(column.name.lower(), set()).add(column.table.lower())
    ambiguous = {name for name, found in qualifiers.items() if len(found) > 1}
    for column in clone.find_all(exp.Column):
        keep = ("table",) if column.name.lower() in ambiguous else ()
        for part in ("table", "db", "catalog"):
            if part not in keep and column.args.get(part) is not None:
                column.set(part, None)
    for identifier in clone.find_all(exp.Identifier):
        identifier.set("quoted", False)
    return clone


class _NodeKey:
    """A cache key that is one *node object*, not one expression value.

    ``exp.Expression`` hashes by content, which would mean walking the tree on every
    lookup -- as costly as the deepcopy the cache exists to avoid. Identity is enough
    because the key holds the node alive, so its ``id`` cannot be reused while cached.
    """

    __slots__ = ("node",)

    def __init__(self, node: exp.Expression) -> None:
        self.node = node

    def __hash__(self) -> int:
        return id(self.node)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _NodeKey) and other.node is self.node


@functools.lru_cache(maxsize=_PARSE_CACHE_SIZE)
def _plain_sql(key: _NodeKey) -> str:
    return _plain(key.node).sql(dialect=DIALECT)


def expression_text(node: exp.Expression | None) -> str:
    """Render a parsed node back to SQL without quoting or column qualifiers."""
    if node is None:
        return ""
    # Q5. The deepcopy inside `_plain` was the second-largest cost after parsing, and
    # most of it was spent re-rendering the *same* node: the parse cache above hands the
    # same tree to every question asked about one expression.
    return _plain_sql(_NodeKey(node))


# sqlglot canonicalizes several surface functions onto one node type; map the canonical
# name back to the surface family the glossary is written in.
_CANONICAL_FUNCTION_ALIASES = {
    "TS_OR_DS_ADD": "DATE_ADD",
    "TS_OR_DS_TO_DATE": "TO_DATE",
    "TIME_TO_STR": "DATE_FORMAT",
    "TIMESTAMP_TRUNC": "DATE_TRUNC",
    "REGEXP_LIKE": "RLIKE",
    "JSON_EXTRACT_SCALAR": "GET_JSON_OBJECT",
    "REGEXP_SPLIT": "SPLIT",
    "STR_TO_UNIX": "UNIX_TIMESTAMP",
    "UNIX_TO_STR": "FROM_UNIXTIME",
}


def function_name(node: exp.Expression | None) -> str | None:
    """The upper-case surface name of a function-like node, or None."""
    if node is None:
        return None
    if isinstance(node, exp.Cast):
        return "CAST"
    if isinstance(node, exp.If):
        return "IF"
    if isinstance(node, exp.Anonymous):
        return str(node.this).upper()
    # LIKE / ILIKE parse to a binary predicate rather than to a function node, so the
    # glossary would never see them without being told their surface name here.
    if isinstance(node, (exp.Like, exp.ILike)):
        return "LIKE"
    if isinstance(node, exp.Func):
        name = node.sql_name().upper()
        return _CANONICAL_FUNCTION_ALIASES.get(name, name)
    return None


def has_unknown_function(expression: str | None) -> bool | None:
    """Whether the expression calls a function this renderer cannot name at all.

    WI-1g item E3. The contract's ``expression_features.has_udf`` is computed against
    ``function_catalog.py``'s scalar list, which stops at 40-odd names: ``HOUR``,
    ``RANK`` and ``LAG`` are all reported as UDFs there, and a step restated as "UDF 黑盒"
    tells the reader a builtin is opaque. sqlglot already knows the Spark builtins -- it
    parses each of them into its own ``Func`` subclass and only falls back to
    ``exp.Anonymous`` for a name it does not know -- so that parse is the whitelist.

    Returns None when sqlglot cannot parse the expression at all: "cannot tell" is not
    "no UDF", and the caller keeps the contract's own verdict in that case.
    """
    node = parse_expression(expression)
    if node is None:
        return None
    return any(True for _ in node.find_all(exp.Anonymous))


def empty_string_comparisons(expression: str | None) -> list[str]:
    """Column names an expression compares with ``''`` by ``=``, ``<>`` or ``!=``."""
    node = parse_expression(expression)
    if node is None:
        return []
    found: list[str] = []
    for comparison in node.find_all(exp.EQ, exp.NEQ):
        for column, literal in (
            (comparison.this, comparison.expression),
            (comparison.expression, comparison.this),
        ):
            if (
                isinstance(column, exp.Column)
                and isinstance(literal, exp.Literal)
                and literal.is_string
                and literal.this == ""
                and column.name not in found
            ):
                found.append(column.name)
    return found


def string_literal_comparisons(expression: str | None) -> list[tuple[str, str]]:
    """``(column name, literal)`` for a column compared with a non-empty string (G7a).

    ``=``, ``<>`` / ``!=`` on either side, and every string item of an ``IN`` list
    (``NOT IN`` included). The literal is returned unquoted; an empty string is
    ``empty_string_comparisons``'s question, not this one.
    """
    node = parse_expression(expression)
    if node is None:
        return []
    found: list[tuple[str, str]] = []

    def add(column, literal) -> None:
        if (
            isinstance(column, exp.Column)
            and isinstance(literal, exp.Literal)
            and literal.is_string
            and literal.this != ""
            and (column.name, literal.this) not in found
        ):
            found.append((column.name, literal.this))

    for comparison in node.find_all(exp.EQ, exp.NEQ, exp.In):
        if isinstance(comparison, exp.In):
            for item in comparison.expressions:
                add(comparison.this, item)
            continue
        add(comparison.this, comparison.expression)
        add(comparison.expression, comparison.this)
    return found


def quoted_literal_comparisons(expression: str | None) -> list[tuple[str, str]]:
    """``(column name, literal)`` for every comparison of a column with a non-empty string.

    W8: :func:`string_literal_comparisons` plus the order comparisons (``<`` … ``>=``),
    the reverse of :func:`numeric_literal_comparisons`. The literal is returned quoted.
    """
    node = parse_expression(expression)
    if node is None:
        return []
    found: list[tuple[str, str]] = []

    def add(column, literal) -> None:
        if (isinstance(column, exp.Column) and isinstance(literal, exp.Literal)
                and literal.is_string and literal.this != ""
                and (column.name, f"'{literal.this}'") not in found):
            found.append((column.name, f"'{literal.this}'"))

    for comparison in node.find_all(exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE, exp.In):
        if isinstance(comparison, exp.In):
            for item in comparison.expressions:
                add(comparison.this, item)
            continue
        add(comparison.this, comparison.expression)
        add(comparison.expression, comparison.this)
    return found


def numeric_literal_comparisons(expression: str | None) -> list[tuple[str, str]]:
    """``(column name, literal)`` for every comparison of a column with a number (G1a).

    ``=`` / ``<>`` / ``!=`` / ``<`` / ``<=`` / ``>`` / ``>=``, either side; a negative
    literal counts (``x > -1``). A quoted literal is a string, not a number.
    """
    node = parse_expression(expression)
    if node is None:
        return []
    found: list[tuple[str, str]] = []
    for comparison in node.find_all(exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE):
        for column, literal in (
            (comparison.this, comparison.expression),
            (comparison.expression, comparison.this),
        ):
            number = _numeric_literal(literal)
            if isinstance(column, exp.Column) and number is not None:
                if (column.name, number) not in found:
                    found.append((column.name, number))
    return found


def _numeric_literal(node) -> str | None:
    """The text of an unquoted number literal (sign included), else None."""
    if isinstance(node, exp.Neg):
        inner = _numeric_literal(node.this)
        return f"-{inner}" if inner is not None else None
    if isinstance(node, exp.Literal) and not node.is_string:
        return str(node.this)
    return None


def udf_calls(expression: str | None) -> set[str]:
    """Lower-case names of the functions an expression calls that no catalogue knows.

    sqlglot parses every builtin it knows into its own node and leaves the rest as
    ``exp.Anonymous``; a name it does not know may still be a Spark builtin the function
    catalogue lists (``hash``), so both have to disown it. The same catalogue decides the
    contract's ``has_udf``.
    """
    node = parse_expression(expression)
    if node is None:
        return set()
    known = function_catalog.KNOWN_FUNCTION_NAMES
    return {
        str(call.name).lower()
        for call in node.find_all(exp.Anonymous)
        if str(call.name).lower() not in known
    }


def aggregate_functions(expression: str | None) -> set[str]:
    """Upper-case names of the aggregate functions appearing in an expression."""
    node = parse_expression(expression)
    if node is None:
        return set()
    found = set()
    for candidate in [node, *node.find_all(exp.AggFunc)]:
        if isinstance(candidate, exp.AggFunc):
            name = function_name(candidate)
            if name:
                found.add(name)
    return found


# --------------------------------------------------------------------- CASE


def split_case_branches(
    expression: str | None,
) -> tuple[list[dict], str | None] | None:
    """Split a CASE (or IF) expression into ``([{when, then}], else)``.

    Returns None when the expression does not parse or is not a conditional -- the
    caller then keeps the raw expression instead of inventing branches.
    """
    node = parse_expression(expression)
    if isinstance(node, exp.Case):
        branches = [
            {
                "when": expression_text(condition.this),
                "then": expression_text(condition.args.get("true")),
            }
            for condition in node.args.get("ifs") or []
        ]
        default = node.args.get("default")
        return branches, expression_text(default) if default is not None else None
    if isinstance(node, exp.If):
        branches = [
            {
                "when": expression_text(node.this),
                "then": expression_text(node.args.get("true")),
            }
        ]
        default = node.args.get("false")
        return branches, expression_text(default) if default is not None else None
    return None


def equals_one_predicate(expression: str | None, column: str) -> bool:
    """True when the predicate tests ``<column> = 1`` (either side of the equality).

    The window-intent rule (R6) turns on exactly this test, so it is answered by parsing
    rather than by matching text: ``WHERE `r`.`rn` = 1`` and ``1 = rn`` are the same
    fact, and ``rn = 10`` is not. A leading WHERE/HAVING keyword is stripped because
    ``filter_after_window`` entries quote the clause, not the bare predicate.

    Only a top-level AND conjunct counts (audit WP2b): ``rn = 1 OR vip``, ``NOT (rn =
    1)`` and ``CASE WHEN rn = 1 ...`` all keep more than one row per partition.
    """
    if not expression or not column:
        return False
    text = str(expression).strip()
    for keyword in ("WHERE ", "HAVING "):
        if text.upper().startswith(keyword):
            text = text[len(keyword):]
            break
    node = parse_expression(text)
    if node is None:
        return False
    for candidate in _and_conjuncts(node):
        candidate = _unwrap(candidate)
        if not isinstance(candidate, exp.EQ):
            continue
        sides = (candidate.this, candidate.expression)
        for named, literal in (sides, sides[::-1]):
            if (
                isinstance(named, exp.Column)
                and named.name == column
                and isinstance(literal, exp.Literal)
                and not literal.args.get("is_string")
                and str(literal.this) == "1"
            ):
                return True
    return False


def equality_side_is_bare(expression: str | None, column, qualifier=None) -> bool:
    """True when one operand of the equality ``expression`` is just the column named.

    Audit WP2g: the reading a ``join_key_pairs`` side without a ``bare`` field gets (a
    contract written before the field existed). Anything that does not parse as one
    equality counts as not bare: a key that cannot be read proves nothing unique.
    """
    node = parse_expression(expression)
    if not isinstance(node, exp.EQ) or not column:
        return False
    name, table = str(column).lower(), str(qualifier or "").lower()
    for operand in (node.this, node.expression):
        while isinstance(operand, exp.Paren):
            operand = operand.this
        if (
            isinstance(operand, exp.Column)
            and operand.name.lower() == name
            and (not operand.table or not table or operand.table.lower() == table)
        ):
            return True
    return False


VALUE_KIND_LITERAL = "literal"
VALUE_KIND_PARAMETER = "parameter"
VALUE_KIND_EXPRESSION = "expression"


def equality_conjunct(expression: str | None) -> tuple[str, str, str] | None:
    """``(column name, rendered right side, value kind)`` for ``<col> = <value>``, else None.

    WI-1f's governance findings turn on the *kind* of the right side: a date pinned to
    ``'20260814'`` is a literal, ``${bizdate}`` is a parameter (sqlglot parses it as
    one, so the distinction is read from the tree, not by looking for a dollar sign),
    and anything else -- ``date_sub(current_date(), 1)``, another column -- is an
    expression. Only the literal is ever reported.
    """
    node = parse_expression(expression)
    if not isinstance(node, exp.EQ) or not isinstance(node.this, exp.Column):
        return None
    right = node.expression
    if isinstance(right, exp.Literal):
        kind = VALUE_KIND_LITERAL
    elif isinstance(right, exp.Parameter):
        kind = VALUE_KIND_PARAMETER
    else:
        kind = VALUE_KIND_EXPRESSION
    return node.this.name, expression_text(right), kind


def pinned_by_conjuncts(expression: str | None, qualifiers: Iterable[str]) -> dict[str, str]:
    """``{column: value}`` a condition pins on the relation ``qualifiers`` name (M3).

    Only a top-level AND conjunct ``<qualifier>.<column> = <literal or ${…}>`` (either
    side) pins: a range, an OR, a comparison with another column or a column of
    another relation decides no single value. Column names are lower-cased; the value
    is rendered as written (``'20260101'``).
    """
    node = _unwrap(parse_expression(expression))
    if node is None:
        return {}
    names = {str(item).lower() for item in qualifiers if item}
    found: dict[str, str] = {}
    for conjunct in _and_conjuncts(node):
        if not isinstance(conjunct, exp.EQ):
            continue
        for column, value in ((conjunct.this, conjunct.expression), (conjunct.expression, conjunct.this)):
            if (
                isinstance(column, exp.Column)
                and column.table.lower() in names
                and isinstance(value, (exp.Literal, exp.Parameter))
            ):
                found.setdefault(column.name.lower(), expression_text(value))
    return found


def _and_conjuncts(node: exp.Expression) -> list[exp.Expression]:
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.And):
        return [*_and_conjuncts(node.this), *_and_conjuncts(node.expression)]
    return [node]


# ``value <op> column`` read as ``column <flipped op> value``.
_BOUND_OPERATORS = {exp.LT: "<", exp.LTE: "<=", exp.GT: ">", exp.GTE: ">="}
_FLIPPED = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}


def bound_conjunct(expression: str | None) -> tuple[str, str, str, str] | None:
    """``(column name, operator, rendered value, value kind)`` for a one-sided bound (G6).

    ``beg <= '20250101'`` and ``'20250101' >= beg`` both read as ``('beg', '<=',
    "'20250101'", 'literal')``: the column is put on the left and the operator turned
    with it. The value must be a literal or a parameter; a bound by another column or
    an expression is None, and so is anything that is not ``<`` / ``<=`` / ``>`` / ``>=``.
    """
    node = _unwrap(parse_expression(expression))
    operator = next(
        (text for kind, text in _BOUND_OPERATORS.items() if type(node) is kind), None
    )
    if operator is None:
        return None
    left, right = node.this, node.expression
    if isinstance(right, exp.Column) and not isinstance(left, exp.Column):
        left, right, operator = right, left, _FLIPPED[operator]
    if not isinstance(left, exp.Column) or not isinstance(right, (exp.Literal, exp.Parameter)):
        return None
    return left.name, operator, expression_text(right), _value_kind(right)


def lead_call(expression: str | None) -> tuple[str, str | None] | None:
    """``(rendered argument, rendered default or None)`` for ``LEAD(x[, 1[, default]]) OVER …``.

    The offset must be absent or the literal ``1``: only the very next row's start makes
    back-to-back intervals (G6). Anything else -- LAG, another offset, a non-window call
    -- is None.
    """
    node = _unwrap(parse_expression(expression))
    if not isinstance(node, exp.Window):
        return None
    call = node.this
    if type(call).__name__ != "Lead" or call.this is None:
        return None
    offset = call.args.get("offset")
    if offset is not None and not (
        isinstance(offset, exp.Literal) and not offset.is_string and str(offset.this) == "1"
    ):
        return None
    default = call.args.get("default")
    return expression_text(call.this), expression_text(default) if default is not None else None


def coalesced_column(expression: str | None) -> tuple[str, str] | None:
    """``(rendered first argument, rendered literal)`` for a whole ``COALESCE(x, <literal>)``."""
    node = _unwrap(parse_expression(expression))
    if not isinstance(node, exp.Coalesce):
        return None
    rest = list(node.expressions or [])
    if node.this is None or len(rest) != 1 or not isinstance(rest[0], exp.Literal):
        return None
    return expression_text(node.this), expression_text(rest[0])


# ------------------------------------------------- metric definition slots (WI-2.1)

# A conjunct that bounds a value rather than pinning it. It is its own kind because a
# metric's time range is usually written this way (`dt >= a AND dt < b`) and calling it
# an "expression" would lose the one thing the reader is asking about.
VALUE_KIND_RANGE = "range"

# WI-2.9 item A. A date filter pinned to a day written out in full. One task instance
# covers one day, so this is what a scheduled statement is *supposed* to look like --
# calling it 字面量 beside 变量 read as an accusation, which is the complaint this kind
# answers. It is still a literal in every other respect; only the wording changes.
VALUE_KIND_INSTANCE_DATE = "instance_date"

# `'20260814'` / `'2026-08-14'` / `'2026/08/14'`: how a date is written when it is
# written as a constant. Nothing longer is matched, so `'2026-08-14 10:00:00'` still
# counts (prefix) while an ordinary code does not.
_DATE_LITERAL = re.compile(r"^(?:\d{8}|\d{4}[-/]\d{2}[-/]\d{2})")

# The substitution a scheduler fills in. sqlglot parses a bare `${x}` as a Parameter;
# written inside quotes it is a string literal, and the substitution is the same fact,
# so both are reported as `parameter` rather than as a hardcoded value.
_PARAMETER_MARKER = "${"


def looks_like_date_literal(value: str | None) -> bool:
    """True when a constant is *written* like a date -- a shape, never a type claim."""
    text = str(value or "").strip().strip("'\"")
    return bool(_DATE_LITERAL.match(text))


def _value_kind(node: exp.Expression | None) -> str:
    if isinstance(node, exp.Parameter):
        return VALUE_KIND_PARAMETER
    if isinstance(node, exp.Literal):
        if _PARAMETER_MARKER in str(node.this):
            return VALUE_KIND_PARAMETER
        return VALUE_KIND_LITERAL
    return VALUE_KIND_EXPRESSION


def predicate_value_kind(expression: str | None) -> str | None:
    """What one filter conjunct pins its column to: literal / parameter / expression / range.

    The same four-way reading ``equality_conjunct`` performs for the governance
    findings, widened to the comparisons a date window is written with. None means the
    conjunct did not parse, which is "cannot tell", not "expression".
    """
    node = parse_expression(expression)
    if node is None:
        return None
    if isinstance(node, (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between, exp.In)):
        return VALUE_KIND_RANGE
    if isinstance(node, (exp.EQ, exp.NEQ)):
        return _value_kind(node.expression)
    return VALUE_KIND_EXPRESSION


def predicate_columns(expression: str | None) -> list[str]:
    """The column names one predicate reads, in order, deduped and unqualified."""
    node = parse_expression(expression)
    if node is None:
        return []
    names: list[str] = []
    for column in node.find_all(exp.Column):
        name = column.name
        if name and name not in names:
            names.append(str(name))
    return names


def predicate_pins_a_date(expression: str | None) -> bool:
    """True when some constant in the predicate is written as a date or a variable.

    The third of the three date tests (after the declared type and the contract's own
    partition verdict), and the only one that works when no metadata was supplied.
    """
    node = parse_expression(expression)
    if node is None:
        return False
    if any(True for _ in node.find_all(exp.Parameter)):
        return True
    return any(
        looks_like_date_literal(str(item.this)) or _PARAMETER_MARKER in str(item.this)
        for item in node.find_all(exp.Literal)
    )


# WI-2.1d item 4. What the wrapper restatement puts where the aggregate stood: the call
# it wraps is already named in the card's own `aggregation` slot, so repeating it inside
# the sentence would state the same fact twice.
AGGREGATE_ELLIPSIS = "…"


def outer_aggregate_call(expression: str | None):
    """The outermost aggregate call an expression carries, or None when it carries none.

    WI-2.1d item 4. ``DATE_FORMAT(MAX(t), 'yyyy-MM-dd')`` is a ``MAX`` in a scalar coat:
    the rows it answers over are the group's, whatever the outer call does to the value
    afterwards, so reading only the *top* node left such a field with no aggregation at
    all. The walk is breadth-first so the call nearest the surface wins -- ``SUM`` of a
    ``MAX`` is summed, and the outer one is the metric's own.

    A call under a ``Window`` is never returned: a window keeps every row it reads, so it
    sets no grain, and treating ``SUM(x) OVER (...)`` as an aggregate would claim one.
    """
    node = parse_expression(expression)
    if node is None:
        return None
    return next(
        (
            item
            for item in node.bfs()
            if isinstance(item, exp.AggFunc) and item.find_ancestor(exp.Window) is None
        ),
        None,
    )


def describe_aggregate_wrapper(expression: str | None) -> str | None:
    """``"外层 F(…)"`` when a scalar call wraps the aggregate, else None (WI-2.1d item 4).

    The wrapper is a step of the metric's definition that happens inside one expression
    rather than in a later chain step, so ``post_aggregation`` would otherwise never
    mention that the number a reader sees has been reformatted or rescaled.
    """
    node = parse_expression(expression)
    if node is None:
        return None
    clone = _plain(_unwrap(node))
    call = next(
        (
            item
            for item in clone.bfs()
            if isinstance(item, exp.AggFunc) and item.find_ancestor(exp.Window) is None
        ),
        None,
    )
    if call is None or call is clone:
        return None
    call.replace(exp.var(AGGREGATE_ELLIPSIS))
    return f"外层 {clone.sql(dialect=DIALECT)}"


def aggregate_call_parts(expression: str | None) -> tuple[str | None, str | None]:
    """``(function, argument)`` of the aggregate call an expression carries, else ``(None, None)``.

    A call whose argument is a one-branch CASE answers with the *summed* value rather
    than with the whole conditional: the condition is the metric's inclusion rule and is
    published there, so repeating it inside the argument would state it twice in two
    different words.
    """
    call = outer_aggregate_call(expression)
    if call is None:
        return None, None
    name, _, argument = _aggregate_parts(call)
    if argument is None or isinstance(argument, exp.Star):
        return name, "*"
    split = split_case_branches(argument.sql(dialect=DIALECT))
    if split is not None and len(split[0]) == 1:
        return name, split[0][0]["then"]
    return name, expression_text(argument)


def aggregate_case_conditions(expression: str | None) -> list[str]:
    """The WHEN conditions of a CASE used as an aggregate call's argument."""
    call = outer_aggregate_call(expression)
    if call is None:
        return []
    _, _, argument = _aggregate_parts(call)
    if argument is None or isinstance(argument, exp.Star):
        return []
    split = split_case_branches(argument.sql(dialect=DIALECT))
    return [str(branch["when"]) for branch in (split[0] if split else []) if branch["when"]]


def coalesce_default(expression: str | None) -> str | None:
    """The fallback argument of a COALESCE / NVL / IFNULL call, wherever it sits.

    Depth is not restricted here: a COALESCE anywhere inside an expression still puts a
    value where a null would have been, and the caller decides whose expression it is
    reading.
    """
    node = parse_expression(expression)
    if node is None:
        return None
    for candidate in [node, *node.find_all(exp.Coalesce)]:
        if isinstance(candidate, exp.Coalesce):
            arguments = [candidate.this, *(candidate.expressions or [])]
            if len(arguments) > 1 and arguments[-1] is not None:
                return expression_text(arguments[-1])
    return None


def top_level_coalesce_default(expression: str | None) -> str | None:
    """The same fallback, but only when the COALESCE *is* the whole expression.

    WI-2.1d item 2. A chain step whose value is a COALESCE fills the null of the column
    that step produces. One buried inside a predicate or a branch (``CASE WHEN
    COALESCE(a, 0) <= 1 THEN ...``) fills something the step reads on the way, which is
    a different column's story and belongs to whichever field that column feeds.
    """
    node = _unwrap(parse_expression(expression))
    if not isinstance(node, exp.Coalesce):
        return None
    arguments = [node.this, *(node.expressions or [])]
    return expression_text(arguments[-1]) if len(arguments) > 1 else None


def constant_case_default(expression: str | None) -> str | None:
    """The ELSE of a *top-level* CASE / IF, when that ELSE is a scalar constant.

    WI-2.1d item 2. Two restrictions, and each answers a way the loose search was wrong.
    Top level, because a CASE nested inside another call is that call's *argument*: the
    grouping key's fallback branch is not the metric's null fill, however deep in the
    same expression it sits. And a constant ELSE, because an ELSE that is a column or an
    expression does not fill anything in -- it carries some other value through, which
    is still null when that value is.
    """
    node = _unwrap(parse_expression(expression))
    if isinstance(node, exp.Case):
        default = node.args.get("default")
    elif isinstance(node, exp.If):
        default = node.args.get("false")
    else:
        return None
    return expression_text(default) if _is_scalar_constant(default) else None


def _is_scalar_constant(node: exp.Expression | None) -> bool:
    """A literal, a NULL or a boolean -- through parentheses and a leading sign."""
    while isinstance(node, (exp.Paren, exp.Neg)):
        node = node.this
    return isinstance(node, (exp.Literal, exp.Null, exp.Boolean))


def null_fill_default(expression: str | None) -> tuple[str | None, str | None]:
    """``(default value, "COALESCE" | "CASE_ELSE")`` when one step provably fills a null.

    Only the two shapes the contract can prove: a COALESCE / NVL family call, whose last
    argument is the fallback, and a CASE with an ELSE. Anything else answers
    ``(None, None)`` rather than guessing what a value becomes when it is missing.
    """
    coalesce = coalesce_default(expression)
    if coalesce is not None:
        return coalesce, "COALESCE"
    node = parse_expression(expression)
    if node is None:
        return None, None
    for candidate in [node, *node.find_all(exp.Case)]:
        if isinstance(candidate, exp.Case) and candidate.args.get("default") is not None:
            return expression_text(candidate.args["default"]), "CASE_ELSE"
    return None, None


# The four unit words this view will ever publish, and the markers that earn them. A
# comment is matched literally -- no synonyms, no translation -- so a hint is always a
# quotation of something a person wrote, or the plain reading of a function.
UNIT_HINT_AMOUNT = "金额"
UNIT_HINT_COUNT = "笔数"
UNIT_HINT_DAYS = "天数"
UNIT_HINT_TIME = "时间"

# WI-2.1c item 1. A date difference has a unit the call itself states, and it is not the
# same word as "天数": `DATEDIFF` answers in days, `MONTHS_BETWEEN` in months and a
# difference of two `UNIX_TIMESTAMP` readings in seconds. They are separate constants
# rather than a reuse of `UNIT_HINT_DAYS`, because the hint here is the unit of a
# *measured interval*, which a reader converts, not a label copied from a comment.
UNIT_HINT_DAY = "天"
UNIT_HINT_MONTH = "月"
UNIT_HINT_SECOND = "秒"

UNIT_HINTS = (
    UNIT_HINT_AMOUNT,
    UNIT_HINT_COUNT,
    UNIT_HINT_DAYS,
    UNIT_HINT_TIME,
    UNIT_HINT_DAY,
    UNIT_HINT_MONTH,
    UNIT_HINT_SECOND,
)

_COMMENT_UNIT_MARKERS = (
    ("金额", UNIT_HINT_AMOUNT),
    ("元", UNIT_HINT_AMOUNT),
    ("笔数", UNIT_HINT_COUNT),
    ("次数", UNIT_HINT_COUNT),
    ("天", UNIT_HINT_DAYS),
    ("时间", UNIT_HINT_TIME),
)

_FUNCTION_UNIT_HINTS = {"COUNT": UNIT_HINT_COUNT}

# The two date-difference calls that name their own unit, and the aggregate wrappers a
# difference keeps its unit through: MAX / MIN / AVG / SUM of an interval is still an
# interval in the same unit, so the recursion stops being fooled by the wrapper.
_DIFFERENCE_UNIT_FUNCTIONS = {
    "DATEDIFF": UNIT_HINT_DAY,
    "MONTHS_BETWEEN": UNIT_HINT_MONTH,
}

_UNIT_TRANSPARENT_AGGREGATES = frozenset({"MAX", "MIN", "AVG", "SUM"})

_EPOCH_SECONDS_FUNCTION = "UNIX_TIMESTAMP"


def date_difference_unit(expression: str | None) -> str | None:
    """The unit of a date-difference expression, or None when it is not one.

    Only three shapes earn a word, and each states its own unit: ``DATEDIFF`` (days),
    ``MONTHS_BETWEEN`` (months) and ``UNIX_TIMESTAMP(a) - UNIX_TIMESTAMP(b)`` (seconds).
    The walk descends only through the aggregate wrappers above and through parentheses,
    so ``DATE_ADD(x, DATEDIFF(a, b))`` -- a date, not an interval -- earns nothing.
    """
    return _difference_unit(parse_expression(expression))


def _difference_unit(node: exp.Expression | None) -> str | None:
    node = _unwrap(node)
    if node is None:
        return None
    name = function_name(node)
    if name in _DIFFERENCE_UNIT_FUNCTIONS:
        return _DIFFERENCE_UNIT_FUNCTIONS[name]
    if isinstance(node, exp.AggFunc) and name in _UNIT_TRANSPARENT_AGGREGATES:
        return _difference_unit(node.this)
    if isinstance(node, exp.Sub) and all(
        function_name(_unwrap(side)) == _EPOCH_SECONDS_FUNCTION
        for side in (node.this, node.expression)
    ):
        return UNIT_HINT_SECOND
    return None

# MIN/MAX read as a time only when their argument is declared temporal, exactly as the
# aggregate gloss already decides it.
_SELECTIVE_TIME_FUNCTIONS = frozenset({"MAX", "MIN"})


def unit_hint(
    comments: Sequence[str | None],
    function: str | None,
    *,
    temporal_argument: bool = False,
    temporal_type: bool = False,
    expressions: Sequence[str | None] = (),
) -> tuple[str | None, str | None]:
    """``(hint, source)`` for a metric's unit, or ``(None, None)``.

    Sources in priority order: a comment a person wrote, the function's own reading, the
    declared type. Nothing else earns a hint -- a ``decimal`` column is not money and a
    ``bigint`` is not a count. ``expressions`` are the forms the value was written in
    (the projection and the aggregate's argument); a date difference among them states
    its unit as plainly as a function name does, so it is read at the function tier.
    """
    for comment in comments:
        for marker, hint in _COMMENT_UNIT_MARKERS:
            if comment and marker in str(comment):
                return hint, "comment"
    for expression in expressions:
        difference = date_difference_unit(expression)
        if difference:
            return difference, "function"
    name = str(function or "").upper()
    if name in _FUNCTION_UNIT_HINTS:
        return _FUNCTION_UNIT_HINTS[name], "function"
    if name in _SELECTIVE_TIME_FUNCTIONS and temporal_argument:
        return UNIT_HINT_TIME, "function"
    if temporal_type:
        return UNIT_HINT_TIME, "type"
    return None, None


# WI-2.1c item 2. The calls whose value is decided by *when the job runs* or by chance
# rather than by the data. sqlglot canonicalises the surface spellings onto these names
# -- a bare `UNIX_TIMESTAMP()` is rewritten to `UNIX_TIMESTAMP(CURRENT_TIMESTAMP())`, so
# the no-argument form is recognised by the `CURRENT_TIMESTAMP` it now carries while
# `UNIX_TIMESTAMP(col)` stays deterministic and is not listed.
NONDETERMINISTIC_FUNCTIONS = frozenset(
    {"CURRENT_TIMESTAMP", "CURRENT_DATE", "NOW", "RAND", "UUID"}
)


def nondeterministic_functions(expression: str | None) -> list[str]:
    """The run-time / random calls an expression makes, upper-cased and deduped.

    An expression sqlglot cannot parse answers with an empty list: "cannot tell" is not
    "contains one", and this feeds a finding that names fields by id.
    """
    node = parse_expression(expression)
    if node is None:
        return []
    found: list[str] = []
    for candidate in [node, *node.find_all(exp.Expression)]:
        name = function_name(candidate)
        if name in NONDETERMINISTIC_FUNCTIONS and name not in found:
            found.append(str(name))
    return found


# `yyyyMMdd` and `yyyy-MM-dd`, the only two spellings a day gap is computed from. A
# literal written any other way is reported as "不一致" without a number rather than
# being guessed at.
_GAP_DATE_FORMATS = ("%Y%m%d", "%Y-%m-%d")


def predicate_literal_days_between(left: str | None, right: str | None) -> int | None:
    """Whole days between the date literals two equality conjuncts pin, or None.

    None means the pair cannot be measured -- one side is not an equality against a
    literal, or a literal is not written as a plain day -- never that they agree.
    """
    offset = predicate_literal_day_offset(left, right)
    return None if offset is None else abs(offset)


def predicate_literal_day_offset(left: str | None, right: str | None) -> int | None:
    """Signed whole days from ``left``'s day to ``right``'s day, or None when unmeasured.

    Negative means the right-hand conjunct reads the *earlier* day, which is the shape a
    reader is actually asking about when two sides of one metric disagree: the reminder
    side takes the day before, and saying which way round it goes is a fact, not a
    complaint.
    """
    days = []
    for expression in (left, right):
        parsed = equality_conjunct(expression)
        value = _gap_date(parsed[1]) if parsed else None
        if value is None:
            return None
        days.append(value)
    return (days[1] - days[0]).days


def _gap_date(value: str | None) -> datetime.date | None:
    text = str(value or "").strip().strip("'\"")
    for pattern in _GAP_DATE_FORMATS:
        try:
            return datetime.datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


# How a join type reads in the 空值 line: the contract spells the type out, a reader
# writes it the way the SQL did. A type outside the map is printed as the contract has it.
JOIN_TYPE_LABELS = {"LEFT_OUTER": "LEFT", "RIGHT_OUTER": "RIGHT", "FULL_OUTER": "FULL"}

JOIN_SIDE_LABELS = {"right": "右侧", "left": "左侧"}


def describe_metric_subject(
    tables: Sequence[str], scope_id: str | None, argument_tables: Sequence[str] = ()
) -> str:
    """``<表>、<表> 的记录``; without a provable table, the scope that produced the rows.

    ``argument_tables`` is named separately because it answers a different question: the
    rows counted are still the driving ones, and only the value read off them came from
    somewhere else. Merging the two lists would claim a grain the statement never wrote.
    """
    named = [str(table) for table in tables if table]
    arguments = [str(table) for table in argument_tables if table]
    if not named:
        return f"{scope_id} 的输出行" if scope_id else "契约未给出统计对象"
    subject = f"{'、'.join(named)} 的记录"
    return f"{subject}，指标值取自 {'、'.join(arguments)}" if arguments else subject


def describe_nullable_argument(detail: Mapping | None) -> str | None:
    """``参数来自 LEFT JOIN 右侧（<scope>），关联不上时为空``, or None without a join."""
    if not detail:
        return None
    join_type = str(detail.get("join_type") or "")
    side = JOIN_SIDE_LABELS.get(str(detail.get("side")), "可空侧")
    label = JOIN_TYPE_LABELS.get(join_type, join_type or "OUTER")
    return f"参数来自 {label} JOIN {side}（{detail.get('scope_id')}），关联不上时为空"


def describe_metric_aggregation(
    function: str | None, argument: str | None, group_keys: Sequence[str]
) -> str:
    """``按 <keys> 汇总 <F(arg)>``; without keys the aggregation is over the whole set."""
    call = f"{function}({argument})" if function else "契约未给出聚合调用"
    keys = [str(item) for item in group_keys if item]
    head = f"按 {'、'.join(keys)} 汇总" if keys else "全表汇总"
    return f"{head} {call}"


def describe_inclusion(expression: str | None, where: str) -> str:
    """One inclusion condition, worded by where it sits rather than by what it means."""
    text = expression_text(parse_expression(expression)) or str(expression or "").strip()
    if not text:
        return "契约未给出条件原文"
    if where == "aggregate_case":
        return f"仅计 {text}"
    if where == "join_condition":
        return f"关联条件 {text}"
    return describe_filter(text)


def is_constant_label_case(expression: str | None) -> bool:
    """True when a CASE/IF returns a literal from every branch (a constant label set).

    It is the same parse the branch split already performs, asked a structural question
    instead of a wording one, so it lives beside it rather than being re-parsed by the
    profile builder.

    WI-2.1d item 3: the expression is unwrapped first, so ``CASE ... END AS band`` is
    read as the CASE it is rather than as an alias node that matches nothing, and a
    branch is constant through its sign -- ``ELSE -1`` is as fixed a label as ``ELSE 1``.
    A branch that returns a column or an expression still disqualifies the whole CASE:
    ``CASE WHEN x > 0 THEN 0 ELSE x END`` caps a number, and calling that a label set
    hides the measure it actually is.
    """
    node = _unwrap(parse_expression(expression))
    if isinstance(node, exp.Case):
        values = [condition.args.get("true") for condition in node.args.get("ifs") or []]
        values.append(node.args.get("default"))
    elif isinstance(node, exp.If):
        values = [node.args.get("true"), node.args.get("false")]
    else:
        return False
    present = [value for value in values if value is not None]
    return bool(present) and all(_is_scalar_constant(value) for value in present)


def describe_case(expression: str | None) -> str | None:
    """List the branches of a CASE as ``<条件> → <值>``, folding long ones."""
    split = split_case_branches(expression)
    if split is None:
        return None
    branches, otherwise = split
    rendered = [f"{item['when']} → {item['then']}" for item in branches]
    if len(rendered) > CASE_BRANCH_PREVIEW_LIMIT:
        preview = "；".join(rendered[:CASE_BRANCH_PREVIEW_COUNT])
        return f"{len(rendered)} 个分支，前 {CASE_BRANCH_PREVIEW_COUNT} 个：{preview}"
    if otherwise is not None:
        rendered.append(f"否则 {otherwise}")
    return "；".join(rendered)


# --------------------------------------------------------------------- functions


def _unwrap(node: exp.Expression | None) -> exp.Expression | None:
    """Drop the alias and parentheses a projection expression arrives wrapped in.

    ``(a - b) AS diff`` is the same computation as ``a - b``; the alias is the output
    column's name, which the profile already publishes, and keeping it here would make
    every aliased arithmetic expression fall outside the vocabulary.
    """
    while isinstance(node, (exp.Alias, exp.Paren)):
        node = node.this
    return node


def describe_function_expression(expression: str | None) -> str | None:
    """Restate an expression whose outermost function is in the glossary.

    An arithmetic expression has no function name to look up, so it is answered by node
    type instead -- including the ``COALESCE(a, 0) + COALESCE(b, 0)`` shape, whose
    outermost node is the operator and not the null fill.
    """
    node = _unwrap(parse_expression(expression))
    if node is None:
        return None
    if isinstance(node, _ARITHMETIC_NODES):
        return f"算术运算：{expression_text(node)}"
    name = function_name(node)
    kind = FUNCTION_GLOSSARY.get(name or "")
    if kind is None:
        return None
    renderers = {
        "null_fill": lambda node_: _describe_null_fill(node_, name or ""),
        "cast": _describe_cast,
        "concat": lambda _node: "拼接",
        "date": _describe_date,
        "text": lambda _node: f"文本规整（{name}）",
        "if": _describe_if,
        "round": lambda _node: f"取整（{name}）",
        "aggregate": _describe_aggregate_call,
        "regex": lambda _node: _REGEX_TEXT[str(name)],
        "pattern": lambda node_: f"模式匹配：{expression_text(node_)}",
        "json": lambda _node: f"JSON 解析（{name}）",
        "explode": lambda _node: f"拆分/展开（{name}）",
        "numeric": lambda _node: f"数值函数（{name}）",
    }
    return renderers[kind](node)


def _describe_null_fill(node: exp.Expression, name: str) -> str:
    """COALESCE-family fill, or the named form for the two that decide with a null."""
    if name in _NULL_DECIDING_FUNCTIONS:
        return f"空值处理（{name}）"
    arguments = _call_arguments(node)
    if not arguments:
        return "空值回填"
    return f"空值回填为 {expression_text(arguments[-1])}"


def _describe_date(node: exp.Expression) -> str:
    """The date family. ``DATEDIFF`` is named; everything else echoes its own call.

    WI-1f: ``日期运算：DATEDIFF(a, b)`` told a reader nothing they could not see, and the
    argument order of a date difference is exactly what they get wrong. sqlglot wraps
    each side in a ``TsOrDsToDate`` cast it inserted itself, so the sides are unwrapped
    back to what the SQL wrote before they are printed.
    """
    if not isinstance(node, exp.DateDiff):
        return f"日期运算：{expression_text(node)}"
    left = expression_text(_unwrap_date_cast(node.this))
    right = expression_text(_unwrap_date_cast(node.expression))
    if not left or not right:
        return f"日期运算：{expression_text(node)}"
    return f"日期差（天）：{left} − {right}"


def _unwrap_date_cast(node: exp.Expression | None) -> exp.Expression | None:
    while isinstance(node, (exp.TsOrDsToDate, exp.Paren)):
        node = node.this
    return node


def _describe_cast(node: exp.Expression) -> str:
    to = node.args.get("to")
    return f"转换为 {to.sql(dialect=DIALECT) if to is not None else '未知类型'}"


def _describe_if(node: exp.Expression) -> str:
    condition = expression_text(node.this)
    true_value = expression_text(node.args.get("true"))
    false_value = node.args.get("false")
    tail = f" 否则 {expression_text(false_value)}" if false_value is not None else ""
    return f"二值条件：{condition} 则 {true_value}{tail}"


# WI-1g item D3. A call's argument is restated once more so a nested computation stops
# being invisible: ``MAX(DATEDIFF(a, b))`` is a maximum *of a date difference*, and the
# outer gloss alone said only "最大值". Arithmetic is deliberately excluded -- "算术运算：
# a - b" repeats the call text the reader is already looking at and adds nothing.
_UNGLOSSED_ARGUMENT_NODES = (exp.Column, exp.Literal, exp.Star, exp.Null, exp.Boolean)


def nested_argument_text(argument: exp.Expression | None) -> str | None:
    """The restatement of one call argument, or None when it adds nothing.

    A bare column, a literal and an arithmetic expression are all fully visible in the
    call text itself, so they are not glossed; a glossary function inside the call is,
    because its meaning (which side of a date difference, which value fills the null) is
    exactly what the call text does not show.
    """
    if not isinstance(argument, exp.Expression):
        return None
    if isinstance(argument, _UNGLOSSED_ARGUMENT_NODES + _ARITHMETIC_NODES):
        return None
    return describe_function_expression(argument.sql(dialect=DIALECT))


def _with_nested(gloss: str, nested: str | None) -> str:
    """Merge the outer structural gloss and the argument's own restatement into one."""
    if not nested:
        return gloss
    if gloss.startswith("（") and gloss.endswith("）"):
        return f"（{gloss[1:-1]}；{nested}）"
    return f"（{nested}）"


def _call_arguments(node: exp.Expression) -> list[exp.Expression]:
    if isinstance(node, exp.Anonymous):
        return list(node.expressions or [])
    arguments = [node.this] if node.args.get("this") is not None else []
    for extra in node.args.get("expressions") or []:
        arguments.append(extra)
    return [item for item in arguments if isinstance(item, exp.Expression)]


# --------------------------------------------------------------------- aggregates


def _aggregate_parts(node: exp.Expression) -> tuple[str, str, exp.Expression | None]:
    """``(function name, "DISTINCT " or "", the single argument)`` of one aggregate call."""
    name = function_name(node) or "AGG"
    argument = node.this
    distinct = ""
    if isinstance(argument, exp.Distinct):
        argument = (argument.expressions or [None])[0]
        distinct = "DISTINCT "
    return name, distinct, argument


def _aggregate_gloss(
    name: str,
    distinct: str,
    argument: exp.Expression | None,
    column_types: Mapping[str, str] | None,
) -> str:
    """WI-1f: the parenthesised structural reading of a call, or "" when it has none.

    The call text itself is never replaced, so nothing is lost: the gloss only says
    which of two structural readings applies. MIN/MAX are a time only when the argument
    is a column the metadata declares temporal -- an undeclared column reads as the
    scalar form, because guessing from the name is exactly what R8 forbids.
    """
    if name == "COUNT":
        if argument is None or isinstance(argument, exp.Star):
            return "（行数）"
        return f"（去重计数 {expression_text(argument)}）" if distinct else ""
    if name not in _SCALAR_SELECTIVE_TEXT:
        return ""
    declared = ""
    if isinstance(argument, exp.Column) and column_types:
        declared = str(column_types.get(argument.name) or "").lower()
    if declared.startswith(_TEMPORAL_TYPE_PREFIXES):
        return f"（{_TEMPORAL_SELECTIVE_TEXT[name]}）"
    return f"（{_SCALAR_SELECTIVE_TEXT[name]}）"


def _describe_aggregate_call(
    node: exp.Expression, column_types: Mapping[str, str] | None = None
) -> str:
    """``SUM(x)`` / ``COUNT(DISTINCT x)`` / ``SUM(CASE ...)`` as one call phrase."""
    if isinstance(node, exp.Count) and isinstance(node.this, exp.Star):
        return "COUNT(*)（行数）"
    name, distinct, argument = _aggregate_parts(node)
    gloss = _with_nested(
        _aggregate_gloss(name, distinct, argument, column_types),
        nested_argument_text(argument),
    )
    if isinstance(argument, exp.Star):
        return f"{name}({distinct}*){gloss}"
    split = split_case_branches(argument.sql(dialect=DIALECT)) if argument else None
    if split is not None and len(split[0]) == 1:
        branches, otherwise = split
        tail = f"，否则计 {otherwise}" if otherwise is not None else ""
        return (
            f"{name}({distinct}{branches[0]['then']}){gloss}"
            f"，仅计 {branches[0]['when']}{tail}"
        )
    return f"{name}({distinct}{expression_text(argument)}){gloss}"


def describe_aggregate(
    expression: str | None,
    group_by_keys: Sequence[str],
    column_types: Mapping[str, str] | None = None,
) -> str:
    """``按 <keys> 聚合：<call>``; without keys the aggregation is over the whole set."""
    node = parse_expression(expression)
    call = (
        _describe_aggregate_call(node, column_types)
        if isinstance(node, exp.AggFunc)
        else expression_text(node) or str(expression or "")
    )
    if group_by_keys:
        return f"按 {'、'.join(group_by_keys)} 聚合：{call}"
    return f"全表聚合：{call}"


# --------------------------------------------------------------------- windows


def describe_window(expression: str | None) -> str | None:
    """``窗口函数 F()；按 <partition> 分组；按 <order+方向> 排序``."""
    node = parse_expression(expression)
    window = node if isinstance(node, exp.Window) else None
    if window is None and node is not None:
        window = next(iter(node.find_all(exp.Window)), None)
    if window is None:
        return None
    inner = window.this
    name = function_name(inner) or "WINDOW"
    items = _call_arguments(inner) if inner else []
    arguments = [expression_text(item) for item in items]
    call = f"{name}({', '.join(item for item in arguments if item)})"
    # WI-1g item D3: the window's own argument is restated once more, so a window over a
    # nested computation is not reduced to the bare call text.
    gloss = _with_nested("", nested_argument_text(items[0] if items else None))
    parts = [f"窗口函数 {call}{gloss}"]
    partition = [expression_text(item) for item in window.args.get("partition_by") or []]
    if partition:
        parts.append(f"按 {'、'.join(partition)} 分组")
    order = window.args.get("order")
    ordered = []
    for item in (order.expressions if order is not None else []) or []:
        direction = "DESC" if item.args.get("desc") else "ASC"
        ordered.append(f"{expression_text(item.this)} {direction}")
    if ordered:
        parts.append(f"按 {'、'.join(ordered)} 排序")
    return "；".join(parts)


# --------------------------------------------------------------------- simple shapes


#: How many literals of an inline VALUES column a step restates before summarising.
VALUES_PREVIEW_COUNT = 3


def describe_constant(
    expression: str | None, values_filter: tuple | None = None
) -> str:
    """``常量 <literal>``; a VALUES column of more than three literals is summarised.

    The contract gives an inline VALUES column one constant step whose expression is the
    tuple of every row's cell, and a long dictionary restated literal by literal buries the
    step it is in. The rows are not lost: the SQL keeps them, and so does the column's
    own expression.

    C-P6: ``values_filter`` is ``(kept row indexes, pin texts, row count)`` when the
    field reads the list through equality filters that drop rows; the preview then counts
    and shows only the rows those filters keep, and names the filters and the list's full
    size. A tuple that does not have that many cells is not that list and is summarised
    as before.
    """
    text = str(expression or "").strip()
    node = parse_expression(text) if text.startswith("(") else None
    if (
        isinstance(node, exp.Tuple)
        and values_filter is not None
        and len(node.expressions) == values_filter[2]
    ):
        return _describe_filtered_values(node.expressions, values_filter[0], values_filter[1])
    if isinstance(node, exp.Tuple) and len(node.expressions) > VALUES_PREVIEW_COUNT:
        preview = "、".join(
            item.sql(dialect=DIALECT) for item in node.expressions[:VALUES_PREVIEW_COUNT]
        )
        return (
            f"内联 VALUES 的一列（{len(node.expressions)} 个字面量，"
            f"前 {VALUES_PREVIEW_COUNT} 个：{preview}）"
        )
    return f"常量 {text}"


def _describe_filtered_values(
    cells: Sequence[exp.Expression], kept: Sequence[int], pins: Sequence[str]
) -> str:
    head = (
        f"内联 VALUES 的一列（按 {'、'.join(pins)} 过滤后 {len(kept)} 个字面量"
        f"（全表 {len(cells)} 个）"
    )
    shown = [cells[index].sql(dialect=DIALECT) for index in kept[:VALUES_PREVIEW_COUNT]]
    if not shown:
        return f"{head}）"
    return f"{head}，前 {len(shown)} 个：{'、'.join(shown)}）"


# WI-1g item E4. ``generated_sources[]`` entries are ``{source_type, value, transform}``
# dicts; printing one straight into a sentence produced a Python repr. Only the two
# source types the contract emits get a word, and anything else keeps its raw value.
_GENERATED_SOURCE_LABELS = {"CONSTANT": "常量", "SYSTEM": "系统值"}


def generated_source_text(item) -> str:
    """One ``generated_sources[]`` entry as ``常量 'F_00'`` -- never a dict repr."""
    if not isinstance(item, Mapping):
        return str(item)
    value = str(item.get("value") or "").strip()
    label = _GENERATED_SOURCE_LABELS.get(str(item.get("source_type") or "").upper())
    if not label:
        return value or str(dict(item))
    return f"{label} {value}" if value else label


# How the two pass-through steps' words begin. ``packet.json`` keeps a step as its words
# alone, so ``packet.md`` tells a pass-through by these prefixes (D-G5); a test pins them
# to :data:`PASS_THROUGH_STEP_TYPES`, so the types and the words cannot drift apart.
UNION_TEXT_PREFIX = "合并"
DIRECT_PROJECTION_TEXT_PREFIX = "直接投影"


def describe_union(input_fields: Sequence[str]) -> str:
    fields = [str(item) for item in input_fields]
    if not fields:
        return f"{UNION_TEXT_PREFIX}上游分支"
    return f"{UNION_TEXT_PREFIX} {len(fields)} 个分支（来自 {'、'.join(fields)}）"


# EXCEPT and INTERSECT keep rows of the first branch only; the other branches drop rows.
# They begin with their own words so that no reader takes them for a UNION's sum.
SET_DIFFERENCE_TEXT_PREFIX = "差集"
SET_INTERSECTION_TEXT_PREFIX = "交集"


def describe_set_operation(set_op: str, branch_labels: Sequence[str]) -> str:
    """One set operation's stage action: a UNION's sum, or EXCEPT / INTERSECT on the first branch."""
    labels = [str(item) for item in branch_labels]
    if set_op not in ("EXCEPT", "INTERSECT") or len(labels) < 2:
        return describe_union(labels)
    first, others = labels[0], "、".join(labels[1:])
    if set_op == "EXCEPT":
        return f"{SET_DIFFERENCE_TEXT_PREFIX}：取 {first} 的行，去掉在 {others} 中出现的行"
    return f"{SET_INTERSECTION_TEXT_PREFIX}：取 {first} 的行，只留在 {others} 中也出现的行"


def describe_direct_projection(input_fields: Sequence[str]) -> str:
    fields = [str(item) for item in input_fields]
    if not fields:
        return DIRECT_PROJECTION_TEXT_PREFIX
    return f"{DIRECT_PROJECTION_TEXT_PREFIX}自 {'、'.join(fields)}"


def describe_distinct() -> str:
    return "对输出列去重（DISTINCT）"


def describe_lateral_view(lateral_view: dict) -> str:
    """Restate one ``scope_profile.steps[].logic.lateral_views[]`` entry verbatim."""
    expression = str(lateral_view.get("expression") or lateral_view.get("function") or "")
    outputs = [str(name) for name in lateral_view.get("output_columns") or []]
    parts = [f"展开 {expression}" if expression else "展开复杂类型"]
    if outputs:
        parts.append(f"产出列 {'、'.join(outputs)}")
    alias = lateral_view.get("alias")
    if alias:
        parts.append(f"别名 {alias}")
    return "，".join(parts)


# --------------------------------------------------------------------- stage actions


def describe_filter(expression: str | None, *, is_partition_filter: bool = False) -> str:
    """``只保留 <predicate> 的记录``, with the contract's partition verdict appended."""
    text = expression_text(parse_expression(expression)) or str(expression or "").strip()
    sentence = f"只保留 {text} 的记录" if text else "按条件过滤"
    return f"{sentence}（分区过滤）" if is_partition_filter else sentence


def describe_having(expression: str | None) -> str:
    text = expression_text(parse_expression(expression)) or str(expression or "").strip()
    return f"分组后只保留 {text} 的组" if text else "分组后按条件过滤"


_MERGE_WHEN_CLAUSE_TEXT = {
    "matched": "匹配到目标行",
    "not_matched": "来源行在目标中没有匹配",
    "not_matched_by_source": "目标行在来源中没有匹配",
}
_MERGE_WHEN_ACTION_TEXT = {
    "delete": "删除该目标行",
    "update": "更新该目标行",
    "insert": "插入该来源行",
}
MERGE_WHEN_SCOPE_NOTE = "只决定走哪个 WHEN 分支，不过滤整条语句的行"


def describe_merge_when(
    clause: str | None, action: str | None, expression: str | None
) -> str:
    """A MERGE WHEN condition as the branch it selects (decision 2.2).

    ``WHEN MATCHED AND s.op = 'D' THEN DELETE`` deletes the rows the condition holds for;
    read as a WHERE it said the opposite ("只保留 op = 'D' 的记录"). The qualifiers stay:
    in a MERGE they are what tells the target's column from the source's.
    """
    text = str(expression or "").replace("`", "").strip()
    when = _MERGE_WHEN_CLAUSE_TEXT.get(str(clause), "该 WHEN 子句成立")
    then = _MERGE_WHEN_ACTION_TEXT.get(str(action), "执行该分支的动作")
    condition = f"{when}且 {text} 时" if text else f"{when}时"
    return f"{condition}，{then}（{MERGE_WHEN_SCOPE_NOTE}）"


# A LEFT / RIGHT JOIN whose own WHERE drops the rows it padded (semantic_profile.unmatched_dropped).
UNMATCHED_DROPPED_SEMANTICS = {
    "LEFT_OUTER": "经同一层的 WHERE 后：右侧无匹配的左行被丢弃，效果同内关联",
    "RIGHT_OUTER": "经同一层的 WHERE 后：左侧无匹配的右行被丢弃，效果同内关联",
}


def join_null_semantics(join_type: str | None, unmatched_dropped: bool = False) -> str | None:
    """WI-1f: what a JOIN of this type does to the rows it cannot match, or None.

    A structural fact of the join type alone, not of this statement, which is why it is
    one fixed sentence per type rather than something derived per document. The agent
    writing a business profile needs it for "what happens when the lookup misses", and
    the skeleton was the only place that could state it without guessing.
    """
    kind = str(join_type or "").upper()
    if unmatched_dropped and kind in UNMATCHED_DROPPED_SEMANTICS:
        return UNMATCHED_DROPPED_SEMANTICS[kind]
    return JOIN_NULL_SEMANTICS.get(kind)


def join_key_text(pair: Mapping) -> str:
    """One key pair as a reader sees it: ``a.x = b.y``, or the column once when it is
    spelled the same on both sides.

    WI-1g item A2, and the same short form ``mapping.md``'s section 6 already uses, so a
    reader moving between the two documents reads one key the same way twice.
    """
    left, right = str(pair.get("left") or ""), str(pair.get("right") or "")
    if left and left.rpartition(".")[2] == right.rpartition(".")[2]:
        return left.rpartition(".")[2]
    return f"{left} = {right}"


def describe_join(
    join_type: str | None,
    right: str | None,
    key_pairs: Sequence[dict],
    extra_conditions: Sequence[str] = (),
    outer_branches: Mapping | None = None,
    unmatched_dropped: bool = False,
) -> str:
    """``<JOIN 类型> 关联 <右侧>，键 <a = b>[，附加条件 …][，<空值语义>]``.

    A FULL JOIN whose own WHERE decides its branches says what the WHERE keeps instead
    of the join type's sentence, which is not true of it."""
    parts = [f"{join_type or 'JOIN'} 关联 {right or '未知上游'}"]
    keys = [join_key_text(pair) for pair in key_pairs]
    parts.append(f"键 {'、'.join(keys)}" if keys else "无可证明的连接键")
    extras = [str(item) for item in extra_conditions if item]
    if extras:
        parts.append(f"附加条件 {'、'.join(extras)}")
    null_semantics = (describe_outer_branches(outer_branches) if outer_branches
                      else join_null_semantics(join_type, unmatched_dropped))
    if null_semantics:
        parts.append(null_semantics)
    return "，".join(parts)


OUTER_BRANCH_WORDS = {"kept": "保留", "dropped": "丢弃", "conditional": "按条件取舍"}


def describe_outer_branches(branches: Mapping, by: str | None = None) -> str:
    """What a FULL JOIN's own WHERE keeps of its three kinds of row, one sentence.

    The profile's join action, its rule's ``null_semantics`` and the packet's 说明 column
    all say it in these words, so they cannot disagree."""
    left, right = "、".join(branches["left_aliases"]), "、".join(branches["right_aliases"])
    exceptions = set(branches.get("null_key_kept") or [])

    def said(name: str, side: str) -> str:
        text = OUTER_BRANCH_WORDS[branches[name]]
        if name in exceptions:
            text += f"（{side} 侧连接键为空的行除外）"
        return text

    by = by or "同一层的 WHERE"
    head = f"经{' ' if by[0].isascii() else ''}{by}{' ' if by[-1].isascii() else ''}后"
    return (f"{head}：只在 {left} 侧有的行{said('left_only', left)}；"
            f"只在 {right} 侧有的行{said('right_only', right)}；"
            f"两侧都有的行{OUTER_BRANCH_WORDS[branches['matched']]}")


def describe_aggregation(group_by_keys: Sequence[str], calls: Sequence[str]) -> str:
    """One summary line for a whole aggregating scope: its keys and its calls."""
    keys = [str(item) for item in group_by_keys]
    head = f"按 {'、'.join(keys)} 分组聚合" if keys else "全表聚合"
    rendered = [str(item) for item in calls if item]
    return f"{head}：{'、'.join(rendered)}" if rendered else head


def describe_aggregate_call(
    expression: str | None, column_types: Mapping[str, str] | None = None
) -> str:
    """``SUM(x)`` / ``COUNT(DISTINCT x)`` as one call phrase, qualifiers dropped.

    The stage-action form: unlike the chain-step form it does not unfold a CASE, because
    a stage line lists every call of the scope and one unfolded CASE per call would bury
    them. The WI-1f gloss is the same one, so the two forms cannot disagree.
    """
    node = parse_expression(expression)
    if not isinstance(node, exp.AggFunc):
        return expression_text(node) or str(expression or "")
    if isinstance(node, exp.Count) and isinstance(node.this, exp.Star):
        return "COUNT(*)（行数）"
    name, distinct, argument = _aggregate_parts(node)
    gloss = _with_nested(
        _aggregate_gloss(name, distinct, argument, column_types),
        nested_argument_text(argument),
    )
    if argument is None or isinstance(argument, exp.Star):
        return f"{name}({distinct}*){gloss}"
    return f"{name}({distinct}{expression_text(argument)}){gloss}"


# --------------------------------------------------------------- field summary (WI-1f)


UNKNOWN_COMMENT_TEXT = "（注释未知）"

NULLABLE_BY_JOIN_TEXT = "（关联未命中时为空）"


def nullable_by_join_text(branches: Sequence[int] = ()) -> str:
    """「关联未命中时为空」, narrowed to the UNION branches that may be NULL (M2).

    No branch numbers means every branch (or no UNION at all): the whole column's
    sentence, as before.
    """
    if not branches:
        return NULLABLE_BY_JOIN_TEXT[1:-1]
    return f"UNION 分支 {'、'.join(str(item) for item in branches)} 关联未命中时为空"

# WI-2.2. How an author's comment joins the summary sentence: as a labelled quotation at
# the end, never woven into the restatement. The label matters -- everything before it is
# derived from the contract, everything after it is what a person wrote, and a reader
# deciding whether to trust the line needs to see the seam.
SQL_COMMENT_PREFIX = "；注释："

# How many comments one sentence carries before it defers to `fields[].sql_comments`.
SUMMARY_COMMENT_LIMIT = 2

# The two step types that carry a value unchanged. A chain made only of these is a
# direct read however many scopes it crosses, so the summary says "直接取自 <table>.<col>"
# instead of listing eight "直接投影自 …" hops nobody reads.
PASS_THROUGH_STEP_TYPES = ("direct_projection", "union")

# Each pass-through step type with the prefix its words begin with (D-G5).
PASS_THROUGH_TEXT_PREFIXES = {
    "direct_projection": DIRECT_PROJECTION_TEXT_PREFIX,
    "union": UNION_TEXT_PREFIX,
}

# G3. The two computing step types that may still only *clean* a value: an IF / CASE /
# COALESCE that hands back its one input column or a literal in every value position.
CLEANING_STEP_TYPES = ("case_when", "expression")


def cleans_its_input(expression: str | None, inputs: Sequence[str]) -> bool:
    """Whether one step only fills in or blanks out the one value it reads (G3).

    ``if(c = '', null, c)``, ``coalesce(c, '')`` and ``case when c is null then 'x' else
    c end`` keep ``c``'s meaning: every value position (IF / CASE branches, ELSE, every
    COALESCE argument, nested through parentheses) is the step's single input column or a
    literal / NULL / boolean. A step reading two columns, a CAST, a TRIM or any other
    function computes something else, and answers False -- a comment would rather be
    missing than travel to a value it does not describe.
    """
    names = {str(item).rsplit(".", 1)[-1].lower() for item in inputs}
    if len(names) != 1:
        return False
    node = _unwrap(parse_expression(expression))
    if not isinstance(node, (exp.If, exp.Case, exp.Coalesce)):
        return False
    values = _value_positions(node)
    columns = {value.name.lower() for value in values if isinstance(value, exp.Column)}
    return columns == names and all(
        isinstance(value, exp.Column) or _is_scalar_constant(value) for value in values
    )


def _value_positions(node: exp.Expression | None) -> list:
    """The sub-expressions an IF / CASE / COALESCE can hand back, flattened."""
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.If):
        otherwise = node.args.get("false")
        return [
            *_value_positions(node.args.get("true")),
            *(_value_positions(otherwise) if otherwise is not None else [exp.Null()]),
        ]
    if isinstance(node, exp.Case):
        found = [
            value
            for branch in node.args.get("ifs") or []
            for value in _value_positions(branch.args.get("true"))
        ]
        default = node.args.get("default")
        return found + (_value_positions(default) if default is not None else [exp.Null()])
    if isinstance(node, exp.Coalesce):
        return [
            value
            for item in [node.this, *node.expressions]
            for value in _value_positions(item)
        ]
    return [node]

# How many steps and how many sources one sentence lists before it defers to the keys
# that hold them all. A summary is a sentence, not a second copy of ``derivation[]``:
# past these counts it stops mid-list, says how many there are, and names the key to
# read instead -- nothing is dropped silently, and no fact is cut in half.
SUMMARY_STEP_LIMIT = 3
SUMMARY_SOURCE_LIMIT = 3

# WI-1g item D1. UNION branches are parallel, not sequential: joining them with "再"
# ("正则替换，再正则替换，再 12 个分支") read as one pipeline that runs twice. They are
# grouped and numbered instead, and this is how many of them one sentence carries.
SUMMARY_BRANCH_LIMIT = 3


def source_note(table: str, column: str, comment: str | None, table_comment: str | None) -> str:
    """``<table>.<column>（<comment>）`` for the summary sentence -- no code spans.

    The summary is free text, so it deliberately carries no backticks: the qualified
    identifiers stay checkable in ``sources[]`` and in the markdown's own code spans,
    and a summary that quoted them would be scanned as if it were asserting catalog ids.
    A table comment is labelled as one, because printing it where a column comment goes
    would say the column means what the table means.
    """
    if comment:
        note = str(comment)
    elif table_comment:
        note = f"表：{table_comment}"
    else:
        note = "注释未知"
    return f"{table}.{column}（{note}）"


def describe_field_summary(
    *,
    target_comment: str | None,
    step_texts: Sequence[str],
    direct_notes: Sequence[str],
    source_notes: Sequence[str],
    expression: str | None,
    nullable_by_join: bool = False,
    branch_steps: Sequence[Mapping] = (),
    nullable_branches: Sequence[int] = (),
) -> str:
    """One unlabelled sentence for one target field (WI-1f item 2, WI-1g item D1).

    ``<注释>：<加工>；来源 <来源清单>``. The processing half is the restated chain steps
    joined by "，再"; a chain that only carries the value becomes "直接取自 …", which
    already names the sources, so the tail is not repeated after it. A field with
    neither a chain nor a source falls back to its own expression, which is the most
    the contract proves about it.

    ``branch_steps`` holds the steps that happen *inside* UNION branches, one entry per
    branch (``{index, label, texts}``). They are alternatives, not stages, so they are
    numbered and separated rather than chained, and the steps above the union follow
    them as "合并后 …".
    """
    head = str(target_comment) if target_comment else UNKNOWN_COMMENT_TEXT
    sources = _bounded(source_notes, SUMMARY_SOURCE_LIMIT, "项，完整清单见 sources")
    tail = f"；来源 {sources}" if source_notes else ""
    if branch_steps:
        body = _branch_body(branch_steps, step_texts)
    elif step_texts:
        body = _bounded(
            step_texts, SUMMARY_STEP_LIMIT, "步，完整链路见 derivation", separator="，再"
        )
    elif direct_notes:
        body = f"直接取自 {_bounded(direct_notes, SUMMARY_SOURCE_LIMIT, '项，完整清单见 sources')}"
        tail = ""
    else:
        body = str(expression or "").strip() or "契约未给出加工链"
    sentence = f"{head}：{_normalize_inline(body)}{tail}"
    if not nullable_by_join:
        return sentence
    return f"{sentence}（{nullable_by_join_text(nullable_branches)}）"


def append_sql_comment(sentence: str, comments: Sequence[str]) -> str:
    """Append the author's own words to a restatement, verbatim and labelled.

    Nothing here interprets the text: it is normalized to one line (the summary is one
    line by contract) and otherwise copied. A comment is not evidence about the data and
    must not read as though this view derived it.
    """
    quoted = [_normalize_inline(str(item)) for item in comments if str(item).strip()]
    if not quoted:
        return sentence
    body = _bounded(quoted, SUMMARY_COMMENT_LIMIT, "条，完整清单见 sql_comments")
    return f"{sentence}{SQL_COMMENT_PREFIX}{body}"


def _branch_body(branch_steps: Sequence[Mapping], step_texts: Sequence[str]) -> str:
    """``分支 1（来自 A）：…；分支 2（来自 B）：…；合并后 …`` (WI-1g item D1)."""
    rendered = [
        f"分支 {item.get('index')}（来自 {item.get('label')}）："
        + "，再".join(str(text) for text in item.get("texts") or [])
        for item in branch_steps
    ]
    body = _bounded(
        rendered, SUMMARY_BRANCH_LIMIT, "个分支，完整链路见 derivation", separator="；"
    )
    if not step_texts:
        return body
    merged = _bounded(
        step_texts, SUMMARY_STEP_LIMIT, "步，完整链路见 derivation", separator="，再"
    )
    return f"{body}；合并后 {merged}"


def _bounded(items: Sequence[str], limit: int, overflow: str, separator: str = "、") -> str:
    """The first ``limit`` items, then how many there are in total and where to read them."""
    rendered = [str(item) for item in items]
    if len(rendered) <= limit:
        return separator.join(rendered)
    return (
        separator.join(rendered[:limit]) + f"（共 {len(rendered)} {overflow}）"
    )


# --------------------------------------------------------------------- window intent


# R6's vocabulary, as the one sentence each intent adds to the window action. The
# wording is structural on purpose: "每组保留最新一条" states what the SQL does, not
# what the row means to a business.
WINDOW_INTENT_TEXT = {
    "keep_latest_per_group": "每组保留最新一条",
    "keep_first_per_group": "每组保留第一条",
    # M5: ORDER BY a column the input pins to one value orders nothing.
    "keep_arbitrary_per_group": "排序列已被过滤固定为单值，排序不起作用：每组保留任意一条",
    "rank_within_group": "仅组内排名，未见 = 1 过滤",
    "pick_first_in_group": "取组内首值",
    "pick_last_in_group": "取组内末值",
    "adjacent_row_offset": "取相邻行的值",
    "running_aggregate": "组内累计聚合",
    "other": "窗口计算",
}

_DIRECTION_TEXT = {"DESC": "降序", "ASC": "升序"}

# The ranking family, shared by the intent rule (R6) and by the sentence below.
RANKING_WINDOW_FUNCTIONS = frozenset({"row_number", "rank", "dense_rank"})
#: The ranking functions whose ``= 1`` leaves at most one row per partition. All three
#: read as a dedup, but ``rank`` / ``dense_rank`` give every row tied for first the value
#: 1 and keep them all, so only ``row_number`` proves the partition keys unique.
UNIQUE_RANKING_WINDOW_FUNCTIONS = frozenset({"row_number"})


def describe_window_action(
    *,
    window_function: str,
    output_field: str | None,
    partition_labels: Sequence[str],
    order_labels: Sequence[tuple[str, str | None]],
    intent: str,
    consumer_scope: str | None = None,
    string_order_column: str | None = None,
) -> str:
    """``按 <partition> 分组，按 <order> 降序编号（rn）；<scope> 以 rn = 1 消费，即…``.

    ``string_order_column`` (G1c) names a string ORDER BY column: 「最新」 / 「第一条」 is
    then the text order of its values, which matches time order only when every value
    is written in one format, and the sentence says so.
    """
    ranking = window_function.lower() in RANKING_WINDOW_FUNCTIONS
    parts = [
        f"按 {'、'.join(str(item) for item in partition_labels)} 分组"
        if partition_labels
        else "全表窗口"
    ]
    verb = "编号" if ranking else f"计算 {window_function.upper()}"
    if order_labels:
        direction = _DIRECTION_TEXT.get(str(order_labels[0][1] or "ASC").upper(), "升序")
        columns = "、".join(str(column) for column, _ in order_labels)
        parts.append(f"按 {columns} {direction}{verb}")
    else:
        parts.append(verb)
    if output_field:
        parts[-1] = f"{parts[-1]}（{output_field}）"
    head = "，".join(parts)
    meaning = WINDOW_INTENT_TEXT.get(intent, WINDOW_INTENT_TEXT["other"])
    if string_order_column:
        meaning = (
            f"{meaning}（排序列 {string_order_column} 为 string，按字典序；"
            "与时间先后一致取决于格式统一）"
        )
    if consumer_scope and output_field:
        return f"{head}；{consumer_scope} 以 {output_field} = 1 消费，即{meaning}"
    return f"{head}；{meaning}"


# --------------------------------------------------------------------- dispatcher


def describe_step(
    step_type: str,
    expression: str | None,
    *,
    group_by_keys: Iterable[str] = (),
    input_fields: Iterable[str] = (),
    has_udf: bool = False,
    column_types: Mapping[str, str] | None = None,
    values_filter: tuple | None = None,
) -> str | None:
    """Restate one ``field_mapping_chains[].ordered_steps[]`` entry.

    Returns None when the step's expression falls outside the vocabulary; the caller
    keeps the raw expression instead. A UDF anywhere in the step makes the step a black
    box, which is said out loud either way.
    """
    keys = list(group_by_keys)
    inputs = list(input_fields)
    builders = {
        "aggregate": lambda: describe_aggregate(expression, keys, column_types),
        "case_when": lambda: describe_case(expression),
        "window": lambda: describe_window(expression),
        "constant": lambda: describe_constant(expression, values_filter),
        "union": lambda: describe_union(inputs),
        "direct_projection": lambda: describe_direct_projection(inputs),
        "expression": lambda: describe_function_expression(expression),
    }
    text = builders.get(str(step_type), lambda: None)()
    if not has_udf:
        return text
    return UDF_MARKER if text is None else f"{text}；{UDF_MARKER}"
