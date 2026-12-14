// capture.js - take real screenshots of every experiment in the CA web UI.
//
//   node capture.js          (server must be running; see docs/capture/README.md)
//
// Writes PNGs to docs/images/.
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const L = require("./lib");

// Each experiment, with the parameters to set and any post-run interaction.
const SHOTS = [
  {id: "ch2_waveform", params: {tb: "tb_alu"}},
  {id: "ch2_logic", client: true, before: async (p) => {
      await p.evaluate(() => {
        ["lg-a", "lg-b"].forEach((i) => {
          const e = document.getElementById(i); e.checked = true;
          e.dispatchEvent(new Event("change", {bubbles: true}));
        });
      });
    }},
  {id: "ch3_cpu", params: {tb: "tb_add"}, after: async (p) => {
      await p.evaluate(() => {
        const r = document.getElementById("cpu-range");
        r.value = "4"; r.dispatchEvent(new Event("input", {bubbles: true}));
      });
      await p.waitForTimeout(150);
    }},
  {id: "ch3_waveform", params: {tb: "tb_sum"}},
  {id: "ch4_cache", params: {size: 2048, line: 64, ways: 4,
      pattern: "sequential", n: 256}},
  {id: "ch5_datarep", params: {value: 1042284544, width: "32"}},
  {id: "ch8_translate", params: {vaddr: "0x013FF123", scheme: "two-level",
      frame: 66}},
  {id: "ch9_amdahl", params: {p: 0.95, nmax: 128}},
  {id: "ch9_topology", params: {n: 64}},
  {id: "ch11_matmul", params: {n: 256, block: 32}, timeout: 120000},
  {id: "ch11_roofline", params: {peak: 100, bw: 25}},
  {id: "ch13_decode", params: {word: "0x00C68633"}},
];

async function shoot(page, id, file) {
  const el = await page.$("#experiment");
  await el.screenshot({path: path.join(L.IMAGES, file)});
  console.log("  wrote", file);
}

(async () => {
  fs.mkdirSync(L.IMAGES, {recursive: true});
  const browser = await chromium.launch();
  const page = await L.openApp(browser);

  // Hero: full window on the waveform experiment.
  await L.select(page, "ch2_waveform");
  await L.setParams(page, {tb: "tb_alu"});
  await L.run(page);
  await page.screenshot({path: path.join(L.IMAGES, "hero.png")});
  console.log("  wrote hero.png");

  for (const s of SHOTS) {
    console.log("experiment:", s.id);
    await L.select(page, s.id);
    if (s.params) await L.setParams(page, s.params);
    if (s.before) await s.before(page);
    if (!s.client) {
      const st = await L.run(page, s.timeout || 120000);
      if (st.cls.includes("err")) console.log("  WARN status:", st.text);
    } else {
      await page.waitForTimeout(200);
    }
    if (s.after) await s.after(page);
    await shoot(page, s.id, s.id + ".png");
  }

  // One error-handling screenshot: parameter out of range -> HTTP 400.
  console.log("experiment: ch4_cache (error state)");
  await L.select(page, "ch4_cache");
  await L.setParams(page, {size: 2048, line: 64, ways: 4,
    pattern: "random", n: 999999});
  await L.run(page).catch(() => {});
  await shoot(page, "error", "ch4_cache_error.png");

  await browser.close();
  console.log("done.");
})().catch((e) => { console.error(e); process.exit(1); });
