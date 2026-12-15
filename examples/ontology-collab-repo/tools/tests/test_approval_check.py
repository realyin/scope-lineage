"""approval_check.fingerprint 的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

每个用例在临时仓库里造「批准时那一版」和「之后那一版」，各自 git diff -U0 base head 算指纹再比较。
"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import approval_check  # noqa: E402
from approval_check import fingerprint  # noqa: E402


class Repo:
    def __init__(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="fp-test-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=True).stdout

    def write(self, path, text):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD").strip()

    def fp(self, base, head):
        return fingerprint(self.git("diff", "-U0", "--no-color", "--no-ext-diff", "-M", base, head))


LINES = "".join(f"line {i}\n" for i in range(1, 21))


class FingerprintTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.write("a.txt", LINES)
        self.base1 = self.r.commit("base")

    def branch_adds(self, text="NEW\n", after=10):
        lines = LINES.splitlines(keepends=True)
        lines.insert(after, text)
        return "".join(lines)

    def test_only_line_numbers_change(self):
        self.r.write("a.txt", self.branch_adds())
        head1 = self.r.commit("branch")
        # main 在文件开头加了三行；变基后的同一改动
        self.r.git("checkout", "-q", "-b", "m2", self.base1)
        self.r.write("a.txt", "top1\ntop2\ntop3\n" + LINES)
        base2 = self.r.commit("main moved")
        self.r.write("a.txt", "top1\ntop2\ntop3\n" + self.branch_adds())
        head2 = self.r.commit("rebased")
        self.assertEqual(self.r.fp(self.base1, head1), self.r.fp(base2, head2))

    def test_only_context_changes(self):
        self.r.write("a.txt", self.branch_adds())
        head1 = self.r.commit("branch")
        self.r.git("checkout", "-q", "-b", "m2", self.base1)
        changed = LINES.replace("line 10\n", "line ten\n").replace("line 11\n", "line eleven\n")
        self.r.write("a.txt", changed)
        base2 = self.r.commit("main changed neighbours")
        lines = changed.splitlines(keepends=True)
        lines.insert(10, "NEW\n")
        self.r.write("a.txt", "".join(lines))
        head2 = self.r.commit("rebased")
        self.assertEqual(self.r.fp(self.base1, head1), self.r.fp(base2, head2))

    def test_extra_deletion_line(self):
        self.r.write("a.txt", self.branch_adds())
        head1 = self.r.commit("branch")
        self.r.write("a.txt", self.branch_adds().replace("line 3\n", ""))
        head2 = self.r.commit("also deletes a line")
        self.assertNotEqual(self.r.fp(self.base1, head1), self.r.fp(self.base1, head2))

    def test_rename(self):
        self.r.write("a.txt", self.branch_adds())
        head1 = self.r.commit("branch")
        self.r.git("mv", "a.txt", "b.txt")
        head2 = self.r.commit("rename")
        self.assertNotEqual(self.r.fp(self.base1, head1), self.r.fp(self.base1, head2))

    def test_new_file(self):
        self.r.write("a.txt", self.branch_adds())
        head1 = self.r.commit("branch")
        self.r.write("c.txt", "extra\n")
        head2 = self.r.commit("new file")
        self.assertNotEqual(self.r.fp(self.base1, head1), self.r.fp(self.base1, head2))

    def test_binary_file(self):
        self.r.write("x.bin", b"\x00\x01\x02")
        head1 = self.r.commit("binary v1")
        self.r.git("checkout", "-q", "-b", "b2", self.base1)
        self.r.write("x.bin", b"\x00\x01\x03")
        head2 = self.r.commit("binary v2")
        fp1, fp2 = self.r.fp(self.base1, head1), self.r.fp(self.base1, head2)
        self.assertIn("binary ", fp1)
        self.assertNotEqual(fp1, fp2)
        # 同样的二进制内容，指纹相同
        self.r.git("checkout", "-q", "-b", "b3", self.base1)
        self.r.write("x.bin", b"\x00\x01\x02")
        head3 = self.r.commit("binary v1 again")
        self.assertEqual(fp1, self.r.fp(self.base1, head3))


class StaleHintTest(unittest.TestCase):
    """批准判过期时打印「先撤销再重新批准」的提示（GitLab 免费版再点一次批准不记新的批准）。"""

    def run_evaluate(self, same_change):
        import approval_check
        from unittest import mock
        mr = {"author": {"username": "yi"}}
        versions = [{"id": 1, "created_at": "2026-12-01T10:00:00Z", "base_commit_sha": "a" * 40, "head_commit_sha": "b" * 40},
                    {"id": 2, "created_at": "2026-12-01T11:00:00Z", "base_commit_sha": "a" * 40, "head_commit_sha": "c" * 40}]
        times = {"jia": "2026-12-01T10:30:00Z"}
        fps = {"b" * 40: "diff --git a/x b/x\n+old", "c" * 40: "diff --git a/x b/x\n+old" if same_change else "diff --git a/x b/x\n+new"}
        out = []
        with mock.patch.object(approval_check, "version_fingerprint", lambda v: fps[v["head_commit_sha"]]), \
                mock.patch.object(approval_check, "ensure_commits", lambda *a: False):
            approval_check.evaluate(mr, versions, {"jia"}, times, {}, None, out)
        return out

    def test_stale_prints_hint(self):
        out = self.run_evaluate(same_change=False)
        self.assertTrue(any(line.endswith("过期") for line in out))
        self.assertTrue(any("请批准的人先撤销再重新批准" in line for line in out))

    def test_valid_no_hint(self):
        out = self.run_evaluate(same_change=True)
        self.assertFalse(any("先撤销" in line for line in out))


if __name__ == "__main__":
    unittest.main()


class MergeBlockersTest(unittest.TestCase):
    def test_ready(self):
        self.assertEqual(approval_check.merge_blockers(
            {"blocking_discussions_resolved": True, "diverged_commits_count": 0, "has_conflicts": False}), [])

    def test_open_threads(self):
        msgs = approval_check.merge_blockers({"blocking_discussions_resolved": False, "diverged_commits_count": 0})
        self.assertEqual(len(msgs), 1)
        self.assertIn("未解决的讨论", msgs[0])

    def test_behind_main(self):
        msgs = approval_check.merge_blockers({"blocking_discussions_resolved": True, "diverged_commits_count": 2})
        self.assertEqual(len(msgs), 1)
        self.assertIn("落后 main 2 个提交", msgs[0])

    def test_unknown_fields_do_not_block(self):
        self.assertEqual(approval_check.merge_blockers({}), [])


def report_diff(path, lines):
    body = "\n".join("+" + line for line in lines)
    return (f"diff --git a/{path} b/{path}\nnew file mode 100644\nindex 0000000..abc1234\n"
            f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}\n")


class ReportNoteLinesTest(unittest.TestCase):
    REPORT = "semantics/billing/reports/2026-12-14-r1/catalog_check.txt"

    def lines(self, units, finding="0 finding(s)"):
        return [f"供人看（不计入）：{len(units)} 个度量属性没有单位", *[f"  {u}" for u in units],
                "== 漏做", "  attr:x.y 缺单位", finding]

    def test_note_block_from_other_domains_does_not_count(self):
        a = fingerprint(report_diff(self.REPORT, self.lines(["attr:a.b"])))
        b = fingerprint(report_diff(self.REPORT, self.lines(["attr:a.b", "attr:other.c", "attr:other.d"])))
        self.assertEqual(a, b)

    def test_counted_lines_still_count(self):
        a = fingerprint(report_diff(self.REPORT, self.lines(["attr:a.b"])))
        self.assertNotEqual(a, fingerprint(report_diff(self.REPORT, self.lines(["attr:a.b"], "1 finding(s)"))))
        changed = self.lines(["attr:a.b"])
        changed[3] = "  attr:x.z 缺单位"
        self.assertNotEqual(a, fingerprint(report_diff(self.REPORT, changed)))

    def test_other_files_keep_every_line(self):
        path = "semantics/billing/docs/t.json"
        a = fingerprint(report_diff(path, self.lines(["attr:a.b"])))
        self.assertNotEqual(a, fingerprint(report_diff(path, self.lines(["attr:a.b", "attr:c.d"]))))
