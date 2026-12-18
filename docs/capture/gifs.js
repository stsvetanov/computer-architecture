// gifs.js - record short animated GIFs of interactive features.
//
//   node gifs.js             (server must be running)
//   node gifs.js linked cpu  only the named GIFs
//                            (linked, waveform, cpu, cache, simulator,
//                             ch9 = all Chapter 9 GIFs, or one by its name)
//
// Captures viewport frames with Playwright and encodes them to GIF with gifenc
// (pure JS; no ffmpeg/ImageMagick needed). Writes to docs/gifs/.
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const {PNG} = require("pngjs");
const {GIFEncoder, quantize, applyPalette} = require("gifenc");
const L = require("./lib");

function encodeGif(frames, outPath, delay) {
  const gif = GIFEncoder();
  let w = 0, h = 0;
  for (const buf of frames) {
    const png = PNG.sync.read(buf);
    w = png.width; h = png.height;
    const rgba = new Uint8Array(png.data.buffer, png.data.byteOffset,
                                png.data.length);
    const palette = quantize(rgba, 256);
    const index = applyPalette(rgba, palette);
    gif.writeFrame(index, w, h, {palette, delay});
  }
  gif.finish();
  fs.writeFileSync(outPath, Buffer.from(gif.bytes()));
  const kb = (fs.statSync(outPath).size / 1024).toFixed(0);
  console.log(`  wrote ${path.basename(outPath)} (${w}x${h}, ${frames.length} frames, ${kb} KB)`);
}

const snap = (page) => page.screenshot();
const scrollTo = (page, sel) =>
  page.$eval(sel, (el) => el.scrollIntoView({block: "center"})).catch(() => {});

async function waveformGif(page) {
  console.log("gif: waveform");
  await L.select(page, "ch2_waveform");
  await L.setParams(page, {tb: "tb_alu"});
  await L.run(page);
  await L.tab(page, "wave");
  await scrollTo(page, ".wave-wrap");
  const frames = [];
  frames.push(await snap(page));                       // initial (hex)
  await page.selectOption("#wv-radix", "dec"); await page.waitForTimeout(200);
  frames.push(await snap(page));                       // decimal
  await page.selectOption("#wv-radix", "bin"); await page.waitForTimeout(200);
  frames.push(await snap(page));                       // binary
  await page.selectOption("#wv-radix", "hex"); await page.waitForTimeout(150);
  await page.click("#wv-in"); await page.click("#wv-in"); await page.waitForTimeout(200);
  frames.push(await snap(page));                       // zoomed in
  const box = await (await page.$(".wave-wrap canvas")).boundingBox();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height / 2, {steps: 8});
  await page.mouse.up(); await page.waitForTimeout(200);
  frames.push(await snap(page));                       // panned
  await page.mouse.click(box.x + box.width * 0.5, box.y + box.height / 2);
  await page.waitForTimeout(200);
  frames.push(await snap(page));                       // time cursor placed
  encodeGif(frames, path.join(L.GIFS, "waveform.gif"), 1100);
}

// Diagram <-> HDL code <-> waveform: open the ALU, select a wire, move the
// time cursor, then look inside the CPU.
async function linkedGif(page) {
  console.log("gif: linked views");
  await page.setViewportSize({width: 1560, height: 900});
  await L.select(page, "ch2_waveform");
  await L.setParams(page, {tb: "tb_alu"});
  await L.run(page);
  await scrollTo(page, ".lab-tabs");
  await page.$eval(".lab", (el) => el.scrollIntoView());
  const frames = [];
  const shot = async () => { await page.waitForTimeout(200); frames.push(await snap(page)); };
  const top = () => page.$eval(".lab", (el) => el.scrollIntoView());
  await shot();                                        // testbench level
  await page.click('.dg-node[data-node="dut"] .title'); await shot();   // block selected
  await L.drill(page, "dut"); await top(); await shot();                // inside the ALU
  await L.clickWire(page, "x2"); await top(); await shot();             // wire -> code + waveform
  await L.clickWire(page, "fres"); await top(); await shot();
  for (const f of [0.15, 0.4, 0.65, 0.9]) { await L.setCursor(page, f); await top(); await shot(); }
  await page.click('.dg-node[data-node="=zr"] .title'); await top(); await shot();   // block -> code
  encodeGif(frames, path.join(L.GIFS, "linked.gif"), 1500);
  await page.setViewportSize({width: 1120, height: 720});
}

async function cpuGif(page) {
  console.log("gif: cpu");
  await page.setViewportSize({width: 1560, height: 900});
  await L.select(page, "ch3_cpu");
  await L.setParams(page, {tb: "tb_add"});
  await L.run(page);
  await L.drill(page, "dut", "cpu");       // the datapath shows each step's values
  await page.$eval(".lab-panels", (el) => el.scrollIntoView());
  const frames = [];
  for (let step = 0; step <= 6; step++) {
    await page.evaluate((s) => {
      const r = document.getElementById("cpu-range");
      r.value = String(s); r.dispatchEvent(new Event("input", {bubbles: true}));
    }, step);
    await page.waitForTimeout(150);
    frames.push(await snap(page));
  }
  encodeGif(frames, path.join(L.GIFS, "cpu-step.gif"), 1100);
  await page.setViewportSize({width: 1120, height: 720});
}

async function cacheGif(page) {
  console.log("gif: cache");
  await L.select(page, "ch4_cache");
  const frames = [];
  for (const pattern of ["sequential", "stride-line", "loop", "random"]) {
    await L.setParams(page, {size: 2048, line: 64, ways: 4, pattern, n: 256});
    await L.run(page);
    await scrollTo(page, ".result");
    await page.waitForTimeout(150);
    frames.push(await snap(page));
  }
  encodeGif(frames, path.join(L.GIFS, "cache.gif"), 1400);
}

async function simGif(page) {
  console.log("gif: simulator (architecture switching)");
  await page.setViewportSize({width: 1200, height: 860});
  await page.evaluate(() => App.showSimulator(null));
  await page.waitForSelector("#sim-arch");
  const waitRun = () => page.waitForFunction(() => {
    const s = document.getElementById("sim-status");
    return s && !/Running/.test(s.textContent);
  }, {timeout: 30000});
  const frames = [];
  // RISC-V
  await page.selectOption("#sim-arch", "riscv"); await page.waitForTimeout(400);
  await page.click("#sim-run"); await waitRun(); await page.waitForTimeout(250);
  frames.push(await snap(page));
  await page.click("#sim-inext"); await page.click("#sim-inext");
  await page.waitForTimeout(150); frames.push(await snap(page));
  // Mic-1
  await page.selectOption("#sim-arch", "mic1"); await page.waitForTimeout(500);
  frames.push(await snap(page));
  await page.click("#sim-run"); await waitRun(); await page.waitForTimeout(250);
  for (let i = 0; i < 4; i++) { await page.click("#sim-unext"); await page.waitForTimeout(160); }
  frames.push(await snap(page));
  // TeachSim
  await page.selectOption("#sim-arch", "teachsim"); await page.waitForTimeout(500);
  await page.click("#sim-run"); await waitRun(); await page.waitForTimeout(250);
  await page.click("#sim-inext"); await page.click("#sim-inext");
  await page.waitForTimeout(150); frames.push(await snap(page));
  encodeGif(frames, path.join(L.GIFS, "simulator.gif"), 1300);
}

// ---- Chapter 9: step a lab's player through its frames ----
async function playerGif(page, {id, params, clip, frames, name, delay, setup}) {
  console.log("gif:", name);
  await page.setViewportSize({width: 1360, height: 900});
  await L.select(page, id);
  await L.setParams(page, params);
  await L.run(page, 180000);
  if (setup) await setup(page);
  const shots = [];
  for (const f of frames) {
    await L.setFrame(page, f);
    await page.waitForTimeout(120);
    shots.push(await page.screenshot({fullPage: true, clip: await L.clipOf(page, clip)}));
  }
  encodeGif(shots, path.join(L.GIFS, name + ".gif"), delay || 700);
  await page.setViewportSize({width: 1120, height: 720});
}

const range = (a, b) => Array.from({length: b - a + 1}, (_, i) => a + i);

const CH9_GIFS = [
  {name: "ch9-wormhole-deadlock", id: "ch9_wormhole", delay: 900,
   params: {w: 4, h: 4, pattern: "cycle", npackets: 4, length: 4, buf: 2, vcs: 1,
            routing: "xy-yx", vc_policy: "any"},
   clip: [".player", ".c9-row"], frames: [...range(0, 5), 5, 5]},
  {name: "ch9-wormhole-hol", id: "ch9_wormhole", delay: 500,
   params: {w: 4, h: 3, pattern: "hol", length: 4, buf: 2, vcs: 1, routing: "xy", vc_policy: "any"},
   clip: [".player", ".c9-row"], frames: range(0, 22)},
  {name: "ch9-false-sharing", id: "ch9_false_sharing", delay: 650,
   params: {threads: 2, iters: 2000000, rounds: 3},
   clip: [".c9-section@3"], frames: range(0, 11)},
  {name: "ch9-mesi", id: "ch9_mesi", delay: 1400, params: {},
   clip: [".player", ".c9-row"], frames: range(0, 3)},
  {name: "ch9-simt", id: "ch9_simt", delay: 250,
   params: {kernel: "image", rows: 16, cols: 24, sms: 3},
   clip: [".player", ".c9-row"], frames: range(0, 30).map((i) => i / 30)},
  {name: "ch9-hpc-htc", id: "ch9_hpc_htc", delay: 250, params: {},
   clip: [".player", ".c9-row"], frames: range(0, 24).map((i) => i / 24)},
];

(async () => {
  fs.mkdirSync(L.GIFS, {recursive: true});
  const browser = await chromium.launch();
  const page = await L.openApp(browser, {width: 1120, height: 720}, 1);
  if (L.wanted("linked")) await linkedGif(page);
  if (L.wanted("waveform")) await waveformGif(page);
  if (L.wanted("cpu")) await cpuGif(page);
  if (L.wanted("cache")) await cacheGif(page);
  if (L.wanted("simulator")) await simGif(page);
  for (const g of CH9_GIFS) if (L.wanted(g.name) || L.wanted("ch9")) await playerGif(page, g);
  await browser.close();
  console.log("done.");
})().catch((e) => { console.error(e); process.exit(1); });
