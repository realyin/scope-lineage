"""An event's table holding another concept's identifier, in the catalog completeness check.

``missing_participant`` asks an event to list the concept a foreign identifier of its table
points at. Only an entity or a role can be a participant (``catalog validate``'s
``event_participant``), so when the column points at another event the finding asked for
something the catalog refuses, and no relation between the two events cleared it: the only
way out was to drop the link. Such a column now wants an ``association`` or a
``composition`` between the two events (``event_reference_without_relation``), cleared by
``<db.table.column> link skip: <reason>``. A role among the participants counts for the
identifier of its player (``named``: an identifier names the roles its concept plays).
``code_attribute_without_relation`` on an event's table asks for a participant only when the
column names an entity or a role.

Two known limitations are locked as they are: a second role of a participant role's player
is let through, and one relation between the two events clears every column naming the
other. ``relation_without_carrier`` backstops half of the second.

The tests run the script as the runbook does, on a made-up catalog.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills" / "scope-lineage-ontology" / "scripts" / "catalog_check.py"
KIND = "event_reference_without_relation"


def _run(tmp_path: Path, ontology: dict, changes: str | None = None) -> str:
    path = tmp_path / "ontology.json"
    path.write_text(json.dumps(ontology), encoding="utf-8")
    args = [sys.executable, str(SCRIPT), str(path)]
    if changes is not None:
        (tmp_path / "catalog_changes.md").write_text(changes, encoding="utf-8")
        args += ["--changes", str(tmp_path / "catalog_changes.md")]
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8").stdout


def _attr(concept: str, name: str) -> dict:
    return {"id": f"attr:{concept}.{name}", "name": name}


def _catalog(extra_bindings=(), relations=(), participants=None, extra_concepts=()) -> dict:
    """Two events, an order and a refund; the refund's table holds a party's identifier and
    lists the party as its participant."""
    if participants is None:
        participants = [{"role_name": "party", "concept": "concept:party"}]
    return {
        "doc_format": "ontology-json/3",
        "concepts": [
            {"id": "concept:party", "kind": "entity", "attributes": [_attr("party", "name")]},
            {"id": "concept:other", "kind": "entity", "attributes": [_attr("other", "name")]},
            {"id": "concept:payer", "kind": "role", "player": "concept:party",
             "attributes": [_attr("payer", "level")]},
            {"id": "concept:order", "kind": "event", "attributes": [_attr("order", "op_time")],
             "participants": []},
            {"id": "concept:refund", "kind": "event", "attributes": [_attr("refund", "op_time")],
             "participants": participants},
            *extra_concepts,
        ],
        "identifiers": [
            {"id": "id:party_id", "identifies": "concept:party"},
            {"id": "id:other_id", "identifies": "concept:other"},
            {"id": "id:order_no", "identifies": "concept:order"},
            {"id": "id:refund_no", "identifies": "concept:refund"},
        ],
        "relations": list(relations),
        "representations": [
            {"table": "demo_dwd.t_order", "concept": "concept:order", "bindings": [
                {"column": "order_no", "to": "identifier", "ref": "id:order_no"},
                {"column": "op_time", "to": "attribute", "ref": "attr:order.op_time"},
            ]},
            {"table": "demo_dwd.t_refund", "concept": "concept:refund", "bindings": [
                {"column": "refund_no", "to": "identifier", "ref": "id:refund_no"},
                {"column": "party_id", "to": "foreign_identifier", "ref": "id:party_id"},
                {"column": "op_time", "to": "attribute", "ref": "attr:refund.op_time"},
                *extra_bindings,
            ]},
        ],
    }


ORDER_FK = {"column": "order_no", "to": "foreign_identifier", "ref": "id:order_no"}
ASSOC = {"id": "rel:refund_reverses_order", "kind": "association",
         "from": "concept:refund", "to": "concept:order"}


def test_a_column_naming_another_event_wants_a_relation_not_a_participant(tmp_path):
    out = _run(tmp_path, _catalog([ORDER_FK]))
    assert "missing_participant" not in out, out
    [line] = [line for line in out.splitlines() if line.startswith(KIND)]
    assert "concept:refund" in line and "demo_dwd.t_refund.order_no" in line and "concept:order" in line
    assert "link skip" in line


def test_an_association_between_the_two_events_clears_it(tmp_path):
    out = _run(tmp_path, _catalog([ORDER_FK], relations=[ASSOC]))
    assert "0 finding(s)" in out, out


def test_a_composition_the_other_way_round_clears_it_too(tmp_path):
    part = {"id": "rel:order_has_refund", "kind": "composition",
            "from": "concept:order", "to": "concept:refund"}
    out = _run(tmp_path, _catalog([ORDER_FK], relations=[part]))
    assert "0 finding(s)" in out, out


def test_a_link_skip_line_clears_it_and_another_skip_line_does_not(tmp_path):
    out = _run(tmp_path, _catalog([ORDER_FK]), "- `demo_dwd.t_refund.order_no` link skip: 不是指向订单\n")
    assert "0 finding(s)" in out, out
    out = _run(tmp_path, _catalog([ORDER_FK]), "- demo_dwd.t_refund.order_no code skip: 不是指向订单\n")
    assert KIND in out, out


def test_guard_an_entity_target_still_wants_a_participant_even_with_an_association(tmp_path):
    """A relation does not stand in for a participant: the column names an entity."""
    rel = {"id": "rel:refund_to_other", "kind": "association",
           "from": "concept:refund", "to": "concept:other"}
    fk = {"column": "other_id", "to": "foreign_identifier", "ref": "id:other_id"}
    out = _run(tmp_path, _catalog([fk], relations=[rel]))
    assert "missing_participant  concept:refund：demo_dwd.t_refund.other_id 指向 concept:other" in out, out


def test_a_role_participant_counts_for_its_players_identifier(tmp_path):
    out = _run(tmp_path, _catalog(participants=[{"role_name": "payer", "concept": "concept:payer"}]))
    assert "0 finding(s)" in out, out


def test_guard_a_role_of_another_entity_does_not_count(tmp_path):
    holder = {"id": "concept:holder", "kind": "role", "player": "concept:other",
              "attributes": [_attr("holder", "level")]}
    out = _run(tmp_path, _catalog(participants=[{"role_name": "holder", "concept": "concept:holder"}],
                                  extra_concepts=[holder]))
    assert "missing_participant  concept:refund：demo_dwd.t_refund.party_id 指向 concept:party" in out, out


def test_a_code_column_naming_an_event_asks_for_a_relation_not_a_participant(tmp_path):
    out = _run(tmp_path, _catalog([{"column": "order_no", "to": "attribute", "ref": "attr:refund.order_ref"}]))
    [line] = [line for line in out.splitlines() if line.startswith("code_attribute_without_relation")]
    assert "relations" in line and "participants" not in line, line


def test_known_limitation_a_second_role_of_the_same_player_is_let_through(tmp_path):
    """Known limitation, locked as it is: the event lists role payer (player party); a second
    column holds party's identifier for another role of party that is not a participant. The
    identifier names every role of party and the table cannot say which one a column is, so
    the column is not reported."""
    guarantor = {"id": "concept:guarantor", "kind": "role", "player": "concept:party",
                 "attributes": [_attr("guarantor", "level")]}
    out = _run(tmp_path, _catalog(
        [{"column": "guarantor_party_id", "to": "foreign_identifier", "ref": "id:party_id"}],
        participants=[{"role_name": "payer", "concept": "concept:payer"}], extra_concepts=[guarantor]))
    assert "missing_participant" not in out, out


def test_known_limitation_one_association_covers_every_column_naming_the_other_event(tmp_path):
    """Known limitation, locked as it is: one association between the events clears every
    column of the table naming the other event, whatever the relation says."""
    second = {"column": "orig_order_no", "to": "foreign_identifier", "ref": "id:order_no"}
    out = _run(tmp_path, _catalog([ORDER_FK, second], relations=[ASSOC]))
    assert KIND not in out, out


def test_relation_without_carrier_backstops_an_association_no_column_carries(tmp_path):
    """The association is there but the column was bound as a plain attribute: nothing points,
    so no event reference; ``relation_without_carrier`` reports the relation."""
    ontology = _catalog([{"column": "order_no", "to": "attribute", "ref": "attr:refund.order_ref"}],
                        relations=[ASSOC])
    out = _run(tmp_path, ontology, "- demo_dwd.t_refund.order_no code skip: x\n")
    assert "relation_without_carrier  rel:refund_reverses_order" in out, out
