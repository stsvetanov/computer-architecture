# Chapter 10 — Parallel Programming Models

Chapter 9 was about parallel *hardware*; this chapter is about how you *program*
it. Shared-memory threads (OpenMP, pthreads), message passing (MPI) for
clusters, and the MapReduce/Spark model for big data. The examples show the one
thing every parallel model must get right — coordinating updates to shared
state — and let you measure the speedup.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `omp_hello.c` | C + OpenMP | A parallel region; threads set by `OMP_NUM_THREADS` |
| `omp_dotproduct.c` | C + OpenMP | A reduction done right (`reduction`) and wrong (a race) |
| `race_counter.c` | C + pthreads | A data race, fixed three ways; their relative speed |
| `mpi_reduce.c` | C + MPI | Distributed sum with `MPI_Reduce` and with `Send`/`Recv` (optional) |
| `mapreduce_wordcount.py` | Python | The map → shuffle → reduce data flow |

## Prerequisites

`gcc` with OpenMP (`-fopenmp`, included in GCC) and pthreads, `make`, `python3`.
The MPI example additionally needs Open MPI:
`sudo apt install openmpi-bin libopenmpi-dev`.

## 1. OpenMP hello (`omp_hello.c`)

```bash
make omp_hello
OMP_NUM_THREADS=4 ./omp_hello
```

Each thread prints its id. Compile *without* `-fopenmp` and the pragma is
ignored — you get one thread. This is OpenMP's charm: the same source is a
valid serial program.

### Questions
1. Run with `OMP_NUM_THREADS` = 1, 2, 8. Why do the lines appear in a
   different order each time?
2. Build without `-fopenmp`. How many threads now, and why?

## 2. Parallel reduction (`omp_dotproduct.c`)

```bash
make omp_dotproduct
OMP_NUM_THREADS=4 ./omp_dotproduct
```

Computes a dot product serially, in parallel with `reduction(+:s)` (correct),
and in parallel without it (a data race — usually wrong). Then times the
correct version.

**Measure the speedup** (the "Measure Amdahl" exercise):

```bash
for t in 1 2 4 8; do OMP_NUM_THREADS=$t ./omp_dotproduct | grep "took"; done
```

Plot the speedup and fit `p` with `../09-parallel-architectures/amdahl.py`.

### Questions
1. Why is the no-reduction version wrong? What exactly races?
2. Does the racy version ever give the right answer? Why is "it worked once"
   dangerous reasoning for concurrency?
3. Your dot product likely stops speeding up past a few threads. Is it limited
   by Amdahl's serial fraction, or by memory bandwidth (it reads 800 MB)?

## 3. A data race and three fixes (`race_counter.c`)

```bash
make race_counter && ./race_counter
```

Four threads increment a shared counter 10 million times each (correct total
40,000,000). The naive version loses updates and gives a different wrong total
each run; a mutex and an atomic add are both correct; a per-thread counter
summed at the end is correct and fastest.

### Questions
1. Why does `counter++` lose updates when run by several threads? (Write out
   the load/add/store steps interleaving.)
2. Order mutex, atomic and per-thread by speed and explain the order in terms
   of how much the threads contend.
3. The per-thread version is the same idea as OpenMP's `reduction`. Why is "do
   not share during the loop" the key to fast parallel code?

## 4. MPI (`mpi_reduce.c`, optional)

```bash
make mpi
mpirun -np 4 ./mpi_reduce
```

Four processes each sum a slice of 1..N; `MPI_Reduce` combines the partials,
and the program also rebuilds the total by hand with `MPI_Send`/`MPI_Recv`.

### Questions
1. There is no shared memory here. How do the ranks combine their results?
2. `MPI_Reduce` on P processes can finish in `log₂P` message steps (a tree).
   How many steps does the hand-written `Send`/`Recv` version take?

## 5. MapReduce (`mapreduce_wordcount.py`)

```bash
python3 mapreduce_wordcount.py
```

Counts words via map → shuffle → reduce — the model behind Hadoop and Spark.

### Questions
1. Which step (map, shuffle, reduce) is the one that moves data across the
   network on a real cluster, and why is it often the bottleneck?
2. The reduce here is `+`. What property must a reduce function have so the
   framework can apply it in any order and in parallel (hint: associative and
   commutative)?

## Going further

- **GPU:** in Google Colab, compare NumPy (CPU) and CuPy (GPU) for a
  4096×4096 matrix product, including the time to copy data to the GPU.
- **Spark:** `pip install pyspark`, then run the one-liner from the script on a
  large text file and open the Spark UI (port 4040) to see the DAG.
- **Containers:** `docker run --rm -it ubuntu bash` starts in well under a
  second — compare with booting a full virtual machine.
