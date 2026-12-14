/*
 * flush_reload_timing.c - the timing gap a cache side channel relies on.
 *
 * Chapter 12, Section 12.3 and Figure 12.2. DEFENSIVE DEMONSTRATION ONLY.
 * This program measures ONE thing: how many CPU cycles it takes to read a
 * memory location when it is already in the cache versus when it has just
 * been flushed out to DRAM. That is the fundamental measurement behind
 * Flush+Reload (and behind Spectre/Meltdown's exfiltration step).
 *
 * It is NOT an attack: there is no secret, no covert channel, and nothing is
 * exfiltrated. It simply reproduces the two-humped histogram of Figure 12.2 so
 * you can SEE why a ~200-cycle gap between "cached" and "not cached" is enough
 * for an attacker to read memory indirectly - and therefore why the gap must
 * be defended against. Run it only on your own machine.
 *
 * x86-64 only (uses rdtscp and clflush). Build:
 *   gcc -O2 -o flush_reload_timing flush_reload_timing.c
 */
#include <stdio.h>
#include <stdint.h>
#include <x86intrin.h>

#define SAMPLES 100000
#define BUCKETS 16
#define BUCKET_CYCLES 20          /* each histogram bucket is 20 cycles wide */

static uint8_t probe[4096] __attribute__((aligned(4096)));

/* Time a single read of *addr in CPU cycles, using serialising fences so the
 * timestamp reads bracket exactly the load. */
static inline uint64_t time_read(volatile uint8_t *addr)
{
    unsigned aux;
    _mm_mfence();
    uint64_t t0 = __rdtscp(&aux);
    _mm_lfence();
    (void)*addr;                  /* the load we are timing */
    _mm_lfence();
    uint64_t t1 = __rdtscp(&aux);
    return t1 - t0;
}

static void histogram(const char *label, uint64_t *samples, int n)
{
    int bucket[BUCKETS] = {0};
    uint64_t sum = 0, lo = ~0ull, hi = 0;
    for (int i = 0; i < n; i++) {
        uint64_t c = samples[i];
        sum += c;
        if (c < lo) lo = c;
        if (c > hi) hi = c;
        int b = (int)(c / BUCKET_CYCLES);
        if (b >= BUCKETS) b = BUCKETS - 1;
        bucket[b]++;
    }
    printf("%s  (min %llu, mean %llu, max %llu cycles)\n",
           label, (unsigned long long)lo,
           (unsigned long long)(sum / n), (unsigned long long)hi);
    int peak = 1;
    for (int b = 0; b < BUCKETS; b++) if (bucket[b] > peak) peak = bucket[b];
    for (int b = 0; b < BUCKETS; b++) {
        if (bucket[b] == 0) continue;
        int bars = bucket[b] * 40 / peak;
        printf("  %4d-%4d cyc | %-40.*s %d\n",
               b * BUCKET_CYCLES, (b + 1) * BUCKET_CYCLES - 1,
               bars, "########################################", bucket[b]);
    }
    printf("\n");
}

int main(void)
{
    volatile uint8_t *addr = &probe[1024];
    static uint64_t cached[SAMPLES], flushed[SAMPLES];

    /* Warm up the timestamp counter and the page. */
    for (int i = 0; i < 1000; i++) (void)time_read(addr);

    for (int i = 0; i < SAMPLES; i++) {
        (void)*addr;                 /* ensure the line is cached ... */
        cached[i] = time_read(addr); /* ... and time a cached read */

        _mm_clflush((const void *)addr);  /* evict the line to DRAM ... */
        _mm_mfence();
        flushed[i] = time_read(addr);     /* ... and time an uncached read */
    }

    printf("Access latency of one cache line, 100000 samples each.\n");
    printf("(Figure 12.2: the two humps are the side channel.)\n\n");
    histogram("CACHED   (line present in L1)", cached, SAMPLES);
    histogram("FLUSHED  (line fetched from DRAM)", flushed, SAMPLES);

    printf("The gap between the two humps (often 150-300 cycles) is what lets\n");
    printf("an attacker tell 'was this line accessed?' by timing alone. That\n");
    printf("single bit, repeated, is how transient-execution attacks leak data\n");
    printf("- and why mitigations and constant-time code matter (Section 12.4).\n");
    return 0;
}
