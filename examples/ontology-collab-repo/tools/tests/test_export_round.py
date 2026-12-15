"""export_round 的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

每个用例造一个临时仓库（起点提交里有两个域的目录）和一个运行目录，用 export_round.py 的真实命令行导出，
看仓库里的文件、git 暂存区和退出码。域名用 alpha（本域）和 beta（别的域），数据都是模拟的。
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "export_round.py"

BASE = {
    "catalog/catalog.json": {"doc_format": "x", "name": "demo"},
    "catalog/constraints.json": {"constraints": [{"id": "cons:one", "on": "concept:beta_thing", "rules": ["db.t_b#r1"]}]},
    "catalog/concepts/alpha.json": {"concepts": [{"id": "concept:alpha_thing", "name": "a"}]},
    "catalog/concepts/beta.json": {"concepts": [{"id": "concept:beta_thing", "name": "b"}]},
    "catalog/mapping/alpha.json": {"representations": [{"table": "db.t_a1", "concept": "concept:alpha_thing"}]},
    "catalog/mapping/beta.json": {"representations": [{"table": "db.t_b", "concept": "concept:beta_thing"}]},
}


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


class Env:
    def __init__(self):
        self.repo = pathlib.Path(tempfile.mkdtemp(prefix="export-repo-"))
        self.run_dir = pathlib.Path(tempfile.mkdtemp(prefix="export-run-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")
        for path, data in BASE.items():
            self.write_repo(path, dump(data))
        self.write_repo("semantics/beta/docs/db.t_b.json", dump({"table": "db.t_b"}))
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        # 运行目录：merged/ = 起点目录 + 本轮改动
        for path, data in BASE.items():
            self.write_run("merged/" + path[len("catalog/"):], dump(data))
        (self.run_dir / "BASE").write_text(self.base + "\n", encoding="utf-8")
        self.write_run("docs/db.t_a2.json", dump({"table": "db.t_a2"}))
        self.write_run("reviews/db.t_a2.md", "审读\n")
        self.write_run("reviews/db.t_a2.fixlog.txt", "修订\n")
        self.write_run("catalog_changes.md", "# 本轮\n")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, check=True).stdout

    def write_repo(self, path, text):
        p = self.repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def write_run(self, path, text):
        p = self.run_dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def merged(self, path, fn):
        p = self.run_dir / "merged" / path
        data = json.loads(p.read_text(encoding="utf-8"))
        fn(data)
        p.write_text(dump(data), encoding="utf-8")

    def export(self, *extra, domain="alpha", round_name="r2"):
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.run_dir), domain, round_name, *extra],
                              cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout + done.stderr

    def files(self, sub):
        root = self.repo / sub
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

    def staged(self):
        return self.git("diff", "--cached", "--name-status").splitlines()


class ExportRoundTest(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def test_round_with_new_group_passes(self):
        e = self.e
        e.write_run("merged/mapping/alpha-2.json", dump({"representations": [{"table": "db.t_a2", "concept": "concept:alpha_thing"}]}))
        e.merged("constraints.json", lambda d: d["constraints"].append({"id": "cons:two", "on": "concept:alpha_thing"}))
        code, out = e.export()
        self.assertEqual(code, 0, out)
        self.assertIn("通过", out)
        self.assertEqual(json.loads((e.repo / "catalog/mapping/alpha-2.json").read_text(encoding="utf-8"))["representations"][0]["table"],
                         "db.t_a2")
        self.assertEqual(e.files("semantics/alpha"), [
            "changes/r2.md", "docs/db.t_a2.json", "reviews/db.t_a2.fixlog.txt", "reviews/db.t_a2.md"])
        self.assertEqual((e.repo / "semantics/alpha/changes/r2.md").read_text(encoding="utf-8"), "# 本轮\n")
        # git add -A 已经做了：工作区没有没暂存的改动
        self.assertEqual(e.git("diff", "--name-only"), "")
        self.assertEqual(e.git("ls-files", "--others", "--exclude-standard"), "")
        self.assertIn("A\tcatalog/mapping/alpha-2.json", e.staged())

    def test_mirror_deletes_what_merged_does_not_have(self):
        e = self.e
        (e.run_dir / "merged/mapping/alpha.json").unlink()
        e.write_repo("catalog/stray/extra.json", "{}\n")
        e.write_run("catalog_changes.md", "- catalog/mapping/alpha.json removed: 表下线\n")
        code, out = e.export()
        self.assertEqual(code, 0, out)
        self.assertFalse((e.repo / "catalog/mapping/alpha.json").exists())
        self.assertFalse((e.repo / "catalog/stray").exists())
        self.assertIn("D\tcatalog/mapping/alpha.json", e.staged())

    def test_merged_is_normalized_before_copy(self):
        e = self.e
        (e.run_dir / "merged/concepts/alpha.json").write_text(
            '{"concepts":[{"id":"concept:alpha_thing","name":"a"}]}', encoding="utf-8")
        code, out = e.export()
        self.assertEqual(code, 0, out)
        expected = dump(BASE["catalog/concepts/alpha.json"])
        self.assertEqual((e.run_dir / "merged/concepts/alpha.json").read_text(encoding="utf-8"), expected)
        self.assertEqual((e.repo / "catalog/concepts/alpha.json").read_text(encoding="utf-8"), expected)
        self.assertNotIn("catalog/concepts/alpha.json", "".join(e.staged()))

    def test_confirmations_get_round_prefix(self):
        e = self.e
        e.write_run("confirmations/2026-01-02-review.json", dump({"confirmations": []}))
        e.write_run("confirmations/notes.txt", "不是确认文件\n")
        code, out = e.export()
        self.assertEqual(code, 0, out)
        self.assertEqual(e.files("semantics/alpha/confirmations"), ["r2-2026-01-02-review.json"])

    def test_no_confirmations_dir_is_fine(self):
        code, out = self.e.export()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.e.repo / "semantics/alpha/confirmations").is_dir())

    def test_only_doc_json_and_top_level_review_files(self):
        e = self.e
        e.write_run("docs/readme.txt", "x\n")
        e.write_run("reviews/older/db.t_a2.md", "旧\n")
        code, out = e.export()
        self.assertEqual(code, 0, out)
        self.assertEqual(e.files("semantics/alpha/docs"), ["db.t_a2.json"])
        self.assertEqual(e.files("semantics/alpha/reviews"), ["db.t_a2.fixlog.txt", "db.t_a2.md"])

    def test_rerun_overwrites_changes_file(self):
        e = self.e
        self.assertEqual(e.export()[0], 0)
        e.write_run("catalog_changes.md", "# 本轮\n\n## 审后修改\n")
        code, out = e.export()
        self.assertEqual(code, 0, out)
        self.assertEqual((e.repo / "semantics/alpha/changes/r2.md").read_text(encoding="utf-8"), "# 本轮\n\n## 审后修改\n")

    def test_other_domain_change_fails_with_check_export_output(self):
        e = self.e
        e.merged("constraints.json", lambda d: d["constraints"][0].__setitem__("notes", "补一句"))
        code, out = e.export()
        self.assertEqual(code, 1)
        self.assertIn("改了：catalog/constraints.json cons:one：notes 新写了", out)
        self.assertIn("不通过", out)

    def test_changes_file_declarations_are_used(self):
        e = self.e
        (e.run_dir / "merged/mapping/alpha.json").unlink()
        code, out = e.export()
        self.assertEqual(code, 1)
        self.assertIn("没有声明", out)

    def test_base_option_overrides_run_base(self):
        e = self.e
        e.merged("constraints.json", lambda d: d["constraints"].append({"id": "cons:two"}))
        e.write_repo("catalog/constraints.json", dump({"constraints": BASE["catalog/constraints.json"]["constraints"]
                                                      + [{"id": "cons:two"}]}))
        e.git("commit", "-qam", "main moved on")
        newer = e.git("rev-parse", "HEAD").strip()
        code, out = e.export("--base", newer)
        self.assertEqual(code, 0, out)
        self.assertIn("别的域和共用文件：新条目 0", out)

    def test_missing_merged_stops_without_touching_repo(self):
        e = self.e
        shutil.rmtree(e.run_dir / "merged")
        code, out = e.export()
        self.assertNotEqual(code, 0)
        self.assertIn("merged", out)
        self.assertEqual(e.files("catalog"), sorted(p[len("catalog/"):] for p in BASE))
        self.assertFalse((e.repo / "semantics/alpha").exists())

    def test_empty_base_stops(self):
        e = self.e
        (e.run_dir / "BASE").write_text("\n", encoding="utf-8")
        code, out = e.export()
        self.assertNotEqual(code, 0)
        self.assertIn("BASE", out)
        self.assertFalse((e.repo / "semantics/alpha").exists())

    def test_usage_on_missing_args(self):
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.e.run_dir)], cwd=self.e.repo,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 1)
        self.assertIn("用法", done.stderr)


if __name__ == "__main__":
    unittest.main()
