// Search: the results page (``#/search?q=``), grouped by kind, and the suggestions under
// the top bar's box. Both ask ``/api/search``, which ranks concepts, metrics, attributes,
// identifiers, code sets and tables; columns are found through the attributes bound to them.
// Rows show readable names only; ids and physical names are on the pages they open.

import { answer, emptyState, h, href } from "../dom.js";
import { crumbs, pageHead, tableName, tableNameMap } from "./shared.js";

export const SEARCH_LIMIT = 200;
export const GROUP_SHOWN = 20;
export const SUGGEST_MOST = 8;
export const KIND_WORDS = {
  concept: "概念", metric: "指标", table: "数据表", attribute: "属性", column: "列",
  identifier: "标识", code_set: "码值集",
};
const GROUP_ORDER = ["concept", "metric", "table", "attribute", "column", "identifier", "code_set"];

/** The concept a hit lives on, read from its ``where`` (``名称（concept:…）…``), or null. */
export function whereOwner(where) {
  const match = /^(.+?)（(concept:[^）]+)）/.exec(String(where || ""));
  return match ? { name: match[1], id: match[2] } : null;
}

/** The ``db.table.column`` places an attribute hit names after its owner, split. */
export function whereColumns(where) {
  const text = String(where || "");
  const at = text.indexOf("；");
  if (at < 0) return [];
  return text.slice(at + 1).split("、").map((place) => place.trim()).filter(Boolean).map((place) => {
    const dot = place.lastIndexOf(".");
    return dot < 0 ? null : { table: place.slice(0, dot), column: place.slice(dot + 1) };
  }).filter(Boolean);
}

/**
 * The results in groups, in a fixed order, each in the server's rank order: ``[{kind,
 * label, hits}]``. An attribute matched by a column name also gives that column (or, when
 * no bound column carries the words, every bound column) a row in 列.
 */
export function searchGroups(hits, words) {
  const groups = new Map(GROUP_ORDER.map((kind) => [kind, []]));
  const needle = String(words || "").trim().toLowerCase();
  const seen = new Set();
  for (const hit of hits || []) {
    if (groups.has(hit.kind)) groups.get(hit.kind).push(hit);
    if (hit.kind !== "attribute" || !(hit.matched_in || []).includes("column")) continue;
    const places = whereColumns(hit.where);
    const named = places.filter((place) => needle && place.column.toLowerCase().includes(needle));
    for (const place of named.length ? named : places) {
      const key = `${place.table}.${place.column}`;
      if (seen.has(key)) continue;
      seen.add(key);
      groups.get("column").push({ kind: "column", id: key, name: place.column, table: place.table,
        attribute: hit.name, owner: whereOwner(hit.where) });
    }
  }
  return GROUP_ORDER.map((kind) => ({ kind, label: KIND_WORDS[kind], hits: groups.get(kind) }))
    .filter((group) => group.hits.length);
}

/** Where a hit opens: its own page, or the page of the concept it lives on. */
export function hitTarget(hit) {
  if (hit.kind === "concept") return href("concept", hit.id);
  if (hit.kind === "metric") return href("metric", hit.id);
  if (hit.kind === "table") return href("table", hit.id);
  if (hit.kind === "column") return href("table", hit.table, { tab: "columns" });
  const owner = whereOwner(hit.where);
  if (owner && hit.kind === "attribute") return href("concept", owner.id, { tab: "attributes" });
  if (owner) return href("concept", owner.id);
  return null;
}

/** The readable title of a hit (a table's readable name, not its physical one). */
export function hitTitle(hit, names) {
  return hit.kind === "table" ? tableName(names, hit.id) : hit.name;
}

/** The line under a hit's title: what it belongs to. */
export function hitContext(hit, names) {
  const owner = hit.kind === "column" ? hit.owner : whereOwner(hit.where);
  if (hit.kind === "column") {
    return `${tableName(names, hit.table)}${hit.attribute ? `，对应「${hit.attribute}」` : ""}`;
  }
  if (hit.kind === "table") return owner ? `承载「${owner.name}」` : String(hit.where || "").startsWith("报表（") ? "报表" : "";
  if (hit.kind === "metric") return owner ? `在「${owner.name}」上` : "";
  if (hit.kind === "attribute") return owner ? `「${owner.name}」的属性` : "";
  if (hit.kind === "identifier") return owner ? `用来认出「${owner.name}」` : "";
  return "";
}


function hitRow(hit, names) {
  const target = hitTarget(hit);
  const body = [
    h("div", { class: "row-main" },
      h("div", { class: "title" }, hitTitle(hit, names)),
      hit.summary && hit.kind !== "table" ? h("div", { class: "desc" }, hit.summary) : null,
      hit.kind === "table" && hit.summary && hit.summary !== hitTitle(hit, names) ? h("div", { class: "desc" }, hit.summary) : null,
      hitContext(hit, names) ? h("div", { class: "meta muted" }, hitContext(hit, names)) : null),
  ];
  return h("li", {}, target ? h("a", { class: "row-link", href: target }, body) : h("div", { class: "row-link" }, body));
}

function groupSection(group, names) {
  const list = h("ul", { class: "list" }, group.hits.slice(0, GROUP_SHOWN).map((hit) => hitRow(hit, names)));
  const rest = group.hits.length - GROUP_SHOWN;
  const more = rest > 0 ? h("button", { class: "btn small", type: "button" }, `再显示 ${rest} 条`) : null;
  if (more) {
    more.addEventListener("click", () => {
      list.append(...group.hits.slice(GROUP_SHOWN).map((hit) => hitRow(hit, names)));
      more.remove();
    });
  }
  return h("section", { class: "section", "aria-labelledby": `hits-${group.kind}` },
    h("div", { class: "section-head" }, h("h2", { id: `hits-${group.kind}` }, group.label),
      h("span", { class: "aside" }, `${group.hits.length} 条`)),
    h("div", { class: "card" }, list), more ? h("p", { class: "more-line" }, more) : null);
}

/** The words of a search from the address: ``q``, or ``text`` (older links). */
export function searchWords(params) {
  return (params.get("q") || params.get("text") || "").trim();
}

export async function search(_, params) {
  const words = searchWords(params);
  if (!words) {
    return h("div", { class: "v2" }, crumbs("搜索"), pageHead("搜索", null),
      h("div", { class: "card" }, emptyState("在上方的搜索框里输入", "一个业务词、一个列名或者一句问题都可以；按 / 可以直接跳到搜索框。")));
  }
  const [found, names] = await Promise.all([
    answer("/api/search", { text: words, limit: SEARCH_LIMIT }, { notFoundOk: true }),
    tableNameMap().catch(() => new Map())]);
  const groups = searchGroups(found.hits, words);
  const total = groups.reduce((n, group) => n + group.hits.length, 0);
  if (!total) {
    return h("div", { class: "v2" }, crumbs("搜索"), pageHead(`搜索「${words}」`, "没有找到"),
      h("div", { class: "card" }, emptyState(`没有和「${words}」相近的内容`,
        "换个说法试试：用业务上的叫法、表名或列名的一部分；一句话太长时只留关键的名词。",
        h("a", { class: "btn", href: href("ask", null, { q: words }) }, "拿这句话去问数"))));
  }
  return h("div", { class: "v2" }, crumbs("搜索"),
    pageHead(`搜索「${words}」`, `找到 ${total} 条：${groups.map((g) => `${g.label} ${g.hits.length}`).join("，")}`),
    groups.map((group) => groupSection(group, names)));
}

// ------------------------------------------------------------------ the top bar's box

/** A suggestion row: kind, readable title and what it belongs to. */
export function suggestion(hit, names) {
  return { kind: KIND_WORDS[hit.kind] || hit.kind, title: hitTitle(hit, names), sub: hitContext(hit, names),
    target: hitTarget(hit) };
}

/**
 * The suggestions under the top bar's search box: a combobox over a listbox, up to eight
 * hits (the server's rank) and, last, 「查看全部结果」. Arrow keys move, Enter opens the
 * highlighted row (the results page when none is), Escape closes; no blur timers.
 */
export function attachSuggest(form, box, go) {
  const listId = "search-suggest";
  const list = h("ul", { class: "suggest", id: listId, role: "listbox", "aria-label": "搜索建议", hidden: "" });
  form.append(list);
  box.setAttribute("role", "combobox");
  box.setAttribute("aria-autocomplete", "list");
  box.setAttribute("aria-expanded", "false");
  box.setAttribute("aria-controls", listId);
  let rows = [];
  let at = -1;
  let token = 0;
  let typing = null;

  const close = () => {
    list.hidden = true;
    box.setAttribute("aria-expanded", "false");
    box.removeAttribute("aria-activedescendant");
    at = -1;
  };
  const mark = () => {
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === at)));
    if (at >= 0) box.setAttribute("aria-activedescendant", `${listId}-${at}`);
    else box.removeAttribute("aria-activedescendant");
  };
  const open = (target) => {
    close();
    box.value = "";
    go(target);
  };
  const resultsOf = (words) => href("search", null, { q: words });
  const draw = (words, hits, names) => {
    rows = hits.slice(0, SUGGEST_MOST).map((hit) => suggestion(hit, names)).filter((row) => row.target);
    rows.push({ kind: "", title: `查看「${words}」的全部结果`, sub: "含属性、列、标识和码值集", target: resultsOf(words), all: true });
    at = -1;
    list.replaceChildren(...rows.map((row, i) => {
      const li = h("li", { id: `${listId}-${i}`, role: "option", "aria-selected": "false", class: row.all ? "all" : null },
        row.kind ? h("span", { class: "kind" }, row.kind) : null,
        h("span", { class: "name" }, row.title), row.sub ? h("span", { class: "sub" }, row.sub) : null);
      // mousedown, not click: the box keeps its focus, so nothing closes the list first
      li.addEventListener("mousedown", (event) => {
        event.preventDefault();
        open(row.target);
      });
      return li;
    }));
    list.hidden = false;
    box.setAttribute("aria-expanded", "true");
  };
  const ask = async () => {
    const words = box.value.trim();
    const mine = ++token;
    if (!words) {
      close();
      return;
    }
    let hits = [];
    let names = new Map();
    try {
      [hits, names] = await Promise.all([
        answer("/api/search", { text: words, limit: SUGGEST_MOST + 4 }, { notFoundOk: true }).then((b) => b.hits || []),
        tableNameMap().catch(() => new Map())]);
    } catch (error) {
      hits = [];
    }
    if (mine !== token || document.activeElement !== box) return;
    draw(words, hits, names);
  };
  box.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(ask, 150);
  });
  box.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!list.hidden) {
        event.preventDefault();
        close();
      }
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    if (list.hidden) {
      if (box.value.trim()) ask();
      return;
    }
    event.preventDefault();
    const step = event.key === "ArrowDown" ? 1 : -1;
    at = at < 0 && step < 0 ? rows.length - 1 : (at + step + rows.length) % rows.length;
    mark();
  });
  box.addEventListener("blur", close);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const words = box.value.trim();
    if (!words) return;
    open(at >= 0 && rows[at] ? rows[at].target : resultsOf(words));
  });
}
