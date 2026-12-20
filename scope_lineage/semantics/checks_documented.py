"""Cross checks 12-13: what the material already says, passed on to the reader.

- 12 ``documented_meaning`` -- a value whose meaning a column comment spells out, or
  the glossary confirms, is not a question (fail); a distinctive qualifier of the upstream -- 增值税, 手续费, 测试, or
  a term the caller's domain profile adds --
  that the target's own comments drop must reach the summary or the columns it affects
  (warn);
- 13 ``header_facts`` -- a lifecycle or data volume the script header states belongs in
  how the table is read (warn).
"""

from __future__ import annotations

import re
from functools import lru_cache

from .checks import confirmed_values, dictionary_values, result, source_comments
from .checks_meaning import ASIDE
from .comment_values import listed_labels, value_labels
from .names import bare_table

# 12 ------------------------------------------------------------------ documented meaning

# Qualifiers that change what a number or a row means. Kept short and generic on purpose:
# every term here is one a reader would misread the table without, in any business. A
# business's own qualifiers come from the caller (``semantic validate --domain-profile``)
# and are added to these through ``terms``.
QUALIFIER_TERMS = ("增值税", "税", "手续费", "测试")
PENDING = "待确认"

# A Chinese term counts where it reads as a qualifier: the character after it is no Chinese
# character, or one that makes it one (签约税后收入, 收入税率, 手续费金额, 测试客户,
# 增值税发票); or the character before it does (含税总金额, 剔税额). So 纳税人识别号,
# 税务登记号, 税号 and 测试结果 are not read as qualified by 税 or 测试. A latin term (from
# a profile) matches as a whole word, case-insensitively.
_CJK = "\u4e00-\u9fff"
_QUALIFIER_BEFORE = "含扣除免去计减剔退"
_QUALIFIER_AFTER = "前后额率费金款价收支发票数用客户账订单环标"


def check_documented_meaning(
    document: dict, packet: dict, terms: tuple[str, ...] = QUALIFIER_TERMS
) -> list[dict]:
    """No 待确认 for a value a comment explains or the glossary confirms; upstream
    qualifiers reach the page."""
    sql = "\n".join(task["sql"] or "" for task in packet["tasks"])
    results = []
    for ci, column in enumerate(document["columns"]):
        comments = _comments(packet, column["column"])
        confirmed = confirmed_values(packet, column["column"])
        dictionary = dictionary_values(packet, column["column"])
        for vi, code in enumerate(column.get("code_values") or []):
            if code.get("unconfirmed") or _says_pending(code["meaning"]):
                at = f"columns[{ci}].code_values[{vi}]"
                found = _confirmed(at, code, confirmed) or _documented(at, code, comments, sql)
                if found["status"] == "pass":
                    found = _in_dictionary(at, code, dictionary) or found
                results.append(found)
    return results + _qualifiers(document, packet, terms)


def _says_pending(meaning: str) -> bool:
    """The meaning itself is 待确认: it starts so once asides and punctuation are dropped.

    「已实名（是否含历史补录待确认）」 or 「已实名，补录是否计入待确认」 states a meaning and
    leaves something else open; 「待确认」 and 「待确认（猜测：已实名）」 leave the meaning open.
    """
    return _LEADING_MARKS.sub("", ASIDE.sub("", meaning)).startswith(PENDING)


_LEADING_MARKS = re.compile(r"^[\W_]+")


def _comments(packet: dict, name: str) -> list[str]:
    target = [c["comment"] for c in packet["target"]["columns"] if c["name"] == name and c["comment"]]
    return target + [comment for _, comment in source_comments(packet, name)]


def _documented(at: str, code: dict, comments: list[str], sql: str) -> dict:
    value = str(code["value"]).strip()
    for comment in comments:
        label = value_labels(comment).get(value)
        if label is None and value in listed_labels(comment) and _quoted_in(value, sql):
            label = value
        if label and PENDING in label and not code.get("unconfirmed"):
            break  # the state is literally 待确认, and the document says so
        if label:
            return result("documented_meaning", "fail", at, (
                f"码值 {value!r} 标成了待确认，但注释已写明它的含义：「{comment}」"
                f"（{value} = {label}）；meaning 写「{label}」，sources 写 comment，去掉 "
                "unconfirmed，并删掉就此提的问题"))
    return result("documented_meaning", "pass", at)


def _confirmed(at: str, code: dict, confirmed: dict[str, str]) -> dict | None:
    """The failure for a value the glossary already answers; None when it does not.

    A confirmed meaning that is itself 待确认 (a state of that name) may be written as it
    stands, the same exception a comment gets.
    """
    value = str(code["value"]).strip()
    meaning = confirmed.get(value)
    if meaning is None or (PENDING in meaning and not code.get("unconfirmed")):
        return None
    return result("documented_meaning", "fail", at, (
        f"码值 {value!r} 标成了待确认，但字典已确认它的含义（{value} = {meaning}）；"
        f"meaning 写「{meaning}」，sources 写 confirmed，去掉 unconfirmed，并删掉就此提的问题"))


def _in_dictionary(at: str, code: dict, dictionary: dict[str, str]) -> dict | None:
    """A warning for a value the code dictionary explains; None when it does not.

    A warning, not a failure: the binding is the tool's reading of the dictionary by
    shared values, not the owner's word on this column.
    """
    value = str(code["value"]).strip()
    meaning = dictionary.get(value)
    if not meaning or PENDING in meaning:
        return None
    return result("documented_meaning", "warn", at, (
        f"码值 {value!r} 标成了待确认，但码值字典给出了含义（{value} = {meaning}）；"
        f"采用就 meaning 写「{meaning}」、sources 写 dictionary、去掉 unconfirmed；"
        "不采用就在 watch 写明理由"))


def _quoted_in(value: str, sql: str) -> bool:
    return f"'{value}'" in sql or f'"{value}"' in sql


def _qualifiers(document: dict, packet: dict, terms: tuple[str, ...]) -> list[dict]:
    """One item per qualifier of a main input, then one per qualifier of the source columns."""
    target = packet["target"]
    known = "\n".join([target["comment"] or ""] + [c["comment"] or "" for c in target["columns"]])
    everything = _column_text(document, document["columns"])
    results = [
        _qualifier("summary.what", term, f"上游主表 {table}", comment, term in everything,
                   "summary.what（或相关列的 meaning / derivation）")
        for table, comment in _main_comments(document, packet)
        for term in _distinct_terms(comment, terms, known)
    ]
    found = _source_terms(document, packet, terms, known)
    return results + [_column_qualifier(document, term, hits) for term, hits in found.items()]


def _source_terms(document: dict, packet: dict, terms: tuple[str, ...], known: str) -> dict:
    """``term -> [(column index, source column, comment)]``, one entry per target column."""
    found: dict[str, list[tuple[int, str, str]]] = {}
    for ci, column in enumerate(document["columns"]):
        for source, comment in source_comments(packet, column["column"]):
            for term in _distinct_terms(comment, terms, known):
                hits = found.setdefault(term, [])
                if not hits or hits[-1][0] != ci:
                    hits.append((ci, source, comment))
    return found


def _column_qualifier(document: dict, term: str, hits: list[tuple[int, str, str]]) -> dict:
    columns = [document["columns"][ci] for ci, _, _ in hits]
    names = "、".join(column["column"] for column in columns[:6])
    names += f" 等 {len(columns)} 列" if len(columns) > 6 else ""
    first, source, comment = hits[0]
    return _qualifier(f"columns[{first}]", term, f"来源列 {source}", comment,
                      term in _column_text(document, columns),
                      f"列 {names} 的 meaning 或 derivation（或 summary.what）")


def _main_comments(document: dict, packet: dict) -> list[tuple[str, str]]:
    """``(table, comment)`` of each main input: the packet's driving ones and the document's."""
    main = {bare_table(item["table"]) for item in document["summary"]["upstream"] if item["role"] == "main"}
    return [
        (item["table"], item["comment"])
        for item in packet["inputs"]
        if item["comment"] and (item["driving"] or item["table"] in main)
    ]


def _distinct_terms(comment: str, terms: tuple[str, ...], known: str) -> list[str]:
    """The terms in ``comment`` the target's comments lack."""
    stated = set(qualifier_hits(known, terms))
    return [term for term in qualifier_hits(comment, terms) if term not in stated]


def qualifier_hits(text: str, terms: tuple[str, ...]) -> list[str]:
    """The terms that qualify ``text``, in ``terms`` order; a term inside a longer one
    that also hits is counted once, as the longer one."""
    found = [term for term in dict.fromkeys(terms) if _term_pattern(term).search(text or "")]
    return [term for term in found if not any(term != other and term in other for other in found)]


@lru_cache(maxsize=256)
def _term_pattern(term: str) -> re.Pattern:
    if term.isascii():
        return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE)
    return re.compile(
        rf"(?<=[{_QUALIFIER_BEFORE}]){re.escape(term)}"
        rf"|{re.escape(term)}(?:(?![{_CJK}])|(?=[{_QUALIFIER_AFTER}]))"
    )


def _column_text(document: dict, columns: list[dict]) -> str:
    parts = [document["summary"]["what"]]
    for column in columns:
        parts += [column["meaning"], column.get("derivation") or ""]
        parts += [branch["text"] for branch in column.get("branches") or []]
    return "\n".join(parts)


def _qualifier(at: str, term: str, where: str, comment: str, said: bool, place: str) -> dict:
    if said:
        return result("documented_meaning", "pass", at)
    return result("documented_meaning", "warn", at, (
        f"{where} 的注释带有限定「{term}」（「{comment}」），目标表的注释里没有；在 {place} "
        f"里写明「{term}」，不要把它写成一般口径"))


# 13 ------------------------------------------------------------------ header facts

_LIFECYCLE_SAID = re.compile(r"生命周期|lifecycle|保留[^。；;]{0,8}\d+天|永久保留|保留永久", re.IGNORECASE)
_VOLUME_SAID = re.compile(r"数据规模|数据量|量级")


def check_header_facts(document: dict, packet: dict) -> list[dict]:
    """A lifecycle or volume the SQL header states is in how_to_read or a watch.

    Not asked for when the header describes another table the task writes (``about``).
    """
    refresh, summary = document["summary"]["refresh"], document["summary"]
    texts = [refresh["how_to_read"], refresh.get("watch") or ""] + [w["text"] for w in summary["watch"]]
    said = re.sub(r"\s+", "", "\n".join(texts)).lower()
    stated: dict[tuple[str, str], str] = {}
    for task in packet["tasks"]:
        facts = task.get("header_facts") or {}
        if facts.get("about"):
            continue  # the header describes another table the task writes
        for key in ("lifecycle", "volume"):
            if facts.get(key):
                stated.setdefault((key, facts[key]), task["name"])
    at = "summary.refresh.how_to_read"
    results = []
    for (key, value), task in stated.items():
        pattern = _LIFECYCLE_SAID if key == "lifecycle" else _VOLUME_SAID
        if value.lower() in said or pattern.search(said):
            results.append(result("header_facts", "pass", at))
        else:
            results.append(result("header_facts", "warn", at, _header_hint(key, value, task)))
    return results


def _header_hint(key: str, value: str, task: str) -> str:
    if key == "volume":
        return (f"任务 {task} 的 SQL 头注释写明数据规模 {value}；在 summary.refresh.how_to_read 或"
                f"一条 summary.watch 里写明量级（约 {value}），方便读者估算取数代价")
    keep = "分区永久保留，历史日期都能取到" if value in ("永久", "永远") else (
        f"分区只保留最近 {value}，更早的日期取不到")
    return (f"任务 {task} 的 SQL 头注释写明生命周期 {value}；在 summary.refresh.how_to_read 或"
            f"一条 summary.watch 里写明{keep}")
