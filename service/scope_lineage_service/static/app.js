// The browse page: hash routes (#/concept/<id>, #/table/<db.table>, ...) so every view can
// be linked, a navigation bar, and the search box. The browse views only GET; the ask panel
// (ask.js) posts questions to the server and, when asked to, a 待确认 definition to the
// pending file.

import { answer, domainClass, errorState, h, href, icon, pageTitle, skeleton } from "./dom.js";
import * as views from "./views.js";
import { ask } from "./ask.js";
import { dropGraphs } from "./map.js";

// view name -> function(id, URLSearchParams) returning the nodes of <main>
const ROUTES = {
  "": views.home,
  domain: views.domain,
  concept: views.concept,
  metric: views.metric,
  table: views.table,
  tables: views.tables,
  metrics: views.metrics,
  questions: views.questions,
  search: views.search,
  map: views.map,
  ask,
};

// The navigation, in order. A view is added here and in ROUTES; nothing else in the page
// needs to change.
const NAV = [
  ["", "业务全景", "home"],
  ["map", "全局图", "map"],
  ["tables", "数据表", "table"],
  ["metrics", "指标", "metric"],
  ["questions", "待确认问题", "question"],
  ["ask", "问数", "ask"],
];
// below this width the navigation is a drawer the menu button opens
const NARROW = window.matchMedia("(max-width: 899px)");

const TITLES = {
  "": "本体目录", domain: "业务域", concept: "概念", metric: "指标", table: "表",
  tables: "表", metrics: "指标", questions: "待确认问题", search: "搜索", ask: "问数", map: "全局图",
};

let current = 0;

function parse(hash) {
  const raw = hash.replace(/^#\/?/, "");
  const [path, query] = splitOnce(raw, "?");
  const [view, rest] = splitOnce(path, "/");
  let id = null;
  if (rest) {
    try {
      id = decodeURIComponent(rest);
    } catch (error) {
      id = rest;
    }
  }
  return { view, id, params: new URLSearchParams(query || "") };
}

function splitOnce(value, separator) {
  const at = value.indexOf(separator);
  return at < 0 ? [value, ""] : [value.slice(0, at), value.slice(at + 1)];
}

/** The navigation entry a view belongs under. */
export function navActive(view) {
  if (view === "concept") return "";
  if (view === "metric") return "metrics";
  if (view === "table") return "tables";
  return view;
}

function drawNav(view, id) {
  const active = navActive(view);
  document.getElementById("nav").replaceChildren(...NAV.map(([name, label, glyph]) =>
    h("a", { href: href(name), "aria-current": name === active && view !== "domain" ? "page" : null, title: label },
      icon(glyph), h("span", { class: "nav-label" }, label))));
  for (const item of document.querySelectorAll("#nav-domains a")) {
    item.setAttribute("aria-current", view === "domain" && item.dataset.id === id ? "page" : "false");
  }
  document.body.dataset.view = view || "home";
}

let catalogShown = false;

/** The brand line and the domain list, from /api/browse, drawn once. */
async function drawCatalog() {
  if (catalogShown) return;
  catalogShown = true;
  let index;
  try {
    index = await answer("/api/browse");
  } catch (error) {
    catalogShown = false; // tried again on the next route
    return;
  }
  const tables = index.counts && index.counts.representations;
  const sub = document.getElementById("brand-sub");
  sub.textContent = tables ? `依据 ${tables} 张表整理` : "";
  drawNotice();
  const domains = index.domains || [];
  const box = document.getElementById("nav-domains");
  box.replaceChildren(
    domains.length ? h("p", { class: "nav-group" }, "业务域") : null,
    ...domains.map((domain, i) => h("a", { href: href("domain", domain.id), "data-id": domain.id, title: domain.name },
      h("span", { class: `swatch ${domainClass(i)}`, "aria-hidden": "true" }),
      h("span", { class: "nav-label" }, domain.name),
      h("span", { class: "nav-count" }, String(domain.concepts)))));
  const { view, id } = parse(window.location.hash);
  drawNav(view, id);
}

const NOTICE_KEY = "scope-lineage-notice-closed";

/** What the server was started without that every page misses, as one line the reader
 * can close for this visit; each page still says what it cannot show. */
export function noticeText(board) {
  if (board && board.checked && board.checked.semantics === false) {
    return "服务启动时没有给表语义文档（--semantics）：表的用法、待确认问题和按表的数字都看不到，加上它重启服务即可。";
  }
  return null;
}

async function drawNotice() {
  const box = document.getElementById("notice");
  let board = null;
  try {
    board = await answer("/api/questions", { limit: 1 });
  } catch (error) {
    return;
  }
  const words = noticeText(board);
  let closed = false;
  try {
    closed = window.sessionStorage.getItem(NOTICE_KEY) === words;
  } catch (error) {
    closed = false;
  }
  if (!words || closed) {
    box.hidden = true;
    return;
  }
  const close = h("button", { class: "icon-btn notice-close", type: "button", "aria-label": "关闭提示" }, "×");
  close.addEventListener("click", () => {
    box.hidden = true;
    try {
      window.sessionStorage.setItem(NOTICE_KEY, words);
    } catch (error) {
      // the notice comes back on the next page
    }
  });
  box.replaceChildren(h("span", {}, words), close);
  box.hidden = false;
}

function setDrawer(open) {
  const side = document.getElementById("side");
  const toggle = document.getElementById("nav-toggle");
  document.body.classList.toggle("nav-open", open);
  toggle.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-label", open ? "关闭导航" : "打开导航");
  document.getElementById("scrim").hidden = !open;
  // a closed drawer is out of reach of Tab and screen readers; a wide screen always shows it
  if (NARROW.matches && !open) side.setAttribute("inert", "");
  else side.removeAttribute("inert");
  if (open) {
    const first = side.querySelector("a");
    if (first) first.focus();
  }
}

async function render() {
  const token = ++current;
  const main = document.getElementById("main");
  dropGraphs(); // the page being left may hold graphs; they go before the next page draws
  const { view, id, params } = parse(window.location.hash);
  const route = Object.prototype.hasOwnProperty.call(ROUTES, view) ? ROUTES[view] : null;
  drawNav(view, id);
  if (document.body.classList.contains("nav-open")) setDrawer(false);
  // the box shows a search's words on the search view only; elsewhere it starts empty
  document.getElementById("search-text").value = view === "search" ? params.get("text") || "" : "";
  document.title = pageTitle(null, TITLES[view] || null, true);
  main.setAttribute("aria-busy", "true");
  main.replaceChildren(h("div", { class: "page-loading" }, h("span", { class: "visually-hidden" }, "正在加载……"), skeleton(6)));
  let nodes;
  try {
    nodes = route ? await route(id, params) : [h("div", { class: "empty" },
      h("p", { class: "empty-title" }, "没有这个页面"),
      h("p", { class: "empty-detail" }, "地址可能拼错了，或者这个页面已经不在了。"),
      h("a", { class: "btn", href: "#/" }, "回到业务全景"))];
  } catch (error) {
    nodes = [errorState(error, render)];
  }
  main.removeAttribute("aria-busy");
  if (token !== current) return; // a later click has already replaced this view
  const content = h("div", {}, nodes);
  main.replaceChildren(content);
  // the title is the heading the new view shows, set once it is shown
  const heading = content.querySelector("h1");
  document.title = pageTitle(heading ? heading.firstChild && heading.firstChild.textContent : null,
    TITLES[view] || null, false);
  window.scrollTo(0, 0);
}

function start() {
  const toggle = document.getElementById("nav-toggle");
  toggle.append(icon("menu"));
  toggle.addEventListener("click", () => setDrawer(!document.body.classList.contains("nav-open")));
  document.getElementById("scrim").addEventListener("click", () => setDrawer(false));
  document.getElementById("search").prepend(icon("search"));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && document.body.classList.contains("nav-open")) {
      setDrawer(false);
      toggle.focus();
      return;
    }
    // "/" jumps to the search box, unless the reader is typing somewhere
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target;
    if (target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))) return;
    event.preventDefault();
    document.getElementById("search-text").focus();
  });
  NARROW.addEventListener("change", () => setDrawer(false));
  setDrawer(false);
  document.getElementById("search").addEventListener("submit", (event) => {
    event.preventDefault();
    const words = document.getElementById("search-text").value.trim();
    if (words) window.location.hash = href("search", null, { text: words }).slice(1);
  });
  window.addEventListener("hashchange", () => {
    render();
    drawCatalog();
  });
  render();
  drawCatalog();
}

start();
