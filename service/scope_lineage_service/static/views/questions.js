// 待确认问题: the answering workbench. Four status tabs (counts from the server's facets),
// filters and an order written into the address; the questions on the left (a listbox the
// arrow keys move through), the chosen one on the right: its context, how the document
// writes it now, its platform queries and the answer form. An answered question keeps its
// place until the tab or the page is reloaded. The export dialog, the answers that did not
// match and the doubts raised in 问数 sit below.
//
// What a card sends and what it shows are the pure functions of ../views.js (tested there);
// this module draws and posts.

import {
  QUESTION_STATUS_TEXT, answer, api, append, badge, emptyState, errorState, failureText, h, href, kv, skeleton,
  text, word,
} from "../dom.js";
import {
  CHOICE_KINDS, EXPORT_FILE, MAX_CODE, MAX_NAME, MAX_TEXT, NAME_KEY, RECORD_KINDS, ROW_TARGET,
  STRUCTURED_MODES, answerBody, againBody, cardState, columnChoices, columnTarget, draftText,
  evidenceAnswerBody, evidenceText, formProblem, landsText, listed, normalised, observationBody,
  recordText, readOnlyReason, slotOf, structuredBody, structuredProblem, structuredValue, targetOf, value,
  withdrawBody, writeBackCommand,
} from "../views.js";
import { listPager } from "./lists.js";
import {
  catalogGraph, conceptChip, copyable, crumbs, domainsById, pageHead, tableName, tableNameMap,
} from "./shared.js";

export const BOARD_PAGE = 50;
export const TABS = [["open", "未答"], ["unwritten", "已答未写回"], ["written", "已写回"], ["set_aside", "搁置"]];
export const ABOUT_WORDS = { column: "某一列", rule: "一条规则", summary: "整张表", other: "其他" };
export const SOURCE_WORDS = { semantics: "表语义", pending: "待确认的定义" };
export const BOARD_SORTS = [["impact", "影响大的在前"], ["table", "按表"], ["default", "按文档里的顺序"]];
const NOTE_KINDS = new Set(["partial", "deferred", "redirect"]);

// ------------------------------------------------------------------ pure parts

/** The board's state read from the address. An old status (``answered``, ``all``) or an
 * unknown one opens 未答. */
export function readBoardState(params) {
  const status = params.get("status");
  const page = Number.parseInt(params.get("page") || "1", 10);
  return {
    status: TABS.some(([key]) => key === status) ? status : "open",
    domain: [...new Set(params.getAll("domain").filter(Boolean))],
    concept: [...new Set(params.getAll("concept").filter(Boolean))],
    source: params.get("source") || "", about: params.get("about") || "", table: params.get("table") || "",
    text: (params.get("text") || "").trim(),
    sort: BOARD_SORTS.some(([key]) => key === params.get("sort")) ? params.get("sort") : "impact",
    page: Number.isFinite(page) && page > 1 ? page : 1,
    focus: params.get("focus") || "",
  };
}

/** The address parameters of a board state (defaults left out). */
export function boardParams(state) {
  return {
    status: state.status, domain: state.domain, concept: state.concept, source: state.source || null,
    about: state.about || null, table: state.table || null, text: state.text || null,
    sort: state.sort === "impact" ? null : state.sort, page: state.page > 1 ? state.page : null,
    focus: state.focus || null,
  };
}

/** ``/api/questions``'s parameters for the board's page. */
export function boardRequest(state, limit = BOARD_PAGE) {
  return {
    status: state.status, domain: state.domain, concept: state.concept, source: state.source || null,
    about: state.about || null, table: state.table || null, text: state.text || null, sort: state.sort,
    queue: 1, facets: 1, offset: (state.page - 1) * limit, limit,
  };
}

/** What a pending item is: a word the asker uses for a catalog object (``gap_type: term``,
 * for the owner to add to the catalog's terms) or a missing definition. */
export function pendingWord(item) {
  return item.gap_type === "term" ? "待确认的说法" : "待确认的定义";
}

/** One key per question across both sources (it goes into the address as ``focus``). */
export function itemKey(item) {
  return item.source === "pending" ? `pending:${item.missing}` : `${item.table}#${item.id}`;
}

/** Which tab a question belongs in now: 搁置, 已答未写回 (the page's answer), 已写回 (the
 * document's answer) or 未答 (a note leaves it open). */
export function progressOf(item) {
  if (item.status === "set_aside") return "set_aside";
  if (item.written === false) return "unwritten";
  if (item.status === "answered") return "written";
  return "open";
}

/** What hangs on a question, in words: 「影响 2 个指标、3 张下游表」. */
export function impactWords(impact) {
  const parts = [];
  if (impact && impact.metrics) parts.push(`${impact.metrics} 个指标`);
  if (impact && impact.downstream) parts.push(`${impact.downstream} 张下游表`);
  if (impact && impact.key) parts.push("粒度或标识列");
  return parts.length ? `影响 ${parts.join("、")}` : "影响范围小";
}

/** The three numbers of the 影响 order, each said, never one score (the older board's). */
export function impactText(impact) {
  return `指标 ${impact.metrics} · 下游表 ${impact.downstream} · 粒度/标识列 ${impact.key ? "是" : "否"}`;
}

/** The notice after a 409: who changed the question, when the server's item says so. */
export function conflictText(fresh) {
  const by = fresh && ((fresh.record && fresh.record.by) || (fresh.page && fresh.page.by) || fresh.answered_by);
  return by ? `这题刚被 ${by} 改过，已显示最新内容。`
    : "这题在你看到之后变了（问题被改写，或别人刚回答过），已显示最新内容。";
}

const ABOUT_TEXT = { column: "列", rule: "规则", summary: "摘要", other: "其他" };

export function aboutChoices(queue) {
  const counts = (queue && queue.about) || {};
  return [["", "全部类型"], ...Object.entries(ABOUT_TEXT).map(([key, label]) =>
    [key, counts[key] !== undefined ? `${label}（${counts[key]}）` : label])];
}

const PROGRESS = [["open", "未答"], ["unwritten", "已答未写回"], ["written", "已写回"], ["set_aside", "搁置"]];

/** The progress bar's parts: [{key, label, count, percent}] in a fixed order. */
export function progressParts(progress) {
  const total = PROGRESS.reduce((sum, [key]) => sum + (progress[key] || 0), 0);
  return PROGRESS.map(([key, label]) => ({ key, label, count: progress[key] || 0,
    percent: total ? Math.round(((progress[key] || 0) * 1000) / total) / 10 : 0 }));
}

/** Columns of the same table whose name shares a word (split on _) with a question's column. */
export function relatedColumns(written, others, most = 6) {
  const words = new Set(written.flatMap((c) => String(c.name || c.column || "").toLowerCase().split("_").filter((w) => w.length > 2)));
  return others.map((c) => String(c.name || c.column || ""))
    .filter((name) => name.toLowerCase().split("_").some((w) => words.has(w))).slice(0, most);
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

/** The reply command of a pending definition (the page does not write the pending file). */
export function pendingReplyCommand(missing) {
  return `scope-lineage catalog pending reply <待确认文件> --missing "${missing}" --reply "<一句话>" ` +
    "--status answered --by <你的名字>";
}

// ------------------------------------------------------------------ requests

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
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
      credentials: "same-origin",
    });
  } catch (error) {
    // nothing answered: status 0, said like a server error so every form shows it and
    // lets the reader try again
    return { status: 0, body: { error: { kind: "unreachable", message: failureText(error) } } };
  }
  let body = null;
  try {
    body = await response.json();
  } catch (error) {
    body = null;
  }
  return { status: response.status, body };
}

const STALE = "这条问题在你看到之后变了（问题被改写，或别人刚回答过），已重新载入，请再看一遍。";

// 409: the question changed since the page read it; 404: it left the document. Either way the
// page reads it again (reloadCard says which).
function errorText(status, body) {
  if (status === 409 || (status === 404 && body && body.error && body.error.kind === "not_found")) return STALE;
  if (status === 403) return "这个服务不收页面上的回答（别的机器也能连上它）。";
  return body && body.error ? body.error.message : `请求失败（HTTP ${status}）`;
}

// ------------------------------------------------------------------ the page

export async function questions(_, params) {
  const state = readBoardState(params);
  const [board, domains, graph, names] = await Promise.all([
    answer("/api/questions", boardRequest(state)),
    domainsById().catch(() => new Map()),
    catalogGraph().catch(() => ({ nodes: [] })),
    tableNameMap().catch(() => new Map()),
  ]);
  const conceptCls = new Map((graph.nodes || []).map((node) => [node.id,
    node.domain && domains.has(node.domain.id) ? domains.get(node.domain.id).cls : "dx"]));
  const name = h("input", { class: "input", type: "text", value: rememberedName(), maxlength: String(MAX_NAME),
    placeholder: "你的名字", "aria-label": "回答人" });
  name.addEventListener("change", () => rememberName(normalised(name.value)));

  const context = {
    state, board, items: board.items.slice(), answers: board.answers || null,
    writable: Boolean(board.answers && board.answers.writable), name, names, domains, conceptCls,
    selected: null, notice: null,
    list: h("ul", { class: "q-list", role: "listbox", "aria-label": "问题列表", tabindex: "0" }),
    listBox: null, detail: h("section", { class: "card q-detail", "aria-label": "选中的问题" }),
    tabs: h("div", { class: "seg q-tabs", role: "tablist", "aria-label": "按进度看" }),
    filters: h("div", { class: "q-filters" }),
    exportButton: h("button", { class: "btn", type: "button" }, "导出确认文件"),
    countsLine: h("p", { class: "muted q-counts" }),
    hint: h("div", {}),
    bottom: h("div", { class: "q-bottom" }),
  };
  context.listBox = h("div", { class: "card q-list-box" }, context.list, h("div", { class: "q-pager" }));
  context.exportButton.addEventListener("click", () => showExport(context));
  wireList(context);
  drawToolbar(context);
  drawHead(context);
  drawItems(context);
  drawBottom(context);

  return h("div", { class: "v2 q-page" },
    crumbs("待确认问题"),
    pageHead("待确认问题", "整理目录时从 SQL 和注释里定不下来的事。在这里回答，导出确认文件后写回表语义文档。",
      [context.writable ? h("label", { class: "who" }, "回答人", name) : null, context.exportButton]),
    h("div", { class: "q-toolbar" }, context.tabs, context.filters),
    context.countsLine, context.hint,
    h("div", { class: "q-work" }, context.listBox, context.detail),
    context.bottom);
}

function setAddress(context) {
  window.history.replaceState(null, "", href("questions", null, boardParams(context.state)));
}

/** Load the list again for the state (a tab, a filter or a page changed). */
async function reloadList(context, { select = "first" } = {}) {
  const mine = (context.loading || 0) + 1;
  context.loading = mine;
  context.list.replaceChildren(h("li", { class: "q-loading" }, skeleton(6)));
  context.detail.replaceChildren(skeleton(8));
  let board;
  try {
    board = await answer("/api/questions", boardRequest(context.state));
  } catch (error) {
    if (context.loading !== mine) return;
    context.list.replaceChildren(h("li", {}, errorState(error, () => reloadList(context, { select }))));
    context.detail.replaceChildren();
    return;
  }
  if (context.loading !== mine) return;
  context.board = board;
  context.items = board.items.slice();
  context.answers = board.answers || null;
  context.writable = Boolean(board.answers && board.answers.writable);
  if (select === "last" && context.items.length) context.state.focus = itemKey(context.items[context.items.length - 1]);
  else if (select === "first") context.state.focus = context.items.length ? itemKey(context.items[0]) : "";
  drawToolbar(context);
  drawHead(context);
  drawItems(context);
  drawBottom(context);
}

function change(context, patch) {
  Object.assign(context.state, patch, { page: 1, focus: "" });
  setAddress(context);
  reloadList(context);
}

// ------------------------------------------------------------------ toolbar and head

function drawToolbar(context) {
  const { state, board } = context;
  const facets = board.facets || {};
  const counts = facets.status || (board.queue && board.queue.progress) || {};
  context.tabs.replaceChildren(...TABS.map(([key, label]) => {
    const button = h("button", { type: "button", role: "tab", "aria-selected": String(key === state.status),
      "aria-pressed": String(key === state.status), tabindex: key === state.status ? "0" : "-1" },
    label, h("span", { class: "n" }, String(counts[key] || 0)));
    button.addEventListener("click", () => { if (key !== state.status) change(context, { status: key }); });
    button.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const at = TABS.findIndex(([k]) => k === state.status);
      const next = TABS[(at + step + TABS.length) % TABS.length][0];
      // the tabs are drawn again once the list has loaded: focus the new one then
      context.focusTab = true;
      change(context, { status: next });
    });
    return button;
  }));
  if (context.focusTab) {
    context.focusTab = false;
    const on = context.tabs.querySelector('[aria-selected="true"]');
    if (on) on.focus();
  }
  const counted = (key, value) => {
    const n = (facets[key] || {})[value];
    return n === undefined ? "" : `（${n}）`;
  };
  const select = (label, current, options, onPick) => {
    const box = h("select", { class: "input select", "aria-label": label },
      options.map(([value, words]) => h("option", { value }, words)));
    box.value = current;
    if (box.value !== current) box.value = "";
    box.addEventListener("change", () => onPick(box.value));
    return box;
  };
  const domainOptions = [["", "全部业务域"], ...[...context.domains.values()].map((d) => [d.id, `${d.name}${counted("domain", d.id)}`])];
  const conceptOptions = [["", "全部概念"], ...(board.concepts || []).map((c) => [c.id, `${c.name}（${c.count}）`])];
  for (const id of state.concept) if (!conceptOptions.some(([v]) => v === id)) conceptOptions.push([id, id]);
  const tableOptions = [["", "全部表"], ...[...context.names.entries()].sort((a, b) => a[1].localeCompare(b[1], "zh"))];
  if (state.table && !tableOptions.some(([v]) => v === state.table)) tableOptions.push([state.table, tableName(context.names, state.table)]);
  const search = h("input", { class: "input", type: "search", value: state.text, placeholder: "在问题里找",
    "aria-label": "在问题里找" });
  let typing = null;
  search.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(() => change(context, { text: search.value.trim() }), 300);
  });
  const hadFocus = context.filters.contains(document.activeElement) && document.activeElement.type === "search";
  context.filters.replaceChildren(
    select("业务域", state.domain[0] || "", domainOptions, (v) => change(context, { domain: v ? [v] : [] })),
    select("来源", state.source, [["", "全部来源"], ...Object.entries(SOURCE_WORDS).map(([k, l]) => [k, `${l}${counted("source", k)}`])],
      (v) => change(context, { source: v })),
    select("问的是", state.about, [["", "问什么都看"], ...Object.entries(ABOUT_WORDS).map(([k, l]) => [k, `${l}${counted("about", k)}`])],
      (v) => change(context, { about: v })),
    select("概念", state.concept[0] || "", conceptOptions, (v) => change(context, { concept: v ? [v] : [] })),
    select("表", state.table, tableOptions, (v) => change(context, { table: v })),
    select("排序", state.sort, BOARD_SORTS, (v) => change(context, { sort: v })),
    search);
  if (hadFocus) {
    search.focus();
    search.setSelectionRange(search.value.length, search.value.length);
  }
}

function drawHead(context) {
  const { board, answers } = context;
  const exported = answers ? answers.exported || 0 : 0;
  const observed = answers && answers.observations ? answers.observations.effective || 0 : 0;
  const total = exported + observed;
  context.exportButton.disabled = !answers;
  context.exportButton.textContent = total ? `导出确认文件（${total} 条）` : "导出确认文件";
  context.exportButton.className = total ? "btn primary" : "btn";
  const counts = board.counts || {};
  context.countsLine.textContent = `表语义 ${counts.semantics || 0} 条，待确认的定义 ${counts.pending || 0} 项，` +
    `目录里没有的 ${counts.not_in_catalog || 0} 项。三个入口：这里是目录自己提出的；负责人的回答在各题里；问数里读答案的人提的疑问在页面最下面。`;
  const notes = [];
  if (!board.checked.semantics) notes.push("服务启动时没有给表语义目录（--semantics），这里没有表语义里的问题。");
  if (!board.checked.pending) notes.push("服务启动时没有给待确认文件（--pending），这里只列表语义里的问题。");
  const readOnly = board.checked.semantics ? readOnlyReason(answers) : null;
  context.readOnly = readOnly;
  context.hint.replaceChildren(...[
    ...notes.map((note) => h("p", { class: "hint-line" }, note)),
    readOnly ? h("div", { class: "notice-inline", role: "note" }, h("strong", {}, "只能看，不能回答"), " ", readOnly) : null,
  ].filter(Boolean));
}

// ------------------------------------------------------------------ the list

function wireList(context) {
  context.list.addEventListener("keydown", (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1, Home: -Infinity, End: Infinity }[event.key];
    if (step === undefined) return;
    event.preventDefault();
    const at = context.items.findIndex((item) => itemKey(item) === context.state.focus);
    const to = step === -Infinity ? 0 : step === Infinity ? context.items.length - 1 : at + step;
    selectAt(context, to);
  });
}

/** Choose the question at ``index`` of the page; past either end the next page opens. */
function selectAt(context, index) {
  const { state, board } = context;
  if (index >= context.items.length) {
    if (board.offset + board.items.length < board.total) {
      state.page += 1;
      setAddress(context);
      reloadList(context, { select: "first" });
    }
    return;
  }
  if (index < 0) {
    if (state.page > 1) {
      state.page -= 1;
      setAddress(context);
      reloadList(context, { select: "last" });
    }
    return;
  }
  state.focus = itemKey(context.items[index]);
  setAddress(context);
  markSelected(context);
  drawDetail(context);
  // a question chosen from far down the last one's form starts at its top
  const top = context.detail.getBoundingClientRect().top;
  const bar = document.querySelector(".top");
  const below = bar ? bar.getBoundingClientRect().bottom + 12 : 72;
  if (top < below) window.scrollBy(0, top - below);
}

function rowFor(item, index, context) {
  const now = progressOf(item);
  const moved = now !== context.state.status;
  // plain labels: a list option holds no links of its own (the detail links the concepts)
  const concepts = (item.concepts || []).slice(0, 2).map((c) => h("span",
    { class: `chip ${context.conceptCls.get(c.id) || "dx"}` }, h("span", { class: "dot", "aria-hidden": "true" }), c.name || c.id));
  const marks = [];
  if (item.source === "pending") marks.push(h("span", { class: "badge plain" }, pendingWord(item)));
  if (!item.in_catalog) marks.push(h("span", { class: "badge warn" }, "目录里没有"));
  if (item.page && NOTE_KINDS.has(item.page.kind) && now === "open") {
    marks.push(h("span", { class: "badge warn" }, word({ partial: "部分回答", deferred: "暂时确认不了", redirect: "已转问" }, item.page.kind)));
  }
  if (moved) marks.push(h("span", { class: now === "unwritten" ? "badge ok" : "badge" }, TABS.find(([k]) => k === now)[1]));
  const li = h("li", { id: `q-row-${index}`, role: "option", class: moved ? "done" : null, "aria-selected": "false" },
    h("div", { class: "q-text" }, item.text || item.missing || ""),
    h("div", { class: "q-meta" }, concepts,
      item.table ? h("span", { class: "q-table" }, tableName(context.names, item.table)) : null,
      item.impact ? h("span", { class: "q-impact" }, impactWords(item.impact)) : null,
      marks));
  li.addEventListener("click", () => selectAt(context, index));
  return li;
}

function drawItems(context) {
  const { state, board } = context;
  const pager = context.listBox.querySelector(".q-pager");
  if (!context.items.length) {
    const open = state.status === "open";
    context.list.replaceChildren(h("li", { class: "q-empty" }, emptyState(
      open ? "这里没有未答的问题" : "这一栏是空的",
      open ? "换个业务域或去掉筛选看看；答过的问题在「已答未写回」里，导出后写回文档。"
        : "回答问题后会出现在这里。")));
    pager.replaceChildren();
    context.detail.replaceChildren(emptyState("没有选中的问题", "左边的列表里有问题时，点一个就会在这里显示。"));
    context.list.removeAttribute("aria-activedescendant");
    return;
  }
  if (!context.items.some((item) => itemKey(item) === state.focus)) state.focus = itemKey(context.items[0]);
  context.list.replaceChildren(...context.items.map((item, i) => rowFor(item, i, context)));
  pager.replaceChildren(...[listPager(board, (page) => {
    state.page = page;
    setAddress(context);
    reloadList(context);
  })].filter(Boolean));
  markSelected(context);
  drawDetail(context);
}

function markSelected(context) {
  const at = context.items.findIndex((item) => itemKey(item) === context.state.focus);
  [...context.list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === at)));
  if (at < 0) return;
  context.list.setAttribute("aria-activedescendant", `q-row-${at}`);
  const row = context.list.children[at];
  // scroll the list's own box, never the page
  const box = context.list;
  if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop - 4;
  else if (row.offsetTop + row.offsetHeight > box.scrollTop + box.clientHeight) {
    box.scrollTop = row.offsetTop + row.offsetHeight - box.clientHeight + 4;
  }
}

/** Put a question's fresh item in place of the old one (its row keeps its place). */
function replaceItem(context, fresh) {
  const key = itemKey(fresh);
  const at = context.items.findIndex((item) => itemKey(item) === key);
  if (at < 0) return;
  context.items[at] = fresh;
  context.list.children[at].replaceWith(rowFor(fresh, at, context));
  markSelected(context);
}

// ------------------------------------------------------------------ the detail

function selectedItem(context) {
  return context.items.find((item) => itemKey(item) === context.state.focus) || null;
}

function drawDetail(context) {
  const item = selectedItem(context);
  if (!item) {
    context.detail.replaceChildren(emptyState("没有选中的问题", ""));
    return;
  }
  const notice = context.notice;
  context.notice = null;
  drawCard(context.detail, item, context, notice);
}

function positionBar(context, item) {
  const at = context.items.findIndex((found) => itemKey(found) === itemKey(item));
  const { board } = context;
  const number = board.offset + at + 1;
  const prev = h("button", { class: "btn small", type: "button", disabled: number <= 1 || null }, "上一个");
  const next = h("button", { class: "btn small", type: "button", disabled: number >= board.total || null }, "下一个");
  prev.addEventListener("click", () => selectAt(context, at - 1));
  next.addEventListener("click", () => selectAt(context, at + 1));
  return h("div", { class: "q-head" }, h("span", { class: "muted" }, `第 ${number} / ${board.total} 个`),
    h("div", { class: "q-nav" }, prev, next));
}

function nextAfter(context, item) {
  const at = context.items.findIndex((found) => itemKey(found) === itemKey(item));
  return () => selectAt(context, at + 1);
}

/** The detail of a question (``card`` is the detail panel; the platform-query flow redraws
 * through ``reloadCard``). */
function drawCard(card, item, context, notice) {
  const parts = [positionBar(context, item)];
  if (notice) parts.push(h("p", { class: "notice-inline", role: "status" }, notice));
  if (item.source !== "semantics") {
    parts.push(...pendingDetail(item, context));
    card.replaceChildren(...parts);
    return;
  }
  const state = cardState(item);
  if (state.unmatched) {
    const jump = h("button", { class: "link", type: "button" }, "看「没对上的回答」");
    jump.addEventListener("click", () => {
      const fold = document.getElementById("q-unmatched");
      if (fold) {
        fold.open = true;
        fold.scrollIntoView({ block: "start" });
      }
    });
    parts.push(h("p", { class: "notice-inline" }, "页面上留的「", recordText(state.record), "」没对上现在的文档，没有生效。", jump));
  }
  const related = item.related || { metrics: [], downstream: [], key_columns: [] };
  const metrics = related.metrics || [];
  parts.push(
    h("p", { class: "q-question" }, item.text),
    h("dl", { class: "kv q-ctx" },
      h("dt", {}, "表"), h("dd", {}, h("a", { href: href("table", item.table) }, tableName(context.names, item.table))),
      h("dt", {}, "概念"), h("dd", { class: "chips" }, item.concepts.length
        ? item.concepts.map((c) => conceptChip(c, context.conceptCls.get(c.id))) : "—"),
      h("dt", {}, "问的是"), h("dd", {}, ABOUT_WORDS[item.about_kind] || "其他",
        item.columns.length ? [h("span", { class: "muted" }, "："), item.columns.map((c) =>
          [h("code", { class: "col-tag" }, c.column), c.bound ? null : h("span", { class: "muted" }, "（目录未绑定）")])] : null),
      h("dt", {}, "影响"), h("dd", {}, item.impact ? impactWords(item.impact) : "—",
        metrics.length ? h("div", { class: "muted q-metrics" }, "指标：", metrics.slice(0, 6).map((m, i) =>
          [i ? "、" : "", h("a", { href: href("metric", m.id) }, m.name)]), metrics.length > 6 ? ` 等 ${metrics.length} 个` : "") : null),
      h("dt", {}, "进度"), h("dd", {}, progressBadge(item))),
    nowWritten(item, context));
  if (item.probes && item.probes.length) parts.push(probesPart(card, item, context));
  const observed = ((context.answers && context.answers.observations && context.answers.observations.records) || [])
    .filter((record) => record.table === item.table && record.question === item.id);
  if (observed.length) {
    parts.push(h("section", { class: "q-section" }, h("h3", {}, `已确认、未写回的观测（${observed.length}）`),
      observed.map((record) => observationCard(record, context))));
  }
  parts.push(answerPart(card, item, context));
  parts.push(h("details", { class: "tech" }, h("summary", {}, "技术信息"),
    h("dl", { class: "kv" }, h("dt", {}, "表"), h("dd", {}, copyable(item.table)),
      h("dt", {}, "问题编号"), h("dd", {}, copyable(item.id)))));
  card.replaceChildren(...parts);
}

function progressBadge(item) {
  const now = progressOf(item);
  const tone = { open: "warn", unwritten: "ok", written: "ok", set_aside: "" }[now];
  return h("span", { class: tone ? `badge ${tone}` : "badge" }, TABS.find(([k]) => k === now)[1]);
}

/** 文档里现在怎么写: the question's columns as the table's document writes them, the
 * same table's related columns, the downstream tables and whether a grain column is asked. */
function nowWritten(item, context) {
  const box = h("section", { class: "q-section q-now" }, h("h3", {}, "文档里现在怎么写"), skeleton(3));
  const fill = async () => {
    box.replaceChildren(h("h3", {}, "文档里现在怎么写"), skeleton(3));
    let semantics;
    try {
      // a table with no document answers 404 (null here); a failed request is not "nothing
      // written" and says so, with a retry
      semantics = await answer("/api/semantics", { table: item.table }, { notFoundOk: true });
    } catch (error) {
      box.replaceChildren(h("h3", {}, "文档里现在怎么写"), errorState(error, fill));
      return;
    }
    const doc = semantics && semantics.document;
    const wanted = new Set((item.columns || []).map((c) => String(c.column).toLowerCase()));
    const columnName = (c) => String(c.name || c.column || "").toLowerCase();
    const written = doc && doc.columns ? doc.columns.filter((c) => wanted.has(columnName(c))) : [];
    const others = doc && doc.columns ? doc.columns.filter((c) => !wanted.has(columnName(c))) : [];
    const sameTable = relatedColumns(written, others);
    const related = item.related || { downstream: [], key_columns: [] };
    const body = [];
    if (written.length) {
      body.push(...written.map((c) => h("div", { class: "col-now" }, h("code", { class: "col-tag" }, c.name || c.column),
        kv([["含义", c.meaning], ["取值方式", c.derivation], ["空值", c.null_meaning], ["注意", c.watch], ["单位", c.unit]]
          .map(([k, v]) => [k, v ? value(v) : null])))));
    } else {
      body.push(h("p", { class: "muted" }, item.columns.length ? "表语义里还没有这几列的写法。"
        : doc ? "这个问题不是问某一列；整张表怎么写在表页的「概览」里。" : "这张表没有表语义文档。"));
    }
    const facts = [];
    if (sameTable.length) facts.push(["同表相关列", sameTable.map((c, i) => [i ? "、" : "", h("code", {}, c)])]);
    if ((related.downstream || []).length) {
      facts.push(["下游表", related.downstream.map((t, i) => [i ? "、" : "", h("a", { href: href("table", t) }, tableName(context.names, t))])]);
    }
    if ((related.key_columns || []).length) facts.push(["粒度或标识列", related.key_columns.map((c, i) => [i ? "、" : "", h("code", {}, c)])]);
    if (facts.length) body.push(kv(facts));
    box.replaceChildren(h("h3", {}, "文档里现在怎么写"), ...body);
  };
  fill();
  return box;
}

function pendingDetail(item, context) {
  const dates = item.dates.first === item.dates.last ? item.dates.first : `${item.dates.first} 至 ${item.dates.last}`;
  const where = [...item.columns.map((c) => h("code", {}, c)), ...item.tables.filter((t) =>
    !item.columns.some((c) => c.startsWith(t + "."))).map((t) => h("a", { href: href("table", t) }, tableName(context.names, t)))];
  const list = (items, render) => h("ul", { class: "plain" }, items.map((one) => h("li", {}, render(one))));
  return [
    h("div", { class: "q-badges" }, h("span", { class: "badge plain" }, "待确认的定义"),
      item.in_catalog ? null : h("span", { class: "badge warn" }, "目录里没有"),
      h("span", { class: "badge" }, `问到 ${item.hits} 次`)),
    h("p", { class: "q-question" }, item.missing),
    kv([
      ["问到它的问题", item.questions.length ? list(item.questions, (q) => q) : null],
      ["业务词", item.terms.length ? item.terms.join("、") : null],
      ["涉及", where.length ? where.map((x, i) => [i ? "、" : "", x]) : null],
      ["概念", item.concepts.length ? h("span", { class: "chips" }, item.concepts.map((c) => conceptChip(c, context.conceptCls.get(c.id)))) : null],
      ["提议的定义", item.proposed.length ? list(item.proposed, (p) => p) : null],
      ["记录日期", `${dates}（待确认文件第 ${item.lines.join("、")} 行）`],
      ["表语义已记录的问题", item.recorded_questions && item.recorded_questions.length
        ? list(item.recorded_questions, (q) => [h("a", { href: href("table", q.table) }, tableName(context.names, q.table)),
          `（${q.status === "set_aside" ? "已搁置" : word(QUESTION_STATUS_TEXT, q.status)}）`, text(q.text)]) : null],
      ["目录现在有同名对象", item.catalog_objects.length ? list(item.catalog_objects, (o) => objectLink(o, context)) : null],
      ["负责人的回复", item.reply ? [`${word(PENDING_REPLY_TEXT, item.reply.status)}：${item.reply.reply}`,
        h("span", { class: "muted" }, `（${[item.reply.by, item.reply.date].filter(Boolean).join("，")}）`)] : null],
    ]),
    h("section", { class: "q-section" }, h("h3", {}, "怎么回复"),
      h("p", { class: "muted" }, "待确认的定义在命令行里回复，页面不改待确认文件。在装有目录的机器上运行："),
      copyable(pendingReplyCommand(item.missing))),
  ];
}

/** ``catalog pending reply`` statuses (``render.catalog_pending.REPLY_STATUSES``). */
const PENDING_REPLY_TEXT = { answered: "已答复", resolved: "已解决", rejected: "不予定义" };

function objectLink(found, context) {
  if (found.kind === "concept") return h("a", { href: href("concept", found.id) }, found.name);
  if (found.kind === "metric") return h("a", { href: href("metric", found.id) }, found.name);
  if (found.kind === "table") return h("a", { href: href("table", found.id) }, tableName(context.names, found.id));
  return [found.name, " ", h("span", { class: "tech mono" }, found.id)];
}

// ------------------------------------------------------------------ the answer area

function readOnlyBox(context, titled = true) {
  return h("section", { class: titled ? "q-section q-readonly" : "q-readonly" }, titled ? h("h3", {}, "回答") : null,
    h("p", {}, context.readOnly || "这个服务不收页面上的回答。"),
    h("details", { class: "how" }, h("summary", {}, "怎么开启"),
      h("p", { class: "muted" }, "启动服务时给回答文件，回答就存在那个文件里，导出后再写回文档："),
      copyable("scope-lineage-service http <ontology.json> --semantics <文档目录> --answers <回答文件>"),
      h("p", { class: "muted" }, "别的机器也能连上这个服务时（--host 不是本机，或给了 --allow-host），还要加 --answers-allow-remote；回答文件读不了时，修好或移走它再刷新页面。")));
}

/** What a question's answer area shows, by its state: the form; a note above the form; an
 * answer with 修改 / 撤回; or, read-only, the reason and how to turn answering on. */
function answerPart(card, item, context) {
  const state = cardState(item);
  const live = state.record && !state.unmatched;
  const next = nextAfter(context, item);
  const reload = (notice, advance) => reloadCard(card, item, context, notice).then(() => {
    if (advance && !notice) next();
  });
  const done = h("section", { class: "q-section q-answer" });
  const form = (kinds, preset, cancel, heading) => answerForm({
    kinds, preset, context, structured: item, heading,
    submit: (typed) => answerBody(item, typed),
    // a new answer moves on to the next question; an edit stays to show the change
    done: (notice) => reload(notice, !cancel),
    skip: preset ? null : next,
    cancel,
  });
  const withdraw = h("button", { class: "btn", type: "button" }, "撤回");
  withdraw.addEventListener("click", async () => {
    withdraw.disabled = true;
    const { status, body } = await postJson("/api/answers/withdraw", withdrawBody(item.table, item.id, state.record));
    reload(status === 200 ? null : errorText(status, body), false);
  });
  const by = (who, date) => h("span", { class: "muted" }, `（${[who, date].filter(Boolean).join("，") || "未署名"}）`);

  if (!context.writable) {
    if (state.mode === "answered" || live) {
      done.append(h("h3", {}, "回答"), h("p", {}, live ? recordText(state.record) : item.answer,
        live ? by(state.record.by, state.record.date) : by(item.answered_by, item.answered_on)));
      return h("div", {}, done, readOnlyBox(context, false));
    }
    return readOnlyBox(context);
  }
  const edit = (kinds, preset, heading) => {
    const box = form(kinds, preset, () => reload(null, false), heading);
    done.replaceWith(box);
  };
  const kinds = state.canNote ? RECORD_KINDS : RECORD_KINDS.slice(0, 1);
  if (state.mode === "note" && live) {
    const change = h("button", { class: "btn", type: "button" }, "修改备注");
    change.addEventListener("click", () => {
      const box = form(kinds, state.record, () => reload(null, false), "修改备注");
      note.replaceWith(box);
    });
    const note = h("section", { class: "q-section q-note" },
      h("div", {}, h("span", { class: "badge warn" }, word({ partial: "部分回答", deferred: "暂时确认不了", redirect: "已转问" }, item.page.kind)),
        h("span", { class: "muted" }, " 留在未答问题上的备注，不导出、不写回")),
      h("p", {}, recordText(state.record), by(state.record.by, state.record.date)),
      h("div", { class: "q-actions" }, change, withdraw));
    return h("div", {}, note, form(RECORD_KINDS, null, null, "正式回答"));
  }
  if (live) {
    const aside = state.mode === "set_aside";
    const change = h("button", { class: "btn", type: "button" }, "修改");
    change.addEventListener("click", () => edit(kinds, state.record, "修改回答"));
    done.append(h("div", { class: "q-answer-head" },
      h("span", { class: aside ? "badge" : "badge ok" }, aside ? "已搁置" : "已答，未写回"),
      h("span", { class: "muted" }, aside ? "问题有误或不适用：不导出" : "导出确认文件后写回文档")),
    h("p", { class: "q-answer-text" }, recordText(state.record), by(state.record.by, state.record.date)),
    h("div", { class: "q-actions" }, change, withdraw));
    return done;
  }
  if (state.mode === "answered") {
    const change = h("button", { class: "btn", type: "button" }, "修改回答");
    change.addEventListener("click", () => edit(RECORD_KINDS.slice(0, 1), null, "修改回答"));
    done.append(h("div", { class: "q-answer-head" }, h("span", { class: "badge ok" }, "已写回"),
      h("span", { class: "muted" }, "文档里已经有这个回答")),
    h("p", { class: "q-answer-text" }, item.answer, by(item.answered_by, item.answered_on)),
    h("div", { class: "q-actions" }, change));
    return done;
  }
  return form(kinds, null, null, "回答");
}

/** The form: the shape (一句话 / 行粒度 / 列含义 / 码值), the text, the conclusion, 是/否
 * and who to ask; 「提交并看下一个」 and 「先跳过」 (or 取消 when changing an answer). */
function answerForm({ kinds, preset, context, submit, done, cancel, skip, structured, heading }) {
  const kind = h("select", { class: "input select", "aria-label": "结论" }, kinds.map(([value, label]) =>
    h("option", { value, selected: preset && preset.kind === value ? "" : null }, label)));
  const textBox = h("textarea", { class: "input area", rows: "3", maxlength: String(MAX_TEXT), placeholder: "写在一行里",
    "aria-label": "回答内容" });
  textBox.value = preset && !preset.target ? (preset.kind === "answer" ? preset.answer : preset.reason) || ""
    : preset && preset.target ? preset.answer || "" : "";
  const choice = h("select", { class: "input select", "aria-label": "是或否" },
    h("option", { value: "" }, "不标是否"), h("option", { value: "yes" }, "是"), h("option", { value: "no" }, "否"));
  choice.value = preset && preset.choice ? preset.choice : "";
  const to = h("input", { class: "input", type: "text", maxlength: String(MAX_NAME), placeholder: "该问谁（名字）",
    "aria-label": "该问谁" });
  to.value = preset && preset.to ? preset.to : "";
  const message = h("span", { class: "q-msg", role: "status" });
  const send = h("button", { class: "btn primary", type: "submit" }, cancel ? "提交" : "提交并看下一个");
  const conclusion = h("div", { class: "q-row" }, h("span", { class: "lbl" }, "结论"), kind, choice, to);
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
      conclusion.hidden = !plain;
      if (!plain) kind.value = "answer";
      choice.hidden = !plain || !CHOICE_KINDS.includes(kind.value);
      to.hidden = !plain || kind.value !== "redirect";
      textBox.placeholder = plain ? "回答，写在一行里" : "补充说明（可不填），写在一行里";
    };
    shape.onChange();
  }
  const form = h("form", { class: "answer-form q-section q-compose" },
    heading ? h("h3", {}, heading) : null,
    shape ? shape.node : null, textBox, conclusion,
    h("div", { class: "q-actions" }, send,
      skip ? h("button", { class: "btn", type: "button", onclick: skip }, "先跳过") : null,
      cancel ? h("button", { class: "btn", type: "button", onclick: cancel }, "取消") : null, message));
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
      message.textContent = problem.startsWith("先填回答人") ? "先在右上角填上你的名字，回答会记在你名下。" : problem;
      if (problem.startsWith("先填回答人")) context.name.focus();
      return;
    }
    rememberName(normalised(context.name.value));
    send.disabled = true;
    message.textContent = "正在提交……";
    const { status, body } = await postJson("/api/answers", submit(typed));
    if (status === 201) {
      done(null);
    } else if (status === 409 || status === 404) {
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
  const modeSelect = h("select", { class: "input select", "aria-label": "回答形式" }, STRUCTURED_MODES.map(([value, label]) =>
    h("option", { value, selected: value === presetMode ? "" : null }, label)));
  const unique = h("select", { class: "input select", "aria-label": "是否唯一" },
    h("option", { value: "" }, "是否唯一"), h("option", { value: "yes" }, "是：每行唯一"), h("option", { value: "no" }, "否：不唯一"));
  const columns = h("input", { class: "input", type: "text", placeholder: "粒度列，用逗号分开，最多 8 个", "aria-label": "粒度列" });
  const column = h("select", { class: "input select", "aria-label": "列" });
  const meaning = h("input", { class: "input wide", type: "text", maxlength: String(MAX_TEXT), placeholder: "这一列实际是什么", "aria-label": "列含义" });
  const codes = h("div", { class: "answer-codes" });
  const addCode = (row) => {
    const code = h("input", { class: "input", type: "text", maxlength: String(MAX_CODE), placeholder: "码值", "aria-label": "码值" });
    const means = h("input", { class: "input", type: "text", maxlength: String(MAX_TEXT), placeholder: "含义", "aria-label": "码值含义" });
    code.value = row ? row.value : "";
    means.value = row ? row.meaning : "";
    codes.append(h("div", { class: "q-row" }, code, means));
  };
  if (presetMode === "row") {
    unique.value = preset.value.unique;
    columns.value = preset.value.grain_columns.join(", ");
  } else if (presetMode === "meaning") {
    meaning.value = preset.value;
  }
  for (const row of presetMode === "code_values" ? preset.value : [null]) addCode(row);
  const more = h("button", { class: "btn small", type: "button", onclick: () => addCode(null) }, "加一行");
  const rowPart = h("div", { class: "q-row" }, unique, columns);
  const columnPart = h("div", { class: "q-row" }, h("span", { class: "lbl" }, "列"), column);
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
  shape.node = h("div", { class: "q-shape" }, h("div", { class: "q-row" }, h("span", { class: "lbl" }, "形式"), modeSelect),
    rowPart, columnPart, meaning, codesPart);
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
    message.textContent = problem.startsWith("先填回答人") ? "先在右上角填上你的名字，回答会记在你名下。" : problem;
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
  } else if (status === 409 || status === 404) {
    done(errorText(status, body));
  } else {
    send.disabled = false;
    message.textContent = errorText(status, body);
  }
}

// ------------------------------------------------------------------ reloads

/**
 * Load the question again (after an answer, or when the server says it changed): its row
 * keeps its place in the list with its new state, the board's counts and bottom are read
 * again, and the detail is drawn with ``notice`` (a 409 says who changed it).
 */
async function reloadCard(card, item, context, notice) {
  let fresh = null;
  try {
    const board = await answer("/api/questions", {
      table: item.table, status: "all", source: "semantics", limit: 200,
    });
    fresh = board.items.find((found) => found.id === item.id) || null;
  } catch (error) {
    card.prepend(h("p", { class: "notice-inline", role: "status" }, failureText(error)));
    return;
  }
  if (!fresh) {
    const at = context.items.findIndex((found) => itemKey(found) === itemKey(item));
    if (at >= 0) context.items.splice(at, 1);
    context.notice = "这条问题已经不在文档里了（文档被改写过），已从列表里拿掉。";
    context.list.replaceChildren(...context.items.map((one, i) => rowFor(one, i, context)));
    if (context.items.length) context.state.focus = itemKey(context.items[Math.min(at, context.items.length - 1)]);
    setAddress(context);
    await refreshPage(context);
    return;
  }
  replaceItem(context, fresh);
  context.notice = notice === STALE ? conflictText(fresh) : notice;
  await refreshPage(context);
}

/** Read the board again with the page's own filter: the tab counts, the export button, the
 * bottom (answers that did not match, observations) and the rows still on the page, which
 * keep their places; then draw the chosen question again. */
async function refreshPage(context) {
  let board;
  try {
    board = await answer("/api/questions", boardRequest(context.state));
  } catch (error) {
    context.detail.prepend(h("p", { class: "notice-inline", role: "status" }, failureText(error)));
    return;
  }
  context.board = { ...board, items: context.board.items, offset: context.board.offset, total: context.board.total };
  context.answers = board.answers || null;
  context.writable = Boolean(board.answers && board.answers.writable);
  const fresh = new Map(board.items.map((item) => [itemKey(item), item]));
  context.items = context.items.map((item) => fresh.get(itemKey(item)) || item);
  context.list.replaceChildren(...context.items.map((item, i) => rowFor(item, i, context)));
  markSelected(context);
  drawToolbar(context);
  drawHead(context);
  drawBottom(context);
  drawDetail(context);
}

// ------------------------------------------------------------------ platform queries

/** The queries of a question: the SQL to copy, how to read it, and a paste box. */
function probesPart(card, item, context) {
  const box = h("section", { class: "q-section probe-box" });
  box.append(h("h3", {}, `平台查询（${item.probes.length}）`),
    h("p", { class: "muted" }, "复制 SQL 到平台执行（占位符由执行人替换），把结果 JSON 原样贴回；工具不执行任何查询。"));
  for (const probe of item.probes) box.append(probeBlock(card, item, probe, context));
  return box;
}

function probeBlock(card, item, probe, context) {
  const block = h("div", { class: "probe" });
  const sql = h("pre", { class: "sql" }, probe.sql || "");
  const copy = h("button", { class: "btn small", type: "button", onclick: async () => {
    try {
      await navigator.clipboard.writeText(probe.sql || "");
      copy.textContent = "已复制";
    } catch (error) {
      copy.textContent = "复制不了，请手动选中";
    }
  } }, "复制 SQL");
  append(block, [
    h("div", { class: "q-badges" }, h("span", { class: probe.lands ? "badge" : "badge warn" }, landsText(probe.lands)),
      probe.stale ? h("span", { class: "badge warn" }, "问题已改写，查询可能过时") : null,
      h("span", { class: "tech mono" }, probe.id)),
    h("p", {}, text(probe.ask)),
    probe.sql ? [sql, h("div", { class: "q-actions" }, copy)] : null,
    probe.how_to_read ? h("p", { class: "muted" }, `读法：${probe.how_to_read}`) : null,
    probe.note ? h("p", { class: "muted" }, probe.note) : null,
  ]);
  if (context.writable && probe.sql) block.append(pasteForm(card, item, probe, context));
  return block;
}

function pasteForm(card, item, probe, context) {
  const area = h("textarea", { class: "input area", rows: "4", placeholder: "把这条查询的结果 JSON 原样贴在这里", "aria-label": "查询结果" });
  const preview = h("button", { class: "btn", type: "button" }, "生成草稿");
  const out = h("div", { role: "status" });
  const form = h("div", { class: "answer-form" }, area, h("div", { class: "q-actions" }, preview), out);
  preview.addEventListener("click", async () => {
    const pasted = area.value;
    preview.disabled = true;
    out.replaceChildren(h("span", { class: "muted" }, "正在读……"));
    const { status, body } = await postJson("/api/probe-results/draft", { probe: probe.id, pasted });
    preview.disabled = false;
    if (status !== 200) {
      out.replaceChildren(h("p", { class: "notice-inline" }, errorText(status, body)));
      return;
    }
    if (body.refused) {
      out.replaceChildren(h("p", { class: "notice-inline" }, `出不了${probe.lands ? "草稿" : "依据"}：${body.refused}`));
      return;
    }
    out.replaceChildren(...(body.draft ? draftConfirm(card, item, probe, pasted, body, context)
      : evidenceForm(card, item, probe, pasted, body, context)));
  });
  return form;
}

function draftConfirm(card, item, probe, pasted, drafted, context) {
  const message = h("span", { class: "q-msg", role: "status" });
  const confirm = h("button", { class: "btn primary", type: "button" }, "确认，作为观测提交");
  confirm.addEventListener("click", async () => {
    if (!normalised(context.name.value)) {
      message.textContent = "先在右上角填上你的名字。";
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
      reloadCard(card, item, context, "贴的结果或查询文件在预览之后变了，已重新载入，请再贴一遍。");
    } else {
      confirm.disabled = false;
      message.textContent = errorText(status, body);
    }
  });
  return [h("div", { class: "draft" }, h("p", {}, h("strong", {}, "草稿（还没保存）"), " ", draftText(drafted.draft)),
    h("p", { class: "muted" }, evidenceText(drafted.draft.evidence))),
  h("div", { class: "q-actions" }, confirm, message)];
}

function evidenceForm(card, item, probe, pasted, drafted, context) {
  const textBox = h("textarea", { class: "input area", rows: "2", maxlength: String(MAX_TEXT), placeholder: "凭这条结果写一句回答，写在一行里" });
  const message = h("span", { class: "q-msg", role: "status" });
  const send = h("button", { class: "btn primary", type: "button" }, "以此为依据回答");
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
    textBox, h("div", { class: "q-actions" }, send, message)];
}

function observationCard(record, context) {
  const card = h("div", { class: "observed" });
  const draw = (notice) => {
    const parts = [
      h("p", {}, draftText(record)),
      h("p", { class: "muted" }, `${record.by} 于 ${record.date} 确认；`, evidenceText(record.evidence)),
    ];
    if (context.writable) {
      parts.push(h("div", { class: "q-actions" }, h("button", { class: "btn small", type: "button", onclick: async (event) => {
        event.target.disabled = true;
        const { status, body } = await postJson("/api/observations/withdraw", { seen: record });
        if (status === 200) await refreshPage(context);
        else draw(errorText(status, body));
      } }, "撤回观测")));
    }
    if (notice) parts.push(h("p", { class: "notice-inline", role: "status" }, notice));
    card.replaceChildren(...parts);
  };
  draw(null);
  return card;
}

// ------------------------------------------------------------------ export

async function showExport(context) {
  const answers = context.answers || {};
  const observed = answers.observations || null;
  const exported = answers.exported || 0;
  const observedCount = observed ? observed.effective || 0 : 0;
  const summary = h("div", {}, skeleton(2));
  const dialog = h("dialog", { class: "v2 card dialog", "aria-labelledby": "export-title" },
    h("h2", { id: "export-title" }, "导出确认文件"),
    (answers.export_notes || []).length ? h("div", { class: "notice-inline" }, h("strong", {}, "导出前请看"),
      h("ul", {}, answers.export_notes.map((note) => h("li", {}, note)))) : null,
    h("h3", {}, `要写回的：${exported} 条回答${observedCount ? `、${observedCount} 条观测` : ""}`),
    summary,
    h("h3", {}, "怎么写回"),
    h("ol", { class: "steps" },
      h("li", {}, "下载确认文件。"),
      h("li", {}, "在装有目录的机器上运行下面这条命令，把回答写回表语义文档：", copyable(writeBackCommand())),
      h("li", {}, "写回之后，这些问题会移到「已写回」，服务下一次读到文档时自动删去这些回答的记录。")),
    h("div", { class: "q-actions" },
      exported || observedCount ? h("a", { class: "btn primary", href: "/api/answers/export", download: EXPORT_FILE }, "下载确认文件")
        : h("span", { class: "muted" }, "还没有可以导出的回答（备注不写回文档）。"),
      h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, "关闭")));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  // each document's answers and observations, and the digest the write-back checks
  const perTable = new Map();
  const add = (table, key) => {
    const entry = perTable.get(table) || { answers: 0, observations: 0 };
    entry[key] += 1;
    perTable.set(table, entry);
  };
  try {
    let offset = 0;
    for (;;) {
      const page = await answer("/api/questions", { status: "unwritten", source: "semantics", offset, limit: 200 });
      for (const item of page.items) add(item.table, "answers");
      offset += page.items.length;
      if (!page.items.length || offset >= page.total) break;
    }
  } catch (error) {
    summary.replaceChildren(h("p", { class: "muted" }, failureText(error)));
    return;
  }
  for (const record of (observed && observed.records) || []) add(record.table, "observations");
  const digests = answers.digests || {};
  summary.replaceChildren(perTable.size ? h("ul", { class: "plain export-tables" }, [...perTable].map(([table, n]) => h("li", {},
    h("a", { href: href("table", table) }, tableName(context.names, table)), "：",
    [n.answers ? `${n.answers} 条回答` : null, n.observations ? `${n.observations} 条观测` : null].filter(Boolean).join("、"),
    digests[table] ? h("span", { class: "tech mono" }, ` 摘要 ${String(digests[table]).slice(0, 12)}…`) : null)))
    : h("p", { class: "muted" }, "没有。"));
}

// ------------------------------------------------------------------ the bottom

function drawBottom(context) {
  const { answers, board } = context;
  const folds = [];
  const unmatched = (answers && answers.unmatched) || [];
  if (answers) {
    folds.push(h("details", { class: "card fold", id: "q-unmatched" },
      h("summary", {}, `没对上的回答（${unmatched.length}）`),
      unmatched.length ? h("div", { class: "fold-body" }, unmatched.map((entry) => unmatchedCard(entry, context)))
        : h("p", { class: "muted fold-body" }, "没有：页面上留的回答和备注都对得上现在的文档。")));
    const lost = (answers.observations && answers.observations.unmatched) || [];
    if (lost.length) {
      folds.push(h("details", { class: "card fold" }, h("summary", {}, `没对上的观测（${lost.length}）`),
        h("ul", { class: "plain fold-body" }, lost.map((entry) => h("li", {},
          h("a", { href: href("table", entry.table) }, tableName(context.names, entry.table)),
          `（问题 ${entry.question}）：${entry.message}；`, draftText(entry.record))))));
    }
    if (answers.problem) folds.unshift(h("p", { class: "notice-inline" }, answers.problem));
  }
  if (board.problems && board.problems.length) {
    folds.push(h("details", { class: "card fold" }, h("summary", {}, `待确认文件里读不了的行（${board.problems.length}）`),
      h("ul", { class: "plain fold-body" }, board.problems.map((p) => h("li", {}, `第 ${p.line} 行：${p.message}`)))));
  }
  const challenged = h("div", {});
  folds.push(challenged);
  context.bottom.replaceChildren(...folds);
  fillChallenged(challenged);
}

function unmatchedCard(entry, context) {
  const card = h("div", { class: "unmatched" });
  const now = entry.now;
  const held = now === null || now === undefined ? "（表或问题已经不在了）"
    : [`问题：${text(now.text)}`, now.status === "answered"
      ? `；回答：${text(now.answer)}（${[now.answered_by, now.answered_on].filter(Boolean).join("，") || "未署名"}）`
      : "；还没回答"];
  const record = entry.record;
  const draw = (notice) => {
    const actions = h("div", { class: "q-actions" });
    const parts = [
      h("div", {}, h("span", { class: "badge warn" }, entry.message || entry.reason)),
      kv([
        ["表", h("a", { href: href("table", entry.table) }, tableName(context.names, entry.table))],
        ["当时的问题", record.asked],
        ["页面上留的", [recordText(record), h("span", { class: "muted" }, `（${record.by}，${record.date}）`)]],
        ["文档现在", held],
      ]),
    ];
    if (context.writable) {
      actions.append(h("button", { class: "btn", type: "button", onclick: async (event) => {
        event.target.disabled = true;
        const { status, body } = await postJson("/api/answers/withdraw",
          withdrawBody(entry.table, entry.question, record));
        if (status === 200) await refreshPage(context);
        else draw(errorText(status, body));
      } }, "删除"));
      if (now) {
        actions.append(h("button", { class: "btn", type: "button", onclick: () => {
          const canNote = now.status !== "answered";
          actions.replaceWith(answerForm({
            kinds: canNote ? RECORD_KINDS : RECORD_KINDS.slice(0, 1), preset: record, context,
            submit: (form) => againBody(entry, form),
            done: async (message) => {
              await refreshPage(context);
              if (message) context.bottom.prepend(h("p", { class: "notice-inline", role: "status" }, message));
            },
            cancel: () => draw(null),
          }));
        } }, "按现在的问题重新回答"));
      }
      parts.push(actions);
    }
    if (notice) parts.push(h("p", { class: "notice-inline", role: "status" }, notice));
    card.replaceChildren(...parts);
  };
  draw(null);
  return card;
}

/** 问数里被质疑的目录内容: the checklist answers from the ask page, by catalog item (W3);
 * shown only when the server lists /api/ask/challenged and answers it. */
async function fillChallenged(box) {
  if (!(await listed("/api/ask/challenged"))) return;
  const { status, body } = await api("/api/ask/challenged").catch(() => ({ status: 0 }));
  if (status !== 200 || !body) return;
  box.replaceChildren(h("details", { class: "card fold" }, h("summary", {}, `问数里的疑问（${body.total}）`),
    h("div", { class: "fold-body" },
      h("p", { class: "muted" }, "读答案的人在问数页「请帮忙核对」里留下的。「不清楚」也记着；这里只汇总，不改目录，处理仍走上面的待确认与写回。"),
      body.items.length ? h("ul", { class: "plain challenged-list" }, body.items.map((item) => h("li", {},
        h("strong", {}, text(item.name || "（没有名字的条目）")),
        item.table ? h("span", { class: "muted" }, ` · ${item.table}${item.question ? ` · ${item.question}` : ""}`) : null,
        " ", badge(challengeCounts(item.counts) || "—"),
        item.ref ? h("span", { class: "tech mono" }, ` ${item.ref}`) : null,
        h("ul", {}, item.entries.map((entry) => h("li", {},
          h("a", { href: `#/ask/${encodeURIComponent(entry.conversation)}` }, `「${text(entry.question_asked)}」第 ${entry.turn} 轮`),
          " ", VERDICT_TEXT[entry.verdict] || entry.verdict, entry.note ? `：${text(entry.note)}` : "",
          CATALOG_STATE[entry.catalog] ? [" ", badge(CATALOG_STATE[entry.catalog], "warn")] : null,
          entry.catalog === "changed" && entry.text_now ? h("div", { class: "muted" }, `原文：${text(entry.text)}；现在：${text(entry.text_now)}`) : null))))))
        : h("p", { class: "muted" }, "还没有。"))));
}

