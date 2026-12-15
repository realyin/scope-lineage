"""变基时 catalog/ 下 JSON 冲突的解法：按条目合并「main 的整份」和「本分支只加的东西」。

用法（变基停在冲突上时，在仓库根目录跑）：
  python3 tools/resolve_shared.py              处理所有冲突中的 catalog/*.json
  python3 tools/resolve_shared.py <文件> ...    只处理指定的冲突文件
处理完照常 git rebase --continue；目录变了，照协作规范 8.2 重跑检查。

对每个冲突文件取三份：共同起点、main 的、本分支的。结果 =
  main 的整份
  + 本分支相对起点新增的条目（列表里的新元素，按 check_export.py 同一套键配对）
  + 本分支在已有条目内部追加的东西（列表元素；值是列表的新字段，例如第一次加 rules）
下面任何一种情况，这个文件不自动合，原样留着冲突并说明原因（照协作规范第 13 节找对方商量）：
  本分支相对起点改了或删了东西（在已有条目上新加值不是列表的字段，例如 notes、predicate，也算改了）
  同一个新 id（或其它配对键）两边都加了但内容不同
  main 删了本分支追加过的条目
一轮有几个提交、变基逐个重放时：前面的提交新建的条目（在变基目标 main 里没有），后面的提交可以改、改名或删，
按后面这个提交的版本取，不算「改了起点已有的东西」（例如审后修改给本轮新建的 id 改名）。
合上的文件：照 normalize_json.py 的格式写回、跑一遍 normalize_json.py、git add，
并打印「main N 条 + 本轮新增 M 条 = 结果 K 条」（条数按文件顶层的列表数）。
有文件没合上就退出 1。

变基（rebase）和 cherry-pick 时 git 的 ours 是 main、theirs 是本分支；在本分支上 git merge main 时反过来，脚本会自动认。
只用标准库。
"""
import json
import os
import pathlib
import subprocess
import sys

# 来源：tools/check_export.py 的 MATCH_KEYS / element_key（原样拷贝，不 import，
# 免得两边各自演进时互相牵连；改配对规则时两处一起改）。
MATCH_KEYS = ("id", "table", "term", "column", "role_name", "value")


def element_key(item):
    if isinstance(item, dict):
        for name in MATCH_KEYS:
            if name in item:
                return (name, json.dumps(item[name], ensure_ascii=False, sort_keys=True))
    return None


class Refuse(Exception):
    """不自动合：带着原因。"""


def short(value) -> str:
    return json.dumps(value, ensure_ascii=False)[:80]


def label(item) -> str:
    key = element_key(item)
    return f"[{key[0]}={key[1]}]" if key else f"[{short(item)}]"


def find(item, candidates, used):
    """在 candidates 里找 item 的对应元素（有配对键按键，没有按原样相等），返回下标或 None。"""
    key = element_key(item)
    for index, other in enumerate(candidates):
        if index in used:
            continue
        if key is not None:
            if element_key(other) == key:
                return index
        elif other == item:
            return index
    return None


class Merger:
    def __init__(self):
        self.added = 0      # 本分支新增的列表元素（含条目内追加）
        self.appended = 0   # 其中追加在已有条目内部的
        self.new_fields = 0
        self.round_own = 0  # 本轮前面提交新建、按本提交版本取的条目

    def merge(self, base, main, branch, where: str, depth: int = 0):
        if isinstance(base, dict) and isinstance(main, dict) and isinstance(branch, dict):
            return self.merge_dict(base, main, branch, where, depth)
        if isinstance(base, list) and isinstance(main, list) and isinstance(branch, list):
            return self.merge_list(base, main, branch, where, depth)
        if branch != base:
            raise Refuse(f"本分支改了起点已有的值：{where or '（整个文件）'} {short(base)} -> {short(branch)}")
        return main

    def merge_dict(self, base, main, branch, where, depth):
        result = dict(main)
        for name, value in base.items():
            if name not in branch:
                raise Refuse(f"本分支删了起点已有的字段：{where}.{name}")
            if name not in main:
                if branch[name] != value:
                    raise Refuse(f"main 删了本分支追加过的字段：{where}.{name}")
                continue
            result[name] = self.merge(value, main[name], branch[name], f"{where}.{name}", depth + 1)
        for name, value in branch.items():
            if name in base:
                continue
            if depth > 0 and not isinstance(value, list):
                # 在已有条目上补一个非列表字段（notes、predicate、unit 等）等于改了它，和 check_export「补字段算改了」一致
                raise Refuse(f"本分支改了起点已有的东西：在已有条目上新加了字段 {where}.{name}")
            if name in main:
                if main[name] != value:
                    raise Refuse(f"两边都新加了字段 {where}.{name} 但内容不同")
                continue
            result[name] = value
            self.new_fields += 1
        return result

    def merge_list(self, base, main, branch, where, depth):
        result = list(main)
        used_branch, used_main = set(), set()
        for item in base:
            b = find(item, branch, used_branch)
            if b is None:
                raise Refuse(f"本分支删了起点已有的元素：{where}{label(item)}")
            used_branch.add(b)
            m = find(item, main, used_main)
            if m is None:
                if branch[b] != item:
                    raise Refuse(f"main 删了本分支追加过的条目：{where}{label(item)}")
                continue
            used_main.add(m)
            result[m] = self.merge(item, main[m], branch[b], f"{where}{label(item)}", depth + 1)
        for index, item in enumerate(branch):
            if index in used_branch:
                continue
            m = find(item, main, used_main)
            if m is not None:
                if main[m] != item:
                    raise Refuse(f"同一个新条目两边都加了但内容不同：{where}{label(item)}")
                used_main.add(m)
                continue
            result.append(item)
            self.added += 1
            if depth > 1:  # 顶层列表（文件本身，或根对象下一层）以外的，都算条目内追加
                self.appended += 1
        return result


def empty_like(value):
    return {} if isinstance(value, dict) else [] if isinstance(value, list) else None


def top_count(data) -> int:
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        return sum(len(v) for v in data.values() if isinstance(v, list))
    return 0


def top_lists(data):
    """文件顶层的条目列表：文件本身是列表，或根对象下的列表字段。返回 [(字段名或 None, 列表)]。"""
    if isinstance(data, list):
        return [(None, data)]
    if isinstance(data, dict):
        return [(k, v) for k, v in data.items() if isinstance(v, list)]
    return []


def drop_round_own(base, main, upstream):
    """变基重放本轮后面的提交时，把本轮前面提交新建的顶层条目从起点和 main 两份里拿掉，返回拿掉的条数。

    本轮新建 = 在起点（被重放提交的父提交）里有、在变基目标 main（upstream）里没有、在已重放的结果（main）里有。
    拿掉以后，本提交里它们的版本就按新条目加进去；本提交删了的就不再出现。
    """
    if not isinstance(base, (dict, list)):
        return 0
    up = dict(top_lists(upstream)) if upstream is not None else {}
    mains = dict(top_lists(main))
    dropped = 0
    for name, items in top_lists(base):
        up_items, main_items = up.get(name, []), mains.get(name)
        if main_items is None:
            continue
        for item in list(items):
            if find(item, up_items, set()) is not None:
                continue
            m = find(item, main_items, set())
            if m is None:
                continue
            if main_items[m] != item:
                raise Refuse(f"本轮前面的提交新建的条目在已重放的结果里和起点不一样：{label(item)}")
            items.remove(item)
            del main_items[m]
            dropped += 1
    return dropped


def resolve(base, main, branch, upstream=None, rebasing=False):
    """返回 (结果, Merger)；不能自动合时抛 Refuse。base 为 None 表示起点没有这个文件（两边都新建）。

    rebasing 时 upstream 是变基目标 main 里的这个文件（没有这个文件为 None）。
    """
    merger = Merger()
    if rebasing and base is not None:
        merger.round_own = drop_round_own(base, main, upstream)
    if base is None:
        if isinstance(main, dict) and isinstance(branch, dict):
            base = {k: empty_like(v) for k, v in main.items()
                    if k in branch and type(branch[k]) is type(v) and isinstance(v, (dict, list))}
        else:
            base = empty_like(main)
    result = merger.merge(base, main, branch, "")
    return result, merger


def dump(data) -> str:
    # 与 tools/normalize_json.py 同一格式
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", check=check)


def stage(path: str, number: int):
    done = git("show", f":{number}:{path}", check=False)
    return json.loads(done.stdout) if done.returncode == 0 else None


def main() -> int:
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__)
        return 0
    root = pathlib.Path(git("rev-parse", "--show-toplevel").stdout.strip())
    git_dir = pathlib.Path(git("rev-parse", "--absolute-git-dir").stdout.strip())
    os.chdir(root)
    conflicted = git("diff", "--name-only", "--diff-filter=U").stdout.split()
    if sys.argv[1:]:
        paths = [pathlib.Path(p).resolve().relative_to(root).as_posix() for p in sys.argv[1:]]
        for p in paths:
            if p not in conflicted:
                print(f"跳过：{p} 不在冲突中")
        paths = [p for p in paths if p in conflicted]
    else:
        paths = [p for p in conflicted if p.startswith("catalog/") and p.endswith(".json")]
    if not paths:
        print("没有冲突中的 catalog/*.json")
        return 0
    # 变基 / cherry-pick：stage 2(ours)=main，stage 3(theirs)=本分支；merge：反过来
    merging = (git_dir / "MERGE_HEAD").exists() and not (git_dir / "CHERRY_PICK_HEAD").exists() \
        and not (git_dir / "rebase-merge").exists() and not (git_dir / "rebase-apply").exists()
    main_stage, branch_stage = (3, 2) if merging else (2, 3)
    onto = None
    for name in ("rebase-merge", "rebase-apply"):
        f = git_dir / name / "onto"
        if f.exists():
            onto = f.read_text(encoding="utf-8").strip()
    merged, refused = [], []
    for path in paths:
        try:
            base, main_v, branch_v = stage(path, 1), stage(path, main_stage), stage(path, branch_stage)
        except json.JSONDecodeError as error:
            refused.append((path, f"有一份不是合法 JSON：{error}"))
            continue
        if main_v is None:
            refused.append((path, "main 删了这个文件"))
            continue
        if branch_v is None:
            refused.append((path, "本分支删了这个文件"))
            continue
        try:
            upstream = None
            if onto:
                shown = git("show", f"{onto}:{path}", check=False)
                upstream = json.loads(shown.stdout) if shown.returncode == 0 else None
            result, merger = resolve(base, main_v, branch_v, upstream, rebasing=onto is not None)
        except Refuse as reason:
            refused.append((path, str(reason)))
            continue
        (root / path).write_text(dump(result), encoding="utf-8")
        merged.append((path, top_count(main_v), merger, top_count(result)))
    if merged:
        tool = pathlib.Path(__file__).resolve().parent / "normalize_json.py"
        if not tool.exists():
            tool = root / "tools" / "normalize_json.py"
        dirs = sorted({str(pathlib.PurePosixPath(p).parent) for p, *_ in merged})
        done = subprocess.run([sys.executable, str(tool), *dirs], capture_output=True, text=True, encoding="utf-8")
        names = {p for p, *_ in merged}
        for line in done.stdout.splitlines():
            if any(n in line for n in names):
                print(f"  normalize_json：{line}")
        git("add", "--", *names)
    for path, n, merger, k in merged:
        new_top = merger.added - merger.appended
        extra = []
        if merger.appended:
            extra.append(f"条目内追加 {merger.appended} 个列表元素")
        if merger.new_fields:
            extra.append(f"新列表字段 {merger.new_fields} 个")
        if merger.round_own:
            extra.append(f"本轮前面的提交新建的条目 {merger.round_own} 条按这个提交的版本取")
        tail = f"（{'，'.join(extra)}）" if extra else ""
        print(f"已合并：{path}：main {n} 条 + 本轮新增 {new_top} 条 = 结果 {k} 条{tail}")
    for path, reason in refused:
        print(f"没有自动合：{path}：{reason}（冲突原样留着，照协作规范第 13 节找对方商量）")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
