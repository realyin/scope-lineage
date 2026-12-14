"""把一轮的运行目录导出到仓库（协作规范第 9 节第 5 步），最后跑 check_export.py。只用标准库，不要 rsync。

用法（在仓库根目录、轮次分支上跑）：
  python3 tools/export_round.py <运行目录> <本域名> <轮次> [--base <对比的提交>]

  --base  check_export.py 和哪个提交比；不给就用 <运行目录>/BASE 里记的起点。
          分支变基过之后（第 9 节 8.1、审后修改）给 --base origin/main。

依次做（和第 9 节第 5 步原来那串命令同一个顺序）：
  1. 统一 <运行目录>/merged 下 JSON 的格式（normalize_json.py）；
  2. 把 merged/ 镜像到 catalog/：merged/ 有的拷过去，catalog/ 里 merged/ 没有的文件和目录删掉；
  3. 建 semantics/<本域>/{docs,reviews,confirmations,changes}；
  4. 拷 <运行目录>/docs/*.json 到 semantics/<本域>/docs/；
  5. 拷 <运行目录>/reviews/ 下的文件（不含子目录）到 semantics/<本域>/reviews/；
  6. 拷 <运行目录>/confirmations/*.json 到 semantics/<本域>/confirmations/<轮次>-<原文件名>；
  7. 拷 <运行目录>/catalog_changes.md 成 semantics/<本域>/changes/<轮次>.md（整份覆盖）；
  8. git add -A；
  9. check_export.py <起点> <本域> --changes semantics/<本域>/changes/<轮次>.md，退出码就是它的。
merged/ 不在、起点是空的，什么都不做就退出。docs/、reviews/、confirmations/、catalog_changes.md 没有就跳过并打印一行。
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_export  # noqa: E402


def mirror(src: pathlib.Path, dst: pathlib.Path) -> None:
    """dst 变成 src 的样子：src 的文件拷过去（带时间戳），dst 里 src 没有的文件和目录删掉。"""
    dst.mkdir(parents=True, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(dst, topdown=False):
        here = pathlib.Path(dirpath)
        rel = here.relative_to(dst)
        for name in filenames:
            if not (src / rel / name).is_file():
                (here / name).unlink()
        for name in dirnames:
            target = here / name
            if target.is_symlink():
                if not (src / rel / name).is_symlink():
                    target.unlink()
            elif not (src / rel / name).is_dir():
                shutil.rmtree(target)
    for dirpath, dirnames, filenames in os.walk(src):
        here = pathlib.Path(dirpath)
        out = dst / here.relative_to(src)
        out.mkdir(exist_ok=True)
        for name in filenames:
            target = out / name
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            shutil.copy2(here / name, target)


def copy_files(paths, dst: pathlib.Path, rename=lambda name: name) -> int:
    n = 0
    for path in sorted(paths):
        if path.is_file():
            shutil.copy2(path, dst / rename(path.name))
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    base = None
    if "--base" in args:
        i = args.index("--base")
        if i + 1 >= len(args) or not args[i + 1].strip():
            sys.exit(__doc__)
        base = args[i + 1]
        args = args[:i] + args[i + 2:]
    if len(args) != 3 or not all(a.strip() for a in args):
        sys.exit(__doc__)
    run, domain, round_name = pathlib.Path(args[0]), args[1], args[2]
    merged = run / "merged"
    if not merged.is_dir():
        print(f"没有 {merged}：先照手册 S10e 合并出 merged/（审后修改时先把仓库的 catalog/ 拷回去当 merged/）")
        return 2
    if base is None:
        base_file = run / "BASE"
        base = base_file.read_text(encoding="utf-8").strip() if base_file.exists() else ""
        if not base:
            print(f"{base_file} 是空的或不存在：第 2 步建运行目录后要 echo \"$BASE\" > \"$RUN/BASE\"；"
                  f"变基过的给 --base origin/main")
            return 2

    print(f"== 统一格式：{merged}", flush=True)
    done = subprocess.run([sys.executable, str(HERE / "normalize_json.py"), str(merged)])
    if done.returncode != 0:
        print("不通过：normalize_json.py 出错")
        return done.returncode

    print(f"== 镜像 {merged}/ -> catalog/", flush=True)
    mirror(merged, pathlib.Path("catalog"))

    sem = pathlib.Path("semantics") / domain
    for sub in ("docs", "reviews", "confirmations", "changes"):
        (sem / sub).mkdir(parents=True, exist_ok=True)

    def from_run(sub: str, pattern: str, dst: pathlib.Path, rename=lambda name: name) -> None:
        folder = run / sub
        if not folder.is_dir():
            print(f"（没有 {folder}，跳过）")
            return
        n = copy_files(folder.glob(pattern), dst, rename)
        print(f"拷了 {n} 个文件：{folder} -> {dst}")

    from_run("docs", "*.json", sem / "docs")
    from_run("reviews", "*", sem / "reviews")
    from_run("confirmations", "*.json", sem / "confirmations", lambda name: f"{round_name}-{name}")
    changes = sem / "changes" / f"{round_name}.md"
    if (run / "catalog_changes.md").is_file():
        shutil.copy2(run / "catalog_changes.md", changes)
        print(f"拷了 {run / 'catalog_changes.md'} -> {changes}")
    else:
        print(f"（没有 {run / 'catalog_changes.md'}，跳过）")

    subprocess.run(["git", "add", "-A"], check=True)
    print(f"== check_export.py {base} {domain} --changes {changes.as_posix()}", flush=True)
    return check_export.main([base, domain, "--changes", changes.as_posix()])


if __name__ == "__main__":
    sys.exit(main())
