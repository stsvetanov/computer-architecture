# Chapter 9 — Parallel Computer Architectures

Parallelism is how computers keep getting faster now that single cores have
stopped speeding up. But parallel speedup has limits (Amdahl's law), traps
(false sharing), and many forms: SIMD lanes within a core, many cores that keep
their caches coherent, GPUs that run thousands of threads in warps, the
networks that connect the nodes of a cluster, and the two ways of using a
cluster (HPC and HTC). These examples measure, simulate or model each one, and
every one also has an interactive page in the [web laboratory](../web/)
(`make web` in the repository root, then *Chapter 9*).

<p align="center"><img src="../docs/gifs/ch9-wormhole-deadlock.gif" alt="Wormhole switching: four packets deadlock in a cycle of channels" width="760"></p>

## Examples

| File | Language | What it demonstrates | Textbook | Evidence |
|------|----------|----------------------|----------|----------|
| `amdahl.py` | Python | Amdahl's law: the serial fraction caps the speedup | 9.1.4 | model |
| `mesi.py` | Python | MESI snooping protocol: states, bus transactions, invalidations | 9.5.2 | simulation |
| `false_sharing.c` | C + pthreads | Counters packed into one cache line versus padded/aligned/local/shared | 9.5.3 | **measured** |
| `simd_bench.c` | C (intrinsics) | Scalar vs SSE / AVX / AVX2 / AVX-512: add, dot product, image | 9.7 | **measured** |
| `simd_model.py` | Python | Register lanes, and an analytical model for ISAs the CPU lacks | 9.7 | model |
| `vectorize.c` | C | SIMD auto-vectorisation by the compiler | 9.7 | measured |
| `simt.py` | Python | GPU SIMT: grid → blocks → warps → lanes on SMs, divergence | 9.6.1, 9.8 | simulation |
| `cuda/simt_demo.cu` | CUDA (optional) | The same kernels on a real NVIDIA GPU | 9.8 | measured |
| `topology.py` | Python | Degree, diameter, bisection of ring/mesh/torus/hypercube | 9.9.2 | model |
| `wormhole.py` | Python | Wormhole switching, virtual channels, HOL blocking, deadlock | 9.9.2 | simulation |
| `hpc_htc.py` | Python | One coupled HPC job versus many independent HTC jobs | 9.9.1 | model |

**Evidence** says how far to trust a number. *Measured* numbers are real timings
on your machine. A *simulation* executes the mechanism step by step (every
event follows from the protocol, but timing is in abstract cycles). A *model*
is a formula with stated assumptions. The web pages show the same tags.

## Prerequisites

`gcc` (with pthreads), `make` and `python3` (standard library only). Everything
works in the Dev Container, Docker, WSL2 and native Linux, also headless.

- **SIMD**: `simd_bench` runs on any x86-64 CPU and detects SSE2/AVX/AVX2/
  AVX-512 at run time. Instruction sets your CPU lacks are reported as
  unavailable, never faked; the web page shows them from the model instead.
  On non-x86 machines only the scalar code runs.
- **GPU**: no GPU is needed. `simt.py` is hardware independent. The CUDA example
  is optional (`make cuda`, needs `nvcc` and an NVIDIA GPU).
- **Hardware counters** (`false_sharing --perf`): Linux with
  `perf_event_paranoid` ≤ 2. Usually *not* available in containers, WSL or VMs;
  the program then says so and shows no counter values.

```bash
make            # builds false_sharing, vectorize, simd_bench
make run        # runs every example briefly
make check-scalar   # proves the scalar SIMD reference was not auto-vectorised
```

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

## 2. Cache coherence: MESI (`mesi.py`)

```bash
python3 mesi.py
```

A functional simulation of private caches on a snooping bus. Each read or write
prints the state of the line in every cache (M, E, S, I), the bus transactions
(`BusRd`, `BusRdX`, `BusUpgr`, `Flush`, write-backs) and the invalidations. The
first scenario is textbook exercise 7 (P0 reads: E; P1 reads: S,S; P1 writes:
I,M; P0 reads: S,S). The second counts the coherence traffic of two cores
incrementing counters that are in one cache line, in separate lines, or are
the same variable.

In the web page you can step through the scenarios (multiple readers,
reader-then-writer, competing writers, true sharing, false sharing) or issue
your own reads and writes and watch the messages travel over the bus.

<p align="center"><img src="../docs/images/ch9_mesi.png" alt="MESI simulation: caches, bus messages and the state diagram" width="760"></p>

### Questions
1. Why does a read miss end in E in one case and in S in another? What does E
   save on the next write?
2. In exercise 7, who supplies the data for P0's last read, and why must memory
   be updated at the same time?
3. Write a sequence of four operations in which a line goes I → E → M → S → I
   in one cache. Check it in the simulator.
4. *Coherence* versus *consistency*: MESI guarantees one order of writes to one
   address. What does it **not** say about two different addresses
   (Section 9.5.4)?

## 3. False sharing (`false_sharing.c`)

```bash
make false_sharing
./false_sharing                       # 8 threads, packed vs padded vs aligned
./false_sharing -t 4 -i 50000000 -l all -a spread
./false_sharing --perf                # + hardware counters, where permitted
./false_sharing --json                # machine-readable (used by the web page)
```

Every thread increments its *own* counter. The layouts:

| Layout | Meaning |
|--------|---------|
| `packed` | `long counter[T]`: adjacent counters share a 64-byte line (false sharing) |
| `padded` | `struct { long value; char pad[56]; }`: one counter per line |
| `aligned` | `_Alignas(64)` counters: one per line, no manual padding |
| `local` | count in a local variable, write the result once (the textbook's better fix) |
| `shared` | one atomic counter for everybody: *true* sharing, for comparison |

The program prints time, increments per second, speedup over `packed`, parallel
efficiency against a one-thread baseline, and checks every result. `-a compact`
or `-a spread` pins the threads to neighbouring or distant CPUs (Linux). Typical
result on a 14-CPU laptop with 4 threads: packed 0.013 s, padded 0.0019 s
(7×), shared atomic 0.33 s.

The web page runs the real benchmark and then animates the *cause* with the
MESI simulator, side by side: packed counters (every write invalidates the
other core's copy) against padded ones (no traffic at all).

<p align="center"><img src="../docs/gifs/ch9-false-sharing.gif" alt="Side-by-side MESI animation: false sharing versus padded counters" width="760"></p>

```bash
# find the contended line directly (Linux, where perf is permitted):
perf c2c record ./false_sharing && perf c2c report
```

### Questions
1. The threads never touch each other's counters. Why does the packed version
   still slow down? (Explain in terms of 64-byte cache lines and MESI.)
2. How big must the padding be, and why exactly 64 bytes on most x86 CPUs?
3. Why is `shared` (true sharing) even slower than `packed`? What does the
   `lock` prefix of the atomic add add to each line transfer?
4. Compare `-a compact` and `-a spread`. When can the distance between the
   cores matter?
5. Where might false sharing hide in real code (a per-thread statistics array,
   adjacent fields in a struct updated by different threads)?

## 4. SIMD: scalar vs SSE / AVX / AVX2 / AVX-512 (`simd_bench.c`, `simd_model.py`)

```bash
make simd_bench
./simd_bench --detect                              # which instruction sets?
./simd_bench                                       # add, f32, all ISAs
./simd_bench --kernel dot --type f64 --n 1000000
./simd_bench --kernel image --type u8 --unaligned  # saturating pixel add
./simd_bench --kernel add --type i8 --isa avx2 --json
python3 simd_model.py                              # the model, and lanes
```

Every kernel is written once in scalar C and once with intrinsics per
instruction set (`_mm_add_ps`, `_mm256_add_epi16`, `_mm512_adds_epu8`, …). Each
SIMD function is compiled for its own ISA (`__attribute__((target("avx2")))`)
and called only if the CPU has it, so one binary runs everywhere. Options:
`--kernel add|dot|image`, `--type i8|i16|i32|i64|f32|f64|u8`, `--n` elements,
`--iters`, `--isa all` or a list such as `scalar,sse,avx2`, `--unaligned` (arrays offset
by one element). Output: time, ns per element, elements/s, GFLOP/s (floating
point), bandwidth, speedup, the theoretical speedup (lane count), and a
correctness check against the scalar result.

**A fair scalar reference.** The scalar functions are compiled with
`-fno-tree-vectorize` and the `optimize("no-tree-vectorize")` attribute, so the
compiler cannot secretly turn them into SIMD code. `make check-scalar`
disassembles them and fails if it finds any packed instruction.

**Simulation mode.** `simd_model.py` shows what the registers contain lane by
lane for any width (also 512 and a hypothetical 1024 bits) and estimates the
speedup with a simple model of a generic core (stated assumptions: clock,
load/store ports, cache and DRAM bandwidth). The web page uses it for the
instruction sets your CPU lacks and labels those rows *model*.

<p align="center"><img src="../docs/images/ch9_simd.png" alt="Measured SSE/AVX/AVX2 speedups next to modelled AVX-512" width="760"></p>
<p align="center"><img src="../docs/images/ch9_simd_lanes.png" alt="One vpaddw instruction adds 16 lanes of 16 bits" width="760"></p>

**Why wider is not proportionally faster.** Measured on a laptop (AVX2, 16 K
floats, which fit in L2): SSE 3.0×, AVX2 3.1×, not 4× and 8×. The data must come
in and go out through the same two load ports and one store port and the
cache bandwidth, whatever the register width. Larger arrays are limited by
DRAM bandwidth and gain almost nothing. A single-accumulator dot product waits
for each addition (latency bound). Some CPUs lower their clock for 512-bit
instructions or split them into two 256-bit halves. Integer SIMD with narrow
types (`u8`: 32 lanes per AVX2 register) gains the most: 12× for the image
kernel.

### Questions
1. Run `--detect`. How many `float`, `short` and `char` lanes does your widest
   register have?
2. Run `add f32` with `--n 4096`, `--n 262144` and `--n 16777216`. Where does
   the SIMD advantage disappear, and which level of the memory hierarchy is
   responsible?
3. Why does the image kernel gain *more* than the lane count in the model? (Look
   at how many scalar instructions a saturating add needs.)
4. Why is there no AVX row for integer types?
5. Compare aligned and `--unaligned` for AVX2. How often does a 32-byte load
   straddle two cache lines?

## 5. Compiler auto-vectorisation (`vectorize.c`)

```bash
make vectorize && ./vectorize
# see what vectorised:
gcc -O3 -march=native -fopt-info-vec-optimized vectorize.c -o /dev/null
```

The same SAXPY loop runs with vectorisation disabled and enabled; the SIMD
version processes several floats per instruction and is typically 4–8× faster.

### Questions
1. Does the compiler's speedup match the hand-written intrinsics of
   `simd_bench`? Why might it be better or worse?
2. In Compiler Explorer, find the `vmulps`/`vfmadd...ps` instructions and the
   `ymm`/`zmm` registers in the vectorised loop.
3. Why can the compiler vectorise SAXPY but *not* the single-accumulator sum of
   Chapter 3 (without `-ffast-math`)?

## 6. GPU SIMT (`simt.py`, optional `cuda/simt_demo.cu`)

```bash
python3 simt.py
make cuda && ./cuda/simt_demo        # only with nvcc and an NVIDIA GPU
```

A hardware-independent simulation of how a GPU runs a kernel: the grid of
thread blocks is distributed over the streaming multiprocessors (SMs), each
block is split into warps, and each warp instruction runs on the SM's lanes for
all its threads at once, with inactive lanes masked. Kernels: matrix addition,
matrix multiplication, an image filter with a data-dependent branch, and a
branch that reproduces textbook exercise 11 (8 of 32 threads diverge → 50%
SIMD efficiency in the branch). Everything is configurable (SMs, lanes per SM,
warp size, block and grid dimensions, data size, resident blocks per SM,
memory latency).

The web page animates it cycle by cycle: which warp each SM issues, which lanes
are active or masked, which element each thread computes (click an element to
see its `blockIdx`, `threadIdx`, warp, lane and SM), and a timeline showing
waves of blocks, divergence and the gaps hidden by switching warps.

The model is deliberately simple (one warp scheduler per SM, fixed memory
latency, no caches or coalescing); its numbers are illustrations, not
predictions for a real GPU.

<p align="center"><img src="../docs/gifs/ch9-simt.gif" alt="GPU SIMT: blocks on SMs, warps on lanes, thread-to-pixel mapping" width="760"></p>

### Questions
1. A 20 × 20 matrix with 8 × 4 blocks: how many blocks, threads and idle
   threads? Check with the simulator.
2. Reproduce exercise 11. What changes if 16 of the 32 threads diverge? If all
   32 take the same path?
3. Set *resident blocks per SM* to 1 and then 4 with memory latency 20. Why
   does the total time drop although no lane got faster?
4. Make the grid too small on purpose. What happens to the elements no thread
   covers?
5. CPU SIMD vs GPU SIMT: who decides the vector width, and what happens on an
   `if` in each?

## 7. Interconnection topologies (`topology.py`)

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

## 8. Wormhole switching (`wormhole.py`)

```bash
python3 wormhole.py
```

A cycle-by-cycle simulation of wormhole switching in a configurable 2-D mesh:
packets are split into head, body and tail flits; the head reserves a channel
(a virtual channel of the next link) and the tail releases it; buffers hold a
few flits per VC and credits stop a sender when the next buffer is full
(backpressure). Configurable: mesh size, traffic pattern (single, uniform
random, hotspot, head-of-line, cycle), packets, flits per packet, buffer size,
virtual channels, routing (XY, YX, mixed XY/YX, minimal adaptive), VC
allocation, injection rate, seed.

**Deadlock is detected, not guessed.** The simulator declares a deadlock only
when a set of packets each wait for a channel held by another packet of the
same set *and* none of them can ever move; it then reports the wait-for cycle
and the held/wanted channels. Congestion (packets blocked behind moving
packets) is reported as congestion. A static analysis of the channel
dependency graph (Dally–Seitz) says whether the routing can deadlock at all:
XY routing, or mixed routing with one VC class per routing direction, is
acyclic and therefore deadlock-free.

Scenarios in the web page: normal delivery, multiple flows, congestion,
head-of-line blocking with one VC and relieved with two, deadlock (four packets
on a 2 × 2 square with mixed XY/YX routing), its avoidance by XY routing or by
VC classes, and random traffic that deadlocks with cyclic routing. Metrics:
latency, throughput, link utilisation, blocked cycles, delivered packets.

<p align="center"><img src="../docs/images/ch9_wormhole.png" alt="Wormhole deadlock: reserved channels and the wait-for graph" width="760"></p>
<p align="center"><img src="../docs/gifs/ch9-wormhole-hol.gif" alt="Head-of-line blocking behind a long packet" width="760"></p>

### Questions
1. Exercise 13: one packet of 10 flits over 5 hops. Compare D × L for
   store-and-forward with D + L − 1 for wormhole. The simulator adds 2 cycles;
   for what?
2. In the deadlock scenario, name the four channels of the cycle. Why does none
   of the packets ever give up its channel?
3. Why does XY routing make the channel dependency graph acyclic? Which turns
   does it forbid?
4. Two VCs remove head-of-line blocking in the HOL scenario. Why do two VCs with
   *any* allocation not guarantee freedom from deadlock, while two VC
   *classes* do?
5. In the hotspot scenario many packets are blocked for a long time. Why is that
   not a deadlock?

## 9. HPC versus HTC (`hpc_htc.py`)

```bash
python3 hpc_htc.py
```

The same pool of nodes runs two workloads of equal total work:

- **HPC**: one distributed matrix computation. Each node owns a strip of rows;
  every iteration computes, waits at a barrier for the slowest node (load
  imbalance), and communicates (halo exchange and/or an all-reduce whose cost
  grows with log P). A serial set-up part runs on one node.
- **HTC**: many independent image-processing jobs (or a parameter sweep) in a
  queue; a free node takes the next job (FIFO, shortest-first or longest-first),
  paying a small dispatch overhead. Jobs may also arrive over time.

The model compares makespan, speedup, efficiency, throughput, utilisation and
communication/dispatch overhead, and sweeps 1 … 32 nodes. HPC minimises the
time to solve *one* problem; HTC maximises the number of jobs per unit of time.
Real clusters run both, often at the same time. All numbers are in abstract
time units.

<p align="center"><img src="../docs/images/ch9_hpc_htc.png" alt="HPC and HTC on the same eight nodes, with timelines" width="760"></p>

### Questions
1. With 8 nodes, HPC reaches ~4.6× and HTC ~6.9×. Name the three losses of HPC
   and the two of HTC.
2. Double the HPC communication cost. At what node count does adding nodes stop
   paying off?
3. Few long HTC jobs: why does utilisation fall at the end, and which scheduling
   policy helps?
4. Which workloads from your own field are HPC, which HTC, and which a mix?

## Going further

- `lscpu` shows cores, threads per core (SMT), NUMA nodes and SIMD flags.
- Measure Amdahl for real with the OpenMP examples in Chapter 10
  (`OMP_NUM_THREADS=1,2,4,8`), plot the speedup, and fit `p`.
- Run `false_sharing` with `-t` 1, 2, 4, 8 and plot time per layout.
- Repeat the SIMD measurements on another machine (or the Dev Container on an
  Apple-silicon Mac: only the scalar code runs, and the model takes over).
