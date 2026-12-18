// viz.js - renderers for the json/proc/client experiments.
"use strict";

const Viz = (() => {

  function h(tag, attrs, html) {
    const e = document.createElement(tag);
    if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (html != null) e.innerHTML = html;
    return e;
  }
  function esc(x) {
    return String(x == null ? "" : x).replace(/[&<>]/g,
      c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
  }
  function kv(pairs) {
    const d = h("div", {class: "kv"});
    pairs.forEach(([k, v]) => d.appendChild(h("div", null, `${k}: <b>${v}</b>`)));
    return d;
  }
  function table(headers, rows, leftCols = []) {
    let html = "<tr>" + headers.map((x, i) =>
      `<th class="${leftCols.includes(i) ? "l" : ""}">${x}</th>`).join("") + "</tr>";
    rows.forEach(r => {
      html += "<tr>" + r.map((c, i) =>
        `<td class="${leftCols.includes(i) ? "l" : ""}">${c}</td>`).join("") + "</tr>";
    });
    return h("table", null, html);
  }

  // Renderers added by other files (e.g. parallel.js for Chapter 9).
  const extra = {}, extraProc = {};
  function register(id, fn) { extra[id] = fn; }
  function registerProc(id, fn) { extraProc[id] = fn; }

  // ---- dispatch for JSON experiments ----
  function render(id, el, data) {
    el.innerHTML = "";
    if (extra[id]) return extra[id](el, data);
    ({
      ch4_cache: cache, ch5_datarep: datarep, ch8_translate: translate,
      ch9_amdahl: amdahl, ch9_topology: topology, ch11_roofline: roofline,
      ch13_decode: decode, ch3_pipeline: pipeline, ch7_procstates: procstates,
      ch8_memalloc: memalloc, ch8_paging: paging,
    }[id] || fallback)(el, data);
  }
  function fallback(el, data) { el.appendChild(h("pre", null, JSON.stringify(data, null, 2))); }

  // ---- Chapter 4: cache ----
  function cache(el, d) {
    const p = d.params, s = d.stats;
    const miss = s.compulsory + s.capacity + s.conflict;
    const total = s.hits + miss;
    el.appendChild(kv([
      ["cache", `${p.size} B, ${p.line} B lines, ${p.ways}-way, ${p.sets} sets`],
      ["address split", `tag | index(${p.index_bits}b) | offset(${p.offset_bits}b)`],
      ["accesses", total], ["hit rate", total ? (100 * s.hits / total).toFixed(1) + "%" : "-"],
    ]));
    el.appendChild(table(
      ["hits", "misses", "compulsory", "capacity", "conflict"],
      [[`<span class="hit">${s.hits}</span>`, `<span class="miss">${miss}</span>`,
        s.compulsory, s.capacity, s.conflict]]));
    const SHOWN = 40;
    const shown = d.accesses.slice(0, SHOWN);
    el.appendChild(h("h3", {style: "font-size:14px;margin:12px 0 4px"},
      `First accesses (tag / index / offset / result)` +
      (d.total > shown.length
        ? ` — showing ${shown.length} of ${d.total}` : "")));
    const rows = shown.map(a => [
      "0x" + a.addr.toString(16), a.tag, a.index, a.offset,
      `<span class="${a.result === "hit" ? "hit" : a.result}">${a.result}</span>`]);
    el.appendChild(table(["address", "tag", "index", "offset", "result"], rows, [0]));
  }

  // ---- Chapter 5: data representation ----
  function datarep(el, d) {
    el.appendChild(kv([
      ["unsigned", d.unsigned], ["signed (two's complement)", d.signed],
      ["binary", d.binary], ["hex", "0x" + d.hex],
    ]));
    el.appendChild(kv([
      ["little-endian bytes", d.little_endian.join(" ")],
      ["big-endian bytes", d.big_endian.join(" ")],
    ]));
    if (d.float_bitcast && d.float_numeric) {
      el.appendChild(h("h3", {style: "font-size:14px;margin:12px 0 4px"},
        "As an IEEE-754 single-precision float — two interpretations"));
      el.appendChild(h("div", {class: "note"},
        "<b>Bit-cast</b>: reinterpret the 32 raw bits as a float. " +
        "<b>Numeric</b>: convert the integer <em>value</em> to the nearest " +
        "float (it may round, and may differ completely from the bit-cast)."));
      el.appendChild(floatCompare(d.float_bitcast, d.float_numeric));
    }
  }
  function floatCompare(bc, nm) {
    const clsCss = c => ({"NaN": "miss", "infinity": "miss",
      "negative zero": "compulsory", "zero": "", "subnormal": "capacity",
      "normal": "hit"}[c] || "");
    const clsSpan = o => `<span class="${clsCss(o.class)}">${esc(o.class)}</span>`;
    const ev = o => o.exp_value == null ? "—" : o.exp_value;
    const rows = [
      ["value", `<b>${esc(bc.value)}</b>`,
       `<b>${esc(nm.value)}</b>` + (nm.rounded ?
        " <span class='hx'>(rounded to float32)</span>" : "")],
      ["classification", clsSpan(bc), clsSpan(nm)],
      ["sign", bc.sign, nm.sign],
      ["exponent (8 bits)", `${bc.exponent} <span class='hx'>(${bc.exp_field})</span>`,
       `${nm.exponent} <span class='hx'>(${nm.exp_field})</span>`],
      ["unbiased exponent", ev(bc), ev(nm)],
      ["fraction (23 bits)", bc.fraction, nm.fraction],
      ["hex", "0x" + bc.hex, "0x" + nm.hex],
    ];
    let html = "<table><tr><th class=l></th>" +
      "<th class=l>reinterpret the bits<br><span class='hx'>(bit-cast)</span></th>" +
      "<th class=l>convert the value<br><span class='hx'>(numeric)</span></th></tr>";
    rows.forEach(r => {
      html += `<tr><td class=l>${r[0]}</td><td class=l>${r[1]}</td><td class=l>${r[2]}</td></tr>`;
    });
    html += "</table>";
    return h("div", {class: "scrollx"}, html);
  }

  // ---- Chapter 8: translation ----
  function translate(el, d) {
    el.appendChild(kv([
      ["virtual address", "0x" + d.vaddr.toString(16).toUpperCase()],
      ["scheme", d.scheme], ["page size", d.page_size + " B (" + d.page_bits + " offset bits)"],
    ]));
    el.appendChild(table(["field", "bits", "value"],
      d.fields.map(f => [f.name, f.bits, f.value + " (0x" + f.value.toString(16) + ")"]), [0]));
    el.appendChild(kv([
      ["physical frame", d.frame + " (0x" + d.frame.toString(16) + ")"],
      ["physical address", "0x" + d.paddr.toString(16).toUpperCase()],
    ]));
  }

  // ---- Chapter 9: Amdahl ----
  function amdahl(el, d) {
    el.appendChild(kv([["parallel fraction p", d.p],
      ["ceiling (N→∞)", d.ceiling == null ? "∞" : d.ceiling + "×"]]));
    const cv = chart(el, 560, 300);
    const pts = d.points;
    const maxN = pts[pts.length - 1].n, maxS = d.ceiling || pts[pts.length - 1].speedup;
    lineChart(cv, pts.map(p => ({x: Math.log2(p.n), y: p.speedup})),
      {xmin: 0, xmax: Math.log2(maxN), ymin: 0, ymax: maxS * 1.05,
       xlabel: "processors (log2)", ylabel: "speedup",
       xticks: pts.map(p => ({v: Math.log2(p.n), label: p.n})),
       hline: d.ceiling});
    el.appendChild(table(["processors", "speedup"],
      pts.map(p => [p.n, p.speedup.toFixed(2) + "×"])));
  }

  // ---- Chapter 9: topology ----
  function topology(el, d) {
    el.appendChild(kv([["nodes", d.n]]));
    el.appendChild(table(["topology", "degree", "diameter", "bisection", "links"],
      d.rows.map(r => [r.topology, r.degree, r.diameter, r.bisection, r.links]), [0]));
  }

  // ---- Chapter 11: roofline ----
  function roofline(el, d) {
    el.appendChild(kv([["peak", d.peak + " GFLOP/s"], ["bandwidth", d.bw + " GB/s"],
      ["ridge point", d.ridge + " FLOP/byte"]]));
    const cv = chart(el, 560, 320);
    const pts = d.points.map(p => ({x: Math.log2(p.intensity), y: Math.log2(p.attainable)}));
    // Merge kernels that land on the same point (same intensity) into one label.
    const kmap = new Map();
    d.kernels.forEach(k => {
      const key = k.intensity;
      if (!kmap.has(key)) kmap.set(key,
        {x: Math.log2(k.intensity), y: Math.log2(k.attainable), labels: []});
      kmap.get(key).labels.push(k.name);
    });
    const markers = [...kmap.values()].map(p =>
      ({x: p.x, y: p.y, label: p.labels.join(" / ")}));
    lineChart(cv, pts, {
      xmin: Math.log2(d.points[0].intensity), xmax: Math.log2(d.points[d.points.length - 1].intensity),
      ymin: Math.log2(Math.max(0.1, d.points[0].attainable)), ymax: Math.log2(d.peak) + 0.3,
      xlabel: "arithmetic intensity (log2 FLOP/byte)", ylabel: "GFLOP/s (log2)",
      points: markers,
    });
    el.appendChild(table(["kernel", "intensity", "attainable", "bound"],
      d.kernels.map(k => [k.name, k.intensity, k.attainable + " G",
        `<span class="${k.bound === "memory" ? "miss" : "hit"}">${k.bound}</span>`]), [0]));
  }

  // ---- Chapter 13: decode ----
  function decode(el, d) {
    el.appendChild(kv([["word", "0x" + d.word.toString(16).toUpperCase().padStart(8, "0")],
      ["binary", d.binary], ["assembly", "<b>" + d.asm + "</b>"]]));
    const f = d.fields;
    el.appendChild(table(
      ["opcode", "rd", "funct3", "rs1", "rs2", "funct7"],
      [["0x" + f.opcode.toString(16), f.rd, f.funct3, f.rs1, f.rs2, "0x" + f.funct7.toString(16)]]));
  }

  // ---- Chapter 3: pipeline ----
  function pipeline(el, d) {
    el.appendChild(kv([["cycles", d.ncycles], ["bubbles (stalls)", d.bubbles],
      ["CPI", d.cpi], ["forwarding", d.forwarding ? "on" : "off"],
      ["ideal (no hazards)", d.ideal_cycles + " cycles"]]));
    const scol = {IF: "#5aa9ff", ID: "#7ad1a8", EX: "#ffb86b",
                  MEM: "#c08cff", WB: "#6b7585"};
    let html = "<table class='pipe'><tr><th class=l>instruction</th>";
    for (let c = 0; c < d.ncycles; c++) html += `<th>${c}</th>`;
    html += "</tr>";
    d.rows.forEach(r => {
      html += `<tr><td class=l><code>${r.text}</code></td>`;
      for (let c = 0; c < d.ncycles; c++) {
        const st = r.stages[c];
        html += st ? `<td style="background:${scol[st]};color:#05101f;font-weight:600">${st}</td>`
                   : "<td></td>";
      }
      html += "</tr>";
    });
    html += "</table>";
    el.appendChild(h("div", {class: "scrollx"}, html));
    if (d.notes.length) el.appendChild(h("div", {class: "note"},
      "Hazards: " + d.notes.map(n => `instr ${n.i} (${esc(n.reason)})`).join("; ")));
  }

  // ---- Chapter 7: process states + scheduling ----
  function procstates(el, d) {
    el.appendChild(kv([["quantum", d.quantum], ["timeline length", d.gantt.length]]));
    // Gantt chart
    const pcol = {P1: "#5aa9ff", P2: "#7ad1a8", P3: "#ffb86b", P4: "#c08cff",
                  idle: "#2b303c"};
    let g = "<div class='gantt'>";
    d.gantt.forEach((pid, t) => {
      g += `<div class="gcell" style="background:${pcol[pid] || "#333"};color:#05101f" title="t=${t}">${pid === "idle" ? "" : pid}</div>`;
    });
    g += "</div><div class='note'>CPU timeline (Gantt): which process runs each tick</div>";
    el.appendChild(h("div", null, "<h3 style='font-size:14px;margin:10px 0 4px'>CPU schedule</h3>" + g));
    // state grid
    const scol = {new: "#2b303c", ready: "#5aa9ff", running: "#7ad1a8",
                  waiting: "#ffb86b", done: "#3a2030"};
    let html = "<h3 style='font-size:14px;margin:12px 0 4px'>Process states</h3>" +
      "<table class='pipe'><tr><th class=l>t</th>";
    d.pids.forEach(p => html += `<th>${p}</th>`);
    html += "</tr>";
    d.states.forEach(s => {
      html += `<tr><td class=l>${s.t}</td>`;
      d.pids.forEach(p => {
        const st = s.procs[p];
        html += `<td style="background:${scol[st] || "#222"};font-size:10px">${st ? st[0].toUpperCase() : ""}</td>`;
      });
      html += "</tr>";
    });
    html += "</table>";
    el.appendChild(h("div", {class: "scrollx"}, html));
    el.appendChild(h("div", {class: "note"},
      "States: R=ready, r(running)=green, W=waiting(I/O), D=done. Transitions: " +
      d.transitions.join("; ")));
  }

  // ---- Chapter 8: memory allocation ----
  function memalloc(el, d) {
    el.appendChild(kv([["policy", d.policy], ["memory size", d.size],
      ["free total", d.free_total], ["free holes", d.holes],
      ["largest hole", d.largest_hole]]));
    el.appendChild(h("h3", {style: "font-size:14px;margin:10px 0 4px"},
      "Final memory map"));
    el.appendChild(memBar(d.final, d.size));
    let html = "<table><tr><th class=l>step</th><th class=l>action</th>" +
      "<th class=l>result</th></tr>";
    d.log.forEach(s => {
      html += `<tr><td class=l>${s.step}</td><td class=l>${esc(s.action)}</td>` +
        `<td class=l>${esc(s.result)}</td></tr>`;
    });
    html += "</table>";
    el.appendChild(h("details", null,
      "<summary>Allocation log</summary>" + html));
  }
  function memBar(segs, size) {
    let html = "<div class='membar'>";
    segs.forEach(s => {
      const w = (100 * s.size / size).toFixed(1);
      const cls = s.free ? "free" : "used";
      const label = s.free ? `free ${s.size}` : `#${s.id} (${s.size})`;
      html += `<div class="mseg ${cls}" style="width:${w}%" title="start ${s.start}, size ${s.size}">${label}</div>`;
    });
    html += "</div>";
    return h("div", null, html);
  }

  // ---- Chapter 8: paging ----
  function paging(el, d) {
    el.appendChild(kv([["policy", d.policy.toUpperCase()], ["frames", d.frames],
      ["page faults", d.faults], ["hits", d.hits],
      ["fault rate", d.fault_rate + "%"]]));
    let html = "<table class='pipe'><tr><th class=l>reference</th>";
    d.steps.forEach(s => html += `<th class="${s.hit ? "" : "pf"}">${s.ref}</th>`);
    html += "</tr>";
    for (let f = 0; f < d.frames; f++) {
      html += `<tr><td class=l>frame ${f}</td>`;
      d.steps.forEach(s => {
        const v = s.frames[f];
        html += `<td>${v === undefined ? "" : v}</td>`;
      });
      html += "</tr>";
    }
    html += "<tr><td class=l>fault?</td>";
    d.steps.forEach(s => html += `<td class="${s.hit ? "hit" : "miss"}">${s.hit ? "·" : "F"}</td>`);
    html += "</tr></table>";
    el.appendChild(h("div", {class: "scrollx"}, html));
    el.appendChild(h("div", {class: "note"},
      "F = page fault; columns in red are faults. OPT is the theoretical minimum."));
  }

  // ---- proc experiments ----
  function renderProc(id, el, data) {
    el.innerHTML = "";
    if (extraProc[id]) return extraProc[id](el, data.data || {}, data);
    if (id === "ch11_matmul") {
      el.appendChild(h("p", {class: "note"}, "Real measurements on this machine:"));
      el.appendChild(h("pre", null, (data.rows || []).join("\n") || data.log));
    } else {
      el.appendChild(h("pre", null, data.log || data.stdout || ""));
    }
  }

  // ---- client experiments ----
  function renderClient(id, el) {
    el.innerHTML = "";
    if (id === "ch2_logic") logicModel(el);
  }

  function logicModel(el) {
    el.appendChild(h("p", {class: "note"},
      "Illustrative logic model (the real hardware is the VHDL and gates.c)."));
    const box = h("div");
    box.innerHTML = `
      <h3 style="font-size:14px">Two-input gates</h3>
      <label>a <input type="checkbox" id="lg-a"></label>
      <label style="margin-left:12px">b <input type="checkbox" id="lg-b"></label>
      <div id="lg-out" class="kv" style="margin-top:8px"></div>
      <h3 style="font-size:14px;margin-top:16px">Hack ALU (x, y, control bits)</h3>
      <div class="params">
        <div class="field"><label>x</label><input type="number" id="alu-x" value="5"></div>
        <div class="field"><label>y</label><input type="number" id="alu-y" value="3"></div>
      </div>
      <div id="alu-ctrl"></div>
      <div id="alu-out" class="kv" style="margin-top:8px"></div>`;
    el.appendChild(box);

    const ctrl = box.querySelector("#alu-ctrl");
    ["zx", "nx", "zy", "ny", "f", "no"].forEach(c => {
      const l = document.createElement("label");
      l.style.marginRight = "12px";
      l.innerHTML = `${c} <input type="checkbox" id="alu-${c}">`;
      ctrl.appendChild(l);
    });

    function gates() {
      const a = box.querySelector("#lg-a").checked ? 1 : 0;
      const b = box.querySelector("#lg-b").checked ? 1 : 0;
      box.querySelector("#lg-out").innerHTML =
        [["NAND", 1 - (a & b)], ["AND", a & b], ["OR", a | b],
         ["XOR", a ^ b], ["NOR", 1 - (a | b)], ["NOT a", 1 - a]]
        .map(([n, v]) => `<div>${n}: <b>${v}</b></div>`).join("");
    }
    function alu() {
      const toW = v => ((v % 65536) + 65536) % 65536;   // 16-bit wrap
      let x = toW(parseInt(box.querySelector("#alu-x").value || "0", 10));
      let y = toW(parseInt(box.querySelector("#alu-y").value || "0", 10));
      const g = c => box.querySelector("#alu-" + c).checked;
      if (g("zx")) x = 0; if (g("nx")) x = toW(~x);
      if (g("zy")) y = 0; if (g("ny")) y = toW(~y);
      let out = g("f") ? toW(x + y) : (x & y);
      if (g("no")) out = toW(~out);
      const signed = out >= 32768 ? out - 65536 : out;
      box.querySelector("#alu-out").innerHTML =
        `<div>out: <b>${signed}</b></div><div>unsigned: <b>${out}</b></div>` +
        `<div>zr: <b>${out === 0 ? 1 : 0}</b></div><div>ng: <b>${out >= 32768 ? 1 : 0}</b></div>`;
    }
    box.querySelectorAll("input").forEach(i => { i.onchange = () => { gates(); alu(); }; i.oninput = alu; });
    gates(); alu();
  }

  // ---- tiny canvas charting ----
  function chart(el, w, h2) {
    const dpr = window.devicePixelRatio || 1;
    const c = document.createElement("canvas");
    c.style.width = w + "px"; c.style.height = h2 + "px"; c.style.maxWidth = "100%";
    c.width = w * dpr; c.height = h2 * dpr;
    c._dpr = dpr; c._w = w; c._h = h2;
    el.appendChild(c);
    return c;
  }
  function lineChart(c, data, opt) {
    const ctx = c.getContext("2d"); ctx.save(); ctx.scale(c._dpr, c._dpr);
    const W = c._w, H = c._h, m = {l: 50, r: 16, t: 12, b: 40};
    ctx.clearRect(0, 0, W, H);
    const X = x => m.l + (x - opt.xmin) / (opt.xmax - opt.xmin) * (W - m.l - m.r);
    const Y = y => H - m.b - (y - opt.ymin) / (opt.ymax - opt.ymin) * (H - m.t - m.b);
    // axes
    ctx.strokeStyle = "#2b303c"; ctx.fillStyle = "#9aa3b2"; ctx.font = "11px monospace";
    ctx.beginPath(); ctx.moveTo(m.l, m.t); ctx.lineTo(m.l, H - m.b); ctx.lineTo(W - m.r, H - m.b); ctx.stroke();
    (opt.xticks || [{v: opt.xmin, label: opt.xmin}, {v: opt.xmax, label: opt.xmax}]).forEach(t => {
      ctx.fillText(t.label, X(t.v) - 6, H - m.b + 14);
    });
    ctx.fillText(opt.ylabel, 4, m.t + 2);
    ctx.fillText(opt.xlabel, W - m.r - ctx.measureText(opt.xlabel).width, H - 6);
    // ceiling
    if (opt.hline) {
      ctx.strokeStyle = "#ffb86b"; ctx.setLineDash([4, 4]); ctx.beginPath();
      ctx.moveTo(m.l, Y(opt.hline)); ctx.lineTo(W - m.r, Y(opt.hline)); ctx.stroke(); ctx.setLineDash([]);
    }
    // line
    ctx.strokeStyle = "#5aa9ff"; ctx.lineWidth = 2; ctx.beginPath();
    data.forEach((p, i) => { const x = X(p.x), y = Y(p.y); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
    ctx.stroke();
    // marker points with labels (flip label left when it would overflow)
    (opt.points || []).forEach((p, i) => {
      const px = X(p.x), py = Y(p.y);
      ctx.fillStyle = "#7ad1a8"; ctx.beginPath(); ctx.arc(px, py, 4, 0, 7); ctx.fill();
      ctx.fillStyle = "#cdd3de";
      const tw = ctx.measureText(p.label).width;
      const lx = (px + 6 + tw > W - m.r) ? px - 6 - tw : px + 6;
      const dy = (i % 2 ? 12 : -6);     // stagger to reduce label overlap
      ctx.fillText(p.label, lx, py + dy);
    });
    ctx.restore();
  }

  return {render, renderProc, renderClient, register, registerProc,
          chart, lineChart, table, kv, h, esc};
})();
