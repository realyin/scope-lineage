"""Parameters a scheduler fills in, left unfilled in a query's conditions.

``dt = '${bizdate}'`` parses and compares the column with that very text: run as it is, it meets
no row. A scheduled query is written this way on purpose, so the one finding a statement gets
says both: fill it in to run the query, leave it in a query that was handed over for review.

Read from the facts ``scope.query_facts`` extracts, so only from literals: a column compared
with a quoted value (``=``, ``IN``, ``LIKE``, a range, ``BETWEEN``, and their negations). A bare
``dt = ${bizdate}``, or one inside a function, leaves no trace in the facts and is not seen.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping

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
    for ref, values in _compared(statement):
        targets = ref.get("targets") or []
        table = targets[0]["table"] if len(targets) == 1 else None
        column = targets[0]["column"] if len(targets) == 1 else ref["column"]
        for value in values:
            if is_parameter(value):
                found.setdefault((table, column.casefold(), value), {
                    "table": table, "column": column, "alias": ref["alias"], "value": value})
    if not found:
        return []
    parameters = list(found.values())
    shown = "、".join(f"{p['table'] + '.' if p['table'] else ''}{p['column']} 的 '{p['value']}'" for p in parameters)
    return [{
        "rule": "unreplaced_parameter",
        **{key: parameters[0][key] for key in ("table", "column", "alias")},
        "message": (
            f"条件里有没替换的参数：{shown}。照现在的写法是拿列和这段文字本身比较，= / IN 一行也取不到。"
            "要直接跑的 SQL，换成具体值或取最近分区的子查询；审查别人贴来的调度 SQL 时，"
            "由调度在运行时替换，这样写是正常的，不用改。"
        ),
        "parameters": parameters,
    }]


def _compared(statement: Mapping) -> Iterator[tuple[Mapping, list]]:
    for scope in statement["scopes"]:
        for comparison in scope["comparisons"]:
            yield comparison["ref"], comparison["values"]
        waiting = [entry["tree"] for entry in scope["filters"]]  # also holds <> and LIKE
        while waiting:
            tree = waiting.pop(0)
            waiting += tree.get("args") or []
            if tree.get("ref"):
                yield tree["ref"], tree["values"]
