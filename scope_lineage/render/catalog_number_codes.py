"""Which numbers of a question are stored codes.

A bare number says little: ``1`` is a code of every other set, and ``2024`` or ``5000`` is
most often a year or an amount. So a run of four digits or more is read with what stands
beside it, and then with what the catalog stores:

- a unit, a comparison, a range or an amount's name beside it: it measures, and is no code;
- the word beside it names a column (``2001产品``, ``产品编码 2001``) and that column stores
  it: it is that column's code, however much it looks like a year or an amount;
- otherwise one that looks like a date or a round amount is left open. The caller says so and
  lists the columns that store it; it does not pick one.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import NamedTuple

__all__ = ["WrittenNumber", "names_column", "numbers_in"]


class WrittenNumber(NamedTuple):
    """One number of a text. ``verdict``: what the text alone says -- ``code``, ``amount`` or
    ``date`` (it looks like one, nothing says so) or ``measured`` (the text says so)."""

    number: str
    verdict: str
    before: str
    after: str


# Numbers in one list (6103、6110) share what stands before the first and after the last. A
# run is whole: no part of a word, a decimal, a range or a dashed date.
_LIST = re.compile(
    r"(?<![0-9a-z_.\-~%])[0-9]{4,}(?:\s*[、,/和与或及跟]\s*[0-9]{4,})*(?![0-9a-z_\-~]|\.[0-9])")
_DATE = re.compile(r"(?:19|20)[0-9]{2}(?:(?:0[1-9]|1[0-2])(?:[0-3][0-9](?:[0-9]{6})?)?)?")
# An amount a person would say: up to six digits, ending in two zeros.
_ROUND = re.compile(r"[1-9][0-9]{1,3}00")

# After the number: a currency, a unit, a bound or the other end of a range. A unit whose
# character opens another word is none (个人, 分期, 日均, 月末, 余额, 多少).
_MEASURED = re.compile(
    r"\s*(?:%|rmb|cny|usd|[万千百亿元块张天岁倍]|[笔条件户](?!均|数)"
    r"|[个名位](?![人称下])|人(?!均|民)|次(?!日|月|年)|家(?!庭)|分(?!期|行|类|支|公司|组)"
    r"|年(?!化|均|末|初)|月(?!均|末|初|供)|日(?!均|终|末)|期(?!末|初|限|数)"
    r"|[(]?含?[)]?(?:及|或)?(?:以上|以下|以内|以外|之上|之下|之内)|左右|上下|多(?!少|头)|余(?!额)"
    r"|[到至]\s*[0-9])"
)
# Before it: a comparison, a currency sign, the other end of a range, or the name of an amount.
_BOUND = re.compile(
    r"(?:[<>≤≥¥$€]=?|大于|小于|高于|低于|多于|少于|超过|不足|不满|不到|达到|至少|至多|最多|最少|上限|下限"
    r"|(?:大于|小于|高于|低于|多于|少于)等于|[0-9][万千元]*\s*[到至]"
    r"|(?:金额|余额|额度|限额|本金|利息|费用|价格|总额)(?:为|是|等于|在|=|:)?)\s*$"
)
# 放款5000的借据: an amount; 放款6103产品: a code.
_PAID = re.compile(r"[放借还付存取]款\s*$")
_PAID_END = re.compile(r"\s*(?:的|$|[,、。;?!])")
_IS = r"\s*(?:为|是|等于|=|:)?\s*$"
# Where the text itself says that the number is a code.
_CALLED_CODE = re.compile(r"(?:[编代]?码|编号|代号|_cd|_code)" + _IS + "|['\"‘“]$")

# What a column's name adds to the word people use: 产品编码 is said 产品, 合作方ID 合作方.
_ASIDE = re.compile(r"[(][^()]*[)]")
_CODE_WORD = r"(?:编码|代码|编号|号码|代号|名称|标识|id|码|号)"
_CODE_WORDS = re.compile(rf"\s*{_CODE_WORD}+$")
_ENDING = re.compile(rf"\s*{_CODE_WORD}*" + _IS)
# 2001号产品, 2001这个产品, 2001、2002这两个合作方 -- but 1000个产品 counts.
_LEADING = re.compile(r"\s*['\"’”]?\s*(?:[号类]|[这该那](?:[一二两三四五六七八九十几]*[个款类种家条项])?)?\s*")
_WORD = re.compile(r"[a-z㐀-䶿一-鿿]+$")


def numbers_in(text) -> list[WrittenNumber]:
    """The runs of four digits or more in ``text``, full-width digits folded."""
    phrase = _fold(text)
    found = []
    for run in _LIST.finditer(phrase):
        before, after = phrase[: run.start()], phrase[run.end():]
        for number in re.findall(r"[0-9]+", run.group()):
            found.append(WrittenNumber(number, _verdict(number, before, after), before, after))
    return found


def _fold(text) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).casefold().strip()


def _verdict(number: str, before: str, after: str) -> str:
    if _BOUND.search(before) or _MEASURED.match(after) or (_PAID.search(before) and _PAID_END.match(after)):
        return "measured"
    if not (before or after) or _CALLED_CODE.search(before):
        return "code"  # nothing but the number is what the reader looks up
    return "date" if _DATE.fullmatch(number) else "amount" if _ROUND.fullmatch(number) else "code"


def names_column(written: WrittenNumber, names: Iterable[str]) -> bool:
    """Whether the word right beside the number is what one of ``names`` is called by: the end
    of the name without its code word (``产品`` of ``申请产品编码``), two characters or more."""
    words = {word for name in names if (word := _said(name))}
    after = written.after[_LEADING.match(written.after).end():]
    if any(after.startswith(end) for word in words for end in _ends(word)):
        # 1000人群: the unit is the first character of the word; 超过5000产品 still measures
        return not _BOUND.search(written.before)
    if written.verdict == "measured":
        return False
    before = _ENDING.sub("", written.before)
    for word in words:
        for end in _ends(word):
            if before.endswith(end):
                # in 6103产品5000 the word belongs to the number before it
                return not re.search(r"[0-9]\s*$", before[: -len(end)])
    return False


def _said(name) -> str:
    word = _CODE_WORDS.sub("", _ASIDE.sub("", _fold(name)).strip())
    found = _WORD.search(word)
    return found.group() if found else ""


def _ends(word: str) -> list[str]:
    """The endings of a word that still tell it, longest first."""
    return [word[i:] for i in range(len(word) - 1)]
