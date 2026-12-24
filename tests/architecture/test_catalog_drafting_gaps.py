"""Three places where the drafting texts left the writer to guess, now said once and the same way.

* A constraint's ``predicate`` did not say which table its column belongs to. Writers put a
  source table's column there, and a reader who copies it into a WHERE names a column the
  table does not have.
* A state value whose meaning nobody knows: ``states`` asks for a ``name`` all the same.
* A code column pointing at an object that has no concept: T5 did not say what to bind it to.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFS = ROOT / "skills" / "scope-lineage-ontology" / "references"
DOCS = ROOT / "docs"


def _flat(path: Path) -> str:
    """The text with its line breaks and indents taken out: a rule may wrap anywhere."""
    return re.sub(r"\n\s*", "", path.read_text(encoding="utf-8"))


T5 = _flat(REFS / "templates" / "T5.md")
T6 = _flat(REFS / "templates" / "T6.md")
CHINESE = _flat(DOCS / "zh-CN" / "ontology-catalog.md")
ENGLISH = " ".join((DOCS / "en" / "ontology-catalog.md").read_text(encoding="utf-8").split())


def _between(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


def test_a_predicate_names_a_column_of_the_tables_in_its_rules() -> None:
    duty = _between(T5, "b. **规则 → 约束**", "c. **度量**")
    for said in ("`rules` 里每一张表自己的列", "来源表", "不写 `predicate`", "只管一部分行"):
        assert said in duty, said


def test_the_manual_says_whose_column_a_predicate_names_in_both_languages() -> None:
    assert "`column` 是 `rules` 里每一张表自己的列" in CHINESE
    assert "`column` is a column of every table named in `rules`" in ENGLISH


def test_a_state_value_nobody_can_explain_keeps_its_code_and_says_so() -> None:
    duty = _between(T5, "a. **状态**", "b. **规则 → 约束**")
    assert "「<码>（含义待确认）」" in duty and "不要猜" in duty
    # The digest marks readable values as unexplained too; which of the two sentences wins is said.
    assert "哪怕 digest 标着含义未知" in duty
    assert "（含义待确认）" in _between(CHINESE, "### 状态", "### 关系")
    assert "（含义待确认）" in _between(ENGLISH, "### State", "### Relation")


def test_a_code_column_whose_object_has_no_concept_becomes_the_rows_own_attribute() -> None:
    item = _between(T5, "5. **跨组属性**", "6. **跨组共用的码值集**")
    for said in ("所指的对象没有概念", "本表概念的普通属性", "是否建概念", "不要为它建标识符"):
        assert said in item, said
    assert "所指的对象没有概念" in T6


def test_such_a_column_that_describes_another_object_goes_to_that_object() -> None:
    """The department code of a customer, in a loan table: no department concept, but there is a customer."""
    item = _between(T5, "5. **跨组属性**", "6. **跨组共用的码值集**")
    assert "说明的是旁边另一个有概念的对象" in item and "建在那个概念上" in item
    assert "照方案绑本表概念的 `attribute` 或那个概念的 `foreign_attribute`" in T6
