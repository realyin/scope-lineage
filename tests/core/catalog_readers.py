"""What every catalog reader prints for one built document, as text keyed by a name.

``fixtures/observed/readers.json`` holds the sha256 of each output for
``fixtures/catalog/ontology.json`` (no observation) as the code printed them before readers
showed recorded data checks (generated on 0.30.0). A reader change that alters them is
deliberate and regenerates the file:
``python -m tests.core.catalog_readers > tests/core/fixtures/observed/readers.json``.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from scope_lineage.render.catalog_browse import concept_neighbourhood
from scope_lineage.render.catalog_context import context_pack, render_context_text
from scope_lineage.render.catalog_query import query_catalog
from scope_lineage.render.catalog_search import search_catalog

FIXTURE = Path(__file__).parent / "fixtures" / "catalog"
DIGESTS = Path(__file__).parent / "fixtures" / "observed" / "readers.json"
SEMANTICS = Path(__file__).resolve().parents[2] / "examples" / "table-semantics"


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def semantics() -> dict:
    return {p.stem.lower(): json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(SEMANTICS.glob("*.json"))}


def reader_outputs(document: dict, docs: dict | None = None) -> dict[str, str]:
    tables = [r["table"] for r in document["representations"]]
    concepts = [c["id"] for c in document["concepts"]]
    found: dict[str, str] = {}
    for brief in (False, True):
        pack = context_pack(document, docs, tables=tables, brief=brief)
        found[f"context/all/{brief}.json"] = _json(pack)
        found[f"context/all/{brief}.txt"] = render_context_text(pack)
    for concept in concepts:
        pack = context_pack(document, docs, concepts=[concept])
        found[f"context/{concept}.txt"] = render_context_text(pack)
        found[f"neighbourhood/{concept}"] = _json(concept_neighbourhood(document, concept))
        for kind in ("concept", "related", "carriers"):
            found[f"query/{kind}/{concept}"] = _json(query_catalog(document, kind, concept))
    for table in tables:
        found[f"query/table/{table}"] = _json(query_catalog(document, "table", table))
    for identifier in document["identifiers"]:
        found[f"query/identifier/{identifier['id']}"] = _json(
            query_catalog(document, "identifier", identifier["id"]))
    for text in ("loan", "customer status", "repayment amount"):
        found[f"search/{text}"] = _json(search_catalog(document, text, docs))
    return found


def digests(outputs: dict[str, str]) -> dict[str, str]:
    return {name: hashlib.sha256(text.encode("utf-8")).hexdigest()
            for name, text in outputs.items()}


if __name__ == "__main__":
    document = json.loads((FIXTURE / "ontology.json").read_text(encoding="utf-8"))
    sys.stdout.write(json.dumps(digests(reader_outputs(document, semantics())), indent=1,
                                sort_keys=True) + "\n")
