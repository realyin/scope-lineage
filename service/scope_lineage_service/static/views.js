// The browse views. Each takes the route's id and parameters, fetches the answers it
// shows and returns the nodes to put in <main>. Every catalog string goes in as text.

import {
  BINDING_TEXT, CATEGORY_TEXT, CONSTRAINT_KIND_TEXT, GRAIN_SOURCE_TEXT, KIND_TEXT,
  QUESTION_STATUS_TEXT, RELATION_KIND_TEXT, REP_KIND_TEXT, STATUS_TEXT, STRENGTH_TEXT,
  TABLE_STATUS_TEXT, TIME_TEXT,
  answer, api, append, badge, breakableName, code, conceptLink, fold, grid, h, href, joined, kv, link, pager,
  section, tableLink, text, word,
} from "./dom.js";
import { EDGE_LABELS_UP_TO, centreEdges, drawGraph, drawMap, relationTitle, zoomable } from "./graph.js";

const PAGE = 50;

function crumbs(...parts) {
  const shown = parts.filter((part) => part !== null && part !== undefined && part !== "");
  return h("div", { class: "crumbs" }, joined([link("", null, "目录"), ...shown], " › "));
}

function go(view, id, params) {
  window.location.hash = href(view, id, params).slice(1);
}

function offsetOf(params, name = "offset") {
  const value = Number.parseInt(params.get(name) || "0", 10);
  return Number.isFinite(value) && value > 0 ? value : 0;
}

// ------------------------------------------------------------------ task owners (--owners)

let ownersCache = null;

/** db.table -> [owner, ...] when the server was started with --owners; null otherwise. */
export async function ownersMap() {
  if (ownersCache === null) {
    // the listing names /api/owners only when it is configured: no 404 in the console
    ownersCache = api("/api").then(({ body }) =>
      (body && (body.endpoints || []).some((e) => e.path === "/api/owners"))
        ? api("/api/owners").then((r) => (r.status === 200 && r.body && r.body.tables ? r.body.tables : {}))
        : {}).catch(() => ({}));
  }
  const map = await ownersCache;
  return Object.keys(map).length ? map : null;
}

/** A concept's task owners: its core tables' owners; with no core table, the owners of its
 * other tables and noCore; null when none of its tables has an owner (or no --owners). */
export function conceptOwners(tables, owners) {
  if (!owners || !tables || tables.length === 0) return null;
  const namesOf = (reps) => {
    const out = [];
    for (const rep of reps) {
      for (const name of owners[String(rep.table).toLowerCase()] || []) {
        if (!out.includes(name)) out.push(name);
      }
    }
    return out;
  };
  const core = tables.filter((rep) => rep.kind === "core");
  if (core.length) {
    const names = namesOf(core);
    return names.length ? { names, noCore: false } : null;
  }
  const names = namesOf(tables);
  return names.length ? { names, noCore: true } : null;
}

/** The words the page shows for a conceptOwners() answer (null: no line). */
export function ownersText(found) {
  if (!found) return null;
  return found.noCore ? `无核心表；它的其他表：${found.names.join("、")}` : found.names.join("、");
}

function list(items, render) {
  if (!items || items.length === 0) return h("p", { class: "muted" }, "（无）");
  return h("ul", { class: "plain" }, items.map((item) => h("li", {}, render(item))));
}

// ------------------------------------------------------------------ home

export async function home() {
  const [index, facts, board, asking] = await Promise.all([
    answer("/api/browse"), pageFacts(),
    answer("/api/questions", { status: "open", sort: "impact", limit: 5 }).catch(() => null),
    listed("/api/ask/usage"),
  ]);
  const usage = asking ? await answer("/api/ask/usage").catch(() => null) : null;
  const counts = index.counts || {};
  const summary = [
    ["概念", counts.concepts], ["属性", counts.attributes], ["关系", counts.relations],
    ["表现表", counts.representations], ["指标", counts.metrics], ["码值集", counts.code_sets],
  ].filter(([, n]) => n !== undefined).map(([label, n]) => `${n} 个${label}`);
  const featuredBlock = featuredList(facts && facts.featured);
  const domains = h("ul", {}, index.domains.map((domain) => h("li", {}, link("domain", domain.id, domain.name),
    h("span", { class: "muted" }, ` ${domain.concepts} 个概念 · ${domain.tables} 张表`))));
  const take = await takeBlock(usage, index);
  const recent = recentSeen();
  const searchBox = h("form", { class: "home-search", onsubmit: (event) => {
    event.preventDefault();
    const q = event.target.querySelector("input").value.trim();
    if (q) window.location.hash = `#/search?text=${encodeURIComponent(q)}`;
  } }, h("input", { type: "search", placeholder: "找概念、指标、表、属性……", "aria-label": "搜索目录" }),
  h("button", { type: "submit" }, "搜索"), " ", link("ask", null, "去问数"));
  return [
    h("h1", {}, `本体目录：${text(index.catalog.name)}`),
    index.catalog.description ? h("p", {}, index.catalog.description) : null,
    searchBox,
    h("p", { class: "muted" }, summary.join(" · ")),
    h("div", { class: "home-blocks" },
      h("div", { class: "card" }, h("h2", {}, "了解业务"), featuredBlock,
        h("h3", {}, "业务域"), domains, h("p", {}, link("map", null, "看全局图"))),
      h("div", { class: "card" }, h("h2", {}, "取数"), take),
      h("div", { class: "card" }, h("h2", {}, "待确认"), homePending(board))),
    recent.length ? section("最近看过", h("ul", { class: "inline-list" }, recent.map((item) =>
      h("li", {}, item.kind === "table" ? tableLink(item.id) : link(item.kind, item.id, item.name))))) : null,
    ...useFirst(index.use_first),
  ];
}

/** The featured concepts (--featured), or the most related marked 自动选. */
export function featuredParts(featured) {
  if (!featured || !featured.concepts || !featured.concepts.length) return null;
  return { title: featured.auto ? "精选概念（自动选：关系最多的）" : "精选概念", concepts: featured.concepts };
}

function featuredList(featured) {
  const parts = featuredParts(featured);
  if (!parts) return h("p", { class: "muted" }, "目录里没有概念。");
  return [h("h3", {}, parts.title), h("ul", {}, parts.concepts.map((c) => h("li", {}, link("concept", c.id, c.name),
    c.definition ? h("span", { class: "muted" }, ` ${clipText(c.definition, 40)}`) : null)))];
}

function clipText(value, most) {
  const s = String(value || "");
  return s.length <= most ? s : s.slice(0, most - 1) + "…";
}

/** The 取数 block's shape: by the ask records when an answer used something, else the
 * catalog's own lists (no 「常用」). */
export function takeShape(usage) {
  if (usage && usage.answered && (usage.tables.length || usage.metrics.length)) {
    return { byRecords: true, title: `按问数记录（${usage.answered} 个回答）`, metrics: usage.metrics, tables: usage.tables };
  }
  return { byRecords: false };
}

async function takeBlock(usage, index) {
  const shape = takeShape(usage);
  if (shape.byRecords) {
    return [h("p", { class: "muted" }, shape.title),
      h("h3", {}, "用得最多的指标"), shape.metrics.length ? h("ol", {}, shape.metrics.map((m) =>
        h("li", {}, link("metric", m.id, m.name), h("span", { class: "muted" }, ` ${m.count} 次`)))) : h("p", { class: "muted" }, "（回答里没点名指标）"),
      h("h3", {}, "用得最多的表"), h("ol", {}, shape.tables.map((t) =>
        h("li", {}, tableLink(t.table), h("span", { class: "muted" }, ` ${t.count} 次`))))];
  }
  const withMetrics = index.domains.filter((d) => d.metrics);
  return [
    h("h3", {}, "指标（按业务域）"),
    withMetrics.length ? h("ul", {}, withMetrics.map((d) => h("li", {},
      link("metrics", null, `${d.name}：${d.metrics} 个`, { domain: d.id })))) : h("p", { class: "muted" }, "目录里没有指标。"),
    h("h3", {}, "表（按承载概念）"),
    h("p", {}, link("tables", null, "全部表"), "，或进概念页看「数据在哪」。"),
  ];
}

function homePending(board) {
  if (!board) return h("p", { class: "muted" }, "（取不到待确认问题）");
  if (!board.total) return h("p", { class: "muted" }, "没有待确认的问题。");
  return [h("p", { class: "muted" }, "按影响排在最前的 5 条"), h("ol", {}, board.items.map((item) => h("li", {}, text(item.text || item.id),
    item.table ? h("div", { class: "muted" }, item.table, item.impact ? ` · ${impactText(item.impact)}` : "") : null))),
  h("p", {}, link("questions", null, `全部 ${board.total} 条`, { sort: "impact" }))];
}

/** The summary catalog render puts first in index.md, as the server counted it. */
function useFirst(block) {
  if (!block) return [];
  const rows = block.rows.map((row) => h("tr", {}, h("td", {}, row.name), h("td", { class: "num" }, row.value)));
  return section(block.heading,
    block.notes.map((note) => h("p", {}, note)),
    h("div", { class: "table-wrap" }, h("table", { class: "summary-table" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "缺口"), h("th", { scope: "col" }, "数量"))),
      h("tbody", {}, rows))),
    h("p", { class: "muted" }, "逐张表看见", link("tables", null, "表清单"), "。"));
}

// ------------------------------------------------------------------ domain

export async function domain(id, params) {
  const offset = offsetOf(params);
  const [index, page] = await Promise.all([
    answer("/api/browse"),
    answer("/api/list", { kind: "concepts", domain: id, offset, limit: PAGE }),
  ]);
  const found = index.domains.find((item) => item.id === id);
  if (!found) return [crumbs(), h("p", { class: "error" }, `目录里没有业务域 ${id}`)];
  const rows = page.items.map((concept) => [
    link("concept", concept.id, concept.name), word(KIND_TEXT, concept.kind),
    text(concept.definition), String(concept.tables), word(STATUS_TEXT, concept.status),
  ]);
  return [
    crumbs(found.name),
    h("h1", {}, found.name, badge(id)),
    found.description ? h("p", {}, found.description) : null,
    h("p", {}, link("tables", null, `本域的 ${found.tables} 张表`, { domain: id }),
      found.metrics ? [" · ", link("metrics", null, `${found.metrics} 个指标`, { domain: id })] : null),
    ...section("概念", grid(["概念", "种类", "定义", "表现表", "状态"], rows),
      pager(page, (next) => go("domain", id, { offset: next }))),
  ];
}

// ------------------------------------------------------------------ concept

export async function concept(id, params) {
  const offset = offsetOf(params);
  const [query, graph, tables, metrics, owners, board, facts] = await Promise.all([
    answer("/api/query", { kind: "concept", term: id }, { notFoundOk: true }),
    answer("/api/neighbourhood", { concept: id }, { notFoundOk: true }),
    answer("/api/list", { kind: "tables", concept: id, offset, limit: PAGE }),
    answer("/api/list", { kind: "metrics", concept: id, limit: 200 }),
    ownersMap(),
    answer("/api/questions", { concept: id, status: "open", limit: 5 }).catch(() => null),
    pageFacts(),
  ]);
  const match = query.matches.find((item) => item.id === id) || query.matches[0];
  if (!match) return [crumbs(), h("p", { class: "error" }, `目录里没有概念 ${id}`)];
  remember("concept", match.id, match.name);
  const overview = match.overview || {};
  const open = board ? board.total : 0;
  const identified = (overview.identified_by || []).map((item) =>
    `${item.name}${item.primary ? "（主）" : ""}：${item.scope}，${item.arises}`);
  // as catalog query prints them: the concept, then the role name the catalog gives it
  const participants = (overview.participants || []).map((p) => `${p.concept}（${p.role_name}）`);
  const tableRows = tables.items.map((rep) => [
    tableLink(rep.table), word(REP_KIND_TEXT, rep.kind), word(TIME_TEXT, rep.time),
    String(rep.columns), text(rep.about),
    [word(STATUS_TEXT, rep.status), rep.table_status === "deprecated" ? badge("已废弃", "warn") : null],
  ]);
  const ownerFound = conceptOwners(tables.items, owners);
  const core = tables.items.filter((rep) => rep.kind === "core");
  const where = core.length ? joined(core.map((rep) => tableLink(rep.table)))
    : tables.items.length ? ["无核心表；", joined(tables.items.slice(0, 3).map((rep) => tableLink(rep.table))),
      tables.total > 3 ? ` 等 ${tables.total} 张` : ""] : "没有表现表";
  const cards = [
    ["怎么认出来", identified.length ? list(identified, (line) => line) : "（目录没写标识）"],
    ["状态", overview.states || (match.states && match.states.length ? match.states.join("、") : "（没有状态）")],
    ["数据在哪", where],
    ["常用指标", metrics.items.length ? joined(metrics.items.slice(0, 3).map((m) => link("metric", m.id, m.name)))
      : "（这个概念上没有指标）"],
  ];
  if (match.kind === "event") cards.push(["发生", [overview.occurred_at ? `时间：${overview.occurred_at}` : "（没写发生时间）",
    participants.length ? h("div", {}, `参与者：${participants.join("；")}`) : null]]);
  if (match.kind === "role") cards.push(["由谁承担", [overview.player || "（没写）", overview.condition ? h("div", {}, `成立条件：${overview.condition}`) : null]]);
  const tiers = attributeTiers(match.attributes || [], keyAttributeIds(facts));
  const commonBox = h("div", {});
  const sections = [
    ["关系", graphBlock(graph)],
    ["属性", attributesBlock(tiers)],
    [`表（${tables.total} 张）`, [tables.total ? grid(["表", "种类", "时间形态", "绑定列", "说明", "状态"], tableRows)
      : h("p", { class: "muted" }, "这个概念没有表现表。"),
    tables.total > tables.limit ? pager(tables, (next) => go("concept", id, { offset: next })) : null]],
    [`指标（${metrics.items.length}）`, metrics.items.length ? list(metrics.items, (m) => [link("metric", m.id, m.name), " ",
      h("span", { class: "muted" }, text(m.definition))]) : h("p", { class: "muted" }, "（无）")],
    [`待确认（${open}）`, pendingBlock(board, link("questions", null, "这个概念的全部待确认问题", { concept: match.id }))],
    ["常见问法", commonBox],
  ];
  const blocks = sections.map(([title, body]) => h("section", { class: "page-part" }, h("h2", {}, title), body));
  const common = blocks[blocks.length - 1];
  common.hidden = true;
  fillCommon(commonBox, common, { concept: match.id });
  return [
    crumbs(link("domain", match.domain.id, match.domain.name), match.name),
    h("h1", {}, match.name, badge(word(KIND_TEXT, match.kind)), countBadge(match.status, open)),
    h("p", { class: "muted head-line" }, code(match.id),
      ownerFound ? [" · 任务负责人：", ownersText(ownerFound)] : null,
      " · ", link("questions", null, `待确认 ${open}`, { concept: match.id }),
      (match.synonyms || []).length ? ` · 也叫 ${match.synonyms.join("、")}` : null),
    overview.what || match.definition ? h("p", {}, overview.what || match.definition) : null,
    h("div", { class: "key-cards" }, cards.map(([label, body]) => h("div", { class: "card" }, h("h3", {}, label), h("div", {}, body)))),
    pageToc(blocks),
    ...blocks,
  ];
}

// ------------------------------------------------------------------ W6 page pieces

let listing = null;

/** Whether the server lists ``path`` (an endpoint offered only when configured). */
export async function listed(path) {
  if (listing === null) {
    listing = api("/api").then(({ body }) => new Set(((body && body.endpoints) || []).map((e) => e.path)))
      .catch(() => new Set());
  }
  return (await listing).has(path);
}

let factsCache = null;

/** ``/api/page-facts``: metric and state attribute ids, the featured concepts. */
export function pageFacts() {
  if (factsCache === null) {
    factsCache = answer("/api/page-facts").catch(() => ({ metric_attributes: [], state_attributes: [], featured: null }));
  }
  return factsCache;
}

export function keyAttributeIds(facts) {
  return new Set([...((facts && facts.metric_attributes) || []), ...((facts && facts.state_attributes) || [])]);
}

/** A status with its open questions: 「草拟 · 待确认 3」, 「草拟」 when none. */
export function statusText(status, open) {
  const base = word(STATUS_TEXT, status);
  return open ? `${base} · 待确认 ${open}` : base;
}

function countBadge(status, open) {
  if (!status) return null;
  return badge(statusText(status, open), status === "confirmed" && !open ? "ok" : null);
}

const CATEGORY_ORDER = ["descriptive", "measure", "time", "state", "identifier", "foreign_identifier", "technical"];
export const FOLD_OVER = 10;

/**
 * The attributes in two levels: ``key`` (a metric measures or groups by it, or the
 * concept's 状态 is kept in it) and the rest grouped by category, each group folded past
 * FOLD_OVER. With no key attribute: ``emptyKey``, every group open and sorted by name, and
 * ``filter`` (the section offers a filter box).
 */
export function attributeTiers(attributes, keyIds) {
  const keys = keyIds instanceof Set ? keyIds : new Set(keyIds || []);
  const key = attributes.filter((a) => keys.has(a.id));
  const rest = attributes.filter((a) => !keys.has(a.id));
  const emptyKey = key.length === 0;
  const byCategory = new Map();
  for (const a of rest) {
    const category = a.category || "other";
    if (!byCategory.has(category)) byCategory.set(category, []);
    byCategory.get(category).push(a);
  }
  const order = [...CATEGORY_ORDER, ...[...byCategory.keys()].filter((c) => !CATEGORY_ORDER.includes(c))];
  const groups = order.filter((c) => byCategory.has(c)).map((category) => {
    let items = byCategory.get(category);
    if (emptyKey) items = [...items].sort((a, b) => String(a.name).localeCompare(String(b.name), "zh"));
    return { category, items, folded: !emptyKey && items.length > FOLD_OVER };
  });
  return { key, groups, emptyKey, filter: emptyKey && rest.length > 0 };
}

function attributeRow(a) {
  return h("li", {}, a.name, " ", h("span", { class: "muted" }, code(a.id)));
}

function attributesBlock(tiers) {
  const out = [];
  if (tiers.emptyKey) {
    out.push(h("p", { class: "muted" }, "这个概念的属性没有被指标引用、也没有状态属性。"));
  } else {
    out.push(h("h3", {}, `关键（${tiers.key.length}）`), h("ul", { class: "attr-list" }, tiers.key.map(attributeRow)));
  }
  const groups = tiers.groups.map((group) => {
    const title = `${word(CATEGORY_TEXT, group.category)}（${group.items.length}）`;
    const body = h("ul", { class: "attr-list" }, group.items.map((a) => {
      const li = attributeRow(a);
      li.dataset.hay = `${a.name} ${a.id}`.toLowerCase();
      return li;
    }));
    return fold(title, !group.folded, body);
  });
  if (tiers.filter) {
    const input = h("input", { type: "search", placeholder: "按名称或 id 筛属性", "aria-label": "筛选属性",
      oninput: (event) => {
        const needle = event.target.value.trim().toLowerCase();
        for (const li of box.querySelectorAll("li")) li.hidden = Boolean(needle) && !li.dataset.hay.includes(needle);
      } });
    out.push(h("p", {}, input));
  }
  const box = h("div", {}, groups.length ? groups : h("p", { class: "muted" }, "（无）"));
  out.push(box);
  return out;
}

function pendingBlock(board, more) {
  if (!board) return h("p", { class: "muted" }, "（取不到待确认问题）");
  if (!board.total) return h("p", { class: "muted" }, "没有待确认的问题。");
  return [h("ul", {}, board.items.map((item) => h("li", {}, text(item.text || item.question || item.id),
    item.table ? [" ", h("span", { class: "muted" }, item.table)] : null))),
  board.total > board.items.length ? h("p", {}, more, `（共 ${board.total} 条）`) : h("p", {}, more)];
}

/** 常见问法: marked answers from the ask records; the section stays hidden without --ask or
 * without one. */
async function fillCommon(box, sectionNode, params) {
  if (!(await listed("/api/ask/common"))) return;
  const found = await answer("/api/ask/common", params).catch(() => null);
  if (!found || !found.items.length) return;
  box.replaceChildren(h("ul", {}, found.items.map((item) => h("li", {},
    h("a", { href: `#/ask/${encodeURIComponent(item.conversation)}` }, item.question || "（无题）"),
    " ", badge(item.level === "confirmed" ? "已确认" : "有用", item.level === "confirmed" ? "ok" : null)))));
  sectionNode.hidden = false;
  if (sectionNode.tocButton) sectionNode.tocButton.hidden = false;
}

/** The page's own contents: a button per part (the hash is the route, so no #anchors). */
function pageToc(blocks) {
  return h("nav", { class: "page-toc", "aria-label": "本页目录" }, "本页：", blocks.map((block) => {
    const title = block.querySelector("h2").textContent;
    const button = h("button", { type: "button", class: "linkish", onclick: () => block.scrollIntoView({ behavior: "smooth" }),
      hidden: block.hidden || null }, title);
    block.tocButton = button;
    return button;
  }));
}

// ------------------------------------------------------------------ recently seen (this browser)

const RECENT_KEY = "scope-lineage-recent";

export function rememberIn(list, entry, most = 8) {
  return [entry, ...list.filter((item) => !(item.kind === entry.kind && item.id === entry.id))].slice(0, most);
}

function remember(kind, id, name) {
  try {
    const now = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    localStorage.setItem(RECENT_KEY, JSON.stringify(rememberIn(Array.isArray(now) ? now : [], { kind, id, name })));
  } catch (error) {
    // private mode or storage full: nothing is remembered
  }
}

export function recentSeen() {
  try {
    const now = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    return Array.isArray(now) ? now : [];
  } catch (error) {
    return [];
  }
}

/** The interactive one-hop graph's starting state: only the centre's lines, nothing
 * expanded, and how many lines between neighbours the switch would add. */
export function graphState(graph) {
  return { all: false, expand: null, side: graph.edges.length - centreEdges(graph).length };
}

/** The one-hop graph: a switch for the lines between neighbours, a neighbour expanded in
 * place on click (one at a time; click again to fold), zoom and pan. ``fetchOne`` answers a
 * concept's neighbourhood (the same endpoint). */
function interactiveGraph(graph, fetchOne) {
  const state = graphState(graph);
  const box = h("div", { class: "graph-box" });
  const tools = h("div", { class: "graph-bar" });
  const note = h("p", { class: "muted graph-note" });
  const nameOf = (id) => ((graph.nodes.find((n) => n.id === id)) || {}).name || id;
  const toggle = async (id) => {
    if (state.expand && state.expand.id === id) {
      state.expand = null;
    } else {
      note.textContent = "正在取相关概念……";
      try {
        state.expand = { id, graph: await fetchOne(id) };
      } catch (error) {
        note.textContent = `取不到相关概念：${error.message}`;
        return;
      }
    }
    redraw();
  };
  const redraw = () => {
    const svg = drawGraph(graph, { all: state.all, expand: state.expand, onNode: toggle });
    box.replaceChildren(svg);
    const input = h("input", {
      type: "checkbox", checked: state.all, disabled: state.side === 0,
      onchange: (event) => { state.all = event.target.checked; redraw(); },
    });
    tools.replaceChildren(h("label", {}, input, ` 显示邻居之间的关系（${state.side} 条）`), zoomable(svg));
    note.textContent = "点节点展开 · 点名字打开" +
      (state.expand ? `；已展开「${nameOf(state.expand.id)}」` : "");
  };
  redraw();
  return [tools, box, note];
}

function graphBlock(graph) {
  if (!graph || !graph.centre) return h("p", { class: "muted" }, "（没有关系）");
  const names = new Map(graph.nodes.map((node) => [node.id, node.name]));
  const rows = graph.edges.map((edge) => [
    edge.id ? code(edge.id) : "—",
    word(RELATION_KIND_TEXT, edge.kind),
    edge.kind === "role" || edge.kind === "participation"
      ? relationTitle(edge, names)
      : `${names.get(edge.from)} ${edge.name} ${names.get(edge.to)}` +
        (edge.inverse_name ? ` / ${names.get(edge.to)} ${edge.inverse_name} ${names.get(edge.from)}` : ""),
    edge.cardinality ? `${edge.cardinality.from} : ${edge.cardinality.to}` : "—",
    joinsCell(edge),
    keysCell(edge),
  ]);
  const table = graph.edges.length ? grid(["关系", "种类", "读法", "基数", "语料中的连接", "外键列"], rows) : null;
  const fetchOne = (id) => answer("/api/neighbourhood", { concept: id });
  return [
    ...interactiveGraph(graph, fetchOne),
    graph.nodes.length > EDGE_LABELS_UP_TO
      ? h("p", { class: "muted" }, `图上概念多于 ${EDGE_LABELS_UP_TO} 个，线上不写关系名；每条关系见下表。`) : null,
    graph.truncated ? h("p", { class: "muted" }, `另有 ${graph.truncated} 个相关概念未画，`,
      h("button", { type: "button", class: "linkish", onclick: () => table && table.scrollIntoView({ behavior: "smooth" }) },
        "看关系列表"), "。") : null,
    table,
  ];
}

function joinsCell(edge) {
  const parts = [];
  if (edge.joins) {
    parts.push(h("div", {}, `目录表之间 ${edge.joins.count} 次`));
    for (const on of edge.joins.on) parts.push(h("div", {}, code(on, true)));
  }
  if (edge.source_joins && edge.source_joins.count) {
    parts.push(h("div", {}, `生产任务内 ${edge.source_joins.count} 次`));
    for (const on of edge.source_joins.on) parts.push(h("div", {}, code(on, true)));
  }
  return parts.length ? parts : "—";
}

function keysCell(edge) {
  if (!edge.keys || edge.keys.length === 0) return "—";
  const parts = edge.keys.map((key) => h("div", {}, code(key.column), " → ",
    key.to.length ? joined(key.to.map((target) => code(target))) : "（没有以它为主键的表）",
    key.to_total > key.to.length ? ` 等 ${key.to_total} 列` : ""));
  if (edge.keys_total > edge.keys.length) parts.push(h("div", { class: "muted" }, `共 ${edge.keys_total} 列`));
  return parts;
}

// ------------------------------------------------------------------ metric

export async function metric(id) {
  const pack = await answer("/api/context", { concept: id }, { notFoundOk: true });
  const owner = pack.concepts.find((item) => item.via_metric && item.via_metric.id === id) || pack.concepts[0];
  const found = owner && owner.metrics.find((item) => item.id === id);
  if (!found) return [crumbs(), h("p", { class: "error" }, `目录里没有指标 ${id}`)];
  remember("metric", found.id, found.name);
  const board = await answer("/api/questions", { concept: owner.id, text: found.name, status: "open", limit: 5 })
    .catch(() => null);
  const measure = found.measure;
  const how = [
    ["一句话", found.definition],
    ["度量", measure ? [measure.name, " ", code(measure.id)] : "（计数：没有度量属性）"],
    ["聚合", found.aggregation],
    ["过滤", found.filter],
    ["时间窗", found.time_window],
    ["维度", found.dimensions.length ? joined(found.dimensions.map((d) => d.name)) : null],
    ["可加性", found.additivity],
    ["单位", found.unit],
    ["约束", found.constraints.length ? list(found.constraints, (c) => [code(c.id), " ", text(c.expression)]) : null],
  ];
  const landing = measure && measure.columns.length
    ? list(measure.columns, (column) => columnLink(column))
    : h("p", { class: "muted" }, measure ? "度量属性没有绑定的列。" : "计数指标：数概念的行，表见概念页「数据在哪」。");
  const commonBox = h("div", {});
  const blocks = [
    ["怎么算", kv(how)],
    ["落在哪张表哪一列", landing],
    ["常见问法", commonBox],
    [`相关待确认（${board ? board.total : 0}）`, pendingBlock(board,
      link("questions", null, "概念上的全部待确认问题", { concept: owner.id }))],
  ].map(([title, body]) => h("section", { class: "page-part" }, h("h2", {}, title), body));
  blocks[2].hidden = true;
  fillCommon(commonBox, blocks[2], { metric: found.id });
  return [
    crumbs(conceptLink(owner), found.name),
    h("h1", {}, found.name, badge("指标"), countBadge(found.status, board ? board.total : 0)),
    h("p", { class: "muted" }, code(found.id), " · 在 ", conceptLink(owner), " 上"),
    ...blocks,
  ];
}

function columnLink(column) {
  const table = column.split(".").slice(0, -1).join(".");
  return h("a", { href: href("table", table) }, code(column));
}

// ------------------------------------------------------------------ table

export async function table(name) {
  const [query, pack, semantics, units, owners] = await Promise.all([
    answer("/api/query", { kind: "table", term: name }, { notFoundOk: true }),
    answer("/api/context", { table: name, brief: "true" }, { notFoundOk: true }),
    answer("/api/semantics", { table: name }, { notFoundOk: true }),
    answer("/api/units", { table: name }, { notFoundOk: true }),
    ownersMap(),
  ]);
  const match = query.matches[0];
  const entry = pack.tables[0];
  const doc = semantics.document;
  const title = (match && match.table) || semantics.table || name;
  const out = [
    crumbs(match && match.concept ? conceptLink(match.concept) : null, title),
    h("h1", {}, title,
      match && match.kind ? badge(word(REP_KIND_TEXT, match.kind)) : null,
      match && match.time ? badge(word(TIME_TEXT, match.time)) : null,
      match && match.table_status === "deprecated" ? badge("已废弃", "warn") : null),
  ];
  if (!match && !doc) return [...out, h("p", { class: "error" }, `目录和表语义里都没有表 ${name}`)];
  if (!match) out.push(h("p", { class: "muted" }, "目录里没有这张表；下面只有它的表语义。"));
  if (match && !entry) out.push(h("p", { class: "muted" }, "这张表是码值表：它存放码值，不承载概念。"));
  remember("table", title, title);
  const board = await answer("/api/questions", { table: title, status: "open", limit: 5 }).catch(() => null);
  const open = board ? board.total : 0;
  if (match) out[1].append(countBadge(match.status, open));
  out.push(firstScreen(match, entry, doc));
  const catalogNodes = match ? catalogPart(match, entry, units, owners) : [];
  const semanticsNodes = doc ? semanticsDocument(doc, pageMarks(semantics))
    : h("p", { class: "muted" }, "这张表没有表语义文档：怎么读、注意事项和待确认问题都没有人写下来。");
  out.push(tabs([
    ["目录与列", catalogNodes.length ? catalogNodes : h("p", { class: "muted" }, "目录里没有这张表。")],
    ["表语义与血缘", semanticsNodes],
    [`待确认（${open}）`, [pendingBlock(board, link("questions", null, "这张表的全部待确认问题", { table: title, status: "all" }))]],
  ]));
  return out;
}

/** The table page's first screen: what one row is, how to take it, what it covers. */
function firstScreen(match, entry, doc) {
  const summary = (doc && doc.summary) || {};
  const row = summary.row && typeof summary.row === "object" ? summary.row.text : summary.row;
  const grain = entry ? entry.grain : null;
  return h("div", { class: "first-screen" }, kv([
    ["一行是什么", row || (grain && grain.columns.length ? `粒度 ${grain.columns.join("、")}` : "（表语义没写）")],
    ["怎么取", match ? [match.usage || null, entry && entry.partition ? h("div", {}, partitionText(entry.partition)) : null]
      .filter(Boolean) : null],
    ["范围", match && match.scope && match.scope.length ? list(match.scope, (line) => line) : null],
    ["承载概念", match && match.concept ? conceptLink(match.concept) : null],
  ]));
}

/** Tabs over [label, nodes]: one panel shown at a time; the first to begin with. */
export function tabs(entries) {
  const bar = h("div", { class: "tab-bar", role: "tablist" });
  const panels = entries.map(([, nodes]) => h("div", { class: "tab-panel", role: "tabpanel" }, nodes));
  const buttons = entries.map(([label], index) => h("button", { type: "button", role: "tab",
    onclick: () => show(index) }, label));
  const show = (index) => {
    panels.forEach((panel, i) => { panel.hidden = i !== index; });
    buttons.forEach((button, i) => button.setAttribute("aria-selected", String(i === index)));
  };
  bar.append(...buttons);
  show(0);
  return h("div", { class: "tabs-box" }, bar, ...panels);
}

function catalogPart(match, entry, units, owners) {
  const out = [];
  const grain = entry ? entry.grain : null;
  const taskOwners = owners && owners[String(match.table).toLowerCase()];
  out.push(...section("目录", kv([
    ["承载概念", match.concept ? conceptLink(match.concept) : null],
    ["任务负责人", taskOwners && taskOwners.length ? taskOwners.join("、") : null],
    ["表的种类", match.kind ? word(REP_KIND_TEXT, match.kind) : null],
    ["粒度", grain && grain.columns.length
      ? `${grain.columns.join("、")}（${word(GRAIN_SOURCE_TEXT, grain.source)}）` : (entry ? "未声明" : null)],
    ["时间形态", match.time ? word(TIME_TEXT, match.time) : null],
    ["刷新", match.refresh],
    ["时间列", entry && entry.time_columns.length
      ? entry.time_columns.map((c) => `${c.column}（${c.role}）`).join("、") : null],
    ["分区", entry && entry.partition ? partitionText(entry.partition) : null],
    ["取数提示", match.usage],
    ["记录范围", match.scope && match.scope.length ? list(match.scope, (line) => line) : null],
    ["表状态", match.table_status ? word(TABLE_STATUS_TEXT, match.table_status) : null],
    ["替代表", match.replaced_by ? tableLink(match.replaced_by) : null],
    ["备注", match.notes],
    ["证据与目录矛盾", entry && entry.conflicts ? list(entry.conflicts, (c) => c.text) : null],
  ])));
  if (match.columns) {
    out.push(...section(`绑定列（${match.columns.length}）`, columnsGrid(match, units)));
  }
  if (entry) {
    out.push(...section("关联", entry.joins.length ? grid(["关联列", "标识", "指向", "可关联到", "语料中见过"],
      entry.joins.map((join) => [
        code(join.column), join.identifier.name, join.concept ? conceptLink(join.concept) : "—",
        join.to.length ? joined(join.to.map((t) => h("a", { href: href("table", t.table) }, code(`${t.table}.${t.column}`))))
          : "目录里没有以这个标识为主键的表",
        join.seen.length ? join.seen.map((s) => h("div", {},
          `${s.where === "inside_producing_task" ? "产出任务内部" : "目录表之间"} ${s.count} 次：`,
          joined(s.on.map((on) => code(on, true)), "；"))) : "—",
      ])) : h("p", { class: "muted" }, "（没有外键列）")));
  }
  // the concept's constraints (catalog context), then the rules citing this table that are
  // not among them (catalog query table)
  const constraints = [...(entry ? entry.constraints : [])];
  for (const rule of match.constraints || []) {
    if (!constraints.some((c) => c.id === rule.id)) constraints.push(rule);
  }
  out.push(...section("约束", constraints.length ? grid(["约束", "种类", "针对", "表达式", "强度"],
    constraints.map((c) => [code(c.id), word(CONSTRAINT_KIND_TEXT, c.kind),
      c.on && typeof c.on === "object" ? c.on.name : text(c.on), text(c.expression),
      c.strength ? word(STRENGTH_TEXT, c.strength) : "—"])) : h("p", { class: "muted" }, "（无）")));
  if (entry) {
    out.push(...section("这个概念上的指标", list(entry.metrics, (m) => link("metric", m.id, m.name))));
  }
  if (match.code_sets && match.code_sets.length) {
    out.push(...section("码值来源", list(match.code_sets, (s) => [s.name, " ", code(s.id)])));
  }
  return out;
}

function partitionText(item) {
  const columns = item.columns.join("、");
  if (item.reading === "full_copy") return `${columns}：每个分区一份全量，只取一个分区（跨分区相加会重复计数）`;
  if (item.reading === "write_batch") {
    const how = item.period_columns.length ? `按事件时间列 ${item.period_columns.join("、")} 过滤时段`
      : "时段按「取数」写明的日期列过滤";
    return `${columns}：写入批次，不是事件日期，${how}`;
  }
  return `${columns}：目录没记录每个分区是不是一份全量，按「取数」读`;
}

const GRID_COLUMNS = ["列", "绑定", "指向", "血缘", ""];
// width classes (app.css): name and binding never wrap, the target keeps a minimum width,
// the lineage expression keeps its own so a narrow screen scrolls instead of squeezing
export const GRID_CLASSES = ["short", "short", "col-prose", "col-expr", "short"];

/** The code values a bound column carries, as text: its own map, then each code set. */
export function codeTexts(column) {
  const parts = [];
  if (column.code_map) parts.push(Object.entries(column.code_map).map(([k, v]) => `${k}=${v}`).join("、"));
  for (const set of column.code_sets || []) {
    parts.push(`${set.name}（${set.id}）` +
      (set.keys ? `：${set.keys.map((k) => `${k.key}→${k.value}=${k.meaning}`).join("、")}` : ""));
  }
  return parts;
}

/** Everything the filter box looks in for one bound column, folded to lower case. */
export function columnHaystack(column, unit) {
  return [
    column.column, word(BINDING_TEXT, column.to), column.to, column.ref_name, column.ref,
    column.concept ? column.concept.name : null, column.concept ? column.concept.id : null,
    column.via, column.derivation, ...codeTexts(column), unit ? unit.text : null,
  ].filter((part) => part !== null && part !== undefined && part !== "").join("\n").toLowerCase();
}

/** The positions of the columns a filter keeps: ``needle`` found in a column's words (case
 * ignored; blank keeps all) and, when ``binding`` is given, bound that way. */
export function filterColumns(columns, needle, binding, units) {
  const wanted = String(needle || "").trim().toLowerCase();
  const kept = [];
  columns.forEach((column, index) => {
    if (binding && column.to !== binding) return;
    if (wanted && !columnHaystack(column, units ? units.get(column.column) : null).includes(wanted)) return;
    kept.push(index);
  });
  return kept;
}

/** How many columns each binding kind has, in the order they first appear. */
export function bindingCounts(columns) {
  const counts = new Map();
  for (const column of columns) counts.set(column.to, (counts.get(column.to) || 0) + 1);
  return [...counts.entries()];
}

function columnsGrid(match, unitAnswer) {
  const units = new Map(((unitAnswer && unitAnswer.columns) || []).map((u) => [u.column, u]));
  const body = h("tbody", {});
  const rows = match.columns.map((column) => {
    const unit = units.get(column.column);
    const target = [column.ref_name ? [column.ref_name, " ", code(column.ref)] : null,
      column.concept ? [" · ", conceptLink(column.concept)] : null,
      column.via ? ` · 经由 ${column.via}` : null,
      column.self_reference ? " · 自关联" : null,
      unit && unit.text ? h("span", { class: "unit" }, `单位：${unit.text}`) : null];
    const more = h("button", { type: "button" }, "详情");
    const row = h("tr", {},
      h("td", { class: GRID_CLASSES[0] }, code(column.column)),
      h("td", { class: GRID_CLASSES[1] }, word(BINDING_TEXT, column.to)),
      h("td", { class: GRID_CLASSES[2] }, column.ref_name || column.concept || column.via || (unit && unit.text) ? target : "—"),
      h("td", { class: GRID_CLASSES[3] }, column.evidence && column.evidence.expression ? code(column.evidence.expression, true) : "—"),
      h("td", { class: GRID_CLASSES[4] }, more));
    // code values and 口径 only on the columns that have them, on a line under the column
    const extra = [];
    const codes = codeTexts(column);
    if (codes.length) extra.push(h("div", {}, "码值：", joined(codes, "；")));
    if (column.derivation) extra.push(h("div", {}, "口径：", column.derivation));
    const extraRow = extra.length
      ? h("tr", { class: "column-extra" }, h("td", {}), h("td", { colspan: String(GRID_COLUMNS.length - 1) }, extra))
      : null;
    if (extraRow) row.classList.add("has-extra");
    more.addEventListener("click", () => toggleColumn(extraRow || row, more, `${match.table}.${column.column}`, unit));
    body.append(row);
    if (extraRow) body.append(extraRow);
    return { row, extraRow };
  });
  const head = h("tr", {}, GRID_COLUMNS.map((n, i) => h("th", { scope: "col", class: GRID_CLASSES[i] }, n)));
  const table = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, head), body));
  if (match.columns.length <= 12) return table;
  // a wide table: a filter over the columns
  const search = h("input", { type: "search", placeholder: "列名、指向的属性、码值、口径、单位", "aria-label": "筛选列" });
  const kinds = h("select", { "aria-label": "按绑定筛选" },
    h("option", { value: "" }, `全部绑定（${match.columns.length}）`),
    bindingCounts(match.columns).map(([kind, count]) => h("option", { value: kind }, `${word(BINDING_TEXT, kind)}（${count}）`)));
  const shown = h("span", { class: "muted" });
  const apply = () => {
    const kept = new Set(filterColumns(match.columns, search.value, kinds.value, units));
    rows.forEach(({ row, extraRow }, index) => {
      const hide = !kept.has(index);
      row.hidden = hide;
      if (extraRow) extraRow.hidden = hide;
      const detail = (extraRow || row).nextElementSibling;
      if (detail && detail.classList.contains("column-detail")) detail.hidden = hide;
    });
    shown.textContent = `显示 ${kept.size} / ${match.columns.length} 列`;
  };
  search.addEventListener("input", apply);
  kinds.addEventListener("change", apply);
  apply();
  return [h("div", { class: "column-filter" }, h("label", {}, "筛选列 ", search), kinds, shown), table];
}

/** One column in full (catalog context --column), in a row under the column's row. */
async function toggleColumn(row, button, address, unit) {
  const next = row.nextElementSibling;
  if (next && next.classList.contains("column-detail")) {
    next.remove();
    button.textContent = "详情";
    return;
  }
  button.disabled = true;
  const cell = h("td", { colspan: String(GRID_COLUMNS.length) }, h("span", { class: "muted" }, "正在加载……"));
  row.after(h("tr", { class: "column-detail" }, cell));
  try {
    const pack = await answer("/api/context", { column: address }, { notFoundOk: true });
    const column = pack.columns[0];
    cell.replaceChildren(column ? columnDetail(column, unit) : h("span", { class: "muted" }, "没有更多信息。"));
    button.textContent = "收起";
  } catch (error) {
    cell.replaceChildren(h("span", { class: "error" }, error.message));
  } finally {
    button.disabled = false;
  }
}

function columnDetail(column, unit) {
  const catalog = column.catalog || {};
  const sem = column.semantics || {};
  const values = (catalog.code_sets || []).map((set) => h("div", {}, code(set.code_set), "：",
    set.values.map((v) => `${v.value}=${v.meaning || "含义待确认"}${v.unconfirmed ? "（待确认）" : ""}`).join("、")));
  return kv([
    ["目录定义", catalog.definition],
    // the words the context pack prints, with its mark when the material does not give it
    ["单位", unit && unit.text ? unit.text : catalog.unit],
    ["目录码值", values.length ? values : null],
    ["时间角色", catalog.time_role],
    ["表语义含义", sem.meaning],
    ["类别", sem.category ? word(CATEGORY_TEXT, sem.category) : null],
    ["口径", sem.derivation],
    ["表语义码值", sem.code_values ? sem.code_values.map((v) => `${v.value}=${text(v.meaning)}`).join("、") : null],
    ["观测取值", sem.observed_values ? observedValuesText(sem) : null],
    ["为空", sem.null_meaning],
    ["要注意", column.watch.length ? list(column.watch, (w) => w.text) : null],
    ["待确认问题", column.questions.length ? list(column.questions, (q) =>
      [`${q.id} `, badge(q.status === "set_aside" ? "已搁置" : word(QUESTION_STATUS_TEXT, q.status)),
        q.written === false ? badge("未写回", "warn") : null, " ", text(q.text),
        q.answer ? h("div", { class: "muted" }, `回答：${q.answer}`) : null]) : null],
  ]);
}

// ---------------------------------------------------------- table semantics

const SUMMARY_LABELS = [
  ["what", "这张表是什么"], ["row", "一行是什么"], ["refresh", "更新与取数"], ["scope", "收哪些数据"],
  ["good_for", "适合用来"], ["not_for", "不适合"], ["watch", "要注意"], ["questions", "待确认问题"],
  ["upstream", "数据从哪来"], ["downstream", "谁在用"],
];
const VALUE_LABELS = {
  text: "说明", grain_columns: "粒度列", grain_source: "粒度来源", unique: "唯一", note: "备注",
  cycle: "周期", time: "时间形态", how_to_read: "取数", watch: "注意", rule_refs: "规则",
  kind: "种类", refs: "涉及", id: "编号", about: "涉及", status: "状态", table: "表", task: "任务",
  role: "作用", column: "字段", meaning: "含义", category: "类别", derivation: "口径",
  branches: "分支", code_values: "码值", null_meaning: "为空", sql: "SQL", name: "名称",
  purpose: "用途", sources: "来源", confidence: "置信", value: "值", branch: "分支",
};

// enum values of a table-semantics document, in the words its rendered page uses
const ENUM_WORDS = {
  grain_source: GRAIN_SOURCE_TEXT,
  unique: { yes: "全表唯一", no: "不能保证唯一", unknown: "是否唯一未知" },
  time: TIME_TEXT,
  cycle: { daily: "每天", hourly: "每小时", weekly: "每周", monthly: "每月" },
  sources: {
    comment: "注释", sql: "SQL", sql_comment: "SQL 注释", metadata: "元数据", task: "任务",
    inferred: "推断", confirmed: "确认",
  },
  confidence: { high: "高置信", medium: "中置信", low: "低置信" },
  kind: { conflict: "矛盾", risk: "风险", deprecated: "已废弃", coverage: "覆盖", other: "其他" },
  role: {
    main: "主表", enrich: "补充字段", filter: "过滤", dedup: "去重", union_branch: "合并分支",
    lookup: "查码", other: "其他",
  },
  category: CATEGORY_TEXT,
  status: QUESTION_STATUS_TEXT,
};
const RULE_KIND_TEXT = { filter: "过滤", join: "关联", dedup: "去重", derive: "派生", union: "合并", other: "其他" };

/** The page's marks on a table's questions, from the keys the server puts beside the
 * document when it takes the page's answers (``unwritten``, ``page``, and
 * ``unwritten_slots`` when a structured answer is overlaid); null otherwise. */
export function pageMarks(answer) {
  if (!answer || (!("unwritten" in answer) && !("page" in answer))) return null;
  return { unwritten: new Set(answer.unwritten || []), page: answer.page || {},
    slots: new Set(answer.unwritten_slots || []) };
}

/** The words of a column's unwritten slots (「含义」「码值 X」), or null when none. */
export function slotMarks(marks, column) {
  if (!marks || !marks.slots) return null;
  const words = [];
  if (marks.slots.has(`column:${column}.meaning`)) words.push("含义");
  const prefix = `column:${column}.code_values:`;
  const codes = [...marks.slots].filter((slot) => slot.startsWith(prefix)).map((slot) => slot.slice(prefix.length)).sort();
  if (codes.length) words.push(`码值 ${codes.join("、")}`);
  if (marks.slots.has(`column:${column}.observed_values`)) words.push("观测取值");
  return words.length ? words.join("、") : null;
}

/** The input tables whose confirmed observation is not written back yet. */
export function inputSlotMarks(marks) {
  if (!marks || !marks.slots) return [];
  return [...marks.slots].filter((slot) => slot.startsWith("input:")).map((slot) => slot.slice("input:".length)).sort();
}

function semanticsDocument(doc, marks) {
  const summary = doc.summary || {};
  const parts = [];
  parts.push(fold("一页纸", true, ...SUMMARY_LABELS.filter(([key]) => key in summary)
    .map(([key, label]) => fold(`${label}${countOf(summary[key])}`, key === "what" || key === "row" ||
      key === "questions", summaryValue(key, summary[key], marks))),
  ...Object.keys(summary).filter((key) => !SUMMARY_LABELS.some(([k]) => k === key))
    .map((key) => fold(key, false, value(summary[key])))));
  if (doc.columns) parts.push(fold(`字段（${doc.columns.length}）`, false, semanticsColumns(doc.columns, marks)));
  const process = [];
  for (const task of doc.tasks || (doc.task ? [doc.task] : [])) process.push(h("div", {}, "产出任务：", value(task)));
  if (doc.steps && doc.steps.length) process.push(h("ol", {}, doc.steps.map((step) => h("li", {}, text(step)))));
  if (process.length) parts.push(fold("加工过程", false, process));
  if (doc.rules) {
    parts.push(fold(`规则（原文）（${doc.rules.length}）`, false, doc.rules.length
      ? doc.rules.map((rule) => h("div", {}, h("h3", {}, `${rule.id} ${rule.kind ? word(RULE_KIND_TEXT, rule.kind) : ""}`), h("p", {}, text(rule.text)),
        rule.sql ? h("pre", {}, rule.sql) : null))
      : h("p", { class: "muted" }, "（无）")));
  }
  if (doc.observed_inputs && doc.observed_inputs.length) {
    parts.push(fold(`上游观测（${doc.observed_inputs.length}）`, false,
      list(doc.observed_inputs, (o) => [tableLink(o.table), " ", observedInputText(o)])));
  }
  const pendingInputs = inputSlotMarks(marks);
  if (pendingInputs.length) {
    parts.push(h("p", {}, badge("观测未写回", "warn"), " 上游 ", joined(pendingInputs.map(tableLink)),
      "：页面上已确认，导出确认文件、写回后才进文档。"));
  }
  const known = new Set(["summary", "columns", "rules", "steps", "task", "tasks", "table", "doc_format",
    "observed_inputs"]);
  const rest = Object.keys(doc).filter((key) => !known.has(key));
  if (rest.length) parts.push(fold("来源说明", false, kv(rest.map((key) => [key, value(doc[key])]))));
  return parts;
}

function countOf(item) {
  return Array.isArray(item) ? `（${item.length}）` : "";
}

function summaryValue(key, item, marks) {
  if (key === "questions" && Array.isArray(item)) {
    return list(item, (q) => {
      const note = marks ? marks.page[q.id] : null;
      const aside = note && (note.kind === "invalid" || note.kind === "not_applicable") && q.status !== "answered";
      const status = aside ? "已搁置" : word(QUESTION_STATUS_TEXT, q.status);
      return [`${q.id || ""} `, badge(status, q.status === "open" && !aside ? "warn" : null),
        marks && marks.unwritten.has(q.id) ? badge("未写回", "warn") : null,
        " ", text(q.text), q.about && q.about.length ? h("span", { class: "muted" }, `（${q.about.join("、")}）`) : null,
        q.status === "answered" && q.answer ? h("div", { class: "muted" },
          `回答：${q.answer}（${[q.answered_by, q.answered_on].filter(Boolean).join("，") || "未署名"}）`) : null,
        note && q.status !== "answered" ? h("div", { class: "muted" },
          `页面备注：${recordText(note)}（${[note.by, note.date].filter(Boolean).join("，")}）`) : null];
    });
  }
  if (key === "row" && marks && marks.slots && marks.slots.has("summary.row.observed") && !marks.slots.has("row")) {
    return [badge("观测未写回", "warn"), " ", item && (item.observed || item.grain_source === "observed")
      ? rowValue(item) : value(item)];
  }
  if (key === "row" && marks && marks.slots && marks.slots.has("row")) {
    return [badge("未写回", "warn"), " ", item && (item.observed || item.grain_source === "observed")
      ? rowValue(item) : value(item)];
  }
  if (key === "row" && item && (item.observed || item.grain_source === "observed")) {
    return rowValue(item);
  }
  if (key === "upstream" || key === "downstream") {
    return list(item, (u) => [u.table ? tableLink(u.table) : null, u.task ? [" ", h("span", { class: "muted" }, `任务 ${u.task}`)] : null,
      u.role ? ` · ${word(ENUM_WORDS.role, u.role)}` : null, u.text ? ` · ${u.text}` : null]);
  }
  return value(item);
}

function semanticsColumns(columns, marks) {
  // the observed values get a column only when some column has them
  const observed = columns.some((c) => c.observed_values);
  return grid(["字段", "含义", "类别", "码值", "口径", "为空", ...(observed ? ["观测取值"] : [])], columns.map((c) => [
    slotMarks(marks, c.column) ? [code(c.column), " ", badge(`未写回：${slotMarks(marks, c.column)}`, "warn")] : code(c.column),
    text(c.meaning), word(CATEGORY_TEXT, c.category),
    c.code_values && c.code_values.length ? c.code_values.map((v) => `${v.value}=${text(v.meaning)}`).join("、") : "—",
    text(c.derivation), text(c.null_meaning),
    ...(observed ? [c.observed_values ? observedValuesText(c) : "—"] : []),
  ]));
}

// ------------------------------------------------------------- observations
// What a platform query found in the partitions it read, said as the table page and the
// context pack say it (scope_lineage/observation_words.py): with the partition, the query
// and the day, never 「唯一」 -- an observation is no definition.

/** 「分区 dt=20261119」, 「分区 dt 20261116–20261122 共 7 个分区」 or 「全表」. */
export function partitionWords(partition) {
  const column = partition ? partition.column : null;
  if (column === null || column === undefined) return "全表";
  if ("from" in partition) {
    return `分区 ${column} ${partition.from}–${partition.to}${partition.count ? ` 共 ${partition.count} 个分区` : ""}`;
  }
  const values = (partition.values || []).map(String);
  if (values.length === 1) return `分区 ${column}=${values[0]}`;
  return values.length ? `分区 ${column} ${values.join("、")}` : `分区 ${column}`;
}

/** 「在分区 … 内（查询 …，… 执行，N 行）」. */
export function observedWhere(o) {
  const place = partitionWords(o.partition);
  const parts = [`查询 ${o.query}`];
  if (o.requested) parts.push(`原定 ${o.requested}，回退到最近可用分区`);
  if (o.filter) parts.push(`条件 ${o.filter}`);
  parts.push(`${o.on} 执行`, `${o.rows} 行`);
  if (o.observed_on) parts.push(`取自 ${o.observed_on}`);
  const spaced = place === "全表" || place.endsWith("个分区") ? place : `${place} `;
  return `在${spaced}内（${parts.join("，")}）`;
}

function observedCount(o, columns) {
  const cols = `(${columns.join(", ")})`;
  let said;
  if (o.unique === "yes") {
    said = `按 ${cols} 计数无重复${o.keys !== undefined ? `（${o.keys} 个键）` : ""}`;
  } else {
    const detail = [o.keys !== undefined ? `${o.keys} 个键里` : null,
      o.duplicate_keys !== undefined ? `${o.duplicate_keys} 个重复` : null].filter(Boolean).join(" ");
    said = `按 ${cols} 计数有重复${detail ? `（${detail}）` : ""}`;
  }
  const partition = o.partition || {};
  if ("from" in partition || (partition.values || []).length > 1) {
    said += o.within === "each_partition" ? "，每个分区内分别计数" : "，所有观测分区合起来计数";
  }
  return said;
}

/** The row's observation: where, what it counted, and that it is no definition. */
export function observedRowText(o) {
  return `${observedWhere(o)}${observedCount(o, o.grain_columns)}，只说明这些分区，不是定义`;
}

/** An input table's observation after its name, under this table's read conditions. */
export function observedInputText(o) {
  const effect = o.unique === "yes" ? "按这几列关联它时在该分区内不放大；别的分区、别的目标表没观测"
    : "按这几列关联它时会放大行数";
  return `${observedWhere(o)}${observedCount(o, o.columns)}；${effect}`;
}

/** An observed value; the empty string as 「''（空串）」, not as nothing. */
function observedValueWord(value) {
  return String(value) === "" ? "''（空串）" : String(value).split(/\s+/).filter(Boolean).join(" ");
}

/** A column's observed values with their counts; never a code list. */
export function observedValuesText(column) {
  const o = column.observed_values;
  const items = o.values || [];
  const parts = [];
  if (items.length) {
    parts.push(`出现 ${items.map((v) => `${observedValueWord(v.value)}（${v.count} 行）`).join("、")}，${o.complete ? "已列全" : "未列全"}`);
  }
  if (o.absent && o.absent.length) parts.push(`没有出现 ${o.absent.map(observedValueWord).join("、")}`);
  const counts = [o.distinct !== undefined ? `去重 ${o.distinct} 个` : "",
    o.nulls !== undefined ? `空值 ${o.nulls} 个` : ""].filter(Boolean).join("、");
  if (!items.length) parts.push(counts ? `只给计数：${counts}` : "只给计数");
  else if (counts) parts.push(counts);
  return `观测：${observedWhere(o)}${parts.join("；")}；观测不给含义，不是码值表`;
}

/** The words for a row's ``unique``: an observed grain is said as its observation. */
export function rowUniqueText(row) {
  if (row.grain_source !== "observed") return word(ENUM_WORDS.unique, row.unique);
  if (row.observed) return observedRowText(row.observed);
  return word({ yes: "在观测的分区内无重复（观测，不是定义）", no: "在观测的分区内有重复", unknown: "是否唯一未知" }, row.unique);
}

function rowValue(row) {
  const pairs = Object.entries(row).filter(([name]) => name !== "observed").map(([name, inner]) =>
    [VALUE_LABELS[name] || name, name === "unique" ? rowUniqueText(row) : value(inner, name)]);
  if (row.observed && row.grain_source !== "observed") pairs.push(["观测", observedRowText(row.observed)]);
  return kv(pairs);
}

/** Any JSON value as text, lists and key/value pairs; nothing is markup. ``key`` names
 * the field the value is in, for its enum words. */
function value(item, key) {
  const words = key && ENUM_WORDS[key];
  if (item === null || item === undefined || item === "") return "—";
  if (Array.isArray(item)) {
    if (item.every((x) => typeof x !== "object" || x === null)) {
      return item.map((x) => (words ? word(words, x) : String(x))).join("、") || "（无）";
    }
    return list(item, (x) => value(x));
  }
  if (typeof item === "object") {
    return kv(Object.entries(item).map(([name, inner]) => [VALUE_LABELS[name] || name, value(inner, name)]));
  }
  return words ? word(words, item) : String(item);
}

// ------------------------------------------------------------------ lists

function filterForm(fields, onSubmit) {
  const form = h("form", { class: "filters" }, fields, h("button", { type: "submit" }, "筛选"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    onSubmit(Object.fromEntries(new FormData(form).entries()));
  });
  return form;
}

function input(name, label, value, placeholder) {
  return h("label", {}, label, h("input", { name, value: value || "", placeholder: placeholder || "", type: "text" }));
}

// The orders the table list offers: by name, or by one by-table number (the server sorts
// the whole filtered list; a table without a table-semantics document comes last).
// Never a sum of several: there is no score.
export const TABLE_SORT_CHOICES = [
  ["", "表名"], ["-table", "表名（倒序）"],
  ["-columns", "列数，多的在前"], ["columns", "列数，少的在前"],
  ["-open", "待确认问题，多的在前"], ["open", "待确认问题，少的在前"],
  ["-measures", "度量列，多的在前"], ["measures", "度量列，少的在前"],
  ["-unit_unsupported", "单位无材料依据的列，多的在前"], ["unit_unsupported", "单位无材料依据的列，少的在前"],
  ["-unmapped", "未绑定列，多的在前"], ["unmapped", "未绑定列，少的在前"],
  ["-watch", "注意事项，多的在前"], ["watch", "注意事项，少的在前"],
  ["-watch_conflicts", "与材料矛盾的注意事项，多的在前"], ["watch_conflicts", "与材料矛盾的注意事项，少的在前"],
];

// width classes of the table list's columns (app.css): the name wraps at "." and "_" up to
// a cap, short columns never wrap, the description keeps a minimum width
export const TABLE_LIST_CLASSES = ["col-name", "short", "short", "short", "short", "col-prose"];

export async function tables(_, params) {
  const filters = {
    text: params.get("text"), domain: params.get("domain"), concept: params.get("concept"),
    sort: params.get("sort"),
  };
  const offset = offsetOf(params);
  const page = await answer("/api/list", { kind: "tables", ...filters, offset, limit: PAGE });
  const byTable = page.by_table || null;
  const columns = byTable ? byTable.columns : [];
  const rows = page.items.map((rep) => [
    h("a", { href: href("table", rep.table), class: "name" }, breakableName(rep.table)),
    conceptLink(rep.concept), word(REP_KIND_TEXT, rep.kind),
    word(TIME_TEXT, rep.time), String(rep.columns), text(rep.about),
    ...columns.map((column) => rep.by_table.cells[column.key]),
  ]);
  // name and column counts need no table-semantics documents; the rest do
  const sorts = byTable ? TABLE_SORT_CHOICES : TABLE_SORT_CHOICES.slice(0, 4);
  const fields = [input("text", "表名包含", filters.text), input("concept", "概念", filters.concept, "id 或名称"),
    input("domain", "业务域", filters.domain, "domain:…"), select("sort", "排序", sorts, filters.sort)];
  return [
    crumbs("表"),
    h("h1", {}, "表"),
    filterForm(fields, (values) => go("tables", null, values)),
    byTable ? h("p", { class: "muted" },
      "表名之后几列与 index.md「按表看」相同：度量列是绑定到度量属性的列；单位有没有材料依据按属性判断，" +
      "与取数包标注单位用的是同一条规则。默认按表名排列；按某一列排序时，没有表语义的表排在最后。")
      : h("p", { class: "muted" }, "服务启动时没有给表语义目录（--semantics），这里没有「按表看」的几列。"),
    byTable && byTable.note ? h("p", { class: "muted" }, byTable.note) : null,
    grid(["表", "概念", "种类", "时间形态", "绑定列", "说明", ...columns.map((column) => column.label)], rows,
      TABLE_LIST_CLASSES.concat(columns.map(() => "short"))),
    pager(page, (next) => go("tables", null, { ...filters, offset: next })),
  ];
}

function select(name, label, options, current) {
  return h("label", {}, label, h("select", { name }, options.map(([valueOf, labelOf]) =>
    h("option", { value: valueOf, selected: valueOf === (current || "") || null }, labelOf))));
}

export async function metrics(_, params) {
  const filters = { text: params.get("text"), domain: params.get("domain"), concept: params.get("concept") };
  const offset = offsetOf(params);
  const page = await answer("/api/list", { kind: "metrics", ...filters, offset, limit: PAGE });
  const rows = page.items.map((m) => [
    link("metric", m.id, m.name), m.on ? conceptLink(m.on) : "—", text(m.aggregation), text(m.definition),
    word(STATUS_TEXT, m.status),
  ]);
  return [
    crumbs("指标"),
    h("h1", {}, "指标"),
    filterForm([input("text", "名称包含", filters.text), input("concept", "概念", filters.concept, "id 或名称"),
      input("domain", "业务域", filters.domain, "domain:…")],
    (values) => go("metrics", null, values)),
    grid(["指标", "概念", "聚合", "定义", "状态"], rows),
    pager(page, (next) => go("metrics", null, { ...filters, offset: next })),
  ];
}

// ------------------------------------------------------------------ questions

const SOURCE_TEXT = { semantics: "表语义", pending: "待确认的定义" };

// The page's answers (a server started with --answers). The pure functions below build what
// a card shows and what it sends; the views after them draw and post.

/** The kinds of record a person may leave on a question, in the order the menu offers. */
export const RECORD_KINDS = [
  ["answer", "回答"], ["partial", "部分回答"], ["deferred", "暂时确认不了"],
  ["redirect", "该问某某"], ["invalid", "问题有误"], ["not_applicable", "不适用"],
];
export const NOTE_TEXT = {
  partial: "部分回答", deferred: "暂时确认不了", redirect: "该问", invalid: "问题有误",
  not_applicable: "不适用",
};
export const CHOICE_TEXT = { yes: "是", no: "否" };
const CHOICE_KINDS = ["answer", "partial"];
export const MAX_TEXT = 1000;
export const MAX_NAME = 60;
export const NAME_KEY = "scope-lineage-service.answers.by";
export const EXPORT_FILE = "semantic-confirmations.json";
const ANSWER_KEYS = ["answer", "answered_by", "answered_on"];

/** The status filter's choices: 已搁置 only when the server takes the page's answers. */
export function statusChoices(answersOn) {
  const choices = [["open", "待确认"], ["answered", "已回答"]];
  if (answersOn) choices.push(["set_aside", "已搁置"]);
  choices.push(["all", "全部"]);
  return choices;
}

/** What the card of a table-semantics item shows, from the board's item:
 * ``open`` (no answer), ``answered`` (the document's answer), ``unwritten`` (the page's
 * answer, not written back), ``note`` (a page note on an open question), ``set_aside``
 * (a note that sets it aside); ``unmatched`` is true when the item's page record did not
 * match the document (the card shows the document as it is). ``canNote``: a note may be
 * left (the document has not answered it). */
export function cardState(item) {
  const unmatched = item.record_state === "unmatched";
  let mode = "open";
  if (item.written === false) mode = "unwritten";
  else if (item.status === "set_aside") mode = "set_aside";
  else if (item.page) mode = "note";
  else if (item.status === "answered") mode = "answered";
  const disk = diskOf(item);
  return { mode, unmatched, canNote: disk === null, record: item.record || null, disk };
}

/** The document's answer to the item as the board shows it: the record's ``disk`` when the
 * item carries a page record, otherwise the item's own answer (it is not overlaid). */
export function diskOf(item) {
  if (item.record) return item.disk || null;
  if (item.status !== "answered") return null;
  const out = {};
  for (const key of ANSWER_KEYS) out[key] = item[key] === undefined ? null : item[key];
  return out;
}

/** ``seen``: what the page showed of the question, sent back so the server can refuse
 * (409) an answer to something that changed since. */
export function seenOf(item) {
  return { disk: diskOf(item), record: item.record || null };
}

/** The text and fields of a record as one line: ``否：…``, or ``该问 某某：…``. */
export function recordText(record) {
  if (!record) return "";
  if (record.target) {
    const generated = structuredSentence(record.target, record.value);
    return record.answer ? `${generated}；${record.answer}` : generated;
  }
  const text = record.kind === "answer" ? record.answer : record.reason;
  const choice = CHOICE_TEXT[record.choice] ? `${CHOICE_TEXT[record.choice]}：` : "";
  if (record.kind === "answer") return `${choice}${text}`;
  const label = NOTE_TEXT[record.kind] || record.kind;
  const to = record.kind === "redirect" && record.to ? ` ${record.to}` : "";
  return `${label}${to}：${choice}${text}`;
}

// a typed text with its ends stripped, nothing else changed (what the server stores)
function normalised(value) {
  return String(value === null || value === undefined ? "" : value).trim();
}

/** The sentence why a form cannot be sent yet, or null. Mirrors the server's guards. */
export function formProblem(form) {
  const by = normalised(form.by);
  const text = normalised(form.text);
  if (!by) return "先填回答人。";
  if ([...by].length > MAX_NAME) return `回答人最多 ${MAX_NAME} 个字。`;
  if (!text) return form.kind === "answer" ? "回答不能是空的。" : "理由不能是空的。";
  if ([...text].length > MAX_TEXT) return `最多 ${MAX_TEXT} 个字。`;
  if (/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(text + by + normalised(form.to))) {
    return "写在一行里：不能有换行或控制字符。";
  }
  if (form.kind === "redirect" && !normalised(form.to)) return "写上该问谁。";
  if (form.kind === "redirect" && [...normalised(form.to)].length > MAX_NAME) {
    return `该问谁最多 ${MAX_NAME} 个字。`;
  }
  return null;
}

/** ``POST /api/answers``'s body for the item's card: ``form`` is
 * ``{kind, text, choice, to, by}`` as typed; ``asked`` is the question as shown. */
export function answerBody(item, form) {
  return recordBody(item.table, item.id, item.text, seenOf(item), form);
}

/** The body to answer again a record that did not match, to the question as it is now
 * (``entry`` from the board's ``answers.unmatched``). */
export function againBody(entry, form) {
  const now = entry.now || {};
  const disk = now.status === "answered"
    ? { answer: now.answer, answered_by: now.answered_by, answered_on: now.answered_on } : null;
  return recordBody(entry.table, entry.question, now.text, { disk, record: entry.record }, form);
}

function recordBody(table, question, asked, seen, form) {
  const kind = form.kind || "answer";
  // sent as typed (the server strips the ends and stores nothing else changed)
  const body = { table, question, kind, asked, seen, by: String(form.by || "").trim() };
  body[kind === "answer" ? "answer" : "reason"] = form.text;
  if (form.choice && CHOICE_KINDS.includes(kind)) body.choice = form.choice;
  if (kind === "redirect") body.to = form.to;
  return body;
}

// ------------------------------------------------------------- structured answers
// A structured answer gives the row's grain, a column's meaning or code values; the server
// generates the question's sentence from it (answers.py ``structured_sentence``) and judges
// the slot as it judges the question. These mirror the server's guards and shapes.

export const STRUCTURED_MODES = [["text", "一句话"], ["row", "行粒度"], ["meaning", "列含义"], ["code_values", "码值"]];
export const MAX_GRAIN_COLUMNS = 8;
export const MAX_CODES = 50;
export const MAX_CODE = 64;
const ROW_TARGET = "summary.row";

/** The target of a structured form: ``summary.row`` or ``column:<c>.<slot>``. */
export function targetOf(mode, column) {
  return mode === "row" ? ROW_TARGET : `column:${column}.${mode}`;
}

function columnTarget(target) {
  const match = /^column:([^.\s]+)\.(meaning|code_values)$/.exec(String(target));
  return match ? { column: match[1], slot: match[2] } : null;
}

/** The sentence the server writes for a structured answer. */
export function structuredSentence(target, value) {
  if (target === ROW_TARGET) {
    const columns = (value.grain_columns || []).join(", ");
    return value.unique === "yes" ? `是：按 (${columns}) 每行唯一` : `否：按 (${columns}) 不唯一`;
  }
  const parts = columnTarget(target);
  if (!parts) return "";
  if (parts.slot === "meaning") return `列 ${parts.column} 的含义：${value}`;
  return `列 ${parts.column} 的码值：${(value || []).map((item) => `${item.value}=${item.meaning}`).join("；")}`;
}

/** The slot as ``doc`` (the overlaid document the page shows) holds it: what the page sends
 * back as ``seen.slot``, so the server refuses (409) an answer to a slot changed since. */
export function slotOf(doc, target, value) {
  if (target === ROW_TARGET) {
    const row = ((doc && doc.summary) || {}).row || {};
    const out = {};
    for (const key of ["unique", "grain_columns", "grain_source"]) out[key] = row[key] === undefined ? null : row[key];
    return out;
  }
  const parts = columnTarget(target);
  const column = parts && ((doc && doc.columns) || []).find((c) => c.column === parts.column);
  if (!column) return null;
  if (parts.slot === "meaning") return column.meaning === undefined ? null : column.meaning;
  const codes = new Map((column.code_values || []).map((code) => [code.value, code]));
  const out = {};
  for (const item of value || []) {
    const code = codes.get(item.value);
    out[item.value] = code && code.meaning !== undefined ? code.meaning : null;
  }
  return out;
}

/** Comma- or space-separated column names, stripped, empty ones left out. */
export function parseColumns(typed) {
  return String(typed || "").split(/[,，\s]+/).map((name) => name.trim()).filter(Boolean);
}

/** The columns a column form offers: the question's own (``about``), else every column. */
export function columnChoices(item, doc) {
  const own = (item.columns || []).map((c) => c.column);
  if (own.length) return own;
  return ((doc && doc.columns) || []).map((c) => c.column);
}

/** The structured value of a form: ``{mode, unique, columns, column, meaning, codes}``. */
export function structuredValue(form) {
  if (form.mode === "row") return { unique: form.unique, grain_columns: parseColumns(form.columns) };
  if (form.mode === "meaning") return normalised(form.meaning);
  return (form.codes || []).filter((row) => normalised(row.value) || normalised(row.meaning))
    .map((row) => ({ value: normalised(row.value), meaning: normalised(row.meaning) }));
}

const LINE_BREAK = /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/;

/** The sentence why a structured form cannot be sent yet, or null. Mirrors the server. */
export function structuredProblem(form) {
  const by = normalised(form.by);
  if (!by) return "先填回答人。";
  if ([...by].length > MAX_NAME) return `回答人最多 ${MAX_NAME} 个字。`;
  const note = normalised(form.text);
  if (LINE_BREAK.test(by + note)) return "写在一行里：不能有换行或控制字符。";
  const value = structuredValue(form);
  if (form.mode === "row") {
    if (!["yes", "no"].includes(form.unique)) return "选是否唯一。";
    const columns = value.grain_columns;
    if (!columns.length || columns.length > MAX_GRAIN_COLUMNS) return `粒度列写 1 到 ${MAX_GRAIN_COLUMNS} 列。`;
    if (new Set(columns).size !== columns.length) return "粒度列有重复。";
  } else {
    if (!normalised(form.column)) return "先选列。";
    if (form.mode === "meaning") {
      if (!value) return "含义不能是空的。";
      if (LINE_BREAK.test(value)) return "写在一行里：不能有换行或控制字符。";
    } else {
      if (!value.length || value.length > MAX_CODES) return `码值写 1 到 ${MAX_CODES} 个。`;
      const seen = new Set();
      for (const item of value) {
        if (!item.value) return "码值不能是空的。";
        if ([...item.value].length > MAX_CODE) return `码值最多 ${MAX_CODE} 个字。`;
        if (!item.meaning) return `码值 ${item.value} 的含义不能是空的。`;
        if (LINE_BREAK.test(item.value + item.meaning)) return "写在一行里：不能有换行或控制字符。";
        if (seen.has(item.value)) return `码值 ${item.value} 写了两次。`;
        seen.add(item.value);
      }
    }
  }
  const sentence = structuredSentence(targetOf(form.mode, normalised(form.column)), value);
  if ([...(note ? `${sentence}；${note}` : sentence)].length > MAX_TEXT) return `连同生成的句子最多 ${MAX_TEXT} 个字。`;
  return null;
}

/** ``POST /api/answers``'s body for a structured answer: ``slot`` is the slot as the page
 * showed it (``slotOf`` on the overlaid document). The optional note goes in ``answer``. */
export function structuredBody(item, form, slot) {
  const target = targetOf(form.mode, normalised(form.column));
  const body = { table: item.table, question: item.id, kind: "answer", asked: item.text,
    seen: { ...seenOf(item), slot }, by: normalised(form.by), target, value: structuredValue(form) };
  if (normalised(form.text)) body.answer = form.text;
  return body;
}

// ------------------------------------------------------------- platform results
// With ``--probes`` each semantics card lists its question's platform queries. A result
// pasted for a query that lands becomes a draft the server never stores; 「确认」 stores it
// as an observation (answers file, ``observations``). A result of a query that lands
// nothing can only back a sentence answer, by reference. The tool runs no query.

/** Where a query's result may land, in words. */
export function landsText(lands) {
  if (!lands) return "不落槽位，只作回答依据";
  if (lands === "summary.row.observed") return "可落：行粒度观测";
  if (lands.startsWith("input:")) return `可落：输入表 ${lands.slice("input:".length)} 的唯一性观测`;
  const match = /^column:(.+)\.observed_values$/.exec(lands);
  return match ? `可落：列 ${match[1]} 的取值观测` : lands;
}

/** A drafted (or confirmed) observation in words: every number, the partition, the query. */
export function draftText(draft) {
  const target = draft.target;
  const value = draft.value;
  if (target === "summary.row.observed") return `行粒度：${observedRowText(value)}`;
  if (target.startsWith("input:")) return `输入表 ${target.slice("input:".length)}：${observedInputText(value)}`;
  const match = /^column:(.+)\.observed_values$/.exec(target);
  return `列 ${match ? match[1] : target}：${observedValuesText({ observed_values: value })}`;
}

/** The evidence reference of a draft or an answer in words. */
export function evidenceText(evidence) {
  return `依据：查询 ${evidence.probe}，${partitionWords(evidence.partition)}，${evidence.on} 执行` +
    `（查询文件 sha256 ${String(evidence.sha256).slice(0, 12)}…）`;
}

/** ``POST /api/observations``'s body: the pasted text again and the draft as shown. */
export function observationBody(probe, pasted, by, drafted) {
  return { probe, pasted, by: normalised(by),
    seen: { ...drafted.draft, pasted_sha256: drafted.pasted_sha256 } };
}

/** ``POST /api/answers``'s body for a sentence answer backed by a query's pasted result. */
export function evidenceAnswerBody(item, probe, pasted, form) {
  return { ...recordBody(item.table, item.id, item.text, seenOf(item), { ...form, kind: "answer" }),
    probe_result: { probe, pasted } };
}

/** The queries of a card: the SQL to copy, how to read it, and a paste box. */
function probesPart(card, item, context) {
  const box = h("div", { class: "probe-box" });
  box.append(h("h3", {}, `平台查询（${item.probes.length}）`),
    h("p", { class: "muted" }, "复制 SQL 到平台执行（占位符由执行人替换），把结果 JSON 原样贴回；工具不执行任何查询。"));
  for (const probe of item.probes) box.append(probeBlock(card, item, probe, context));
  return box;
}

function probeBlock(card, item, probe, context) {
  const block = h("div", { class: "probe" });
  const sql = h("pre", {}, probe.sql || "");
  const copy = h("button", { type: "button", onclick: async () => {
    try {
      await navigator.clipboard.writeText(probe.sql || "");
      copy.textContent = "已复制";
    } catch (error) {
      copy.textContent = "复制不了，请手动选中";
    }
  } }, "复制 SQL");
  append(block, [
    h("div", {}, code(probe.id), " ", badge(landsText(probe.lands), probe.lands ? null : "warn"),
      probe.stale ? badge("问题已改写，查询可能过时", "warn") : null),
    h("p", {}, text(probe.ask)),
    probe.sql ? [sql, h("div", { class: "answer-actions" }, copy)] : null,
    probe.how_to_read ? h("p", { class: "muted" }, `读法：${probe.how_to_read}`) : null,
    probe.note ? h("p", { class: "muted" }, probe.note) : null,
  ]);
  if (context.writable && probe.sql) block.append(pasteForm(card, item, probe, context));
  return block;
}

function pasteForm(card, item, probe, context) {
  const area = h("textarea", { rows: "4", placeholder: "把这条查询的结果 JSON 原样贴在这里", "aria-label": "查询结果" });
  const preview = h("button", { type: "button" }, "预览");
  const out = h("div", { role: "status" });
  const form = h("div", { class: "answer-form" }, area, h("div", { class: "answer-actions" }, preview), out);
  preview.addEventListener("click", async () => {
    const pasted = area.value;
    preview.disabled = true;
    out.replaceChildren(h("span", { class: "muted" }, "正在读……"));
    const { status, body } = await postJson("/api/probe-results/draft", { probe: probe.id, pasted });
    preview.disabled = false;
    if (status !== 200) {
      out.replaceChildren(h("p", { class: "error" }, errorText(status, body)));
      return;
    }
    if (body.refused) {
      out.replaceChildren(h("p", { class: "error" }, `出不了${probe.lands ? "草稿" : "依据"}：${body.refused}`));
      return;
    }
    out.replaceChildren(...(body.draft ? draftConfirm(card, item, probe, pasted, body, context)
      : evidenceForm(card, item, probe, pasted, body, context)));
  });
  return form;
}

function draftConfirm(card, item, probe, pasted, drafted, context) {
  const message = h("span", { class: "muted", role: "status" });
  const confirm = h("button", { type: "button" }, "确认");
  confirm.addEventListener("click", async () => {
    if (!normalised(context.name.value)) {
      message.textContent = "先填回答人。";
      context.name.focus();
      return;
    }
    rememberName(normalised(context.name.value));
    confirm.disabled = true;
    const { status, body } = await postJson("/api/observations",
      observationBody(probe.id, pasted, context.name.value, drafted));
    if (status === 201) {
      reloadCard(card, item, context, null);
    } else if (status === 409) {
      reloadCard(card, item, context, "贴的结果或查询文件在预览之后变了，已重新载入，请再预览一遍。");
    } else {
      confirm.disabled = false;
      message.textContent = errorText(status, body);
    }
  });
  return [h("p", {}, h("strong", {}, "草稿（未保存）"), " ", draftText(drafted.draft)),
    h("p", { class: "muted" }, evidenceText(drafted.draft.evidence)),
    h("div", { class: "answer-actions" }, confirm, message)];
}

function evidenceForm(card, item, probe, pasted, drafted, context) {
  const textBox = h("textarea", { rows: "2", maxlength: String(MAX_TEXT), placeholder: "凭这条结果写一句回答，写在一行里" });
  const message = h("span", { class: "muted", role: "status" });
  const send = h("button", { type: "button" }, "以此为依据回答");
  send.addEventListener("click", async () => {
    const typed = { kind: "answer", text: textBox.value, by: context.name.value };
    const problem = formProblem(typed);
    if (problem) {
      message.textContent = problem;
      return;
    }
    rememberName(normalised(context.name.value));
    send.disabled = true;
    const { status, body } = await postJson("/api/answers", evidenceAnswerBody(item, probe.id, pasted, typed));
    if (status === 201 || status === 409) reloadCard(card, item, context, status === 409 ? errorText(status, body) : null);
    else {
      send.disabled = false;
      message.textContent = errorText(status, body);
    }
  });
  return [h("p", { class: "muted" }, evidenceText(drafted.evidence), "；结果的行不保存，只记引用。"),
    textBox, h("div", { class: "answer-actions" }, send, message)];
}

function observationCard(record, context) {
  const card = h("div", { class: "card" });
  const draw = (notice) => {
    const parts = [
      kv([
        ["表", tableLink(record.table)],
        ["问题", `${record.question} ${record.asked}`],
        ["观测", draftText(record)],
        ["确认", `${record.by}，${record.date}`],
        ["", evidenceText(record.evidence)],
      ]),
    ];
    if (context.writable) {
      parts.push(h("div", { class: "answer-actions" }, h("button", { type: "button", onclick: async (event) => {
        event.target.disabled = true;
        const { status, body } = await postJson("/api/observations/withdraw", { seen: record });
        if (status === 200) await refreshPage(context);
        else draw(errorText(status, body));
      } }, "撤回")));
    }
    if (notice) parts.push(h("p", { class: "error", role: "status" }, notice));
    card.replaceChildren(...parts);
  };
  draw(null);
  return card;
}

/** ``POST /api/answers/withdraw``'s body: the record as the page showed it. */
export function withdrawBody(table, question, record) {
  return { table, question, seen: record };
}

/** The sentence under the export button: how the file is written back. */
export function writeBackCommand() {
  return "scope-lineage semantic confirm <文档目录> --confirmations <下载的 " + EXPORT_FILE +
    "> --reviews <reviews 目录>";
}

/** The muted sentence a board shows when the page cannot answer, or null when it can. */
export function readOnlyReason(answers) {
  if (!answers) return "页面上不能回答：服务启动时没有给回答文件（--answers FILE）；加上它即可在这里回答问题。";
  if (answers.refused) return "页面上不能回答：别的机器也能连上这个服务，它不收回答；要收，启动时加 --answers-allow-remote。";
  if (answers.status !== "ok") return `页面上暂时不能回答：回答文件读不了（${answers.reason || "原因不明"}），修好或移走它后刷新。`;
  return null;
}

function rememberedName() {
  try {
    return window.localStorage.getItem(NAME_KEY) || "";
  } catch (error) {
    return "";
  }
}

function rememberName(name) {
  try {
    window.localStorage.setItem(NAME_KEY, name);
  } catch (error) {
    // private window or blocked storage: the name is asked for again next time
  }
}

async function postJson(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(payload),
    credentials: "same-origin",
  });
  let body = null;
  try {
    body = await response.json();
  } catch (error) {
    body = null;
  }
  return { status: response.status, body };
}

function errorText(status, body) {
  if (status === 409) return "这条问题在你看到之后变了（问题被改写，或别人刚回答过），已重新载入，请再看一遍。";
  if (status === 403) return "这个服务不收页面上的回答（别的机器也能连上它）。";
  return body && body.error ? body.error.message : `请求失败（HTTP ${status}）`;
}

export async function questions(_, params) {
  const filters = {
    status: params.get("status") || "open", source: params.get("source"), table: params.get("table"),
    concept: params.get("concept"), text: params.get("text"), sort: params.get("sort"), about: params.get("about"),
  };
  const offset = offsetOf(params);
  const board = await answer("/api/questions", { ...filters, queue: "1", offset, limit: PAGE });
  const answers = board.answers || null;
  const select = (name, label, options, current) => h("label", {}, label,
    h("select", { name }, options.map(([valueOf, labelOf]) =>
      h("option", { value: valueOf, selected: valueOf === (current || "") || null }, labelOf))));
  const conceptOptions = [["", "全部"], ...board.concepts.map((c) => [c.id, `${c.name}（${c.count}）`])];
  if (filters.concept && !board.concepts.some((c) => c.id === filters.concept)) {
    conceptOptions.push([filters.concept, filters.concept]);
  }
  const notes = [];
  if (!board.checked.semantics) notes.push("服务启动时没有给表语义目录（--semantics），这里没有表语义里的问题。");
  if (!board.checked.pending) notes.push("服务启动时没有给待确认文件（--pending），这里只列表语义里的问题。");
  const counts = board.counts;
  const writable = Boolean(answers && answers.writable);
  const name = h("input", { type: "text", value: rememberedName(), maxlength: String(MAX_NAME),
    placeholder: "回答前先填名字", "aria-label": "回答人" });
  name.addEventListener("change", () => rememberName(normalised(name.value)));
  const context = {
    answers, writable, name, bottom: h("div", {}), cards: new Map(),
    filters: { ...filters, queue: "1", offset, limit: PAGE },
  };
  const readOnly = board.checked.semantics ? readOnlyReason(answers) : null;
  const out = [
    crumbs("待确认问题"),
    h("h1", {}, "待确认问题"),
    h("p", { class: "muted" }, "三个入口：待确认问题 = 目录自己提出的；回答与写回 = 负责人答的；问数里的疑问 = 读答案的人对目录提出的（在本页最下面）。"),
    notes.map((note) => h("p", { class: "muted" }, note)),
    filterForm([
      select("status", "状态", statusChoices(Boolean(answers)), filters.status),
      select("source", "来源", [["", "全部"], ["semantics", "表语义"], ["pending", "待确认的定义"]], filters.source),
      select("concept", "概念", conceptOptions, filters.concept),
      input("table", "表", filters.table, "db.table"),
      input("text", "包含", filters.text),
      select("sort", "排序", [["", "默认"], ["impact", "影响（指标·下游表·粒度/标识列）"]], filters.sort),
      select("about", "类型", aboutChoices(board.queue), filters.about),
    ], (values) => go("questions", null, values)),
    board.queue ? progressBar(board.queue.progress) : null,
    h("p", { class: "muted" },
      `表语义 ${counts.semantics} 条 · 待确认的定义 ${counts.pending} 项 · 目录里没有的 ${counts.not_in_catalog} 项`),
    readOnly ? h("p", { class: "muted" }, readOnly) : null,
    writable ? h("p", { class: "answer-who" }, h("label", {}, "回答人 ", name),
      h("span", { class: "muted" }, " 记在这个浏览器里；日期由服务器取当天。回答先存在服务的回答文件里，「导出确认文件」后才写回文档。")) : null,
    board.items.length ? h("div", {}, board.items.map((item) => questionCard(item, context)))
      : h("p", { class: "muted" }, "没有符合条件的问题。"),
    pager(board, (next) => go("questions", null, { ...filters, offset: next })),
    board.problems.length ? section("待确认文件里读不了的行",
      list(board.problems, (p) => `第 ${p.line} 行：${p.message}`)) : null,
  ];
  if (answers) {
    drawAnswersBlock(context.bottom, answers, context);
    out.push(context.bottom);
  }
  const challenged = h("div", { class: "challenged" });
  out.push(challenged);
  fillChallenged(challenged);
  return out;
}

const VERDICT_TEXT = { doubt: "有疑问", unsure: "不清楚", answer: "回答了", change: "要改" };
const CATALOG_STATE = {
  same: null, changed: "目录已变", gone: "目录里已没有这一条",
  not_loaded: "规则未加载，无法比对", not_catalog: null,
};

/** The counts of one challenged item, in a fixed order: 「有疑问 2 · 不清楚 1」. */
export function challengeCounts(counts) {
  return Object.entries(VERDICT_TEXT).filter(([key]) => counts[key]).map(([key, label]) => `${label} ${counts[key]}`).join(" · ");
}

/** 问数里被质疑的目录内容: the checklist answers from the ask page, by catalog item (W3);
 * shown only when the server lists /api/ask/challenged and answers it. */
async function fillChallenged(box) {
  if (!(await listed("/api/ask/challenged"))) return;
  const { status, body } = await api("/api/ask/challenged").catch(() => ({ status: 0 }));
  if (status !== 200 || !body) return;
  box.replaceChildren(h("div", {}, section(`问数里被质疑的目录内容（${body.total}）`,
    h("p", { class: "muted" }, "读答案的人在问数页「请帮忙核对」里留下的。「不清楚」也记着；这里只汇总，不改目录，处理仍走上面的待确认与写回。"),
    body.items.length ? h("ul", { class: "challenged-list" }, body.items.map((item) => h("li", {},
      h("strong", {}, text(item.name || item.ref)), item.table ? h("span", { class: "muted" }, ` · ${item.table}${item.question ? ` · ${item.question}` : ""}`) : null,
      " ", badge(challengeCounts(item.counts) || "—"),
      h("ul", {}, item.entries.map((entry) => h("li", {},
        h("a", { href: `#/ask/${encodeURIComponent(entry.conversation)}` }, `「${text(entry.question_asked)}」第 ${entry.turn} 轮`),
        " ", VERDICT_TEXT[entry.verdict] || entry.verdict, entry.note ? `：${text(entry.note)}` : "",
        CATALOG_STATE[entry.catalog] ? [" ", badge(CATALOG_STATE[entry.catalog], "warn")] : null,
        entry.catalog === "changed" && entry.text_now ? h("div", { class: "muted" }, `原文：${text(entry.text)}；现在：${text(entry.text_now)}`) : null)))))) 
      : h("p", { class: "muted" }, "还没有。"))));
}

const ABOUT_TEXT = { column: "列", rule: "规则", summary: "摘要", other: "其他" };

export function aboutChoices(queue) {
  const counts = (queue && queue.about) || {};
  return [["", "全部类型"], ...Object.entries(ABOUT_TEXT).map(([key, label]) =>
    [key, counts[key] !== undefined ? `${label}（${counts[key]}）` : label])];
}

/** The three numbers of the 影响 order, each said, never one score. */
export function impactText(impact) {
  return `指标 ${impact.metrics} · 下游表 ${impact.downstream} · 粒度/标识列 ${impact.key ? "是" : "否"}`;
}

const PROGRESS = [["open", "未答"], ["unwritten", "已答未写回"], ["written", "已写回"], ["set_aside", "搁置"]];

/** The progress bar's parts: [{key, label, count, percent}] in a fixed order. */
export function progressParts(progress) {
  const total = PROGRESS.reduce((sum, [key]) => sum + (progress[key] || 0), 0);
  return PROGRESS.map(([key, label]) => ({ key, label, count: progress[key] || 0,
    percent: total ? Math.round(((progress[key] || 0) * 1000) / total) / 10 : 0 }));
}

function progressBar(progress) {
  const parts = progressParts(progress);
  return h("div", { class: "progress-box" },
    h("div", { class: "progress-bar", role: "img", "aria-label": parts.map((p) => `${p.label} ${p.count}`).join("，") },
      parts.filter((p) => p.count).map((p) => {
        const seg = h("span", { class: `seg ${p.key}` });
        seg.style.width = `${p.percent}%`; // CSSOM, not a style attribute: the CSP allows it
        return seg;
      })),
    h("div", { class: "progress-legend" }, parts.map((p) => h("span", { class: `key ${p.key}` }, `${p.label} ${p.count}`))));
}

/** 对照: the question | how its column is written now | what hangs on it, side by side. The
 * middle column is read from the table's semantics document when opened. */
function sideBySide(item) {
  const box = h("details", { class: "side-by-side" }, h("summary", {}, "对照（现在怎么写的 · 相关的）"));
  let loaded = false;
  box.addEventListener("toggle", async () => {
    if (!box.open || loaded) return;
    loaded = true;
    const semantics = await answer("/api/semantics", { table: item.table }, { notFoundOk: true }).catch(() => null);
    const doc = semantics && semantics.document;
    const names = new Set((item.columns || []).map((c) => String(c.column).toLowerCase()));
    const written = doc && doc.columns ? doc.columns.filter((c) => names.has(String(c.name || c.column || "").toLowerCase())) : [];
    const others = doc && doc.columns ? doc.columns.filter((c) => !names.has(String(c.name || c.column || "").toLowerCase())) : [];
    const sameTable = relatedColumns(written, others);
    const related = item.related || { metrics: [], downstream: [], key_columns: [] };
    box.append(h("div", { class: "three-col" },
      h("div", {}, h("h4", {}, "问题"), h("p", {}, text(item.text)),
        item.about.length ? h("p", { class: "muted" }, `涉及 ${item.about.join("、")}`) : null),
      h("div", {}, h("h4", {}, "现在怎么写的"), written.length ? written.map((c) => h("div", { class: "col-now" },
        code(c.name || c.column), kv([["含义（含列注释）", c.meaning], ["取值方式", c.derivation], ["空值", c.null_meaning],
          ["注意", c.watch], ["单位", c.unit]].map(([k, v]) => [k, v ? value(v) : null])))) : h("p", { class: "muted" }, "表语义里没有这一列的写法。"),
        sameTable.length ? h("p", { class: "muted" }, "同表相关列：", joined(sameTable.map((c) => code(c)))) : null),
      h("div", {}, h("h4", {}, "相关的"), kv([
        ["引用它的指标", related.metrics.length ? joined(related.metrics.map((m) => link("metric", m.id, m.name))) : "（无）"],
        ["下游表", related.downstream.length ? joined(related.downstream.map(tableLink)) : "（无）"],
        ["粒度/标识列", related.key_columns.length ? joined(related.key_columns.map((c) => code(c))) : "（否）"],
        ["平台查询", item.probes && item.probes.length ? `${item.probes.length} 条（见下）` : "（无）"],
      ]))));
  });
  return box;
}

/** Columns of the same table whose name shares a word (split on _) with a question's column. */
export function relatedColumns(written, others, most = 6) {
  const words = new Set(written.flatMap((c) => String(c.name || c.column || "").toLowerCase().split("_").filter((w) => w.length > 2)));
  return others.map((c) => String(c.name || c.column || ""))
    .filter((name) => name.toLowerCase().split("_").some((w) => words.has(w))).slice(0, most);
}

function questionCard(item, context) {
  const card = h("div", { class: "card" });
  if (item.source === "semantics") context.cards.set(cardKey(item.table, item.id), card);
  drawCard(card, item, context, null);
  return card;
}

function cardMarks(item) {
  const marks = [badge(SOURCE_TEXT[item.source] || item.source)];
  if (!item.in_catalog) marks.push(badge("目录里没有", "warn"));
  return marks;
}

function drawCard(card, item, context, notice) {
  const concepts = item.concepts.length ? joined(item.concepts.map(conceptLink)) : null;
  if (item.source !== "semantics") {
    card.replaceChildren(...pendingCard(item, concepts));
    return;
  }
  const status = item.status === "set_aside" ? "已搁置" : word(QUESTION_STATUS_TEXT, item.status);
  const parts = [
    h("div", {}, cardMarks(item), " ", badge(status, item.status === "open" ? "warn" : null),
      item.written === false ? badge("未写回", "warn") : null),
    h("p", {}, text(item.text)),
    kv([
      ["表", tableLink(item.table)],
      ["概念", concepts],
      ["编号", item.id],
      ["影响", item.impact ? impactText(item.impact) : null],
      ["涉及", item.about.length ? item.about.join("、") : null],
      ["列", item.columns.length ? joined(item.columns.map((c) =>
        [code(c.column), c.bound ? "" : "（目录未绑定）"])) : null],
      ["回答", item.answer ? [item.answer, h("span", { class: "muted" },
        `（${[item.answered_by, item.answered_on].filter(Boolean).join("，") || "未署名"}）`)] : null],
      ["页面备注", item.page ? [recordText(item.page), h("span", { class: "muted" },
        `（${[item.page.by, item.page.date].filter(Boolean).join("，")}）`)] : null],
    ]),
  ];
  parts.push(sideBySide(item));
  if (context.answers) parts.push(answerPart(card, item, context));
  if (item.probes && item.probes.length) parts.push(probesPart(card, item, context));
  if (notice) parts.push(h("p", { class: "error", role: "status" }, notice));
  card.replaceChildren(...parts);
}

function pendingCard(item, concepts) {
  const dates = item.dates.first === item.dates.last ? item.dates.first : `${item.dates.first} 至 ${item.dates.last}`;
  return [
    h("div", {}, cardMarks(item), " ", badge(`${item.hits} 次`)),
    h("p", {}, h("strong", {}, item.missing)),
    kv([
      ["问到它的问题", list(item.questions, (q) => q)],
      ["业务词", item.terms.join("、")],
      ["涉及", item.columns.length || item.tables.length
        ? joined([...item.columns.map((c) => code(c)), ...item.tables.filter((t) =>
          !item.columns.some((c) => c.startsWith(t + "."))).map(tableLink)]) : null],
      ["概念", concepts],
      ["提议的定义", item.proposed.length ? list(item.proposed, (p) => p) : null],
      ["记录日期", `${dates}（第 ${item.lines.join("、")} 行）`],
      ["表语义已记录的问题", item.recorded_questions && item.recorded_questions.length
        ? list(item.recorded_questions, (q) => [tableLink(q.table), ` ${q.id}（${word(QUESTION_STATUS_TEXT, q.status)}）`, text(q.text)])
        : null],
      ["目录现在有同名对象", item.catalog_objects.length
        ? list(item.catalog_objects, (o) => objectLink(o)) : null],
      ["负责人的回复", item.reply ? [`${word(PENDING_REPLY_TEXT, item.reply.status)}：${item.reply.reply}`,
        h("span", { class: "muted" }, `（${[item.reply.by, item.reply.date].filter(Boolean).join("，")}）`)] : null],
    ]),
  ];
}

/** ``catalog pending reply`` statuses (``render.catalog_pending.REPLY_STATUSES``). */
const PENDING_REPLY_TEXT = { answered: "已答复", resolved: "已解决", rejected: "不予定义" };

/** The answer box of a semantics card, or its actions (修改 / 撤回), by its state. */
function answerPart(card, item, context) {
  const state = cardState(item);
  const box = h("div", { class: "answer-box" });
  if (state.unmatched) {
    box.append(h("p", { class: "muted" }, "页面上留的「", recordText(state.record),
      "」没对上现在的文档，没有生效；见页面底部「没对上的回答」。"));
  }
  if (!context.writable) return box;
  const reload = (notice) => reloadCard(card, item, context, notice);
  const open = (preset) => {
    box.replaceChildren(answerForm({
      kinds: state.canNote ? RECORD_KINDS : RECORD_KINDS.slice(0, 1),
      preset,
      context,
      submit: (form) => answerBody(item, form),
      done: reload,
      cancel: () => reload(null),
      structured: item,
    }));
  };
  const buttons = h("div", { class: "answer-actions" });
  const live = state.record && !state.unmatched;
  if (state.mode === "open" && !live) {
    box.append(answerForm({ kinds: RECORD_KINDS, preset: null, context,
      submit: (form) => answerBody(item, form), done: reload, cancel: null, structured: item }));
    return box;
  }
  if (live) {
    buttons.append(h("button", { type: "button", onclick: () => open(state.record) }, "修改"),
      h("button", { type: "button", onclick: async (event) => {
        event.target.disabled = true;
        const { status, body } = await postJson("/api/answers/withdraw",
          withdrawBody(item.table, item.id, state.record));
        reload(status === 200 ? null : errorText(status, body));
      } }, "撤回"));
  } else {
    buttons.append(h("button", { type: "button", onclick: () => open(null) },
      state.mode === "answered" ? "修改回答" : "回答"));
  }
  box.append(buttons);
  return box;
}

/** The form: the text, an optional 是/否, the kind menu and (for 该问某某) who to ask. With
 * ``structured`` (the card's item) it also offers 行粒度 / 列含义 / 码值 beside 一句话. */
function answerForm({ kinds, preset, context, submit, done, cancel, structured }) {
  const kind = h("select", { "aria-label": "种类" }, kinds.map(([value, label]) =>
    h("option", { value, selected: preset && preset.kind === value ? "" : null }, label)));
  const textBox = h("textarea", { rows: "2", maxlength: String(MAX_TEXT), placeholder: "写在一行里" });
  textBox.value = preset ? (preset.kind === "answer" ? preset.answer : preset.reason) || "" : "";
  const choice = h("select", { "aria-label": "是或否" },
    h("option", { value: "" }, "不标是否"), h("option", { value: "yes" }, "是"), h("option", { value: "no" }, "否"));
  choice.value = preset && preset.choice ? preset.choice : "";
  const to = h("input", { type: "text", maxlength: String(MAX_NAME), placeholder: "该问谁（名字）",
    "aria-label": "该问谁" });
  to.value = preset && preset.to ? preset.to : "";
  const message = h("span", { class: "muted", role: "status" });
  const send = h("button", { type: "submit" }, "提交");
  const sync = () => {
    to.hidden = kind.value !== "redirect";
    choice.hidden = !CHOICE_KINDS.includes(kind.value);
    textBox.placeholder = kind.value === "answer" ? "回答，写在一行里" : kind.value === "partial"
      ? "已经答了的那部分" : "理由，写在一行里";
  };
  kind.addEventListener("change", sync);
  sync();
  const shape = structured ? structuredFields(structured, preset, message) : null;
  if (shape) {
    shape.onChange = () => {
      const plain = shape.mode() === "text";
      kind.hidden = !plain;
      if (!plain) kind.value = "answer";
      choice.hidden = !plain || !CHOICE_KINDS.includes(kind.value);
      to.hidden = !plain || kind.value !== "redirect";
      textBox.placeholder = plain ? "回答，写在一行里" : "补充说明（可选），写在一行里";
    };
    shape.onChange();
  }
  const form = h("form", { class: "answer-form" }, shape ? shape.node : null, textBox,
    h("div", { class: "answer-actions" }, kind, choice, to, send,
      cancel ? h("button", { type: "button", onclick: cancel }, "取消") : null, message));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (shape && shape.mode() !== "text") {
      await sendStructured(structured, shape, { text: textBox.value, by: context.name.value },
        { send, message, context, done });
      return;
    }
    const typed = { kind: kind.value, text: textBox.value, choice: choice.value || null,
      to: to.value, by: context.name.value };
    const problem = formProblem(typed);
    if (problem) {
      message.textContent = problem;
      if (problem.startsWith("先填回答人")) context.name.focus();
      return;
    }
    rememberName(normalised(context.name.value));
    send.disabled = true;
    message.textContent = "正在提交……";
    const { status, body } = await postJson("/api/answers", submit(typed));
    if (status === 201) {
      done(null);
    } else if (status === 409) {
      done(errorText(status, body));
    } else {
      send.disabled = false;
      message.textContent = errorText(status, body);
    }
  });
  return form;
}

/** 行粒度 / 列含义 / 码值 fields of a structured answer, filled from a structured preset. */
function structuredFields(item, preset, message) {
  const shape = { onChange: () => {} };
  const columnsPreset = preset && preset.target ? columnTarget(preset.target) : null;
  const presetMode = !preset || !preset.target ? "text"
    : preset.target === ROW_TARGET ? "row" : columnsPreset.slot;
  const modeSelect = h("select", { "aria-label": "回答形式" }, STRUCTURED_MODES.map(([value, label]) =>
    h("option", { value, selected: value === presetMode ? "" : null }, label)));
  const unique = h("select", { "aria-label": "是否唯一" },
    h("option", { value: "" }, "是否唯一"), h("option", { value: "yes" }, "是：每行唯一"), h("option", { value: "no" }, "否：不唯一"));
  const columns = h("input", { type: "text", placeholder: "粒度列，用逗号分开", "aria-label": "粒度列" });
  const column = h("select", { "aria-label": "列" });
  const meaning = h("input", { type: "text", maxlength: String(MAX_TEXT), placeholder: "这一列的含义", "aria-label": "列含义" });
  const codes = h("div", { class: "answer-codes" });
  const addCode = (row) => {
    const value = h("input", { type: "text", maxlength: String(MAX_CODE), placeholder: "码值", "aria-label": "码值" });
    const means = h("input", { type: "text", maxlength: String(MAX_TEXT), placeholder: "含义", "aria-label": "码值含义" });
    value.value = row ? row.value : "";
    means.value = row ? row.meaning : "";
    codes.append(h("div", { class: "answer-actions" }, value, means));
  };
  if (presetMode === "row") {
    unique.value = preset.value.unique;
    columns.value = preset.value.grain_columns.join(", ");
  } else if (presetMode === "meaning") {
    meaning.value = preset.value;
  }
  for (const row of presetMode === "code_values" ? preset.value : [null]) addCode(row);
  const more = h("button", { type: "button", onclick: () => addCode(null) }, "加一行");
  const rowPart = h("div", { class: "answer-actions" }, unique, columns);
  const columnPart = h("div", { class: "answer-actions" }, column);
  const codesPart = h("div", {}, codes, more);
  const fillColumns = (doc) => {
    const names = columnChoices(item, doc);
    column.replaceChildren(...names.map((name) => h("option", { value: name }, name)));
    if (columnsPreset) column.value = columnsPreset.column;
  };
  let loaded = false;
  const sync = async () => {
    const mode = modeSelect.value;
    rowPart.hidden = mode !== "row";
    columnPart.hidden = mode !== "meaning" && mode !== "code_values";
    meaning.hidden = mode !== "meaning";
    codesPart.hidden = mode !== "code_values";
    shape.onChange();
    if (!columnPart.hidden && !loaded) {
      loaded = true;
      fillColumns(null);
      if (!column.options.length) {
        try {
          fillColumns(await shownDocument(item.table));
        } catch (error) {
          message.textContent = error.message;
        }
      }
    }
  };
  modeSelect.addEventListener("change", sync);
  shape.node = h("div", {}, h("div", { class: "answer-actions" }, modeSelect), rowPart, columnPart, meaning, codesPart);
  shape.mode = () => modeSelect.value;
  shape.form = () => ({
    mode: modeSelect.value, unique: unique.value, columns: columns.value, column: column.value,
    meaning: meaning.value,
    codes: [...codes.children].map((row) => ({ value: row.children[0].value, meaning: row.children[1].value })),
  });
  sync();
  return shape;
}

/** The table's document as the page shows it (answers overlaid). */
async function shownDocument(table) {
  const found = await answer("/api/semantics", { table }, { notFoundOk: true });
  return found && found.document ? found.document : null;
}

async function sendStructured(item, shape, typed, { send, message, context, done }) {
  const form = { ...shape.form(), ...typed };
  const problem = structuredProblem(form);
  if (problem) {
    message.textContent = problem;
    if (problem.startsWith("先填回答人")) context.name.focus();
    return;
  }
  rememberName(normalised(context.name.value));
  send.disabled = true;
  message.textContent = "正在提交……";
  let slot;
  try {
    const target = targetOf(form.mode, normalised(form.column));
    slot = slotOf(await shownDocument(item.table), target, structuredValue(form));
  } catch (error) {
    send.disabled = false;
    message.textContent = error.message;
    return;
  }
  const { status, body } = await postJson("/api/answers", structuredBody(item, form, slot));
  if (status === 201) {
    done(null);
  } else if (status === 409) {
    done(errorText(status, body));
  } else {
    send.disabled = false;
    message.textContent = errorText(status, body);
  }
}

function cardKey(table, id) {
  return `${String(table).toLowerCase()}\n${id}`;
}

/** Load the card's item again (after an answer, or when the server says it changed): the
 * card itself, then every other card on the page and the board's bottom block, so the
 * page shows one state. A card keeps its place even when the filter would now leave it
 * out (an open question just answered stays where it was until the page is reloaded). */
async function reloadCard(card, item, context, notice) {
  try {
    const board = await answer("/api/questions", {
      table: item.table, status: "all", source: "semantics", limit: 200,
    });
    const fresh = board.items.find((found) => found.id === item.id);
    if (fresh) drawCard(card, fresh, context, notice);
    else card.replaceChildren(h("p", { class: "muted" }, "这条问题已经不在文档里了。"));
  } catch (error) {
    card.append(h("p", { class: "error" }, error.message));
  }
  await refreshPage(context, card);
}

/** Draw again every card of the page (but ``skip``) and the bottom block, from the
 * board as the page's own filter fetches it. */
async function refreshPage(context, skip) {
  let board;
  try {
    board = await answer("/api/questions", context.filters);
  } catch (error) {
    context.bottom.prepend(h("p", { class: "error" }, error.message));
    return;
  }
  for (const item of board.items) {
    const card = context.cards.get(cardKey(item.table, item.id));
    if (card && card !== skip && item.source === "semantics") drawCard(card, item, context, null);
  }
  if (board.answers) {
    context.answers = board.answers;
    context.writable = Boolean(board.answers.writable);
    drawAnswersBlock(context.bottom, board.answers, context);
  }
}

/** The bottom of the board: the answers that did not match, and the export. */
function drawAnswersBlock(block, answers, context) {
  const parts = [];
  const unmatched = answers.unmatched || [];
  parts.push(...section(`没对上的回答（${unmatched.length}）`, unmatched.length
    ? h("div", {}, unmatched.map((entry) => unmatchedCard(entry, context)))
    : h("p", { class: "muted" }, "没有：页面上留的回答和备注都对得上现在的文档。")));
  const observed = answers.observations || null;
  if (observed) {
    const records = observed.records || [];
    const lost = observed.unmatched || [];
    parts.push(...section(`已确认、未写回的观测（${records.length}）`,
      records.length ? h("div", {}, records.map((record) => observationCard(record, context)))
        : h("p", { class: "muted" }, "没有。"),
      lost.length ? h("div", {}, h("p", { class: "error" }, `没对上的观测（${lost.length}）：`),
        list(lost, (entry) => [tableLink(entry.table), ` ${entry.question}：${entry.message}；`,
          draftText(entry.record)])) : null));
  }
  if (answers.problem) parts.push(h("p", { class: "error" }, answers.problem));
  const digests = Object.entries(answers.digests || {});
  const observedCount = observed ? observed.effective : 0;
  parts.push(...section("写回文档",
    h("p", {}, answers.exported || observedCount
      ? h("a", { class: "button", href: "/api/answers/export", download: EXPORT_FILE },
        `导出确认文件（${answers.exported} 条回答${observedCount ? `、${observedCount} 条观测` : ""}）`)
      : h("span", { class: "muted" }, "还没有可以导出的回答（备注不写回文档）。")),
    (answers.export_notes || []).length ? h("div", {}, h("p", { class: "error" }, "导出前请看："),
      list(answers.export_notes, (note) => note)) : null,
    digests.length ? h("div", {}, h("p", { class: "muted" }, "导出时这些文档的摘要（写回前可核对文档没被换过）："),
      list(digests, ([table, digest]) => [tableLink(table), " ", code(digest)])) : null,
    h("p", { class: "muted" }, "下载后照手册 S12 写回：", code(writeBackCommand(), true),
      "；写回之后，这些回答的记录在服务下一次读到文档时自动删去。")));
  block.replaceChildren();
  append(block, parts); // skips the parts a section leaves out (null)
}

function unmatchedCard(entry, context) {
  const card = h("div", { class: "card" });
  const now = entry.now;
  const held = now === null || now === undefined ? "（表或问题不存在）"
    : [`问题：${text(now.text)}`, now.status === "answered"
      ? `；回答：${text(now.answer)}（${[now.answered_by, now.answered_on].filter(Boolean).join("，") || "未署名"}）`
      : "；待确认"];
  const record = entry.record;
  const draw = (notice) => {
    const actions = h("div", { class: "answer-actions" });
    const parts = [
      h("div", {}, badge(entry.message || entry.reason, "warn")),
      kv([
        ["表", tableLink(entry.table)],
        ["编号", entry.question],
        ["当时的问题", record.asked],
        ["页面上留的", [recordText(record), h("span", { class: "muted" }, `（${record.by}，${record.date}）`)]],
        ["文档现在", held],
      ]),
    ];
    if (context.writable) {
      actions.append(h("button", { type: "button", onclick: async (event) => {
        event.target.disabled = true;
        const { status, body } = await postJson("/api/answers/withdraw",
          withdrawBody(entry.table, entry.question, record));
        if (status === 200) await refreshPage(context);
        else draw(errorText(status, body));
      } }, "删除"));
      if (now) {
        actions.append(h("button", { type: "button", onclick: () => {
          const canNote = now.status !== "answered";
          actions.replaceWith(answerForm({
            kinds: canNote ? RECORD_KINDS : RECORD_KINDS.slice(0, 1), preset: record, context,
            submit: (form) => againBody(entry, form),
            done: async (message) => {
              await refreshPage(context);
              if (message) context.bottom.prepend(h("p", { class: "error", role: "status" }, message));
            },
            cancel: () => draw(null),
          }));
        } }, "按现在的问题重新回答"));
      }
      parts.push(actions);
    }
    if (notice) parts.push(h("p", { class: "error", role: "status" }, notice));
    card.replaceChildren(...parts);
  };
  draw(null);
  return card;
}

function objectLink(found) {
  if (found.kind === "concept") return link("concept", found.id, found.name);
  if (found.kind === "metric") return link("metric", found.id, found.name);
  if (found.kind === "table") return tableLink(found.id);
  return [found.name, " ", code(found.id)];
}

// ------------------------------------------------------------------ search

const HIT_TEXT = {
  concept: "概念", metric: "指标", attribute: "属性", identifier: "标识", code_set: "码值集", table: "表",
};

export async function search(_, params) {
  const words = (params.get("text") || "").trim();
  if (!words) return [crumbs("搜索"), h("p", { class: "muted" }, "在上方输入一个词、一个列名或一句问题。")];
  const { status, body } = await api("/api/search", { text: words, limit: 30 });
  if (status !== 200 && status !== 404) throw new Error(body && body.error ? body.error.message : `HTTP ${status}`);
  const hits = body.hits || [];
  return [
    crumbs("搜索"),
    h("h1", {}, `搜索：${words}`),
    hits.length ? grid(["类别", "名称", "说明", "所在"], hits.map((hit) => [
      HIT_TEXT[hit.kind] || hit.kind, hitLink(hit), text(hit.summary), text(hit.where),
    ])) : h("p", { class: "muted" }, "没有相近的目录对象。"),
  ];
}

function hitLink(hit) {
  if (hit.kind === "concept") return link("concept", hit.id, hit.name);
  if (hit.kind === "metric") return link("metric", hit.id, hit.name);
  if (hit.kind === "table") return tableLink(hit.id);
  if (hit.kind === "attribute" || hit.kind === "identifier") {
    const button = h("button", { type: "button" }, "所属概念");
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        const found = await answer("/api/query", { kind: hit.kind, term: hit.id }, { notFoundOk: true });
        const match = found.matches[0];
        const owner = match && (match.concept || match.identifies);
        if (owner) go("concept", owner.id);
        else button.textContent = "没有所属概念";
      } catch (error) {
        button.textContent = error.message;
      }
    });
    return [hit.name, " ", code(hit.id), " ", button];
  }
  return [hit.name, " ", code(hit.id)];
}

// ------------------------------------------------------------------ the whole-catalog map

/** The list view's rows: one per concept with its relation, table, metric and open-question
 * counts, filtered by kind and domain (empty: all). */
export function mapRows(graph, { kind = "", domain = "" } = {}) {
  const degree = new Map();
  for (const edge of graph.edges) {
    for (const id of new Set([edge.from, edge.to])) degree.set(id, (degree.get(id) || 0) + 1);
  }
  return graph.nodes
    .filter((node) => (!kind || node.kind === kind) && (!domain || (node.domain && node.domain.id) === domain))
    .map((node) => ({ id: node.id, name: node.name, kind: node.kind, domain: node.domain,
      relations: degree.get(node.id) || 0, tables: node.tables, metrics: node.metrics || 0, open: node.open || 0 }));
}

export async function map(_, params) {
  const graph = await answer("/api/graph");
  const asList = params.get("view") === "list";
  const switcher = h("p", { class: "tabs" },
    asList ? link("map", null, "图") : h("strong", {}, "图"), " · ",
    asList ? h("strong", {}, "清单") : link("map", null, "清单", { view: "list" }));
  const head = [h("h1", {}, "全局图"),
    h("p", { class: "muted" }, `${graph.nodes.length} 个概念，${graph.edges.length} 条关系`), switcher];
  if (!graph.nodes.length) return [...head, h("p", { class: "muted" }, "目录里没有概念。")];
  if (asList) {
    const kind = params.get("kind") || "";
    const domainId = params.get("domain") || "";
    const kinds = [...new Set(graph.nodes.map((node) => node.kind))];
    const select = (name, value, choices) => h("select", {
      "aria-label": name === "kind" ? "按种类筛选" : "按业务域筛选",
      onchange: (event) => {
        const next = new URLSearchParams(params);
        next.set("view", "list");
        if (event.target.value) next.set(name, event.target.value); else next.delete(name);
        window.location.hash = `#/map?${next}`;
      },
    }, h("option", { value: "" }, name === "kind" ? "全部种类" : "全部业务域"),
    choices.map(([v, label]) => h("option", { value: v, selected: v === value }, label)));
    const rows = mapRows(graph, { kind, domain: domainId }).map((row) => [
      link("concept", row.id, row.name), word(KIND_TEXT, row.kind),
      row.domain ? link("domain", row.domain.id, row.domain.name) : "—",
      String(row.relations), String(row.tables), String(row.metrics), String(row.open)]);
    return [...head,
      h("p", {}, select("kind", kind, kinds.map((k) => [k, word(KIND_TEXT, k)])), " ",
        select("domain", domainId, (graph.domains || []).map((d) => [d.id, d.name]))),
      rows.length ? grid(["概念", "种类", "业务域", "关系数", "表数", "指标数", "待确认数"], rows)
        : h("p", { class: "muted" }, "没有符合条件的概念。")];
  }
  const side = h("aside", { class: "map-side", "aria-live": "polite" },
    h("p", { class: "muted" }, "点一个概念，在这里看它的摘要。"));
  const rowsById = new Map(mapRows(graph).map((row) => [row.id, row]));
  const names = new Map(graph.nodes.map((node) => [node.id, node.name]));
  const select = (id) => {
    const row = rowsById.get(id);
    const related = graph.edges.filter((edge) => edge.from === id || edge.to === id);
    side.replaceChildren(
      h("h2", {}, link("concept", id, row.name)),
      kv([["种类", word(KIND_TEXT, row.kind)], ["业务域", row.domain ? link("domain", row.domain.id, row.domain.name) : "—"],
        ["表", `${row.tables} 张`], ["指标", `${row.metrics} 个`], ["待确认", `${row.open} 条`]]),
      related.length ? h("ul", {}, related.map((edge) => {
        const other = edge.from === id ? edge.to : edge.from;
        return h("li", {}, relationTitle(edge, names), " ", other !== id ? link("concept", other, "→") : null);
      })) : h("p", { class: "muted" }, "没有关系。"));
  };
  const svg = drawMap(graph, { onSelect: select });
  return [...head, h("p", { class: "muted" }, "跨业务域的线是淡色；指向概念看它的线与关系名，点它看摘要。"),
    h("div", { class: "map-wrap" }, h("div", {}, zoomable(svg), h("div", { class: "graph-box map-box" }, svg)), side)];
}
