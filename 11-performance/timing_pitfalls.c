/*
 * timing_pitfalls.c - how to measure time, and how not to.
 *
 * Chapter 11, Section 11.3. Measuring how long code takes is full of traps.
 * This program demonstrates three of them:
 *
 *   1. Clock resolution: how small a interval can you even measure?
 *   2. Dead-code elimination: if you compute a result and never use it, the
 *      optimiser deletes the whole computation, and you "measure" 0 seconds.
 *      The fix is a compiler barrier (do_not_optimise in common/timer.h).
 *   3. Warm-up and variance: the first run is slower (cold cache, CPU not yet
 *      at full clock), and runs vary, so report the BEST of several runs.
 *
 * Build:  gcc -O2 -o timing_pitfalls timing_pitfalls.c
 */
#include <stdio.h>
#include <math.h>
#include "timer.h"

#define N 2000000

/* A loop with a real result. */
static double work(void)
{
    double s = 0.0;
    for (int i = 1; i < N; i++)
        s += sqrt((double)i);
    return s;
}

int main(void)
{
    /* 1. Clock resolution: time nothing, repeatedly, and see the smallest
     *    non-zero gap. */
    double min_gap = 1e9;
    for (int i = 0; i < 1000; i++) {
        double a = now_sec();
        double b = now_sec();
        double g = b - a;
        if (g > 0 && g < min_gap) min_gap = g;
    }
    printf("1. Clock resolution ~ %.1f ns (smallest gap between two reads)\n\n",
           min_gap * 1e9);

    /* 2. Dead-code elimination. We compute work() but, in the "wrong" case,
     *    never use it. At -O2 the compiler can delete the call entirely. */
    double t0 = now_sec();
    double unused = work();
    double t_wrong = now_sec() - t0;
    /* (we deliberately do NOT use 'unused' here) */

    t0 = now_sec();
    double used = work();
    do_not_optimise(&used);          /* barrier: the result must survive */
    double t_right = now_sec() - t0;

    printf("2. Timing a computation whose result is unused vs used:\n");
    printf("   unused result : %8.3f ms  (may be ~0: optimised away!)\n",
           t_wrong * 1e3);
    printf("   used result   : %8.3f ms  (the real cost)\n", t_right * 1e3);
    printf("   (checksum %.1f)\n\n", used);

    /* 3. Warm-up and variance: show the first run vs the best of many. */
    printf("3. Warm-up and variance (best of 5 is the honest number):\n");
    double best = 1e9;
    for (int r = 0; r < 5; r++) {
        t0 = now_sec();
        double s = work();
        do_not_optimise(&s);
        double t = now_sec() - t0;
        printf("   run %d: %8.3f ms%s\n", r, t * 1e3,
               r == 0 ? "  <- first run, often slowest" : "");
        if (t < best) best = t;
    }
    printf("   best : %8.3f ms  <- report this\n", best * 1e3);
    return 0;
}
