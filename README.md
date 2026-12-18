# Computer Architecture — Practical Examples

A collection of small, self-contained programs and experiments that accompany a
university **Computer Architecture** course and its textbook. The goal is to
make the ideas *measurable and buildable*: instead of only reading that caches
reward locality, or that a CPU is "just" registers, an ALU and some control,
you compile a short program and watch it happen — or you describe the hardware
in VHDL and simulate it.

The repository follows the textbook chapter by chapter. Each chapter folder has
its own `README.md` with build-and-run instructions, **expected results**, and
**questions for students**.

## Quick Start

Clone the repository, then start the **Interactive Web Laboratory** with one
of the three options below:

```bash
git clone https://github.com/stsvetanov/computer-architecture.git
cd computer-architecture
```

**🐳 Docker** (Windows, macOS or Linux; needs only
[Docker](https://docs.docker.com/get-started/get-docker/), and every compiler
and simulator is included):

```bash
docker compose up --build
```

**🪟 Windows with WSL** (in PowerShell, inside the cloned folder):

```powershell
wsl make web
```

**🐧 Native Linux:**

```bash
make web
```

Then open **<http://localhost:8000>** in your browser. Stop the server with
**Ctrl+C**.

> The first Docker build takes a few minutes; later starts take seconds. With
> WSL or Linux you need at least `make` and `python3`, plus GCC and GHDL for the
> full set of experiments ([install guide](docs/SETUP.md#installing-the-toolchains)).
> Using **VS Code**? Open the folder and choose **Reopen in Container**
> ([Dev Containers](docs/SETUP.md#option-2-vs-code-dev-containers-recommended)).
> Installation, development, debugging and troubleshooting are covered in
> **[docs/SETUP.md](docs/SETUP.md)**.

<p align="center">
  <img src="docs/images/hero.png" alt="Linked block diagram, VHDL source and waveform of the Hack ALU" width="920">
</p>

<p align="center"><em>The built-in <a href="#interactive-web-laboratory">Interactive Web Laboratory</a> runs the repository's own GHDL simulations, benchmarks and models and visualises them in the browser — here the Hack ALU as a block diagram, its VHDL source and its GHDL waveform, with one signal selected in all three.</em></p>

## Contents

- [Quick Start](#quick-start)
- [Interactive Web Laboratory](#interactive-web-laboratory)
- [Running the examples](#running-the-examples)
- [Philosophy](#philosophy)
- [Repository structure](#repository-structure)
- [Documentation](#documentation)
- [For students](#for-students)
- [Citing this work](#citing-this-work) · [Acknowledgements](#acknowledgements-and-attribution) · [License](#license)

## Interactive Web Laboratory

The repository ships with a small, chapter-organised **web interface** (in
[`web/`](web/)) that turns the command-line examples into an interactive lab you
run in a browser — ideal for lectures, lab sessions, and headless machines where
a desktop GUI (and GTKWave) is not available. Start it as shown in the
[Quick Start](#quick-start) and open <http://localhost:8000>.

Everything it shows comes from the repository's **real** tools (GHDL, the
compiled benchmarks, the chapter Python modules). Each experiment is labelled
**real** (an actual simulation or measurement) or **model** (an illustrative
formula), and comes with configurable parameters, an expandable **theory panel**
(learning objectives, background, key terms, what to observe, how to interpret
the results and references) and questions for students — so the laboratory works
as a standalone learning resource, not just a way to run programs. All
screenshots and animations below are captured from the live interface (see
[`docs/capture`](docs/capture) for the regeneration scripts).

### See the circuit, the HDL and the waveform together

For every Chapter 2–3 chip — from a NAND gate to the Hack CPU — the laboratory
shows three linked views of the same design: a **block diagram** generated from
the VHDL sources, the **HDL code**, and the **waveform** from GHDL. Click a wire,
a block, a waveform row or a name in the source and the other views highlight
the same thing: who drives the signal, who reads it, and its value at the time
cursor. Double-click a block to look inside it (computer → CPU → ALU, or
adder → full adder → half adder → XOR → NAND) and go back up again.

<p align="center"><img src="docs/gifs/linked.gif" alt="Linked diagram, HDL code and waveform views" width="820"></p>

### Explore VHDL waveforms in the browser

A headless replacement for GTKWave: run any Chapter 2–3 testbench in GHDL and
inspect the waveform with digital signals and multi-bit buses, binary/decimal/
hex radix, zoom, pan and a time cursor.

<p align="center"><img src="docs/gifs/waveform.gif" alt="Interactive VHDL waveform viewer" width="760"></p>

### Step through the Hack CPU, cycle by cycle

Run a real program on the Hack CPU and step through the recorded simulation
trace: program counter, disassembled instruction, A/D registers, ALU output,
control signals and data-memory writes. The CPU's datapath diagram shows the
values on every wire for the selected cycle.

<p align="center"><img src="docs/gifs/cpu-step.gif" alt="Cycle-by-cycle Hack CPU execution" width="760"></p>

### Experiment with the cache simulator

Change the cache geometry and access pattern and watch the hit/miss and
three-Cs breakdown update — a real run of the Chapter 4 LRU cache simulator.

<p align="center"><img src="docs/gifs/cache.gif" alt="Interactive cache simulation" width="760"></p>

### Run programs on multiple processor architectures

A **multi-architecture processor simulator** runs the same kinds of programs on
four very different processors through one interface, so you can compare how
each solves a problem:

- **Hack** (nand2tetris) — the real VHDL CPU executed in GHDL (hardware
  simulation);
- **Mic-1 / IJVM** (Tanenbaum) — a microprogrammed stack machine you can step
  **one microinstruction at a time**, watching the B-bus / ALU / C-bus datapath;
- **TeachSim** — a 32-register machine with a program stack and MSF/CAL/RET
  subroutines;
- **RISC-V RV32I** — a clean load/store ISA.

Switch architecture and the registers, instruction set, addressing modes,
datapath, example programs and theory all change. Each program can be
single-stepped, and a **comparison view** shows instruction counts, steps and
register writes for the same task across architectures (with an honest note on
which metrics are comparable).

<p align="center"><img src="docs/gifs/simulator.gif" alt="Switching between processor architectures and stepping execution" width="820"></p>

<table>
<tr>
<td align="center"><img src="docs/images/sim_mic1.png" alt="Mic-1 microarchitecture" width="330"><br><sub><b>Mic-1 / IJVM</b> — microinstruction stepping + datapath</sub></td>
<td align="center"><img src="docs/images/sim_compare.png" alt="Architecture comparison" width="330"><br><sub><b>Compare</b> the same task across architectures</sub></td>
</tr>
</table>

| | Hack | Mic-1 / IJVM | TeachSim | RISC-V RV32I |
|---|---|---|---|---|
| **Fidelity** | VHDL hardware (GHDL) | microarchitecture | functional ISA | functional ISA |
| **Model** | register (A, D) | stack machine | 32-register + stack | register load/store |
| **Step** | clock cycle | **microinstruction** | instruction | instruction |
| **Datapath view** | waveform | **B-bus / ALU / C-bus** | registers | registers |
| **Subroutines** | jumps | — (subset) | MSF/CAL/RET | jal/jalr/ret |
| **Editable** | no (preset VHDL) | yes | yes | yes |

The supported instructions, simulation fidelity, deliberate deviations and
known limitations of each architecture are documented in
**[`docs/ARCHITECTURES.md`](docs/ARCHITECTURES.md)**.

### Microarchitecture & operating-system experiments

New interactive models cover the pipeline and the OS/memory topics:

<table>
<tr>
<td align="center"><img src="docs/images/ch3_pipeline.png" alt="Pipeline" width="330"><br><sub><b>Ch 3 — 5-stage pipeline</b>: hazards, forwarding, stalls</sub></td>
<td align="center"><img src="docs/images/ch8_paging.png" alt="Paging" width="330"><br><sub><b>Ch 8 — demand paging</b>: FIFO / LRU / OPT faults</sub></td>
</tr>
</table>

Also: **process states & round-robin scheduling** (Ch 7) and **memory
allocation & fragmentation** (first/best/worst fit, Ch 8).

### Parallel architectures lab (Chapter 9)

Six interactive pages cover Chapter 9 of the textbook. Each one has a
Reset / Back / Play / Step / slider player, objectives, theory, presets,
metrics, interpretation, exercises and the source code. Each one also says
whether a number is **measured** on your machine, comes from a **functional
simulation**, or from an **analytical model**:

- **SIMD**: a real C benchmark of scalar vs SSE / AVX / AVX2 / AVX-512
  intrinsics (vector add, dot product, image), with run-time CPU detection,
  achieved vs theoretical speedup, GFLOP/s and bandwidth. Instruction sets the
  CPU lacks are modelled. A register view shows one instruction working on
  every lane.
- **GPU SIMT**: blocks on SMs, warps on lanes, thread → element mapping,
  divergence and latency hiding. No GPU needed.
- **MESI coherence** and **false sharing**: step through bus transactions and
  invalidations, then measure packed vs padded counters and watch the cause
  side by side.
- **Wormhole switching**: flits, virtual channels, backpressure, head-of-line
  blocking and a *detected* deadlock with its wait-for graph, plus its
  avoidance by XY routing or VC classes.
- **HPC vs HTC**: one coupled job vs a queue of independent jobs on the same
  nodes.

<p align="center"><img src="docs/gifs/ch9-wormhole-deadlock.gif" alt="Wormhole switching: packets forming a deadlock cycle" width="820"></p>

<table>
<tr>
<td align="center"><img src="docs/images/ch9_simd.png" alt="SIMD benchmark" width="330"><br><sub><b>SIMD</b>: measured SSE/AVX2, modelled AVX-512</sub></td>
<td align="center"><img src="docs/gifs/ch9-simt.gif" alt="GPU SIMT" width="330"><br><sub><b>GPU SIMT</b>: warps, lanes and thread mapping</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/gifs/ch9-false-sharing.gif" alt="False sharing vs padding" width="330"><br><sub><b>False sharing</b>: MESI traffic, packed vs padded</sub></td>
<td align="center"><img src="docs/images/ch9_hpc_htc.png" alt="HPC vs HTC" width="330"><br><sub><b>HPC vs HTC</b> on the same eight nodes</sub></td>
</tr>
</table>

### …and more, organised by chapter

<table>
<tr>
<td align="center"><img src="docs/images/ch9_amdahl.png" alt="Amdahl's law" width="330"><br><sub><b>Ch 9 — Amdahl's law</b> (model)</sub></td>
<td align="center"><img src="docs/images/ch11_roofline.png" alt="Roofline model" width="330"><br><sub><b>Ch 11 — Roofline model</b> (model)</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/images/ch5_datarep.png" alt="Data representation" width="330"><br><sub><b>Ch 5 — Data representation</b> (exact)</sub></td>
<td align="center"><img src="docs/images/ch13_decode.png" alt="RISC-V decode" width="330"><br><sub><b>Ch 13 — RISC-V instruction decode</b> (real)</sub></td>
</tr>
</table>

Twenty-two chapter experiments plus the multi-architecture processor simulator
span Chapters 2–13 (digital logic, the CPU datapath and pipeline, caches, data
representation, virtual memory and paging, process scheduling, parallelism,
performance and RISC-V). See the
[setup guide](docs/SETUP.md#web-interface-make-web) for remote access over
SSH and the security model.

## Running the examples

Every chapter is also a set of small command-line programs. In the Docker
shell (`docker compose run --rm lab bash`), WSL or Linux:

```bash
make build-all                           # compile every C chapter
make -C 04-caches-memory-hierarchy run   # run one chapter's examples
make vhdl-test                           # run the VHDL testbenches (GHDL)
make test                                # all regression tests
```

Each chapter's `README.md` explains its examples, the expected results and
questions for students. Timings differ from machine to machine — and inside
containers and VMs; see
[performance measurements](docs/SETUP.md#performance-measurements-in-containers-and-virtual-machines).

## Philosophy

- **Measure, don't just read.** Most examples print a number you can compare
  with a prediction, or a timing you can explain.
- **Build it up.** The VHDL track builds a computer from a single NAND gate up
  to a CPU that runs a program, mirroring nand2tetris projects 1–5.
- **Self-contained and simple.** Plain C, C++, Python, assembly and VHDL with
  no frameworks and almost no dependencies. Every example is short enough to
  read in one sitting.
- **Each result maps to a concept.** The examples connect: the cache
  experiments in Chapter 4 explain the matrix-multiply speedups in Chapter 11;
  the chips in Chapter 2's VHDL become the CPU in Chapter 3's VHDL.
- **Inspired by Agner Fog's optimization manuals**
  (<https://www.agner.org/optimize/>), kept at an undergraduate level.

## Repository structure

| Chapter | Folder | Topics / headline experiments |
|--------:|--------|-------------------------------|
| 1 | [`01-introduction`](01-introduction/) | Abstraction levels; one C loop → different assembly; the Difference Engine; know your CPU |
| 2 | [`02-digital-logic`](02-digital-logic/) | Gates→ALU→flip-flops in C/Python **and in [VHDL](02-digital-logic/vhdl/)** (GHDL/GTKWave) |
| 3 | [`03-microarchitecture`](03-microarchitecture/) | Fetch-decode-execute, ILP, branch prediction; **a working CPU in [VHDL](03-microarchitecture/vhdl/)** |
| 4 | [`04-caches-memory-hierarchy`](04-caches-memory-hierarchy/) | Pointer-chase latency curve; loop order; cache blocking; a cache simulator |
| 5 | [`05-isa-data-stack-heap`](05-isa-data-stack-heap/) | Endianness, IEEE-754, two's complement, UTF-8, alignment, x86-64 addressing modes, the stack |
| 6 | [`06-buses-interconnects`](06-buses-interconnects/) | Bus/PCIe/USB/DDR bandwidth; a UART frame; bus arbitration |
| 7 | [`07-interrupts-io-storage`](07-interrupts-io-storage/) | Polling vs interrupts vs DMA; disk vs SSD timing; RAID; live interrupt counters |
| 8 | [`08-virtual-memory`](08-virtual-memory/) | Copy-on-write; lazy allocation and page faults; address translation; the TLB |
| 9 | [`09-parallel-architectures`](09-parallel-architectures/) | Amdahl's law; MESI and false sharing; SIMD intrinsics (SSE/AVX/AVX-512); GPU SIMT; wormhole switching and deadlock; HPC vs HTC |
| 10 | [`10-parallel-programming`](10-parallel-programming/) | OpenMP; data races and three fixes; MPI; MapReduce |
| 11 | [`11-performance`](11-performance/) | Matrix-multiply optimisation; timing pitfalls; the roofline model; the iron law |
| 12 | [`12-hardware-security`](12-hardware-security/) | Stack canary; timing side channel; the cache timing gap; ASLR; CPU vulnerabilities |
| 13 | [`13-riscv`](13-riscv/) | Decoding RISC-V instructions; assembly with the calling convention |

Shared code lives in [`common/`](common/) (a small timing header, `timer.h`).

The **VHDL hardware track** spans two folders and builds a computer bottom-up:
[`02-digital-logic/vhdl`](02-digital-logic/vhdl/) (gates → ALU → memory) and
[`03-microarchitecture/vhdl`](03-microarchitecture/vhdl/) (CPU → computer running
a program).

The **web interface** lives in [`web/`](web/) — a browser-based visualizer for
the simulations and experiments, including a headless waveform viewer (an
alternative to GTKWave) and a step-by-step Hack CPU view. Start it with
`make web` (see the [Quick Start](#quick-start)).

## Documentation

| Document | Contents |
|----------|----------|
| [docs/SETUP.md](docs/SETUP.md) | prerequisites; the four setup options (Docker Compose, VS Code Dev Containers, WSL 2, native Linux); building, testing and debugging; VHDL and GTKWave; the web interface and remote access; performance caveats in containers; troubleshooting |
| [web/README.md](web/README.md) | web laboratory architecture, security model and how to extend it |
| [docs/ARCHITECTURES.md](docs/ARCHITECTURES.md) | the four simulated processors: instructions, fidelity and limitations |
| Chapter `README.md` files | per-chapter build/run instructions, expected results and questions |

## For students

Work through a chapter after the corresponding lecture:

1. Read the chapter `README.md`.
2. Build and run each example; compare the output with the *expected results*.
3. Answer the **Questions** — they connect the measurement back to the theory.
4. For Chapters 2–3, also run the **VHDL** track: `make test` in each `vhdl/`
   folder, then open a waveform and watch the signals.
5. Try the **Going further** experiments with `perf`, `godbolt.org`, and the
   simulators suggested in the textbook.

## Citing this work

If you use this repository in teaching or research, please cite it using the
metadata in [`CITATION.cff`](CITATION.cff). A roadmap of possible future work is
in [`ROADMAP.md`](ROADMAP.md).

## Acknowledgements and attribution

All code, VHDL, documentation and the web laboratory in this repository are
**original work** by the author, released under the MIT License. They are
*inspired by* — and credit — the following sources, but **do not reproduce**
their copyrighted text, figures, HDL, microprogram files or software:

- **nand2tetris** — the Hack CPU and IJVM ideas come from *The Elements of
  Computing Systems* by Noam Nisan and Shimon Schocken
  (<https://www.nand2tetris.org/>). The VHDL in this repository is an
  independent re-implementation of the Hack chips and CPU.
- **Mic-1 / IJVM** — the microarchitecture and the IJVM instruction set are from
  Andrew S. Tanenbaum and Todd Austin, *Structured Computer Organization*. The
  Mic-1 simulator in [`web/sim/mic1.py`](web/sim/mic1.py) is an educational
  re-implementation of the datapath and a subset of the published microprogram;
  no textbook or third-party microprogram file is included.
- **TeachSim** — the TeachSim-inspired processor follows the programming model
  and instruction syntax of the *CPU-OS Simulator* (<https://teach-sim.com/>).
  The interpreter is an independent re-implementation, with deviations
  documented in [`docs/ARCHITECTURES.md`](docs/ARCHITECTURES.md); no TeachSim
  software, tutorial PDF or program files are included.
- **RISC-V** — the RV32I subset follows the open *RISC-V Instruction Set Manual*
  from RISC-V International.
- **Agner Fog's optimization manuals** (<https://www.agner.org/optimize/>) are
  cited as inspiration for the performance examples; no text is reproduced.

Trademarks and copyrights belong to their respective owners. This repository
contains **no** textbooks, examination materials, private lecture resources,
credentials or personal data.

## License

Code and documentation are released under the [MIT License](LICENSE). They are
teaching materials provided "as is". The hardware-security examples
(Chapter 12) are **defensive demonstrations only** — see that chapter's README.
