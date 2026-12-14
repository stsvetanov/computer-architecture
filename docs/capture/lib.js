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

module.exports = {BASE, IMAGES, GIFS, openApp, select, setParams, run};
