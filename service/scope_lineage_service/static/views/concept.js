// 概念: what a business concept is, where its data is, how it relates to the others, its
// attributes, tables, metrics, rules and open questions. Every relation of the concept is
// listed (from the whole-catalog graph), one row per pair of concepts.

import { answer, emptyState, h, href } from "../dom.js";
import { miniGraph } from "../map.js";
import {
  attributeTiers, conceptOwners, keyAttributeIds, listed, ownersMap, ownersText,
  pageFacts, remember,
} from "../views.js";
import {
  KIND_WORDS, RULE_KIND_WORDS, catalogGraph, crumbs, detailActions, domainChip, domainsById, factCard,
  groupRelations, lazy, metricList, openBadge, questionList, railCard, relationCard, reportName, reportText, statusBadge,
  tableList, tableName, tableNameMap, tabs, techCard,
} from "./shared.js";

const CATEGORY_WORDS = { identifier: "标识", foreign_identifier: "关联标识", descriptive: "描述", state: "状态",
  measure: "度量", time: "时间", technical: "技术", other: "其他" };

/** The concept's relations, one group per pair of concepts (either direction). */
export function conceptRelations(edges, id) {
  return groupRelations((edges || []).filter((e) => e.from === id || e.to === id));
}

/** Where each attribute is kept: ``{attribute id: [{table, column, code_sets}]}`` from the
 * bound columns of the concept's tables (``/api/query?kind=table`` matches). */
/** The concept, its neighbours and every relation among them (from the whole graph). */
export function neighbours(graph, id) {
  const near = new Set([id]);
  for (const edge of graph.edges || []) {
    if (edge.from === id) near.add(edge.to);
    if (edge.to === id) near.add(edge.from);
  }
  return { nodes: (graph.nodes || []).filter((n) => near.has(n.id)),
    edges: (graph.edges || []).filter((e) => near.has(e.from) && near.has(e.to)) };
}

export function attributePlaces(matches) {
  const places = new Map();
  for (const match of matches) {
    for (const column of (match && match.columns) || []) {
      if (!column.ref || !String(column.ref).startsWith("attr:")) continue;
      if (!places.has(column.ref)) places.set(column.ref, []);
      places.get(column.ref).push({ table: match.table, column: column.column,
        code_sets: (column.code_sets || []).map((s) => s.name) });
    }
  }
  return places;
}

function attributeRow(a, places, names) {
  const where = places.get(a.id) || [];
  const codes = [...new Set(where.flatMap((p) => p.code_sets))];
  const li = h("li", { class: "row-link" }, h("div", { class: "row-main" },
    h("div", { class: "title" }, a.name, " ", h("span", { class: "kind-tag" }, CATEGORY_WORDS[a.category] || a.category || "其他")),
    where.length ? h("div", { class: "line muted" }, where.map((p, i) => [i ? "；" : "",
      h("a", { href: href("table", p.table, { tab: "columns" }) }, tableName(names, p.table)), " 的 ",
      h("span", { class: "mono" }, p.column)])) : h("div", { class: "meta muted" }, "没有绑定到列"),
    codes.length ? h("div", { class: "line muted" }, `码值：${codes.join("、")}`) : null));
  li.dataset.hay = [a.name, ...where.map((p) => `${p.column} ${tableName(names, p.table)}`), ...codes].join(" ").toLowerCase();
  return li;
}

function attributesTab(match, facts, names) {
  const tiers = attributeTiers(match.attributes || [], keyAttributeIds(facts));
  const fetcher = () => Promise.all((match.tables || []).map((t) =>
    answer("/api/query", { kind: "table", term: t.table }, { notFoundOk: true })
      .then((q) => (q.matches || [])[0]).catch(() => null)));
  return lazy(fetcher, (matches) => {
    const places = attributePlaces(matches.filter(Boolean));
    const lists = [];
    const group = (title, items, open) => {
      const ul = h("ul", { class: "list" }, items.map((a) => attributeRow(a, places, names)));
      lists.push(ul);
      return h("details", { class: "card attr-group", open: open || null },
        h("summary", {}, title, h("span", { class: "n" }, String(items.length))), ul);
    };
    const shown = h("span", { class: "muted" });
    const filter = h("input", { class: "input", type: "search", placeholder: "按属性名、列名或码值筛选",
      "aria-label": "筛选属性" });
    const blocks = [
      tiers.key.length ? group("关键属性（指标用到、或记着状态）", tiers.key, true) : null,
      ...tiers.groups.map((g) => group(CATEGORY_WORDS[g.category] || g.category, g.items, !g.folded)),
    ];
    const total = (match.attributes || []).length;
    filter.addEventListener("input", () => {
      const needle = filter.value.trim().toLowerCase();
      let kept = 0;
      for (const ul of lists) {
        for (const li of ul.children) {
          li.hidden = Boolean(needle) && !li.dataset.hay.includes(needle);
          if (!li.hidden) kept += 1;
        }
        // open a folded group while filtering, so a match is never hidden in it
        if (needle) ul.parentElement.open = true;
      }
      shown.textContent = needle ? `${kept} / ${total} 个属性` : `${total} 个属性`;
    });
    shown.textContent = `${total} 个属性`;
    return [h("div", { class: "toolbar" }, filter, shown), h("div", { class: "attr-groups" }, blocks)];
  }, { isEmpty: () => !(match.attributes || []).length,
    empty: emptyState("还没有属性", "整理表的列时，绑定到这个概念的列会成为它的属性。") });
}

function rulesTab(constraints, names) {
  return h("div", { class: "card" }, h("ul", { class: "list" }, constraints.map((rule) => h("li", { class: "row-link" },
    h("div", { class: "row-main" }, h("div", {}, rule.expression || "（没写表达式）"),
      h("div", { class: "meta" }, h("span", { class: "kind-tag" }, RULE_KIND_WORDS[rule.kind] || rule.kind),
        (rule.tables || []).map((t) => h("a", { class: "muted", href: href("table", t) }, tableName(names, t))))),
    h("span", { class: "end" }, rule.strength === "hard" ? "必须遵守" : "经验规则")))));
}

function commonQuestions(id) {
  const box = h("div", { class: "section", hidden: true });
  listed("/api/ask/common").then(async (has) => {
    if (!has) return;
    const found = await answer("/api/ask/common", { concept: id }).catch(() => null);
    if (!found || !found.items.length) return;
    box.append(h("div", { class: "section-head" }, h("h2", {}, "常见问法"), h("span", { class: "aside" }, "问数里标了有用或已确认的回答")),
      h("div", { class: "card" }, h("ul", { class: "list" }, found.items.map((item) => h("li", {},
        h("a", { class: "row-link", href: `#/ask/${encodeURIComponent(item.conversation)}` },
          h("div", { class: "row-main" }, h("div", { class: "title" }, item.question || "（无题）")),
          h("span", { class: item.level === "confirmed" ? "badge ok" : "badge" }, item.level === "confirmed" ? "已确认" : "有用")))))));
    box.hidden = false;
  });
  return box;
}

function overviewTab(match, ctx, tables, metrics, names, graphLoader, reports) {
  const overview = match.overview || {};
  const core = tables.items.filter((t) => t.kind === "core");
  const where = core.length
    ? h("p", {}, core.map((t, i) => [i ? "、" : "", h("a", { href: href("table", t.table) }, tableName(names, t.table))]),
      tables.total > core.length ? h("span", { class: "muted" }, `，另有 ${tables.total - core.length} 张相关表`) : null)
    : tables.total ? h("p", {}, h("span", { class: "muted" }, "没有核心表；"),
      tables.items.slice(0, 3).map((t, i) => [i ? "、" : "", h("a", { href: href("table", t.table) }, tableName(names, t.table))]),
      tables.total > 3 ? ` 等 ${tables.total} 张` : "")
      : h("p", { class: "muted" }, "还没有对应的表");
  const rules = (ctx && ctx.constraints) || [];
  const participants = overview.participants || [];
  const facts = [
    factCard("数据主要在", where),
    factCard("常用指标", metrics.items.length ? h("p", {}, metrics.items.slice(0, 4).map((m, i) =>
      [i ? "、" : "", h("a", { href: href("metric", m.id) }, m.name)])) : h("p", { class: "muted" }, "这个概念上还没有指标")),
    factCard("取数时要注意", rules.length ? h("p", {}, rules[0].expression,
      rules.length > 1 ? h("span", { class: "muted" }, `（另有 ${rules.length - 1} 条规则，见「规则」）`) : null)
      : h("p", { class: "muted" }, "没有记录规则")),
  ];
  if (reports.length) {
    facts.push(factCard("相关报表", h("ul", { class: "plain" }, reports.map((r) => h("li", {},
      h("a", { href: href("table", r.table) }, reportName(r, names)), h("span", { class: "muted" }, `（${reportText(r)}）`))))));
  }
  if (match.kind === "event") {
    facts.push(factCard("什么时候发生、谁参与", [
      h("p", {}, overview.occurred_at ? `发生时间：${overview.occurred_at}` : h("span", { class: "muted" }, "没写发生时间")),
      participants.length ? h("p", {}, "参与：", participants.map((p, i) => [i ? "、" : "", p.concept])) : null]));
  }
  if (match.kind === "role") {
    facts.push(factCard("由谁承担", [h("p", {}, overview.player || h("span", { class: "muted" }, "没写")),
      overview.condition ? h("p", { class: "muted" }, `成立条件：${overview.condition}`) : null]));
  }
  const states = overview.states || ((match.states || []).length ? match.states.join("、") : null);
  return [
    h("div", { class: "facts" }, facts),
    states ? h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "状态")),
      h("div", { class: "card pad" }, h("p", {}, states))) : null,
    ctx && ctx.notes ? h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "整理时的说明")),
      h("div", { class: "card pad" }, h("p", { class: "prose" }, ctx.notes))) : null,
    h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "和谁有关"),
      h("span", { class: "aside" }, "指向概念看它的关系，点它打开")), graphLoader()),
    commonQuestions(match.id),
  ];
}

export async function concept(id, params) {
  const [query, ctxPack, graph, byId, tables, metrics, owners, board, facts, names] = await Promise.all([
    answer("/api/query", { kind: "concept", term: id }, { notFoundOk: true }),
    answer("/api/context", { concept: id }, { notFoundOk: true }).catch(() => null),
    catalogGraph(),
    domainsById(),
    answer("/api/list", { kind: "tables", concept: id, limit: 50, facets: 1 }),
    answer("/api/list", { kind: "metrics", concept: id, limit: 200 }),
    ownersMap(),
    answer("/api/questions", { concept: id, status: "open", sort: "impact", limit: 20 }).catch(() => null),
    pageFacts(),
    tableNameMap().catch(() => null),
  ]);
  const match = (query.matches || []).find((item) => item.id === id) || (query.matches || [])[0];
  if (!match) {
    return [h("div", { class: "v2" }, crumbs(h("span", {}, "概念")),
      emptyState("目录里没有这个概念", "它可能改了名字，或者目录重新生成后已经不在了。试试顶部搜索。",
        h("a", { class: "btn", href: "#/" }, "回到业务全景")))];
  }
  remember("concept", match.id, match.name);
  const ctx = ctxPack ? (ctxPack.concepts || []).find((c) => c.id === match.id) || null : null;
  const domain = match.domain ? byId.get(match.domain.id) : null;
  const nodes = new Map((graph.nodes || []).map((n) => [n.id, n]));
  const groups = conceptRelations(graph.edges, match.id);
  const open = board ? board.total : 0;
  const rules = (ctx && ctx.constraints) || [];
  const ownerFound = conceptOwners(tables.items, owners);
  const overview = match.overview || {};
  const identified = overview.identified_by || [];
  const graphLoader = () => {
    const near = neighbours(graph, match.id);
    return near.nodes.length > 1 ? miniGraph(near, [...byId.values()], { centre: match.id })
      : emptyState("还没有关系", "整理出和其他概念的关系后会画在这里。");
  };
  const [bar, body] = tabs([
    { key: "overview", label: "概览", render: () => overviewTab(match, ctx, tables, metrics, names, graphLoader,
      (nodes.get(match.id) || {}).reports || []) },
    { key: "relations", label: "关系", count: groups.length, render: () => relationCard(groups, nodes, byId, { detail: true }) },
    { key: "attributes", label: "属性", count: (match.attributes || []).length, render: () => attributesTab(match, facts, names) },
    { key: "tables", label: "数据表", count: tables.total, render: () => [tableList(tables.items, names, { concept: false }),
      tables.total > tables.items.length ? h("p", { class: "more-line" },
        h("a", { href: href("tables", null, { concept: match.id }) }, `全部 ${tables.total} 张`)) : null] },
    { key: "metrics", label: "指标", count: metrics.total, render: () => metricList(metrics.items, { concept: false }) },
    { key: "rules", label: "规则", count: rules.length, render: () => rulesTab(rules, names) },
    { key: "questions", label: "待确认", count: open, warn: true, render: () => questionList(board, names, { concept: match.id }) },
  ], params.get("tab"));
  return [h("div", { class: "v2" }, h("div", { class: "detail" },
    h("div", {},
      crumbs(domain ? h("a", { href: href("domain", domain.id) }, domain.name) : h("span", {}, "未归入业务域"),
        h("span", {}, match.name)),
      h("header", { class: "detail-head" },
        h("h1", {}, match.name, h("span", { class: "kind-tag" }, KIND_WORDS[match.kind] || match.kind)),
        h("div", { class: "badges" }, statusBadge(match.status), openBadge(open),
          (match.synonyms || []).length ? h("span", { class: "muted" }, `也叫：${match.synonyms.join("、")}`) : null),
        h("p", { class: "lede" }, overview.what || match.definition || "（还没有定义）"),
        ownerFound ? h("p", { class: "muted" }, "任务负责人：", ownersText(ownerFound)) : null,
        detailActions(match.name, match.id)),
      bar, body),
    h("aside", { class: "rail" },
      railCard("基本信息", h("dl", { class: "kv" },
        h("dt", {}, "业务域"), h("dd", {}, domainChip(domain)),
        h("dt", {}, "种类"), h("dd", {}, KIND_WORDS[match.kind] || match.kind),
        h("dt", {}, "状态"), h("dd", {}, statusBadge(match.status)),
        h("dt", {}, "数据表"), h("dd", {}, `${tables.total} 张`),
        h("dt", {}, "待确认问题"), h("dd", {}, board ? String(open) : "—"))),
      railCard(`怎么认出一个${match.name}`, identified.length
        ? h("ul", { class: "plain" }, identified.map((item) => h("li", {}, item.name, item.primary ? "（主）" : "",
          h("div", { class: "muted small" }, [item.scope, item.arises].filter(Boolean).join("，")))))
        : h("p", { class: "muted" }, "目录没写怎么认出它")),
      techCard([["编号", match.id], ["标识", (match.identifiers || []).map((i) => i.id)],
        ["表", (match.tables || []).map((t) => t.table)], ["目录页", match.page]]))))];
}
