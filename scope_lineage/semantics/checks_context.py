"""Cross checks 5-9: rules, neighbours, sources, digest and time semantics.

Checks 1-4 (``checks``) hold each column and the grain to the lineage; these hold what
the document says *around* the columns -- which rows it keeps, who it reads and who reads
it, where each statement came from, which packet it was written against, and how its
partitions are to be read.
"""

from __future__ import annotations

import re

from .checks import MAX_QUESTIONS, _plain, result
from .checks_observed import check_observed_inputs
from .names import bare_table
from .packet_facts import DATE_WINDOW
from .packet_notes import RANK_FIRST, VALUES
from .sql_forms import fragment_forms, qualifiers, quote_pieces, task_sql

INNER_SNAPSHOT = "summary.refresh.inner_snapshot"

# 5 ------------------------------------------------------------------ rules


def check_rules(document: dict, packet: dict) -> list[dict]:
    """Every filter that must be cited is; every quoted rule is in the SQL; refs resolve.

    A non-partition filter must be cited, except one inside a LEFT JOIN's right side
    (``right_of``) that keeps a ranking's first row or reads an inline VALUES list
    (``right_side_kind``): it drops no target row and its join's verdict already says
    why. Any other right-side filter is cited by a rule, but belongs in no
    ``summary.scope``: it decides which right rows take part, not which rows the table
    keeps. A packet without these keys asks for every filter, as before.

    Quotes, filters and the task SQL are compared as :mod:`.sql_forms` describes: the
    script as written and as SQLGlot renders it, so a quote spelt the way the author wrote
    it cites the filter the lineage spells its own way -- and only a quote, or one of its
    conjuncts, equal to the filter cites it.

    The comparison forms drop table qualifiers so ``WHERE rn = 1`` cites ```latest`.`rn`
    = 1``. A quote that does write a qualifier is held to it: ``a.is_deleted = 0`` does
    not cite ``b.is_deleted = 0``. A qualifier matches the filter's own or the bare name
    of the table the filter's column is read from.
    """
    scripts = _scripts(packet)
    sql = task_sql(scripts)
    pieces = [
        (sql.expand(fragment_forms(piece)), qualifiers(piece))
        for rule in document["rules"] if rule.get("sql")
        for piece in quote_pieces(rule["sql"])
    ]
    results, uncited = [], {}
    for rule in packet["lineage"]["rules"]:
        if rule["kind"] != "filter" or rule["partition_filter"]:
            continue
        if rule.get("right_of") and rule.get("right_side_kind") in EXEMPT_RIGHT_SIDE:
            continue
        if _cited(rule, pieces):
            results.append(result("rules", "pass", "rules"))
        else:
            # One quote cites a predicate in every scope that repeats it, so the scopes
            # share one failure instead of each printing the same one. Only the same text,
            # qualifiers included: ``a.rn = 1`` and ``b.rn = 1`` are two filters.
            key = (rule["task"], str(rule["expression"] or ""), tuple(rule.get("right_of") or ()))
            uncited.setdefault(key, []).append(rule)
    results += [_uncited(rules) for rules in uncited.values()]
    return results + _quoted_sql(document, scripts, sql) + _rule_refs(document)


def _cited(rule: dict, pieces: list[tuple]) -> bool:
    """Whether a quoted piece equals the filter and writes no qualifier it lacks."""
    expression = str(rule["expression"] or "")
    forms = fragment_forms(expression)
    allowed = {name: set(tables) for name, tables in qualifiers(expression).items()}
    for reference in rule.get("columns") or []:
        parts = str(reference).lower().split(".")
        if len(parts) >= 2:
            allowed.setdefault(parts[-1], set()).add(parts[-2])
    return any(
        forms & quoted and all(
            tables & allowed[name] for name, tables in written.items() if name in allowed
        )
        for quoted, written in pieces
    )


# The right-side filters a document need not cite (packet_notes.mark_right_side_filters).
EXEMPT_RIGHT_SIDE = (RANK_FIRST, VALUES)
_QUOTE_IT = "sql 照抄这条过滤的原文，可以只抄这一个条件，不必抄整段 WHERE"


def _uncited(rules: list[dict]) -> dict:
    rule = rules[0]
    said = f"过滤 {_plain(rule['expression'])}（{rule['task']}{_occurrences(rules)}）"
    if rule.get("right_of"):
        joins = "、".join(rule["right_of"])
        return result("rules", "fail", "rules", (
            f"{said}在左关联 {joins} 的右侧，不丢目标行，但决定右侧哪些行参与匹配，"
            f"没有被任何 rules[].sql 引用；补一条规则说明它，{_QUOTE_IT}；不要写进 summary.scope"))
    return result("rules", "fail", "rules", (
        f"{said}没有被任何 rules[].sql 引用；补一条 filter 规则，{_QUOTE_IT}，"
        "并在 summary.scope 里用 rule_refs 引用它"))


def _occurrences(rules: list[dict]) -> str:
    """Where an uncited filter occurs: ``p7（cte:x）``; a packet without ids says nothing."""
    places = [f"{rule['id']}（{rule['scope']}）" if rule.get("scope") else str(rule["id"])
              for rule in rules if rule.get("id")]
    if not places:
        return ""
    if len(rules) == 1:
        return f"，材料包 {places[0]}"
    return f"，出现 {len(rules)} 处：{'、'.join(places)}；一条规则即可全部引用"


def _scripts(packet: dict) -> tuple:
    return tuple(task["sql"] for task in packet["tasks"] if task["sql"])


def _quoted_sql(document: dict, scripts: tuple, sql) -> list[dict]:
    results = []
    for index, rule in enumerate(document["rules"]):
        if not rule.get("sql"):
            continue
        at = f"rules[{index}].sql"
        if not scripts:
            results.append(result("rules", "warn", at, "材料包里没有任务 SQL，无法核对这段原文"))
        elif sql.contains(fragment_forms(rule["sql"])):
            results.append(result("rules", "pass", at))
        else:
            results.append(result("rules", "fail", at, (
                f"{rule['sql']!r} 规范化后在任务 SQL 里找不到；照抄 SQL 原文片段，不要改写")))
    return results


def _rule_refs(document: dict) -> list[dict]:
    ids = {rule["id"] for rule in document["rules"]}
    return [
        result("rules", "pass", f"summary.scope[{si}].rule_refs[{ri}]") if ref in ids
        else result("rules", "fail", f"summary.scope[{si}].rule_refs[{ri}]",
                    f"引用了不存在的规则 {ref}；改成 rules 里的编号")
        for si, scope in enumerate(document["summary"]["scope"])
        for ri, ref in enumerate(scope.get("rule_refs") or [])
    ]


# 6 ------------------------------------------------------------------ neighbours


def check_neighbours(document: dict, packet: dict, confirmed=None) -> list[dict]:
    """Upstream tables are lineage inputs; downstream tasks (and tables) are known; the
    observed input tables are lineage inputs and the confirmations' own
    (:func:`~.checks_observed.check_observed_inputs`)."""
    # 4.4 and the tables of 第 3 节 (h3-13). A session relation (h3-cache) is no table: §3
    # marks it `session_scoped`, and 4.4 names one only when its read was left unresolved,
    # which the packet says (`unresolved_session_relations`, review-v3 I1) -- a name in 4.4
    # equal to a session relation's (a view `t` over the table `t`) is the table.
    upstream = (set(packet["lineage"]["upstream_tables"]) | {
        bare_table(item["table"]) for item in packet.get("inputs") or []
        if not item.get("session_scoped")}) - set(packet["lineage"].get("unresolved_session_relations") or [])
    results = [
        result("neighbours", "pass", f"summary.upstream[{index}].table")
        if bare_table(item["table"]) in upstream
        else result("neighbours", "fail", f"summary.upstream[{index}].table",
                    f"{item['table']} 不是本表血缘里的输入表；上游只能写材料包 4.4 或第 3 节列出的表")
        for index, item in enumerate(document["summary"]["upstream"])
    ]
    known = {entry["task"]: entry["tables"] for entry in packet["lineage"]["downstream"]}
    for index, item in enumerate(document["summary"]["downstream"]):
        results.append(_downstream(f"summary.downstream[{index}]", item, known))
    return results + check_observed_inputs(document, packet, confirmed)


def _downstream(at: str, item: dict, known: dict) -> dict:
    task = item["task"]
    if task not in known:
        return result("neighbours", "fail", f"{at}.task",
                      f"下游任务 {task} 既不在血缘里也不在任务登记里；删掉或改成材料包 4.4 的下游")
    if "table" not in item:
        return result("neighbours", "pass", f"{at}.task")
    tables = known[task]
    if bare_table(item["table"]) in tables:
        return result("neighbours", "pass", f"{at}.table")
    if not tables:
        return result("neighbours", "warn", f"{at}.table",
                      f"不知道任务 {task} 写哪些表，无法核对 {item['table']}")
    return result("neighbours", "fail", f"{at}.table",
                  f"任务 {task} 写的是 {'、'.join(tables)}，不是 {item['table']}")


# 7 ------------------------------------------------------------------ sources


def check_sources(document: dict, _packet: dict) -> list[dict]:
    """Every sourced item names at least one source; at most ``MAX_QUESTIONS`` (eight) questions."""
    results = [
        result("sources", "pass" if item.get("sources") else "fail", f"{at}.sources",
               "" if item.get("sources") else "没有来源；写明 comment / sql / sql_comment / metadata / task / inferred")
        for at, item in _sourced_items(document)
    ]
    count = len(document["summary"]["questions"])
    results.append(result("sources", "pass", "summary.questions") if count <= MAX_QUESTIONS else result(
        "sources", "fail", "summary.questions",
        f"待确认问题最多 {MAX_QUESTIONS} 个，现在 {count} 个；合并或删掉次要的"))
    return results


def _sourced_items(document: dict):
    summary = document["summary"]
    yield "summary.row", summary["row"]
    yield "summary.refresh", summary["refresh"]
    if summary["refresh"].get("inner_snapshot"):
        yield INNER_SNAPSHOT, summary["refresh"]["inner_snapshot"]
    for key in ("scope", "upstream"):
        for index, item in enumerate(summary[key]):
            yield f"summary.{key}[{index}]", item
    for ci, column in enumerate(document["columns"]):
        yield f"columns[{ci}]", column
        for vi, code in enumerate(column.get("code_values") or []):
            yield f"columns[{ci}].code_values[{vi}]", code
    for index, rule in enumerate(document["rules"]):
        yield f"rules[{index}]", rule


# 8 ------------------------------------------------------------------ digest


def check_digest(document: dict, packet: dict) -> list[dict]:
    if document["packet_digest"] == packet["packet_digest"]:
        from .packet_profile import values_digest_problem

        problem = values_digest_problem(document, packet)
        if problem:
            return [{**result("digest", "fail", "profile_values_digest", problem), "reason_code": "stale"}]
        return [result("digest", "pass", "packet_digest")]
    return [{**result("digest", "fail", "packet_digest", (
        f"stale: 文档按材料包 {document['packet_digest']} 写成，当前材料包是 "
        f"{packet['packet_digest']}；材料包变了，按新材料包整份重写（旧审读改名为 "
        f"reviews/<db.table>.prior.md，旧文档复制为 reviews/<db.table>.prior.json），"
        f"不要只改 packet_digest")), "reason_code": "stale"}]


def missing_packet(document: dict) -> dict:
    # ``reason_code`` is what a reader of the report decides by (``report_flags``); the
    # message is for people and may be reworded (audit 2.5).
    return {**result("digest", "fail", "packet_digest", (
        f"no packet for {document['table']}: 表名写错了，或还没为它生成材料包")),
        "reason_code": "no_packet"}


# 9 ------------------------------------------------------------------ time


def check_time(document: dict, packet: dict) -> list[dict]:
    """``incremental`` over full snapshots fails; ``snapshot`` over a date window warns.

    A full snapshot is a table-name reading (the caller's ``table_name_convention``,
    WP11): without a configured convention no input is one and the failure cannot fire,
    and its message says which reading it rests on.

    Only a date filter shaped as a window -- a day-level comparison with the batch -- selects
    a batch's rows by business date: an as-of pair (``beg <= D AND end > D``), an upper
    bound alone, a NULL check, a cutoff on a fixed literal and a period of the batch (its
    year, quarter or month) do not. A filter from a packet built before shapes were
    published counts as a window.
    """
    at, time = "summary.refresh.time", document["summary"]["refresh"]["time"]
    inputs = packet["inputs"]
    dated = [f"{item['table']}.{f['column']}：{_plain(f['expression'])}"
             for item in inputs for f in item["date_filters"]
             if f.get("shape", DATE_WINDOW) == DATE_WINDOW]
    if time == "incremental" and inputs and not dated and all(i["full_snapshot"] for i in inputs):
        tables = "、".join(item["table"] for item in inputs)
        return [result("time", "fail", at, (
            f"写了 incremental，但上游 {tables} 都按单一分区取全量快照，且没有按业务日期筛选："
            "每个分区是一份全量，按增量把多个分区相加会重复计数；改成 snapshot，"
            "并在 how_to_read 里写明只取一个分区。全量快照的依据是表名约定（调用方配置的 "
            "table_name_convention 判这些表名为 full）；若某张表并非每个分区一份全量，"
            "以实际为准并在审读里说明"))]
    if time == "snapshot" and dated:
        return [result("time", "warn", at, (
            f"写了 snapshot，但写入按批次日逐日筛选业务日期（{'；'.join(dated)}）；确认这张表是不是按日增量。"
            "整表按批次重算、只是用日期截取历史或取本期的，仍是 snapshot，"
            "不要只为消除这条提示改成 incremental"))]
    return [result("time", "pass", at)]


def check_inner_snapshot(document: dict, packet: dict) -> list[dict]:
    """The column said to tell apart several copies inside one partition; nothing without one.

    It is a column of the table other than its partitions (a failure). Warnings: the metadata
    marks no partition (it may only have left the mark out); ``many`` and ``how_to_read`` does
    not name the column; ``unknown`` and no open question asks about it.
    """
    summary = document["summary"]
    said = summary["refresh"].get("inner_snapshot")
    if not said:
        return []
    name, columns = said["column"], packet["target"]["columns"]
    partitions = {column["name"].casefold() for column in columns if column.get("partition")}

    def problem(status: str, message: str) -> list[dict]:
        return [result("time", status, INNER_SNAPSHOT, message)]

    if name.casefold() not in {column["name"].casefold() for column in columns}:
        return problem("fail", f"目标表没有列 {name}；column 写区分各份快照的那一列")
    if name.casefold() in partitions:
        return problem("fail", (f"{name} 是物理分区列；inner_snapshot 说的是同一个分区里又叠了几份，"
                                "column 写分区里区分各份的普通列，没有就删掉 inner_snapshot"))
    if not partitions and packet["target"].get("metadata_source") == "schema":
        return problem("warn", ("元数据没有标出这张表的分区列；确认它有没有物理分区："
                                "没有分区就删掉 inner_snapshot，元数据漏标的保留"))
    if said["copies"] == "many" and not _names(summary["refresh"]["how_to_read"], name):
        return problem("warn", (f"写了一个分区里有多份快照，how_to_read 却没提 {name}；"
                                f"写明加总前先限定 {name} 的一个值，或按它分组"))
    if said["copies"] == "unknown" and not any(
        _names(question["text"], name) or name.casefold() in {str(a).casefold() for a in question.get("about") or []}
        for question in summary["questions"] if question["status"] == "open"
    ):
        return problem("warn", (f"copies 写了 unknown，却没有 open 的问题问到 {name}：问题已经回答的，按回答改 copies；没问过的，"
                                f"加一个问题：一个分区里 {name} 有几个取值，同一条记录（写明按哪几列认定）会不会在不同取值下重复"))
    return [result("time", "pass", INNER_SNAPSHOT)]


def _names(text: str, column: str) -> bool:
    """Whether a sentence names the column, not merely a longer name holding it."""
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(column)}(?![A-Za-z0-9_])", text, re.IGNORECASE) is not None
