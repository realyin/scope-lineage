// 业务域: what the domain holds -- its concepts, the relations among them and to other
// domains, its tables, metrics and open questions -- with the numbers beside.

import { answer, emptyState, h, href } from "../dom.js";
import {
  KIND_WORDS, actionLink, askAbout, catalogGraph, cardWords, copyable, crumbs, domainChip,
  domainLinks, domainPairs, domainsById, groupRelations, groupVerb, openBadge, statusBadge,
  tableName, tableNameMap, tabs,
} from "./shared.js";

const AGGREGATION_WORDS = { sum: "求和", count: "计数", count_distinct: "去重计数", avg: "平均",
  min: "最小值", max: "最大值", ratio: "比率", other: "其他" };
const TABLE_KIND_WORDS = { core: "核心表", extension: "扩展表", dependent: "从属表", event_detail: "事件明细表",
  state_history: "状态历史表", identifier_map: "标识对照表", role_view: "角色视图", summary: "汇总表",
  intermediate: "中间表" };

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
  const chip = (conceptId) => {
    const node = nodes.get(conceptId);
    const domain = node && node.domain ? byId.get(node.domain.id) : null;
    return node ? h("a", { class: `chip ${(domain || {}).cls || "dx"}`, href: href("concept", conceptId) },
      h("span", { class: "dot" }), node.name) : h("span", {}, conceptId);
  };
  const row = (group) => {
    const one = group.rels.length === 1 ? group.rels[0] : null;
    const card = one && one.cardinality && one.kind !== "participation"
      ? `每个${(nodes.get(one.from) || {}).name}${cardWords(one.cardinality.to)}${(nodes.get(one.to) || {}).name}；`
        + `每个${(nodes.get(one.to) || {}).name}${cardWords(one.cardinality.from)}${(nodes.get(one.from) || {}).name}`
      : null;
    return h("li", { class: "row-link" }, h("div", { class: "row-main" },
      h("div", { class: "rel-sentence" }, chip(group.from), h("span", { class: "verb" }, groupVerb(group)), chip(group.to)),
      card ? h("div", { class: "rel-card" }, card) : null));
  };
  if (!own.length && !out.length) return emptyState("还没有关系", "这个业务域的概念之间、以及和其他业务域之间都还没有关系。");
  return [
    own.length ? h("h3", { class: "sub-head" }, `域内 ${own.length} 组`) : null,
    own.length ? h("div", { class: "card rel-list" }, h("ul", { class: "list" }, own.map(row))) : null,
    out.length ? h("h3", { class: "sub-head" }, `和其他业务域 ${out.length} 组`) : null,
    out.length ? h("div", { class: "card rel-list" }, h("ul", { class: "list" }, out.map(row))) : null,
  ];
}

function tableRows(page, names) {
  if (!page.items.length) return emptyState("没有数据表", "这个业务域的概念还没有落到哪张表上。");
  return h("div", { class: "card" }, h("ul", { class: "list" }, page.items.map((row) => h("li", {},
    h("a", { class: "row-link", href: href("table", row.table) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, tableName(names, row.table)),
        h("div", { class: "meta muted" }, TABLE_KIND_WORDS[row.kind] || "表", `，${row.columns} 列`,
          row.concept ? `，承载「${row.concept.name}」` : "")),
      row.table_status === "deprecated" ? statusBadge("deprecated") : null)))),
  page.total > page.items.length ? h("p", { class: "more-line" }, h("a", { href: href("tables", null, { domain: page.query.domain }) }, `全部 ${page.total} 张`)) : null);
}

function metricRows(page) {
  if (!page.items.length) return emptyState("没有指标", "这个业务域还没有定义指标。");
  return h("div", { class: "card" }, h("ul", { class: "list" }, page.items.map((metric) => h("li", {},
    h("a", { class: "row-link", href: href("metric", metric.id) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, metric.name),
        metric.definition ? h("div", { class: "desc" }, metric.definition) : null,
        h("div", { class: "meta muted" }, AGGREGATION_WORDS[metric.aggregation] || "", metric.on ? `，在「${metric.on.name}」上` : "",
          metric.unit ? `，单位 ${metric.unit}` : "")),
      statusBadge(metric.status))))));
}

function questionRows(board, names, id) {
  if (!board || !board.items.length) return emptyState("没有待确认问题", "这个业务域的表语义文档里没有未答的问题。");
  return [h("div", { class: "card" }, h("ul", { class: "list" }, board.items.map((item) => h("li", {},
    h("a", { class: "row-link", href: href("questions", null, { table: item.table, status: "open" }) },
      h("div", { class: "row-main" }, h("div", { class: "desc" }, item.text || item.missing || ""),
        h("div", { class: "meta muted" }, item.table ? tableName(names, item.table) : null))))))),
  board.total > board.items.length ? h("p", { class: "more-line" },
    h("a", { href: href("questions", null, { domain: id, status: "open" }) }, `全部 ${board.total} 个`)) : null];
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
    answer("/api/list", { kind: "tables", domain: id, limit: 50 }),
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
    { key: "tables", label: "数据表", count: tables.total, render: () => tableRows(tables, names) },
    { key: "metrics", label: "指标", count: metrics.total, render: () => metricRows(metrics) },
    { key: "questions", label: "待确认", count: open, warn: true, render: () => questionRows(board, names, id) },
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
