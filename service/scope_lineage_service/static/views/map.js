// 全局图: every concept, grouped by domain, on Cytoscape (map.js); and 清单, the same
// concepts and relations as a list, which is also the keyboard way through the map.

import { answer, emptyState, h, href, icon } from "../dom.js";
import {
  COLLAPSE_ABOVE, NO_DOMAIN, domainGroups, graphStyle, mapElements, nodeWidth, packLayout, palette,
  spotlight, whenShown,
} from "../map.js";
import {
  KIND_WORDS, catalogGraph, crumbs, domainChip, domainsById, groupRelations, groupVerb,
  openBadge, reportName, reportText, statusBadge,
} from "./shared.js";

/** The list view's rows: one per concept with its relation, table, metric and open-question
 * counts (and its reports, in a catalog that has any), filtered by kind and domain (empty: all). */
export function mapRows(graph, { kind = "", domain = "" } = {}) {
  const degree = new Map();
  for (const edge of graph.edges) {
    for (const id of new Set([edge.from, edge.to])) degree.set(id, (degree.get(id) || 0) + 1);
  }
  return graph.nodes
    .filter((node) => (!kind || node.kind === kind) && (!domain || (node.domain && node.domain.id) === domain))
    .map((node) => ({ id: node.id, name: node.name, kind: node.kind, domain: node.domain,
      relations: degree.get(node.id) || 0, tables: node.tables, metrics: node.metrics || 0, open: node.open || 0,
      ...(node.reports ? { reports: node.reports.length } : {}) }));
}

/** Every concept's list entry (status, definition), all pages of it. */
async function conceptList() {
  const out = new Map();
  for (let offset = 0; ; offset += 200) {
    const page = await answer("/api/list", { kind: "concepts", limit: 200, offset });
    for (const item of page.items || []) out.set(item.id, item);
    if (offset + 200 >= (page.total || 0)) return out;
  }
}

function viewSwitch(current, params) {
  const keep = (view) => {
    const next = new URLSearchParams();
    if (view === "list") next.set("view", "list");
    for (const key of ["domain", "focus"]) if (params.get(key)) next.set(key, params.get(key));
    return `#/map${next.toString() ? `?${next}` : ""}`;
  };
  return h("div", { class: "seg", role: "group", "aria-label": "看法" },
    h("a", { href: keep("graph"), "aria-current": current === "graph" ? "page" : null }, "图"),
    h("a", { href: keep("list"), "aria-current": current === "list" ? "page" : null }, "清单"));
}

export async function map(_, params) {
  const [graph, byId, listed] = await Promise.all([catalogGraph(), domainsById(),
    conceptList().catch(() => new Map())]);
  const domains = [...byId.values()];
  const view = params.get("view") === "list" ? "list" : "graph";
  if (!(graph.nodes || []).length) {
    return [h("div", { class: "v2" }, crumbs(h("span", {}, "全局图")), h("h1", {}, "全局图"),
      emptyState("目录里还没有概念", "生成目录后，这里按业务域画出所有概念和它们的关系。"))];
  }
  return view === "list" ? listView(graph, domains, byId, params) : graphView(graph, domains, byId, listed, params);
}

// ------------------------------------------------------------------ 清单

function listView(graph, domains, byId, params) {
  const kind = params.get("kind") || "";
  const only = params.get("domain") || "";
  const names = new Map(graph.nodes.map((n) => [n.id, n]));
  const groups = groupRelations(graph.edges || []);
  const choose = (name, value, choices, label) => h("select", { class: "input", "aria-label": label,
    onchange: (event) => {
      const next = new URLSearchParams(params);
      next.set("view", "list");
      if (event.target.value) next.set(name, event.target.value); else next.delete(name);
      window.location.hash = `#/map?${next}`;
    } }, choices.map(([v, text]) => h("option", { value: v, selected: v === value }, text)));
  const rows = mapRows(graph, { kind, domain: only });
  const reported = graph.nodes.some((n) => (n.reports || []).length);
  const sections = domainGroups(graph, domains).map((group) => {
    const mine = rows.filter((r) => ((r.domain && byId.has(r.domain.id)) ? r.domain.id : NO_DOMAIN) === group.id);
    if (!mine.length) return null;
    const d = byId.get(group.id);
    return h("section", { class: "section" },
      h("div", { class: "section-head" }, h("h2", {}, d ? domainChip(d) : domainChip(null)),
        h("span", { class: "aside" }, `${mine.length} 个概念`)),
      h("div", { class: "card table-card" }, h("div", { class: "table-wrap" }, h("table", { class: "table" },
        h("thead", {}, h("tr", {}, ["概念", "种类", "和谁有关", "表", "指标",
          ...(reported ? ["报表"] : []), "待确认"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, mine.map((row) => {
          const near = groups.filter((g) => g.from === row.id || g.to === row.id);
          return h("tr", {},
            h("th", { scope: "row" }, h("a", { href: href("concept", row.id) }, row.name)),
            h("td", {}, KIND_WORDS[row.kind] || row.kind || "—"),
            h("td", { class: "col-prose" }, near.length ? near.map((g, i) => {
              const other = g.from === row.id ? g.to : g.from;
              const node = names.get(other);
              return [i ? "；" : "", other === row.id ? "自身" : h("a", { href: href("concept", other) }, node ? node.name : other),
                h("span", { class: "muted" }, `（${groupVerb(g)}）`)];
            }) : h("span", { class: "muted" }, "没有关系")),
            h("td", { class: "num" }, String(row.tables || 0)),
            h("td", { class: "num" }, String(row.metrics || 0)),
            reported ? h("td", { class: "num" }, String(row.reports || 0)) : null,
            h("td", { class: "num" }, row.open ? h("span", { class: "badge warn" }, String(row.open)) : "0"));
        }))))));
  });
  const kinds = [...new Set(graph.nodes.map((n) => n.kind))];
  return [h("div", { class: "v2" },
    crumbs(h("span", {}, "全局图")),
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "全局图"),
      h("p", { class: "sub" }, `${graph.nodes.length} 个概念、${graph.edges.length} 条关系，按业务域列出`)),
    h("div", { class: "actions" }, viewSwitch("list", params))),
    h("div", { class: "toolbar" },
      choose("kind", kind, [["", "全部种类"], ...kinds.map((k) => [k, KIND_WORDS[k] || k])], "按种类筛选"),
      choose("domain", only, [["", "全部业务域"], ...domains.map((d) => [d.id, d.name])], "按业务域筛选"),
      h("span", { class: "muted" }, `${rows.length} 个概念`)),
    rows.length ? sections : emptyState("没有符合条件的概念", "换一个种类或业务域试试。"))];
}

// ------------------------------------------------------------------ 图

function graphView(graph, domains, byId, listed, params) {
  const nodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const groups = domainGroups(graph, domains);
  const collapsing = graph.nodes.length > COLLAPSE_ABOVE;
  const expanded = collapsing ? new Set() : null;
  const hidden = new Set();
  const positions = new Map();
  let showLabels = false;
  let showAcross = true;
  let cy = null;
  const sizes = Object.fromEntries(graph.nodes.map((n) => [n.id, nodeWidth(n.name, n.kind)]));
  let layout = null;

  const host = h("div", { class: "cy" });
  const drawer = h("aside", { class: "card drawer", "aria-label": "概念详情" });
  drawer.inert = true;
  const hint = h("div", { class: "map-hint" }, collapsing
    ? "概念较多，先按业务域显示；点一个业务域展开它"
    : "拖空白处平移，滚轮缩放，拖概念调整位置，点概念看详情");
  const search = h("input", { class: "input", type: "search", placeholder: "在图里找概念", "aria-label": "在图里找概念" });
  const legend = h("div", { class: "legend", role: "group", "aria-label": "按业务域显示" }, h("h3", {}, "业务域"),
    groups.map((group) => {
      const d = byId.get(group.id);
      const label = h("label", { class: d ? d.cls : "dx" },
        h("input", { type: "checkbox", checked: true, onchange: (event) => {
          if (event.target.checked) hidden.delete(group.id); else hidden.add(group.id);
          label.classList.toggle("off", !event.target.checked);
          applyVisibility(true);
        } }),
        h("span", { class: "sw", "aria-hidden": "true" }), d ? d.name : "未归入业务域",
        h("span", { class: "n" }, String(group.members.length)));
      return label;
    }));
  const toggle = (label, initial, fn) => h("label", { class: "switch" },
    h("input", { type: "checkbox", checked: initial, onchange: (event) => fn(event.target.checked) }), label);
  const panel = h("section", { class: "map-panel" },
    h("h1", {}, "全局图"),
    h("p", { class: "sub" }, `${graph.nodes.length} 个概念、${graph.edges.length} 条关系，按业务域分组`),
    viewSwitch("graph", params),
    search, legend,
    toggle("显示关系名称", false, (on) => {
      showLabels = on;
      if (cy) cy.edges().toggleClass("labels", on);
    }),
    toggle("显示跨业务域的关系", true, (on) => {
      showAcross = on;
      applyVisibility(true);
    }),
    collapsing ? h("div", { class: "row-actions" },
      h("button", { class: "btn small", type: "button", onclick: () => {
        for (const g of groups) expanded.add(g.id);
        rebuild();
        fitVisible();
      } }, "全部展开"),
      h("button", { class: "btn small", type: "button", onclick: () => {
        expanded.clear();
        select(null);
        rebuild();
        fitVisible();
      } }, "全部收起")) : null);
  const button = (glyph, label, fn) => h("button", { class: "icon-btn", type: "button", "aria-label": label, title: label, onclick: fn }, icon(glyph));
  const middle = () => ({ x: host.clientWidth / 2, y: host.clientHeight / 2 });
  const tools = h("div", { class: "map-tools" },
    button("plus", "放大", () => cy && cy.animate({ zoom: { level: cy.zoom() * 1.3, renderedPosition: middle() }, duration: 150 })),
    button("minus", "缩小", () => cy && cy.animate({ zoom: { level: cy.zoom() / 1.3, renderedPosition: middle() }, duration: 150 })),
    button("fit", "整张图放进屏幕", () => fitVisible()),
    button("relayout", "恢复原来的排列", () => {
      positions.clear();
      rebuild(true);
      fitVisible();
    }));

  function fitVisible() {
    if (!cy) return;
    cy.animate({ fit: { eles: cy.elements(":visible"), padding: 48 }, duration: 250 });
  }

  /** Put ``eles`` in the part of the stage the drawer does not cover. */
  function frame(eles) {
    if (!cy || !eles || !eles.length) return;
    // the open drawer covers the right side, or on a narrow screen the bottom
    const open = drawer.classList.contains("open");
    const wide = host.clientWidth > 700;
    const W = host.clientWidth - (open && wide ? drawer.offsetWidth + 32 : 0);
    const H = host.clientHeight - (open && !wide ? drawer.offsetHeight + 24 : 0);
    const bb = eles.boundingBox();
    const pad = wide ? 70 : 24;
    const z = Math.max(cy.minZoom(), Math.min(1.3, (W - 2 * pad) / Math.max(bb.w, 1), (H - 2 * pad) / Math.max(bb.h, 1)));
    cy.animate({ zoom: z, pan: { x: W / 2 - z * (bb.x1 + bb.w / 2), y: H / 2 - z * (bb.y1 + bb.h / 2) } }, { duration: 250 });
  }

  function domainOf(id) {
    const node = nodes.get(id);
    return node && node.domain && byId.has(node.domain.id) ? node.domain.id : NO_DOMAIN;
  }

  /** Redraw from the current state, keeping where every concept and box is now. */
  function rebuild(fromLayout = false) {
    if (!cy) return;
    if (!fromLayout) cy.nodes(":childless").forEach((n) => { positions.set(n.id(), { ...n.position() }); });
    const elements = mapElements(graph, domains, { expanded, boxes: layout.boxes });
    cy.batch(() => {
      cy.elements().remove();
      cy.add(elements);
      cy.nodes(":childless").forEach((n) => {
        const id = n.id();
        if (positions.has(id)) {
          n.position(positions.get(id));
          return;
        }
        const domainId = n.data("domain");
        const box = layout.boxes[domainId];
        const centre = box ? { x: box.x + box.w / 2, y: box.y + box.h / 2 } : { x: 0, y: 0 };
        if (id.startsWith("grp:")) {
          n.position(centre);
          return;
        }
        // a concept in a box just opened follows the box if it was dragged while closed
        const moved = positions.get(`grp:${domainId}`);
        const p = layout.positions[id] || centre;
        n.position(moved ? { x: p.x + moved.x - centre.x, y: p.y + moved.y - centre.y } : p);
      });
      if (showLabels) cy.edges().addClass("labels");
    });
    applyVisibility(false);
  }

  function applyVisibility(refit) {
    if (!cy) return;
    cy.batch(() => {
      cy.elements().removeClass("hidden");
      for (const id of hidden) cy.nodes().filter((n) => n.data("domain") === id).addClass("hidden");
      if (!showAcross) cy.edges(".across").addClass("hidden");
    });
    // hiding never moves anything: only the view closes in on what is left
    if (refit) fitVisible();
  }

  function expand(domainId) {
    if (!expanded || expanded.has(domainId)) return false;
    expanded.add(domainId);
    rebuild();
    return true;
  }

  function closeDrawer() {
    drawer.classList.remove("open");
    drawer.inert = true;
  }

  function openDrawer(id) {
    const node = nodes.get(id);
    const item = listed.get(id) || {};
    const groupsHere = groupRelations((graph.edges || []).filter((e) => e.from === id || e.to === id));
    const go = (other) => {
      expand(domainOf(other));
      const target = cy.getElementById(other);
      if (target.length) select(target);
    };
    const d = node.domain ? byId.get(node.domain.id) : null;
    drawer.replaceChildren(
      h("div", { class: "drawer-head" },
        h("div", { class: "top-row" }, h("span", { class: "kind-tag" }, KIND_WORDS[node.kind] || node.kind || "概念"),
          domainChip(d),
          h("button", { class: "icon-btn close", type: "button", "aria-label": "关闭", onclick: () => select(null) }, icon("close"))),
        h("h2", {}, node.name),
        h("div", { class: "badges" }, statusBadge(item.status), " ", openBadge(node.open || 0))),
      h("div", { class: "drawer-body" },
        item.definition ? h("p", {}, item.definition) : null,
        h("dl", { class: "kv" }, h("dt", {}, "数据表"), h("dd", {}, `${node.tables || 0} 张`),
          h("dt", {}, "指标"), h("dd", {}, `${node.metrics || 0} 个`),
          (node.reports || []).length ? [h("dt", {}, "报表"), h("dd", {}, node.reports.map((r, i) => [i ? "；" : "",
            h("a", { href: href("table", r.table) }, reportName(r, null)), h("span", { class: "muted" }, `（${reportText(r)}）`)]))] : null),
        h("section", {}, h("h3", {}, groupsHere.length ? `和 ${groupsHere.length} 个概念有关` : "还没有关系"),
          groupsHere.length ? h("ul", { class: "nb" }, groupsHere.map((g) => {
            const out = g.from === id;
            const other = out ? g.to : g.from;
            const otherNode = nodes.get(other);
            const name = other === id ? "自身" : h("button", { type: "button", class: "link", onclick: () => go(other) },
              otherNode ? otherNode.name : other);
            const verb = h("span", { class: "verb" }, groupVerb(g));
            return h("li", {}, out ? [verb, " ", name] : [name, " ", verb]);
          })) : null)),
      h("div", { class: "drawer-foot" },
        h("button", { class: "btn", type: "button", onclick: () => frame(cy.getElementById(id).closedNeighborhood()) },
          icon("focus"), "放大它的关系"),
        h("a", { class: "btn primary", href: href("concept", id) }, "打开概念页")));
    drawer.classList.add("open");
    drawer.inert = false;
  }

  function select(node) {
    if (!cy) return;
    cy.$(":selected").unselect();
    spotlight(cy, node);
    if (node && node.length && !node.isParent() && !node.hasClass("closed")) {
      node.select();
      openDrawer(node.id());
      frame(node.closedNeighborhood());
    } else closeDrawer();
  }

  const hits = (text) => graph.nodes.filter((n) => n.name.includes(text)).map((n) => n.id);
  search.addEventListener("input", () => {
    if (!cy) return;
    const text = search.value.trim();
    cy.elements().removeClass("faded hl");
    if (!text) return;
    const found = new Set(hits(text));
    const boxes = new Set([...found].map((id) => `grp:${domainOf(id)}`));
    const keep = cy.nodes().filter((n) => found.has(n.id()) || (n.hasClass("closed") && boxes.has(n.id())));
    cy.elements().not(keep).not(keep.parents()).addClass("faded");
  });
  search.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !cy) return;
    const found = hits(search.value.trim());
    if (!found.length) return;
    let changed = false;
    for (const id of found) changed = expand(domainOf(id)) || changed;
    if (changed) search.dispatchEvent(new Event("input"));
    if (found.length === 1) select(cy.getElementById(found[0]));
    else frame(found.reduce((all, id) => all.union(cy.getElementById(id)), cy.collection()));
  });

  const stage = h("div", { class: "stage" }, host, tools, drawer, hint);
  const wrap = h("div", { class: "map" }, panel, stage);
  wrap.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && drawer.classList.contains("open")) {
      select(null);
      search.focus();
    }
  });

  whenShown(host, (cytoscape) => {
    cy = cytoscape({ container: host, elements: [], style: graphStyle(palette()), minZoom: 0.2, maxZoom: 2.5,
      boxSelectionEnabled: false, selectionType: "single" });
    layout = packLayout({ groups, sizes, links: (graph.edges || []).map((e) => ({ from: e.from, to: e.to })) },
      host.clientWidth / Math.max(host.clientHeight, 1));
    rebuild(true);
    cy.fit(undefined, 48);
    cy.on("tap", (event) => { if (event.target === cy) select(null); });
    cy.on("tap", "node", (event) => {
      const target = event.target;
      if (target.hasClass("closed")) {
        const domainId = target.data("domain");
        expand(domainId);
        frame(cy.getElementById(`grp:${domainId}`).union(cy.getElementById(`grp:${domainId}`).children()));
        return;
      }
      if (!target.isParent()) select(target);
    });
    cy.on("dbltap", "node:childless", (event) => {
      if (!event.target.hasClass("closed")) window.location.hash = href("concept", event.target.id());
    });
    cy.on("mouseover", "node:childless", (event) => {
      host.classList.add("pointing");
      event.target.connectedEdges().addClass("labels");
    });
    cy.on("mouseout", "node:childless", (event) => {
      host.classList.remove("pointing");
      if (!showLabels) event.target.connectedEdges().removeClass("labels");
    });
    cy.one("viewport tapstart", () => hint.remove());
    const focus = params.get("focus");
    const only = params.get("domain");
    if (focus && nodes.has(focus)) {
      expand(domainOf(focus));
      select(cy.getElementById(focus));
    } else if (only && byId.has(only)) {
      expand(only);
      const box = cy.getElementById(`grp:${only}`);
      cy.fit(box.union(box.children()), 60);
    }
    return cy;
  });

  return [h("div", { class: "v2 map-page" }, wrap)];
}
