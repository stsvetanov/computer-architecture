/*
 * timer.h - a tiny monotonic timer shared by the C and C++ examples.
 *
 * Usage:
 *     #include "timer.h"
 *     double t0 = now_sec();
 *     ... work ...
 *     double elapsed = now_sec() - t0;   // seconds, double precision
 *
 * We use CLOCK_MONOTONIC so the clock never jumps backwards when the
 * system time is adjusted. This is the right clock for measuring how long
 * a piece of code takes. See Chapter 11 ("Measuring Time Correctly").
 */
#ifndef CA_TIMER_H
#define CA_TIMER_H

/* Expose clock_gettime()/CLOCK_MONOTONIC from <time.h>. Under a strict
 * standard such as -std=c11, the POSIX symbols are hidden unless we ask for
 * them with this feature-test macro (it must be defined before <time.h>). */
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 199309L
#endif

#include <time.h>

/* Return a monotonic timestamp in seconds. The absolute value is
 * meaningless; only differences between two calls are meaningful. */
static inline double now_sec(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

/* A compiler barrier that stops the optimiser from deleting a result we
 * computed only in order to time it. Pass the address of the value that
 * must be kept alive. Works with GCC and Clang. */
static inline void do_not_optimise(void *p)
{
    __asm__ volatile("" : : "g"(p) : "memory");
}

#endif /* CA_TIMER_H */
