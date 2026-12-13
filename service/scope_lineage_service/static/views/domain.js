// 业务域: what the domain holds -- its concepts, the relations among them and to other
// domains, its tables, metrics and open questions -- with the numbers beside.

import { miniGraph } from "../map.js";
import { answer, emptyState, h, href } from "../dom.js";
import {
  KIND_WORDS, actionLink, askAbout, catalogGraph, copyable, crumbs, domainChip,
  domainLinks, domainPairs, domainsById, groupRelations, metricList, openBadge, questionList,
  relationCard, statusBadge, tableList, tableNameMap, tabs,
} from "./shared.js";

function conceptRows(concepts, nodes, degree) {
  return h("div", { class: "card" }, h("ul", { class: "list" }, concepts.map((concept) => {
    const node = nodes.get(concept.id) || {};
    return h("li", {}, h("a", { class: "row-link", href: href("concept", concept.id) },
      h("div", { class: "row-main" },
        h("div", { class: "title" }, concept.name, " ", h("span", { class: "kind-tag" }, KIND_WORDS[concept.kind] || concept.kind)),
        concept.definition ? h("div", { class: "desc" }, concept.definition) : null,
        h("div", { class: "meta muted" }, `${concept.tables} 张表，${node.metrics || 0} 个指标，${degree.get(concept.id) || 0} 条关系`)),
      node.open ? openBadge(node.open) : statusBadge(concept.status)));
  })));
}

/** The domain's relations as rows: inside the domain first, then those that leave it. */
export function relationRows(edges, inside) {
  const groups = groupRelations(edges.filter((e) => inside(e.from) || inside(e.to)));
  const own = groups.filter((g) => inside(g.from) && inside(g.to));
  const out = groups.filter((g) => !(inside(g.from) && inside(g.to)));
  return { own, out };
}

function relationList(graph, id, byId) {
  const nodes = new Map((graph.nodes || []).map((n) => [n.id, n]));
  const inside = (conceptId) => ((nodes.get(conceptId) || {}).domain || {}).id === id;
  const { own, out } = relationRows(graph.edges || [], inside);
  if (!own.length && !out.length) return emptyState("还没有关系", "这个业务域的概念之间、以及和其他业务域之间都还没有关系。");
  return [
    own.length ? h("h3", { class: "sub-head" }, `域内 ${own.length} 组`) : null,
    own.length ? relationCard(own, nodes, byId) : null,
    out.length ? h("h3", { class: "sub-head" }, `和其他业务域 ${out.length} 组`) : null,
    out.length ? relationCard(out, nodes, byId) : null,
  ];
}

function more(page, view, label) {
  return page.total > page.items.length
    ? h("p", { class: "more-line" }, h("a", { href: href(view, null, { domain: page.query.domain }) }, label)) : null;
}

export async function domain(id, params) {
  const [byId, graph] = await Promise.all([domainsById(), catalogGraph()]);
  const found = byId.get(id);
  if (!found) {
    return [h("div", { class: "v2" }, crumbs(h("span", {}, "业务域")),
      emptyState("没有这个业务域", "它可能改了名字，或者目录重新生成后已经不在了。", h("a", { class: "btn", href: "#/" }, "回到业务全景")))];
  }
  const [concepts, tables, metrics, board, names] = await Promise.all([
    answer("/api/list", { kind: "concepts", domain: id, limit: 200 }),
    answer("/api/list", { kind: "tables", domain: id, limit: 50, facets: 1 }),
    answer("/api/list", { kind: "metrics", domain: id, limit: 50, sort: "name" }),
    answer("/api/questions", { domain: id, status: "open", sort: "impact", limit: 20 }).catch(() => null),
    tableNameMap().catch(() => null),
  ]);
  const nodes = new Map((graph.nodes || []).map((n) => [n.id, n]));
  const degree = new Map();
  for (const edge of graph.edges || []) {
    degree.set(edge.from, (degree.get(edge.from) || 0) + 1);
    degree.set(edge.to, (degree.get(edge.to) || 0) + 1);
  }
  const ordered = [...concepts.items].sort((a, b) => (degree.get(b.id) || 0) - (degree.get(a.id) || 0)
    || a.name.localeCompare(b.name));
  const links = domainLinks(domainPairs(graph), id);
  const inside = (conceptId) => ((nodes.get(conceptId) || {}).domain || {}).id === id;
  const relationCount = groupRelations((graph.edges || []).filter((e) => inside(e.from) || inside(e.to))).length;
  const open = board ? board.total : 0;
  const [bar, body] = tabs([
    { key: "concepts", label: "概念", count: concepts.total, render: () => conceptRows(ordered, nodes, degree) },
    { key: "relations", label: "关系", count: relationCount, render: () => relationList(graph, id, byId) },
    { key: "graph", label: "关系图", count: relationCount ? null : 0, render: () => miniGraph(
      { nodes: (graph.nodes || []).filter((n) => inside(n.id)),
        edges: (graph.edges || []).filter((e) => inside(e.from) && inside(e.to)) },
      [...byId.values()], { domain: id }) },
    { key: "tables", label: "数据表", count: tables.total, render: () => [tableList(tables.items, names),
      more(tables, "tables", `全部 ${tables.total} 张`)] },
    { key: "metrics", label: "指标", count: metrics.total, render: () => [metricList(metrics.items),
      more(metrics, "metrics", `全部 ${metrics.total} 个`)] },
    { key: "questions", label: "待确认", count: open, warn: true, render: () => questionList(board, names, { domain: id }) },
  ], params.get("tab"));
  return [h("div", { class: "v2" }, h("div", { class: "detail" },
    h("div", {},
      crumbs(h("span", {}, "业务域")),
      h("header", { class: `detail-head ${found.cls}` },
        h("h1", {}, h("span", { class: "domain-chip big", "aria-hidden": "true" }), found.name),
        found.description ? h("p", { class: "lede" }, found.description) : null,
        h("div", { class: "actions" }, actionLink("在全局图中查看", href("map", null, { domain: id }), "map"),
          actionLink("问这个域的数", askAbout(found.name), "ask"))),
      concepts.total ? [bar, body] : emptyState("这个业务域还没有概念", "生成目录时会把概念分进业务域。")),
    h("aside", { class: "rail" },
      h("section", { class: "card" }, h("h3", {}, "概况"), h("dl", { class: "kv" },
        h("dt", {}, "概念"), h("dd", {}, String(concepts.total)),
        h("dt", {}, "数据表"), h("dd", {}, String(tables.total)),
        h("dt", {}, "指标"), h("dd", {}, String(metrics.total)),
        h("dt", {}, "待确认问题"), h("dd", {}, board ? String(open) : "—"))),
      h("section", { class: "card" }, h("h3", {}, "和其他业务域的关系"),
        links.length ? h("ul", {}, links.map(([other, n]) => h("li", {}, domainChip(byId.get(other)), h("span", { class: "muted" }, ` ${n} 条`))))
          : h("p", { class: "muted" }, "没有跨域关系")),
      h("section", { class: "card" }, h("details", { class: "tech" }, h("summary", {}, "技术信息"),
        h("dl", { class: "kv" }, h("dt", {}, "编号"), h("dd", {}, copyable(id))))))))];
}
