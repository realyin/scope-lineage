// 指标: how a metric is counted, which column it measures, where its concept is.

import { answer, emptyState, h, href, kv } from "../dom.js";
import { listed, remember } from "../views.js";
import {
  AGGREGATION_WORDS, crumbs, detailActions, domainsById, factCard, questionList, railCard, statusBadge,
  tableName, tableNameMap, techCard,
} from "./shared.js";

const ADDITIVITY_WORDS = { additive: "可以跨任何维度相加", semi_additive: "只能沿部分维度相加（通常不能跨时间相加）",
  non_additive: "不能相加" };

/** A measure column ``db.table.column`` as its table and column. */
export function splitColumn(address) {
  const parts = String(address || "").split(".");
  return { table: parts.slice(0, -1).join("."), column: parts[parts.length - 1] };
}

/** What a report column holds of the metric: which part, its unit, whether its table is out of use. */
export function reportColumnText(item) {
  const part = item.slice || {};
  return [part.period, ...(part.members || []).map((m) => `只含 ${m.values.join("、")}`),
    item.unit ? `单位 ${item.unit}` : null, item.table_status === "deprecated" ? "表已停用" : null].filter(Boolean).join("，");
}

function reportColumns(items, names) {
  if (!items || !items.length) return null;
  return h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "报表里已经算好的列"),
    h("span", { class: "aside" }, "取之前先看那张表哪些行可以相加")),
  h("div", { class: "card" }, h("ul", { class: "list" }, items.map((item) => {
    const { table, column } = splitColumn(item.column);
    const says = reportColumnText(item);
    return h("li", {}, h("a", { class: "row-link", href: href("table", table) },
      h("div", { class: "row-main" }, h("div", { class: "title" }, tableName(names, table)),
        h("div", { class: "meta muted" }, "列 ", h("span", { class: "mono" }, column), says ? `，${says}` : null))));
  }))));
}

export async function metric(id) {
  const [pack, byId, names] = await Promise.all([
    answer("/api/context", { concept: id }, { notFoundOk: true }),
    domainsById(),
    tableNameMap().catch(() => null),
  ]);
  const owner = (pack.concepts || []).find((item) => item.via_metric && item.via_metric.id === id) || (pack.concepts || [])[0];
  const found = owner && (owner.metrics || []).find((item) => item.id === id);
  if (!found) {
    return [h("div", { class: "v2" }, crumbs(h("a", { href: "#/metrics" }, "指标")),
      emptyState("目录里没有这个指标", "它可能改了名字，或者目录重新生成后已经不在了。",
        h("a", { class: "btn", href: "#/metrics" }, "看全部指标")))];
  }
  remember("metric", found.id, found.name);
  const [board, common, ownerQuery] = await Promise.all([
    answer("/api/questions", { concept: owner.id, text: found.name, status: "open", limit: 10 }).catch(() => null),
    listed("/api/ask/common").then((has) => (has ? answer("/api/ask/common", { metric: found.id }).catch(() => null) : null)),
    answer("/api/query", { kind: "concept", term: owner.id }, { notFoundOk: true }).catch(() => null),
  ]);
  const domainRef = ownerQuery && ownerQuery.matches && ownerQuery.matches[0] ? ownerQuery.matches[0].domain : null;
  const domain = domainRef ? byId.get(domainRef.id) : null;
  const measure = found.measure;
  const columns = (measure && measure.columns) || [];
  const how = kv([
    ["算法", AGGREGATION_WORDS[found.aggregation] || found.aggregation],
    ["度量", measure ? measure.name : "计数：数概念的行，没有度量属性"],
    ["过滤", found.filter],
    ["时间窗", found.time_window],
    ["按什么看", (found.dimensions || []).length ? found.dimensions.map((d) => d.name).join("、") : null],
    ["能不能相加", ADDITIVITY_WORDS[found.additivity] || found.additivity],
    ["单位", found.unit],
  ]);
  const landing = columns.length
    ? h("ul", { class: "list" }, columns.map((address) => {
      const { table, column } = splitColumn(address);
      return h("li", {}, h("a", { class: "row-link", href: href("table", table, { tab: "columns" }) },
        h("div", { class: "row-main" }, h("div", { class: "title" }, tableName(names, table)),
          h("div", { class: "meta muted" }, "列 ", h("span", { class: "mono" }, column)))));
    }))
    : h("p", { class: "muted pad" }, measure ? "度量属性还没有绑定到列。" : "计数指标：数概念的行，表见概念页「数据主要在」。");
  const rules = found.constraints || [];
  const open = board ? board.total : 0;
  return [h("div", { class: "v2" }, h("div", { class: "detail" },
    h("div", {},
      crumbs(h("a", { href: "#/metrics" }, "指标"), h("a", { href: href("concept", owner.id) }, owner.name), h("span", {}, found.name)),
      h("header", { class: "detail-head" },
        h("h1", {}, found.name, h("span", { class: "kind-tag" }, "指标")),
        h("div", { class: "badges" }, statusBadge(found.status),
          found.aggregation ? h("span", { class: "kind-tag" }, AGGREGATION_WORDS[found.aggregation] || found.aggregation) : null,
          open ? h("span", { class: "badge warn" }, `${open} 个待确认`) : null),
        h("p", { class: "lede" }, found.definition || "（还没有定义）"),
        detailActions(found.name, null)),
      h("div", { class: "facts" },
        factCard("怎么算", how),
        rules.length ? factCard("取数时要注意", h("ul", { class: "plain" }, rules.map((c) => h("li", {}, c.expression || "")))) : null),
      h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "落在哪张表哪一列")),
        h("div", { class: "card" }, landing)),
      reportColumns(found.reports, names),
      common && common.items.length ? h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "常见问法")),
        h("div", { class: "card" }, h("ul", { class: "list" }, common.items.map((item) => h("li", {},
          h("a", { class: "row-link", href: `#/ask/${encodeURIComponent(item.conversation)}` },
            h("div", { class: "row-main" }, h("div", { class: "title" }, item.question || "（无题）")))))))) : null,
      h("div", { class: "section" }, h("div", { class: "section-head" }, h("h2", {}, "相关待确认"),
        h("span", { class: "aside" }, "概念上提到这个指标的未答问题")), questionList(board, names, { concept: owner.id }))),
    h("aside", { class: "rail" },
      railCard("基本信息", h("dl", { class: "kv" },
        h("dt", {}, "概念"), h("dd", {}, h("a", { class: `chip ${(domain || {}).cls || "dx"}`, href: href("concept", owner.id) },
          h("span", { class: "dot" }), owner.name)),
        h("dt", {}, "状态"), h("dd", {}, statusBadge(found.status)),
        h("dt", {}, "单位"), h("dd", {}, found.unit || "—"))),
      techCard([["编号", found.id], ["度量属性", measure ? measure.id : null], ["度量列", columns],
        ["约束", rules.map((c) => c.id)]]))))];
}
