"""Turn a platform's per-table export into ``table-profile/1`` files, one per table.

    python3 table_detail_to_profile.py <export dir> <out dir> [--schema-out <dir>]

``--schema-out`` also writes each table's column list (name, type, comment, description,
partition columns) as rich table metadata, ``{"table_name", "schema": [...]}``, which ``--schema`` /
``--schema-fallback`` read: the structure of a table the schema file lacks.

The export dir holds one folder per table, each with ``表语义_<db.table>.json`` and, when
the platform wrote them, ``实测/downstream_join/_tt.json`` (the downstream task list) and
``_join_analysis.json``. The profile keeps what the platform states or measured, and the
exporter's guesses apart from it:

- people (owners, task owners; any e-mail address left in a text is masked) never reach the
  profile;
- a column's long description is kept as the platform words it, and the columns it marks as the
  primary key under ``platform.primary_key``: declared, not measured. A mark that holds
  neither true nor false is listed in ``dropped``;
- the unit and the value meanings the exporter guessed go under ``columns[].candidates``
  with their source, confidence and evidence, never among the facts. A guess that names no
  unit, a meaning that only repeats its value, and a meaning of a value nobody saw are left
  out; the exporter's other inference (``llm.*``) is too;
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

import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

EXPORTER = "table_detail_info"
KNOWN_VERSIONS = {"1.1"}
PREFIX = "表语义_"
SIDE = Path("实测") / "downstream_join"
EQ = re.compile(r"`(\w+)`\.`(\w+)`\s*=\s*`(\w+)`\.`(\w+)`")
REF = re.compile(r"`(\w+)`\.`(\w+)`")
DATE = re.compile(r"'\d{8}'|'\d{4}-\d{2}-\d{2}'")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_NUMBER = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
NUMERIC = re.compile(r"^(decimal|numeric|double|float|real|tinyint|smallint|int|integer|bigint)\b", re.IGNORECASE)
NO_UNIT = {"", "unknown", "none", "null", "n/a", "无", "未知", "日期", "时间", "date", "time"}  # a guess that names no unit
RESTATED = re.compile(r"取值为\s*[“\"'「『]?(.*?)[”\"'」』]")  # "the rows whose value is X": no meaning
CJK = re.compile(r"[\u4e00-\u9fff]")
MAX_WRAPPING = 15
INFERRED = "exporter_inference"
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


def people_of(doc: dict) -> list[str]:
    """The names the export gives its owners by, longest first."""
    people = {(doc.get("platform") or {}).get("owner_name")}
    for task in doc.get("quality_tasks") or []:
        people |= {task.get(key) for key in ("taskOwner", "ownerName", "owner_name")}
    return sorted((p for p in people if isinstance(p, str) and len(p) > 1 and "@" not in p),
                  key=lambda p: (-len(p), p))


def without_people(text: str, people: list) -> str:
    text = EMAIL.sub("<email>", clean(text))
    for person in people:
        text = text.replace(person, "<person>")
    return text


def description_of(field: dict, people: list) -> dict:
    """``{"description": text}`` of a column the platform describes, else nothing."""
    text = without_people(str(field.get("description") or ""), people).strip()
    return {"description": PHONE.sub("<phone>", ID_NUMBER.sub("<id>", text))} if text else {}


def primary_key_of(fields: list, dropped: list) -> list[str]:
    """The columns the platform marks as the primary key. An export may hold a type or a code
    where the mark belongs: that says nothing."""
    key = []
    for field in fields:
        mark = str((field.get("platform_constraint") or {}).get("isPk") or "").strip().lower()
        if mark == "true":
            key.append(field["name"])
        elif mark not in ("", "false", "none"):
            dropped.append({"what": f"primary key mark of {field['name']}", "reason": "it holds neither true nor false"})
    return key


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
    return bool(field.get("sensitivity_level") or prof.get("platform_masked") or enum.get("platform_masked"))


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

    def __init__(self, doc: dict) -> None:
        llm = doc.get("llm") or {}
        self.model = llm.get("model")
        self.meanings = (llm.get("inferences") or {}).get("enum_meanings") or {}
        self.people = people_of(doc)

    def _signed(self, confidence, evidence) -> dict:
        text = None if evidence is None else without_people(str(evidence), self.people)
        if text and len(text) > MAX_EVIDENCE:
            text = text[:MAX_EVIDENCE] + "…"
        return {"source": INFERRED, "model": text_or_none(self.model), "confidence": text_or_none(confidence),
                "evidence": text}

    def of(self, field: dict, seen: set) -> dict:
        found = {}
        unit = field.get("unit_llm")
        if isinstance(unit, dict) and str(unit.get("unit") or "").strip().lower() not in NO_UNIT:
            found["unit"] = {"value": clean(str(unit["unit"])).strip(),
                             **self._signed(unit.get("confidence"), unit.get("evidence"))}
        guess = self.meanings.get(field["name"])
        if isinstance(guess, dict) and isinstance(guess.get("meanings"), dict) and not private(field):
            values = {}
            for value, meaning in guess["meanings"].items():
                value, meaning = clean(str(value)), clean(str(meaning or "")).strip()
                if value in seen and meaning and not restates(value, meaning):
                    values[value] = meaning
            if values:
                found["meanings"] = {"values": dict(sorted(values.items())),
                                     **self._signed(guess.get("confidence"), guess.get("evidence"))}
        return found


def column_of(field: dict, measured: bool, dropped: list, guesses: Guesses) -> dict:
    col = {**facts_of(field, measured, dropped), **description_of(field, guesses.people)}
    seen = {item["value"] for item in (col.get("values") or {}).get("items") or []}
    candidates = guesses.of(field, seen)
    if candidates:
        col["candidates"] = candidates
    return col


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
                          "keys_have_null_or_empty": test.get("keys_have_null_or_empty")})
    fields = doc.get("fields") or []
    guesses = Guesses(doc)
    checks = join_checks_of(doc, table, measured)
    key = primary_key_of(fields, dropped)
    return {
        "doc_format": "table-profile/1",
        "table": table,
        "source": {"exporter": EXPORTER, "exporter_version": version, "generated_at": doc.get("generated_at"),
                   "file": path.name, "sha256": hashlib.sha256(data).hexdigest()},
        "platform": {"table_alias": plat.get("table_alias"), "lifecycle": plat.get("lifecycle"),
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
        "columns": [column_of(f, measured, dropped, guesses) for f in fields],
        **({"join_checks": checks} if checks else {}),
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
        schema.append({"name": name, "type": field.get("type") or "", "comment": clean(field.get("comment") or ""),
                       **description_of(field, people),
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
