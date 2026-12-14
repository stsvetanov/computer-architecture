/*
 * race_counter.c - a data race, and three ways to fix it.
 *
 * Chapter 10, Section 10.2. Four threads each add 1 to a shared counter ten
 * million times. The correct total is 40,000,000. We try four versions:
 *
 *   1. naive       : counter++ with no protection. This is a DATA RACE:
 *                    the read-modify-write steps of different threads
 *                    interleave and updates are lost, so the total is too low
 *                    and different every run.
 *   2. mutex       : a lock makes each increment atomic. Correct but slow:
 *                    threads queue up for the lock.
 *   3. atomic      : a hardware atomic add. Correct and faster than a mutex.
 *   4. per-thread  : each thread counts in its own variable, summed at the
 *                    end. Correct and fastest: no sharing during the loop.
 *
 * Build:  gcc -O2 -pthread -o race_counter race_counter.c
 */
#include <stdio.h>
#include <pthread.h>
#include <stdatomic.h>
#include "timer.h"

#define NT     4
#define ITERS  10000000L

/* 'volatile' forces each ++ to be a real load-modify-store. Without it the
 * compiler folds the whole loop into a single add, which would hide the data
 * race this example is meant to show. */
static volatile long   naive_counter;
static long            mutex_counter;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static atomic_long     atomic_counter;
static long            partials[NT];

static void *w_naive(void *a){ (void)a;
    for (long i=0;i<ITERS;i++) naive_counter++;          return NULL; }

static void *w_mutex(void *a){ (void)a;
    for (long i=0;i<ITERS;i++){ pthread_mutex_lock(&mutex);
        mutex_counter++; pthread_mutex_unlock(&mutex); } return NULL; }

static void *w_atomic(void *a){ (void)a;
    for (long i=0;i<ITERS;i++)
        atomic_fetch_add_explicit(&atomic_counter,1,memory_order_relaxed);
    return NULL; }

static void *w_partial(void *a){ long id=(long)a; long local=0;
    for (long i=0;i<ITERS;i++) local++;
    partials[id]=local; return NULL; }

static double run(void *(*fn)(void *))
{
    pthread_t t[NT];
    double t0 = now_sec();
    for (long i=0;i<NT;i++) pthread_create(&t[i],NULL,fn,(void*)i);
    for (int i=0;i<NT;i++)  pthread_join(t[i],NULL);
    return now_sec()-t0;
}

int main(void)
{
    long expected = (long)NT * ITERS;
    printf("%d threads x %ld increments; correct total = %ld\n\n",
           NT, ITERS, expected);

    double t1 = run(w_naive);
    double t2 = run(w_mutex);
    double t3 = run(w_atomic);
    double t4 = run(w_partial);
    long partial_sum = 0;
    for (int i=0;i<NT;i++) partial_sum += partials[i];

    printf("  %-28s total=%-10ld %-18s %.3f s\n",
           "1. naive (racy):", naive_counter,
           naive_counter==expected?"(ok this run)":"(WRONG: lost updates)", t1);
    printf("  %-28s total=%-10ld %-18s %.3f s\n",
           "2. mutex:", mutex_counter,
           mutex_counter==expected?"(correct)":"(WRONG)", t2);
    printf("  %-28s total=%-10ld %-18s %.3f s\n",
           "3. atomic add:", (long)atomic_counter,
           (long)atomic_counter==expected?"(correct)":"(WRONG)", t3);
    printf("  %-28s total=%-10ld %-18s %.3f s\n",
           "4. per-thread + sum:", partial_sum,
           partial_sum==expected?"(correct)":"(WRONG)", t4);

    printf("\nThe naive version loses updates (total < %ld) and differs each\n",
           expected);
    printf("run. Mutex and atomic are correct; per-thread is correct AND\n");
    printf("fastest because the threads do not share anything in the loop.\n");
    return 0;
}
