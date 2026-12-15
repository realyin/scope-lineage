"""本地检查报告的指纹：生成（make）、核对（check）、过期清单（stale）。

生成（导出之后，在仓库根目录跑）：
  python3 tools/reports.py make <本域名> <轮次> <运行目录> <起点提交号>
  只给本轮做过的表（运行目录 docs/ 里那些）的仓库副本算指纹，写进
  semantics/<本域>/reports/<轮次>/manifest.txt，同时记下起点提交号和 VERSIONS.json 的指纹。
  首次导入已有本体时，总负责人用 make-import <本域名>：给该域全部文档算指纹，标「导入，未重新校验」。
  该域 semantics/<本域名>/docs/ 下一个文档都没有时报错退出（多半是域名写错了）。

核对（CI 里拦合并的那一步）：
  python3 tools/reports.py check <对比的提交>
  管两件事：「从 <对比的提交> 到现在改过的表语义文档」和「本 MR 新增或改过的报告」。
  一份报告有效，要：
  - 记的 VERSIONS.json 指纹与当前一致；
  - 报告目录有 validation.json 且没有失败的表；有 catalog_check.txt 时末行是 0 finding(s)；
  - validation.json 里校验过的表盖住 manifest 列的全部文档。
  check 的规则：
  1. 每个改过的文档，当前内容都要在某个有效报告的指纹里；
  2. 本 MR 新增或改过的报告必须有效，而且它列的每个文档都在仓库里、当前内容的指纹和它记的一致；
     不合格就报出来（以前只是不算数，要到 stale 才看得出没生效）；
  3. 改动里不能出现 reports/import/（导入只在建仓库时做一次）。对比的提交上还没有任何表语义文档时（建仓库：
     先推了模板、或 GitLab 建项目时带了初始提交，再提交导入）放行。
  既没改文档也没交报告的 MR（例如只改 VERSIONS.json 的升级 MR）这一步直接通过。

过期清单（CI 里只打印、不拦合并；发布前由总负责人确认为空）：
  python3 tools/reports.py stale
  按域列出「当前内容没有当前版本报告」的文档：升级工具或语料后，各域逐步重验，清单逐步变短。
"""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(".")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(domain: str, round_name: str, docs: list, header: list) -> None:
    out = ROOT / "semantics" / domain / "reports" / round_name
    out.mkdir(parents=True, exist_ok=True)
    lines = header + [f"versions {sha(ROOT / 'VERSIONS.json')}"]
    for doc in sorted(docs):
        if not doc.exists():
            sys.exit(f"仓库里没有 {doc}：先做导出再生成指纹")
        lines.append(f"{sha(doc)}  {doc.as_posix()}")
    (out / "manifest.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"写好 {out / 'manifest.txt'}（{len(docs)} 个文档）")


def make(domain: str, round_name: str, run: str, base: str) -> None:
    if not all(x.strip() for x in (domain, round_name, run, base)):
        sys.exit("参数不能为空（起点提交号是空的？先 BASE=$(cat \"$RUN/BASE\")）")
    names = sorted(p.name for p in (pathlib.Path(run) / "docs").glob("*.json"))
    if not names:
        sys.exit(f"{run}/docs 下没有文档")
    docs = [ROOT / "semantics" / domain / "docs" / name for name in names]
    write(domain, round_name, docs, [f"base {base}"])


def make_import(domain: str) -> None:
    folder = ROOT / "semantics" / domain / "docs"
    docs = sorted(folder.glob("*.json"))
    if not docs:
        sys.exit(f"{folder.as_posix()} 下没有文档：先把这个域已有的表语义文档放进去（域名写错了？）")
    write(domain, "import", docs, ["imported 导入，未重新校验"])


def read_manifest(manifest: pathlib.Path) -> dict:
    """manifest.txt 拆成：versions（记的 VERSIONS.json 指纹）、imported、entries（[(指纹, 文档路径)]）。"""
    lines = manifest.read_text(encoding="utf-8").splitlines()
    versions = next((line.split(None, 1)[1].strip() for line in lines
                     if line.startswith("versions ") and len(line.split()) == 2), "")
    entries = []
    for line in lines:
        parts = line.split()
        if len(parts) == 2 and len(parts[0]) == 64 and "/" in parts[1]:
            entries.append((parts[0], parts[1]))
    return {"versions": versions, "imported": any(line.startswith("imported ") for line in lines),
            "entries": entries}


def validated_files(data: dict):
    """validation.json 里校验过的文档文件名；读不出时返回 None（不核对是不是同一批）。"""
    tables = data.get("tables")
    if not isinstance(tables, list):
        return None
    names = set()
    for table in tables:
        if not isinstance(table, dict):
            return None
        name = table.get("file") or (f"{table['table']}.json" if table.get("table") else None)
        if not name:
            return None
        names.add(pathlib.PurePosixPath(str(name)).name)
    return names


def report_faults(folder: pathlib.Path, info: dict) -> list:
    """报告目录本身的问题：校验有失败、漏做检查有发现、校验的表没盖住 manifest 的文档。"""
    validation = folder / "validation.json"
    if not validation.exists():
        return [] if info["imported"] else [f"{folder}：缺 validation.json"]
    try:
        data = json.loads(validation.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as err:
        return [f"{validation}：读不出（{err}）"]
    summary = data.get("summary", {})
    if summary.get("tables_with_failures") or summary.get("tables_with_schema_errors"):
        return [f"{validation}：表语义校验有失败"]
    check_file = folder / "catalog_check.txt"
    if check_file.exists():
        tail = [line for line in check_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not tail or tail[-1].strip() != "0 finding(s)":
            return [f"{check_file}：末行不是 0 finding(s)"]
    names = validated_files(data)
    if names is not None:
        missing = sorted(path for _, path in info["entries"] if pathlib.PurePosixPath(path).name not in names)
        if missing:
            return [f"{validation}：没有校验 manifest 里的 {path}" for path in missing]
    return []


def valid_reports(problems: list) -> set:
    """当前版本下有效报告里的全部指纹；当前版本的报告本身不合格的记进 problems。"""
    versions = sha(ROOT / "VERSIONS.json")
    known: set = set()
    for manifest in sorted(ROOT.glob("semantics/*/reports/*/manifest.txt")):
        info = read_manifest(manifest)
        if info["versions"] != versions:
            continue
        faults = report_faults(manifest.parent, info)
        if faults:
            problems.extend(faults)
            continue
        known |= {digest for digest, _ in info["entries"]}
    return known


def changed_since(commit: str):
    """改过的文件；对比的提交不存在（例如仓库的第一个提交）时返回 None。"""
    done = subprocess.run(["git", "-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", f"{commit}...HEAD"],
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        return None
    return [line for line in done.stdout.splitlines() if line]


def has_docs(commit: str) -> bool:
    """那个提交上有没有表语义文档（semantics/<域>/docs/*.json）。"""
    done = subprocess.run(["git", "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", commit, "--", "semantics"],
                          capture_output=True, text=True, encoding="utf-8")
    return any(len(parts) == 4 and parts[2] == "docs" and parts[3].endswith(".json")
               for parts in (pathlib.PurePosixPath(line).parts for line in done.stdout.splitlines()))


def touched_reports(changed: list) -> list:
    """本 MR 新增或改过（且还在）的报告目录，不含 import。"""
    folders = set()
    for path in changed:
        parts = pathlib.PurePosixPath(path).parts
        if len(parts) >= 5 and parts[0] == "semantics" and parts[2] == "reports" and parts[3] != "import":
            folder = ROOT / pathlib.PurePosixPath(*parts[:4])
            if (folder / "manifest.txt").exists():
                folders.add(folder)
    return sorted(folders)


def check_report(folder: pathlib.Path, versions: str) -> tuple:
    """本 MR 交的一份报告：返回（问题列表，它让哪些文档有了当前版本的报告）。"""
    manifest = folder / "manifest.txt"
    info = read_manifest(manifest)
    problems = []
    if info["versions"] != versions:
        problems.append(f"{manifest}：版本不对，记的 VERSIONS.json 指纹是 {info['versions'] or '（没有）'}，"
                        f"当前是 {versions}（报告要在当前版本下重做）")
    if not info["entries"]:
        problems.append(f"{manifest}：没有列任何文档")
    for digest, path in info["entries"]:
        doc = ROOT / path
        if not doc.exists():
            problems.append(f"{manifest}：列的 {path} 仓库里没有")
        elif sha(doc) != digest:
            problems.append(f"{manifest}：{path} 的当前内容和报告记的指纹不一致")
    problems += report_faults(folder, info)
    return problems, [path for _, path in info["entries"]]


def domain_of(path: str) -> str:
    parts = pathlib.PurePosixPath(path).parts
    return parts[1] if len(parts) > 1 else path


def check(commit: str) -> int:
    problems: list = []
    changed = changed_since(commit)
    first = changed is None
    if first:
        print(f"取不到 {commit}（仓库的第一个提交？）：改为检查全部文档，不拦导入报告")
        changed = [p.as_posix() for p in ROOT.glob("semantics/*/docs/*.json")]
    setup = not first and not has_docs(commit)
    if setup:
        print(f"{commit} 上还没有表语义文档（建仓库），导入报告放行")
    for path in [] if first or setup else changed:
        parts = pathlib.PurePosixPath(path).parts
        if len(parts) >= 4 and parts[0] == "semantics" and parts[2] == "reports" and parts[3] == "import":
            problems.append(f"{path}：导入报告只能在建仓库时生成")
    docs = [ROOT / p for p in changed
            if p.startswith("semantics/") and "/docs/" in p and p.endswith(".json") and (ROOT / p).exists()]
    known = valid_reports(problems)
    for doc in sorted(docs):
        if sha(doc) not in known:
            problems.append(f"{doc}：改过的文档没有当前版本下的有效本地报告")
    versions = sha(ROOT / "VERSIONS.json")
    covered: dict = {}
    for folder in [] if first else touched_reports(changed):
        faults, paths = check_report(folder, versions)
        problems += faults
        if not faults:
            for path in paths:
                covered.setdefault(domain_of(path), set()).add(path)
    problems = list(dict.fromkeys(problems))  # 本 MR 交的报告可能在 valid_reports 里也报过一次
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} 个问题")
        return 1
    if covered:
        total = sum(len(v) for v in covered.values())
        print(f"本 MR 的报告让 {total} 个文档有了当前版本的报告：")
        for domain in sorted(covered):
            print(f"  {domain}：{len(covered[domain])} 个")
            for path in sorted(covered[domain]):
                print(f"    {path}")
    print(f"通过：{len(docs)} 个改过的文档都有有效的本地报告")
    return 0


def stale() -> int:
    problems: list = []
    known = valid_reports(problems)
    groups: dict = {}
    for doc in sorted(ROOT.glob("semantics/*/docs/*.json")):
        groups.setdefault(doc.parts[-3], []).append(doc)
    for problem in problems:
        print(problem)
    old_total = 0
    for domain in sorted(groups):
        old = [doc for doc in groups[domain] if sha(doc) not in known]
        old_total += len(old)
        print(f"{domain}：待重验 {len(old)} / 共 {len(groups[domain])}")
        for doc in old:
            print(f"  {doc.as_posix()}")
    total = sum(len(v) for v in groups.values())
    print(f"合计：待重验 {old_total} / 共 {total}" if old_total else "全部文档都有当前版本的报告，可以发布")
    return 1 if old_total or problems else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["make"] and len(args) == 5:
        make(*args[1:])
    elif args[:1] == ["make-import"] and len(args) == 2:
        make_import(args[1])
    elif args[:1] == ["check"] and len(args) == 2:
        sys.exit(check(args[1]))
    elif args == ["stale"]:
        sys.exit(stale())
    else:
        sys.exit(__doc__)
