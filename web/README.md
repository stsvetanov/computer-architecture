# Web interface — browser-based visualization

A lightweight, chapter-organised web front end for the repository's own
simulations and example programs. Its first purpose is to **view VHDL waveforms
in the browser** when you are on a headless machine (WSL, a server, a Raspberry
Pi) and cannot run GTKWave — but it is also a small, extensible platform for
interactive computer-architecture experiments.

It runs the repository's *real* tools (GHDL, the compiled benchmarks, the
chapter Python modules) and visualises their output. Nothing is re-implemented;
results are labelled **real** (an actual simulation/measurement) or **model**
(an illustrative formula).

<p align="center"><img src="../docs/images/hero.png" alt="The web interface: interactive VHDL waveform viewer" width="900"></p>

## What it does

- **VHDL waveforms (Ch 2–3).** Pick a testbench, run it in GHDL, and view the
  VCD in an interactive canvas: digital signals and multi-bit buses, binary/
  decimal/hex radix, zoom, pan, and a time cursor. A GTKWave replacement.
- **Linked diagram, HDL code and waveform (Ch 2–3).** Every VHDL component
  (gates, mux/dmux, adders, ALU, flip-flop, registers, PC, RAM/ROM, the Hack
  CPU and the complete computer) has a block diagram generated from its
  source. Selecting a signal or block in any view highlights it in the others,
  explains what drives it and what it means, and shows its value at the time
  cursor. Double-click a block to open the component inside it.
- **Hack CPU, step by step (Ch 3).** Run a real program and step through the
  recorded trace: program counter, disassembled instruction, A/D registers,
  ALU output, control signals, and data-memory writes.
- **A multi-architecture processor simulator** (RISC-V, TeachSim, Mic-1/IJVM
  and the VHDL Hack CPU) with a common interface, step/micro-step execution, a
  datapath view, example programs and a cross-architecture comparison.
- **Interactive experiments** that reuse the chapter code: cache simulator
  (Ch 4), data representation (Ch 5), address translation (Ch 8), Amdahl's law
  and interconnect topologies (Ch 9), matrix-multiply benchmark and the
  roofline model (Ch 11), and the RISC-V decoder (Ch 13), plus a client-side
  logic/ALU model (Ch 2).
- **Parallel architectures (Ch 9)**: SIMD benchmark with register lanes,
  GPU SIMT, MESI coherence, false sharing (measured + simulated), wormhole
  switching with deadlock detection, and HPC vs HTC. These pages share a
  Reset / Back / Play / Step player (`static/js/parallel.js`) and label every
  result as measured, simulation, analytical model or illustration.
- **Microarchitecture & OS models**: a 5-stage pipeline with hazards and
  forwarding (Ch 3), process states & round-robin scheduling (Ch 7), memory
  allocation & fragmentation and demand paging (Ch 8).
- **Theory panels** on every experiment: learning objectives, background, what
  to observe, how to interpret the results, and references.

## Architecture

```
web/
├── server.py        entry point: Flask if installed, else a stdlib server
├── api.py           HTTP-agnostic request dispatch (shared by both servers)
├── experiments.py   the whitelist of experiments + parameter validation + theory
├── runner.py        safe subprocess execution (timeout + resource limits)
├── vcd.py           VCD waveform parser
├── cputrace.py      builds the Hack CPU step trace from a VCD
├── hdl.py           reads the VHDL sources into a structural model
│                    (entities, ports, signals, instances, assignments)
├── hdl_notes.py     hand-written explanations of the components and signals
├── reuse.py         imports and calls the existing chapter modules
├── osmodels.py      pipeline / scheduler / memory / paging models
├── sim/             the multi-architecture processor simulator
│   ├── base.py      Architecture abstraction + registry + snapshot model
│   ├── riscv.py     RV32I assembler + interpreter
│   ├── teachsim.py  TeachSim register machine
│   ├── mic1.py      Mic-1 microarchitecture running IJVM microcode
│   ├── hack.py      Hack metadata (executed via the VHDL pipeline)
│   └── tests/       automated tests for every architecture
├── tests/           tests for the server backends, the VHDL model and the
│                    Chapter 9 labs (test_parallel.py)
├── requirements.txt Flask (optional)
└── static/          index.html, css/, js/ (wave.js, cpu.js, hdl.js, viz.js,
                     sim.js, parallel.js, app.js)
```

## Multi-architecture processor simulator

The `sim/` package implements a small, modular architecture simulator. Each
architecture (RISC-V RV32I, TeachSim, Mic-1/IJVM, and the VHDL Hack CPU) is an
`Architecture` subclass that exposes metadata (registers, instructions,
addressing modes, example programs, theory, datapath) and, for the functional
ones, an **assembler and interpreter written in Python**. Assembling and running
a program produces a list of immutable *snapshots* (one per step) that the
browser steps through — the server holds no execution state.

- **RISC-V / TeachSim**: one snapshot per instruction (functional simulation).
- **Mic-1**: one snapshot per **microinstruction**, driven by the real IJVM
  microprogram; snapshots are flagged at IJVM-instruction boundaries so you can
  also step one IJVM instruction at a time.
- **Hack**: executed by GHDL (VHDL hardware simulation); the recorded trace is
  converted to the same snapshot format.

**Security:** student programs are **never executed as native code**. Each
architecture has its own parser and interpreter; the API validates the program
length, input length and step limit, and every interpreter is bounded by a
maximum step count. The API endpoints are `/api/arch/list`, `/api/arch/<id>`
(metadata) and `/api/arch/<id>/run`.

Run the automated tests with:

```bash
python3 web/sim/tests/test_sim.py     # the architecture simulators
python3 web/tests/test_server.py      # both server backends (Flask + stdlib)
python3 web/tests/test_hdl.py         # the VHDL structure model and its links
```

## Diagram and HDL code views

The Chapter 2–3 VHDL experiments open in a small laboratory with the tabs
**Linked view**, **Waveform**, **Diagram**, **HDL Code**, **Signals** and
**Theory** (plus **CPU steps** for the step-by-step experiment).

- `hdl.py` parses the subset of VHDL used in this repository (entities, ports,
  signals, direct entity instantiation, concurrent assignments, processes and
  `for ... generate`) and serves the result as `GET /api/hdl`. It is a reader
  for these teaching sources, not a general VHDL front end.
- `static/js/hdl.js` lays the blocks out automatically, left to right in the
  direction of signal flow. Feedback wires run in lanes below the blocks. A
  design that reads better in two rows (the CPU) gives a grid in its
  `"layout"` note.
- The diagram and the waveform are linked by name: GHDL writes each signal to
  the VCD under its instance path (`tb_sum/dut/cpu/a_reg/q`), which is exactly
  the path you follow by opening blocks in the diagram.
- The diagram and the code are linked by line number: every block remembers
  the source lines of its statement.

The descriptions shown in the inspector live in `hdl_notes.py`. When you
change a VHDL file the diagram follows automatically; `test_hdl.py` fails if a
note still refers to a signal or block that no longer exists. A component no
testbench uses (for example `bit_reg`) can be opened from the
**All components…** list; it has no waveform values.

To add an architecture, subclass `Architecture` in a new `sim/<name>.py`, decorate
it with `@register`, and import it in `sim/__init__.py` — the UI and API pick it
up automatically. This is how x86, ARM, AVR or MIPS could be added later.

The backend logic (parsing, running, reuse) is dependency-free; the server is a
thin adapter. **Flask is preferred** (requested, and in `requirements.txt`);
if it is not installed the server falls back to Python's standard-library HTTP
server, so it runs anywhere with zero third-party packages.

## Requirements

- **Python 3** (standard library only for the fallback server).
- **GHDL** for the waveform / CPU experiments (`sudo apt install ghdl`).
- A C compiler (`build-essential`) for the matrix-multiply benchmark.
- **Flask** is optional but recommended:
  `sudo apt install python3-flask`, or in a virtualenv
  `python3 -m venv .venv && . .venv/bin/activate && pip install -r web/requirements.txt`.

The other experiments need only the chapter Python modules that already ship in
the repository.

## Running it

From the repository root:

```bash
make web
```

Then open <http://localhost:8000> in a browser. Stop with Ctrl+C.

Equivalent direct invocation (with options):

```bash
python3 web/server.py --host 127.0.0.1 --port 8000
python3 web/server.py --stdlib          # force the no-dependency server
```

Host and port can also be set via environment variables (used by `make web`):

```bash
make web CA_WEB_PORT=8080
```

The server **binds to 127.0.0.1 (localhost) by default** and does not expose
itself to the network.

## Remote / headless access over SSH

The intended workflow for a server or WSL without a desktop: run the web
interface on the remote host and forward the port to your laptop with SSH.

```bash
# on your laptop:
ssh -L 8000:localhost:8000 user@remote-host
# then, on the remote host:
cd computer-architecture && make web
# finally, open http://localhost:8000 in your laptop's browser
```

All traffic goes through the encrypted SSH tunnel; the server still listens
only on the remote's localhost. This replaces X11-forwarding GTKWave and works
over slow links.

For **WSL 2**, `localhost` is shared with Windows, so after `make web` inside
WSL you can simply open <http://localhost:8000> in your Windows browser — no
forwarding needed.

## Security model

The interface never runs arbitrary commands. Specifically:

- Only the **predefined experiments** in `experiments.py` can be executed.
- Every parameter is **validated** (type, range, or enum) before use; invalid
  input returns HTTP 400 and nothing runs.
- Commands are built as **argv lists and run without a shell** (`shell=False`),
  so there is no shell-metacharacter injection.
- Every run has a **wall-clock timeout** and, on Linux, **CPU-time and memory
  (RLIMIT) limits** applied to the child process.
- Captured output is size-capped; static file serving is confined to
  `web/static` (no path traversal).
- The server binds to localhost by default.

Treat the interface as a local teaching tool. Do not bind it to a public
interface; use SSH forwarding for remote access.

## Using the interface

1. Choose an experiment from the chapter list on the left.
2. Read the description (and whether it is **real** or a **model**).
3. Set the parameters and press **Run**.
4. Explore the result: drag/zoom the waveform, step the CPU, read the tables
   and charts. In the VHDL experiments, click a wire, block, waveform row or
   source line to highlight it in the other views, and double-click a block
   to look inside.
5. Work through the **Questions for students** at the bottom; the raw
   simulation/execution **log** is available in a collapsible panel.

Every experiment also has a **Source code** panel. It loads the files it runs
from `GET /api/code/<experiment id>`, which serves only the files on the
experiment's whitelist.

## Extending it

To add an experiment, append one entry to `EXPERIMENTS` in `experiments.py`
(id, chapter, kind, description, params, and either a handler or a VHDL source
list), and — for a new result shape — a small renderer in `static/js/viz.js` (or one
registered with `Viz.register(id, fn)` from a separate file, as `parallel.js`
does). Optional keys: `evidence` (tags), `presets` (scenario buttons) and
`code` (files shown in the source panel).
No other wiring is needed; the navigation and parameter forms are generated
from the registry.

## Relationship to GTKWave

GTKWave remains fully supported as the desktop waveform viewer
(`make -C 02-digital-logic/vhdl waves TB=tb_alu && gtkwave tb_alu.vcd`). The web
viewer is the headless alternative; use whichever suits your environment.
