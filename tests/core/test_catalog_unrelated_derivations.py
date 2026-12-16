"""Another table's own column algorithm is counted, not listed, under a table it has no lineage relation to.

A table's context pack lists its concept's constraints split by how each source table relates
to it. A ``derivation`` constraint drafted from one unrelated table's rules and stated on the
concept says how *that* table computes one of its columns; under this table it reads like a
second (often different) formula for the same thing. Such a constraint is counted in
``constraints_unrelated_derivations`` and the unrelated segment says how many were left out.

Everything else stays listed: a filter, threshold or uniqueness rule from an unrelated table
(a reader may need it as a condition), a derivation from several tables or on an attribute,
anything upstream, downstream or of this table, and everything when the catalog has no lineage
evidence. When either table's lineage evidence names a table without its database (an
unresolved name, so the chain may be broken), nothing is left out. The concept pack lists all.

Every case runs on the recorded demo ontology, changed where a case needs it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.render.catalog_context import context_pack, render_context_text

ONTOLOGY = Path(__file__).parent / "fixtures" / "catalog" / "ontology.json"
LOAN = "demo_dwd.dwd_lending_loan_df"
HISTORY = "demo_dwd.dwd_lending_loan_status_his"
SUMMARY = "demo_dws.dws_lending_loan_summary_1d"
UNRELATED_HEAD = "- 约束（与本表没有血缘关系的表的规则带出）"
LEFT_OUT = "  - 另有 1 条是那些表自己的列的算法，未列出；按概念查看可列出全部"


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(ONTOLOGY.read_text(encoding="utf-8"))


def _constraint(cid: str, on: str = "concept:loan", rules=(f"{LOAN}#r1",), kind="derivation",
                expression=None) -> dict:
    return {
        "id": cid, "kind": kind, "on": on, "expression": expression or f"expression of {cid}",
        "strength": "soft", "status": "drafted", "source": "sql", "evidence": [],
        "rules": list(rules),
    }


def _with(document: dict, *constraints: dict) -> dict:
    changed = copy.deepcopy(document)
    changed["constraints"] = changed["constraints"] + list(constraints)
    return changed


def _table(document: dict, table: str) -> dict:
    (entry,) = context_pack(document, None, tables=[table])["tables"]
    return entry


def _ids(entry: dict) -> set[str]:
    return {c["id"] for c in entry["constraints"]}


def _segment(text: str, head: str) -> list[str]:
    """The segment's heading line and the indented lines under it."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(head))
    end = next((i for i in range(start + 1, len(lines)) if not lines[i].startswith("  ")), len(lines))
    return lines[start:end]


def _text(document: dict, table: str) -> str:
    return render_context_text(context_pack(document, None, tables=[table]))


def test_an_unrelated_tables_own_derivation_is_counted_not_listed(document: dict) -> None:
    changed = _with(document, _constraint("cons:loan_formula"))
    entry = _table(changed, HISTORY)
    assert "cons:loan_formula" not in _ids(entry)
    assert entry["constraints_unrelated_derivations"] == 1
    text = _text(changed, HISTORY)
    assert "cons:loan_formula" not in text
    assert LEFT_OUT in _segment(text, UNRELATED_HEAD)


def test_an_unrelated_tables_filter_stays_listed(document: dict) -> None:
    changed = _with(document, _constraint("cons:loan_filter", kind="business_rule"))
    entry = _table(changed, HISTORY)
    assert "cons:loan_filter" in _ids(entry)
    assert "constraints_unrelated_derivations" not in entry
    assert "自己的列的算法" not in _text(changed, HISTORY)


@pytest.mark.parametrize("kind", ["unique", "value_domain", "mandatory", "temporal"])
def test_other_kinds_from_an_unrelated_table_stay_listed(document: dict, kind: str) -> None:
    changed = _with(document, _constraint("cons:loan_rule", kind=kind))
    assert "cons:loan_rule" in _ids(_table(changed, HISTORY))


def test_the_kind_decides_not_the_wording(document: dict) -> None:
    """A derivation whose text reads like a filter is still another table's column algorithm."""
    changed = _with(
        document,
        _constraint("cons:loan_formula", expression="只保留记录状态为 0 的记录参与匹配"),
        _constraint("cons:loan_filter", kind="business_rule", expression="只保留记录状态为 0 的记录"),
    )
    ids = _ids(_table(changed, HISTORY))
    assert "cons:loan_formula" not in ids and "cons:loan_filter" in ids


def test_a_derivation_from_several_tables_stays_listed(document: dict) -> None:
    changed = _with(
        document, _constraint("cons:shared", rules=[f"{LOAN}#r1", f"{SUMMARY}#r1"]),
    )
    # the summary table is downstream of the loan table; the history table relates to neither
    entry = _table(changed, HISTORY)
    assert "cons:shared" in _ids(entry)
    assert "constraints_unrelated_derivations" not in entry


def test_a_derivation_on_an_attribute_the_table_binds_stays_listed(document: dict) -> None:
    view_doc = copy.deepcopy(document)
    rep = next(r for r in view_doc["representations"] if r["table"] == HISTORY)
    bound = next(b["ref"] for b in rep["bindings"] if str(b.get("ref", "")).startswith("attr:"))
    changed = _with(view_doc, _constraint("cons:on_attr", on=bound))
    assert "cons:on_attr" in _ids(_table(changed, HISTORY))


def test_a_sibling_reading_the_same_upstream_table_is_handled_the_same(document: dict) -> None:
    """Two tables reading one table outside the catalog: the filter stays, the formula goes."""
    changed = _with(
        document,
        _constraint("cons:loan_formula"),
        _constraint("cons:loan_filter", kind="business_rule"),
    )
    reps = changed["evidence"]["representations"]
    for table in (LOAN, HISTORY):
        entry = reps.setdefault(table, {})
        entry["upstream_tables"] = sorted({*entry.get("upstream_tables", []), "demo_ods.ods_loan"})
    ids = _ids(_table(changed, HISTORY))
    assert "cons:loan_filter" in ids and "cons:loan_formula" not in ids


@pytest.mark.parametrize("side", [HISTORY, LOAN])
def test_an_unresolved_name_in_either_tables_lineage_keeps_everything(
    document: dict, side: str,
) -> None:
    changed = _with(document, _constraint("cons:loan_formula"))
    entry = changed["evidence"]["representations"].setdefault(side, {})
    entry["upstream_tables"] = [*entry.get("upstream_tables", []), "join_table"]
    found = _table(changed, HISTORY)
    assert "cons:loan_formula" in _ids(found)
    assert "constraints_unrelated_derivations" not in found


def test_a_chain_through_a_qualified_table_outside_the_catalog_is_a_known_gap(
    document: dict,
) -> None:
    """Known limitation: the catalog's lineage stops at tables it does not hold, so the loan
    table read through one of them is unrelated and its formula is left out. When the catalog
    records reach through such tables this case should list it."""
    changed = _with(document, _constraint("cons:loan_formula"))
    reps = changed["evidence"]["representations"]
    reps.setdefault(HISTORY, {})["upstream_tables"] = ["demo_ads.ads_collection_overdue_loan_df"]
    assert "cons:loan_formula" not in _ids(_table(changed, HISTORY))


def test_upstream_downstream_and_own_derivations_stay_listed(document: dict) -> None:
    changed = _with(
        document,
        _constraint("cons:loan_formula"),
        _constraint("cons:summary_formula", rules=[f"{SUMMARY}#r1"]),
    )
    assert "cons:loan_formula" in _ids(_table(changed, SUMMARY))  # upstream
    assert "cons:summary_formula" in _ids(_table(changed, LOAN))  # downstream
    assert "cons:loan_formula" in _ids(_table(changed, LOAN))  # its own


def test_without_lineage_evidence_nothing_is_left_out(document: dict) -> None:
    changed = _with(document, _constraint("cons:loan_formula"))
    changed["evidence"]["inputs"].pop("lineage")
    for entry in changed["evidence"]["representations"].values():
        entry.pop("upstream_tables", None)
        entry.pop("downstream_tables", None)
    found = _table(changed, HISTORY)
    assert "cons:loan_formula" in _ids(found)
    assert "constraints_unrelated_derivations" not in found


def test_the_concept_pack_still_lists_it(document: dict) -> None:
    changed = _with(document, _constraint("cons:loan_formula"))
    pack = context_pack(changed, None, concepts=["concept:loan"])
    (concept,) = pack["concepts"]
    assert "cons:loan_formula" in {c["id"] for c in concept["constraints"]}


def test_the_segment_head_stays_when_everything_unrelated_is_left_out(document: dict) -> None:
    changed = _with(document, _constraint("cons:loan_formula"))
    text = _text(changed, HISTORY)
    segment = _segment(text, UNRELATED_HEAD)
    assert LEFT_OUT in segment and "不知道" in segment[0]
