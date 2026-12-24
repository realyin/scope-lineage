"""When a code column's object gets a concept though no table of the run is its own.

T5 never said. The one sentence against it was about an event's participants, and a later text
quoted it as a general rule, so the same material gave a different set of concepts from one
draft to the next. T5 now asks first whether the code names a business object at all, then for
one of three reasons to build it; every other place points there.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T5 = re.sub(r"\n\s*", "", (ROOT / "skills" / "scope-lineage-ontology" / "references" / "templates" / "T5.md")
            .read_text(encoding="utf-8"))


def _between(start: str, end: str) -> str:
    return T5[T5.index(start):T5.index(end, T5.index(start))]


RULE = "**没有自己的表的对象**"


def test_t5_first_rules_out_codes_that_name_no_business_object() -> None:
    rule = _between(RULE, "- `kind` 只有三种")
    for said in ("类型、状态、原因", "地区", "证件号、电话", "只用来追溯", "不建"):
        assert said in rule, said


def test_t5_names_the_three_reasons_and_one_is_enough() -> None:
    rule = _between(RULE, "- `kind` 只有三种")
    for said in ("满足一条就建", "名称也算", "两张以上的表", "这一行说的就是它的事"):
        assert said in rule, said
    # Not a reason to leave it out, and not a matter of the table's kind.
    assert "本轮没有它的表" in rule and "不看本表是实体还是事件" in rule


def test_an_earlier_batchs_attribute_is_left_alone_and_suggested() -> None:
    assert "suggest" in _between(RULE, "- `kind` 只有三种")


def test_the_participants_and_the_plain_attribute_follow_the_same_rule() -> None:
    participants = _between("- 事件的参与者按这个顺序定", "- 每个概念写 `name`")
    assert "没有自己的表的对象" in participants
    assert "其余只凭外键列出现的对象" not in participants
    item = _between("5. **跨组属性**", "6. **跨组共用的码值集**")
    assert "没有自己的表的对象" in item and "按第 2 条本步也不建" not in item


def test_the_edges_two_drafters_read_differently_are_settled() -> None:
    """A neighbour that is another object's code or always empty; a contract beside a customer; whom to ask."""
    rule = _between(RULE, "- `kind` 只有三种")
    assert "别的对象的编码" in rule and "固定为空" in rule
    assert "一次还款所还的借据" in rule and "最多用这一条建一个" not in rule
    item = _between("5. **跨组属性**", "6. **跨组共用的码值集**")
    assert "第一步就排除的" in item and "不用问" in item
