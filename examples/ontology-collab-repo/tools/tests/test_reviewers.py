"""reviewers 的相关域和 approval_check 用它判组的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

域名用 alpha、beta，人名用 u_*，表名用 db.t_*，数据都是模拟的。
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import approval_check  # noqa: E402
import reviewers as rv  # noqa: E402

TABLES = {"db.t_a": "alpha", "db.t_b": "beta", "db.t_b_more": "beta"}
CONCEPTS = {"concept:alpha_thing": "alpha", "concept:beta_thing": "beta", "concept:beta.dotted": "beta"}

OWNERS = {
    "domains": {"alpha": {"owners": ["u_a"], "backup": ["u_k2"]},
                "beta": {"owners": ["u_b"], "backup": ["u_b2"]}},
    "kernel": ["u_a", "u_k2"],
    "tables": {"db.t_a": "alpha", "db.t_b": "beta"},
}


def concept(cid):
    return {"id": cid, "kind": "entity", "name": cid,
            "attributes": [{"id": f"attr:{cid[8:]}.x", "name": "x"}]}


BASE = {
    "owners.json": OWNERS,
    "catalog/catalog.json": {"name": "demo"},
    "catalog/concepts/alpha.json": {"concepts": [concept("concept:alpha_thing")]},
    "catalog/concepts/beta.json": {"concepts": [concept("concept:beta_thing")]},
    "catalog/constraints.json": {"constraints": [
        {"id": "cons:alpha_rule", "on": "concept:alpha_thing", "rules": ["db.t_a#r1"], "evidence": ["db.t_a"]},
        {"id": "cons:beta_rule", "on": "concept:beta_thing", "rules": ["db.t_b#r1"], "evidence": ["db.t_b"]},
        {"id": "cons:plain", "expression": "nothing that names a table", "rules": []},
    ]},
    "catalog/identifiers.json": {"identifiers": [
        {"id": "id:beta_code", "spellings": [{"column": "code"}], "evidence": ["db.t_b.code"]},
    ]},
    "catalog/metrics.json": {"metrics": [
        {"id": "metric:beta_sum", "measure": "attr:beta_thing.x", "dimensions": []},
    ]},
}


class RelatedDomainsTest(unittest.TestCase):
    def rd(self, content):
        return rv.related_domains(content, TABLES, CONCEPTS)

    def test_table(self):
        self.assertEqual(self.rd({"evidence": ["db.t_b"]}), {"beta"})

    def test_table_column_and_rule(self):
        self.assertEqual(self.rd({"evidence": ["db.t_a.col1"]}), {"alpha"})
        self.assertEqual(self.rd({"rules": ["db.t_b#r7"]}), {"beta"})
        self.assertEqual(self.rd({"spellings": [{"table": "db.t_b_more", "column": "c"}]}), {"beta"})

    def test_concept(self):
        self.assertEqual(self.rd({"on": "concept:alpha_thing"}), {"alpha"})

    def test_attr(self):
        self.assertEqual(self.rd({"measure": "attr:beta_thing.x"}), {"beta"})
        self.assertEqual(self.rd({"measure": "attr:beta.dotted.x"}), {"beta"})

    def test_several_domains(self):
        self.assertEqual(self.rd({"on": "concept:alpha_thing", "evidence": ["db.t_b.c"]}), {"alpha", "beta"})

    def test_nothing_found(self):
        # 只是以表名开头的一句话、没登记的表、没有的概念：都不算
        self.assertEqual(self.rd({"notes": "db.t_b 的说明", "evidence": ["db.t_other.c"],
                                  "on": "concept:unknown", "x": "attr:unknown.y", "n": 3}), set())

    def test_prefix_is_not_a_table(self):
        self.assertEqual(self.rd({"evidence": ["db.t_bx.c", "db"]}), set())


class Repo:
    def __init__(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="rv-test-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=True).stdout

    def write(self, path, data):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD").strip()

    def edit(self, path, fn):
        data = json.loads((self.dir / path).read_text(encoding="utf-8"))
        fn(data)
        self.write(path, data)


def find(items, eid):
    return next(x for x in items if x["id"] == eid)


class ReviewGroupsTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        for path, data in BASE.items():
            self.r.write(path, data)
        self.base = self.r.commit("base")
        self.r.git("checkout", "-q", "-b", "onto/alpha/r1")

    def groups(self, owners=None):
        return rv.review_groups(self.base, "HEAD", owners, root=self.r.dir)

    def test_append_to_other_domain_entry_uses_start_content(self):
        # alpha 的作者往 beta 的约束上加本域的规则号：beta 要批，名下只有这一条
        self.r.edit("catalog/constraints.json",
                    lambda d: find(d["constraints"], "cons:beta_rule")["rules"].append("db.t_a#r9"))
        self.r.commit()
        g = self.groups()
        self.assertEqual(set(g), {"kernel", "beta"})
        self.assertEqual(g["beta"]["entries"], ["条目内追加：catalog/constraints.json cons:beta_rule"])
        self.assertEqual(g["beta"]["files"], [])
        self.assertEqual(g["kernel"]["files"], ["catalog/constraints.json"])

    def test_append_judged_by_start_not_by_what_was_added(self):
        # 起点上扫不出域的条目，加进来的值指着 beta：仍只归总负责人组
        self.r.edit("catalog/constraints.json",
                    lambda d: find(d["constraints"], "cons:plain")["rules"].append("db.t_b#r2"))
        self.r.commit()
        g = self.groups()
        self.assertEqual(set(g), {"kernel"})
        self.assertEqual(g["kernel"]["entries"], ["条目内追加：catalog/constraints.json cons:plain（扫不出域）"])

    def test_new_entries_four_sources(self):
        def add(d):
            d["constraints"] += [
                {"id": "cons:by_table", "evidence": ["db.t_b"]},
                {"id": "cons:by_rule", "rules": ["db.t_b#r3"]},
                {"id": "cons:by_concept", "on": "concept:alpha_thing"},
                {"id": "cons:nothing", "expression": "free text"},
            ]
        self.r.edit("catalog/constraints.json", add)
        self.r.edit("catalog/metrics.json",
                    lambda d: d["metrics"].append({"id": "metric:by_attr", "measure": "attr:beta_thing.x"}))
        self.r.commit()
        g = self.groups()
        self.assertEqual(set(g), {"kernel", "alpha", "beta"})
        self.assertEqual(sorted(g["beta"]["entries"]), [
            "新条目：catalog/constraints.json cons:by_rule",
            "新条目：catalog/constraints.json cons:by_table",
            "新条目：catalog/metrics.json metric:by_attr",
        ])
        self.assertEqual(g["alpha"]["entries"], ["新条目：catalog/constraints.json cons:by_concept"])
        self.assertEqual(g["kernel"]["entries"], ["新条目：catalog/constraints.json cons:nothing（扫不出域）"])

    def test_concept_created_in_this_mr_counts(self):
        self.r.edit("catalog/concepts/beta.json", lambda d: d["concepts"].append(concept("concept:beta_new")))
        self.r.edit("catalog/constraints.json",
                    lambda d: d["constraints"].append({"id": "cons:new", "on": "concept:beta_new"}))
        self.r.commit()
        g = self.groups()
        self.assertEqual(g["beta"]["files"], ["catalog/concepts/beta.json"])
        self.assertEqual(g["beta"]["entries"], ["新条目：catalog/constraints.json cons:new"])

    def test_whole_new_shared_file(self):
        self.r.write("catalog/relations.json", {"relations": [
            {"id": "rel:ab", "from": "concept:alpha_thing", "to": "concept:beta_thing"}]})
        self.r.commit()
        g = self.groups()
        self.assertEqual(g["alpha"]["entries"], ["新条目：catalog/relations.json rel:ab"])
        self.assertEqual(g["beta"]["entries"], ["新条目：catalog/relations.json rel:ab"])

    def test_domain_file_change_does_not_scan_entries(self):
        # 域自己的文件照文件分组，不扫条目
        self.r.edit("catalog/concepts/alpha.json",
                    lambda d: d["concepts"][0].setdefault("identifiers", []).append("db.t_b.code"))
        self.r.commit()
        g = self.groups()
        self.assertEqual(set(g), {"kernel", "alpha"})

    def test_moved_doc_counts_for_both_domains(self):
        # 表换域只挪表语义文档：git 默认把它当改名，只给新路径；原域也要批
        doc = {"table": "db.t_b", "columns": [{"name": "c", "comment": "一列的说明"}]}
        self.r.git("checkout", "-q", "main")
        self.r.write("semantics/beta/docs/db.t_b.json", doc)
        self.base = self.r.commit("doc")
        self.r.git("checkout", "-q", "-b", "tools/move-t_b")
        (self.r.dir / "semantics/beta/docs/db.t_b.json").unlink()
        self.r.write("semantics/alpha/docs/db.t_b.json", doc)
        self.r.commit("move")
        changed = rv.changed_files(self.base, "HEAD", root=self.r.dir)
        self.assertIn("semantics/beta/docs/db.t_b.json", changed)
        self.assertIn("semantics/alpha/docs/db.t_b.json", changed)
        self.assertEqual(set(self.groups()), {"kernel", "alpha", "beta"})

    def test_gate_sees_check_file_moved_out(self):
        # 把 tools/ 下的文件挪出去：关口也要看到 tools/ 被改了
        self.r.git("checkout", "-q", "main")
        self.r.write("tools/gate.py", {"x": 1})
        self.base = self.r.commit("tools")
        self.r.git("checkout", "-q", "-b", "onto/alpha/r2")
        (self.r.dir / "notes").mkdir()
        self.r.git("mv", "tools/gate.py", "notes/gate.py")
        head = self.r.commit("move tool")
        old = os.getcwd()
        os.chdir(self.r.dir)  # approval_check 在克隆根目录里跑
        try:
            changed = approval_check.changed_files(self.base, head)
        finally:
            os.chdir(old)
        self.assertIn("tools/gate.py", changed)

    def test_owners_come_from_start(self):
        # 分支上改 owners.json 把 beta 的表挪给 alpha：不影响结果
        self.r.edit("owners.json", lambda d: d["tables"].update({"db.t_b": "alpha"}))
        self.r.edit("catalog/identifiers.json",
                    lambda d: d["identifiers"][0]["spellings"].append({"column": "code2"}))
        self.r.commit()
        self.assertEqual(self.groups()["beta"]["entries"], ["条目内追加：catalog/identifiers.json id:beta_code"])

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(TOOLS / "reviewers.py"), *args], cwd=self.r.dir,
                              capture_output=True, text=True)

    def test_cli_author_is_only_person_of_related_domain(self):
        owners = json.loads(json.dumps(OWNERS))
        owners["domains"]["beta"]["backup"] = []
        self.r.git("checkout", "-q", "main")
        self.r.write("owners.json", owners)
        self.base = self.r.commit("beta has one person")
        self.r.git("checkout", "-q", "-b", "onto/alpha/r2")
        self.r.edit("catalog/constraints.json",
                    lambda d: find(d["constraints"], "cons:beta_rule")["rules"].append("db.t_a#r9"))
        self.r.commit()
        done = self.run_cli(self.base, "--author", "u_b")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("- 域 beta：（没有人能批）", done.stdout)
        self.assertIn("条目内追加：catalog/constraints.json cons:beta_rule", done.stdout)
        self.assertIn("去掉作者 u_b 后这一组没人能批", done.stdout)

    def test_cli_lists_entries_under_group(self):
        self.r.edit("catalog/constraints.json",
                    lambda d: find(d["constraints"], "cons:beta_rule")["rules"].append("db.t_a#r9"))
        self.r.commit()
        done = self.run_cli(self.base, "--author", "u_a")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("- 总负责人 / 总备份人：u_k2", done.stdout)
        self.assertIn("- 域 beta：u_b 或 u_b2", done.stdout)
        beta_part = done.stdout.split("- 域 beta")[1]
        self.assertIn("条目内追加：catalog/constraints.json cons:beta_rule", beta_part)


class GateUsesSameGroupsTest(unittest.TestCase):
    """approval_check.evaluate：缺相关域的批准就不通过。"""

    def setUp(self):
        self.r = Repo()
        for path, data in BASE.items():
            self.r.write(path, data)
        self.base = self.r.commit("base")
        self.r.git("checkout", "-q", "-b", "onto/alpha/r1")
        self.r.edit("catalog/constraints.json",
                    lambda d: find(d["constraints"], "cons:beta_rule")["rules"].append("db.t_a#r9"))
        self.head = self.r.commit()
        self.cwd = os.getcwd()
        os.chdir(self.r.dir)
        self.addCleanup(os.chdir, self.cwd)

    def evaluate(self, approvers):
        mr = {"author": {"username": "u_a"}}
        versions = [{"id": 1, "created_at": "2026-01-01T00:00:00Z",
                     "base_commit_sha": self.base, "head_commit_sha": self.head}]
        times = {u: "2026-01-02T00:00:00Z" for u in approvers}
        out = []
        ok, _, files = approval_check.evaluate(mr, versions, set(approvers), times, OWNERS, rv, out)
        return ok, "\n".join(out), files

    def test_kernel_only_is_not_enough(self):
        ok, out, files = self.evaluate({"u_k2"})
        self.assertFalse(ok)
        self.assertIn("不通过：域 beta 缺有效批准（可批的人：u_b、u_b2）", out)
        self.assertIn("因为 条目内追加：catalog/constraints.json cons:beta_rule", out)
        self.assertEqual(files, ["catalog/constraints.json"])

    def test_with_related_domain_approval(self):
        ok, out, _ = self.evaluate({"u_k2", "u_b2"})
        self.assertTrue(ok, out)
        self.assertIn("通过：域 beta（u_b2）", out)

    def test_author_approval_does_not_count(self):
        ok, out, _ = self.evaluate({"u_a", "u_b"})
        self.assertFalse(ok)
        self.assertIn("u_a：作者本人，不算", out)
        self.assertIn("不通过：总负责人组 缺有效批准", out)


if __name__ == "__main__":
    unittest.main()
