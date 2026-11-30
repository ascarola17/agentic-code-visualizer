const root = document.querySelector("#canvas");
let identity;
let cleanup = () => {};
const send = (type, fields) => window.parent.postMessage({isStreamlitMessage: true, type, ...fields}, "*");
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
const CARD = {
  rich: {rows: 3, gapX: 72, gapY: 18},
  simple: {rows: 5, gapX: 120, gapY: 26},
  compact: {rows: 9, gapX: 64, gapY: 10},
};
const PREVIEW_LINE = 17;
// Declaration tags: an estimated width decides up front whether two names share a row.
const TAG_ROOM = 186, TAG_GAP = 5;
const tagWidth = name => Math.min(TAG_ROOM, name.length * 6.9 + 18);
const tagRows = names => !names?.length ? 0 :
  names.length > 1 && tagWidth(names[0]) + TAG_GAP + tagWidth(names[1]) > TAG_ROOM ? 2 : 1;

// A rounded right-angle path through axis-aligned points.
function elbow(points) {
  let d = "M" + points[0][0] + " " + points[0][1];
  for (let i = 1; i < points.length - 1; i++) {
    const [px, py] = points[i - 1], [cx, cy] = points[i], [nx, ny] = points[i + 1];
    const r = Math.min(16, Math.hypot(cx - px, cy - py) / 2, Math.hypot(nx - cx, ny - cy) / 2);
    d += " L" + (cx - Math.sign(cx - px) * r) + " " + (cy - Math.sign(cy - py) * r) +
      " Q" + cx + " " + cy + " " + (cx + Math.sign(nx - cx) * r) + " " + (cy + Math.sign(ny - cy) * r);
  }
  const last = points[points.length - 1];
  return d + " L" + last[0] + " " + last[1];
}

function makeGraph({graph, focus, grouped, walkthrough, cards: kind = "simple"}) {
  const board = element("section", "board", root);
  const toolbar = element("div", "graphbar", board);
  element("strong", "", toolbar, walkthrough ? "Dependency walkthrough" : grouped ? "Folder dependency graph" : "File dependency graph");
  const unit = grouped ? "folder" : "file";
  const connections = grouped ? "connection" : "import";
  const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
  element("span", "", toolbar, plural(graph.nodes.length, unit) + " · " + plural(graph.edges.length, connections));
  const actions = element("div", "graph-actions", toolbar);
  button(actions, "−", () => zoom(.8), "Zoom out").setAttribute("aria-label", "Zoom out");
  button(actions, "+", () => zoom(1.25), "Zoom in").setAttribute("aria-label", "Zoom in");
  button(actions, "Fit all", () => fit());
  button(actions, "Reset view", () => fit());
  const player = walkthrough ? element("div", "walk-player", board) : null;
  const stage = element("div", "stage", board);
  stage.setAttribute("role", "group");
  stage.setAttribute("aria-label", "Interactive dependency graph");
  const scene = svg("svg", {class: "graph", "aria-hidden": "true"}, stage);
  const layer = element("div", "cards", stage);
  const footer = element("div", "graph-info", board);
  const status = element("span", "graph-status", footer);
  status.setAttribute("aria-live", "polite");
  if (walkthrough) element("span", "graph-key revealed", footer, "Revealed at this hop");
  element("span", "graph-key incoming", footer, "Imported by");
  element("span", "graph-key outgoing", footer, "Imports");
  element("span", "graph-key other", footer, "Other imports");
  const definitions = svg("defs", {}, scene);
  for (const [id, color] of [["up", "#d1d1d1"], ["down", "#79f181"], ["new", "#f3c969"]]) {
    const marker = svg("marker", {id: "arrow-" + id, markerWidth: 11, markerHeight: 12, refX: 10, refY: 6,
      orient: "auto", markerUnits: "userSpaceOnUse"}, definitions);
    svg("path", {d: "M0 0 L11 6 L0 12 Z", fill: color}, marker);
  }
  const viewport = svg("g", {}, scene);

  const metrics = CARD[kind];
  const sizeOf = node => {
    const isFocus = node.path === focus;
    if (kind === "compact") return isFocus ? [216, 46] : [196, 40];
    if (kind === "simple") return isFocus ? [236, 112] : [210, 72];
    const lines = node.preview?.lines.length || 0;
    if (isFocus) return [326, 204 + (lines ? 30 + lines * PREVIEW_LINE : 0)];
    const rows = tagRows(node.names);
    return [230, 133 + (rows ? 9 + rows * 23 + (rows - 1) * TAG_GAP : 0)];
  };

  // Columns: the focus lane in the middle, importers to the left, imports to the right.
  const layers = new Map();
  for (const node of graph.nodes) {
    if (!layers.has(node.layer)) layers.set(node.layer, []);
    layers.get(node.layer).push(node);
  }
  // The focus sits in the middle of its own lane, with any other same-level files around it.
  const level = layers.get(0).filter(node => node.path !== focus);
  const above = level.slice(0, Math.floor(level.length / 2));
  const columns = [{lane: 0, nodes: [...above, ...layers.get(0).filter(node => node.path === focus),
    ...level.slice(above.length)], stagger: 0}];
  for (const side of [-1, 1]) {
    let lane = side;
    const distances = [...layers.keys()].filter(layer => Math.sign(layer) === side)
      .sort((a, b) => Math.abs(a) - Math.abs(b));
    for (const distance of distances) {
      const nodes = layers.get(distance);
      const parts = Math.ceil(nodes.length / metrics.rows);
      const rows = Math.ceil(nodes.length / parts);
      for (let start = 0, part = 0; start < nodes.length; start += rows, part++) {
        // Alternate columns sit half a row apart so their links run through the gaps of the column in front.
        columns.push({lane, nodes: nodes.slice(start, start + rows), stagger: parts === 1 ? 0 : part % 2 ? .25 : -.25});
        lane += side;
      }
    }
  }
  const widths = new Map(columns.map(column => [column.lane, Math.max(...column.nodes.map(node => sizeOf(node)[0]))]));
  const centers = new Map([[0, 0]]);
  for (const side of [-1, 1]) {
    for (let lane = side; widths.has(lane); lane += side) {
      centers.set(lane, centers.get(lane - side) +
        side * (widths.get(lane - side) / 2 + metrics.gapX + widths.get(lane) / 2));
    }
  }
  const slot = Math.max(0, ...graph.nodes.filter(node => node.path !== focus).map(node => sizeOf(node)[1])) + metrics.gapY;
  const boxes = new Map();
  for (const {lane, nodes, stagger} of columns) {
    if (lane === 0) {
      const heights = nodes.map(node => sizeOf(node)[1]);
      let top = -(heights.reduce((sum, height) => sum + height, 0) + metrics.gapY * (nodes.length - 1)) / 2;
      nodes.forEach((node, index) => {
        boxes.set(node.path, {x: 0, y: top + heights[index] / 2, w: sizeOf(node)[0], h: heights[index], lane, layer: node.layer});
        top += heights[index] + metrics.gapY;
      });
    } else {
      nodes.forEach((node, index) => {
        const [w, h] = sizeOf(node);
        boxes.set(node.path, {x: centers.get(lane), w, h, lane, layer: node.layer,
          y: (index - (nodes.length - 1) / 2 + stagger) * slot});
      });
    }
  }
  const middle = [...boxes.values()].filter(box => box.lane === 0);
  const middleTop = Math.min(...middle.map(box => box.y - box.h / 2));
  const middleBottom = Math.max(...middle.map(box => box.y + box.h / 2));
  const turn = side => side * (widths.get(0) / 2 + metrics.gapX / 2);
  const around = {over: 0, under: 0};
  let routeTop = 0, routeBottom = 0;

  function route(a, b) {
    if (a.lane === b.lane) {
      const side = a.lane < 0 ? -1 : 1;
      const ax = a.x + side * a.w / 2, bx = b.x + side * b.w / 2;
      const bulge = side * (30 + Math.min(26, Math.abs(a.y - b.y) / 14));
      return "M" + ax + " " + a.y + " C" + (ax + bulge) + " " + a.y + " " + (bx + bulge) + " " + b.y + " " + bx + " " + b.y;
    }
    const dir = a.x < b.x ? 1 : -1;
    const sx = a.x + dir * a.w / 2, ex = b.x - dir * b.w / 2;
    if (a.lane * b.lane < 0) {
      // A link between the two sides goes around the focus lane instead of behind the focus card.
      const over = a.y + b.y < 0 || (a.y + b.y === 0 && around.over <= around.under);
      const level = over ? middleTop - 22 - 11 * around.over++ : middleBottom + 22 + 11 * around.under++;
      routeTop = Math.min(routeTop, level);
      routeBottom = Math.max(routeBottom, level);
      return elbow([[sx, a.y], [turn(-dir), a.y], [turn(-dir), level], [turn(dir), level], [turn(dir), b.y], [ex, b.y]]);
    }
    if (Math.abs(a.lane - b.lane) > 1) {
      // The outer end runs straight past the columns between, then curves into the near end.
      if (Math.abs(a.lane) > Math.abs(b.lane)) {
        const next = b.lane - dir, hx = centers.get(next) + dir * (widths.get(next) / 2 + 10), mid = (hx + ex) / 2;
        return "M" + sx + " " + a.y + " H" + hx + " C" + mid + " " + a.y + " " + mid + " " + b.y + " " + ex + " " + b.y;
      }
      const next = a.lane + dir, hx = centers.get(next) - dir * (widths.get(next) / 2 + 10), mid = (sx + hx) / 2;
      return "M" + sx + " " + a.y + " C" + mid + " " + a.y + " " + mid + " " + b.y + " " + hx + " " + b.y + " H" + ex;
    }
    const mid = (sx + ex) / 2;
    return "M" + sx + " " + a.y + " C" + mid + " " + a.y + " " + mid + " " + b.y + " " + ex + " " + b.y;
  }

  const links = [], nodeElements = new Map();
  let hovered = null, keyboard = null;
  // Line style is always relative to the focus: solid green for its imports, dashed gray for its
  // importers, and a faint solid gray for links between other nodes. Hovering only brightens links.
  const mark = edge => edge.setAttribute("marker-end", "url(#arrow-" + (edge.classList.contains("walk-new") ? "new" :
    edge.dataset.side === "down" ? "down" : "up") + ")");
  function highlight() {
    const candidate = hovered || keyboard;
    const active = nodeElements.get(candidate)?.shell.classList.contains("walk-hidden") ? null : candidate;
    let incoming = 0, outgoing = 0;
    const related = new Set([active]);
    for (const {source, target, edge, count} of links) {
      if (edge.classList.contains("walk-hidden")) continue;
      const direction = active === source ? "outgoing" : active === target ? "incoming" : "";
      if (direction) {
        related.add(active === source ? target : source);
        if (direction === "incoming") incoming += count;
        else outgoing += count;
      }
      edge.classList.toggle("incoming", direction === "incoming");
      edge.classList.toggle("outgoing", direction === "outgoing");
      edge.classList.toggle("dim", Boolean(active && !direction));
      mark(edge);
    }
    for (const [path, {shell}] of nodeElements) shell.classList.toggle("dim", Boolean(active && !related.has(path)));
    const label = active === "." && grouped ? "Repository root" : active;
    status.textContent = active ? label + " · " + incoming + " incoming · " + outgoing + " outgoing shown" :
      walkthrough ? "Select a revealed file to start a new walkthrough." : "Hover or tab to inspect a node. Drag to pan.";
  }
  for (const [source, target, count = 1] of graph.edges) {
    const a = boxes.get(source), b = boxes.get(target);
    const side = source === focus ? "down" : target === focus ? "up" : "other";
    const path = route(a, b);
    const edge = svg("path", {d: path, class: "edge " + side, "data-side": side}, viewport);
    if (grouped) {
      edge.style.setProperty("--weight", Math.min(2.5, Math.log2(count) * .4));
      svg("title", {}, edge, source + " → " + target + " · " + plural(count, "file import"));
    }
    links.push({source, target, count, edge, path});
  }

  const row = (parent, label, value, mono) => {
    const line = element("div", "row", parent);
    element("span", "", line, label);
    element("span", mono ? "mono" : "", line, value);
  };
  const follow = (fields) => send("streamlit:setComponentValue", {value: {...fields, origin: focus,
    id: Date.now().toString() + Math.random().toString()}, dataType: "json"});
  for (const node of graph.nodes) {
    const {path} = node, box = boxes.get(path), isFocus = path === focus;
    const accessibleName = grouped && path === "." ? "Repository root" : path;
    const name = grouped ? node.label || path : basename(path);
    const where = grouped ? node.subtitle || "" : dirname(path) || "Repository root";
    const shell = element("div", "shell " + kind + (isFocus ? " focus-shell" : box.layer < 0 ? " up" : box.layer > 0 ? " down" : ""), layer);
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

    if (kind === "compact") {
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
      element("span", "name", control, name);
      element("span", "badge", control, "Focus file");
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
      element("span", "name", head, name);
      if (dirname(path)) element("span", "where", head, dirname(path));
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
    const select = () => { if (!isFocus) follow({path}); };
    control.addEventListener("click", select);
    control.addEventListener("keydown", event => {
      if (event.target !== control) return;
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
    });
  }

  const all = [...boxes.values()];
  const left = Math.min(...all.map(box => box.x - box.w / 2)) - 40;
  const right = Math.max(...all.map(box => box.x + box.w / 2)) + 40;
  const top = Math.min(routeTop, ...all.map(box => box.y - box.h / 2));
  const bottom = Math.max(routeBottom, ...all.map(box => box.y + box.h / 2));
  let x = 0, y = 0, scale = 1, drag;
  function draw() {
    viewport.setAttribute("transform", "translate(" + x + " " + y + ") scale(" + scale + ")");
    layer.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
  }
  // Every render and resize ends with the whole graph in view, so nothing is clipped on load.
  function fit() {
    const width = stage.clientWidth;
    const byWidth = Math.min(1, (width - 28) / (right - left));
    stage.style.height = Math.round(Math.min(640, Math.max(300, (bottom - top) * byWidth + 64))) + "px";
    const height = stage.clientHeight;
    scale = Math.max(.025, Math.min(byWidth, (height - 44) / (bottom - top)));
    x = width / 2 - (right + left) / 2 * scale;
    y = height / 2 - (bottom + top) / 2 * scale;
    draw();
  }
  function zoom(factor, px = stage.clientWidth / 2, py = stage.clientHeight / 2) {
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
    if (event.button !== 0 || event.target.closest(".shell")) return;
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
  const resize = new ResizeObserver(() => {
    if (stage.clientWidth === seenWidth) return;
    seenWidth = stage.clientWidth;
    fit();
  });
  resize.observe(stage);
  const stopWalkthrough = player ? makeWalkthrough(player, graph, nodeElements, links, viewport, highlight) : () => {};
  return () => {
    stopWalkthrough();
    resize.disconnect();
  };
}

function makeWalkthrough(player, graph, nodeElements, links, viewport, highlight) {
  const hops = new Map(graph.nodes.map(node => [node.path, node.hops]));
  const end = Math.max(...hops.values());
  let step = 0, timer = null;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const controls = element("div", "controls walk-controls", player);
  const back = button(controls, "Back", () => {pause(); show(step - 1);});
  const play = button(controls, "Play", toggle);
  play.className = "primary";
  const next = button(controls, "Next", () => {pause(); show(step + 1);});
  button(controls, "Restart", () => {pause(); show(0);});
  const heading = element("span", "walk-step", controls);
  heading.setAttribute("role", "status");
  const slider = element("input", "timeline walk-timeline", player);
  Object.assign(slider, {type:"range", min:0, max:end, step:1, value:0});
  slider.setAttribute("aria-label", "Dependency hop");
  slider.addEventListener("input", () => {pause(); show(Number(slider.value));});
  const pulses = svg("g", {"aria-hidden":"true", class:"walk-pulses"}, viewport);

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
    pulses.replaceChildren();
    for (const [path, {shell, control}] of nodeElements) {
      const shown = hops.get(path) <= step;
      shell.classList.toggle("walk-hidden", !shown);
      shell.classList.toggle("walk-arrival", shown && hops.get(path) > previous);
      control.setAttribute("tabindex", shown ? "0" : "-1");
    }
    for (const {source, target, edge, path} of links) {
      const arrival = Math.max(hops.get(source), hops.get(target));
      edge.classList.toggle("walk-hidden", arrival > step);
      edge.classList.toggle("walk-new", step > 0 && arrival === step);
      if (arrival <= step && arrival > previous && !reduced.matches) {
        const pulse = svg("path", {d:path, pathLength:1, class:"walk-pulse"}, pulses);
        pulse.addEventListener("animationend", () => pulse.remove(), {once:true});
      }
    }
    highlight();
  }

  function pause() {
    clearInterval(timer);
    timer = null;
    play.textContent = "Play";
  }

  function toggle() {
    if (timer !== null) {pause(); return;}
    if (step === end) show(0);
    play.textContent = "Pause";
    timer = setInterval(() => {
      show(step + 1);
      if (step === end) pause();
    }, 1250);
  }
  show(0);
  return pause;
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
    eventLabel.textContent = "Line " + item.line + " · " + item.event +
      (item.event==="exception" ? " · "+item.detail : "");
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

new ResizeObserver(() => send("streamlit:setFrameHeight", {height:Math.ceil(root.getBoundingClientRect().height)+4}))
  .observe(root);
window.addEventListener("message", event => {
  if (event.source !== window.parent || event.data?.type !== "streamlit:render") return;
  clearTimeout(readyRetry);
  const args = event.data.args;
  const key = args.kind==="graph" ? JSON.stringify([args.focus,args.graph,args.walkthrough]) : args.run_id;
  if (key === identity) return;
  identity=key;
  cleanup();
  root.replaceChildren();
  cleanup = args.kind==="graph" ? makeGraph(args) : makePlayback(args);
});
const announce = () => send("streamlit:componentReady", {apiVersion:1});
const readyRetry = setTimeout(announce, 800);
announce();
