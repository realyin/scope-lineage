"""``observations.json``: what the data showed when a person ran a catalog probe.

The file sits in the catalog directory next to ``catalog.yaml`` and only the tool writes it
(``catalog probes record``): JSON, entries sorted by probe, partition and run date. Each
entry is one result of one probe -- its ``about`` copied from the probe, the SQL exactly as
it ran, the partitions it read, the counts or values it returned. An observation is a fact
about the data, not a claim of the catalog: fixing the catalog after it (listing the value,
correcting a cardinality) leaves it current. It goes stale only when the catalog no longer
resolves its ``about`` to the same SQL inputs (``probes.resolve``).

``catalog build`` carries the entries into ``ontology.json`` (``observations``, each with its
``state``); ``catalog validate`` reads the latest current entry of each probe against the
catalog as it is now and warns on all or nothing -- never on a share or a threshold. Most
warnings are a contradiction; those that may also mean something else say what:

- ``observed_no_match``: a reference found keys and reference keys, and none of them match;
- ``observed_cardinality_contradicted``: a fanout found a key held by more than one instance
  of the table's concept while a relation the column carries says one per key;
- ``observed_grain_duplicates``: a grain key repeats inside one partition read;
- ``observed_grain_repeats_across_partitions``: a grain key repeats, but only across the
  partitions of a column read whole -- the grain may lack that column, or the identifier be
  unique per its value (``scope.by``); the catalog's own grain leaves partition columns out,
  so this is no contradiction by itself;
- ``observed_code_unlisted``: a column whose values are the codes of listed code sets holds
  a value none of them lists;
- ``observed_spellings_disjoint``: an overlap found keys in a column bound as an identifier
  and keys in the tables that spell it another way, and none of them match -- a wrong
  binding, or tables holding disjoint instances of the identifier;
- ``observed_code_not_in_lookup``: a column whose values are the codes of looked-up code sets
  holds a value no row of the dictionary tables (filter applied, every partition up to the
  day) has as its code -- or the dictionary lost old codes with partitions removed;
- ``observed_attribute_values_disagree``: two columns bound to one ``descriptive`` or
  ``time`` attribute of the same instances hold equal values on none of the instances read in
  both, and different ones on some -- or the two tables hold values of different moments
  (the category is a rough proxy for values that do not move with the day);
- ``observed_report_rows_missing``: a report names rows its view does not hold in the period
  read -- misspelt, gone, or without a figure that period;
- ``observed_report_rows_unnamed``: its view holds rows the report names nowhere, and no
  additive group takes the ``rest``;
- ``observed_report_rows_repeated``: a row is there more than once for the same values of the
  view's other columns -- a dimension, or a column to pin, may be missing from the view;
- ``observed_report_total_differs``: a total is further from the sum of the group it
  ``covers`` than rounding can make;
- ``observation_stale``: the catalog resolves the probe differently now, and no current
  observation of the same check (kind, table, column; of a report also the view and the total
  row) has been recorded since.

``catalog probes drop-stale`` removes the stale entries; removing an entry by hand is safe
too (validation reads what is left), adding or changing one by hand bypasses ``record``.
No file, or a file with no entry, changes no output of either command.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping

from .model import OBSERVATIONS_FILE, OBSERVATIONS_SCHEMA, Catalog, Finding
from . import report_probes
from .probes import COLUMNS, VALUE_ROWS, WARNING_CATEGORIES, _View, resolve

__all__ = ["OBSERVATIONS_FILE", "OBSERVATIONS_SCHEMA", "add_observation", "code_judge", "dump",
           "entries", "latest_current", "observation_findings", "result_of", "splits_partitions",
           "unlisted_values", "with_states"]
LIST_KEY = "observations"
MAX_VALUES = VALUE_ROWS - 1
_SHOWN = 10
_INTEGER = re.compile(r"-?[0-9]+")
_NOT_DIGIT = re.compile(r"[^0-9]")


# ------------------------------------------------------------------ recording


def splits_partitions(about: Mapping, reads_all) -> bool:
    """Whether a grain probe reads a partition column of its table whole that is not a grain
    column: only then can a key repeat across partitions and not inside one."""
    return any(r["table"] == about["table"] and r["column"] not in about.get("columns", ())
               for r in reads_all or [])


def result_of(kind: str, rows: list, *, split: bool = False, about: Mapping | None = None,
              columns: Iterable[str] = ()) -> dict | str:
    """The ``result`` of an observation from the rows a probe returned, or why they cannot
    be one: every count a non-negative integer, and the counts consistent with each other.
    ``split``: a grain probe reads a partition column whole (``splits_partitions``); when it
    does not, a key repeating at all repeats inside one partition. ``about`` and ``columns``
    are the probe's: a report's kinds read them."""
    if kind in report_probes.REPORT_KINDS:
        return report_probes.result_of(kind, rows, about or {}, columns, _count)
    if kind == "code_values":
        return _values(rows)
    if len(rows) != 1:
        return f"a {kind} probe returns one row, not {len(rows)}"
    counts = {}
    for name, cell in zip(COLUMNS[kind], rows[0]):
        number = _count(cell)
        if isinstance(number, str):
            return f"{name} {number}"
        counts[name] = number
    problem = _CONSISTENT[kind](counts)
    if not problem and kind == "grain" and not split and \
            counts["partition_duplicate_keys"] != counts["duplicate_keys"]:
        problem = ("partition_duplicate_keys differs from duplicate_keys, and no partition "
                   "column is read whole: every repeat is inside the partition read")
    return problem if problem else counts


def _count(cell) -> int | str:
    if cell is None or cell == "null":
        return "is null: a count over nothing proves nothing"
    if isinstance(cell, bool):
        return "is not an integer"
    if isinstance(cell, str) and _INTEGER.fullmatch(cell.strip()):
        cell = int(cell.strip())
    if not isinstance(cell, int):
        return f"is not an integer ({cell!r})"
    return cell if cell >= 0 else "is negative"


def _reference(c: Mapping) -> str | None:
    if c["rows"] < 1:
        return "rows must be at least 1: a table read empty proves nothing"
    if c["ref_keys"] < 1:
        return ("ref_keys is 0: the reference tables read empty that day (not loaded yet, or "
                "another date format); nothing is proven")
    if not c["non_null"] <= c["rows"]:
        return "non_null is more than rows"
    if not c["keys"] <= c["non_null"] or (c["keys"] == 0) != (c["non_null"] == 0):
        return "keys does not fit non_null"
    if not c["matched_keys"] <= min(c["keys"], c["ref_keys"]):
        return "matched_keys is more than keys or ref_keys"
    if not c["matched_keys"] <= c["matched_rows"] <= c["non_null"]:
        return "matched_rows does not fit matched_keys and non_null"
    if (c["matched_keys"] == 0) != (c["matched_rows"] == 0):
        return "matched_rows does not fit matched_keys"
    return None


def _fanout(c: Mapping) -> str | None:
    if c["keys"] < 1:
        return "keys must be at least 1: no key held proves nothing"
    if c["shared_keys"] > c["keys"]:
        return "shared_keys is more than keys"
    return None


def _grain(c: Mapping) -> str | None:
    if c["rows"] < 1:
        return "rows must be at least 1: a table read empty proves nothing"
    keyed = c["rows"] - c["null_key_rows"]
    if keyed < 0:
        return "null_key_rows is more than rows"
    if c["keys"] > keyed or (c["keys"] == 0) != (keyed == 0):
        return "keys does not fit the rows with a key"
    if c["duplicate_keys"] > c["keys"]:
        return "duplicate_keys is more than keys"
    if (c["duplicate_keys"] == 0) != (c["keys"] == keyed):
        return "duplicate_keys does not fit: no key repeats exactly when keys equals keyed rows"
    if c["partition_duplicate_keys"] > c["duplicate_keys"]:
        return "partition_duplicate_keys is more than duplicate_keys"
    return None


def _agreement(c: Mapping) -> str | None:
    if c["rows"] < 1:
        return "rows must be at least 1: no instance read in both tables proves nothing"
    if c["both_null"] + c["one_null"] + c["equal"] + c["differ"] != c["rows"]:
        return "both_null, one_null, equal and differ do not add up to rows"
    return None


_CONSISTENT = {"reference": _reference, "fanout": _fanout, "grain": _grain,
               "overlap": _reference, "lookup": _reference, "agreement": _agreement}


def _values(rows: list) -> dict | str:
    if not rows:
        return "no row back: a value list over nothing proves nothing"
    if len(rows) > VALUE_ROWS:
        return f"a value list returns at most {VALUE_ROWS} rows, not {len(rows)}"
    seen, values, nulls = set(), [], None
    for at, row in enumerate(rows):
        if len(row) != 2:
            return "a value row has two cells, value and cnt"
        value, cell = row
        count = _count(cell)
        if isinstance(count, str):
            return f"cnt {count}"
        null = value is None or value == "null"
        if not null and (isinstance(value, bool) or not isinstance(value, (str, int))):
            return f"a value is not text ({value!r})"
        key = None if null else str(value)
        if key in seen:
            return f"the value {'NULL' if null else repr(key)} is listed twice"
        seen.add(key)
        if at >= MAX_VALUES:
            continue  # the 51st row only says the list is not complete
        if null:
            nulls = count
        else:
            values.append({"value": key, "cnt": count})
    return {"values": values, "nulls": nulls, "complete": len(rows) < VALUE_ROWS}


def _same(observation: Mapping) -> tuple:
    """One observation: the same probe on the same partition values run the same day."""
    return (observation["probe"],
            tuple(p["value"] for p in observation["partitions"]), observation["on"])


def _day(value: str) -> tuple:
    """A partition value as a day to sort by: its digits as a number (``2026-11-30`` and
    ``20261130`` are one day), then the text; no digit sorts first."""
    digits = _NOT_DIGIT.sub("", value)
    return (int(digits) if digits else -1, value)


def _order(observation: Mapping) -> tuple:
    """Oldest first within a probe: by the day the partitions hold, then the run date."""
    return (observation["probe"],
            tuple(_day(p["value"]) for p in observation["partitions"]), observation["on"])


def add_observation(observations: list[dict], new: dict) -> tuple[list[dict], bool]:
    """``(the entries with new in its place, whether it was added)``. The same probe on the
    same partitions run the same day is one observation: the same result again is not added;
    another result is refused (``ValueError``) -- neither kept nor overwritten silently."""
    for old in observations:
        if _same(old) == _same(new):
            if old["result"] == new["result"]:
                return observations, False
            raise ValueError(
                f"{new['probe']} on {_partitions_text(new)} run {new['on']} is already recorded "
                "with another result; the data changed or another query ran -- record it under "
                "another run date only if it really ran then")
    return sorted([*observations, new], key=_order), True


def dump(observations: list[dict]) -> str:
    return json.dumps({LIST_KEY: sorted(observations, key=_order)}, ensure_ascii=False,
                      indent=2) + "\n"


# ------------------------------------------------------------------ reading


def entries(catalog: Catalog) -> list[dict]:
    data = catalog.observations.data if catalog.observations is not None else None
    items = data.get(LIST_KEY) if isinstance(data, dict) else None
    return [item for item in items or [] if isinstance(item, dict)]


def with_states(document: Mapping, observations: list[dict]) -> list[dict]:
    """Each observation with ``state`` -- ``current``, or ``stale`` with ``stale_because`` --
    resolved against the built lists of ``document``, in file order."""
    found, cache, view = [], {}, _View(document)
    for observation in sorted(observations, key=_order):
        key = observation["probe"]
        if key not in cache:
            now = resolve(document, observation["kind"], observation["about"], view)
            cache[key] = None if now == observation["about"] else (
                now if isinstance(now, str) else "about_changed")
        stale = cache[key]
        found.append({**observation, "state": "current" if stale is None else "stale",
                      **({"stale_because": stale} if stale else {})})
    return found


def latest_current(stated: list[dict]) -> dict[str, dict]:
    """``{probe: its latest current observation}`` -- the one observation of a probe that
    ``catalog validate`` judges and every reader shows (``catalog.observed``): latest by the
    day its partitions hold, then by run date (``_order``)."""
    latest: dict[str, dict] = {}
    for observation in sorted(stated, key=_order):
        if observation.get("state") == "current":
            latest[observation["probe"]] = observation  # oldest first: the last one is the latest
    return latest


def check_of(observation: Mapping) -> tuple:
    """What an observation checks whatever its SQL inputs: kind, table and column (of a report,
    the view and total row too). A stale observation is superseded once a current one of the
    same check is recorded."""
    about = observation["about"]
    if observation["kind"] in report_probes.REPORT_KINDS:
        return (observation["kind"], about.get("table"), *report_probes.check_key(about))
    return (observation["kind"], about.get("table"), about.get("column"))


def stated_observations(catalog: Catalog) -> list[dict]:
    """The catalog's observations with their states (``with_states``); [] when it has none."""
    observations = entries(catalog)
    if not observations:
        return []
    from .build import _lists  # build imports validate, which imports this module

    return with_states(_lists(catalog), observations)


def observation_findings(catalog: Catalog) -> list[Finding]:
    """The warnings of a catalog's observations; [] when it has none."""
    stated = stated_observations(catalog)
    if not stated:
        return []
    from .build import _lists

    view = _View(_lists(catalog))
    findings = []
    stale = set()
    checked = {check_of(o) for o in stated if o["state"] == "current"}
    for observation in stated:
        if observation["state"] == "stale" and observation["probe"] not in stale \
                and check_of(observation) not in checked:
            stale.add(observation["probe"])
            findings.append(_stale(observation))
    latest = latest_current(stated)
    for probe in sorted(latest):
        observation = latest[probe]
        findings += _RULES[observation["kind"]](view, observation)
    return findings


def _where(observation: Mapping) -> str:
    return f"{_partitions_text(observation)}, run {observation['on']}"


def _partitions_text(observation: Mapping) -> str:
    read = [f"{p['table']}.{p['column']}{p.get('op', '=')}{p['value']}"
            for p in observation["partitions"]]
    return ", ".join(read) if read else "every partition"


def _whole(observation: Mapping) -> str:
    whole = sorted({f"{r['table']}.{r['column']}" for r in observation.get("reads_all") or []})
    return f"; read whole: {', '.join(whole)}" if whole else ""


def _stale(observation: Mapping) -> Finding:
    about = observation["about"]
    what = ".".join(part for part in (about.get("table"), about.get("column")) if part)
    return Finding(
        "observation_stale", None, observation["probe"],
        f"the {observation['kind']} probe on {what} no longer fits the catalog "
        f"({observation['stale_because']}): its observations are kept but not read; "
        "generate the probes again and record the new one (this warning then goes), or "
        "remove them with `catalog probes drop-stale`")


def _no_match(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    if not (r["keys"] > 0 and r["ref_keys"] > 0 and r["matched_keys"] == 0):
        return []
    references = ", ".join(f"{e['table']}.{e['column']}" for e in about["reference"])
    return [Finding(
        "observed_no_match", None, f"{about['table']}.{about['column']}",
        f"none of its {r['keys']} key(s) is among the {r['ref_keys']} key(s) of "
        f"{references} ({_where(observation)}{_whole(observation)}{_per_text(about)}): the "
        f"column may not hold {about['identifier']}; read its binding")]


def _per_text(about: Mapping) -> str:
    """How a key of an identifier unique only per another was compared (none without)."""
    if not about.get("per"):
        return ""
    own = ", ".join(f"{about['table']}.{c}" for c in about["per"])
    return (f"; each key compared with its parent {own} alongside: a key naming an instance "
            "under another parent than the row's does not match either")


def _contradicted(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    if r["shared_keys"] == 0:
        return []
    representation = next((x for x in view.representations if x["table"] == about["table"]), None)
    binding = next((b for b in (representation or {}).get("bindings") or []
                    if b["column"].lower() == about["column"]
                    and b.get("to") == "foreign_identifier"), None)
    if binding is None:
        return []
    findings = []
    carried = view.carried(representation, binding)
    for relation in carried:
        end = view.holder_end(representation, relation)
        said = relation["cardinality"].get(end or "")
        if said not in ("1", "0..1"):
            continue
        others = [_said(view, representation, o) for o in carried if o is not relation]
        # the column names no relation and fits several: which one it carries is not written
        also = (f"; the column names no relation and may carry {', '.join(others)} instead"
                if others else "")
        findings.append(Finding(
            "observed_cardinality_contradicted", None, relation["id"],
            f"{r['shared_keys']} of {r['keys']} key(s) of {about['table']}.{about['column']} "
            f"are held by more than one {relation[end]} (counted by "
            f"{', '.join(about['holder']['columns'])}; {_where(observation)}"
            f"{_whole(observation)}), and the cardinality says {relation[end]}: {said} per one "
            f"{relation['to' if end == 'from' else 'from']}{also}"))
    return findings


def _said(view, representation: dict, relation: dict) -> str:
    """``rel:x (concept: 0..*)``: a relation and what it says on the table concept's end."""
    end = view.holder_end(representation, relation)
    if end is None:
        return f"{relation['id']} (the table's end unclear)"
    return f"{relation['id']} ({relation[end]}: {relation['cardinality'].get(end, '?')})"


def _duplicates(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    columns = ", ".join(about["columns"])
    if r["partition_duplicate_keys"]:
        across = r["duplicate_keys"] - r["partition_duplicate_keys"]
        more = f"; {across} more repeat only across partitions read whole" if across > 0 else ""
        return [Finding(
            "observed_grain_duplicates", None, about["table"],
            f"{r['partition_duplicate_keys']} of {r['keys']} key(s) of ({columns}) are on more "
            f"than one row of one partition ({_where(observation)}{_whole(observation)}{more})")]
    if r["duplicate_keys"] == 0:
        return []
    whole = sorted({x["column"] for x in observation.get("reads_all") or []
                    if x["table"] == about["table"] and x["column"] not in about["columns"]})
    return [Finding(
        "observed_grain_repeats_across_partitions", None, about["table"],
        f"{r['duplicate_keys']} of {r['keys']} key(s) of ({columns}) repeat across the "
        f"partitions of {', '.join(whole) or 'a column read whole'} and never inside one "
        f"({_where(observation)}{_whole(observation)}): either the grain lacks "
        f"{', '.join(whole) or 'that column'}, or the identifier is unique only per its value "
        "(scope.by); partition columns are left out of a grain, so this alone is no "
        "contradiction")]


def judged_code_sets(view, table: str, column: str) -> list[dict] | None:
    """The code sets a column's values are checked against, or None when they are not:
    the one binding of the column with code sets holds the codes themselves (``holds``
    absent or ``[code]``), maps nothing (``code_map``), and each of its code sets lists its
    values (no ``lookup``, at least one value)."""
    representation = next((x for x in view.representations if x["table"] == table), None)
    bindings = [b for b in (representation or {}).get("bindings") or []
                if b["column"].lower() == column and view.index.held_code_sets(b)]
    if len(bindings) != 1:
        return None
    binding = bindings[0]
    if binding.get("holds", ["code"]) != ["code"] or binding.get("code_map"):
        return None
    sets = [view.code_set(ref) for ref in view.index.held_code_sets(binding)]
    if any(s is None or s.get("lookup") or not s.get("values") for s in sets):
        return None
    return sets


def unlisted_values(view, table: str, column: str, values: list) -> list | None:
    """The values read (``{value, cnt}``) that no code set of the column lists, in the order
    read, or None when the column is not judged (``judged_code_sets``). ``catalog validate``
    and every reader judge with this one function."""
    sets = judged_code_sets(view, table, column)
    if sets is None:
        return None
    listed = {str(v["value"]) for s in sets for v in s["values"]}
    return [v for v in values if v["value"] not in listed]


def code_judge(document: Mapping):
    """``(table, column, values) -> unlisted_values`` over a built document's lists."""
    view = _View(document)
    return lambda table, column, values: unlisted_values(view, table, column, values)


def _unlisted(view, observation) -> list[Finding]:
    about = observation["about"]
    unlisted = unlisted_values(view, about["table"], about["column"],
                               observation["result"]["values"])
    sets = judged_code_sets(view, about["table"], about["column"])
    if not unlisted:
        return []
    shown = ", ".join(f"{v['value']!r} ({v['cnt']} row(s))" for v in unlisted[:_SHOWN])
    more = f" and {len(unlisted) - _SHOWN} more" if len(unlisted) > _SHOWN else ""
    partial = "" if observation["result"]["complete"] else "; only the 50 most frequent values were read"
    return [Finding(
        "observed_code_unlisted", None, f"{about['table']}.{about['column']}",
        f"holds {len(unlisted)} value(s) not listed in {', '.join(s['id'] for s in sets)}: "
        f"{shown}{more} ({_where(observation)}{_whole(observation)}{partial})")]


def _disjoint(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    if not (r["keys"] > 0 and r["ref_keys"] > 0 and r["matched_keys"] == 0):
        return []
    references = ", ".join(f"{e['table']}.{e['column']}" for e in about["reference"])
    return [Finding(
        "observed_spellings_disjoint", None, f"{about['table']}.{about['column']}",
        f"none of its {r['keys']} key(s) is among the {r['ref_keys']} key(s) of {references} "
        f"({_where(observation)}{_whole(observation)}{_per_text(about)}), which bind "
        f"{about['identifier']} under another name: the two columns are bound to one "
        "identifier and share no value. Either one of the bindings is wrong, or the tables "
        "hold disjoint instances of it (two sources, say); this alone is no contradiction")]


def _not_in_lookup(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    if not (r["keys"] > 0 and r["ref_keys"] > 0 and r["matched_keys"] < r["keys"]):
        return []
    dictionaries = "; ".join(
        f"{e['table']}.{e['column']}"
        + (f" where {', '.join(f'{k} = {v!r}' for k, v in e['filter'].items())}"
           if e["filter"] else "")
        for e in about["lookup"])
    missing = r["keys"] - r["matched_keys"]
    return [Finding(
        "observed_code_not_in_lookup", None, f"{about['table']}.{about['column']}",
        f"{missing} of its {r['keys']} value(s) ({r['non_null'] - r['matched_rows']} row(s)) "
        f"are no code of {dictionaries} ({r['ref_keys']} code(s); {_where(observation)}"
        f"{_whole(observation)}): looking them up finds nothing; the column's code_values "
        "probe lists its values. The dictionary was read up to the day: it holds every code "
        "only when each partition is whole or none has been removed; a dictionary loading "
        "each day's changes with old partitions removed lacks old codes")]


def _disagree(view, observation) -> list[Finding]:
    """Only descriptive and time attributes: the category is a proxy for "does not move with
    the day". Two tables loaded at different hours can disagree on every instance's balance
    or state; a time attribute that moves every day (a last-update time) can too, so this
    may also fire on a catalog the data agrees with."""
    r, about = observation["result"], observation["about"]
    if not (r["equal"] == 0 and r["differ"] > 0):
        return []
    entry = view.index.get(about["attribute"])
    if entry is None or entry.type != "attribute" or entry.obj.get("category") not in WARNING_CATEGORIES:
        return []
    against = about["against"]
    return [Finding(
        "observed_attribute_values_disagree", None, f"{about['table']}.{about['column']}",
        f"equals {against['table']}.{against['column']} on none of the {r['rows']} row(s) "
        f"joined on ({', '.join(about['key'])}) = ({', '.join(against['key'])}): "
        f"{r['differ']} differ, {r['one_null']} NULL on one side, {r['both_null']} on both "
        f"({_where(observation)}{_whole(observation)}); both are bound to "
        f"{about['attribute']} ({entry.obj['category']}) of one instance: one may hold another "
        "format or meaning, or the two tables hold values of different moments")]


def _report_view(view, about: Mapping) -> tuple[Mapping | None, str]:
    """The view of the report an observation read, and how a message names what was pinned."""
    report = next((r for r in view.reports if r["table"] == about["table"]), None)
    pinned = ", ".join(f"{c} = {_row(v)}" for c, v in about["fix"].items())
    return (report_probes.view_of(report, about) if report else None,
            f" with {pinned}" if pinned else "")


def _row(value: str | None) -> str:
    return "NULL" if value is None else repr(value)


def _rows_shown(values: list) -> str:
    more = f" and {len(values) - _SHOWN} more" if len(values) > _SHOWN else ""
    return ", ".join(_row(v) for v in values[:_SHOWN]) + more


def _report_rows(view, observation) -> list[Finding]:
    about = observation["about"]
    layout, pinned = _report_view(view, about)
    if layout is None:
        return []
    verdict = report_probes.row_verdict(layout, about["column"], observation["result"])
    where, read = f"{about['table']}.{about['column']}", _where(observation)
    findings = []
    if verdict["missing"]:
        findings.append(Finding(
            "observed_report_rows_missing", None, where,
            f"the report names {_rows_shown(verdict['missing'])}, which the column does not "
            f"hold{pinned} ({read}): misspelt, no longer written, or without a row that period"))
    if verdict["unnamed"]:
        findings.append(Finding(
            "observed_report_rows_unnamed", None, where,
            f"holds {_rows_shown(verdict['unnamed'])}{pinned} ({read}), which the report names "
            "nowhere, and no additive group takes the rest: say what these rows are"))
    if verdict["repeated"]:
        along = f" and ({', '.join(about['with'])})" if about["with"] else ""
        findings.append(Finding(
            "observed_report_rows_repeated", None, where,
            f"{_rows_shown(verdict['repeated'])} on more than one row for the same value"
            f"{along}{pinned} ({read}): the view may lack a dimension or a column to pin"))
    return findings


def _report_total(view, observation) -> list[Finding]:
    r, about = observation["result"], observation["about"]
    differ = [m for m in r["measures"] if m["differ"]]
    layout, pinned = _report_view(view, about)
    if layout is None or not differ:
        return []
    group = report_probes.total_group(layout, about["column"], about["total"])
    shown = ", ".join(f"{m['column']} ({m['differ']} of {r['compared']})" for m in differ)
    return [Finding(
        "observed_report_total_differs", None, f"{about['table']}.{about['column']}",
        f"the row {_row(about['total'])} is not the sum of {group!r}, which it covers"
        f"{pinned}, in {shown} comparison(s) ({_where(observation)}): it may cover other rows, "
        "a row may be in the wrong group, or the measure does not add up")]


_RULES = {
    "reference": _no_match,
    "fanout": _contradicted,
    "grain": _duplicates,
    "code_values": _unlisted,
    "overlap": _disjoint,
    "lookup": _not_in_lookup,
    "agreement": _disagree,
    "report_rows": _report_rows,
    "report_total": _report_total,
}
