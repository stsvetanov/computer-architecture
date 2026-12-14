/*
 * constant_time_compare.c - a timing side channel, and how to close it.
 *
 * Chapter 12, Section 12.3. DEFENSIVE DEMONSTRATION. A naive string compare
 * returns as soon as it finds a mismatching byte. That means a wrong guess
 * that matches the first few bytes takes slightly LONGER than one that fails
 * immediately. An attacker who can time the comparison can therefore recover a
 * secret one byte at a time - a classic timing side channel.
 *
 * We measure the average time of the naive compare for guesses that match 0,
 * 4, 8, ... leading bytes of a secret, and show the time growing with the
 * match length. Then we do the same for a CONSTANT-TIME compare that always
 * examines every byte, and show its time is flat. This is why security code
 * (password/MAC/token checks) must use a constant-time comparison.
 *
 * Build:  gcc -O2 -o constant_time_compare constant_time_compare.c
 */
#include <stdio.h>
#include <string.h>
#include "timer.h"

#define LEN 32

/* Naive: bails out at the first mismatch (leaks where it stopped). */
static int compare_naive(const char *a, const char *b, int n)
{
    for (int i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;           /* early return - the leak */
    return 1;
}

/* Constant-time: OR together the differences of ALL bytes; the running time
 * does not depend on where (or whether) a mismatch occurs. */
static int compare_constant(const char *a, const char *b, int n)
{
    unsigned char diff = 0;
    for (int i = 0; i < n; i++)
        diff |= (unsigned char)(a[i] ^ b[i]);
    return diff == 0;
}

static double time_compare(int (*cmp)(const char *, const char *, int),
                           const char *secret, const char *guess)
{
    volatile int sink = 0;
    const long reps = 2000000;
    double t0 = now_sec();
    for (long r = 0; r < reps; r++)
        sink += cmp(secret, guess, LEN);
    double t = now_sec() - t0;
    (void)sink;
    return t / reps * 1e9;      /* ns per comparison */
}

int main(void)
{
    char secret[LEN + 1];
    memset(secret, 'S', LEN); secret[LEN] = '\0';

    printf("Timing a %d-byte compare vs how many leading bytes match:\n\n", LEN);
    printf("  matching prefix | naive (ns) | constant-time (ns)\n");
    printf("  ----------------+------------+-------------------\n");

    for (int match = 0; match <= LEN; match += 8) {
        char guess[LEN + 1];
        memset(guess, 'S', match);              /* 'match' correct bytes ... */
        memset(guess + match, 'x', LEN - match); /* ... then wrong ones */
        guess[LEN] = '\0';

        double tn = time_compare(compare_naive, secret, guess);
        double tc = time_compare(compare_constant, secret, guess);
        printf("  %15d | %10.2f | %10.2f\n", match, tn, tc);
    }

    printf("\nThe naive column rises with the matching prefix: an attacker can\n");
    printf("see which guesses got further and recover the secret byte by byte.\n");
    printf("The constant-time column is flat - it leaks nothing. Always use a\n");
    printf("constant-time compare for secrets (e.g. crypto_memcmp, timingsafe).\n");
    return 0;
}
