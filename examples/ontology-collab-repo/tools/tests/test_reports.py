"""reports.py 的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

每个用例在临时仓库里造两个域的文档和报告，用 reports.py check / stale 的真实命令行跑，看退出码和输出。
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "reports.py"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Repo:
    def __init__(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="reports-test-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=True).stdout

    def write(self, path, text):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.dir / path).read_text(encoding="utf-8")

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD").strip()

    def run(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.dir,
                              capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout + done.stderr

    def doc(self, domain, name, body):
        self.write(f"semantics/{domain}/docs/{name}.json", json.dumps({"table": name, "body": body}) + "\n")

    def report(self, domain, round_name, names, versions=None, validated=None, failures=0, catalog="0 finding(s)"):
        """按当前文档内容写一份报告；validated 给校验过的表名（默认等于 names），None 表示照 names。"""
        folder = f"semantics/{domain}/reports/{round_name}"
        lines = ["base 0", f"versions {versions or digest(self.read('VERSIONS.json'))}"]
        for name in sorted(names):
            path = f"semantics/{domain}/docs/{name}.json"
            lines.append(f"{digest(self.read(path))}  {path}")
        self.write(f"{folder}/manifest.txt", "\n".join(lines) + "\n")
        tables = [{"table": n, "file": f"{n}.json", "failures": []} for n in (names if validated is None else validated)]
        self.write(f"{folder}/validation.json", json.dumps({
            "doc_format": "table-semantics-validation/1", "tables": tables,
            "summary": {"documents": len(tables), "tables_with_failures": failures, "tables_with_schema_errors": 0}}))
        if catalog is not None:
            self.write(f"{folder}/catalog_check.txt", f"some line\n{catalog}\n")


class ReportsTest(unittest.TestCase):
    def setUp(self):
        r = self.r = Repo()
        r.write("VERSIONS.json", '{"tool": "1"}\n')
        for n in ("a1", "a2"):
            r.doc("alpha", n, "v1")
        for n in ("b1", "b2", "b3"):
            r.doc("beta", n, "v1")
        r.report("alpha", "r1", ["a1", "a2"])
        r.report("beta", "r1", ["b1", "b2", "b3"])
        self.base = r.commit("start")
        self.old_versions = digest(r.read("VERSIONS.json"))
        # 升级：只改 VERSIONS.json
        r.write("VERSIONS.json", '{"tool": "2"}\n')
        self.upgraded = r.commit("upgrade")

    def test_upgrade_only_passes_and_stale_groups_by_domain(self):
        code, out = self.r.run("check", self.base)
        self.assertEqual(code, 0, out)
        code, out = self.r.run("stale")
        self.assertEqual(code, 1, out)
        self.assertIn("alpha：待重验 2 / 共 2", out)
        self.assertIn("beta：待重验 3 / 共 3", out)
        self.assertIn("合计：待重验 5 / 共 5", out)

    def test_report_only_mr_passes_and_counts(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"])
        self.r.commit("beta report")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 0, out)
        self.assertIn("本 MR 的报告让 3 个文档有了当前版本的报告", out)
        self.assertIn("beta：3 个", out)
        code, out = self.r.run("stale")
        self.assertIn("alpha：待重验 2 / 共 2", out)
        self.assertIn("beta：待重验 0 / 共 3", out)
        self.assertIn("合计：待重验 2 / 共 5", out)

    def test_all_revalidated_stale_green(self):
        self.r.report("alpha", "r2", ["a1", "a2"])
        self.r.report("beta", "r2", ["b1", "b2", "b3"])
        self.r.commit("both")
        code, out = self.r.run("stale")
        self.assertEqual(code, 0, out)
        self.assertIn("可以发布", out)

    def test_report_with_old_versions_fails(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"], versions=self.old_versions)
        self.r.commit("stale report")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("版本不对", out)

    def test_report_with_wrong_doc_digest_names_doc(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"])
        path = self.r.dir / "semantics/beta/reports/r2/manifest.txt"
        lines = path.read_text(encoding="utf-8").splitlines()
        i = next(i for i, line in enumerate(lines) if line.endswith("/b2.json"))
        lines[i] = ("0" if lines[i][0] != "0" else "1") + lines[i][1:]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.r.commit("bad digest")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("semantics/beta/docs/b2.json 的当前内容和报告记的指纹不一致", out)

    def test_report_listing_missing_doc_fails(self):
        self.r.report("beta", "r2", ["b1"])
        path = self.r.dir / "semantics/beta/reports/r2/manifest.txt"
        path.write_text(path.read_text(encoding="utf-8") + f"{'0' * 64}  semantics/beta/docs/gone.json\n",
                        encoding="utf-8")
        self.r.commit("missing doc")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("gone.json 仓库里没有", out)

    def test_report_with_failed_validation_fails(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"], failures=1)
        self.r.commit("failed")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("表语义校验有失败", out)

    def test_report_missing_validation_fails(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"])
        (self.r.dir / "semantics/beta/reports/r2/validation.json").unlink()
        self.r.commit("no validation")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("缺 validation.json", out)

    def test_report_with_catalog_findings_fails(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"], catalog="2 finding(s)")
        self.r.commit("findings")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("末行不是 0 finding(s)", out)

    def test_validation_not_covering_manifest_fails(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"], validated=["b1", "b2"])
        self.r.commit("partial validation")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("没有校验 manifest 里的 semantics/beta/docs/b3.json", out)

    def test_validation_without_table_list_is_not_compared(self):
        self.r.report("beta", "r2", ["b1", "b2", "b3"])
        self.r.write("semantics/beta/reports/r2/validation.json",
                     json.dumps({"summary": {"tables_with_failures": 0}}))
        self.r.commit("no table list")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 0, out)

    def test_changed_doc_needs_report(self):
        self.r.doc("alpha", "a1", "v2")
        self.r.commit("edit without report")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("a1.json：改过的文档没有当前版本下的有效本地报告", out)

    def test_changed_doc_with_report_passes(self):
        self.r.doc("alpha", "a1", "v2")
        self.r.report("alpha", "r2", ["a1"])
        self.r.commit("edit with report")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 0, out)
        self.assertIn("通过：1 个改过的文档", out)
        self.assertIn("本 MR 的报告让 1 个文档", out)

    def test_import_report_in_mr_rejected(self):
        self.r.write("semantics/alpha/reports/import/manifest.txt", "imported x\n")
        self.r.commit("import")
        code, out = self.r.run("check", self.upgraded)
        self.assertEqual(code, 1, out)
        self.assertIn("导入报告只能在建仓库时生成", out)

    def test_unknown_base_falls_back_to_all_docs(self):
        code, out = self.r.run("check", "0" * 40)
        self.assertIn("取不到", out)
        self.assertEqual(code, 1, out)  # 升级后还没有当前版本的报告


class MakeImportTest(unittest.TestCase):
    """建仓库那天导入已有本体（规范第 8 节第 2 步）：make-import 生成导入指纹，之后 check / stale 怎么看它。"""

    def setUp(self):
        r = self.r = Repo()
        r.write("VERSIONS.json", '{"tool": "1"}\n')
        r.write("semantics/.gitkeep", "")
        for n in ("a1", "a2"):
            r.doc("alpha", n, "v1")
        r.doc("beta", "b1", "v1")

    def import_all(self):
        for domain in ("alpha", "beta"):
            code, out = self.r.run("make-import", domain)
            self.assertEqual(code, 0, out)

    def test_make_import_lists_every_doc_of_the_domain_only(self):
        code, out = self.r.run("make-import", "alpha")
        self.assertEqual(code, 0, out)
        self.assertIn("（2 个文档）", out)
        lines = self.r.read("semantics/alpha/reports/import/manifest.txt").splitlines()
        self.assertEqual(lines[0], "imported 导入，未重新校验")
        self.assertEqual(lines[1], f"versions {digest(self.r.read('VERSIONS.json'))}")
        self.assertEqual([line.split()[1] for line in lines[2:]],
                         ["semantics/alpha/docs/a1.json", "semantics/alpha/docs/a2.json"])
        self.assertEqual(lines[2].split()[0], digest(self.r.read("semantics/alpha/docs/a1.json")))

    def test_make_import_without_docs_fails(self):
        code, out = self.r.run("make-import", "gamma")
        self.assertNotEqual(code, 0)
        self.assertIn("semantics/gamma/docs", out)
        self.assertFalse((self.r.dir / "semantics/gamma").exists())

    def test_import_as_first_commit_passes_and_nothing_stale(self):
        self.import_all()
        self.r.commit("import")
        code, out = self.r.run("check", "HEAD~1")
        self.assertEqual(code, 0, out)
        self.assertIn("通过：3 个改过的文档", out)
        code, out = self.r.run("stale")
        self.assertEqual(code, 0, out)
        self.assertIn("alpha：待重验 0 / 共 2", out)
        self.assertIn("全部文档都有当前版本的报告，可以发布", out)

    def test_import_after_template_commit_passes(self):
        # 先推了模板（或者 GitLab 建项目时带了一个初始提交），再提交导入：起点上还没有任何表语义文档
        docs = sorted((self.r.dir / "semantics").glob("*/docs"))
        for folder in docs:
            for doc in folder.glob("*.json"):
                doc.rename(doc.with_suffix(".keep"))
        self.r.commit("template")
        for folder in docs:
            for doc in folder.glob("*.keep"):
                doc.rename(doc.with_suffix(".json"))
        self.import_all()
        self.r.commit("import")
        code, out = self.r.run("check", "HEAD~1")
        self.assertEqual(code, 0, out)
        self.assertIn("还没有表语义文档（建仓库），导入报告放行", out)

    def test_import_after_docs_exist_rejected(self):
        self.import_all()
        self.r.commit("import")
        self.r.doc("alpha", "a3", "v1")
        self.r.run("make-import", "alpha")
        self.r.commit("second import")
        code, out = self.r.run("check", "HEAD~1")
        self.assertEqual(code, 1, out)
        self.assertIn("导入报告只能在建仓库时生成", out)

    def test_imported_doc_edited_later_needs_a_round_report(self):
        self.import_all()
        start = self.r.commit("import")
        self.r.doc("alpha", "a1", "v2")
        self.r.commit("edit")
        code, out = self.r.run("check", start)
        self.assertEqual(code, 1, out)
        self.assertIn("a1.json：改过的文档没有当前版本下的有效本地报告", out)

    def test_import_goes_stale_after_upgrade(self):
        self.import_all()
        self.r.commit("import")
        self.r.write("VERSIONS.json", '{"tool": "2"}\n')
        self.r.commit("upgrade")
        code, out = self.r.run("stale")
        self.assertEqual(code, 1, out)
        self.assertIn("合计：待重验 3 / 共 3", out)


if __name__ == "__main__":
    unittest.main()
