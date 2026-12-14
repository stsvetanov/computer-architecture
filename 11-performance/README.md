# Chapter 11 — Performance Measurement and Optimisation

This chapter ties the whole book together: measure honestly, find the
bottleneck, and fix it. The centrepiece is matrix multiplication, where each
optimisation step is explained by an earlier chapter (locality, SIMD, cache
blocking). You also learn to avoid the classic measurement traps and to reason
about limits with the roofline model.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `matmul.c` | C | Naive → loop-reordered → blocked matrix product; GFLOP/s |
| `matmul_numpy.py` | Python | The same product via a tuned BLAS, as a target |
| `timing_pitfalls.c` | C | Clock resolution, dead-code elimination, warm-up, best-of-N |
| `roofline.py` | Python | The roofline model; which kernels are memory- vs compute-bound |

## Prerequisites

`gcc`, `make`, `python3`. `matmul` is built with `-O3 -march=native`. Optional:
`perf`, `numpy` (`pip install numpy`), and `hyperfine`/`py-spy` for the extras.

## 1. Matrix multiplication, optimised step by step (`matmul.c`)

```bash
make matmul
./matmul 1024 64        # N, block size
```

Expected shape (numbers from one x86-64 laptop; **yours will differ**):

```
  ijk  (naive)      :  8.5 s   0.25 GFLOP/s   (baseline)
  ikj  (loop order) :  1.2 s   1.80 GFLOP/s   7.1x  ok
  blocked (bs=64)   :  0.9 s   2.40 GFLOP/s   9.4x  ok
```

Each step is a chapter of this book:

- **ijk → ikj**: reordering the loops turns a column walk of `B` (one element
  per cache line) into a row walk (whole lines used, and vectorisable) —
  Chapters 4 and 9.
- **blocked**: tiling keeps a block of `B` in cache so it is reused — Chapter 4.

Then compare with a production BLAS:

```bash
python3 matmul_numpy.py 1024
```

NumPy's BLAS is blocked, vectorised *and* multithreaded, so it is typically
10–100× the naive loop.

### Questions
1. Why is the naive `ijk` version so slow? Which operand has the bad stride,
   and how many useful bytes of each cache line does it use?
2. From the block-size sweep, which block size is fastest? Show that a tile of
   `B` at that size fits in your L1 or L2 (`lscpu`).
3. NumPy is still several times faster than your blocked C. Name two things it
   does that `matmul.c` does not.

## 2. Measuring time correctly (`timing_pitfalls.c`)

```bash
make timing_pitfalls && ./timing_pitfalls
```

Shows (1) your clock's resolution, (2) how the optimiser *deletes* a
computation whose result you never use — so you "measure" ~0 s — and the
barrier that prevents it, and (3) that the first run is slowest, so you should
report the **best of several** runs.

### Questions
1. What is your clock's resolution in nanoseconds? Can you trust a single
   measurement of a 50 ns function?
2. Why does the "unused result" case sometimes report 0 ms at `-O2`? What does
   `do_not_optimise` do to prevent that?
3. Why report the *minimum* time rather than the average? What noise are you
   trying to reject?

## 3. The roofline model (`roofline.py`)

```bash
python3 roofline.py
```

Draws the roofline (compute ceiling + bandwidth slope) and places several
kernels on it. Edit `PEAK_GFLOPS` and `BANDWIDTH_GBPS` at the top to match your
machine (measure peak with `matmul`, bandwidth with STREAM or a big NumPy
copy).

### Questions
1. What is your machine's "ridge point" (the intensity where it switches from
   memory- to compute-bound)?
2. The dot product does ~2 FLOPs per 16 bytes (intensity 0.125). Is it memory-
   or compute-bound on your machine? What about the blocked matmul?
3. A kernel is memory-bound. Will a CPU with twice the GFLOP/s help? What
   *will* help?

## The iron law and `perf`

The **iron law** of performance:

```
time = instructions × cycles-per-instruction (CPI) × clock-period
```

Measure all three with `perf` (Linux, ideally not in a VM):

```bash
make perf                                   # matmul under perf stat
perf stat -e cycles,instructions ./matmul 1024 64
```

Compute IPC = instructions / cycles. Then rebuild `matmul` (or any program) at
`-O0` and `-O2` and compare instruction counts and IPC — optimisation changes
both.

### Questions
1. For the naive `matmul`, is IPC high or low? Why (think dependent FP adds and
   cache-miss stalls)?
2. `-O0` runs far more instructions than `-O2`. Does it also have lower IPC?
   Which factor of the iron law dominates the slowdown?

## Going further

- **Flame graph:** `py-spy record -o profile.svg -- python prog.py`, or for C,
  `perf record -g` with Brendan Gregg's FlameGraph scripts.
- **Cache simulation:** `valgrind --tool=cachegrind --cache-sim=yes ./matmul`
  and read per-line misses with `cg_annotate`.
- **Benchmark honesty:** compare two versions with `hyperfine`; run on battery
  vs plugged in and with a busy browser, and note the spread.
