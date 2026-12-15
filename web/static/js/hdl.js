// hdl.js - the linked Waveform / Diagram / HDL Code / Signals / Theory views
// for the VHDL experiments of Chapters 2 and 3.
//
// The structure comes from GET api/hdl (web/hdl.py reads the .vhd files):
// every entity has ports, signals and "nodes" (instances, concurrent
// assignments, processes) with the signals each one reads and drives. This
// file draws one entity at a time as a block diagram, lets the student open
// sub-blocks (the "path" is the list of instance labels from the testbench
// down), and links three things by name:
//     a wire in the diagram  <->  a row in the waveform  <->  lines of VHDL
// A waveform signal is matched by its GHDL scope ("tb_alu/dut") + name, which
// is exactly the instance path + signal name used here.
"use strict";

const HdlLab = (() => {
  const SVGNS = "http://www.w3.org/2000/svg";
  const TABS = [["linked", "Linked view"], ["steps", "CPU steps"],
                ["wave", "Waveform"], ["diagram", "Diagram"],
                ["code", "HDL Code"], ["signals", "Signals"],
                ["theory", "Theory"]];
  const KEYWORDS = /\b(library|use|all|entity|architecture|is|of|port|generic|map|in|out|signal|constant|begin|end|process|if|then|elsif|else|when|for|to|downto|generate|others|not|and|or|xor|nand|rising_edge|std_logic_vector|std_logic|unsigned|work)\b/gi;

  let L = null;          // state of the lab currently on screen
  let seq = 0;           // guards against out-of-order async show() calls

  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g,
    c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const h = (tag, cls, html) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  };
  const svg = (tag, attrs, text) => {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  };

  // =========================================================================
  // Entry point
  // =========================================================================
  let designCache = null;
  async function show(container, exp, tb, data) {
    const my = ++seq;
    let design;
    try {
      // the structure only changes when the VHDL files do: load it once
      designCache = designCache || await (await fetch("api/hdl")).json();
      design = designCache;
    } catch (e) {
      container.textContent = "Could not load the design structure: " + e.message;
      return;
    }
    if (my !== seq) return;
    const prev = L && L.exp.id === exp.id && L.tb === tb ? L : null;
    L = {
      exp, tb, data: data || {}, design,
      vcd: data && data.vcd, trace: data && data.trace,
      // 'top' is the entity at the root of the path: the testbench, or any
      // component picked from the library (shown without waveform values)
      top: prev ? prev.top : tb,
      path: prev ? prev.path : [],
      sel: prev ? prev.sel : null,
      tab: prev ? prev.tab : "linked",
      folds: prev ? prev.folds : {},
      compact: prev ? prev.compact : false,
      zoom: prev ? prev.zoom : null,
      root: container, el: {},
    };
    if (!entAt(L.path)) { L.path = []; L.sel = null; }
    if (!L.trace && L.tab === "steps") L.tab = "linked";
    build();
  }

  // ---- hierarchy helpers ---------------------------------------------------
  const ents = () => L.design.entities;
  const linked = () => L.top === L.tb;      // is the view tied to the waveform?
  function entAt(path) {
    let e = ents()[L.top];
    for (const step of path) {
      const n = e && e.nodes.find(x => x.id === step.id);
      e = n && ents()[n.entity];
    }
    return e || null;
  }
  const cur = () => entAt(L.path);
  function segment(ent, step) {              // GHDL scope name of one step
    const n = ent.nodes.find(x => x.id === step.id);
    return n && n.gen ? `${n.gen.label}(${step.k || 0})/${step.id}` : step.id;
  }
  function scopeOf(path) {
    const parts = [L.tb];
    let e = ents()[L.tb];
    for (const step of path) {
      parts.push(segment(e, step));
      e = ents()[e.nodes.find(x => x.id === step.id).entity];
    }
    return parts.join("/");
  }
  function pathFromScope(scope) {            // inverse of scopeOf
    const parts = scope.split("/");
    if (parts[0] !== L.tb || !linked()) return null;
    const path = [];
    let e = ents()[L.tb];
    for (let i = 1; i < parts.length && e; i++) {
      let step = {id: parts[i]};
      const g = /^(\w+)\((\d+)\)$/.exec(parts[i]);
      if (g && i + 1 < parts.length) step = {id: parts[++i], k: +g[2]};
      const n = e.nodes.find(x => x.id === step.id && x.kind === "instance");
      if (!n) break;
      path.push(step);
      e = ents()[n.entity];
    }
    return path;
  }
  function vcdSignal(netId, path) {
    if (!L.vcd || !linked()) return null;
    const scope = scopeOf(path || L.path);
    return L.vcd.signals.find(s => s.path === scope && s.name === netId) || null;
  }
  function valueOf(netId) {
    const s = vcdSignal(netId);
    return s ? WaveViewer.valueOf(s.id) : null;
  }

  // =========================================================================
  // Graph of the current entity
  // =========================================================================
  function graph(ent) {
    const nets = {};
    const add = (n, kind) => { nets[n.id] = Object.assign({}, n, {kind, drivers: [], sinks: []}); };
    ent.ports.forEach(p => add(p, p.dir === "out" ? "out" : "in"));
    ent.generics.forEach(g => add(g, "generic"));
    ent.signals.forEach(s => add(s, "signal"));

    const nodes = [];
    ent.nodes.forEach(n => {
      const ins = n.inputs.filter(p => nets[p.net]);
      const outs = n.outputs.filter(p => nets[p.net]);
      const base = {kind: n.kind, ref: n, clocked: n.clocked, sel: n.id};
      if (ent.testbench && n.kind === "process" && ins.length && outs.length) {
        // A testbench process both drives the chips and checks their
        // outputs. Draw it twice - stimulus on the left, checks on the
        // right - so the picture reads left to right without a loop.
        nodes.push(Object.assign({id: n.id, ins: [], outs, title: "stimulus"}, base));
        nodes.push(Object.assign({id: n.id + "@checks", ins, outs: [], title: "checks (assert)"}, base));
      } else {
        nodes.push(Object.assign({id: n.id, ins, outs, title: n.label}, base));
      }
    });
    nodes.forEach(n => {
      n.ins.forEach((p, i) => nets[p.net].sinks.push({node: n, i}));
      n.outs.forEach((p, i) => nets[p.net].drivers.push({node: n, i}));
    });
    const ports = [];
    Object.values(nets).forEach(net => {
      if (net.kind === "signal") return;
      if (net.kind === "generic" && !net.sinks.length) return;
      const out = net.kind === "out";
      const pn = {id: "port:" + net.id, kind: "port", side: out ? "out" : "in",
                  net: net.id, ins: [], outs: []};
      const pin = {pin: net.id, net: net.id, slice: ""};
      if (out) { pn.ins.push(pin); net.sinks.push({node: pn, i: 0}); }
      else { pn.outs.push(pin); net.drivers.push({node: pn, i: 0}); }
      ports.push(pn);
    });
    const all = ports.filter(p => p.side === "in").concat(nodes,
                ports.filter(p => p.side === "out"));
    const edges = [];
    Object.values(nets).forEach(net => net.drivers.forEach(d =>
      net.sinks.forEach(s => edges.push({net: net.id, from: d, to: s,
                                         self: d.node === s.node}))));
    return {ent, nets, nodes: all, edges};
  }

  // ---- layout: columns by signal-flow depth ---------------------------------
  // Feedback loops are cut at the inputs of clocked blocks (registers), the
  // way a datapath is normally drawn; any other loop is cut where a
  // depth-first search finds it.
  function layout(g) {
    const ids = g.nodes.map(n => n.id);
    const byId = new Map(g.nodes.map(n => [n.id, n]));
    const pairs = new Map();
    g.edges.forEach(e => {
      if (!e.self) pairs.set(e.from.node.id + ">" + e.to.node.id, [e.from.node.id, e.to.node.id]);
    });
    const succ = new Map(ids.map(i => [i, []]));
    pairs.forEach(([u, v]) => succ.get(u).push(v));

    // strongly connected components (Tarjan)
    const index = new Map(), low = new Map(), comp = new Map(), stack = [];
    let counter = 0, ncomp = 0;
    const strong = u => {
      index.set(u, counter); low.set(u, counter); counter++; stack.push(u);
      succ.get(u).forEach(v => {
        if (!index.has(v)) { strong(v); low.set(u, Math.min(low.get(u), low.get(v))); }
        else if (!comp.has(v)) low.set(u, Math.min(low.get(u), index.get(v)));
      });
      if (low.get(u) === index.get(u)) {
        let v;
        do { v = stack.pop(); comp.set(v, ncomp); } while (v !== u);
        ncomp++;
      }
    };
    ids.forEach(u => { if (!index.has(u)) strong(u); });

    const back = new Set();
    pairs.forEach(([u, v], key) => {
      if (comp.get(u) === comp.get(v) && byId.get(v).clocked) back.add(key);
    });
    const state = new Map(), order = [];
    const dfs = u => {
      state.set(u, 1);
      succ.get(u).forEach(v => {
        const key = u + ">" + v;
        if (back.has(key)) return;
        if (state.get(v) === 1) back.add(key);
        else if (!state.has(v)) dfs(v);
      });
      state.set(u, 2); order.push(u);
    };
    ids.forEach(u => { if (!state.has(u)) dfs(u); });
    order.reverse();                                   // topological order

    const layer = new Map(ids.map(i => [i, byId.get(i).kind === "port" ? 0 : 1]));
    order.forEach(u => succ.get(u).forEach(v => {
      if (!back.has(u + ">" + v)) layer.set(v, Math.max(layer.get(v), layer.get(u) + 1));
    }));
    let last = 1;
    g.nodes.forEach(n => { if (n.kind !== "port") last = Math.max(last, layer.get(n.id)); });
    g.nodes.forEach(n => {
      if (n.kind === "port") layer.set(n.id, n.side === "in" ? 0 : last + 1);
    });
    // a block that only feeds later columns moves right, next to its reader
    order.slice().reverse().forEach(u => {
      const n = byId.get(u);
      if (n.kind === "port") return;
      const fwd = succ.get(u).filter(v => !back.has(u + ">" + v));
      const hasPred = [...pairs.values()].some(([a, b]) => b === u && !back.has(a + ">" + b)
                                                && byId.get(a).kind !== "port");
      if (fwd.length && !hasPred)
        layer.set(u, Math.max(layer.get(u), Math.min(...fwd.map(v => layer.get(v))) - 1));
    });

    const cols = [];
    g.nodes.forEach(n => { (cols[layer.get(n.id)] = cols[layer.get(n.id)] || []).push(n); });
    for (let i = 0; i < cols.length; i++) cols[i] = cols[i] || [];

    // order inside each column: average position of the connected blocks
    const pos = new Map();
    const place = () => cols.forEach(c => c.forEach((n, i) => pos.set(n.id, i)));
    place();
    const neigh = new Map(ids.map(i => [i, []]));
    pairs.forEach(([u, v]) => { neigh.get(u).push(v); neigh.get(v).push(u); });
    for (let sweep = 0; sweep < 6; sweep++) {
      const range = [...cols.keys()];
      if (sweep % 2) range.reverse();
      range.forEach(ci => {
        const dir = sweep % 2 ? 1 : -1;
        const key = n => {
          const ns = neigh.get(n.id).filter(v => Math.sign(layer.get(v) - ci) === dir);
          return ns.length ? ns.reduce((a, v) => a + pos.get(v), 0) / ns.length : pos.get(n.id);
        };
        const keyed = cols[ci].map(n => [key(n), n]);
        keyed.sort((a, b) => a[0] - b[0]);
        cols[ci] = keyed.map(k => k[1]);
        cols[ci].forEach((n, i) => pos.set(n.id, i));
      });
    }
    return {cols, back};
  }

  // ---- sizes ----------------------------------------------------------------
  const CH = 6.7;                                 // width of one 11px mono char
  const netLabel = net => net.name + (net.width > 1 ? `[${net.width}]`
                         : net.width == null ? "[…]" : "");
  // Text written next to a driving pin (mode "inst" / "logic") or inside a
  // port tag (mode "port"). An instance's pins carry the child's port names,
  // so the wire it drives is named outside the box; a logic node already
  // shows the name inside. With a time cursor, every label shows the value.
  function wireText(net, mode, slice, v) {
    if (v != null) return net.name + "=" + v;
    if (mode === "port") return netLabel(net);
    if (mode === "inst") return netLabel(net) + slice;
    return slice ? net.name + slice : "";
  }
  function wireRoom(net, mode, slice) {          // widest text, in characters
    const live = L.vcd ? net.name.length + (net.width > 1 ? 7 : 2) : 0;
    return Math.max(live, wireText(net, mode, slice, null).length);
  }
  const modeOf = n => n.kind === "port" ? "port" : n.kind === "instance" ? "inst" : "logic";
  function pinText(n, p, isOut) {
    if (n.kind === "instance") return p.pin;
    return p.net;
  }
  function measure(g, n) {
    if (n.kind === "port") {
      const net = g.nets[n.net];
      n.w = Math.round(wireRoom(net, "port", "") * CH + 24); n.h = 24;
      return;
    }
    const ref = n.ref;
    n.sub = n.kind === "instance" ? ref.entity : "";
    const rows = Math.max(n.ins.length, n.outs.length, 1);
    const inW = Math.max(0, ...n.ins.map(p => pinText(n, p, false).length));
    const outW = Math.max(0, ...n.outs.map(p => pinText(n, p, true).length));
    n.head = n.sub ? 36 : 24;
    n.w = Math.round(Math.max(n.title.length * 7.6 + 34, n.sub.length * CH + 20,
                              (inW + outW) * CH + 34, 64));
    n.h = n.head + rows * 17 + 6;
  }
  const pinY = (n, i, count) => n.kind === "port" ? n.y + n.h / 2
    : n.y + n.head + 17 * i + 9 + (Math.max(n.ins.length, n.outs.length, 1) - count) * 8.5;

  // =========================================================================
  // DOM skeleton
  // =========================================================================
  function build() {
    const root = L.root;
    root.innerHTML = "";
    const lab = h("div", "lab");

    const tabs = h("div", "lab-tabs");
    TABS.forEach(([id, label]) => {
      if (id === "steps" && !L.trace) return;
      const b = h("button", "lab-tab", esc(label));
      b.type = "button"; b.dataset.tab = id;
      b.onclick = () => setTab(id);
      tabs.appendChild(b);
    });
    lab.appendChild(tabs);

    L.el.scope = lab.appendChild(h("div", "lab-scope"));
    L.el.inspect = lab.appendChild(h("div", "lab-inspect"));

    const panels = L.el.panels = lab.appendChild(h("div", "lab-panels"));
    const panel = (id, title) => {
      const p = panels.appendChild(h("section", "lab-panel p-" + id));
      p.appendChild(h("h3", "lab-ptitle", esc(title)));
      return p.appendChild(h("div", "lab-pbody"));
    };
    if (L.trace) L.el.steps = panel("steps", "CPU, cycle by cycle");
    L.el.wave = panel("wave", "Waveform");
    L.el.diagram = panel("diagram", "Diagram");
    L.el.code = panel("code", "HDL Code");
    L.el.signals = panel("signals", "Signals");
    L.el.theory = panel("theory", "Theory");
    root.appendChild(lab);

    if (L.trace) {
      CpuView.render(L.el.steps, L.trace, step => {
        if (step.time != null) { WaveViewer.setCursor(step.time); renderValues(); }
      });
    }
    if (L.vcd) {
      WaveViewer.render(L.el.wave, L.vcd, {onSelect: fromWaveform, onCursor: renderValues});
      if (L.vcd.total_signals > L.vcd.signals.length)
        L.el.wave.appendChild(h("div", "note",
          `Showing the ${L.vcd.signals.length} signals nearest the top of the ` +
          `hierarchy (the simulation has ${L.vcd.total_signals}).`));
    } else {
      L.el.wave.appendChild(h("div", "lab-empty",
        "Press <b>Run</b> to simulate this testbench in GHDL and see the waveform. " +
        "The diagram and the HDL code are available already."));
    }
    setTab(L.tab);
    renderAll();
  }

  function setTab(id) {
    L.tab = id;
    L.el.panels.dataset.tab = id;
    L.root.querySelectorAll(".lab-tab").forEach(b =>
      b.classList.toggle("active", b.dataset.tab === id));
    WaveViewer.refresh();
    if (L.el.svgWrap) fitDiagram();
  }

  function renderAll() {
    renderScope(); renderDiagram(); renderCode(); renderSignals();
    renderTheory(); renderInspect(); syncWave();
  }

  // =========================================================================
  // Navigation bar (where am I in the hierarchy)
  // =========================================================================
  function renderScope() {
    const box = L.el.scope;
    box.innerHTML = "";
    const up = h("button", "lab-up", "▲ Up");
    up.type = "button"; up.disabled = !L.path.length;
    up.title = "Back to the parent block";
    up.onclick = () => goTo(L.path.slice(0, -1), {type: "node", id: L.path[L.path.length - 1].id});
    box.appendChild(up);

    const crumbs = h("span", "lab-crumbs");
    const crumb = (label, sub, path, here) => {
      const b = h(here ? "span" : "button", "lab-crumb" + (here ? " here" : ""),
                  `${esc(label)}<small>${esc(sub)}</small>`);
      if (!here) { b.type = "button"; b.onclick = () => goTo(path, null); }
      crumbs.appendChild(b);
    };
    let e = ents()[L.top];
    crumb(L.top, linked() ? "testbench" : "component library", [], !L.path.length);
    L.path.forEach((step, i) => {
      const n = e.nodes.find(x => x.id === step.id);
      crumbs.appendChild(h("span", "lab-sep", "▸"));
      crumb(n.label, n.entity, L.path.slice(0, i + 1), i === L.path.length - 1);
      if (n.gen && n.gen.count) {
        const sel = h("select", "lab-gen");
        sel.title = `generate index ${n.gen.var}`;
        for (let k = 0; k < n.gen.count; k++) {
          const o = h("option", "", `${n.gen.var} = ${k}`);
          o.value = k; o.selected = k === (step.k || 0);
          sel.appendChild(o);
        }
        sel.onchange = () => { step.k = +sel.value; L.path = L.path.slice(0, i + 1); L.sel = null; renderAll(); };
        crumbs.appendChild(sel);
      }
      e = ents()[n.entity];
    });
    box.appendChild(crumbs);
    const ent = cur();

    // any component can also be opened on its own, e.g. one that this
    // testbench does not use
    const lib = h("select", "lab-gen lab-lib");
    lib.title = "Open any component on its own (no waveform values)";
    const first = h("option", "", linked() ? "All components…" : "← back to " + esc(L.tb));
    first.value = "";
    lib.appendChild(first);
    Object.values(ents()).filter(x => !x.testbench)
      .sort((a, b) => a.file.localeCompare(b.file) || a.src[0] - b.src[0])
      .forEach(x => {
        const o = h("option", "", `${esc(x.name)} - ${esc(x.title)}`);
        o.value = x.name.toLowerCase();
        lib.appendChild(o);
      });
    lib.onchange = () => { L.top = lib.value || L.tb; goTo([], null); };
    box.appendChild(lib);
    box.appendChild(h("span", "lab-enttitle",
      `<b>${esc(ent.title)}</b> <span class="note">${esc(ent.file)}</span>`));
  }

  function goTo(path, sel) {
    L.path = path; L.sel = sel; L.zoom = null;
    renderAll();
  }
  function enter(nodeId) {
    const n = cur().nodes.find(x => x.id === nodeId);
    if (!n || n.kind !== "instance" || !ents()[n.entity]) return;
    goTo(L.path.concat([{id: nodeId, k: 0}]), null);
  }

  // =========================================================================
  // Selection
  // =========================================================================
  function select(sel, origin) {
    L.sel = sel;
    renderHighlights(); renderCode(); renderSignals(); renderInspect();
    if (origin !== "wave") syncWave();
  }
  function syncWave() {
    if (!L.vcd) return;
    const g = L.g, sel = L.sel;
    if (!sel) { WaveViewer.highlight([], false); return; }
    let netIds = [sel.id];
    if (sel.type === "node") {
      const n = cur().nodes.find(x => x.id === sel.id);
      netIds = n ? n.inputs.concat(n.outputs).map(p => p.net) : [];
    }
    const ids = netIds.map(id => vcdSignal(id)).filter(Boolean).map(s => s.id);
    // a single signal is added to the waveform if it is not shown yet; for a
    // block, only the rows that are already there are marked
    WaveViewer.highlight(ids, sel.type === "net");
  }
  function fromWaveform(sig) {                 // a waveform row was clicked
    const path = pathFromScope(sig.path);
    if (!path) return;
    const ent = entAt(path);
    const known = ent && ent.ports.concat(ent.signals, ent.generics).some(n => n.id === sig.name);
    const same = JSON.stringify(path) === JSON.stringify(L.path);
    const sel = known ? {type: "net", id: sig.name} : null;
    if (same) select(sel, "wave");
    else { L.path = path; L.sel = sel; L.zoom = null; renderAll(); }
  }

  // =========================================================================
  // Diagram
  // =========================================================================
  // Place the blocks on a grid of columns and rows. The grid comes from the
  // automatic layout (one row), or from the entity's hand-written "layout"
  // note ({node id: [column, row]}) when a design reads better in two rows.
  function place(g, ent) {
    const auto = layout(g);
    const cell = new Map();
    const hand = ent.layout && g.nodes.every(n => n.kind === "port" || ent.layout[n.id]);
    if (hand) {
      let lastCol = 0;
      g.nodes.forEach(n => { if (n.kind !== "port") lastCol = Math.max(lastCol, ent.layout[n.id][0]); });
      g.nodes.forEach(n => cell.set(n.id, n.kind !== "port" ? ent.layout[n.id]
        : ent.layout["port:" + n.net] || [n.side === "in" ? 0 : lastCol + 1, 0]));
    } else {
      auto.cols.forEach((c, ci) => c.forEach(n => cell.set(n.id, [ci, 0])));
    }
    const order = new Map();
    (hand ? g.nodes : auto.cols.flat()).forEach((n, i) => order.set(n.id, i));
    return {cell, order};
  }

  function renderDiagram() {
    const ent = cur();
    const g = L.g = graph(ent);
    g.nodes.forEach(n => measure(g, n));
    const {cell, order} = place(g, ent);

    const M = 16, TOP = 30;
    // In a large diagram, a signal that feeds many blocks (the CPU's
    // 'instruction') is not drawn as wires: each reader gets a short named
    // stub instead, as in a real schematic.
    const big = g.nodes.filter(n => n.kind !== "port").length >= 12;
    // So are wires between the two rows of a hand-placed diagram.
    const stubbed = e => big && (g.nets[e.net].sinks.length >= 4 || e.from.node.row !== e.to.node.row);
    const allStub = new Set(Object.keys(g.nets));
    const GAPY = big ? 26 : 20;

    // group the blocks by grid cell
    const cells = new Map();
    let nCols = 0, nRows = 0;
    g.nodes.slice().sort((x, y) => order.get(x.id) - order.get(y.id)).forEach(n => {
      const [c, r] = cell.get(n.id);
      n.col = c; n.row = r;
      nCols = Math.max(nCols, c + 1); nRows = Math.max(nRows, r + 1);
      const key = c + "," + r;
      if (!cells.has(key)) cells.set(key, []);
      cells.get(key).push(n);
    });
    const colW = Array(nCols).fill(0), colGap = Array(nCols).fill(46), rowH = Array(nRows).fill(0);
    const colPad = Array(nCols).fill(0);      // room left of a column for stub names
    cells.forEach((list, key) => {
      const [c, r] = key.split(",").map(Number);
      colW[c] = Math.max(colW[c], ...list.map(n => n.w));
      rowH[r] = Math.max(rowH[r], list.reduce((sum, n) => sum + n.h, 0) + GAPY * (list.length - 1));
      // room for the wire names written to the right of this column
      list.forEach(n => n.outs.forEach(o => {
        if (n.kind !== "port")
          colGap[c] = Math.max(colGap[c], wireRoom(g.nets[o.net], modeOf(n), o.slice || "") * CH + 22);
      }));
    });
    g.edges.forEach(e => {
      if (!stubbed(e)) { allStub.delete(e.net); return; }
      const b = e.to.node, pin = b.ins[e.to.i];
      if (b.kind === "instance")
        colPad[b.col] = Math.max(colPad[b.col], (e.net + (pin.slice || "")).length * CH * 0.95 + 8);
    });
    // wires that run backwards (feedback) or to another row use a lane
    // below the row they start from
    const isLane = e => !e.self && !stubbed(e) && e.to.node.col <= e.from.node.col;
    const lanes = Array.from({length: nRows}, () => []);
    g.edges.forEach(e => {
      if (!isLane(e)) return;
      const r = Math.min(e.from.node.row, e.to.node.row);
      if (!lanes[r].includes(e.net)) lanes[r].push(e.net);
    });
    const colX = [], rowY = [];
    let x = M;
    for (let c = 0; c < nCols; c++) { x += colPad[c]; colX[c] = x; if (colW[c]) x += colW[c] + colGap[c]; }
    let y = TOP;
    for (let r = 0; r < nRows; r++) { rowY[r] = y; y += rowH[r] + 30 + lanes[r].length * 9; }
    cells.forEach((list, key) => {
      const [c, r] = key.split(",").map(Number);
      const hgt = list.reduce((sum, n) => sum + n.h, 0) + GAPY * (list.length - 1);
      let yy = rowY[r] + (rowH[r] - hgt) / 2;
      list.forEach(n => {
        n.x = n.kind === "port" ? (n.side === "in" ? colX[c] + colW[c] - n.w : colX[c])
                                : colX[c] + (colW[c] - n.w) / 2;
        n.y = yy; yy += n.h + GAPY;
      });
    });
    const lastC = nCols - 1;
    const W = colX[lastC] + colW[lastC] + M, H = y - 8;

    const box = L.el.diagram;
    box.innerHTML = "";
    const bar = h("div", "dg-bar");
    bar.innerHTML =
      `<button type="button" data-z="out" title="Zoom out">−</button>
       <button type="button" data-z="in" title="Zoom in">+</button>
       <button type="button" data-z="fit">Fit</button>
       <span class="dg-legend">
         <span class="lg lg-inst"></span>sub-block (double-click to open)
         <span class="lg lg-logic"></span>logic
         <span class="lg lg-clk"></span>clocked (storage)
         ${big ? '<span class="lg lg-stub"></span>named stub = signal read by many blocks' : ""}
         ${L.vcd ? '<span class="lg lg-on"></span>wire = 1' : ""}</span>`;
    box.appendChild(bar);
    bar.querySelectorAll("button").forEach(b => b.onclick = () => {
      if (b.dataset.z === "fit") L.zoom = null;
      else L.zoom = (L.zoom || L.fit) * (b.dataset.z === "in" ? 1.2 : 1 / 1.2);
      fitDiagram();
    });

    const wrap = L.el.svgWrap = box.appendChild(h("div", "dg-wrap"));
    const root = L.el.svg = svg("svg", {viewBox: `0 0 ${W} ${H}`, class: "dg"});
    L.dim = {W, H};
    wrap.appendChild(root);
    root.addEventListener("click", () => select(null));

    // the outline of the component itself
    if (ent.ports.length) {
      const x0 = colX[0] + colW[0] - 8, x1 = colX[lastC] + 8;
      root.appendChild(svg("rect", {x: x0, y: 6, width: x1 - x0, height: H - 12, rx: 10, class: "dg-frame"}));
      root.appendChild(svg("text", {x: x0 + 12, y: 22, class: "dg-frametitle"},
                           `${ent.name}  (architecture ${ent.arch})`));
    }

    // wires
    const gE = root.appendChild(svg("g"));
    const labelled = new Set();
    const pick = (el, net) => el.addEventListener("click", ev => { ev.stopPropagation(); select({type: "net", id: net}); });
    const nameWire = (parent, a, e, x1, y1) => {       // once per driving pin
      if (a.kind === "port" || labelled.has(e.net + a.id)) return;
      labelled.add(e.net + a.id);
      const slice = a.outs[e.from.i].slice || "";
      const t = svg("text", {x: x1 + 5, y: y1 - 4, class: "dg-netlabel", "data-net": e.net,
                             "data-label": e.net, "data-mode": modeOf(a), "data-slice": slice},
                    wireText(g.nets[e.net], modeOf(a), slice, null));
      pick(t, e.net);
      parent.appendChild(t);
    };
    g.edges.forEach(e => {
      const a = e.from.node, b = e.to.node, net = g.nets[e.net];
      const x1 = a.x + a.w, y1 = pinY(a, e.from.i, a.outs.length);
      const x2 = b.x, y2 = pinY(b, e.to.i, b.ins.length);
      const grp = svg("g", {class: "dg-edge" + (net.width === 1 ? "" : " bus"), "data-net": e.net});
      const tipText = netLabel(net) + (net.desc ? " - " + net.desc : "");
      let d;
      if (stubbed(e)) {
        grp.classList.add("stub");
        d = `M${x2 - 16} ${y2} H${x2}`;
        grp.appendChild(svg("circle", {cx: x2 - 18, cy: y2, r: 2.5, class: "stubend"}));
        if (!labelled.has("stub" + e.net + a.id)) {
          labelled.add("stub" + e.net + a.id);
          grp.appendChild(svg("path", {d: `M${x1} ${y1} h14`, class: "wire"}));
          grp.appendChild(svg("circle", {cx: x1 + 16, cy: y1, r: 2.5, class: "stubend"}));
        }
        if (b.kind === "instance")
          grp.appendChild(svg("text", {x: x2 - 23, y: y2 + 3.5, class: "dg-stublabel", "text-anchor": "end"},
                              net.name + (b.ins[e.to.i].slice || "")));
        grp.appendChild(svg("title", {}, tipText + ` (drawn as stubs: it is read by ${net.sinks.length} blocks)`));
      } else {
        if (e.self) {
          d = `M${x1} ${y1} h12 V${a.y - 10} H${x2 - 12} V${y2} H${x2}`;
        } else if (isLane(e)) {
          const r = Math.min(a.row, b.row), k = lanes[r].indexOf(e.net);
          const yb = rowY[r] + rowH[r] + 14 + k * 9;
          d = `M${x1} ${y1} h${12 + k * 4} V${yb} H${x2 - 14 - k * 4} V${y2} H${x2}`;
        } else {
          const dx = Math.max(24, (x2 - x1) * 0.5);
          d = `M${x1} ${y1} C${x1 + dx} ${y1} ${x2 - dx} ${y2} ${x2} ${y2}`;
        }
        grp.appendChild(svg("title", {}, tipText));
        const sl = b.ins[e.to.i] && b.ins[e.to.i].slice;
        if (sl) gE.appendChild(svg("text", {x: x2 - 4, y: y2 - 4, class: "dg-slice", "text-anchor": "end"}, sl));
      }
      grp.insertBefore(svg("path", {d, class: "wire"}), grp.firstChild);
      grp.insertBefore(svg("path", {d, class: "hit"}), grp.firstChild);
      pick(grp, e.net);
      gE.appendChild(grp);
      const far = allStub.has(e.net);        // no wire leaves the pin: name the stub end
      nameWire(gE, a, e, x1 + (far ? 16 : 0), y1 + (far ? 7.5 : 0));
    });

    // blocks
    const gN = root.appendChild(svg("g"));
    g.nodes.forEach(n => {
      const grp = svg("g", {class: `dg-node k-${n.kind}`, "data-node": n.sel || n.id, transform: `translate(${n.x},${n.y})`});
      if (n.kind === "port") {
        const net = g.nets[n.net];
        grp.setAttribute("data-net", n.net);
        grp.classList.add(n.side === "in" ? "in" : "out", "k-" + net.kind);
        const w = n.w, hh = n.h, c = 8;
        const pts = n.side === "in"
          ? `0,0 ${w - c},0 ${w},${hh / 2} ${w - c},${hh} 0,${hh}`
          : `0,${hh / 2} ${c},0 ${w},0 ${w},${hh} ${c},${hh}`;
        grp.appendChild(svg("polygon", {points: pts, class: "box"}));
        const t = svg("text", {x: n.side === "in" ? 7 : c + 5, y: hh / 2 + 4, class: "pname"});
        t.setAttribute("data-label", n.net);
        t.setAttribute("data-mode", "port");
        t.textContent = netLabel(net);
        grp.appendChild(t);
        grp.appendChild(svg("title", {}, (net.kind === "generic" ? "generic (fixed when built)" :
          n.side === "in" ? "input port" : "output port") + (net.desc ? " - " + net.desc : "")));
        grp.addEventListener("click", ev => { ev.stopPropagation(); select({type: "net", id: n.net}); });
      } else {
        const ref = n.ref, open = n.kind === "instance" && ents()[ref.entity];
        if (n.clocked) grp.classList.add("clocked");
        if (ref.label === "wire" || ref.label === "constant") grp.classList.add("minor");
        grp.appendChild(svg("rect", {width: n.w, height: n.h, rx: n.kind === "instance" ? 4 : 10, class: "box"}));
        grp.appendChild(svg("text", {x: n.w / 2, y: 16, class: "title", "text-anchor": "middle"}, n.title));
        if (n.sub) grp.appendChild(svg("text", {x: n.w / 2, y: 29, class: "sub", "text-anchor": "middle"}, n.sub));
        if (n.clocked) grp.appendChild(svg("path", {d: `M0 ${n.h - 14} l7 5 l-7 5`, class: "clk"}));
        n.ins.forEach((p, i) => {
          const y = pinY(n, i, n.ins.length) - n.y;
          const pg = svg("g", {class: "pin", "data-net": p.net});
          pg.appendChild(svg("circle", {cx: 0, cy: y, r: 3}));
          pg.appendChild(svg("text", {x: 7, y: y + 3.5}, pinText(n, p, false)));
          pg.addEventListener("click", ev => { ev.stopPropagation(); select({type: "net", id: p.net}); });
          grp.appendChild(pg);
        });
        n.outs.forEach((p, i) => {
          const y = pinY(n, i, n.outs.length) - n.y;
          const pg = svg("g", {class: "pin", "data-net": p.net});
          pg.appendChild(svg("circle", {cx: n.w, cy: y, r: 3}));
          pg.appendChild(svg("text", {x: n.w - 7, y: y + 3.5, "text-anchor": "end"}, pinText(n, p, true)));
          pg.addEventListener("click", ev => { ev.stopPropagation(); select({type: "net", id: p.net}); });
          grp.appendChild(pg);
        });
        if (open) {
          const o = svg("g", {class: "open"});
          o.appendChild(svg("rect", {x: n.w - 17, y: 3, width: 14, height: 14, rx: 3}));
          o.appendChild(svg("path", {d: `M${n.w - 14} 10 h8 M${n.w - 10} 6 v8`}));
          o.appendChild(svg("title", {}, "Open: show what is inside " + ref.entity));
          o.addEventListener("click", ev => { ev.stopPropagation(); enter(n.id); });
          grp.appendChild(o);
          grp.addEventListener("dblclick", ev => { ev.stopPropagation(); enter(n.id); });
        }
        grp.appendChild(svg("title", {}, ref.desc || (open ? ents()[ref.entity].summary : ref.code)));
        grp.addEventListener("click", ev => { ev.stopPropagation(); select({type: "node", id: n.sel}); });
      }
      gN.appendChild(grp);
    });
    fitDiagram(); renderValues(); renderHighlights();
  }

  function fitDiagram() {
    const wrap = L.el.svgWrap;
    if (!wrap || !wrap.clientWidth) return;
    // Fit the width, but never shrink text below a readable size: a wide
    // diagram (the CPU) scrolls instead.
    L.fit = Math.max(0.72, Math.min(1.25, (wrap.clientWidth - 4) / L.dim.W));
    const z = L.zoom || L.fit;
    L.el.svg.style.width = Math.round(L.dim.W * z) + "px";
    L.el.svg.style.height = Math.round(L.dim.H * z) + "px";
  }

  // live values at the waveform's time cursor
  function renderValues() {
    if (!L || !L.el.svg) return;
    L.el.svg.querySelectorAll("[data-label]").forEach(t => {
      const net = L.g.nets[t.dataset.label], v = valueOf(net.id);
      t.textContent = wireText(net, t.dataset.mode, t.dataset.slice || "", v);
      t.classList.toggle("live", v != null);
    });
    L.el.svg.querySelectorAll(".dg-edge").forEach(e => {
      const v = valueOf(e.dataset.net);
      e.classList.toggle("on", v === "1");
      e.classList.toggle("off", v === "0");
    });
    if (L.tab === "signals" || L.tab === "linked") renderSignals();
    renderInspect();
  }

  function renderHighlights() {
    const root = L.el.svg, sel = L.sel;
    if (!root) return;
    root.querySelectorAll(".sel, .rel").forEach(e => e.classList.remove("sel", "rel"));
    if (!sel) return;
    if (sel.type === "net") {
      root.querySelectorAll(`[data-net="${CSS.escape(sel.id)}"]`).forEach(e => e.classList.add("sel"));
    } else {
      root.querySelectorAll(`[data-node="${CSS.escape(sel.id)}"]`).forEach(n => n.classList.add("sel"));
      L.g.nodes.filter(x => x.sel === sel.id).forEach(gn => gn.ins.concat(gn.outs).forEach(p =>
        root.querySelectorAll(`.dg-edge[data-net="${CSS.escape(p.net)}"]`).forEach(e => e.classList.add("rel"))));
    }
  }

  // =========================================================================
  // HDL code
  // =========================================================================
  function highlightLine(text, nets, selNet) {
    const cut = text.indexOf("--");
    const code = cut < 0 ? text : text.slice(0, cut);
    const comment = cut < 0 ? "" : text.slice(cut);
    let out = esc(code).replace(/[A-Za-z_]\w*/g, w => {
      const low = w.toLowerCase();
      if (nets[low]) return `<span class="nid${low === selNet ? " cur" : ""}" data-net="${low}">${w}</span>`;
      return KEYWORDS.test(w) ? (KEYWORDS.lastIndex = 0, `<span class="kw">${w}</span>`) : w;
    });
    KEYWORDS.lastIndex = 0;
    if (comment) out += `<span class="cm">${esc(comment)}</span>`;
    return out;
  }

  function codeMarks(ent, g) {                    // line number -> css class
    const marks = {}, sel = L.sel;
    if (!sel) return marks;
    const lines = L.design.files[ent.file];
    if (sel.type === "node") {
      const n = ent.nodes.find(x => x.id === sel.id);
      if (n) for (let i = n.lines[0]; i <= n.lines[1]; i++) marks[i] = "hl-node";
      return marks;
    }
    const net = g.nets[sel.id];
    if (!net) return marks;
    const word = new RegExp("\\b" + sel.id + "\\b", "i");
    for (let i = ent.src[0]; i <= ent.src[1]; i++) {
      const code = lines[i - 1].split("--")[0];
      if (word.test(code)) marks[i] = "hl-use";
    }
    net.drivers.forEach(d => {
      const ref = d.node.ref;
      if (!ref) return;
      for (let i = ref.lines[0]; i <= ref.lines[1]; i++) {
        if (ref.kind === "assign" || marks[i]) marks[i] = "hl-drive";
      }
    });
    if (marks[net.line]) marks[net.line] = "hl-decl";
    return marks;
  }

  function renderCode() {
    const ent = cur(), g = L.g, box = L.el.code;
    const lines = L.design.files[ent.file];
    const marks = codeMarks(ent, g);
    const selNet = L.sel && L.sel.type === "net" ? L.sel.id : null;
    box.innerHTML = "";

    const bar = h("div", "code-bar");
    bar.innerHTML = `<span class="code-file">${esc(ent.file)} · lines ${ent.src[0]}–${ent.src[1]}</span>
      <label><input type="checkbox" ${L.compact ? "checked" : ""}> Compact (hide comments)</label>
      <span class="code-legend"><i class="hl-decl"></i>declared <i class="hl-drive"></i>driven <i class="hl-use"></i>used <i class="hl-node"></i>selected block</span>`;
    bar.querySelector("input").onchange = e => { L.compact = e.target.checked; renderCode(); };
    box.appendChild(bar);

    const pre = h("div", "code");
    const regionAt = {};
    ent.regions.forEach(r => { regionAt[r.from] = r; });
    const folded = r => {
      const key = ent.name + ":" + r.kind;
      if (L.folds[key] == null) L.folds[key] = r.kind === "header" && r.to - r.from > 5;
      for (let i = r.from; i <= r.to; i++) if (marks[i]) return false;   // never hide a highlight
      return L.folds[key];
    };
    let first = null;
    for (let i = ent.src[0]; i <= ent.src[1]; i++) {
      const r = regionAt[i];
      let fold = "";
      if (r && r.to > r.from) {
        const key = ent.name + ":" + r.kind;
        if (folded(r)) {
          const row = h("div", "cl folded",
            `<span class="ln"></span><span class="fd">▸</span><span class="tx">… ${esc(r.label)} (${r.to - r.from + 1} lines)</span>`);
          row.onclick = () => { L.folds[key] = false; renderCode(); };
          pre.appendChild(row);
          i = r.to;
          continue;
        }
        fold = `<span class="fd" title="Fold: ${esc(r.label)}">▾</span>`;
      }
      const text = lines[i - 1];
      if (L.compact && !marks[i] && (!text.trim() || text.trim().startsWith("--"))) continue;
      const row = h("div", "cl " + (marks[i] || ""),
        `<span class="ln">${i}</span>${fold || '<span class="fd"></span>'}<span class="tx">${highlightLine(text, g.nets, selNet) || " "}</span>`);
      row.dataset.ln = i;
      if (fold) row.querySelector(".fd").onclick = ev => {
        ev.stopPropagation(); L.folds[ent.name + ":" + r.kind] = true; renderCode();
      };
      row.onclick = ev => {
        const nid = ev.target.closest(".nid");
        if (nid) { select({type: "net", id: nid.dataset.net}); return; }
        const n = ent.nodes.find(x => i >= x.lines[0] && i <= x.lines[1]);
        if (n) select({type: "node", id: n.id});
      };
      if (marks[i] && first == null) first = row;
      pre.appendChild(row);
    }
    box.appendChild(pre);
    if (first) pre.scrollTop = Math.max(0, first.offsetTop - pre.offsetTop - 60);
  }

  // =========================================================================
  // Signals table
  // =========================================================================
  const nodeName = n => n.kind === "port" ? "the parent block" :
    n.ref.kind === "instance" ? `${n.ref.label} (${n.ref.entity})` :
    n.ref.kind === "assign" ? `assignment (${n.ref.label})` : n.ref.label;
  const KIND = {in: "input", out: "output", generic: "generic", signal: "internal"};

  function renderSignals() {
    const g = L.g, box = L.el.signals;
    if (!g) return;
    const rows = Object.values(g.nets).map(net => {
      const v = valueOf(net.id);
      const drv = net.drivers.map(d => nodeName(d.node)).join(", ") || "-";
      const use = net.sinks.map(s => nodeName(s.node)).join(", ") || "-";
      const cls = L.sel && L.sel.type === "net" && L.sel.id === net.id ? " class=\"cur\"" : "";
      return `<tr data-net="${esc(net.id)}"${cls}><td class="l"><code>${esc(net.name)}</code></td>
        <td class="l">${KIND[net.kind]}</td><td>${net.width == null ? esc(net.type) : net.width}</td>
        <td class="l">${esc(drv)}</td><td class="l">${esc(use)}</td>
        <td><code>${v == null ? "" : esc(v)}</code></td><td class="l wrap">${esc(net.desc)}</td></tr>`;
    });
    box.innerHTML = `<table class="sig-table"><tr><th class="l">Signal</th><th class="l">Kind</th>
      <th>Bits</th><th class="l">Driven by</th><th class="l">Used by</th>
      <th>Value at cursor</th><th class="l">Meaning</th></tr>${rows.join("")}</table>
      <div class="note">Click a row to highlight the signal in the diagram, the code and the waveform.
      ${L.vcd ? "" : "Values appear after you press Run and click in the waveform."}</div>`;
    box.querySelectorAll("tr[data-net]").forEach(tr =>
      tr.onclick = () => select({type: "net", id: tr.dataset.net}));
  }

  // =========================================================================
  // Inspector: what is selected, where it comes from, what it means
  // =========================================================================
  function codeOf(ref) {
    const t = ref.code.split("\n").map(s => s.trimEnd());
    const indent = Math.min(...t.slice(1).filter(s => s.trim()).map(s => s.length - s.trimStart().length), 99);
    const text = t.map((s, i) => i && indent < 99 ? s.slice(indent) : s.trimStart());
    return text.length > 9 ? text.slice(0, 8).concat("…").join("\n") : text.join("\n");
  }

  function renderInspect() {
    const box = L.el.inspect, ent = cur(), g = L.g, sel = L.sel;
    if (!g) return;
    box.innerHTML = "";
    const btn = (label, fn) => { const b = h("button", "mini", esc(label)); b.type = "button"; b.onclick = fn; return b; };
    const chip = (label, sel2) => { const b = h("button", "chip", esc(label)); b.type = "button"; b.onclick = () => select(sel2); return b; };
    const actions = h("div", "insp-actions");

    if (!sel) {
      box.appendChild(h("div", "insp-main",
        `<div class="insp-title">${esc(ent.title)} <code>${esc(ent.name)}</code></div>
         <div>${esc(ent.summary)}</div>
         ${ent.structure ? `<div class="insp-how"><b>How it is built.</b> ${esc(ent.structure)}</div>` : ""}
         <div class="note">Click a wire, pin or block to inspect it. Double-click a sub-block (or its ⊞) to look inside.</div>`));
      return;
    }

    const main = h("div", "insp-main");
    if (sel.type === "net") {
      const net = g.nets[sel.id];
      if (!net) return;
      const v = valueOf(net.id);
      const kind = {in: "input port", out: "output port", generic: "generic (a build-time parameter)",
                    signal: "internal signal"}[net.kind];
      main.innerHTML =
        `<div class="insp-title">Signal <code>${esc(netLabel(net))}</code>
           <span class="tag">${kind} of ${esc(ent.name)}</span>
           ${v != null ? `<span class="tag val">value at cursor: ${esc(v)}</span>` : ""}</div>
         ${net.desc ? `<div>${esc(net.desc)}</div>` : ""}`;
      const drv = h("div", "insp-row", "<b>Driven by:</b> ");
      net.drivers.forEach(d => {
        if (d.node.kind === "port") drv.appendChild(parentLink(net));
        else {
          drv.appendChild(chip(nodeName(d.node), {type: "node", id: d.node.sel}));
          if (d.node.ref.kind === "assign") drv.appendChild(h("pre", "insp-code", esc(codeOf(d.node.ref))));
        }
      });
      if (!net.drivers.length) drv.appendChild(document.createTextNode("nothing in this block"));
      main.appendChild(drv);
      const use = h("div", "insp-row", "<b>Used by:</b> ");
      net.sinks.forEach(s => {
        if (s.node.kind === "port") use.appendChild(parentLink(net));
        else use.appendChild(chip(nodeName(s.node), {type: "node", id: s.node.sel}));
      });
      if (!net.sinks.length) use.appendChild(document.createTextNode("nothing in this block"));
      main.appendChild(use);
      if (L.vcd) actions.appendChild(btn(vcdSignal(net.id) ? "Show in waveform" : "Not recorded in the waveform",
                                         () => { setTab(L.tab === "linked" ? "linked" : "wave"); syncWave(); L.el.wave.scrollIntoView({block: "nearest"}); }));
    } else {
      const n = ent.nodes.find(x => x.id === sel.id);
      if (!n) return;
      const child = n.kind === "instance" && ents()[n.entity];
      const what = n.kind === "instance" ? `instance of <code>${esc(n.entity)}</code>` :
                   n.kind === "assign" ? "concurrent assignment (combinational logic)" :
                   n.clocked ? "clocked process (storage)" : "process";
      main.innerHTML =
        `<div class="insp-title">Block <code>${esc(n.label)}</code> <span class="tag">${what}</span></div>
         ${n.desc ? `<div>${esc(n.desc)}</div>` : ""}
         ${child && child.summary ? `<div class="insp-how"><b>${esc(child.title)}.</b> ${esc(child.summary)}</div>` : ""}`;
      const conn = h("div", "insp-row", "<b>Connections:</b> ");
      const one = (p, dir) => {
        const label = n.kind === "instance" ? `${p.pin} ${dir} ${p.net}${p.slice || ""}` : `${dir === "←" ? "reads" : "drives"} ${p.net}${p.slice || ""}`;
        conn.appendChild(chip(label, {type: "net", id: p.net}));
      };
      n.inputs.forEach(p => one(p, "←"));
      n.outputs.forEach(p => one(p, "→"));
      (n.consts || []).forEach(c => conn.appendChild(h("span", "chip const", esc(`${c.pin} ← ${c.value} (constant)`))));
      main.appendChild(conn);
      if (n.kind !== "instance") main.appendChild(h("pre", "insp-code", esc(codeOf(n))));
      if (child) actions.appendChild(btn("⊞ Open " + n.entity, () => enter(n.id)));
    }
    actions.appendChild(btn("Show in diagram", () => { if (L.tab !== "linked") setTab("diagram"); }));
    actions.appendChild(btn("Show in code", () => { if (L.tab !== "linked") setTab("code"); renderCode(); }));
    actions.appendChild(btn("Clear", () => select(null)));
    box.appendChild(main);
    box.appendChild(actions);
  }

  // "this port is connected to <signal> in the parent block"
  function parentLink(net) {
    if (!L.path.length) return document.createTextNode("(top level)");
    const parentPath = L.path.slice(0, -1), step = L.path[L.path.length - 1];
    const parent = entAt(parentPath);
    const inst = parent.nodes.find(x => x.id === step.id);
    const assoc = inst.inputs.concat(inst.outputs).filter(p => p.pin === net.id);
    const konst = (inst.consts || []).find(c => c.pin === net.id);
    const label = assoc.length ? `${assoc.map(p => p.net + (p.slice || "")).join(", ")} in ${parent.name}`
                : konst ? `constant ${konst.value} in ${parent.name}` : `the parent block ${parent.name}`;
    const b = h("button", "chip up", "▲ " + esc(label));
    b.type = "button";
    b.title = "Go up to the parent block";
    b.onclick = () => goTo(parentPath, assoc.length ? {type: "net", id: assoc[0].net} : {type: "node", id: step.id});
    return b;
  }

  // =========================================================================
  // Theory
  // =========================================================================
  function renderTheory() {
    const ent = cur();
    const kinds = {instance: 0, assign: 0, process: 0};
    ent.nodes.forEach(n => kinds[n.kind]++);
    const parts = [];
    if (kinds.instance) parts.push(`${kinds.instance} sub-block instance${kinds.instance > 1 ? "s" : ""}`);
    if (kinds.assign) parts.push(`${kinds.assign} concurrent assignment${kinds.assign > 1 ? "s" : ""}`);
    if (kinds.process) parts.push(`${kinds.process} process${kinds.process > 1 ? "es" : ""}`);
    const style = ent.testbench ? "a testbench (simulation only)" :
      kinds.instance && !kinds.assign && !kinds.process ? "purely structural: it only wires smaller blocks together" :
      !kinds.instance ? "behavioural: it describes what the outputs are, not which gates to use" :
      "mixed: sub-blocks wired together plus some logic of its own";
    L.el.theory.innerHTML =
      `<div class="theory-comp"><h4>This component: ${esc(ent.title)}</h4>
        <p>${esc(ent.summary)}</p>
        ${ent.structure ? `<p><b>Structure.</b> ${esc(ent.structure)}</p>` : ""}
        <p><b>In the VHDL.</b> <code>${esc(ent.name)}</code> has ${ent.ports.length} port${ent.ports.length === 1 ? "" : "s"},
        ${ent.signals.length} internal signal${ent.signals.length === 1 ? "" : "s"} and ${parts.join(", ") || "no statements"}.
        Its architecture is ${style}.
        ${ent.children.length ? `It is built from: ${ent.children.map(esc).join(", ")}.` : "It is a leaf of the hierarchy."}
        ${ent.parents.length ? `It is used by: ${ent.parents.map(esc).join(", ")}.` : ""}</p></div>
       ${App.theoryHtml(L.exp)}`;
  }

  return {show};
})();
