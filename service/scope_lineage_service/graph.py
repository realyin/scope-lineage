"""``GET /api/graph``: every concept and every relation of the loaded catalog, for the
global map page (``#/map``) and its list view.

The shapes are the neighbourhood answer's (``catalog_browse.concept_neighbourhood``): a node
is ``{id, name, kind, domain, tables}`` and an edge is the same relation object, so the page
draws both with one set of functions. Each node adds ``open`` (the open questions the
questions board files under the concept) and ``metrics`` (how many metrics the catalog
defines on it); in a catalog with reports, also ``reports``: those holding metrics on the
concept or broken down by it (``report_tables.concept_reports``). A report is no concept, so
it is never a node. Nothing here changes the core package; it reads the document the server
already loaded.
"""

from __future__ import annotations

from typing import Mapping, Optional

from scope_lineage.render.catalog_browse import _edge, _links, _node, _ref
from scope_lineage.render.catalog_view import CatalogView

from .report_tables import concept_reports

GRAPH_FORMAT = "catalog-graph/1"


def catalog_graph(document: Mapping, open_counts: Optional[Mapping[str, int]] = None) -> dict:
    view = CatalogView(document)
    tables: dict[str, int] = {}
    for rep in view.representations.values():
        tables[rep["concept"]] = tables.get(rep["concept"], 0) + 1
    metrics: dict[str, int] = {}
    for metric in (document.get("metrics") or []):
        concept = metric.get("on")
        if concept:
            metrics[concept] = metrics.get(concept, 0) + 1
    reports = concept_reports(document)
    counts = open_counts or {}
    nodes = []
    for concept_id in view.concepts:
        node = _node(view, concept_id, False, tables)
        del node["centre"]
        node["open"] = counts.get(concept_id, 0)
        node["metrics"] = metrics.get(concept_id, 0)
        if document.get("reports"):
            node["reports"] = reports.get(concept_id, [])
        nodes.append(node)
    edges = [_edge(view, edge) for _, _, edge in _links(view)]
    domains = [_ref(view, domain_id) for domain_id in view.domains]
    return {"doc_format": GRAPH_FORMAT, "domains": domains, "nodes": nodes, "edges": edges}
