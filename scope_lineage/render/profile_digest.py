"""``catalog digest --table-profiles``: what a platform's export adds to the drafting material.

``profile-digest.json`` / ``.md`` sit beside the digest. They hold facts only, each with
where it comes from; which become catalog objects is the drafter's call:

- ``relation_candidates``: the platform's joins between the run's tables (and tables the
  catalog already represents), deduplicated once per task and key pair, partition and
  technical columns dropped, sorted by what the catalog already says:
  ``direct`` (both columns bound to one identifier of either end, no relation links the two
  concepts), ``self`` (a self-referencing column of one concept, no self relation reads it;
  or, without a catalog, one table joined to itself on two columns), ``via`` (the
  identifier is a third concept's: the two share it, they are not related by it), ``gap``
  (no pair of the join is bound to one identifier) and ``unmapped`` (a table the catalog
  does not represent yet). Joins a relation already reads are only counted
  (``covered_joins``); two tables of one concept joined on its identifier are the same
  instance and are not listed.
- ``missing_tables``: tables outside the run and the catalog that the run's tables are
  joined to, with the task count.
- ``identifier_alignment``: key pairs whose two columns are spelled differently, with the
  values' shape on each side and what each is bound to. A pair of ``relation_candidates``
  carries ``key_check`` where the platform counted its keys: unique or not on each side, in
  the partition read (``partition_only``) or the whole table.
- ``codeable_columns``: columns whose every value was seen (the export says so) and that
  no code set covers, with the values, the rows and the dictionary's meanings.
- ``unlisted_values``: measured values a bound code set does not list.
- ``multi_code_cells``: columns some of whose values split, on a character that is no
  letter or digit, into pieces that are values of the column or its code sets.
- ``attribute_families`` / ``definitions``: from the glossary's ``dictionary_applied`` and
  the code dictionary's condition rows.
- ``source_coverage``: the rows each source value holds, as the export measured them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Optional

from ..catalog.digest import bare_table
from .catalog_evidence import IDENTIFYING_BINDINGS, _Catalog
from .catalog_platform_pairs import outside_joins, technical_column
from .catalog_profile_evidence import pair_checks
from .catalog_view import realises

PROFILE_DIGEST_FORMAT = "profile-digest/1"
CLASS_ORDER = ("direct", "self", "via", "gap", "unmapped")
CLASS_TEXT = {
    "direct": "直接关系候选：键对两侧绑到同一标识，标识属于两端之一，两端概念之间还没有关系",
    "self": "自关联候选：同一概念（或同一张表）两列相连，还没有自关联关系读它",
    "via": "经由路径：两边带的是第三个概念的标识，同属那个概念，不是彼此的关系",
    "gap": "绑定缺口：连接键没有绑到同一个标识，可能缺标识或外部标识绑定",
    "unmapped": "未入目录：至少一端还没有表现，按表列出",
}
SHOWN_VALUES = 12
SHOWN_ROWS = 40  # the page lists this many missing tables / aligned pairs; the JSON holds all


def profile_digest(
    tables: Sequence[str],
    profiles: Mapping[str, Mapping],
    *,
    ontology: Optional[Mapping] = None,
    glossary: Optional[Mapping] = None,
    dictionary: Optional[Mapping] = None,
) -> dict:
    """The profile digest for the run's ``tables`` (``db.table``)."""
    run = sorted({bare_table(t) for t in tables})
    profiles = {bare_table(t): p for t, p in profiles.items()}
    catalog = _Catalog(ontology or {})
    meanings = _dictionary_columns(glossary)
    joins = _Joins(run, profiles, catalog, ontology or {})
    applied = (glossary or {}).get("dictionary_applied") or {}
    codeable, unlisted, multi = _code_columns(run, profiles, catalog, ontology or {}, meanings)
    return {
        "doc_format": PROFILE_DIGEST_FORMAT,
        "tables": run,
        "profiles_matched": sorted(t for t in run if t in profiles),
        "relation_candidates": joins.candidates(),
        "covered_joins": joins.covered(),
        "missing_tables": joins.missing(),
        "identifier_alignment": joins.alignment(profiles),
        "codeable_columns": codeable,
        "unlisted_values": unlisted,
        "multi_code_cells": multi,
        "attribute_families": list(applied.get("families") or []),
        "definitions": _definitions(dictionary, applied),
        "source_coverage": _coverage(run, profiles),
    }


# ------------------------------------------------------------------ joins


class _Joins:
    def __init__(self, run: list[str], profiles: Mapping, catalog: _Catalog, ontology: Mapping) -> None:
        self.catalog = catalog
        self.identifies = {i["id"]: i["identifies"] for i in ontology.get("identifiers") or []}
        self.known = set(run) | set(catalog.reps)
        self.groups: dict[tuple, dict] = {}      # (class, tables) -> {pairs, tasks, extra}
        self.covered_relations: set = set()
        self.covered_tasks: set = set()
        self.outside: dict[str, dict] = {}
        self.pairs: dict[tuple, dict] = {}        # (column, column) -> {tasks, types}
        self.checks = pair_checks(profiles)
        self.stands_for: dict[str, dict] = {}     # outside table -> {identifier, relations}
        matched = {table: profiles[table] for table in run if table in profiles}
        for relation, found in outside_joins(catalog, matched, self.checks).items():
            for pair in found["by_pair"]:
                slot = self.stands_for.setdefault(
                    pair["outside_column"].rpartition(".")[0],
                    {"identifier": pair["identifier"], "relations": set()})
                slot["relations"].add(relation)
        seen: set = set()
        for table in run:
            profile = profiles.get(table)
            if not profile:
                continue
            for join in profile["usage"].get("joins") or []:
                target = bare_table(join["target"])
                pairs = [(str(a).lower(), str(b).lower()) for a, b in join["pairs"]]
                pairs = [p for p in pairs if not (self._technical(table, p[0], profiles)
                                                  or self._technical(target, p[1], profiles))]
                for left, right in pairs:
                    ends = sorted([(table, left), (target, right)])
                    for task in join["task_ids"]:
                        mark = (tuple(ends), task)
                        if mark in seen:
                            continue
                        seen.add(mark)
                        self._pair(ends, task, join["join_type"])
                if target not in self.known:
                    self._outside(table, target, pairs, join["task_ids"])
                else:
                    self._classify(table, target, pairs, join)

    def _technical(self, table: str, column: str, profiles: Mapping) -> bool:
        return technical_column(self.catalog, profiles, table, column)

    def _pair(self, ends, task, join_type) -> None:
        key = tuple(f"{t}.{c}" for t, c in ends)
        slot = self.pairs.setdefault(key, {"tasks": set(), "types": set()})
        slot["tasks"].add(task)
        slot["types"].add(join_type)

    def _outside(self, table, target, pairs, tasks) -> None:
        slot = self.outside.setdefault(target, {"tasks": set(), "from": set(), "columns": set()})
        slot["tasks"].update(tasks)
        slot["from"].add(table)
        slot["columns"].update(right for _, right in pairs)

    def _ref(self, table: str, column: str):
        found = {k.lower(): v for k, v in self.catalog.identifying.get(table, {}).items()}
        return found.get(column)

    def _classify(self, table, target, pairs, join) -> None:
        catalog = self.catalog
        if table not in catalog.reps or target not in catalog.reps:
            if table == target:
                pairs = [p for p in pairs if p[0] != p[1]]
                kind = "self"
            else:
                kind = "unmapped"
            for pair in pairs:
                self._add(kind, table, target, pair, join)
            return
        same = [p for p in pairs if self._ref(table, p[0]) and self._ref(table, p[0]) == self._ref(target, p[1])]
        if not same:
            for pair in pairs:
                self._add("gap", table, target, pair, join)
            return
        a, b = catalog.reps[table]["concept"], catalog.reps[target]["concept"]
        for pair in same:
            ref = self._ref(table, pair[0])
            if a == b:
                relation = self._self_relation(a, table, pair[0], target, pair[1])
                if relation is False:
                    continue                      # one instance joined to itself
                if relation:
                    self._cover(relation, join)
                else:
                    self._add("self", table, target, pair, join, identifier=ref)
                continue
            between = sorted(r["id"] for r in catalog.relations if {r["from"], r["to"]} == {a, b})
            if between:
                for relation in between:
                    self._cover(relation, join)
            elif ref in catalog.keys.get(a, set()) | catalog.keys.get(b, set()):
                self._add("direct", table, target, pair, join, identifier=ref)
            else:
                self._add("via", table, target, pair, join, identifier=ref,
                          through=self._identified(ref))

    def _self_relation(self, concept, table, left, target, right):
        """The self relation a self-referencing column reads, None when no relation reads
        it, False when neither column refers to another instance."""
        referencing = [
            binding for tab, col in ((table, left), (target, right))
            for name, binding in self.catalog.self_referencing.get(tab, {}).items() if name.lower() == col
        ]
        if not referencing:
            return False
        for relation in self.catalog.relations:
            if relation["from"] == concept == relation["to"] and any(
                    realises(binding, relation["id"]) for binding in referencing):
                return relation["id"]
        return None

    def _identified(self, ref):
        return self.identifies.get(ref)

    def _cover(self, relation, join) -> None:
        self.covered_relations.add(relation)
        self.covered_tasks.update(join["task_ids"])

    def _add(self, kind, table, target, pair, join, **extra) -> None:
        ends = sorted([(table, pair[0]), (target, pair[1])])
        tables = tuple(t for t, _ in ends)
        group = self.groups.setdefault((kind, tables, extra.get("through")), {"pairs": {}, "extra": extra})
        key = tuple(f"{t}.{c}" for t, c in ends)
        slot = group["pairs"].setdefault(key, {"tasks": set(), "types": set(), "identifier": extra.get("identifier")})
        slot["tasks"].update(join["task_ids"])
        slot["types"].add(join["join_type"])

    def candidates(self) -> list[dict]:
        found = []
        for (kind, tables, _), group in self.groups.items():
            tasks = set().union(*(slot["tasks"] for slot in group["pairs"].values()))
            entry = {"class": kind, "tables": list(tables), "tasks": len(tasks)}
            concepts = [self.catalog.reps[t]["concept"] for t in tables if t in self.catalog.reps]
            if len(concepts) == len(tables):
                entry["concepts"] = concepts
            if group["extra"].get("through"):
                entry["through"] = group["extra"]["through"]
            entry["pairs"] = [
                {"columns": list(key), "tasks": len(slot["tasks"]), "join_types": sorted(slot["types"]),
                 **({"identifier": slot["identifier"]} if slot["identifier"] else {}),
                 **self._checked(key)}
                for key, slot in sorted(group["pairs"].items(), key=lambda kv: (-len(kv[1]["tasks"]), kv[0]))
            ]
            found.append(entry)
        return sorted(found, key=lambda e: (CLASS_ORDER.index(e["class"]), -e["tasks"], e["tables"]))

    def _checked(self, key: tuple) -> dict:
        """How many rows a key value has on each side, where the platform counted it."""
        check = self.checks.get(key)
        if not check:
            return {}
        return {"key_check": [
            {"column": column, "unique": check["unique"][column],
             "covers": "whole_table" if check["whole"][column] else "partition_only",
             "partition": check["partitions"][column]} for column in key]}

    def covered(self) -> dict:
        return {"relations": sorted(self.covered_relations), "tasks": len(self.covered_tasks)}

    def missing(self) -> list[dict]:
        return sorted(
            ({"table": table, "tasks": len(slot["tasks"]), "from_tables": sorted(slot["from"]),
              "columns": sorted(slot["columns"]),
              **({"identifier": found["identifier"], "relations": sorted(found["relations"])}
                 if (found := self.stands_for.get(table)) else {})}
             for table, slot in self.outside.items()),
            key=lambda e: (-e["tasks"], e["table"]),
        )

    def alignment(self, profiles: Mapping) -> list[dict]:
        found = []
        for key, slot in self.pairs.items():
            (t1, _, c1), (t2, _, c2) = (k.rpartition(".") for k in key)
            if c1 == c2:
                continue
            found.append({
                "columns": list(key), "tasks": len(slot["tasks"]),
                "bound": [self._ref(t1, c1), self._ref(t2, c2)],
                "shapes": [_shape(profiles.get(t1), c1), _shape(profiles.get(t2), c2)],
            })
        return sorted(found, key=lambda e: (-e["tasks"], e["columns"]))


def _shape(profile: Optional[Mapping], column: str) -> Optional[str]:
    """``len 16-18, digits`` from the measured values, or the min and max; None unmeasured."""
    if not profile:
        return None
    entry = next((c for c in profile.get("columns") or [] if c["column"].lower() == column), None)
    if not entry:
        return None
    samples = [i["value"] for i in (entry.get("values") or {}).get("items") or []]
    samples += [v for v in (entry.get("min"), entry.get("max")) if v]
    samples = [s for s in samples if s]
    if not samples:
        return None
    lengths = sorted({len(s) for s in samples})
    width = f"len {lengths[0]}" if len(lengths) == 1 else f"len {lengths[0]}-{lengths[-1]}"
    kinds = set()
    for s in samples:
        kinds.add("digits" if s.isdigit() else "letters+digits" if s.isalnum() else "mixed")
    return f"{width}, {'/'.join(sorted(kinds))}"


# ------------------------------------------------------------------ codes


def _dictionary_columns(glossary: Optional[Mapping]) -> dict:
    """``db.table.column -> {label, meanings}`` from the glossary's dictionary_applied."""
    found = {}
    for entry in ((glossary or {}).get("dictionary_applied") or {}).get("bound") or []:
        ref = ".".join(str(entry["column_ref"]).lower().split(".")[-3:])
        group = entry["set"]
        found[ref] = {
            "label": f"{group['group']} {group['layer']} {group['name']} ({entry['overlap']})",
            "meanings": {v["value"]: v["meaning"] for v in entry.get("values") or [] if v.get("meaning")},
        }
    return found


def _code_columns(run, profiles, catalog: _Catalog, ontology: Mapping, meanings: Mapping):
    attributes = {a["id"]: a for c in ontology.get("concepts") or [] for a in c.get("attributes") or []}
    code_sets = {c["id"]: c for c in ontology.get("code_sets") or []}
    codeable, unlisted, multi = [], [], []
    for table in run:
        profile = profiles.get(table)
        if not profile or (profile.get("probe") or {}).get("status") == "empty":
            continue
        partitions = {str(c).lower() for c in profile["platform"].get("partition_columns") or []}
        bindings = {b["column"].lower(): b for b in (catalog.reps.get(table) or {}).get("bindings") or []}
        for column in profile.get("columns") or []:
            name = column["column"].lower()
            values = column.get("values") or {}
            if name in partitions or column.get("dates") or not values.get("complete"):
                continue
            binding = bindings.get(name) or {}
            if binding.get("to") in (*IDENTIFYING_BINDINGS, "technical"):
                continue
            ref = f"{table}.{name}"
            items = [{"value": i["value"], "rows": i["count"]} for i in values.get("items") or []]
            sets = list(binding.get("code_sets") or [])
            attribute = attributes.get(binding.get("ref")) or {}
            if not sets and attribute.get("code_set"):
                sets = [attribute["code_set"]]
            listed = {str(v["value"]) for s in sets for v in (code_sets.get(s) or {}).get("values") or []}
            listed |= {str(k) for k in binding.get("code_map") or {}}
            known = {i["value"] for i in items} | listed | set((meanings.get(ref) or {}).get("meanings") or {})
            hint = _multi(ref, items, known)
            if hint:
                multi.append(hint)
            if sets:
                if listed:
                    extra = [i for i in items if i["value"] not in listed]
                    if extra:
                        unlisted.append({"column": ref, "code_set": sets[0], "values": extra})
                continue
            dictionary = meanings.get(ref) or {}
            entry = {"column": ref, "distinct": len(items), "values": [
                {**i, **({"meaning": dictionary["meanings"][i["value"]]}
                         if i["value"] in dictionary.get("meanings", {}) else {})} for i in items]}
            if dictionary:
                entry["dictionary"] = dictionary["label"]
            if column.get("null_rows") or column.get("empty_rows"):
                entry["null_rows"], entry["empty_rows"] = column.get("null_rows"), column.get("empty_rows")
            codeable.append(entry)
    return codeable, unlisted, multi


def _multi(ref: str, items: list[dict], known: set) -> Optional[dict]:
    delimiters: dict[str, list] = {}
    for item in items:
        for char in sorted({c for c in item["value"] if not c.isalnum() and not c.isspace()}):
            pieces = [p for p in item["value"].split(char) if p]
            if len(pieces) >= 2:
                delimiters.setdefault(char, []).append(pieces)
    best = None
    for char, split in sorted(delimiters.items()):
        pieces = [p for parts in split for p in parts]
        hits = sum(1 for p in pieces if p in known)
        if hits and (best is None or hits > best["pieces_known"]):
            best = {"column": ref, "delimiter": char, "values": len(split), "pieces": len(pieces),
                    "pieces_known": hits}
    return best


def _definitions(dictionary: Optional[Mapping], applied: Mapping) -> list[dict]:
    definitions = list((dictionary or {}).get("definitions") or [])
    if not applied:
        return definitions
    groups = {str(named["group"]) for key in ("bound", "ambiguous", "unbound", "name_only")
              for e in applied.get(key) or []
              for named in [e.get("set"), *(e.get("candidates") or [])] if isinstance(named, Mapping)}
    groups |= {str(f["group"]) for f in applied.get("families") or []}
    return [d for d in definitions if str(d["group"]) in groups]


def _coverage(run, profiles) -> list[dict]:
    found = []
    for table in run:
        by_column: dict[str, list] = {}
        for item in (profiles.get(table) or {}).get("source_coverage") or []:
            by_column.setdefault(item["column"], []).append({"value": item["value"], "rows": item["rows"]})
        found += [{"table": table, "column": column, "values": values} for column, values in by_column.items()]
    return found


# ------------------------------------------------------------------ markdown


def _code(text) -> str:
    return f"`{text}`"


def _shown(entries: list) -> str:
    if len(entries) <= SHOWN_ROWS:
        return ""
    return f"共 {len(entries)} 条，按任务数列前 {SHOWN_ROWS} 条，全部在 `profile-digest.json`。"


def _key_check(pair: Mapping) -> str:
    if not pair.get("key_check"):
        return ""
    sides = []
    for side in pair["key_check"]:
        whole = side["covers"] == "whole_table"
        where = "全表" if whole else f"分区 {side['partition'] or '（未知）'} 内"
        sides.append(f"{_code(side['column'])} {where}{'唯一' if side['unique'] else '有重复'}")
    partial = any(side["covers"] == "partition_only" for side in pair["key_check"])
    return "；关联键实测：" + "，".join(sides) + ("（只是该分区的观察，不是全表结论）" if partial else "")


def render_profile_digest(digest: Mapping) -> str:
    lines = [
        "# 平台材料摘要",
        "",
        "本页只列平台导出（表详情、码值字典）给出的事实与出处，不下结论；哪些写进目录由起草者定。"
        f"本批 {len(digest['tables'])} 张表，{len(digest['profiles_matched'])} 张有表详情。",
        "",
        "## 关系候选",
        "",
        "平台 SQL 的等值连接，每个任务、每个键对只计一次；分区列与技术列已去掉。",
    ]
    covered = digest["covered_joins"]
    if covered["relations"]:
        lines.append(f"已有关系读到的连接：{covered['tasks']} 个任务（" + "、".join(map(_code, covered["relations"])) + "）。")
    for kind in CLASS_ORDER:
        entries = [e for e in digest["relation_candidates"] if e["class"] == kind]
        if not entries:
            continue
        lines += ["", f"### {CLASS_TEXT[kind]}", ""]
        for entry in entries:
            head = " ↔ ".join(map(_code, entry["tables"]))
            if entry.get("concepts"):
                head += "（" + " ↔ ".join(map(_code, entry["concepts"])) + "）"
            if entry.get("through"):
                head += f"，同属 {_code(entry['through'])}"
            lines.append(f"- {head}：{entry['tasks']} 个任务")
            for pair in entry["pairs"]:
                bound = f"，标识 {_code(pair['identifier'])}" if pair.get("identifier") else ""
                lines.append(f"  - {_code(pair['columns'][0])} = {_code(pair['columns'][1])}："
                             f"{pair['tasks']} 个任务，{'/'.join(pair['join_types'])}{bound}{_key_check(pair)}")
    if digest["missing_tables"]:
        lines += ["", "## 缺表候选", "", "本批与目录之外、被本批的表连接的表（不建关系，供决定是否加表）；"
                  "排在前面的、写着「支持关系」的建议补充。"
                  + _shown(digest["missing_tables"]), ""]
        lines += [f"- {_code(e['table'])}：{e['tasks']} 个任务，来自 " + "、".join(map(_code, e["from_tables"]))
                  + "，连接列 " + "、".join(map(_code, e["columns"]))
                  + (f"；按标识 {_code(e['identifier'])} 连接，支持关系 " + "、".join(map(_code, e["relations"]))
                     if e.get("relations") else "") for e in digest["missing_tables"][:SHOWN_ROWS]]
    if digest["identifier_alignment"]:
        lines += ["", "## 标识对齐", "", "连接键两侧列名不同的键对：两侧取值形态与绑定，供判断是否同一标识的另一拼写。"
                  + _shown(digest["identifier_alignment"]), "",
                  "| 列 | 列 | 任务数 | 形态 | 绑定 |", "| --- | --- | --- | --- | --- |"]
        for e in digest["identifier_alignment"][:SHOWN_ROWS]:
            shapes = " / ".join(s or "—" for s in e["shapes"])
            bound = " / ".join(b or "—" for b in e["bound"])
            lines.append(f"| {_code(e['columns'][0])} | {_code(e['columns'][1])} | {e['tasks']} | {shapes} | {bound} |")
    if digest["codeable_columns"]:
        lines += ["", "## 可建码值集的列", "", "平台看到了全部取值、目录里还没有码值集覆盖的列（值:行数，字典有含义的附含义）。", ""]
        for e in digest["codeable_columns"]:
            shown = "、".join(f"{v['value']}:{v['rows']}" + (f"（{v['meaning']}）" if v.get("meaning") else "")
                             for v in e["values"][:SHOWN_VALUES])
            more = f" 等 {e['distinct']} 个" if e["distinct"] > SHOWN_VALUES else ""
            dictionary = f"；字典 {e['dictionary']}" if e.get("dictionary") else ""
            nulls = f"；NULL {e['null_rows']} 行、空串 {e['empty_rows']} 行" if "null_rows" in e else ""
            lines.append(f"- {_code(e['column'])}：{shown}{more}{dictionary}{nulls}")
    if digest["unlisted_values"]:
        lines += ["", "## 实测有、码值集没有的值", ""]
        lines += [f"- {_code(e['column'])}（{_code(e['code_set'])}）："
                  + "、".join(f"{v['value']}:{v['rows']}" for v in e["values"]) for e in digest["unlisted_values"]]
    if digest["multi_code_cells"]:
        lines += ["", "## 可能一格多码", ""]
        lines += [f"- {_code(e['column'])}：{e['values']} 个取值含 {_code(e['delimiter'])}，拆开 {e['pieces']} 个片段，"
                  f"{e['pieces_known']} 个是本列或其码值集的值" for e in digest["multi_code_cells"]]
    if digest["attribute_families"]:
        lines += ["", "## 属性族", "", "码值字典同一分类绑到多张表的列。", ""]
        lines += [f"- {e.get('group')} {e.get('name', '')}："
                  + "、".join(_code(c["column_ref"] if isinstance(c, Mapping) else c) for c in e.get("columns") or [])
                  for e in digest["attribute_families"]]
    if digest["definitions"]:
        lines += ["", "## 口径定义原文", "", "码值字典里写成条件、不是取值的行（owner 给的口径，原文照录）。", ""]
        for d in digest["definitions"]:
            conditions = "；".join(c["text"] + (f" → {c['meaning']}" if c.get("meaning") else "") for c in d["conditions"])
            lines.append(f"- {d['group']} {d['layer']} {d['name']}：{conditions}")
    if digest["source_coverage"]:
        lines += ["", "## 来源覆盖", ""]
        lines += [f"- {_code(e['table'])}.{e['column']}：" + "、".join(f"{v['value']}:{v['rows']}" for v in e["values"])
                  for e in digest["source_coverage"]]
    return "\n".join(lines) + "\n"
