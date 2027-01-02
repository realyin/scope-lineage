"""Check 15 and a platform's declared primary key (``platform.primary_key``).

The key is somebody's mark on the platform, not a measurement. It is worth a second look at
the document's grain in two cases only, both with the key itself measured unique: it is part
of the grain, so the grain may name too much; or the grain has measured duplicates, so it
names too little. Partition columns are set aside. A hint never fails a document."""

from __future__ import annotations

import pytest

from .table_semantics_demo import DEMO_TABLE, example, packet_of, read_json
from .test_packet_table_profiles import lineage, packed, profile, validate  # noqa: F401

HINT = "平台登记的主键"


def counted(*columns, duplicates=0, null_keys=False) -> dict:
    return {"columns": list(columns), "duplicate_groups": duplicates, "duplicate_rows": duplicates,
            "keys_have_null_or_empty": null_keys}


def hints(tmp_path, lineage, key, tests, grain, unique="unknown") -> list[str]:  # noqa: F811
    doc = profile(grain_tests=tests)
    if key:
        doc["platform"]["primary_key"] = key
    packets = packed(tmp_path, lineage, doc)
    document = example(packets)
    document["summary"]["row"].update(grain_columns=grain, unique=unique)
    entry = validate(tmp_path, packets, document)
    found = [f for f in entry["failures"] if f["check"] == "profile" and HINT in f["message"]]
    assert all(f["status"] == "warn" for f in found)
    return [f["message"] for f in found]


@pytest.mark.parametrize("key, tests, grain", [
    (["customer_id"], [counted("customer_id")], ["customer_id", "gender_cd"]),
    (["CUSTOMER_ID", "dt"], [counted("customer_id")], ["customer_id", "gender_cd", "dt"]),
    (["customer_id"], [counted("customer_id"), counted("gender_cd", duplicates=4)], ["gender_cd"]),
])
def test_a_key_measured_unique_questions_a_wider_or_a_repeated_grain(tmp_path, lineage, key, tests, grain) -> None:  # noqa: F811
    found = hints(tmp_path, lineage, key, tests, grain)
    assert len(found) == 1 and "customer_id" in found[0].lower()


@pytest.mark.parametrize("key, tests, grain", [
    (None, [counted("customer_id")], ["customer_id", "gender_cd"]),                              # nothing declared
    (["customer_id"], [], ["customer_id", "gender_cd"]),                                        # never tested
    (["customer_id"], [counted("customer_id", duplicates=2)], ["customer_id", "gender_cd"]),     # the key repeats
    (["customer_id"], [counted("customer_id"), counted("dt", "customer_id", duplicates=2)], ["customer_id", "gender_cd"]),
    (["customer_id"], [counted("customer_id", null_keys=True)], ["customer_id", "gender_cd"]),
    (["customer_id"], [counted("customer_id")], ["customer_id", "dt"]),                          # the same key
    (["customer_id"], [counted("customer_id")], ["gender_cd"]),                                  # merely another key
    (["dt"], [counted("dt")], ["customer_id"]),                                                  # partition only
])
def test_otherwise_the_key_says_nothing(tmp_path, lineage, key, tests, grain) -> None:  # noqa: F811
    assert hints(tmp_path, lineage, key, tests, grain) == []


def test_the_key_is_shown_as_declared_and_stays_out_of_the_digest(tmp_path, lineage) -> None:  # noqa: F811
    plain, marked = profile(), profile()
    marked["platform"]["primary_key"] = ["customer_id"]
    before, after = packed(tmp_path, lineage, plain, name="a"), packed(tmp_path, lineage, marked, name="b")
    assert packet_of(before)["packet_digest"] == packet_of(after)["packet_digest"]
    assert read_json(after / DEMO_TABLE / "profile.json")["profile"]["platform"]["primary_key"] == ["customer_id"]
    assert HINT in (after / DEMO_TABLE / "packet.md").read_text(encoding="utf-8")
    assert HINT not in (before / DEMO_TABLE / "packet.md").read_text(encoding="utf-8")
