"""导出后的检查：catalog/ 下的每个文件和起点提交逐条比较。

用法（在仓库根目录、git add 之后跑）：
  python3 tools/check_export.py <起点提交号> <本域名> [--changes <本轮 changes 文件>] [--head <提交号>]

  --changes  本轮的 semantics/<本域>/changes/<轮次>.md；本域「不见了」（removed:）和改了已确认条目（reconfirm:）的声明
             从这里读（run_checks.py 按分支名自动传）。
  --head     和某个提交比，而不是和工作区比（重放、审 MR 时用）；--changes 也从这个提交里读，路径写仓库里的相对路径。

条目 = 每个文件顶层列表里的一个元素（概念、约束、标识符、表的对应关系……），按 id / table / term / column / role_name / value 配对，
列表里更深的子项也按这套键配对；没有这些键的元素要求原样还在。逐条列出四类：
  新条目       起点没有的条目（整份新建的文件，里面每一条都算新条目）
  条目内追加   起点已有的条目里，某个列表多了元素（给约束的 rules 加编号、给标识符加一种拼写、给概念加属性），
               或者第一次出现一个值是列表的字段
  改了         起点有的某个值变了；或者起点已有的条目（或其中按键配对上的子项）上新出现一个值不是列表的字段
               （原本没有 notes / predicate / unit，这次写上了——这等于替别人把话说完了）
  不见了       起点有的条目、字段、列表元素或整个文件没了

别的域的文件和共用文件：有「改了」「不见了」就退出 1——要么起点取错了，要么动了别人的东西，按协作规范第 9 节第 6 步处理。
本域的文件（catalog/concepts/<本域>.json、catalog/mapping/<本域>.json、catalog/mapping/<本域>-<n>.json）：
  「改了」只列出、给合计，不拦；起点有的条目、表的对应关系或整个文件「不见了」，要在 --changes 文件里有一行
  `<id 或文件路径> removed: <理由>`，没有就算问题、退出 1。条目里面去掉的子项（属性、绑定、列表元素）算改了，不用声明。
  例外是已确认的条目：起点上带 `status: confirmed` 或 `source: owner` 的条目（或条目里按键配对上的子项，例如概念的一个属性），
  它里面「改了」或去掉了子项，要在 --changes 文件里有一行 `<那个已确认条目或子项的 id> reconfirm: <出处>`
  （出处是 confirmations/ 里的一份确认或 decisions/ 里的一行），没有就退出 1。往已确认的条目里追加（加属性、加拼写）不用声明；
  把还没确认的条目标成已确认也不用。
域名里不要带「-」。

别的脚本可以 import：compare_catalog() 返回逐条结果（Finding 列表），evaluate() 按上面的规则判通过与否。
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re
import subprocess
import sys
from typing import Any

MATCH_KEYS = ("id", "table", "term", "column", "role_name", "value")

NEW_ENTRY = "新条目"
APPENDED = "条目内追加"
CHANGED = "改了"
MISSING = "不见了"



@dataclasses.dataclass
class Finding:
    path: str            # 文件，例如 catalog/constraints.json
    entry: str           # 条目 id（id 或 table 的值）；整个文件新建 / 不见了时为 ""
    kind: str            # 新条目 / 条目内追加 / 改了 / 不见了
    where: str = ""      # 条目内的位置，例如 rules、attributes[id=attr:x.y].unit；条目本身为 ""
    detail: str = ""     # 人看的说明
    own: bool = False    # 是不是本域的文件
    level: str = "inside"  # file（整个文件）/ entry（整条）/ inside（条目里面）
    before: Any = None   # 这条在起点上的内容（新条目为 None）
    after: Any = None    # 这条现在的内容（不见了为 None）
    confirmed: list = dataclasses.field(default_factory=list)  # 包含这一处、起点上已确认的条目或子项的 id（外层在前）

    def line(self) -> str:
        head = f"{self.kind}：{self.path}"
        if self.entry:
            head += f" {self.entry}"
        if self.where:
            head += "：" + " ".join(x for x in (self.where, self.detail) if x)
        elif self.detail.startswith("（"):
            head += self.detail
        elif self.detail:
            head += "：" + self.detail
        return head


def element_key(item):
    if isinstance(item, dict):
        for name in MATCH_KEYS:
            if name in item:
                return (name, json.dumps(item[name], ensure_ascii=False, sort_keys=True))
    return None


def _label(key) -> str:
    """配对键的显示：字符串值不带引号。"""
    value = json.loads(key[1])
    return value if isinstance(value, str) else key[1]


def _short(value, n: int = 80) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= n else text[: n - 1] + "…"


def _pair(old_list: list, new_list: list):
    """按配对键把两边的元素配起来；同一个键出现多次时按出现顺序配。
    返回 (配上的 [(键, 旧, 新)], 只在旧里的 [(键, 旧)], 只在新里的 [(键, 新)])，键为 None 的元素按原样比较。"""
    def keyed(items):
        seen: dict = {}
        out = []
        for item in items:
            key = element_key(item)
            if key is None:
                out.append((None, item))
                continue
            seen[key] = seen.get(key, 0) + 1
            out.append(((key, seen[key]), item))
        return out

    old_k, new_k = keyed(old_list), keyed(new_list)
    new_map = {k: v for k, v in new_k if k is not None}
    old_map = {k: v for k, v in old_k if k is not None}
    pairs, gone, added = [], [], []
    for k, item in old_k:
        if k is None:
            if item not in new_list:
                gone.append((None, item))
        elif k in new_map:
            pairs.append((k, item, new_map[k]))
        else:
            gone.append((k, item))
    for k, item in new_k:
        if k is None:
            if item not in old_list:
                added.append((None, item))
        elif k not in old_map:
            added.append((k, item))
    return pairs, gone, added


def _sub(where: str, name: str) -> str:
    return f"{where}.{name}" if where else name


def _item_where(where: str, k) -> str:
    key, n = k
    suffix = f"#{n}" if n > 1 else ""
    return f"{where}[{key[0]}={_label(key)}{suffix}]"


def is_confirmed(item) -> bool:
    """条目或子项本身标着已确认：status: confirmed 或 source: owner。"""
    return isinstance(item, dict) and (item.get("status") == "confirmed" or item.get("source") == "owner")


def _with_confirmed(chain: tuple, item) -> tuple:
    if not is_confirmed(item):
        return chain
    key = element_key(item)
    return chain + (_label(key) if key is not None else _short(item, 60),)


def compare_inside(old, new, where: str, emit, chain: tuple = ()) -> None:
    """比较一条已有条目的内部；emit(kind, where, detail, confirmed)。
    confirmed 是包含这一处、起点上已确认的条目或子项的 id（外层在前），chain 是外层已经算好的部分。"""
    if isinstance(old, dict) and isinstance(new, dict):
        chain = _with_confirmed(chain, old)
        for name, value in old.items():
            if name not in new:
                emit(MISSING, _sub(where, name), "", chain)
            else:
                compare_inside(value, new[name], _sub(where, name), emit, chain)
        for name, value in new.items():
            if name in old:
                continue
            if isinstance(value, list):
                for item in value:
                    emit(APPENDED, _sub(where, name), f"加了 {_describe(item)}", chain)
            else:
                emit(CHANGED, _sub(where, name), f"新写了 {_short(value)}（起点没有这个字段）", chain)
    elif isinstance(old, list) and isinstance(new, list):
        pairs, gone, added = _pair(old, new)
        for k, before, after in pairs:
            compare_inside(before, after, _item_where(where, k), emit, chain)
        for k, before in gone:
            if k is None:
                emit(MISSING, where, _short(before, 100), _with_confirmed(chain, before))
            else:
                emit(MISSING, _item_where(where, k), "", _with_confirmed(chain, before))
        for k, after in added:
            emit(APPENDED, where, f"加了 {_describe(after)}", chain)
    elif old != new:
        emit(CHANGED, where, f"{_short(old, 60)} -> {_short(new, 60)}", chain)


def _describe(item) -> str:
    key = element_key(item)
    if key is not None:
        return f"{key[0]}={_label(key)}"
    return _short(item, 80)


def _entries(doc) -> list:
    """把一个文件拆成条目：[(条目 id, 配对用的键, 内容)]。顶层列表的元素各是一条；顶层的非列表值以字段名为一条。"""
    out = []
    if not isinstance(doc, dict):
        return [("", ("<file>",), doc)]
    for name, value in doc.items():
        if isinstance(value, list):
            seen: dict = {}
            for item in value:
                key = element_key(item)
                if key is None:
                    out.append((_short(item, 60), (name, None, json.dumps(item, ensure_ascii=False, sort_keys=True)), item))
                    continue
                seen[key] = seen.get(key, 0) + 1
                label = _label(key) + (f"#{seen[key]}" if seen[key] > 1 else "")
                out.append((label, (name, key, seen[key]), item))
        else:
            out.append((name, (name, "<field>"), value))
    return out


def compare_file(path: str, before, after, own: bool = False) -> list[Finding]:
    """比较一个文件的两版（before 为 None：起点没有这个文件；after 为 None：现在没有了）。"""
    out: list[Finding] = []
    if after is None:
        return [Finding(path, "", MISSING, "", "（整个文件）", own, "file", before, None)]
    if before is None:
        for entry, _, content in _entries(after):
            out.append(Finding(path, entry, NEW_ENTRY, "", "（整份新建的文件）", own, "entry", None, content))
        return out
    if before == after:
        return out
    old = {k: (entry, content) for entry, k, content in _entries(before)}
    new = {k: (entry, content) for entry, k, content in _entries(after)}
    for k, (entry, content) in old.items():
        if k not in new:
            out.append(Finding(path, entry, MISSING, "", "", own, "entry", content, None))
            continue
        current = new[k][1]
        if k[-1] == "<field>":
            # 顶层的非列表值（例如 catalog.json 的 name）：整个值就是这一条
            if not (isinstance(content, dict) and isinstance(current, dict)):
                if content != current:
                    out.append(Finding(path, entry, CHANGED, "", f"{_short(content, 60)} -> {_short(current, 60)}",
                                       own, "inside", content, current))
                continue

        def emit(kind, where, detail, confirmed=(), entry=entry, content=content, current=current):
            out.append(Finding(path, entry, kind, where, detail, own, "inside", content, current, list(confirmed)))

        compare_inside(content, current, "", emit)
    for k, (entry, content) in new.items():
        if k in old:
            continue
        if k[-1] == "<field>":
            # 已有文件顶层新出现的非列表字段，同样算替别人把话说完了
            out.append(Finding(path, entry, CHANGED, "", f"新写了 {_short(content)}（起点没有这个字段）", own, "inside", None, content))
        else:
            out.append(Finding(path, entry, NEW_ENTRY, "", "", own, "entry", None, content))
    return out


def own(path: str, domain: str | None) -> bool:
    if not domain:
        return False
    parts = pathlib.PurePosixPath(path).parts
    return (len(parts) == 3 and parts[0] == "catalog" and parts[1] in ("concepts", "mapping")
            and parts[2].endswith(".json") and parts[2][:-5].split("-")[0] == domain)


def git(*args: str, cwd=None) -> str:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True, text=True,
                          encoding="utf-8", check=True, cwd=cwd).stdout


def _tree_files(ref: str, cwd) -> list[str]:
    return [p for p in git("ls-tree", "-r", "--name-only", ref, "--", "catalog/", cwd=cwd).splitlines()
            if p.endswith(".json")]


def compare_catalog(base: str, domain: str | None = None, head: str | None = None, root=".") -> list[Finding]:
    """catalog/ 下所有 .json 文件，起点 base 和现在（head 为 None 时是工作区，否则是那个提交）逐条比较。
    domain 给了就把本域的文件标 own=True；本域文件也比（判法见 evaluate）。按文件路径排序返回。"""
    root = pathlib.Path(root)
    in_base = _tree_files(base, root)
    if head is None:
        now = sorted(p.relative_to(root).as_posix() for p in (root / "catalog").rglob("*.json")) \
            if (root / "catalog").exists() else []

        def read_now(path):
            return json.loads((root / path).read_text(encoding="utf-8"))
    else:
        now = _tree_files(head, root)

        def read_now(path):
            return json.loads(git("show", f"{head}:{path}", cwd=root))
    now_set = set(now)
    findings: list[Finding] = []
    for path in sorted(set(in_base) | now_set):
        before = json.loads(git("show", f"{base}:{path}", cwd=root)) if path in in_base else None
        after = read_now(path) if path in now_set else None
        findings.extend(compare_file(path, before, after, own(path, domain)))
    return findings


DECLARE = re.compile(r"^\s*(?:[-*+]\s+)?`?([^`\s]+)`?\s+(removed|reconfirm)\s*[:：]\s*(\S.*)$")


def read_declarations(text: str, verb: str = "removed") -> dict[str, str]:
    """changes 文件里的 `<id 或文件路径> removed: <理由>` 行 → {id 或路径: 理由}。没写理由的不算。
    verb="reconfirm" 时读 `<id> reconfirm: <出处>` 行 → {id: 出处}。"""
    out = {}
    for line in text.splitlines():
        m = DECLARE.match(line)
        if m and m.group(2) == verb:
            out[m.group(1)] = m.group(3).strip()
    return out


def needs_declaration(f: Finding) -> bool:
    return f.own and f.kind == MISSING and f.level in ("file", "entry")


def is_declared(f: Finding, declared: dict[str, str]) -> bool:
    return (f.entry in declared) if f.level == "entry" else (f.path in declared)


def needs_reconfirm(f: Finding) -> bool:
    """本域文件里，起点上已确认的条目（或子项）里面改了或去掉了东西。"""
    return f.own and f.level == "inside" and f.kind in (CHANGED, MISSING) and bool(f.confirmed)


def reconfirmed_by(f: Finding, reconfirmed: dict[str, str]) -> str | None:
    """包含这一处的已确认条目里，有 reconfirm 声明的那个 id（从里往外找）；都没有返回 None。"""
    return next((cid for cid in reversed(f.confirmed) if cid in reconfirmed), None)


def evaluate(findings: list[Finding], declared: dict[str, str] | None = None,
             reconfirmed: dict[str, str] | None = None) -> list[Finding]:
    """返回拦住的那些：别的域 / 共用文件的「改了」「不见了」，本域没声明的整条或整个文件「不见了」，
    本域已确认的条目里没有 reconfirm 声明的「改了」。空列表 = 通过。"""
    declared = declared or {}
    reconfirmed = reconfirmed or {}
    bad = []
    for f in findings:
        if f.own:
            if needs_declaration(f) and not is_declared(f, declared):
                bad.append(f)
            elif needs_reconfirm(f) and reconfirmed_by(f, reconfirmed) is None:
                bad.append(f)
        elif f.kind in (CHANGED, MISSING):
            bad.append(f)
    return bad


def report(findings: list[Finding], declared: dict[str, str], domain: str, out=None,
           reconfirmed: dict[str, str] | None = None) -> int:
    """命令行输出；返回退出码。"""
    out = out or sys.stdout
    reconfirmed = reconfirmed or {}
    blocked = evaluate(findings, declared, reconfirmed)
    blocked_ids = {id(f) for f in blocked}
    others = [f for f in findings if not f.own]
    mine = [f for f in findings if f.own]

    print("== 别的域的文件和共用文件", file=out)
    if not others:
        print("（没有变化）", file=out)
    for f in others:
        print(f.line(), file=out)

    print(f"== 本域（{domain}）的文件", file=out)
    if not mine:
        print("（没有变化）", file=out)
    n_changed = n_removed_inside = 0
    n_declared = n_undeclared = 0
    n_reconfirmed = n_unconfirmed = 0
    for f in mine:
        if needs_declaration(f):
            if id(f) in blocked_ids:
                n_undeclared += 1
                print(f"{f.line()}（没有声明：在 changes 文件里加一行「{f.entry or f.path} removed: <理由>」）", file=out)
            else:
                n_declared += 1
                reason = declared.get(f.entry if f.level == "entry" else f.path, "")
                print(f"{f.line()}（已声明：{reason}）", file=out)
        else:
            if f.kind == MISSING:
                n_removed_inside += 1
            if f.kind in (CHANGED, MISSING):
                n_changed += 1
            note = ""
            if needs_reconfirm(f):
                cid = reconfirmed_by(f, reconfirmed)
                if cid is None:
                    n_unconfirmed += 1
                    note = (f"（已确认的条目：在 changes 文件里加一行「{f.confirmed[-1]} reconfirm: <出处>」，"
                            f"出处是确认文件或 decisions/ 里的一行）")
                else:
                    n_reconfirmed += 1
                    note = f"（已重新确认：{reconfirmed[cid]}）"
            print(f.line() + note, file=out)
    print(f"本域：改了 {n_changed} 处（含条目里去掉的 {n_removed_inside} 处），"
          f"改了已确认的条目 {n_reconfirmed + n_unconfirmed} 处（已声明 {n_reconfirmed}，没声明 {n_unconfirmed}），"
          f"不见了 {n_declared + n_undeclared} 处（已声明 {n_declared}，没声明 {n_undeclared}）", file=out)

    n_other_bad = sum(1 for f in blocked if not f.own)
    counts = {k: sum(1 for f in others if f.kind == k) for k in (NEW_ENTRY, APPENDED, CHANGED, MISSING)}
    print("别的域和共用文件：" + "，".join(f"{k} {v}" for k, v in counts.items()), file=out)
    if blocked:
        parts = []
        if n_other_bad:
            parts.append(f"别的域和共用文件 {n_other_bad} 处改了或不见了")
        if n_undeclared:
            parts.append(f"本域 {n_undeclared} 处不见了没有声明")
        if n_unconfirmed:
            parts.append(f"本域 {n_unconfirmed} 处改了已确认的条目没有 reconfirm 声明")
        print("不通过：" + "；".join(parts), file=out)
        return 1
    print("通过：别的域和共用文件只有新增，本域没有未声明的删除，也没有未声明就改的已确认条目", file=out)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    opts = {"--changes": None, "--head": None}
    for flag in opts:
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args) or not args[i + 1].strip():
                sys.exit(__doc__)
            opts[flag] = args[i + 1]
            args = args[:i] + args[i + 2:]
    if len(args) != 2 or not args[0].strip() or not args[1].strip():
        sys.exit(__doc__)
    base, domain = args
    declared: dict[str, str] = {}
    reconfirmed: dict[str, str] = {}
    if opts["--changes"]:
        changes = pathlib.Path(opts["--changes"])
        text = None
        if opts["--head"]:
            # 和某个提交比时，changes 文件也取那个提交里的（审 MR 时工作区通常是 main）
            done = subprocess.run(["git", "-c", "core.quotePath=false", "show", f"{opts['--head']}:{changes.as_posix()}"],
                                  capture_output=True, text=True, encoding="utf-8")
            if done.returncode == 0:
                text = done.stdout
        elif changes.exists():
            text = changes.read_text(encoding="utf-8")
        if text is not None:
            declared = read_declarations(text)
            reconfirmed = read_declarations(text, "reconfirm")
        else:
            where = f"提交 {opts['--head']} 里" if opts["--head"] else ""
            print(f"（{where}没有 changes 文件 {changes}，按没有任何 removed、reconfirm 声明处理）")
    findings = compare_catalog(base, domain, opts["--head"])
    return report(findings, declared, domain, reconfirmed=reconfirmed)


if __name__ == "__main__":
    sys.exit(main())
