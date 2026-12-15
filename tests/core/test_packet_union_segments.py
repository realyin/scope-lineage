"""4.1's steps cell for a UNION column: branch by branch, not "computing steps only".

``计算步骤`` over a long chain drops the pass-throughs. In a UNION column a branch that
only projects a column is all pass-throughs, so it vanished and the cell read as if
every row held the constant another branch writes (「计算步骤：常量 ''（略去 6 个直接投影 /
合并步骤…）」 for a column two of whose three branches read a column). The packet now
keeps where each branch's steps are (``producers[].union_segments``, cut from the
contract's scopes, never from the words) and the cell says each branch.
"""

from __future__ import annotations

from scope_lineage.contract.lineage import to_lineage_dict
from scope_lineage.scope.scope_builder import parse_scope_lineage
from scope_lineage.semantics.packet import build_packets
from scope_lineage.semantics.packet_facts import _segments_over_steps, step_text
from scope_lineage.semantics.packet_markdown import STEPS_CELL_LIMIT, _steps
from scope_lineage.semantics.packet_meaning import literal_outputs, union_segments

LONG = "k" * 60  # makes a projection's words long enough to push a chain over the limit


def step(scope: str, kind: str, text: str, expression: str | None = None, label: str | None = None) -> dict:
    is_end = scope.rsplit(":", 1)[-1].startswith("b") and scope.startswith("union:")
    return {"scope_id": scope, "step_type": kind, "text": text, "expression": expression,
            "branch": {"index": 1, "label": label} if is_end else None}


def project(scope: str, column: str, label: str | None = None) -> dict:
    return step(scope, "direct_projection", f"直接投影自 {column}", column, label)


def constant(scope: str, value: str = "''") -> dict:
    return step(scope, "constant", f"常量 {value}", value)


def merge(scope: str, n: int) -> dict:
    return step(scope, "union", f"合并 {n} 个分支（来自 {scope}:b01…）")


def three_branches() -> list[dict]:
    """b01 reads a column, b02 writes '', b03 passes a subquery's column on."""
    return [
        project("subq:p", f"ods.a.x{LONG}"), project("union:main:b01", f"subq:p.x{LONG}", "ods.a"),
        constant("union:main:b02"),
        project("subq:q", f"ods.c.y{LONG}"), project("union:main:b03", f"subq:q.y{LONG}", "subq:q"),
        merge("union:main", 3), merge("ROOT", 1),
    ]


def producer(derivation: list[dict]) -> dict:
    steps = [text for text in map(step_text, derivation) if text]
    return {"steps": steps, "union_segments": _segments_over_steps(derivation)}


# ------------------------------------------------------------------ where the cut goes


def test_three_branches_cut_into_three_segments_with_their_labels() -> None:
    assert union_segments(three_branches()) == [
        {"branch": "union:main:b01", "label": "ods.a", "from": 0, "to": 2},
        {"branch": "union:main:b02", "from": 2, "to": 3},
        {"branch": "union:main:b03", "label": "subq:q", "from": 3, "to": 5},
    ]


def test_projections_above_the_union_still_cut() -> None:
    """``SELECT v FROM (… UNION …) t``: the column is DIRECT, the symptom the same."""
    derivation = three_branches() + [project("ROOT", "subq:t.v")]
    assert [segment["branch"] for segment in union_segments(derivation)] == [
        "union:main:b01", "union:main:b02", "union:main:b03"]


def test_a_computation_above_the_union_is_not_cut() -> None:
    derivation = three_branches() + [step("ROOT", "case_when", "CASE …", "CASE WHEN v = '' THEN 'x' END")]
    assert union_segments(derivation) == []


def test_a_branch_read_twice_is_not_cut() -> None:
    derivation = [project("union:main:b01", "ods.a.x"), constant("union:main:b02"),
                  project("union:main:b01", "ods.a.z"), merge("union:main", 2)]
    assert union_segments(derivation) == []


def test_a_step_between_the_last_branch_and_its_union_is_not_cut() -> None:
    derivation = [project("union:main:b01", "ods.a.x"), constant("union:main:b02"),
                  project("subq:z", "ods.z.z"), merge("union:main", 2)]
    assert union_segments(derivation) == []


def test_two_unions_side_by_side_are_not_cut() -> None:
    derivation = [project("union:t2:b01", "ods.a.x"), constant("union:t2:b02"), merge("union:t2", 2),
                  project("union:t3:b01", "ods.b.x"), constant("union:t3:b02"), merge("union:t3", 2),
                  step("ROOT", "expression", "表达式 concat(…)", "concat(a, b)")]
    assert union_segments(derivation) == []


def nested(inner_reads: bool = True, above_inner: dict | None = None) -> list[dict]:
    """Outer b01 holds an inner union of five branches: one reads a column (or not),
    four write NULL; outer b02 writes NULL."""
    inner = [project("union:b:b01", f"ods.f.face{LONG * 3}") if inner_reads else constant("union:b:b01", "NULL")]
    inner += [constant(f"union:b:b0{index}", "NULL") for index in range(2, 6)]
    inner += [merge("union:b", 5), merge("subq:b", 1)]
    if above_inner:
        inner.append(above_inner)
    return inner + [project("union:main:b01", f"subq:b.face{LONG}"), constant("union:main:b02", "NULL"),
                    merge("union:main", 2), merge("ROOT", 1)]


def test_of_an_inner_and_an_outer_union_the_outer_one_cuts_and_the_inner_one_nests() -> None:
    [first, second] = union_segments(nested())
    assert (first["branch"], first["from"], first["to"]) == ("union:main:b01", 0, 8)
    assert (second["branch"], second["from"], second["to"]) == ("union:main:b02", 8, 9)
    assert [part["branch"] for part in first["segments"]] == [f"union:b:b0{i}" for i in range(1, 6)]
    assert first["segments"][0]["from"] == 0 and first["segments"][-1]["to"] == 5


def test_an_inner_union_with_a_computation_above_it_does_not_nest() -> None:
    derivation = nested(above_inner=step("subq:c", "case_when", "CASE …", "CASE WHEN 1 = 1 THEN 'y' END"))
    [first, _second] = union_segments(derivation)
    assert "segments" not in first


def test_a_branch_ending_in_a_computation_does_not_nest() -> None:
    """Outer b02 is a CASE over an inner union and another input (a join partner's
    column): cut inside it, that input's steps would fall into the inner first branch."""
    derivation = [project("union:main:b01", "ods.a.d"),
                  project("subq:p", "ods.p.plan_date"),
                  project("union:s1:b01", "ods.s.stmt_date"), project("union:s1:b02", "ods.h.stmt_date"),
                  merge("union:s1", 2), merge("subq:s1", 1),
                  step("union:main:b02", "case_when", "NOT stmt_date IS NULL → stmt_date；否则 plan_date",
                       "COALESCE(stmt_date, plan_date)"),
                  merge("union:main", 2), merge("ROOT", 1)]
    [_first, second] = union_segments(derivation)
    assert (second["from"], second["to"]) == (1, 7)
    assert "segments" not in second


def test_ranges_are_over_steps_with_words() -> None:
    """A step with neither words nor an expression is not in ``steps``."""
    derivation = three_branches()
    derivation.insert(0, {"scope_id": "subq:p", "step_type": "expression", "text": "", "expression": None,
                          "branch": None})
    [first, second, _third] = _segments_over_steps(derivation)
    assert (first["from"], first["to"]) == (0, 2)
    assert (second["from"], second["to"]) == (2, 3)


# ------------------------------------------------------------------ what the cell says


def test_a_long_three_branch_cell_says_each_branch() -> None:
    record = producer(three_branches())
    before = _steps({"steps": record["steps"]})
    assert before.startswith("计算步骤：常量 ''（略去")

    said = _steps(record)

    assert said.startswith("按分支：分支 b01（ods.a）：直接投影自 ods.a.x")
    assert "分支 b02：常量 ''" in said and "分支 b03（subq:q）：直接投影自 ods.c.y" in said
    assert "packet.json 该列 producers[].steps" in said


def test_a_cell_that_fits_is_untouched() -> None:
    derivation = [project("union:main:b01", "ods.a.x", "ods.a"), constant("union:main:b02"),
                  merge("union:main", 2), merge("ROOT", 1)]
    record = producer(derivation)
    assert record["union_segments"]
    assert _steps(record) == "；".join(record["steps"])


def test_a_long_pass_through_cell_is_untouched() -> None:
    derivation = [project("union:main:b01", f"ods.a.x{LONG}"), project("union:main:b02", f"ods.b.x{LONG}"),
                  project("union:main:b03", f"ods.c.x{LONG}"), project("union:main:b04", f"ods.d.x{LONG}"),
                  project("union:main:b05", f"ods.e.x{LONG}"), merge("union:main", 5), merge("ROOT", 1)]
    record = producer(derivation)
    assert _steps(record) == _steps({"steps": record["steps"]})
    assert _steps(record).startswith("全部 7 步都是直接投影")


def test_a_long_branch_of_pass_throughs_names_the_column_it_reads() -> None:
    derivation = [project(f"subq:s{index}", f"ods.a.x{index}{LONG}") for index in range(6)]
    derivation += [project("union:main:b01", "subq:s5.x", "ods.a"), constant("union:main:b02"),
                   merge("union:main", 2), merge("ROOT", 1)]
    said = _steps(producer(derivation))
    assert f"分支 b01（ods.a）：直接投影自 ods.a.x0{LONG}。" in said


def test_a_nested_branch_that_fits_is_written_whole() -> None:
    """face_two_id's shape: outer b01 fits, the whole cell does not."""
    derivation = [project("union:b:b01", "ods.f.face_two_id")]
    derivation += [constant(f"union:b:b0{index}", "NULL") for index in range(2, 6)]
    derivation += [merge("union:b", 5), merge("subq:b", 1),
                   project("union:main:b01", "subq:b.face_two_id"),
                   *[project(f"subq:y{index}", f"ods.g.other{index}{LONG}") for index in range(4)],
                   constant("union:main:b02", "NULL"),
                   merge("union:main", 2), merge("ROOT", 1)]
    record = producer(derivation)
    before = _steps({"steps": record["steps"]})
    assert "直接投影自 ods.f.face_two_id" not in before

    said = _steps(record)

    assert "分支 b01：直接投影自 ods.f.face_two_id；常量 NULL" in said


def test_a_long_nested_branch_says_its_own_branches() -> None:
    said = _steps(producer(nested()))
    assert "分支 b01：内层按分支：分支 b01：直接投影自 ods.f.face" in said
    assert "常量 NULL（略去" not in said


def test_a_long_nested_branch_of_five_tables_names_them_all() -> None:
    derivation = [project(f"union:b:b0{index}", f"ods.t{index}.error_desc{LONG}") for index in range(1, 6)]
    derivation += [merge("union:b", 5), merge("subq:b", 1), project("union:main:b01", "subq:b.error_desc"),
                   constant("union:main:b02", "NULL"), merge("union:main", 2), merge("ROOT", 1)]
    record = producer(derivation)
    record["steps"] = record["steps"]  # the whole chain is long
    said = _steps(record)
    for index in range(1, 6):
        assert f"ods.t{index}.error_desc" in said


def test_a_nested_branch_with_a_computation_above_its_union_says_the_computation() -> None:
    derivation = nested(above_inner=step("subq:c", "case_when", "CASE WHEN face IS NULL THEN 'n' END",
                                         "CASE WHEN face IS NULL THEN 'n' END"))
    said = _steps(producer(derivation))
    assert said.startswith("按分支：分支 b01：计算步骤：")
    assert "CASE WHEN face IS NULL THEN 'n' END" in said
    assert "内层按分支" not in said


def test_literal_outputs_still_cut_at_every_branch() -> None:
    """The inner branch that reads a column keeps the column from reading as NULL only."""
    assert literal_outputs({"derivation": nested()}) == (["NULL"], False)


# ------------------------------------------------------------------ from SQL


SCHEMA = {"ods.a": ["k", "x", "dt"], "ods.b": ["k", "dt"], "ods.c": ["k", "y", "dt"], "dw.t_out": ["k", "v"]}
UNION = ("INSERT OVERWRITE TABLE dw.t_out SELECT k, v FROM ("
         "SELECT a.k, a.x AS v FROM ods.a a WHERE a.dt = '1' UNION ALL "
         "SELECT b.k, '' AS v FROM ods.b b WHERE b.dt = '1' UNION ALL "
         "SELECT c.k, c.y AS v FROM ods.c c WHERE c.dt = '1') t")


def _producer(sql: str, column: str) -> dict:
    document = to_lineage_dict(parse_scope_lineage(sql, "t0", schema=SCHEMA))
    (packet,) = build_packets([(document, None)], metadata=lambda table: None)
    [entry] = [c for c in packet["lineage"]["columns"] if c["column"] == column]
    [record] = entry["producers"]
    return record


def test_a_parsed_union_column_carries_its_segments() -> None:
    record = _producer(UNION, "v")
    assert [(s["branch"], s.get("label")) for s in record["union_segments"]] == [
        ("union:main:b01", "ods.a"), ("union:main:b02", "ods.b"), ("union:main:b03", "ods.c")]
    assert [record["steps"][s["from"]:s["to"]] for s in record["union_segments"]] == [
        ["直接投影自 ods.a.x"], ["常量 ''"], ["直接投影自 ods.c.y"]]


def test_a_case_above_a_parsed_union_carries_none() -> None:
    sql = UNION.replace("SELECT k, v FROM (", "SELECT k, CASE WHEN v = '' THEN 'n' ELSE v END AS v FROM (")
    assert "union_segments" not in _producer(sql, "v")
