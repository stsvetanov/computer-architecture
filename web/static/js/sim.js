// sim.js - the multi-architecture processor simulator UI.
// Loads architecture metadata, assembles+runs a program on the server (which
// returns a full trace of snapshots), and steps through them client-side with
// register / memory / stack / flags / console / datapath visualisation.
"use strict";

const Sim = (() => {
  let built = false;
  let S = {
    archId: null, meta: null, snaps: [], idx: 0, timer: null,
  };

  function h(tag, attrs, html) {
    const e = document.createElement(tag);
    if (attrs) for (const k in attrs) {
      if (k === "class") e.className = attrs[k];
      else e.setAttribute(k, attrs[k]);
    }
    if (html != null) e.innerHTML = html;
    return e;
  }

  async function show(container) {
    if (built) return;
    built = true;
    container.innerHTML = `
      <div class="exp-head">
        <h2>Processor Simulator</h2>
        <span id="sim-kind" class="tag"></span>
      </div>
      <p class="desc">Run and step through programs on several processor
      architectures through one interface. Choose an architecture, load or edit
      a program, then run, single-step, or (for the Mic-1) step one
      microinstruction at a time.</p>

      <div class="sim-top">
        <label>Architecture
          <select id="sim-arch"></select>
        </label>
        <span id="sim-tagline" class="note"></span>
      </div>

      <div class="sim-layout">
        <div class="sim-left">
          <details id="sim-theory" class="theory"><summary>Theory &amp; learning objectives</summary>
            <div id="sim-theory-body"></div></details>

          <div class="sim-prog-head">
            <label>Example
              <select id="sim-example"></select>
            </label>
            <button type="button" id="sim-load">Load</button>
            <span id="sim-editnote" class="note"></span>
          </div>
          <textarea id="sim-code" class="sim-code" spellcheck="false"></textarea>

          <div class="sim-controls">
            <button type="button" id="sim-run">Assemble &amp; Run</button>
            <button type="button" id="sim-reset">Reset</button>
            <button type="button" id="sim-iback">◀ Instr</button>
            <button type="button" id="sim-inext">Instr ▶</button>
            <button type="button" id="sim-uback" class="micro">◀ µ</button>
            <button type="button" id="sim-unext" class="micro">µ ▶</button>
            <button type="button" id="sim-play">▶ Run</button>
            <label class="spd">Speed <input type="range" id="sim-speed" min="1" max="60" value="20"></label>
          </div>
          <div id="sim-status" class="status"></div>
          <button type="button" id="sim-compare" class="cmp-btn">⇄ Compare this task across architectures</button>
          <div id="sim-compare-out"></div>

          <label class="sim-inlabel">Input (for IN / ecall read):
            <input type="text" id="sim-stdin" placeholder="e.g. 5 7"></label>

          <div id="sim-listing" class="sim-listing"></div>
        </div>

        <div class="sim-right">
          <div id="sim-note" class="sim-note"></div>
          <div id="sim-datapath"></div>
          <div class="sim-panels">
            <div id="sim-regs" class="sim-panel"></div>
            <div id="sim-side"></div>
          </div>
          <div id="sim-console-box" class="sim-panel" hidden>
            <h3>Console</h3><pre id="sim-console"></pre></div>
        </div>
      </div>

      <details class="questions"><summary>Instruction reference &amp; addressing modes</summary>
        <div id="sim-isa"></div></details>`;

    const list = await (await fetch("api/arch/list")).json();
    const sel = container.querySelector("#sim-arch");
    list.architectures.forEach(a => {
      const o = h("option"); o.value = a.id; o.textContent = a.name;
      sel.appendChild(o);
    });
    sel.onchange = () => loadArch(sel.value);

    container.querySelector("#sim-load").onclick = loadExample;
    container.querySelector("#sim-run").onclick = run;
    container.querySelector("#sim-reset").onclick = () => goto(0);
    container.querySelector("#sim-inext").onclick = () => stepInstr(1);
    container.querySelector("#sim-iback").onclick = () => stepInstr(-1);
    container.querySelector("#sim-unext").onclick = () => goto(S.idx + 1);
    container.querySelector("#sim-uback").onclick = () => goto(S.idx - 1);
    container.querySelector("#sim-play").onclick = togglePlay;
    container.querySelector("#sim-compare").onclick = compareTask;

    await loadArch(list.architectures[0].id);
  }

  const _metaCache = {};
  async function meta(id) {
    if (!_metaCache[id]) _metaCache[id] = await (await fetch("api/arch/" + id)).json();
    return _metaCache[id];
  }

  async function runSource(id, source, stdin) {
    return (await (await fetch("api/arch/" + id + "/run", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({source, stdin: stdin || ""}),
    })).json());
  }

  function headlineResult(id, steps) {
    const last = steps[steps.length - 1];
    if (last.console) return last.console;
    if (id === "mic1") return "TOS=" + last.regs.TOS;
    if (id === "teachsim") return "R01=" + last.regs.R01;
    if (id === "riscv") return "a0=" + last.regs.a0;
    if (id === "hack") {
      const keys = Object.keys(last.mem || {});
      return keys.length ? keys[0] + "=" + last.mem[keys[0]] : "-";
    }
    return "-";
  }

  async function compareTask() {
    const curEx = S.meta.examples.find(e => e.id === q("#sim-example").value);
    const tag = (curEx && curEx.tags && curEx.tags[0]) || null;
    const out = q("#sim-compare-out");
    if (!tag) { out.innerHTML = "<div class='note'>This example has no shared task tag.</div>"; return; }
    out.innerHTML = "<div class='note'>Running on all architectures…</div>";
    const order = ["mic1", "hack", "teachsim", "riscv"];
    const rows = [];
    for (const id of order) {
      const m = await meta(id);
      const ex = m.examples.find(e => e.tags && e.tags.includes(tag));
      if (!ex) continue;
      const r = await runSource(id, ex.source, "5");
      if (!r.ok) continue;
      const steps = r.steps;
      const instrs = m.supports_micro
        ? steps.filter(s => s.extra && s.extra.at_main1).length
        : steps.length;
      const regWrites = steps.reduce((a, s) => a + (s.changed ? s.changed.length : 0), 0);
      const memAcc = steps.filter(s => s.touched != null ||
        (s.mem && Object.keys(s.mem).length && (s.note || "").indexOf("mem") >= 0)).length;
      rows.push({name: m.name, kind: m.kind, prog: ex.name, instrs,
        steps: steps.length, micro: m.supports_micro, regWrites,
        result: headlineResult(id, steps)});
    }
    const krow = {functional: "ISA instructions", micro: "microinstructions",
      vhdl: "clock cycles"};
    let html = `<h3 style="font-size:14px;margin:12px 0 4px">Task: ${esc(tag)}</h3>` +
      "<table><tr><th class=l>architecture</th><th class=l>model</th>" +
      "<th>instructions</th><th>steps</th><th>reg writes</th><th class=l>result</th></tr>";
    rows.forEach(r => {
      html += `<tr><td class=l>${esc(r.name)}</td><td class=l>${krow[r.kind]}</td>` +
        `<td>${r.instrs}</td><td>${r.steps}</td><td>${r.regWrites}</td>` +
        `<td class=l>${esc(r.result)}</td></tr>`;
    });
    html += "</table><p class='note'>Instruction counts are directly comparable " +
      "between the functional ISAs (RISC-V, TeachSim) and roughly to Hack " +
      "clock cycles (one instruction per cycle). The Mic-1 'steps' are " +
      "MICROINSTRUCTIONS - one IJVM instruction takes several - so its step " +
      "count uses a different model and is not directly comparable; its " +
      "'instructions' column counts IJVM instructions instead.</p>";
    out.innerHTML = html;
  }

  async function loadArch(id) {
    stop();
    S.archId = id;
    S.meta = await (await fetch("api/arch/" + id)).json();
    S.snaps = []; S.idx = 0;
    const m = S.meta;
    q("#sim-kind").textContent = {functional: "functional sim",
      micro: "microarchitecture sim", vhdl: "VHDL hardware sim"}[m.kind];
    q("#sim-kind").className = "tag " + (m.kind === "vhdl" ? "real" : "model");
    q("#sim-tagline").textContent = m.tagline;
    q("#sim-arch").value = id;

    // examples
    const ex = q("#sim-example"); ex.innerHTML = "";
    m.examples.forEach(e => {
      const o = h("option"); o.value = e.id; o.textContent = e.name; ex.appendChild(o);
    });
    // editability
    const code = q("#sim-code");
    code.readOnly = !m.editable;
    q("#sim-editnote").textContent = m.editable ? "" :
      "(Hack programs are preset and run in GHDL)";
    // theory + ISA reference
    renderTheory(m.theory);
    renderISA(m);
    // show/hide micro buttons
    document.querySelectorAll(".micro").forEach(b =>
      b.style.display = m.supports_micro ? "" : "none");
    loadExample();
    renderStatic();
  }

  function loadExample() {
    const exId = q("#sim-example").value;
    const e = S.meta.examples.find(x => x.id === exId) || S.meta.examples[0];
    q("#sim-code").value = e.source;
    S.snaps = []; S.idx = 0;
    q("#sim-status").textContent = e.desc || "";
    q("#sim-status").className = "status";
    renderListing([]);
    renderStatic();
  }

  async function run() {
    stop();
    const code = q("#sim-code").value;
    q("#sim-status").textContent = "Running…";
    q("#sim-status").className = "status";
    try {
      const r = await (await fetch("api/arch/" + S.archId + "/run", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({source: code, stdin: q("#sim-stdin").value}),
      })).json();
      if (!r.ok) {
        q("#sim-status").className = "status err";
        q("#sim-status").textContent = "Error: " + (r.error || "run failed");
        return;
      }
      S.snaps = r.steps; S.idx = 0;
      renderListing(code.split("\n"));
      q("#sim-status").className = "status ok";
      q("#sim-status").textContent = `${r.steps.length} steps` +
        (r.truncated ? " (truncated)" : "");
      render();
    } catch (e) {
      q("#sim-status").className = "status err";
      q("#sim-status").textContent = "Error: " + e.message;
    }
  }

  function stepInstr(dir) {
    if (!S.snaps.length) return;
    let i = S.idx;
    if (S.meta.supports_micro) {
      // move to the next/prev IJVM-instruction boundary (at_main1)
      i += dir;
      while (i > 0 && i < S.snaps.length - 1 &&
             !(S.snaps[i].extra && S.snaps[i].extra.at_main1)) i += dir;
    } else {
      i += dir;
    }
    goto(i);
  }

  function goto(i) {
    if (!S.snaps.length) return;
    S.idx = Math.max(0, Math.min(S.snaps.length - 1, i));
    render();
  }

  function togglePlay() {
    if (S.timer) { stop(); return; }
    if (!S.snaps.length) { run().then(() => play()); return; }
    play();
  }
  function play() {
    q("#sim-play").textContent = "⏸ Pause";
    const period = () => 1100 - parseInt(q("#sim-speed").value, 10) * 17;
    const tick = () => {
      if (S.idx >= S.snaps.length - 1) { stop(); return; }
      goto(S.idx + 1);
      S.timer = setTimeout(tick, period());
    };
    S.timer = setTimeout(tick, period());
  }
  function stop() {
    if (S.timer) { clearTimeout(S.timer); S.timer = null; }
    const p = document.getElementById("sim-play");
    if (p) p.textContent = "▶ Run";
  }

  // ---- rendering ----
  function q(sel) { return document.querySelector(sel); }

  function renderTheory(t) {
    if (!t || !t.objectives) { q("#sim-theory").hidden = true; return; }
    q("#sim-theory").hidden = false;
    let html = "";
    if (t.objectives) html += section("Learning objectives",
      "<ul>" + t.objectives.map(o => `<li>${esc(o)}</li>`).join("") + "</ul>");
    if (t.background) html += section("Background", `<p>${esc(t.background)}</p>`);
    if (t.terms) html += section("Key terms", "<dl>" +
      t.terms.map(x => `<dt>${esc(x.term)}</dt><dd>${esc(x.def)}</dd>`).join("") + "</dl>");
    if (t.controls) html += section("Controls", `<p>${esc(t.controls)}</p>`);
    if (t.observe) html += section("What to observe", `<p>${esc(t.observe)}</p>`);
    if (t.interpret) html += section("Interpreting the results",
      `<p>${esc(t.interpret)}</p>`);
    if (t.exercises) html += section("Exercises",
      "<ol>" + t.exercises.map(e => `<li>${esc(e)}</li>`).join("") + "</ol>");
    if (t.references) html += section("References",
      "<ul>" + t.references.map(r => `<li>${esc(r)}</li>`).join("") + "</ul>");
    q("#sim-theory-body").innerHTML = html;
  }
  function section(title, body) {
    return `<h4>${title}</h4>${body}`;
  }

  function renderISA(m) {
    let html = "<h4>Instructions</h4><table><tr><th class=l>mnemonic</th>" +
      "<th class=l>format</th><th class=l>description</th></tr>";
    m.instructions.forEach(i => {
      html += `<tr><td class=l><code>${esc(i.mnemonic)}</code></td>` +
        `<td class=l>${esc(i.format)}</td><td class=l>${esc(i.desc)}</td></tr>`;
    });
    html += "</table><h4>Addressing modes</h4><table><tr><th class=l>mode</th>" +
      "<th class=l>syntax</th><th class=l>description</th></tr>";
    m.addressing_modes.forEach(a => {
      html += `<tr><td class=l>${esc(a.name)}</td><td class=l><code>${esc(a.syntax)}</code></td>` +
        `<td class=l>${esc(a.desc)}</td></tr>`;
    });
    html += "</table>";
    q("#sim-isa").innerHTML = html;
  }

  function renderStatic() {
    // registers at initial (all zero) state until a run exists
    renderRegs(null);
    renderSide(null);
    renderDatapath(null);
    q("#sim-note").textContent = "";
    q("#sim-console-box").hidden = true;
  }

  function render() {
    const s = S.snaps[S.idx];
    if (!s) return;
    renderRegs(s);
    renderSide(s);
    renderDatapath(s);
    renderConsole(s);
    q("#sim-note").innerHTML = `<b>step ${S.idx}${S.meta.supports_micro ?
      " (µ)" : ""}:</b> ${esc(s.text)}` + (s.note ? ` — ${esc(s.note)}` : "") +
      (s.halted ? ' <span class="tag real">halted</span>' : "");
    highlightLine(s);
  }

  function renderRegs(s) {
    const m = S.meta;
    const regs = s ? s.regs : {};
    const changed = s ? s.changed : [];
    const groups = {};
    m.registers.forEach(r => { (groups[r.group] = groups[r.group] || []).push(r); });
    let html = "<h3>Registers</h3>";
    for (const g in groups) {
      html += `<div class="reg-group"><div class="reg-group-h">${g}</div>`;
      groups[g].forEach(r => {
        let v = regs[r.name];
        let disp;
        if (r.text) disp = esc(regs[r.name + "_text"] || "");
        else if (v === undefined) disp = "0";
        else disp = fmtVal(v, r.bits);
        const hi = changed.indexOf(r.name) >= 0 ? " changed" : "";
        html += `<div class="reg${hi}"><span class="rn">${r.name}</span>` +
          `<span class="rv">${disp}</span></div>`;
      });
      html += "</div>";
    }
    q("#sim-regs").innerHTML = html;
  }

  function fmtVal(v, bits) {
    const u = v < 0 ? v + Math.pow(2, bits || 32) : v;
    return `${v} <span class="hx">0x${Math.round(u).toString(16).toUpperCase()}</span>`;
  }

  function renderSide(s) {
    const m = S.meta;
    let html = "";
    if (m.flags && m.flags.length) {
      const f = s ? s.flags : null;
      html += `<div class="sim-panel"><h3>Flags</h3><div class="flags">` +
        m.flags.map(fl => `<span class="${f && f[fl.name] ? "on" : ""}" title="${esc(fl.desc)}">${fl.name}</span>`).join("") +
        `</div></div>`;
    }
    const stack = s ? s.stack : null;
    if (stack || m.id === "teachsim" || m.id === "mic1") {
      html += `<div class="sim-panel"><h3>Stack (top first)</h3>`;
      if (stack && stack.length) {
        html += "<div class='stackview'>" + stack.slice().reverse().map((v, i) =>
          `<div class="scell${i === 0 ? " top" : ""}">${v}${i === 0 ? " ← top" : ""}</div>`).join("") + "</div>";
      } else html += "<div class='note'>empty</div>";
      html += "</div>";
    }
    const mem = s ? s.mem : null;
    if (mem && Object.keys(mem).length) {
      html += `<div class="sim-panel"><h3>Data memory</h3><table><tr><th>addr</th><th>value</th></tr>` +
        Object.keys(mem).map(k => `<tr><td>${esc(k)}</td><td>${mem[k]}</td></tr>`).join("") +
        "</table></div>";
    }
    // Mic-1 locals
    if (s && s.extra && s.extra.locals) {
      html += `<div class="sim-panel"><h3>Local variables</h3><table><tr><th class=l>name</th><th>value</th></tr>` +
        s.extra.locals.map(l => `<tr><td class=l>${esc(l.name)}</td><td>${l.value}</td></tr>`).join("") +
        "</table></div>";
    }
    q("#sim-side").innerHTML = html;
  }

  function renderConsole(s) {
    const c = s && s.console;
    const box = q("#sim-console-box");
    if (c) { box.hidden = false; q("#sim-console").textContent = c; }
    else box.hidden = true;
  }

  function renderDatapath(s) {
    const box = q("#sim-datapath");
    if (!s || !s.extra || S.meta.id !== "mic1") { box.innerHTML = ""; return; }
    const e = s.extra;
    const chip = (label, val, on) =>
      `<div class="dp-box${on ? " active" : ""}"><div class="dp-l">${label}</div>` +
      `<div class="dp-v">${esc(val)}</div></div>`;
    box.innerHTML =
      `<div class="dp"><h3>Mic-1 datapath activity` +
      (e.ijvm ? ` <span class="note">(IJVM: ${esc(e.ijvm)})</span>` : "") + `</h3>` +
      `<div class="dp-flow">` +
      chip("MPC", e.mpc + " → " + e.next_mpc, true) +
      chip("B bus", e.b || "—", !!e.b) +
      chip("ALU (f(H,B))", e.alu || "—", !!e.alu) +
      chip("C bus →", (e.c && e.c.length) ? e.c.join(", ") : "—", e.c && e.c.length) +
      chip("memory", (e.mem && e.mem.length) ? e.mem.join(",") : "—", e.mem && e.mem.length) +
      chip("flags", "N=" + (s.flags.N) + " Z=" + (s.flags.Z), false) +
      `</div>` +
      (e.at_main1 ? `<div class="note">Main1: fetch next byte and dispatch on the opcode in MBR.</div>` : "") +
      `</div>`;
  }

  function renderListing(lines) {
    if (!lines.length) { q("#sim-listing").innerHTML = ""; return; }
    q("#sim-listing").innerHTML = "<h3>Program</h3><ol class='listing'>" +
      lines.map((l, i) => `<li id="sl-${i}"><code>${esc(l) || "&nbsp;"}</code></li>`).join("") +
      "</ol>";
  }
  function highlightLine(s) {
    document.querySelectorAll(".listing li").forEach(li => li.classList.remove("cur"));
    if (s && s.line != null) {
      const li = document.getElementById("sl-" + s.line);
      if (li) { li.classList.add("cur"); li.scrollIntoView({block: "nearest"}); }
    }
  }

  function esc(x) {
    return String(x == null ? "" : x).replace(/[&<>]/g,
      c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
  }

  return {show};
})();
