// wave.js - draw a parsed VCD as an interactive waveform (the GTKWave
// replacement). Pure canvas, no libraries.
//
// Other views can link to it (see hdl.js):
//   render(el, vcd, {onSelect(signal), onCursor(time)})  callbacks
//   highlight(ids, ensureVisible)   mark rows (and add them if asked)
//   setCursor(t) / cursor() / valueOf(id) / refresh()
"use strict";

const WaveViewer = (() => {
  const ROW_H = 30, LABEL_W = 170, PAD_TOP = 24, AXIS_H = 22;
  let S = null;  // state
  let listening = false;   // window-level listeners are installed once

  function valueAt(changes, t) {
    // last change with time <= t (binary search)
    let lo = 0, hi = changes.length - 1, best = null;
    if (!changes.length) return null;
    if (t < changes[0][0]) return null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (changes[mid][0] <= t) { best = changes[mid][1]; lo = mid + 1; }
      else hi = mid - 1;
    }
    return best;
  }

  function fmt(bits, radix) {
    if (bits == null) return "";
    if (/[xz]/i.test(bits)) return "x";
    if (bits.length === 1) return bits;
    if (radix === "bin") return bits;
    const n = parseInt(bits, 2);
    if (radix === "hex") return "0x" + n.toString(16).toUpperCase();
    return String(n); // dec
  }

  function timeLabel(t, fs) {
    // convert ticks to a readable time using the timescale
    const totalFs = t * fs;
    const units = [["s", 1e15], ["ms", 1e12], ["us", 1e9], ["ns", 1e6],
                   ["ps", 1e3], ["fs", 1]];
    for (const [u, scale] of units) {
      if (totalFs >= scale) return (totalFs / scale).toFixed(2) + " " + u;
    }
    return totalFs + " fs";
  }

  function defaultSelection(signals) {
    // one per name, prefer the shortest hierarchy path; cap the count
    const byName = new Map();
    signals.forEach(s => {
      const cur = byName.get(s.name);
      if (!cur || s.path.length < cur.path.length) byName.set(s.name, s);
    });
    return Array.from(byName.values()).slice(0, 14).map(s => s.id);
  }

  function render(container, vcd, opts) {
    S = {
      opts: opts || {},
      hl: new Set(),
      vcd,
      changes: vcd.changes,
      sigById: new Map(vcd.signals.map(s => [s.id, s])),
      selected: defaultSelection(vcd.signals),
      radix: "hex",
      t0: 0, t1: Math.max(1, vcd.end_time),
      cursor: null,
      drag: null,
    };
    container.innerHTML = "";

    // toolbar
    const tb = el("div", "wave-toolbar");
    tb.innerHTML =
      `<label>Radix: <select id="wv-radix">
         <option value="bin">binary</option>
         <option value="dec">decimal</option>
         <option value="hex" selected>hex</option></select></label>
       <button type="button" id="wv-in">Zoom +</button>
       <button type="button" id="wv-out">Zoom −</button>
       <button type="button" id="wv-fit">Fit</button>
       <span class="note">wheel = zoom, drag = pan, click = time cursor${
         S.opts.onSelect ? " + select signal" : ""}</span>`;
    container.appendChild(tb);

    // signal picker
    const pick = el("div", "signal-pick");
    vcd.signals.forEach(s => {
      const id = "wv-sig-" + s.id;
      const lab = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox"; cb.value = s.id;
      cb.checked = S.selected.includes(s.id);
      cb.dataset.sig = s.id;
      cb.onchange = () => {
        if (cb.checked) S.selected.push(s.id);
        else S.selected = S.selected.filter(x => x !== s.id);
        resize(); draw();
      };
      lab.appendChild(cb);
      const w = s.width > 1 ? `[${s.width - 1}:0]` : "";
      lab.appendChild(document.createTextNode(
        ` ${s.path ? s.path + "/" : ""}${s.name}${w}${s.truncated ? " ⚠" : ""}`));
      pick.appendChild(lab);
    });
    container.appendChild(pick);

    const wrap = el("div", "wave-wrap");
    const canvas = document.createElement("canvas");
    wrap.appendChild(canvas);
    container.appendChild(wrap);
    const info = el("div", "cursorinfo");
    info.textContent = "Click the waveform to place a time cursor.";
    container.appendChild(info);

    S.canvas = canvas; S.info = info; S.wrap = wrap; S.pick = pick;

    tb.querySelector("#wv-radix").onchange = e => {
      S.radix = e.target.value; draw(); updateInfo();
      if (S.opts.onCursor) S.opts.onCursor(S.cursor);
    };
    tb.querySelector("#wv-in").onclick = () => { zoom(0.6); };
    tb.querySelector("#wv-out").onclick = () => { zoom(1.0 / 0.6); };
    tb.querySelector("#wv-fit").onclick = () => { S.t0 = 0; S.t1 = Math.max(1, vcd.end_time); draw(); };

    canvas.addEventListener("wheel", onWheel, {passive: false});
    canvas.addEventListener("mousedown", onDown);
    canvas.addEventListener("click", onClick);
    if (!listening) {
      listening = true;
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
      window.addEventListener("resize", refresh);
    }

    resize(); draw();
  }

  // ---- linking API ------------------------------------------------------
  function refresh() {
    if (!S || !S.canvas.isConnected || !S.wrap.clientWidth) return;
    resize(); draw();
  }

  function highlight(ids, ensureVisible) {
    if (!S) return;
    S.hl = new Set(ids.filter(id => S.sigById.has(id)));
    if (ensureVisible) {
      S.hl.forEach(id => {
        if (S.selected.includes(id)) return;
        S.selected.push(id);
        const cb = S.pick.querySelector(`input[data-sig="${CSS.escape(id)}"]`);
        if (cb) cb.checked = true;
      });
    }
    refresh();
  }

  function setCursor(t) {
    if (!S) return;
    S.cursor = t;
    if (t != null && (t < S.t0 || t > S.t1)) {     // keep the cursor in view
      const span = S.t1 - S.t0;
      S.t0 = Math.max(0, t - span / 2); S.t1 = S.t0 + span;
    }
    refresh(); updateInfo();
  }

  function cursor() { return S ? S.cursor : null; }

  function valueOf(id) {           // formatted value at the cursor, or null
    if (!S || S.cursor == null || !S.changes[id]) return null;
    return fmt(valueAt(S.changes[id], S.cursor), S.radix);
  }

  function el(tag, cls) { const e = document.createElement(tag); e.className = cls; return e; }

  function resize() {
    const dpr = window.devicePixelRatio || 1;
    const cssW = S.wrap.clientWidth || 800;
    const rows = Math.max(1, S.selected.length);
    const cssH = PAD_TOP + rows * ROW_H + AXIS_H;
    S.canvas.style.height = cssH + "px";
    S.canvas.width = Math.floor(cssW * dpr);
    S.canvas.height = Math.floor(cssH * dpr);
    S.dpr = dpr; S.cssW = cssW; S.cssH = cssH;
  }

  function xOf(t) {
    const waveW = S.cssW - LABEL_W - 10;
    return LABEL_W + (t - S.t0) / (S.t1 - S.t0) * waveW;
  }
  function tOf(x) {
    const waveW = S.cssW - LABEL_W - 10;
    return S.t0 + (x - LABEL_W) / waveW * (S.t1 - S.t0);
  }

  function zoom(factor, centerT) {
    const c = centerT == null ? (S.t0 + S.t1) / 2 : centerT;
    const span = (S.t1 - S.t0) * factor;
    S.t0 = Math.max(0, c - span / 2);
    S.t1 = Math.min(S.vcd.end_time || c + span, c + span / 2);
    if (S.t1 <= S.t0) S.t1 = S.t0 + 1;
    draw();
  }

  function onWheel(e) {
    e.preventDefault();
    zoom(e.deltaY > 0 ? 1.0 / 0.85 : 0.85, tOf(e.offsetX));
  }
  function onDown(e) { S.drag = {x: e.clientX, t0: S.t0, t1: S.t1, moved: false}; }
  function onMove(e) {
    if (!S.drag) return;
    const dx = e.clientX - S.drag.x;
    if (Math.abs(dx) > 2) S.drag.moved = true;
    const waveW = S.cssW - LABEL_W - 10;
    const dt = dx / waveW * (S.drag.t1 - S.drag.t0);
    S.t0 = Math.max(0, S.drag.t0 - dt);
    S.t1 = S.t0 + (S.drag.t1 - S.drag.t0);
    draw();
  }
  function onUp() { S.drag = null; }
  function onClick(e) {
    if (S.drag && S.drag.moved) return;
    const rect = S.canvas.getBoundingClientRect();
    const x = e.clientX - rect.left, y = e.clientY - rect.top;
    const row = Math.floor((y - PAD_TOP) / ROW_H);
    const sig = S.sigById.get(S.selected[row]);
    if (x >= LABEL_W) {                   // in the plot: move the time cursor
      S.cursor = tOf(x);
      if (S.opts.onCursor) S.opts.onCursor(S.cursor);
    }
    if (sig && S.opts.onSelect) {         // on a row: select that signal
      S.hl = new Set([sig.id]);
      S.opts.onSelect(sig);
    }
    draw(); updateInfo();
  }

  function updateInfo() {
    if (S.cursor == null) return;
    const parts = [`t = ${timeLabel(Math.round(S.cursor), S.vcd.timescale_fs)}`];
    S.selected.forEach(id => {
      const s = S.sigById.get(id);
      const v = fmt(valueAt(S.changes[id], S.cursor), S.radix);
      parts.push(`${s.name}=${v}`);
    });
    S.info.textContent = parts.join("   ");
  }

  function draw() {
    const ctx = S.canvas.getContext("2d");
    ctx.save();
    ctx.scale(S.dpr, S.dpr);
    ctx.clearRect(0, 0, S.cssW, S.cssH);
    ctx.font = "12px ui-monospace, monospace";
    ctx.textBaseline = "middle";

    // row backgrounds + labels
    S.selected.forEach((id, i) => {
      const y = PAD_TOP + i * ROW_H;
      if (i % 2) { ctx.fillStyle = "#12151c"; ctx.fillRect(0, y, S.cssW, ROW_H); }
      const s = S.sigById.get(id);
      const marked = S.hl.has(id);
      if (marked) {
        ctx.fillStyle = "rgba(255,184,107,.16)"; ctx.fillRect(0, y, S.cssW, ROW_H);
        ctx.fillStyle = "#ffb86b"; ctx.fillRect(0, y, 3, ROW_H);
      }
      ctx.fillStyle = marked ? "#ffb86b" : "#9aa3b2";
      const w = s.width > 1 ? `[${s.width - 1}:0]` : "";
      ctx.fillText(trunc(s.name + w, 22), 8, y + ROW_H / 2);
    });

    // vertical gridlines + axis
    drawAxis(ctx);

    // signals
    S.selected.forEach((id, i) => {
      const s = S.sigById.get(id);
      const y = PAD_TOP + i * ROW_H;
      if (s.width === 1) drawDigital(ctx, id, y);
      else drawBus(ctx, id, y, s);
    });

    // cursor
    if (S.cursor != null) {
      const x = xOf(S.cursor);
      if (x >= LABEL_W && x <= S.cssW) {
        ctx.strokeStyle = "#ffb86b"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, PAD_TOP - 6); ctx.lineTo(x, S.cssH - AXIS_H); ctx.stroke();
      }
    }
    ctx.restore();
  }

  function trunc(s, n) { return s.length > n ? s.slice(0, n - 1) + "…" : s; }

  function drawAxis(ctx) {
    const yTop = PAD_TOP - 8, yBot = S.cssH - AXIS_H;
    ctx.strokeStyle = "#2b303c"; ctx.fillStyle = "#6b7585"; ctx.lineWidth = 1;
    const ticks = 8;
    for (let k = 0; k <= ticks; k++) {
      const t = S.t0 + (S.t1 - S.t0) * k / ticks;
      const x = xOf(t);
      ctx.beginPath(); ctx.moveTo(x, yTop); ctx.lineTo(x, yBot); ctx.stroke();
      ctx.fillText(timeLabel(Math.round(t), S.vcd.timescale_fs), x + 3, yBot + 10);
    }
  }

  function changesInWindow(id) {
    // return all changes plus a synthetic start value at t0
    const arr = S.changes[id] || [];
    const res = [];
    const startVal = valueAt(arr, S.t0);
    res.push([S.t0, startVal]);
    for (const [t, v] of arr) if (t > S.t0 && t <= S.t1) res.push([t, v]);
    res.push([S.t1, res[res.length - 1][1]]);
    return res;
  }

  function drawDigital(ctx, id, y) {
    const hi = y + 6, lo = y + ROW_H - 6;
    const seg = changesInWindow(id);
    ctx.strokeStyle = "#7ad1a8"; ctx.lineWidth = 1.5;
    ctx.beginPath();
    let prevY = null;
    for (let i = 0; i < seg.length - 1; i++) {
      const v = seg[i][1];
      const x1 = xOf(seg[i][0]), x2 = xOf(seg[i + 1][0]);
      let yv;
      if (v === "1") yv = hi; else if (v === "0") yv = lo; else yv = (hi + lo) / 2;
      if (prevY !== null && prevY !== yv) { ctx.moveTo(x1, prevY); ctx.lineTo(x1, yv); }
      ctx.moveTo(x1, yv); ctx.lineTo(x2, yv);
      prevY = yv;
    }
    ctx.stroke();
  }

  function drawBus(ctx, id, y, s) {
    const top = y + 5, bot = y + ROW_H - 5, mid = (top + bot) / 2;
    const seg = changesInWindow(id);
    ctx.lineWidth = 1.3;
    for (let i = 0; i < seg.length - 1; i++) {
      const v = seg[i][1];
      const x1 = xOf(seg[i][0]), x2 = xOf(seg[i + 1][0]);
      const isX = v == null || /[xz]/i.test(v);
      ctx.strokeStyle = isX ? "#ff6b6b" : "#5aa9ff";
      // box edges
      ctx.beginPath();
      ctx.moveTo(x1 + 3, top); ctx.lineTo(x2 - 3, top);
      ctx.moveTo(x1 + 3, bot); ctx.lineTo(x2 - 3, bot);
      // crossing at transition
      ctx.moveTo(x1, mid); ctx.lineTo(x1 + 3, top);
      ctx.moveTo(x1, mid); ctx.lineTo(x1 + 3, bot);
      ctx.moveTo(x2 - 3, top); ctx.lineTo(x2, mid);
      ctx.moveTo(x2 - 3, bot); ctx.lineTo(x2, mid);
      ctx.stroke();
      // value label if room
      const label = fmt(v, S.radix);
      if (x2 - x1 > 34) {
        ctx.fillStyle = "#cdd3de";
        ctx.save(); ctx.beginPath();
        ctx.rect(x1 + 3, top, Math.max(0, x2 - x1 - 6), bot - top); ctx.clip();
        ctx.fillText(label, x1 + 6, mid);
        ctx.restore();
      }
    }
  }

  return {render, refresh, highlight, setCursor, cursor, valueOf};
})();
