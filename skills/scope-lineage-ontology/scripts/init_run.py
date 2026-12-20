#!/usr/bin/env python3
"""Write a run's ``env.sh``: ``init_run.py --run DIR --scratch DIR --tasks DIR --schema PATH``.

``env.sh`` holds the run's paths and ends by sourcing ``runlib.sh`` (``sl``, ``fill``,
``note``, ``load_tables``). Every Bash call of the run starts with ``. <run>/env.sh``.
The skill directory is the one this script lives in (``scope-lineage-ontology``); the
lineage skill (``scope-lineage``, whose ``query.py`` S1 runs) is the one beside it unless
``--lineage-skill`` names another; the tool checkout is the repository when there is one,
otherwise empty (the installed ``scope-lineage`` is used). An existing
``env.sh`` is never overwritten: edit its right-hand sides, or pass ``--force``.
``--domain-profile`` names the run's ``domain-profile/1`` file; ``env.sh`` keeps it as
``DOMAIN_PROFILE`` and ``runlib.sh`` exports it as ``SCOPE_LINEAGE_DOMAIN_PROFILE``, which
``semantic packet``, ``semantic validate`` and ``ontology`` read when no flag is given.

It also starts the run's ledger, ``ledger.md``, from ``references/templates/ledger.md`` (the
block inside its fence, without the example row); an existing ledger is left as it is.
"""

from __future__ import annotations

import argparse
import os
import shlex
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
LINEAGE_BESIDE = os.path.join(os.path.dirname(SKILL), "scope-lineage")


def _tool() -> str:
    root = os.path.dirname(os.path.dirname(SKILL))
    inside = os.path.basename(os.path.dirname(SKILL)) == "skills" and os.path.isfile(os.path.join(root, "pyproject.toml"))
    return root if inside else ""


def _ledger(run: str) -> str:
    """The ledger skeleton: the template's fenced block, its example row dropped, the run named."""
    with open(os.path.join(SKILL, "references", "templates", "ledger.md"), encoding="utf-8") as handle:
        text = handle.read()
    block = text.split("```markdown\n", 1)[1].rsplit("```", 1)[0]
    lines = [line for line in block.splitlines() if not line.startswith("| demo_")]
    return "\n".join(lines).rstrip("\n").replace("<RUN 目录名>", os.path.basename(run)) + "\n\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="运行目录（新建，不复用旧的）")
    parser.add_argument("--scratch", required=True, help="临时目录，不放在运行目录里面")
    parser.add_argument("--tasks", required=True, help="任务 JSON 目录")
    parser.add_argument("--schema", required=True, help="表元数据：rich-JSON 目录或文件")
    parser.add_argument("--ddl", default="", help="目标表 DDL 元数据；和 --schema 是同一目录就写同一个值")
    parser.add_argument("--patch", default="", help="owner 审过的 metadata-patch.json")
    parser.add_argument("--overrides", default="", help="owner 审过的 glossary.overrides.json")
    parser.add_argument("--table-details", default="",
                        help="平台的表详情导出目录（每表一个子目录，含 表语义_<库.表>.json）；可选")
    parser.add_argument("--code-dictionary", default="",
                        help="owner 的码值字典 CSV（序号,表分层,分类,ods枚举值,枚举说明）；可选")
    parser.add_argument("--questions", default="", help="回归题集（question-set/1）")
    parser.add_argument("--domain-profile", default="",
                        help="领域配置 domain-profile/1（业务词和表名后缀约定）；整次运行只用这一份")
    parser.add_argument("--review-passes", type=int, choices=(1, 2), default=1,
                        help="审读遍数；审读和写作只能用同一种模型时写 2（每张表首审后再补审一遍，见 S6）")
    parser.add_argument("--lineage-skill", default=None,
                        help="scope-lineage skill 目录；不写时取本 skill 旁边的 scope-lineage")
    parser.add_argument("--tool", default=None, help="工具仓库根目录；不写时自动判断，pip 安装时为空")
    parser.add_argument("--force", action="store_true", help="覆盖已有的 env.sh")
    args = parser.parse_args()

    run, scratch = os.path.abspath(args.run), os.path.abspath(args.scratch)
    if os.path.commonpath([run, scratch]) == run:
        print(f"SCRATCH 不能放在运行目录里面：{scratch}", file=sys.stderr)
        return 1
    lineage = os.path.abspath(args.lineage_skill) if args.lineage_skill else LINEAGE_BESIDE
    if not os.path.isfile(os.path.join(lineage, "scripts", "query.py")):
        print(f"找不到 scope-lineage skill：{lineage} 下没有 scripts/query.py。两个 skill 要装在一起；"
              "分开放时用 --lineage-skill 写它的绝对路径", file=sys.stderr)
        return 1
    if args.domain_profile and not os.path.isfile(args.domain_profile):
        print(f"--domain-profile 指的文件不存在：{args.domain_profile}", file=sys.stderr)
        return 1
    target = os.path.join(run, "env.sh")
    if os.path.exists(target) and not args.force:
        print(f"{target} 已经存在，没有改它。要换路径就直接改它等号右边；确实要重写加 --force", file=sys.stderr)
        return 1

    def absolute(path: str) -> str:
        return os.path.abspath(path) if path else ""

    values = [
        ("TOOL", absolute(args.tool) if args.tool is not None else _tool(), "工具仓库根目录；pip 安装、没有仓库就是空的"),
        ("SKILL", SKILL, "本流程的 skill 目录 scope-lineage-ontology（有 SKILL.md、references/、scripts/）"),
        ("LINEAGE_SKILL", lineage, "血缘 skill 目录 scope-lineage（S1 的 query.py 在它的 scripts/）"),
        ("TASKS", absolute(args.tasks), "任务 JSON 目录（parse --input-dir）"),
        ("SCHEMA", absolute(args.schema), "表元数据（parse --schema）"),
        ("DDL", absolute(args.ddl), "目标表 DDL 元数据；没有就是空的"),
        ("PATCH", absolute(args.patch), "owner 审过的 metadata-patch.json；没有就是空的"),
        ("OVERRIDES", absolute(args.overrides), "owner 审过的 glossary.overrides.json；没有就是空的"),
        ("TABLE_DETAILS", absolute(args.table_details),
         "平台表详情导出目录；没有就是空的（S0 转成 $PROFILES，S3 的材料包带上第 7 节数据实测）"),
        ("CODE_DICTIONARY", absolute(args.code_dictionary), "owner 的码值字典 CSV；没有就是空的（S0 转成 $RUN/inputs/dictionary.json）"),
        ("RUN", run, "运行目录"),
        ("SCRATCH", scratch, "临时目录"),
        ("Q", absolute(args.questions), "回归题集；没有就是空的"),
        ("DOMAIN_PROFILE", absolute(args.domain_profile),
         "领域配置 domain-profile/1；没有就是空的。runlib.sh 把它导出成 SCOPE_LINEAGE_DOMAIN_PROFILE，中途换了要重建材料包"),
        ("REVIEW_PASSES", str(args.review_passes), "审读遍数：1；审读和写作只能用同一种模型时写 2（S6 补审）"),
    ]
    lines = ["# ===== scope-lineage 运行环境（init_run.py 生成）：要改只改等号右边，全部写绝对路径，一律用正斜杠 ====="]
    lines += [f"export {name}={shlex.quote(value)}   # {comment}" for name, value, comment in values]
    lines += [
        'export PAGES="$RUN/site"                 # 页面根目录（概念页、index.md）',
        'export SEMPAGES="$RUN/site/semantics"    # 表语义页目录',
        'export PROFILES="$RUN/inputs/profiles"   # 表详情转成的 table-profile/1（TABLE_DETAILS 为空时不用）',
        'export PSCHEMA="$RUN/inputs/schema"      # 表详情里的表结构，只补 $SCHEMA 没有的表（TABLE_DETAILS 为空时不用）',
        "# Windows 上 python3 指向应用商店占位程序（退出码 49、「Python was not found」）时，取消下一行注释：",
        '# python3() { python "$@"; }',
        '. "$SKILL/scripts/runlib.sh"             # sl、fill、note、load_tables',
    ]
    os.makedirs(run, exist_ok=True)
    os.makedirs(scratch, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    ledger = os.path.join(run, "ledger.md")
    if not os.path.exists(ledger):
        with open(ledger, "w", encoding="utf-8") as handle:
            handle.write(_ledger(run))
        print(f"建好了账本 {ledger}：S0 做完后填上「工具版本」和「范围」两行")
    print(f"写好了 {target}。每次 Bash 调用的第一条命令：. {shlex.quote(target)}")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
