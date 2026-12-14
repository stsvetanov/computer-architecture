/*
 * pointer_chase.c - measure the memory hierarchy, one level at a time.
 *
 * Chapter 4, "Try It Yourself". We walk a randomly shuffled cyclic list of
 * indices inside an array of a given size. Each step reads the next index
 * from the array, so the address of the next load depends on the value just
 * read. That data dependence defeats the hardware prefetcher: the CPU cannot
 * guess where we are going next, so each access pays the full latency of
 * whichever level of the hierarchy the array currently lives in.
 *
 * Run it for a range of sizes and you will see the latency per access step up
 * as the working set outgrows the L1, then the L2, then the L3 cache, and
 * finally main memory (Figure 4.5). The step points tell you your cache
 * sizes - compare with ./01-introduction/cpu_info.sh.
 *
 * This is the same thing the lmbench tool 'lat_mem_rd' measures.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "timer.h"

/* Build a single random cycle over indices 0..n-1 using Sattolo's algorithm.
 * Sattolo's shuffle of the identity array produces a permutation that is one
 * single n-cycle, so following next[idx] visits every slot exactly once
 * before returning to the start - a cyclic linked list with no short loops. */
static void make_cycle(uint32_t *next, size_t n, unsigned seed)
{
    for (size_t i = 0; i < n; i++)
        next[i] = (uint32_t)i;
    for (size_t i = n - 1; i > 0; i--) {
        seed = seed * 1103515245u + 12345u;
        size_t j = seed % i;                 /* 0 <= j < i (note: < i) */
        uint32_t t = next[i]; next[i] = next[j]; next[j] = t;
    }
}

static double measure(size_t n_bytes)
{
    size_t n = n_bytes / sizeof(uint32_t);
    if (n < 16) n = 16;
    uint32_t *next = malloc(n * sizeof *next);
    if (!next) { perror("malloc"); exit(1); }

    make_cycle(next, n, 12345u);

    /* Number of steps: enough to get a stable timing regardless of size. */
    size_t steps = 30 * 1000 * 1000;

    /* Warm up (also brings small arrays into cache). */
    uint32_t idx = 0;
    for (size_t s = 0; s < n; s++) idx = next[idx];

    double t0 = now_sec();
    idx = 0;
    for (size_t s = 0; s < steps; s++)
        idx = next[idx];
    double t = now_sec() - t0;
    do_not_optimise(&idx);

    free(next);
    return t / (double)steps * 1e9;   /* nanoseconds per access */
}

int main(void)
{
    printf("Pointer-chase latency vs working-set size\n");
    printf("(each access depends on the previous one, so the prefetcher\n");
    printf(" cannot help; the number is the latency of one random load)\n\n");
    printf("%12s %14s\n", "size", "ns / access");
    printf("%12s %14s\n", "----", "-----------");

    /* 4 KB up to 256 MB, doubling each time. */
    for (size_t kb = 4; kb <= 256u * 1024u; kb *= 2) {
        size_t bytes = kb * 1024;
        double ns = measure(bytes);
        if (kb < 1024)
            printf("%10zu KB %14.2f\n", kb, ns);
        else
            printf("%10zu MB %14.2f\n", kb / 1024, ns);
        fflush(stdout);
    }

    printf("\nLook for steps: small sizes hit L1 (~1 ns), then L2, then L3,\n");
    printf("then DRAM (often 60-120 ns). The size at each step is roughly\n");
    printf("the capacity of that cache level.\n");
    return 0;
}
