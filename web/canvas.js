const root = document.querySelector("#canvas");
let identity;
let cleanup = () => {};
const send = (type, fields) => window.parent.postMessage({isStreamlitMessage: true, type, ...fields}, "*");
// Tells the page how tall this frame's content is. It is called directly after every draw as well as from
// a resize observer, because Safari does not run observers in a frame that has no height yet.
const reportHeight = () => send("streamlit:setFrameHeight", {height: Math.ceil(root.getBoundingClientRect().height) + 4});
const element = (tag, className, parent, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
};
const button = (parent, text, action, title) => {
  const node = element("button", "", parent, text);
  node.type = "button";
  if (title) node.title = title;
  node.addEventListener("click", action);
  return node;
};
const svg = (tag, attrs, parent, label) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (label !== undefined) node.textContent = label;
  if (parent) parent.append(node);
  return node;
};
const basename = path => path.slice(path.lastIndexOf("/") + 1);
const dirname = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
const FILE_ICON = "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z M14 3v5h5";
const FOLDER_ICON = "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z";
// Card sizes are fixed per kind so the layout never depends on font loading.
// rows: the most cards stacked in one column. gapX and gapY: space between columns and between cards.
const CARD = {
  rich: {rows: 3, gapX: 124, gapY: 18},
  simple: {rows: 5, gapX: 132, gapY: 26},
  compact: {rows: 10, gapX: 104, gapY: 10},
};
const PREVIEW_LINE = 17;
// Links attach to a card at points at least PORT_GAP apart, kept PORT_MARGIN clear of its corners.
const PORT_GAP = 10, PORT_MARGIN = 16, PORT_SPREAD = 22, GAP_PAD = 8;
const MUTUAL = "#ffffff";
// Declaration tags: an estimated width decides up front whether two names share a row.
const TAG_ROOM = 186, TAG_GAP = 5;
const tagWidth = name => Math.min(TAG_ROOM, name.length * 6.9 + 18);
const tagRows = names => !names?.length ? 0 :
  names.length > 1 && tagWidth(names[0]) + TAG_GAP + tagWidth(names[1]) > TAG_ROOM ? 2 : 1;
// A file's own description takes one or two lines, judged by its length against the card width.
const ABOUT_LINE = 16;
const aboutRows = (text, perLine) => !text ? 0 : text.length > perLine ? 2 : 1;
// A file name is shown in full, on up to three lines, judged by its length against the card width.
const nameRows = (name, perLine) => Math.min(3, Math.ceil(name.length / perLine));

// Layered left-to-right layout: every import points from one column to a column further right.
// Returns each node's box and a function that draws the link between two nodes.
// `mode` is "layered" for that rule, "direct" for a focus with only its own neighbours, and "hops" for a
// walkthrough, where each column is one hop further from the focus.
function layoutGraph(graph, focus, sizeOf, metrics, mode) {
  const direct = mode === "direct";
  const paths = graph.nodes.map(node => node.path);
  const edges = graph.edges.filter(([source, target]) => source !== target);
  const key = (source, target) => source + "\n" + target;
  const group = (map, id, value) => map.has(id) ? map.get(id).push(value) : map.set(id, [value]);

  // 1. Rank by longest path. A link that closes an import cycle is left out of the ranking only.
  const imports = new Map();
  for (const [source, target] of edges) group(imports, source, target);
  const cyclic = new Set(), seen = new Map();
  const visit = path => {
    seen.set(path, "open");
    for (const next of imports.get(path) || []) {
      if (seen.get(next) === "open") cyclic.add(key(path, next));
      else if (!seen.has(next)) visit(next);
    }
    seen.set(path, "done");
  };
  for (const path of [focus, ...paths]) if (!seen.has(path)) visit(path);
  const after = new Map(), waiting = new Map(paths.map(path => [path, 0]));
  for (const [source, target] of edges) {
    if (cyclic.has(key(source, target))) continue;
    // A graph of only the focus and its direct neighbours keeps them in one column a side: files that
    // use it, the focus, files it uses. Links between the neighbours are drawn but do not move them.
    if (direct && source !== focus && target !== focus) continue;
    group(after, source, target);
    waiting.set(target, waiting.get(target) + 1);
  }
  const rank = new Map(paths.map(path => [path, 0]));
  const sources = mode === "hops" ? [] : paths.filter(path => !waiting.get(path));
  for (const queue = [...sources]; queue.length;) {
    const path = queue.shift();
    for (const next of after.get(path) || []) {
      rank.set(next, Math.max(rank.get(next), rank.get(path) + 1));
      waiting.set(next, waiting.get(next) - 1);
      if (!waiting.get(next)) queue.push(next);
    }
  }
  // A file nothing imports sits right before the nearest file it imports, which keeps its links short.
  for (const path of sources) {
    if (after.has(path)) rank.set(path, Math.min(...after.get(path).map(next => rank.get(next))) - 1);
  }

  if (mode === "hops") {
    // A walkthrough reveals one hop at a time, so its columns follow the hops: files the focus reaches
    // by importing go right, its importers go left, each one column further out per hop.
    const hops = new Map(graph.nodes.map(node => [node.path, node.hops])), side = new Map([[focus, 1]]);
    const beside = new Map();
    for (const [source, target] of edges) {
      group(beside, source, target);
      group(beside, target, source);
    }
    for (const node of [...graph.nodes].sort((a, b) => a.hops - b.hops)) {
      if (node.path === focus) continue;
      // A file reached by turning back (an importer of an import) stays on the side it was reached from.
      const from = (beside.get(node.path) || []).find(other => hops.get(other) === node.hops - 1 && side.has(other));
      side.set(node.path, Math.sign(node.layer) || (from ? side.get(from) : 1));
      rank.set(node.path, side.get(node.path) * node.hops);
    }
  }

  // 2. Turn ranks into columns. A rank with too many cards for one column continues in the next.
  const columns = [], column = new Map();
  for (const level of [...new Set(rank.values())].sort((a, b) => a - b)) {
    const members = paths.filter(path => rank.get(path) === level)
      .sort((a, b) => Number(after.has(a)) - Number(after.has(b)));
    const rows = Math.ceil(members.length / Math.ceil(members.length / metrics.rows)), parts = [];
    for (let start = 0; start < members.length; start += rows) parts.push(members.slice(start, start + rows));
    // Left of a focus, the first and most connected column sits nearest to it.
    if (direct && level < rank.get(focus)) parts.reverse();
    for (const part of parts) {
      part.forEach(path => column.set(path, columns.length));
      columns.push(part);
    }
  }

  // 3. One link per pair of files, whichever way the imports run. A link that skips columns gets a lane
  //    in each column it passes, so it runs through a gap between cards. Links into the same file share a lane.
  const pairs = new Map();
  for (const [source, target, count = 1] of edges) {
    const reverse = pairs.get(key(target, source));
    if (reverse) Object.assign(reverse, {mutual: true, backCount: count});
    else pairs.set(key(source, target), {source, target, count, backCount: 0, mutual: false});
  }
  const links = [...pairs.values()];
  const lanes = new Map(), segments = new Map(), ports = new Map(), focusColumn = column.get(focus);
  const ownLane = new Map();   // in a graph of the focus and its neighbours: the focus link each lane carries
  const attach = (path, side, link) => {
    if (!ports.has(path)) ports.set(path, {left: [], right: []});
    ports.get(path)[side].push(link);
  };
  for (const link of links) {
    const from = column.get(link.source), to = column.get(link.target);
    if (from === to) {
      // Two files in one column link by a curve beside it, on the side away from the focus.
      link.side = from < focusColumn ? "left" : "right";
      attach(link.source, link.side, link);
      attach(link.target, link.side, link);
      continue;
    }
    [link.left, link.right] = from < to ? [link.source, link.target] : [link.target, link.source];
    // Around a focus, each of its links that passes a column has a lane of its own there. Elsewhere links
    // into the same file share one.
    const own = direct && (link.source === focus || link.target === focus);
    const bundle = own ? "•" + key(link.left, link.right) : from < to || link.mutual ? "→" + link.right : "←" + link.left;
    link.ids = [link.left];
    for (let at = Math.min(from, to) + 1; at < Math.max(from, to); at++) {
      const id = bundle + "\n" + at;
      if (!lanes.has(id)) {
        lanes.set(id, at);
        columns[at].push(id);
        if (own) ownLane.set(id, link);
      }
      link.ids.push(id);
    }
    link.ids.push(link.right);
    attach(link.left, "right", link);
    attach(link.right, "left", link);
    // Where only the focus's own links are drawn, they alone decide the order within each column.
    if (direct && link.source !== focus && link.target !== focus) continue;
    for (let i = 1; i < link.ids.length; i++) segments.set(key(link.ids[i - 1], link.ids[i]), [link.ids[i - 1], link.ids[i]]);
  }

  // 4. Order each column by the average position of its neighbours in the column beside it
  //    (barycenter method), sweeping right then left, and keep the order with the fewest crossings.
  const beside = {left: new Map(), right: new Map()};
  for (const [a, b] of segments.values()) {
    group(beside.right, a, b);
    group(beside.left, b, a);
  }
  const place = new Map();
  const number = list => list.forEach((id, index) => place.set(id, (index + .5) / list.length));
  const columnOf = id => lanes.has(id) ? lanes.get(id) : column.get(id);
  const crossings = () => {
    const gaps = new Map();
    for (const [a, b] of segments.values()) group(gaps, columnOf(a), [place.get(a), place.get(b)]);
    let total = 0;
    for (const lines of gaps.values()) {
      for (let i = 0; i < lines.length; i++) {
        for (let j = i + 1; j < lines.length; j++) {
          if ((lines[i][0] - lines[j][0]) * (lines[i][1] - lines[j][1]) < 0) total++;
        }
      }
    }
    return total;
  };
  const sweep = (order, side) => {
    for (const at of order) {
      const score = new Map(columns[at].map(id => {
        const linked = beside[side].get(id);
        return [id, linked ? linked.reduce((sum, other) => sum + place.get(other), 0) / linked.length : place.get(id)];
      }));
      columns[at].sort((a, b) => score.get(a) - score.get(b) || place.get(a) - place.get(b));
      number(columns[at]);
    }
  };
  columns.forEach(number);
  const every = columns.map((_, index) => index);
  if (direct) {
    // Around a focus the cards keep the order they came in, most connected first. Where a side needs a
    // second column, each of its links passes the first column through the gap beside its own row, so
    // no two share a lane and none cross.
    const cardsIn = at => columns[at].filter(id => !lanes.has(id));
    for (const at of every) {
      if (at === focusColumn) continue;
      const cards = cardsIn(at), row = new Map(cards.map((id, index) => [id, (index + .5) / cards.length]));
      for (const id of columns[at]) {
        if (!lanes.has(id)) continue;
        const link = ownLane.get(id);
        if (!link) {
          row.set(id, 2);   // a lane shared by links that are hidden until a card is pointed at goes last
          continue;
        }
        const end = at > focusColumn ? link.right : link.left, peers = cardsIn(column.get(end));
        row.set(id, (peers.indexOf(end) + .5) / peers.length + .001 * Math.abs(column.get(end) - at));
      }
      columns[at].sort((a, b) => row.get(a) - row.get(b));
    }
  } else {
    let best = columns.map(list => [...list]), fewest = crossings();
    for (let pass = 0; pass < 8 && fewest; pass++) {
      sweep(every.slice(1), "left");
      sweep(every.slice(0, -1).reverse(), "right");
      const count = crossings();
      if (count < fewest) {
        fewest = count;
        best = columns.map(list => [...list]);
      }
    }
    columns.forEach((list, index) => list.splice(0, list.length, ...best[index]));
  }

  // 5. Coordinates: columns left to right, each stacked with the same gaps and centred on the row axis.
  //    A card grows taller when its links need more room along its edge.
  const nodes = new Map(graph.nodes.map(node => [node.path, node]));
  const heightOf = path => {
    const most = ports.has(path) ? Math.max(ports.get(path).left.length, ports.get(path).right.length) : 0;
    return Math.max(sizeOf(nodes.get(path))[1], (most - 1) * PORT_GAP + 2 * PORT_MARGIN);
  };
  const boxes = new Map(), points = new Map(), middles = [], widths = [];
  const beside_lane = Math.max(metrics.gapY / 2, 14);
  let edge = 0, top = 0, bottom = 0;
  columns.forEach((list, at) => {
    const width = Math.max(...list.filter(id => !lanes.has(id)).map(id => sizeOf(nodes.get(id))[0]));
    const x = edge + width / 2;
    middles.push(x);
    widths.push(width);
    edge += width + metrics.gapX;
    let y = 0, last = null;
    const placed = list.map(id => {
      const lane = lanes.has(id), height = lane ? 0 : heightOf(id);
      if (last) y += last.height / 2 + height / 2 + (last.lane && lane ? 10 : last.lane || lane ? beside_lane : metrics.gapY);
      last = {id, lane, height, y};
      return last;
    });
    const shift = (placed[0].y - placed[0].height / 2 + last.y + last.height / 2) / 2;
    for (const item of placed) {
      const centre = item.y - shift;
      top = Math.min(top, centre - item.height / 2);
      bottom = Math.max(bottom, centre + item.height / 2);
      if (item.lane) points.set(item.id, {x, y: centre, column: at});
      else boxes.set(item.id, {x, y: centre, w: sizeOf(nodes.get(item.id))[0], h: item.height, column: at,
        layer: nodes.get(item.id).layer});
    }
  });

  // 6. Each link gets its own point on a card's edge, at least ten pixels from the next. On every edge the
  //    points run top to bottom in the order of where their links lead, so links leaving a card never cross.
  const far = (link, path) => boxes.get(link.source === path ? link.target : link.source).y;
  const lead = (link, path) => {
    if (!link.ids) return far(link, path);
    const next = path === link.left ? link.ids[1] : link.ids[link.ids.length - 2];
    return (points.get(next) || boxes.get(next)).y;
  };
  for (const [path, sides] of ports) {
    const box = boxes.get(path);
    for (const list of [sides.left, sides.right]) {
      list.sort((a, b) => lead(a, path) - lead(b, path) || far(a, path) - far(b, path));
      const gap = list.length > 1 ? Math.min(PORT_SPREAD, (box.h - 2 * PORT_MARGIN) / (list.length - 1)) : 0;
      list.forEach((link, index) => {
        link.at = link.at || new Map();
        link.at.set(path, box.y + (index - (list.length - 1) / 2) * gap);
      });
    }
  }

  // 7. Paths. Between two columns every link is one smooth curve across the same stretch of the gap, so
  //    links whose ends are in the same order cannot cross. A short level run joins it to each card.
  const curve = (x1, y1, x2, y2) => {
    const mid = (x1 + x2) / 2;
    return " C" + mid + " " + y1 + " " + mid + " " + y2 + " " + x2 + " " + y2;
  };
  const leaving = at => middles[at] + widths[at] / 2 + GAP_PAD, entering = at => middles[at] - widths[at] / 2 - GAP_PAD;
  let leftmost = -40, rightmost = edge - metrics.gapX + 40;
  for (const link of links) {
    if (!link.ids) {
      const a = boxes.get(link.source), b = boxes.get(link.target), out = link.side === "left" ? -1 : 1;
      const ax = a.x + out * a.w / 2, bx = b.x + out * b.w / 2, ay = link.at.get(link.source), by = link.at.get(link.target);
      const reach = (out > 0 ? Math.max(ax, bx) : Math.min(ax, bx)) + out * (30 + Math.min(34, Math.abs(ay - by) / 10));
      leftmost = Math.min(leftmost, reach - 12);
      rightmost = Math.max(rightmost, reach + 12);
      link.path = "M" + ax + " " + ay + " C" + reach + " " + ay + " " + reach + " " + by + " " + bx + " " + by;
      link.heads = {start: link.mutual, end: true};
      link.ends = [[link.source, link.side], [link.target, link.side]];
      continue;
    }
    const a = boxes.get(link.left), b = boxes.get(link.right), into = link.at.get(link.right);
    let px = leaving(a.column), py = link.at.get(link.left), d = "M" + (a.x + a.w / 2) + " " + py + " H" + px;
    for (const id of link.ids.slice(1, -1)) {
      const lane = points.get(id);
      d += curve(px, py, entering(lane.column), lane.y) + " H" + leaving(lane.column);
      px = leaving(lane.column);
      py = lane.y;
    }
    link.path = d + curve(px, py, entering(b.column), into) + " H" + (b.x - b.w / 2);
    // The arrowhead sits at the imported file's end, and at both ends when two files import each other.
    const forward = link.left === link.source;
    link.heads = {start: forward ? link.mutual : true, end: forward ? true : link.mutual};
    link.ends = [[link.left, "right"], [link.right, "left"]];
  }
  return {boxes, links, top, bottom, left: leftmost, right: rightmost + 40};
}

function makeGraph({graph, focus, grouped, walkthrough, cards: kind = "simple", direct = false}) {
  const board = element("section", "board", root);
  const toolbar = element("div", "graphbar", board);
  element("strong", "", toolbar, walkthrough ? "Dependency walkthrough" : grouped ? "Folder dependency graph" : "File dependency graph");
  const unit = grouped ? "folder" : "file";
  const connections = grouped ? "connection" : "import";
  const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
  // Cards that stand for folded files are not files or imports themselves, so the counts leave them out.
  const folded = new Set(graph.nodes.filter(node => node.more).map(node => node.path));
  const tally = element("span", "", toolbar);
  const actions = element("div", "graph-actions", toolbar);
  button(actions, "−", () => zoom(.8), "Zoom out").setAttribute("aria-label", "Zoom out");
  button(actions, "+", () => zoom(1.25), "Zoom in").setAttribute("aria-label", "Zoom in");
  button(actions, "Fit all", () => fit());
  button(actions, "Reset view", () => fit());
  const player = walkthrough ? element("div", "walk-player", board) : null;
  const stage = element("div", "stage", board);
  stage.setAttribute("role", "group");
  stage.setAttribute("aria-label", "Interactive dependency graph");
  const sourceEdges = new Set((graph.source_edges || []).map(edge => JSON.stringify(edge)));
  const scene = svg("svg", {class: "graph"}, stage);
  if (!sourceEdges.size) scene.setAttribute("aria-hidden", "true");
  const importChoices = element("div", "import-choices", board);
  importChoices.hidden = true;
  const layer = element("div", "cards", stage);
  const footer = element("div", "graph-info", board);
  const status = element("span", "graph-status", footer);
  status.setAttribute("aria-live", "polite");
  if (walkthrough) element("span", "graph-key revealed", footer, "Revealed at this hop");
  element("span", "graph-key incoming", footer, "Imported by");
  element("span", "graph-key outgoing", footer, "Imports");
  const both = element("span", "", footer);
  both.style.cssText = "display:inline-flex;align-items:center;gap:8px";
  const sample = svg("svg", {width: 30, height: 12, viewBox: "0 0 30 12", "aria-hidden": "true"}, both);
  svg("path", {d: "M5 6 H25", stroke: MUTUAL, "stroke-width": 1.6}, sample);
  svg("path", {d: "M0 6 L7 2 L7 10 Z M30 6 L23 2 L23 10 Z", fill: MUTUAL}, sample);
  both.append("Uses each other");
  element("span", "graph-key other", footer, "Other imports");
  if (grouped) {
    // Between folders a line stands for every file import across them, and is thicker for more.
    const thick = element("span", "", footer);
    thick.style.cssText = "display:inline-flex;align-items:center;gap:8px";
    const scale = svg("svg", {width: 30, height: 12, viewBox: "0 0 30 12", "aria-hidden": "true"}, thick);
    svg("path", {d: "M0 6 H12", stroke: "#d1d1d1", "stroke-width": 1.2}, scale);
    svg("path", {d: "M17 6 H30", stroke: "#d1d1d1", "stroke-width": 4}, scale);
    thick.append("Thicker line, more file imports");
  }
  const definitions = svg("defs", {}, scene);
  // Each colour has an arrowhead for the end of a link and a mirrored one for its start.
  for (const [id, color] of [["up", "#d1d1d1"], ["down", "#79f181"], ["new", "#f3c969"], ["both", MUTUAL]]) {
    for (const [suffix, shape, refX] of [["", "M0 0 L11 6 L0 12 Z", 10], ["-start", "M11 0 L0 6 L11 12 Z", 1]]) {
      const marker = svg("marker", {id: "arrow-" + id + suffix, markerWidth: 11, markerHeight: 12, refX, refY: 6,
        orient: "auto", markerUnits: "userSpaceOnUse"}, definitions);
      svg("path", {d: shape, fill: color}, marker);
    }
  }
  const viewport = svg("g", {}, scene);

  const metrics = CARD[kind];
  const sizeOf = node => {
    const isFocus = node.path === focus;
    if (node.more) return kind === "compact" ? [196, 40] : kind === "simple" ? [210, 60] : [230, 64];
    if (kind === "compact") return isFocus ? [216, 46] : [196, 40];
    if (kind === "simple") return isFocus ? [236, 112] : [210, 72];
    const lines = node.preview?.lines.length || 0;
    const about = aboutRows(node.about, isFocus ? 44 : 28);
    const file = basename(node.path);
    if (isFocus) return [326, 204 + (nameRows(file, 21) - 1) * 20 + (lines ? 30 + lines * PREVIEW_LINE : 0) +
      (about ? 10 + about * ABOUT_LINE : 0)];
    const rows = tagRows(node.names);
    return [230, 133 + (nameRows(file, 20) - 1) * 18 + (dirname(node.path) ? 16 : 0) +
      (rows ? 9 + rows * 23 + (rows - 1) * TAG_GAP : 0) + (about ? 9 + about * ABOUT_LINE : 0)];
  };

  const {boxes, links: drawn, top, bottom, left, right} = layoutGraph(graph, focus, sizeOf,
    walkthrough || (grouped && direct) ? {...metrics, rows: kind === "compact" ? 10 : 7} : metrics,
    walkthrough ? "hops" : direct ? "direct" : "layered");

  const links = [], nodeElements = new Map();
  let hovered = null, keyboard = null;
  // Line style is always relative to the focus: solid green for its imports, dashed gray for its
  // importers, white with an arrowhead at each end where the two import each other, and a faint solid
  // gray for links between other files. Hovering never recolours a link.
  const heads = link => {
    const tone = link.edge.classList.contains("walk-new") ? "new" : link.tone;
    // A link still being drawn in a walkthrough has no arrowhead yet. It gets one when the line arrives.
    return {"marker-start": link.heads.start && !link.drawing ? "url(#arrow-" + tone + "-start)" : null,
      "marker-end": link.heads.end && !link.drawing ? "url(#arrow-" + tone + ")" : null};
  };
  const mark = link => {
    // Two files that use each other are joined in white, except while theirs is the hop being revealed, in gold.
    if (link.tone === "both") link.edge.style.stroke = link.edge.classList.contains("walk-new") ? "" : MUTUAL;
    let changed = false;
    for (const [name, value] of Object.entries(heads(link))) {
      if (link.edge.getAttribute(name) === value) continue;
      if (value) link.edge.setAttribute(name, value);
      else link.edge.removeAttribute(name);
      changed = true;
    }
    // Safari keeps the old arrowhead until the link is laid out again, so put it back in place afresh.
    if (changed) link.edge.parentNode.insertBefore(link.edge, link.edge.nextSibling);
  };
  const showing = link => !link.edge.classList.contains("walk-hidden") && link.edge.style.display !== "none";
  function highlight() {
    const candidate = hovered || keyboard;
    const active = nodeElements.get(candidate)?.shell.classList.contains("walk-hidden") ? null : candidate;
    let incoming = 0, outgoing = 0;
    const related = new Set([active]);
    for (const link of links) {
      const {source, target, edge} = link, touching = active === source || active === target;
      if (link.stowed) {
        // A link between two other files stays out of the way until one of its cards is pointed at.
        edge.style.display = touching ? "" : "none";
        link.halo.style.display = edge.style.display;
      }
      if (edge.classList.contains("walk-hidden")) continue;
      if (touching) {
        related.add(active === source ? target : source);
        outgoing += active === source ? link.count : link.backCount;
        incoming += active === source ? link.backCount : link.count;
      }
      edge.classList.toggle("incoming", active === target || (touching && link.mutual));
      edge.classList.toggle("outgoing", active === source || (touching && link.mutual));
      edge.classList.toggle("dim", Boolean(active && !touching));
      mark(link);
    }
    // A link glows only where four or fewer links meet each of its cards on that side. More are drawn plain.
    const meeting = new Map();
    const shown = links.filter(showing);
    for (const link of shown) for (const end of link.ends) meeting.set(end.join("\n"), (meeting.get(end.join("\n")) || 0) + 1);
    for (const link of links) link.halo.style.stroke = link.ends.some(end => meeting.get(end.join("\n")) > 4) ? "none" : "";
    for (const [path, {shell}] of nodeElements) shell.classList.toggle("dim", Boolean(active && !related.has(path)));
    const label = active === "." && grouped ? "Repository root" : active;
    status.textContent = active ? label + " · " + incoming + " incoming · " + outgoing + " outgoing shown" :
      sourceEdges.size ? "Select an arrow to open its import in Source. Drag to pan." :
      "Hover or tab to inspect a node. Drag to pan.";
  }
  // The focus file's own links are drawn last so they stay on top where links share a lane.
  const touchesFocus = link => Number(link.source === focus || link.target === focus);
  for (const link of [...drawn].sort((a, b) => touchesFocus(a) - touchesFocus(b))) {
    const {source, target} = link;
    const side = !touchesFocus(link) ? "other" : link.mutual ? "both" : source === focus ? "down" : "up";
    link.tone = side === "down" || side === "both" ? side : "up";
    // The glow is a wider, fainter line under the link. A CSS filter would do it in Chrome, but Safari
    // draws no arrowhead on a filtered path.
    link.halo = svg("path", {d: link.path, class: "halo " + side}, viewport);
    // Arrowheads are set as the link is created: Safari does not draw one added after the link's first layout.
    link.edge = svg("path", {d: link.path, class: "edge " + side, "data-side": side}, viewport);
    for (const [name, value] of Object.entries(heads(link))) if (value) link.edge.setAttribute(name, value);
    if (side === "both") Object.assign(link.edge.style, {stroke: MUTUAL, strokeWidth: "1.6px"});   // see mark()
    // In a graph of the focus and its neighbours, links between the neighbours wait until a card is pointed at.
    link.stowed = direct && side === "other";
    if (link.stowed) Object.assign(link.edge.style, {display: "none", opacity: ".55"});
    if (grouped) {
      link.edge.style.setProperty("--weight", Math.min(2.5, Math.log2(link.count + link.backCount) * .4));
      svg("title", {}, link.edge, link.mutual ? source + " ↔ " + target + " · " + plural(link.count + link.backCount, "file import") :
        source + " → " + target + " · " + plural(link.count, "file import"));
    }
    const evidence = [[source, target], [target, source]].filter(edge => sourceEdges.has(JSON.stringify(edge)));
    if (evidence.length) {
      const label = evidence.length === 1 ? `Open import from ${evidence[0][0]} to ${evidence[0][1]}` :
        `Choose import between ${source} and ${target}`;
      const action = svg("path", {d: link.path, class: "edge-action", role: "button", tabindex: 0,
        "aria-label": label}, viewport);
      svg("title", {}, action, label);
      const open = edge => follow({import_edge: edge});
      const select = () => {
        if (evidence.length === 1) { open(evidence[0]); return; }
        importChoices.hidden = false;
        importChoices.replaceChildren();
        for (const edge of evidence)
          button(importChoices, `${edge[0]} → ${edge[1]}`, () => open(edge));
        importChoices.firstElementChild.focus();
      };
      action.addEventListener("click", select);
      action.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
      });
    }
    const more = graph.nodes.find(node => node.more && (node.path === source || node.path === target));
    if (more) {
      // The one line to a card of folded files says how many it stands for.
      const box = boxes.get(more.path), inward = box.x < boxes.get(focus).x ? 1 : -1;
      svg("text", {x: box.x + inward * (box.w / 2 + 30), y: link.at.get(more.path) - 8, "text-anchor": "middle", "font-size": 12,
        fill: "#d1d1d1", stroke: "#0b0c0d", "stroke-width": 4, "paint-order": "stroke", class: "more-count"}, viewport,
        more.count.toLocaleString());
    }
    links.push(link);
  }
  // The title counts imports, and says how many are drawn when some wait for a card to be pointed at.
  const real = links.filter(link => !folded.has(link.source) && !folded.has(link.target));
  const imports = list => list.reduce((sum, link) => sum + (link.mutual ? 2 : 1), 0);
  tally.textContent = plural(graph.nodes.length - folded.size, unit) + " · " + plural(imports(real), connections) +
    (real.some(link => link.stowed) ? ", " + imports(real.filter(link => !link.stowed)) + " shown" : "");

  const row = (parent, label, value, mono) => {
    const line = element("div", "row", parent);
    element("span", "", line, label);
    element("span", mono ? "mono" : "", line, value);
  };
  const describe = (parent, text, perLine) => {
    if (!text) return;
    const about = element("p", "about", parent, text);
    about.title = text;
    about.style.setProperty("--rows", aboutRows(text, perLine));
  };
  const follow = (fields) => send("streamlit:setComponentValue", {value: {...fields, origin: focus,
    id: Date.now().toString() + Math.random().toString()}, dataType: "json"});
  for (const node of graph.nodes) {
    const {path} = node, box = boxes.get(path), isFocus = path === focus;
    const moreText = node.more ? node.count.toLocaleString() + " more " + unit + (node.count === 1 ? "" : "s") : "";
    const accessibleName = node.more ? moreText : grouped && path === "." ? "Repository root" : path;
    const name = grouped ? node.label || path : basename(path);
    const where = grouped ? node.subtitle || "" : dirname(path) || "Repository root";
    const shell = element("div", "shell " + kind + (node.more ? " more" : "") + (isFocus ? " focus-shell" : box.layer < 0 ? " up" : box.layer > 0 ? " down" : ""), layer);
    Object.assign(shell.style, {left: box.x - box.w / 2 + "px", top: box.y - box.h / 2 + "px",
      width: box.w + "px", height: box.h + "px"});
    const face = element("div", "face", shell);
    // The focus card holds its own buttons, so only its heading is the node control there.
    const control = kind === "rich" && isFocus ? element("div", "card-head", face) : face;
    control.classList.add("node");
    if (isFocus) control.classList.add("focus");
    Object.entries({tabindex: 0, role: "button", "aria-label": accessibleName, "aria-pressed": String(isFocus),
      title: accessibleName}).forEach(([key, value]) => control.setAttribute(key, value));
    nodeElements.set(path, {shell, control});

    if (node.more) {
      // Stands for the files left out of this side. Selecting it shows them.
      control.removeAttribute("aria-pressed");
      if (!node.open) control.setAttribute("aria-disabled", "true");
      element("span", "name", face, moreText);
      if (kind !== "compact") element("span", "where", face, !node.open ? "Change the focus to see them" :
        node.more === "imports" ? "Show the other " + unit + "s this one uses" : "Show the other " + unit + "s that use this one");
    } else if (kind === "compact") {
      element("i", "dot", face);
      element("span", "name", face, name);
    } else if (kind === "simple") {
      if (isFocus) {
        element("span", "badge", face, grouped ? "Focus folder" : "Focus file");
        element("span", "name", face, name);
        element("span", "where", face, walkthrough ? "Start of walkthrough" : where);
      } else {
        const icon = svg("svg", {viewBox: "0 0 24 24", width: 20, height: 20, class: "icon", "aria-hidden": "true"}, face);
        svg("path", {d: grouped ? FOLDER_ICON : FILE_ICON}, icon);
        const text = element("span", "label", face);
        element("span", "name", text, name);
        element("span", "where", text, where);
      }
    } else if (isFocus) {
      element("span", "name", control, name).style.setProperty("--rows", nameRows(name, 21));
      element("span", "badge", control, "Focus file");
      describe(face, node.about, 44);
      if (node.preview?.lines.length) {
        const preview = element("div", "preview", face);
        preview.setAttribute("aria-hidden", "true");
        node.preview.lines.forEach((text, index) => {
          const line = element("div", "", preview);
          element("span", "", line, node.preview.first + index);
          element("code", "", line, text || " ");
        });
      }
      const facts = element("div", "rows", face);
      // Show as many ranked names as fit on the row without cutting one short.
      const shown = node.names.filter((_, index) => node.names.slice(0, index + 1).join(" · ").length <= 22);
      if (!shown.length && node.names.length) shown.push(node.names[0]);
      const more = node.declarations - shown.length;
      row(facts, "Declarations", shown.length ? shown.join(" · ") + (more ? " +" + more : "") :
        node.declarations.toLocaleString(), shown.length > 0);
      row(facts, "Lines", node.lines.toLocaleString());
      const tags = element("div", "tags", face);
      element("span", "", tags, "Imports " + node.imports);
      element("span", "", tags, "Imported by " + node.imported_by);
      const open = element("div", "card-actions", face);
      button(open, "Open source", () => follow({view: "Source", line: node.preview?.first})).className = "solid";
      button(open, "Symbols", () => follow({view: "Symbols"}));
    } else {
      const head = element("div", "card-head", face);
      element("i", "dot", head);
      const title = element("span", "title", head);
      element("span", "name", title, name).style.setProperty("--rows", nameRows(name, 20));
      if (dirname(path)) element("span", "where", title, dirname(path));
      describe(face, node.about, 28);
      element("hr", "", face);
      const facts = element("div", "rows", face);
      row(facts, "Language", node.language);
      row(facts, "Lines", node.lines.toLocaleString());
      row(facts, "Declarations", node.declarations.toLocaleString());
      if (node.names.length) {
        const tags = element("div", tagRows(node.names) > 1 ? "tags stacked" : "tags", face);
        for (const symbol of node.names) element("span", "", tags, symbol);
      }
    }

    shell.addEventListener("pointerenter", () => {hovered = path; highlight();});
    shell.addEventListener("pointerleave", () => {hovered = null; highlight();});
    control.addEventListener("blur", () => {keyboard = null; highlight();});
    control.addEventListener("focus", () => {
      keyboard = path;
      highlight();
      const viewX = x + box.x * scale, viewY = y + box.y * scale;
      if (viewX < 20 || viewX > stage.clientWidth - 20 || viewY < 20 || viewY > stage.clientHeight - 20) {
        x = stage.clientWidth / 2 - box.x * scale;
        y = stage.clientHeight / 2 - box.y * scale;
        draw();
      }
    });
    const select = () => {
      if (node.more) { if (node.open) follow({expand: node.more}); }
      else if (!isFocus) follow({path});
    };
    control.addEventListener("click", select);
    control.addEventListener("keydown", event => {
      if (event.target !== control) return;
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
    });
  }

  let x = 0, y = 0, scale = 1, drag;
  function draw() {
    viewport.setAttribute("transform", "translate(" + x + " " + y + ") scale(" + scale + ")");
    layer.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
  }
  // The area to keep in view: the whole graph, or in a walkthrough only the files revealed so far.
  const frames = walkthrough ? [...new Set(graph.nodes.map(node => node.hops))].sort((a, b) => a - b).map(step => {
    const seen = graph.nodes.filter(node => node.hops <= step).map(node => boxes.get(node.path));
    return {left: Math.min(...seen.map(box => box.x - box.w / 2)) - 64, right: Math.max(...seen.map(box => box.x + box.w / 2)) + 64,
      top: Math.min(...seen.map(box => box.y - box.h / 2)) - 22, bottom: Math.max(...seen.map(box => box.y + box.h / 2)) + 22};
  }) : [{left, right, top, bottom}];
  let frame = frames[0];
  // Every render, resize and walkthrough step ends with that area in view, so nothing is clipped and
  // cards are as large as the panel allows. The panel is tall enough for its tallest step.
  // With `smooth` the view glides there over VIEW_TIME, as between walkthrough hops. Otherwise it is set at once.
  let gliding = null;
  function fit(smooth = false) {
    const width = stage.clientWidth;
    const widthScale = view => Math.min(1, (width - 28) / (view.right - view.left));
    stage.style.height = Math.round(Math.min(640, Math.max(300,
      ...frames.map(view => (view.bottom - view.top) * widthScale(view) + 64)))) + "px";
    const height = stage.clientHeight;
    const to = {scale: Math.max(.025, Math.min(widthScale(frame), (height - 44) / (frame.bottom - frame.top)))};
    to.x = width / 2 - (frame.right + frame.left) / 2 * to.scale;
    to.y = height / 2 - (frame.bottom + frame.top) / 2 * to.scale;
    cancelAnimationFrame(gliding);
    const from = {x, y, scale}, began = performance.now();
    const move = now => {
      const t = smooth ? Math.min(1, (now - began) / VIEW_TIME) : 1, k = easeInOut(t);
      x = from.x + (to.x - from.x) * k;
      y = from.y + (to.y - from.y) * k;
      scale = from.scale + (to.scale - from.scale) * k;
      draw();
      gliding = t < 1 ? requestAnimationFrame(move) : null;
    };
    move(began);
    reportHeight();
  }
  function zoom(factor, px = stage.clientWidth / 2, py = stage.clientHeight / 2) {
    cancelAnimationFrame(gliding);
    const next = Math.max(.025, Math.min(3, scale * factor));
    x = px - (px - x) * next / scale;
    y = py - (py - y) * next / scale;
    scale = next;
    draw();
  }
  stage.addEventListener("wheel", event => {
    event.preventDefault();
    const rect = stage.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.13 : .885, event.clientX - rect.left, event.clientY - rect.top);
  }, {passive: false});
  stage.addEventListener("pointerdown", event => {
    if (event.button !== 0 || event.target.closest(".shell, .edge-action")) return;
    cancelAnimationFrame(gliding);
    drag = {x: event.clientX - x, y: event.clientY - y};
    stage.setPointerCapture(event.pointerId);
    stage.classList.add("panning");
  });
  stage.addEventListener("pointermove", event => {
    if (!drag) return;
    x = event.clientX - drag.x; y = event.clientY - drag.y;
    draw();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) stage.addEventListener(type, () => {
    drag = undefined; stage.classList.remove("panning");
  });
  fit();
  highlight();
  let seenWidth = stage.clientWidth;
  // The frame's own resize event refits at once. A resize observer on the stage would be resizing the
  // very element it observes, which Safari reports as an error.
  const refit = () => {
    if (stage.clientWidth === seenWidth) return;
    seenWidth = stage.clientWidth;
    fit();
  };
  window.addEventListener("resize", refit);
  const stopWalkthrough = player ? makeWalkthrough(player, graph, nodeElements, links, viewport, highlight, (step, smooth) => {
    frame = frames[Math.min(step, frames.length - 1)];
    fit(smooth);
  }) : () => {};
  return () => {
    stopWalkthrough();
    cancelAnimationFrame(gliding);
    window.removeEventListener("resize", refit);
  };
}

// A walkthrough hop plays in order: the view glides to fit what will be visible (VIEW_TIME), the new
// cards fade in (CARD_FADE), then each new link draws from the importing file to the imported one
// (LINK_DRAW) and gets its arrowhead on arrival.
const VIEW_TIME = 400, CARD_FADE = 300, LINK_DRAW = 600;
const easeInOut = t => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
// Play rests on each hop for HOP_HOLD once the hop's animation, HOP_ANIMATION long, has finished.
// The Speed control divides the rest.
const HOP_HOLD = 3000, HOP_ANIMATION = VIEW_TIME + CARD_FADE + LINK_DRAW;

function makeWalkthrough(player, graph, nodeElements, links, viewport, highlight, reframe) {
  const hops = new Map(graph.nodes.map(node => [node.path, node.hops]));
  const end = Math.max(...hops.values());
  let step = 0, timer = null;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const controls = element("div", "controls walk-controls", player);
  const back = button(controls, "Back", () => {pause(); show(step - 1);});
  const play = button(controls, "Play", toggle);
  play.className = "primary";
  const speedLabel = element("label", "", controls, "Speed");
  const speed = element("select", "", speedLabel);
  for (const value of [0.5, 1, 2]) element("option", "", speed, value + "×").value = value;
  speed.value = "1";
  const next = button(controls, "Next", () => {pause(); show(step + 1);});
  button(controls, "Restart", () => {pause(); show(0);});
  const heading = element("span", "walk-step", controls);
  heading.setAttribute("role", "status");
  const slider = element("input", "timeline walk-timeline", player);
  Object.assign(slider, {type:"range", min:0, max:end, step:1, value:0});
  slider.setAttribute("aria-label", "Dependency hop");
  slider.addEventListener("input", () => {pause(); show(Number(slider.value));});
  const arrival = link => Math.max(hops.get(link.source), hops.get(link.target));
  let finish = () => {};   // brings a transition in progress straight to its end

  function show(index) {
    const previous = step;
    step = Math.min(end, Math.max(0, index));
    slider.value = step;
    slider.disabled = end === 0;
    back.disabled = step === 0;
    next.disabled = step === end;
    play.disabled = end === 0;
    const visible = graph.nodes.filter(node => node.hops <= step).length;
    heading.textContent = (step === 0 ? "Start at the focus file" : "Hop " + step + " of " + end) +
      " · " + visible + " of " + graph.nodes.length + " files";
    finish();
    // Everything takes its place for this hop at once: what shows, and which links are this hop's own, in
    // gold. Links from the hop before go back to their normal style here, with nothing redrawn.
    for (const [path, {shell, control}] of nodeElements) {
      const shown = hops.get(path) <= step;
      shell.classList.toggle("walk-hidden", !shown);
      control.setAttribute("tabindex", shown ? "0" : "-1");
    }
    // A hop that reveals many links draws them without their glow, so they do not pile up.
    viewport.classList.toggle("walk-many", step > 0 && links.filter(link => arrival(link) === step).length > 12);
    for (const link of links) {
      link.edge.classList.toggle("walk-hidden", arrival(link) > step);
      link.edge.classList.toggle("walk-new", step > 0 && arrival(link) === step);
    }
    const moving = !reduced.matches && step !== previous;
    reframe(step, moving);
    // One hop forward plays in. Going back, jumping, or reduced motion shows the hop as it ends.
    if (moving && step === previous + 1) playIn();
    highlight();
  }

  function playIn() {
    const cards = [...nodeElements].filter(([path]) => hops.get(path) === step).map(([, {shell}]) => shell);
    const fresh = links.filter(link => arrival(link) === step);
    for (const shell of cards) Object.assign(shell.style, {transition: "none", opacity: "0"});
    for (const link of fresh) {
      link.drawing = true;
      link.edge.style.visibility = link.halo.style.visibility = "hidden";
    }
    const began = performance.now(), lengths = new Map();
    let frame = null;
    const tick = now => {
      const elapsed = now - began;
      const faded = Math.min(1, Math.max(0, (elapsed - VIEW_TIME) / CARD_FADE));
      for (const shell of cards) shell.style.opacity = String(faded);
      const drawn = Math.min(1, Math.max(0, (elapsed - VIEW_TIME - CARD_FADE) / LINK_DRAW));
      if (drawn > 0) {
        for (const link of fresh) {
          if (!lengths.has(link)) {
            lengths.set(link, link.edge.getTotalLength());
            Object.assign(link.edge.style, {visibility: "", strokeDasharray: lengths.get(link) + " " + lengths.get(link)});
          }
          // The line grows from the importing file. That is the far end of the path when only its start has an arrowhead.
          link.edge.style.strokeDashoffset = String((link.heads.end ? 1 : -1) * lengths.get(link) * (1 - easeInOut(drawn)));
        }
      }
      if (elapsed < HOP_ANIMATION) frame = requestAnimationFrame(tick);
      else finish();
    };
    finish = () => {
      cancelAnimationFrame(frame);
      finish = () => {};
      for (const shell of cards) Object.assign(shell.style, {transition: "", opacity: ""});
      for (const link of fresh) {
        link.drawing = false;
        Object.assign(link.edge.style, {visibility: "", strokeDasharray: "", strokeDashoffset: ""});
        link.halo.style.visibility = "";
      }
      highlight();   // the arrowheads arrive now that the lines have
    };
    frame = requestAnimationFrame(tick);
  }

  function pause() {
    clearTimeout(timer);
    timer = null;
    play.textContent = "Play";
  }

  // Reveal the next hop, then rest on it long enough to read before going on.
  function advance() {
    show(step + 1);
    if (step === end) {
      pause();
      return;
    }
    timer = setTimeout(advance, (reduced.matches ? 0 : HOP_ANIMATION) + HOP_HOLD / Number(speed.value));
  }

  function toggle() {
    if (timer !== null) {pause(); return;}
    play.textContent = "Pause";
    if (step < end) {
      advance();
      return;
    }
    // From the last hop, Play starts over and pauses briefly on the focus file first.
    show(0);
    timer = setTimeout(advance, 800 / Number(speed.value));
  }
  show(0);
  return () => {
    pause();
    finish();
  };
}

const display = value => JSON.stringify(value);

function renderCallTree(details, calls, through, current) {
  const seen = calls.filter(call => call.step <= through);
  const byId = new Map(seen.map(call => [call.id, call]));
  const currentPath = [];
  for (let call = byId.get(current.frame_id); call && currentPath.length < 40; call = byId.get(call.caller)) {
    currentPath.push(call.id);
  }
  const visible = new Set(currentPath);
  for (let i = seen.length - 1; i >= 0 && visible.size < 40; i--) {
    visible.add(seen[i].id);
  }
  const recent = seen.filter(call => visible.has(call.id));
  const childLists = new Map();
  const rootList = element("ul", "call-tree", details);
  for (const call of recent) {
    let branch = rootList;
    if (visible.has(call.caller) && childLists.has(call.caller)) {
      branch = childLists.get(call.caller);
    }
    const row = element("li", "", branch);
    const active = call.id === current.frame_id;
    const card = element("div", "call-node" + (active ? " active" : "") +
      (call.step === through ? " new" : ""), row);
    if (active) card.setAttribute("aria-current", "step");
    element("code", "", card, call.name);
    element("span", "", card, active ? current.event + " · line " + current.line : "call " + (call.step + 1));
    childLists.set(call.id, element("ul", "", row));
  }
  if (!recent.length) element("p", "placeholder", details, "No function calls have been recorded yet.");
  if (seen.length > recent.length) {
    element("p", "placeholder", details, "Showing up to 40 recent and active calls.");
  }
  details.querySelector(".call-node.active")?.scrollIntoView({block:"nearest", inline:"nearest", container:"nearest"});
}
function makePlayback({trace, code, initial_view}) {
  const events = trace.events;
  const calls = events.flatMap((event, step) => event.event === "call" ? [{
    id:event.frame_id, caller:event.caller_id, name:event.stack[0], step,
  }] : []);
  const board = element("section", "board playback", root);
  board.setAttribute("aria-label", "Python playback");
  const controls = element("div","controls",board);
  const previous = button(controls,"Back", () => {pause(); go(step-1);}, "Left arrow");
  const play = button(controls,"Play", toggle, "Space");
  play.className = "primary";
  const next = button(controls,"Next", () => {pause(); go(step+1);}, "Right arrow");
  button(controls,"Restart", () => {pause(); go(0);});
  const count = element("span","step-counter",controls);
  count.setAttribute("aria-live","polite");
  const speedWrap = element("label","",controls,"Speed");
  const speed = element("select","",speedWrap);
  for (const value of [0.5,1,2,4]) {
    const option = element("option","",speed,value+"×");
    option.value = value;
  }
  speed.value = "1";
  speed.addEventListener("change", () => { if (timer) {pause(); toggle();} });
  const viewWrap = element("label","",controls,"View");
  const view = element("select","",viewWrap);
  for (const [value,label] of [["variables","Variables"],["array","Arrays"],["stack","Call stack"],["tree","Call tree"]]) {
    const option = element("option","",view,label);
    option.value = value;
  }
  view.value = initial_view;
  view.addEventListener("change", () => go(step));
  const slider = element("input","timeline",board);
  Object.assign(slider,{type:"range",min:0,max:events.length-1,step:1,value:0});
  slider.setAttribute("aria-label","Execution step");
  slider.addEventListener("input", () => {pause(); go(Number(slider.value));});
  const grid = element("div","inspector",board);
  const codePanel = element("section","panel",grid);
  const eventLabel = element("h2","panel-head",codePanel,"Python");
  const pre = element("pre","code",codePanel);
  const lines = code.split(/\r?\n/).map((text,index) => {
    const line = element("div","code-line",pre);
    element("span","",line,index+1);
    line.append(document.createTextNode(text || " "));
    return line;
  });
  const dataPanel = element("section","panel",grid);
  const dataLabel = element("h2","panel-head",dataPanel);
  const details = element("div","details",dataPanel);
  element("h2","panel-head output-heading",board,"Program output");
  const output = element("pre","terminal",board);
  let step=0, timer=null, active=null;
  function pause() {clearInterval(timer);timer=null;play.textContent="Play";}
  function toggle() {
    if (timer !== null) {pause();return;}
    if (step >= events.length-1) go(0);
    if (events.length<2) return;
    play.textContent="Pause";
    timer=setInterval(() => {
      go(step+1);
      if (step === events.length-1) pause();
    }, 750/Number(speed.value));
  }
  board.tabIndex = 0;
  board.addEventListener("keydown", event => {
    if (event.target !== board) return;
    if (event.key === " " || event.key === "ArrowLeft" || event.key === "ArrowRight") event.preventDefault();
    if (event.key === " ") toggle();
    if (event.key === "ArrowLeft") {pause();go(step-1);}
    if (event.key === "ArrowRight") {pause();go(step+1);}
  });
  function go(index) {
    step = Math.min(events.length-1,Math.max(0,index));
    const item = events[step];
    const prior = events[step-1];
    slider.value = step;
    previous.disabled = step===0;
    next.disabled = step===events.length-1;
    count.textContent = (step+1) + " / " + events.length;
    // An exception step is marked on the board so the line, its heading and the call views all show it.
    const raised = item.event === "exception";
    board.classList.toggle("raised", raised);
    eventLabel.textContent = "Line " + item.line + " · " + item.event + (raised ? " · " : "");
    if (raised) element("span", "exception-name", eventLabel, item.detail);
    active?.classList.remove("active");
    active?.removeAttribute("aria-current");
    active = lines[item.line-1];
    if (active) {
      active.classList.add("active");
      active.setAttribute("aria-current","step");
      pre.scrollTop = Math.max(0,active.offsetTop-pre.offsetTop-pre.clientHeight/2);
    }
    details.replaceChildren();
    dataLabel.textContent = view.selectedOptions[0].textContent;
    const changed = new Set(item.changed);
    if (view.value === "tree") renderCallTree(details, calls, step, item);
    if (view.value === "stack") {
      const stack = element("div","stack",details);
      for (const frame of [...item.stack].reverse()) element("code","",stack,frame);
      if (item.event === "return") element("p","placeholder",details,"Returned " + display(item.detail));
    }
    if (view.value === "array") {
      const arrays = Object.entries(item.variables).filter(([,value]) => Array.isArray(value));
      if (!arrays.length) element("p","placeholder",details,"No sequence in this frame yet.");
      for (const [name, sequence] of arrays) {
        const group = element("div","array",details);
        element("strong","",group,name);
        const cells = element("div","cells",group);
        const old = prior?.frame_id === item.frame_id ? prior.variables[name] : undefined;
        sequence.forEach((value,i) => {
          const updated = changed.has(name) && (!Array.isArray(old) || display(old[i]) !== display(value));
          const cell = element("div",updated ? "array-cell changed" : "array-cell",cells);
          element("small","",cell,i);
          element("span","",cell,display(value));
        });
      }
    }
    const values = Object.entries(item.variables);
    const showVars = view.value === "variables";
    const variableParent = showVars ? details : element("details","",details);
    if (!showVars) element("summary","",variableParent,"Local variables ("+values.length+")");
    const variables = element("div","var-list",variableParent);
    if (!values.length) element("p","placeholder",variables,"No local variables in this frame yet.");
    for (const [name,value] of values) {
      const row = element("div",changed.has(name) ? "variable changed" : "variable",variables);
      element("span","",row,name);
      element("span","",row,display(value));
    }
    if (item.removed?.length) element("p","removed",variableParent,"Removed: "+item.removed.join(", "));
    const offset = step===events.length-1 ? trace.output.length :
      Array.from(trace.output).slice(0,item.output_offset).join("").length;
    output.textContent = trace.output.slice(0,offset) || "No output yet";
    output.scrollTop = output.scrollHeight;
  }
  go(0);
  return pause;
}

function makeNavigationReplay({replay, run_id}) {
  const board = element("section", "board nav-replay", root);
  const header = element("header", "nav-replay-title", board);
  element("strong", "", header, "File navigation replay");
  element("code", "nav-path", header, replay.file);
  element("p", "nav-query", board, replay.question);
  const controls = element("div", "nav-replay-controls", board);
  const back = button(controls, "Back", () => seek(step - 1));
  const play = button(controls, "Play", toggle);
  const next = button(controls, "Next", () => seek(step + 1));
  button(controls, "Restart", () => seek(0));
  const range = element("input", "nav-range", controls);
  range.type = "range"; range.min = "0"; range.max = String(replay.steps.length - 1);
  range.setAttribute("aria-label", "Navigation step");
  range.addEventListener("input", () => seek(Number(range.value)));
  const counter = element("span", "nav-counter", controls);
  const phases = element("div", "nav-phases", board);
  const markers = replay.steps.map(({label}, index) => button(phases, label, () => seek(index)));
  const columns = element("div", "nav-columns", board);
  const evidence = element("section", "nav-panel nav-evidence", columns);
  evidence.setAttribute("aria-live", "polite");
  const source = element("section", "nav-panel", columns);
  const sourceTitle = element("strong", "", source);
  const sourceNote = element("p", "nav-muted", source);
  const listing = element("div", "nav-listing", source);
  function showSource(event) {
    const preview = event.preview;
    const first = preview?.start ?? replay.source_start;
    const lines = preview?.lines ?? replay.source_lines;
    sourceTitle.textContent = preview ? "Inspected file" : "Indexed source preview";
    if (preview) element("code", "nav-inspected-path", sourceTitle, event.inspection.path);
    sourceNote.textContent = preview ? "Qwen requested this excerpt. It did not execute it." : replay.inspected
      ? "Preview for you. Qwen requested a bounded excerpt of this file; it did not execute it."
      : "For you to inspect. Not read or executed by Qwen.";
    listing.replaceChildren();
    for (const [offset, line] of lines.entries()) {
      const number = first + offset;
      const style = preview ? "nav-line inspected" : number === replay.anchor ? "nav-line anchor" : "nav-line";
      const row = element("div", style, listing);
      element("span", "", row, String(number));
      element("code", "", row, line || " ");
    }
    if (!lines.length) element("p", "nav-muted", listing, "No source lines to display.");
  }
  let step = 0, timer;
  function pause() {
    clearInterval(timer);
    timer = undefined;
    play.textContent = "Play";
  }
  function seek(value) { pause(); show(value); }
  function toggle() {
    if (timer) { pause(); return; }
    if (step === replay.steps.length - 1) show(0);
    play.textContent = "Pause";
    timer = setInterval(() => {
      show(step + 1);
      if (step === replay.steps.length - 1) pause();
    }, 1100);
  }
  function show(value) {
    step = Math.max(0, Math.min(replay.steps.length - 1, value));
    const event = replay.steps[step];
    showSource(event);
    range.value = String(step);
    range.setAttribute("aria-valuetext", event.label);
    counter.textContent = (step + 1) + " / " + replay.steps.length;
    back.disabled = step === 0; next.disabled = step === replay.steps.length - 1;
    markers.forEach((marker, index) => marker.setAttribute("aria-pressed", String(index === step)));
    evidence.replaceChildren();
    element("h3", "", evidence, event.title);
    element("p", "nav-muted", evidence, event.note);
    if (event.inspection) {
      const inspectionStep = step;
      button(evidence, "Open inspected lines", () => {
        pause();
        send("streamlit:setComponentValue", {value: {run_id, inspection_step: inspectionStep}, dataType: "json"});
      });
    }
    if (event.metadata) {
      const list = element("dl", "nav-metadata", evidence);
      for (const [label, value] of [
        ["Candidate ID", event.metadata.id],
        ["Path supplied", event.metadata.path],
        ["Symbols supplied", event.metadata.symbols.join(", ") || "None"],
        ["Imports supplied", event.metadata.imports.join(", ") || "None"],
      ]) {
        element("dt", "", list, label);
        element("dd", "", list, String(value));
      }
    }
    if (event.route?.length) {
      const list = element("ol", "nav-route", evidence);
      for (const path of event.route) {
        element("li", path === replay.file ? "selected" : "", list, path);
      }
    }
  }
  show(0);
  return pause;
}

new ResizeObserver(() => requestAnimationFrame(reportHeight)).observe(root);
window.addEventListener("resize", reportHeight);
window.addEventListener("message", event => {
  if (event.source !== window.parent || event.data?.type !== "streamlit:render") return;
  clearTimeout(readyRetry);
  const args = event.data.args;
  const key = args.kind==="graph" ? JSON.stringify([args.focus,args.graph,args.walkthrough]) : args.run_id;
  if (key === identity) {
    reportHeight();
    return;
  }
  identity=key;
  cleanup();
  root.replaceChildren();
  try {
    cleanup = args.kind==="graph" ? makeGraph(args) :
      args.kind==="navigation-replay" ? makeNavigationReplay(args) : makePlayback(args);
  } catch (error) {
    // A failed draw says so in the panel. It never leaves a blank area.
    console.error(error);
    cleanup = () => {};
    root.replaceChildren();
    const board = element("section", "board failed", root);
    board.setAttribute("role", "alert");
    element("strong", "", board, "This view could not be drawn.");
    element("p", "", board, "Reload the page to try again. The browser reported: " + (error?.message || String(error)));
  }
  reportHeight();
  // Once more after layout settles, for fonts and the first paint.
  setTimeout(reportHeight, 80);
});
const announce = () => send("streamlit:componentReady", {apiVersion:1});
const readyRetry = setTimeout(announce, 800);
announce();
