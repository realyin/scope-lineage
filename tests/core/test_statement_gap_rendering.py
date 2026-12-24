"""A task's diagnostics.json records one statement's gap twice; a reader must see it once.

Parsing lifts every statement-level gap to the task level and adds which statement it came
from, so the two copies are not equal. Rendering a statement took both, and also took the
gaps the task level holds for the *other* statements.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scope_lineage.cli import main
from scope_lineage.render.diagnostics_view import fact_gaps_for
from scope_lineage.render.semantic_profile import build_semantic_profile


SQL = """
INSERT OVERWRITE TABLE mart.clean SELECT o.order_id FROM ods.orders o;
INSERT OVERWRITE TABLE mart.gapped
SELECT t.level FROM (
  SELECT level FROM (SELECT a.id FROM ods.a a) x JOIN (SELECT b.id FROM ods.b b) y ON x.id = y.id
) t;
INSERT OVERWRITE TABLE mart.stars SELECT * FROM ods.events;
"""


@pytest.fixture(scope="module")
def artifact_dir(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("statement-gaps")
    sql_path = root / "gaps.sql"
    sql_path.write_text(SQL, encoding="utf-8")
    assert main(["parse", "--sql-file", str(sql_path), "--out", str(root / "out")]) == 0
    assert main(["render", "--lineage", str(root / "out")]) == 0
    return root / "out" / "gaps"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _gap_lines(artifact_dir: Path) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = ""
    for line in (artifact_dir / "mapping.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## stmt:"):
            current = line[3:]
            sections[current] = []
        elif line.startswith("- ⚠ 缺口："):
            sections[current].append(line)
    return sections


def test_each_gap_is_one_line_under_the_statement_it_belongs_to(artifact_dir: Path) -> None:
    diagnostics = _read(artifact_dir / "diagnostics.json")
    own = {
        statement_id: entry["lineage_fact_gaps"]
        for statement_id, entry in diagnostics["statement_diagnostics"].items()
    }
    assert own["stmt:002"] and own["stmt:003"]  # otherwise this test proves nothing

    lines = _gap_lines(artifact_dir)
    assert lines["stmt:001"] == []
    assert len(lines["stmt:002"]) == len(own["stmt:002"])
    assert len(lines["stmt:003"]) == 1


def test_the_two_records_of_an_unexpanded_star_become_one_line_with_both_facts(
    artifact_dir: Path,
) -> None:
    (line,) = _gap_lines(artifact_dir)["stmt:003"]
    assert "gap_id=lineage_gap:0001" in line
    assert "target_table=mart.stars" in line


def test_the_semantic_profile_counts_the_same_gaps(artifact_dir: Path) -> None:
    profile = build_semantic_profile(
        _read(artifact_dir / "lineage.json"), _read(artifact_dir / "diagnostics.json")
    )
    counts = [item["confidence"]["fact_gap_count"] for item in profile["statements"]]
    assert counts == [len(lines) for lines in _gap_lines(artifact_dir).values()]


def test_the_recovered_syntax_mark_does_not_make_a_second_gap() -> None:
    own = {"gap_id": "lineage_gap:0001", "gap_type": "alias_binding_missing"}
    lifted = {"statement_id": "stmt:001", **own, "derived_from_recovered_syntax": True}
    diagnostics = {
        "lineage_fact_gaps": [lifted],
        "statement_diagnostics": {"stmt:001": {"lineage_fact_gaps": [own]}},
    }
    assert fact_gaps_for(diagnostics, "stmt:001") == [lifted]


def test_two_different_gaps_of_one_type_stay_two() -> None:
    own = [
        {"gap_id": f"lineage_gap:000{n}", "gap_type": "expression_source_unresolved"}
        for n in (1, 2)
    ]
    diagnostics = {
        "lineage_fact_gaps": [{"statement_id": "stmt:001", **own[0]}],
        "statement_diagnostics": {"stmt:001": {"lineage_fact_gaps": own}},
    }
    assert [gap["gap_id"] for gap in fact_gaps_for(diagnostics, "stmt:001")] == [
        "lineage_gap:0001",
        "lineage_gap:0002",
    ]


def test_a_gap_that_names_no_statement_applies_to_every_statement() -> None:
    script_wide = {"gap_type": "table_name_parameter_unbound"}
    diagnostics = {"lineage_fact_gaps": [script_wide], "statement_diagnostics": {}}
    assert fact_gaps_for(diagnostics, "stmt:001") == [script_wide]
