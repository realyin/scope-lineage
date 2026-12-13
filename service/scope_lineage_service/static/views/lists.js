// The table and metric lists: facets on the left (each value with its count under the other
// filters, from the server's ``facets``), the results on the right with a search inside
// them, a sort and, for tables, a card or table view. Every choice goes into the address,
// so a reload or a shared link shows the same list; changing one redraws the list in place.

import { answer, emptyState, errorState, h, href, paramPairs, skeleton } from "../dom.js";
import { TABLE_LIST_CLASSES, TABLE_SORT_CHOICES } from "../views.js";
import {
  AGGREGATION_WORDS, STATUS_WORDS, TABLE_KIND_WORDS, TIME_WORDS, conceptChip, copyable, crumbs,
  domainsById, metricList, openBadge, pageHead, statusBadge, tableList, tableName, tableNameMap,
} from "./shared.js";

export const LIST_PAGE = 50;
const TABLE_STATUS_WORDS = { active: "在用", deprecated: "已停用" };
const STATUS_ONLY = Object.fromEntries(Object.entries(STATUS_WORDS).map(([key, [label]]) => [key, label]));

export const TABLE_FACETS = [
  { key: "domain", label: "业务域" },
  { key: "table_kind", label: "表的角色", words: TABLE_KIND_WORDS },
  { key: "table_status", label: "表状态", words: TABLE_STATUS_WORDS },
];
export const METRIC_FACETS = [
  { key: "domain", label: "业务域" },
  { key: "aggregation", label: "算法", words: AGGREGATION_WORDS },
  { key: "status", label: "状态", words: STATUS_ONLY },
];

// the card view offers the orders that read on a card; the table view every by-table order
export const TABLE_CARD_SORTS = [["", "名称"], ["-open", "待确认问题多的在前"], ["-columns", "列数多的在前"]];
export const METRIC_SORTS = [["", "名称"], ["concept", "按概念"]];

/** A list's state read from the address: ``{chosen: {facet: [values]}, text, sort, view, page}``. */
export function readListState(params, facets) {
  const chosen = {};
  for (const facet of facets) chosen[facet.key] = [...new Set(params.getAll(facet.key).filter(Boolean))];
  const page = Number.parseInt(params.get("page") || "1", 10);
  return {
    chosen, text: (params.get("text") || "").trim(), sort: params.get("sort") || "",
    view: params.get("view") === "table" ? "table" : "cards",
    page: Number.isFinite(page) && page > 1 ? page : 1,
  };
}

/** The address parameters of a list's state (defaults left out); ``readListState`` reads
 * them back to the same state. */
export function listParams(state) {
  return { ...state.chosen, text: state.text || null, sort: state.sort || null,
    view: state.view === "table" ? "table" : null, page: state.page > 1 ? state.page : null };
}

/** ``/api/list``'s parameters for one page of the list. */
export function listRequest(kind, state, limit = LIST_PAGE) {
  return { kind, facets: 1, ...state.chosen, text: state.text || null, sort: state.sort || null,
    offset: (state.page - 1) * limit, limit };
}

/** A facet's options: every value the server counted, plus a chosen one it did not (so it
 * can be unchosen), in ``order`` when given, else most first. */
export function facetOptions(counts, chosen, order) {
  const values = new Map(Object.entries(counts || {}));
  for (const value of chosen) if (!values.has(value)) values.set(value, 0);
  const entries = [...values];
  if (order) {
    const at = (value) => { const i = order.indexOf(value); return i < 0 ? order.length : i; };
    return entries.sort((a, b) => at(a[0]) - at(b[0]) || String(a[0]).localeCompare(String(b[0])));
  }
  return entries.sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
}

function replaceAddress(view, state) {
  window.history.replaceState(null, "", href(view, null, listParams(state)));
}

/**
 * The page: head, facets, a result head and the results; ``spec`` gives what differs
 * between the two lists. Filters redraw in place (the search box keeps its focus).
 */
async function listing(params, spec) {
  const state = readListState(params, spec.facets);
  const domains = await domainsById().catch(() => new Map());
  const side = h("aside", { class: "card facets", "aria-label": "筛选" });
  const results = h("div", { class: "results", "aria-live": "polite" });
  const count = h("span", { class: "count" });
  const search = h("input", { class: "input", type: "search", value: state.text, placeholder: spec.searchHint,
    "aria-label": spec.searchHint });
  const sort = h("select", { class: "input select", "aria-label": "排序" });
  const views = spec.views ? h("div", { class: "seg", role: "group", "aria-label": "显示方式" }) : null;
  let token = 0;

  const change = (patch, keepPage) => {
    Object.assign(state, patch);
    if (!keepPage) state.page = 1;
    replaceAddress(spec.view, state);
    load();
  };
  let typing = null;
  search.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(() => change({ text: search.value.trim() }), 250);
  });
  sort.addEventListener("change", () => change({ sort: sort.value }));

  const drawSorts = (page) => {
    const choices = spec.sorts(state, page);
    if (state.sort && !choices.some(([value]) => value === state.sort)) {
      const known = TABLE_SORT_CHOICES.find(([value]) => value === state.sort);
      choices.push([state.sort, known ? known[1] : state.sort]);
    }
    sort.replaceChildren(...choices.map(([value, label]) => h("option", { value }, label)));
    sort.value = state.sort;
  };
  const drawViews = () => {
    if (!views) return;
    views.replaceChildren(...spec.views.map(([value, label]) => h("button", {
      type: "button", "aria-pressed": String(state.view === value),
      onclick: () => { if (state.view !== value) change({ view: value }, true); },
    }, label)));
  };
  const drawFacets = (page) => {
    side.replaceChildren(...spec.facets.map((facet) => {
      const chosen = state.chosen[facet.key];
      const order = facet.key === "domain" ? [...domains.keys()] : null;
      const options = facetOptions((page.facets || {})[facet.key], chosen, order);
      if (!options.length) return null;
      return h("fieldset", { class: "facet" }, h("legend", {}, facet.label), options.map(([value, n]) => {
        const box = h("input", { type: "checkbox", checked: chosen.includes(value) || null });
        box.addEventListener("change", () => {
          const next = box.checked ? [...chosen, value] : chosen.filter((v) => v !== value);
          change({ chosen: { ...state.chosen, [facet.key]: next } });
        });
        const label = facet.key === "domain"
          ? h("span", { class: `domain-chip ${domains.has(value) ? domains.get(value).cls : "dx"}` },
            domains.has(value) ? domains.get(value).name : "未归入业务域")
          : h("span", {}, (facet.words && facet.words[value]) || value);
        return h("label", {}, box, label, h("span", { class: "n" }, String(n)));
      }));
    }).filter(Boolean));
    const any = Object.values(state.chosen).some((values) => values.length) || state.text;
    if (any) side.append(h("button", { class: "btn small clear", type: "button", onclick: () => {
      search.value = "";
      change({ chosen: Object.fromEntries(spec.facets.map((f) => [f.key, []])), text: "" });
    } }, "清除筛选"));
  };

  async function load() {
    const mine = ++token;
    results.setAttribute("aria-busy", "true");
    results.replaceChildren(skeleton(6));
    let page;
    try {
      page = await answer("/api/list", listRequest(spec.kind, state));
    } catch (error) {
      if (mine !== token) return;
      results.removeAttribute("aria-busy");
      results.replaceChildren(errorState(error, load));
      return;
    }
    if (mine !== token) return;
    // a page past the end (a stale link) goes back to the last page there is
    const pages = Math.max(1, Math.ceil(page.total / LIST_PAGE));
    if (state.page > pages) {
      change({ page: pages }, true);
      return;
    }
    count.textContent = `${page.total} ${spec.unit}`;
    drawFacets(page);
    drawSorts(page);
    drawViews();
    results.removeAttribute("aria-busy");
    results.replaceChildren(...[page.items.length ? await spec.render(page, state)
      : emptyState(`没有符合条件的${spec.noun}`, "去掉一些筛选条件，或者换个词再找。"),
    listPager(page, (next) => { change({ page: next }, true); window.scrollTo(0, 0); })].flat().filter(Boolean));
  }

  load();
  return h("div", { class: "v2" },
    crumbs(spec.title),
    pageHead(spec.title, spec.sub),
    h("div", { class: "listing" }, side, h("div", { class: "listing-main" },
      h("div", { class: "result-head" }, count, search, sort, views), results)));
}

/** 上一页 / 下一页 and where the page is, when there is more than one page. */
export function listPager(page, go) {
  if (page.total <= page.limit) return null;
  const at = Math.floor(page.offset / page.limit) + 1;
  const pages = Math.ceil(page.total / page.limit);
  const last = page.offset + page.items.length;
  return h("nav", { class: "list-pager", "aria-label": "翻页" },
    h("button", { class: "btn small", type: "button", disabled: at <= 1 || null, onclick: () => go(at - 1) }, "上一页"),
    h("span", { class: "muted" }, `第 ${page.offset + 1}–${last} 条，共 ${page.total} 条（第 ${at} / ${pages} 页）`),
    h("button", { class: "btn small", type: "button", disabled: at >= pages || null, onclick: () => go(at + 1) }, "下一页"));
}

// ------------------------------------------------------------------ tables

/** The table view: the readable name (the physical one under it), what it carries, and
 * the by-table numbers when the server has table-semantics documents. */
function tableGrid(page, names) {
  const byTable = page.by_table || null;
  const columns = byTable ? byTable.columns : [];
  const headers = ["表", "承载概念", "表的角色", "时间形态", "列", "待确认", ...columns.map((column) => column.label)];
  const classes = TABLE_LIST_CLASSES.concat(columns.map(() => "short"));
  const rows = page.items.map((rep) => [
    [h("a", { class: "name", href: href("table", rep.table) }, tableName(names, rep.table)),
      h("div", { class: "tech" }, copyable(rep.table))],
    rep.concept ? conceptChip(rep.concept) : "—",
    TABLE_KIND_WORDS[rep.kind] || rep.kind || "—",
    TIME_WORDS[rep.time] || rep.time || "—",
    String(rep.columns),
    rep.table_status === "deprecated" ? statusBadge("deprecated") : rep.open_questions ? openBadge(rep.open_questions) : "0",
    ...columns.map((column) => rep.by_table ? rep.by_table.cells[column.key] : "—"),
  ]);
  return [
    byTable && byTable.note ? h("p", { class: "muted list-note" }, byTable.note) : null,
    h("div", { class: "card table-card" }, h("div", { class: "table-wrap" }, h("table", { class: "table list-table" },
      h("thead", {}, h("tr", {}, headers.map((label, i) => h("th", { class: classes[i] || "short", scope: "col" }, label)))),
      h("tbody", {}, rows.map((cells) => h("tr", {}, cells.map((cell, i) => h("td", { class: classes[i] || "short" }, cell)))))))),
  ];
}

export async function tables(_, params) {
  return listing(params, {
    kind: "tables", view: "tables", title: "数据表", noun: "表", unit: "张表",
    sub: "每张表承载哪个概念、一行是什么、还有几个待确认问题。",
    searchHint: "在结果里找表名或说明",
    facets: TABLE_FACETS,
    views: [["cards", "卡片"], ["table", "表格"]],
    sorts: (state, page) => {
      const documented = Boolean(page.by_table);
      if (state.view === "table") return (documented ? TABLE_SORT_CHOICES : TABLE_SORT_CHOICES.slice(0, 4)).slice();
      return TABLE_CARD_SORTS.filter(([value]) => documented || value !== "-open");
    },
    render: async (page, state) => {
      const names = await tableNameMap().catch(() => new Map());
      return state.view === "table" ? tableGrid(page, names) : tableList(page.items, names);
    },
  });
}

// ------------------------------------------------------------------ metrics

export async function metrics(_, params) {
  return listing(params, {
    kind: "metrics", view: "metrics", title: "指标", noun: "指标", unit: "个指标",
    sub: "每个指标是什么、挂在哪个概念上、怎么算。",
    searchHint: "在结果里找指标名",
    facets: METRIC_FACETS,
    sorts: () => METRIC_SORTS.slice(),
    render: async (page) => metricList(page.items),
  });
}

/** Exposed for the tests: the pairs a list request sends. */
export function requestPairs(kind, state) {
  return paramPairs(listRequest(kind, state));
}
