"""``--table-profiles``: platform facts about a table that are neither measured nor
inferred -- its sensitivity level and the tables the platform's downstream SQL writes --
filed beside the representation, and the sensitivity carried into the table's fetch pack."""

from __future__ import annotations

from scope_lineage.catalog import build_ontology, load_catalog
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_profile_evidence import attach_profile_evidence

from .catalog_demo import DEMO
from .test_packet_table_profiles import profile

LOAN = "demo_dwd.dwd_lending_loan_df"


def _document(**platform):
    doc = profile(LOAN, partitions=("dt",))
    doc["platform"].update(platform)
    doc["usage"]["downstream_tables"] = [{"table": "demo_dm.loan_report", "tasks": 7},
                                         {"table": "demo_risk.loan_watch", "tasks": 2}]
    return attach_profile_evidence(build_ontology(load_catalog(DEMO)), {LOAN: doc})


def test_sensitivity_and_downstream_targets_are_filed_beside_the_table() -> None:
    evidence = _document(sensitive_level="internal-2", data_level="CDM")["evidence"]["representations"][LOAN]
    assert evidence["platform"] == {"sensitive_level": "internal-2", "data_level": "CDM"}
    assert evidence["platform_downstream"] == [{"table": "demo_dm.loan_report", "tasks": 7},
                                               {"table": "demo_risk.loan_watch", "tasks": 2}]


def test_no_level_no_platform_entry() -> None:
    evidence = _document()["evidence"]["representations"][LOAN]
    assert "platform" not in evidence


def test_the_fetch_pack_names_the_sensitivity_level() -> None:
    document = _document(sensitive_level="internal-2")
    text = render_context_text(context_pack(document, None, tables=[LOAN]))
    assert "平台敏感级别：internal-2" in text
    plain = render_context_text(context_pack(build_ontology(load_catalog(DEMO)), None, tables=[LOAN]))
    assert "敏感级别" not in plain
