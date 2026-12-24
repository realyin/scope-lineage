"""A session relation (CACHE TABLE / TEMP VIEW) is no table in the catalog evidence or the
domain-profile evidence either: the table cards and the packet already read it through to the
tables it was built from. Every name is synthetic."""
from __future__ import annotations

import pytest

from scope_lineage import parse_task_lineage
from scope_lineage.contract.task_lineage import to_task_lineage_dict
from scope_lineage.render.catalog_evidence import lineage_facts
from scope_lineage.semantics.checks_context import check_neighbours
from scope_lineage.semantics.profile_evidence import build_evidence

SCHEMA = {"demo_ods.t_src": ["k", "v", "dt"], "demo_dwd.t_out": ["k", "v", "dt"],
          "demo_dwt.t_mid": ["k", "v", "dt"]}
DEFINE = "SELECT k, v FROM demo_ods.t_src WHERE dt = '20250101'"
TAIL = ("INSERT OVERWRITE TABLE demo_dwd.t_out PARTITION (dt = '20250101') "
        "SELECT r.k, r.v FROM {relation} r;\n")


def _doc(sql):
    return to_task_lineage_dict(parse_task_lineage(sql, task_name="t0", schema=SCHEMA))


def _statements(sql):
    return {s.statement_id: s for s in lineage_facts([(_doc(sql), None)]).statements}


@pytest.mark.parametrize("define", [f"CACHE LAZY TABLE r_cache AS {DEFINE};\n",
                                    f"CREATE OR REPLACE TEMPORARY VIEW r_cache AS {DEFINE};\n",
                                    "CREATE TEMPORARY TABLE r_cache (k string, v string);\n"
                                    f"INSERT OVERWRITE TABLE r_cache {DEFINE};\n"])
def test_catalog_evidence_reads_a_session_relation_through(define):
    found = _statements(define + TAIL.format(relation="r_cache"))
    targets = {s.target for s in found.values()}
    assert "r_cache" not in targets
    out = next(s for s in found.values() if s.target == "demo_dwd.t_out")
    assert out.inputs == ("demo_ods.t_src",)


def test_catalog_evidence_keeps_an_intermediate_table_the_script_keeps():
    sql = (f"INSERT OVERWRITE TABLE demo_dwt.t_mid PARTITION (dt = '20250101') {DEFINE};\n"
           + TAIL.format(relation="demo_dwt.t_mid"))
    found = _statements(sql)
    assert {s.target for s in found.values()} == {"demo_dwt.t_mid", "demo_dwd.t_out"}
    out = next(s for s in found.values() if s.target == "demo_dwd.t_out")
    assert out.inputs == ("demo_dwt.t_mid",)


def test_profile_evidence_counts_no_session_relation():
    evidence = build_evidence([(_doc(f"CACHE TABLE r_cache AS {DEFINE};\n" + TAIL.format(relation="r_cache")), [])],
                              lambda table: None, inputs={})
    text = str(evidence)
    assert "r_cache" not in text and "demo_ods.t_src" in text


def test_check_6_refuses_a_session_relation_listed_in_section_3():
    packet = {"lineage": {"upstream_tables": ["demo_ods.t_src"], "downstream": []},
              "inputs": [{"table": "demo_ods.t_src"}, {"table": "r_cache", "session_scoped": True}]}
    document = {"summary": {"upstream": [{"table": "r_cache"}], "downstream": []}}
    statuses = [r["status"] for r in check_neighbours(document, packet) if r["at"].startswith("summary.upstream")]
    assert statuses == ["fail"]


def test_catalog_evidence_reads_a_redefined_view_as_it_stood_when_read() -> None:
    sql = (f"CREATE OR REPLACE TEMPORARY VIEW r_cache AS {DEFINE};\n"
           "CREATE OR REPLACE TEMPORARY VIEW r_cache AS SELECT k, v FROM demo_dwt.t_mid WHERE dt = '20250101';\n"
           + TAIL.format(relation="r_cache"))
    out = next(s for s in _statements(sql).values() if s.target == "demo_dwd.t_out")
    assert out.inputs == ("demo_dwt.t_mid",)
