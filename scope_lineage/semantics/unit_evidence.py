"""What a table's columns are counted in: candidate units with the evidence for each.

Nothing here confirms a unit. Per numeric column the evidence is gathered and compared:

- ``column_comment``: the column's own comment, or its long description, states a unit
  (``单位：万元``);
- ``table_comment``: the table's comment does, for its amount columns;
- ``sql``: the value's sources state one and the SQL passes it on, converted by the
  constants it is multiplied or divided by (a 万元 value times 10000 is in 元);
- ``conversion``: the SQL multiplies by such a constant but the source's unit is stated
  nowhere: only a lead;
- ``source_guess`` / ``guess``: a unit the exporter guessed for the source or the column;
- ``magnitude`` / ``peer`` / ``sibling``: the measured numbers do not fit the unit. They
  only ever speak against a unit; no unit is proposed from them.

The first three are stated, the next two are weak. ``status`` is ``suggested`` when what is
stated agrees (and the sources that state nothing are none), ``candidate`` when only weak
evidence, or a part of the sources, names a unit, and ``conflict`` when two pieces of
evidence name different units or the numbers do not fit. A column's own comment outranks a
guess: the guess is then only noted.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Optional

from .names import bare_table
from .unit_flow import UnitFlow
from .units import (
    MONEY,
    PLAIN,
    RATIO,
    Unit,
    agree,
    converted,
    is_amount,
    is_money,
    is_numeric,
    is_ratio,
    stated_units,
    unit_name,
    unit_of_word,
)

STATED = ("column_comment", "sql", "table_comment")
AGAINST = ("magnitude", "peer", "sibling")
PEER_RATIO = 1000
MAX_PEERS = 3
SMALLEST_COIN = Fraction(1, 100)  # of the currency's base unit
_FILLER_NAME = frozenset({"amt", "amount", "value", "val"})
# What a conversion constant usually means when nothing states the source's unit.
_USUAL = {Fraction(10**8): 10**8, Fraction(10**6): 10**6, Fraction(10**4): 10**4, Fraction(1000): 1000,
          Fraction(1, 10**8): 1, Fraction(1, 10**6): 1, Fraction(1, 10**4): 1, Fraction(1, 1000): 1,
          Fraction(1, 100): Fraction(1, 100), Fraction(100): 1}


def unit_evidence(packet: Mapping, statements: Iterable[tuple[Sequence[Mapping], Mapping]],
                  profiles: Mapping[str, Mapping]) -> list[dict]:
    """``[{column, status, unit, confidence, evidence: [{kind, unit, text}], notes}]`` of the
    table ``packet`` is about, columns in table order, those with no evidence left out.

    ``statements`` are ``(every lineage statement of the task, the one writing the table)``;
    ``profiles`` every ``table-profile/1`` given, by table.
    """
    reader = _Reader(packet, statements, profiles)
    found = [entry for column in reader.columns if (entry := reader.judge(column))]
    _mark_siblings(found)
    return [{key: value for key, value in entry.items() if not key.startswith("_")} for entry in found]


def all_zero(column: Mapping) -> bool:
    """Every non-NULL value the probe read is 0."""
    low, high = _decimal(column.get("min")), _decimal(column.get("max"))
    return is_numeric(column.get("type")) and low == 0 and high == 0


class _Reader:
    def __init__(self, packet, statements, profiles) -> None:
        self.table = packet["table"]
        self.profiles = profiles
        self.profile = profiles.get(self.table) or {}
        self.measured = _by_name(self.profile.get("columns") or [], "column")
        self.columns = [c for c in packet["target"]["columns"]
                        if not c.get("partition") and is_numeric(
                            c.get("type") or (self.measured.get(c["name"].lower()) or {}).get("type"))]
        self.comments = self._table_texts(self.table, packet["target"])
        self.inputs = {entry["table"]: entry for entry in packet.get("inputs") or []}
        self.flows = [(UnitFlow(script), statement) for script, statement in statements]
        self.unrelated = self._unrelated()

    # ------------------------------------------------------------ what is stated

    def _table_texts(self, table: str, entry: Mapping) -> list[str]:
        platform = (self.profiles.get(table) or {}).get("platform") or {}
        texts = [entry.get("comment"), entry.get("description"), platform.get("table_alias")]
        return list(dict.fromkeys(str(text) for text in texts if text))

    def _guess(self, table: str, column: str) -> Optional[Mapping]:
        columns = self.measured if table == self.table else _by_name(
            (self.profiles.get(table) or {}).get("columns") or [], "column")
        return ((columns.get(column) or {}).get("candidates") or {}).get("unit")

    def _amount(self, table: str, column: str, comment) -> bool:
        if is_amount(column, comment):
            return True
        guess = unit_of_word((self._guess(table, column) or {}).get("value"))
        return guess is not None and is_money(guess) and not is_ratio(column, comment)

    def _stated(self, table: str, column: str, details: Mapping, table_texts) -> list[tuple[Unit, str, str]]:
        """``(unit, kind, words)`` the comments state for one column, its own first: the
        table's comment only speaks where the column's, and its long description, say nothing."""
        comment, described = details.get("comment"), details.get("description")
        amount = self._amount(table, column, comment)
        own = [(unit, "column_comment", f"列注释「{comment}」") for unit in stated_units(comment, amount)]
        own += [(unit, "column_comment", f"列长说明「{described}」") for unit in stated_units(described, amount)
                if unit not in [seen for seen, _, _ in own]]
        if own:
            return own
        if not amount:
            return []
        found = []
        for text in table_texts:
            units = [unit for unit in stated_units(text, True) if is_money(unit)]
            found += [(unit, "table_comment", f"表注释「{text}」") for unit in units
                      if unit not in [seen for seen, _, _ in found]]
        return found

    # ------------------------------------------------------------ one column

    def judge(self, column: Mapping) -> Optional[dict]:
        name, comment = column["name"].lower(), column.get("comment")
        amount = self._amount(self.table, name, comment)
        evidence: list[dict] = []
        notes: list[str] = []
        for unit, kind, words in self._stated(self.table, name, column, self.comments):
            _add(evidence, kind, unit, f"{words}写明 {unit_name(unit) or '数量'}")
        followed = self._from_sql(name, amount, comment, evidence, notes)
        guess = self._guess(self.table, name)
        guessed = unit_of_word(guess["value"], amount) if guess else None
        if guessed is not None:
            basis = f"，依据：{guess['evidence']}" if guess.get("evidence") else ""
            _add(evidence, "guess", guessed,
                 f"导出方按规则猜为 {guess['value']}" if guess.get("source") == "exporter_rule"
                 else f"导出方推断为 {guess['value']}（置信度 {guess.get('confidence') or '未给'}{basis}）")
        if not evidence:
            return None
        self._weigh(name, evidence)
        return self._entry(column["name"], evidence, notes, followed)

    def _from_sql(self, name, amount, comment, evidence, notes) -> bool:
        """Adds what the value's sources say; True when every source stated a unit."""
        sources = _distinct(s for flow, statement in self.flows for s in flow.sources(statement, name))
        unstated = []
        for source in sources:
            if source is None:
                unstated.append(None)
                continue
            entry = self.inputs.get(source.table) or {}
            details = _by_name(entry.get("columns") or [], "name").get(source.column) or {}
            where = f"来源 `{source.table}.{source.column}`"
            how = _how(source)
            if source.others:
                notes.append(f"SQL 还乘除了 {'、'.join(dict.fromkeys(source.others))}，不像单位换算，按不改变单位算")
            stated = self._stated(source.table, source.column, details,
                                  self._table_texts(source.table, entry))
            for unit, _, words in stated:
                after = converted(unit, source.factor)
                named = unit_name(after)
                if after is not None and named is None and after.family != PLAIN:
                    result = "换算后不是常见单位，来源的单位或换算方向可能有误"
                else:
                    result = f"得 {named}" if named else "换算后的计量对象没有写明"
                if after is not None:
                    _add(evidence, "sql", after, f"{where} 的{words}写明 {unit_name(unit) or '数量'}，{how}，{result}")
            if stated:
                continue
            unstated.append(source)
            guess = self._guess(source.table, source.column)
            unit = unit_of_word(guess["value"], amount) if guess else None
            after = converted(unit, source.factor) if unit else None
            if after is not None:
                _add(evidence, "source_guess", after,
                     f"{where} 的单位导出方推断为 {guess['value']}，{how}，得 {unit_name(after) or '不常见的单位'}")
            elif source.factor != 1:
                self._usual(source, where, how, amount, is_ratio(name, comment), evidence)
        for source in unstated if any(e["kind"] == "sql" for e in evidence) else ():
            notes.append("另有来源的单位无法沿 SQL 追踪" if source is None else
                         f"另有来源 `{source.table}.{source.column}` 没有写明单位（{_how(source)}）")
        return bool(sources) and not unstated

    @staticmethod
    def _usual(source, where, how, amount, ratio, evidence) -> None:
        if amount and source.factor in _USUAL:
            before = Unit(MONEY, Fraction(_USUAL[source.factor]))
        elif ratio and source.factor in (Fraction(100), Fraction(1, 100)):
            before = Unit(RATIO, Fraction(1) if source.factor == 100 else Fraction(1, 100))
        else:
            return
        after = converted(before, source.factor)
        _add(evidence, "conversion", after,
             f"{where} 没有写明单位，{how}：常见于 {unit_name(before)} 换成 {unit_name(after)}，只是线索")

    # ------------------------------------------------------------ the measured numbers

    def _weigh(self, name: str, evidence: list[dict]) -> None:
        column = self.measured.get(name) or {}
        units = [e["_unit"] for e in evidence if is_money(e["_unit"]) and e["_unit"].scale]
        spread = column.get("distribution") or {}
        ratio = next((e["_unit"] for e in evidence if e["_unit"].family == RATIO and e["_unit"].scale), None)
        misfit = _ratio_misfit(ratio, spread) if ratio else None
        if misfit:
            _add(evidence, "magnitude", None, misfit)
        for unit in units[:1]:
            coin = float(SMALLEST_COIN / unit.scale)
            small = [(key, spread[key]) for key in ("p25", "p50") if 0 < (spread.get(key) or 0) < coin]
            if small:
                seen = "、".join(f"{_QUANTILE[key]} {value:.3g}" for key, value in small)
                _add(evidence, "magnitude", None,
                     f"数值量级：{seen}，按 {unit_name(unit) or '该单位'} 计不到一分钱（该列最大 {column.get('max')}），"
                     "单位可能更大")
        if units:
            self._peers(name, column, evidence, units[0])

    def _unrelated(self) -> list[tuple[str, list]]:
        """The profiled tables this one neither reads nor feeds: a sum is larger than its
        parts, so only tables with no such tie are compared."""
        def feeds(profile):
            return {bare_table(d["table"]) for d in (profile.get("usage") or {}).get("downstream_tables") or []}

        mine = feeds(self.profile)
        return [(table, profile["columns"]) for table, profile in sorted(self.profiles.items())
                if table != self.table and table not in self.inputs and table not in mine
                and self.table not in feeds(profile) and profile["probe"]["status"] != "empty"]

    def _peers(self, name, column, evidence, unit) -> None:
        top = _largest(column)
        if not top:
            return
        kind = _kind_of(name)
        found = []
        for table, columns in self.unrelated:
            for other in columns:
                largest = _largest(other)
                if not largest or not is_numeric(other.get("type")) or is_ratio(other["column"]):
                    continue
                if not kind or _kind_of(other["column"]) != kind:
                    continue
                times = max(largest / top, top / largest)
                if times >= PEER_RATIO:
                    found.append((table, other, largest, times))
        for table, other, largest, times in sorted(found, key=lambda f: (-f[3], f[0], f[1]["column"]))[:MAX_PEERS]:
            guess = unit_of_word((((other.get("candidates") or {}).get("unit")) or {}).get("value"), True)
            same = guess is not None and agree(guess, unit)
            peer = f"同名列 `{table}.{other['column']}`"
            times_text = f"{times:,.0f} 倍（{max(largest, top):f} 对 {min(largest, top):f}）"
            text = f"{peer} 的最大绝对值约为本列的 {times_text}" if largest > top else \
                f"本列的最大绝对值约为{peer} 的 {times_text}"
            _add(evidence, "peer", None,
                 text + ("，导出方却给了同一个单位" if same else "，两列的单位可能不同"), same=same)

    # ------------------------------------------------------------ the verdict

    @staticmethod
    def _entry(name, evidence, notes, followed) -> dict:
        own = [e for e in evidence if e["kind"] == "column_comment"]
        stated = [e for e in evidence if e["kind"] in STATED]
        named = [e for e in evidence if e["kind"] not in AGAINST]
        weak = [e for e in named if e["kind"] not in STATED]
        compared = stated if own else named
        first = compared[0]["_unit"]
        disagree = any(not agree(a["_unit"], b["_unit"]) for a in compared for b in compared)
        odd = unit_name(first) is None and first.family != PLAIN
        if own:
            notes = notes + ["导出方的推断与列注释不一致，以注释为准" for e in weak if not agree(e["_unit"], first)][:1]
        against = any(e["kind"] == "magnitude" or (e["kind"] == "peer" and e["_same"] and not stated)
                      for e in evidence)
        partial = not own and not any(e["kind"] == "table_comment" for e in stated) and not followed
        if disagree or odd or against:
            status, confidence = "conflict", None
        elif stated and not partial and unit_name(first):
            status, confidence = "suggested", "high" if own else "medium"
        else:
            status, confidence = "candidate", "low"
        precise = next((e["_unit"] for e in compared if e["_unit"].scale is not None), first)
        return {
            "column": name, "status": status,
            "unit": None if status == "conflict" else unit_name(precise), "confidence": confidence,
            "evidence": [{key: value for key, value in e.items() if not key.startswith("_")} for e in evidence],
            **({"notes": list(dict.fromkeys(notes))} if notes else {}),
            "_kinds": {e["kind"] for e in evidence},
            "_guess": next((e["_unit"] for e in evidence if e["kind"] == "guess"), None),
        }


_QUANTILE = {"p25": "四分之一分位约", "p50": "中位数约"}


def _ratio_misfit(unit: Unit, spread: Mapping) -> Optional[str]:
    """A percentage whose values look like fractions of one, or the other way round."""
    middle, high = spread.get("p50"), spread.get("p95")
    if middle is None or high is None:
        return None
    if unit.scale == Fraction(1, 100) and 0.1 <= middle and high <= 1:
        return f"数值量级：中位数约 {middle:.3g}，95% 的值不超过 {high:.3g}，像小数（0.5 即 50%），不像已乘 100 的 %"
    if unit.scale == 1 and middle > 2:
        return f"数值量级：中位数约 {middle:.3g}，像已乘 100 的 %，不像小数"
    return None


def _mark_siblings(found: list[dict]) -> None:
    """A unit guessed for the whole table from names alone falls with one of its columns: the
    others' only support is the same guess."""
    refuted = [e for e in found if "magnitude" in e["_kinds"] and e["_guess"] and is_money(e["_guess"])
               and not e["_kinds"] & set(STATED)]
    for entry in found:
        if entry["status"] != "candidate" or not entry["_kinds"] <= {"guess", "peer"}:
            continue
        same = [e["column"] for e in refuted if agree(e["_guess"], entry["_guess"])]
        if same:
            entry.update(status="conflict", unit=None, confidence=None)
            entry["evidence"].append({"kind": "sibling", "unit": None, "text": (
                "同表 " + "、".join(f"`{c}`" for c in same) + " 的数值量级与同一个推断不合，本列只有这个推断作依据")})


def _add(evidence: list[dict], kind: str, unit: Optional[Unit], text: str, same: bool = False) -> None:
    entry = {"kind": kind, "unit": unit_name(unit), "text": text, "_unit": unit, "_same": same}
    if all((e["kind"], e["text"]) != (kind, text) for e in evidence):
        evidence.append(entry)


def _how(source) -> str:
    if source.factor == 1 and not source.steps:
        return "SQL 原样传到本列"
    by = f"×{source.factor.numerator}" if source.factor >= 1 else f"÷{(1 / source.factor).numerator}"
    return "SQL " + "、".join(f"`{step}`" for step in source.steps) + f"（{by}）"


def _distinct(sources: Iterable) -> list:
    kept: dict = {}
    for source in sources:
        kept.setdefault(source and (source.table, source.column, source.factor), source)
    return list(kept.values())


def _by_name(columns: Iterable[Mapping], key: str) -> dict[str, Mapping]:
    return {str(column[key]).lower(): column for column in columns}


def _kind_of(name) -> str:
    """What the column measures, by its name with the words for "amount" dropped."""
    return "_".join(part for part in str(name).lower().split("_") if part and part not in _FILLER_NAME)


def _decimal(value) -> Optional[Decimal]:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return found if found.is_finite() else None


def _largest(column: Mapping) -> Optional[Decimal]:
    """The largest absolute value measured; None when unmeasured or 0."""
    ends = [abs(end) for end in (_decimal(column.get("min")), _decimal(column.get("max"))) if end is not None]
    return max(ends, default=None) or None
