"""Parameters a scheduler fills in, left unfilled in a query's conditions.

``dt = '${bizdate}'`` parses and compares the column with that very text: run as it is, it meets
no row. A scheduled query is written this way on purpose, so the one finding a statement gets
says both: fill it in to run the query, leave it in a query that was handed over for review.

Read from the ``condition_values`` of ``scope.query_facts``: every string in a condition, also
inside a function, and the parameters without quotes the parser can place. One it cannot
(``dt = ${yyyyMMdd-1}``, ``dt = #{day}``) stops the query from parsing, which is its own error.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

__all__ = ["is_parameter", "parameter_findings"]

_ANYWHERE = re.compile(
    r"\$\{[^{}]+\}"  # ${bizdate}, ${hiveconf:dt}, ${yyyyMMdd-1}
    r"|\$\[[^\[\]]+\]"  # $[yyyymmdd-1]
    r"|\{\{.+?\}\}"  # {{ ds }}
    r"|#\{[^{}]+\}"  # #{day}
    r"|@@?\{[^{}]+\}"  # @@{yyyyMMdd}
    r"|%\([A-Za-z_]\w*\)s"  # %(day)s
)
# a dollar or a brace is common inside a value, so these only when they are all of it
_WHOLE = re.compile(r"\$[A-Za-z_]\w*|\{[A-Za-z_]\w*\}")


def is_parameter(value) -> bool:
    """Whether a literal holds a template's parameter."""
    text = str(value)
    return bool(_ANYWHERE.search(text) or _WHOLE.fullmatch(text.strip()))


def parameter_findings(statement: Mapping) -> list[dict]:
    """At most one ``unreplaced_parameter`` finding for a statement, listing each of them."""
    found: dict[tuple, dict] = {}
    for scope in statement["scopes"]:
        for written in scope["condition_values"]:
            if written["bare"] or is_parameter(written["value"]):
                place = _place(written["refs"])
                key = (place["table"], (place["column"] or "").casefold(), written["value"])
                found.setdefault(key, {**place, "value": written["value"]})
    if not found:
        return []
    parameters = list(found.values())
    shown = "、".join(
        f"{p['table'] + '.' if p['table'] else ''}{p['column']} 的 {p['value']}" if p["column"] else p["value"]
        for p in parameters)
    return [{
        "rule": "unreplaced_parameter",
        **{key: parameters[0][key] for key in ("table", "column", "alias")},
        "message": (
            f"条件里有没替换的参数：{shown}。带引号的是拿这段文字本身去比较或计算，多半一行也取不到；"
            "没加引号的通常直接报错。"
            "要直接跑的 SQL，换成具体值或取最近分区的子查询；审查别人贴来的调度 SQL 时，"
            "由调度在运行时替换，这样写是正常的，不用改。"
        ),
        "parameters": parameters,
    }]


def _place(refs: list) -> dict:
    """The column the condition is on: the first it reads, or none."""
    if not refs:
        return {"table": None, "column": None, "alias": None}
    targets = refs[0].get("targets") or []
    settled = targets[0] if len(targets) == 1 else {"table": None, "column": refs[0]["column"]}
    return {"table": settled["table"], "column": settled["column"], "alias": refs[0]["alias"]}
