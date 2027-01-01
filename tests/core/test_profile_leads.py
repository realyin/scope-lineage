"""``leads_unread``: measured material a finished document was never read against.

Dates and units stay out of ``packet_digest`` on purpose -- re-exporting a table must not make
every document stale -- so a run that is packed again by a version that shows more says nothing.
``profile.json`` therefore names the columns with such material (``leads``, never a count), a
document copies ``leads_digest``, and ``semantic status`` flags one that did not and that leaves
some of it unanswered. The flag moves no stage and puts no table in a ``--next`` batch.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scope_lineage.semantics.packet_profile import SIDE_KEY, side_file
from scope_lineage.semantics.profile_leads import leads, unread_leads

from .table_semantics_demo import DEMO_TABLE, demo_packets, example, read_json, run, write_json
from .test_packet_table_profiles import profile


def _dates(distinct, **over) -> dict:
    return {"column": "register_time", "type": "string", "null_rows": 0, "empty_rows": 0, "distinct": distinct,
            "dates": {"min": "2026-01-02", "max": "2026-01-30", "sentinel_present": False, "future_rows": 0,
                      "format_invalid_rows": 0, "mixed_format": False}, **over}


def _measured(distinct=5, **over) -> dict:
    return profile(columns=[_dates(distinct), {**_dates(1), "column": "dt"}], **over)


def _unit(column, *kinds) -> dict:
    return {"column": column, "status": "suggested", "unit": "元", "confidence": "high", "notes": [],
            "evidence": [{"kind": kind, "unit": "元", "text": "x"} for kind in kinds]}


def test_the_side_file_names_the_columns_and_never_a_count() -> None:
    side = side_file(_measured(), [_unit("amt", "sql"), _unit("fee", "guess", "magnitude")])
    assert side["leads"] == {"dates": ["register_time"], "units": ["amt"]}
    again = side_file(_measured(distinct=6), [_unit("amt", "sql", "magnitude")])
    assert again["leads_digest"] == side["leads_digest"]


@pytest.mark.parametrize("measured", [
    _measured(distinct=1),
    _measured(distinct=None),
    _measured(partitions=()),
    _measured(probe={**profile()["probe"], "status": "empty"}),
    profile(columns=[{**_dates(3), "column": "DT"}]),
])
def test_one_date_no_partition_or_no_rows_is_no_lead(measured) -> None:
    side = side_file(measured)
    assert leads(measured, None) == {} and "leads" not in side and "leads_digest" not in side


def _document(time="snapshot", unit=None, **refresh) -> dict:
    column = {"column": "amt", **({"unit": unit} if unit else {})}
    return {"summary": {"refresh": {"time": time, **refresh}}, "columns": [column]}


def _packet() -> dict:
    return {SIDE_KEY: side_file(_measured(), [_unit("amt", "sql")])}


def test_what_the_document_already_answers_is_not_listed() -> None:
    both = {"dates": [{"column": "register_time", "distinct": 5}], "units": ["amt"]}
    assert unread_leads(_document(), _packet()) == both
    assert unread_leads(_document(unit="元"), _packet()) == {"dates": both["dates"]}
    inner = {"column": "register_time", "copies": "unknown"}
    assert unread_leads(_document(inner_snapshot=inner), _packet()) == {"units": ["amt"]}
    # Copies inside a partition are a question only a full snapshot raises.
    assert unread_leads(_document(time="incremental"), _packet()) == {"units": ["amt"]}


def test_the_copied_digest_says_the_material_was_read() -> None:
    packet = _packet()
    read = {**_document(), "profile_leads_digest": packet[SIDE_KEY]["leads_digest"]}
    assert unread_leads(read, packet) == {}
    assert unread_leads({**read, "profile_leads_digest": "0" * 16}, packet)


def test_a_packet_of_an_older_version_flags_nothing() -> None:
    side = {k: v for k, v in _packet()[SIDE_KEY].items() if k not in ("leads", "leads_digest")}
    assert unread_leads(_document(), {SIDE_KEY: side}) == {}
    assert unread_leads(_document(), {}) == {}


# ------------------------------------------------------------------------ the command line


@pytest.fixture(scope="module")
def packets(tmp_path_factory) -> Path:
    return demo_packets(tmp_path_factory.mktemp("leads"))


@pytest.fixture
def run_dir(tmp_path: Path, packets: Path) -> Path:
    """The demo run, its document written before the packet had a date lead."""
    import shutil

    directory = tmp_path / "run"
    shutil.copytree(packets, directory / "packets")
    document = copy.deepcopy(example(packets))
    document["summary"]["refresh"].update(time="snapshot", confidence="medium")
    write_json(directory / "docs" / f"{DEMO_TABLE}.json", document)
    write_json(directory / "packets" / DEMO_TABLE / "profile.json", side_file(_measured()))
    return directory


def _status(run_dir: Path) -> dict:
    assert run("semantic", "status", run_dir, "--json", run_dir / "s.json") == 0
    return read_json(run_dir / "s.json")


def _entry(run_dir: Path) -> dict:
    return next(e for e in _status(run_dir)["tables"] if e["table"] == DEMO_TABLE)


def test_status_flags_the_table_and_moves_no_stage(run_dir: Path, capsys) -> None:
    entry = _entry(run_dir)
    assert entry["stage"] == "valid" and entry["flags"] == ["leads_unread"]
    assert entry["unread_leads"] == {"dates": [{"column": "register_time", "distinct": 5}]}
    assert _status(run_dir)["summary"]["flags"]["leads_unread"] == [DEMO_TABLE]
    capsys.readouterr()
    assert run("semantic", "status", run_dir) == 0
    out = capsys.readouterr().out
    assert f"  leads_unread: {DEMO_TABLE} (dates: register_time 5)" in out.splitlines()
    assert run("semantic", "status", run_dir, "--next", "draft", "--out", run_dir / "n.json") == 0
    assert DEMO_TABLE not in str(read_json(run_dir / "n.json")["batches"])


def test_a_document_that_copies_the_digest_is_clean(run_dir: Path) -> None:
    path = run_dir / "docs" / f"{DEMO_TABLE}.json"
    side = read_json(run_dir / "packets" / DEMO_TABLE / "profile.json")
    write_json(path, {**read_json(path), "profile_leads_digest": side["leads_digest"]})
    entry = _entry(run_dir)
    assert (entry["stage"], entry["flags"]) == ("valid", []) and "unread_leads" not in entry
    assert run("semantic", "validate", run_dir / "docs", "--packets", run_dir / "packets") == 0


def test_section_7_asks_the_writer_to_copy_the_digest() -> None:
    from scope_lineage.semantics.packet_profile import render

    side = side_file(_measured(), [_unit("amt", "sql")])
    text = "\n".join(render(side))
    assert f"`profile_leads_digest` 写成 `{side['leads_digest']}`" in text
    assert "`register_time`" in text and "`amt`" in text
    assert "profile_leads_digest" not in "\n".join(render(side_file(_measured(distinct=1))))


def test_the_side_file_leaves_out_the_codes_the_column_does_not_hold() -> None:
    profile = _measured()
    table = {"table": "db.dim", "code_column": "c", "name_column": "n", "linked_by": "inferred", "meanings": {"1": "a"}}
    profile["columns"][0]["dimension"] = {**table, "filter": {"kind": "x"}, "other_meanings": {"2": "b"}}
    assert side_file(profile)["profile"]["columns"][0]["dimension"] == table
    assert "other_meanings" in profile["columns"][0]["dimension"]
