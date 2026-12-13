// The catalog's graphs on Cytoscape.js: the whole-catalog map, a domain's graph and a
// concept's neighbours. Where each concept goes (packLayout) and what is drawn
// (mapElements) are pure functions over plain data, so node can test them; the library is
// only looked up when a graph is drawn, and only the pages with a graph download it.

import { failureText, href, icon, h } from "./dom.js";
import { groupRelations, groupVerb } from "./views/shared.js";

const LIBRARY = "vendor/cytoscape-3.35.1.min.js";
const CELL_H = 80;
const GAP = 64;
const HEAD = 34;
const NODE_H = 34;
export const NO_DOMAIN = "none";
// with more concepts than this the map opens on the domains' boxes
export const COLLAPSE_ABOVE = 80;

// ------------------------------------------------------------------ pure parts

/** A rough width of a label: wide characters count about twice a narrow one. */
export function labelWidth(value, size = 13) {
  let units = 0;
  for (const ch of String(value || "")) units += ch.charCodeAt(0) > 0x2e80 ? 1 : 0.6;
  return Math.ceil(units * size);
}

/** A concept's box on the graph: its label plus padding, events (ellipses) a little wider. */
export function nodeWidth(label, kind) {
  return Math.max(64, labelWidth(label) + (kind === "event" ? 40 : 28));
}

/**
 * Where each concept goes. ``groups`` is ``[{id, members: [concept ids]}]`` (one per domain,
 * in catalog order), ``sizes`` maps a concept to its width, ``links`` are ``[{from, to}]``.
 * Each group becomes a grid: the concept with most relations first, then each time the one
 * most connected to those already placed. Groups go largest first, then each time the one
 * most connected to those placed; they fill rows, and of the row widths tried the one that
 * lets the whole picture show largest in a ``aspect`` (width / height) frame wins.
 * Returns ``{positions: {id: {x, y}}, boxes: {group id: {x, y, w, h}}, width, height}``;
 * the same input always gives the same answer, and boxes never overlap.
 */
export function packLayout({ groups, sizes = {}, links = [] }, aspect = 1.6) {
  const used = (groups || []).filter((g) => g.members && g.members.length);
  if (!used.length) return { positions: {}, boxes: {}, width: 0, height: 0 };
  const widest = Math.max(120, ...used.flatMap((g) => g.members.map((m) => sizes[m] || 120)));
  const cellW = Math.ceil(widest + 36);
  const near = new Map();
  const bump = (a, b) => {
    if (!near.has(a)) near.set(a, new Map());
    near.get(a).set(b, (near.get(a).get(b) || 0) + 1);
  };
  const home = new Map();
  for (const g of used) for (const m of g.members) home.set(m, g.id);
  const groupNear = new Map();
  for (const { from, to } of links) {
    if (from === to || !home.has(from) || !home.has(to)) continue;
    bump(from, to);
    bump(to, from);
    const a = home.get(from);
    const b = home.get(to);
    if (a !== b) {
      const key = a < b ? `${a}\u0000${b}` : `${b}\u0000${a}`;
      groupNear.set(key, (groupNear.get(key) || 0) + 1);
    }
  }
  const degree = (id) => [...(near.get(id) || new Map()).values()].reduce((t, n) => t + n, 0);
  const between = (a, b) => (near.get(a) || new Map()).get(b) || 0;
  const groupsBetween = (a, b) => groupNear.get(a < b ? `${a}\u0000${b}` : `${b}\u0000${a}`) || 0;

  const blocks = used.map((g) => {
    const rest = [...g.members];
    let first = 0;
    rest.forEach((m, i) => { if (degree(m) > degree(rest[first])) first = i; });
    const order = rest.splice(first, 1);
    while (rest.length) {
      let best = 0;
      let bestWeight = -1;
      rest.forEach((m, i) => {
        const weight = order.reduce((t, o) => t + between(m, o), 0);
        if (weight > bestWeight || (weight === bestWeight && degree(m) > degree(rest[best]))) {
          best = i;
          bestWeight = weight;
        }
      });
      order.push(rest.splice(best, 1)[0]);
    }
    const n = order.length;
    const cols = n <= 3 ? n : Math.ceil(Math.sqrt(n * 1.6));
    const rows = Math.ceil(n / cols);
    return { id: g.id, order, cols, rows, w: cols * cellW, h: rows * CELL_H + HEAD };
  });

  const pending = [...blocks];
  let start = 0;
  pending.forEach((b, i) => { if (b.order.length > pending[start].order.length) start = i; });
  const seq = pending.splice(start, 1);
  while (pending.length) {
    let best = 0;
    let bestWeight = -1;
    pending.forEach((b, i) => {
      const weight = seq.reduce((t, x) => t + groupsBetween(b.id, x.id), 0);
      if (weight > bestWeight || (weight === bestWeight && b.order.length > pending[best].order.length)) {
        best = i;
        bestWeight = weight;
      }
    });
    seq.push(pending.splice(best, 1)[0]);
  }

  function place(rowWidth) {
    const positions = {};
    const boxes = {};
    let x = 0;
    let y = 0;
    let rowH = 0;
    let maxX = 0;
    for (const b of seq) {
      if (x > 0 && x + b.w > rowWidth) {
        x = 0;
        y += rowH + GAP;
        rowH = 0;
      }
      boxes[b.id] = { x, y, w: b.w, h: b.h };
      b.order.forEach((id, i) => {
        const c = i % b.cols;
        const r = Math.floor(i / b.cols);
        const inRow = r === b.rows - 1 ? b.order.length - r * b.cols : b.cols;
        const shift = ((b.cols - inRow) * cellW) / 2;
        positions[id] = { x: x + shift + c * cellW + cellW / 2, y: y + HEAD + r * CELL_H + CELL_H / 2 };
      });
      x += b.w + GAP;
      rowH = Math.max(rowH, b.h);
      maxX = Math.max(maxX, x - GAP);
    }
    return { positions, boxes, width: maxX, height: y + rowH };
  }
  const widestBlock = Math.max(...seq.map((b) => b.w));
  const total = seq.reduce((t, b) => t + b.w + GAP, 0) - GAP;
  let best = null;
  const tried = [];
  for (let w = widestBlock; w < total; w += 40) tried.push(w);
  tried.push(total);
  for (const w of tried) {
    const placed = place(w);
    const scale = Math.min(aspect / placed.width, 1 / placed.height);
    if (!best || scale > best.scale + 1e-9) best = { ...placed, scale };
  }
  const { positions, boxes, width, height } = best;
  return { positions, boxes, width, height };
}

/** The groups packLayout takes: one per domain in catalog order, then the concepts without
 * a domain. ``domains`` is ``[{id}]``. */
export function domainGroups(graph, domains) {
  const members = new Map((domains || []).map((d) => [d.id, []]));
  members.set(NO_DOMAIN, []);
  for (const node of graph.nodes || []) {
    const id = node.domain && members.has(node.domain.id) ? node.domain.id : NO_DOMAIN;
    members.get(id).push(node.id);
  }
  return [...members].map(([id, list]) => ({ id, members: list })).filter((g) => g.members.length);
}

/**
 * What the map draws. Each domain in ``expanded`` (null: all) is a box holding its concepts;
 * any other is one closed box saying how many concepts it has. Relations between the same
 * two concepts are one line; lines into a closed box add up to one line per pair of boxes,
 * labelled with how many relations it carries. ``domains`` is ``[{id, name, cls}]``.
 */
export function mapElements(graph, domains, { expanded = null, boxes = {} } = {}) {
  const info = new Map((domains || []).map((d) => [d.id, d]));
  const homeOf = new Map();
  for (const node of graph.nodes || []) {
    homeOf.set(node.id, node.domain && info.has(node.domain.id) ? node.domain.id : NO_DOMAIN);
  }
  const open = (domainId) => !expanded || expanded.has(domainId);
  const elements = [];
  for (const group of domainGroups(graph, domains)) {
    const d = info.get(group.id) || { name: "未归入业务域", cls: "dx" };
    const box = boxes[group.id];
    if (open(group.id)) {
      elements.push({ group: "nodes", data: { id: `grp:${group.id}`, label: d.name, cls: d.cls || "dx", domain: group.id } });
    } else {
      const w = box ? box.w : 200;
      const hh = box ? box.h : 90;
      elements.push({ group: "nodes", classes: "closed", data: {
        id: `grp:${group.id}`, label: `${d.name}\n${group.members.length} 个概念`, cls: d.cls || "dx",
        domain: group.id, count: group.members.length, w, h: hh, fs: boxFont(w, hh) } });
    }
  }
  for (const node of graph.nodes || []) {
    const domainId = homeOf.get(node.id);
    if (!open(domainId)) continue;
    elements.push({ group: "nodes", data: { id: node.id, label: node.name, kind: node.kind,
      cls: (info.get(domainId) || {}).cls || "dx", parent: `grp:${domainId}`, domain: domainId,
      w: nodeWidth(node.name, node.kind) } });
  }
  const sums = new Map();
  for (const group of groupRelations(graph.edges || [])) {
    const a = homeOf.get(group.from);
    const b = homeOf.get(group.to);
    if (a === undefined || b === undefined) continue;
    if (open(a) && open(b)) {
      elements.push({ group: "edges", classes: a === b ? "" : "across", data: {
        id: `e:${group.from}|${group.to}`, source: group.from, target: group.to,
        label: groupVerb(group), count: group.rels.length } });
      continue;
    }
    const from = open(a) ? group.from : `grp:${a}`;
    const to = open(b) ? group.to : `grp:${b}`;
    if (from === to) continue;
    const key = from < to ? `${from}|${to}` : `${to}|${from}`;
    sums.set(key, (sums.get(key) || 0) + group.rels.length);
  }
  const fontOf = new Map(elements.filter((el) => el.data.fs).map((el) => [el.data.id, el.data.fs]));
  for (const [key, count] of sums) {
    const [source, target] = key.split("|");
    // between two closed boxes the count is read at the zoom the boxes are read at; from an
    // open concept to a closed box it is an ordinary line that names its count on pointing
    const boxes = fontOf.has(source) && fontOf.has(target);
    const fs = boxes ? Math.round(Math.max(12, Math.min(fontOf.get(source), fontOf.get(target)) * 0.7)) : 12;
    elements.push({ group: "edges", classes: boxes ? "across sum boxes" : "across sum", data: {
      id: `s:${key}`, source, target, label: `${count} 条关系`, count, fs } });
  }
  return elements;
}

/** A closed box's label size: closed boxes keep the size of the open box (so opening one
 * moves nothing), so their words grow with the box to stay readable once fitted. */
export function boxFont(w, h) {
  return Math.round(Math.max(16, Math.min(56, Math.min(w, h) * 0.11)));
}

// ------------------------------------------------------------------ drawing

let loading = null;

/** The library, loaded once (a same-origin script; the page's CSP allows no other). */
export function library() {
  if (globalThis.cytoscape) return Promise.resolve(globalThis.cytoscape);
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = LIBRARY;
      script.onload = () => resolve(globalThis.cytoscape);
      script.onerror = () => {
        loading = null;
        reject(new Error("图形库没能加载，刷新页面再试。"));
      };
      document.head.append(script);
    });
  }
  return loading;
}

// every graph on the current page; the router drops them all before drawing the next page
const alive = new Set();

/** Destroy every graph and pending graph of the page being left. */
export function dropGraphs() {
  for (const handle of [...alive]) handle.destroy();
  alive.clear();
}

/** The colours, read from the page's tokens so the graph follows light and dark. */
export function palette() {
  const root = getComputedStyle(document.documentElement);
  const v = (name) => root.getPropertyValue(name).trim();
  const P = { ink: v("--ink"), muted: v("--muted"), surface: v("--surface"), line: v("--line-2"),
    accent: v("--accent"), bg: v("--bg"), dom: {} };
  for (const cls of ["d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "dx"]) {
    P.dom[cls] = { c: v(`--${cls}`), soft: v(`--${cls}-soft`) };
  }
  P.font = getComputedStyle(document.body).fontFamily;
  return P;
}

export function graphStyle(P) {
  const tone = (key) => (el) => (P.dom[el.data("cls")] || P.dom.dx)[key];
  return [
    { selector: "node", style: { label: "data(label)", "font-family": P.font, "font-size": 13, color: P.ink,
      "text-valign": "center", "text-halign": "center", shape: "round-rectangle", width: "data(w)",
      height: NODE_H, "background-color": P.surface, "border-width": 1.5, "border-color": tone("c") } },
    { selector: "node[kind = 'event']", style: { shape: "ellipse", height: NODE_H + 6 } },
    { selector: "node[kind = 'role']", style: { "border-style": "dashed" } },
    { selector: "node.centre", style: { "background-color": tone("soft"), "border-width": 2.5, "font-weight": 600 } },
    { selector: ":parent", style: { shape: "round-rectangle", "background-color": tone("soft"), "background-opacity": 0.55,
      "border-width": 1, "border-color": tone("c"), "border-opacity": 0.5, label: "data(label)", "text-valign": "top",
      "text-halign": "center", "text-margin-y": -6, "font-size": 14, "font-weight": 600, color: tone("c"), padding: "24px" } },
    { selector: "node.closed", style: { width: "data(w)", height: "data(h)", "background-color": tone("soft"),
      "background-opacity": 0.85, "border-width": (el) => el.data("fs") / 8, "border-color": tone("c"),
      "text-wrap": "wrap", "font-size": "data(fs)", "font-weight": 600, color: P.ink, "line-height": 1.5 } },
    { selector: "edge", style: { width: 1.4, "line-color": P.line, "target-arrow-color": P.line,
      "target-arrow-shape": "triangle", "arrow-scale": 0.8, "curve-style": "bezier", label: "data(label)",
      "font-family": P.font, "font-size": 11, color: P.muted, "text-opacity": 0, "text-background-color": P.bg,
      "text-background-opacity": 0, "text-background-padding": "2px", "text-rotation": "autorotate" } },
    { selector: "edge.across", style: { "line-style": "dashed", "line-dash-pattern": [5, 4] } },
    { selector: "edge.sum", style: { "line-style": "solid", "target-arrow-shape": "none",
      width: (el) => Math.min(1.5 + el.data("count") * 0.4, 7) * el.data("fs") / 12,
      "font-size": "data(fs)", color: P.ink, "line-color": P.muted, "line-opacity": 0.5 } },
    { selector: "edge.sum.boxes", style: { "text-opacity": 1, "text-background-opacity": 0.9 } },
    { selector: "edge.labels, edge.hl", style: { "text-opacity": 1, "text-background-opacity": 0.9 } },
    { selector: "edge.hl", style: { "line-color": P.accent, "target-arrow-color": P.accent, width: 2.2, color: P.ink, "z-index": 9 } },
    { selector: "node.hl", style: { "border-width": 2.5 } },
    { selector: "node:selected", style: { "border-color": P.accent, "border-width": 3, "overlay-opacity": 0 } },
    { selector: ".faded", style: { opacity: 0.16 } },
    { selector: ":parent.faded", style: { opacity: 0.35 } },
    { selector: ".hidden", style: { display: "none" } },
    { selector: "node:active, edge:active", style: { "overlay-opacity": 0.06, "overlay-color": P.accent } },
  ];
}

const DARK = typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
if (DARK) {
  DARK.addEventListener("change", () => {
    for (const handle of alive) if (handle.cy) handle.cy.style(graphStyle(palette()));
  });
}

/**
 * Draw once ``host`` has a size (a graph inside a tab that is not open yet waits until it
 * is), keep the drawing sized to its box, and register it so leaving the page destroys it.
 * ``build(cytoscape)`` returns the instance. Returns the handle (``cy`` once drawn).
 */
export function whenShown(host, build) {
  const handle = { cy: null, observer: null, gone: false };
  handle.destroy = () => {
    handle.gone = true;
    if (handle.observer) handle.observer.disconnect();
    if (handle.cy) handle.cy.destroy();
    alive.delete(handle);
  };
  alive.add(handle);
  handle.observer = new ResizeObserver(() => {
    if (handle.gone || !host.clientWidth || !host.clientHeight) return;
    if (handle.cy) {
      handle.cy.resize();
      return;
    }
    handle.cy = "pending";
    library().then((cytoscape) => {
      if (handle.gone) return;
      handle.cy = build(cytoscape);
    }, (error) => {
      handle.cy = null;
      host.replaceChildren(h("p", { class: "graph-error", role: "alert" }, failureText(error)));
    });
  });
  handle.observer.observe(host);
  return handle;
}

/** Fade everything but ``node`` and its neighbours (none: fade nothing). */
export function spotlight(cy, node) {
  cy.elements().removeClass("faded hl");
  if (!node || !node.length) return;
  const near = node.closedNeighborhood();
  cy.elements().not(near).not(near.parents()).addClass("faded");
  near.edges().addClass("hl");
  near.nodes().addClass("hl");
}

/**
 * A small graph on a page: ``centre`` and its neighbours in rings (a concept page), or a
 * domain's concepts in a grid (a domain page). Pointing at a concept lights its relations;
 * clicking it opens its page. ``graph`` is ``{nodes, edges}``, ``domains`` ``[{id, name, cls}]``.
 */
export function miniGraph(graph, domains, { centre = null, domain = null } = {}) {
  const host = h("div", { class: "cy" });
  const open = centre ? href("map", null, { focus: centre }) : href("map", null, { domain });
  const box = h("div", { class: "card mini-graph" }, host,
    h("a", { class: "btn small open-map", href: open }, icon("map"), "在全局图中打开"));
  whenShown(host, (cytoscape) => {
    const elements = mapElements(graph, domains).filter((el) => !String(el.data.id).startsWith("grp:"));
    for (const el of elements) delete el.data.parent;
    const cy = cytoscape({ container: host, elements, style: graphStyle(palette()), userZoomingEnabled: false,
      boxSelectionEnabled: false, autoungrabify: false, minZoom: 0.3, maxZoom: 1.6 });
    if (centre && cy.getElementById(centre).length) {
      cy.getElementById(centre).addClass("centre");
      cy.layout({ name: "concentric", concentric: (n) => (n.id() === centre ? 2 : 1), levelWidth: () => 1,
        minNodeSpacing: 50, animate: false, padding: 24 }).run();
    } else {
      const sizes = Object.fromEntries(cy.nodes().map((n) => [n.id(), n.data("w")]));
      const placed = packLayout({ groups: [{ id: "all", members: cy.nodes().map((n) => n.id()) }], sizes,
        links: (graph.edges || []).map((e) => ({ from: e.from, to: e.to })) },
      host.clientWidth / Math.max(host.clientHeight, 1));
      cy.nodes().forEach((n) => n.position(placed.positions[n.id()]));
    }
    cy.fit(undefined, 28);
    if (cy.zoom() > 1.15) {
      cy.zoom(1.15);
      cy.center();
    }
    cy.on("tap", "node", (event) => {
      if (event.target.id() !== centre) window.location.hash = href("concept", event.target.id());
    });
    cy.on("mouseover", "node", (event) => {
      host.classList.add("pointing");
      spotlight(cy, event.target);
    });
    cy.on("mouseout", "node", () => {
      host.classList.remove("pointing");
      spotlight(cy, null);
    });
    return cy;
  });
  return box;
}
