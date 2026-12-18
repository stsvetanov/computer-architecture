# Screenshot & GIF capture

Reusable [Playwright](https://playwright.dev/) scripts that capture the **real**
rendered web interface for the repository's documentation. All images in
[`docs/images`](../images) and GIFs in [`docs/gifs`](../gifs) are produced by
these scripts — no mock-ups.

## What it produces

- `capture.js` → one PNG per experiment (plus `hero.png` and an error-state
  shot) in `docs/images/`.
- `gifs.js` → short animated GIFs (linked diagram/code/waveform views, waveform exploration, CPU stepping, cache
  simulation, the Chapter 9 labs) in `docs/gifs/`, encoded with `gifenc` (no ffmpeg/ImageMagick
  needed).

## Requirements

- Node.js 18+ and npm.
- The web interface running and reachable (default `http://localhost:8099`).

The dependencies (`playwright`, `pngjs`, `gifenc`) are installed locally into
`docs/capture/node_modules/` (git-ignored); they are **not** needed to run the
web interface itself.

## How to regenerate

```bash
# 1. start the web server (from the repository root), on port 8099:
CA_WEB_PORT=8099 make web            # or: python3 web/server.py --port 8099

# 2. in another terminal, install deps once and run the capture:
cd docs/capture
npm install
npx playwright install chromium      # downloads a headless browser (~130 MB)
npm run shots                        # -> docs/images/*.png
npm run gifs                         # -> docs/gifs/*.gif
```

To regenerate only some assets, name them:
`node capture.js hero ch2_waveform` or `node gifs.js linked cpu`.
`node gifs.js ch9` records all Chapter 9 GIFs (or name one, e.g.
`node gifs.js ch9-wormhole-deadlock`). The Chapter 9 screenshots are cropped
to the animated part of the page (`clip` in `capture.js`).

Point the scripts at a different server with the `CA_WEB_URL` environment
variable, e.g. `CA_WEB_URL=http://localhost:8000 npm run shots`.

## Notes for Windows + WSL

If the web server runs inside WSL and Node/Playwright are installed on Windows,
Playwright can reach the server at `http://localhost:8099` thanks to WSL 2's
localhost forwarding — run `npm run shots` from a Windows terminal in this
folder. This is how the committed assets were generated.

## Files

| File | Purpose |
|------|---------|
| `lib.js` | shared helpers: open the app, select an experiment, set parameters, run |
| `capture.js` | per-experiment screenshots |
| `gifs.js` | frame-based animated GIFs |
| `package.json` | dependency list and `npm run` scripts |
