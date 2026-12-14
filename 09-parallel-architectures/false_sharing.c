/*
 * false_sharing.c - when independent variables fight over a cache line.
 *
 * Chapter 9, Sections 9.4 and 9.5. Caches move data in 64-byte lines, and the
 * coherence protocol (MESI) works per line. If two threads update two
 * different variables that happen to sit in the SAME cache line, every update
 * by one thread invalidates the line in the other's cache, even though they
 * never touch the same variable. The line ping-pongs between cores and
 * everything slows to a crawl. This is "false sharing".
 *
 * Each thread increments its own counter 100 million times. In the PACKED
 * version the counters are adjacent in an array (several per cache line); in
 * the PADDED version each counter is pushed onto its own 64-byte line. Same
 * work, but padding is typically several times faster.
 *
 * Build with -pthread (see the Makefile).
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include "timer.h"

#define NTHREADS 8
#define ITERS    100000000L
#define CACHELINE 64

/* Packed: NTHREADS longs in a row -> many share a cache line. */
static volatile long packed[NTHREADS];

/* Padded: each counter sits alone on its own cache line. */
typedef struct {
    volatile long value;
    char pad[CACHELINE - sizeof(long)];
} padded_counter;
static padded_counter padded[NTHREADS];

static void *packed_worker(void *arg)
{
    long id = (long)arg;
    for (long i = 0; i < ITERS; i++)
        packed[id]++;
    return NULL;
}

static void *padded_worker(void *arg)
{
    long id = (long)arg;
    for (long i = 0; i < ITERS; i++)
        padded[id].value++;
    return NULL;
}

static double run(void *(*worker)(void *))
{
    pthread_t t[NTHREADS];
    double t0 = now_sec();
    for (long i = 0; i < NTHREADS; i++)
        pthread_create(&t[i], NULL, worker, (void *)i);
    for (int i = 0; i < NTHREADS; i++)
        pthread_join(t[i], NULL);
    return now_sec() - t0;
}

int main(void)
{
    printf("%d threads, each incrementing its own counter %ld times.\n",
           NTHREADS, ITERS);
    printf("sizeof(packed counters) = %zu bytes (all in a few cache lines)\n",
           sizeof packed);
    printf("sizeof(one padded counter) = %zu bytes (its own cache line)\n\n",
           sizeof(padded_counter));

    double t_packed = run(packed_worker);
    double t_padded = run(padded_worker);

    printf("packed  (false sharing): %6.3f s\n", t_packed);
    printf("padded  (no sharing)   : %6.3f s\n", t_padded);
    printf("  -> padding is %.2fx faster, purely by moving the counters apart\n",
           t_packed / t_padded);
    printf("\nOn Linux, 'perf c2c record/report' identifies the contended\n");
    printf("cache line directly.\n");
    return 0;
}
