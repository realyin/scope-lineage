"""这个 MR 该谁批（GitLab 免费版没有 Code Owners，用它代替）。

用法（在仓库根目录跑）：
  python3 tools/reviewers.py <对比的提交> [--author <GitLab 用户名>]

读 <对比的提交> 上的 owners.json（那里没有就读工作区的），按「从 <对比的提交> 到 HEAD」的改动算出要谁批：
  - 每个 MR 都要总负责人或总备份人之一（共用文件、新建概念要他们把关）；
  - 改了某个域的文件，要那个域的负责人或备份人之一：
      catalog/concepts/<域>.json、catalog/mapping/<域>.json、catalog/mapping/<域>-<n>.json、
      semantics/<域>/…、questions/<域>.json、decisions/<域>.md
  - 共用文件（catalog/ 下不属于任何域的文件）里每个「新条目」「条目内追加」（以及「改了」「不见了」，
    那是 fix/ 分支才会有的）的条目，算出它的相关域，相关域也要负责人或备份人之一：
      起点已有的条目用它在起点上的内容，新条目用它现在的内容；把里面的字符串逐个看——
      是 owners.json 的 tables 里某张表（或「表.列」「表#规则号」）的，取那张表的域；
      是 concept:<id>、attr:<概念>.<属性> 的，取那个概念所在的 catalog/concepts/<域>.json 的域（起点或现在的都认）。
      扫不出域的条目只归总负责人组。
  - 作者本人的批准不算，从候选人里去掉。
每一组下面列出让它进名单的文件和条目。合并前的关口（approval_check.py）用同一个函数 review_groups() 算组。
某一组去掉作者后没人了，打印警告并退出 1（流水线里这一步设为 allow_failure，只是变黄提醒）。
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_export  # noqa: E402

KERNEL = "kernel"
ENTRY_KINDS = (check_export.NEW_ENTRY, check_export.APPENDED, check_export.CHANGED, check_export.MISSING)


def domain_of(path: str, domains=None) -> str | None:
    parts = pathlib.PurePosixPath(path).parts
    if len(parts) == 3 and parts[0] == "catalog" and parts[1] in ("concepts", "mapping") and parts[2].endswith(".json"):
        return parts[2][:-5].split("-")[0]
    if len(parts) >= 3 and parts[0] == "semantics":
        return parts[1]
    if len(parts) == 2 and parts[0] == "questions" and parts[1].endswith(".json"):
        return parts[1][:-5]
    if len(parts) == 2 and parts[0] == "decisions" and parts[1].endswith(".md") and parts[1] != "shared.md":
        return parts[1][:-3]
    return None


def is_shared_catalog_file(path: str) -> bool:
    return path.startswith("catalog/") and path.endswith(".json") and domain_of(path) is None


# ---------- 相关域（纯函数，见 tests/test_reviewers.py） ----------

def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _table_domain(s: str, tables: dict[str, str]) -> str | None:
    """s 是某张表、「表.列」或「表#规则号」时返回那张表的域。"""
    head = s.split("#", 1)[0]
    while head:
        if head in tables:
            return tables[head]
        if "." not in head:
            return None
        head = head.rsplit(".", 1)[0]
    return None


def _concept_domain(s: str, concepts: dict[str, str]) -> str | None:
    if s.startswith("concept:"):
        return concepts.get(s)
    if s.startswith("attr:"):
        body = s[len("attr:"):]
        # attr:<概念>.<属性>；概念名里理论上可以有「.」，取能配上的最长的那个
        cut = body.rfind(".")
        while cut > 0:
            hit = concepts.get("concept:" + body[:cut])
            if hit:
                return hit
            cut = body.rfind(".", 0, cut)
    return None


def related_domains(content, tables: dict[str, str], concepts: dict[str, str]) -> set[str]:
    """一个条目的相关域。tables：owners.json 的 tables（表 → 域）；concepts：概念 id → 域（见 concept_domains）。"""
    out: set[str] = set()
    for s in _strings(content):
        d = _table_domain(s, tables) or _concept_domain(s, concepts)
        if d:
            out.add(d)
    return out


# ---------- 从仓库取数据 ----------

def git(*args: str, root=".", check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=root, capture_output=True,
                          text=True, encoding="utf-8", check=check)


def concept_domains(refs, root=".") -> dict[str, str]:
    """这些提交上 catalog/concepts/<域>.json 里的概念 id → 域（后面的提交覆盖前面的）。"""
    out: dict[str, str] = {}
    for ref in refs:
        names = git("ls-tree", "-r", "--name-only", ref, "--", "catalog/concepts/", root=root).stdout.splitlines()
        for path in names:
            domain = domain_of(path)
            if not path.endswith(".json") or domain is None:
                continue
            try:
                doc = json.loads(git("show", f"{ref}:{path}", root=root).stdout)
            except json.JSONDecodeError:
                continue
            for item in doc.get("concepts", []) if isinstance(doc, dict) else []:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    out[item["id"]] = domain
    return out


def merge_base(base: str, head: str, root=".") -> str:
    done = git("merge-base", base, head, root=root, check=False)
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else base


def changed_files(base: str, head: str, root=".") -> list[str]:
    return [l for l in git("diff", "--name-only", "--no-renames", f"{base}...{head}", root=root).stdout.splitlines() if l]


def group_people(group: str, owners: dict) -> list[str]:
    if group == KERNEL:
        return list(owners.get("kernel", []))
    entry = owners.get("domains", {}).get(group, {})
    return list(entry.get("owners", [])) + list(entry.get("backup", []))


def review_groups(base: str, head: str = "HEAD", owners: dict | None = None, root=".") -> dict[str, dict[str, list[str]]]:
    """要批的组：{组: {"files": [让它进名单的文件], "entries": [让它进名单的共用文件条目]}}。
    组是 "kernel"（总负责人组，每个 MR 都有）或域名。base 到 head 按合并基点比较（同 git diff base...head）。
    owners 不给就读 base 上的 owners.json。reviewers.py 和 approval_check.py 都用它。"""
    if owners is None:
        owners = json.loads(git("show", f"{base}:owners.json", root=root).stdout)
    domains = owners.get("domains", {})
    tables = owners.get("tables", {})
    start = merge_base(base, head, root)
    groups: dict[str, dict[str, list[str]]] = {KERNEL: {"files": [], "entries": []}}

    def add(group: str, key: str, text: str):
        bucket = groups.setdefault(group, {"files": [], "entries": []})[key]
        if text not in bucket:
            bucket.append(text)

    for path in changed_files(start, head, root):
        domain = domain_of(path, domains)
        if domain is None:
            add(KERNEL, "files", path)
        elif domain not in domains:
            add(KERNEL, "files", f"{path}（owners.json 里没有域 {domain}，交总负责人）")
        else:
            add(domain, "files", path)

    concepts = concept_domains([start, head], root)
    seen: set[tuple[str, str]] = set()
    for f in check_export.compare_catalog(start, head=head, root=root):
        if f.kind not in ENTRY_KINDS or not is_shared_catalog_file(f.path) or (f.path, f.entry) in seen:
            continue
        seen.add((f.path, f.entry))
        content = f.after if f.kind == check_export.NEW_ENTRY else f.before
        label = f"{f.kind}：{f.path} {f.entry}".rstrip()
        found = related_domains(content, tables, concepts)
        if not found:
            add(KERNEL, "entries", f"{label}（扫不出域）")
        for domain in sorted(found):
            if domain in domains:
                add(domain, "entries", label)
            else:
                add(KERNEL, "entries", f"{label}（owners.json 里没有域 {domain}，交总负责人）")
    return groups


# ---------- 命令行 ----------

def load_owners(commit: str) -> tuple[dict, str]:
    done = git("show", f"{commit}:owners.json", check=False)
    if done.returncode == 0:
        sha = git("rev-parse", "--short=8", commit, check=False).stdout.strip() or commit
        label = sha if sha.startswith(commit) or commit.startswith(sha) else f"{commit}（{sha}）"
        return json.loads(done.stdout), f"{label} 上的 owners.json"
    return json.loads(pathlib.Path("owners.json").read_text(encoding="utf-8")), "工作区的 owners.json（起点上没有）"


def main() -> int:
    args = sys.argv[1:]
    author = None
    if "--author" in args:
        i = args.index("--author")
        author = args[i + 1] if i + 1 < len(args) else None
        args = args[:i] + args[i + 2:]
    if len(args) != 1:
        sys.exit(__doc__)
    commit = args[0]
    if git("rev-parse", "--verify", "-q", f"{commit}^{{commit}}", check=False).returncode:
        print(f"取不到 {commit}，算不出改了哪些文件")
        return 1
    if not changed_files(merge_base(commit, "HEAD"), "HEAD"):
        print("没有改动")
        return 0
    owners, owners_from = load_owners(commit)
    groups = review_groups(commit, "HEAD", owners)

    warn = 0
    print(f"该谁批（每一组都要有一人批准；作者本人不算；名单取自 {owners_from}）：")
    print()
    for group, why in groups.items():
        candidates = [p for p in group_people(group, owners) if p != author]
        label = "总负责人 / 总备份人" if group == KERNEL else f"域 {group}"
        print(f"- {label}：{' 或 '.join(candidates) if candidates else '（没有人能批）'}")
        if group == KERNEL:
            print("    （每个 MR 都要）")
        files = why["files"]
        for path in files[:10]:
            print(f"    {path}")
        if len(files) > 10:
            print(f"    ……另有 {len(files) - 10} 个文件")
        if why["entries"]:
            print(f"    共用文件里和{'它' if group == KERNEL else '这个域'}相关的条目（{len(why['entries'])} 条）：")
            for e in why["entries"]:
                print(f"      {e}")
        if not candidates:
            print(f"    警告：去掉作者 {author} 后这一组没人能批，请总负责人在 owners.json 补备份人")
            warn += 1
    if author:
        print()
        print(f"作者：{author}（不能批自己的 MR，也不能合并自己的 MR）")
    return 1 if warn else 0


if __name__ == "__main__":
    sys.exit(main())
