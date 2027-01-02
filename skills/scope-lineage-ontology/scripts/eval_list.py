#!/usr/bin/env python3
"""List, with numbers, what a catalog says about a few tables (evaluation, step S11b).

Two reviewers left to split a catalog into statements themselves count different totals, and
their error rates cannot be compared. This script does the splitting once for everybody:

  eval_list.py RUN --materials PATH [PATH ...] [--tables T ...| --all | --count N]
               [--sample N] [--seed N]

It writes, under ``$RUN/evaluation/``:

  statements.json  every statement with its number, kind, table and marks; the tables chosen and
                   how; the total and the listed count of every kind; the material roots;
  statements.md    the same for a reviewer to read, with the column bindings as one table per
                   catalog table (no numbers: a reviewer reports only the wrong ones, as
                   ``B:<db.table>.<column>``);
  tables.md        for each chosen table the tasks that write and read it and the tables those
                   tasks read. It repeats nothing the catalog says, so a reviewer who must not
                   see the catalog yet can have it.

``--materials`` names the raw material (task files, table metadata, platform results, the
owner's confirmations). Our own products (documents, packets, the catalog) are refused: they are
what is being judged.

Without ``--tables`` or ``--all`` it takes five tables: the three with the most writing tasks,
SQL and branches, and two at random. Relations, metrics, constraints, terms and skip lines belong
to no single table; more than ``--sample`` of a kind (default 60, 0 for all) are sampled, those
touching the chosen tables first. Concepts, identifiers and code sets are listed when a chosen
table uses them, and all of them with ``--all``.

``LISTED`` and ``NOT_LISTED`` name every field a catalog file can write; a test holds them to the
catalog's schemas. Exit 0 when written; exit 2 when an input is refused, or when verdicts were
already given on the present list. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_facts import (  # noqa: E402
    CHANGES, ONTOLOGY, UNIT_PENDING, bare, no_meaning, read_cards, read_json, read_text, skip_lines, tasks_of)

HEAVY = 3
SAMPLED = ("关系", "约束", "指标", "术语", "跳过说明")
PENDING = re.compile(r"待[^。；;\n]{0,12}确认")
# What a run directory holds that is raw; everything else in it is our own product.
RAW_IN_RUN = ("tasks", "inputs", "confirmations", "probes", "owner_decisions.md")
GIVEN = ("verdicts", "missed", "model")

_ID = "编号，不是说法"
_ORIGIN = "登记用：只用来标「负责人确认过」，不单独判"
_EVIDENCE = "目录自己写的依据。评审人要自己从原始材料里找，不给他看"
_DOMAIN = "业务域只是分组，由建模评审看整份目录"


def _fields(prefix: str, names: str, value: str) -> dict[str, str]:
    return {f"{prefix}.{name}": value for name in names.split()}


# field path in the catalog's files -> the kind of statement that shows it
LISTED: dict[str, str] = {
    **_fields("representations", "concept kind grain.identifiers grain.extra grain.source", "粒度"),
    **_fields("representations", "time refresh", "时间读法"),
    **_fields("representations", "inner_snapshot.column inner_snapshot.copies", "分区内快照"),
    **_fields("representations", "scope", "范围"),
    **_fields("representations", "table_status replaced_by", "停用"),
    **_fields("representations", "notes", "表说明"),
    **_fields("representations.bindings", "derivation repeats_over notes", "加工口径"),
    **_fields("representations.bindings", "code_map", "表内码值"),
    **_fields("representations.bindings", "column to ref via relation time_role code_sets code_sets_by holds lang", "列绑定"),
    **_fields("concepts", "kind name definition synonyms identifiers primary_identifier occurred_at player context condition replaced_by notes", "概念"),
    **_fields("concepts.participants", "role_name concept cardinality", "参与方"),
    **_fields("concepts.states", "attribute values.value values.name transitions.event transitions.from transitions.to", "状态"),
    **_fields("concepts.attributes", "name definition category type code_set free_text derivation additivity synonyms contrasts.with "
              "contrasts.how replaced_by notes", "属性定义"),
    **_fields("concepts.attributes", "unit", "单位"),
    **_fields("identifiers", "name identifies format scope.per scope.by.column scope.by.table arises_when.condition "
              "arises_when.state spellings.column spellings.table spellings.codes_unconfirmed notes", "标识符"),
    **_fields("identifiers.maps_to", "identifier cardinality via", "标识符对应"),
    **_fields("code_sets", "name definition value_kind members_of values.value values.meaning values.kind values.key values.retired values.unconfirmed "
              "lookup.table lookup.code_column lookup.meaning_columns.column lookup.meaning_columns.lang lookup.key_column "
              "lookup.filter lookup.valid_from lookup.valid_to notes", "码值集"),
    **_fields("relations", "kind from to name inverse_name cardinality.from cardinality.to definition notes", "关系"),
    **_fields("constraints", "kind on expression strength rules predicate.column predicate.op predicate.value notes", "约束"),
    **_fields("metrics", "name definition on measure aggregation filter constraints time_window dimensions additivity replaced_by "
              "variant_of.metric variant_of.difference notes", "指标"),
    **_fields("metrics", "unit", "单位"),
    **_fields("terms", "term refers_to preferred notes", "术语"),
    **_fields("reports", "name definition rules notes", "报表"),
    **_fields("reports", "time.column time.kind refresh", "时间读法"),
    **_fields("reports", "table_status replaced_by", "停用"),
    **_fields("reports.views", "name fix dimensions.column dimensions.concept dimensions.ref dimensions.relation dimensions.level "
              "dimensions.notes", "报表维度"),
    **_fields("reports.views.additive_rows", "name column values rest definition constraints rules notes", "报表可加行"),
    **_fields("reports.views.other_rows", "column values covers overlaps definition constraints rules notes", "报表其他行"),
    **_fields("reports.measures", "column metric unmapped slice.period slice.members.of slice.members.values derivation rules notes", "报表指标列"),
    **_fields("reports.measures", "unit", "单位"),
}

_SOURCED = ("concepts", "concepts.attributes", "identifiers", "code_sets", "relations", "constraints", "metrics", "terms",
            "domains", "representations", "representations.bindings", "reports", "reports.measures")
NOT_LISTED: dict[str, str] = {
    **{f"{section}.id": _ID for section in ("concepts", "concepts.attributes", "identifiers", "code_sets", "relations",
                                            "constraints", "metrics", "domains")},
    **{f"{section}.{name}": _ORIGIN for section in _SOURCED for name in ("status", "source")},
    **{f"{section}.evidence": _EVIDENCE for section in (*_SOURCED, "reports.views.additive_rows", "reports.views.other_rows")},
    "representations.table": "表名：陈述按它分组",
    "reports.table": "表名：陈述按它分组",
    "concepts.domain": _DOMAIN,
    **_fields("domains", "name description notes", _DOMAIN),
}


def _show(value) -> str:
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, list):
        return "、".join(_show(item) for item in value)
    return json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else str(value)


def _say(*pairs) -> str:
    """``label：value`` for each pair that has a value; a pair without a label is the value alone."""
    return "；".join(f"{label}：{_show(value).rstrip('。')}" if label else _show(value).rstrip("。")
                    for label, value in pairs if value not in (None, "", [], {}))


def _split_unit(notes) -> tuple[str, str]:
    """The notes without the sentences that leave the unit to be confirmed, and those sentences."""
    parts = [part.strip() for part in re.split(r"[。；;\n]", str(notes or "")) if part.strip()]
    return "。".join(p for p in parts if not UNIT_PENDING.search(p)), "。".join(p for p in parts if UNIT_PENDING.search(p))


def _confirmed(item: dict) -> bool:
    return item.get("status") == "confirmed" and item.get("source") == "owner"


class _Lister:
    def __init__(self, ontology: dict, tables: list[str], changes: str):
        self.ontology = ontology
        self.order = list(dict.fromkeys(bare(table) for table in tables))
        self.tables = set(self.order)
        self.representations = [r for r in self._all("representations") if bare(r["table"]) in self.tables]
        self.reports = [r for r in self._all("reports") if bare(r["table"]) in self.tables]
        self.whole = {bare(table) for table in universe(ontology)} <= self.tables
        self.skips = skip_lines(changes)
        self.out: list[dict] = []
        self.waiting: list[str] = []
        self.names = {item["id"]: item.get("name") for section in ("concepts", "identifiers", "code_sets", "relations", "metrics")
                      for item in self._all(section)}
        self.attributes = {a["id"]: a for c in self._all("concepts") for a in c.get("attributes") or []}
        self.owner = {a["id"]: c["id"] for c in self._all("concepts") for a in c.get("attributes") or []}
        self.names.update({ref: a.get("name") for ref, a in self.attributes.items()})
        self.touched = self._touched()

    def _all(self, section: str) -> list[dict]:
        return self.ontology.get(section) or []

    def _touched(self) -> set[str]:
        """Every id a chosen table uses: bound to it, or the concept, identifier or code set behind one that is."""
        ids: set[str] = set()
        for table in self.representations:
            ids.add(table.get("concept"))
            ids.update((table.get("grain") or {}).get("identifiers") or [])
            for binding in table.get("bindings") or []:
                ids.update([binding.get("ref"), binding.get("relation"), *(binding.get("code_sets") or [])])
        for report in self.reports:
            for view in report.get("views") or []:
                for dimension in view.get("dimensions") or []:
                    ids.update(dimension.get(key) for key in ("concept", "ref", "relation"))
                for rows in [*(view.get("additive_rows") or []), *(view.get("other_rows") or [])]:
                    ids.update(rows.get("constraints") or [])
            ids.update(measure.get("metric") for measure in report.get("measures") or [])
        identifies = {i["id"]: i.get("identifies") for i in self._all("identifiers")}
        for ref in list(ids):
            ids.add(self.owner.get(ref))
            ids.add(identifies.get(ref))
            ids.add((self.attributes.get(ref) or {}).get("code_set"))
        return ids - {None}

    def ref(self, target):
        """An id with its name; a list of them; anything else as it is."""
        if isinstance(target, list):
            return [self.ref(item) for item in target]
        if isinstance(target, str) and self.names.get(target):
            return f"{self.names[target]}（{target}）"
        return target

    def add(self, kind: str, table: str, about: str, text: str, item: dict, pending: bool = False) -> None:
        self.out.append({"kind": kind, "table": table, "object": about, "text": text,
                         "pending": pending or bool(PENDING.search(text)), "owner_confirmed": _confirmed(item)})

    def unit(self, table: str, item: dict, about: str, name: str, left: str) -> None:
        """A written unit is a statement of its own; those left to the owner wait for ``units_waiting``."""
        if item.get("unit"):
            self.add("单位", table, about, _say(("", f"{name} 的单位"), ("单位", item["unit"]), ("说明", left)), {})
        elif left:
            self.waiting.append(name)

    def units_waiting(self, table: str) -> None:
        if self.waiting:
            self.add("单位", table, table or "指标与没有绑到表的属性", _say(("这些度量的单位没有确认", self.waiting)), {}, pending=True)
            self.waiting = []

    # -- one table ---------------------------------------------------------------------------

    def _status(self, item: dict, table: str) -> None:
        if item.get("table_status") not in (None, "active") or item.get("replaced_by"):
            self.add("停用", table, table, _say(("表状态", item.get("table_status")), ("替代表", item.get("replaced_by"))), item)

    def attribute(self, table: str, ref: str, columns: list[str]) -> None:
        attribute = self.attributes.get(ref) or {"id": ref}
        notes, left = _split_unit(attribute.get("notes"))
        self.add("属性定义", table, ref, _say(
            ("列", columns), ("属性", self.ref(ref)), ("定义", attribute.get("definition")), ("类别", attribute.get("category")),
            ("类型", attribute.get("type")), ("可加性", attribute.get("additivity")), ("码值集", self.ref(attribute.get("code_set"))),
            ("取值", "人随手填写的文字" if attribute.get("free_text") else None),
            ("口径", attribute.get("derivation")), ("也叫", attribute.get("synonyms")),
            ("和这个度量的区别", [f"{self.ref(c.get('with'))}：{c.get('how')}" for c in attribute.get("contrasts") or []]),
            ("已停用，改用", self.ref(attribute.get("replaced_by"))), ("说明", notes)), attribute)
        self.unit(table, attribute, ref, "、".join(columns) or self.ref(ref), left)

    def representation(self, item: dict) -> None:
        table, grain, bindings = item["table"], item.get("grain") or {}, item.get("bindings") or []
        self.add("粒度", table, table, _say(
            ("一行是一个", self.ref(item.get("concept"))), ("表的类型", item.get("kind")), ("行由标识符确定", self.ref(grain.get("identifiers"))),
            ("另加", grain.get("extra")), ("粒度来源", grain.get("source"))), item)
        roles = [f"{b['column']}={b['time_role']}" for b in bindings if b.get("time_role")]
        self.add("时间读法", table, table, _say(("时间", item.get("time")), ("更新", item.get("refresh")), ("时间列", roles)), item)
        if item.get("inner_snapshot"):
            inner = item["inner_snapshot"]
            self.add("分区内快照", table, table, _say(("一个分区里又按这一列分成几份快照", inner.get("column")), ("份数", inner.get("copies"))), item)
        for scope in item.get("scope") or []:
            self.add("范围", table, table, _say(("只收", scope)), item)
        self._status(item, table)
        if item.get("notes"):
            self.add("表说明", table, table, _say(("", item["notes"])), item)
        bound: dict[str, list[str]] = {}
        for binding in bindings:
            at = f"{table}.{binding['column']}"
            if binding.get("derivation") or binding.get("notes") or "repeats_over" in binding:
                self.add("加工口径", table, at, _say(("列", binding["column"]), ("口径", binding.get("derivation")),
                                                 ("只在这些列上不同的几行存的是同一笔数", binding.get("repeats_over")),
                                                 ("同一笔数会不会存在几行上", "不会" if binding.get("repeats_over") == [] else None),
                                                 ("说明", binding.get("notes"))), binding)
            if binding.get("code_map"):
                self.add("表内码值", table, at, _say(("列", binding["column"]), ("码值", binding["code_map"])), binding)
            if binding.get("to") in ("attribute", "foreign_attribute") and binding.get("ref"):
                bound.setdefault(binding["ref"], []).append(binding["column"])
        for ref, columns in bound.items():
            self.attribute(table, ref, columns)

    def report(self, item: dict) -> None:
        table = item["table"]
        self.add("报表", table, table, _say(("名称", item.get("name")), ("定义", item.get("definition")), ("承接的规则", item.get("rules")),
                                            ("说明", item.get("notes"))), item)
        time = item.get("time") or {}
        self.add("时间读法", table, table, _say(("时间列", time.get("column")), ("时间", time.get("kind")), ("更新", item.get("refresh"))), item)
        self._status(item, table)
        for view in item.get("views") or []:
            seen = (("看法", view.get("name")), ("固定", view.get("fix")))
            for dimension in view.get("dimensions") or []:
                self.add("报表维度", table, f"{table}.{dimension.get('column')}", _say(
                    *seen, ("列", dimension.get("column")), ("概念", self.ref(dimension.get("concept"))), ("指向", self.ref(dimension.get("ref"))),
                    ("关系", self.ref(dimension.get("relation"))), ("层级", dimension.get("level")), ("说明", dimension.get("notes"))), item)
            for rows in view.get("additive_rows") or []:
                self.add("报表可加行", table, f"{table}.{rows.get('column')}", _say(
                    *seen, ("可以相加的行", rows.get("name")), ("列", rows.get("column")), ("取值", rows.get("values")), ("其余取值都算", rows.get("rest")),
                    ("定义", rows.get("definition")), ("约束", rows.get("constraints")), ("承接的规则", rows.get("rules")), ("说明", rows.get("notes"))), item)
            for rows in view.get("other_rows") or []:
                self.add("报表其他行", table, f"{table}.{rows.get('column')}", _say(
                    *seen, ("不能和别的行相加的行，列", rows.get("column")), ("取值", rows.get("values")), ("包含", rows.get("covers")),
                    ("重叠", rows.get("overlaps")), ("定义", rows.get("definition")), ("约束", rows.get("constraints")),
                    ("承接的规则", rows.get("rules")), ("说明", rows.get("notes"))), item)
        for measure in item.get("measures") or []:
            cut, at = measure.get("slice") or {}, f"{table}.{measure.get('column')}"
            notes, left = _split_unit(measure.get("notes"))
            members = [f"{self.ref(m.get('of'))}={_show(m.get('values') or [])}" for m in cut.get("members") or []]
            self.add("报表指标列", table, at, _say(
                ("列", measure.get("column")), ("指标", self.ref(measure.get("metric"))), ("没有对应指标", measure.get("unmapped")),
                ("限定时段", cut.get("period")), ("限定成员", members), ("口径", measure.get("derivation")),
                ("承接的规则", measure.get("rules")), ("说明", notes)), measure)
            self.unit(table, measure, at, str(measure.get("column")), left)

    # -- the catalog as a whole --------------------------------------------------------------

    def concept(self, item: dict) -> None:
        about = item["id"]
        self.add("概念", "", about, _say(
            ("概念", self.ref(about)), ("种类", item.get("kind")), ("定义", item.get("definition")), ("同义词", item.get("synonyms")),
            ("标识符", self.ref(item.get("identifiers"))), ("主标识符", self.ref(item.get("primary_identifier"))),
            ("发生时间", self.ref(item.get("occurred_at"))), ("由谁扮演", self.ref(item.get("player"))), ("业务范围", item.get("context")),
            ("成立条件", item.get("condition")), ("已停用，改用", self.ref(item.get("replaced_by"))), ("说明", item.get("notes"))), item)
        for part in item.get("participants") or []:
            self.add("参与方", "", about, _say(("事件", self.ref(about)), ("参与方", self.ref(part.get("concept"))), ("角色", part.get("role_name")),
                                            ("一次有几个", part.get("cardinality"))), item)
        states = item.get("states") or {}
        if states:
            values = [f"{v.get('value')}={v.get('name')}" for v in states.get("values") or []]
            self.add("状态", "", about, _say(("概念", self.ref(about)), ("状态列", self.ref(states.get("attribute"))), ("状态", values)), item)
        for move in states.get("transitions") or []:
            self.add("状态", "", about, _say(("概念", self.ref(about)), ("事件", self.ref(move.get("event"))), ("从", move.get("from")),
                                           ("到", move.get("to"))), item)

    def identifier(self, item: dict) -> None:
        about, scope, arises = item["id"], item.get("scope"), item.get("arises_when")
        if isinstance(scope, dict):
            by = [f"{b.get('table', '')}.{b['column']}".lstrip(".") for b in scope.get("by") or []]
            scope = "每个（" + "、".join([*self.ref(scope.get("per") or []), *by]) + "）之内"
        if isinstance(arises, dict):
            arises = _say(("条件", arises.get("condition")), ("状态", arises.get("state")))
        spellings = [f"{s.get('table', '')}.{s['column']}".lstrip(".") + ("（和别的列是否同一套编码没有确认）" if s.get("codes_unconfirmed") else "")
                     for s in item.get("spellings") or []]
        self.add("标识符", "", about, _say(
            ("标识符", self.ref(about)), ("识别", self.ref(item.get("identifies"))), ("唯一范围", scope), ("格式", item.get("format")),
            ("什么时候产生", arises), ("列名", spellings), ("说明", item.get("notes"))), item)
        for other in item.get("maps_to") or []:
            self.add("标识符对应", "", about, _say(("标识符", self.ref(about)), ("对应", self.ref(other.get("identifier"))),
                                              ("基数", other.get("cardinality")), ("经由", other.get("via"))), item)

    def code_set(self, item: dict) -> None:
        about, known, waiting = item["id"], [], []
        for value in item.get("values") or []:
            meaning = str(value.get("meaning") or "")
            name = value.get("kind") == "label"
            text = str(value.get("value")) + (f"={meaning}" if meaning or not name else "") + ("（本身就是名称）" if name else "") + (f"（代理键 {value['key']}）" if value.get("key") else "") + ("（已停用）" if value.get("retired") else "")
            (waiting if no_meaning(value) or PENDING.match(meaning) else known).append(text)
        lookup = dict(item.get("lookup") or {})
        if lookup:
            lookup["meaning_columns"] = [f"{c.get('column')}{'/' + c['lang'] if c.get('lang') else ''}" for c in lookup.get("meaning_columns") or []]
        self.add("码值集", "", about, _say(("码值集", self.ref(about)), ("定义", item.get("definition")),
                                        ("这些值是", {"label": "名称", "code": "编码"}.get(item.get("value_kind"), item.get("value_kind"))),
                                        ("每个名称是一个", self.ref(item.get("members_of"))), ("码值", known),
                                        ("含义待查", f"另有 {len(waiting)} 个码值" if waiting else None), ("去这里查", lookup), ("说明", item.get("notes"))), item)
        if waiting:
            self.add("码值含义待确认", "", about, _say(("码值集", self.ref(about)), ("这些码值的含义没有确认", waiting)), item, pending=True)

    def relation(self, item: dict) -> None:
        ends = item.get("cardinality") or {}
        self.add("关系", "", item["id"], _say(
            ("", f"{self.ref(item.get('from'))} {item.get('name') or ''} {self.ref(item.get('to'))}"), ("反过来", item.get("inverse_name")),
            ("种类", item.get("kind")), ("对一个终点有几个起点", ends.get("from")), ("对一个起点有几个终点", ends.get("to")),
            ("定义", item.get("definition")), ("说明", item.get("notes"))), item)

    def constraint(self, item: dict) -> None:
        self.add("约束", "", item["id"], _say(
            ("管", self.ref(item.get("on"))), ("种类", item.get("kind")), ("内容", item.get("expression")), ("强度", item.get("strength")),
            ("承接的规则", item.get("rules")), ("写成条件", item.get("predicate")), ("说明", item.get("notes"))), item)

    def metric(self, item: dict) -> None:
        other = item.get("variant_of") or {}
        notes, left = _split_unit(item.get("notes"))
        self.add("指标", "", item["id"], _say(
            ("指标", self.ref(item["id"])), ("定义", item.get("definition")), ("算在", self.ref(item.get("on"))), ("度量", self.ref(item.get("measure"))),
            ("算法", item.get("aggregation")), ("过滤", item.get("filter")), ("约束", item.get("constraints")), ("时间窗", item.get("time_window")),
            ("维度", self.ref(item.get("dimensions"))), ("可加性", item.get("additivity")),
            ("和这个指标相近", self.ref(other.get("metric"))), ("差别", other.get("difference")), ("已停用，改用", self.ref(item.get("replaced_by"))),
            ("说明", notes)), item)
        self.unit("", item, item["id"], self.ref(item["id"]), left)

    def term(self, item: dict) -> None:
        self.add("术语", "", item["refers_to"], _say(("说法", item["term"]), ("指", self.ref(item["refers_to"])), ("首选", item.get("preferred")),
                                                  ("说明", item.get("notes"))), item)

    def skip(self, line: str) -> None:
        self.add("跳过说明", "", re.sub(r"^[-*]\s+", "", line).split()[0].strip("`"), re.sub(r"^[-*]\s+", "", line), {})

    def _near(self, item) -> bool:
        """Whether a relation, constraint, metric or term touches a chosen table."""
        if isinstance(item, str):
            return True
        ids = [item.get(key) for key in ("id", "on", "measure", "from", "to", "refers_to")]
        rules = [bare(rule.split("#")[0]) for rule in item.get("rules") or []]
        if rules:
            return bool(self.tables.intersection(rules))
        own = [ref for ref in ids if ref and not str(ref).startswith("concept:")]
        return any(ref in self.touched for ref in own) or ("measure" not in item and any(ref in self.touched for ref in ids))

    def _in_scope(self, line: str) -> bool:
        subject = re.sub(r"^[-*]\s+", "", re.split(r"\s+skip\s*[:：]", line)[0])
        tables = {bare(".".join(name.split(".")[:2])) for name in re.findall(r"(?<![\w:.])[A-Za-z]\w*\.\w[\w.]*", subject)}
        return self.whole or not tables or bool(tables & self.tables)

    def run(self, sample: int, seed: int) -> None:
        for table in self.order:
            for items, write in ((self.representations, self.representation), (self.reports, self.report)):
                for item in items:
                    if bare(item["table"]) == table:
                        write(item)
            self.units_waiting(table)
        used = [i for i in self._all("concepts") if self.whole or i["id"] in self.touched]
        for item in used:
            self.concept(item)
        if self.whole:
            bound = {b.get("ref") for r in self.representations for b in r.get("bindings") or []}
            for ref in self.attributes:
                if ref not in bound:
                    self.attribute("", ref, [])
        for section, write in (("identifiers", self.identifier), ("code_sets", self.code_set)):
            for item in self._all(section):
                if self.whole or item["id"] in self.touched:
                    write(item)
        # A relation with ``derived_from`` was built from an event's participant, listed already.
        groups = [([r for r in self._all("relations") if not r.get("derived_from")], self.relation),
                  (self._all("constraints"), self.constraint), (self._all("metrics"), self.metric), (self._all("terms"), self.term),
                  ([line for line in self.skips if self._in_scope(line)], self.skip)]
        for items, write in groups:
            for index in self._sample(items, sample, seed):
                write(items[index])
        self.units_waiting("")

    def _sample(self, items: list, size: int, seed: int) -> list[int]:
        if not size or len(items) <= size:
            return list(range(len(items)))
        chance = random.Random(seed)
        near = [n for n, item in enumerate(items) if self._near(item)]
        if len(near) >= size:
            return sorted(chance.sample(near, size))
        far = sorted(set(range(len(items))) - set(near))
        return sorted(near + chance.sample(far, size - len(near)))

    def bindings(self) -> list[dict]:
        return [{"id": f"B:{table['table']}.{b['column']}", "table": table["table"], "column": b["column"], "to": b.get("to"),
                 "text": _say(("", self.ref(b.get("ref"))), ("经由列", b.get("via")), ("关系", self.ref(b.get("relation"))),
                              ("时间角色", b.get("time_role")), ("码值集", self.ref(b.get("code_sets"))), ("码值集怎么定的", b.get("code_sets_by")),
                              ("存的是", b.get("holds")), ("语言", b.get("lang")))}
                for table in self.representations for b in table.get("bindings") or []]


def universe(ontology: dict) -> list[str]:
    names = [bare(item["table"]) for section in ("representations", "reports") for item in ontology.get(section) or []]
    return list(dict.fromkeys(names))


def build(ontology: dict, tables: list[str], changes: str, sample: int, seed: int) -> dict:
    lister, everything = _Lister(ontology, tables, changes), _Lister(ontology, universe(ontology), changes)
    lister.run(sample, seed)
    everything.run(0, seed)
    totals, listed = Counter(s["kind"] for s in everything.out), Counter(s["kind"] for s in lister.out)
    statements = [{"id": f"S{n:03d}", **statement} for n, statement in enumerate(lister.out, 1)]
    return {"statements": statements, "bindings": lister.bindings(),
            "counts": {kind: {"total": totals[kind], "listed": listed[kind]} for kind in totals}}


# -- which tables ----------------------------------------------------------------------------

def _weights(run: Path, tables: list[str], cards: dict) -> tuple[dict[str, tuple[int, int, int]], list[str]]:
    """Per table: writing tasks, length of the SQL that writes it, branches in it."""
    # parse keeps the task directory's subdirectories: artifacts/[<sub>/]<task>/lineage.json
    products = {path.parent.name: path for path in sorted((run / "artifacts").rglob("lineage.json"))}
    weights, unread = {}, []
    for table in tables:
        length = branches = 0
        for item in cards.get(table, {}).get("produced_by") or []:
            task = str(item.get("task"))
            product = read_json(products[task]) if task in products else None
            if product is None:
                unread.append(task)
                continue
            for statement in product.get("statement_sequence") or []:
                if statement.get("statement_id") == item.get("statement_id"):
                    sql = str(statement.get("normalized_sql") or "")
                    length += len(sql)
                    branches += len(re.findall(r"\b(?:when|union|join)\b", sql, re.I))
        weights[table] = (len(tasks_of(cards.get(table, {}), "produced_by")), length, branches)
    return weights, sorted(set(unread))


def choose(run: Path, tables: list[str], cards: dict, count: int, seed: int) -> tuple[list[tuple[str, str]], list[str]]:
    written = [table for table in tables if tasks_of(cards.get(table, {}), "produced_by")]
    weights, unread = _weights(run, written, cards)
    rank = {table: sum(sum(weights[other][n] < weights[table][n] for other in written) for n in range(3)) for table in written}
    heavy = sorted(written, key=lambda table: (-rank[table], table))[:min(HEAVY, count)]
    rest = sorted(set(tables) - set(heavy))
    by_chance = sorted(random.Random(seed).sample(rest, min(len(rest), count - len(heavy))))
    return [(t, "复杂") for t in heavy] + [(t, "随机") for t in by_chance], unread


# -- what is written -------------------------------------------------------------------------

def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _statements_page(listing: dict, cards: dict) -> str:
    out = ["# 陈述清单", "", "每个编号都要判。【待确认】是目录自己标的；【负责人确认过】只在确认写明的范围内算依据。", ""]
    names = {**{t["table"]: t["table"] for t in listing["tables"]}, "": "不属于某一张表的"}
    for table, title in names.items():
        rows = [s for s in listing["statements"] if s["table"] == table]
        if not rows:
            continue
        out += [f"## {title}", "", "| 编号 | 类别 | 目录里的说法 |", "| --- | --- | --- |"]
        for s in rows:
            marks = "【待确认】" * s["pending"] + "【负责人确认过】" * s["owner_confirmed"]
            out.append(f"| {s['id']} | {s['kind']} | {marks}{_cell(s['text'])} |")
        out.append("")
        bindings = [b for b in listing["bindings"] if b["table"] == table]
        if bindings:
            out += [f"### {title} 的列绑定（只报有问题的，编号照抄）", "", "| 编号 | 绑成 | 指向 |", "| --- | --- | --- |"]
            out += [f"| `{b['id']}` | {b['to']} | {_cell(b['text'])} |" for b in bindings] + [""]
    out += ["## 目录里全部的表", "", "陈述里提到别的表时，按这里的任务去找 SQL。", "", "| 表 | 写它的任务 |", "| --- | --- |"]
    out += [f"| `{t}` | {_named(tasks_of(cards[t], 'produced_by')) if t in cards else '表卡读不到'} |" for t in listing["all_tables"]]
    return "\n".join(out) + "\n"


def _named(items) -> str:
    return "、".join(f"`{item}`" for item in items) or "无"


def _tables_page(tables: list[dict], cards: dict, materials: list[str], missing: list[str]) -> str:
    out = ["# 要看的表和它们的任务", "", "只有任务名和表名，没有目录和文档的说法。原始材料在：", ""]
    out += [f"- `{path}`" for path in materials] + [f"- `{path}`：没有这份材料" for path in missing]
    for table in tables:
        card = cards.get(table["table"])
        out += ["", f"## {table['table']}", ""]
        if card is None:
            out.append("表卡读不到：自己在材料里搜表名。")
            continue
        writers = tasks_of(card, "produced_by")
        out.append(f"- 写它的任务：{_named(writers)}" + ("" if writers else "（没有加工 SQL，依据只有元数据和读它的任务）"))
        out.append(f"- 读它的任务：{_named(tasks_of(card, 'consumed_by'))}")
        upstream = sorted(name for name, other in cards.items() if name != table["table"] and set(writers) & set(tasks_of(other, "consumed_by")))
        out.append(f"- 写它的任务读的表：{_named(upstream)}")
    return "\n".join(out) + "\n"


def _ours(home: Path, given: Path) -> bool:
    """Whether a path is one of the run's own products: where it ends up, or where it was entered.

    A run may link ``docs`` to a folder elsewhere. Followed to its target the path is outside the
    run, so each step of the path as given is looked at too.
    """
    target, named = given.resolve(), Path(os.path.abspath(given))
    if target == home or target in home.parents:
        return True
    inside = [step.name for step in (target, *target.parents, named, *named.parents) if step.parent.resolve() == home]
    return any(name not in RAW_IN_RUN for name in inside)


def _materials(run: Path, given: list[str]) -> tuple[list[str], list[str]]:
    """What there is to check against, and the paths that were named but are not there."""
    home = run.resolve()
    roots, missing = [], []
    for name in filter(None, given):  # an unset variable of env.sh arrives as an empty word
        root = Path(name).resolve()
        if not root.exists():
            missing.append(str(root))
            continue
        if _ours(home, Path(name)):
            raise ValueError(f"目录、文档、材料包是我们自己写的，不能当依据：{name}")
        roots.append(str(root))
    if not roots:
        raise ValueError("一份材料都没有：" + "、".join(missing))
    return roots, missing


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="列出目录里要核对的陈述")
    parser.add_argument("run", type=Path)
    parser.add_argument("--materials", nargs="+", required=True, metavar="PATH", help="原始材料的目录或文件")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--tables", nargs="+", metavar="DB.TABLE")
    which.add_argument("--all", action="store_true", help="全部表")
    which.add_argument("--count", type=int, default=5, help="没有点名时选几张（默认 5）")
    parser.add_argument("--sample", type=int, default=60, help="关系、约束、指标、术语、跳过说明每类最多列几条，0 是不抽（默认 60）")
    parser.add_argument("--seed", type=int, default=1, help="随机选表和抽样用（默认 1）")
    return parser


def main(argv: list[str]) -> int:
    args = _parser().parse_args(argv[1:])
    run, folder = args.run, args.run / "evaluation"
    ontology = read_json(run / ONTOLOGY)
    if ontology is None:
        print(f"eval_list.py: 读不到 {run / ONTOLOGY}", file=sys.stderr)
        return 2
    if args.count < 1:
        print("eval_list.py: --count 至少是 1", file=sys.stderr)
        return 2
    given = [name for name in GIVEN if any((folder / name).glob("*.jsonl"))]
    if given:
        print(f"eval_list.py: {folder} 里已经有评审结果（{'、'.join(given)}），重列会让编号对不上。先把整个 evaluation/ 改名留底", file=sys.stderr)
        return 2
    tables, unread = universe(ontology), []
    cards = read_cards(run)
    try:
        materials, missing_materials = _materials(run, args.materials)
    except ValueError as error:
        print(f"eval_list.py: {error}", file=sys.stderr)
        return 2
    if args.tables:
        chosen = [(bare(table), "点名") for table in dict.fromkeys(args.tables)]
        missing = [table for table, _ in chosen if table not in tables]
        if missing:
            print(f"eval_list.py: 目录里没有这些表：{'、'.join(missing)}", file=sys.stderr)
            return 2
    elif args.all:
        chosen = [(table, "全部") for table in tables]
    else:
        chosen, unread = choose(run, tables, cards or {}, args.count, args.seed)
    has_sql = {t: bool(tasks_of(cards[t], "produced_by")) if cards and t in cards else None for t, _ in chosen}
    changes = read_text(run / CHANGES)
    listing = {
        "doc_format": "evaluation-statements/1",
        "ontology_sha256": hashlib.sha256((run / ONTOLOGY).read_bytes()).hexdigest(),
        "tables_total": len(tables), "all_tables": tables,
        "tables": [{"table": t, "group": group, "has_sql": has_sql[t]} for t, group in chosen],
        "materials": materials, "materials_missing": missing_materials, "sample": args.sample, "seed": args.seed, "changes_read": changes is not None,
        **build(ontology, [t for t, _ in chosen], changes or "", args.sample, args.seed),
    }
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "statements.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (folder / "statements.md").write_text(_statements_page(listing, cards or {}), encoding="utf-8")
    (folder / "tables.md").write_text(_tables_page(listing["tables"], cards or {}, materials, missing_materials), encoding="utf-8")
    print(f"全部 {len(tables)} 张表，选 {len(chosen)} 张：" + "、".join(f"{t}（{group}）" for t, group in chosen))
    if missing_materials:
        print(f"提醒：没有这些材料，评审人也就不能引用：{'、'.join(missing_materials)}", file=sys.stderr)
    if not cards:
        print("提醒：表卡读不到（corpus/tables.json），分不出哪些表有加工 SQL，「复杂」的表也没法挑", file=sys.stderr)
    if unread:
        print(f"提醒：{len(unread)} 个任务的血缘产物读不到，选「复杂」的表时它们的 SQL 长度和分支按 0 算", file=sys.stderr)
    if changes is None:
        print(f"提醒：读不到 {CHANGES}，「跳过说明」没有列", file=sys.stderr)
    print(f"{len(listing['statements'])} 条陈述，{len(listing['bindings'])} 个列绑定 -> {folder / 'statements.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
