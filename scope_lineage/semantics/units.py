"""Unit words: what a comment says a number is counted in, and how one unit becomes another.

A unit is a family and a scale. Two units of one family convert by their scales (万元 is
10000 元, so a value in 万元 times 10000 is in 元); across families nothing converts. A
word that names no known unit is a family of its own with no conversions.

Only wording that states a unit counts: ``单位：万元``, ``单位为万``, ``以分为单位``, a unit
alone in brackets (``金额（元）``), ``unit: yuan``. A unit word met anywhere else in a comment
says nothing about the column.
"""

from __future__ import annotations

import re
import unicodedata
from fractions import Fraction
from typing import NamedTuple, Optional

MONEY = "money"
RATIO = "ratio"
PLAIN = "plain"  # a multiplier with no unit behind it: 万 of what is not said

_MULTIPLIERS = {"百": 100, "千": 1000, "万": 10**4, "十万": 10**5, "百万": 10**6, "千万": 10**7,
                "亿": 10**8, "十亿": 10**9, "百亿": 10**10}
_BASES = {"元": MONEY, "人民币": MONEY, "人民币元": MONEY, "rmb": MONEY, "cny": MONEY, "yuan": MONEY,
          "美元": "美元", "usd": "美元", "港元": "港元", "港币": "港元", "hkd": "港元",
          "欧元": "欧元", "eur": "欧元", "日元": "日元", "jpy": "日元"}
_SMALL = {"分": Fraction(1, 100), "fen": Fraction(1, 100), "角": Fraction(1, 10)}
_RATIOS = {"%": Fraction(1, 100), "百分比": None, "百分数": None, "百分点": Fraction(1, 100), "percent": None,
           "‰": Fraction(1, 1000), "千分比": Fraction(1, 1000), "bp": Fraction(1, 10000), "bps": Fraction(1, 10000),
           "比率": None, "比例": None, "ratio": None, "小数": Fraction(1)}
_OTHERS = ("个", "天", "小时", "分钟", "秒", "毫秒", "月", "年", "次", "件", "人", "户", "笔", "条", "台",
           "吨", "千克", "公斤", "克", "米", "千米", "公里", "kg", "km", "ms")
_MONEY_NAMES = {Fraction(1, 100): "分", Fraction(1, 10): "角", Fraction(1): "元", Fraction(1000): "千元",
                Fraction(10**4): "万元", Fraction(10**5): "十万元", Fraction(10**6): "百万元",
                Fraction(10**7): "千万元", Fraction(10**8): "亿元"}
_RATIO_NAMES = {None: "百分比或小数", Fraction(1): "小数", Fraction(1, 100): "%", Fraction(1, 1000): "‰",
                Fraction(1, 10000): "bp"}


def _alternation(words) -> str:
    return "|".join(re.escape(word) for word in sorted(words, key=lambda w: (-len(w), w)))


_MULTIPLIER = _alternation(_MULTIPLIERS)
_WORD = (rf"(?:(?:{_MULTIPLIER})\s*)?(?:{_alternation(_BASES)})|{_alternation(_SMALL)}|{_alternation(_RATIOS)}"
         rf"|{_alternation(_OTHERS)}|{_MULTIPLIER}")
# What may follow a unit: nothing that could make it part of a longer word or a compound
# unit (`单位分类`, `元/月`).
_END = r"(?![\w/%‰])"
_STATED = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"单位\s*(?:统一为|统一是|均为|都是|都为|[:=]|为|是)\s*({_WORD}){_END}",
    rf"单位\s*((?:(?:{_MULTIPLIER})\s*)?元){_END}",
    rf"以\s*({_WORD})\s*(?:为|作为|作)\s*单位",
    rf"[(\[【]\s*({_WORD})\s*[)\]】]",
    rf"\bunits?\s*(?:[:=]|is|are|in)\s*({_WORD}){_END}",
    rf"[(\[]\s*in\s+({_WORD})\s*[)\]]",
))

# Accounting words any warehouse uses; they only decide whether 万 or 分 is said of money.
_AMOUNT_NAME = frozenset({"amt", "amount", "money", "price", "fee", "cost", "bal", "balance", "income", "revenue",
                          "profit"})
_AMOUNT_TEXT = re.compile(r"额|费|价|成本|收入|利润|支出")
_RATIO_NAME = frozenset({"rate", "ratio", "pct", "percent", "percentage"})
_RATIO_TEXT = re.compile(r"率|比例|占比|百分|比重")
_NUMERIC = re.compile(r"^(decimal|numeric|double|float|real|tinyint|smallint|int|integer|bigint)\b", re.IGNORECASE)


class Unit(NamedTuple):
    family: str
    scale: Optional[Fraction]  # how many base units one is; None: not said (a "percentage")


def _folded(text) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).strip()


def is_numeric(column_type) -> bool:
    return bool(_NUMERIC.match(str(column_type or "")))


def is_ratio(name, comment=None) -> bool:
    return bool(_RATIO_NAME & set(str(name or "").lower().split("_")) or _RATIO_TEXT.search(str(comment or "")))


def is_amount(name, comment=None) -> bool:
    """Whether the column's name or comment says it is an amount of money."""
    if is_ratio(name, comment):
        return False
    return bool(_AMOUNT_NAME & set(str(name or "").lower().split("_")) or _AMOUNT_TEXT.search(str(comment or "")))


def unit_of_word(word, amount: bool = False) -> Optional[Unit]:
    """The unit a word names. ``amount``: the column is an amount, so a bare 万 is 万元 and
    分 is a hundredth of 元 (else it may be a score)."""
    text = re.sub(r"\s+", "", _folded(word)).lower()
    if not text:
        return None
    if text in _SMALL:
        return Unit(MONEY, _SMALL[text]) if amount else Unit(text, Fraction(1))
    if text in _RATIOS:
        return Unit(RATIO, _RATIOS[text])
    if text in _MULTIPLIERS:
        return Unit(MONEY if amount else PLAIN, Fraction(_MULTIPLIERS[text]))
    match = re.fullmatch(rf"({_MULTIPLIER})?({_alternation(_BASES)})", text)
    if match:
        return Unit(_BASES[match.group(2)], Fraction(_MULTIPLIERS.get(match.group(1), 1)))
    return Unit(text, Fraction(1))


def stated_units(text, amount: bool = False) -> list[Unit]:
    """Every distinct unit a comment states, in order of appearance."""
    folded = _folded(text)
    hits = sorted((m.start(1), m.group(1)) for pattern in _STATED for m in pattern.finditer(folded))
    found: list[Unit] = []
    for _, word in hits:
        unit = unit_of_word(word, amount)
        if unit is not None and unit not in found:
            found.append(unit)
    return found


def is_money(unit: Unit) -> bool:
    return unit.family == MONEY or unit.family in _BASES.values()


def converted(unit: Unit, factor: Fraction) -> Optional[Unit]:
    """The unit of ``value * factor`` when ``value`` is in ``unit``: 万元 times 10000 is 元."""
    if factor == 1:
        return unit
    if unit.scale is None or not (is_money(unit) or unit.family in (RATIO, PLAIN)):
        return None
    return Unit(unit.family, unit.scale / factor)


def unit_name(unit: Optional[Unit]) -> Optional[str]:
    """The unit's usual name; None for a scale nobody counts in (a conversion gone the
    wrong way) or a plain number."""
    if unit is None:
        return None
    if unit.family == RATIO:
        return _RATIO_NAMES.get(unit.scale)
    if unit.family == MONEY:
        return _MONEY_NAMES.get(unit.scale)
    if unit.family in _BASES.values():
        money = _MONEY_NAMES.get(unit.scale)
        return money[:-1] + unit.family if money and money.endswith("元") else None
    if unit.family == PLAIN:
        return next((word for word, scale in _MULTIPLIERS.items() if scale == unit.scale), None)
    return unit.family if unit.scale == 1 else None


def agree(left: Unit, right: Unit) -> bool:
    return left.family == right.family and (left.scale == right.scale or None in (left.scale, right.scale))
