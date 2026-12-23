"""The few lines a person reads for one ``catalog query`` answer.

Reads only the structured result ``query_catalog`` returns, so the text never says
anything the ``--json`` answer does not.
"""

from __future__ import annotations

from collections.abc import Mapping

from .catalog_overview import data_items, data_label, identifier_items
from .catalog_scopes import SCOPE_KIND_TEXT
from .catalog_values import value_lines
from .catalog_view import (
    BINDING_TEXT,
    FREE_TEXT,
    CATEGORIES,
    CONSTRAINT_KINDS,
    CONFIDENCE_TEXT,
    GRAIN_SOURCE_TEXT,
    KIND_TEXT,
    REPRESENTATION_KINDS,
    TABLE_STATUS_TEXT,
    TIME_TEXT,
    code_value_text,
    replaced_text,
    scope_by_text,
    lookup_text,
    status_text,
    translation_text,
    via_text,
)
from .report_context import column_report_lines, report_head_lines, report_lines

REP_KIND_TEXT = dict(REPRESENTATION_KINDS)
CATEGORY_TEXT = dict(CATEGORIES)
CONSTRAINT_TEXT = dict(CONSTRAINT_KINDS)
LOOKUP_ROLE_TEXT = {
    "code_column": "码列",
    "meaning_columns": "含义列",
    "key_column": "代理键列",
    "filter": "筛选列",
    "valid_from": "有效期起",
    "valid_to": "有效期止",
}


def render_query_text(result: Mapping) -> str:
    query, matches = result["query"], result["matches"]
    if not matches:
        text = f"无匹配：{query['kind']} {query['term']!r}"
        if result.get("candidates"):
            text += f"；有几张表叫这个名字，带上库名再查：{'、'.join(result['candidates'])}"
        elif query["kind"] == "readers":
            text += "——目录里没有这张表，血缘证据里也没有目录表读它（用 query 没找到，不等于没人读）"
        if result.get("nearest"):
            text += "\n最像的是（只是建议，没有替你查）：" + "、".join(
                f"{n['name']}（{n['id']}）" if n["name"] != n["id"] else n["id"] for n in result["nearest"])
        return text + "\n"
    head = ""
    resolved = result.get("resolved")
    if resolved:
        head = (f"（{query['term']!r} 原样查不到，按 {resolved['term']} 查到）\n" if resolved["how"] == "prefix"
                else f"（{query['term']!r} 原样查不到，按列名 {resolved['term']} 查到绑定在这一列上的对象）\n")
    render = {
        "concept": _concept,
        "table": _table,
        "column": _column,
        "identifier": _identifier,
        "attribute": _attribute,
        "related": _related,
        "carriers": _carriers,
        "scope": _scope,
        "readers": _readers,
        "value": value_lines,
    }[query["kind"]]
    return head + "\n\n".join("\n".join(render(match)) for match in matches) + "\n"


def _names(items, key: str = "name") -> str:
    return "、".join(str(item[key]) for item in items) or "（无）"


def _concept(match: Mapping) -> list[str]:
    identifiers = "、".join(
        f"{i['name']} {i['id']}" + ("（主）" if i["primary"] else "") for i in match["identifiers"]
    )
    lines = [
        f"{match['name']} {match['id']} · {KIND_TEXT[match['kind']]} · "
        f"{match['domain']['name']} · {status_text(match)}",
        *_replaced(match),
        *_overview(match["overview"]),
        f"  标识符：{identifiers or '（无）'}",
        f"  属性：{_names(match['attributes'])}",
    ]
    if match["states"]:
        lines.append(f"  状态：{'、'.join(match['states'])}")
    tables = "、".join(f"{t['table']}（{REP_KIND_TEXT[t['kind']]}）" for t in match["tables"])
    return lines + [f"  表：{tables or '（无）'}", f"  页面：{match['page']}"]


def _replaced(match: Mapping) -> list[str]:
    says = replaced_text(match)
    return [f"  {says}"] if says else []


def _overview(overview: Mapping) -> list[str]:
    """是什么 / 怎么认出来 / 数据在哪 (记录在 for an event), as the concept page opens."""
    fields = (
        ("是什么", overview["what"] or "（目录未写定义）"),
        ("怎么认出来", "；".join(identifier_items(overview))),
        (data_label(overview), "；".join(data_items(overview, str))),
    )
    return [f"  {label}：{text}" for label, text in fields if text]


def _grain(match: Mapping) -> str:
    grain = match["grain"]
    parts = " + ".join([*grain["identifiers"], *grain["extra"]]) or "未声明"
    text = f"  粒度：{parts}（{GRAIN_SOURCE_TEXT[grain['source']]}）"
    proof = (match.get("evidence") or {}).get("grain_proof")
    if proof:
        text += f"；血缘{CONFIDENCE_TEXT[proof['confidence']]} {', '.join(proof['keys']) or '无键'}"
    return text


def _sources(match: Mapping) -> list[str]:
    """The code sets whose values the table holds, each with how it is looked up."""
    return [
        f"  - {code_set['name']} {code_set['id']}：{_lookup(code_set, match['table'])}"
        for code_set in match.get("code_sets") or []
    ]


def _lookup(code_set: Mapping, table: str | None = None) -> str:
    """How a code set in an answer is looked up, or 目录列出取值 when it lists its values."""
    if "code_column" not in code_set:
        keys = "、".join(f"{k['key']}→{k['value']}={k['meaning']}" for k in code_set.get("keys") or [])
        return "目录列出取值" + (f"；代理键 {keys}" if keys else "")
    return lookup_text({**code_set, "table": table or code_set.get("table")})


def _table(match: Mapping) -> list[str]:
    if match.get("kind") == "report":
        lines = [f"{match['table']} · 报表 · {TABLE_STATUS_TEXT[match['table_status']]}",
                 *(f"  {line}" for line in (*report_head_lines(match), *report_lines(match)))]
        return lines + (["  本表也是码值来源：", *_sources(match)] if match.get("code_sets") else [])
    if "concept" not in match:
        count = len(match["code_sets"])
        return [f"{match['table']} · 码值来源（{count} 个码值集）", *_sources(match)]
    lines = [
        f"{match['table']} · {match['concept']['name']} {match['concept']['id']} · "
        f"{REP_KIND_TEXT[match['kind']]} · {TABLE_STATUS_TEXT[match['table_status']]}",
        _grain(match),
        f"  时间语义：{TIME_TEXT[match['time']]}"
        + (f"；{match['usage']}" if match.get("usage") else ""),
    ]
    if match.get("refresh"):
        lines.append(f"  刷新：{match['refresh']}")
    evidence = match.get("evidence") or {}
    about = [
        f"{label} {text}"
        for label, text in (("表注释", evidence.get("table_comment")), ("备注", match.get("notes")))
        if text
    ]
    if about:
        lines.append(f"  说明：{'；'.join(about)}")
    lines.append(f"  记录范围：{'；'.join(match['scope']) or '全部'}")
    lines += [_rule_text(rule) for rule in match.get("constraints") or []]
    facts = [
        f"{label}：{'、'.join(evidence[key])}"
        for key, label in (
            ("producing_tasks", "生产任务"),
            ("refresh", "调度"),
            ("upstream_tables", "上游"),
            ("downstream_tables", "下游"),
        )
        if evidence.get(key)
    ]
    if facts:
        lines.append("  " + "；".join(facts))
    lines += [f"  {line}" for line in report_lines(match)]
    lines += [f"  - {_column_text(column)}" for column in match["columns"]]
    if match.get("code_sets"):
        lines += ["  本表也是码值来源：", *_sources(match)]
    return lines


def _column_text(column: Mapping, show_type: bool = True) -> str:
    """One column's line; ``show_type=False`` where the attribute's line above already
    gives its type (``query attribute``)."""
    text = f"{column['column']} → {BINDING_TEXT[column['to']]}"
    if column.get("ref"):
        text += f" {column['ref_name']} {column['ref']}"
    if column["to"] == "foreign_attribute":
        other = column["concept"] if column.get("other_instance") else None
        text += f" of {column['concept']['name']}" + via_text(column["via"], other)
    elif column.get("concept"):
        text += f"（概念 {column['concept']['name']}）"
    if column.get("self_reference"):
        relations = "、".join(f"{r['name']} {r['id']}" for r in column["self_relations"])
        text += f"（自关联：{relations}）"
    if column.get("code_map"):
        text += "（码值 " + ", ".join(f"{k}→{v}" for k, v in column["code_map"].items()) + "）"
    text += translation_text([c["name"] for c in column.get("code_sets") or []], column) or ""
    if show_type and column.get("type"):
        text += f"；类型 {column['type']}"
    evidence = column.get("evidence") or {}
    if column.get("derivation"):
        text += f"；口径 {column['derivation']}"
    elif evidence.get("expression"):
        text += f"；血缘 {evidence['expression']}"
    if evidence.get("declared_only"):
        text += "；元数据有、语料未用"
    return text


def _column(match: Mapping) -> list[str]:
    where = f"{match['table']}.{match['column']}"
    if "to" not in match and "report" in match:
        return [f"{where} 是报表的列", *(f"  {line}" for line in column_report_lines(match["report"]))]
    if "to" not in match and "code_sets" in match:
        roles = "；".join(
            f"{c['name']} {c['id']} 的{LOOKUP_ROLE_TEXT[c['role']]}" for c in match["code_sets"]
        )
        return [f"{where} 是码值表的列：{roles}", *_sources(match)]
    if "spelling_of" in match:
        spelled = match["spelling_of"]
        return [f"{where} 是标识符 {spelled['name']} {spelled['id']} 的物理拼写（目录未绑定此列）"]
    head = f"{match['table']}.{_column_text(match)}"
    sources = (match.get("evidence") or {}).get("sources")
    lines = [head] + ([f"  血缘来源：{'、'.join(sources)}"] if sources else [])
    lines += [f"  {line}" for line in column_report_lines(match.get("report") or {})]
    return lines + [
        f"  - {code_set['name']} {code_set['id']}：{_lookup(code_set)}"
        for code_set in match.get("code_sets") or []
    ]


def _identifier(match: Mapping) -> list[str]:
    scope = match["scope"]
    scope_text = "全局" if scope == "global" else _scope_text(scope)
    spellings = "、".join(
        (f"{s['table']}.{s['column']}" if s.get("table") else s["column"])
        + ("（是否同一套编码未确认）" if s.get("codes_unconfirmed") else "") for s in match["spellings"]
    )
    bound = "、".join(f"{b['table']}.{b['column']}" for b in match["bound_columns"])
    return [
        f"{match['name']} {match['id']} · 识别 {match['identifies']['name']} · {scope_text}",
        f"  物理拼写：{spellings or '（无）'}",
        f"  绑定列：{bound or '（无）'}",
    ]


def _scope_text(scope: Mapping) -> str:
    per, by = "、".join(scope.get("per") or []), scope_by_text(scope)
    if not by:
        return f"每个 {per} 内唯一"
    return (f"每个 {per} 内、" if per else "") + f"按 {by} 的每个取值唯一"


def _attribute(match: Mapping) -> list[str]:
    kind = " / ".join(str(match[key]) for key in ("type", "unit") if match.get(key))
    lines = [
        f"{match['name']} {match['id']} · {match['concept']['name']} · "
        f"{CATEGORY_TEXT[match['category']]} · {kind}",
        *_replaced(match),
        f"  {match.get('definition') or '（目录未写定义）'}",
    ]
    if match.get("free_text"):
        lines.append(f"  {FREE_TEXT}")
    if match.get("code_set"):
        lines += _codes_line("码值", match["code_set"])
    for code_set in match.get("code_sets") or []:
        lines += _codes_line(f"码值（{code_set['name']} {code_set['id']}）", code_set)
    if match.get("derivation"):
        lines.append(f"  口径：{match['derivation']}")
    if match.get("notes"):
        notes = match["notes"]
        lines.append(f"  备注：{'；'.join(notes) if isinstance(notes, list) else notes}")
    return lines + [f"  - {c['table']}.{_column_text(c, show_type=False)}" for c in match["columns"]]


def _codes_line(label: str, code_set: Mapping) -> list[str]:
    """``  码值：1=…；查 …`` -- no line when the set neither lists nor looks up a value."""
    parts = [code_value_text(v) for v in code_set["values"]]
    if "code_column" in code_set:
        parts.append(_lookup(code_set))
    return [f"  {label}：{'；'.join(parts)}"] if parts else []


def _joins(item: Mapping) -> str:
    """``（2 次连接）``, then the JOINs inside producing tasks, counted apart; without a JOIN
    between catalog tables, the tables holding both ends and the citations."""
    source = [f"生产任务内连接 {item['source_joins']} 次"] if item.get("source_joins") else []
    if item["joins"]:
        return "（" + "；".join([f"{item['joins']} 次连接", *source]) + "）"
    parts = ["0 次连接"] if item["joins"] == 0 else []
    parts += source
    if item.get("carried_together"):
        parts.append("同表携带：" + "、".join(item["carried_together"]))
    if item.get("evidence"):
        parts.append("目录证据：" + "；".join(item["evidence"]))
    return f"（{'；'.join(parts)}）" if parts else ""


def _related(match: Mapping) -> list[str]:
    lines = [f"{match['concept']['name']} {match['concept']['id']} 的一跳邻居"]
    if match.get("player"):
        lines.append(f"  承担者：{match['player']['name']}")
    relations = "；".join(r["reading"] + _joins(r) for r in match["relations"])
    lines.append(f"  关系：{relations or '（无）'}")
    if "participants" in match:
        parts = "、".join(
            f"{p['concept']['name']}（{p['role_name']}）{_joins(p)}" for p in match["participants"]
        )
        lines.append(f"  参与者：{parts or '（无）'}")
    events = "、".join(
        f"{e['event']['name']}（{e['role_name']}）{_joins(e)}" for e in match["events"]
    )
    lines.append(f"  参与的事件：{events or '（无）'}")
    lines.append(f"  角色：{_names(match['roles'])}")
    lines.append(f"  表：{_names(match['tables'], 'table')}")
    carriers = "、".join(f"{t['table']}（{t['concept']['name']}）" for t in match["carriers"])
    lines.append(f"  带本概念标识的表：{carriers or '（无）'}")
    return lines


def _carriers(match: Mapping) -> list[str]:
    concept = match["concept"]
    if not match["identifiers"]:
        player = match.get("player")
        where = f"，见承担者 {player['name']} {player['id']}" if player else ""
        kind = "角色" if player else "本概念"
        return [f"{concept['name']} {concept['id']}：{kind}没有自己的标识符{where}"]
    identifiers = "、".join(f"{i['name']} {i['id']}" for i in match["identifiers"])
    lines = [f"带 {concept['name']} {concept['id']} 标识的表（{identifiers}）"]
    for table in match["tables"]:
        columns = "；".join(_carrier_column(c) for c in table["columns"])
        lines.append(f"  - {table['table']}（{table['concept']['name']}）：{columns}")
    return lines if match["tables"] else [*lines, "  （没有表绑定这些标识符）"]


def _rule_text(rule: Mapping) -> str:
    return f"  规则：{rule['id']}（{CONSTRAINT_TEXT[rule['kind']]}）{rule['expression']}"


def _scope(match: Mapping) -> list[str]:
    usage = f"；{match['usage']}" if match.get("usage") else ""
    lines = [
        f"{match['table']} · {match['concept']['name']} {match['concept']['id']} · "
        f"{TIME_TEXT[match['time']]}{usage}"
    ]
    for item in match["scope"]:
        kinds = "、".join(SCOPE_KIND_TEXT[kind] for kind in item["kinds"])
        lines.append(f"  - {kinds}：{item['line']}")
    return lines + [_rule_text(rule) for rule in match["constraints"]]


def _carrier_column(column: Mapping) -> str:
    text = f"{column['column']} → {BINDING_TEXT[column['to']]} {column['identifier']['name']}"
    return text + ("（自关联）" if column.get("self_reference") else "")


def _reader_text(reader: Mapping) -> str:
    text = f"{reader['table']}（{reader['concept']['name']}）"
    if reader.get("via"):
        text += f"，经 {reader['via']}"
    if reader["metrics"]:
        text += "；度量在本表的指标：" + "、".join(f"{m['name']}（{m['id']}）" for m in reader["metrics"])
    return text


def _readers(match: Mapping) -> list[str]:
    where = "它本身是目录表" if match["in_catalog"] else "它本身不在目录里"
    lines = [f"读 {match['table']} 的目录表（{where}）"]
    if match.get("lineage") is False:
        return lines + ["  目录没有血缘证据：答不了谁读它"]
    lines.append(f"  直接读：{len(match['readers'])} 张" if match["readers"] else "  直接读：血缘证据里没有目录表读它")
    lines += [f"  - {_reader_text(reader)}" for reader in match["readers"]]
    if match["further"]:
        lines.append(f"  再往下（读上面这些表的目录表）：{len(match['further'])} 张")
        lines += [f"  - {_reader_text(reader)}" for reader in match["further"]]
    if match.get("outside_catalog"):
        lines.append(f"  目录外读它的表：{'、'.join(match['outside_catalog'])}")
    return lines
