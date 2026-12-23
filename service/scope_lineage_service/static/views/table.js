// 表: what one row is and how to take it, the columns with what each means and what it is
// bound to, how the table joins, its rules, how it is made, and its open questions. Two
// special tables: one only the table-semantics documents know (not in the catalog yet), and
// a dictionary table that holds code values instead of a concept.

import { BINDING_TEXT, answer, emptyState, failureText, h, href } from "../dom.js";
import {
  ENUM_WORDS, RULE_KIND_TEXT, SUMMARY_LABELS, codeTexts, columnDetail, columnHaystack, countOf,
  inputSlotMarks, observedInputText, observedValuesText, ownersMap, pageMarks, partitionText, remember,
  slotMarks, summaryValue, value,
} from "../views.js";
import {
  RULE_KIND_WORDS, TABLE_KIND_WORDS, clamped, copyable, crumbs, detailActions, domainsById,
  factCard, lastSegment, railCard, statusBadge, tableName, tableNameMap, tabs, techCard, timeWord,
} from "./shared.js";
import { checkWhenText, grainCheckText, joinCheckLines, valuesCheckText } from "../checks.js";

const BOUND = new Set(["attribute", "identifier", "foreign_identifier", "foreign_attribute"]);
// width classes (app.css): the name never wraps; the meaning and the binding (with the
// lineage under it) share the rest
export const COLUMN_CLASSES = ["col-name", "col-prose", "col-bind", "short"];
export const COLUMN_KINDS = [["all", "全部"], ["bound", "已绑定"], ["unbound", "未绑定"], ["technical", "技术列"]];
const REFRESH_WORDS = { daily: "每天", hourly: "每小时", weekly: "每周", monthly: "每月" };
// read when used: views.js imports this module before its own constants exist
const roleWord = (role) => ENUM_WORDS.role[role] || role;
const SOURCE_NOTE = "源表：这份语料里没有解析到写入它的任务，没有上游与加工过程；它的事实来自元数据和读它的表。";

/**
 * The columns of the 列 tab: the catalog's bound columns in their order, each with its
 * table-semantics column, then the columns only the document has. ``kind`` is bound,
 * unbound (unmapped, or not in the catalog) or technical. A report's columns that no
 * representation binds carry what the report says of them (``reported``).
 */
export function mergedColumns(catalogColumns, semanticsColumns, report, timeColumns) {
  const semantics = new Map((semanticsColumns || []).map((c) => [c.column, c]));
  const out = (catalogColumns || []).map((c) => ({ name: c.column, catalog: c, semantics: semantics.get(c.column) || null,
    kind: c.to === "technical" ? "technical" : BOUND.has(c.to) ? "bound" : "unbound" }));
  const seen = new Set(out.map((c) => c.name));
  for (const c of semanticsColumns || []) {
    if (seen.has(c.column)) continue;
    out.push({ name: c.column, catalog: null, semantics: c, kind: c.category === "technical" ? "technical" : "unbound" });
  }
  for (const [name, [reported, kind]] of reportColumnTexts(report, timeColumns)) {
    const at = out.find((c) => c.name.toLowerCase() === name.toLowerCase());
    if (!at) out.push({ name, catalog: null, semantics: null, kind, reported });
    else if (!at.catalog) Object.assign(at, { reported, kind });
  }
  return out;
}

/** ``{column: [what a report says of it, its kind]}``: the period, the pinned columns, the
 * dimensions and the measures; one mapped to a concept or a metric is bound. */
export function reportColumnTexts(report, timeColumns) {
  const says = new Map();
  if (!report) return says;
  for (const c of timeColumns || []) says.set(c.column, ["报表的期次", "unbound"]);
  for (const view of report.views) {
    for (const column of Object.keys(view.fix || {})) says.set(column, ["报表视角：要先固定成一个值", "unbound"]);
    for (const d of view.dimensions) says.set(d.column, [`报表维度${d.concept ? ` · ${d.concept.name}` : ""}`, d.concept ? "bound" : "unbound"]);
    for (const row of [...view.additive_rows, ...view.other_rows]) {
      if (!says.has(row.column)) says.set(row.column, ["报表的行：混着明细和合计", "unbound"]);
    }
  }
  for (const m of report.measures) says.set(m.column, [`报表度量 · ${m.metric ? m.metric.name : "没有对应的指标"}`, m.metric ? "bound" : "unbound"]);
  return says;
}

/** The positions of the merged columns a filter keeps: in ``kind`` (all keeps every one)
 * and with ``needle`` in the column's words (catalog and semantics, case ignored). */
export function keptColumns(columns, needle, kind, units) {
  const wanted = String(needle || "").trim().toLowerCase();
  const kept = [];
  columns.forEach((c, index) => {
    if (kind && kind !== "all" && c.kind !== kind) return;
    if (wanted) {
      const hay = [c.name, c.reported || "", c.catalog ? columnHaystack(c.catalog, units ? units.get(c.name) : null) : "",
        c.semantics ? [c.semantics.meaning, c.semantics.derivation].filter(Boolean).join("\n") : ""].join("\n").toLowerCase();
      if (!hay.includes(wanted)) return;
    }
    kept.push(index);
  });
  return kept;
}

function boundTo(column, unit) {
  if (!column) return h("span", { class: "muted" }, "目录里没有这一列");
  const parts = [BINDING_TEXT[column.to] || column.to];
  if (column.ref_name) parts.push(` · ${column.ref_name}`);
  if (column.concept) parts.push(" · ", h("a", { href: href("concept", column.concept.id) }, column.concept.name));
  if (column.via) parts.push(` · 经由 ${column.via}`);
  if (column.self_reference) parts.push(" · 自关联");
  if (unit && unit.text) parts.push(h("div", { class: "muted small" }, `单位：${unit.text}`));
  return parts;
}

function semanticsDetail(c) {
  const pairs = [
    ["类别", c.category ? ENUM_WORDS.category[c.category] || c.category : null],
    ["口径", c.derivation],
    ["码值", c.code_values && c.code_values.length ? c.code_values.map((v) => `${v.value}=${v.meaning || "含义待确认"}`).join("、") : null],
    ["为空", c.null_meaning],
    ["观测取值", c.observed_values ? observedValuesText(c) : null],
  ].filter(([, v]) => v);
  return pairs.length ? h("dl", { class: "kv" }, pairs.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))
    : h("span", { class: "muted" }, "没有更多信息。");
}

function columnsTab(table, columns, units, marks) {
  let kind = "all";
  const body = h("tbody", {});
  const shown = h("span", { class: "muted" });
  const search = h("input", { class: "input", type: "search", placeholder: "列名、含义、指向的属性、码值、口径",
    "aria-label": "筛选列" });
  const rows = columns.map((c) => {
    const unit = units.get(c.name);
    const meaning = (c.semantics && c.semantics.meaning) || null;
    const codes = c.catalog ? codeTexts(c.catalog) : [];
    const mark = slotMarks(marks, c.name);
    const button = h("button", { type: "button", class: "btn small", "aria-expanded": "false" }, "详情");
    const row = h("tr", {},
      h("td", { class: "col-name" }, h("span", { class: "mono" }, c.name),
        mark ? h("div", {}, h("span", { class: "badge warn" }, `未写回：${mark}`)) : null),
      h("td", { class: COLUMN_CLASSES[1] }, meaning || h("span", { class: "muted" }, "表语义没写"),
        codes.length ? h("div", { class: "muted small" }, `码值：${codes.join("；")}`) : null,
        c.catalog && c.catalog.derivation ? h("div", { class: "muted small" }, `口径：${c.catalog.derivation}`) : null,
        ((c.catalog && c.catalog.observed && c.catalog.observed.code_values) || []).map((s) => h("div", { class: "muted small" },
          `数据核对取值：${valuesCheckText(s)}（${checkWhenText(s)}）`))),
      h("td", { class: COLUMN_CLASSES[2] }, c.reported || boundTo(c.catalog, unit),
        c.catalog && c.catalog.evidence && c.catalog.evidence.expression
          ? h("div", { class: "lineage mono small", title: c.catalog.evidence.expression }, `血缘 ${c.catalog.evidence.expression}`) : null),
      h("td", { class: COLUMN_CLASSES[3] }, button));
    let detail = null;
    button.addEventListener("click", async () => {
      if (detail) {
        detail.remove();
        detail = null;
        button.textContent = "详情";
        button.setAttribute("aria-expanded", "false");
        return;
      }
      const cell = h("td", { colspan: "4" }, h("span", { class: "muted" }, "正在加载……"));
      detail = h("tr", { class: "column-detail" }, cell);
      row.after(detail);
      button.textContent = "收起";
      button.setAttribute("aria-expanded", "true");
      if (!c.catalog) {
        cell.replaceChildren(semanticsDetail(c.semantics || {}));
        return;
      }
      try {
        const pack = await answer("/api/context", { column: `${table}.${c.name}` }, { notFoundOk: true });
        const found = (pack.columns || [])[0];
        cell.replaceChildren(found ? columnDetail(found, unit) : semanticsDetail(c.semantics || {}));
      } catch (error) {
        cell.replaceChildren(h("span", { class: "error" }, `取不到这一列的详情：${failureText(error)}`));
      }
    });
    body.append(row);
    return { row, detail: () => detail };
  });
  const counts = Object.fromEntries(COLUMN_KINDS.map(([key]) => [key,
    key === "all" ? columns.length : columns.filter((c) => c.kind === key).length]));
  const seg = h("div", { class: "seg", role: "group", "aria-label": "按绑定筛选" });
  const apply = () => {
    const kept = new Set(keptColumns(columns, search.value, kind, units));
    rows.forEach(({ row, detail }, index) => {
      row.hidden = !kept.has(index);
      const open = detail();
      if (open) open.hidden = row.hidden;
    });
    shown.textContent = `${kept.size} / ${columns.length} 列`;
  };
  for (const [key, label] of COLUMN_KINDS) {
    if (key !== "all" && !counts[key]) continue;
    const button = h("button", { type: "button", "aria-pressed": String(key === kind) }, `${label} ${counts[key]}`);
    button.addEventListener("click", () => {
      kind = key;
      for (const b of seg.children) b.setAttribute("aria-pressed", String(b === button));
      apply();
    });
    seg.append(button);
  }
  search.addEventListener("input", apply);
  apply();
  return [h("div", { class: "toolbar" }, search, seg, shown),
    h("div", { class: "card table-card" }, h("div", { class: "table-wrap" }, h("table", { class: "table columns-table" },
      h("thead", {}, h("tr", {}, ["列", "含义", "绑定与血缘", ""].map((name, i) =>
        h("th", { scope: "col", class: COLUMN_CLASSES[i] }, name)))), body)))];
}

function joinsTab(entry, names) {
  const holder = entry.concept ? entry.concept.name : null;
  return h("div", { class: "card" }, h("ul", { class: "list" }, entry.joins.map((join) => h("li", { class: "row-link" },
    h("div", { class: "row-main" },
      h("div", { class: "title" }, h("span", { class: "mono" }, join.column), " 是",
        join.concept ? [h("a", { href: href("concept", join.concept.id) }, join.concept.name), "的"] : "",
        join.identifier ? join.identifier.name : "标识"),
      h("div", { class: "line" }, join.to.length ? ["可以关联到 ", join.to.map((t, i) => [i ? "、" : "",
        h("a", { href: href("table", t.table) }, tableName(names, t.table)), " 的 ", h("span", { class: "mono" }, t.column)])]
        : h("span", { class: "muted" }, "目录里没有以这个标识为主键的表")),
      joinCheckLines(join.observed, holder).map((line) => h("div", { class: "line" }, `数据核对：${line}`)),
      join.seen.length ? h("details", { class: "rel-more" }, h("summary", {}, "加工 SQL 里见过的关联"),
        join.seen.map((s) => h("div", { class: "rel-one" },
          h("div", { class: "rel-card" }, `${s.where === "inside_producing_task" ? "产出任务内部" : "目录表之间"} ${s.count} 次`),
          h("ul", { class: "plain mono small" }, s.on.map((on) => h("li", {}, on)))))) : null)))));
}

function rulesTab(constraints, doc) {
  const out = [];
  if (constraints.length) {
    out.push(h("div", { class: "card" }, h("ul", { class: "list" }, constraints.map((c) => h("li", { class: "row-link" },
      h("div", { class: "row-main" }, h("div", {}, c.expression || "（没写表达式）"),
        h("div", { class: "meta" }, h("span", { class: "kind-tag" }, RULE_KIND_WORDS[c.kind] || c.kind),
          c.on && typeof c.on === "object" ? h("a", { class: "muted", href: href("concept", c.on.id) }, c.on.name) : null)),
      h("span", { class: "end" }, c.strength === "hard" ? "必须遵守" : c.strength === "soft" ? "经验规则" : ""))))));
  }
  if (doc && (doc.rules || []).length) {
    out.push(h("h3", { class: "sub-head" }, `加工 SQL 里的规则（${doc.rules.length}）`),
      h("div", { class: "card" }, h("ul", { class: "list" }, doc.rules.map((rule) => h("li", { class: "row-link" },
        h("div", { class: "row-main" }, h("div", {}, rule.text || ""),
          h("div", { class: "meta" }, h("span", { class: "kind-tag" }, RULE_KIND_TEXT[rule.kind] || rule.kind || "规则"),
            h("span", { class: "muted" }, rule.id || "")),
          rule.sql ? h("details", { class: "rel-more" }, h("summary", {}, "SQL"), h("pre", { class: "mono small" }, rule.sql)) : null))))));
  }
  return out;
}

function madeTab(doc, marks, names) {
  const summary = doc.summary || {};
  const out = [];
  const tasks = doc.tasks || (doc.task ? [doc.task] : []);
  if (doc.kind === "source") out.push(h("div", { class: "card pad muted" }, SOURCE_NOTE));
  if (tasks.length) out.push(h("div", { class: "card pad" }, h("h3", {}, "产出任务"), tasks.map((task) => h("div", {}, value(task)))));
  if ((doc.steps || []).length) {
    out.push(h("div", { class: "card pad" }, h("h3", {}, "加工步骤"), h("ol", { class: "steps" }, doc.steps.map((step) => h("li", {}, String(step))))));
  }
  if ((summary.upstream || []).length) {
    out.push(h("div", { class: "card pad" }, h("h3", {}, "用到的上游表"), h("ul", { class: "plain" }, summary.upstream.map((u) => h("li", {},
      u.table ? h("a", { href: href("table", u.table) }, tableName(names, u.table)) : null,
      u.role ? h("span", { class: "kind-tag" }, roleWord(u.role)) : null,
      u.provides ? h("div", { class: "muted small" }, u.provides) : null)))));
  }
  if ((doc.observed_inputs || []).length) {
    out.push(h("div", { class: "card pad" }, h("h3", {}, "上游观测"), h("ul", { class: "plain" }, doc.observed_inputs.map((o) => h("li", {},
      h("a", { href: href("table", o.table) }, tableName(names, o.table)), h("div", { class: "muted small" }, observedInputText(o)))))));
  }
  const pendingInputs = inputSlotMarks(marks);
  if (pendingInputs.length) {
    out.push(h("p", {}, h("span", { class: "badge warn" }, "观测未写回"), " 上游 ",
      pendingInputs.map((t, i) => [i ? "、" : "", h("a", { href: href("table", t) }, tableName(names, t))]),
      "：页面上已确认，导出确认文件、写回后才进文档。"));
  }
  const known = new Set(["summary", "columns", "rules", "steps", "task", "tasks", "table", "doc_format", "observed_inputs"]);
  const rest = Object.keys(doc).filter((key) => !known.has(key));
  if (rest.length) {
    out.push(h("details", { class: "card pad tech" }, h("summary", {}, "来源说明"),
      h("dl", { class: "kv" }, rest.map((key) => [h("dt", {}, key), h("dd", {}, value(doc[key]))]))));
  }
  return out.length ? out : emptyState("没有加工记录", "表语义文档里没有写这张表是怎么加工出来的。");
}

/** A fact body that may be long: capped in height, with a button to show all of it. */
function tall(nodes) {
  const box = h("div", { class: "clamp-box" }, nodes);
  const button = h("button", { class: "more-btn", type: "button", hidden: true }, "展开");
  button.addEventListener("click", () => {
    const shut = box.classList.toggle("clamp-box");
    button.textContent = shut ? "展开" : "收起";
  });
  requestAnimationFrame(() => { if (box.scrollHeight > box.clientHeight + 2) button.hidden = false; });
  return [box, button];
}

const rowText = (value) => (value === null ? "（空）" : `「${value}」`);

/** How a report's rows may be added up, one card a layout, then what each measure column is. */
export function reportCards(report) {
  const layouts = report.views.map((view) => {
    const fixed = Object.entries(view.fix || {}).map(([c, v]) => `${c} = ${v === null ? "NULL" : `'${v}'`}`).join("、");
    const lines = [
      ...view.additive_rows.map((g) => h("li", {}, `可以相加「${g.name}」：`, h("code", {}, g.condition || `${g.column} 的全部行`))),
      ...view.other_rows.map((o) => h("li", {}, `不要和别的行相加：${o.column} 为 ${o.values.map(rowText).join("、")}`
        + (o.covers ? `（是「${o.covers}」的合计）` : "") + (o.overlaps ? `（与 ${o.overlaps.map(rowText).join("、")} 重复）` : ""))),
    ];
    return factCard(`哪些行可以相加${view.name ? `：${view.name}` : ""}`, [
      fixed ? h("p", {}, "先固定 ", h("code", {}, fixed)) : null,
      h("ul", { class: "plain" }, lines)], "warn");
  });
  const measures = report.measures.map((m) => h("li", {}, h("code", {}, m.column), " ",
    m.metric ? m.metric.name : `没有对应的指标（${m.unmapped || "未说明"}）`,
    m.slice && m.slice.period ? `，${m.slice.period}` : "", m.unit ? `，单位 ${m.unit}` : ""));
  return h("div", { class: "section" }, layouts, factCard(`度量列（${measures.length}）`, h("ul", { class: "plain" }, measures)));
}

function overviewTab(match, entry, doc, marks) {
  const summary = (doc && doc.summary) || {};
  const grain = entry ? entry.grain : null;
  const row = summary.row !== undefined ? summaryValue("row", summary.row, marks)
    : grain && grain.columns.length ? `粒度 ${grain.columns.join("、")}` : h("span", { class: "muted" }, "表语义没写");
  const read = [match && match.usage ? h("p", {}, match.usage) : null,
    entry && entry.partition ? h("p", {}, partitionText(entry.partition)) : null,
    summary.refresh ? (summary.refresh.how_to_read ? clamped(summary.refresh.how_to_read) : summaryValue("refresh", summary.refresh, marks)) : null]
    .filter(Boolean);
  const scope = [...((match && match.scope) || []).map((line) => h("li", {}, line)),
    ...(summary.scope || []).map((s) => h("li", {}, typeof s === "object" ? s.text : String(s)))];
  const facts = [
    factCard("一行是什么", typeof row === "string" ? clamped(row) : tall(row)),
    factCard("怎么取", read.length ? read : h("p", { class: "muted" }, "没写怎么取")),
  ];
  const paired = [];
  if (summary.good_for !== undefined) paired.push(factCard(`适合用来${countOf(summary.good_for)}`, tall(summaryValue("good_for", summary.good_for, marks)), "good"));
  if (summary.not_for !== undefined) paired.push(factCard(`不要用来${countOf(summary.not_for)}`, tall(summaryValue("not_for", summary.not_for, marks)), "bad"));
  const shown = new Set(["what", "row", "refresh", "scope", "good_for", "not_for", "watch", "questions", "upstream", "downstream"]);
  const others = SUMMARY_LABELS.filter(([key]) => !shown.has(key) && key in summary)
    .concat(Object.keys(summary).filter((key) => !SUMMARY_LABELS.some(([k]) => k === key)).map((key) => [key, key]));
  const structure = [
    ["粒度", grain && grain.columns.length ? `${grain.columns.join("、")}（${({ declared: "声明", inferred: "推断", proven: "已证明", observed: "观测" })[grain.source] || grain.source}）`
      + (grain.observed || []).map((s) => `；数据核对：${grainCheckText(s)}（${checkWhenText(s)}）`).join("") : null],
    ["时间列", entry && entry.time_columns.length ? entry.time_columns.map((c) => `${c.column}（${c.role}）`).join("、") : null],
    ["刷新", match && match.refresh ? REFRESH_WORDS[match.refresh] || match.refresh : null],
    ["备注", match && match.notes],
  ].filter(([, v]) => v);
  return [
    h("div", { class: "facts" }, facts),
    match && match.report ? reportCards(match.report) : null,
    paired.length ? h("div", { class: "facts section" }, paired) : null,
    summary.watch !== undefined ? h("div", { class: "section" }, factCard(`取数时注意${countOf(summary.watch)}`, tall(summaryValue("watch", summary.watch, marks)), "warn")) : null,
    scope.length ? h("div", { class: "section" }, factCard("包含哪些记录", h("ul", { class: "plain" }, scope))) : null,
    entry && entry.conflicts && entry.conflicts.length ? h("div", { class: "section" },
      factCard("证据与目录矛盾", h("ul", { class: "plain" }, entry.conflicts.map((c) => h("li", {}, c.text))), "warn")) : null,
    match && match.replaced_by ? h("div", { class: "section" }, factCard("替代表",
      h("p", {}, "这张表已停用，改用 ", h("a", { href: href("table", match.replaced_by) }, lastSegment(match.replaced_by))), "warn")) : null,
    structure.length ? h("div", { class: "section" }, factCard("表的结构", h("dl", { class: "kv" },
      structure.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])))) : null,
    others.length ? h("div", { class: "section" }, others.map(([key, label]) =>
      factCard(`${label}${countOf(summary[key])}`, summaryValue(key, summary[key], marks)))) : null,
  ];
}

function codeSetsTab(found) {
  return found.code_sets.map((set) => h("section", { class: "section" },
    h("div", { class: "section-head" }, h("h2", {}, set.name), h("span", { class: "aside" }, `${set.values.length} 个码值`)),
    h("div", { class: "card table-card" }, h("div", { class: "table-wrap" }, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "码值"), h("th", { scope: "col" }, "含义"), h("th", { scope: "col" }, ""))),
      h("tbody", {}, set.values.map((v) => h("tr", {}, h("td", { class: "mono" }, String(v.value)),
        h("td", {}, v.meaning || h("span", { class: "muted" }, v.kind === "label" ? "名称，不需要含义" : "含义待确认")),
        h("td", {}, v.retired ? h("span", { class: "badge" }, "已停用") : v.unconfirmed ? h("span", { class: "badge warn" }, "待确认") : null)))))))));
}

function questionsTab(doc, marks, board, table) {
  const questions = doc && doc.summary ? doc.summary.questions : null;
  if (!questions || !questions.length) return emptyState("没有待确认问题", "这张表的表语义文档里没有提问。");
  return [h("div", { class: "card pad" }, summaryValue("questions", questions, marks)),
    h("p", { class: "more-line" }, h("a", { href: href("questions", null, { table, status: "all" }) },
      board && board.total ? `在待确认问题页回答（${board.total} 个未答）` : "在待确认问题页看全部"))];
}

function upstreamList(entry, doc, names) {
  const fromCatalog = (entry && entry.upstream) || [];
  const fromDoc = ((doc && doc.summary && doc.summary.upstream) || []).filter((u) => u.table);
  const rows = fromCatalog.length ? fromCatalog : fromDoc;
  if (!rows.length) return null;
  return railCard("数据从哪来", h("ul", { class: "plain" }, rows.map((u) => h("li", {},
    u.in_catalog === false ? h("span", { class: "mono small" }, lastSegment(u.table))
      : h("a", { href: href("table", u.table) }, tableName(names, u.table)),
    u.role ? h("span", { class: "muted small" }, ` · ${roleWord(u.role)}`) : null))));
}

function downstreamList(doc, names) {
  const rows = ((doc && doc.summary && doc.summary.downstream) || []).filter((u) => u.table);
  if (!rows.length) return null;
  return railCard("谁在用", h("ul", { class: "plain" }, rows.map((u) => h("li", {},
    h("a", { href: href("table", u.table) }, tableName(names, u.table))))));
}

/** The title a table shows: its readable name; a table the catalog does not list (only
 * table semantics, or a dictionary) by its last segment. */
export function tableTitle(names, table, dictionary) {
  const listed = names && names.get(table);
  if (listed) return listed;
  return dictionary ? `码值表（${lastSegment(table)}）` : lastSegment(table);
}

export async function table(name, params) {
  // the table query first: the context pack and the units only for a catalog table, so a
  // table the catalog does not list is not asked for three times over (each a 404)
  const [query, owners, names, byId] = await Promise.all([
    answer("/api/query", { kind: "table", term: name }, { notFoundOk: true }),
    ownersMap(),
    tableNameMap().catch(() => null),
    domainsById(),
  ]);
  const found = (query.matches || [])[0] || null;
  const dictionary = found && !found.concept && found.kind !== "report" && (found.code_sets || []).length ? found : null;
  // a table registered as a report may carry no concept: it is in the catalog all the same
  const match = found && (found.concept || found.kind === "report") ? found : null;
  const [pack, units] = match ? await Promise.all([
    answer("/api/context", { table: match.table, brief: "true" }, { notFoundOk: true }).catch(() => ({ tables: [] })),
    // a table that is only a report has its units on its measure columns
    match.concept ? answer("/api/units", { table: match.table }, { notFoundOk: true }).catch(() => null) : null,
  ]) : [{ tables: [] }, null];
  const entry = match ? (pack.tables || [])[0] || null : null;
  // a catalog table's pack says whether it has a document; any other table has to ask
  const asks = match ? Boolean(entry && entry.semantics && entry.semantics.present) : true;
  const semantics = asks ? await answer("/api/semantics", { table: (found && found.table) || name },
    { notFoundOk: true }).catch(() => ({})) : {};
  const doc = semantics.document || null;
  const physical = (found && found.table) || semantics.table || name;
  if (!found && !doc) {
    return [h("div", { class: "v2" }, crumbs(h("a", { href: "#/tables" }, "数据表")),
      emptyState("目录和表语义里都没有这张表", "检查表名的拼写，或者用顶部搜索按中文名、列名找。",
        h("a", { class: "btn", href: "#/tables" }, "看全部数据表")))];
  }
  const title = tableTitle(names, physical, Boolean(dictionary));
  remember("table", physical, title);
  const [board, codeSets] = await Promise.all([
    answer("/api/questions", { table: physical, status: "open", limit: 1 }).catch(() => null),
    dictionary ? answer("/api/code-sets", { table: physical }).catch(() => null) : null,
  ]);
  const marks = pageMarks(semantics);
  const unitMap = new Map(((units && units.columns) || []).map((u) => [u.column, u]));
  const columns = mergedColumns((match && match.columns) || [], doc ? doc.columns : [], match && match.report, match && match.time_columns);
  const open = board ? board.total : 0;
  const constraints = [...((entry && entry.constraints) || [])];
  for (const rule of (match && match.constraints) || []) {
    if (!constraints.some((c) => c.id === rule.id)) constraints.push(rule);
  }
  const concept = match && match.concept;
  const conceptNode = concept ? await answer("/api/query", { kind: "concept", term: concept.id }, { notFoundOk: true })
    .then((q) => (q.matches || [])[0]).catch(() => null) : null;
  const domain = conceptNode && conceptNode.domain ? byId.get(conceptNode.domain.id) : null;
  const chip = concept ? h("a", { class: `chip ${(domain || {}).cls || "dx"}`, href: href("concept", concept.id) },
    h("span", { class: "dot" }), concept.name) : null;
  const taskOwners = owners && owners[String(physical).toLowerCase()];
  const what = (doc && doc.summary && (typeof doc.summary.what === "object" ? doc.summary.what.text : doc.summary.what))
    || (entry && entry.semantics && entry.semantics.what) || null;
  const [bar, body] = tabs([
    // a dictionary table without its own document has nothing to say before its codes
    dictionary && !doc ? null : { key: "overview", label: "概览", render: () => overviewTab(match, entry, doc, marks) },
    dictionary && codeSets ? { key: "codes", label: "码值", count: codeSets.code_sets.reduce((n, s) => n + s.values.length, 0),
      render: () => codeSetsTab(codeSets) } : null,
    { key: "columns", label: "列", count: columns.length, render: () => columnsTab(physical, columns, unitMap, marks) },
    { key: "joins", label: "关联", count: entry ? entry.joins.length : 0, render: () => joinsTab(entry, names) },
    { key: "rules", label: "规则", count: constraints.length + ((doc && doc.rules) || []).length, render: () => rulesTab(constraints, doc) },
    { key: "made", label: "怎么加工出来的", count: doc ? null : 0, render: () => madeTab(doc, marks, names) },
    { key: "questions", label: "待确认", count: open || (doc && doc.summary && (doc.summary.questions || []).length) || 0,
      warn: Boolean(open), render: () => questionsTab(doc, marks, board, physical) },
  ].filter(Boolean), params.get("tab"));
  const note = !found ? "这张表还没进目录：下面只有表语义文档里写的内容，没有绑定、关联和目录规则。"
    : dictionary ? "这是一张码值表：它存放码值和含义，不承载业务概念。"
      : match.report ? "这是一张报表：行里混着明细、合计和专算行，不能直接求和。先看「哪些行可以相加」。" : null;
  return [h("div", { class: "v2" }, h("div", { class: "detail" },
    h("div", {},
      crumbs(h("a", { href: "#/tables" }, "数据表"), concept ? h("a", { href: href("concept", concept.id) }, concept.name) : null,
        h("span", {}, title)),
      h("header", { class: "detail-head" },
        h("h1", {}, title),
        h("div", { class: "badges" },
          match && match.kind ? h("span", { class: "kind-tag" }, TABLE_KIND_WORDS[match.kind] || match.kind) : null,
          match && match.time ? h("span", { class: "kind-tag" }, timeWord(match.kind, match.time)) : null,
          match && match.table_status === "deprecated" ? statusBadge("deprecated") : match ? statusBadge(match.status) : null,
          open ? h("span", { class: "badge warn" }, `${open} 个待确认`) : null,
          !found ? h("span", { class: "badge warn" }, "未进目录") : null),
        h("p", { class: "sub mono" }, copyable(physical)),
        what ? h("p", { class: "lede" }, what) : null,
        note ? h("p", { class: "notice-inline" }, note) : null,
        taskOwners && taskOwners.length ? h("p", { class: "muted" }, `任务负责人：${taskOwners.join("、")}`) : null,
        concept ? detailActions(title, null) : null),
      bar, body),
    h("aside", { class: "rail" },
      railCard("基本信息", h("dl", { class: "kv" }, [
        concept ? [h("dt", {}, "承载概念"), h("dd", {}, chip)] : null,
        match && match.kind ? [h("dt", {}, "表的种类"), h("dd", {}, TABLE_KIND_WORDS[match.kind] || match.kind)] : null,
        match && match.time ? [h("dt", {}, "时间形态"), h("dd", {}, timeWord(match.kind, match.time))] : null,
        match && match.refresh ? [h("dt", {}, "更新"), h("dd", {}, REFRESH_WORDS[match.refresh] || match.refresh)] : null,
        columns.length ? [h("dt", {}, "列数"), h("dd", {}, String(columns.length))] : null,
        match && match.table_status ? [h("dt", {}, "表状态"), h("dd", {}, match.table_status === "deprecated" ? "已停用" : "在用")] : null,
        dictionary ? [h("dt", {}, "码值集"), h("dd", {}, `${dictionary.code_sets.length} 个`)] : null,
        match && match.replaced_by ? [h("dt", {}, "替代表"), h("dd", {}, h("a", { href: href("table", match.replaced_by) }, lastSegment(match.replaced_by)))] : null,
      ])),
      entry && entry.metrics.length ? railCard("这个概念上的指标", h("ul", { class: "plain" },
        entry.metrics.map((m) => h("li", {}, h("a", { href: href("metric", m.id) }, m.name))))) : null,
      upstreamList(entry, doc, names),
      downstreamList(doc, names),
      techCard([["表名", physical],
        ["产出任务", (match && match.evidence && match.evidence.producing_tasks) || []],
        ["码值来源", ((found && found.code_sets) || []).map((s) => s.id)],
        ["上游表", ((entry && entry.upstream) || []).map((u) => u.table)]]))))];
}
