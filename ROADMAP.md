# Roadmap

This document sketches possible future extensions. It is a wish list, not a
commitment — the project deliberately favours **educational clarity and
simplicity over feature count**, so new items should be added only when they
add clear teaching value without turning the lab into a research-grade
simulator.

Contributions and suggestions are welcome (see the issues tab once the project
is public).

## Guiding principles

- Keep the backend dependency-free and the frontend framework-free.
- Every new experiment ships with a theory panel (objectives, background, what
  to observe, how to interpret) and clearly labels whether its results are a
  real simulation/measurement or an illustrative model.
- Separate the instruction set architecture from the microarchitecture so that
  implementation strategies can be swapped without changing the ISA.

## Additional processor architectures

The `web/sim/` package is designed so a new architecture is a single module
(subclass `Architecture`, register it, import it). Candidates:

- **MIPS** — a classic teaching RISC, close to RV32I; good for textbook parity.
- **AVR (8-bit)** — a small microcontroller ISA; pairs well with the
  embedded/interrupt topics.
- **ARM (Thumb subset)** — widely used; a small, well-chosen subset only.
- **x86 (tiny subset)** — complex and variable-length; only a carefully limited
  educational subset, mainly to contrast CISC with the RISC architectures.

Each should reuse the common register/memory/stack/console components and add
only its distinctive pieces.

## Mic-1 / IJVM

- **Editable microprograms** — let students modify the control store (the
  microinstruction table) and watch the effect, and add the remaining IJVM
  instructions (INVOKEVIRTUAL, IRETURN, the WIDE prefix) for method calls.
- **Mic-2 / Mic-3 / Mic-4** — the instruction-fetch unit, pipelining and the
  three-bus organisation from Tanenbaum, to show how a microarchitecture speeds
  up the *same* ISA.

## Microarchitecture experiments

- **Configurable pipelines** — choose the number of stages, forwarding paths
  and the branch-resolution stage, and re-run the same program.
- **Branch prediction** — interactive 1-bit / 2-bit predictors and a branch
  history table, with hit/miss visualisation (building on the Chapter 3
  branch-prediction measurement).
- **Scoreboarding / simple dynamic scheduling** — kept deliberately small, to
  illustrate hazards without a full out-of-order core.
- **Pipeline + cache interaction** — show stalls caused by cache misses.

## Memory hierarchy

- **Multi-level cache hierarchies** — L1/L2/L3 with inclusion policies and
  per-level hit/miss accounting, extending the existing cache simulator.
- **Cache coherence** — an interactive MESI/MSI protocol across a few cores,
  showing state transitions and bus traffic on shared lines.
- **Prefetching** and **write policies** (write-back vs write-through,
  write-allocate) as toggles.

## Operating systems

- **Interrupts and context switching** — a timer/IO interrupt model driving the
  scheduler, with the full interrupt path (mask, save, handler, restore).
- **More schedulers** — priority, shortest-job-first, multilevel feedback
  queues, with comparative metrics (waiting/turnaround/response time).
- **Swapping and working sets** — extend demand paging with a backing store,
  the working-set model and thrashing.
- **CPU and memory utilisation** charts over time.

## Parallel and accelerator architectures

- **A simple GPU/SIMD model** — a few streaming multiprocessors executing a
  data-parallel kernel (vector add, reduction), showing warps/lanes, occupancy
  and memory coalescing at a conceptual level.
- **Interconnect simulation** — route messages across the Chapter 9 topologies
  and measure latency/throughput.

## Platform and tooling

- **Shareable program links** and saved programs per architecture.
- **Export** a run as a trace or an animated GIF directly from the browser.
- **Accessibility** pass (keyboard navigation, ARIA labels, high-contrast mode).
- **Optional FastAPI backend** alongside the stdlib/Flask servers.
- Broaden automated UI tests (Playwright) and add continuous integration.
