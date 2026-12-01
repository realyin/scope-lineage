"""流水线 check 作业和合并人本机复查共用的一套检查（规范第 12 节）。

用法（在仓库根目录跑）：
  python3 tools/run_checks.py <对比的提交> [--branch <MR 的源分支名>] [--out <构建输出目录>]

依次：
  1. 格式统一（normalize_json --check）
  2. 目录合法（scope-lineage catalog validate）并能构建出 ontology.json
  3. 漏做检查（catalog_check.py，弱版：读入各域 changes/ 下的说明）
  4. 改过的表语义文档都有当前版本下的有效本地报告（reports.py check）
  5. 分支名是 onto/<域>/<轮次> 时：别的域和共用文件只加不改、本域「不见了」都在本轮 changes 文件里声明了
     （check_export.py <对比的提交> <域> --changes semantics/<域>/changes/<轮次>.md）
遇到第一个不通过的就停，退出 1。需要 scope-lineage 在 PATH 里。只用标准库。
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

SKILL = pathlib.Path("vendor/skills/scope-lineage-ontology")


def step(title: str, cmd: list[str], stdout_path: pathlib.Path | None = None) -> bool:
    print(f"== {title}", flush=True)
    if stdout_path is None:
        done = subprocess.run(cmd)
    else:
        with stdout_path.open("w", encoding="utf-8") as fh:
            done = subprocess.run(cmd, stdout=fh)
        print(stdout_path.read_text(encoding="utf-8").rstrip())
    if done.returncode != 0:
        print(f"不通过：{title}（{' '.join(cmd)} 退出 {done.returncode}）", flush=True)
        return False
    return True


def main() -> int:
    args = sys.argv[1:]
    branch, out = "", None
    for flag in ("--branch", "--out"):
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                sys.exit(__doc__)
            value = args[i + 1]
            args = args[:i] + args[i + 2:]
            if flag == "--branch":
                branch = value
            else:
                out = pathlib.Path(value)
    if len(args) != 1 or not args[0].strip():
        sys.exit(__doc__)
    base = args[0]
    sl = shutil.which("scope-lineage")
    if not sl:
        print("找不到 scope-lineage：先把工具放进 PATH")
        return 1
    py = sys.executable
    work = pathlib.Path(tempfile.mkdtemp(prefix="run-checks-"))
    onto = out or work / "onto"
    changes = work / "changes.md"
    changes.write_text("".join(p.read_text(encoding="utf-8")
                               for p in sorted(pathlib.Path("semantics").rglob("*.md"))
                               if p.parent.name == "changes") if pathlib.Path("semantics").exists() else "",
                       encoding="utf-8")
    steps = [
        ("格式统一", [py, "tools/normalize_json.py", "--check", "catalog"]),
        ("目录合法", [sl, "catalog", "validate", "catalog/"]),
        ("构建 ontology.json", [sl, "catalog", "build", "catalog/", "--out", str(onto)]),
        ("漏做检查（弱版）", [py, str(SKILL / "scripts" / "catalog_check.py"), str(onto / "ontology.json"), "--changes", str(changes)]),
        ("本地报告", [py, "tools/reports.py", "check", base]),
    ]
    m = re.fullmatch(r"onto/([^/]+)/([^/]+)", branch)
    if m:
        domain, round_ = m.group(1), m.group(2)
        changes_file = f"semantics/{domain}/changes/{round_}.md"
        steps.append((f"只加不改（域 {domain}）",
                      [py, "tools/check_export.py", base, domain, "--changes", changes_file]))
    elif branch:
        print(f"（分支 {branch} 不是 onto/<域>/<轮次>，不做只加不改检查）")
    for title, cmd in steps:
        if not step(title, cmd):
            return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
