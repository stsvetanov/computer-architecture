/*
 * false_sharing.c - when independent variables fight over a cache line.
 *
 * Chapter 9, Sections 9.5.2 (cache coherence) and 9.5.3 (false sharing).
 * Caches move data in 64-byte lines, and the coherence protocol (MESI) works
 * per line. If two threads update two different variables that happen to sit
 * in the SAME cache line, every update by one thread invalidates the line in
 * the other's cache, even though they never touch the same variable. The line
 * ping-pongs between cores and everything slows to a crawl. This is "false
 * sharing".
 *
 * Each thread increments its own counter ITERS times. The data layouts:
 *
 *   packed   the counters are adjacent in an array: 8 longs share each line
 *            (FALSE sharing)
 *   padded   each counter is followed by padding bytes that push the next one
 *            onto another line (the textbook fix: struct { long v; char pad[56]; })
 *   aligned  each counter is declared _Alignas(64) (alignas(64) in C++11), so
 *            the COMPILER places every counter at the start of its own line
 *   local    each thread counts in a variable on its own stack and writes the
 *            shared result once at the end (the "better" fix of Section 9.5.3)
 *   shared   all threads atomically increment ONE counter: TRUE sharing. The
 *            threads really do need the same data, so coherence traffic is
 *            unavoidable (and the result is still correct).
 *
 * The counters are volatile so that every increment is a real load and store
 * to memory (to the cache), as in the textbook example.
 *
 * Usage:
 *   ./false_sharing                       8 threads, 10^8 increments each,
 *                                         packed vs padded vs aligned
 *   ./false_sharing -t 4 -i 20000000 -l packed,padded,local,shared
 *   ./false_sharing -a spread             pin threads to CPUs (Linux)
 *   ./false_sharing --perf                read hardware counters (Linux perf,
 *                                         if the kernel allows it)
 *   ./false_sharing --json                machine-readable output (web lab)
 *
 * Build with -pthread (see the Makefile). On Linux, `perf c2c record/report`
 * identifies the contended cache line directly.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <unistd.h>
#include "timer.h"

#ifdef __linux__
#include <sched.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <linux/perf_event.h>
#endif

#define MAX_THREADS 64
#define CACHELINE   64

/* ---- the data layouts ---- */

/* Packed: the counters in a row -> 8 longs share each 64-byte line. */
static volatile long packed[MAX_THREADS] __attribute__((aligned(CACHELINE)));

/* Padded: each counter is followed by enough bytes to fill its line. */
typedef struct {
    volatile long value;
    char pad[CACHELINE - sizeof(long)];
} padded_counter;
static padded_counter padded[MAX_THREADS];

/* Aligned: the compiler puts each counter at the start of its own line. */
typedef struct {
    _Alignas(CACHELINE) volatile long value;
} aligned_counter;
static aligned_counter aligned[MAX_THREADS];

/* Local: one result slot per thread, written only once. */
static long local_result[MAX_THREADS];

/* Shared: one counter for everybody (true sharing). */
static long shared_counter;

enum { L_PACKED, L_PADDED, L_ALIGNED, L_LOCAL, L_SHARED, NLAYOUTS };
static const char *LAYOUT_NAME[NLAYOUTS] =
    {"packed", "padded", "aligned", "local", "shared"};
static const char *LAYOUT_DESC[NLAYOUTS] = {
    "false sharing: adjacent counters in one line",
    "manual padding: one counter per line",
    "_Alignas(64): one counter per line",
    "thread-local counting, one final write",
    "true sharing: one atomic counter",
};

static long iters = 100000000L;
static int nthreads = 8;
static int affinity = 0;            /* 0 none, 1 compact, 2 spread */
static int affinity_ok = 1;
static long ncpus = 1;

/* ---- thread affinity (Linux only) ---- */
static void pin_self(long id)
{
#ifdef __linux__
    if (!affinity) return;
    long step = affinity == 2 && nthreads < ncpus ? ncpus / nthreads : 1;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET((int)((id * step) % ncpus), &set);
    if (sched_setaffinity(0, sizeof set, &set) != 0) affinity_ok = 0;
#else
    (void)id;
    if (affinity) affinity_ok = 0;
#endif
}

/* ---- the workers: identical loops, different addresses ---- */
static void *packed_worker(void *arg)
{
    long id = (long)arg;
    pin_self(id);
    for (long i = 0; i < iters; i++)
        packed[id]++;
    return NULL;
}

static void *padded_worker(void *arg)
{
    long id = (long)arg;
    pin_self(id);
    for (long i = 0; i < iters; i++)
        padded[id].value++;
    return NULL;
}

static void *aligned_worker(void *arg)
{
    long id = (long)arg;
    pin_self(id);
    for (long i = 0; i < iters; i++)
        aligned[id].value++;
    return NULL;
}

static void *local_worker(void *arg)
{
    long id = (long)arg;
    pin_self(id);
    volatile long count = 0;          /* on this thread's own stack */
    for (long i = 0; i < iters; i++)
        count++;
    local_result[id] = count;         /* one write to shared memory */
    return NULL;
}

static void *shared_worker(void *arg)
{
    long id = (long)arg;
    pin_self(id);
    for (long i = 0; i < iters; i++)
        __atomic_fetch_add(&shared_counter, 1, __ATOMIC_RELAXED);
    return NULL;
}

static void *(*const WORKER[NLAYOUTS])(void *) =
    {packed_worker, padded_worker, aligned_worker, local_worker, shared_worker};

/* ---- optional hardware performance counters (Linux perf_event_open) ---- */
#define NCOUNTERS 4
static const char *COUNTER_NAME[NCOUNTERS] =
    {"cycles", "instructions", "cache_misses", "l1d_load_misses"};

typedef struct { int fd[NCOUNTERS]; int ok; } perf_t;

static void perf_open(perf_t *p)
{
    p->ok = 0;
    for (int k = 0; k < NCOUNTERS; k++) p->fd[k] = -1;
#ifdef __linux__
    static const struct { unsigned type; unsigned long long config; } EV[NCOUNTERS] = {
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES},
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS},
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_CACHE_MISSES},
        {PERF_TYPE_HW_CACHE, PERF_COUNT_HW_CACHE_L1D |
                             (PERF_COUNT_HW_CACHE_OP_READ << 8) |
                             (PERF_COUNT_HW_CACHE_RESULT_MISS << 16)},
    };
    for (int k = 0; k < NCOUNTERS; k++) {
        struct perf_event_attr a;
        memset(&a, 0, sizeof a);
        a.size = sizeof a;
        a.type = EV[k].type;
        a.config = EV[k].config;
        a.disabled = 1;
        a.inherit = 1;                /* count the threads we create, too */
        a.exclude_kernel = 1;
        a.exclude_hv = 1;
        p->fd[k] = (int)syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
        if (p->fd[k] >= 0) p->ok = 1;
    }
#endif
}

static void perf_ctl(perf_t *p, int on)
{
#ifdef __linux__
    for (int k = 0; k < NCOUNTERS; k++)
        if (p->fd[k] >= 0) {
            if (on) ioctl(p->fd[k], PERF_EVENT_IOC_RESET, 0);
            ioctl(p->fd[k], on ? PERF_EVENT_IOC_ENABLE : PERF_EVENT_IOC_DISABLE, 0);
        }
#else
    (void)p; (void)on;
#endif
}

static void perf_read(perf_t *p, long long out[NCOUNTERS])
{
    for (int k = 0; k < NCOUNTERS; k++) {
        out[k] = -1;
        long long v;
        if (p->fd[k] >= 0 && read(p->fd[k], &v, sizeof v) == (ssize_t)sizeof v)
            out[k] = v;
    }
}

/* ---- one measurement ---- */
typedef struct {
    double seconds;
    int correct;
    long long counters[NCOUNTERS];
} result_t;

static void reset_counters(void)
{
    for (int i = 0; i < MAX_THREADS; i++) {
        packed[i] = 0; padded[i].value = 0; aligned[i].value = 0;
        local_result[i] = 0;
    }
    shared_counter = 0;
}

static int check(int layout, int t)
{
    for (int i = 0; i < t; i++) {
        long v = layout == L_PACKED ? packed[i] : layout == L_PADDED ? padded[i].value
               : layout == L_ALIGNED ? aligned[i].value
               : layout == L_LOCAL ? local_result[i] : iters;
        if (v != iters) return 0;
    }
    return layout != L_SHARED || shared_counter == (long)t * iters;
}

static result_t run(int layout, int t, perf_t *perf)
{
    pthread_t th[MAX_THREADS];
    result_t r;
    reset_counters();
    if (perf) perf_ctl(perf, 1);
    double t0 = now_sec();
    for (long i = 0; i < t; i++)
        pthread_create(&th[i], NULL, WORKER[layout], (void *)i);
    for (int i = 0; i < t; i++)
        pthread_join(th[i], NULL);
    r.seconds = now_sec() - t0;
    if (perf) { perf_ctl(perf, 0); perf_read(perf, r.counters); }
    else for (int k = 0; k < NCOUNTERS; k++) r.counters[k] = -1;
    r.correct = check(layout, t);
    return r;
}

static void usage(const char *prog)
{
    fprintf(stderr,
        "usage: %s [-t threads] [-i iterations] [-l layout,...|all]\n"
        "          [-a none|compact|spread] [--perf] [--no-baseline] [--json]\n"
        "layouts: packed padded aligned local shared\n", prog);
}

int main(int argc, char **argv)
{
    int want[NLAYOUTS] = {1, 1, 1, 0, 0};
    int json = 0, use_perf = 0, baseline = 1;

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--json")) json = 1;
        else if (!strcmp(a, "--perf")) use_perf = 1;
        else if (!strcmp(a, "--no-baseline")) baseline = 0;
        else if (v && !strcmp(a, "-t")) { nthreads = atoi(v); i++; }
        else if (v && !strcmp(a, "-i")) { iters = atol(v); i++; }
        else if (v && !strcmp(a, "-a")) {
            affinity = !strcmp(v, "compact") ? 1 : !strcmp(v, "spread") ? 2
                     : !strcmp(v, "none") ? 0 : -1;
            if (affinity < 0) { usage(argv[0]); return 2; }
            i++;
        } else if (v && !strcmp(a, "-l")) {
            char buf[128];
            memset(want, 0, sizeof want);
            snprintf(buf, sizeof buf, "%s", v);
            for (char *tok = strtok(buf, ","); tok; tok = strtok(NULL, ",")) {
                int found = 0;
                for (int k = 0; k < NLAYOUTS; k++)
                    if (!strcmp(tok, LAYOUT_NAME[k]) || !strcmp(tok, "all")) {
                        want[k] = 1; found = 1;
                    }
                if (!found) { usage(argv[0]); return 2; }
            }
            i++;
        } else { usage(argv[0]); return 2; }
    }
    if (nthreads < 1 || nthreads > MAX_THREADS || iters < 1) {
        usage(argv[0]); return 2;
    }
    ncpus = sysconf(_SC_NPROCESSORS_ONLN);
    if (ncpus < 1) ncpus = 1;
    long line = CACHELINE;
#ifdef _SC_LEVEL1_DCACHE_LINESIZE
    long l = sysconf(_SC_LEVEL1_DCACHE_LINESIZE);
    if (l > 0) line = l;
#endif

    perf_t perf, *pp = NULL;
    if (use_perf) { perf_open(&perf); if (perf.ok) pp = &perf; }

    /* Reference: ONE thread, alone on its line, does the same work. With
     * perfect scaling every layout would finish in this time. */
    double t1 = 0;
    if (baseline) t1 = run(L_PADDED, 1, NULL).seconds;

    result_t res[NLAYOUTS];
    for (int k = 0; k < NLAYOUTS; k++)
        if (want[k]) res[k] = run(k, nthreads, pp);
    double t_packed = want[L_PACKED] ? res[L_PACKED].seconds : 0;
    const double total = (double)nthreads * (double)iters;

    if (json) {
        printf("{\"threads\": %d, \"iters\": %ld, \"cpus\": %ld, "
               "\"cache_line\": %ld, \"affinity\": \"%s\", \"affinity_applied\": %s, "
               "\"perf_requested\": %s, \"perf_available\": %s, "
               "\"baseline_1thread_s\": %.6f, \"layouts\": {",
               nthreads, iters, ncpus, line,
               affinity == 1 ? "compact" : affinity == 2 ? "spread" : "none",
               affinity && affinity_ok ? "true" : "false",
               use_perf ? "true" : "false", pp ? "true" : "false", t1);
        printf("\"packed_bytes_between\": %zu, \"padded_size\": %zu, \"aligned_size\": %zu}, "
               "\"results\": [", sizeof(long), sizeof(padded_counter),
               sizeof(aligned_counter));
        int first = 1;
        for (int k = 0; k < NLAYOUTS; k++) {
            if (!want[k]) continue;
            result_t *r = &res[k];
            printf("%s{\"layout\": \"%s\", \"desc\": \"%s\", \"time_s\": %.6f, "
                   "\"throughput\": %.4e, \"correct\": %s",
                   first ? "" : ", ", LAYOUT_NAME[k], LAYOUT_DESC[k], r->seconds,
                   total / r->seconds, r->correct ? "true" : "false");
            if (t_packed > 0) printf(", \"speedup_vs_packed\": %.3f", t_packed / r->seconds);
            if (t1 > 0) printf(", \"parallel_speedup\": %.3f, \"efficiency\": %.3f",
                               nthreads * t1 / r->seconds, t1 / r->seconds);
            if (pp) {
                printf(", \"counters\": {");
                for (int c = 0; c < NCOUNTERS; c++)
                    printf("%s\"%s\": %lld", c ? ", " : "", COUNTER_NAME[c], r->counters[c]);
                printf("}");
            }
            printf("}");
            first = 0;
        }
        printf("]}\n");
        return 0;
    }

    printf("%d threads, each incrementing its own counter %ld times.\n",
           nthreads, iters);
    printf("Cache line: %ld bytes. sizeof(packed counter) = %zu bytes (%ld per line);\n",
           line, sizeof(long), line / (long)sizeof(long));
    printf("sizeof(padded counter) = %zu, sizeof(aligned counter) = %zu "
           "(one per line).\n", sizeof(padded_counter), sizeof(aligned_counter));
    if (affinity)
        printf("Thread affinity: %s (%s).\n", affinity == 1 ? "compact" : "spread",
               affinity_ok ? "applied" : "NOT supported here");
    if (t1 > 0)
        printf("One thread alone: %.3f s (the time every layout would need "
               "with perfect scaling)\n", t1);
    printf("\n");
    for (int k = 0; k < NLAYOUTS; k++) {
        if (!want[k]) continue;
        printf("%-8s (%-40s): %7.3f s  %8.1f M increments/s%s\n",
               LAYOUT_NAME[k], LAYOUT_DESC[k], res[k].seconds,
               total / res[k].seconds / 1e6, res[k].correct ? "" : "  WRONG COUNT");
    }
    if (want[L_PACKED] && want[L_PADDED])
        printf("  -> padding is %.2fx faster, purely by moving the counters apart\n",
               t_packed / res[L_PADDED].seconds);
    if (use_perf) {
        if (!pp) printf("\nHardware counters are not available here (no perf "
                        "support in this kernel/container, or\nperf_event_paranoid "
                        "forbids it).\n");
        else {
            printf("\nHardware counters (measured, summed over all threads):\n");
            printf("  %-8s %14s %14s %14s %14s\n", "layout", COUNTER_NAME[0],
                   COUNTER_NAME[1], COUNTER_NAME[2], COUNTER_NAME[3]);
            for (int k = 0; k < NLAYOUTS; k++) {
                if (!want[k]) continue;
                printf("  %-8s", LAYOUT_NAME[k]);
                for (int c = 0; c < NCOUNTERS; c++) printf(" %14lld", res[k].counters[c]);
                printf("\n");
            }
        }
    }
    printf("\nOn Linux, 'perf c2c record/report' identifies the contended\n");
    printf("cache line directly.\n");
    return 0;
}
