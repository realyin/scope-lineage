"""The dimension tables column comments name, listed for the drafter as concept leads."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from scope_lineage.catalog import digest_tables
from scope_lineage.catalog.dimension_references import dimension_references
from scope_lineage.cli import main

from .table_semantics_demo import EXAMPLE, demo_packets, packet_of, read_json, write_json


def _found(*columns: tuple) -> list[dict]:
    return dimension_references([(table, column, category, [text]) for table, column, category, text in columns])


def test_a_dimension_two_tables_name_is_listed_with_its_key_and_columns() -> None:
    [found] = _found(
        ("d.loan", "branch_cd", "descriptive", "网点代码 dim.dim_branch[branch_cd]"),
        ("d.repay", "branch", "descriptive", "还款网点:[dim.dim_branch.branch_cd]"),
        ("d.repay", "amt", "measure", "金额"),
    )
    assert found == {"table": "dim.dim_branch", "key": "branch_cd",
                     "columns": ["d.loan.branch_cd", "d.repay.branch"], "tables": 2}


def test_one_table_naming_it_is_no_lead() -> None:
    assert _found(("d.loan", "a", "descriptive", "dim.dim_branch[branch_cd]"),
                  ("d.loan", "b", "descriptive", "dim.dim_branch[branch_cd]")) == []


def test_spellings_of_one_name_with_one_key_are_one_lead() -> None:
    [found] = _found(
        ("d.a", "vendor", "descriptive", "供应商dim.dim_vendor[vendor_no]"),
        ("d.b", "vendor", "descriptive", "dim.dim_vendor[vendor_no]"),
        ("d.c", "vendor", "descriptive", "dim.dim_vednor[vendor_no]"),
    )
    assert found["table"] == "dim.dim_vendor" and found["tables"] == 3
    assert found["spellings"] == ["dim.dim_vednor", "dim.dim_vendor"]
    # a near name with another key is another table
    assert len(_found(("d.a", "x", None, "dim.dim_vendor[vendor_no]"), ("d.b", "x", None, "dim.dim_vendor[vendor_no]"),
                      ("d.a", "y", None, "dim.dim_vendors[set_no]"), ("d.b", "y", None, "dim.dim_vendors[set_no]"))) == 2


def test_calendars_code_dictionaries_and_combinations_are_left_out() -> None:
    for text, category in (
        ("yyyy-MM-dd dim.dim_date", "time"),
        ("状态 dim.dim_dict[dict_type=OrderStatus]", "state"),
        ("dim_dict:dict_type='OrderStatus'", "state"),
        ("dim.dim_item_shop[item_cd+shop_no]", "descriptive"),
    ):
        assert _found(("d.a", "x", category, text), ("d.b", "x", category, text)) == [], text
    # one reference with a condition makes the table a dictionary for every other one
    assert _found(("d.a", "x", "state", "dim.dim_dict"), ("d.b", "x", "state", "dim.dim_dict"),
                  ("d.c", "x", "state", "dim.dim_dict[dict_type=A]")) == []


def _documents() -> list[dict]:
    first = copy.deepcopy(read_json(EXAMPLE))
    second = copy.deepcopy(first)
    second["table"] = "demo_dwd.dwd_second_df"
    return [first, second]


def test_the_digest_lists_them_only_when_there_are_any(tmp_path: Path) -> None:
    documents = _documents()
    assert "dimension_references" not in digest_tables(documents)
    for document in documents:
        next(c for c in document["columns"] if c["column"] == "gender_cd")["meaning"] = "网点 dim.dim_branch[branch_cd]"
    [found] = digest_tables(documents)["dimension_references"]
    assert found["table"] == "dim.dim_branch" and found["tables"] == 2


def test_the_command_reads_the_comments_and_descriptions(tmp_path: Path) -> None:
    packets = demo_packets(tmp_path)
    for document, key in zip(_documents(), ("comment", "description")):
        table = document["table"]
        write_json(tmp_path / "docs" / f"{table}.json", document)
        packet = packet_of(packets)
        next(c for c in packet["target"]["columns"] if c["name"] == "gender_cd")[key] = "网点 dim.dim_branch[branch_cd]"
        write_json(tmp_path / "read" / table / "packet.json", {**packet, "table": table})
    assert main(["catalog", "digest", str(tmp_path / "docs"), "--packets", str(tmp_path / "read"),
                 "--out", str(tmp_path / "out")]) == 0
    digest = json.loads((tmp_path / "out" / "digest.json").read_text(encoding="utf-8"))
    assert digest["dimension_references"][0]["tables"] == 2
    page = (tmp_path / "out" / "digest.md").read_text(encoding="utf-8")
    assert "## Dimension tables the columns name (1)" in page and "- dim.dim_branch [branch_cd]: 2 table(s)" in page
