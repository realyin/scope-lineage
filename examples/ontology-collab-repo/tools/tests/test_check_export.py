"""check_export 的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

每个用例在临时仓库里造起点提交，再改工作区或另提交一版，用 compare_catalog / evaluate / main 判。
域名用 alpha（本域）和 beta（别的域），数据都是模拟的。
"""
import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import check_export as ce  # noqa: E402


def concept(cid, **extra):
    data = {"id": cid, "kind": "entity", "name": cid, "definition": "d",
            "attributes": [{"id": f"attr:{cid[8:]}.a", "name": "a", "type": "string"}]}
    data.update(extra)
    return data


def rep(table, cid):
    return {"table": table, "concept": cid, "kind": "core",
            "bindings": [{"column": "c1", "to": "attribute", "ref": f"attr:{cid[8:]}.a"}]}


BASE = {
    "catalog/catalog.json": {"doc_format": "x", "name": "demo"},
    "catalog/constraints.json": {"constraints": [
        {"id": "cons:one", "on": "concept:beta_thing", "expression": "e1", "rules": ["db.t_b#r1"]},
        {"id": "cons:two", "on": "concept:alpha_thing", "expression": "e2", "notes": "n2"},
    ]},
    "catalog/identifiers.json": {"identifiers": [
        {"id": "id:code", "identifies": "concept:beta_thing", "spellings": [{"column": "code"}]},
    ]},
    "catalog/concepts/alpha.json": {"concepts": [concept("concept:alpha_thing"), concept("concept:alpha_extra")]},
    "catalog/concepts/beta.json": {"concepts": [concept("concept:beta_thing")]},
    "catalog/mapping/alpha.json": {"representations": [rep("db.t_a1", "concept:alpha_thing"),
                                                      rep("db.t_a2", "concept:alpha_thing")]},
    "catalog/mapping/alpha-2.json": {"representations": [rep("db.t_a3", "concept:alpha_extra")]},
    "catalog/mapping/beta.json": {"representations": [rep("db.t_b", "concept:beta_thing")]},
}


class Repo:
    def __init__(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="ce-test-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=True).stdout

    def write(self, path, data):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def read(self, path):
        return json.loads((self.dir / path).read_text(encoding="utf-8"))

    def remove(self, path):
        (self.dir / path).unlink()

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD").strip()


class CheckExportTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        for path, data in BASE.items():
            self.r.write(path, data)
        self.base = self.r.commit("base")

    def edit(self, path, fn):
        data = self.r.read(path)
        fn(data)
        self.r.write(path, data)

    def findings(self, domain="alpha", head=None):
        return ce.compare_catalog(self.base, domain, head, root=self.r.dir)

    def kinds(self, findings):
        return [(f.path, f.entry, f.kind, f.where) for f in findings]

    def run_main(self, *args):
        out = io.StringIO()
        old = os.getcwd()
        os.chdir(self.r.dir)
        try:
            with contextlib.redirect_stdout(out):
                code = ce.main(list(args))
        finally:
            os.chdir(old)
        return code, out.getvalue()

    # ---- 别的域 / 共用文件 ----

    def test_no_change_passes(self):
        self.assertEqual(self.findings(), [])
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 0)
        self.assertIn("通过", out)

    def test_new_shared_file_lists_each_entry(self):
        self.r.write("catalog/metrics.json", {"metrics": [{"id": "metric:m1"}, {"id": "metric:m2"}]})
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/metrics.json", "metric:m1", ce.NEW_ENTRY, ""),
                                          ("catalog/metrics.json", "metric:m2", ce.NEW_ENTRY, "")])
        self.assertEqual(ce.evaluate(fs), [])
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 0)
        self.assertIn("新条目：catalog/metrics.json metric:m1（整份新建的文件）", out)

    def test_new_entry_in_existing_shared_file(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"].append({"id": "cons:three"}))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:three", ce.NEW_ENTRY, "")])
        self.assertEqual(fs[0].level, "entry")
        self.assertEqual(ce.evaluate(fs), [])

    def test_append_rule_to_existing_constraint(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"][0]["rules"].append("db.t_a1#r5"))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:one", ce.APPENDED, "rules")])
        self.assertIn("db.t_a1#r5", fs[0].detail)
        # 给 P5 用：起点上的内容和现在的内容都带着
        self.assertEqual(fs[0].before["rules"], ["db.t_b#r1"])
        self.assertEqual(fs[0].after["rules"], ["db.t_b#r1", "db.t_a1#r5"])
        self.assertEqual(ce.evaluate(fs), [])
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 0)
        self.assertIn('条目内追加：catalog/constraints.json cons:one：rules 加了 "db.t_a1#r5"', out)

    def test_first_list_field_is_append(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"][1].__setitem__("rules", ["db.t_a1#r1"]))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:two", ce.APPENDED, "rules")])
        self.assertEqual(ce.evaluate(fs), [])

    def test_append_spelling_to_identifier(self):
        self.edit("catalog/identifiers.json",
                  lambda d: d["identifiers"][0]["spellings"].append({"column": "code_no", "table": "db.t_a1"}))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/identifiers.json", "id:code", ce.APPENDED, "spellings")])
        self.assertEqual(ce.evaluate(fs), [])

    def test_append_attribute_to_other_domain_concept(self):
        self.edit("catalog/concepts/beta.json",
                  lambda d: d["concepts"][0]["attributes"].append({"id": "attr:beta_thing.b", "name": "b"}))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/concepts/beta.json", "concept:beta_thing", ce.APPENDED, "attributes")])
        self.assertIn("id=attr:beta_thing.b", fs[0].detail)
        self.assertEqual(ce.evaluate(fs), [])

    def test_new_scalar_field_on_existing_entry_is_change(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"][0].__setitem__("notes", "补一句"))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:one", ce.CHANGED, "notes")])
        self.assertEqual(ce.evaluate(fs), fs)
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 1)
        self.assertIn("改了：catalog/constraints.json cons:one：notes 新写了", out)

    def test_new_scalar_field_on_matched_sub_item_is_change(self):
        self.edit("catalog/concepts/beta.json", lambda d: d["concepts"][0]["attributes"][0].__setitem__("unit", "元"))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/concepts/beta.json", "concept:beta_thing", ce.CHANGED,
                                           "attributes[id=attr:beta_thing.a].unit")])
        self.assertEqual(ce.evaluate(fs), fs)

    def test_value_changed(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"][1].__setitem__("notes", "n2 改"))
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:two", ce.CHANGED, "notes")])
        self.assertEqual(ce.evaluate(fs), fs)

    def test_other_domain_entry_and_file_gone(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"].pop(0))
        self.r.remove("catalog/mapping/beta.json")
        fs = self.findings()
        self.assertEqual(self.kinds(fs), [("catalog/constraints.json", "cons:one", ce.MISSING, ""),
                                          ("catalog/mapping/beta.json", "", ce.MISSING, "")])
        # 别的域的东西不认 removed 声明
        self.assertEqual(len(ce.evaluate(fs, {"cons:one": "x", "catalog/mapping/beta.json": "x"})), 2)

    # ---- 本域 ----

    def test_own_change_listed_not_blocked(self):
        self.edit("catalog/concepts/alpha.json", lambda d: d["concepts"][0].__setitem__("definition", "新定义"))
        self.edit("catalog/mapping/alpha.json", lambda d: d["representations"][0]["bindings"].pop())
        fs = self.findings()
        self.assertTrue(all(f.own for f in fs))
        self.assertEqual({f.kind for f in fs}, {ce.CHANGED, ce.MISSING})
        self.assertEqual(ce.evaluate(fs), [])
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 0)
        self.assertIn("本域：改了 2 处（含条目里去掉的 1 处）", out)

    def own_removals(self):
        self.edit("catalog/concepts/alpha.json", lambda d: d["concepts"].pop(1))       # 删条目
        self.r.remove("catalog/mapping/alpha-2.json")                                   # 删整个文件
        self.edit("catalog/mapping/alpha.json", lambda d: d["representations"].pop(1))  # 删对应关系里的一张表

    def test_own_removals_reported(self):
        self.own_removals()
        fs = self.findings()
        bad = ce.evaluate(fs)
        self.assertEqual(sorted((f.path, f.entry, f.level) for f in bad), [
            ("catalog/concepts/alpha.json", "concept:alpha_extra", "entry"),
            ("catalog/mapping/alpha-2.json", "", "file"),
            ("catalog/mapping/alpha.json", "db.t_a2", "entry"),
        ])
        code, out = self.run_main(self.base, "alpha")
        self.assertEqual(code, 1)
        self.assertIn("本域 3 处不见了没有声明", out)

    def test_own_removals_declared(self):
        self.own_removals()
        changes = self.r.dir / "semantics/alpha/changes/r9.md"
        changes.parent.mkdir(parents=True)
        changes.write_text("# r9\n\n- concept:alpha_extra removed: 并进 alpha_thing\n"
                           "- `catalog/mapping/alpha-2.json` removed: 那组表下线\n"
                           "db.t_a2 removed：表停更\n", encoding="utf-8")
        code, out = self.run_main(self.base, "alpha", "--changes", "semantics/alpha/changes/r9.md")
        self.assertEqual(code, 0, out)
        self.assertIn("不见了：catalog/concepts/alpha.json concept:alpha_extra（已声明：并进 alpha_thing）", out)
        self.assertIn("不见了：catalog/mapping/alpha-2.json（整个文件）（已声明：那组表下线）", out)
        self.assertIn("已声明 3，没声明 0", out)

    def test_declaration_with_wrong_id_still_reported(self):
        self.edit("catalog/concepts/alpha.json", lambda d: d["concepts"].pop(1))
        fs = self.findings()
        self.assertEqual(len(ce.evaluate(fs, {"concept:alpha_extar": "拼错了"})), 1)
        self.assertEqual(len(ce.evaluate(fs, {"catalog/concepts/alpha.json": "写成了文件"})), 1)
        self.assertEqual(ce.evaluate(fs, {"concept:alpha_extra": "对"}), [])

    def test_read_declarations(self):
        text = ("- concept:x removed: 理由一\n"
                "* `db.t` removed：理由二\n"
                "concept:y removed:\n"           # 没写理由，不算
                "concept:z 已删除 removed 没冒号\n")
        self.assertEqual(ce.read_declarations(text), {"concept:x": "理由一", "db.t": "理由二"})

    # ---- 命令行 ----

    def test_head_option_compares_commit_not_worktree(self):
        self.edit("catalog/constraints.json", lambda d: d["constraints"][0].__setitem__("notes", "x"))
        head = self.r.commit("bad")
        self.r.git("checkout", "-q", self.base)
        self.assertEqual(self.findings(), [])
        code, _ = self.run_main(self.base, "alpha", "--head", head)
        self.assertEqual(code, 1)

    def test_missing_changes_file_means_no_declarations(self):
        self.r.remove("catalog/mapping/alpha-2.json")
        code, out = self.run_main(self.base, "alpha", "--changes", "semantics/alpha/changes/none.md")
        self.assertEqual(code, 1)
        self.assertIn("没有 changes 文件", out)


if __name__ == "__main__":
    unittest.main()
