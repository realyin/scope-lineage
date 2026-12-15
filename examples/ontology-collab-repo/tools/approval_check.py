"""合并前的关口（GitLab 免费版拦不住「没批就合」，由合并人在本机跑它）。

用法（在仓库克隆的根目录，检出最新的 main；令牌用你自己的个人访问令牌，放环境变量 GITLAB_TOKEN）：
  python3 tools/approval_check.py <MR号>                       只检查，通过退出 0
  python3 tools/approval_check.py <MR号> --merge               检查通过后留「gate ok <提交号>」备注，再带提交号合并
  python3 tools/approval_check.py <MR号> --merge --allow-check-changes
                                                               MR 改了 .gitlab-ci.yml / tools/ / vendor/ / owners.json 时（只限非 onto/ 分支）
  python3 tools/approval_check.py --audit --since 2026-12-01   事后审计：这天之后合并的 MR 是否都过了关口

检查四件事：
  1. 合并人不是作者；正在跑的 tools/ 和 origin/main 一致（防止用改过的脚本放行）；
  2. 每一组（和 reviewers.py 用同一个函数算：总负责人组 + 改到的域 + 共用文件里新条目、条目内追加的条目的相关域）
     至少有一个有效批准：作者的批准不算；
     批准之后又推过的，比较「批准时那一版」和「最新一版」的改动指纹，一样（只是变基）才仍有效；
  3. 检查文件（.gitlab-ci.yml、tools/、vendor/、owners.json）：onto/<域>/<轮次> 的 MR 改了就不通过；
     其它 MR 改了要加 --allow-check-changes；
  4. 在临时目录检出 MR 最新一版，把检查文件换成 origin/main 的（--allow-check-changes 时不换），重跑 tools/run_checks.py。
GitLab 地址和项目从 origin 的地址推出来；也可以用环境变量 GITLAB_URL、GITLAB_PROJECT 指定。只用标准库和 git。
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

CHECK_FILES = (".gitlab-ci.yml", "tools/", "vendor/", "owners.json")


# ---------- 改动指纹（纯函数，见 tests/test_approval_check.py） ----------

REPORT_CHECK = re.compile(r"^semantics/[^/]+/reports/[^/]+/catalog_check\.txt$")
NOTE_HEAD = "供人看（不计入）"


def fingerprint(diff_text: str) -> str:
    """`git diff -U0` 的输出去掉 @@ 行和 index 行；二进制文件用 index 行里的新对象号代替。

    本轮报告里的漏做检查（semantics/<域>/reports/<轮次>/catalog_check.txt）：「供人看（不计入）」那几段不算。
    它们列的是整个目录的提示（例如别的域新加的属性没有单位），变基后会跟着 main 变，和批准的人看过的本轮改动无关；
    计入的发现和末行照常比。报告在一轮里总是新文件，整份都在 diff 里，分段认得出来。
    """
    out: list[str] = []
    new_blob = ""
    in_report = in_note = False
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            path = line.split(" b/", 1)[-1]
            in_report, in_note = bool(REPORT_CHECK.match(path)), False
        elif in_report and line[:1] in "+-" and not line.startswith(("+++", "---")):
            text = line[1:]
            if text.startswith(NOTE_HEAD):
                in_note = True
                continue
            if in_note and text.startswith("  "):
                continue
            in_note = False
        if line.startswith("index "):
            m = re.match(r"index [0-9a-f]+\.\.([0-9a-f]+)", line)
            new_blob = m.group(1) if m else ""
            continue
        if line.startswith("@@"):
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            out.append(f"binary {new_blob}")
            continue
        if line.startswith("diff --git "):
            new_blob = ""
        out.append(line)
    return "\n".join(out)


def is_check_file(path: str) -> bool:
    return any(path == c or (c.endswith("/") and path.startswith(c)) for c in CHECK_FILES)


# ---------- git 与 GitLab ----------

def git(*args: str, cwd=None, check=True) -> str:
    done = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：{done.stderr.strip()}")
    return done.stdout


def gitlab_target():
    url = os.environ.get("GITLAB_URL")
    project = os.environ.get("GITLAB_PROJECT")
    if not (url and project):
        origin = git("remote", "get-url", "origin").strip()
        m = re.match(r"(https?://)(?:[^@/]+@)?([^/]+)/(.+?)(?:\.git)?$", origin)
        if not m:
            raise SystemExit(f"从 origin 地址推不出 GitLab：{origin}；请设 GITLAB_URL 和 GITLAB_PROJECT")
        url = url or m.group(1) + m.group(2)
        project = project or m.group(3)
    return url.rstrip("/") + "/api/v4", urllib.parse.quote(project, safe="")


class GitLab:
    def __init__(self):
        self.token = os.environ.get("GITLAB_TOKEN", "")
        if not self.token:
            raise SystemExit("请把你自己的个人访问令牌放进环境变量 GITLAB_TOKEN")
        self.api, self.project = gitlab_target()

    def call(self, method, path, data=None, project=True):
        url = f"{self.api}{'/projects/' + self.project if project else ''}{path}"
        req = urllib.request.Request(url, method=method, data=None if data is None else json.dumps(data).encode(),
                                     headers={"PRIVATE-TOKEN": self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                body = r.read().decode()
                return r.status, (json.loads(body) if body else None)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def get_all(self, path):
        items, page = [], 1
        while True:
            sep = "&" if "?" in path else "?"
            st, b = self.call("GET", f"{path}{sep}per_page=100&page={page}")
            if st != 200:
                raise SystemExit(f"GET {path} 返回 {st}：{b}")
            items += b
            if len(b) < 100:
                return items
            page += 1


def ensure_commits(*shas: str) -> bool:
    """确保这些提交在本地；被强推盖掉的旧版本按完整提交号去取。取不到返回 False。"""
    missing = [s for s in shas if subprocess.run(["git", "cat-file", "-e", f"{s}^{{commit}}"], capture_output=True).returncode]
    for s in missing:
        if subprocess.run(["git", "fetch", "-q", "origin", s], capture_output=True).returncode:
            return False
    return True


def version_fingerprint(v) -> str | None:
    if not ensure_commits(v["base_commit_sha"], v["head_commit_sha"]):
        return None
    return fingerprint(git("diff", "-U0", "--no-color", "--no-ext-diff", "-M", v["base_commit_sha"], v["head_commit_sha"]))


def changed_files(base: str, head: str) -> list[str]:
    return [l for l in git("diff", "--name-only", "--no-renames", f"{base}...{head}").splitlines() if l]


# ---------- 判定 ----------

def load_reviewers_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("reviewers", pathlib.Path("tools/reviewers.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def required_groups(base, head, owners, reviewers_mod):
    """{组: (可批的人, 让它进名单的理由)}。组和理由都由 reviewers.review_groups 算（和 reviewers.py 同一个函数）：
    总负责人组 + 改到的域的文件 + 共用文件里新条目、条目内追加的条目的相关域。"""
    out = {}
    for group, why in reviewers_mod.review_groups(base, head, owners).items():
        out[group] = (set(reviewers_mod.group_people(group, owners)), why["files"] + why["entries"])
    return out


def approval_times(notes, at_or_before=None):
    """每个人最后一次「approved this merge request」的时间（ISO 字符串）；撤销的不管，以批准接口的名单为准。"""
    times = {}
    for n in sorted(notes, key=lambda n: n["created_at"]):
        if not n.get("system") or (at_or_before and n["created_at"] > at_or_before):
            continue
        body = n.get("body", "")
        if body.startswith("approved this merge request"):
            times[n["author"]["username"]] = n["created_at"]
        elif body.startswith("unapproved this merge request"):
            times.pop(n["author"]["username"], None)
    return times


def evaluate(mr, versions, approvers, times, owners, reviewers_mod, out):
    """返回 (是否通过, 最新版本)。approvers：当前批着的人（合并后审计时用备注推出来的）。"""
    versions = sorted(versions, key=lambda v: v["created_at"])
    latest = versions[-1]
    author = mr["author"]["username"]
    latest_fp = None
    valid = set()
    start = len(out)
    for user in sorted(approvers):
        when = times.get(user)
        if user == author:
            out.append(f"  {user}：作者本人，不算")
            continue
        if not when:
            out.append(f"  {user}：备注里找不到批准时间，按没批算")
            continue
        at = [v for v in versions if v["created_at"] <= when]
        v = at[-1] if at else versions[0]
        if v["id"] == latest["id"]:
            valid.add(user)
            out.append(f"  {user}：{when} 批，对应最新一版 {v['head_commit_sha'][:8]}，有效")
            continue
        latest_fp = latest_fp if latest_fp is not None else version_fingerprint(latest)
        fp = version_fingerprint(v)
        if fp is None or latest_fp is None:
            out.append(f"  {user}：{when} 批，对应 {v['head_commit_sha'][:8]}，提交取不到，过期")
        elif fp == latest_fp:
            valid.add(user)
            out.append(f"  {user}：{when} 批，对应 {v['head_commit_sha'][:8]}，之后只是变基（改动一样），有效")
        else:
            a, b = file_sections(fp), file_sections(latest_fp)
            diff_files = sorted(f for f in set(a) | set(b) if a.get(f) != b.get(f))
            out.append(f"  {user}：{when} 批，对应 {v['head_commit_sha'][:8]}，之后改动变了（{', '.join(diff_files) or '见指纹'}），过期")
    if any(line.endswith("过期") for line in out[start:]):
        # GitLab 15.1 免费版：已批准的人再点一次「批准」是空操作（接口回 201，但不记新的批准），作者推送后旧批准也不会自动清掉
        out.append("提示：请批准的人先撤销再重新批准（页面上先点 Revoke approval，再点 Approve；直接再点一次批准不会记新的批准）")
    if not ensure_commits(latest["base_commit_sha"], latest["head_commit_sha"]):
        out.append(f"不通过：取不到最新一版的提交 {latest['base_commit_sha'][:8]}..{latest['head_commit_sha'][:8]}，算不出要哪些组批")
        return False, latest, []
    files = changed_files(latest["base_commit_sha"], latest["head_commit_sha"])
    groups = required_groups(latest["base_commit_sha"], latest["head_commit_sha"], owners, reviewers_mod)
    ok = True
    for group, (people, reasons) in groups.items():
        candidates = people - {author}
        hit = sorted(candidates & valid)
        label = "总负责人组" if group == "kernel" else f"域 {group}"
        if not candidates:
            out.append(f"不通过：{label} 去掉作者后没人能批")
            ok = False
        elif not hit:
            out.append(f"不通过：{label} 缺有效批准（可批的人：{'、'.join(sorted(candidates))}）")
            ok = False
        else:
            out.append(f"通过：{label}（{'、'.join(hit)}）")
        if group != "kernel" or not hit:
            for r in reasons[:5]:
                out.append(f"    因为 {r}")
            if len(reasons) > 5:
                out.append(f"    ……另有 {len(reasons) - 5} 处（完整名单用 reviewers.py 看）")
    return ok, latest, files


def file_sections(fp: str) -> dict[str, str]:
    """指纹按文件切开：{文件名: 这一段}。"""
    sections = {}
    for part in re.split(r"(?m)^(?=diff --git )", fp):
        first = part.split("\n", 1)[0]
        m = re.match(r"diff --git a/(.+) b/(.+)$", first)
        if m:
            sections[m.group(2)] = part
    return sections


def rerun_checks(head: str, base: str, branch: str, replace: bool, out) -> bool:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="approval-check-"))
    wt = tmp / "wt"
    git("worktree", "add", "-q", "--detach", str(wt), head)
    try:
        if replace:
            git("checkout", "origin/main", "--", *[c.rstrip("/") for c in CHECK_FILES], cwd=wt)
            gone = [p for p in git("diff", "--name-only", "--diff-filter=A", "origin/main", head, "--", "tools", "vendor").splitlines() if p]
            for p in gone:
                (wt / p).unlink(missing_ok=True)
        v = json.loads((wt / "VERSIONS.json").read_text(encoding="utf-8"))["scope_lineage"]
        env = dict(os.environ)
        have = shutil.which("scope-lineage")
        have_v = subprocess.run([have, "--version"], capture_output=True, text=True).stdout.split()[1:2] if have else []
        if have_v == [v]:
            out.append(f"（重跑用你本机的 scope-lineage {v}）")
        else:
            # 本机没有对应版本（升级工具包的 MR 常见）：解 vendor/ 里和本机平台对得上的安装包
            inst = subprocess.run([sys.executable, "tools/vendor_install.py", "vendor/wheels", str(tmp / "vendor"), f"scope-lineage=={v}"],
                                  cwd=wt, capture_output=True, text=True)
            if inst.returncode:
                out.append(f"不通过：本机的 scope-lineage 是 {have_v[0] if have_v else '没装'}，要 {v}；vendor/ 里也没有本机平台能用的安装包。\n"
                           "请装总负责人发的 {v} 版再跑\n".replace("{v}", v) + inst.stdout + inst.stderr)
                return False
            env["PATH"] = f"{tmp / 'vendor' / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"
        done = subprocess.run([sys.executable, "tools/run_checks.py", base, "--branch", branch], cwd=wt, env=env,
                              capture_output=True, text=True)
        tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-12:])
        out.append(("通过" if done.returncode == 0 else "不通过") + "：重跑检查（" + ("检查文件用 origin/main 的" if replace else "用 MR 自己的检查文件") + "）\n    | " + tail.replace("\n", "\n    | "))
        return done.returncode == 0
    finally:
        git("worktree", "remove", "--force", str(wt), check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def self_check(out) -> bool:
    git("fetch", "-q", "origin")
    if subprocess.run(["git", "diff", "--quiet", "origin/main", "--", "tools"]).returncode:
        out.append("拒绝：当前检出的 tools/ 和 origin/main 不一致。请在最新的 main 上跑（git switch main && git pull）")
        return False
    return True


def merge_blockers(mr: dict) -> list[str]:
    """GitLab 自己会拒绝合并的情况（仓库设置要求讨论全部解决、半线性合并要求先变基），先说清楚。"""
    msgs = []
    if mr.get("blocking_discussions_resolved") is False:
        msgs.append("还有未解决的讨论：请作者逐条回复并标为已解决（第 6 节），GitLab 才让合并")
    behind = mr.get("diverged_commits_count") or 0
    if behind:
        msgs.append(f"分支落后 main {behind} 个提交：请作者变基后强推（第 9 节 8.1）；只是变基的话，批准仍有效")
    if mr.get("has_conflicts"):
        msgs.append("分支和 main 有冲突：请作者变基并解冲突（第 9 节 8.1）")
    return msgs


def check_mr(gl: GitLab, iid: str, allow_check_changes: bool, out):
    st, mr = gl.call("GET", f"/merge_requests/{iid}?include_diverged_commits_count=true")
    if st != 200:
        raise SystemExit(f"取不到 MR !{iid}：{st} {mr}")
    st, me = gl.call("GET", "/user", project=False)
    out.append(f"MR !{iid}「{mr['title']}」作者 {mr['author']['username']}，分支 {mr['source_branch']}；检查人 {me['username']}")
    ok = True
    if mr["state"] != "opened":
        out.append(f"不通过：MR 状态是 {mr['state']}")
        return False, mr, None
    if me["username"] == mr["author"]["username"]:
        out.append("拒绝：作者不能合并自己的 MR")
        return False, mr, None
    owners = json.loads(git("show", "origin/main:owners.json"))
    reviewers_mod = load_reviewers_module()
    versions = gl.get_all(f"/merge_requests/{iid}/versions")
    st, ap = gl.call("GET", f"/merge_requests/{iid}/approvals")
    approvers = {x["user"]["username"] for x in ap.get("approved_by", [])}
    times = approval_times(gl.get_all(f"/merge_requests/{iid}/notes?sort=asc"))
    out.append("批准：")
    passed, latest, files = evaluate(mr, versions, approvers, times, owners, reviewers_mod, out)
    ok &= passed
    if latest["head_commit_sha"] != mr["sha"]:
        out.append(f"不通过：最新版本 {latest['head_commit_sha'][:8]} 和 MR 当前提交 {mr['sha'][:8]} 不一致，稍后再试")
        ok = False
    touched = sorted(f for f in files if is_check_file(f))
    replace = True
    if touched:
        if re.fullmatch(r"onto/[^/]+/[^/]+", mr["source_branch"]):
            out.append(f"不通过：域轮次的 MR 改了检查文件：{', '.join(touched)}（请总负责人另提 MR）")
            ok = False
        elif not allow_check_changes:
            out.append(f"不通过：MR 改了检查文件：{', '.join(touched)}。确认总负责人组的批准有效后，加 --allow-check-changes 再跑")
            ok = False
        else:
            out.append(f"注意：MR 改了检查文件（{', '.join(touched)}），按 --allow-check-changes 用 MR 自己的版本重跑")
            replace = False
    if ok:
        ok &= rerun_checks(mr["sha"], latest["base_commit_sha"], mr["source_branch"], replace, out)
    for msg in merge_blockers(mr):
        out.append("不通过：" + msg)
        ok = False
    st, ps = gl.call("GET", f"/merge_requests/{iid}/pipelines")
    if isinstance(ps, list) and ps:
        out.append(f"（参考）MR 流水线 {ps[0]['id']}：{ps[0]['status']}；流水线只是提醒，结论以本脚本为准")
    return ok, mr, latest


def audit(gl: GitLab, since: str, out) -> bool:
    owners = json.loads(git("show", "origin/main:owners.json"))
    reviewers_mod = load_reviewers_module()
    mrs = gl.get_all(f"/merge_requests?state=merged&updated_after={since}T00:00:00Z")
    bad = 0
    for mr in sorted(mrs, key=lambda m: m["iid"]):
        if (mr.get("merged_at") or "") < since:
            continue
        iid, merged_at = mr["iid"], mr["merged_at"]
        notes = gl.get_all(f"/merge_requests/{iid}/notes?sort=asc")
        versions = [v for v in gl.get_all(f"/merge_requests/{iid}/versions") if v["created_at"] <= merged_at]
        times = approval_times(notes, at_or_before=merged_at)
        lines = []
        passed, latest, _ = evaluate(mr, versions, set(times), times, owners, reviewers_mod, lines)
        merger = (mr.get("merged_by") or {}).get("username", "?")
        gate = [n for n in notes if not n.get("system") and n["author"]["username"] == merger
                and n["body"].strip() == f"gate ok {latest['head_commit_sha']}" and n["created_at"] <= merged_at]
        if not gate:
            lines.append(f"不通过：合并人 {merger} 没有留「gate ok {latest['head_commit_sha'][:8]}…」备注（可能是在页面上点的合并）")
            passed = False
        if merger == mr["author"]["username"]:
            lines.append("不通过：作者合并了自己的 MR")
            passed = False
        if not passed:
            bad += 1
            out.append(f"MR !{iid}「{mr['title']}」{merged_at} 由 {merger} 合并：")
            out.extend("  " + l for l in lines if l.startswith(("不通过", "  ")))
    out.append(f"{bad} 个 MR 没过关口" if bad else f"{since} 之后合并的 MR 都过了关口")
    return bad == 0


def main() -> int:
    args = sys.argv[1:]
    flags = {a for a in args if a.startswith("--")}
    out: list[str] = []
    if "--audit" in flags:
        if "--since" not in args or args.index("--since") + 1 >= len(args):
            sys.exit(__doc__)
        gl = GitLab()
        ok = self_check(out) and audit(gl, args[args.index("--since") + 1], out)
        print("\n".join(out))
        return 0 if ok else 1
    pos = [a for a in args if not a.startswith("--")]
    if len(pos) != 1:
        sys.exit(__doc__)
    gl = GitLab()
    if not self_check(out):
        print("\n".join(out))
        return 1
    ok, mr, latest = check_mr(gl, pos[0], "--allow-check-changes" in flags, out)
    print("\n".join(out))
    if not ok:
        print("结论：不通过")
        return 1
    print("结论：通过")
    if "--merge" not in flags:
        return 0
    head = latest["head_commit_sha"]
    pause = os.environ.get("APPROVAL_CHECK_TEST_PAUSE")   # 只用于验收：在检查和合并之间停几秒
    if pause:
        time.sleep(float(pause))
    st, b = gl.call("POST", f"/merge_requests/{pos[0]}/notes", {"body": f"gate ok {head}"})
    if st != 201:
        print(f"留备注失败：{st} {b}")
        return 1
    st, b = gl.call("PUT", f"/merge_requests/{pos[0]}/merge", {"sha": head})
    if st != 200:
        print(f"合并被拒：{st} {b}")
        return 1
    print(f"已合并（提交 {head[:8]}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
