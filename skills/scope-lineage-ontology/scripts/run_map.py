#!/usr/bin/env python3
"""Write a map of a runbook run directory: what each item is, which step wrote it, where to look.

A finished run holds thirty-odd files and folders. The delivery report (``RESULT.md``) is
written by a model from a template and names only some of them; without a map, whoever uses
the run guesses what ``packets/``, ``digest/`` or ``reviews_prev/`` are, or which three files
the 问数 service needs. This script writes that map from one fixed table (``ENTRIES``), so it
never leaves an item out and never invents one:

  - 「找什么去哪找」: the files for each use (asking questions, the pages, the open questions,
    the acceptance scores, resuming the run), with the service commands filled in with this
    run's absolute paths;
  - every item the directory holds, with what it is, the step that writes it, whether it is a
    deliverable, a process file or a setting, and its size;
  - every item the table does not know, listed as such: the script does not guess.

  run_map.py RUN

The runbook's S13 writes it to ``$RUN/RUN_MAP.md``. It can run at any point of a run (items
not written yet are simply absent). Exit 0 with the map on stdout; exit 2 when RUN is not a
directory. Read-only; standard library only.
"""

from __future__ import annotations

import fnmatch
import shlex
import sys
import time
from pathlib import Path

DELIVERABLE = "交付物"
PROCESS = "过程文件"
SETTING = "设置与进度"
KINDS = (DELIVERABLE, PROCESS, SETTING)

# (name or glob, what it is, the step that writes it, kind). Names are the top-level items of
# $RUN, as appendix B of the runbook lists them; a test keeps every `$RUN/<name>` the skill
# mentions registered here.
ENTRIES: tuple[tuple[str, str, str, str], ...] = (
    ("RESULT.md", "交付报告：结论、数字、待确认汇总、工具和流程问题清单", "S13", DELIVERABLE),
    ("RUN_MAP.md", "本文件：运行目录地图（脚本生成，重跑即更新）", "S13", DELIVERABLE),
    ("onto", "构建好的本体目录 onto/ontology.json：问数、页面都读它", "S10g", DELIVERABLE),
    ("docs", "表语义，一张表一个 <表>.json：问数时的 --semantics", "S4 写、S7 改、S12 确认", DELIVERABLE),
    ("site", "页面：index.md（首页、缺口汇总）、概念页；site/semantics/ 是表语义页", "S9、S10g", DELIVERABLE),
    ("validation.json", "全量校验报告", "S9", DELIVERABLE),
    ("owners.json", "表 → 任务负责人（export_owners.py 从 artifacts/ 导出）：页面的 --owners，只在本机用", "按需", DELIVERABLE),
    ("catalog_check.txt", "目录遗漏检查的报告（含单位的两段「供人看」）", "S10g", DELIVERABLE),
    ("merged", "合并后的目录源文件：构建 onto/ 的输入，修正用 catalog changes 落在这里", "S10e、S10f", DELIVERABLE),
    ("confirmations", "owner 对待确认问题的回答，一天一个 <日期>.json", "S12", DELIVERABLE),
    ("confirmed", "带「已确认」的句子有没有超出回答：一张表一份核对结果", "S12", PROCESS),
    ("probes", "给待确认问题写的平台查询、检查报告、贴回的结果", "S9b（可选）", DELIVERABLE),
    ("round[0-9]*", "回归验收：题目、作答、判分、score/（几套题就几个）", "S11", DELIVERABLE),
    ("evaluation", "目录评价：REPORT.md 是报告，其余是事实表、陈述清单和评审人的原始结果", "S11b（可选）", DELIVERABLE),
    ("artifacts", "血缘解析结果，每个任务一个 lineage.json", "S1", PROCESS),
    ("corpus", "表卡 tables.json 与术语 glossary.json", "S2", PROCESS),
    ("profile", "从语料生成领域配置的证据、草稿、理由与决定", "S2a（可选）", PROCESS),
    ("candidates.tsv", "有生产任务的表", "S3", PROCESS),
    ("source_candidates.tsv", "源表：只被读、没有任务写它（表名、读它的任务数、读它的任务）", "S3", PROCESS),
    ("platform_candidates.tsv", "带了表详情时：语料表的全平台下游任务数、维表候选、缺表候选", "S3", PROCESS),
    ("packets", "每张表写作用的材料包 packet.md / packet.json", "S3", PROCESS),
    ("reviews", "当前审读、修订记录（.fixlog.txt）、重写前的旧审读与旧文档（.prior.*）", "S6、S7", PROCESS),
    ("reviews_prev", "被替换下来的审读备份（补审、复审、重写前）", "S4、S6、S8", PROCESS),
    ("prev", "重写前的旧文档（写作者看不到的位置）", "S4", PROCESS),
    ("blocked", "blocked 的文档与它的 FAIL 原文", "S5", PROCESS),
    ("blocked.txt", "blocked 的表", "S5", PROCESS),
    ("digest", "起草目录用的材料摘要 digest.md / digest.json", "S10b", PROCESS),
    ("leads", "补别名、区别和重复用的线索 answer-leads.md / answer-leads.json", "S10f", PROCESS),
    ("catalog", "起点目录加分组方案的修改", "S10a、S10c", PROCESS),
    ("catalog_plan.md", "目录分组方案", "S10c", PROCESS),
    ("catalog_touched.txt", "旧目录里提到本轮表的条目", "S10a", PROCESS),
    ("fragments", "目录片段，一组一个 <组名>.json", "S10d", PROCESS),
    ("merge_report.txt", "合并的输出", "S10e", PROCESS),
    ("changes", "目录改动账：谁、何时、为什么、改了什么，一份改动一个文件；撤销和重新合并后的重放都靠它，不手改、不删", "S10f", DELIVERABLE),
    ("catalog_changes.md", "S10f 的签收与 skip 行；没有 changes/ 时也是手工修正的记录", "S10f", PROCESS),
    ("tasks", "这次运行用的任务拷贝（分批加表的运行才有）", "build_run.sh（附录 E）", PROCESS),
    ("inputs", "这次运行用的每份输入的拷贝（分批加表的运行才有）", "build_run.sh（附录 E）", PROCESS),
    ("parse.log", "血缘解析的输出（分批加表的运行才有）", "build_run.sh（附录 E）", PROCESS),
    ("packet.log", "材料包的输出（分批加表的运行才有）", "build_run.sh（附录 E）", PROCESS),
    ("classify", "分类的清单：新表、复核分组（分批加表）", "classify_docs.py（附录 E）", PROCESS),
    ("upstream", "复核的准备与状态（分批加表）", "recheck_prepare.py、recheck_finish.py（附录 E）", PROCESS),
    ("ledger.md", "编排者账本：每次派发、回收、每一步的流水和问题清单", "S0 起每一步", PROCESS),
    ("inputs.json", "这次运行用了哪些输入、运行身份（分批加表）", "build_run.sh（附录 E）", SETTING),
    ("doc_runs.json", "每份文档在哪次运行里写、审过（分批加表）", "doc_runs.py mark / adopt（附录 E）", SETTING),
    ("carried_from.json", "从哪次运行搬来哪些文档、搬时的正文摘要（分批加表）", "carry_over.py（附录 E）", SETTING),
    ("classify_docs.json", "分类的记录：每张表的活、基线（分批加表；不要手删）", "classify_docs.py（附录 E）", SETTING),
    ("env.sh", "变量块：每个新 shell 先 `. env.sh`", "S0", SETTING),
    ("TOOL_VERSION", "工具版本与提交号", "S0", SETTING),
    ("tables.txt", "本轮范围内的表，一行一个 库.表", "S3（blocked 时删行）", SETTING),
    ("status.json", "每张表到了哪一步（semantic status --json 的输出）", "S4–S9 反复刷新", SETTING),
    ("next.json", "最近一次 semantic status --next 的输出", "S4–S9", SETTING),
    ("owner_decisions.md", "owner 已拍板的决定，一行一条：起草目录时原样交给起草者", "S0 起（有就写）", SETTING),
    ("sensitive-columns.txt", "owner 给的敏感列名单", "S9b（可选）", SETTING),
    (".write-test", "检查运行目录可写时留下的空文件", "S0", SETTING),
)


def entry_for(name: str) -> tuple[str, str, str, str] | None:
    for entry in ENTRIES:
        if fnmatch.fnmatchcase(name, entry[0]):
            return entry
    return None


def _size(path: Path) -> str:
    if path.is_dir():
        count = sum(1 for item in path.rglob("*") if item.is_file() and not item.name.startswith("."))
        return f"{count} 个文件"
    size = path.stat().st_size
    return f"{size} 字节" if size < 1024 else f"{size // 1024} KB"


def _tool_version(run: Path) -> str:
    try:
        first = (run / "TOOL_VERSION").read_text(encoding="utf-8").strip().splitlines()
    except OSError:
        return "（没有 TOOL_VERSION）"
    return first[0] if first else "（TOOL_VERSION 是空的）"


def _where(run: Path, relative: str, missing: str) -> str:
    path = run / relative
    return f"`{relative}`" if path.exists() else f"`{relative}`（还没有：{missing}）"


def _ask_block(run: Path) -> list[str]:
    ontology, semantics, pending = run / "onto" / "ontology.json", run / "docs", run / "onto" / "pending.jsonl"
    lines = [
        "- **问数**：三样东西——",
        f"  - 本体：{_where(run, 'onto/ontology.json', 'S10g 构建后才有')}",
        f"  - 表语义：{_where(run, 'docs', 'S4 写作后才有')}",
        f"  - 待确认记录：{_where(run, 'onto/pending.jsonl', '第一次用前先建一个空文件，命令见下')}",
    ]
    if not ontology.exists():
        return lines + ["  本体还没构建，问数要等 S10g。"]
    q = shlex.quote
    args = f"{q(str(ontology))} --semantics {q(str(semantics))} --pending {q(str(pending))}"
    lines += ["", "  ```bash"]
    if not pending.exists():
        lines.append(f"  touch {q(str(pending))}")
    lines += [
        "  # 问数页面（浏览器打开它打印的地址）；--ask-models 是你的模型配置文件",
        f"  scope-lineage-service http {args} --ask --ask-models <模型配置.json>",
        "  # 页面显示「任务负责人」（可选，只在本机）：先导出，再给 http 加 --owners",
        f"  python3 {q(str(Path(__file__).resolve().parent / 'export_owners.py'))} {q(str(run))}",
        f"  #   scope-lineage-service http ... --owners {q(str(run / 'owners.json'))}",
        "  # 给别的 Agent 用的 MCP（stdio），工具 ask / ask_result",
        f"  scope-lineage-service mcp {args} --ask --ask-models <模型配置.json>",
        "  # 不调模型、只查目录",
        f"  scope-lineage catalog search {q(str(ontology))} \"<要找的词>\" --semantics {q(str(semantics))}",
        "  ```",
    ]
    return lines


def render(run: Path, now: str | None = None) -> str:
    run = run.resolve()
    names = sorted(item.name for item in run.iterdir())
    known = [(name, entry_for(name)) for name in names]
    registered = [(name, entry) for name, entry in known if entry is not None]
    unknown = [name for name, entry in known if entry is None]
    rounds = [name for name, _ in registered if fnmatch.fnmatchcase(name, "round[0-9]*")]
    stamp = now or time.strftime("%Y-%m-%d %H:%M")

    out = [
        "# 运行目录地图",
        "",
        f"运行目录：`{run}`；工具版本：{_tool_version(run)}；生成于 {stamp}。",
        "这份地图由 `run_map.py` 按一张固定的表生成，不是模型写的；运行目录变了就重跑。",
        "",
        "## 找什么去哪找",
        "",
        f"- **结果和问题清单**：{_where(run, 'RESULT.md', 'S13 交付时写')}。",
        *_ask_block(run),
        f"- **看页面**：{_where(run, 'site/index.md', 'S10g 渲染后才有')}（首页、缺口汇总、概念页）；"
        f"表语义页 {_where(run, 'site/semantics', 'S9 渲染后才有')}。",
        "- **待确认问题**：`RESULT.md` 第四节；"
        f"{_where(run, 'catalog_check.txt', 'S10g')}；平台查询 {_where(run, 'probes', '可选的 S9b')}；"
        f"owner 的回答 {_where(run, 'confirmations', 'S12')}。",
        "- **验收得分**：" + ("、".join(f"`{name}/score/`" for name in rounds) if rounds else "还没有（S11）") + "。",
        "- **续跑、加表**：每个新 shell 先 `. env.sh`，再跑 `python3 \"$SKILL/scripts/next_step.py\" \"$RUN\"` 看下一步；"
        "账本 `ledger.md`。",
        "",
        "过程文件留着：续跑、复审、重写都按现在的位置找它们，不要挪、不要删。",
        "",
        "## 每一项是什么",
        "",
    ]
    for kind in KINDS:
        rows = [(name, entry) for name, entry in registered if entry[3] == kind]
        if not rows:
            continue
        out += [f"### {kind}", "", "| 名字 | 是什么 | 哪一步写 | 大小 |", "| --- | --- | --- | --- |"]
        for name, entry in rows:
            shown = f"{name}/" if (run / name).is_dir() else name
            out.append(f"| `{shown}` | {entry[1]} | {entry[2]} | {_size(run / name)} |")
        out.append("")
    out += ["## 不在流程约定里的", ""]
    if unknown:
        out.append("下面这些不是手册里哪一步写的（可能是手工留下的或别的工具写的），脚本不猜用途：")
        out.append("")
        for name in unknown:
            shown = f"{name}/" if (run / name).is_dir() else name
            out.append(f"- `{shown}`（{_size(run / name)}）")
    else:
        out.append("没有：目录里每一项都是流程约定里的。")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: run_map.py RUN", file=sys.stderr)
        return 2
    run = Path(argv[1])
    if not run.is_dir():
        print(f"run_map.py: not a directory: {run}", file=sys.stderr)
        return 2
    sys.stdout.write(render(run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
