"""Recorded data checks shown to readers: the catalog pages, ``catalog context``, ``catalog
query``, the browse answers and the ``fk_without_relation`` warning.

Three promises: with no observation (no file, an empty one, or only stale ones outside the
governance page) every output is byte for byte what it was; with observations the outputs
only gain (a JSON key ``observed``, a line, a cell's tail); a stale observation is never
shown. The catalog, its tables and every figure are invented (``probe_catalog``)."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.observations import MAX_VALUES, latest_current
from scope_lineage.catalog.observed import (
    KINDS,
    NOT_SHOWN,
    Observed,
    fanout_text,
    grain_text,
    rate_text,
    reference_text,
    reference_words,
    values_text,
    when_text,
)
from scope_lineage.render.catalog_browse import concept_neighbourhood
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_observed import context_join_lines
from scope_lineage.render.catalog_pages import render_catalog_pages
from scope_lineage.render.catalog_query import query_catalog
from scope_lineage.render.catalog_search import search_catalog

from .catalog_readers import DIGESTS, FIXTURE, digests, reader_outputs, semantics
from .probe_catalog import write_catalog
from .test_catalog_probes import _generate, _item, _record, _result

TABLES = ["demo_dwd.t_a", "demo_dwd.t_b", "demo_dwd.t_b_his", "demo_dwd.t_c"]


def surfaces(document: dict) -> dict[str, str]:
    """Every reader output this change touches, as text, keyed by a name."""
    found = {f"render/{path}": text for path, text in render_catalog_pages(document).items()}
    for brief in (False, True):
        pack = context_pack(document, None, tables=TABLES, concepts=["concept:c_b"],
                            columns=["demo_dwd.t_a.status"], brief=brief)
        found[f"context/{brief}.json"] = json.dumps(pack, ensure_ascii=False, sort_keys=True)
        found[f"context/{brief}.txt"] = render_context_text(pack)
    for kind, term in (("table", "demo_dwd.t_b"), ("table", "demo_dwd.t_a"),
                       ("column", "demo_dwd.t_a.status"), ("concept", "concept:c_b"),
                       ("identifier", "id:a_no"), ("carriers", "concept:c_a")):
        found[f"query/{kind}/{term}"] = json.dumps(query_catalog(document, kind, term),
                                                  ensure_ascii=False, sort_keys=True)
    for text in ("a", "status K9", "b_no"):
        found[f"search/{text}"] = json.dumps(search_catalog(document, text), ensure_ascii=False,
                                             sort_keys=True)
    for concept in ("concept:c_a", "concept:c_b"):
        found[f"neighbourhood/{concept}"] = json.dumps(concept_neighbourhood(document, concept),
                                                       ensure_ascii=False, sort_keys=True)
    return found


def _strip(value):
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k != "observed"}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


# the two tails a check adds to an existing line: a grain cell's, a link side's
_GRAIN_TAIL = re.compile(r"；数据核对：[^|]*?(?= \|)|（数据核对：[^（）]*，见上）$")


def assert_only_added(before: dict[str, str], after: dict[str, str]) -> set[str]:
    """``after`` is ``before`` with additions only; the names that changed."""
    assert before.keys() == after.keys()
    changed = set()
    for name, old in before.items():
        new = after[name]
        if new == old:
            continue
        changed.add(name)
        if name.endswith(".txt") or name.startswith("render/"):
            kept = iter(_GRAIN_TAIL.sub("", line) for line in new.splitlines())
            # every old line is still there, in order; the rest are new lines
            assert all(any(line == other for other in kept) for line in old.splitlines()), name
        else:
            assert _strip(json.loads(new)) == json.loads(old), name
    return changed


def _catalog(tmp_path: Path):
    catalog = write_catalog(tmp_path / "catalog")
    probes_path, probes = _generate(tmp_path, catalog)
    return catalog, probes_path, probes


def _record_all(tmp_path: Path, catalog: Path, probes_path: Path, probes: dict) -> None:
    results = [
        (("reference", "demo_dwd.t_b", "a_no"), [[10, 9, 8, 6, 7, 20]]),
        (("fanout", "demo_dwd.t_b", "a_no"), [[8, 1]]),
        (("grain", "demo_dwd.t_b_his", None), [[10, 0, 9, 1, 0]]),
        (("grain", "demo_dwd.t_a", None), [[12, 0, 10, 2, 2]]),
        (("code_values", "demo_dwd.t_a", "status"), [["K1", 10], ["K9", 7], [None, 3]]),
    ]
    paths = [_result(tmp_path, _item(probes, kind, table, column), rows, name=f"r{n}.json")
             for n, ((kind, table, column), rows) in enumerate(results)]
    assert _record(catalog, probes_path, *paths) == 0


def _document(catalog: Path) -> dict:
    return build_ontology(load_catalog(catalog))


# ------------------------------------------------------------------ absent


def test_no_observation_leaves_every_output_byte_identical(tmp_path):
    catalog, _, _ = _catalog(tmp_path)
    plain = _document(catalog)
    assert "observations" not in plain
    without = surfaces(plain)
    (catalog / "observations.json").write_text('{"observations": []}\n', encoding="utf-8")
    assert surfaces(_document(catalog)) == without
    # a reader handed an empty list (or None) prints the same as one with no key
    assert surfaces({**plain, "observations": []}) == without
    assert not Observed(None) and not Observed([])
    assert "observations" not in json.dumps(surfaces(plain))


# ------------------------------------------------------------------ present


def test_observations_only_add_and_say_what_was_read(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    before = surfaces(_document(catalog))
    _record_all(tmp_path, catalog, probes_path, probes)
    document = _document(catalog)
    after = surfaces(document)
    changed = assert_only_added(before, after)
    assert changed >= {"render/code_sets.md", "render/identifiers.md", "render/governance.md",
                       "render/concepts/c_a.md", "render/concepts/c_b.md",
                       "context/False.json", "context/False.txt", "context/True.txt",
                       "query/table/demo_dwd.t_b", "query/column/demo_dwd.t_a.status",
                       "neighbourhood/concept:c_a"}
    # search ranks names and words: a check adds none
    assert not {name for name in changed if name.startswith("search/")}
    # an observation read without its document is the same as with the catalog it describes
    assert surfaces({k: v for k, v in document.items() if k != "observations"}) == before


def test_the_context_pack_gives_figures_and_only_their_consequences(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    _record_all(tmp_path, catalog, probes_path, probes)
    pack = context_pack(_document(catalog), None, tables=["demo_dwd.t_b", "demo_dwd.t_b_his",
                                                          "demo_dwd.t_a"])
    t_b = next(t for t in pack["tables"] if t["table"] == "demo_dwd.t_b")
    join = next(j for j in t_b["joins"] if j["column"] == "a_no")
    assert join["observed"]["reference"] == [{
        "on": "2024-02-01", "partitions": ["dt=20240131"], "found_in": ["demo_dwd.t_a.a_no"],
        "rows": 10, "null_rows": 1, "keys": 8, "matched_keys": 6, "matched_rows": 7,
        "ref_keys": 20, "unmatched_rows": 3}]
    assert join["observed"]["fanout"] == [{
        "on": "2024-02-01", "partitions": ["dt=20240131"], "holder": ["b_no"], "keys": 8,
        "shared_keys": 1}]
    assert "observed" not in next(j for j in t_b["joins"] if j["column"] == "x_no")
    text = render_context_text(pack)
    assert ("  - 数据核对：a_no 6/8 个键在 demo_dwd.t_a.a_no 里找得到（75.0%）；读到的 10 行里 "
            "3 行找不到（其中键为空 1 行）：在读到的分区里，这 3 行与 demo_dwd.t_a.a_no 做 INNER JOIN 连不上"
            "（核对读的是 dt=20240131，2024-02-01 执行）") in text
    assert ("  - 数据核对：a_no 1/8 个键被不止一个b（按 b_no 计）持有：从对端按 a_no 连到 "
            "demo_dwd.t_b 时，这些键各对上不止一行（核对读的是 dt=20240131，2024-02-01 执行）") in text
    # a state-history table read whole over a source column: the same facts and consequence
    # as any table -- what a repeat means for the table's design is no figure
    assert ("  - 数据核对：按（b_no、seq）有 1/9 个键出现在整读的 src 的不止一个取值下，读到的一个"
            "分区里不重复：读全部 src 时这些键不止一行，按粒度当作一行一个键会重复"
            "（核对读的是 dt=20240131，2024-02-01 执行，整读 src）") in text
    assert "一致" not in checks_of(text) and "时间形态" not in checks_of(text)
    # repeats inside one partition: the consequence for a reader taking the grain as one row
    assert ("  - 数据核对：按（a_no）有 2/10 个键在读到的一个分区里不止一行：这些键在一个分区里就不止一行，"
            "按粒度当作一行一个键会重复（核对读的是 dt=20240131，2024-02-01 执行）") in text
    # no advice: what to write is the reader's call
    checks = checks_of(text)
    for advice in ("LEFT JOIN", "去重", "只取", "要保留", "聚合", "应", "建议"):
        assert advice not in checks, advice
    t_a = next(t for t in pack["tables"] if t["table"] == "demo_dwd.t_a")
    assert t_a["grain"]["observed"][0]["partition_duplicate_keys"] == 2


def checks_of(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if "数据核对" in line)


def test_the_link_says_where_a_grain_check_disagrees_with_one_row_per_key(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    before = render_context_text(context_pack(_document(catalog), None,
                                              tables=["demo_dwd.t_b", "demo_dwd.t_a"]))
    _record_all(tmp_path, catalog, probes_path, probes)
    pack = context_pack(_document(catalog), None, tables=["demo_dwd.t_b", "demo_dwd.t_a"])
    text = render_context_text(pack)
    line = next(x for x in before.splitlines() if x.startswith("- demo_dwd.t_a 一侧"))
    assert "每个关联键一行" in line
    assert line + "（数据核对：一个分区里有 2/10 个键不止一行，见上）" in text.splitlines()
    # the side with no grain check is left as it was
    other = next(x for x in before.splitlines() if x.startswith("- demo_dwd.t_b 一侧"))
    assert other in text.splitlines()


def test_a_join_says_which_joinable_tables_were_not_checked():
    summary = {"on": "2024-02-01", "partitions": ["dt=20240131"],
               "found_in": ["demo_dwd.t_a.a_no", "demo_dwd.t_a2.a_no"], "rows": 10,
               "null_rows": 0, "keys": 8, "matched_keys": 6, "matched_rows": 8,
               "ref_keys": 9, "unmatched_rows": 2}
    join = {"column": "a_no", "observed": {"reference": [summary]},
            "to": [{"table": t, "column": "a_no"}
                   for t in ("demo_dwd.t_a", "demo_dwd.t_a2", "demo_dwd.t_a3")]}
    [line] = context_join_lines("demo_dwd.t_b", join)
    assert line == (
        "  - 数据核对：a_no 6/8 个键在 demo_dwd.t_a.a_no、demo_dwd.t_a2.a_no（合起来）里找得到"
        "（75.0%）；读到的 10 行里 2 行找不到：在读到的分区里，这 2 行与其中任何一张做 INNER JOIN 都连不上，"
        "只连其中一张时连不上的至少这么多；可关联的另外 1 个列（demo_dwd.t_a3.a_no）没有核对"
        "（核对读的是 dt=20240131，2024-02-01 执行）")
    # a check comparing the key with scope columns: the join it speaks of uses them too
    scoped = {**summary, "found_in": ["demo_dwd.t_a.a_no"], "by": ["org"]}
    [line] = context_join_lines("demo_dwd.t_b", {"column": "a_no", "to": join["to"][:1],
                                                 "observed": {"reference": [scoped]}})
    assert ("6/8 个键（连同 org 一起比）在 demo_dwd.t_a.a_no 里找得到（75.0%）；读到的 10 行里 2 行"
            "找不到：在读到的分区里，这 2 行与 demo_dwd.t_a.a_no 做 INNER JOIN（按 a_no 与 org 一起连）"
            "连不上") in line
    # more joinable columns than are named
    many = {**join, "to": [{"table": f"demo_dwd.t_{n}", "column": "a_no"} for n in "abcdef"]}
    many["observed"] = {"reference": [{**summary, "found_in": ["demo_dwd.t_a.a_no"]}]}
    [line] = context_join_lines("demo_dwd.t_b", many)
    assert ("可关联的另外 5 个列（demo_dwd.t_b.a_no、demo_dwd.t_c.a_no、demo_dwd.t_d.a_no等）没有核对"
            in line)
    none = {**summary, "matched_keys": 0, "matched_rows": 0, "unmatched_rows": 10,
            "found_in": ["demo_dwd.t_a.a_no"]}
    [line] = context_join_lines("demo_dwd.t_b", {"column": "a_no", "to": join["to"][:1],
                                                 "observed": {"reference": [none]}})
    assert "一个都找不到：这一列可能不是这个标识（catalog validate 报 observed_no_match）" in line
    assert "INNER JOIN" not in line


def test_pages_show_the_figures_with_partition_and_run_date(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    _record_all(tmp_path, catalog, probes_path, probes)
    pages = render_catalog_pages(_document(catalog))
    codes = pages["code_sets.md"]
    assert ("| 数据中的取值 | `demo_dwd.t_a.status`：K1（10 行）、K9（7 行，清单没有）、空值（3 行）"
            "（dt=20240131，2024-02-01 执行） |") in codes
    identifiers = pages["identifiers.md"]
    assert ("| 数据核对 | `demo_dwd.t_b.a_no`：6/8 个键在 demo_dwd.t_a.a_no 里找得到（75.0%）；"
            "读到的 10 行里 3 行找不到（其中键为空 1 行）（dt=20240131，2024-02-01 执行） |") in identifiers
    c_b = pages["concepts/c_b.md"]
    assert "#### 承载列的数据核对" in c_b
    assert ("| of `rel:b_of_a` | `demo_dwd.t_b.a_no` | 6/8 个键在 demo_dwd.t_a.a_no 里找得到") in c_b
    assert "1/8 个键被不止一个b（按 b_no 计）持有（dt=20240131，2024-02-01 执行） |" in c_b
    # a relation whose carrying columns were not checked gets no row
    assert "rel:b_to_x` | " not in c_b.split("#### 承载列的数据核对")[1]
    assert "；数据核对：按（b_no、seq）有 1/9 个键出现在整读的 src 的不止一个取值下" in c_b
    governance = pages["governance.md"]
    assert governance.endswith("## 数据核对\n\n当前 5 条观测，涉及 5 个核对，各页只显示每个核对最新的一条。\n")


def test_code_values_are_judged_by_the_function_validate_uses(tmp_path):
    """One implementation of "a value no set lists": the pages' marks are validate's
    observed_unlisted_code findings, column by column."""
    catalog, probes_path, probes = _catalog(tmp_path)
    rows = [["K1", 10], ["K9", 7], ["Z", 1], [None, 3]]
    items = [i for i in probes["items"] if i["kind"] == "code_values"]
    assert len(items) > 1
    paths = [_result(tmp_path, item, rows, name=f"v{n}.json") for n, item in enumerate(items)]
    assert _record(catalog, probes_path, *paths) == 0
    document = _document(catalog)
    observed = Observed.of(document)
    shown = {f"{table}.{column}": summary.get("unlisted")
             for table, column in observed.columns("code_values")
             for summary in observed.get("code_values", table, column)}
    assert len(shown) == len(items)
    warnings = [w for w in validate_catalog(load_catalog(catalog)).warnings
                if w.rule == "observed_code_unlisted"]
    flagged = {w.at for w in warnings}
    assert {column for column, unlisted in shown.items() if unlisted} == flagged
    assert shown["demo_dwd.t_a.status"] == ["K9", "Z"]
    # a column validate does not judge carries no marks (and no empty list)
    assert any(unlisted is None for unlisted in shown.values())


def test_query_answers_carry_the_figures_and_judge_listed_codes(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    _record_all(tmp_path, catalog, probes_path, probes)
    document = _document(catalog)
    [column] = query_catalog(document, "column", "demo_dwd.t_a.status")["matches"]
    assert column["observed"]["code_values"][0]["unlisted"] == ["K9"]
    assert column["observed"]["code_values"][0]["nulls"] == 3
    [table] = query_catalog(document, "table", "demo_dwd.t_a")["matches"]
    assert table["observed"]["grain"][0]["duplicate_keys"] == 2
    keys = [key for edge in concept_neighbourhood(document, "concept:c_a")["edges"]
            for key in edge.get("keys") or [] if key.get("observed")]
    assert [key["column"] for key in keys] == ["demo_dwd.t_b.a_no"]
    assert keys[0]["observed"]["holder"] == "b"


# ------------------------------------------------------------------ stale


def test_a_stale_observation_is_never_shown_and_only_counted(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 9, 8, 6, 7, 20]])) == 0
    path = catalog / "mapping" / "d.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["representations"][0]["grain"]["identifiers"] = []  # the reference tier moves
    found["representations"][0]["kind"] = "extension"
    found["representations"].append({
        "table": "demo_dwd.t_a2", "concept": "concept:c_a", "kind": "core",
        "grain": {"identifiers": ["id:a_no"], "source": "inferred"}, "time": "snapshot",
        "table_status": "active", "bindings": [{"column": "a_no", "to": "identifier",
                                                "ref": "id:a_no"}]})
    path.write_text(json.dumps(found), encoding="utf-8")
    document = _document(catalog)
    assert [o["state"] for o in document["observations"]] == ["stale"]
    without = surfaces({k: v for k, v in document.items() if k != "observations"})
    shown = surfaces(document)
    assert {name for name in shown if shown[name] != without[name]} == {"render/governance.md"}
    assert shown["render/governance.md"].endswith(
        "当前 0 条观测，涉及 0 个核对，各页只显示每个核对最新的一条；过期 1 条（目录改了，查询已不是"
        "目录现在会生成的那条）不显示：`catalog validate` 的 observation_stale 说明原因，"
        "`catalog probes drop-stale` 清除。\n")


# ------------------------------------------------------------------ the reader


def _entry(probe: str, kind: str, about: dict, result, *, day="20240131",
           on="2024-02-01", state="current") -> dict:
    return {"probe": probe, "kind": kind, "about": about, "sql": "SELECT 1",
            "partitions": [{"table": (about or {}).get("table"), "column": "dt", "value": day}],
            "reads_all": [], "on": on, "by": "tester", "tool": "x", "result": result,
            "note": None, "state": state}


GRAIN = {"table": "demo_dwd.t_a", "columns": ["a_no"]}


def test_the_reader_shows_the_observation_validate_judges():
    old = _entry("grn_000000000001", "grain", GRAIN, {
        "rows": 5, "null_key_rows": 0, "keys": 5, "duplicate_keys": 0,
        "partition_duplicate_keys": 0}, day="20240130", on="2024-02-02")
    new = _entry("grn_000000000001", "grain", GRAIN, {
        "rows": 6, "null_key_rows": 1, "keys": 4, "duplicate_keys": 1,
        "partition_duplicate_keys": 1}, day="2024-01-31")
    observed = Observed([new, old])
    [summary] = observed.get("grain", "DEMO_DWD.T_A")
    assert summary["keys"] == 4  # the later day, whatever the run date
    assert latest_current([new, old])["grn_000000000001"] is new
    assert grain_text(summary) == "按（a_no）有 1/4 个键在读到的一个分区里不止一行；键为空 1 行"


def test_an_entry_the_reader_cannot_show_is_counted_never_raised_on():
    shapes = [
        _entry("ovl_000000000001", "overlap", {"table": "demo_dwd.t_a", "column": "a"},
               {"both_keys": 1}),                                    # a kind not registered
        _entry("ref_000000000001", "reference", {"table": "demo_dwd.t_b", "column": "a_no"},
               {"rows": 3, "keys": 2}),                              # keys missing
        _entry("ref_000000000002", "reference", {"table": "demo_dwd.t_b", "column": "a_no"},
               [[1, 2, 3]]),                                         # another shape
        _entry("grn_000000000002", "grain", GRAIN, {
            "rows": "6", "null_key_rows": 0, "keys": 4, "duplicate_keys": 1,
            "partition_duplicate_keys": 1}),                         # a figure as text
        _entry("cv_000000000001", "code_values", {"table": "demo_dwd.t_a", "column": "s"},
               {"values": [{"value": 1, "cnt": 2}], "nulls": 0, "complete": True}),
        _entry("fan_000000000001", "fanout", None, {"keys": 1, "shared_keys": 0}),
        {"probe": "grn_000000000003", "kind": "grain", "state": "current"},
        {"probe": "broken"}, "not an entry", None,
    ]
    observed = Observed(shapes)
    assert not observed and observed.unshown == observed.checks
    assert observed.checks == 6
    document = json.loads((FIXTURE / "ontology.json").read_text(encoding="utf-8"))
    document["observations"] = shapes
    assert not Observed.of(document)
    # the readers do not fail, and the governance page counts what it does not show
    assert reader_outputs(document, semantics()) == \
        reader_outputs({**document, "observations": []}, semantics())
    assert render_catalog_pages(document)["governance.md"].endswith(
        "## 数据核对\n\n当前 7 条观测，涉及 6 个核对，各页只显示每个核对最新的一条；其中 6 个核对页面"
        "还不显示（核对类或结果的形状页面还不认识）。\n")


def test_every_schema_kind_is_registered_or_listed_as_not_shown():
    schema = json.loads(resources.files("scope_lineage").joinpath(
        "schemas", "catalog-observations.schema.json").read_text(encoding="utf-8"))
    found = []

    def walk(node):
        if isinstance(node, dict):
            if "kind" in (node.get("properties") or {}):
                found.extend(node["properties"]["kind"].get("enum") or [])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    assert found and set(found) == set(KINDS) | NOT_SHOWN


def test_the_wording_cases_hold_on_the_python_side():
    """The cases the service's checks.js is held to as well (tests/architecture)."""
    cases = json.loads((Path(__file__).parent / "fixtures" / "observed" /
                        "wording.json").read_text(encoding="utf-8"))["cases"]
    words = {"rate": lambda c: rate_text(c["summary"]["part"], c["summary"]["whole"]),
             "when": lambda c: when_text(c["summary"]),
             "reference": lambda c: reference_text(c["summary"]),
             "fanout": lambda c: fanout_text(c["summary"], c["holder"]),
             "grain": lambda c: grain_text(c["summary"]),
             "values": lambda c: values_text(c["summary"])}
    assert [(c["words"], words[c["words"]](c)) for c in cases] == \
        [(c["words"], c["text"]) for c in cases]
    assert {c["words"] for c in cases} == set(words)


def test_a_share_short_of_the_whole_never_reads_a_hundred_or_zero_percent():
    assert rate_text(1999, 2000) == "99.9%"
    assert rate_text(2000, 2000) == "100%"
    assert rate_text(1, 45000) == "不到 0.1%"
    assert rate_text(0, 3) == "0.0%"
    assert rate_text(0, 0) == "—"
    capped = {"on": "x", "partitions": [], "values": [], "nulls": 0, "complete": False,
              "limit": MAX_VALUES}
    assert values_text(capped).endswith(f"只读了行数最多的 {MAX_VALUES} 个取值")


# ------------------------------------------------------------------ before the change


def test_with_no_observation_every_reader_prints_what_0_30_0_printed():
    """``fixtures/observed/readers.json``: the sha256 of each reader output for the shared
    catalog fixture, generated with the 0.30.0 code (before readers showed data checks)."""
    document = json.loads((FIXTURE / "ontology.json").read_text(encoding="utf-8"))
    expected = json.loads(DIGESTS.read_text(encoding="utf-8"))
    outputs = reader_outputs(document, semantics())
    assert digests(outputs) == expected
    # the same document with an empty list, or only checks no reader shows, prints the same
    assert digests(reader_outputs({**document, "observations": []}, semantics())) == expected
    unshown = [_entry("ovl_000000000001", "overlap", {"table": "x", "column": "y"}, {})]
    assert digests(reader_outputs({**document, "observations": unshown}, semantics())) == expected


def _reference_entry(probe="ref_000000000009", **about):
    return _entry(probe, "reference", {
        "table": "demo_dwd.t_b", "column": "a_no", "identifier": "id:a_no", "by": [],
        "reference": [{"table": "demo_dwd.t_a", "column": "a_no", "by": []}], **about},
        {"rows": 10, "non_null": 9, "keys": 8, "matched_keys": 6, "matched_rows": 7,
         "ref_keys": 20})


def test_about_keys_and_partition_filters_the_words_do_not_say_are_not_shown():
    """The registry covers ``about`` and the partitions too: a way of comparing or reading
    the words do not say is counted, not said wrongly."""
    unknown = _reference_entry(window={"from": "a"})
    assert not Observed([unknown]) and Observed([unknown]).unshown == 1
    entry = _reference_entry()
    entry["partitions"][0]["op"] = "<"
    assert not Observed([entry])
    # a partition read up to the day is said as recorded
    entry["partitions"][0]["op"] = "<="
    [summary] = Observed([entry]).get("reference", "demo_dwd.t_b", "a_no")
    assert summary["partitions"] == ["dt<=20240131"]
    assert when_text(summary) == "dt<=20240131，2024-02-01 执行"
    # figures contradicting one another (only a hand-edited file) are not shown either
    broken = _reference_entry()
    broken["result"]["matched_rows"] = 12
    assert not Observed([broken])
    empty = _reference_entry(reference=[])
    assert not Observed([empty])


def test_a_key_compared_with_its_parent_says_so_in_every_sentence():
    entry = _reference_entry(per=["p_no"])
    entry["about"]["reference"][0]["per"] = ["p_no"]
    observed = Observed([entry])
    [summary] = observed.get("reference", "demo_dwd.t_b", "a_no")
    assert summary["per"] == ["p_no"]
    assert reference_text(summary).startswith("6/8 个键（连同父列 p_no 一起比）在 demo_dwd.t_a.a_no 里")
    [line] = context_join_lines("demo_dwd.t_b", {"column": "a_no", "to": [
        {"table": "demo_dwd.t_a", "column": "a_no"}], "observed": {"reference": [summary]}})
    assert "做 INNER JOIN（按 a_no 与 父列 p_no 一起连）连不上" in line
    assert reference_words(summary).startswith("6 of 8 key(s) (with parent p_no) found in")
    fanout = _entry("fan_000000000009", "fanout", {
        "table": "demo_dwd.t_b", "column": "a_no", "identifier": "id:a_no", "by": [],
        "per": ["p_no"], "holder": {"identifier": "id:b_no", "columns": ["p_no", "b_no"]}},
        {"keys": 8, "shared_keys": 1})
    [shared] = Observed([fanout]).get("fanout", "demo_dwd.t_b", "a_no")
    assert fanout_text(shared, "b") == "1/8 个键（连同父列 p_no 一起比）被不止一个b（按 p_no、b_no 计）持有"


def test_the_kinds_no_reader_shows_yet_are_counted():
    """``overlap``, ``lookup`` and ``agreement`` mean other things by "not found": counted on
    the governance page until they have words of their own."""
    for kind in sorted(NOT_SHOWN):
        entry = _reference_entry(probe=f"{kind[:3]}_000000000001")
        entry["kind"] = kind
        observed = Observed([entry])
        assert not observed and observed.unshown == 1 and observed.checks == 1


# ------------------------------------------------------------------ B2


def _without_relation(catalog: Path) -> None:
    path = catalog / "relations.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    found["relations"] = [r for r in found["relations"] if r["id"] != "rel:b_of_a"]
    path.write_text(json.dumps(found), encoding="utf-8")


def _fk_messages(catalog: Path) -> list[str]:
    return [w.message for w in validate_catalog(load_catalog(catalog)).warnings
            if w.rule == "fk_without_relation"]


def test_fk_without_relation_adds_the_observed_share_only_when_observed(tmp_path):
    catalog, probes_path, probes = _catalog(tmp_path)
    _without_relation(catalog)
    [before] = _fk_messages(catalog)
    assert before.endswith("draft the relation, or leave it if the column is not one")
    item = _item(probes, "reference", "demo_dwd.t_b", "a_no")
    assert _record(catalog, probes_path, _result(tmp_path, item, [[10, 9, 8, 6, 7, 20]])) == 0
    [after] = _fk_messages(catalog)
    assert after == before + (
        "; observed: demo_dwd.t_b.a_no: 6 of 8 key(s) found in demo_dwd.t_a.a_no, 3 of 10 "
        "row(s) read not found (dt=20240131, run 2024-02-01)")
