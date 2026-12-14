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

  select(exp, btn) {
    this.current = exp;
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    if (btn) btn.classList.add("active");
    document.getElementById("welcome").hidden = true;
    const sec = document.getElementById("experiment");
    sec.hidden = false;

    document.getElementById("exp-title").textContent = exp.title;
    const kind = document.getElementById("exp-kind");
    const isModel = /\(model\)/.test(exp.title) || exp.kind === "client";
    kind.textContent = isModel ? "model" : "real";
    kind.className = "tag " + (isModel ? "model" : "real");
    document.getElementById("exp-desc").textContent = exp.description;

    this.buildParams(exp);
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
  },

  buildParams(exp) {
    const form = document.getElementById("params");
    form.innerHTML = "";
    (exp.params || []).forEach(p => {
      const wrap = document.createElement("div");
      wrap.className = "field";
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
    if (exp.kind === "vcd") {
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
