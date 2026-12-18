// parallel.js - the Chapter 9 laboratories: SIMD registers and lanes, GPU
// SIMT execution, MESI coherence, false sharing, wormhole switching and HPC
// versus HTC. Each renderer receives the JSON produced by the chapter's
// Python model (or C benchmark) and animates it with a shared Player
// (reset / step back / play-pause / step forward / slider / speed).
"use strict";

const Ch9 = (() => {
  const {h, esc} = Viz;
  const NS = "http://www.w3.org/2000/svg";
  const players = [];

  // ---------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------
  const PAL = ["#5aa9ff", "#ffb86b", "#7ad1a8", "#c08cff", "#ff6b9a", "#e6d36b",
               "#6be0e6", "#ff8f6b", "#9fb4ff", "#b5e66b", "#e69fd8", "#8fd0ff",
               "#d9a56b", "#6bd9a1", "#a98fff", "#ff9fb0"];
  const color = i => PAL[((i % PAL.length) + PAL.length) % PAL.length];
  const fmt = (x, d = 2) => x == null ? "—" :
    (Math.abs(x) >= 1e5 || (Math.abs(x) < 1e-3 && x !== 0)) ? x.toExponential(2)
      : (+x).toFixed(d);
  const num = x => typeof x === "number" ? (Number.isInteger(x) ? String(x)
    : String(+x.toFixed(5))) : String(x);

  function svg(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function stext(parent, x, y, s, attrs) {
    const t = svg("text", Object.assign({x, y}, attrs || {}), parent);
    t.textContent = s;
    return t;
  }
  function defs(root) {
    const d = svg("defs", {}, root);
    const mk = (id, c) => {
      const m = svg("marker", {id, viewBox: "0 0 10 10", refX: 9, refY: 5,
        markerWidth: 9, markerHeight: 9, markerUnits: "userSpaceOnUse", orient: "auto-start-reverse"}, d);
      svg("path", {d: "M0,0 L10,5 L0,10 z", fill: c}, m);
    };
    ["#cdd3de", "#ff6b6b", "#7ad1a8", "#5aa9ff", "#ffb86b", "#c08cff"].forEach(
      (c, i) => mk("ar" + i + root.dataset.uid, c));
    const p = svg("pattern", {id: "hatch" + root.dataset.uid, width: 6, height: 6,
      patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"}, d);
    svg("rect", {width: 6, height: 6, fill: "#20242d"}, p);
    svg("line", {x1: 0, y1: 0, x2: 0, y2: 6, stroke: "#4a5160", "stroke-width": 3}, p);
    return d;
  }
  let uid = 0;
  function svgRoot(parent, w, hgt, cls) {
    const r = svg("svg", {viewBox: `0 0 ${w} ${hgt}`, class: cls || "c9-svg"});
    r.dataset.uid = String(++uid);
    defs(r);
    parent.appendChild(r);
    return r;
  }
  const arrowId = (root, i) => `url(#ar${i}${root.dataset.uid})`;
  const hatch = root => `url(#hatch${root.dataset.uid})`;

  const EV_TEXT = {
    measured: "measured on this machine", simulation: "functional simulation",
    analytical: "analytical model", illustration: "illustration",
  };
  function badge(kind, text) {
    return `<span class="tag ev-${kind}">${esc(text || EV_TEXT[kind])}</span>`;
  }
  function section(el, title, kind, note) {
    const s = h("div", {class: "c9-section"});
    s.appendChild(h("h3", {class: "c9-h"}, esc(title) + (kind ? " " + badge(kind) : "")));
    if (note) s.appendChild(h("p", {class: "note"}, note));
    el.appendChild(s);
    return s;
  }
  function chips(pairs) {
    return h("div", {class: "kv"}, pairs.map(([k, v]) =>
      `<div>${esc(k)}: <b>${v}</b></div>`).join(""));
  }
  function interp(el, items, title) {
    const box = h("div", {class: "c9-interp"});
    box.innerHTML = `<h4>${esc(title || "Interpreting the results")}</h4><ul>` +
      items.filter(Boolean).map(x => `<li>${x}</li>`).join("") + "</ul>";
    el.appendChild(box);
    return box;
  }
  function warn(el, msg) {
    if (msg) el.appendChild(h("div", {class: "c9-warn"}, esc(msg)));
  }

  // ---------------------------------------------------------------------
  // Player: reset, step back, play/pause, step forward, slider and speed
  // ---------------------------------------------------------------------
  function Player(el, n, onFrame, opts = {}) {
    const bar = h("div", {class: "player"});
    bar.innerHTML =
      `<button type="button" data-a="reset" title="Reset to the start">⏮ Reset</button>` +
      `<button type="button" data-a="back" title="Step back">◀ Back</button>` +
      `<button type="button" data-a="play" class="pl-play">▶ Play</button>` +
      `<button type="button" data-a="step" title="Step forward">Step ▶</button>` +
      `<input type="range" min="0" max="${Math.max(0, n - 1)}" value="0" aria-label="position">` +
      `<span class="pl-pos"></span>` +
      `<label class="spd">speed <select>` +
      `<option value="1400">slow</option><option value="600" selected>normal</option>` +
      `<option value="200">fast</option><option value="50">very fast</option></select></label>`;
    el.appendChild(bar);
    const range = bar.querySelector("input"), pos = bar.querySelector(".pl-pos");
    const play = bar.querySelector(".pl-play"), spd = bar.querySelector("select");
    if (opts.speed) spd.value = String(opts.speed);
    let i = 0, timer = null;
    function show(k) {
      i = Math.max(0, Math.min(n - 1, k));
      range.value = i;
      pos.textContent = opts.label ? opts.label(i) : `step ${i + 1} / ${n}`;
      onFrame(i);
    }
    function stop() {
      if (timer) clearInterval(timer);
      timer = null;
      play.textContent = "▶ Play";
    }
    function start() {
      if (n <= 1) return;
      if (i >= n - 1) show(0);
      play.textContent = "⏸ Pause";
      timer = setInterval(() => {
        if (i >= n - 1) { stop(); return; }
        show(i + 1);
      }, +spd.value);
    }
    bar.addEventListener("click", e => {
      const a = e.target.dataset && e.target.dataset.a;
      if (a === "reset") { stop(); show(0); }
      else if (a === "back") { stop(); show(i - 1); }
      else if (a === "step") { stop(); show(i + 1); }
      else if (a === "play") { if (timer) stop(); else start(); }
    });
    range.oninput = () => { stop(); show(+range.value); };
    spd.onchange = () => { if (timer) { stop(); start(); } };
    const api = {show, stop, start, get index() { return i; }, n, el: bar};
    players.push(api);
    show(opts.start || 0);
    return api;
  }
  function stopAll() { players.forEach(p => p.stop()); players.length = 0; }

  // Horizontal bar rows: [{label, value, max, ideal, color, text}]
  function bars(el, rows, opts = {}) {
    const box = h("div", {class: "c9-bars"});
    const max = opts.max || Math.max(...rows.map(r => Math.max(r.value || 0, r.ideal || 0)), 1e-9);
    rows.forEach(r => {
      const row = h("div", {class: "c9-bar"});
      const w = v => (100 * Math.max(0, v) / max).toFixed(2) + "%";
      row.innerHTML = `<span class="c9-bar-l">${r.label}</span><span class="c9-bar-t">` +
        (r.ideal != null ? `<i class="ideal" style="width:${w(r.ideal)}"></i>` : "") +
        `<i class="val" style="width:${w(r.value || 0)};background:${r.color || "#5aa9ff"}"></i>` +
        `</span><span class="c9-bar-v">${r.text || ""}</span>`;
      box.appendChild(row);
    });
    el.appendChild(box);
    return box;
  }

  // =====================================================================
  // 1. SIMD: measured vs modelled speedups and the register lanes
  // =====================================================================
  const ISA_LABEL = {scalar: "scalar", sse: "SSE (128)", avx: "AVX (256)",
                     avx2: "AVX2 (256)", avx512: "AVX-512 (512)", v1024: "1024-bit (hypothetical)"};

  function simd(el, d) {
    warn(el, d.warning);
    const m = d.model;
    const meas = d.measured;
    if (d.detect) {
      const f = d.detect.features || {};
      el.appendChild(h("div", {class: "c9-cpu"}, "CPU instruction sets (detected at run time): " +
        Object.entries(f).map(([k, v]) =>
          `<span class="isa ${v ? "yes" : "no"}">${esc(k)} ${v ? "✓" : "✗"}</span>`).join(" ") +
        (d.detect.arch !== "x86" ? " <span class='note'>(not an x86 CPU: only the scalar code runs; the rest is simulated)</span>" : "")));
    }
    el.appendChild(chips([
      ["kernel", d.kernel], ["type", `${d.type} (${m.elem_bits}-bit)`],
      ["elements", m.n.toLocaleString()], ["iterations", m.iters.toLocaleString()],
      ["working set", fmtBytes(m.working_set_bytes) + " → " + m.level],
      ["memory", m.aligned ? "aligned (64 B)" : "unaligned (+1 element)"]]));

    // ---- merged table ----
    const rows = [];
    const mres = Object.fromEntries(m.results.map(r => [r.isa, r]));
    const order = ["scalar", "sse", "avx", "avx2", "avx512", "v1024"];
    order.forEach(isa => {
      const mr = mres[isa];
      const me = meas && meas.results.find(r => r.isa === isa);
      if (me && me.available) rows.push({isa, src: "measured", r: me, lanes: me.lanes, bits: me.bits});
      else if (mr && mr.supported && (d.mode === "simulate" || !me || me.supported !== false ||
                                       isa === "v1024"))
        rows.push({isa, src: "model", r: mr, lanes: mr.lanes, bits: mr.bits,
                   why: me && me.reason});
      else rows.push({isa, src: "n/a", r: null,
                      lanes: mr && mr.lanes ? mr.lanes : (mr && mr.bits ? mr.bits / m.elem_bits : "—"),
                      bits: mr ? mr.bits : "", why: (me && me.reason) ||
                      (mr && mr.note) || "not applicable"});
    });
    const anyMeasured = rows.some(r => r.src === "measured");
    const s = section(el, "Scalar versus SIMD", null,
      (anyMeasured ? "Rows tagged " + badge("measured", "measured") + " are real timings (best of 3). " : "") +
      "Rows tagged " + badge("analytical", "model") + " are estimates of the analytical model for an assumed CPU " +
      "(speedup relative to the modelled scalar row); compare their trends, not their absolute values.");
    let html = "<tr><th class=l>instruction set</th><th>lanes</th><th class=l>source</th>" +
      "<th>time [s]</th><th>ns/elem</th><th>Melem/s</th><th>GFLOP/s</th><th>GB/s</th>" +
      "<th>speedup</th><th>ideal</th><th>efficiency</th><th class=l>note</th></tr>";
    rows.forEach(({isa, src, r, lanes, why}) => {
      if (!r) {
        html += `<tr class="na"><td class=l>${ISA_LABEL[isa]}</td><td>${lanes}</td>` +
          `<td class=l>n/a</td><td colspan=8></td><td class=l>${esc(why)}</td></tr>`;
        return;
      }
      const eff = r.speedup / lanes;
      const tag = src === "measured" ? badge("measured", "measured") : badge("analytical", "model");
      const note = src === "measured" ? (r.correct ? "result matches scalar" : "<b class=miss>WRONG RESULT</b>")
        : (r.bound || "") + (why ? ` · ${esc(why)}` : "");
      html += `<tr><td class=l>${ISA_LABEL[isa]}</td><td>${lanes}</td><td class=l>${tag}</td>` +
        `<td>${fmt(r.time_s, 4)}</td><td>${fmt(r.ns_per_elem, 3)}</td><td>${fmt(r.elems_per_s / 1e6, 0)}</td>` +
        `<td>${r.gflops == null ? "—" : fmt(r.gflops, 2)}</td><td>${fmt(r.bandwidth_gbs, 1)}</td>` +
        `<td><b>${fmt(r.speedup, 2)}×</b></td><td>${lanes}×</td><td>${(100 * eff).toFixed(0)}%</td>` +
        `<td class=l>${note}</td></tr>`;
    });
    s.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + html + "</table>"));

    const bs = section(el, "Achieved versus theoretical speedup", null,
      "The outlined bar is the theoretical speedup (the number of lanes); the filled bar is the achieved one.");
    bars(bs, rows.filter(x => x.r).map(x => ({
      label: ISA_LABEL[x.isa] + (x.src === "model" ? " <span class='hx'>(model)</span>" : ""),
      value: x.r.speedup, ideal: x.lanes,
      color: x.src === "measured" ? "#7ad1a8" : "#5aa9ff",
      text: `${fmt(x.r.speedup, 2)}× of ${x.lanes}×`})));

    // ---- interpretation ----
    const best = rows.filter(x => x.src === "measured" && x.isa !== "scalar")
      .sort((a, b) => b.r.speedup - a.r.speedup)[0];
    const items = [];
    if (best) items.push(`Best measured SIMD version: <b>${ISA_LABEL[best.isa]}</b> with ` +
      `<b>${fmt(best.r.speedup, 2)}×</b> of a possible ${best.lanes}× ` +
      `(${(100 * best.r.speedup / best.lanes).toFixed(0)}% of the lanes used effectively).`);
    if (m.level !== "L1 cache")
      items.push(`The working set (${fmtBytes(m.working_set_bytes)}) does not fit in the L1 cache: ` +
        `the data comes from the <b>${m.level}</b>, whose bandwidth limits every version. Wider registers ` +
        `then only wait for memory faster.`);
    else items.push("The working set fits in L1, so the arithmetic and the load/store ports - not " +
      "memory bandwidth - decide; speedups come closest to the lane count here.");
    if (d.kernel === "dot") items.push("The dot product adds into ONE accumulator register: every " +
      "addition waits for the previous one (latency-bound). SIMD still multiplies the work per addition " +
      "by the lane count, but several accumulators would be faster (Chapter 3, ILP).");
    if (!m.aligned) items.push("Unaligned arrays make wide loads straddle two cache lines; the wider " +
      "the register, the more often that happens.");
    if (rows.find(x => x.isa === "avx" && x.src === "n/a" && /integer/.test(x.why || "")))
      items.push("AVX (2011) widened only floating-point instructions to 256 bits; 256-bit integer " +
        "arithmetic needs AVX2 - so there is no AVX row for this integer type.");
    if (rows.some(x => x.src === "model" && x.isa !== "v1024" && x.isa !== "scalar") && d.mode === "measure")
      items.push("Instruction sets this CPU lacks are shown with the analytical model (simulation mode) " +
        "instead of a measurement.");
    if (rows.some(x => x.r && x.isa !== "scalar" && x.r.speedup > x.lanes * 1.05))
      items.push("Some speedups exceed the lane count: the scalar code needs several instructions per element " +
        (d.kernel === "image" ? "(add, compare, select to saturate at 255) while one paddusb/vpaddusb adds and saturates " +
        "all lanes at once" : "while one SIMD instruction does the whole job") + ". The lane count is the ideal only " +
        "when the scalar and SIMD instruction sequences are equally long.");
    items.push("Other reasons wider ≠ proportionally faster: fixed numbers of load/store ports, the scalar " +
      "remainder loop and horizontal reduction, lower clock rates for 512-bit units on some CPUs, and " +
      "CPUs that execute 512-bit instructions as two 256-bit halves.");
    interp(el, items);

    const ad = h("details", {class: "c9-details"});
    ad.innerHTML = "<summary>Analytical model: assumptions and limits</summary>" +
      "<p class='note'>A generic x86 core (not this machine). time = max(compute cycles, bytes / bandwidth of the " +
      "level that holds the working set) / clock.</p><table class='c9-table'>" +
      Object.entries(m.assumptions).map(([k, v]) => `<tr><td class=l>${esc(k)}</td><td>${num(v)}</td></tr>`).join("") +
      "</table><table class='c9-table'><tr><th class=l>ISA</th><th>compute cycles</th><th>memory cycles</th><th class=l>bound</th></tr>" +
      m.results.filter(r => r.supported).map(r => `<tr><td class=l>${ISA_LABEL[r.isa]}</td><td>${r.compute_cycles}</td>` +
        `<td>${r.memory_cycles}</td><td class=l>${esc(r.bound)}</td></tr>`).join("") + "</table>";
    el.appendChild(ad);

    simdLanes(el, d);
  }

  function fmtBytes(b) {
    if (b >= 1 << 30) return (b / (1 << 30)).toFixed(1) + " GiB";
    if (b >= 1 << 20) return (b / (1 << 20)).toFixed(1) + " MiB";
    if (b >= 1024) return (b / 1024).toFixed(1) + " KiB";
    return b + " B";
  }

  // The register view: one SIMD instruction processes all lanes at once.
  function simdLanes(el, d) {
    const m = d.model;
    const s = section(el, "Inside the registers: one instruction, many lanes", "simulation",
      "A functional simulation of the first loop iterations with the benchmark's own data. " +
      "Choose a register width; widths this CPU lacks are simulated just the same.");
    const pick = h("div", {class: "c9-tabs"});
    const widths = [["0", "scalar"], ["128", "128-bit (SSE)"], ["256", "256-bit (AVX/AVX2)"],
                    ["512", "512-bit (AVX-512)"], ["1024", "1024-bit (hypothetical)"]];
    s.appendChild(pick);
    const stage = h("div", {class: "c9-lanes"});
    const ctl = h("div");
    s.appendChild(ctl);
    s.appendChild(stage);
    let player = null;
    const dot = d.kernel === "dot";
    const phases = dot ? ["load a", "load b", "multiply", "accumulate"] : ["load a", "load b", "operate", "store c"];

    function setWidth(bits) {
      pick.querySelectorAll("button").forEach(b => b.classList.toggle("active", b.dataset.b === bits));
      const tr = m.lanes[bits];
      const L = tr.lanes;
      const regBits = +bits || m.elem_bits;
      const reg = m.registers[bits] || "r";
      const isa = {0: "scalar", 128: "sse", 256: d.type.startsWith("f") ? "avx" : "avx2", 512: "avx512", 1024: "v1024"}[bits];
      const mn = (m.mnemonics[isa] || m.mnemonics.avx2 || "op");
      if (player) { player.stop(); ctl.innerHTML = ""; }
      const frames = tr.steps.length * 4;
      player = Player(ctl, frames, i => draw(i), {
        label: i => `iteration ${Math.floor(i / 4) + 1} / ${tr.steps.length} · ${phases[i % 4]}`});
      function cellRow(name, vals, cls, act) {
        const cw = Math.max(24, Math.min(70, Math.floor(stage.clientWidth ? (stage.clientWidth - 260) / Math.min(L, 32) - 2 : 24)));
        return `<div class="c9-reg"><span class="rname">${name}</span><span class="lanes" style="grid-template-columns:repeat(${Math.min(L, 32)},${cw}px)">` +
          vals.map((v, j) => `<span class="c9-lane ${cls} ${act ? "on" : ""}" title="lane ${j}">${v === "" ? "" : esc(num(v))}</span>`).join("") +
          "</span></div>";
      }
      function draw(i) {
        const k = Math.floor(i / 4), ph = i % 4, st = tr.steps[k];
        const blank = Array(L).fill("");
        const total = tr.steps.length * L;
        // memory strip with the current chunk
        let mem = "<div class='c9-memrow'><span class='rname'>memory a[ ]</span><span class='memcells'>";
        for (let j = 0; j < total && j < 128; j++) {
          const cur = j >= st.i0 && j < st.i0 + L;
          mem += `<span class="mcell ${cur ? "cur" : ""} ${j < st.i0 ? "done" : ""}" title="a[${j}]"></span>`;
        }
        mem += "</span></div>";
        const r = [];
        r.push(cellRow(`${reg}0 ← a[${st.i0}..${st.i0 + L - 1}]`, ph >= 0 ? st.a : blank, "la", ph === 0));
        r.push(cellRow(`${reg}1 ← b[${st.i0}..${st.i0 + L - 1}]`, ph >= 1 ? st.b : blank, "lb", ph === 1));
        if (dot) {
          r.push(cellRow(`${reg}2 = a × b`, ph >= 2 ? st.prod : blank, "lc", ph === 2));
          const prevAcc = k ? tr.steps[k - 1].acc : Array(L).fill(0);
          r.push(cellRow(`${reg}3 = acc + ${reg}2`, ph >= 3 ? st.acc : prevAcc, "ld", ph === 3));
        } else {
          r.push(cellRow(`${reg}2 = ${reg}0 ${d.kernel === "image" ? "+sat" : "+"} ${reg}1`, ph >= 2 ? st.c : blank, "lc", ph === 2));
        }
        const instr = [
          `${bits === "0" ? "mov" : (L > 1 ? "vmov" : "mov")} — load ${L} element${L > 1 ? "s" : ""} of a[] in ONE instruction`,
          `load ${L} element${L > 1 ? "s" : ""} of b[] in ONE instruction`,
          `<b>${esc(mn)}</b> — ONE instruction ${dot ? "multiplies" : "computes"} all ${L} lane${L > 1 ? "s" : ""} at the same time`,
          dot ? "add the products into the accumulator lanes (horizontal sum at the very end)"
              : `store ${L} result${L > 1 ? "s" : ""} to c[] in ONE instruction`][ph];
        const done = k * L + (ph >= 2 ? L : 0);
        const simdInstr = k * 4 + ph + 1, scalarInstr = (k * L + (ph >= 3 ? L : 0)) * 4;
        stage.innerHTML = mem + r.join("") +
          `<div class="c9-step">${instr}</div>` +
          `<div class="kv"><div>register: <b>${regBits} bits</b></div><div>lanes: <b>${L} × ${m.elem_bits}-bit</b></div>` +
          `<div>elements processed: <b>${done}</b></div>` +
          `<div>instructions so far: <b>${simdInstr}</b> (scalar code: ≈${Math.max(scalarInstr, simdInstr)})</div></div>` +
          (L > 32 ? `<p class="note">${L} lanes are shown in rows of 32.</p>` : "");
      }
    }
    widths.forEach(([b, label]) => {
      const bt = h("button", {type: "button", "data-b": b, class: "c9-tab"}, label);
      bt.onclick = () => setWidth(b);
      pick.appendChild(bt);
    });
    setWidth(d.type === "f64" || d.type === "i64" ? "256" : "128");
  }

  // =====================================================================
  // 2. GPU SIMT
  // =====================================================================
  function simt(el, d) {
    const p = d.params, M = d.metrics;
    el.appendChild(chips([
      ["grid", `${p.grid_x} × ${p.grid_y} blocks`], ["block", `${p.block_x} × ${p.block_y} threads`],
      ["threads", M.threads], ["warps/block", d.warps_per_block], ["warp size", p.warp_size],
      ["lanes/SM", p.lanes], ["cycles per warp instruction", d.issue_cycles],
      ["SMs", p.sms], ["waves", M.waves], ["total cycles", M.cycles],
      ["SIMD efficiency", (100 * M.simd_efficiency).toFixed(1) + "%"]]));
    if (M.uncovered_elements > 0)
      el.appendChild(h("div", {class: "c9-warn"}, `The grid is too small: ${M.uncovered_elements} of ` +
        `${M.elements} elements have no thread and are never computed.`));
    el.appendChild(h("p", {class: "note"}, "Simplified assumptions: one warp scheduler and " +
      `${p.lanes} lanes per SM, ${p.max_blocks} resident block(s) per SM, memory latency ${p.mem_latency} cycles, ` +
      "no caches or coalescing. " + badge("illustration")));

    const T = M.cycles;
    // per-SM events, sorted
    const bySm = Array.from({length: p.sms}, () => []);
    d.events.forEach(e => bySm[e.sm].push(e));
    const blockOf = Object.fromEntries(d.blocks.map(b => [b.id, b]));
    const warpLast = {};
    d.events.forEach(e => { warpLast[e.warp] = Math.max(warpLast[e.warp] || 0, e.t + e.d); });
    const evAt = (sm, t) => {
      const l = bySm[sm];
      for (let k = l.length - 1; k >= 0; k--) {
        if (l[k].t <= t) return (t < l[k].t + l[k].d) ? l[k] : null;
      }
      return null;
    };
    const elemByKey = {};
    d.elements.forEach(e => { elemByKey[e.row + "," + e.col] = e; });
    let selected = null;

    const top = h("div", {class: "c9-row"});
    el.appendChild(top);
    const gpuBox = section(top, "GPU: streaming multiprocessors", "simulation");
    gpuBox.classList.add("c9-col");
    const dataBox = section(top, d.params.kernel === "image" ? "Image: which thread computes each pixel" :
      "Data: which thread computes each element", null,
      "Colour = thread block. Bright = being computed now, ✓ = finished. Click an element for its mapping.");
    dataBox.classList.add("c9-col");
    const ctl = h("div");
    el.insertBefore(ctl, top);
    const smWrap = h("div", {class: "c9-sms"});
    gpuBox.appendChild(smWrap);
    const grid = h("div", {class: "c9-grid"});
    dataBox.appendChild(grid);
    const info = h("div", {class: "c9-info"}, "Click a matrix element or pixel.");
    dataBox.appendChild(info);

    // data grid cells
    const cell = Math.max(9, Math.min(24, Math.floor(460 / Math.max(p.cols, 1))));
    grid.style.gridTemplateColumns = `repeat(${p.cols}, ${cell}px)`;
    const cells = [];
    for (let r = 0; r < p.rows; r++) for (let c = 0; c < p.cols; c++) {
      const e = elemByKey[r + "," + c];
      const div = h("div", {class: "gcell2", style: `width:${cell}px;height:${cell}px`});
      div.title = e ? `(${r},${c}) → block ${e.block}, thread (${e.tx},${e.ty}), warp ${e.warp}, lane ${e.lane}, SM ${e.sm}`
        : `(${r},${c}) - no thread covers this element`;
      div.onclick = () => { selected = e ? {r, c, e} : null; showInfo(); redraw(); };
      grid.appendChild(div);
      cells.push({r, c, e, div});
    }
    function showInfo() {
      if (!selected) { info.textContent = "Click a matrix element or pixel."; return; }
      const {r, c, e} = selected, b = blockOf[e.block];
      info.innerHTML = `Element <b>(${r}, ${c})</b> → block <b>${e.block}</b> = blockIdx (${b.bx}, ${b.by}) · ` +
        `threadIdx (<b>${e.tx}, ${e.ty}</b>) · linear thread ${e.thread} · warp <b>${e.warp}</b> ` +
        `(warp ${Math.floor(e.thread / p.warp_size)} of its block) · lane <b>${e.lane}</b> · SM <b>${e.sm}</b> · ` +
        `finished at cycle ${e.done == null ? "—" : e.done}.<br><code>col = ${b.bx}*${p.block_x} + ${e.tx} = ${c}; ` +
        `row = ${b.by}*${p.block_y} + ${e.ty} = ${r}</code>`;
    }

    // SM boxes
    const smEls = [];
    for (let s = 0; s < p.sms; s++) {
      const box = h("div", {class: "c9-sm"});
      box.innerHTML = `<div class="sm-h">SM ${s}</div><div class="sm-blocks"></div>` +
        `<div class="sm-instr"></div><div class="sm-lanes" style="grid-template-columns:repeat(${Math.min(p.lanes, 16)}, 1fr)"></div>`;
      const lanesEl = box.querySelector(".sm-lanes");
      for (let j = 0; j < p.lanes; j++) lanesEl.appendChild(h("span", {class: "sm-lane"}, String(j)));
      smWrap.appendChild(box);
      smEls.push(box);
    }

    // program listing
    const progBox = section(el, "Kernel and its instructions", null);
    const prow = h("div", {class: "c9-row"});
    progBox.appendChild(prow);
    prow.appendChild(h("pre", {class: "c9-code c9-col"}, esc(d.source)));
    const plist = h("ol", {class: "listing c9-col", start: "0"});
    d.program.forEach(ins => plist.appendChild(h("li", null,
      esc(ins.text) + (ins.region === "then" || ins.region === "else" ? ` <span class="hx">[${ins.region}-path]</span>` : ""))));
    prow.appendChild(plist);

    // timeline
    const tl = section(el, "Timeline: warp instructions issued on each SM", null,
      "Each bar is one warp instruction (colour = block; hatched = a divergent path with masked lanes). " +
      "Gaps are cycles where every resident warp waits for memory. Click to jump.");
    const cv = Viz.chart(tl, 1000, 28 + 26 * p.sms);
    cv.onclick = ev => {
      const r = cv.getBoundingClientRect();
      const t = Math.round((ev.clientX - r.left - 50 * r.width / 1000) / ((r.width * 940 / 1000) / Math.max(1, T)));
      player.stop(); player.show(t);
    };
    function drawTimeline(t) {
      const ctx = cv.getContext("2d");
      ctx.save(); ctx.scale(cv._dpr, cv._dpr); ctx.clearRect(0, 0, cv._w, cv._h);
      const X = c => 50 + c * 940 / Math.max(1, T);
      ctx.font = "11px monospace"; ctx.fillStyle = "#9aa3b2";
      for (let s = 0; s < p.sms; s++) {
        const y = 6 + s * 26;
        ctx.fillText("SM " + s, 4, y + 15);
        bySm[s].forEach(e => {
          ctx.fillStyle = color(e.block);
          ctx.globalAlpha = (e.region === "then" || e.region === "else") ? 0.45 : 0.9;
          ctx.fillRect(X(e.t), y, Math.max(1, X(e.t + e.d) - X(e.t) - 0.5), 20);
          ctx.globalAlpha = 1;
          if (e.region === "then" || e.region === "else") {
            ctx.strokeStyle = "#0b0d12";
            ctx.beginPath(); ctx.moveTo(X(e.t), y + 20); ctx.lineTo(X(e.t + e.d), y); ctx.stroke();
          }
        });
      }
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(X(t), 2); ctx.lineTo(X(t), 6 + p.sms * 26); ctx.stroke();
      ctx.fillStyle = "#9aa3b2"; ctx.fillText("cycle " + t, Math.min(X(t) + 4, 930), 18 + p.sms * 26);
      ctx.restore();
    }

    let tNow = 0;
    function redraw() { frame(tNow); }
    function frame(t) {
      tNow = t;
      const active = new Map();          // warp -> {mask offset, event}
      for (let s = 0; s < p.sms; s++) {
        const e = evAt(s, t);
        const box = smEls[s];
        const res = d.blocks.filter(b => b.sm === s && b.start <= t && (b.end == null || b.end > t));
        box.querySelector(".sm-blocks").innerHTML = "resident: " + (res.length ? res.map(b =>
          `<span class="chip" style="background:${color(b.id)}">B${b.id}</span>`).join(" ") : "<span class='hx'>none</span>");
        const lanes = box.querySelectorAll(".sm-lane");
        if (e) {
          const off = (t - e.t) * p.lanes;
          const ins = d.program[e.pc];
          active.set(e.warp, {e, off});
          box.querySelector(".sm-instr").innerHTML = `warp <b>${e.warp}</b> (block ${e.block}) · ` +
            `<code>${esc(ins.text)}</code>` + (d.issue_cycles > 1 ? ` <span class="hx">threads ${off}-${off + p.lanes - 1}</span>` : "");
          lanes.forEach((ln, j) => {
            const bit = e.mask[off + j];
            const on = bit === "1";
            ln.className = "sm-lane " + (bit === undefined ? "" : on ? "on" : "masked");
            ln.style.background = on ? color(e.block) : "";
            ln.classList.toggle("sel", !!(selected && selected.e.warp === e.warp && selected.e.lane === off + j));
          });
        } else {
          const waiting = res.length && t < T;
          box.querySelector(".sm-instr").innerHTML = waiting ?
            "<span class='hx'>all resident warps wait (memory latency)</span>" : "<span class='hx'>idle</span>";
          lanes.forEach(ln => { ln.className = "sm-lane"; ln.style.background = ""; });
        }
      }
      // data grid
      cells.forEach(({e, div, r, c}) => {
        let bg = "#1a1d24", txt = "", cls = "gcell2";
        if (e) {
          const b = blockOf[e.block];
          const a = active.get(e.warp);
          const busy = a && a.e.mask[e.lane] === "1" && e.lane >= a.off && e.lane < a.off + p.lanes;
          if (b.start > t) bg = "#262a33";
          else if (e.done != null && e.done <= t) { bg = color(e.block); cls += " done"; txt = "✓"; }
          else if (a) { bg = color(e.block); cls += busy ? " busy" : " warp"; }
          else { bg = color(e.block); cls += " wait"; }
          if (d.pixels) {
            const v = (e.done != null && e.done <= t) ? d.out_pixels[r][c] : d.pixels[r][c];
            div.style.boxShadow = `inset 0 0 0 ${cell > 12 ? 3 : 2}px ${bg}`;
            bg = `rgb(${v},${v},${v})`;
            txt = "";
          }
        } else cls += " none";
        if (selected && selected.r === r && selected.c === c) cls += " sel";
        div.className = cls;
        div.style.background = bg;
        div.textContent = cell >= 14 ? txt : "";
      });
      // listing
      const pcs = new Set([...active.values()].map(a => a.e.pc));
      plist.querySelectorAll("li").forEach((li, k) => li.classList.toggle("cur", pcs.has(k)));
      drawTimeline(t);
    }
    const player = Player(ctl, T + 1, frame, {label: i => `cycle ${i} / ${T}`, speed: 200});

    // metrics + interpretation
    const idle = M.lane_slots - Math.round(M.simd_efficiency * M.lane_slots);
    const ms = section(el, "Execution efficiency", "simulation");
    bars(ms, [
      {label: "useful lane-slots", value: M.lane_slots - idle, color: "#7ad1a8",
       text: `${M.lane_slots - idle} (${(100 * M.simd_efficiency).toFixed(1)}%)`},
      {label: "idle: outside the data", value: M.idle_lane_slots_bounds, color: "#ffb86b", text: M.idle_lane_slots_bounds},
      {label: "idle: divergence", value: M.idle_lane_slots_divergence, color: "#ff6b6b", text: M.idle_lane_slots_divergence},
      {label: "idle: partial warp", value: M.idle_lane_slots_partial_warp, color: "#c08cff", text: M.idle_lane_slots_partial_warp},
    ], {max: M.lane_slots});
    ms.appendChild(chips(M.sm_utilization.map((u, s) => ["SM " + s + " busy", (100 * u).toFixed(0) + "%"])));
    interp(el, [
      `${M.blocks} blocks on ${p.sms} SM(s) with ${p.max_blocks} resident block(s) each run in ` +
        `<b>${M.waves} wave(s)</b>; a new block starts as soon as an SM has a free slot.`,
      M.idle_lane_slots_bounds ? `${M.idle_lane_slots_bounds} lane-slots were spent on threads outside ` +
        `the ${p.rows} × ${p.cols} data (the bounds check masks them off).` : "Every thread maps to a data element: no lanes idle at the edges.",
      M.idle_lane_slots_divergence ? `Divergence cost ${M.idle_lane_slots_divergence} lane-slots: ` +
        `warps whose threads disagree run both paths, each with part of the lanes masked.` : null,
      M.idle_lane_slots_partial_warp ? `Blocks of ${d.threads_per_block} threads do not fill whole warps of ` +
        `${p.warp_size}: the missing threads waste lanes in every instruction.` : null,
      d.issue_cycles > 1 ? `A warp of ${p.warp_size} threads on ${p.lanes} lanes needs ${d.issue_cycles} ` +
        `cycles per instruction.` : null,
      p.mem_latency ? `Gaps in the timeline are memory waits. More resident warps (blocks) per SM let the ` +
        `scheduler switch to another warp: latency hiding by fine-grained multithreading.` : null,
    ]);
    const cmp = section(el, "CPU SIMD versus GPU SIMT", null);
    cmp.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" +
      "<tr><th class=l></th><th class=l>CPU SIMD (SSE/AVX)</th><th class=l>GPU SIMT (warps)</th></tr>" +
      "<tr><td class=l>who issues</td><td class=l>one thread, one wide instruction</td><td class=l>a warp of many threads, one instruction</td></tr>" +
      "<tr><td class=l>vector width</td><td class=l>visible: 128/256/512-bit registers, lanes packed by the programmer or compiler</td><td class=l>hidden: each thread looks scalar; the hardware groups 32 threads</td></tr>" +
      "<tr><td class=l>branches</td><td class=l>one control flow; per-lane choices need explicit masks/blends</td><td class=l>per-thread branches allowed; divergent warps run both paths with masked lanes</td></tr>" +
      "<tr><td class=l>latency hiding</td><td class=l>caches, out-of-order execution, prefetching</td><td class=l>switching among many resident warps every cycle</td></tr>" +
      "<tr><td class=l>parallelism</td><td class=l>4-64 lanes per core × a few cores</td><td class=l>thousands of threads on many SMs</td></tr></table>"));
  }

  // =====================================================================
  // 3. MESI coherence: caches, bus, memory, messages, state diagram
  // =====================================================================
  const ST_COL = {M: "#ff6b6b", E: "#c08cff", S: "#5aa9ff", I: "#4a5160"};
  const MSG_COL = {BusRd: 3, BusRdX: 4, BusUpgr: 4, Invalidate: 1, Flush: 2,
                   MemRead: 3, WriteBack: 5};

  function mesiDiagram(parent, run, opts = {}) {
    const n = run.ncores, lines = run.lines_per_cache;
    const W = opts.compact ? 560 : 900;
    const coreW = (W - 20) / n - 12;
    const cacheTop = 40, rowH = 22;
    const cacheH = 22 + lines * rowH;
    const busY = cacheTop + cacheH + 46;
    const memLines = [];
    run.steps.forEach(s => s.memory.forEach(m => { if (!memLines.includes(m.line)) memLines.push(m.line); }));
    memLines.sort((a, b) => a - b);
    const shownMem = memLines.slice(0, opts.compact ? 3 : 5);
    const memY = busY + 46, memH = 22 + shownMem.length * rowH;
    const H = memY + memH + 10;
    const root = svgRoot(parent, W, H);
    const cx = c => 10 + c * (coreW + 12) + coreW / 2;
    const wordW = Math.min(26, (coreW - 72) / 8);

    function draw(si) {
      [...root.childNodes].forEach(ch => { if (ch.tagName !== "defs") ch.remove(); });
      const st = run.steps[si];
      if (!st) return;
      const changed = new Set(st.transitions.map(t => t.core + ":" + t.line));
      for (let c = 0; c < n; c++) {
        const x = 10 + c * (coreW + 12);
        const me = st.core === c;
        svg("rect", {x, y: 6, width: coreW, height: 26, rx: 6, class: "c9-core" + (me ? " me" : "")}, root);
        stext(root, x + 8, 24, `P${c}`, {class: "c9-t b"});
        if (me) stext(root, x + 30, 24, opts.compact ? `${st.op} 0x${st.addr.toString(16).padStart(2, "0")} ${st.hit ? "hit" : "miss"}` :
          `${st.op === "R" ? "read" : "write"} 0x${st.addr.toString(16).padStart(2, "0")}` +
          (st.op === "W" ? ` = ${st.value}` : "") + (st.hit ? "  (hit)" : "  (miss)"), {class: "c9-t " + (st.hit ? "hit" : "miss")});
        svg("rect", {x, y: cacheTop, width: coreW, height: cacheH, rx: 6, class: "c9-cache"}, root);
        stext(root, x + 6, cacheTop + 15, "private cache", {class: "c9-t s"});
        const entries = st.caches[c];
        for (let k = 0; k < lines; k++) {
          const y = cacheTop + 22 + k * rowH;
          const e = entries[k];
          if (!e) { stext(root, x + 8, y + 15, "—", {class: "c9-t s"}); continue; }
          if (changed.has(c + ":" + e.line))
            svg("rect", {x: x + 2, y: y + 1, width: coreW - 4, height: rowH - 2, rx: 4, class: "c9-flash"}, root);
          svg("rect", {x: x + 6, y: y + 3, width: 18, height: 16, rx: 3, fill: ST_COL[e.state]}, root);
          stext(root, x + 11, y + 15, e.state, {class: "c9-t b dark"});
          stext(root, x + 28, y + 15, "0x" + e.line.toString(16).padStart(2, "0"), {class: "c9-t s"});
          e.data.forEach((v, w) => {
            const wx = x + 64 + w * wordW;
            const hot = me && e.line === st.line && w === st.word;
            svg("rect", {x: wx, y: y + 3, width: wordW - 2, height: 16, rx: 2, class: "c9-word" + (hot ? " hot" : "")}, root);
            if (wordW >= 14) stext(root, wx + 3, y + 15, String(v), {class: "c9-t s"});
          });
        }
      }
      // removed lines (now Invalid) are listed as I transitions
      svg("rect", {x: 10, y: busY - 7, width: W - 20, height: 14, rx: 7, class: "c9-bus" + (st.messages.length ? " busy" : "")}, root);
      stext(root, W - 18, busY + 4, "shared bus (snooped)", {class: "c9-t s", "text-anchor": "end"});
      svg("rect", {x: 10, y: memY, width: W - 20, height: memH, rx: 6, class: "c9-mem"}, root);
      stext(root, 18, memY + 15, "main memory" + (memLines.length > shownMem.length ? ` (first ${shownMem.length} lines)` : ""), {class: "c9-t s"});
      shownMem.forEach((la, k) => {
        const y = memY + 22 + k * rowH;
        const m = st.memory.find(q => q.line === la);
        stext(root, 18, y + 15, "0x" + la.toString(16).padStart(2, "0"), {class: "c9-t s"});
        (m ? m.data : Array(8).fill(0)).forEach((v, w) => {
          const wx = 60 + w * 34;
          svg("rect", {x: wx, y: y + 3, width: 32, height: 16, rx: 2, class: "c9-word"}, root);
          stext(root, wx + 4, y + 15, String(v), {class: "c9-t s"});
        });
      });
      // messages
      const memX = W / 2;
      st.messages.forEach((mm, k) => {
        const ci = MSG_COL[mm.kind] || 0, dx = (k - (st.messages.length - 1) / 2) * 10;
        const bot = cacheTop + cacheH;
        let dpath, lx, ly;
        if (mm.dst === "bus") {
          const x0 = cx(mm.src) + dx;
          dpath = `M${x0},${bot} L${x0},${busY - 8}`; lx = x0 + 4; ly = bot + 16;
        } else if (mm.kind === "Invalidate") {
          const x0 = cx(mm.dst) + dx;
          dpath = `M${x0},${busY - 8} L${x0},${bot + 2}`; lx = x0 + 4; ly = busY - 16;
        } else if (mm.src === "mem") {
          const x1 = cx(mm.dst) + dx;
          dpath = `M${memX + dx},${memY} L${memX + dx},${busY + 10} L${x1},${busY + 10} L${x1},${bot + 2}`;
          lx = memX + dx + 4; ly = memY - 6;
        } else if (mm.dst === "mem") {
          const x0 = cx(mm.src) + dx;
          dpath = `M${x0},${bot} L${x0},${busY + 10} L${memX + dx},${busY + 10} L${memX + dx},${memY - 2}`;
          lx = x0 + 4; ly = bot + 16;
        } else {                                         // cache-to-cache flush
          const x0 = cx(mm.src) + dx, x1 = cx(mm.dst) - dx;
          dpath = `M${x0},${bot} L${x0},${busY + 12} L${x1},${busY + 12} L${x1},${bot + 2}`;
          lx = (x0 + x1) / 2 - 20; ly = busY + 26;
        }
        svg("path", {d: dpath, class: "c9-msg m" + ci, "marker-end": arrowId(root, ci)}, root);
        stext(root, lx, ly, mm.kind, {class: "c9-t msg m" + ci});
      });
    }
    return {draw, root};
  }

  // Figure 9.4 style state diagram with the transitions of this step.
  function mesiStates(parent) {
    const root = svgRoot(parent, 300, 230, "c9-svg c9-small");
    const P = {M: [60, 50], E: [240, 50], S: [240, 180], I: [60, 180]};
    const edges = [["I", "E", "read, no other copy", 1], ["I", "S", "read, copies exist", 1],
      ["I", "M", "write miss (BusRdX)", 1], ["E", "M", "write (silent)", 1], ["S", "M", "write (BusUpgr)", 1],
      ["E", "S", "snoop BusRd", 0], ["M", "S", "snoop BusRd: Flush", 0], ["S", "I", "snoop BusRdX/Upgr", 0],
      ["M", "I", "snoop BusRdX: Flush", 0], ["E", "I", "snoop BusRdX", 0]];
    const els = {};
    edges.forEach(([a, b, lab, local]) => {
      const [x1, y1] = P[a], [x2, y2] = P[b];
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const nx = -(y2 - y1), ny = x2 - x1, L = Math.hypot(nx, ny) || 1;
      const off = 14;
      const qx = mx + nx / L * off, qy = my + ny / L * off;
      const sx = x1 + (x2 - x1) * 0.18, sy = y1 + (y2 - y1) * 0.18;
      const ex = x1 + (x2 - x1) * 0.82, ey = y1 + (y2 - y1) * 0.82;
      const path = svg("path", {d: `M${sx},${sy} Q${qx},${qy} ${ex},${ey}`,
        class: "c9-edge " + (local ? "local" : "snoop"), "marker-end": arrowId(root, 0)}, root);
      const t = svg("title", {}, path); t.textContent = `${a} → ${b}: ${lab}`;
      els[a + b] = path;
    });
    Object.entries(P).forEach(([s, [x, y]]) => {
      svg("circle", {cx: x, cy: y, r: 20, fill: ST_COL[s], class: "c9-state"}, root);
      stext(root, x - 5, y + 5, s, {class: "c9-t b dark"});
    });
    stext(root, 4, 224, "solid: own request · dashed: snooped", {class: "c9-t s"});
    return {
      draw(st) {
        Object.values(els).forEach(e => e.classList.remove("on"));
        (st ? st.transitions : []).forEach(t => {
          const e = els[t.from + t.to];
          if (e) e.classList.add("on");
        });
      }, root};
  }

  function mesiLog(parent, run) {
    let html = "<tr><th>#</th><th class=l>operation</th><th class=l>result</th><th class=l>bus</th><th class=l>state changes</th></tr>";
    run.steps.forEach((s, i) => {
      html += `<tr data-i="${i}"><td>${i + 1}</td><td class=l>${esc(s.label)}</td>` +
        `<td class=l><span class="${s.hit ? "hit" : "miss"}">${s.hit ? "hit" : "miss"}</span></td>` +
        `<td class=l>${s.messages.map(m => esc(m.kind) + (typeof m.dst === "number" ? "→P" + m.dst : "")).join(", ") || "—"}</td>` +
        `<td class=l>${s.transitions.map(t => `P${t.core} 0x${t.line.toString(16).padStart(2, "0")}: ${t.from}→${t.to}`).join("; ") || "—"}</td></tr>`;
    });
    const box = h("div", {class: "scrollx c9-log"}, "<table class='c9-table'>" + html + "</table>");
    parent.appendChild(box);
    return i => box.querySelectorAll("tr[data-i]").forEach(tr => tr.classList.toggle("cur", +tr.dataset.i === i));
  }

  function statsChips(st) {
    return [["bus transactions", st.bus_transactions], ["invalidations", st.invalidations],
      ["ownership transfers", st.ownership_transfers], ["memory reads", st.memory_reads],
      ["write-backs", st.writebacks], ["hits", st.hits], ["misses", st.misses]];
  }

  function mesi(el, d) {
    // manual operation builder
    const b = h("div", {class: "c9-opbuilder"});
    const coreOpts = Array.from({length: d.ncores}, (_, c) => `<option>P${c}</option>`).join("");
    b.innerHTML = `<b>Issue an operation:</b> <select class="ob-core">${coreOpts}</select>` +
      `<select class="ob-op"><option value="R">read</option><option value="W">write</option><option value="I">increment</option></select>` +
      `<select class="ob-addr">${["0x00", "0x08", "0x10", "0x40", "0x48", "0x80"].map(a => `<option>${a}</option>`).join("")}</select>` +
      `<input class="ob-val" type="number" value="1" title="value to write"> ` +
      `<button type="button" class="ob-add">Add &amp; run</button> <button type="button" class="ob-clear">Start over</button>` +
      `<span class="note"> Words are 8 bytes; 0x00-0x38 is one 64-byte line, 0x40 the next.</span>`;
    el.appendChild(b);
    const opsField = document.getElementById("p_ops"), scen = document.getElementById("p_scenario");
    b.querySelector(".ob-add").onclick = () => {
      const core = b.querySelector(".ob-core").value, op = b.querySelector(".ob-op").value;
      const addr = b.querySelector(".ob-addr").value, val = b.querySelector(".ob-val").value;
      const txt = `${core} ${op} ${addr}` + (op === "W" ? " " + (val || 0) : "");
      const base = scen.value === "custom" ? opsField.value.trim() :
        d.steps.length ? "" : opsField.value.trim();
      opsField.value = (base ? base + "; " : "") + txt;
      scen.value = "custom";
      App.run();
    };
    b.querySelector(".ob-clear").onclick = () => {
      opsField.value = ""; scen.value = "custom"; App.run();
    };
    el.appendChild(h("div", {class: "c9-explain"}, `<b>${esc(d.title)}.</b> ${esc(d.explain)}`));
    if (!d.steps.length) {
      el.appendChild(h("p", {class: "note"}, "No operations yet: add one above."));
      return;
    }
    const ctl = h("div");
    el.appendChild(ctl);
    const row = h("div", {class: "c9-row"});
    el.appendChild(row);
    const left = h("div", {class: "c9-col wide"}), right = h("div", {class: "c9-col narrow"});
    row.appendChild(left); row.appendChild(right);
    const diag = mesiDiagram(left, d);
    right.appendChild(h("h3", {class: "c9-h"}, "MESI states (Figure 9.4)"));
    const sd = mesiStates(right);
    const stepBox = h("div", {class: "c9-step"});
    right.appendChild(stepBox);
    const statBox = h("div");
    el.appendChild(statBox);
    const logSec = section(el, "Event log", "simulation");
    const hl = mesiLog(logSec, d);
    Player(ctl, d.steps.length, i => {
      const st = d.steps[i];
      diag.draw(i); sd.draw(st); hl(i);
      stepBox.innerHTML = `<b>${esc(st.label)}</b>: ${st.hit ? "hit" : "miss"} in ${st.before}, now ${st.after}.<br>` +
        (st.transitions.map(t => `P${t.core}: ${t.from}→${t.to} <span class="hx">(${esc(t.why)})</span>`).join("<br>") || "no state change");
      statBox.innerHTML = "";
      statBox.appendChild(chips(statsChips(st.stats).map(([k, v]) => [k + " so far", v])));
    }, {label: i => `operation ${i + 1} / ${d.steps.length}`});
  }

  // =====================================================================
  // 4. False sharing: real measurement + simulated coherence traffic
  // =====================================================================
  function falseSharing(el, d) {
    warn(el, d.warning);
    const m = d.measured;
    if (m) {
      const s = section(el, `${m.threads} threads × ${m.iters.toLocaleString()} increments`, "measured",
        `cache line ${m.cache_line} B · ${m.cpus} logical CPUs · affinity ${m.affinity}` +
        (m.affinity !== "none" ? (m.affinity_applied ? " (applied)" : " (not supported here)") : "") +
        ` · one thread alone: ${fmt(m.baseline_1thread_s, 4)} s (the time every layout would take with perfect scaling)`);
      const packed = m.results.find(r => r.layout === "packed");
      let html = "<tr><th class=l>layout</th><th class=l>what it is</th><th>time [s]</th><th>M increments/s</th>" +
        "<th>speedup vs packed</th><th>parallel efficiency</th><th class=l>result</th></tr>";
      m.results.forEach(r => {
        html += `<tr><td class=l><b>${r.layout}</b></td><td class=l>${esc(r.desc)}</td><td>${fmt(r.time_s, 4)}</td>` +
          `<td>${fmt(r.throughput / 1e6, 0)}</td><td>${r.speedup_vs_packed == null ? "—" : fmt(r.speedup_vs_packed, 2) + "×"}</td>` +
          `<td>${r.efficiency == null ? "—" : (100 * r.efficiency).toFixed(0) + "%"}</td>` +
          `<td class=l>${r.correct ? "<span class=hit>correct</span>" : "<span class=miss>WRONG</span>"}</td></tr>`;
      });
      s.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + html + "</table>"));
      const LC = {packed: "#ff6b6b", padded: "#7ad1a8", aligned: "#5aa9ff", local: "#e6d36b", shared: "#c08cff"};
      bars(s, m.results.map(r => ({label: r.layout, value: r.time_s, color: LC[r.layout],
        text: fmt(r.time_s, 4) + " s"})));
      const cs = section(el, "Hardware performance counters", m.perf_available ? "measured" : null);
      if (!m.perf_requested) cs.appendChild(h("p", {class: "note"}, "Not requested. Tick 'Hardware counters (perf)' to read them (Linux, if the kernel permits)."));
      else if (!m.perf_available) cs.appendChild(h("p", {class: "note"}, "Requested but <b>not available</b> on this system " +
        "(typical in containers, WSL and VMs, or when perf_event_paranoid forbids it). No numbers are shown rather than invented ones; " +
        "the coherence events below are simulated."));
      else {
        const names = Object.keys(m.results[0].counters || {});
        let t = "<tr><th class=l>layout</th>" + names.map(n => `<th>${n}</th>`).join("") + "</tr>";
        m.results.forEach(r => {
          t += `<tr><td class=l>${r.layout}</td>` + names.map(n => `<td>${r.counters[n] < 0 ? "n/a" : r.counters[n].toLocaleString()}</td>`).join("") + "</tr>";
        });
        cs.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + t + "</table>"));
        cs.appendChild(h("p", {class: "note"}, "Measured with perf_event_open, summed over all threads. Generic events cannot count coherence " +
          "invalidations directly; cache misses and cycles per increment show their effect."));
      }
      const padded = m.results.find(r => r.layout === "padded" || r.layout === "aligned");
      interp(el, [
        packed && padded ? `Packed counters took <b>${fmt(packed.time_s / padded.time_s, 1)}×</b> as long as ` +
          `${padded.layout} ones, for exactly the same work.` : null,
        packed ? `Packed parallel efficiency: ${(100 * (packed.efficiency || 0)).toFixed(0)}% - the threads mostly ` +
          `wait for the cache line, which moves to whichever core writes next.` : null,
        m.threads === 1 ? "With one thread there is nobody to share with: all layouts run at the same speed." : null,
        m.results.find(r => r.layout === "shared") ? "The shared atomic counter is true sharing: the threads need the same data, " +
          "so the line must move; the locked read-modify-write makes each transfer even more expensive." : null,
        m.results.find(r => r.layout === "local") ? "Counting in a local variable and writing once (the textbook's better fix) " +
          "avoids the shared line almost completely." : null,
      ]);
    }
    layoutPicture(el, m ? m.threads : 4);
    const sim = d.simulated;
    const s2 = section(el, "Why: the coherence traffic, step by step", "simulation",
      `The same increments simulated with the MESI model for ${sim.packed.ncores} cores (each core increments its own ` +
      `counter ${sim.packed.steps.length / 2 / sim.packed.ncores} times). Left: counters in one line (false sharing). ` +
      "Right: one counter per line. These are SIMULATED events, not hardware measurements.");
    const ctl = h("div");
    s2.appendChild(ctl);
    const row = h("div", {class: "c9-row"});
    s2.appendChild(row);
    const L = h("div", {class: "c9-col"}), R = h("div", {class: "c9-col"});
    row.appendChild(L); row.appendChild(R);
    L.appendChild(h("h4", {class: "c9-h4 bad"}, "Packed: false sharing"));
    R.appendChild(h("h4", {class: "c9-h4 good"}, "Padded: one line per counter"));
    const dl = mesiDiagram(L, sim.packed, {compact: true}), dr = mesiDiagram(R, sim.padded, {compact: true});
    const sl = h("div"), sr = h("div");
    L.appendChild(sl); R.appendChild(sr);
    const n = Math.max(sim.packed.steps.length, sim.padded.steps.length);
    Player(ctl, n, i => {
      const a = Math.min(i, sim.packed.steps.length - 1), b = Math.min(i, sim.padded.steps.length - 1);
      dl.draw(a); dr.draw(b);
      const pick = st => [["invalidations", st.invalidations], ["ownership transfers", st.ownership_transfers],
                          ["bus transactions", st.bus_transactions]];
      sl.innerHTML = ""; sr.innerHTML = "";
      sl.appendChild(chips(pick(sim.packed.steps[a].stats)));
      sr.appendChild(chips(pick(sim.padded.steps[b].stats)));
    }, {label: i => `operation ${i + 1} / ${n}`});
    const fp = sim.packed.stats, pp = sim.padded.stats;
    interp(el, [
      `Simulated: packed ${fp.invalidations} invalidations and ${fp.ownership_transfers} ownership transfers; padded ` +
        `${pp.invalidations} and ${pp.ownership_transfers}. No core ever reads another core's counter, yet every ` +
        "packed write steals the whole line.",
      "<b>True sharing</b>: threads use the same variable, so communication is necessary. <b>False sharing</b>: different " +
        "variables in one line cause the same traffic for nothing. <b>Cache coherence</b> is what keeps both correct (one " +
        "location, one order of writes). <b>Memory consistency</b> is a different question: the order in which writes to " +
        "different locations become visible (Section 9.5.4).",
    ], "Measured slowdown, simulated cause");
  }

  function layoutPicture(el, threads) {
    const t = Math.min(threads, 8);
    const s = section(el, "Where the counters are in memory", "illustration",
      "Each box is one 64-byte cache line of eight 8-byte words; colour = the thread that writes the word.");
    const line = (cells, label) => `<div class="cl-row"><span class="cl-l">${label}</span><span class="cl">` +
      cells.map(c => `<span class="cw" style="background:${c == null ? "" : c === "pad" ? "" : color(c)}">${c == null ? "" : c === "pad" ? "pad" : "T" + c}</span>`).join("") + "</span></div>";
    let html = "<div class='cl-grid'><div><b>packed</b> (false sharing)";
    const words = Array.from({length: 8}, (_, k) => k < t ? k : null);
    html += line(words, "line 0") + "</div><div><b>padded / aligned</b> (one line each)";
    for (let k = 0; k < Math.min(t, 4); k++) html += line([k, "pad", "pad", "pad", "pad", "pad", "pad", "pad"], "line " + k);
    if (t > 4) html += `<div class="note">… ${t - 4} more lines</div>`;
    html += "</div></div>";
    s.appendChild(h("div", null, html));
  }

  // =====================================================================
  // 5. Wormhole switching in a 2-D mesh
  // =====================================================================
  function wormhole(el, d) {
    const P = d.params, M = d.metrics, n = P.w * P.h;
    const pk = d.packets;
    // banner
    if (d.deadlock) {
      el.appendChild(h("div", {class: "c9-alert bad"}, `<b>DEADLOCK</b> detected at cycle ${d.deadlock.cycle}: packets ` +
        `${d.deadlock.packets.map(p => "#" + p).join(", ")} each hold channels and wait for channels held by the others. ` +
        "None of them can ever move again (see the wait-for graph below)."));
    } else if (M.delivered === M.packets && M.packets) {
      el.appendChild(h("div", {class: "c9-alert " + (M.blocked_cycles ? "warn" : "good")}, M.blocked_cycles ?
        `<b>Congestion, not deadlock:</b> packets were blocked for ${M.blocked_cycles} packet-cycles in total, but every ` +
        `packet was delivered - each chain of waiting packets ended at one that could move.` :
        "<b>All packets delivered</b> without blocking."));
    } else {
      el.appendChild(h("div", {class: "c9-alert warn"}, `Stopped after ${M.cycles} cycles with ${M.packets - M.delivered} ` +
        "packet(s) still in flight (increase 'Max cycles'). No deadlock was detected."));
    }
    el.appendChild(chips([
      ["delivered", `${M.delivered} / ${M.packets}`], ["cycles", M.cycles],
      ["avg latency", M.avg_latency == null ? "—" : M.avg_latency + " cycles"],
      ["avg network latency", M.avg_network_latency == null ? "—" : M.avg_network_latency],
      ["throughput", M.throughput_flits_per_cycle + " flits/cycle"],
      ["avg link utilisation", (100 * M.avg_link_utilization).toFixed(1) + "%"],
      ["max link utilisation", (100 * M.max_link_utilization).toFixed(0) + "%"],
      ["blocked packet-cycles", M.blocked_cycles]]));
    const cdg = d.cdg;
    el.appendChild(h("div", {class: "c9-cdg " + (cdg.acyclic ? "good" : "bad")},
      `<b>Channel dependency graph</b> (static analysis of ${esc(P.routing)} routing, ${esc(cdg.scope)}): ` +
      (cdg.acyclic ? "acyclic → this routing is <b>deadlock-free</b>." :
        "contains a cycle → deadlock is <b>possible</b> (it happens only if packets actually fill the cycle): " +
        `<code>${cdg.cycle.map(esc).join(" → ")} → …</code>`)));

    const ctl = h("div");
    el.appendChild(ctl);
    const row = h("div", {class: "c9-row"});
    el.appendChild(row);
    const meshBox = h("div", {class: "c9-col wide"}), side = h("div", {class: "c9-col narrow"});
    row.appendChild(meshBox); row.appendChild(side);

    const S = 132, R = 46, PAD = 54;
    const W = PAD * 2 + (P.w - 1) * S, H = PAD * 2 + (P.h - 1) * S;
    const root = svgRoot(meshBox, W, H, "c9-svg c9-mesh");
    const pos = node => [PAD + (node % P.w) * S, PAD + Math.floor(node / P.w) * S];
    const D = {N: [0, -1], E: [1, 0], S: [0, 1], W: [-1, 0]};
    const OPP = {N: "S", S: "N", E: "W", W: "E"};
    const nb = (node, d) => {
      const x = node % P.w + D[d][0], y = Math.floor(node / P.w) + D[d][1];
      return (x >= 0 && y >= 0 && x < P.w && y < P.h) ? y * P.w + x : null;
    };
    // the lane of the link from `a` towards direction d (offset to its right)
    const lane = (a, d) => {
      const [x, y] = pos(a), [dx, dy] = D[d];
      const ox = -dy * 9, oy = dx * 9;
      return [x + dx * R / 2 + ox, y + dy * R / 2 + oy, x + dx * (S - R / 2) + ox, y + dy * (S - R / 2) + oy];
    };
    const statusAt = (p, f) => {
      if (f.done.includes(p.id)) return "delivered";
      if (d.deadlock && f.c >= d.deadlock.cycle && d.deadlock.packets.includes(p.id)) return "deadlocked";
      if (f.blocked.includes(p.id)) return "blocked";
      if (p.injected != null && p.injected <= f.c) return "in network";
      return p.created <= f.c ? "queued" : "not yet created";
    };

    const legend = h("div", {class: "c9-legend"});
    side.appendChild(h("h3", {class: "c9-h"}, "Packets"));
    side.appendChild(legend);
    const wfBox = h("div");
    side.appendChild(wfBox);

    function frame(i) {
      const f = d.frames[i];
      [...root.childNodes].forEach(ch => { if (ch.tagName !== "defs") ch.remove(); });
      const dead = d.deadlock && f.c >= d.deadlock.cycle ? new Set(d.deadlock.packets) : new Set();
      // owners per link lane (input VC at the downstream router)
      const owner = {};
      f.bufs.forEach(([node, port, v, own]) => {
        if (port === "L" || own == null) return;
        const up = nb(node, port);
        (owner[up + OPP[port]] = owner[up + OPP[port]] || [])[v] = own;
      });
      const moved = new Set(f.moves.map(m => m[0] + m[1]));
      // links
      for (let a = 0; a < n; a++) for (const dd of ["N", "E", "S", "W"]) {
        if (nb(a, dd) == null) continue;
        const [x1, y1, x2, y2] = lane(a, dd);
        const own = (owner[a + dd] || []).filter(o => o != null);
        const cls = "c9-link" + (own.length ? " res" : "") + (moved.has(a + dd) ? " mv" : "") +
          (own.some(o => dead.has(o)) ? " dead" : "");
        svg("line", {x1, y1, x2, y2, class: cls, stroke: own.length ? color(own[0]) : "#3a4050",
          "marker-end": arrowId(root, 0)}, root);
        if (own.length > 1) svg("line", {x1: x1 + (y2 === y1 ? 0 : 3), y1: y1 + (y2 === y1 ? 3 : 0),
          x2: x2 + (y2 === y1 ? 0 : 3), y2: y2 + (y2 === y1 ? 3 : 0), class: "c9-link res", stroke: color(own[1])}, root);
      }
      // routers
      for (let a = 0; a < n; a++) {
        const [x, y] = pos(a);
        svg("rect", {x: x - R / 2, y: y - R / 2, width: R, height: R, rx: 7, class: "c9-router"}, root);
        stext(root, x - R / 2 + 3, y - R / 2 + 11, `${a}`, {class: "c9-t s"});
        stext(root, x - 14, y + 4, `(${a % P.w},${Math.floor(a / P.w)})`, {class: "c9-t xs"});
        if (f.queued[a]) {
          svg("circle", {cx: x + R / 2 - 2, cy: y - R / 2 + 2, r: 8, class: "c9-q"}, root);
          stext(root, x + R / 2 - 5, y - R / 2 + 6, String(f.queued[a]), {class: "c9-t xs dark"});
        }
      }
      // buffers and flits
      f.bufs.forEach(([node, port, v, own, flits]) => {
        const [x, y] = pos(node);
        const sw = 9, shh = 7;
        let bx, by, dx = 0, dy = 0, horiz;
        if (port === "L") {             // local injection buffer inside the router
          bx = x - R / 2 + 4 + v * 0; by = y + R / 2 - 9 - v * (shh + 1); dx = sw + 1; horiz = true;
        } else {
          const [ux, uy] = D[port];       // the side where the link enters
          const ox = -(-uy) * 9, oy = (-ux) * 9;   // lane offset of the incoming link
          const vo = (v + 0.3) * (shh + 2) * (ux !== 0 ? Math.sign(oy || 1) : Math.sign(ox || 1));
          if (ux !== 0) {                 // horizontal link: slots run along x away from router
            bx = x + ux * (R / 2 + 2) + (ux > 0 ? 0 : -sw); by = y + oy - shh / 2 + vo; dx = ux * (sw + 1); horiz = true;
          } else {
            bx = x + ox - sw / 2 + vo; by = y + uy * (R / 2 + 2) + (uy > 0 ? 0 : -sw); dy = uy * (sw + 1); horiz = false;
          }
        }
        for (let k = 0; k < P.buf; k++) {
          const sx = bx + dx * k, sy = by + dy * k;
          svg("rect", {x: sx, y: sy, width: horiz ? sw : shh, height: horiz ? shh : sw, class: "c9-slot"}, root);
        }
        flits.forEach(([pid, idx], k) => {
          const sx = bx + dx * k, sy = by + dy * k;
          const p = pk[pid];
          const kind = idx === 0 ? "H" : idx === p.length - 1 ? "T" : "B";
          const r = svg("rect", {x: sx, y: sy, width: horiz ? sw : shh, height: horiz ? shh : sw,
            fill: color(pid), class: "c9-flit " + kind + (dead.has(pid) ? " dead" : f.blocked.includes(pid) && kind === "H" ? " blk" : "")}, root);
          const t = svg("title", {}, r);
          t.textContent = `packet ${pid} ${kind === "H" ? "head" : kind === "T" ? "tail" : "body"} flit ${idx}` +
            ` · router ${node} input ${port} VC ${v}`;
        });
      });
      // legend
      legend.innerHTML = pk.map(p => {
        const stt = statusAt(p, f);
        return `<div class="lg ${stt.replace(/ /g, "-")}"><span class="sw" style="background:${color(p.id)}"></span>` +
          `#${p.id} ${p.src}→${p.dst}${P.routing === "xy-yx" ? (p.cls ? " YX" : " XY") : ""} <span class="hx">${stt}</span></div>`;
      }).join("");
    }
    const player = Player(ctl, d.frames.length, frame, {label: i => `cycle ${d.frames[i].c}` +
      (d.truncated && i === d.frames.length - 1 ? " (trace limit)" : ""), speed: 600});
    meshBox.appendChild(h("p", {class: "note"}, "Each router has an input buffer per incoming link and per virtual " +
      "channel (small slots; the local injection buffer is inside the router). Flits: thick border = head, " +
      "light = tail. A coloured link is reserved by the packet of that colour (head to tail); a bright link moved a " +
      "flit this cycle. Red outline: blocked head; red link: deadlock. Orange badge: packets waiting at the source."));

    if (d.deadlock) waitFor(wfBox, d);
    // packet table
    const ts = section(el, "Packets", "simulation");
    let html = "<tr><th>#</th><th>src → dst</th>" + (P.routing === "xy-yx" ? "<th>route</th>" : "") +
      "<th>flits</th><th>created</th><th>injected</th><th>delivered</th><th>latency</th><th>source wait</th>" +
      "<th>blocked cycles</th><th>hops</th></tr>";
    pk.forEach(p => {
      html += `<tr><td><span class="sw" style="background:${color(p.id)}"></span>${p.id}</td><td>${p.src} → ${p.dst}</td>` +
        (P.routing === "xy-yx" ? `<td>${p.cls ? "YX" : "XY"}</td>` : "") +
        `<td>${p.length}</td><td>${p.created}</td><td>${p.injected ?? "—"}</td><td>${p.done ?? "—"}</td>` +
        `<td>${p.latency ?? "—"}</td><td>${p.source_wait ?? "—"}</td><td>${p.blocked_cycles}</td><td>${p.hops}</td></tr>`;
    });
    ts.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + html + "</table>"));
    const single = P.pattern === "single" && pk.length === 1 && pk[0].latency != null;
    interp(el, [
      single ? `One packet of L = ${pk[0].length} flits over D = ${pk[0].hops} hops took ${pk[0].latency} cycles: ` +
        `D + L - 1 = ${pk[0].hops + pk[0].length - 1} cycles of pipelined transfer plus one cycle to inject and one to ` +
        `eject. Store-and-forward would need about D × L = ${pk[0].hops * pk[0].length}.` : null,
      d.deadlock ? "The packets in the wait-for cycle hold the channels the next one needs. Unlike congestion, no packet " +
        "in the cycle can ever finish, so nothing is released: only a routing restriction (XY) or separate virtual-channel " +
        "classes, which make the channel dependency graph acyclic, prevent it." : null,
      !d.deadlock && !cdg.acyclic ? "The routing allows a dependency cycle, but this run did not fill it: deadlock is " +
        "possible, not certain. Try other seeds, longer packets or more traffic." : null,
      !d.deadlock && M.blocked_cycles ? "Blocked packets waited for channels held by moving packets - congestion and " +
        "backpressure that resolve themselves. Their buffers filled up behind blocked heads and stopped packets further back." : null,
      P.pattern === "hol" ? "Head-of-line blocking: packet B (to node " + (P.w + 1) + ") only needs the free south link of " +
        "node 1, but with one VC it cannot pass packet A, which waits for the long message. A second VC lets B overtake." : null,
      `Link utilisation shows how busy the busiest link was (${(100 * M.max_link_utilization).toFixed(0)}%) compared ` +
        `with the average (${(100 * M.avg_link_utilization).toFixed(1)}%).`,
    ]);
  }

  function waitFor(parent, d) {
    const dl = d.deadlock;
    parent.appendChild(h("h3", {class: "c9-h"}, "Wait-for graph " + badge("simulation")));
    const k = dl.packets.length, Wd = 300, Hd = 240, cx = 150, cy = 118, rr = Math.min(90, 30 + 12 * k);
    const root = svgRoot(parent, Wd, Hd, "c9-svg c9-small");
    const at = i => [cx + rr * Math.cos(2 * Math.PI * i / k - Math.PI / 2), cy + rr * Math.sin(2 * Math.PI * i / k - Math.PI / 2)];
    const idx = Object.fromEntries(dl.packets.map((p, i) => [p, i]));
    dl.wait_for.forEach(([a, b]) => {
      const [x1, y1] = at(idx[a]), [x2, y2] = at(idx[b]);
      const L = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / L, uy = (y2 - y1) / L;
      svg("line", {x1: x1 + ux * 16, y1: y1 + uy * 16, x2: x2 - ux * 18, y2: y2 - uy * 18,
        class: "c9-wf", "marker-end": arrowId(root, 1)}, root);
    });
    dl.packets.forEach((p, i) => {
      const [x, y] = at(i);
      svg("circle", {cx: x, cy: y, r: 15, fill: color(p), class: "c9-state"}, root);
      stext(root, x - (p > 9 ? 8 : 4), y + 4, String(p), {class: "c9-t b dark"});
    });
    parent.appendChild(h("p", {class: "note"}, "An arrow p → q: packet p waits for a channel held by q."));
    let html = "<tr><th>#</th><th class=l>holds</th><th class=l>waits for</th></tr>";
    dl.packets.forEach(p => {
      html += `<tr><td>${p}</td><td class=l>${(dl.held[p] || []).map(esc).join(", ")}</td>` +
        `<td class=l>${(dl.wanted[p] || []).map(esc).join(", ") || "—"}</td></tr>`;
    });
    parent.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + html + "</table>"));
    parent.appendChild(h("p", {class: "note"}, "Channels are written (x,y)->direction: the link leaving router (x,y)."));
  }

  // =====================================================================
  // 6. HPC versus HTC
  // =====================================================================
  const ACT = {compute: "#5aa9ff", comm: "#ffb86b", wait: "#3a4050", serial: "#c08cff",
               dispatch: "#e6d36b", idle: "#23272f"};

  function hpcHtc(el, d) {
    const A = d.hpc, B = d.htc, P = d.params;
    // comparison table
    const s = section(el, "One cluster, two workload models", "analytical",
      `${P.nodes} nodes, ${P.work} time units of total work in both cases (abstract units, not a measurement).`);
    const r = (k, a, b, note) => `<tr><td class=l>${k}</td><td>${a}</td><td>${b}</td><td class=l>${note || ""}</td></tr>`;
    s.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" +
      "<tr><th class=l>metric</th><th>HPC: one coupled problem</th><th>HTC: " + B.jobs_completed + " independent jobs</th><th class=l></th></tr>" +
      r("makespan (time to finish everything)", fmt(A.makespan, 1), fmt(B.makespan, 1), "HPC minimises this for ONE problem") +
      r("speedup over one node", fmt(A.speedup, 2) + "×", fmt(B.speedup, 2) + "×") +
      r("parallel efficiency", (100 * A.efficiency).toFixed(0) + "%", (100 * B.speedup / P.nodes).toFixed(0) + "%") +
      r("throughput", fmt(A.throughput, 5) + " problems/unit", fmt(B.throughput, 3) + " jobs/unit", "HTC maximises this") +
      r("node utilisation (busy share)", (100 * A.utilization).toFixed(0) + "%", (100 * B.utilization).toFixed(0) + "%") +
      r("communication / dispatch overhead", (100 * A.comm_fraction).toFixed(1) + "% comm", (100 * B.dispatch_fraction).toFixed(1) + "% dispatch") +
      r("synchronisation waiting", (100 * A.wait_fraction).toFixed(1) + "%", "none (jobs are independent)") +
      r("HTC average queue wait / turnaround", "—", fmt(B.avg_wait, 1) + " / " + fmt(B.avg_turnaround, 1)) +
      "</table>"));

    const T = Math.max(A.makespan, B.makespan);
    const ctl = h("div");
    el.appendChild(ctl);
    const row = h("div", {class: "c9-row"});
    el.appendChild(row);
    const L = h("div", {class: "c9-col"}), R = h("div", {class: "c9-col"});
    row.appendChild(L); row.appendChild(R);
    L.appendChild(h("h4", {class: "c9-h4"}, "HPC: distributed matrix computation (strips of rows)"));
    R.appendChild(h("h4", {class: "c9-h4"}, "HTC: queue of independent image jobs"));
    const lnodes = h("div", {class: "c9-nodes"}), rnodes = h("div", {class: "c9-nodes"});
    const lstat = h("div", {class: "c9-step"}), rstat = h("div", {class: "c9-step"});
    const queue = h("div", {class: "c9-queue"});
    L.appendChild(lstat); L.appendChild(lnodes);
    R.appendChild(rstat); R.appendChild(queue); R.appendChild(rnodes);
    const mk = (box, i) => {
      const e = h("div", {class: "c9-node"}, `<span class="nid">node ${i}</span><span class="nact"></span>`);
      box.appendChild(e);
      return e;
    };
    const ln = A.timeline.map((_, i) => mk(lnodes, i)), rn = B.timeline.map((_, i) => mk(rnodes, i));
    const segAt = (tl, t) => tl.find(sg => sg[0] <= t && t < sg[1]) || null;
    const tsec = section(el, "Execution timelines (same time scale)", null,
      "HPC: blue compute, grey barrier wait, orange communication, purple serial part. HTC: one colour per job, " +
      "yellow dispatch. The white line is the current time.");
    const c1 = Viz.chart(tsec, 1000, 22 + 14 * P.nodes), c2 = Viz.chart(tsec, 1000, 22 + 14 * P.nodes);
    function gantt(cv, tl, t, label, jobCol) {
      const ctx = cv.getContext("2d");
      ctx.save(); ctx.scale(cv._dpr, cv._dpr); ctx.clearRect(0, 0, cv._w, cv._h);
      const X = v => 60 + v * 920 / T;
      ctx.font = "10px monospace"; ctx.fillStyle = "#9aa3b2"; ctx.fillText(label, 2, 10);
      tl.forEach((segs, nidx) => {
        const y = 14 + nidx * 14;
        ctx.fillStyle = "#9aa3b2"; ctx.fillText("n" + nidx, 30, y + 10);
        segs.forEach(([a, b, kind, id]) => {
          ctx.fillStyle = kind === "job" ? jobCol(id) : ACT[kind];
          ctx.fillRect(X(a), y, Math.max(0.5, X(b) - X(a) - 0.3), 11);
        });
      });
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(X(t), 12); ctx.lineTo(X(t), 14 + tl.length * 14); ctx.stroke();
      ctx.restore();
    }
    const FR = 160;
    Player(ctl, FR + 1, i => {
      const t = Math.min(T * i / FR, T - 1e-9);
      let step = -1, comm = false;
      A.timeline.forEach((tl, k) => {
        const sg = segAt(tl, t), e = ln[k];
        const kind = sg ? sg[2] : "idle";
        if (sg && sg[3] > step) step = sg[3];
        if (kind === "comm") comm = true;
        e.style.background = ACT[kind] || ACT.idle;
        e.className = "c9-node " + kind;
        e.querySelector(".nact").textContent = sg ? (kind === "compute" ? `strip ${k}: compute` :
          kind === "comm" ? "halo + reduce" : kind === "wait" ? "barrier wait" : kind === "serial" ? "serial setup" : kind) :
          (t >= A.makespan ? "done" : "idle");
      });
      lnodes.classList.toggle("comm", comm);
      lstat.innerHTML = t >= A.makespan ? `<b>Problem solved</b> at t = ${fmt(A.makespan, 1)}` :
        `t = ${fmt(t, 1)} · iteration <b>${step < 0 ? "setup" : step + 1}</b> of ${P.steps}` +
        (comm ? " · <b>communicating</b>: every node exchanges boundary rows with its neighbours" : "");
      let done = 0, running = 0;
      B.timeline.forEach((tl, k) => {
        const sg = segAt(tl, t), e = rn[k];
        const kind = sg ? sg[2] : "idle";
        e.style.background = kind === "job" ? color(sg[3]) : ACT[kind] || ACT.idle;
        e.className = "c9-node " + kind;
        e.querySelector(".nact").textContent = sg ? (kind === "job" ? `job ${sg[3]}` : kind === "dispatch" ?
          `dispatch job ${sg[3]}` : kind) : (t >= B.makespan ? "done" : "idle");
        if (kind === "job") running++;
      });
      B.jobs.forEach(j => { if (j.end <= t) done++; });
      const waiting = B.jobs.filter(j => j.arrive <= t && j.start - (P.dispatch || 0) > t);
      queue.innerHTML = `<span class="hx">queue (${waiting.length}):</span> ` + waiting.slice(0, 40).map(j =>
        `<span class="tok" style="background:${color(j.id)}" title="job ${j.id}, ${fmt(j.dur, 1)} units">${j.id}</span>`).join("") +
        (waiting.length > 40 ? " …" : "");
      rstat.innerHTML = `t = ${fmt(t, 1)} · jobs done <b>${done}</b> / ${B.jobs.length} · running ${running}` +
        (t >= B.makespan ? " · <b>batch finished</b>" : "");
      gantt(c1, A.timeline, t, "HPC", () => "#5aa9ff");
      gantt(c2, B.timeline, t, "HTC", id => color(id));
    }, {label: i => `t = ${fmt(T * i / FR, 1)} / ${fmt(T, 1)}`, speed: 200});

    // scalability
    const sc = section(el, "Scalability: the same work on 1 … 32 nodes", "analytical");
    const cv = Viz.chart(sc, 640, 300);
    multiLine(cv, d.sweep.map(x => x.nodes), [
      {name: "ideal (linear)", color: "#4a5160", ys: d.sweep.map(x => x.nodes), dash: true},
      {name: "HPC speedup", color: "#5aa9ff", ys: d.sweep.map(x => x.hpc_speedup)},
      {name: "HTC speedup (work / makespan)", color: "#7ad1a8", ys: d.sweep.map(x => x.htc_speedup)},
    ], "nodes", "speedup");
    let t2 = "<tr><th>nodes</th><th>HPC makespan</th><th>HPC efficiency</th><th>HTC makespan</th><th>HTC jobs/unit</th><th>HTC utilisation</th></tr>";
    d.sweep.forEach(x => {
      t2 += `<tr><td>${x.nodes}</td><td>${fmt(x.hpc_makespan, 1)}</td><td>${(100 * x.hpc_efficiency).toFixed(0)}%</td>` +
        `<td>${fmt(x.htc_makespan, 1)}</td><td>${fmt(x.htc_throughput, 3)}</td><td>${(100 * x.htc_utilization).toFixed(0)}%</td></tr>`;
    });
    sc.appendChild(h("div", {class: "scrollx"}, "<table class='c9-table'>" + t2 + "</table>"));
    const knee = d.sweep.filter(x => x.hpc_efficiency >= 0.5).pop();
    interp(el, [
      `HPC reaches ${fmt(A.speedup, 2)}× on ${P.nodes} nodes (efficiency ${(100 * A.efficiency).toFixed(0)}%): the serial ` +
        `part (${P.serial_pct}%), barrier waiting caused by load imbalance (${(100 * A.wait_fraction).toFixed(1)}%) and ` +
        `communication (${(100 * A.comm_fraction).toFixed(1)}%) are paid by every node.`,
      knee ? `In the sweep, HPC stays above 50% efficiency up to ${knee.nodes} nodes.` : null,
      `HTC keeps ${(100 * B.utilization).toFixed(0)}% of the node time busy; its losses are dispatch overhead and the ` +
        `tail at the end, when the queue is empty and the last (long) jobs run alone.`,
      "HPC optimises the time to solution of one problem (latency); HTC optimises jobs per unit of time (throughput). " +
        "A cluster scheduler usually does both: it runs many parallel HPC jobs side by side.",
    ]);
  }

  function multiLine(cv, xs, series, xl, yl) {
    const ctx = cv.getContext("2d"); ctx.save(); ctx.scale(cv._dpr, cv._dpr);
    const W = cv._w, H = cv._h, m = {l: 46, r: 16, t: 26, b: 62};
    const xmax = Math.max(...xs), ymax = Math.max(...series.flatMap(s => s.ys)) * 1.05;
    const X = v => m.l + (v - 1) / Math.max(1, xmax - 1) * (W - m.l - m.r);
    const Y = v => H - m.b - v / ymax * (H - m.t - m.b);
    ctx.strokeStyle = "#2b303c"; ctx.fillStyle = "#9aa3b2"; ctx.font = "11px monospace";
    ctx.beginPath(); ctx.moveTo(m.l, m.t); ctx.lineTo(m.l, H - m.b); ctx.lineTo(W - m.r, H - m.b); ctx.stroke();
    xs.forEach(x => ctx.fillText(String(x), X(x) - 4, H - m.b + 14));
    for (let k = 0; k <= 4; k++) ctx.fillText((ymax * k / 4).toFixed(0), 6, Y(ymax * k / 4) + 4);
    ctx.fillText(yl, 6, m.t - 12); ctx.fillText(xl, (W - m.l) / 2 + m.l - 16, H - m.b + 30);
    series.forEach((s, k) => {
      ctx.strokeStyle = s.color; ctx.lineWidth = 2; ctx.setLineDash(s.dash ? [4, 4] : []);
      ctx.beginPath();
      s.ys.forEach((y, i) => { const px = X(xs[i]), py = Y(y); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
      ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = s.color; ctx.fillRect(m.l + 10 + k * 190, H - 12, 12, 4);
      ctx.fillStyle = "#cdd3de"; ctx.fillText(s.name, m.l + 26 + k * 190, H - 8);
    });
    ctx.restore();
  }

  // ---- registration (a new result stops the animations of the old one) ----
  const fresh = fn => (el, d) => { stopAll(); fn(el, d); };
  Viz.register("ch9_simt", fresh(simt));
  Viz.register("ch9_mesi", fresh(mesi));
  Viz.register("ch9_wormhole", fresh(wormhole));
  Viz.register("ch9_hpc_htc", fresh(hpcHtc));
  Viz.registerProc("ch9_simd", fresh(simd));
  Viz.registerProc("ch9_false_sharing", fresh(falseSharing));

  return {stopAll, Player};
})();

window.Ch9 = Ch9;
