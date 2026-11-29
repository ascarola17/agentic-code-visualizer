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

function makeGraph({graph, focus}) {
  const board = element("section", "board", root);
  const toolbar = element("div", "graphbar", board);
  element("strong", "", toolbar, "Dependency graph");
  element("span", "", toolbar, graph.nodes.length + (graph.nodes.length === 1 ? " file · " : " files · ") + graph.edges.length +
    (graph.edges.length === 1 ? " import" : " imports"));
  button(toolbar, "−", () => zoom(.8), "Zoom out").setAttribute("aria-label", "Zoom out");
  button(toolbar, "+", () => zoom(1.25), "Zoom in").setAttribute("aria-label", "Zoom in");
  button(toolbar, "Reset view", fit);
  const scene = svg("svg", {class: "graph", role: "group", "aria-label": "Interactive dependency graph"}, board);
  const definitions = svg("defs", {}, scene);
  const arrow = svg("marker", {id:"arrow", markerWidth:8, markerHeight:8, refX:6, refY:4,
    orient:"auto", markerUnits:"userSpaceOnUse"}, definitions);
  svg("path", {d:"M0 0 L8 4 L0 8 Z", fill:"#457766"}, arrow);
  const viewport = svg("g", {}, scene);
  const layers = Map.groupBy ? Map.groupBy(graph.nodes, node => node.layer) : new Map();
  if (!Map.groupBy) for (const node of graph.nodes) {
    if (!layers.has(node.layer)) layers.set(node.layer, []);
    layers.get(node.layer).push(node);
  }
  const local = new Map();
  const boxWidth = 188, boxHeight = 51, column = 239, row = 68;
  for (const [layer, nodes] of layers) {
    nodes.forEach((node, index) => local.set(node.path, [layer * column, (index - (nodes.length-1)/2) * row]));
  }
  for (const [source, target] of graph.edges) {
    const [x1, y1] = local.get(source), [x2, y2] = local.get(target);
    const sign = x1 <= x2 ? 1 : -1;
    const start = x1 + sign * boxWidth/2, end = x2 - sign * boxWidth/2;
    const mid = (start+end)/2;
    const path = x1 === x2 ? "M"+(x1+boxWidth/2)+" "+y1+" C"+(x1+boxWidth/2+39)+" "+y1+
      " "+(x2+boxWidth/2+39)+" "+y2+" "+(x2+boxWidth/2)+" "+y2 :
      "M"+start+" "+y1+" C"+mid+" "+y1+" "+mid+" "+y2+" "+end+" "+y2;
    svg("path", {d:path, class:source === focus || target === focus ? "edge focused" : "edge",
      "marker-end":"url(#arrow)"}, viewport);
  }
  for (const {path} of graph.nodes) {
    const [nodeX,nodeY] = local.get(path);
    const node = svg("g", {class: path===focus ? "node focus" : "node", tabindex:0, role:"button",
      "aria-label":path, "aria-pressed":String(path===focus),
      transform:"translate("+nodeX+" "+nodeY+")"}, viewport);
    svg("title", {}, node, path);
    svg("rect", {x:-boxWidth/2,y:-boxHeight/2,width:boxWidth,height:boxHeight,rx:8}, node);
    const parts = path.split("/");
    svg("text", {x:0,y:-3,"text-anchor":"middle","font-size":12,"font-weight":700}, node, truncate(parts.pop(),24));
    svg("text", {x:0,y:15,"text-anchor":"middle","font-size":10,class:"parent"}, node,
      truncate(parts.join("/") || "Repository root",27));
    const follow = () => {
      if (path !== focus) send("streamlit:setComponentValue", {value:{path, origin:focus,
        id:Date.now().toString() + Math.random().toString()}, dataType:"json"});
    };
    node.addEventListener("focus", () => {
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
  function fit() {
    const xs = [...local.values()].map(point => point[0]);
    const min = Math.min(...xs), max = Math.max(...xs);
    const width = scene.clientWidth, height = scene.clientHeight;
    scale = Math.min(1.04, (width-42)/(max-min+boxWidth));
    x = width/2-(max+min)/2*scale;
    y = height/2;
    draw();
  }
  function zoom(factor, px=scene.clientWidth/2, py=scene.clientHeight/2) {
    const next = Math.max(.12, Math.min(3, scale*factor));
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
  fit();
  const resize = new ResizeObserver(fit);
  resize.observe(scene);
  return () => resize.disconnect();
}

const display = value => JSON.stringify(value);
function makePlayback({trace, code, initial_view}) {
  const events = trace.events;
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
  for (const [value,label] of [["variables","Variables"],["array","Arrays"],["stack","Call stack"]]) {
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
  const key = args.kind==="graph" ? JSON.stringify([args.focus,args.graph]) : args.run_id;
  if (key === identity) return;
  identity=key;
  cleanup();
  root.replaceChildren();
  cleanup = args.kind==="graph" ? makeGraph(args) : makePlayback(args);
});
const announce = () => send("streamlit:componentReady", {apiVersion:1});
const readyRetry = setTimeout(announce, 800);
announce();
