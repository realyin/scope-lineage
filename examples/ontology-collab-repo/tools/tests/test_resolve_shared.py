"""resolve_shared.py 的单元测试：python3 -m unittest discover -s tools/tests（只用标准库）。

每个用例在临时仓库里造「起点」「main 先合进去的一版」「本分支的一版」，把本分支变基到 main 上制造冲突，
再跑脚本，看它合上了还是原样留着冲突并说明原因。数据全是模拟的，名字是通用的。
"""
import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = TOOLS / "resolve_shared.py"
sys.path.insert(0, str(TOOLS))
from resolve_shared import Refuse, resolve  # noqa: E402

PATH = "catalog/constraints.json"


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def entry(id_, rules, **extra):
    return {"id": id_, "kind": "business_rule", "on": "concept:thing_a", "rules": list(rules), **extra}


BASE = {"constraints": [
    entry("cons:a_one", ["t_a#r1"]),
    entry("cons:a_two", ["t_a#r2"], notes="说明"),
]}


class Repo:
    def __init__(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="resolve-test-"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.test")

    def git(self, *args, check=True):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=check).stdout

    def write(self, data, path=PATH):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dump(data), encoding="utf-8")

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD").strip()

    def read(self, path=PATH):
        return (self.dir / path).read_text(encoding="utf-8")

    def run_script(self):
        return subprocess.run([sys.executable, str(SCRIPT)], cwd=self.dir, capture_output=True, text=True)


class RebaseTest(unittest.TestCase):
    """端到端：真的变基出冲突，再跑脚本。"""

    def setUp(self):
        self.r = Repo()
        # 脚本合完要调用同目录的 normalize_json.py：把模板里的拷进临时仓库
        tools = self.r.dir / "tools"
        tools.mkdir()
        for name in ("resolve_shared.py", "normalize_json.py"):
            (tools / name).write_text((TOOLS / name).read_text(encoding="utf-8"), encoding="utf-8")
        self.r.write(BASE)
        self.base = self.r.commit("base")

    def rebase(self, main_data, branch_data):
        self.r.git("checkout", "-q", "-b", "feature", self.base)
        self.r.write(branch_data)
        self.r.commit("branch")
        self.r.git("checkout", "-q", "main")
        self.r.write(main_data)
        self.r.commit("main")
        self.r.git("checkout", "-q", "feature")
        done = subprocess.run(["git", "rebase", "main"], cwd=self.r.dir, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0, "应当在冲突上停下")
        self.assertIn(PATH, self.r.git("diff", "--name-only", "--diff-filter=U"))
        return subprocess.run([sys.executable, "tools/resolve_shared.py"], cwd=self.r.dir,
                              capture_output=True, text=True)

    def test_both_append_at_end(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"] += [entry("cons:c_new", ["t_c#r1"]), entry("cons:c_more", ["t_c#r2"])]
        done = self.rebase(main_data, branch_data)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main 3 条 + 本轮新增 2 条 = 结果 5 条", done.stdout)
        result = json.loads(self.r.read())
        self.assertEqual([c["id"] for c in result["constraints"]],
                         ["cons:a_one", "cons:a_two", "cons:b_new", "cons:c_new", "cons:c_more"])
        self.assertEqual(self.r.read(), dump(result))  # normalize_json 格式
        self.assertEqual(self.r.git("diff", "--name-only", "--diff-filter=U").strip(), "")  # 已 git add
        self.assertIn(PATH, self.r.git("diff", "--cached", "--name-only"))

    def test_append_list_element_inside_entry(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"][0]["rules"].append("t_b#r5")
        main_data["constraints"][0]["notes"] = "main 补的说明"
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"][0]["rules"].append("t_c#r7")
        branch_data["constraints"].append(entry("cons:c_new", ["t_c#r1"]))
        done = self.rebase(main_data, branch_data)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main 2 条 + 本轮新增 1 条 = 结果 3 条", done.stdout)
        self.assertIn("条目内追加 1 个列表元素", done.stdout)
        result = json.loads(self.r.read())
        first = result["constraints"][0]
        self.assertEqual(first["rules"], ["t_a#r1", "t_b#r5", "t_c#r7"])
        self.assertEqual(first["notes"], "main 补的说明")

    def assert_refused(self, main_data, branch_data, reason):
        done = self.rebase(main_data, branch_data)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("没有自动合", done.stdout)
        self.assertIn(reason, done.stdout)
        self.assertIn("<<<<<<<", self.r.read())  # 冲突原样留着
        self.assertIn(PATH, self.r.git("diff", "--name-only", "--diff-filter=U"))

    def test_refuse_same_new_id_different_content(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:shared_new", ["t_b#r1"]))
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"].append(entry("cons:shared_new", ["t_c#r1"]))
        self.assert_refused(main_data, branch_data, "同一个新条目两边都加了但内容不同")

    def test_refuse_branch_deleted_main_entry(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        branch_data = copy.deepcopy(BASE)
        del branch_data["constraints"][1]
        branch_data["constraints"].append(entry("cons:c_new", ["t_c#r1"]))
        self.assert_refused(main_data, branch_data, "本分支删了起点已有的元素")

    def test_refuse_branch_changed_existing_value(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"][1]["notes"] = "改过的说明"
        branch_data["constraints"].append(entry("cons:c_new", ["t_c#r1"]))
        self.assert_refused(main_data, branch_data, "本分支改了起点已有的值")

    def test_refuse_branch_added_scalar_field_to_existing_entry(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"][0]["notes"] = "本分支补的说明"
        branch_data["constraints"].append(entry("cons:c_new", ["t_c#r1"]))
        self.assert_refused(main_data, branch_data, "在已有条目上新加了字段")


class MultiCommitRebaseTest(unittest.TestCase):
    """一轮有两个提交：后一个提交改本轮前一个提交新建的条目（例如审后修改给新 id 改名）。"""

    setUp = RebaseTest.setUp

    def replay(self, main_data, first, second):
        self.r.git("checkout", "-q", "-b", "feature", self.base)
        self.r.write(first)
        self.r.commit("round v1")
        self.r.write(second)
        self.r.commit("after review")
        self.r.git("checkout", "-q", "main")
        self.r.write(main_data)
        self.r.commit("main")
        self.r.git("checkout", "-q", "feature")
        outputs = []
        done = subprocess.run(["git", "rebase", "main"], cwd=self.r.dir, capture_output=True, text=True)
        while done.returncode != 0:
            script = subprocess.run([sys.executable, "tools/resolve_shared.py"], cwd=self.r.dir,
                                    capture_output=True, text=True)
            outputs.append(script)
            if script.returncode != 0:
                return outputs
            done = subprocess.run(["git", "-c", "core.editor=true", "rebase", "--continue"], cwd=self.r.dir,
                                  capture_output=True, text=True)
        return outputs

    def test_later_commit_renames_entry_this_round_created(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        first = copy.deepcopy(BASE)
        first["constraints"] += [entry("cons:c_generic", ["t_c#r1"]), entry("cons:c_keep", ["t_c#r2"])]
        second = copy.deepcopy(BASE)
        second["constraints"] += [entry("cons:c_specific", ["t_c#r1"]), entry("cons:c_keep", ["t_c#r2"], notes="补的说明"),
                                  entry("cons:c_more", ["t_c#r3"])]
        outputs = self.replay(main_data, first, second)
        self.assertEqual(len(outputs), 2, [o.stdout for o in outputs])  # 两个提交都停在冲突上
        for o in outputs:
            self.assertEqual(o.returncode, 0, o.stdout + o.stderr)
        self.assertIn("本轮前面的提交新建的条目", outputs[1].stdout)
        result = json.loads(self.r.read())
        self.assertEqual(sorted(c["id"] for c in result["constraints"]),
                         ["cons:a_one", "cons:a_two", "cons:b_new", "cons:c_keep", "cons:c_more", "cons:c_specific"])
        keep = next(c for c in result["constraints"] if c["id"] == "cons:c_keep")
        self.assertEqual(keep.get("notes"), "补的说明")

    def test_later_commit_still_cannot_change_main_entry(self):
        main_data = copy.deepcopy(BASE)
        main_data["constraints"].append(entry("cons:b_new", ["t_b#r1"]))
        first = copy.deepcopy(BASE)
        first["constraints"].append(entry("cons:c_generic", ["t_c#r1"]))
        second = copy.deepcopy(BASE)
        second["constraints"][1]["notes"] = "改过的说明"
        second["constraints"] += [entry("cons:c_specific", ["t_c#r1"]), entry("cons:c_more", ["t_c#r3"])]
        outputs = self.replay(main_data, first, second)
        self.assertEqual(outputs[-1].returncode, 1, outputs[-1].stdout)
        self.assertIn("本分支改了起点已有的值", outputs[-1].stdout)


class ResolveTest(unittest.TestCase):
    """不经 git，直接测三方合并的边角情况。"""

    def test_main_deleted_entry_branch_appended_to(self):
        main_data = {"constraints": [BASE["constraints"][1]]}
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"][0]["rules"].append("t_c#r7")
        with self.assertRaisesRegex(Refuse, "main 删了本分支追加过的条目"):
            resolve(BASE, main_data, branch_data)

    def test_main_deleted_entry_branch_untouched_follows_main(self):
        main_data = {"constraints": [BASE["constraints"][1]]}
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"].append(entry("cons:c_new", ["t_c#r1"]))
        result, _ = resolve(BASE, main_data, branch_data)
        self.assertEqual([c["id"] for c in result["constraints"]], ["cons:a_two", "cons:c_new"])

    def test_same_new_entry_identical_kept_once(self):
        new = entry("cons:shared_new", ["t_b#r1"])
        main_data = {"constraints": BASE["constraints"] + [new]}
        branch_data = {"constraints": BASE["constraints"] + [new]}
        result, merger = resolve(BASE, main_data, branch_data)
        self.assertEqual(len(result["constraints"]), 3)
        self.assertEqual(merger.added, 0)

    def test_spellings_paired_by_same_keys_as_check_export(self):
        base = {"identifiers": [{"id": "id:x", "spellings": [{"column": "x_code"}]}]}
        main_data = copy.deepcopy(base)
        main_data["identifiers"][0]["spellings"].append({"column": "x_no", "table": "t_b"})
        branch_data = copy.deepcopy(base)
        branch_data["identifiers"][0]["spellings"].append({"column": "x_id", "table": "t_c"})
        result, merger = resolve(base, main_data, branch_data)
        self.assertEqual(result["identifiers"][0]["spellings"],
                         [{"column": "x_code"}, {"column": "x_no", "table": "t_b"}, {"column": "x_id", "table": "t_c"}])
        self.assertEqual(merger.appended, 1)

    def test_new_list_field_on_existing_entry_is_append(self):
        branch_data = copy.deepcopy(BASE)
        branch_data["constraints"][0]["evidence"] = ["t_c.col_x"]
        result, merger = resolve(BASE, copy.deepcopy(BASE), branch_data)
        self.assertEqual(result["constraints"][0]["evidence"], ["t_c.col_x"])
        self.assertEqual(merger.new_fields, 1)

    def test_new_scalar_field_on_existing_entry_refused(self):
        for name, value in (("notes", "补的说明"), ("predicate", {"column": "c", "op": "=", "value": "N"})):
            branch_data = copy.deepcopy(BASE)
            branch_data["constraints"][0][name] = value
            with self.assertRaisesRegex(Refuse, "本分支改了起点已有的东西.*" + name):
                resolve(BASE, copy.deepcopy(BASE), branch_data)


if __name__ == "__main__":
    unittest.main()
