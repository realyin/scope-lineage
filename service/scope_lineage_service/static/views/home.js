// 业务全景: how the business domains relate, the numbers that matter, how far the open
// questions have got, a card per domain, and where to start.

import { answer, domainClass, emptyState, h, href, svg } from "../dom.js";
import { listed, pageFacts, recentSeen } from "../views.js";
import {
  actionLink, catalogGraph, catalogIndex, conceptChip, domainLinks, domainPairs, pageHead,
  sectionHead, tableName, tableNameMap,
} from "./shared.js";

export const PROGRESS = [
  ["open", "未答", "warn"], ["unwritten", "已答未写回", "accent"], ["written", "已写回", "ok"],
  ["set_aside", "搁置", "draft"],
];

/** Where each domain's circle sits on the panorama: around an ellipse, radius by concepts. */
export function panoramaLayout(domains, width = 720, height = 360) {
  const cx = width / 2;
  const cy = height / 2 - 6;
  const count = domains.length || 1;
  return domains.map((domain, i) => {
    const angle = -Math.PI / 2 + (i * 2 * Math.PI) / count;
    return {
      id: domain.id, x: cx + width * 0.354 * Math.cos(angle), y: cy + height * 0.328 * Math.sin(angle),
      r: 22 + 9 * Math.sqrt(domain.concepts || 0),
    };
  });
}

/** Whether the panorama says anything: three or more domains with a relation between two. */
export function panoramaWorthDrawing(domains, pairs) {
  return domains.length >= 3 && pairs.size > 0;
}

function panorama(domains, pairs) {
  const W = 720;
  const H = 360;
  const spots = panoramaLayout(domains, W, H);
  const at = new Map(spots.map((spot) => [spot.id, spot]));
  const cx = W / 2;
  const cy = H / 2 - 6;
  const drawing = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": domains.map((d) => `${d.name} ${d.concepts} 个概念`).join("，") });
  for (const [key, count] of pairs) {
    const [a, b] = key.split("|").map((id) => at.get(id));
    if (!a || !b) continue;
    const mx = (a.x + b.x) / 2;
    const my = (a.y + b.y) / 2;
    const qx = mx + (cx - mx) * 0.35;
    const qy = my + (cy - my) * 0.35;
    drawing.append(svg("path", { class: "pano-link", d: `M${a.x},${a.y} Q${qx},${qy} ${b.x},${b.y}`,
      "stroke-width": Math.min(1 + count * 1.1, 9) }));
    if (count >= 4) {
      drawing.append(svg("text", { class: "pano-link-n", x: (mx + qx) / 2 + (qx - mx) * 0.5,
        y: (my + qy) / 2 + (qy - my) * 0.5 + 4 }, String(count)));
    }
  }
  for (const domain of domains) {
    const spot = at.get(domain.id);
    const go = () => { window.location.hash = href("domain", domain.id).slice(1); };
    drawing.append(svg("g", {
      class: `pano-domain ${domain.cls}`, tabindex: "0", role: "link",
      "aria-label": `${domain.name}，${domain.concepts} 个概念`,
      onclick: go, onkeydown: (event) => { if (event.key === "Enter") go(); },
    },
    svg("circle", { class: "halo", cx: spot.x, cy: spot.y, r: spot.r }),
    svg("text", { class: "n", x: spot.x, y: spot.y + 4 }, String(domain.concepts)),
    svg("text", { class: "u", x: spot.x, y: spot.y + 19 }, "个概念"),
    svg("text", { x: spot.x, y: spot.y + spot.r + 18 }, domain.name)));
  }
  const cross = [...pairs.values()].reduce((sum, n) => sum + n, 0);
  return h("section", { class: "card panorama" },
    h("div", { class: "panorama-head" }, h("h2", {}, "业务域之间"),
      h("span", { class: "muted" }, "圆的大小是概念数，线的粗细是跨域关系数")),
    drawing,
    h("div", { class: "pano-foot" }, h("span", {}, `${domains.length} 个业务域，${cross} 条跨域关系`),
      h("a", { href: "#/map" }, "在全局图里看每个概念")));
}

function stats(index, open) {
  const counts = index.counts || {};
  const stat = (value, label, target, warn) => h("a", { class: warn ? "stat warn" : "stat", href: target },
    h("div", { class: "v" }, value === null || value === undefined ? "—" : String(value)), h("div", { class: "l" }, label));
  const small = [["属性", counts.attributes], ["关系", counts.relations], ["码值集", counts.code_sets]]
    .filter(([, n]) => n !== undefined && n !== null).map(([label, n]) => `${n} 个${label}`).join("，");
  return h("section", { class: "card stats-card" },
    h("div", { class: "stats" },
      stat(counts.concepts, "业务概念", "#/map"),
      stat(counts.representations, "数据表", "#/tables"),
      stat(counts.metrics, "指标", "#/metrics"),
      stat(open, "待确认问题", href("questions", null, { status: "open" }), true)),
    small ? h("p", { class: "stats-more muted" }, `另有 ${small}`) : null);
}

/** The bar's segments as fractions of the whole (zero-width segments dropped). */
export function progressParts(counts) {
  const total = PROGRESS.reduce((sum, [key]) => sum + (counts[key] || 0), 0);
  return PROGRESS.map(([key, label, tone]) => ({ key, label, tone, count: counts[key] || 0,
    share: total ? (counts[key] || 0) / total : 0 }));
}

function progressCard(counts) {
  const parts = progressParts(counts);
  const bar = h("div", { class: "trust-bar", role: "img",
    "aria-label": parts.map((p) => `${p.label} ${p.count}`).join("，") });
  for (const part of parts.filter((p) => p.share > 0)) {
    const segment = h("span", { class: `seg-${part.tone}` });
    segment.style.width = `${(part.share * 100).toFixed(2)}%`;
    bar.append(segment);
  }
  return h("section", { class: "card trust" },
    h("h3", {}, "待确认问题的进度"), bar,
    // a stage with no questions is not a link (搁置 needs an answers file to be asked for)
    h("div", { class: "trust-legend" }, parts.map((p) => {
      const body = [h("i", { class: `sw-${p.tone}` }), `${p.label} ${p.count}`];
      return p.count ? h("a", { href: href("questions", null, { status: p.key }) }, body) : h("span", {}, body);
    })),
    h("p", {}, "回答后导出确认文件、写回表语义文档，问题才算写回。"));
}

function domainCard(domain, nodes, pairs, byId, open) {
  const links = domainLinks(pairs, domain.id).slice(0, 3);
  const shown = nodes.slice(0, 6);
  return h("article", { class: `card domain-card ${domain.cls}` },
    h("h3", {}, h("a", { href: href("domain", domain.id) }, domain.name)),
    h("p", { class: "desc" }, domain.description || "这个业务域还没有说明。"),
    nodes.length ? h("div", { class: "concepts" }, shown.map((node) => conceptChip(node, domain.cls)),
      nodes.length > shown.length ? h("a", { class: "chip", href: href("domain", domain.id) }, `另 ${nodes.length - shown.length} 个`) : null)
      : h("p", { class: "muted" }, "还没有概念。"),
    links.length ? h("p", { class: "links" }, "关系最多：",
      links.map(([id, n], i) => [i ? "、" : "", `${(byId.get(id) || {}).name || "未归入业务域"}（${n}）`])) : null,
    h("div", { class: "foot" },
      h("a", { href: href("tables", null, { domain: domain.id }) }, h("b", {}, String(domain.tables)), " 张表"),
      h("a", { href: href("metrics", null, { domain: domain.id }) }, h("b", {}, String(domain.metrics)), " 个指标"),
      open ? h("a", { class: "q", href: href("questions", null, { domain: domain.id }) }, h("b", {}, String(open)), " 个待确认")
        : h("span", {}, "没有待确认问题")));
}

function usageCard(usage, names, conceptOf, clsOf) {
  const tables = (usage && usage.tables) || [];
  if (!tables.length) {
    return h("div", { class: "card" }, emptyState("还没有问数记录", "在问数里提问后，这里会列出回答用到最多的表。"));
  }
  return h("div", { class: "card" }, h("ul", { class: "list" }, tables.slice(0, 6).map((t) => h("li", {},
    h("a", { class: "row-link", href: href("table", t.table) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, tableName(names, t.table)),
        h("div", { class: "meta" }, conceptOf(t.table) ? h("span", { class: `chip ${clsOf(conceptOf(t.table).id)}` },
          h("span", { class: "dot" }), conceptOf(t.table).name) : null)),
      h("span", { class: "end" }, `用过 ${t.count} 次`))))));
}

function questionsCard(board, names, clsOf) {
  if (!board) return h("div", { class: "card" }, emptyState("取不到待确认问题", "服务没有给表语义文档时，这里是空的。"));
  if (!board.items.length) return h("div", { class: "card" }, emptyState("没有未答的问题", "表语义文档里的问题都答过了。"));
  return h("div", { class: "card" }, h("ul", { class: "list" }, board.items.map((item) => h("li", {},
    h("a", { class: "row-link", href: href("questions", null, { table: item.table, status: "open" }) },
      h("div", { class: "row-main" }, h("div", { class: "desc" }, item.text || item.missing || ""),
        h("div", { class: "meta" },
          (item.concepts || []).slice(0, 2).map((c) => h("span", { class: `chip ${clsOf(c.id)}` }, h("span", { class: "dot" }), c.name)),
          item.table ? h("span", { class: "muted" }, tableName(names, item.table)) : null)))))));
}

function featuredSection(featured, clsOf) {
  // only the concepts someone picked (--featured); the automatic pick repeats the domain cards
  if (!featured || featured.auto || !(featured.concepts || []).length) return null;
  return h("section", { class: "section" }, sectionHead("精选概念", "负责人挑出的、最该先看的概念"),
    h("div", { class: "concepts-row" }, featured.concepts.map((c) => conceptChip(c, clsOf(c.id)))));
}

function useFirstSection(block) {
  const rows = (block && block.rows) || [];
  if (!rows.length) return null;
  return h("section", { class: "section" }, sectionHead(block.heading || "用之前先看"),
    h("div", { class: "card use-first" },
      h("ul", { class: "use-first-rows" }, rows.map((row) => h("li", {}, h("span", {}, row.name), h("b", {}, String(row.value))))),
      (block.notes || []).map((note) => h("p", { class: "muted" }, note))));
}

function recentSection() {
  const recent = recentSeen().slice(0, 6);
  if (!recent.length) return null;
  return h("section", { class: "section recent" }, sectionHead("最近看过"),
    h("div", { class: "concepts-row" }, recent.map((item) => h("a", { class: "chip",
      href: href(item.kind, item.id) }, item.name || item.id))));
}

export async function home() {
  const [index, graph, board, usage, facts, names, conceptFacets] = await Promise.all([
    catalogIndex(),
    catalogGraph(),
    answer("/api/questions", { status: "open", sort: "impact", limit: 5, facets: 1 }).catch(() => null),
    listed("/api/ask/usage").then((has) => (has ? answer("/api/ask/usage").catch(() => null) : null)),
    pageFacts(),
    tableNameMap().catch(() => null),
    answer("/api/list", { kind: "concepts", limit: 1, facets: 1 }).then((page) => page.facets).catch(() => null),
  ]);
  const domains = (index.domains || []).map((d, i) => ({ ...d, cls: domainClass(i) }));
  const byId = new Map(domains.map((d) => [d.id, d]));
  const clsOf = (conceptId) => {
    const node = (graph.nodes || []).find((n) => n.id === conceptId);
    return ((node && node.domain && byId.get(node.domain.id)) || {}).cls || "dx";
  };
  const degree = new Map();
  for (const edge of graph.edges || []) {
    degree.set(edge.from, (degree.get(edge.from) || 0) + 1);
    degree.set(edge.to, (degree.get(edge.to) || 0) + 1);
  }
  const nodesOf = (id) => (graph.nodes || []).filter((n) => n.domain && n.domain.id === id)
    .sort((a, b) => (degree.get(b.id) || 0) - (degree.get(a.id) || 0) || a.name.localeCompare(b.name));
  const pairs = domainPairs(graph);
  const facets = board && board.facets;
  const progress = facets ? facets.status : null;
  const openOf = (id) => (facets ? facets.domain[id] || 0
    : nodesOf(id).reduce((sum, n) => sum + (n.open || 0), 0));
  const tables = (index.counts || {}).representations;
  const statusCounts = (conceptFacets && conceptFacets.status) || {};
  const confirmed = statusCounts.confirmed || 0;
  const concepts = (index.counts || {}).concepts || 0;
  // without the status counts (that request failed) the line says nothing about confirmation
  const standing = !concepts ? "目录里还没有概念。" : !conceptFacets ? ""
    : confirmed === 0 ? "目前全部是草拟，等业务方确认。"
      : confirmed === concepts ? "全部概念都已确认。"
        : `已确认 ${confirmed} 个概念，其余是草拟。`;
  const tableOf = new Map();
  const conceptOf = (table) => tableOf.get(table);
  if (usage && usage.tables && usage.tables.length) {
    const rows = await answer("/api/list", { kind: "tables", limit: 200 }).catch(() => null);
    for (const row of (rows && rows.items) || []) tableOf.set(row.table, row.concept);
  }
  return [h("div", { class: "v2 home" },
    pageHead("业务全景", `从 ${tables || 0} 张数据表整理出的业务概念、关系和指标。${standing}`, [
      actionLink("打开全局图", "#/map", "map"), actionLink("去问数", "#/ask", "ask", true)]),
    h("div", { class: panoramaWorthDrawing(domains, pairs) ? "overview" : "overview single" },
      panoramaWorthDrawing(domains, pairs) ? panorama(domains, pairs)
        : h("section", { class: "card pano-none" }, h("p", {}, domains.length
          ? `${domains.length} 个业务域，彼此之间还没有关系。` : "目录里还没有业务域。")),
      h("div", { class: "side-stack" }, stats(index, progress ? progress.open : null),
        progress ? progressCard(progress) : null)),
    featuredSection(facts && facts.featured, clsOf),
    h("section", { class: "section" },
      sectionHead("业务域", "每个域里有哪些概念，数据和指标在哪"),
      domains.length ? h("div", { class: "domains" }, domains.map((d) => domainCard(d, nodesOf(d.id), pairs, byId, openOf(d.id))))
        : emptyState("还没有业务域", "生成目录时会按业务把概念分进业务域。")),
    useFirstSection(index.use_first),
    h("div", { class: "split section" },
      h("section", {}, sectionHead("问数时用得最多的表", null, h("a", { class: "more", href: "#/tables" }, "全部数据表")),
        usageCard(usage, names, conceptOf, clsOf)),
      h("section", {}, sectionHead("最该先确认的问题", null,
        h("a", { class: "more", href: href("questions", null, { status: "open", sort: "impact" }) },
          progress ? `全部 ${progress.open} 个` : "全部")),
      questionsCard(board, names, clsOf))),
    recentSection())];
}
