"""What an answer needs when nobody settled the business definition: an attribute's other names
(``synonyms``), how two measures differ (``contrasts``) and the columns over which a table
repeats one number (``repeats_over``) -- from the catalog's files to the built document and
the fetch pack. All three are optional; a catalog without them builds what it always built.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scope_lineage.catalog import build_ontology, load_catalog, validate_catalog
from scope_lineage.catalog.build import ontology_findings
from scope_lineage.catalog.fragment import check_fragment
from scope_lineage.catalog.merge import merge_fragments
from scope_lineage.render.catalog_context import context_pack, render_context_text

from .catalog_demo import copy_demo, item, mutate
from .test_catalog_profile_evidence import _profile, _write_profiles
from .changes_demo import add, apply, change, changes, make_run, merge_ops, remove, undo, update, write_change

LOAN = "demo_dwd.dwd_lending_loan_df"
PRINCIPAL, PENALTY = "attr:loan.principal", "attr:loan.overdue_penalty"
CONTRAST = {"with": PENALTY, "how": "本金是借出的钱，不含罚息"}


def _with_fields(tmp_path: Path, attribute=lambda a: None, binding=lambda b: None, table=lambda r: None) -> Path:
    """The demo, its loan table one row a loan and term (``term_no``), ``change`` applied to the
    principal attribute, its binding on that table and the table."""
    root = copy_demo(tmp_path)

    def concepts(data):
        loan = item(data["concepts"], "concept:loan")
        attribute(item(loan["attributes"], PRINCIPAL))

    def mapping(data):
        rep = item(data["representations"], "table", LOAN)
        rep["grain"]["extra"] = ["term_no"]
        rep["bindings"].append({"column": "term_no", "to": "technical"})
        binding(item(rep["bindings"], "column", "principal_amt"))
        table(rep)

    mutate(root, "concepts/lending.yaml", concepts)
    mutate(root, "mapping/lending.yaml", mapping)
    return root


def _full(tmp_path: Path) -> Path:
    return _with_fields(
        tmp_path, lambda a: a.update(synonyms=["借款金额", "放款本金"], contrasts=[dict(CONTRAST)], status="drafted"),
        lambda b: b.update(repeats_over=["term_no"], status="drafted"))


def _errors(root: Path) -> list[str]:
    return [e.rule for e in validate_catalog(load_catalog(root)).errors]


def _warnings(root: Path) -> list[str]:
    return [w.rule for w in validate_catalog(load_catalog(root)).warnings]


def _attribute(document: dict, attribute_id: str) -> dict:
    return next(a for c in document["concepts"] for a in c["attributes"] if a["id"] == attribute_id)


def _binding(document: dict, table: str, column: str) -> dict:
    return item(item(document["representations"], "table", table)["bindings"], "column", column)


# ------------------------------------------------------------------- build


def test_the_document_carries_the_three_fields_as_written(tmp_path: Path) -> None:
    document = build_ontology(load_catalog(_full(tmp_path)))
    principal = _attribute(document, PRINCIPAL)
    assert principal["synonyms"] == ["借款金额", "放款本金"]
    assert principal["contrasts"] == [CONTRAST]
    assert _binding(document, LOAN, "principal_amt")["repeats_over"] == ["term_no"]
    assert ontology_findings(document) == []


def test_a_catalog_without_them_gains_no_key(tmp_path: Path) -> None:
    text = json.dumps(build_ontology(load_catalog(copy_demo(tmp_path))))
    assert "contrasts" not in text and "repeats_over" not in text
    assert "synonyms" not in json.dumps(_attribute(json.loads(text), PRINCIPAL))


def test_an_empty_list_of_names_says_nothing_and_an_empty_repeats_over_says_checked(tmp_path: Path) -> None:
    document = build_ontology(load_catalog(_with_fields(
        tmp_path, lambda a: a.update(synonyms=[], contrasts=[]), lambda b: b.update(repeats_over=[]))))
    assert not {"synonyms", "contrasts"} & set(_attribute(document, PRINCIPAL))
    assert _binding(document, LOAN, "principal_amt")["repeats_over"] == []


# --------------------------------------------------------------- validation


@pytest.mark.parametrize("change, rule", [
    (lambda a: a.update(contrasts=[{"with": "attr:loan.nothing", "how": "x"}]), "attribute_contrasts"),
    (lambda a: a.update(contrasts=[{"with": PRINCIPAL, "how": "x"}]), "attribute_contrasts"),
    (lambda a: a.update(contrasts=[{"with": "attr:loan.loan_status", "how": "x"}]), "attribute_contrasts"),
    (lambda a: a.update(contrasts=[CONTRAST, {**CONTRAST, "how": "y"}]), "attribute_contrasts"),
    (lambda a: a.update(contrasts=[{"with": PENALTY}]), "schema"),
    (lambda a: a.update(contrasts=[{"with": PENALTY, "how": ""}]), "schema"),
    (lambda a: a.update(synonyms=["借款金额", " 本金 "]), "attribute_synonyms"),
    (lambda a: a.update(synonyms=["ＡＢＣ", "abc"]), "attribute_synonyms"),
    (lambda a: a.update(synonyms="本金"), "schema"),
])
def test_a_name_or_a_difference_that_cannot_hold_is_an_error(tmp_path: Path, change, rule: str) -> None:
    assert _errors(_with_fields(tmp_path, change)) == [rule]


def test_a_difference_is_only_said_of_a_measure(tmp_path: Path) -> None:
    root = copy_demo(tmp_path)
    mutate(root, "concepts/lending.yaml", lambda data: item(
        item(data["concepts"], "concept:loan")["attributes"], "attr:loan.loan_status",
    ).update(contrasts=[dict(CONTRAST)]))
    assert _errors(root) == ["attribute_contrasts"]


@pytest.mark.parametrize("columns", [["no_such_column"], ["customer_id"], ["principal_amt"], ["dt"]])
def test_repeats_over_names_columns_of_the_tables_grain(tmp_path: Path, columns: list) -> None:
    assert _errors(_with_fields(tmp_path, binding=lambda b: b.update(repeats_over=columns))) == ["binding_repeats_over"]


def test_repeats_over_reads_names_ignoring_case_and_takes_a_grain_identifier(tmp_path: Path) -> None:
    root = _with_fields(tmp_path, binding=lambda b: b.update(repeats_over=["TERM_NO", "loan_no"]))
    assert _errors(root) == []


def test_repeats_over_is_only_said_of_a_measure(tmp_path: Path) -> None:
    def status(rep):
        item(rep["bindings"], "column", "loan_status")["repeats_over"] = ["term_no"]

    assert _errors(_with_fields(tmp_path, table=status)) == ["binding_repeats_over"]


def test_a_grain_the_catalog_cannot_spell_out_makes_it_a_warning(tmp_path: Path) -> None:
    """``extra`` may hold words instead of a column: which columns make a row is then not known."""
    root = _with_fields(
        tmp_path, binding=lambda b: b.update(repeats_over=["term_no"]),
        table=lambda r: r["grain"].update(extra=["one row a term"]))
    assert _errors(root) == []
    assert "repeats_over_grain_unknown" in _warnings(root)


# ------------------------------------------------------ fragments and changes


def _fragment() -> dict:
    return {
        "doc_format": "catalog-fragment/1", "group": "extra",
        "attributes": {"concept:loan": [{
            "id": "attr:loan.fee", "name": "手续费", "definition": "A fee.", "category": "measure",
            "type": "decimal(18,2)", "synonyms": ["服务费"], "contrasts": [{"with": PRINCIPAL, "how": "费用，不是本金"}],
        }]},
        "representations": [{
            "table": "demo_dwd.dwd_lending_fee_df", "concept": "concept:loan", "kind": "extension",
            "grain": {"identifiers": ["id:loan_no"], "extra": ["term_no"], "source": "inferred"},
            "time": "snapshot", "table_status": "active",
            "bindings": [
                {"column": "loan_no", "to": "identifier", "ref": "id:loan_no"},
                {"column": "term_no", "to": "technical"},
                {"column": "fee_amt", "to": "attribute", "ref": "attr:loan.fee", "repeats_over": ["term_no"]},
            ],
        }],
    }


def test_a_fragment_brings_them_into_the_catalog(tmp_path: Path) -> None:
    fragment = _fragment()
    assert check_fragment(fragment, "extra.json") == []
    catalog = load_catalog(copy_demo(tmp_path))
    assert merge_fragments(catalog, [("extra.json", fragment)]).ok
    document = build_ontology(catalog)
    assert _attribute(document, "attr:loan.fee")["synonyms"] == ["服务费"]
    assert _binding(document, "demo_dwd.dwd_lending_fee_df", "fee_amt")["repeats_over"] == ["term_no"]


def _run(tmp_path: Path) -> Path:
    run = make_run(tmp_path)
    source = _full(tmp_path / "source")
    for name in ("concepts/lending.yaml", "mapping/lending.yaml"):
        (run / "merged" / name).write_bytes((source / name).read_bytes())
    return run


def _built(run: Path) -> dict:
    return build_ontology(load_catalog(run / "merged"))


def test_a_change_adds_and_takes_back_one_entry(tmp_path: Path) -> None:
    run = _run(tmp_path)
    target = {"kind": "attribute", "id": PRINCIPAL}
    before = _built(run)
    assert apply(run, update(target, "synonyms", add=["贷款额"]),
                 update(target, "contrasts", remove=[CONTRAST]), basis="material") == 0
    principal = _attribute(_built(run), PRINCIPAL)
    assert principal["synonyms"][-1] == "贷款额" and "contrasts" not in principal
    assert principal["status"] == "drafted"
    assert undo(run, 1) == 0
    assert _built(run) == before


def test_what_a_contrast_or_repeats_over_names_is_not_removed_under_it(tmp_path: Path, capsys) -> None:
    run = _run(tmp_path)
    assert apply(run, remove({"kind": "binding", "table": LOAN, "column": "term_no"})) != 0
    assert "repeats_over" in "".join(capsys.readouterr())
    assert apply(run, remove({"kind": "attribute", "id": PENALTY})) != 0
    assert "contrasts" in "".join(capsys.readouterr())


def test_merging_the_two_contrasted_measures_drops_the_contrast_and_keeps_the_names(tmp_path: Path) -> None:
    run = _run(tmp_path)
    assert apply(run, merge_ops({"kind": "attribute", "id": PENALTY}, PRINCIPAL)) == 0
    principal = _attribute(_built(run), PRINCIPAL)
    assert "contrasts" not in principal
    assert principal["synonyms"] == ["借款金额", "放款本金"]  # the merged one registered no other name
    other = _run(tmp_path / "other")
    assert apply(other, merge_ops({"kind": "attribute", "id": PRINCIPAL}, PENALTY)) == 0
    assert _attribute(_built(other), PENALTY)["synonyms"] == ["本金", "借款金额", "放款本金"]


# ----------------------------------------------------------------- the pack


@pytest.fixture
def document(tmp_path: Path) -> dict:
    return build_ontology(load_catalog(_full(tmp_path)))


def _column(document: dict, column: str, **options) -> tuple[dict, str]:
    pack = context_pack(document, None, columns=[f"{LOAN}.{column}"], **options)
    return pack["columns"][0]["catalog"], render_context_text(pack)


def test_the_column_shows_all_three_as_unconfirmed(document: dict) -> None:
    catalog, text = _column(document, "principal_amt")
    assert catalog["synonyms"] == ["借款金额", "放款本金"]
    assert catalog["contrasts"] == [{"with": {"id": PENALTY, "name": "逾期罚息"}, "how": CONTRAST["how"],
                                    "unconfirmed": True}]
    assert catalog["repeats_over"] == ["term_no"]
    assert catalog["unconfirmed"] == ["synonyms", "repeats_over"]
    assert "别名：借款金额、放款本金（目录草拟，未经确认）" in text
    assert f"与 逾期罚息（{PENALTY}）的区别：{CONTRAST['how']}（目录草拟，未经确认）" in text
    assert "只在 term_no 上不同的几行存的是同一笔数，直接相加会重复" in text


def test_confirmed_ones_carry_no_mark(document: dict) -> None:
    found = copy.deepcopy(document)
    _attribute(found, PRINCIPAL)["status"] = "confirmed"
    _binding(found, LOAN, "principal_amt")["status"] = "confirmed"
    assert "未经确认" not in _column(found, "principal_amt")[1]


def test_the_other_measure_shows_the_difference_written_on_the_first(document: dict) -> None:
    catalog, text = _column(document, "penalty_amt")
    assert catalog["contrasts"] == [
        {"with": {"id": PRINCIPAL, "name": "本金"}, "how": CONTRAST["how"], "unconfirmed": True,
         "said_by": PRINCIPAL}]
    assert f"与 本金（{PRINCIPAL}）的区别（写在对方上）：{CONTRAST['how']}" in text


def test_the_table_says_which_measures_repeat_even_when_brief(document: dict) -> None:
    for brief in (False, True):
        pack = context_pack(document, None, tables=[LOAN], brief=brief)
        assert pack["tables"][0]["repeats"] == [
            {"repeats_over": ["term_no"], "columns": ["principal_amt"], "unconfirmed": ["principal_amt"]}]
        assert "principal_amt 只在 term_no 上不同的几行存的是同一笔数" in render_context_text(pack)


def _nothing_repeats(document: dict, source: str) -> dict:
    found = copy.deepcopy(document)
    _binding(found, LOAN, "principal_amt")["repeats_over"] = []
    next(r for r in found["representations"] if r["table"] == LOAN)["grain"]["source"] = source
    return found


def test_checked_columns_are_said_to_be_checked(document: dict) -> None:
    found = _nothing_repeats(document, "proven")
    assert "已核对：不同的行存的不是同一笔数" in _column(found, "principal_amt")[1]
    text = render_context_text(context_pack(found, None, tables=[LOAN]))
    assert "principal_amt 已核对：不同的行存的不是同一笔数" in text


def test_checked_is_not_said_where_nobody_knows_what_makes_a_row(document: dict) -> None:
    found = _nothing_repeats(document, "inferred")
    catalog, column = _column(found, "principal_amt")
    table = render_context_text(context_pack(found, None, tables=[LOAN]))

    assert catalog["repeats_over"] == [] and catalog["row_unproven"] is True
    for text in (column, table):
        assert "已核对" not in text
        assert "这张表的一行由哪几列确定没有证明" in text


MEASURED = {"columns": ["loan_no", "term_no"], "status": "duplicates", "duplicate_groups": 7, "covers": "whole_table"}


def _with_key(document: dict, over: list, **measured) -> dict:
    """The built demo with ``over`` on the principal and the platform's count of the grain key."""
    found = copy.deepcopy(document)
    _binding(found, LOAN, "principal_amt")["repeats_over"] = over
    found.setdefault("evidence", {}).setdefault("representations", {}).setdefault(LOAN, {})["key_uniqueness"] = {
        **MEASURED, **measured}
    return found


@pytest.mark.parametrize("status", ["duplicates", "keys_null"])
def test_an_empty_list_promises_nothing_where_the_grain_was_measured_to_repeat(document: dict, status: str) -> None:
    found = _with_key(document, [], status=status)
    catalog, text = _column(found, "principal_amt")
    assert catalog["row_unproven"] is True and catalog["duplicate_groups"] == 7
    for said in (text, render_context_text(context_pack(found, None, tables=[LOAN], brief=True))):
        assert "没有证明（实测粒度列有 7 组重复）" in said
        assert "已核对：不同的行存的不是同一笔数" not in said


def test_a_list_that_names_columns_is_not_hedged(document: dict) -> None:
    catalog, text = _column(_with_key(document, ["term_no"]), "principal_amt")
    assert "row_unproven" not in catalog and "直接相加会重复" in text


def test_a_value_nobody_adds_up_is_told_to_be_read_once_not_added(document: dict) -> None:
    found = copy.deepcopy(document)
    _attribute(found, PRINCIPAL)["additivity"] = "non_additive"
    pack = context_pack(found, None, tables=[LOAN], columns=[f"{LOAN}.principal_amt"])
    assert pack["tables"][0]["repeats"][0]["additivity"] == "non_additive"
    assert pack["columns"][0]["catalog"]["repeats_additivity"] == "non_additive"
    text = render_context_text(pack)
    assert text.count("只在 term_no 上不同的几行存的是同一个值：取其中一行，这个值本来就不能相加") == 2
    assert "取一行再加" not in text


def test_a_brief_pack_shows_the_first_few_and_counts_the_rest(document: dict) -> None:
    found = copy.deepcopy(document)
    principal = _attribute(found, PRINCIPAL)
    principal["synonyms"] = [f"名{n}" for n in range(12)]
    principal["contrasts"] = [{"with": PENALTY, "how": f"区别{n}"} for n in range(9)]
    full, brief = _column(found, "principal_amt"), _column(found, "principal_amt", brief=True)
    assert len(full[0]["synonyms"]) == 12 and "名11" in full[1] and "区别8" in full[1]
    assert "名5" not in brief[1] and "另有 7 个" in brief[1]
    assert "区别3" not in brief[1] and "另有 6 条" in brief[1]


def test_a_metric_says_on_which_of_its_tables_the_measure_repeats(document: dict) -> None:
    found = copy.deepcopy(document)
    found["metrics"].append({
        "id": "metric:principal_sum", "name": "本金合计", "definition": "x", "on": "concept:loan", "measure": PRINCIPAL,
        "aggregation": "sum", "constraints": [], "dimensions": [], "status": "drafted", "source": None, "evidence": []})
    pack = context_pack(found, None, concepts=["concept:loan"])
    metric = item(pack["concepts"][0]["metrics"], "metric:principal_sum")
    assert metric["measure"]["repeats"] == [{"column": f"{LOAN}.principal_amt", "repeats_over": ["term_no"],
                                             "unconfirmed": True}]
    assert f"{LOAN}.principal_amt 只在 term_no 上不同的几行存的是同一笔数" in render_context_text(pack)


def test_a_document_without_them_packs_what_it_always_packed(tmp_path: Path) -> None:
    plain = build_ontology(load_catalog(copy_demo(tmp_path)))
    pack = context_pack(plain, None, tables=[LOAN], columns=[f"{LOAN}.principal_amt"], concepts=["concept:loan"])
    text = json.dumps(pack, ensure_ascii=False) + render_context_text(pack)
    assert not any(word in text for word in ("repeats", "contrasts", "别名", "同一笔数", "values_elsewhere"))


def test_material_writes_no_draft_where_the_reader_would_take_it_for_confirmed(tmp_path, capsys) -> None:
    """The demo's attribute has no status and its concept is confirmed: a drafted name there
    would read as the owner's. The owner may write it."""
    run = make_run(tmp_path)
    target = {"kind": "attribute", "id": PRINCIPAL}
    column = {"kind": "binding", "table": LOAN, "column": "principal_amt"}
    for op in (update(target, "synonyms", add=["借款金额"]), update(target, "contrasts", value=[CONTRAST]),
               update(column, "repeats_over", value=[])):
        assert apply(run, op, basis="material", evidence=["demo"]) == 1
        assert "only a change with basis owner" in "".join(capsys.readouterr())
    assert apply(run, update(target, "contrasts", value=[CONTRAST])) == 0


def test_material_fills_an_attribute_that_is_itself_a_draft(tmp_path) -> None:
    run = make_run(tmp_path)
    mutate(run / "merged", "concepts/lending.yaml", lambda data: item(
        item(data["concepts"], "concept:loan")["attributes"], PRINCIPAL).update(status="drafted"))
    change = update({"kind": "attribute", "id": PRINCIPAL}, "synonyms", add=["借款金额"])
    assert apply(run, change, basis="material", evidence=["demo"]) == 0
    assert _attribute(build_ontology(load_catalog(run / "merged")), PRINCIPAL)["status"] == "drafted"


# ---- "does not repeat" needs a row that is proven to be one ------------------------------------


def _drafted_run(tmp_path: Path, source: str) -> Path:
    """A run whose loan table and its bindings are drafts, its grain known from ``source``."""
    run = make_run(tmp_path)

    def mapping(data):
        rep = item(data["representations"], "table", LOAN)
        rep["status"], rep["grain"]["source"] = "drafted", source
        item(rep["bindings"], "column", "principal_amt")["status"] = "drafted"

    mutate(run / "merged", "mapping/lending.yaml", mapping)
    return run


def _profiles(directory: Path, groups: int) -> Path:
    """One platform profile of the loan table, its key tested."""
    return _write_profiles(directory, {LOAN: _profile(LOAN, grain=[(["loan_no"], groups, False)])})


COLUMN = {"kind": "binding", "table": LOAN, "column": "principal_amt"}
NOTHING_REPEATS = update(COLUMN, "repeats_over", value=[])


@pytest.mark.parametrize("source,code", [("proven", 0), ("declared", 1), ("inferred", 1)])
def test_material_says_nothing_repeats_only_where_the_row_is_proven(tmp_path, capsys, source: str, code: int) -> None:
    run = _drafted_run(tmp_path, source)
    assert apply(run, NOTHING_REPEATS, basis="material", evidence=["demo"]) == code
    if code:
        said = capsys.readouterr().err
        assert "leave repeats_over out" in said and "--table-profiles" in said
        assert apply(run, NOTHING_REPEATS) == 0  # the owner may say it


@pytest.mark.parametrize("source,groups,code", [("inferred", 0, 0), ("proven", 5, 1)])
def test_what_was_measured_of_the_key_decides(tmp_path, capsys, source: str, groups: int, code: int) -> None:
    run = _drafted_run(tmp_path, source)
    document = write_change(run, change(NOTHING_REPEATS, basis="material", evidence=["demo"]))
    profiles = _profiles(tmp_path / "profiles", groups)
    assert changes("apply", run, document, "--table-profiles", profiles) == code
    assert ("5 group(s)" in capsys.readouterr().err) is bool(code)


def test_the_profiles_of_the_run_are_found_without_the_option(tmp_path) -> None:
    run = _drafted_run(tmp_path, "inferred")
    _profiles(run / "inputs" / "profiles", 0)
    assert apply(run, NOTHING_REPEATS, basis="material", evidence=["demo"]) == 0


def test_naming_the_columns_it_repeats_over_needs_no_proof(tmp_path) -> None:
    run = _drafted_run(tmp_path, "inferred")
    mutate(run / "merged", "mapping/lending.yaml", lambda data: item(
        data["representations"], "table", LOAN)["grain"].update(extra=["dt"]))
    assert apply(run, update(COLUMN, "repeats_over", value=["dt"]), basis="material", evidence=["demo"]) == 0


def test_a_binding_added_with_the_empty_list_is_held_to_the_same(tmp_path, capsys) -> None:
    run = _drafted_run(tmp_path, "inferred")
    added = {"kind": "binding", "table": LOAN, "column": "principal_again"}
    entry = {"column": "principal_again", "to": "attribute", "ref": PRINCIPAL, "status": "drafted", "repeats_over": []}
    assert apply(run, add(added, entry), basis="material", evidence=["demo"]) == 1
    assert "leave repeats_over out" in capsys.readouterr().err


def test_the_gate_and_the_reader_judge_a_row_alike() -> None:
    """Were they to differ, a list could be accepted that no reader believes."""
    from types import SimpleNamespace

    from scope_lineage.catalog.row_evidence import rows_proven
    from scope_lineage.render.catalog_answering import nothing_repeats_doubted

    for source in ("proven", "declared", "inferred"):
        for status in (None, "unique", "duplicates", "keys_null", "untested"):
            measured = {"status": status} if status else {}
            view = SimpleNamespace(rep_evidence=lambda _table, m=measured: {"key_uniqueness": m})
            rep = {"table": LOAN, "grain": {"source": source}}
            assert rows_proven(rep, measured) is not nothing_repeats_doubted(view, rep, {"repeats_over": []})


def test_a_difference_told_on_both_sides_is_a_warning(tmp_path: Path) -> None:
    """Two sentences about one pair can disagree, and the reader is shown both."""
    def both(data):
        attributes = item(data["concepts"], "concept:loan")["attributes"]
        item(attributes, PRINCIPAL)["contrasts"] = [dict(CONTRAST)]
        item(attributes, PENALTY)["contrasts"] = [{"with": PRINCIPAL, "how": "罚息已含在本金里"}]

    root = copy_demo(tmp_path)
    mutate(root, "concepts/lending.yaml", both)
    (finding,) = [w for w in validate_catalog(load_catalog(root)).warnings if w.rule == "contrast_told_twice"]
    assert CONTRAST["how"] in finding.message and "罚息已含在本金里" in finding.message
    assert "contrast_told_twice" not in _warnings(_one_sided(tmp_path / "one"))


def _one_sided(directory: Path) -> Path:
    directory.mkdir()
    return _with_fields(directory, lambda a: a.update(contrasts=[dict(CONTRAST)]))
