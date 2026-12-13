// Small helpers: build DOM nodes from data without ever parsing it as markup, fetch the
// server's JSON, and the Chinese words the command line's text output uses for the
// catalog's enum values. Catalog text is untrusted: it only ever becomes a text node or
// an attribute value set through the DOM.

export const KIND_TEXT = { entity: "实体", event: "事件", role: "角色" };
export const STATUS_TEXT = { drafted: "草拟", confirmed: "已确认", deprecated: "已废弃" };
export const REP_KIND_TEXT = {
  core: "核心", extension: "扩展", dependent: "从属", event_detail: "事件明细",
  state_history: "状态历史", identifier_map: "标识映射", role_view: "角色视图",
  summary: "汇总", intermediate: "中间",
};
export const TIME_TEXT = { snapshot: "快照", incremental: "增量", zipper: "拉链", unknown: "未知" };
export const GRAIN_SOURCE_TEXT = { declared: "声明", inferred: "推断", proven: "已证明", observed: "观测" };
export const BINDING_TEXT = {
  attribute: "属性", identifier: "标识符", foreign_identifier: "外部标识符",
  foreign_attribute: "冗余属性", technical: "技术列", unmapped: "未映射",
};
export const RELATION_KIND_TEXT = {
  association: "关联", composition: "组成", generalization: "泛化", derivation: "派生",
  participation: "参与", role: "角色",
};
export const CONSTRAINT_KIND_TEXT = {
  unique: "唯一", cardinality: "基数", mandatory: "必填", value_domain: "值域",
  referential: "引用", temporal: "时间", state_transition: "状态迁移", derivation: "派生",
  business_rule: "业务规则",
};
export const STRENGTH_TEXT = { hard: "硬", soft: "软" };
export const TABLE_STATUS_TEXT = { active: "在用", deprecated: "已废弃" };
export const CATEGORY_TEXT = {
  identifier: "标识", foreign_identifier: "关联标识", descriptive: "描述", state: "状态",
  measure: "度量", time: "时间", technical: "技术",
};
export const QUESTION_STATUS_TEXT = { open: "待确认", answered: "已回答" };

/** The word for an enum value, or the value itself when it has none. */
export function word(map, value) {
  if (value === null || value === undefined || value === "") return "—";
  return Object.prototype.hasOwnProperty.call(map, value) ? map[value] : String(value);
}

/**
 * h("a", {href: "#/x", class: "c"}, "text", child, [more]) -> an element.
 * Children that are strings or numbers become text nodes; null/false are skipped.
 */
export function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on") && typeof value === "function") {
      node.addEventListener(name.slice(2), value);
    } else {
      node.setAttribute(name, value === true ? "" : String(value));
    }
  }
  append(node, children);
  return node;
}

export function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function text(value) {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

const SITE = "本体目录";

/**
 * The document title: the view's heading (or, without one, the view's name) and the site
 * name once -- a heading that already starts with the site name stands alone. While a view
 * loads, "正在加载" leads, so a title never names the view that was left.
 */
export function pageTitle(heading, viewName, loading) {
  const main = String(heading || "").trim() || String(viewName || "").trim();
  if (loading) return main && main !== SITE ? `正在加载：${main} · ${SITE}` : `正在加载 · ${SITE}`;
  if (!main || main === SITE) return SITE;
  return main.startsWith(SITE) ? main : `${main} · ${SITE}`;
}

/** An identifier as code; with ``expression`` true, a code expression that may wrap. */
export function code(value, expression = false) {
  return h("code", { class: expression ? "expr" : null }, text(value));
}

/** A hash link: route parts are encoded, so a name cannot leave its place in the URL. */
export function href(view, id, params) {
  let url = "#/" + view;
  if (id !== undefined && id !== null) url += "/" + encodeURIComponent(id);
  const query = params ? new URLSearchParams(paramPairs(params)).toString() : "";
  return query ? url + "?" + query : url;
}

export function cleanParams(params) {
  const out = {};
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") out[key] = String(value);
  }
  return out;
}

/** ``[key, value]`` pairs of ``params``: an array repeats its key once per value (a
 * multi-valued filter), empty values are left out. */
export function paramPairs(params) {
  const out = [];
  for (const [key, value] of Object.entries(params || {})) {
    for (const one of Array.isArray(value) ? value : [value]) {
      if (one !== null && one !== undefined && one !== "") out.push([key, String(one)]);
    }
  }
  return out;
}

export function link(view, id, label, params) {
  return h("a", { href: href(view, id, params) }, text(label));
}

export function conceptLink(ref) {
  return ref ? link("concept", ref.id, ref.name || ref.id) : "—";
}

export function tableLink(name) {
  return link("table", name, name);
}

export function badge(label, kind) {
  return h("span", { class: kind ? "badge " + kind : "badge" }, label);
}

/** <dl> of [label, value] pairs; a pair whose value is empty is left out. */
export function kv(pairs) {
  const list = h("dl", { class: "kv" });
  for (const [label, value] of pairs) {
    if (value === null || value === undefined || value === "" ||
        (Array.isArray(value) && value.length === 0)) continue;
    list.append(h("dt", {}, label), h("dd", {}, value));
  }
  return list;
}

/** A table of rows; each cell is text or a node. ``classes`` (optional) gives each
 * column's header and cells a class, for its width rules in app.css. */
export function grid(headers, rows, classes) {
  const cls = (index) => (classes && classes[index]) || null;
  const head = h("tr", {}, headers.map((name, i) => h("th", { scope: "col", class: cls(i) }, name)));
  const body = rows.map((cells) => h("tr", {}, cells.map((cell, i) => h("td", { class: cls(i) }, cell))));
  return h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, head), h("tbody", {}, body)));
}

/** A dotted or underscored name cut after each "." and "_": the places it may wrap. */
export function nameSegments(name) {
  return String(name).split(/(?<=[._])/);
}

/** A name as text that may wrap only after a "." or "_" (a <wbr> at each). */
export function breakableName(name) {
  const out = [];
  nameSegments(name).forEach((segment, index) => {
    if (index) out.push(h("wbr", {}));
    out.push(segment);
  });
  return out;
}

export function section(title, ...children) {
  return [h("h2", {}, title), ...children];
}

export function fold(title, open, ...children) {
  return h("details", { open: open || null }, h("summary", {}, title), h("div", { class: "body" }, children));
}

export function joined(items, separator = "、") {
  const out = [];
  items.forEach((item, index) => {
    if (index) out.push(separator);
    out.push(item);
  });
  return out;
}

/** Fetch one endpoint; resolves to {status, body} (body parsed JSON, or null). */
export async function api(path, params) {
  const query = params ? new URLSearchParams(paramPairs(params)).toString() : "";
  const response = await fetch(query ? path + "?" + query : path, {
    headers: { Accept: "application/json" },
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

/** The body of a 200, or of a 404 that is an answer; throws with the server's sentence. */
export async function answer(path, params, { notFoundOk = false } = {}) {
  const { status, body } = await api(path, params);
  if (status === 200 || (notFoundOk && status === 404 && body && !body.error)) return body;
  const message = body && body.error ? body.error.message : `请求失败（HTTP ${status}）`;
  throw new Error(message);
}

/** Previous / next buttons over a page answer ({total, offset, limit}). */
export function pager(page, go) {
  const last = page.offset + page.items.length;
  const box = h("div", { class: "pager" },
    h("span", { class: "muted" },
      page.total ? `第 ${page.offset + 1}–${last} 条，共 ${page.total} 条` : "共 0 条"));
  const prev = h("button", { type: "button", onclick: () => go(Math.max(0, page.offset - page.limit)) }, "上一页");
  const next = h("button", { type: "button", onclick: () => go(page.offset + page.limit) }, "下一页");
  prev.disabled = page.offset <= 0;
  next.disabled = last >= page.total;
  box.prepend(prev);
  box.append(next);
  return box;
}

// ------------------------------------------------------------------ components
// The shell and the pages build from these; a page never styles an element itself.

const SVG = "http://www.w3.org/2000/svg";
// 20×20 line icons, drawn with paths only (no markup is parsed)
const ICONS = {
  home: "M3 9.5 10 4l7 5.5V16a1 1 0 0 1-1 1h-3.5v-4.5h-5V17H4a1 1 0 0 1-1-1z",
  map: "M5 5.5a2 2 0 1 0 0 .01M15 4.5a2 2 0 1 0 0 .01M10 15.5a2 2 0 1 0 0 .01M6.6 6.6 9 13.6M13.6 6.2 11 13.6M7 5.2h6",
  table: "M3 4h14v12H3zM3 8h14M3 12h14M8 8v8",
  metric: "M4 16V10M8 16V6M12 16v-4M16 16V4",
  question: "M10 17.5a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15M7.8 7.6a2.3 2.3 0 0 1 4.4.9c0 1.6-2.2 1.9-2.2 3.3M10 14.2v.1",
  ask: "M4 4h12v9H9l-4 3v-3H4z",
  menu: "M3 5h14M3 10h14M3 15h14",
  search: "M8.5 15a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13M13.2 13.2 18 18",
  plus: "M10 4v12M4 10h12",
  minus: "M4 10h12",
  fit: "M3 7.5V3h4.5M17 7.5V3h-4.5M3 12.5V17h4.5M17 12.5V17h-4.5",
  relayout: "M3.5 10a6.5 6.5 0 0 1 11.4-4.3M16.5 10a6.5 6.5 0 0 1-11.4 4.3M15 2.5V6h-3.5M5 17.5V14h3.5",
  close: "M5 5l10 10M15 5 5 15",
  focus: "M10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M10 2v3M10 15v3M2 10h3M15 10h3",
};

/** An SVG element, as ``h`` builds an HTML one (attributes set through the DOM, text as
 * text nodes). */
export function svg(tag, attrs, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on") && typeof value === "function") node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** A line icon by name (``ICONS``); decorative, so hidden from screen readers. */
export function icon(name) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", ICONS[name] || "");
  svg.append(path);
  return svg;
}

// Eight colour pairs (``.d0``–``.d7`` in app.css); a catalog's ninth domain starts again.
export const DOMAIN_COLOURS = 8;

/** The colour class of the domain at ``index`` in the catalog's domain order. */
export function domainClass(index) {
  return Number.isInteger(index) && index >= 0 ? `d${index % DOMAIN_COLOURS}` : "dx";
}

/** Grey placeholder lines while something loads (``lines`` of them). */
export function skeleton(lines = 3) {
  return h("div", { class: "skeleton", "aria-hidden": "true" },
    Array.from({ length: lines }, (_, i) => h("span", { class: i === lines - 1 ? "short" : null })));
}

/** What an empty list or tab says: what would be here and how it gets here. */
export function emptyState(title, detail, action) {
  return h("div", { class: "empty" }, h("p", { class: "empty-title" }, title),
    detail ? h("p", { class: "empty-detail" }, detail) : null, action || null);
}

/** What a failed request says to the reader. fetch rejects with a TypeError ("Failed to
 * fetch" in Chrome, "NetworkError …" in Firefox, "Load failed" in Safari) when nothing
 * answered; that is said in the page's words, anything else as the server or page put it. */
export function failureText(error) {
  const raw = error && error.message ? error.message : String(error || "请求失败");
  return error instanceof TypeError && /fetch|network|load failed/i.test(raw)
    ? "连不上服务：它可能已经停止，或者网络断开了。" : raw;
}

/** A failed request: what happened, what to do, and a retry when one helps. */
export function errorState(error, retry) {
  const message = failureText(error);
  return h("div", { class: "error-state", role: "alert" },
    h("p", { class: "error-title" }, "没能取到这部分内容"),
    h("p", { class: "error-detail" }, message),
    h("p", { class: "error-detail" }, "检查服务是否还在运行，然后重试。"),
    retry ? h("button", { class: "btn", type: "button", onclick: retry }, "重试") : null);
}

/**
 * Fill ``box`` from ``fetcher()``: a skeleton while it runs, ``render(data)``'s nodes when
 * it answers, ``empty`` (nodes, or a function of the data) when ``isEmpty(data)``, and an
 * error with a retry when it fails. A later call on the same box wins over an earlier one.
 */
export async function loadInto(box, fetcher, render, { lines = 3, isEmpty = null, empty = null } = {}) {
  const token = (box._loadToken || 0) + 1;
  box._loadToken = token;
  box.setAttribute("aria-busy", "true");
  box.replaceChildren(skeleton(lines));
  let nodes;
  try {
    const data = await fetcher();
    if (box._loadToken !== token) return;
    if (isEmpty && isEmpty(data)) nodes = typeof empty === "function" ? empty(data) : empty;
    else nodes = render(data);
  } catch (error) {
    if (box._loadToken !== token) return;
    nodes = errorState(error, () => loadInto(box, fetcher, render, { lines, isEmpty, empty }));
  }
  box.removeAttribute("aria-busy");
  box.replaceChildren(...[nodes].flat(Infinity).filter((node) => node !== null && node !== undefined && node !== false));
}
