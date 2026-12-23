"""One file per step, one file per role, and an index that names them all.

The runbook was one 1,500-line file and the templates another 900-line one; an orchestrator
found its step by searching, and a person could not see the procedure's shape. Each step
and each template is its own file now, ``runbook.md`` and ``runbook-templates.md`` are the
indexes, and ``next_step.py`` prints the file to read. These tests keep the pieces and the
indexes from drifting apart.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
LINEAGE = SKILLS / "scope-lineage"
SKILL = SKILLS / "scope-lineage-ontology"      # the S0-S13 procedure lives here
ASK = SKILLS / "scope-lineage-ask"             # 问数: the walk and the "what is X" reference
REFS = SKILL / "references"
STEPS = REFS / "steps"
TEMPLATES = REFS / "templates"

_spec = importlib.util.spec_from_file_location("next_step", SKILL / "scripts" / "next_step.py")
next_step = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(next_step)
STEP_IDS = [step for step, _ in next_step.STEPS]


@pytest.mark.parametrize("step", STEP_IDS)
def test_every_step_the_progress_script_knows_has_its_own_file(step):
    path = STEPS / f"{step}.md"
    assert path.is_file(), path
    heading = "### " if re.fullmatch(r"S10[a-g]", step) else "## "
    assert path.read_text(encoding="utf-8").startswith(f"{heading}{step} "), path


def test_the_runbook_is_an_index_that_links_every_step_file():
    text = (REFS / "runbook.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 120
    linked = set(re.findall(r"\]\((steps/[^)]+\.md)\)", text))
    assert linked == {f"steps/{path.name}" for path in STEPS.glob("*.md")}
    assert "### 0.5 主流程总览" in text and "### 0.6 每一步做完：跑进度脚本" in text


def test_every_template_is_one_file_and_the_templates_index_links_it():
    names = sorted(path.name for path in TEMPLATES.glob("*.md"))
    roles = [f"T{n}" for n in range(1, 10)] + ["T-domain-profile", "T-eval-judge", "T-eval-missed", "T-eval-model", "T-eval-settle", "T-probes"]
    assert names == sorted([f"{role}.md" for role in roles] + ["checklist.md", "ledger.md", "result.md"])
    for role in roles:
        text = (TEMPLATES / f"{role}.md").read_text(encoding="utf-8")
        assert text.startswith(f"## {role} ") and text.count("<!-- fill: ") == 1 and text.count("\n----8<----\n") == 2
    index = (REFS / "runbook-templates.md").read_text(encoding="utf-8")
    assert len(index.splitlines()) <= 80
    assert set(re.findall(r"\]\((templates/[^)]+\.md)\)", index)) == {f"templates/{name}" for name in names}


def test_no_step_file_is_a_wall_of_text():
    sizes = {path.name: len(path.read_text(encoding="utf-8").splitlines()) for path in STEPS.glob("*.md")}
    assert {name: size for name, size in sizes.items() if size > 170} == {}


def _skill_files():
    # catalog-elements.md is sections of docs/ontology-catalog.md, bundled as they are: its links are the docs' own
    return [path for skill in ("scope-lineage", "scope-lineage-ontology", "scope-lineage-ask") for path in (SKILLS / skill).rglob("*.md")
            if path.name != "catalog-elements.md"]


def test_every_file_a_skill_document_points_to_exists():
    missing = []
    for path in _skill_files():
        home = SKILLS / path.relative_to(SKILLS).parts[0]
        text = path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+\.(?:md|py|sh|json|yaml))\)", text):
            if not target.startswith("http") and not (path.parent / target).exists():
                missing.append(f"{path.relative_to(SKILLS)}: ({target})")
        for target in re.findall(r"`((?:\$SKILL/|\{SKILL\}/|\$LINEAGE_SKILL/|\{LINEAGE_SKILL\}/)?(?:references|scripts|steps|templates|workflows)/[\w./-]+\.(?:md|py|sh))`", text):
            relative = re.sub(r"^(\$|\{)(LINEAGE_)?SKILL\}?/", "", target)
            if "LINEAGE_SKILL" in target:
                bases = [LINEAGE]
            elif target.startswith(("$SKILL", "{SKILL}")):
                bases = [home]
            else:
                bases = [path.parent, home, home / "references", path.parents[1]]
            if not any((base / relative).exists() for base in bases):
                missing.append(f"{path.relative_to(SKILLS)}: `{target}`")
    assert missing == []


def test_the_progress_script_prints_the_file_of_the_current_step(tmp_path):
    done = subprocess.run([sys.executable, str(SKILL / "scripts" / "next_step.py"), str(tmp_path)], capture_output=True, text=True)
    assert f"{SKILL}/references/steps/S0.md" in done.stdout, done.stdout


WORKFLOWS = LINEAGE / "workflows"


def test_the_lineage_skill_is_a_router_with_one_file_per_workflow():
    text = (LINEAGE / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 250
    names = {path.name for path in WORKFLOWS.glob("*.md")}
    assert len(names) >= 12
    assert set(re.findall(r"\]\(workflows/([^)]+\.md)\)", text)) == names
    for path in WORKFLOWS.glob("*.md"):
        assert path.read_text(encoding="utf-8").startswith("### "), path


def test_the_ontology_skill_holds_the_procedure_and_the_lineage_skill_does_not():
    for name in ("references/runbook.md", "references/runbook-templates.md", "scripts/init_run.py", "scripts/runlib.sh",
                 "scripts/fill.py", "scripts/next_step.py", "scripts/catalog_check.py", "scripts/make_corrections.py",
                 "scripts/run_map.py"):
        assert (SKILL / name).is_file(), name
        assert not (LINEAGE / name).exists(), name
    assert not (LINEAGE / "references" / "steps").exists() and not (LINEAGE / "references" / "templates").exists()


def test_the_lineage_skill_points_at_no_file_inside_the_ontology_skill():
    # ontology -> lineage only: the lineage skill may name the other skill, never reach into its files
    reach = re.compile(r"scope-lineage-ontology/(?:references|scripts)/")
    offenders = [str(path.relative_to(SKILLS)) for path in LINEAGE.rglob("*") if path.is_file()
                 and path.suffix in {".md", ".py", ".sh"} and reach.search(path.read_text(encoding="utf-8"))]
    assert offenders == []


def test_the_ontology_skill_uses_lineage_files_only_through_lineage_skill():
    # a bare $SKILL/… path to a lineage-only file would break once the two skills are installed apart
    lineage_only = [p.relative_to(LINEAGE).as_posix() for p in LINEAGE.rglob("*") if p.is_file() and p.name != "SKILL.md"]
    offenders = []
    for path in SKILL.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for name in lineage_only:
            if re.search(r"(?:\$SKILL|\{SKILL\})/" + re.escape(name), text):
                offenders.append(f"{path.relative_to(SKILLS)}: {name}")
    assert offenders == []


def test_the_ask_skill_holds_the_walk_and_the_lineage_skill_does_not():
    for name in ("SKILL.md", "references/catalog-answers.md", "references/catalog-questions.md"):
        assert (ASK / name).is_file(), name
    assert not (LINEAGE / "workflows" / "catalog-answers.md").exists()
    assert not (LINEAGE / "references" / "catalog-questions.md").exists()
    entry = (ASK / "SKILL.md").read_text(encoding="utf-8")
    assert entry.startswith("---\nname: scope-lineage-ask\n")
    assert set(re.findall(r"\]\((references/[^)]+\.md)\)", entry)) == {
        f"references/{path.name}" for path in (ASK / "references").glob("*.md")}


def test_no_other_skill_points_at_a_file_inside_the_ask_skill():
    # the other skills may name scope-lineage-ask or its SKILL.md, never reach into its files
    reach = re.compile(r"scope-lineage-ask/(?:references|scripts)/")
    offenders = [str(path.relative_to(SKILLS)) for root in (LINEAGE, SKILL) for path in root.rglob("*")
                 if path.is_file() and path.suffix in {".md", ".py", ".sh"} and reach.search(path.read_text(encoding="utf-8"))]
    assert offenders == []


def test_the_ask_skill_stands_alone():
    # installed by itself it must still work: no path into another skill, no variable naming one
    reach = re.compile(r"scope-lineage(?:-ontology)?/(?:references|scripts|workflows)/|\$\{?LINEAGE_SKILL|\$\{?SKILL\b|\.\./")
    offenders = [str(path.relative_to(SKILLS)) for path in ASK.rglob("*") if path.is_file()
                 and reach.search(path.read_text(encoding="utf-8"))]
    assert offenders == []


def test_the_ask_skill_prefers_the_ask_tool_and_says_how_to_use_it() -> None:
    text = (ASK / "SKILL.md").read_text(encoding="utf-8")
    for needed in ("`ask` 工具（首选）", "原话", "原样", "ask_result", "add_pending(conversation, run)",
                   "新问题不带", "提问者看不到工具输出", "不替服务改 SQL"):
        assert needed in text, needed
