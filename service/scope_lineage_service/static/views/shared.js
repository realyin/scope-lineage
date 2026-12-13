// What the redesigned pages share: the catalog's domains in their colours, the graph and
// the tables' readable names (fetched once a minute at most), chips, tabs, relation
// wording and the page scaffolding. Catalog text only ever becomes text nodes (dom.js).

import { answer, domainClass, h, href, icon } from "../dom.js";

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
  for (const part of parts) items.push(h("span", { "aria-hidden": "true" }, "/"), part);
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
