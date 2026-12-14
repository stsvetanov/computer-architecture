# common/

Shared helpers used by several chapters.

| File | Purpose |
|------|---------|
| `timer.h` | A tiny monotonic timer (`now_sec()`) and a `do_not_optimise()` compiler barrier, used by the C timing experiments. Chapters include it with `-I../common`. |

`timer.h` uses `clock_gettime(CLOCK_MONOTONIC, ...)`, which is the right clock
for measuring elapsed time (it never jumps backward). See
`11-performance/timing_pitfalls.c` for why the barrier matters.
