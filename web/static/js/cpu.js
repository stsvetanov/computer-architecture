// cpu.js - step through a recorded Hack CPU execution trace.
"use strict";

const CpuView = (() => {
  let steps = [], idx = 0, root = null, onStep = null;

  // onStepCb(step, index) is called whenever the shown cycle changes, so
  // other views (waveform cursor, diagram) can follow.
  function render(container, trace, onStepCb) {
    onStep = onStepCb || null;
    steps = (trace && trace.steps) || [];
    idx = 0;
    container.innerHTML = "";
    root = container;
    if (!steps.length) {
      container.textContent = "No CPU trace was produced.";
      return;
    }

    const bar = document.createElement("div");
    bar.className = "stepbar";
    bar.innerHTML =
      `<button type="button" id="cpu-prev">◀ Prev</button>
       <input type="range" id="cpu-range" min="0" max="${steps.length - 1}" value="0">
       <button type="button" id="cpu-next">Next ▶</button>
       <span id="cpu-cyc" class="status"></span>`;
    container.appendChild(bar);

    if (trace.truncated) {
      const n = document.createElement("div");
      n.className = "note";
      n.textContent = `Showing the first ${steps.length} of ${trace.num_edges} clock cycles.`;
      container.appendChild(n);
    }

    const grid = document.createElement("div");
    grid.className = "cpu-grid"; grid.id = "cpu-grid";
    container.appendChild(grid);

    const memWrap = document.createElement("div");
    memWrap.id = "cpu-mem";
    container.appendChild(memWrap);

    bar.querySelector("#cpu-prev").onclick = () => go(idx - 1);
    bar.querySelector("#cpu-next").onclick = () => go(idx + 1);
    bar.querySelector("#cpu-range").oninput = e => go(parseInt(e.target.value, 10));

    show();
  }

  function go(i, quiet) {
    if (!steps.length) return;
    idx = Math.max(0, Math.min(steps.length - 1, i));
    root.querySelector("#cpu-range").value = idx;
    show();
    if (onStep && !quiet) onStep(steps[idx], idx);
  }

  function cell(label, val, changed) {
    return `<div class="cpu-cell${changed ? " changed" : ""}">
      <div class="label">${label}</div><div class="val">${val}</div></div>`;
  }

  function show() {
    const s = steps[idx], p = idx > 0 ? steps[idx - 1] : {};
    root.querySelector("#cpu-cyc").textContent =
      `cycle ${s.cycle} / ${steps.length - 1}`;

    const instrBits = s.instruction || "";
    const grid = root.querySelector("#cpu-grid");
    grid.innerHTML =
      cell("PC", s.pc, s.pc !== p.pc) +
      cell("Instruction", `${s.asm}<br><span style="font-size:11px;color:#6b7585">${instrBits}</span>`, s.instruction !== p.instruction) +
      cell("A register", s.A, s.A !== p.A) +
      cell("D register", s.D, s.D !== p.D) +
      cell("ALU out", s.alu_out, s.alu_out !== p.alu_out) +
      cell("Memory bus", s.writeM ? `write ${s.outM} → [${s.addressM}]` : "(no write)", s.writeM !== p.writeM || s.outM !== p.outM);

    const flags = document.createElement("div");
    flags.className = "flags";
    flags.innerHTML =
      "Control: " +
      flag("C-instr", s.is_c) + flag("load A", s.load_a) +
      flag("load D", s.load_d) + flag("writeM", s.writeM) +
      flag("jump", s.jump);
    grid.appendChild(flags);

    // memory
    const mem = s.mem || {};
    const keys = Object.keys(mem).map(Number).sort((a, b) => a - b);
    let html = "<h3 style='font-size:14px;margin:14px 0 4px'>Data memory (written so far)</h3>";
    if (!keys.length) html += "<div class='note'>nothing written yet</div>";
    else {
      html += "<table><tr><th>address</th><th>value</th></tr>";
      keys.forEach(k => {
        const changed = !p.mem || p.mem[k] !== mem[k];
        html += `<tr><td>RAM[${k}]</td><td${changed ? " style='color:#7ad1a8'" : ""}>${mem[k]}</td></tr>`;
      });
      html += "</table>";
    }
    root.querySelector("#cpu-mem").innerHTML = html;
  }

  function flag(name, on) {
    return `<span class="${on ? "on" : ""}">${name}</span>`;
  }

  return {render, go};
})();
