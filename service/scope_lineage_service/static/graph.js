// The relations graph of one concept's neighbourhood, drawn as SVG by hand: the concept in
// the middle, its neighbours on a ring, and one line for each pair of drawn concepts that
// are related (a loop for a concept related to itself). The relations between one pair
// share that line and one label, a line per relation, so a concept with many relations
// to the same neighbour does not stack curves and labels on top of each other.
//
// ``layoutGraph`` is a pure function (no DOM) so its geometry can be checked; ``drawGraph``
// turns its result into SVG. Labels are text nodes; nothing is markup.
//
// Labels: a relation is labelled with its name. A participation (an event's participant,
// derived by ``catalog build`` from the event's ``participants``) has as its name the
// participant's ``role_name``, an identifier the catalog author wrote, not a reading: its
// label is the word the command line prints for it, 「参与者」, with how many roles when the
// event has several participants of the same concept; each role name stays in the line's
// tooltip and in the table under the graph. A role is labelled 「角色」.
//
// Limits: every neighbour is placed on the ring however many there are (the ring widens
// until no two boxes touch; a wide drawing scrolls inside its box). Labels are drawn while
// the graph has at most EDGE_LABELS_UP_TO concepts; each is placed by searching outward
// from the middle of its line for a spot that meets no concept and no other label, so two
// labels never overlap. Past that many concepts the lines carry no labels and the page
// says so: the table under the graph lists every relation.

import { KIND_TEXT, RELATION_KIND_TEXT, href, word } from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
const NODE_H = 40;
const NODE_FONT = 14;
const SUB_FONT = 11;
const LABEL_FONT = 12;
const LABEL_LINE = 16;
const LABEL_CHARS = 12; // a concept's name in its box; the box's tooltip has it whole
const EDGE_LINE_CHARS = 18; // one line of an edge label; the label's tooltip has it whole
const EDGE_LINES = 4; // lines of one edge label; past that the last says how many more
export const EDGE_LABELS_UP_TO = 24; // concepts; with more, the table carries the names
const PAD = 16;
const LEADER_FROM = 26; // a label further than this from its line gets a leader line

function clip(value, limit) {
  const textValue = String(value || "");
  return textValue.length <= limit ? textValue : textValue.slice(0, limit - 1) + "…";
}

/** A rough width of a label: wide characters count about twice a narrow one. */
export function textWidth(value, size) {
  let units = 0;
  for (const ch of String(value)) units += ch.charCodeAt(0) > 0x2e80 ? 1 : 0.6;
  return units * size;
}

function box(x, y, w, h) {
  return { x: x - w / 2, y: y - h / 2, w, h };
}

export function overlaps(a, b, margin = 2) {
  return a.x < b.x + b.w + margin && b.x < a.x + a.w + margin &&
    a.y < b.y + b.h + margin && b.y < a.y + a.h + margin;
}

function inside(b, point, margin = 0) {
  return point.x >= b.x - margin && point.x <= b.x + b.w + margin &&
    point.y >= b.y - margin && point.y <= b.y + b.h + margin;
}

/** Where a line from ``from`` towards a box's centre meets the box's border. */
function boxEdge(from, node) {
  const dx = node.x - from.x;
  const dy = node.y - from.y;
  const scale = Math.min(
    Math.abs(dx) > 0.01 ? (node.w / 2) / Math.abs(dx) : Infinity,
    Math.abs(dy) > 0.01 ? (node.h / 2) / Math.abs(dy) : Infinity,
  );
  if (!isFinite(scale) || scale >= 1) return { x: node.x, y: node.y };
  return { x: node.x - dx * scale, y: node.y - dy * scale };
}

function placeNodes(graph, order = null) {
  const others = graph.nodes.filter((node) => !node.centre);
  const n = others.length;
  let ry = Math.max(110, Math.min(320, n * 26));
  let rx = Math.max(n > 1 ? 230 : 0, Math.min(460, ry * 1.6));
  const start = -Math.PI / 2 + (n > 0 ? Math.PI / n : 0); // two neighbours: left and right
  const placed = new Map();
  for (const node of graph.nodes) {
    const label = clip(node.name, LABEL_CHARS);
    const sub = `${word(KIND_TEXT, node.kind)} · ${node.tables} 张表`;
    const w = Math.max(textWidth(label, NODE_FONT), textWidth(sub, SUB_FONT)) + 24;
    placed.set(node.id, { id: node.id, name: node.name, centre: !!node.centre, x: 0, y: 0, w, h: NODE_H, label, sub });
  }
  let ring = [...placed.values()].filter((node) => !node.centre);
  if (order) ring = order.map((id) => placed.get(id)).filter(Boolean);
  // widen the ring until no two boxes come close (a crowded neighbourhood draws larger,
  // and the box scrolls it); room between them is room for the labels
  for (let attempt = 0; attempt < 60; attempt += 1) {
    ring.forEach((node, index) => {
      const angle = start + (2 * Math.PI * index) / Math.max(1, n);
      node.x = Math.cos(angle) * rx;
      node.y = Math.sin(angle) * (n === 1 ? 130 : ry);
    });
    const boxes = [...placed.values()].map((node) => box(node.x, node.y, node.w, node.h));
    const crowded = boxes.some((a, i) => boxes.slice(i + 1).some((b) => overlaps(a, b, 24)));
    if (!crowded) break;
    rx *= 1.1;
    ry *= 1.1;
  }
  return placed;
}

/** The text of one relation on its line's label. */
export function relationLabel(edge) {
  if (edge.kind === "role") return "角色";
  if (edge.kind === "participation") return "参与者";
  return String(edge.name || word(RELATION_KIND_TEXT, edge.kind));
}

/** The lines of one label for the relations of one pair: participations to the same
 * concept as one line with how many roles, the others one line each, in document order. */
export function bundleLines(edges) {
  const lines = [];
  const participants = new Map();
  for (const edge of edges) {
    if (edge.kind === "participation") {
      const key = `${edge.from}\u0000${edge.to}`;
      if (!participants.has(key)) {
        participants.set(key, { count: 0 });
        lines.push(participants.get(key));
      }
      participants.get(key).count += 1;
    } else {
      lines.push(relationLabel(edge));
    }
  }
  const texts = lines.map((line) => (typeof line === "string" ? line
    : line.count > 1 ? `参与者（${line.count} 个角色）` : "参与者"));
  const shown = texts.length > EDGE_LINES
    ? [...texts.slice(0, EDGE_LINES - 1), `等 ${texts.length} 条关系`] : texts;
  return { lines: shown.map((line) => clip(line, EDGE_LINE_CHARS)), full: texts };
}

/** Points along a path given as {from, control, to} (a quadratic curve), for the checks. */
function samples(curve, count = 14) {
  const out = [];
  for (let k = 1; k < count; k += 1) {
    const t = k / count;
    const u = 1 - t;
    out.push({
      x: u * u * curve.from.x + 2 * u * t * curve.control.x + t * t * curve.to.x,
      y: u * u * curve.from.y + 2 * u * t * curve.control.y + t * t * curve.to.y,
    });
  }
  return out;
}

/** Whether two straight segments cross (touching at a shared end does not count). */
export function segmentsCross(a, b, c, d) {
  const same = (p, q) => Math.abs(p.x - q.x) < 0.01 && Math.abs(p.y - q.y) < 0.01;
  if (same(a, c) || same(a, d) || same(b, c) || same(b, d)) return false;
  const turn = (p, q, r) => Math.sign((q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x));
  return turn(a, b, c) * turn(a, b, d) < 0 && turn(c, d, a) * turn(c, d, b) < 0;
}

/** Straight-line crossings among edges {from, to} over points id -> {x, y}. */
export function crossings(edges, points) {
  const segments = [];
  const seen = new Set();
  for (const edge of edges) {
    const a = points.get(edge.from);
    const b = points.get(edge.to);
    if (!a || !b || edge.from === edge.to) continue;
    const key = edge.from < edge.to ? `${edge.from}\u0000${edge.to}` : `${edge.to}\u0000${edge.from}`;
    if (seen.has(key)) continue; // one line per related pair, as drawn
    seen.add(key);
    segments.push([a, b]);
  }
  let count = 0;
  for (let i = 0; i < segments.length; i += 1) {
    for (let j = i + 1; j < segments.length; j += 1) {
      if (segmentsCross(segments[i][0], segments[i][1], segments[j][0], segments[j][1])) count += 1;
    }
  }
  return count;
}

/**
 * The neighbours' order on the ring: starting from the answer's order, swap two
 * neighbours' places whenever that lowers the straight-line crossings of all the edges (as
 * drawn with 「显示邻居之间的关系」 on), until no swap does. Deterministic; the positions are
 * the ring's own, so the order is the same whether or not the extra edges are shown.
 */
export function ringOrder(graph) {
  const ring = graph.nodes.filter((node) => !node.centre).map((node) => node.id);
  if (ring.length < 4) return ring;
  const placed = placeNodes(graph, ring);
  const slots = ring.map((id) => ({ x: placed.get(id).x, y: placed.get(id).y }));
  const centre = graph.nodes.find((node) => node.centre);
  const cost = (order) => {
    const points = new Map(order.map((id, i) => [id, slots[i]]));
    if (centre) points.set(centre.id, { x: 0, y: 0 });
    return crossings(graph.edges, points);
  };
  const order = [...ring];
  let best = cost(order);
  for (let pass = 0; pass < 50 && best > 0; pass += 1) {
    let improved = false;
    for (let i = 0; i < order.length; i += 1) {
      for (let j = i + 1; j < order.length; j += 1) {
        [order[i], order[j]] = [order[j], order[i]];
        const value = cost(order);
        if (value < best) {
          best = value;
          improved = true;
        } else {
          [order[i], order[j]] = [order[j], order[i]];
        }
      }
    }
    if (!improved) break;
  }
  return order;
}

/** The edges drawn by default: those touching the centre (and loops on it). */
export function centreEdges(graph) {
  const centre = (graph.nodes.find((node) => node.centre) || {}).id;
  return graph.edges.filter((edge) => edge.from === centre || edge.to === centre);
}

function edgeKey(edge) {
  return edge.id ? `id:${edge.id}` : `${edge.kind}\u0000${edge.from}\u0000${edge.to}\u0000${edge.name || ""}`;
}

/**
 * A neighbourhood with one neighbour expanded in place: ``expansion`` is that neighbour's own
 * neighbourhood answer. Returns {nodes, edges, added} -- the concepts new to the drawing
 * (``added``, in the expansion's order) and every edge of the expansion not drawn yet.
 */
export function mergeExpansion(graph, expansion) {
  const have = new Set(graph.nodes.map((node) => node.id));
  const added = expansion.nodes.filter((node) => !have.has(node.id))
    .map((node) => ({ ...node, centre: false, expanded: true }));
  const keys = new Set(graph.edges.map(edgeKey));
  const edges = [...graph.edges];
  for (const edge of expansion.edges) {
    if (!keys.has(edgeKey(edge))) {
      keys.add(edgeKey(edge));
      edges.push({ ...edge, expanded: true });
    }
  }
  return { nodes: [...graph.nodes, ...added], edges, added: added.map((node) => node.id) };
}

/** Put the concepts ``added`` on an arc outside the neighbour ``id``: the arc's middle is on
 * the neighbour's direction from the centre, its radius the neighbour's distance plus three
 * node heights, its spacing the widest box; the radius grows until nothing overlaps. */
function placeArc(placed, id, added) {
  const anchor = placed.get(id);
  if (!anchor || added.length === 0) return;
  const theta = Math.atan2(anchor.y, anchor.x);
  const boxes = () => [...placed.values()].filter((node) => !added.includes(node.id))
    .map((node) => box(node.x, node.y, node.w, node.h));
  const fixed = boxes();
  const widest = Math.max(...added.map((nid) => placed.get(nid).w));
  let radius = Math.hypot(anchor.x, anchor.y) + 3 * NODE_H;
  for (let attempt = 0; attempt < 80; attempt += 1) {
    const step = Math.min((widest + 24) / radius, (2 * Math.PI) / Math.max(added.length, 1));
    const first = theta - (step * (added.length - 1)) / 2;
    added.forEach((nid, i) => {
      const node = placed.get(nid);
      node.x = Math.cos(first + step * i) * radius;
      node.y = Math.sin(first + step * i) * radius;
    });
    const mine = added.map((nid) => placed.get(nid)).map((node) => box(node.x, node.y, node.w, node.h));
    const clash = mine.some((a, i) => fixed.some((b) => overlaps(a, b, 16)) ||
      mine.slice(i + 1).some((b) => overlaps(a, b, 16)));
    if (!clash) return;
    radius *= 1.08;
  }
}

/**
 * The geometry of a neighbourhood answer: {width, height, viewBox, nodes, edges, labelled}.
 * ``edges`` has one entry per pair of related concepts: ``indexes`` (the relations it
 * draws, into ``graph.edges``), ``path``, ``mid``, ``forward`` / ``backward`` (whether a
 * relation runs from the first end to the second, or back), and, when labels are shown,
 * ``label`` {x, y, w, h, cx, cy, lines, full, leader}.
 */
export function layoutGraph(graph, options = {}) {
  const { all: showAll = true, expand = null } = options;
  const centreId = (graph.nodes.find((node) => node.centre) || {}).id;
  const order = ringOrder(graph);
  let source = graph;
  let added = [];
  if (expand && expand.graph) {
    const merged = mergeExpansion(graph, expand.graph);
    source = { ...graph, nodes: merged.nodes, edges: merged.edges };
    added = merged.added;
  }
  const placed = placeNodes({ ...source, nodes: source.nodes.filter((node) => !node.expanded) }, order);
  for (const node of source.nodes.filter((item) => item.expanded)) {
    const label = clip(node.name, LABEL_CHARS);
    const sub = `${word(KIND_TEXT, node.kind)} · ${node.tables} 张表`;
    const w = Math.max(textWidth(label, NODE_FONT), textWidth(sub, SUB_FONT)) + 24;
    placed.set(node.id, { id: node.id, name: node.name, centre: false, expanded: true, x: 0, y: 0, w, h: NODE_H, label, sub });
  }
  if (expand) placeArc(placed, expand.id, added);
  if (expand && placed.has(expand.id)) placed.get(expand.id).open = true;
  const nodeBoxes = [...placed.values()].map((node) => box(node.x, node.y, node.w, node.h));
  const labelled = placed.size <= EDGE_LABELS_UP_TO;
  // drawn: the centre's edges; with ``all``, every edge between drawn concepts; with an
  // expanded neighbour, its edges too. Labels go on the centre's edges only; the others
  // carry their relations in the line's tooltip.
  const drawn = (edge) => showAll || edge.from === centreId || edge.to === centreId ||
    (expand && (edge.from === expand.id || edge.to === expand.id));
  const bundles = new Map();
  source.edges.forEach((edge, index) => {
    if (!placed.has(edge.from) || !placed.has(edge.to) || !drawn(edge)) return;
    const [p, q] = edge.from <= edge.to ? [edge.from, edge.to] : [edge.to, edge.from];
    const key = `${p}\u0000${q}`;
    if (!bundles.has(key)) bundles.set(key, { p, q, indexes: [] });
    bundles.get(key).indexes.push(index);
  });
  const edges = [];
  const curves = [];
  const extents = [];
  for (const bundle of bundles.values()) {
    const a = placed.get(bundle.p);
    const b = placed.get(bundle.q);
    const members = bundle.indexes.map((i) => source.edges[i]);
    let path;
    let mid;
    let curve = null;
    if (a === b) {
      const top = a.y - a.h / 2;
      path = `M ${a.x - 16} ${top} C ${a.x - 46} ${top - 44}, ${a.x + 46} ${top - 44}, ${a.x + 16} ${top}`;
      mid = { x: a.x, y: top - 33 };
      extents.push(box(a.x, top - 33, 70, 2));
    } else {
      // a line between two neighbours bends away from the centre, so it does not cross
      // the concept in the middle; a line from the centre runs straight
      let control = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      if (!a.centre && !b.centre) {
        const length = Math.hypot(control.x, control.y);
        const reach = Math.max(80, Math.hypot(b.x - a.x, b.y - a.y) * 0.3);
        const out = length > 1 ? { x: control.x / length, y: control.y / length }
          : { x: -(b.y - a.y), y: b.x - a.x };
        const norm = Math.hypot(out.x, out.y) || 1;
        control = { x: control.x + (out.x / norm) * reach, y: control.y + (out.y / norm) * reach };
      }
      const from = boxEdge(control, a);
      const to = boxEdge(control, b);
      curve = { from, control, to };
      path = `M ${from.x} ${from.y} Q ${control.x} ${control.y} ${to.x} ${to.y}`;
      mid = { x: 0.25 * from.x + 0.5 * control.x + 0.25 * to.x, y: 0.25 * from.y + 0.5 * control.y + 0.25 * to.y };
      curves.push({ bundle: edges.length, points: samples(curve) });
    }
    edges.push({
      indexes: bundle.indexes, from: bundle.p, to: bundle.q, path, mid,
      forward: members.some((e) => e.kind !== "role" && e.from === bundle.p && e.to === bundle.q),
      backward: members.some((e) => e.kind !== "role" && e.from === bundle.q && e.to === bundle.p),
      role: members.every((e) => e.kind === "role"),
      joined: members.some((e) => Boolean((e.joins && e.joins.count) || (e.keys && e.keys.length))),
      central: bundle.p === centreId || bundle.q === centreId,
      label: null,
    });
  }
  const labels = [];
  if (labelled) {
    edges.forEach((edge, index) => {
      if (!edge.central) return;
      const { lines, full } = bundleLines(edge.indexes.map((i) => source.edges[i]));
      const others = curves.filter((curve) => curve.bundle !== index).flatMap((curve) => curve.points);
      edge.label = placeLabel(lines, full, edge.mid, nodeBoxes, labels, others);
      labels.push(edge.label);
    });
  }
  const leaders = labels.filter((label) => label.leader)
    .map((label) => box(label.leader.x, label.leader.y, 1, 1));
  const all = [...nodeBoxes, ...labels, ...extents, ...leaders];
  const minX = Math.min(...all.map((b) => b.x)) - PAD;
  const minY = Math.min(...all.map((b) => b.y)) - PAD;
  const maxX = Math.max(...all.map((b) => b.x + b.w)) + PAD;
  const maxY = Math.max(...all.map((b) => b.y + b.h)) + PAD;
  const width = Math.ceil(maxX - minX);
  const height = Math.ceil(maxY - minY);
  return {
    width, height, viewBox: `${Math.floor(minX)} ${Math.floor(minY)} ${width} ${height}`,
    nodes: [...placed.values()], edges, labelled, source,
    hidden: showAll ? 0 : source.edges.filter((edge) => placed.has(edge.from) && placed.has(edge.to) && !drawn(edge)).length,
  };
}

/**
 * A label's box: on its own line's middle when that spot is free, else the nearest free
 * spot found walking outward in rings. A spot is free when the box meets no concept and
 * no label already placed; within the first rings it must also keep off the other lines.
 * The walk goes on until it finds one: past every box drawn, every spot is free, so a
 * label is always placed and never on another.
 */
function placeLabel(lines, full, mid, nodeBoxes, labels, otherPoints) {
  const w = Math.max(...lines.map((line) => textWidth(line, LABEL_FONT))) + 10;
  const h = lines.length * LABEL_LINE + 4;
  const free = (candidate, strict) => {
    if (nodeBoxes.some((b) => overlaps(candidate, b, 4))) return false;
    if (labels.some((b) => overlaps(candidate, b, 3))) return false;
    return !strict || !otherPoints.some((point) => inside(candidate, point, 2));
  };
  const at = (radius, step, steps) => {
    const angle = (2 * Math.PI * step) / steps;
    const x = mid.x + Math.cos(angle) * radius;
    const y = mid.y + Math.sin(angle) * radius;
    return { ...box(x, y, w, h), cx: x, cy: y };
  };
  let found = null;
  for (const strict of [true, false]) {
    for (let ring = 0; !found && ring < (strict ? 12 : 4000); ring += 1) {
      const radius = ring * 10;
      const steps = ring === 0 ? 1 : Math.max(8, Math.round((2 * Math.PI * radius) / 18));
      for (let step = 0; step < steps; step += 1) {
        const candidate = at(radius, step, steps);
        if (free(candidate, strict)) {
          found = candidate;
          break;
        }
      }
    }
    if (found) break;
  }
  const label = { ...found, lines, full, leader: null };
  if (Math.hypot(label.cx - mid.x, label.cy - mid.y) > LEADER_FROM) {
    label.leader = { x: mid.x, y: mid.y };
  }
  return label;
}

function el(tag, attrs, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs || {})) node.setAttribute(name, String(value));
  for (const child of children) {
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** One relation in words, for a tooltip: participations name their role. */
export function relationTitle(edge, names) {
  const from = names.get(edge.from) || edge.from;
  const to = names.get(edge.to) || edge.to;
  if (edge.kind === "role") return `${from} 是 ${to} 承担的角色${edge.name ? `（${edge.name}）` : ""}`;
  if (edge.kind === "participation") return `${from} 的参与者：${to}（角色名 ${edge.name || "—"}）`;
  const kind = word(RELATION_KIND_TEXT, edge.kind);
  return `${from} ${edge.name || ""} ${to}（${kind}）`;
}

/**
 * The SVG for a neighbourhood answer ({nodes, edges}). Options: ``all`` (draw the edges
 * between neighbours too; default only the centre's), ``expand`` ({id, graph}: a neighbour
 * expanded in place), ``onNode`` (called with a concept id when a box, not its name, is
 * clicked or Enter is pressed on it). A concept's name links to its view. Drawn at its
 * natural size; ``zoomable`` wraps it for zoom and pan.
 */
export function drawGraph(graph, options = {}) {
  const layout = layoutGraph(graph, { all: false, ...options });
  const source = layout.source;
  const names = new Map(source.nodes.map((node) => [node.id, node.name]));
  const svg = el("svg", {
    viewBox: layout.viewBox, width: layout.width, height: layout.height, role: "img",
    "aria-label": `关系图：${graph.nodes.length} 个概念，${graph.edges.length} 条关系`,
  });
  svg.append(el("defs", {},
    el("marker", { id: "arrow", viewBox: "0 0 10 10", refX: 10, refY: 5, markerWidth: 7,
      markerHeight: 7, orient: "auto-start-reverse" },
    el("path", { d: "M 0 0 L 10 5 L 0 10 z", class: "arrow" }))));
  const lines = el("g", {});
  const labels = el("g", {});
  for (const placed of layout.edges) {
    const title = placed.indexes.map((i) => relationTitle(source.edges[i], names)).join("\n");
    const cls = "edge" + (placed.role ? " role" : "") + (placed.joined ? " joined" : "") +
      (placed.central ? "" : " side");
    const line = el("path", { d: placed.path, class: cls });
    if (placed.forward) line.setAttribute("marker-end", "url(#arrow)");
    if (placed.backward) line.setAttribute("marker-start", "url(#arrow)");
    lines.append(el("g", {}, el("title", {}, title), line));
    const label = placed.label;
    if (!label) continue;
    const group = el("g", { class: "edge-label" }, el("title", {}, title));
    if (label.leader) {
      group.append(el("line", { x1: label.leader.x, y1: label.leader.y, x2: label.cx, y2: label.cy, class: "leader" }));
    }
    group.append(el("rect", { x: label.x, y: label.y, width: label.w, height: label.h, rx: 3 }));
    label.lines.forEach((text, i) => {
      group.append(el("text", { x: label.cx, y: label.y + 2 + LABEL_LINE * (i + 1) - 4, "text-anchor": "middle" }, text));
    });
    labels.append(group);
  }
  svg.append(lines);
  const nodes = el("g", {});
  for (const node of layout.nodes) {
    const rect = el("rect", { x: node.x - node.w / 2, y: node.y - node.h / 2, width: node.w, height: node.h, rx: 6 });
    const anchor = el("a", { href: href("concept", node.id) },
      el("text", { x: node.x, y: node.y - 3, "text-anchor": "middle" }, node.label));
    const cls = "node" + (node.centre ? " centre" : "") + (node.expanded ? " added" : "") + (node.open ? " open" : "");
    const group = el("g", { class: cls }, el("title", {}, `${node.name}（${node.id}）`), rect, anchor,
      el("text", { x: node.x, y: node.y + 13, "text-anchor": "middle", class: "sub" }, node.sub));
    if (options.onNode && !node.centre) {
      group.setAttribute("tabindex", "0");
      group.setAttribute("role", "button");
      group.setAttribute("aria-label", `${node.open ? "收起" : "展开"}「${node.name}」的相关概念`);
      const act = (event) => {
        if (event.target.closest && event.target.closest("a")) return; // the name opens its page
        event.preventDefault();
        options.onNode(node.id);
      };
      group.addEventListener("click", act);
      group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") act(event); });
    }
    nodes.append(group);
  }
  svg.append(nodes);
  svg.append(labels); // last: a label is never under a line or a node
  return svg;
}

/**
 * A drawn SVG inside a box that zooms (wheel, the +/− buttons) and pans (drag the
 * background) by changing the SVG's viewBox; the layout is never recomputed.
 */
export function zoomable(svg) {
  const start = svg.getAttribute("viewBox").split(/\s+/).map(Number);
  let view = [...start];
  const set = () => svg.setAttribute("viewBox", view.map((v) => Math.round(v * 10) / 10).join(" "));
  const zoom = (factor) => {
    const [x, y, w, h] = view;
    const nw = Math.min(start[2] * 4, Math.max(start[2] / 4, w * factor));
    const nh = (nw / w) * h;
    view = [x + (w - nw) / 2, y + (h - nh) / 2, nw, nh];
    set();
  };
  svg.addEventListener("wheel", (event) => {
    event.preventDefault();
    zoom(event.deltaY > 0 ? 1.15 : 1 / 1.15);
  }, { passive: false });
  let drag = null;
  svg.addEventListener("pointerdown", (event) => {
    if (event.target !== svg) return; // only the background pans
    drag = { x: event.clientX, y: event.clientY, view: [...view] };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener("pointermove", (event) => {
    if (!drag) return;
    const scale = view[2] / (svg.clientWidth || view[2]);
    view = [drag.view[0] - (event.clientX - drag.x) * scale, drag.view[1] - (event.clientY - drag.y) * scale, view[2], view[3]];
    set();
  });
  svg.addEventListener("pointerup", () => { drag = null; });
  const button = (label, title, onclick) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.title = title;
    b.addEventListener("click", onclick);
    return b;
  };
  const bar = document.createElement("div");
  bar.className = "graph-tools";
  bar.append(button("+", "放大", () => zoom(1 / 1.25)), button("−", "缩小", () => zoom(1.25)),
    button("复位", "回到原来大小", () => { view = [...start]; set(); }));
  return bar;
}

// ------------------------------------------------------------------ the whole-catalog map

const BLOCK_PAD = 28;
const BLOCK_TITLE = 30;
const MAP_ROW_WIDTH = 1500;

/**
 * The whole catalog (``/api/graph``): each domain a block, its concepts on a ring inside
 * (one concept: in the middle), blocks left to right in rows. Lines are straight between
 * boxes. Returns {width, height, viewBox, blocks, nodes, edges}; ``edges`` one per related
 * pair with the relations' indexes into ``graph.edges``.
 */
export function layoutMap(graph) {
  const groups = new Map((graph.domains || []).map((d) => [d.id, { id: d.id, name: d.name, nodes: [] }]));
  for (const node of graph.nodes) {
    const key = node.domain && node.domain.id;
    if (!groups.has(key)) groups.set(key, { id: key || "", name: (node.domain && node.domain.name) || "（无业务域）", nodes: [] });
    groups.get(key).nodes.push(node);
  }
  const blocks = [];
  const nodes = [];
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  for (const group of groups.values()) {
    if (!group.nodes.length) continue;
    const local = group.nodes.map((node) => {
      const label = clip(node.name, LABEL_CHARS);
      const sub = `${word(KIND_TEXT, node.kind)} · ${node.tables} 张表`;
      const w = Math.max(textWidth(label, NODE_FONT), textWidth(sub, SUB_FONT)) + 24;
      return { id: node.id, name: node.name, label, sub, w, h: NODE_H, x: 0, y: 0, domain: group.id };
    });
    const n = local.length;
    if (n > 1) {
      let r = Math.max(70, n * 22);
      for (let attempt = 0; attempt < 60; attempt += 1) {
        local.forEach((node, i) => {
          const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
          node.x = Math.cos(angle) * r * 1.5;
          node.y = Math.sin(angle) * r;
        });
        const boxes = local.map((node) => box(node.x, node.y, node.w, node.h));
        if (!boxes.some((a, i) => boxes.slice(i + 1).some((b) => overlaps(a, b, 18)))) break;
        r *= 1.1;
      }
    }
    const minX = Math.min(...local.map((node) => node.x - node.w / 2));
    const maxX = Math.max(...local.map((node) => node.x + node.w / 2));
    const minY = Math.min(...local.map((node) => node.y - node.h / 2));
    const maxY = Math.max(...local.map((node) => node.y + node.h / 2));
    const w = Math.max(maxX - minX, textWidth(group.name, NODE_FONT)) + 2 * BLOCK_PAD;
    const h = maxY - minY + 2 * BLOCK_PAD + BLOCK_TITLE;
    if (x > 0 && x + w > MAP_ROW_WIDTH) {
      x = 0;
      y += rowHeight + BLOCK_PAD;
      rowHeight = 0;
    }
    const block = { id: group.id, name: group.name, x, y, w, h, count: n };
    blocks.push(block);
    const offsetX = x + BLOCK_PAD - minX + (w - 2 * BLOCK_PAD - (maxX - minX)) / 2;
    const offsetY = y + BLOCK_PAD + BLOCK_TITLE - minY;
    for (const node of local) nodes.push({ ...node, x: node.x + offsetX, y: node.y + offsetY });
    x += w + BLOCK_PAD;
    rowHeight = Math.max(rowHeight, h);
  }
  const placed = new Map(nodes.map((node) => [node.id, node]));
  const pairs = new Map();
  graph.edges.forEach((edge, index) => {
    if (!placed.has(edge.from) || !placed.has(edge.to) || edge.from === edge.to) return;
    const [p, q] = edge.from <= edge.to ? [edge.from, edge.to] : [edge.to, edge.from];
    const key = `${p}\u0000${q}`;
    if (!pairs.has(key)) pairs.set(key, { from: p, to: q, indexes: [] });
    pairs.get(key).indexes.push(index);
  });
  const edges = [...pairs.values()].map((pair) => {
    const a = placed.get(pair.from);
    const b = placed.get(pair.to);
    const from = boxEdge(b, a);
    const to = boxEdge(a, b);
    return { ...pair, x1: from.x, y1: from.y, x2: to.x, y2: to.y,
      mid: { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 }, across: a.domain !== b.domain };
  });
  const width = Math.ceil(Math.max(...blocks.map((b) => b.x + b.w), 0));
  const height = Math.ceil(Math.max(...blocks.map((b) => b.y + b.h), 0));
  return { width, height, viewBox: `0 0 ${width} ${height}`, blocks, nodes, edges };
}

/**
 * The map's SVG. Lines across domains are faint; hovering or focusing a concept lights its
 * lines and shows their relation names; clicking one calls ``onSelect`` (the side panel).
 */
export function drawMap(graph, { onSelect } = {}) {
  const layout = layoutMap(graph);
  const names = new Map(graph.nodes.map((node) => [node.id, node.name]));
  const svg = el("svg", { viewBox: layout.viewBox, width: layout.width, height: layout.height, role: "img",
    "aria-label": `全局图：${graph.nodes.length} 个概念，${graph.edges.length} 条关系` });
  const back = el("g", {});
  for (const block of layout.blocks) {
    back.append(el("g", { class: "map-block" },
      el("rect", { x: block.x, y: block.y, width: block.w, height: block.h, rx: 10 }),
      el("text", { x: block.x + 14, y: block.y + 22 }, `${block.name}（${block.count}）`)));
  }
  const lines = el("g", {});
  const labels = el("g", {});
  const byNode = new Map();
  for (const edge of layout.edges) {
    const title = edge.indexes.map((i) => relationTitle(graph.edges[i], names)).join("\n");
    const line = el("line", { x1: edge.x1, y1: edge.y1, x2: edge.x2, y2: edge.y2,
      class: "map-edge" + (edge.across ? " across" : "") });
    const label = el("text", { x: edge.mid.x, y: edge.mid.y - 3, "text-anchor": "middle", class: "map-label" },
      clip(bundleLines(edge.indexes.map((i) => graph.edges[i])).lines.join(" / "), 24));
    lines.append(el("g", {}, el("title", {}, title), line));
    labels.append(label);
    for (const id of [edge.from, edge.to]) {
      if (!byNode.has(id)) byNode.set(id, []);
      byNode.get(id).push(line, label);
    }
  }
  const light = (id, on) => (byNode.get(id) || []).forEach((item) => item.classList.toggle("hot", on));
  const nodes = el("g", {});
  for (const node of layout.nodes) {
    const group = el("g", { class: "node", tabindex: 0, role: "button", "aria-label": `${node.name}：看摘要` },
      el("title", {}, `${node.name}（${node.id}）`),
      el("rect", { x: node.x - node.w / 2, y: node.y - node.h / 2, width: node.w, height: node.h, rx: 6 }),
      el("text", { x: node.x, y: node.y - 3, "text-anchor": "middle" }, node.label),
      el("text", { x: node.x, y: node.y + 13, "text-anchor": "middle", class: "sub" }, node.sub));
    group.addEventListener("mouseenter", () => light(node.id, true));
    group.addEventListener("mouseleave", () => light(node.id, false));
    group.addEventListener("focus", () => light(node.id, true));
    group.addEventListener("blur", () => light(node.id, false));
    const pick = () => onSelect && onSelect(node.id);
    group.addEventListener("click", pick);
    group.addEventListener("keydown", (event) => { if (event.key === "Enter") pick(); });
    nodes.append(group);
  }
  svg.append(back, lines, nodes, labels);
  return svg;
}
