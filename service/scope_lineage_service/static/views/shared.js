// What the redesigned pages share: the catalog's domains in their colours, the graph and
// the tables' readable names (fetched once a minute at most), chips, tabs, relation
// wording and the page scaffolding. Catalog text only ever becomes text nodes (dom.js).

import { joinCheckLines } from "../checks.js";
import { answer, domainClass, emptyState, h, href, icon, loadInto } from "../dom.js";

const FRESH_MS = 60_000;
const cache = new Map();

/** ``fetcher()``'s promise, reused for a minute; a failure is not kept. */
function cached(key, fetcher) {
  const now = Date.now();
  const hit = cache.get(key);
  if (hit && now - hit.at < FRESH_MS) return hit.promise;
  const promise = fetcher();
  cache.set(key, { at: now, promise });
  promise.catch(() => cache.delete(key));
  return promise;
}

export const catalogIndex = () => cached("browse", () => answer("/api/browse"));
export const catalogGraph = () => cached("graph", () => answer("/api/graph"));

/** ``{id: {name, cls, ...domain}}`` in the catalog's domain order (one colour each). */
export async function domainsById() {
  const index = await catalogIndex();
  return new Map((index.domains || []).map((d, i) => [d.id, { ...d, cls: domainClass(i) }]));
}

// ------------------------------------------------------------------ tables' names

/**
 * A readable name for each table: the catalog's one-line description (``about``), with
 * the physical name's last segment added where two tables share it, and the last segment
 * alone where a table has none. Physical names stay in 技术信息 and copyable text.
 */
export function tableNames(rows) {
  const counts = new Map();
  for (const row of rows) {
    const about = String(row.about || "").trim();
    if (about) counts.set(about, (counts.get(about) || 0) + 1);
  }
  const names = new Map();
  for (const row of rows) {
    const about = String(row.about || "").trim();
    const tail = lastSegment(row.table);
    names.set(row.table, !about ? tail : counts.get(about) > 1 ? `${about}（${tail}）` : about);
  }
  return names;
}

export function lastSegment(table) {
  const parts = String(table || "").split(".");
  return parts[parts.length - 1] || String(table || "");
}

/** The table names of up to 200 tables (``MAX_LIMIT``); a table beyond them falls back to
 * its last segment. */
export const tableNameMap = () => cached("table-names", async () => {
  const page = await answer("/api/list", { kind: "tables", limit: 200 });
  return tableNames(page.items || []);
});

export function tableName(names, table) {
  return (names && names.get(table)) || lastSegment(table);
}

// ------------------------------------------------------------------ chips and badges

export const KIND_WORDS = { entity: "实体", event: "事件", role: "角色" };
export const STATUS_WORDS = { confirmed: ["已确认", "ok"], drafted: ["草拟", ""], deprecated: ["已停用", "stop"] };

export function statusBadge(status) {
  const [label, tone] = STATUS_WORDS[status] || [status ? String(status) : "草拟", ""];
  return h("span", { class: tone ? `badge ${tone}` : "badge" }, label);
}

export function openBadge(count) {
  return count ? h("span", { class: "badge warn" }, `${count} 个待确认`) : null;
}

export function conceptChip(node, cls, extra) {
  if (!node) return null;
  return h("a", { class: `chip ${cls || "dx"}`, href: href("concept", node.id) },
    h("span", { class: "dot", "aria-hidden": "true" }), node.name || node.id,
    extra !== undefined && extra !== null ? h("span", { class: "n" }, String(extra)) : null);
}

export function domainChip(domain) {
  if (!domain) return h("span", { class: "domain-chip dx" }, "未归入业务域");
  return h("a", { class: `domain-chip ${domain.cls || "dx"}`, href: href("domain", domain.id) }, domain.name);
}

/** Text with a copy button (ids and physical names live here, out of the prose). */
export function copyable(value) {
  const label = h("span", { class: "mono" }, String(value));
  const button = h("button", { type: "button", "aria-label": `复制 ${value}` }, "复制");
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(String(value));
      button.textContent = "已复制";
    } catch (error) {
      button.textContent = "复制不了";
    }
    setTimeout(() => { button.textContent = "复制"; }, 1200);
  });
  return h("span", { class: "copy" }, label, button);
}

// ------------------------------------------------------------------ relations

const CARD_WORDS = { "0..1": "最多对应 1 个", "1": "对应恰好 1 个", "1..1": "对应恰好 1 个",
  "0..*": "可以对应多个", "1..*": "对应至少 1 个", "*": "可以对应多个" };

/** A cardinality as the words between two concepts (``0..*`` → 可以对应多个); an unknown
 * one as 对应 and itself. */
export function cardWords(value) {
  if (Object.prototype.hasOwnProperty.call(CARD_WORDS, value)) return CARD_WORDS[value];
  return value ? `对应 ${value} 个` : "";
}

/** Relations between the same two concepts (in either direction) as one group: one line
 * on a graph, one row in a list. */
export function groupRelations(edges) {
  const groups = new Map();
  for (const edge of edges) {
    const key = [edge.from, edge.to].sort().join("|");
    if (!groups.has(key)) groups.set(key, { from: edge.from, to: edge.to, rels: [] });
    groups.get(key).rels.push(edge);
  }
  return [...groups.values()];
}

/** A group's words: the relation names, and 参与 for participations (their roles have no
 * Chinese name in the catalog yet). */
export function groupVerb(group) {
  const part = group.rels.filter((e) => e.kind === "participation").length;
  const names = [...new Set(group.rels.filter((e) => e.kind !== "participation").map((e) => e.name || "关联"))];
  if (part > 1) names.push(`以 ${part} 种身份参与`);
  else if (part) names.push("参与");
  return names.join("、");
}

/** How many relations cross from each domain to each other: ``{"a|b": n}`` (a < b). */
export function domainPairs(graph) {
  const home = new Map((graph.nodes || []).map((n) => [n.id, n.domain && n.domain.id]));
  const pairs = new Map();
  for (const edge of graph.edges || []) {
    const a = home.get(edge.from);
    const b = home.get(edge.to);
    if (!a || !b || a === b) continue;
    const key = [a, b].sort().join("|");
    pairs.set(key, (pairs.get(key) || 0) + 1);
  }
  return pairs;
}

/** ``[[other domain id, relations]]`` of one domain, most first. */
export function domainLinks(pairs, id) {
  const out = [];
  for (const [key, count] of pairs) {
    const [a, b] = key.split("|");
    if (a === id) out.push([b, count]);
    else if (b === id) out.push([a, count]);
  }
  return out.sort((x, y) => y[1] - x[1] || String(x[0]).localeCompare(String(y[0])));
}

// ------------------------------------------------------------------ scaffolding

export function pageHead(title, sub, actions) {
  return h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, title), sub ? h("p", { class: "sub" }, sub) : null),
    actions && actions.length ? h("div", { class: "actions" }, actions) : null);
}

export function sectionHead(title, aside, more) {
  return h("div", { class: "section-head" }, h("h2", {}, title),
    aside ? h("span", { class: "aside" }, aside) : null, more || null);
}

export function crumbs(...parts) {
  const items = [h("a", { href: "#/" }, "业务全景")];
  for (const part of parts.filter(Boolean)) items.push(h("span", { "aria-hidden": "true" }, "/"), part);
  return h("nav", { class: "crumbs", "aria-label": "位置" }, items);
}

export function actionLink(label, target, glyph, primary) {
  return h("a", { class: primary ? "btn primary" : "btn", href: target }, glyph ? icon(glyph) : null, label);
}

/** Where 问数 opens with a question begun about ``name``. */
export function askAbout(name) {
  return href("ask", null, { q: `关于${name}，` });
}

/**
 * Tabs over ``defs`` ([{key, label, count, warn, render}]): a tab whose count is 0 is left
 * out; arrow keys move between tabs; the chosen tab goes into the address only when the
 * reader picks it. ``render`` runs once, when its tab is first shown.
 */
export function tabs(defs, initial) {
  const shown = defs.filter((def) => def.count === undefined || def.count === null || def.count > 0);
  const bar = h("div", { class: "tabs", role: "tablist" });
  const body = h("div", { class: "tab-body" });
  const panels = new Map();
  const buttons = shown.map((def) => h("button", {
    type: "button", role: "tab", id: `tab-${def.key}`, "aria-controls": `panel-${def.key}`,
  }, def.label, def.count ? h("span", { class: def.warn ? "n warn" : "n" }, String(def.count)) : null));
  const choose = (index, byReader) => {
    buttons.forEach((button, i) => {
      button.setAttribute("aria-selected", String(i === index));
      button.tabIndex = i === index ? 0 : -1;
    });
    const def = shown[index];
    if (!panels.has(def.key)) {
      panels.set(def.key, h("div", { role: "tabpanel", id: `panel-${def.key}`, "aria-labelledby": `tab-${def.key}` }, def.render()));
    }
    body.replaceChildren(panels.get(def.key));
    if (byReader) {
      const [path, query] = window.location.hash.split("?");
      const params = new URLSearchParams(query || "");
      params.set("tab", def.key);
      window.history.replaceState(null, "", `${path}?${params}`);
    }
  };
  buttons.forEach((button, i) => {
    button.addEventListener("click", () => choose(i, true));
    button.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const next = (i + step + buttons.length) % buttons.length;
      choose(next, true);
      buttons[next].focus();
    });
  });
  bar.append(...buttons);
  if (shown.length) {
    const start = Math.max(0, shown.findIndex((def) => def.key === initial));
    choose(start, false);
  }
  return [bar, body];
}

// ------------------------------------------------------------------ lists the pages share

export const AGGREGATION_WORDS = { sum: "求和", count: "计数", count_distinct: "去重计数", avg: "平均",
  min: "最小值", max: "最大值", ratio: "比率", other: "其他" };
export const TABLE_KIND_WORDS = { core: "核心表", extension: "扩展表", dependent: "从属表", event_detail: "事件明细表",
  state_history: "状态历史表", identifier_map: "标识对照表", role_view: "角色视图", summary: "汇总表",
  intermediate: "中间表", report: "报表" };
export const TIME_WORDS = { snapshot: "每日快照", incremental: "增量", zipper: "拉链", unknown: "时间形态未知" };
export const RULE_KIND_WORDS = { unique: "唯一", cardinality: "数量", mandatory: "必填", value_domain: "取值范围",
  referential: "引用", temporal: "时间范围", state_transition: "状态变化", derivation: "算法",
  business_rule: "业务规则" };

/** A table's time shape in words; a report's snapshot is one whole report a period, not a day. */
export function timeWord(kind, time) {
  return kind === "report" && time === "snapshot" ? "每期一份" : TIME_WORDS[time] || time;
}

/** How many tables the catalog holds: the represented ones and those that are only reports. */
export function tableCount(counts) {
  const { representations, report_tables: reports } = counts || {};
  return reports ? (representations || 0) + reports : representations;
}

/** A report's readable name: the one the catalog gives it, else the table's. */
export const reportName = (report, names) => report.name || tableName(names, report.table);

/** What a report says of a concept (``/api/graph``'s ``reports`` of its node). */
export function reportText(report) {
  return [report.metrics ? `有它的 ${report.metrics} 个指标` : null, report.breaks_down ? "按它分组" : null]
    .filter(Boolean).join("，");
}

/** Table rows (``/api/list?kind=tables`` items): the readable name, then what it is. */
export function tableList(items, names, { concept = true } = {}) {
  return h("div", { class: "card" }, h("ul", { class: "list" }, items.map((row) => h("li", {},
    h("a", { class: "row-link", href: href("table", row.table) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, tableName(names, row.table)),
        h("div", { class: "meta muted" }, [TABLE_KIND_WORDS[row.kind] || "表", TIME_WORDS[row.time] ? timeWord(row.kind, row.time) : null,
          row.columns !== undefined ? `${row.columns} 列` : null,
          concept && row.concept ? `承载「${row.concept.name}」` : null].filter(Boolean).join("，"))),
      row.table_status === "deprecated" ? statusBadge("deprecated")
        : row.open_questions ? openBadge(row.open_questions) : statusBadge(row.status))))));
}

/** Metric rows (``/api/list?kind=metrics`` items or a concept's metrics). */
export function metricList(items, { concept = true } = {}) {
  return h("div", { class: "card" }, h("ul", { class: "list" }, items.map((metric) => h("li", {},
    h("a", { class: "row-link", href: href("metric", metric.id) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, metric.name),
        metric.definition ? h("div", { class: "desc" }, metric.definition) : null,
        h("div", { class: "meta muted" }, [AGGREGATION_WORDS[metric.aggregation] || null,
          concept && metric.on ? `在「${metric.on.name}」上` : null,
          metric.unit ? `单位 ${metric.unit}` : null].filter(Boolean).join("，"))),
      statusBadge(metric.status))))));
}

/** Open questions (``/api/questions`` items), each opening the questions page at its
 * table; ``more`` the params of the full list. */
export function questionList(board, names, more) {
  if (!board) return emptyState("取不到待确认问题", "服务启动时没有给表语义文档，或者请求失败了。");
  if (!board.items.length) return emptyState("没有待确认问题", "这里的表语义文档里没有未答的问题。");
  return [h("div", { class: "card" }, h("ul", { class: "list" }, board.items.map((item) => h("li", {},
    h("a", { class: "row-link", href: href("questions", null, { table: item.table, status: "open" }) },
      h("div", { class: "row-main" }, h("div", { class: "desc" }, item.text || item.missing || ""),
        h("div", { class: "meta muted" }, item.table ? tableName(names, item.table) : null))))))),
  h("p", { class: "more-line" }, h("a", { href: href("questions", null, { status: "open", ...more }) },
    board.total > board.items.length ? `全部 ${board.total} 个` : "在待确认问题页回答"))];
}

/** A card in the side rail. */
export function railCard(title, ...body) {
  return h("section", { class: "card" }, title ? h("h3", {}, title) : null, body);
}

/** The 技术信息 fold: ids and physical names, each copyable. */
export function techCard(pairs) {
  const shown = pairs.filter(([, value]) => value !== null && value !== undefined && value !== ""
    && !(Array.isArray(value) && !value.length));
  return h("section", { class: "card" }, h("details", { class: "tech" }, h("summary", {}, "技术信息"),
    h("dl", { class: "kv" }, shown.map(([label, value]) => [h("dt", {}, label),
      h("dd", {}, (Array.isArray(value) ? value : [value]).map((v) => h("div", {}, copyable(v))))]))));
}

/** A fact card of an overview. */
export function factCard(title, body, tone) {
  return h("section", { class: tone ? `card fact ${tone}` : "card fact" }, h("h3", {}, title), body);
}

/** A long text cut to a few lines, with a button to show all of it. */
export function clamped(value) {
  const p = h("p", { class: "clamp" }, value);
  const button = h("button", { class: "more-btn", type: "button", hidden: true }, "展开");
  button.addEventListener("click", () => {
    const shut = p.classList.toggle("clamp");
    button.textContent = shut ? "展开" : "收起";
  });
  requestAnimationFrame(() => { if (p.scrollHeight > p.clientHeight + 2) button.hidden = false; });
  return [p, button];
}

/** A tab's body that fetches when first shown: skeleton, then the render, an empty state
 * or the error with a retry (``loadInto``). */
export function lazy(fetcher, render, options) {
  const box = h("div", {});
  loadInto(box, fetcher, render, options);
  return box;
}

/** A 「问关于 X 的数」 and 「在全局图中查看」 pair of buttons. */
export function detailActions(name, focus) {
  return h("div", { class: "actions" },
    focus ? actionLink("在全局图中查看", href("map", null, { focus }), "map") : null,
    actionLink(`问关于${name}的数`, askAbout(name), "ask"));
}

// ------------------------------------------------------------------ relation rows

/** A relation's cardinality as two plain sentences, or null for a participation or a
 * relation without one. ``nameOf`` gives a concept's name. */
export function cardinalityLine(rel, nameOf) {
  if (!rel || !rel.cardinality || rel.kind === "participation") return null;
  const a = nameOf(rel.from);
  const b = nameOf(rel.to);
  return `每个${a}${cardWords(rel.cardinality.to)}${b}；每个${b}${cardWords(rel.cardinality.from)}${a}`;
}

/** Where the catalog saw a relation used: 「目录表之间关联过 3 次，生产任务内 1 次」, or that
 * it was not seen (read from the columns' meaning). */
export function evidenceLine(rel) {
  const parts = [];
  if (rel.joins && rel.joins.count) parts.push(`目录表之间关联过 ${rel.joins.count} 次`);
  if (rel.source_joins && rel.source_joins.count) parts.push(`生产任务内关联过 ${rel.source_joins.count} 次`);
  return parts.length ? `加工 SQL 里${parts.join("，")}` : "加工 SQL 里没有见到这条关联，是从字段含义推出来的";
}

function conceptChipOf(nodes, byId, conceptId) {
  const node = nodes.get(conceptId);
  const domain = node && node.domain ? byId.get(node.domain.id) : null;
  return node ? h("a", { class: `chip ${(domain || {}).cls || "dx"}`, href: href("concept", conceptId) },
    h("span", { class: "dot" }), node.name) : h("span", { class: "chip dx" }, "（目录外的概念）");
}

/** One row per pair of concepts: the sentence, the cardinality when one relation, and with
 * ``detail`` each relation's evidence, join conditions, key columns and ids (folded). */
export function relationItem(group, nodes, byId, { detail = false } = {}) {
  const nameOf = (id) => (nodes.get(id) || {}).name || "（目录外的概念）";
  const one = group.rels.length === 1 ? group.rels[0] : null;
  const card = one ? cardinalityLine(one, nameOf) : null;
  const status = group.rels.every((r) => r.status === "confirmed") ? statusBadge("confirmed")
    : group.rels.some((r) => r.status === "deprecated") ? statusBadge("deprecated") : statusBadge("drafted");
  const more = detail ? h("details", { class: "rel-more" }, h("summary", {}, group.rels.length > 1
    ? `${group.rels.length} 条关系的依据` : "依据"),
  group.rels.map((rel) => h("div", { class: "rel-one" },
    group.rels.length > 1 ? h("div", { class: "title" }, rel.kind === "participation" ? "参与" : rel.name || "关联",
      " ", statusBadge(rel.status)) : null,
    group.rels.length > 1 && cardinalityLine(rel, nameOf) ? h("div", { class: "rel-card" }, cardinalityLine(rel, nameOf)) : null,
    h("div", { class: "rel-card" }, evidenceLine(rel)),
    [...((rel.joins && rel.joins.on) || []), ...((rel.source_joins && rel.source_joins.on) || [])].length
      ? h("ul", { class: "plain mono small" }, [...((rel.joins && rel.joins.on) || []),
        ...((rel.source_joins && rel.source_joins.on) || [])].map((on) => h("li", {}, on))) : null,
    (rel.keys || []).length ? h("div", { class: "rel-card" }, "外键列：",
      rel.keys.map((key, i) => [i ? "；" : "", h("span", { class: "mono" }, key.column),
        key.to && key.to.length ? ` → ${key.to.join("、")}` : ""])) : null,
    // only when the catalog recorded a data check of a key column (catalog probes record)
    ...(rel.keys || []).filter((key) => key.observed).map((key) => h("div", { class: "rel-card" },
      "数据核对 ", h("span", { class: "mono" }, key.column), "：", joinCheckLines(key.observed).join("；"))),
    h("div", { class: "copy-line" }, copyable(rel.id))))) : null;
  return h("li", { class: "row-link" }, h("div", { class: "row-main" },
    h("div", { class: "rel-sentence" }, conceptChipOf(nodes, byId, group.from),
      h("span", { class: "verb" }, groupVerb(group)), conceptChipOf(nodes, byId, group.to)),
    card ? h("div", { class: "rel-card" }, card) : null,
    detail && one ? h("div", { class: "rel-card" }, evidenceLine(one)) : null,
    more), status);
}

export function relationCard(groups, nodes, byId, options) {
  return h("div", { class: "card rel-list" }, h("ul", { class: "list" },
    groups.map((group) => relationItem(group, nodes, byId, options))));
}
