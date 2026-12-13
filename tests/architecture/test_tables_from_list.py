"""``skills/scope-lineage-ontology/scripts/tables_from_list.py``: the owner's table list
(a plain list or a CSV) becomes ``tables.txt``."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = (Path(__file__).resolve().parents[2] / "skills" / "scope-lineage-ontology" / "scripts"
          / "tables_from_list.py")


@pytest.fixture(scope="module")
def module():
    spec = importlib.util.spec_from_file_location("tables_from_list", SCRIPT)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.mark.parametrize("text, names", [
    ("demo_ods.a_df\n# note\n\nlj.demo_dim.c_df\ndemo_ods.a_df\n", ["demo_ods.a_df", "demo_dim.c_df"]),
    ("table,owner\nspark_catalog.demo_ods.a_df,x\ndemo_dim.b_df,y\n", ["demo_ods.a_df", "demo_dim.b_df"]),
    ("名称,库表\n客户,demo_x.t1\n产品,demo_x.t2\n", ["demo_x.t1", "demo_x.t2"]),
    ("﻿demo_x.t1,客户\n", ["demo_x.t1"]),
    ("name\n", []),
])
def test_the_list_becomes_one_db_table_a_line(module, tmp_path, text, names) -> None:
    path = tmp_path / "list.csv"
    path.write_text(text, encoding="utf-8")
    assert module.table_names(str(path)) == names


def test_an_empty_list_exits_one(module, tmp_path, capsys) -> None:
    path = tmp_path / "list.txt"
    path.write_text("# nothing\n", encoding="utf-8")
    assert module.main([str(path)]) == 1
    assert "no table named" in capsys.readouterr().err
