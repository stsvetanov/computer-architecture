// gifs.js - record short animated GIFs of interactive features.
//
//   node gifs.js             (server must be running)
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

async function cpuGif(page) {
  console.log("gif: cpu");
  await L.select(page, "ch3_cpu");
  await L.setParams(page, {tb: "tb_add"});
  await L.run(page);
  await scrollTo(page, "#cpu-grid");
  const frames = [];
  for (let step = 0; step <= 6; step++) {
    await page.evaluate((s) => {
      const r = document.getElementById("cpu-range");
      r.value = String(s); r.dispatchEvent(new Event("input", {bubbles: true}));
    }, step);
    await page.waitForTimeout(150);
    frames.push(await snap(page));
  }
  encodeGif(frames, path.join(L.GIFS, "cpu-step.gif"), 900);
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

(async () => {
  fs.mkdirSync(L.GIFS, {recursive: true});
  const browser = await chromium.launch();
  const page = await L.openApp(browser, {width: 1120, height: 720}, 1);
  await waveformGif(page);
  await cpuGif(page);
  await cacheGif(page);
  await simGif(page);
  await browser.close();
  console.log("done.");
})().catch((e) => { console.error(e); process.exit(1); });
