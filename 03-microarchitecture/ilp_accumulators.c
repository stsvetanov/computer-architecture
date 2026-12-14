/*
 * ilp_accumulators.c - instruction-level parallelism and dependency chains.
 *
 * Chapter 3, Sections 3.5-3.7. A modern core is superscalar and out of order:
 * it can start several instructions per cycle, as long as they do not depend
 * on each other. This program sums the same array of doubles two ways:
 *
 *   sum_1acc : one accumulator. Each addition must wait for the previous one
 *              to finish, because they all write the same variable. This is a
 *              dependency chain; its speed is limited by the *latency* of the
 *              floating-point adder (a few cycles).
 *
 *   sum_4acc : four independent accumulators, added together at the end.
 *              Four additions can now be in flight at once, so the core is
 *              limited by the adder's *throughput* instead of its latency.
 *
 * On a typical x86-64 core sum_4acc is roughly 3-4x faster, even though it
 * does exactly the same number of additions. That gap is ILP you can see.
 *
 * Build with -O2 (NOT -ffast-math): we want the compiler to keep the additions
 * in program order so the dependency chain is real.
 */
#include <stdio.h>
#include "timer.h"

#define N      4096          /* 32 KB of doubles: fits in L1, so we measure
                                computation, not memory traffic */
#define REPEAT 200000

/* Sum with a single accumulator: a latency-bound dependency chain. */
static double sum_1acc(const double *a)
{
    double s = 0.0;
    for (int i = 0; i < N; i++)
        s += a[i];
    return s;
}

/* Sum with four independent accumulators: exposes instruction-level
 * parallelism so the out-of-order core can overlap the additions. */
static double sum_4acc(const double *a)
{
    double s0 = 0.0, s1 = 0.0, s2 = 0.0, s3 = 0.0;
    for (int i = 0; i < N; i += 4) {
        s0 += a[i + 0];
        s1 += a[i + 1];
        s2 += a[i + 2];
        s3 += a[i + 3];
    }
    return (s0 + s1) + (s2 + s3);
}

int main(void)
{
    static double a[N];
    for (int i = 0; i < N; i++)
        a[i] = 1.0 + (i & 7) * 0.5;   /* some non-trivial values */

    /* Warm up the cache and the branch predictor. */
    volatile double sink = 0.0;
    sink += sum_1acc(a);
    sink += sum_4acc(a);

    double t0 = now_sec();
    double r1 = 0.0;
    for (int r = 0; r < REPEAT; r++) r1 += sum_1acc(a);
    double t1 = now_sec();
    double r4 = 0.0;
    for (int r = 0; r < REPEAT; r++) r4 += sum_4acc(a);
    double t2 = now_sec();

    do_not_optimise(&r1);
    do_not_optimise(&r4);

    double time1 = t1 - t0, time4 = t2 - t1;
    double adds = (double)N * REPEAT;

    printf("Array: %d doubles, repeated %d times (%.1e additions each)\n",
           N, REPEAT, adds);
    printf("  1 accumulator : %7.3f s  (%.2f ns per add)\n",
           time1, time1 / adds * 1e9);
    printf("  4 accumulators: %7.3f s  (%.2f ns per add)\n",
           time4, time4 / adds * 1e9);
    printf("  speedup from ILP: %.2fx\n", time1 / time4);
    printf("  (checksum %.1f vs %.1f - should match)\n", r1, r4);
    return 0;
}
