"""``table_detail_to_profile.py``: a column's long description and the platform's key marks."""

from __future__ import annotations

import json

from .test_table_detail_to_profile import column, export, field, load, module, run, valid  # noqa: F401


def described(name, text, **marks) -> dict:
    return {**field(name), "description": text, "platform_constraint": marks}


def test_a_long_description_is_kept_with_its_people_masked(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[described("order_no", "订单号，问 Someone 13800001111 a@b.com"), described("status", "  ")])
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert valid(profile)
    assert column(profile, "order_no")["description"] == "订单号，问 <person> <phone> <email>"
    assert "description" not in column(profile, "status")


def test_an_empty_probe_keeps_the_description(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[described("order_no", "订单号", isPk=True)])
    doc["overview"].update(row_count=0, stats_status="empty")
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert column(profile, "order_no")["description"] == "订单号"
    assert profile["platform"]["primary_key"] == ["order_no"]


def test_only_a_real_true_makes_a_key_and_a_misplaced_mark_is_reported(module, tmp_path) -> None:  # noqa: F811
    doc = export(fields=[described("a", "", isPk=True), described("b", "", isPk="true"), described("c", "", isPk=False),
                         described("d", "", isPk="STRING"), described("e", "", isPk=""), field("f")])
    _, path = run(module, tmp_path, doc)
    profile = load(path)
    assert valid(profile)
    assert profile["platform"]["primary_key"] == ["a", "b"]
    assert [d for d in profile["dropped"] if "primary key" in d["what"]] == [
        {"what": "primary key mark of d", "reason": "it holds neither true nor false"}]
    _, path = run(module, tmp_path, export())
    assert "primary_key" not in load(path)["platform"]


def test_the_written_structure_has_the_description(module, tmp_path) -> None:  # noqa: F811
    run(module, tmp_path, export(fields=[described("order_no", "订单号，a@b.com"), field("status")]))
    out = tmp_path / "schema"
    assert module.main([str(tmp_path / "in"), str(tmp_path / "out"), "--schema-out", str(out)]) == 0
    columns = {c["name"]: c for c in json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))["schema"]}
    assert columns["order_no"]["description"] == "订单号，<email>" and "description" not in columns["status"]
