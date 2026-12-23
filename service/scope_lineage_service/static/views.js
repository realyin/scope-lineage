// The browse views. Each takes the route's id and parameters, fetches the answers it
// shows and returns the nodes to put in <main>. Every catalog string goes in as text.

import { catalogIndex } from "./views/shared.js";
import {
  BINDING_TEXT, CATEGORY_TEXT, GRAIN_SOURCE_TEXT, KIND_TEXT,
  QUESTION_STATUS_TEXT, REP_KIND_TEXT, STATUS_TEXT, TIME_TEXT,
  answer, api, append, badge, breakableName, code, conceptLink, fold, grid, h, href, joined, kv, link, pager,
  section, tableLink, text, word,
} from "./dom.js";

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

// ------------------------------------------------------------------ rebuilt pages
// Rebuilt in the redesign, a module each: 业务全景, 业务域, 概念, 表, 指标.

export { home } from "./views/home.js";
export { domain } from "./views/domain.js";
export { concept } from "./views/concept.js";
export { table } from "./views/table.js";
export { metric } from "./views/metric.js";
export { map, mapRows } from "./views/map.js";
export { metrics, tables } from "./views/lists.js";
export { search } from "./views/search.js";
export {
  aboutChoices, challengeCounts, impactText, progressParts, questions, relatedColumns,
} from "./views/questions.js";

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

// ------------------------------------------------------------------ recently seen (this browser)

const RECENT_KEY = "scope-lineage-recent";

export function rememberIn(list, entry, most = 8) {
  return [entry, ...list.filter((item) => !(item.kind === entry.kind && item.id === entry.id))].slice(0, most);
}

export function remember(kind, id, name) {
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

export function joinsCell(edge) {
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

export function keysCell(edge) {
  if (!edge.keys || edge.keys.length === 0) return "—";
  const parts = edge.keys.map((key) => h("div", {}, code(key.column), " → ",
    key.to.length ? joined(key.to.map((target) => code(target))) : "（没有以它为主键的表）",
    key.to_total > key.to.length ? ` 等 ${key.to_total} 列` : ""));
  if (edge.keys_total > edge.keys.length) parts.push(h("div", { class: "muted" }, `共 ${edge.keys_total} 列`));
  return parts;
}

export function partitionText(item) {
  const columns = item.columns.join("、");
  if (item.reading === "full_copy") return `${columns}：每个分区一份全量，只取一个分区（跨分区相加会重复计数）`;
  if (item.reading === "write_batch") {
    const how = item.period_columns.length ? `按事件时间列 ${item.period_columns.join("、")} 过滤时段`
      : "时段按「取数」写明的日期列过滤";
    return `${columns}：写入批次，不是事件日期，${how}`;
  }
  return `${columns}：目录没记录每个分区是不是一份全量，按「取数」读`;
}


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

export function columnDetail(column, unit) {
  const catalog = column.catalog || {};
  const sem = column.semantics || {};
  const values = (catalog.code_sets || []).map((set) => h("div", {}, code(set.code_set), "：",
    set.values.map((v) => `${v.value}${v.meaning ? `=${v.meaning}` : v.kind === "label" ? "" : "=含义待确认"}${v.unconfirmed ? "（待确认）" : ""}`).join("、")));
  return kv([
    ["目录定义", catalog.definition],
    // the words the context pack prints, with its mark when the material does not give it
    ["单位", unit && unit.text ? unit.text : catalog.unit],
    ["目录码值", values.length ? values : null],
    ["取值写法", catalog.free_text ? "人工随意填写，不能当精确的筛选条件" : null],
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

export const SUMMARY_LABELS = [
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
export const ENUM_WORDS = {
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
export const RULE_KIND_TEXT = { filter: "过滤", join: "关联", dedup: "去重", derive: "派生", union: "合并", other: "其他" };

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

export function countOf(item) {
  return Array.isArray(item) ? `（${item.length}）` : "";
}

export function summaryValue(key, item, marks) {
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
    : "直接按这几列关联它会放大行数；SQL 关联前已按这几列去重的不受影响";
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

export function rowValue(row) {
  const pairs = Object.entries(row).filter(([name]) => name !== "observed").map(([name, inner]) =>
    [VALUE_LABELS[name] || name, name === "unique" ? rowUniqueText(row) : value(inner, name)]);
  if (row.observed && row.grain_source !== "observed") pairs.push(["观测", observedRowText(row.observed)]);
  return kv(pairs);
}

/** Any JSON value as text, lists and key/value pairs; nothing is markup. ``key`` names
 * the field the value is in, for its enum words. */
export function value(item, key) {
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

// width classes of the table view's columns (app.css): the readable name wraps (its physical
// name under it breaks at "." and "_"), short columns never wrap, counts align right
export const TABLE_LIST_CLASSES = ["col-title", "short", "short", "short", "num", "num"];

// ------------------------------------------------------------------ questions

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
export const CHOICE_KINDS = ["answer", "partial"];
export const MAX_TEXT = 1000;
export const MAX_NAME = 60;
export const NAME_KEY = "scope-lineage-service.answers.by";
export const EXPORT_FILE = "semantic-confirmations.json";
const ANSWER_KEYS = ["answer", "answered_by", "answered_on"];

/** The status filter's choices: 已搁置 only when the server takes the page's answers. */
export function statusChoices(answersOn, current) {
  const choices = [["open", "待确认"], ["answered", "已回答"]];
  if (answersOn) choices.push(["unwritten", "已答未写回"], ["written", "已写回"], ["set_aside", "已搁置"]);
  choices.push(["all", "全部"]);
  const words = { unwritten: "已答未写回", written: "已写回", set_aside: "已搁置" };
  if (current && !choices.some(([value]) => value === current)) choices.push([current, words[current] || current]);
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
export function normalised(value) {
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
export const ROW_TARGET = "summary.row";

/** The target of a structured form: ``summary.row`` or ``column:<c>.<slot>``. */
export function targetOf(mode, column) {
  return mode === "row" ? ROW_TARGET : `column:${column}.${mode}`;
}

export function columnTarget(target) {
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
