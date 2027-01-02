"""One concept page (``concepts/<slug>.md``): an overview, then the seven things in full.

The page opens with 一页纸概览 (``catalog_overview``): what the concept is, how it is told
apart, where its data lives and what it is tied to, in plain Chinese and names only. The
detail follows as 附录, sections A1-A7:

1. 定义与身份 -- what it is, how it is told apart (identifiers, states, synonyms);
2. 数据清单 -- which tables carry it, grouped by how they carry it;
3. 带本概念标识的表 -- every table, of any concept, holding one of its identifiers: where
   a question about the concept can be joined in, even with no table of its own;
4. 属性 -- its business attributes, each with the table columns that hold it, its code
   values or where they are looked up, and the order a column's code sets are consulted;
5. 关系 -- relations, the events it takes part in, the roles it plays or is;
6. 约束 -- the rules on it, by kind;
7. 治理缺口 -- what the catalog still lacks and where the corpus disagrees.

The page reads the built ``ontology-json/3`` document only. Evidence merged by
``catalog build --lineage/--tables`` is shown beside the catalog's claim and labelled
「血缘」 so it is never mistaken for one; without evidence those cells say 「—」.
"""

from __future__ import annotations

from collections.abc import Mapping

from .catalog_gaps import concept_gaps, conflict_text, share_text
from .catalog_observed import grain_note, relation_check_lines
from .catalog_overview import concept_overview, overview_lines
from .catalog_scopes import constraint_tables
from .catalog_view import (
    BINDING_TEXT,
    CATEGORIES,
    CONFIDENCE_TEXT,
    GRAIN_SOURCE_TEXT,
    KIND_TEXT,
    MAPPING_TEXT,
    REPRESENTATION_KINDS,
    STRENGTH_TEXT,
    TABLE_STATUS_TEXT,
    CatalogView,
    FREE_TEXT,
    code_value_text,
    scope_by_text,
    concept_filename,
    lookup_text,
    reads_both_ways,
    status_text,
    time_text,
    translation_text,
    via_text,
    variant_lines,
    variant_refs,
)
from .catalog_view import CONSTRAINT_KINDS as _CONSTRAINT_KINDS
from .catalog_view import RELATION_KIND_TEXT as _RELATION_KIND_TEXT
from .markdown_text import cell, expr_span

NONE = "—"
CONSTRAINT_TEXT = dict(_CONSTRAINT_KINDS)
PARTICIPANT_TEXT = {"one": "一个", "many": "多个"}
SECTION_TITLES = (
    "定义与身份",
    "数据清单",
    "带本概念标识的表",
    "属性",
    "关系",
    "约束",
    "治理缺口",
)


def render_concept_page(view: CatalogView, concept_id: str) -> str:
    concept = view.concepts[concept_id]
    domain = view.domains.get(concept["domain"]) or {}
    overview = concept_overview(view, concept_id)
    lines = [
        f"# {concept['name']}",
        "",
        f"{KIND_TEXT[concept['kind']]} · [{domain.get('name', concept['domain'])}](../index.md)"
        f" · 本页 {overview['drafted_percent']}% 草拟、已确认的条目标 ✓",
        "",
        "## 一页纸概览",
        "",
        *overview_lines(overview, view.semantic_page),
        "",
        "## 附录",
    ]
    sections = (
        _identity,
        _inventory,
        _carriers,
        _attributes,
        _relations,
        _constraints,
        _gaps,
    )
    for number, (title, section) in enumerate(zip(SECTION_TITLES, sections), start=1):
        lines += ["", f"### A{number} {title}", "", *section(view, concept)]
    return "\n".join(lines) + "\n"


def link(view: CatalogView, concept_id: str) -> str:
    if concept_id not in view.concepts:
        return expr_span(concept_id)
    return f"[{view.name(concept_id)}]({concept_filename(concept_id)})"


def table_row(*cells) -> str:
    return "| " + " | ".join(cells) + " |"


def table_head(*names) -> list[str]:
    return [table_row(*names), table_row(*(["---"] * len(names)))]


# ----------------------------------------------------------- 1. 定义与身份


def _identity(view: CatalogView, concept: dict) -> list[str]:
    lines = [cell(concept.get("definition") or "（目录未写定义）"), ""]
    lines += table_head("项", "内容")
    lines.append(table_row("编号", expr_span(concept["id"])))
    lines.append(table_row("种类", KIND_TEXT[concept["kind"]]))
    lines.append(table_row("状态", status_text(concept) + _successor(view, concept)))
    lines.append(table_row("同义词", cell("、".join(concept["synonyms"])) or NONE))
    primary = concept.get("primary_identifier")
    if primary:
        lines.append(table_row("主标识符", f"{view.name(primary)} {expr_span(primary)}"))
    lines += _kind_rows(view, concept)
    lines += _identifier_table(view, concept)
    lines += _state_machine(view, concept)
    return lines


def _kind_rows(view: CatalogView, concept: dict) -> list[str]:
    rows = []
    if concept.get("occurred_at"):
        rows.append(
            table_row(
                "发生时间",
                f"{view.name(concept['occurred_at'])} {expr_span(concept['occurred_at'])}",
            )
        )
    for participant in concept.get("participants") or []:
        count = PARTICIPANT_TEXT[participant["cardinality"]]
        rows.append(
            table_row(
                f"参与者 {cell(participant['role_name'])}",
                f"{link(view, participant['concept'])}（{count}）",
            )
        )
    if concept.get("player"):
        rows.append(table_row("承担者", link(view, concept["player"])))
        rows.append(table_row("语境", view.name(concept["context"])))
        rows.append(table_row("成立条件", cell(concept["condition"])))
    return rows


def _identifier_table(view: CatalogView, concept: dict) -> list[str]:
    identifiers = view.identifiers_of(concept["id"])
    if not identifiers:
        return ["", "#### 标识符", "", "（目录未登记标识符）"]
    lines = ["", "#### 标识符", ""]
    lines += table_head("标识符", "产生条件", "唯一范围", "物理拼写", "对照", "状态")
    for identifier in identifiers:
        primary = "（主）" if identifier["id"] == concept.get("primary_identifier") else ""
        lines.append(
            table_row(
                f"{identifier['name']} {expr_span(identifier['id'])}{primary}",
                arises_text(view, identifier),
                scope_text(view, identifier),
                spellings_text(identifier),
                mappings_text(view, identifier),
                status_text(identifier),
            )
        )
    return lines


def arises_text(view: CatalogView, identifier: dict) -> str:
    arises = identifier.get("arises_when")
    if not arises:
        return "始终"
    state = f"（状态：{view.state_name(arises['state'])}）" if arises.get("state") else ""
    return cell(arises["condition"]) + state


def scope_text(view: CatalogView, identifier: dict) -> str:
    scope = identifier["scope"]
    if scope == "global":
        return "全局"
    per = "、".join(view.name(item) for item in scope.get("per") or [])
    by = scope_by_text(scope)
    if not by:
        return "每个" + per + "内唯一"
    return (f"每个{per}内、" if per else "") + f"按 {by} 的每个取值唯一"


def spellings_text(identifier: dict) -> str:
    return (
        "；".join(
            expr_span(f"{s['table']}.{s['column']}" if s.get("table") else s["column"])
            + ("（是否同一套编码未确认）" if s.get("codes_unconfirmed") else "")
            for s in identifier["spellings"]
        )
        or NONE
    )


def mappings_text(view: CatalogView, identifier: dict) -> str:
    parts = []
    for mapping in identifier["maps_to"]:
        via = "、".join(expr_span(table) for table in mapping["via"])
        text = f"{view.name(mapping['identifier'])} {MAPPING_TEXT[mapping['cardinality']]}"
        parts.append(f"{text}，经 {via}" if via else text)
    return "；".join(parts) or NONE


def _state_machine(view: CatalogView, concept: dict) -> list[str]:
    states = concept.get("states")
    if not states:
        return []
    names = {item["value"]: item["name"] for item in states["values"]}
    lines = [
        "",
        "#### 状态机",
        "",
        f"状态属性：{view.name(states['attribute'])} {expr_span(states['attribute'])}",
        "",
    ]
    lines += table_head("值", "名称")
    lines += [table_row(expr_span(item["value"]), cell(item["name"])) for item in states["values"]]
    if states["transitions"]:
        lines += ["", *table_head("迁移事件", "从", "到")]
        lines += [
            table_row(
                link(view, t["event"]), names.get(t["from"], t["from"]), names.get(t["to"], t["to"])
            )
            for t in states["transitions"]
        ]
    return lines


# ------------------------------------------------------------- 2. 数据清单


def _inventory(view: CatalogView, concept: dict) -> list[str]:
    reps = view.representations_of(concept["id"])
    if not reps:
        return ["（目录未登记表现表）"]
    lines: list[str] = []
    for kind, label in REPRESENTATION_KINDS:
        group = [rep for rep in reps if rep["kind"] == kind]
        if not group:
            continue
        lines += [f"#### {label}", ""]
        lines += table_head(
            "表", "说明", "粒度", "时间语义", "更新频率", "记录范围", "生产任务", "表状态"
        )
        lines += [_rep_row(view, rep) for rep in group]
        lines += [*_lineage_lines(view, group), ""]
    return lines[:-1]


def _rep_row(view: CatalogView, rep: dict) -> str:
    evidence = view.rep_evidence(rep["table"])
    return table_row(
        linked_table(view, rep["table"]),
        _about_text(rep, evidence),
        grain_text(view, rep),
        time_text(rep),
        _refresh_text(rep, evidence),
        cell("；".join(rep["scope"])) or "全部",
        "、".join(evidence.get("producing_tasks") or []) or NONE,
        _table_status(rep),
    )


def _about_text(rep: dict, evidence: dict) -> str:
    """The table comment from its card and the catalog's own notes on the table."""
    parts = []
    if evidence.get("table_comment"):
        parts.append(f"表注释：{cell(evidence['table_comment'])}")
    if rep.get("notes"):
        parts.append(f"备注：{cell(rep['notes'])}")
    return "；".join(parts) or NONE


def linked_table(view: CatalogView, table: str) -> str:
    """The table's name, linked to its table-semantics page when one was rendered."""
    page = view.semantic_page(table)
    return f"[{expr_span(table)}]({page})" if page else expr_span(table)


def grain_text(view: CatalogView, rep: dict) -> str:
    grain = rep["grain"]
    parts = [view.name(i) for i in grain["identifiers"]] + [expr_span(c) for c in grain["extra"]]
    text = f"{' + '.join(parts) or '未声明'}（{GRAIN_SOURCE_TEXT[grain['source']]}）"
    proof = view.rep_evidence(rep["table"]).get("grain_proof")
    if proof:
        keys = "、".join(expr_span(k) for k in proof["keys"]) or "无键"
        text += f"；血缘{CONFIDENCE_TEXT[proof['confidence']]} {keys}"
    return text + grain_note(view, rep)


def _refresh_text(rep: dict, evidence: dict) -> str:
    parts = [cell(rep["refresh"])] if rep.get("refresh") else []
    if evidence.get("refresh"):
        parts.append("调度 " + "、".join(evidence["refresh"]))
    return "；".join(parts) or NONE


def _table_status(rep: dict) -> str:
    text = f"{TABLE_STATUS_TEXT[rep['table_status']]} · {status_text(rep)}"
    if rep.get("replaced_by"):
        text += f"；由 {expr_span(rep['replaced_by'])} 替代"
    return text


def _lineage_lines(view: CatalogView, reps: list[dict]) -> list[str]:
    lines = []
    for rep in reps:
        evidence = view.rep_evidence(rep["table"])
        hops = [
            f"{label} " + "、".join(expr_span(t) for t in evidence[key])
            for key, label in (("upstream_tables", "上游"), ("downstream_tables", "下游"))
            if evidence.get(key)
        ]
        if hops:
            lines.append(f"- {expr_span(rep['table'])} 血缘一跳：" + "；".join(hops))
    return ["", *lines] if lines else []


# -------------------------------------------------------- 3. 带本概念标识的表


def _carriers(view: CatalogView, concept: dict) -> list[str]:
    if concept["kind"] == "role" and not view.identifiers_of(concept["id"]):
        player = link(view, concept["player"])
        return [f"（角色没有自己的标识符，携带它的表见承担者{player}的这一节）"]
    carriers = view.carriers_of(concept["id"])
    if not carriers:
        return ["（没有表绑定本概念的标识符）"]
    lines = table_head("表", "表的概念", "列", "标识符", "方式")
    for rep, bindings in carriers:
        owner = "本概念" if rep["concept"] == concept["id"] else link(view, rep["concept"])
        for binding in bindings:
            lines.append(
                table_row(
                    expr_span(rep["table"]),
                    owner,
                    expr_span(binding["column"]),
                    f"{view.name(binding['ref'])} {expr_span(binding['ref'])}",
                    BINDING_TEXT[binding["to"]]
                    + ("（自关联）" if binding.get("self_reference") else ""),
                )
            )
    return lines


# ----------------------------------------------------------------- 4. 属性


def _attributes(view: CatalogView, concept: dict) -> list[str]:
    attributes = concept.get("attributes") or []
    if not attributes:
        return ["（目录未登记属性）"]
    lines: list[str] = []
    for category, label in CATEGORIES:
        group = [a for a in attributes if a["category"] == category]
        if not group:
            continue
        lines += [f"#### {label}", ""]
        lines += table_head("属性", "定义", "类型/单位", "码值", "所在表列", "加工口径", "状态")
        lines += [_attribute_row(view, attribute) for attribute in group] + [""]
    return lines[:-1]


def _attribute_row(view: CatalogView, attribute: dict) -> str:
    kind = " / ".join(cell(attribute[key]) for key in ("type", "unit") if attribute.get(key))
    return table_row(
        f"{attribute['name']} {expr_span(attribute['id'])}",
        cell(attribute.get("definition") or NONE),
        kind or NONE,
        codes_text(view, attribute),
        columns_text(view, attribute["id"]),
        derivation_text(view, attribute),
        status_text(attribute),
    )


def codes_text(view: CatalogView, attribute: dict) -> str:
    """The attribute's codes (rule R1). Several code sets are listed one after another,
    each after its name: they may be split by source or be one column's lookup order,
    and listing them side by side is true of both."""
    if attribute.get("free_text"):
        return FREE_TEXT
    code_sets = view.attribute_code_sets(attribute)
    if len(code_sets) == 1:
        return _set_codes_text(code_sets[0])
    return "；".join(f"{cell(s['name'])}：{_set_codes_text(s)}" for s in code_sets) or NONE


def _set_codes_text(code_set: dict) -> str:
    values = [values_text(code_set)] if code_set["values"] else []
    if code_set.get("lookup"):
        values.append(lookup_text(code_set["lookup"], code_cell))
    return "；".join(values) or NONE


def values_text(code_set: dict) -> str:
    """The values a code set lists, as a table cell: ``1=normal；9（停用）…``."""
    values = [
        cell(code_value_text(v)) + ("（停用）" if v["retired"] else "")
        for v in code_set["values"]
    ]
    return "；".join(values) or NONE


def code_cell(name: str) -> str:
    """A name or condition as a code span that is safe in a table cell."""
    return cell(expr_span(name))


def columns_text(view: CatalogView, ref: str) -> str:
    parts = []
    for rep, binding in view.bindings_of(ref):
        text = expr_span(f"{rep['table']}.{binding['column']}")
        if binding["to"] == "foreign_attribute":
            other = view.other_instance_concept(rep, binding)
            text += " 冗余" + via_text(expr_span(binding["via"]), other)
        if binding.get("code_map"):
            pairs = ", ".join(f"{cell(k)}→{cell(v)}" for k, v in binding["code_map"].items())
            text += f"（码值映射 {pairs}）"
        names = [code_set["name"] for code_set in view.translating(binding)]
        text += translation_text(names, binding, escape=cell) or ""
        if view.binding_evidence(rep["table"], binding["column"]).get("declared_only"):
            text += "（元数据有、语料未用）"
        parts.append(text)
    return "；".join(parts) or "（未落表）"


def derivation_text(view: CatalogView, attribute: dict) -> str:
    parts = [cell(attribute["derivation"])] if attribute.get("derivation") else []
    for rep, binding in view.bindings_of(attribute["id"]):
        column = expr_span(f"{rep['table']}.{binding['column']}")
        if binding.get("derivation"):
            parts.append(f"{column}：{cell(binding['derivation'])}")
            continue
        evidence = view.binding_evidence(rep["table"], binding["column"])
        if evidence.get("expression"):
            parts.append(f"{column} = {expr_span(evidence['expression'])}（血缘）")
    return "；".join(parts) or NONE


# ----------------------------------------------------------------- 5. 关系


def _relations(view: CatalogView, concept: dict) -> list[str]:
    concept_id = concept["id"]
    plain = [r for r in view.relations_of(concept_id) if r["kind"] != "participation"]
    lines = ["#### 关联、组成与泛化", ""]
    if plain:
        lines += table_head("关系", "种类", "读法", "对端", "基数", "证据连接", "状态")
        lines += [_relation_row(view, concept_id, relation) for relation in plain]
    else:
        lines.append("（无）")
    lines += _participations(view, concept)
    lines += _roles(view, concept)
    lines += relation_check_lines(view, view.relations_of(concept_id))
    return lines


def _relation_row(view: CatalogView, concept_id: str, relation: dict) -> str:
    other = relation["to"] if relation["from"] == concept_id else relation["from"]
    return table_row(
        f"{cell(relation['name'])} {expr_span(relation['id'])}",
        _RELATION_KIND_TEXT[relation["kind"]],
        reading_text(view, concept_id, relation),
        _self_text(view, concept_id, relation["id"]) if other == concept_id else link(view, other),
        f"{view.name(relation['from'])} {relation['cardinality']['from']} : "
        f"{view.name(relation['to'])} {relation['cardinality']['to']}",
        "；".join(
            part for part in (
                joins_text(view, relation["id"]), carrier_text(view, concept_id, relation),
                basis_text(view, relation),
            )
            if part
        ),
        status_text(relation),
    )


def carrier_text(view: CatalogView, concept_id: str, relation: Mapping) -> str:
    """What an association or composition rests on in the tables: the foreign identifier
    columns carrying it, or that there are none, or that an end has no table. Empty for a
    generalization and for a relation from a concept to itself (the far-end cell names its
    columns)."""
    if relation["kind"] not in ("association", "composition") or relation["from"] == relation["to"]:
        return ""
    other = relation["to"] if relation["from"] == concept_id else relation["from"]
    if not (view.representations_of(concept_id) and view.representations_of(other)):
        if view.relation_joins(relation["id"]) is None and view.lineage_checked():
            return ""  # the JOIN part already says 「一端无表现表」
        return "本概念没有表" if not view.representations_of(concept_id) else "对端概念没有表"
    columns = view.relation_carriers(relation)
    if not columns:
        return "两端之间没有外部标识列，关系只有定义里的说法"
    shown = "、".join(expr_span(c) for c in columns[:_CARRIERS_SHOWN])
    more = "等" if len(columns) > _CARRIERS_SHOWN else ""
    return f"承载列：{shown}{more}（{len(columns)} 个）"


_CARRIERS_SHOWN = 3


def _self_text(view: CatalogView, concept_id: str, relation_id: str) -> str:
    """The far end of a relation from the concept to itself, and the columns carrying it."""
    columns = "、".join(
        expr_span(c) for c in view.self_reference_columns(concept_id, relation_id)
    )
    return f"本概念（自关联，经 {columns}）" if columns else "本概念（自关联）"


def reading_text(view: CatalogView, concept_id: str, relation: dict) -> str:
    """The relation read from this concept's side: its inverse name when it is the target;
    a self relation with an inverse name reads both ways."""
    source, target = view.name(relation["from"]), view.name(relation["to"])
    if reads_both_ways(relation):
        return cell(
            f"{source} {relation['name']} {target} / {target} {relation['inverse_name']} {source}"
        )
    if relation["to"] == concept_id and relation.get("inverse_name"):
        return cell(f"{target} {relation['inverse_name']} {source}")
    return cell(f"{source} {relation['name']} {target}")


_LINK_TEXT = {"owner": "负责人确认", "corpus_sql": "本语料 SQL", "carried": "只有一端带对端标识",
              "inferred": "推断"}
_CARDINALITY_TEXT = {"owner": "负责人确认", "carried": "按外部标识方向推断", "inferred": "推断"}


def _checked_ends(pairs) -> list[tuple[str, Mapping, str]]:
    return [(pair[f"{end}_column"], pair["cardinality_check"], end)
            for pair in pairs if pair.get("cardinality_check") for end in ("from", "to")]


def basis_text(view: CatalogView, relation: Mapping) -> str:
    """``--table-profiles``: the relation's support told facet by facet -- link,
    cardinality, meaning -- so a JOIN never reads as proof of what the relation means."""
    basis = view.relation_basis(relation["id"])
    if not basis:
        return ""
    if basis["link"] == "platform_sql":
        joins = view.relation_platform_joins(relation["id"]) or {}
        link = f"平台 SQL {joins.get('tasks', 0)} 个任务"
    elif basis["link"] == "platform_outside":
        outside = view.relation_outside_joins(relation["id"]) or {"tasks": 0, "by_pair": []}
        tables = list(dict.fromkeys(p["outside_column"].rpartition(".")[0] for p in outside["by_pair"]))
        link = (f"平台 SQL {outside['tasks']} 个任务连到目录外的表（" + "、".join(map(expr_span, tables[:3]))
                + (f" 等 {len(tables)} 张" if len(tables) > 3 else "") + "，对端按列名认出）")
    else:
        link = _LINK_TEXT[basis["link"]]
    if basis["cardinality"] == "measured":
        measured = []
        pairs = (view.relation_platform_joins(relation["id"]) or {}).get("by_pair") or []
        joined = {column.rpartition(".")[0]: column.rpartition(".")[2]
                  for pair in pairs for column in (pair["from_column"], pair["to_column"])}
        for table, column in sorted(joined.items()):
            key = view.rep_evidence(table).get("key_uniqueness") or {}
            if key.get("columns") == [column] and key.get("status") == "unique" \
                    and key.get("covers") == "whole_table":
                premise = "，按目录声明为快照" if key.get("premise") else ""
                measured.append(f"{key.get('as_of')}，{expr_span(table)} ({', '.join(key['columns'])}) 无重复{premise}")
        for column, check, end in _checked_ends(pairs):
            if check[f"{end}_unique"] and check["covers"][end] == "whole_table":
                measured.append(f"{check.get('as_of')}，{expr_span(column)} 无重复")
        cardinality = "实测（" + "；".join(measured) + "）"
    else:
        cardinality = _CARDINALITY_TEXT[basis["cardinality"]]
        seen = [f"{expr_span(column)} 在分区 {check['partitions'][end] or '（未知）'} 内"
                f"{'无重复' if check[f'{end}_unique'] else '有重复'}"
                for column, check, end in _checked_ends(
                    (view.relation_platform_joins(relation["id"]) or {}).get("by_pair") or [])
                if check["covers"][end] == "partition_only"]
        if seen:
            cardinality += "（平台实测：" + "，".join(seen) + "；只是该分区的观察）"
    meaning = "负责人确认" if basis["meaning"] == "owner" else "推断"
    return f"依据：连接 {link}；基数 {cardinality}；含义 {meaning}"


def joins_text(view: CatalogView, relation_id: str) -> str:
    """The JOINs between catalog tables backing the relation, then -- counted apart -- the
    JOINs inside producing tasks that fill its foreign key; without the first, what the
    catalog itself shows."""
    joins = view.relation_joins(relation_id)
    source = view.relation_source_joins(relation_id)
    source_text = []
    if source:
        sample = source["samples"][0]
        source_text.append(
            f"生产任务内连接 {source['count']} 次（如 {expr_span(sample['on'])}，"
            f"填 {expr_span(sample['column'])}）"
        )
    if joins and joins["count"]:
        first = f"{joins['count']} 次（如 {expr_span(joins['samples'][0]['on'])}）"
        return "；".join([first, *source_text])
    parts = []
    if joins is not None:
        parts.append("0 次")
    elif view.lineage_checked():
        parts.append("—（一端无表现表）")
    parts += source_text
    parts += catalog_backing(view, view.relations[relation_id])
    return "；".join(parts) or NONE


def catalog_backing(view: CatalogView, relation: dict) -> list[str]:
    """The tables holding both ends and the relation's own evidence citations."""
    parts = []
    tables = view.carried_together(relation)
    if tables:
        parts.append("同表携带两端：" + "、".join(expr_span(t) for t in tables))
    if relation.get("evidence"):
        parts.append("目录证据：" + "；".join(expr_span(e) for e in relation["evidence"]))
    return parts


def _participations(view: CatalogView, concept: dict) -> list[str]:
    concept_id = concept["id"]
    taking = [
        r
        for r in view.relations_of(concept_id)
        if r["kind"] == "participation" and r["to"] == concept_id
    ]
    lines = ["", "#### 参与的事件", ""]
    if not taking:
        return lines + ["（无）"]
    lines += table_head("事件", "本概念角色", "事件表现表数", "证据连接")
    for relation in taking:
        tables = len(view.representations_of(relation["from"]))
        lines.append(
            table_row(
                link(view, relation["from"]),
                cell(relation["name"]),
                str(tables),
                joins_text(view, relation["id"]),
            )
        )
    return lines


def _roles(view: CatalogView, concept: dict) -> list[str]:
    roles = view.roles_played_by(concept["id"])
    lines = ["", "#### 本概念的角色", ""]
    if concept["kind"] == "role":
        return lines + [
            f"本概念是{link(view, concept['player'])}的角色，成立条件：{cell(concept['condition'])}"
        ]
    if not roles:
        return lines + ["（无）"]
    lines += table_head("角色", "语境", "成立条件", "表现表数")
    for role in roles:
        tables = len(view.representations_of(role["id"]))
        lines.append(
            table_row(
                link(view, role["id"]),
                view.name(role["context"]),
                cell(role["condition"]),
                str(tables),
            )
        )
    return lines


# ----------------------------------------------------------------- 6. 约束


AGGREGATION_TEXT = {
    "sum": "求和",
    "count": "计数",
    "count_distinct": "去重计数",
    "avg": "平均",
    "min": "最小",
    "max": "最大",
    "ratio": "比率",
    "other": "其他",
}
ADDITIVITY_TEXT = {"additive": "可加", "semi_additive": "半可加", "non_additive": "不可加"}


def _constraints(view: CatalogView, concept: dict) -> list[str]:
    constraints = view.constraints_on(concept["id"])
    lines = table_head("约束", "种类", "作用对象", "表达式", "强度", "状态") if constraints else ["（无）"]
    for constraint in constraints:
        lines.append(
            table_row(
                expr_span(constraint["id"]),
                CONSTRAINT_TEXT[constraint["kind"]],
                f"{view.name(constraint['on'])} {expr_span(constraint['on'])}",
                cell(_expression_text(constraint, constraint_tables(view, constraint))),
                STRENGTH_TEXT[constraint["strength"]],
                status_text(constraint),
            )
        )
    return lines + _metrics(view, concept)


def _expression_text(constraint: dict, tables: list[str]) -> str:
    """The expression, the table-semantics rules the constraint carries when it names them,
    and the catalog tables it comes from (``constraint_tables``) when there are any."""
    text = constraint["expression"]
    rules = constraint.get("rules") or []
    if rules:
        text += "；承接规则：" + "、".join(f"`{rule}`" for rule in rules)
    if tables:
        text += "；来源表：" + "、".join(f"`{table}`" for table in tables)
    return text


def _metrics(view: CatalogView, concept: dict) -> list[str]:
    metrics = view.metrics_on(concept["id"])
    if not metrics:
        return []
    lines = ["", "#### 指标", ""]
    lines += table_head("指标", "名称", "聚合", "度量", "单位", "可加性", "维度", "时间窗", "口径", "状态")
    for metric in metrics:
        measure = metric.get("measure")
        lines.append(
            table_row(
                expr_span(metric["id"]),
                cell(metric["name"]),
                AGGREGATION_TEXT.get(metric["aggregation"], metric["aggregation"]),
                f"{view.name(measure)} {expr_span(measure)}" if measure else "—",
                cell(metric.get("unit") or "—"),
                ADDITIVITY_TEXT.get(metric.get("additivity"), "—"),
                "、".join(f"{view.name(ref)} {expr_span(ref)}" for ref in metric.get("dimensions") or []) or "—",
                cell(metric.get("time_window") or "—"),
                _scope_text(view, metric),
                status_text(metric) + _successor(view, metric),
            )
        )
    return lines


def _successor(view: CatalogView, obj: dict) -> str:
    successor = view.replacement(obj)
    return f"，改用 {cell(successor['name'])} {expr_span(successor['id'])}" if successor else ""


def _scope_text(view: CatalogView, metric: dict) -> str:
    """Which instances count: the metric's filter, the constraints that scope it, and how it
    differs from the metric it is a variant of."""
    parts = [cell(metric["filter"])] if metric.get("filter") else []
    if metric.get("constraints"):
        parts.append("约束 " + "、".join(expr_span(ref) for ref in metric["constraints"]))
    parts += [cell(line) for line in variant_lines({**metric, **variant_refs(view, metric)})]
    return "；".join(parts) or "—"


# --------------------------------------------------------------- 7. 治理缺口


def _gaps(view: CatalogView, concept: dict) -> list[str]:
    gaps = concept_gaps(view, concept["id"])
    rows = [
        ("草拟占比", share_text(gaps.drafted, gaps.total)),
        ("没有表现表", "是" if gaps.no_representation else "否"),
        ("未绑定列", spans(gaps.unmapped_columns)),
        ("未落表属性", spans(gaps.unbound_attributes)),
        ("缺码值的状态/码值类属性", spans(gaps.missing_codes)),
    ]
    if view.has_evidence:
        rows += [
            (
                "证据与目录矛盾",
                "；".join(conflict_text(view, t, c) for t, c in gaps.conflicts) or "无",
            ),
            ("元数据有、语料未用的绑定列", spans(gaps.declared_only)),
            ("无连接证据的关系", spans(gaps.unjoined_relations)),
        ]
    return table_head("缺口", "明细") + [table_row(name, text) for name, text in rows]


def spans(items) -> str:
    return "；".join(expr_span(item) for item in items) or "无"
