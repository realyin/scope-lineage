"""Which numbers of a question may be stored codes.

A bare number says little: ``1`` is a code of every other set, and ``2024`` or ``5000`` is
most often a year or an amount. A run of four digits or more that stands on its own is taken
for a code, unless the words around it say that it measures or dates something. When the text
does not tell, a number that reads as a year or a date is none.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = ["number_codes"]

# A whole run of digits: no part of a word, a decimal, a range or a dashed date.
_RUN = re.compile(r"(?<![0-9a-z_.\-~%])[0-9]{4,}(?![0-9a-z_\-~]|\.[0-9])")
_DATE = re.compile(r"(?:19|20)[0-9]{2}(?:(?:0[1-9]|1[0-2])(?:[0-3][0-9](?:[0-9]{6})?)?)?")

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
# Where the text itself says that the number is a code, a year may be one.
_CALLED_CODE = re.compile(r"(?:[编代]?码|编号|代号|_cd|_code)\s*(?:为|是|等于|=|:)?\s*$|['\"‘“]$")


def number_codes(text) -> set[str]:
    """The numbers of ``text`` that stand as codes, as written (full-width digits folded)."""
    phrase = unicodedata.normalize("NFKC", str(text or "")).casefold().strip()
    return {run.group() for run in _RUN.finditer(phrase) if _is_code(phrase, run)}


def _is_code(phrase: str, run: re.Match) -> bool:
    before, after = phrase[: run.start()], phrase[run.end():]
    if not before and not after:
        return True  # nothing but the number: it is what the reader looks up
    if _MEASURED.match(after) or _BOUND.search(before):
        return False
    if _PAID.search(before) and _PAID_END.match(after):
        return False
    return not _DATE.fullmatch(run.group()) or bool(_CALLED_CODE.search(before))
