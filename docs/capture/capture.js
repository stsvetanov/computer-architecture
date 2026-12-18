// capture.js - take real screenshots of every experiment in the CA web UI.
//
//   node capture.js          (server must be running; see docs/capture/README.md)
//   node capture.js hero ch2_waveform     only the named images
//
// Writes PNGs to docs/images/.
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const L = require("./lib");

// Each experiment, with the parameters to set and any post-run interaction.
const SHOTS = [
  // inside the ALU: the wire 'fres' selected in diagram, code and waveform
  {id: "ch2_waveform", params: {tb: "tb_alu"}, after: async (p) => {
      await L.drill(p, "dut");
      await L.setCursor(p, 0.55);
      await L.clickWire(p, "fres");
    }},
  {id: "ch2_logic", client: true, before: async (p) => {
      await p.evaluate(() => {
        ["lg-a", "lg-b"].forEach((i) => {
          const e = document.getElementById(i); e.checked = true;
          e.dispatchEvent(new Event("change", {bubbles: true}));
        });
      });
    }},
  {id: "ch3_cpu", params: {tb: "tb_add"}, after: async (p) => {
      await L.drill(p, "dut", "cpu");     // the diagram shows this step's values
      await p.evaluate(() => {
        const r = document.getElementById("cpu-range");
        r.value = "4"; r.dispatchEvent(new Event("input", {bubbles: true}));
      });
      await p.waitForTimeout(150);
    }},
  // the CPU datapath with the jump decision selected
  {id: "ch3_waveform", params: {tb: "tb_sum"}, after: async (p) => {
      await L.drill(p, "dut", "cpu");
      await L.setCursor(p, 0.4);
      await L.clickWire(p, "jump");
      await L.tab(p, "diagram");
    }},
  {id: "ch4_cache", params: {size: 2048, line: 64, ways: 4,
      pattern: "sequential", n: 256}},
  {id: "ch5_datarep", params: {value: 1042284544, width: "32"}},
  {id: "ch8_translate", params: {vaddr: "0x013FF123", scheme: "two-level",
      frame: 66}},
  {id: "ch9_amdahl", params: {p: 0.95, nmax: 128}},
  {id: "ch9_topology", params: {n: 64}},
  // Chapter 9 laboratories: cropped to the interesting part of the result
  {id: "ch9_mesi", file: "ch9_mesi.png", after: async (p) => L.setFrame(p, 2),
    clip: ["#exp-title", ".c9-row"]},
  {id: "ch9_false_sharing", params: {threads: 4, iters: 20000000}, timeout: 180000,
    clip: [".c9-section", ".c9-bars"]},
  {id: "ch9_false_sharing", file: "ch9_false_sharing_mesi.png",
    params: {threads: 4, iters: 2000000},
    after: async (p) => L.setFrame(p, 9),
    clip: [".c9-section@3"]},
  {id: "ch9_simd", params: {mode: "measure", kernel: "add", type: "f32", n: 16384, iters: 5000},
    timeout: 180000, clip: [".c9-cpu", ".c9-bars"]},
  {id: "ch9_simd", file: "ch9_simd_lanes.png", params: {mode: "simulate", type: "i16"},
    after: async (p) => {
      await p.click('button.c9-tab[data-b="256"]');
      await L.setFrame(p, 6);
    }, clip: [".c9-tabs", ".c9-lanes"]},
  {id: "ch9_simt", params: {kernel: "image", rows: 16, cols: 24, sms: 3},
    after: async (p) => {
      await L.setFrame(p, 0.3);
      await p.click(".gcell2:nth-child(30)");
    }, clip: [".player", ".c9-row", ".c9-info"]},
  {id: "ch9_wormhole", params: {w: 4, h: 4, pattern: "cycle", npackets: 4, length: 4, buf: 2,
      vcs: 1, routing: "xy-yx", vc_policy: "any"},
    after: async (p) => L.setFrame(p, "last"), clip: [".c9-alert", ".c9-row"]},
  {id: "ch9_hpc_htc", after: async (p) => L.setFrame(p, 0.35),
    clip: [".player", ".c9-row", ".c9-section@1"]},
  {id: "ch11_matmul", params: {n: 256, block: 32}, timeout: 120000},
  {id: "ch11_roofline", params: {peak: 100, bw: 25}},
  {id: "ch13_decode", params: {word: "0x00C68633"}},
  {id: "ch3_pipeline", params: {program: "raw", forwarding: true}},
  {id: "ch7_procstates", params: {quantum: 2}},
  {id: "ch8_memalloc", params: {policy: "best"}},
  {id: "ch8_paging", params: {refs: "7 0 1 2 0 3 0 4 2 3 0 3 2", frames: 3, policy: "lru"}},
];

async function shoot(page, id, file, clip) {
  if (clip) {
    await page.screenshot({path: path.join(L.IMAGES, file), fullPage: true,
                           clip: await L.clipOf(page, clip)});
  } else {
    const el = await page.$("#experiment");
    await el.screenshot({path: path.join(L.IMAGES, file)});
  }
  console.log("  wrote", file);
}

async function simShot(page, arch, file, micro) {
  await page.evaluate(() => App.showSimulator(null));
  await page.waitForSelector("#sim-arch");
  await page.selectOption("#sim-arch", arch);
  await page.waitForTimeout(500);
  await page.click("#sim-run");
  await page.waitForFunction(() => {
    const s = document.getElementById("sim-status");
    return s && !/Running/.test(s.textContent);
  }, {timeout: 30000});
  await page.waitForTimeout(300);
  for (let i = 0; i < (micro ? 6 : 2); i++) {
    await page.click(micro ? "#sim-unext" : "#sim-inext");
    await page.waitForTimeout(120);
  }
  await page.screenshot({path: path.join(L.IMAGES, file)});
  console.log("  wrote", file);
}

(async () => {
  fs.mkdirSync(L.IMAGES, {recursive: true});
  const browser = await chromium.launch();
  const page = await L.openApp(browser);

  // Hero: the linked diagram / HDL code / waveform view of the ALU.
  if (L.wanted("hero")) {
    await page.setViewportSize({width: 1600, height: 1010});
    await L.select(page, "ch2_waveform");
    await L.setParams(page, {tb: "tb_alu"});
    await L.run(page);
    await L.drill(page, "dut");
    await L.setCursor(page, 0.55);
    await L.clickWire(page, "fres");
    await page.$eval(".lab", (el) => el.scrollIntoView());
    await page.waitForTimeout(200);
    await page.screenshot({path: path.join(L.IMAGES, "hero.png")});
    console.log("  wrote hero.png");
    await page.setViewportSize({width: 1360, height: 940});
  }

  for (const s of SHOTS) {
    if (!L.wanted(s.id) && !(s.file && L.wanted(s.file.replace(".png", "")))) continue;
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
    await shoot(page, s.id, s.file || s.id + ".png", s.clip);
  }

  if (process.argv.length > 2) { await browser.close(); console.log("done."); return; }

  // One error-handling screenshot: parameter out of range -> HTTP 400.
  console.log("experiment: ch4_cache (error state)");
  await L.select(page, "ch4_cache");
  await L.setParams(page, {size: 2048, line: 64, ways: 4,
    pattern: "random", n: 999999});
  await L.run(page).catch(() => {});
  await shoot(page, "error", "ch4_cache_error.png");

  // ---- the multi-architecture processor simulator ----
  await simShot(page, "mic1", "sim_mic1.png", true);
  await simShot(page, "riscv", "sim_riscv.png", false);
  await simShot(page, "teachsim", "sim_teachsim.png", false);
  // comparison table (screenshot the compare output, not the hidden #experiment)
  await page.click("#sim-compare");
  await page.waitForFunction(() => document.querySelector("#sim-compare-out table"),
    {timeout: 30000});
  await page.waitForTimeout(400);
  await (await page.$("#sim-compare-out")).screenshot(
    {path: path.join(L.IMAGES, "sim_compare.png")});
  console.log("  wrote sim_compare.png");

  await browser.close();
  console.log("done.");
})().catch((e) => { console.error(e); process.exit(1); });
