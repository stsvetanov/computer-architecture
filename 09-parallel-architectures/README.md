# Chapter 9 — Parallel Computer Architectures

Parallelism is how computers keep getting faster now that single cores have
stopped speeding up. But parallel speedup has limits (Amdahl's law), traps
(false sharing), and many forms (SIMD within a core, multiple cores, and the
networks that connect them). These examples measure or compute each one.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `amdahl.py` | Python | Amdahl's law: the serial fraction caps the speedup |
| `false_sharing.c` | C + pthreads | Independent variables sharing a cache line kill scaling |
| `vectorize.c` | C | SIMD auto-vectorisation: several elements per instruction |
| `topology.py` | Python | Degree, diameter, bisection of ring/mesh/torus/hypercube |

## Prerequisites

`gcc` (with pthreads), `make`, `python3`. `vectorize` is built with
`-O3 -march=native`. Optional: `perf` (for `perf c2c`) and a multi-core machine.

## 1. Amdahl's law (`amdahl.py`)

```bash
python3 amdahl.py
```

Prints the speedup table for several parallel fractions `p` and shows that even
99%-parallel code caps at 100×. It also inverts the law: given a measured
speedup, it estimates `p`.

### Questions
1. Your program is 95% parallel. What is the most speedup you can ever get?
   How many cores get you halfway there?
2. You measure 7× speedup on 8 cores. What is `p`, and what is the ceiling?
3. Why does reducing the serial section often beat buying more cores?

## 2. False sharing (`false_sharing.c`)

```bash
make false_sharing && ./false_sharing
```

Eight threads each increment their *own* counter. When the counters are packed
into an array they share cache lines, and the coherence protocol bounces the
lines between cores; padding each counter to its own 64-byte line removes the
contention. Expect the padded version to be several times faster.

```bash
# find the contended line directly (Linux):
perf c2c record ./false_sharing && perf c2c report
```

### Questions
1. The threads never touch each other's counters. Why does the packed version
   still slow down? (Explain in terms of 64-byte cache lines and MESI.)
2. How big must the padding be, and why exactly 64 bytes on most x86 CPUs?
3. Where might false sharing hide in real code (hint: a per-thread stats array,
   or adjacent fields in a struct updated by different threads)?

## 3. SIMD vectorisation (`vectorize.c`)

```bash
make vectorize && ./vectorize
# see what vectorised:
gcc -O3 -march=native -fopt-info-vec-optimized vectorize.c -o /dev/null
```

The same SAXPY loop runs with vectorisation disabled and enabled; the SIMD
version processes several floats per instruction and is typically 4–8× faster.

### Questions
1. Your CPU's widest SIMD is AVX2 (256-bit) or AVX-512 (512-bit). How many
   `float`s fit in one vector register, and does your speedup roughly match?
2. In Compiler Explorer, find the `vmulps`/`vfmadd...ps` instructions and the
   `ymm`/`zmm` registers in the vectorised loop.
3. Why can the compiler vectorise SAXPY but *not* the single-accumulator sum of
   Chapter 3 (without `-ffast-math`)?

## 4. Interconnection topologies (`topology.py`)

```bash
python3 topology.py
```

Computes degree, diameter, bisection width and link count for the common
topologies at 16 and 64 nodes.

### Questions
1. For 64 nodes, rank the topologies by diameter. Which keeps both degree and
   diameter small?
2. A hypercube's degree and diameter both grow as `log₂ n`. Why is that
   attractive for a large machine compared with a 2-D mesh (`√n` diameter)?
3. Bisection width bounds how fast the two halves can exchange data. Why does a
   ring (bisection 2) scale badly for all-to-all communication?

## Going further

- `lscpu` shows cores, threads per core (SMT), NUMA nodes and SIMD flags.
- Measure Amdahl for real with the OpenMP examples in Chapter 10
  (`OMP_NUM_THREADS=1,2,4,8`), plot the speedup, and fit `p`.
