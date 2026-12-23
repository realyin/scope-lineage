#!/usr/bin/env python3
"""Say where a runbook run stands and what to do next.

An orchestrator working through ``references/runbook.md`` has to keep fourteen steps, a
per-table decision table (appendix A) and a dozen file conventions (appendix B) in its
head. One that loses track skips a step, redoes a finished one, or stops at the key-fold
``ontology`` and calls it done. This script reads only the files a run directory already
holds and prints:

  - the S0–S13 checklist, each step ``[x]`` done, ``[ ]`` not yet, or ``[-]`` skipped
    (S2a, the optional domain-profile step, is skipped when env.sh names a profile;
    S9b, the optional platform queries, is never current: ``[-]`` without
    ``probes/question-probes.json``, ``[x]`` when ``probes/check.txt`` is newer than it,
    otherwise ``[ ]`` with the check command printed under the checklist; S11b, the optional
    evaluation, is treated the same way after ``evaluation/REPORT.md``);
  - the current step, why it is current, and the file of that step to follow
    (``references/steps/<step>.md``);
  - while table semantics is in progress (S4–S9), each table's next action and template,
    taken from appendix A.
  - in a run built for later batches (``inputs.json``, appendix E), from S9 on, the tables whose
    documents are not yet recorded against this run, with the ``doc_runs.py mark`` command.

It never recomputes a table's stage. It reads ``$RUN/status.json`` as ``semantic status
--json`` wrote it, and when that file is missing or older than anything under ``docs/``,
``reviews/``, ``reviews_prev/``, ``packets/`` or the table pages (rendering moves a table to
``rendered``) it says so and prints the command that refreshes it. A step counts as done only when the files that step writes are there; the
script cannot tell whether their content is right -- each step's completion test in the
runbook still decides that.

After a catalog exists, confirmation (S12) writes answers into ``docs/`` in place. A digest
older than any document of the run's tables is rebuilt (S10b, no model); the catalog is not
re-drafted but edited by hand (S10f: ``catalog_changes.md`` older than the digest, with the
digest's answered questions listed) and then rebuilt and checked (S10g: ``onto/ontology.json``
or ``catalog_check.txt`` older than ``catalog_changes.md``). A run with a change ledger
(``changes/``, written by ``catalog changes``) counts a record like a line of that file, and is
sent to S10f to replay when ``merged/`` does not contain every recorded change. The signal is file mtimes, as for
``status.json``: the digest format stays as it is, a rewritten document always has a newer
mtime, and a false alarm (a copied run directory) costs one deterministic rerun.

  next_step.py RUN

Exit 0 with the report on stdout; exit 2 when RUN is not a directory. Read-only; standard
library only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_ledger
import confirmed_check

STEPS = [
    ("S0", "环境、版本与运行目录"),
    ("S1", "血缘解析"),
    ("S2", "表卡与术语"),
    ("S2a", "从语料生成领域配置（可选）"),
    ("S3", "选表与材料包"),
    ("S4", "写作"),
    ("S5", "校验与 blocked"),
    ("S6", "审读"),
    ("S7", "修订"),
    ("S8", "状态推进与复审"),
    ("S9", "全量校验与渲染表语义页"),
    ("S9b", "为待确认问题写平台查询（可选）"),
    ("S10a", "起点目录"),
    ("S10b", "起草材料 digest"),
    ("S10c", "起草概念与分组方案"),
    ("S10d", "片段"),
    ("S10e", "合并"),
    ("S10f", "合并后的手工修正"),
    ("S10g", "构建与渲染"),
    ("S11", "回归验收"),
    ("S11b", "评价目录（可选）"),
    ("S12", "确认回写（可选）"),
    ("S13", "交付"),
]
SKILL_DIR = Path(__file__).resolve().parent.parent                              # scope-lineage-ontology
STEP_FILES = SKILL_DIR / "references" / "steps"   # one file per step
ORDER = {step: index for index, (step, _) in enumerate(STEPS)}
TITLE = dict(STEPS)
STATUS_COMMAND = (
    'load_tables && sl semantic status "$RUN" --pages "$SEMPAGES" --json "$RUN/status.json" '
    '--only "${TABLES[@]}"'
)
GROUP = re.compile(r"^##\s+组\s+(\S+)\s*$", re.M)
# Table semantics is under way but status.json cannot say where: S4–S9 are all unknown.
REFRESH = "刷新状态"
PROBES_COMMAND = (
    'sl semantic probes check "$RUN/probes/question-probes.json" --packets "$RUN/packets" '
    '--docs "$RUN/docs" > "$RUN/probes/check.txt"; echo "exit=$?"'
)
TABLE_STEPS = {"S4", "S5", "S6", "S7", "S8", "S9"}


def _lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _question_set(run: Path) -> str:
    """The value of ``export Q=`` in env.sh, without a trailing comment."""
    for line in _lines(run / "env.sh"):
        if line.startswith("export Q="):
            return line.removeprefix("export Q=").split("#", 1)[0].strip().strip("'\"")
    return ""


def _env_value(run: Path, name: str) -> str:
    """The value of ``export NAME=`` in env.sh, unquoted, without a trailing comment."""
    for line in _lines(run / "env.sh"):
        if line.startswith(f"export {name}="):
            try:
                words = shlex.split(line, comments=True)
            except ValueError:
                return ""
            return words[1].split("=", 1)[1] if len(words) > 1 and "=" in words[1] else ""
    return ""


def _profile_step(run: Path, skipped: set[str]) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
    """S2a: draft a domain profile from the corpus, between S2 and the first packet;
    ``(S2a now, back to S3)``, each ``(step, reason)`` or None.

    Skipped when env.sh already names a profile or ``profile/DECISION`` records the
    decision (``enabled <sha256>`` / ``skipped <reason>``); a run whose packets were built
    without either never comes back to it. A profile newer than the oldest packet sends
    the run back to S3: every packet has to be rebuilt with it.
    """
    profile = _env_value(run, "DOMAIN_PROFILE")
    decided = (run / "profile" / "DECISION").is_file()
    packets = [path.stat().st_mtime for path in (run / "packets").glob("*/packet.json")]
    if not decided and (profile or packets):
        skipped.add("S2a")
    if not profile and not decided and not packets:
        return ("S2a", "S2 做完了，env.sh 的 DOMAIN_PROFILE 是空的，也没有 profile/DECISION"), None
    path = Path(profile) if profile else None
    if path and path.is_file() and packets and path.stat().st_mtime > min(packets):
        return None, ("S3", f"领域配置 {path} 比已有的材料包新：回 S3 用同一条命令重建全部材料包"
                            f"（packet_digest 会变）")
    return None, None


def _packet_gap(run: Path, tables: list[str], rebuild: tuple[str, str] | None) -> str | None:
    """Why S3 is not done: tables without a packet, or a profile newer than the packets."""
    no_packet = [table for table in tables if not (run / "packets" / table / "packet.json").is_file()]
    if no_packet:
        return "这些表还没有材料包：" + "、".join(no_packet)
    return rebuild[1] if rebuild else None


def _review_passes(run: Path) -> int:
    """``export REVIEW_PASSES=`` in env.sh: 2 asks for a second review of every first review. Absent: 1."""
    for line in _lines(run / "env.sh"):
        if line.startswith("export REVIEW_PASSES="):
            value = line.removeprefix("export REVIEW_PASSES=").split("#", 1)[0].strip().strip("'\"")
            return 2 if value == "2" else 1
    return 1


def _needs_second_review(run: Path, table: str) -> bool:
    """The review is still the first pass: not merged (T9 writes the ``两遍审读合并`` section),
    not fixed, not re-reviewed. A re-review (S8) is done once whatever REVIEW_PASSES says."""
    review = run / "reviews" / f"{table}.md"
    if not review.is_file() or (run / "reviews_prev" / f"{table}.round1.md").is_file():
        return False
    lines = [line.strip() for line in review.read_text(encoding="utf-8-sig").splitlines()]
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return False   # no front matter: `status` shows review_unparsed, handled before this
    front = lines[1:lines.index("---", 1)]
    if any(line.startswith("fixed_doc_digest") for line in front):
        return False
    return not any(line.startswith("## 两遍审读合并") for line in lines)


SECOND_REVIEW = "S6 补审（T9）：先把第一遍审读拷到 reviews_prev/<table>.pass1.md"


def _newest(run: Path, pages: Path) -> float:
    newest = 0.0
    for directory in [run / name for name in ("docs", "reviews", "reviews_prev", "packets")] + [pages]:
        for path in directory.rglob("*"):
            if path.is_file():
                newest = max(newest, path.stat().st_mtime)
    return newest


def _stale_digest(run: Path, tables: list[str]) -> list[str]:
    """The documents of ``tables`` newer than ``digest.md`` or ``digest.json``, whichever is older."""
    digest = [path.stat().st_mtime for path in (run / "digest").glob("digest.*")
              if path.name in ("digest.md", "digest.json")]
    built = min(digest) if digest else 0.0
    return [f"docs/{table}.json" for table in tables
            if (run / "docs" / f"{table}.json").is_file()
            and (run / "docs" / f"{table}.json").stat().st_mtime > built]


def _answered_questions(run: Path) -> list[str]:
    """``<table> qN: <question> -> <answer>`` for every answered question in digest.json."""
    try:
        digest = json.loads((run / "digest" / "digest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        f"  {entry.get('table')} {question.get('id')}: {question.get('text')} -> {question.get('answer')}"
        for entry in digest.get("tables") or [] if isinstance(entry, dict)
        for question in entry.get("answered_questions") or [] if isinstance(question, dict)
    ]


def _table_action(run: Path, row: dict, passes: int = 1) -> tuple[str, str]:
    """Appendix A: (step, action) for one table's stage and flags."""
    table, stage, flags = row["table"], row["stage"], set(row.get("flags") or [])
    review = row.get("review") or {}
    if "doc_misfiled" in flags:
        return "S4", "停：doc_misfiled，按附录 A 最后一行把 docs/ 里的文件改回 docs/<table>.json"
    if stage == "no_packet":
        return "S3", "建材料包（核对 tables.txt 拼写，不带 catalog 前缀；源表要在 source_candidates.tsv 里且有表结构）"
    if stage == "packet":
        return "S4", "S4 新写（T1）"
    if stage == "drafted" and "packet_stale" in flags:
        return "S4", "S4 重写准备 → 修正点清单 → 新写（T1，带清单）"
    if stage == "drafted":
        return "S5", "S5：写作第 1 轮补失败（T1 补失败）；第 2 轮或修订两轮后标 blocked"
    if stage == "valid" and "review_packet_stale" in flags:
        return "S6", "旧审读移到 reviews_prev/ → S6 首审（T2）"
    if stage == "valid" and "review_stale" in flags:
        return "S6", ("刚做过确认回写、改了行粒度 / 列含义 / 码值（审读没有高、中级问题的表确认后是这个状态，"
                      "--next fix 不列出它）：不审读，S7 修订一轮（T4 核对，带 FACTS）；"
                      "否则旧审读移到 reviews_prev/ → S6 首审（T2）")
    if stage == "valid":
        if (run / "reviews" / f"{table}.prior.md").is_file():
            return "S6", "S6 重写后首审（T2，带旧审读）"
        return "S6", "S6 首审（T2）"
    if stage == "reviewed" and "review_unparsed" in flags:
        return "S6", "审读移到 reviews_prev/<table>.unparsed.md → S6 首审（T2）"
    if stage == "reviewed" and "fix_unconfirmed" in flags:
        return "S7", "S7 核对模式（T4 核对，带 FACTS）：修订被中断，或刚做过确认回写、改了行粒度 / 列含义 / 码值"
    if stage in ("reviewed", "fixed") and passes == 2 and _needs_second_review(run, table):
        return "S6", SECOND_REVIEW
    if stage == "reviewed":
        return "S7", "S7 首修（T4），回报后存修订记录"
    if stage == "fixed":
        round1 = run / "reviews_prev" / f"{table}.round1.md"
        if (review.get("high") or 0) >= 1 and not round1.is_file():
            return "S8", "S8 复审（T3）：先备份首轮审读到 reviews_prev/<table>.round1.md"
        if "render_stale" in flags:
            return "S9", "S9 重新渲染"
        return "S9", "等其余表；全部 fixed 后 S9 渲染"
    if stage == "rendered":
        return "S10a", "完成"
    return "S4", f"未知阶段 {stage}：照附录 A 判断"


def _catalog_step(run: Path, tables: list[str]) -> tuple[str, str, list[str]] | None:
    """S10b–S10g once the starting catalog exists: (step, reason, lines), or None when all are done."""
    try:
        records = change_ledger.files(run / "changes")
        started, contained = (change_ledger.through(run / name) for name in ("catalog", "merged"))
    except change_ledger.Broken as error:
        return "S10f", f"改动账读不了：{error}。不要手改 changes/，从备份恢复后再继续", []
    if (run / "changes" / change_ledger.TXN).exists():
        return "S10f", ("上一次 catalog changes 写到一半停了：跑 `sl catalog changes log \"$RUN\"`，"
                        "它会先把那份改动做完或退掉，再看账"), []
    if max(started, contained) > len(records):
        return "S10a", (f"目录里已含第 {max(started, contained)} 份改动，changes/ 里只有 {len(records)} 份："
                        "起点目录带着改动账来的，把旧运行的 changes/ 整个拷进来（S10a）"), []
    if not (run / "digest" / "digest.md").is_file():
        return "S10b", "缺 digest/digest.md", []
    stale = _stale_digest(run, tables)
    if stale:
        return "S10b", ("这些文档比 digest 新（多半是 S12 确认回写或之后的修订改了它们）："
                        + "、".join(stale) + "。重跑 S10b（确定性命令，不派模型）；目录已经起草过的不回 S10c，"
                        "之后到 S10f 手改"), []
    plan = run / "catalog_plan.md"
    if not plan.is_file():
        return "S10c", "缺 catalog_plan.md", []
    groups = GROUP.findall(plan.read_text(encoding="utf-8"))
    no_fragment = [group for group in groups if not (run / "fragments" / f"{group}.json").is_file()]
    if not groups or no_fragment:
        return "S10d", "这些组还没有片段：" + ("、".join(no_fragment) or "catalog_plan.md 里没有「## 组 …」"), []
    if not (run / "merged").is_dir() or not (run / "merge_report.txt").is_file():
        return "S10e", "缺 merged/ 或 merge_report.txt", []
    if contained < len(records):
        return "S10f", (f"merged/ 重新合并过，只含到第 {contained} 份改动，账上有 {len(records)} 份："
                        "先重放 `sl catalog changes replay \"$RUN\" --by <谁>`，有冲突按 S10f 逐条定"), []
    changes = run / "catalog_changes.md"
    if not changes.is_file():
        return "S10f", "缺 catalog_changes.md（没有要改的也写一行「无改动」）", []
    # A replay puts old changes back; only a change or an undo says S10f was looked at again.
    signed = max(path.stat().st_mtime for path in
                 [changes, *(record for record in records if not record.name.endswith("-replay.json"))])
    if signed < (run / "merge_report.txt").stat().st_mtime:
        # S10c may have opened it (skip lines, incremental changes); S10f writes it after the merge.
        return "S10f", "catalog_changes.md 还是合并前写的：S10f 做完要在末尾记改动（没有就加一行「无改动」）", []
    if signed < (run / "digest" / "digest.md").stat().st_mtime:
        # Only a digest rebuilt after the merge (S12 → S10b) is newer than catalog_changes.md.
        answered = _answered_questions(run)
        return "S10f", ("digest 在目录合并之后重建过（S12 确认回写后重跑了 S10b）：逐条看下面 digest 里已回答的问题，"
                        "涉及标识符（唯一范围、编号对应）或关系的，按 S10f 用 `catalog changes apply` 改；"
                        "没有要改的在末尾加一行「确认后无改动」"
                        + ("" if answered else "（digest.json 里没有已回答的问题）")), answered
    if not (run / "onto" / "ontology.json").is_file() or not (run / "site" / "concepts").is_dir():
        return "S10g", "缺 onto/ontology.json 或 site/concepts/", []
    if not (run / "catalog_check.txt").is_file():
        return "S10g", "缺 catalog_check.txt（S10g 最后一条：漏做检查）", []
    built = min((run / name).stat().st_mtime for name in ("onto/ontology.json", "catalog_check.txt"))
    edited = [changes, *records, *(path for path in [run / "merged" / change_ledger.MARK] if path.is_file())]
    if built < max(path.stat().st_mtime for path in edited):
        return "S10g", "catalog_changes.md 或 changes/ 比 onto/ontology.json 或 catalog_check.txt 新：S10f 改过目录，重新构建、渲染并检查", []
    return None


def _assess(run: Path) -> tuple[str, str, list[str], set[str]]:
    """(current step, reason, per-table lines, skipped steps)."""
    skipped = {"S12"}
    rounds = sorted(path for path in run.glob("round*") if path.is_dir())
    if not _question_set(run) and not rounds:
        skipped.add("S11")   # no question set named and no round started: nothing to accept

    missing = [name for name in ("env.sh", "TOOL_VERSION", "ledger.md") if not (run / name).is_file()]
    if missing:
        return "S0", "缺 " + "、".join(missing), [], skipped
    if not any((run / "artifacts").rglob("lineage.json")):
        return "S1", "artifacts/ 里还没有 lineage.json", [], skipped
    missing = [f"corpus/{name}" for name in ("tables.json", "glossary.json") if not (run / "corpus" / name).is_file()]
    if missing:
        return "S2", "缺 " + "、".join(missing), [], skipped
    profile_now, profile_rebuild = _profile_step(run, skipped)
    if profile_now:
        return (*profile_now, [], skipped)

    blocked = set(_lines(run / "blocked.txt"))
    tables = [table for table in _lines(run / "tables.txt") if table not in blocked]
    if not tables:
        return "S3", "tables.txt 不存在或是空的", [], skipped
    gap = _packet_gap(run, tables, profile_rebuild)
    if gap:
        return "S3", gap, [], skipped

    status = run / "status.json"
    if not status.is_file():
        return REFRESH, "没有 status.json，不知道每张表在 S4–S9 的哪一步", [], skipped
    report = json.loads(status.read_text(encoding="utf-8"))
    pages = Path((report.get("directories") or {}).get("pages") or run / "site" / "semantics")
    if status.stat().st_mtime < _newest(run, pages):
        return REFRESH, "status.json 比 docs/ reviews/ packets/ 或表语义页旧，不能信", [], skipped
    rows = {row["table"]: row for row in report.get("tables", [])}
    actions, passes = [], _review_passes(run)
    for table in tables:
        row = rows.get(table, {"table": table, "stage": "no_packet"})
        actions.append((table, row["stage"], *_table_action(run, row, passes)))
    lines = [f"  {table}  {stage}  → {action}" for table, stage, _, action in actions]
    earliest = min((step for *_, step, _ in actions), key=ORDER.__getitem__)
    if ORDER[earliest] <= ORDER["S9"]:
        return earliest, "表语义还没全部 rendered，每张表的下一步见下", lines, skipped

    if not any((run / "catalog" / name).is_file() for name in ("catalog.json", "catalog.yaml", "catalog.yml")):
        return "S10a", "catalog/ 里还没有 catalog.json 或 catalog.yaml", [], skipped
    catalog_step = _catalog_step(run, tables)
    if catalog_step:
        return (*catalog_step, skipped)
    unscored = [path.name for path in rounds if not any((path / "score").glob("*"))]
    if "S11" not in skipped and not rounds:
        return "S11", "env.sh 里 Q 不为空，round1/score/ 还是空的", [], skipped
    if unscored:
        return "S11", "这些验收目录还没有 score/ 产出：" + "、".join(unscored) + "（每套题一个 round 目录）", [], skipped
    if not (run / "RESULT.md").is_file():
        return "S13", "缺 RESULT.md", [], skipped
    return "完成", "S13 的 RESULT.md 已写", [], skipped


def _env_fix(run: Path) -> list[str]:
    """An env.sh written before 0.13.0 points SKILL at scope-lineage, where runlib.sh no longer is."""
    env = run / "env.sh"
    if not env.is_file() or re.search(r"^\s*(?:export\s+)?LINEAGE_SKILL=", env.read_text(encoding="utf-8"), re.M):
        return []
    return [
        "先改 env.sh：它是 0.13.0 之前写的，SKILL 还指着 scope-lineage，流程文件已搬到 scope-lineage-ontology，",
        "`. env.sh` 会找不到 runlib.sh。把 SKILL 那一行换成下面两行（steps/00-before.md 0.4「旧运行续跑」）：",
        f"  export SKILL='{SKILL_DIR}'",
        f"  export LINEAGE_SKILL='{SKILL_DIR.parent / 'scope-lineage'}'",
        "",
    ]


def _probes_state(run: Path) -> str | None:
    """S9b: None without a probes file, ``checked`` when ``probes/check.txt`` is not older than
    it, else why the check has to run again. Optional: it never changes the current step."""
    probes = run / "probes" / "question-probes.json"
    if not probes.is_file():
        return None
    report = run / "probes" / "check.txt"
    if not report.is_file():
        return "有 probes/question-probes.json，还没有检查报告 probes/check.txt"
    if report.stat().st_mtime < probes.stat().st_mtime:
        return "probes/question-probes.json 比检查报告 probes/check.txt 新"
    return "checked"


def _probes_hint(state: str | None) -> list[str]:
    if state in (None, "checked"):
        return []
    return [
        f"S9b（可选，不影响当前步）：{state}。先 . \"$RUN/env.sh\"，再检查（有 FAIL 照 S9b 交回返工）：",
        f"  {PROBES_COMMAND}",
        "",
    ]


def _evaluation_state(run: Path) -> str | None:
    """S11b: None without a statement list, ``done`` when the report has nothing open and is not older
    than the list or any reviewer's file, else why it has to be written again. Optional, like S9b."""
    folder = run / "evaluation"
    if not (folder / "statements.json").is_file():
        return None
    report = folder / "REPORT.md"
    if not report.is_file():
        return "evaluation/ 里列了陈述，还没有报告"
    if report.stat().st_mtime < max(path.stat().st_mtime for path in [folder / "statements.json", *folder.glob("*/*.jsonl")]):
        return "评审结果比 evaluation/REPORT.md 新"
    return "evaluation/REPORT.md 第五节还有没做完的" if "**还没做完**" in report.read_text(encoding="utf-8") else "done"


def _evaluation_hint(state: str | None) -> list[str]:
    if state in (None, "done"):
        return []
    return [f"S11b（可选，不影响当前步）：{state}。照 {STEP_FILES}/S11b.md 接着做，最后重写报告：",
            '  python3 "$SKILL/scripts/eval_report.py" report "$RUN"', ""]


def _leads_hint(run: Path, current: str) -> list[str]:
    """Tables whose document was not read against dates or units the packet now shows. Whether to
    write one again is decided per table (S3), so it never changes the current step."""
    if current == REFRESH or ORDER.get(current, len(STEPS)) < ORDER["S4"]:
        return []
    try:
        rows = json.loads((run / "status.json").read_text(encoding="utf-8"))["tables"]
    except (OSError, ValueError, KeyError):
        return []
    blocked, lines = set(_lines(run / "blocked.txt")), []
    for row in rows:
        found = row.get("unread_leads") or {}
        if not found or row["table"] in blocked:
            continue
        dates = "、".join(f"{item['column']}（{item['distinct']} 个取值）" for item in found.get("dates") or [])
        words = [f"一个分区里不止一个日期：{dates}"] if dates else []
        words += [f"写明了单位、文档没写：{'、'.join(found['units'])}"] if found.get("units") else []
        lines.append(f"  {row['table']}  {'；'.join(words)}")
    if not lines:
        return []
    return [f"文档没对照过的实测材料（leads_unread，不改变当前步；要不要重写照 {STEP_FILES}/S3.md「重建材料包」定）：",
            *lines, ""]


def _confirmed_hint(run: Path, current: str) -> list[str]:
    """Tables whose 已确认 sentences wait for S12's check, once writing is over. It never changes the current step."""
    if current == REFRESH or ORDER.get(current, len(STEPS)) < ORDER["S9"]:
        return []
    try:
        todo, _ = confirmed_check.pending(run)
    except (OSError, ValueError, AttributeError):
        return []     # an unreadable document or answer file is S9's or S12's own error
    if not todo:
        return []
    return [f"带「已确认」的句子还要核对或收窄（不改变当前步；照 {STEP_FILES}/S12.md「T4 之后核对」一段做，"
            "做完重跑 S9 的校验和渲染）：", *(f"  {line}" for line in todo), ""]


def _mark_fix(run: Path, current: str) -> list[str]:
    """A run built by build_run.sh (appendix E: it has inputs.json) records, before S9, the run each table's document
    was written and reviewed in (doc_runs.py mark). Tables not recorded against this run are listed; the next batch
    rewrites them otherwise. Only the record is read: whether mark accepts a table is mark's to say."""
    if not (run / "inputs.json").is_file() or current == REFRESH or ORDER.get(current, len(STEPS)) < ORDER["S9"]:
        return []
    try:
        record = json.loads((run / "doc_runs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {}
    here = os.path.realpath(run)
    blocked = set(_lines(run / "blocked.txt"))
    unmarked = [t for t in _lines(run / "tables.txt") if t not in blocked
                and not (isinstance(record, dict) and isinstance(record.get(t), dict) and record[t].get("run") == here)]
    if not unmarked:
        return []
    return [
        "先 mark：这是分批加表的运行（有 inputs.json），这些表的文档还没记在这次运行上：" + "、".join(unmarked) + "。",
        f"S9 之前跑（{STEP_FILES}/appendix-E.md；exit=2 时照 refused 做，见 appendix-F.md）：",
        '  slpy "$SKILL/scripts/batch/doc_runs.py" mark "$RUN" --all; echo "exit=$?"',
        "",
    ]


def _confirmations_fix(run: Path, current: str) -> list[str]:
    """FACTS and the replay after every write read $RUN/confirmations; S0 makes it."""
    if current == "S0" or (run / "confirmations").is_dir():
        return []
    return [
        "先建确认目录：写作、审读、修订的 FACTS 和写后重放都读 $RUN/confirmations（S0 会建，旧运行没有）：",
        '  mkdir -p "$RUN/confirmations"',
        "",
    ]


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("用法：next_step.py RUN", file=sys.stderr)
        return 2
    run = Path(argv[1])
    if not run.is_dir():
        print(f"运行目录不存在：{run}", file=sys.stderr)
        return 2
    current, reason, lines, skipped = _assess(run)
    position = ORDER["S4"] if current == REFRESH else ORDER.get(current, len(STEPS))

    probes, evaluation = _probes_state(run), _evaluation_state(run)
    out = [f"运行目录：{run}", *_env_fix(run), *_confirmations_fix(run, current), *_mark_fix(run, current), "进度："]
    for step, title in STEPS:
        if step == "S9b":
            mark = "[-]" if probes is None else "[x]" if probes == "checked" else "[ ]"
        elif step == "S11b":
            mark = "[-]" if evaluation is None else "[x]" if evaluation == "done" else "[ ]"
        elif step in skipped:
            mark = "[-]"
        elif current == REFRESH and step in TABLE_STEPS:
            mark = "[?]"
        elif ORDER[step] < position:
            mark = "[x]"
        else:
            mark = "[ ]"
        out.append(f"  {mark} {step} {title}" + ("  ← 当前" if step == current else ""))
    out.append("")
    out.extend(_probes_hint(probes))
    out.extend(_evaluation_hint(evaluation))
    out.extend(_leads_hint(run, current))
    out.extend(_confirmed_hint(run, current))
    if current == "完成":
        out.append("当前：完成")
        out.append(f"原因：{reason}")
    elif current == REFRESH:
        out.append(f"当前：{REFRESH}")
        out.append(f"原因：{reason}")
        out.append(f"做法：先 . \"$RUN/env.sh\"，再跑 {STATUS_COMMAND}；然后再跑一次本脚本。")
    else:
        out.append(f"当前：{current} {TITLE[current]}")
        out.append(f"原因：{reason}")
        out.append(f"做法：读 {STEP_FILES}/{current}.md（手册 references/runbook.md 的「{current}」一步），照前提检查、命令、完成判据做；做完再跑一次本脚本。")
    if lines:
        out.append("digest 里已回答的问题（表 问题 id: 问题 -> 回答）：" if current == "S10f"
                   else "每张表的下一步（附录 A）：")
        out.extend(lines)
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
