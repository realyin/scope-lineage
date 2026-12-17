"""h3-13: check 6 accepts as an upstream table what the packet lists as an input -- 4.4's
direct inputs and 第 3 节's tables read through another statement of the same task (``via``)
-- but never a session relation (h3-cache marks it ``session_scoped``), and it widens
nothing for ``observed_inputs``. Every name is synthetic."""
from __future__ import annotations

import pytest

from scope_lineage.semantics.checks_context import check_neighbours

PACKET = {
    "lineage": {"upstream_tables": ["demo_dwt.t_mid"], "downstream": []},
    "inputs": [
        {"table": "demo_dwt.t_mid"},
        {"table": "demo_ods.t_src", "via": [{"task": "t0", "statement_id": "stmt:001",
                                             "writes": "demo_dwt.t_mid"}]},
        {"table": "r_cache", "session_scoped": True},
    ],
}


def _upstream(*tables: str) -> list[str]:
    document = {"summary": {"upstream": [{"table": table} for table in tables], "downstream": []}}
    return [r["status"] for r in check_neighbours(document, PACKET) if r["at"].startswith("summary.upstream")]


@pytest.mark.parametrize("table, status", [
    ("demo_ods.t_src", "pass"),                    # T1: read through the same task's statement
    ("spark_catalog.demo_ods.t_src", "pass"),      # T2: a catalog prefix is the same table
    ("demo_dwt.t_mid", "pass"),                    # G2: a direct input, as before
    ("demo_ods.t_other", "fail"),                  # G1: an input of neither section
    ("r_cache", "fail"),                           # G4: a session relation is no table
])
def test_an_upstream_table_is_one_the_packet_lists_as_an_input(table, status) -> None:
    assert _upstream(table) == [status]


def test_the_message_names_both_sections() -> None:
    document = {"summary": {"upstream": [{"table": "demo_ods.t_other"}], "downstream": []}}
    (failed,) = [r for r in check_neighbours(document, PACKET) if r["status"] == "fail"]
    assert "4.4 或第 3 节" in failed["message"]


def test_an_observed_input_read_through_another_statement_is_still_refused() -> None:
    """G3: an observation is checked against 4.4 alone, which no evidence widens."""
    document = {"summary": {"upstream": [], "downstream": []},
                "observed_inputs": [{"table": "demo_ods.t_src", "columns": ["k"]}]}
    statuses = [r["status"] for r in check_neighbours(document, PACKET) if r["at"].startswith("observed_inputs[0].table")]
    assert statuses == ["fail"]
