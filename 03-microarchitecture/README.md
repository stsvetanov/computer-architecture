# Chapter 3 — Microarchitecture: How a Processor Executes Instructions

The same instruction set can be implemented by a slow, simple core or a fast,
complex one. This chapter's examples let you *feel* the difference between the
simple fetch-decode-execute loop and what a modern superscalar, out-of-order,
pipelined core actually does — by measuring two effects you can see from C:
**instruction-level parallelism** (dependency chains) and **branch
prediction**.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `toycpu.py` | Python | The fetch-decode-execute loop made visible, with a register trace |
| `ilp_accumulators.c` | C | One vs four accumulators: latency-bound vs throughput-bound (ILP) |
| `branch_prediction.c` | C | Mispredicted branches; sorted vs shuffled data; the branchless trick |

> **Hardware-description track (VHDL).** [`vhdl/`](vhdl/) assembles the Chapter 2
> chips into a **real, synthesisable Hack CPU** and a small computer, then runs
> machine-language programs on it in GHDL (nand2tetris project 5). `toycpu.py`
> below is the software model of the same fetch-decode-execute loop; the VHDL is
> the hardware. Watch the two side by side.

> **Multi-architecture simulator (`make web`).** The web interface's
> *Processor Simulator* runs programs on four processors — Hack, the
> microprogrammed **Mic-1/IJVM** (step one microinstruction at a time and watch
> the datapath), TeachSim and RISC-V — and compares the same task across them.
> It also includes an interactive **5-stage pipeline** experiment (data/control
> hazards, forwarding and stalls). See [`web/`](../web/).

## Prerequisites

`gcc`, `make`, `python3`. The `make perf` target additionally needs Linux
`perf` (`sudo apt install linux-tools-generic`); it will not work inside some
virtual machines.

## 1. The fetch-decode-execute loop (`toycpu.py`)

```bash
python3 toycpu.py
```

A tiny simulator runs a 7-instruction program that computes `5!`. Each line of
the trace is one trip around the fetch-decode-execute loop — the "data path
cycle" of Section 3.2.3. Watch the loop body (PC 2, 3, 4) repeat and the
product grow 1 → 5 → 20 → 60 → 120.

### Questions

1. The program takes 18 cycles. How many of them are spent in the loop body,
   and how many branches (`JNZ`) execute? 
2. A real pipelined CPU must guess the outcome of the `JNZ` at PC 4 *before*
   it computes `R1 - 1`. What is the obvious guess here, and how often is it
   wrong over the life of the loop?
3. Add a `JMP`-based `while` loop or a second register variable and re-run.

## 2. Instruction-level parallelism (`ilp_accumulators.c`)

```bash
make && ./ilp_accumulators
```

Both functions add up the same 4096 doubles the same number of times. The
only difference is how many independent addition chains there are.

Expected shape (your numbers will differ; measured on an x86-64 laptop):

```
  1 accumulator : ... (1.20 ns per add)
  4 accumulators: ... (0.33 ns per add)
  speedup from ILP: 3.6x
```

With one accumulator, each `+=` must wait for the previous one — a dependency
chain limited by the **latency** of the FP adder. With four accumulators, four
additions are in flight at once, so the out-of-order core is limited by its
**throughput** instead. Same arithmetic, several times faster.

### Questions

1. Why does using four accumulators not change the result (ignoring tiny
   floating-point rounding differences)?
2. Try 2, 8 and 16 accumulators. Speedup stops improving past some point —
   what limits it? (Hint: how many FP additions can your core start per cycle,
   and what is the adder's latency? See Section 3.7.3.)
3. Look at the two loops in Compiler Explorer at `-O2`. Does the compiler
   vectorise either of them? What happens if you add `-ffast-math`?

## 3. Branch prediction (`branch_prediction.c`)

```bash
make && ./branch_prediction
```

The program sums array elements `>= 128` using an `if`, first on **sorted**
data (predictable branch) and then on the **same data shuffled**
(unpredictable). It then does the same with a **branchless** version.

Expected shape (your numbers will differ):

```
  branchy, sorted data    : 0.21 s
  branchy, shuffled data  : 0.95 s   <- mispredictions here
  branchless, shuffled    : 0.30 s
  sorted is 4.5x faster than shuffled (same work!)
```

The sorted and shuffled runs execute *identical* instructions the same number
of times. The only difference is that the shuffled data makes the branch
unpredictable, and every misprediction flushes the pipeline (~15-20 cycles).
The branchless version removes the data-dependent branch, so its time no
longer depends on the order.

**Confirm it with hardware counters** (Linux):

```bash
make perf
```

Look at `branch-misses`: it is a few percent on sorted data and close to 50%
of branches on shuffled data.

### Questions

1. Estimate the misprediction penalty: if shuffled is `T` seconds slower over
   `N` extra mispredictions, and your clock is `f` GHz, how many cycles is one
   miss? Does it match the ~15-20 cycles the book quotes?
2. Why can the sorted case be predicted almost perfectly even though the
   branch is taken millions of times?
3. In Compiler Explorer, compile `sum_if` at `-O2` and `-O3`. Find where the
   compiler replaces the branch with a conditional move (`cmov`) or vector
   compare — doing the branchless trick for you.

## Going further

- Run a RISC-V program through the [Ripes](https://github.com/mortbopet/Ripes)
  simulator and watch instructions flow through a 5-stage pipeline with
  forwarding and stalls; add a load followed by a dependent add and count the
  bubbles.
- Use `perf stat` on your own programs and compute IPC (instructions per
  cycle). Chapter 11 builds on this.
