"""Turn a platform's per-table export into ``table-profile/1`` files, one per table.

    python3 table_detail_to_profile.py <export dir> <out dir> [--schema-out <dir>]

``--schema-out`` also writes each table's column list (name, type, comment, description,
partition columns) as rich table metadata, ``{"table_name", "schema": [...]}``, which ``--schema`` /
``--schema-fallback`` read: the structure of a table the schema file lacks.

The export dir holds one folder per table, each with ``表语义_<db.table>.json`` and, when
the platform wrote them, ``实测/downstream_join/_tt.json`` (the downstream task list) and
``_join_analysis.json``. The profile keeps what the platform states or measured, and the
exporter's guesses apart from it:

- people (owners, task owners) never reach the profile; a name, an e-mail address, a phone or
  an ID number left in a text is masked;
- what the platform declares is kept as declared, not as measured: the column and table
  descriptions, the primary key (``platform.primary_key``), the other marks
  (``columns[].declared``; a mark that holds no boolean is a type or a code put in the wrong
  place, and is dropped) and the quality checks with the partitions they expect;
- what the exporter inferred goes under ``candidates`` with its source (a model,
  ``exporter_inference``, or its rules, ``exporter_rule``), never among the facts: a column's
  unit, value meanings, category, additivity, whether it is a business date or sensitive; the
  table's grain choice, pitfalls and join advice. A guess that names no unit, a meaning that
  only repeats its value, a meaning of a value nobody saw, and a text that may quote a
  sensitive column's value are left out;
- sources the quality checks expect and the probe did not read (``source_conflict``) and how
  many rows hold a date column's latest value (``snapshot_leads``) are measurements;
- a numeric column keeps its quantiles and mean; a column without a value list keeps its
  repeated values (two rows or more), unless it is masked, marked sensitive or, for text,
  has more than ``MAX_TOP_DISTINCT`` distinct values;
- ``join_checks`` holds the key uniqueness the platform counted for each join, with the
  partitions it read; the joins it could not check stand apart, with the reason;
- an ``empty`` probe read no rows, so every measurement is dropped (a zero-duplicate
  grain test on no rows proves nothing);
- a dimension table's codes that this column does not hold stand apart (``other_meanings``):
  they explain a same-named column whose comment does not name the table;
- zero-width characters are removed from values and their counts merged; the string
  ``null`` is SQL NULL when its count equals the column's null count; masked values
  are counted, not listed; a value list is ``complete`` only when nothing was cut;
- a join condition belongs to this table only when its alias says so (the alias on the
  table's side of a key pair with differently named columns). An alias that reads a
  column the table lacks stands for a subquery around it: its conditions are counted
  as unattributed, and a condition on such a column is counted as dedup before join.
  Aliases are removed and date literals replaced by ``<date>``.

Output is the same bytes for the same input. Exit 2 when an export has a format version
this script does not know (that table is not written; the others are).
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

EXPORTER = "table_detail_info"
KNOWN_VERSIONS = {"1.1"}
PREFIX = "表语义_"
SIDE = Path("实测") / "downstream_join"
EQ = re.compile(r"`(\w+)`\.`(\w+)`\s*=\s*`(\w+)`\.`(\w+)`")
REF = re.compile(r"`(\w+)`\.`(\w+)`")
DATE = re.compile(r"'\d{8}'|'\d{4}-\d{2}-\d{2}'")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# the shapes ``scope_lineage.redaction`` masks; this script runs without the package
ID_NUMBER = re.compile(r"(?<!\d)(?:\d{17}[0-9Xx]|\d{15})(?!\d)")
INTL_PHONE = re.compile(r"\+(\d{1,3})[\s-]?(?!(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d))(\d{6,14})(?!\d)")
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
SERVICE_ACCOUNTS = {"hive", "spark", "hadoop", "root", "admin", "system"}  # owners that are no person
NUMERIC = re.compile(r"^(decimal|numeric|double|float|real|tinyint|smallint|int|integer|bigint)\b", re.IGNORECASE)
NO_UNIT = {"", "unknown", "none", "null", "n/a", "无", "未知", "日期", "时间", "date", "time",
           "数值", "number"}  # a guess that names no unit
RESTATED = re.compile(r"取值为\s*[“\"'「『]?(.*?)[”\"'」』]")  # "the rows whose value is X": no meaning
CJK = re.compile(r"[\u4e00-\u9fff]")
MAX_WRAPPING = 15
INFERRED, RULE = "exporter_inference", "exporter_rule"
MARKS = {"isUnique": "is_unique", "isNull": "is_null", "isEnum": "is_enum"}
CATEGORIES = {"标识": "identifier", "外键": "foreign_key", "度量": "measure", "时间": "time", "描述": "description",
              "其他": "other"}
ADDITIVITY = {"可加": "additive", "不可加": "not_additive", "同 dt 可加，跨 dt 不可加": "within_partition"}
RULE_UNIT = re.compile(r"^(.+?)（推断 [A-Z]）")
ASIDE = re.compile(r"（[^）]*）")
GRAIN_SOURCES = {"平台PK": "platform_key", "平台唯一约束": "platform_unique", "平台PK+ID候选": "platform_key_with_id",
                 "下游join键": "downstream_join_key", "命名ID候选": "id_name", "Id组合候选": "id_combination",
                 "LLM推断候选": INFERRED}
CONFLICT = re.compile(r"期望来源\s*(\[.*?\])，实测\s*(\[.*?\])")
SEGMENT = re.compile(r"(\w+)=\[([^\]]*)\]")
SNAPSHOT_RISK = "possible_snapshot_column"  # the exporter's words for a row of snapshot_risks
VALUELESS = {"negative", "all_null", "all_empty", "grain", "source_coverage"}  # pitfalls that quote no value
MAX_LISTED = 10
MAX_TEXT = 500
MAX_TOP_VALUES = 10
MAX_TOP_DISTINCT = 50
MAX_EVIDENCE = 200
SELF_TARGET = "本表自关联"
WHOLE_TARGET = "unpartitioned_target_full_table"
CARDINALITY = {(True, True): "one_to_one", (True, False): "one_to_many",
               (False, True): "many_to_one", (False, False): "many_to_many"}
CUT_FLAGS = ("high_card", "truncated", "total_distinct_approx", "forced_topn", "repair_pending", "count_failed")


def clean(text):
    if not isinstance(text, str):
        return text
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def scrub(value):
    """Every text written: zero-width characters removed, e-mail addresses masked."""
    if isinstance(value, str):
        return EMAIL.sub("<email>", clean(value))
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, dict):
        return {scrub(k): scrub(v) for k, v in value.items()}
    return value


def _id_number(match) -> str:
    digits = match.group(0)
    birth = ("19" + digits[6:12]) if len(digits) == 15 else digits[6:14]
    try:
        born = date(int(birth[:4]), int(birth[4:6]), int(birth[6:8]))
    except ValueError:
        return digits
    return "<id>" if not digits.startswith("0") and 1900 <= born.year <= date.today().year else digits


def masked(text: str) -> str:
    """Free text with e-mail addresses, ID numbers and phone numbers masked, as the package
    masks a comment. Never used on a stored value: there a run of digits is data."""
    text = ID_NUMBER.sub(_id_number, EMAIL.sub("<email>", clean(text)))
    text = INTL_PHONE.sub(lambda m: "<phone>" if 9 <= len(m.group(1) + m.group(2)) <= 15 else m.group(0), text)
    return PHONE.sub("<phone>", text)


def people_of(doc: dict) -> list[str]:
    """The names the export gives its owners by, longest first, to be masked in every text."""
    keys = ("taskOwner", "ownerName", "owner_name", "taskIssueProcessorName", "operateName", "tableOwner",
            "createBy", "updateBy", "dependenceTaskOwner")
    people = {(doc.get("platform") or {}).get("owner_name")}
    for task in doc.get("quality_tasks") or []:
        for holder in [task, *(t for t in task.get("taskList") or [] if isinstance(t, dict))]:
            people |= {holder.get(key) for key in keys}
    return sorted((p for p in people if isinstance(p, str) and len(p) > 1 and "@" not in p
                   and p.lower() not in SERVICE_ACCOUNTS), key=lambda p: (-len(p), p))


def prose(text, people: list, limit: int | None = None) -> str | None:
    """A text a person or a model wrote: masked, its people named no more; None when blank."""
    if not isinstance(text, str) or not text.strip():
        return None
    text = masked(text).strip()
    for person in people:
        text = text.replace(person, "<person>")
    return text[:limit] + "…" if limit and len(text) > limit else text


def listed(names: list) -> str:
    return ", ".join(names[:MAX_LISTED]) + (f" and {len(names) - MAX_LISTED} more" if len(names) > MAX_LISTED else "")


def text_or_none(value):
    return None if value is None else str(value)


def values_of(name: str, enum: dict, null_count, dropped: list) -> dict | None:
    if enum.get("error"):
        dropped.append({"what": f"values of {name}", "reason": "the exporter reports an error"})
        return None
    raw = enum.get("values") or []
    counts: Counter = Counter()
    masked = 0
    for item in raw:
        if item.get("platform_masked"):
            masked += item.get("count") or 0
            continue
        value = clean(item["value"])
        if value == "null" and item.get("count") == null_count:
            continue
        if not item.get("count"):  # listed in no row: not seen
            continue
        counts[value] += item.get("count") or 0
    total = enum.get("total_distinct")
    complete = not any(enum.get(flag) for flag in CUT_FLAGS) and total is not None and len(raw) >= total
    out = {"complete": complete,
           "items": [{"value": v, "count": c} for v, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]}
    if masked:
        out["masked_rows"] = masked
    comment_only = [clean(v) for v in enum.get("comment_only_codes") or []]
    if comment_only:
        out["comment_only"] = comment_only
    return out


def number(value):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def private(field: dict) -> bool:
    """A column whose values the platform masked or marked sensitive: no more of them is taken."""
    prof, enum = field.get("profile") or {}, field.get("enum") or {}
    return bool(field.get("sensitivity_level") or field.get("suspected_sensitive") or prof.get("platform_masked") or enum.get("platform_masked"))


def distribution_of(field: dict) -> dict | None:
    prof = field.get("profile") or {}
    if private(field) or not NUMERIC.match(str(field.get("type") or "")):
        return None
    found = {"p25": number(prof.get("p25")), "p50": number(prof.get("p50")), "p95": number(prof.get("p95")),
             "mean": number(prof.get("avg"))}
    return found if any(v is not None for v in found.values()) else None


def top_values_of(field: dict) -> list:
    prof = field.get("profile") or {}
    if private(field) or (field.get("enum") or {}).get("values") is not None:
        return []
    if not NUMERIC.match(str(field.get("type") or "")) and (prof.get("distinct_approx") or 0) > MAX_TOP_DISTINCT:
        return []
    counts: Counter = Counter()
    for item in prof.get("top_values") or []:
        value = item.get("value")
        if value is None or (value == "null" and item.get("count") == prof.get("null_count")):
            continue
        counts[clean(str(value))] += item.get("count") or 0
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"value": v, "count": c} for v, c in ranked if c > 1][:MAX_TOP_VALUES]


def restates(value: str, meaning: str) -> bool:
    """Whether the guess only says the value again: a value in words, wrapped in a phrase."""
    quoted = RESTATED.search(meaning)
    if meaning == value or (quoted and quoted.group(1) == value):
        return True
    return bool(CJK.search(value)) and value in meaning and len(meaning) - len(value) <= MAX_WRAPPING


class Guesses:
    """The exporter's own inference, as candidates: who guessed, how sure, from what."""

    def __init__(self, doc: dict, people: list) -> None:
        llm = doc.get("llm") or {}
        self.model = text_or_none(llm.get("model"))
        self.inferences = llm.get("inferences") or {}
        self.people = people
        self.unread: dict[str, list] = defaultdict(list)  # what a guess says in words unknown here

    def _list(self, key: str) -> list:
        return [item for item in self.inferences.get(key) or [] if item]

    def _signed(self, confidence, evidence, source: str = INFERRED) -> dict:
        return {"source": source, "model": self.model if source == INFERRED else None,
                "confidence": text_or_none(confidence),
                "evidence": None if evidence is None else prose(str(evidence), self.people, MAX_EVIDENCE)}

    def of(self, field: dict, seen: set) -> dict:
        found = {**self._unit(field), **self._additivity(field), **self._category(field)}
        guess = (self.inferences.get("enum_meanings") or {}).get(field["name"])
        if isinstance(guess, dict) and isinstance(guess.get("meanings"), dict) and not private(field):
            values = {}
            for value, meaning in guess["meanings"].items():
                value, meaning = clean(str(value)), clean(str(meaning or "")).strip()
                if value in seen and meaning and not restates(value, meaning):
                    values[value] = meaning
            if values:
                found["meanings"] = {"values": dict(sorted(values.items())),
                                     **self._signed(guess.get("confidence"), guess.get("evidence"))}
        if field["name"] in self._list("business_date_candidates"):
            found["business_date"] = {"sources": [INFERRED], "model": self.model}
        suspected = self._suspected(field)
        if suspected:
            found["sensitive"] = {"sources": suspected, "model": self.model if INFERRED in suspected else None}
        return found

    def _unit(self, field: dict) -> dict:
        unit = field.get("unit_llm")
        if isinstance(unit, dict):
            named, signed = unit.get("unit"), self._signed(unit.get("confidence"), unit.get("evidence"))
        else:
            by_rule = RULE_UNIT.match(str(field.get("unit_addability") or ""))
            named, signed = by_rule.group(1) if by_rule else None, self._signed(None, None, RULE)
        named = clean(str(named or "")).strip()
        return {"unit": {"value": named, **signed}} if named.lower() not in NO_UNIT else {}

    def _additivity(self, field: dict) -> dict:
        unit = field.get("unit_llm")
        if isinstance(unit, dict):
            said, signed = unit.get("addability"), self._signed(unit.get("confidence"), unit.get("evidence"))
        else:
            text = str(field.get("unit_addability") or "")
            said, signed = text.partition("；")[2], self._signed(None, None, RULE)
        said = ASIDE.sub("", clean(str(said or ""))).strip()
        if not said:
            return {}
        if said not in ADDITIVITY:
            self.unread["additivity"].append(field["name"])
            return {}
        return {"additivity": {"value": ADDITIVITY[said], **signed}}

    def _category(self, field: dict) -> dict:
        said = field.get("category")
        if not said:
            return {}
        if said not in CATEGORIES:
            self.unread["category"].append(field["name"])
            return {}
        if field.get("category_source") == "rule":
            return {"category": {"value": CATEGORIES[said], **self._signed(None, None, RULE)}}
        guess = (self.inferences.get("categories") or {}).get(field["name"]) or {}
        # the evidence quotes SQL, and SQL about a sensitive column may hold a value of it
        evidence = None if private(field) else guess.get("evidence")
        return {"category": {"value": CATEGORIES[said], **self._signed(guess.get("confidence"), evidence)}}

    def _suspected(self, field: dict) -> list:
        sources = {{"llm": INFERRED}.get(s, RULE) for s in field.get("sensitivity_sources") or []}
        if field["name"] in self._list("sensitive_candidates"):
            sources.add(INFERRED)
        return sorted(sources or ({RULE} if field.get("sensitivity_level") else ()))

    def of_table(self, over: dict, fields: list, measured: bool, dropped: list) -> dict:
        found: dict = {}
        chosen = (over.get("grain") or {}).get("chosen")
        if measured and chosen and chosen.get("cols"):
            found["grain"] = {"columns": list(chosen["cols"]), "source": grain_source(chosen.get("source"))}
        hidden = [re.compile(rf"(?<![A-Za-z0-9_]){re.escape(f['name'])}(?![A-Za-z0-9_])") for f in fields if private(f)]
        signed = {"source": INFERRED, "model": self.model}
        pitfalls, advice, quoting = [], [], Counter()
        for item in self._list("pitfalls") if measured else ():
            about = [str(ref) for ref in item.get("fact_refs") or []]
            text = prose(item.get("text"), self.people, MAX_TEXT)
            if text and not set(about) <= VALUELESS and any(name.search(text) for name in hidden):
                quoting["a pitfall"] += 1
            elif text:
                pitfalls.append({"text": text, "severity": text_or_none(item.get("severity")), "about": about, **signed})
        for item in self._list("join_advice"):
            text = prose(item, self.people, MAX_TEXT)
            if text and any(name.search(text) for name in hidden):
                quoting["a join advice"] += 1
            elif text:
                advice.append({"text": text, **signed})
        resting = {"pitfalls": self._list("pitfalls"), "grain choice": chosen,
                   "source conflict": over.get("source_conflict"), "snapshot risks": over.get("snapshot_risks")}
        dropped.extend({"what": what, "reason": "the probe read no rows"}
                       for what, said in resting.items() if said and not measured)
        for what, count in sorted(quoting.items()):
            dropped.append({"what": f"{what} ({count})", "reason": "it may quote a value of a sensitive column"})
        for what, names in sorted(self.unread.items()):
            dropped.append({"what": f"{what} of {listed(names)}", "reason": "the exporter's words say nothing definite"})
        return {**found, **({"pitfalls": pitfalls} if pitfalls else {}), **({"join_advice": advice} if advice else {})}


def grain_source(source) -> str:
    """Who proposed the key set, without the exporter's numbering (``下游join键#2``)."""
    text = clean(str(source or "")).partition("#")[0].strip()
    return GRAIN_SOURCES.get(text, text or "unknown")


def column_of(field: dict, measured: bool, dropped: list, guesses: Guesses) -> dict:
    col = facts_of(field, measured, dropped)
    description, declared = prose(field.get("description"), guesses.people), marks_of(field)
    if description:
        col["description"] = description
    if declared:
        col["declared"] = declared
    seen = {item["value"] for item in (col.get("values") or {}).get("items") or []}
    candidates = guesses.of(field, seen)
    if candidates:
        col["candidates"] = candidates
    return col


def boolean(value):
    """True, False, or None for what is neither (``""``, a type, a code)."""
    return value if isinstance(value, bool) else {"true": True, "false": False}.get(str(value).strip().lower())


def marks_of(field: dict) -> dict:
    marks = field.get("platform_constraint") or {}
    return {name: boolean(marks[key]) for key, name in MARKS.items() if boolean(marks.get(key)) is not None}


def primary_key_of(fields: list, dropped: list) -> list[str]:
    """The columns the platform marks as the primary key."""
    key = []
    for field in fields:
        value = (field.get("platform_constraint") or {}).get("isPk")
        if boolean(value):
            key.append(field["name"])
        elif value not in (None, "") and boolean(value) is None:
            dropped.append({"what": f"primary key mark of {field['name']}", "reason": "it holds neither true nor false"})
    return key


def misplaced_marks(fields: list, people: list) -> list[dict]:
    """The marks that hold neither true nor false, one entry a mark and wrong value."""
    wrong: dict = defaultdict(list)
    for field in fields:
        for key, value in (field.get("platform_constraint") or {}).items():
            if key != "isPk" and value not in (None, "") and (key not in MARKS or boolean(value) is None):
                wrong[(key, prose(str(value), people, 20) or "blank")].append(field["name"])
    return [{"what": f"platform mark {key} of {listed(sorted(names))}",
             "reason": f"holds '{value}', not true or false" if key in MARKS else "a mark this script does not know"}
            for (key, value), names in sorted(wrong.items())]


def quality_checks_of(doc: dict, people: list, dropped: list) -> list[dict]:
    """What the platform's quality tasks say they check, and the partition values they expect.
    A declaration: nothing says the check passed. The date partition names no source."""
    dt_col, checks, repeated = (doc.get("table") or {}).get("dt_col"), [], 0
    for task in doc.get("quality_tasks") or []:
        expected: dict = defaultdict(set)
        for holder in [task, *(t for t in task.get("taskList") or [] if isinstance(t, dict))]:
            for name, values in SEGMENT.findall(str(holder.get("partitionExpression") or "")):
                if name != dt_col:
                    expected[name] |= {v.strip() for v in clean(values).split(",") if v.strip() and "$" not in v}
        check = {"description": prose(task.get("description"), people, MAX_TEXT),
                 "expected_partitions": {name: sorted(values) for name, values in sorted(expected.items()) if values}}
        if check in checks:
            repeated += 1
        elif any(check.values()):
            checks.append(check)
    if repeated:
        dropped.append({"what": f"quality check ({repeated})", "reason": "it repeats another one, word for word"})
    return sorted(checks, key=lambda c: (c["description"] or "", json.dumps(c["expected_partitions"], sort_keys=True)))


def source_conflict_of(over: dict, coverage: list, dropped: list) -> dict | None:
    said = over.get("source_conflict")
    if not said:
        return None
    found = CONFLICT.search(str(said))
    try:
        expected, seen = ({str(v) for v in ast.literal_eval(part)} for part in found.groups())
    except (AttributeError, SyntaxError, ValueError, TypeError):
        dropped.append({"what": "source conflict", "reason": "its words are not the two lists this script reads"})
        return None
    columns = {item["column"] for item in coverage}
    return {"column": next(iter(columns)) if len(columns) == 1 else None, "expected": sorted(expected),
            "measured": sorted(seen), "missing": sorted(expected - seen), "unexpected": sorted(seen - expected)}


def snapshot_leads_of(over: dict, fields: list, dropped: list) -> list[dict]:
    """How many rows hold a date-like column's latest value: nearly all of them in a column
    that says when the rows were copied, few in one that says when something happened."""
    hidden, leads = {f["name"] for f in fields if private(f)}, []
    for risk in over.get("snapshot_risks") or []:
        name = risk.get("column")
        if name in hidden or not risk.get("stats_ok") or risk.get("rows_max_snapshot") is None:
            reason = "a sensitive column" if name in hidden else "its rows were not counted"
            dropped.append({"what": f"snapshot risk of {name}", "reason": reason})
            continue
        leads.append({"column": name, "latest": text_or_none(risk.get("max_value")),
                      "rows_at_latest": risk["rows_max_snapshot"], "rows": risk.get("rows_total"),
                      "distinct": risk.get("distinct_count")})
    return leads


def risks_of(over: dict, people: list, dropped: list) -> list[str]:
    risks = [str(risk) for risk in over.get("risks") or [] if risk]
    if any(risk.startswith(SNAPSHOT_RISK) for risk in risks):
        dropped.append({"what": f"risks named {SNAPSHOT_RISK}", "reason": "they repeat the snapshot risks"})
    return list(dict.fromkeys(filter(None, (prose(risk, people, MAX_TEXT) for risk in risks
                                            if not risk.startswith(SNAPSHOT_RISK)))))


def table_description(plat: dict, people: list, dropped: list) -> str | None:
    text = prose(plat.get("table_desc"), people)
    if text and all(re.search(r"[:：]\s*$", line) for line in text.splitlines() if line.strip()):
        dropped.append({"what": "table description", "reason": "a template whose headings were never filled in"})
        return None
    return text


def facts_of(field: dict, measured: bool, dropped: list) -> dict:
    col = {"column": field["name"], "type": field.get("type")}
    if not measured:
        return col
    prof = field.get("profile") or {}
    enum = field.get("enum") or {}
    if enum.get("total_distinct") is not None:
        distinct, exact = enum["total_distinct"], not enum.get("total_distinct_approx")
    else:
        distinct, exact = prof.get("distinct_approx"), False if prof.get("distinct_approx") is not None else None
    col.update({"null_rows": prof.get("null_count"), "empty_rows": prof.get("empty_count"),
                "distinct": distinct, "distinct_exact": exact,
                "min": text_or_none(prof.get("min")), "max": text_or_none(prof.get("max")),
                "negative_rows": prof.get("negative_count"), "flags": list(prof.get("flags") or [])})
    distribution, top_values = distribution_of(field), top_values_of(field)
    if distribution:
        col["distribution"] = distribution
    if top_values:
        col["top_values"] = top_values
    checks = prof.get("date_checks")
    if checks:
        col["dates"] = {"min": checks.get("min"), "max": checks.get("max"),
                        "sentinel_present": checks.get("sentinel_present"), "future_rows": checks.get("future_count"),
                        "format_invalid_rows": checks.get("format_invalid_count"),
                        "mixed_format": checks.get("mixed_format")}
    if enum.get("values") is not None:
        values = values_of(field["name"], enum, prof.get("null_count"), dropped)
        if values is not None:
            col["values"] = values
            dictionary = field.get("dictionary") or {}
            if enum.get("meaning_source") == "dim_table" and dictionary.get("dim_table"):
                seen = {i["value"] for i in values["items"]}
                where = {clean(str(k)): clean(str(v)) for k, v in (dictionary.get("filter") or {}).items()}
                # the exporter reads a selection written in the comment as codes too
                meanings = {clean(k): clean(v) for k, v in (dictionary.get("meanings") or {}).items() if k not in where}
                others = {k: v for k, v in sorted(meanings.items()) if k not in seen and k.strip() and v}
                col["dimension"] = {"table": dictionary["dim_table"], "code_column": dictionary.get("code_col"),
                                    "name_column": dictionary.get("name_col"),
                                    "linked_by": "inferred" if dictionary.get("llm_ref") else "declared",
                                    "meanings": {k: v for k, v in sorted(meanings.items()) if k in seen},
                                    **({"filter": where} if where else {}),
                                    **({"other_meanings": others} if others else {})}
    return col


def own_alias(join: dict) -> str | None:
    aliases = set()
    for pair in join.get("key_pairs") or []:
        own, target = pair.get("own_col"), pair.get("target_col")
        if own == target:
            continue
        for a1, c1, a2, c2 in EQ.findall(join.get("on") or ""):
            if (c1, c2) == (own, target):
                aliases.add(a1)
            if (c2, c1) == (own, target):
                aliases.add(a2)
    return next(iter(aliases)) if len(aliases) == 1 else None


def normalise(condition: str) -> str:
    return DATE.sub("'<date>'", REF.sub(lambda m: f"`{m.group(2)}`", condition))


def usage_of(doc: dict, table: str, columns: set, side: Path) -> dict:
    joins = doc.get("joins") or {}
    filter_tasks: dict = defaultdict(set)
    dedup_tasks: set = set()
    unattributed = 0
    groups: dict = {}
    for name, task in (joins.get("per_task") or {}).items():
        task_id = task.get("task_id", name)
        for join in task.get("joins") or []:
            targets = sorted(join.get("other_tables") or [])
            if targets:
                pairs = sorted([p["own_col"], p["target_col"]] for p in join.get("key_pairs") or [])
                key = (" + ".join(targets), json.dumps(pairs), join.get("join_type") or "", bool(join.get("self_join")))
                group = groups.setdefault(key, {"target": key[0], "pairs": pairs, "join_type": key[2],
                                                "self_join": key[3], "task_ids": set(), "unresolved_task_ids": set()})
                traced = join.get("trace_status") == "complete" and not join.get("pairs_unresolved")
                group["task_ids" if traced else "unresolved_task_ids"].add(task_id)
            if join.get("self_join"):
                continue
            conditions = list(join.get("condition_filters") or [])
            alias = own_alias(join)
            if alias is not None:
                foreign = [(c, any(a == alias and col not in columns for a, col in REF.findall(c))) for c in conditions]
                on_foreign = any(a == alias and col not in columns for a, col in REF.findall(join.get("on") or ""))
                if on_foreign or any(f for _, f in foreign):
                    if any(f for _, f in foreign):
                        dedup_tasks.add(task_id)
                    unattributed += sum(1 for _, f in foreign if not f)
                    continue
            for condition in conditions:
                refs = REF.findall(condition)
                if not refs or alias is None:
                    unattributed += 1
                elif {a for a, _ in refs} == {alias}:
                    filter_tasks[normalise(condition)].add(task_id)
    def ids(values):
        return sorted(values, key=lambda v: (isinstance(v, str), v))
    join_list = [dict(g, task_ids=ids(g["task_ids"]), unresolved_task_ids=ids(g["unresolved_task_ids"]))
                 for g in groups.values()]
    join_list.sort(key=lambda g: (-(len(g["task_ids"]) + len(g["unresolved_task_ids"])), g["target"], json.dumps(g["pairs"]),
                                  g["join_type"]))
    projects: Counter = Counter()
    tt = side / "_tt.json"
    if tt.exists():
        for task in json.loads(tt.read_text(encoding="utf-8")).get("tasks") or []:
            if task.get("projectName"):
                projects[task["projectName"]] += 1
    downstream: dict = defaultdict(set)
    analysis = side / "_join_analysis.json"
    if analysis.exists():
        for name, task in (json.loads(analysis.read_text(encoding="utf-8")).get("per_task") or {}).items():
            for join in task.get("joins") or []:
                if join.get("statement_target"):
                    downstream[join["statement_target"]].add(name)
    return {
        "consumer_tasks": joins.get("consumer_task_count"),
        "projects": [{"name": n, "tasks": c} for n, c in sorted(projects.items(), key=lambda kv: (-kv[1], kv[0]))],
        "joins": join_list,
        "filters": [{"condition": c, "tasks": len(t)}
                    for c, t in sorted(filter_tasks.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
        "dedup_before_join_tasks": len(dedup_tasks),
        "filters_unattributed": unattributed,
        "downstream_tables": [{"table": t, "tasks": len(n)}
                              for t, n in sorted(downstream.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
    }


def join_checks_of(doc: dict, table: str, measured: bool) -> dict | None:
    """What the platform counted about each join's keys, and what it could not count."""
    summary = (doc.get("joins") or {}).get("summary") or []
    verified: dict = {}
    not_verified: dict = {}
    for join in summary:
        check = join.get("cardinality_check")
        if not isinstance(check, dict):
            continue
        target = table if join.get("self_join") or join.get("target_table") == SELF_TARGET else join.get("target_table")
        pairs = sorted([p["own_col"], p["target_col"]] for p in check.get("key_pairs") or join.get("key_pairs") or [])
        key = (str(target), json.dumps(pairs))
        own, other, scope = check.get("own_unique"), check.get("target_unique"), check.get("scope") or {}
        if (check.get("status") == "verified" and check.get("verified") and isinstance(own, bool)
                and isinstance(other, bool) and measured and pairs):
            verified.setdefault(key, {
                "target": key[0], "pairs": pairs, "cardinality": CARDINALITY[(own, other)],
                "own_unique": own, "target_unique": other,
                "own_null_keys": check.get("own_null_keys"), "target_null_keys": check.get("target_null_keys"),
                "own_partition": text_or_none(scope.get("own_dt")),
                "target_partition": text_or_none(scope.get("target_dt")),
                "target_whole_table": scope.get("note") == WHOLE_TARGET,
                "checked_at": text_or_none(check.get("checked_at"))})
        else:
            reason = check.get("reason") or (None if measured else "the probe read no rows")
            not_verified.setdefault(key, {"target": key[0], "pairs": pairs, "status": str(check.get("status")),
                                          "reason": text_or_none(reason)})
    if not verified and not not_verified:
        return None
    return {"verified": [verified[k] for k in sorted(verified)],
            "not_verified": [not_verified[k] for k in sorted(not_verified) if k not in verified]}


def profile_of(path: Path) -> dict:
    data = path.read_bytes()
    doc = json.loads(data.decode("utf-8"))
    version = doc.get("schema_version")
    if version not in KNOWN_VERSIONS:
        raise ValueError(f"{path.name}: export format {version} is not one of {sorted(KNOWN_VERSIONS)}")
    tab = doc["table"]
    table = f"{tab['db']}.{tab['table']}"
    plat = doc.get("platform") or {}
    over = doc.get("overview") or {}
    status = over.get("stats_status")
    measured = status != "empty"
    dropped: list = []
    if not measured:
        dropped.append({"what": "measurements", "reason": "the probe read no rows"})
    dt_col, data_date = tab.get("dt_col"), over.get("data_date")
    coverage = []
    if measured:
        for item in over.get("source_coverage") or []:
            rest = [(k, v) for k, v in item.items() if k != "cnt"]
            if len(rest) == 1:
                coverage.append({"column": rest[0][0], "value": text_or_none(rest[0][1]), "rows": item.get("cnt") or 0})
    grain = []
    if measured:
        for test in (over.get("grain") or {}).get("tested") or []:
            if "dup_groups" not in test:
                dropped.append({"what": f"grain test {'+'.join(test['cols'])}",
                                "reason": "the exporter reports an error"})
                continue
            grain.append({"columns": list(test["cols"]), "duplicate_groups": test["dup_groups"],
                          "duplicate_rows": test.get("dup_rows"),
                          "keys_have_null_or_empty": test.get("keys_have_null_or_empty"),
                          **({"source": grain_source(test["source"])} if test.get("source") else {})})
    people = people_of(doc)
    suspected = set((doc.get("llm") or {}).get("inferences", {}).get("sensitive_candidates") or [])
    fields = [{**f, "suspected_sensitive": True} if f["name"] in suspected else f for f in doc.get("fields") or []]
    guesses = Guesses(doc, people)
    checks = join_checks_of(doc, table, measured)
    description = table_description(plat, people, dropped)
    columns = [column_of(f, measured, dropped, guesses) for f in fields]
    key = primary_key_of(fields, dropped)
    dropped += misplaced_marks(fields, people)
    more = {"source_conflict": source_conflict_of(over, coverage, dropped) if measured else None,
            "snapshot_leads": snapshot_leads_of(over, fields, dropped) if measured else None,
            "risks": risks_of(over, people, dropped), "quality_checks": quality_checks_of(doc, people, dropped),
            "candidates": guesses.of_table(over, fields, measured, dropped)}
    return {
        "doc_format": "table-profile/1",
        "table": table,
        "source": {"exporter": EXPORTER, "exporter_version": version, "generated_at": doc.get("generated_at"),
                   "file": path.name, "sha256": hashlib.sha256(data).hexdigest()},
        "platform": {"table_alias": plat.get("table_alias"),
                     **({"description": description} if description else {}), "lifecycle": plat.get("lifecycle"),
                     "data_level": text_or_none(plat.get("data_level")),
                     "sensitive_level": text_or_none(plat.get("sensitive_level")),
                     "partition_columns": list(tab.get("partition_cols") or over.get("partition_cols") or []),
                     **({"primary_key": key} if key else {}),
                     "write_mode": over.get("write_mode"), "ddl": plat.get("ddl")},
        "probe": {"status": status, "mode": over.get("stats_mode"), "rows": over.get("row_count"),
                  "data_date": data_date,
                  "partitions": {dt_col: str(data_date)} if dt_col and data_date else {},
                  "not_collected": [str(n) for n in over.get("not_collected") or []]},
        "grain_tests": grain,
        "source_coverage": coverage,
        "columns": columns,
        **({"join_checks": checks} if checks else {}),
        **{key: value for key, value in more.items() if value},
        "usage": usage_of(doc, table, {f["name"] for f in fields}, path.parent / SIDE),
        "dropped": dropped,
    }


def structure_of(path: Path) -> dict:
    """The table's columns as the platform lists them, partition columns last."""
    doc = json.loads(path.read_bytes().decode("utf-8"))
    tab = doc["table"]
    partitions = [str(c).lower() for c in tab.get("partition_cols") or (doc.get("overview") or {}).get("partition_cols") or []]
    schema, people = [], people_of(doc)
    for field in doc.get("fields") or []:
        name = str(field["name"]).lower()
        description = prose(field.get("description"), people)
        schema.append({"name": name, "type": field.get("type") or "", "comment": clean(field.get("comment") or ""),
                       **({"description": description} if description else {}),
                       "ordinal": len(schema), "partition": name in partitions})
    for name in partitions:
        if name not in {c["name"] for c in schema}:
            schema.append({"name": name, "type": "string", "comment": "", "ordinal": len(schema), "partition": True})
    return {"table_name": f"{tab['db']}.{tab['table']}", "schema": schema}


def main(argv: list[str]) -> int:
    schema_out = None
    if "--schema-out" in argv:
        at = argv.index("--schema-out")
        if at + 1 >= len(argv):
            print(__doc__, file=sys.stderr)
            return 2
        schema_out = Path(argv[at + 1])
        argv = argv[:at] + argv[at + 2:]
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    src, out = Path(argv[0]), Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    if schema_out:
        schema_out.mkdir(parents=True, exist_ok=True)
    code = 0
    for path in sorted(src.glob(f"*/{PREFIX}*.json")):
        try:
            profile = scrub(profile_of(path))
        except ValueError as error:
            print(error, file=sys.stderr)
            code = 2
            continue
        text = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
        (out / f"{profile['table']}.json").write_text(text, encoding="utf-8")
        if schema_out:
            structure = scrub(structure_of(path))
            text = json.dumps(structure, ensure_ascii=False, indent=2) + "\n"
            (schema_out / f"{structure['table_name']}.json").write_text(text, encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
