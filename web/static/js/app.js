// app.js - loads the experiment list, builds navigation, runs experiments
// and routes results to the right visualizer.
"use strict";

const App = {
  experiments: [],
  current: null,

  async init() {
    const res = await fetch("api/experiments");
    const data = await res.json();
    this.experiments = data.experiments;
    this.buildNav(data.chapters, data.experiments);
  },

  buildNav(chapters, exps) {
    const nav = document.getElementById("nav");
    nav.innerHTML = "";

    // Tools section (the multi-architecture processor simulator)
    const th = document.createElement("div");
    th.className = "nav-chapter";
    th.textContent = "Processor Lab";
    nav.appendChild(th);
    const simBtn = document.createElement("button");
    simBtn.className = "nav-item";
    simBtn.textContent = "Processor Simulator (multi-arch)";
    simBtn.onclick = () => this.showSimulator(simBtn);
    nav.appendChild(simBtn);

    chapters.forEach(ch => {
      const h = document.createElement("div");
      h.className = "nav-chapter";
      h.textContent = `Ch ${ch.num} · ${ch.title}`;
      nav.appendChild(h);
      exps.filter(e => e.chapter === ch.num).forEach(e => {
        const b = document.createElement("button");
        b.className = "nav-item";
        b.textContent = e.title;
        b.onclick = () => this.select(e, b);
        nav.appendChild(b);
      });
    });
  },

  showSimulator(btn) {
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    if (btn) btn.classList.add("active");
    document.getElementById("welcome").hidden = true;
    document.getElementById("experiment").hidden = true;
    document.getElementById("simulator").hidden = false;
    Sim.show(document.getElementById("simulator"));
  },

  select(exp, btn) {
    if (window.Ch9) Ch9.stopAll();     // stop any running animation
    this.current = exp;
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    if (btn) btn.classList.add("active");
    document.getElementById("welcome").hidden = true;
    document.getElementById("simulator").hidden = true;
    const sec = document.getElementById("experiment");
    sec.hidden = false;

    document.getElementById("exp-title").textContent = exp.title;
    this.buildTags(exp);
    document.getElementById("exp-desc").textContent = exp.description;

    this.buildTheory(exp);
    this.buildParams(exp);
    this.buildPresets(exp);
    this.buildCode(exp);
    document.getElementById("main").classList.toggle("wide", !!exp.hdl);
    this.buildQuestions(exp);
    document.getElementById("result").innerHTML = "";
    document.getElementById("status").textContent = "";
    document.getElementById("log-box").hidden = true;

    const runBtn = document.getElementById("run-btn");
    runBtn.onclick = () => this.run();

    if (exp.kind === "client") {
      runBtn.hidden = true;
      Viz.renderClient(exp.id, document.getElementById("result"));
    } else {
      runBtn.hidden = false;
    }

    // VHDL experiments: the diagram and source views need no simulation, so
    // show them straight away (the waveform appears after Run). The theory
    // moves into the lab's own Theory tab.
    if (exp.hdl) {
      document.getElementById("theory-box").hidden = true;
      const tbSel = document.getElementById("p_tb");
      const showLab = () => HdlLab.show(document.getElementById("result"),
                                        exp, tbSel.value, null);
      tbSel.onchange = () => {
        document.getElementById("status").textContent = "";
        showLab();
      };
      showLab();
    }
  },

  // What kind of evidence the experiment shows. Experiments that declare
  // "evidence" get one tag per kind; the others keep the real/model tag.
  buildTags(exp) {
    const kind = document.getElementById("exp-kind");
    const extra = document.getElementById("exp-evidence");
    extra.innerHTML = "";
    if (exp.evidence && exp.evidence.length) {
      kind.hidden = true;
      exp.evidence.forEach(ev => {
        const t = document.createElement("span");
        t.className = "tag ev-" + ev;
        t.textContent = App.EVIDENCE[ev][0];
        t.title = App.EVIDENCE[ev][1];
        extra.appendChild(t);
      });
      return;
    }
    kind.hidden = false;
    const isModel = /\(model\)/.test(exp.title) || exp.kind === "client";
    kind.textContent = isModel ? "model" : "real";
    kind.className = "tag " + (isModel ? "model" : "real");
  },

  EVIDENCE: {
    measured: ["measured", "Actual hardware measurements on this machine"],
    simulation: ["simulation", "A functional simulation: exact for its model, not a measurement"],
    analytical: ["analytical model", "Formulas with stated assumptions, not a measurement"],
    illustration: ["illustration", "An illustrative architectural visualisation with simplified assumptions"],
  },

  // Preset buttons fill the parameter form (and run it).
  buildPresets(exp) {
    const box = document.getElementById("presets");
    box.innerHTML = "";
    box.hidden = !(exp.presets && exp.presets.length);
    if (box.hidden) return;
    const lab = document.createElement("span");
    lab.className = "presets-label";
    lab.textContent = "Scenarios:";
    box.appendChild(lab);
    exp.presets.forEach(p => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "preset";
      b.textContent = p.label;
      b.onclick = () => { this.applyParams(p.params); this.run(); };
      box.appendChild(b);
    });
  },

  applyParams(params) {
    for (const [k, v] of Object.entries(params || {})) {
      const el = document.getElementById("p_" + k);
      if (!el) continue;
      if (el.type === "checkbox") el.checked = !!v;
      else el.value = String(v);
    }
  },

  // The repository source files behind the experiment, loaded on demand.
  buildCode(exp) {
    const box = document.getElementById("code-box");
    const body = document.getElementById("code-body");
    body.innerHTML = "";
    box.open = false;
    box.hidden = !(exp.code && exp.code.length);
    if (box.hidden) return;
    let loaded = false;
    box.ontoggle = async () => {
      if (!box.open || loaded) return;
      loaded = true;
      body.textContent = "Loading…";
      try {
        const res = await fetch("api/code/" + exp.id);
        const data = await res.json();
        body.innerHTML = "";
        const tabs = document.createElement("div");
        tabs.className = "code-tabs";
        const pre = document.createElement("pre");
        pre.className = "code-view";
        data.files.forEach((f, i) => {
          const t = document.createElement("button");
          t.type = "button";
          t.className = "code-tab" + (i ? "" : " active");
          t.textContent = f.path;
          t.onclick = () => {
            tabs.querySelectorAll(".code-tab").forEach(x => x.classList.remove("active"));
            t.classList.add("active");
            pre.textContent = f.text == null ? "(file not found)" : f.text;
          };
          tabs.appendChild(t);
        });
        body.appendChild(tabs);
        body.appendChild(pre);
        pre.textContent = data.files.length ? data.files[0].text : "";
      } catch (e) {
        body.textContent = "Could not load the source: " + e.message;
        loaded = false;
      }
    };
  },

  buildParams(exp) {
    const form = document.getElementById("params");
    form.innerHTML = "";
    (exp.params || []).forEach(p => {
      const wrap = document.createElement("div");
      wrap.className = "field" + (p.wide ? " wide" : "");
      const lab = document.createElement("label");
      lab.textContent = p.label || p.name;
      lab.htmlFor = "p_" + p.name;
      wrap.appendChild(lab);
      let input;
      if (p.type === "enum") {
        input = document.createElement("select");
        p.choices.forEach(c => {
          const o = document.createElement("option");
          o.value = c; o.textContent = c;
          if (String(c) === String(p.default)) o.selected = true;
          input.appendChild(o);
        });
      } else if (p.type === "bool") {
        input = document.createElement("input");
        input.type = "checkbox";
        input.checked = !!p.default;
      } else {
        input = document.createElement("input");
        input.type = (p.type === "hex" || p.type === "str") ? "text" : "number";
        if (p.type === "float") input.step = "any";
        if (p.default !== undefined) input.value = p.default;
      }
      input.id = "p_" + p.name;
      input.dataset.ptype = p.type;
      input.dataset.pname = p.name;
      wrap.appendChild(input);
      form.appendChild(wrap);
    });
  },

  buildTheory(exp) {
    const box = document.getElementById("theory-box");
    const t = exp.theory || {};
    if (!t.objectives && !t.background) { box.hidden = true; return; }
    box.hidden = false;
    document.getElementById("theory-body").innerHTML = this.theoryHtml(exp);
  },

  theoryHtml(exp) {
    const t = exp.theory || {};
    const esc = s => String(s == null ? "" : s)
      .replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
    let html = "";
    if (t.objectives) html += "<h4>Learning objectives</h4><ul>" +
      t.objectives.map(o => `<li>${esc(o)}</li>`).join("") + "</ul>";
    if (t.background) html += `<h4>Background</h4><p>${esc(t.background)}</p>`;
    if (t.structure) html += `<h4>How the device is built</h4><p>${esc(t.structure)}</p>`;
    if (t.propagation) html += `<h4>How signals propagate</h4><p>${esc(t.propagation)}</p>`;
    if (t.hdl_map) html += `<h4>How the HDL maps to the diagram</h4><p>${esc(t.hdl_map)}</p>`;
    if (t.waveform_link) html += `<h4>How the waveform reflects the internal behaviour</h4><p>${esc(t.waveform_link)}</p>`;
    (t.extra || []).forEach(([hd, p]) => {
      html += `<h4>${esc(hd)}</h4><p>${esc(p)}</p>`;
    });
    if (t.observe) html += `<h4>What to observe</h4><p>${esc(t.observe)}</p>`;
    if (t.interpret) html += `<h4>Interpreting the results</h4><p>${esc(t.interpret)}</p>`;
    if (t.references) html += "<h4>References</h4><ul>" +
      t.references.map(r => `<li>${esc(r)}</li>`).join("") + "</ul>";
    return html;
  },

  buildQuestions(exp) {
    const ol = document.getElementById("questions");
    ol.innerHTML = "";
    (exp.questions || []).forEach(q => {
      const li = document.createElement("li");
      li.textContent = q;
      ol.appendChild(li);
    });
    document.getElementById("questions-box").hidden = !(exp.questions || []).length;
  },

  collectParams() {
    const params = {};
    document.querySelectorAll("#params [data-pname]").forEach(el => {
      const name = el.dataset.pname, t = el.dataset.ptype;
      if (t === "bool") params[name] = el.checked;
      else params[name] = el.value;
    });
    return params;
  },

  async run() {
    const exp = this.current;
    const status = document.getElementById("status");
    const runBtn = document.getElementById("run-btn");
    const result = document.getElementById("result");
    runBtn.disabled = true;
    status.className = "status";
    status.textContent = "Running…";
    try {
      const res = await fetch("api/run/" + exp.id, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(this.collectParams()),
      });
      const data = await res.json();
      if (!res.ok || data.ok === false) {
        status.className = "status err";
        status.textContent = "Error: " + (data.error || "run failed");
        if (data.log) this.showLog(data.log);
        return;
      }
      status.className = "status ok";
      status.textContent = data.duration ? `done in ${data.duration}s` : "done";
      this.route(exp, data, result);
      if (data.log) this.showLog(data.log);
    } catch (e) {
      status.className = "status err";
      status.textContent = "Error: " + e.message;
    } finally {
      runBtn.disabled = false;
    }
  },

  route(exp, data, el) {
    el.innerHTML = "";
    if (exp.hdl) {
      HdlLab.show(el, exp, data.tb, data);
    } else if (exp.kind === "vcd") {
      if (!data.vcd) { el.textContent = "No waveform produced."; return; }
      WaveViewer.render(el, data.vcd);
    } else if (exp.kind === "cpu") {
      CpuView.render(el, data.trace);
    } else if (exp.kind === "json") {
      Viz.render(exp.id, el, data.data);
    } else if (exp.kind === "proc") {
      Viz.renderProc(exp.id, el, data);
    }
  },

  showLog(text) {
    const box = document.getElementById("log-box");
    box.hidden = false;
    document.getElementById("log").textContent = text;
  },
};

window.App = App;   // expose for the browser console and automation
window.addEventListener("DOMContentLoaded", () => App.init());
