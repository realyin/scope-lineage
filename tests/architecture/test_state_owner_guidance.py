"""A state column goes to the object it describes, and every drafting text says so the same way.

A detail table often carries the status of another object beside that object's number (a loan
table with the customer's number and 客户状态). T5 used to send such a column to two places: item
5 to the object's concept, duty (a) to the table's own. T6 sided with (a), and the object was
then left without its status. The rule is now decided by what the column is about, not by the
kind of table it sits in: the row's own state stays, another object's goes to that object, and
a value the material says was taken at the row's moment (and never follows the object) is the
row's own fact.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "scope-lineage-ontology"
REFS = SKILL / "references"
DOCS = ROOT / "docs"


def _flat(path: Path) -> str:
    """The text with its line breaks and indents taken out: a rule may wrap anywhere."""
    return re.sub(r"\n\s*", "", path.read_text(encoding="utf-8"))


T5 = _flat(REFS / "templates" / "T5.md")
T6 = _flat(REFS / "templates" / "T6.md")
FRAGMENT = _flat(REFS / "catalog-fragment-prompt.md")


def _between(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


def test_no_text_sends_every_state_column_to_the_tables_own_concept() -> None:
    assert "在**这一列所在那张表的概念**上建这个状态属性" not in T5
    assert "绑到**本表自己的概念**上" not in T6


def test_t5_decides_by_what_the_column_is_about() -> None:
    duty = _between(T5, "a. **状态**", "b. **规则 → 约束**")
    for said in ("这一行自己", "那个对象的概念", "那一刻", "外部标识列", "不看这张表是不是事件表"):
        assert said in duty, said
    # The event's own state stays on the event.
    assert "这一次事件" in duty


def test_t5_item_5_covers_state_columns_and_points_at_the_duty() -> None:
    item = _between(T5, "5. **跨组属性**", "6. **跨组共用的码值集**")
    assert "状态" in item and "义务清单」a" in item


def test_t5_may_add_states_to_an_existing_entity_that_has_none() -> None:
    """The attribute can now land on a concept the start catalog already has; without this the
    check would report ``state_without_states`` and T5 would not be allowed to answer it."""
    assert "`states`" in _between(T5, "- 可以加：", "- 不可以：")


def test_t6_and_the_fragment_prompt_bind_it_the_way_t5_built_it() -> None:
    duty = _between(T6, "状态列（`category: state`）", "- 本表概念**自己的**标识列")
    for said in ("`foreign_attribute`", "`via`", "这一行自己", "那一刻", "需要编排者"):
        assert said in duty, said
    own_group = _between(FRAGMENT, "- **只给本组概念新增属性。**", "- 员工、经办人")
    assert "状态" in own_group and "`foreign_attribute`" in own_group


def test_the_manual_says_whose_state_it_is_in_both_languages() -> None:
    chinese = _flat(DOCS / "zh-CN" / "ontology-catalog.md")
    english = " ".join((DOCS / "en" / "ontology-catalog.md").read_text(encoding="utf-8").split())
    assert "状态属性建在它说的那个对象上" in chinese
    assert "A state attribute belongs to the object it describes" in english


def test_a_state_carried_only_by_another_table_still_asks_for_states(tmp_path) -> None:
    """The check follows the concept that owns the attribute, whichever table carries it, and
    never asks the detail's concept for the states of the object it points at."""
    ontology = {
        "doc_format": "ontology-json/3",
        "concepts": [
            {"id": "concept:loan", "kind": "entity", "name": "借据", "identifiers": ["id:loan_no"],
             "attributes": [{"id": "attr:loan.term", "name": "期数", "category": "descriptive"}]},
            {"id": "concept:customer", "kind": "entity", "name": "客户", "identifiers": ["id:customer_id"],
             "attributes": [{"id": "attr:customer.status", "name": "客户状态", "category": "state"}]},
        ],
        "identifiers": [{"id": "id:loan_no", "identifies": "concept:loan"},
                        {"id": "id:customer_id", "identifies": "concept:customer"}],
        "relations": [], "metrics": [], "constraints": [],
        "representations": [{"table": "demo_dwd.loan_df", "concept": "concept:loan", "bindings": [
            {"column": "loan_no", "to": "identifier", "ref": "id:loan_no"},
            {"column": "term", "to": "attribute", "ref": "attr:loan.term"},
            {"column": "customer_id", "to": "foreign_identifier", "ref": "id:customer_id"},
            {"column": "customer_status", "to": "foreign_attribute", "ref": "attr:customer.status",
             "via": "customer_id", "code_sets": ["code:customer_status"]}]}],
    }

    def check() -> list[str]:
        path = tmp_path / "ontology.json"
        path.write_text(json.dumps(ontology, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run([sys.executable, str(SKILL / "scripts" / "catalog_check.py"), str(path)],
                                capture_output=True, text=True)
        assert result.returncode in (0, 1), result.stderr
        return [line for line in result.stdout.splitlines() if line.startswith("state_without_states")]

    (line,) = check()
    assert "concept:customer" in line and "concept:loan" not in line
    ontology["concepts"][1]["states"] = {"attribute": "attr:customer.status", "values": [], "transitions": []}
    assert check() == []
