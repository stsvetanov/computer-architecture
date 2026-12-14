# Chapter 4 — Caches and the Memory Hierarchy

Main memory is ~100× slower than the CPU, and caches hide that gap *only* when
your code has locality. These examples let you measure the hierarchy directly
(the step curve), see how loop order and array alignment change the number of
misses, make blocking pay off, and simulate a cache to count the "three Cs" of
misses exactly.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `pointer_chase.c` | C | Latency vs working-set size — steps reveal your L1/L2/L3/DRAM |
| `loop_order.c` | C | Row-major vs column access; the 4096-vs-4097 alignment effect |
| `transpose.c` | C | Cache blocking (tiling) turns a miss-bound transpose fast |
| `cache_sim.py` | Python | Address → tag/index/offset, and a 3-Cs set-associative simulator |

## Prerequisites

`gcc`, `make`, `python3`. Optional: Linux `perf` and `valgrind` for the
counter/simulation experiments below.

## 1. Measure your memory hierarchy (`pointer_chase.c`)

```bash
make pointer_chase && ./pointer_chase      # takes ~30 seconds
```

Each access depends on the previous one, so the prefetcher cannot help and you
measure the true latency of one random load. Expected shape (numbers are from
one x86-64 laptop; **yours will differ** and that is the point):

```
        size    ns / access
         4 KB           1.1      <- in L1
        32 KB           1.2      <- still ~L1 size
       256 KB           3.8      <- spilled into L2
         4 MB          14.0      <- spilled into L3
        64 MB          95.0      <- main memory (DRAM)
```

The sizes where the latency jumps are roughly your cache capacities. Compare
with `./01-introduction/cpu_info.sh`.

### Questions

1. At which sizes does your curve step up? Do the step points match your L1,
   L2 and L3 sizes?
2. What is your DRAM latency in nanoseconds? Multiply by your clock speed —
   how many *cycles* is one main-memory access?
3. Why does this experiment deliberately make each load depend on the previous
   one? What would a simple sequential scan measure instead?

## 2. Loop order and alignment (`loop_order.c`)

```bash
make loop_order && ./loop_order
```

Row-major summation uses every byte of each cache line; column summation wastes
most of each line. Expected: columns are several times slower. The second part
shows that a row length of **4096** (a power of two) is often *slower* than
**4097** for column access, because power-of-two strides make columns collide
in the same cache sets (conflict misses).

Confirm with hardware counters:

```bash
perf stat -e cache-references,cache-misses,L1-dcache-load-misses ./loop_order
```

### Questions

1. A cache line is 64 bytes = 16 floats. In theory, how many times more cache
   misses does the column sum cause than the row sum? Does your measured
   slowdown match?
2. Why does changing the row length from 4096 to 4097 help? Work out which
   cache set successive column elements map to in each case (use
   `cache_sim.py decode`).

## 3. Cache blocking (`transpose.c`)

```bash
make transpose && ./transpose
```

A naive transpose misses on almost every store. Transposing in small `B×B`
tiles keeps the working set in cache. Expected: the blocked version is a few
times faster, with a best block size that makes one tile of A plus one tile of
B fit in your L1/L2.

### Questions

1. For `float` tiles and a 32 KB L1, what block size makes two tiles fit in
   half the L1? Does that match the fastest block size you measured?
2. Why is blocking the *same idea* as the blocked matrix multiply in
   Chapter 11?

## 4. Simulate a cache (`cache_sim.py`)

> **Interactive version.** This simulator is also available in the browser via
> `make web` (*Chapter 4 → Cache simulator*): change the geometry and access
> pattern and watch the hits/misses and three-Cs update live.
>
> <p align="center"><img src="../docs/gifs/cache.gif" alt="Interactive cache simulation" width="760"></p>

**Address breakdown** (the exam-style exercise):

```bash
python3 cache_sim.py decode 0x1A2B3C --size 32768 --line 64 --ways 8
```

```
  offset :  6 bits -> 60  (byte within line)
  index  :  6 bits -> 44  (which set)
  tag    : 52 bits -> 0x1A2
```

**The three Cs:**

```bash
python3 cache_sim.py demo
```

A set-associative LRU cache walks a matrix by rows and by columns and reports
hits, misses, and whether each miss is *compulsory* (first touch), *capacity*
(too much data), or *conflict* (limited associativity). Row-major is ~94% hits;
column access is ~0%.

### Questions

1. For a 32 KB, 64 B-line, 8-way cache: how many bits are offset, index and
   tag for a 48-bit address? Check with `decode`.
2. In the demo, why are the column-access misses classified as *capacity* and
   not *conflict*? What would you change to produce *conflict* misses instead?
3. Run `valgrind --tool=cachegrind ./loop_order` and compare its simulated miss
   counts with this Python model and with `perf`'s hardware counts.

## Going further

- `lstopo` (from `hwloc`) draws your cache hierarchy and shows which cores
  share each level.
- `valgrind --tool=cachegrind` + `cg_annotate` report misses per source line.
