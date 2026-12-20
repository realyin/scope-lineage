"""The checks a source document (``kind: "source"``) is held to in place of a few others.

A table the corpus only reads has no producing SQL: whatever a written table's document
says about its processing -- rules, upstream tables, lineage sources, a proven grain --
a source document may not say, and each such item fails once, saying so. What it says
comes from its metadata (``comment`` / ``metadata``), the owner (``confirmed``) or how its
readers read it (``inferred``); never ``sql`` / ``task``, and its own scope never from
its readers: a reader's filter is the reader's, not the table's.

Each replacement keeps its check's name and number, so a report reads as before.
"""

from __future__ import annotations

from . import checks as _written
from . import checks_context as _context
from .checks import result

SOURCE = "source"
# A platform's measurement, the owner's code dictionary, a dimension table's rows and the
# platform's other SQL (``--table-profiles``) speak of a table no corpus task writes as well.
ALLOWED_SOURCES = ("comment", "metadata", "inferred", "confirmed", "profile", "dictionary", "dimension",
                   "platform_sql")
SCOPE_SOURCES = ("comment", "metadata", "confirmed", "profile")
_NO_PROCESSING = "源表没有加工（这份语料里没有解析到写入它的任务）"


def kind(item: dict) -> str | None:
    return item.get("kind") if isinstance(item, dict) else None


def kind_mismatch(document: dict, packet: dict) -> list[dict]:
    """One failure when a document and its packet disagree on being a source table."""
    if kind(document) == kind(packet):
        return []
    if kind(packet) == SOURCE:
        message = ("材料包是源表的（kind: source），文档却按被写入的表写：源表文档写 kind: source，"
                   "不写 task / tasks / steps，rules 与 summary.upstream 为空；按材料包整份重写")
    else:
        message = ("文档写了 kind: source，但材料包是被任务写入的表的：删掉 kind，按材料包写 task、steps 与 rules")
    # Read by `report_flags` as `packet_stale`: the document must be rewritten against the
    # packet, which is what a stale one asks for too.
    return [{**result("digest", "fail", "kind", message), "reason_code": "stale"}]


def check_source_columns(document: dict, _packet: dict) -> list[dict]:
    return [
        result("source_columns", "fail", f"columns[{ci}].source_columns[{si}]",
               f"{_NO_PROCESSING}，列没有血缘来源；删掉 source_columns，derivation 写空串")
        for ci, column in enumerate(document["columns"])
        for si, _ in enumerate(column.get("source_columns") or [])
    ] + [
        # A source column is not derived here; a reader's computation is the reader's, and
        # in derivation it would reach the digest as this table's.
        result("source_columns", "fail", f"columns[{ci}].derivation",
               f"{_NO_PROCESSING}，列不是在这里加工出来的；derivation 写空串。"
               "读者怎么算这一列写进这一列的 watch，标明是读者的读法")
        for ci, column in enumerate(document["columns"])
        if str(column.get("derivation") or "").strip()
    ]


def check_rules(document: dict, _packet: dict) -> list[dict]:
    failures = [
        result("rules", "fail", f"rules[{index}]",
               f"{_NO_PROCESSING}，没有规则；rules 写 []。读者的过滤与关联写进 summary.watch（refs 写 column:<列>）或列的 watch，标明是读者的读法")
        for index, _ in enumerate(document["rules"])
    ]
    refs = [
        result("rules", "fail", f"summary.scope[{si}].rule_refs[{ri}]",
               f"{_NO_PROCESSING}，没有规则可引用；删掉 rule_refs")
        for si, scope in enumerate(document["summary"]["scope"])
        for ri, _ in enumerate(scope.get("rule_refs") or [])
    ]
    return failures + refs


def check_neighbours(document: dict, packet: dict, confirmed=None) -> list[dict]:
    upstream = [
        result("neighbours", "fail", f"summary.upstream[{index}]",
               f"{_NO_PROCESSING}，没有上游；summary.upstream 写 []")
        for index, _ in enumerate(document["summary"]["upstream"])
    ]
    observed = [
        result("neighbours", "fail", f"observed_inputs[{index}]",
               f"{_NO_PROCESSING}，没有输入表可观测；本表的观测记在 summary.row 上")
        for index, _ in enumerate(document.get("observed_inputs") or [])
    ]
    plain = {**document, "summary": {**document["summary"], "upstream": []},
             "observed_inputs": []}
    return upstream + observed + _context.check_neighbours(plain, packet, confirmed)


def check_grain(document: dict, packet: dict, confirmed=None) -> list[dict]:
    row = document["summary"]["row"]
    if row["grain_source"] == "proven":
        return [result("grain", "fail", "summary.row.grain_source",
                       f"{_NO_PROCESSING}，粒度无从证明；注释或主键写明的写 declared，"
                       "从读者的关联键、去重键看出来的写 inferred")]
    return _written.check_grain(document, packet, confirmed)


def check_sources(document: dict, packet: dict) -> list[dict]:
    results = [
        {**item, "message": f"没有来源；写明 {' / '.join(ALLOWED_SOURCES)}"}
        if item["status"] == "fail" and item["at"].endswith(".sources") else item
        for item in _context.check_sources(document, packet)
    ]
    for at, item in _context._sourced_items(document):
        allowed = SCOPE_SOURCES if at.startswith("summary.scope[") else ALLOWED_SOURCES
        wrong = [source for source in item.get("sources") or [] if source not in allowed]
        if not wrong:
            continue
        if allowed is SCOPE_SOURCES:
            message = ("源表自己的范围只能来自注释、元数据或负责人确认；读者的过滤是读者的口径，"
                       "不是本表的范围：删掉这一条，或把读者怎么读写进 summary.watch（refs 写 column:<列>）或列的 watch")
        else:
            message = (f"源表没有自己的 SQL 与任务，来源不能写 {'、'.join(wrong)}；"
                       "来自注释写 comment，来自元数据写 metadata，从读者的读法看出来的写 inferred")
        results.append(result("sources", "fail", f"{at}.sources", message))
    return results


def checks_for_source(functions: tuple) -> tuple:
    """``functions`` with each check a source document is held to differently replaced."""
    replaced = {
        _written.check_source_columns: check_source_columns,
        _context.check_rules: check_rules,
        _context.check_neighbours: check_neighbours,
        _written.check_grain: check_grain,
        _context.check_sources: check_sources,
    }
    return tuple(replaced.get(function, function) for function in functions)

