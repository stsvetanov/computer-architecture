// lib.js - shared helpers for driving the CA web interface with Playwright.
"use strict";
const path = require("path");

const BASE = process.env.CA_WEB_URL || "http://localhost:8099";
const IMAGES = path.resolve(__dirname, "..", "images");
const GIFS = path.resolve(__dirname, "..", "gifs");

async function openApp(browser, viewport, dsf) {
  const ctx = await browser.newContext({
    viewport: viewport || {width: 1360, height: 940},
    deviceScaleFactor: dsf || 2,
  });
  const page = await ctx.newPage();
  await page.goto(BASE, {waitUntil: "networkidle"});
  // wait until the experiment list has loaded and nav is built
  await page.waitForFunction(
    () => typeof App !== "undefined" && App.experiments &&
          App.experiments.length > 0,
    {timeout: 15000});
  return page;
}

async function select(page, id) {
  await page.evaluate((id) => {
    const e = App.experiments.find((x) => x.id === id);
    App.select(e, null);
  }, id);
  await page.waitForTimeout(150);
}

async function setParams(page, params) {
  if (!params) return;
  await page.evaluate((params) => {
    for (const [k, v] of Object.entries(params)) {
      const el = document.getElementById("p_" + k);
      if (!el) continue;
      if (el.type === "checkbox") el.checked = !!v;
      else el.value = String(v);
      el.dispatchEvent(new Event("change", {bubbles: true}));
      el.dispatchEvent(new Event("input", {bubbles: true}));
    }
  }, params);
}

// Click Run and wait until the status stops saying "Running…".
async function run(page, timeout = 120000) {
  await page.click("#run-btn");
  await page.waitForFunction(() => {
    const s = document.getElementById("status");
    return s && s.textContent && !/Running/.test(s.textContent);
  }, {timeout});
  await page.waitForTimeout(250); // let canvases/charts settle
  return page.evaluate(() => {
    const s = document.getElementById("status");
    return {text: s.textContent, cls: s.className};
  });
}

// ---- linked Waveform / Diagram / HDL Code views (Chapters 2-3) ----

// Open sub-blocks of the diagram one after the other, e.g. drill(page, "dut", "cpu").
async function drill(page, ...ids) {
  // the lab remembers where you were: start from the testbench level
  const root = page.locator("button.lab-crumb").first();
  if (await root.count()) { await root.click(); await page.waitForTimeout(200); }
  for (const id of ids) {
    await page.dblclick(`.dg-node[data-node="${id}"] .title`);
    await page.waitForTimeout(200);
  }
}

// Click the middle of a wire in the diagram (selects that signal everywhere).
async function clickWire(page, net) {
  const pt = await page.evaluate((net) => {
    const p = document.querySelector(`.dg-edge[data-net="${net}"] path.wire`);
    p.scrollIntoView({block: "center", inline: "center"});
    const q = p.getPointAtLength(p.getTotalLength() / 2), m = p.getScreenCTM();
    return {x: q.x * m.a + m.e, y: q.y * m.d + m.f};
  }, net);
  await page.mouse.click(pt.x, pt.y);
  await page.waitForTimeout(200);
  // show the diagram from its left edge (the inputs) again
  await page.$$eval(".dg-wrap", (l) => l.forEach((w) => { w.scrollLeft = 0; }));
}

// Place the waveform's time cursor at a fraction (0..1) of the plotted width.
async function setCursor(page, fraction) {
  const c = page.locator(".wave-wrap canvas");
  await c.scrollIntoViewIfNeeded();
  const b = await c.boundingBox();
  await page.mouse.click(b.x + 170 + (b.width - 170) * fraction, b.y + 12);
  await page.waitForTimeout(200);
}

const tab = (page, id) => page.click(`.lab-tab[data-tab="${id}"]`);

// ---- Chapter 9 players (Reset / Back / Play / Step / slider) ----

// Move the k-th player's slider to a frame (a fraction 0..1, or "last").
async function setFrame(page, where, k = 0) {
  await page.evaluate(([where, k]) => {
    const r = document.querySelectorAll(".player input[type=range]")[k];
    const max = +r.max;
    r.value = String(where === "last" ? max : where <= 1 ? Math.round(where * max) : where);
    r.dispatchEvent(new Event("input", {bubbles: true}));
  }, [where, k]);
  await page.waitForTimeout(150);
}

// The page rectangle that encloses the first match (or "sel@n": the n-th) of every selector
// (for cropped screenshots: page.screenshot({clip, fullPage: true})).
async function clipOf(page, selectors, pad = 8) {
  return page.evaluate(([sels, pad]) => {
    let x0 = 1e9, y0 = 1e9, x1 = 0, y1 = 0;
    for (const s of sels) {
      const [sel, n] = s.split("@");          // "selector@2" = its third match
      const e = document.querySelectorAll(sel)[+(n || 0)];
      if (!e) continue;
      const r = e.getBoundingClientRect();
      x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top);
      x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom);
    }
    return {x: Math.max(0, x0 - pad + scrollX), y: Math.max(0, y0 - pad + scrollY),
            width: x1 - x0 + 2 * pad, height: y1 - y0 + 2 * pad};
  }, [selectors, pad]);
}

// Names given on the command line select what to (re)generate; none = all.
const wanted = (name) => process.argv.length <= 2 || process.argv.slice(2).includes(name);

module.exports = {BASE, IMAGES, GIFS, openApp, select, setParams, run,
                  drill, clickWire, setCursor, tab, wanted, setFrame, clipOf};
