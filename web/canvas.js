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
const truncate = (text, count) => text.length > count ? "…" + text.slice(1 - count) : text;

function makeGraph({graph, focus, grouped, walkthrough}) {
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
  button(actions, "Fit all", () => fit(true));
  button(actions, "Reset view", () => fit());
  const player = walkthrough ? element("div", "walk-player", board) : null;
  const scene = svg("svg", {class: "graph", role: "group", "aria-label": "Interactive dependency graph"}, board);
  const footer = element("div", "graph-info", board);
  const status = element("span", "graph-status", footer);
  status.setAttribute("aria-live", "polite");
  element("span", "graph-key incoming", footer, "Imported by");
  element("span", "graph-key outgoing", footer, "Imports");
  const definitions = svg("defs", {}, scene);
  for (const [id, color] of [["arrow","#92b3c4"], ["incoming","#f26b5b"], ["outgoing","#2ba6a8"]]) {
    const marker = svg("marker", {id, markerWidth:8, markerHeight:8, refX:7, refY:4,
      orient:"auto", markerUnits:"userSpaceOnUse"}, definitions);
    svg("path", {d:"M0 0 L8 4 L0 8 Z", fill:color}, marker);
  }
  const viewport = svg("g", {}, scene);
  const layers = Map.groupBy ? Map.groupBy(graph.nodes, node => node.layer) : new Map();
  if (!Map.groupBy) for (const node of graph.nodes) {
    if (!layers.has(node.layer)) layers.set(node.layer, []);
    layers.get(node.layer).push(node);
  }
  const local = new Map();
  const boxWidth = 188, boxHeight = 51, column = 239, row = 68;
  const place = (nodes, lane) => nodes.forEach((node, index) =>
    local.set(node.path, [lane * column, (index - (nodes.length-1)/2) * row]));
  place(layers.get(0), 0);
  for (const side of [-1, 1]) {
    let lane = side;
    const distances = [...layers.keys()].filter(layer => Math.sign(layer) === side)
      .sort((a, b) => Math.abs(a) - Math.abs(b));
    for (const distance of distances) {
      const nodes = layers.get(distance);
      const columns = grouped ? Math.ceil(nodes.length / 6) : 1;
      const rows = Math.ceil(nodes.length / columns);
      for (let start = 0; start < nodes.length; start += rows) {
        place(nodes.slice(start, start + rows), lane);
        lane += side;
      }
    }
  }
  const links = [], nodeElements = new Map();
  let hovered = null, keyboard = null;
  function highlight() {
    const candidate = hovered || keyboard;
    const active = nodeElements.get(candidate)?.classList.contains("walk-hidden") ? null : candidate;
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
      edge.setAttribute("marker-end", "url(#" + (direction || "arrow") + ")");
    }
    for (const [path, node] of nodeElements) node.classList.toggle("dim", Boolean(active && !related.has(path)));
    const label = active === "." && grouped ? "Repository root" : active;
    status.textContent = active ? label + " · " + incoming + " incoming · " + outgoing + " outgoing shown" :
      walkthrough ? "Select a revealed file to start a new walkthrough." : "Hover or tab to inspect a node. Drag to pan.";
  }
  for (const [source, target, count = 1] of graph.edges) {
    const [x1, y1] = local.get(source), [x2, y2] = local.get(target);
    const sign = x1 <= x2 ? 1 : -1;
    const start = x1 + sign * boxWidth/2, end = x2 - sign * boxWidth/2;
    const mid = (start+end)/2;
    const path = x1 === x2 ? "M"+(x1+boxWidth/2)+" "+y1+" C"+(x1+boxWidth/2+39)+" "+y1+
      " "+(x2+boxWidth/2+39)+" "+y2+" "+(x2+boxWidth/2)+" "+y2 :
      "M"+start+" "+y1+" C"+mid+" "+y1+" "+mid+" "+y2+" "+end+" "+y2;
    const edge = svg("path", {d:path, class:source === focus || target === focus ? "edge focused" : "edge",
      "marker-end":"url(#arrow)"}, viewport);
    if (grouped) {
      edge.style.setProperty("--weight", Math.min(2.5, Math.log2(count) * .4));
      svg("title", {}, edge, source + " → " + target + " · " + plural(count, "file import"));
    }
    links.push({source, target, count, edge, path});
  }
  for (const {path, label, subtitle} of graph.nodes) {
    const [nodeX,nodeY] = local.get(path);
    const accessibleName = grouped && path === "." ? "Repository root" : path;
    const node = svg("g", {class: path===focus ? "node focus" : "node", tabindex:0, role:"button",
      "aria-label":accessibleName, "aria-pressed":String(path===focus),
      transform:"translate("+nodeX+" "+nodeY+")"}, viewport);
    nodeElements.set(path, node);
    svg("title", {}, node, accessibleName);
    svg("rect", {x:-boxWidth/2,y:-boxHeight/2,width:boxWidth,height:boxHeight,rx:8}, node);
    const parts = path.split("/");
    const name = parts.pop();
    svg("text", {x:0,y:-3,"text-anchor":"middle","font-size":12,"font-weight":700}, node, truncate(label || name,24));
    svg("text", {x:0,y:15,"text-anchor":"middle","font-size":10,class:"parent"}, node,
      truncate(subtitle || parts.join("/") || "Repository root",27));
    const follow = () => {
      if (path !== focus) send("streamlit:setComponentValue", {value:{path, origin:focus,
        id:Date.now().toString() + Math.random().toString()}, dataType:"json"});
    };
    node.addEventListener("pointerenter", () => {hovered = path; highlight();});
    node.addEventListener("pointerleave", () => {hovered = null; highlight();});
    node.addEventListener("blur", () => {keyboard = null; highlight();});
    node.addEventListener("focus", () => {
      keyboard = path;
      highlight();
      const viewX = x + nodeX * scale, viewY = y + nodeY * scale;
      if (viewX < 20 || viewX > scene.clientWidth - 20 || viewY < 20 || viewY > scene.clientHeight - 20) {
        x = scene.clientWidth/2 - nodeX*scale;
        y = scene.clientHeight/2 - nodeY*scale;
        draw();
      }
    });
    node.addEventListener("click", follow);
    node.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); follow(); }
    });
  }
  let x=0,y=0,scale=1, drag;
  function draw() { viewport.setAttribute("transform", "translate("+x+" "+y+") scale("+scale+")"); }
  function fit(showAll = false) {
    const points = [...local.values()];
    const xs = points.map(point => point[0]), ys = points.map(point => point[1]);
    const left = Math.min(...xs), right = Math.max(...xs);
    const top = Math.min(...ys), bottom = Math.max(...ys);
    const width = scene.clientWidth, height = scene.clientHeight;
    const scaleX = (width-42)/(right-left+boxWidth+24);
    const scaleY = (height-36)/(bottom-top+boxHeight);
    scale = Math.max(.025, Math.min(1.04, scaleX, showAll ? scaleY : 1.04));
    x = width/2-(right+left)/2*scale;
    y = height/2-(showAll ? (bottom+top)/2*scale : 0);
    if (!showAll && width < 520 && scale < .88) {
      const [focusX, focusY] = local.get(focus);
      scale = .88;
      x = width/2-focusX*scale;
      y = height/2-focusY*scale;
    }
    draw();
  }
  function zoom(factor, px=scene.clientWidth/2, py=scene.clientHeight/2) {
    const next = Math.max(.025, Math.min(3, scale*factor));
    x = px-(px-x)*next/scale;
    y = py-(py-y)*next/scale;
    scale=next;
    draw();
  }
  scene.addEventListener("wheel", event => {
    event.preventDefault();
    const rect = scene.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.13 : .885, event.clientX-rect.left, event.clientY-rect.top);
  }, {passive:false});
  scene.addEventListener("pointerdown", event => {
    if (event.button !== 0 || event.target.closest(".node")) return;
    drag = {x:event.clientX-x, y:event.clientY-y};
    scene.setPointerCapture(event.pointerId);
    scene.classList.add("panning");
  });
  scene.addEventListener("pointermove", event => {
    if (!drag) return;
    x=event.clientX-drag.x; y=event.clientY-drag.y;
    draw();
  });
  for (const type of ["pointerup","pointercancel","lostpointercapture"]) scene.addEventListener(type, () => {
    drag = undefined; scene.classList.remove("panning");
  });
  fit(Boolean(walkthrough));
  highlight();
  const resize = new ResizeObserver(() => fit(Boolean(walkthrough)));
  resize.observe(scene);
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
    for (const [path, node] of nodeElements) {
      const shown = hops.get(path) <= step;
      node.classList.toggle("walk-hidden", !shown);
      node.classList.toggle("walk-arrival", shown && hops.get(path) > previous);
      node.setAttribute("tabindex", shown ? "0" : "-1");
    }
    for (const {source, target, edge, path} of links) {
      const arrival = Math.max(hops.get(source), hops.get(target));
      edge.classList.toggle("walk-hidden", arrival > step);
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

function makeNavigationReplay({replay}) {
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
  element("strong", "", source, "Indexed source preview");
  element("p", "nav-muted", source, replay.inspected
    ? "Preview for you. Qwen requested a bounded excerpt of this file; it did not execute it."
    : "For you to inspect. Not read or executed by Qwen.");
  const listing = element("div", "nav-listing", source);
  for (const [offset, line] of replay.source_lines.entries()) {
    const number = replay.source_start + offset;
    const row = element("div", number === replay.anchor ? "nav-line anchor" : "nav-line", listing);
    element("span", "", row, String(number));
    element("code", "", row, line || " ");
  }
  if (!replay.source_lines.length) element("p", "nav-muted", listing, "No source lines to display.");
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
    range.value = String(step);
    range.setAttribute("aria-valuetext", event.label);
    counter.textContent = (step + 1) + " / " + replay.steps.length;
    back.disabled = step === 0; next.disabled = step === replay.steps.length - 1;
    markers.forEach((marker, index) => marker.setAttribute("aria-pressed", String(index === step)));
    evidence.replaceChildren();
    element("h3", "", evidence, event.title);
    element("p", "nav-muted", evidence, event.note);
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
  cleanup = args.kind==="graph" ? makeGraph(args) :
    args.kind==="navigation-replay" ? makeNavigationReplay(args) : makePlayback(args);
});
const announce = () => send("streamlit:componentReady", {apiVersion:1});
const readyRetry = setTimeout(announce, 800);
announce();
