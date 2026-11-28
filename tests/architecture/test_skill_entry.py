"""The thin entry: the lineage skill routes a request to 问数 / 建设 / 看待办, or asks.

It adds no capability, so what can be tested is the routing text itself and the ten phrasings
(``fixtures/entry_routing.json``) a reviewer replays against it.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "scope-lineage" / "SKILL.md"
CASES = json.loads((Path(__file__).parent / "fixtures" / "entry_routing.json").read_text(encoding="utf-8"))["cases"]
BRANCHES = {"问数", "建设", "看待办", "不清楚"}
HEADING = "## Entry: route the request first"


def _entry_section() -> str:
    text = SKILL.read_text(encoding="utf-8")
    start = text.index(HEADING)
    return text[start:text.index("\n## ", start + 1)]


def test_the_entry_comes_before_every_other_section():
    text = SKILL.read_text(encoding="utf-8")
    assert text.index(HEADING) == text.index("\n## ") + 1


def test_the_entry_names_three_branches_their_targets_and_the_fallback():
    section = _entry_section()
    for branch in BRANCHES:
        assert f"| **{branch}** |" in section, branch
    for target in ("workflows/catalog-answers.md", "multi-turn", "scope-lineage-ontology", "next_step.py",
                   "catalog pending list", "/api/questions", "ask one short question"):
        assert target in section, target
    assert "one line naming it" in section and "分流：" in section


def test_the_entry_keeps_the_safety_rules():
    section = _entry_section()
    assert "never changes the ontology" in section
    assert "only after the asker agrees" in section


def test_ten_phrasings_cover_every_branch_with_two_ambiguous():
    assert len(CASES) == 10 and len({case["text"] for case in CASES}) == 10
    assert {case["branch"] for case in CASES} == BRANCHES
    assert sum(case["branch"] == "不清楚" for case in CASES) == 2
