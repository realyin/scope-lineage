"""``kind: "source"`` in ``table-semantics/1``: a table the corpus only reads.

The schema holds the shape only: a source document has no producing task and no steps.
Every content rule (no rules, no upstream, no lineage sources) is ``semantic validate``'s,
so a writer gets them all in one round as per-item failures.
"""

from __future__ import annotations

from scope_lineage.semantics import DOC_FORMAT, schema_errors

from .table_semantics_demo import example


def _source_document() -> dict:
    document = example()
    document["kind"] = "source"
    document["table"] = "demo_ods.ods_core_customer_df"
    for key in ("task", "tasks", "steps"):
        document.pop(key, None)
    document["rules"] = []
    return document


def _errors(document) -> list[dict]:
    return schema_errors(document, DOC_FORMAT)


def test_a_source_document_needs_no_task_and_no_steps() -> None:
    assert _errors(_source_document()) == []


def test_a_document_without_kind_still_needs_steps_and_a_task() -> None:
    document = example()
    assert "kind" not in document and _errors(document) == []
    del document["steps"]
    assert [e["at"] for e in _errors(document)] == [""]
    document = example()
    document.pop("task", None)
    document.pop("tasks", None)
    assert any("task" in e["message"] for e in _errors(document))


def test_kind_takes_only_source() -> None:
    document = _source_document()
    document["kind"] = "written"
    assert "kind" in [e["at"] for e in _errors(document)]


def test_a_source_document_with_steps_or_a_task_fails_with_one_plain_message() -> None:
    for key, value in (("steps", ["读入"]), ("task", example().get("task") or {"name": "t"})):
        document = _source_document()
        document[key] = value
        errors = _errors(document)
        assert [e["at"] for e in errors] == [key]
        assert errors[0]["message"] == "源表文档（kind: source）不写 task / tasks / steps：源表没有生产任务与加工步骤；删掉这个键"
