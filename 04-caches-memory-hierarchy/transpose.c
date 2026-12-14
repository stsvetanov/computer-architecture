/*
 * transpose.c - cache blocking (tiling).
 *
 * Chapter 4, Section 4.8.2. Transposing a matrix (B[j][i] = A[i][j]) is hard
 * on a cache: if you read A row by row, you necessarily write B column by
 * column, so one of the two always has a bad stride. For a large matrix,
 * almost every store misses.
 *
 * Blocking fixes this. Instead of transposing the whole matrix at once, we
 * transpose it one small BxB tile at a time. A tile is small enough that the
 * part of A and the part of B it touches both stay in the cache, so each
 * cache line is fully used before it is evicted. This is the same idea that
 * makes blocked matrix multiplication fast in Chapter 11.
 */
#include <stdio.h>
#include <stdlib.h>
#include "timer.h"

static void transpose_naive(const float *A, float *B, int n)
{
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++)
            B[(size_t)j * n + i] = A[(size_t)i * n + j];
}

static void transpose_blocked(const float *A, float *B, int n, int blk)
{
    for (int ii = 0; ii < n; ii += blk)
        for (int jj = 0; jj < n; jj += blk)
            for (int i = ii; i < ii + blk && i < n; i++)
                for (int j = jj; j < jj + blk && j < n; j++)
                    B[(size_t)j * n + i] = A[(size_t)i * n + j];
}

static int check(const float *A, const float *B, int n)
{
    /* spot-check a few elements */
    for (int k = 0; k < 1000; k++) {
        int i = (k * 7919) % n, j = (k * 104729) % n;
        if (B[(size_t)j * n + i] != A[(size_t)i * n + j])
            return 0;
    }
    return 1;
}

int main(void)
{
    const int n = 2048;                 /* 2048x2048 floats = 16 MB each */
    float *A = malloc((size_t)n * n * sizeof *A);
    float *B = malloc((size_t)n * n * sizeof *B);
    if (!A || !B) { perror("malloc"); return 1; }
    for (size_t i = 0; i < (size_t)n * n; i++) A[i] = (float)i;

    double t0 = now_sec();
    transpose_naive(A, B, n);
    double t_naive = now_sec() - t0;
    int ok1 = check(A, B, n);

    printf("Transpose of a %dx%d float matrix (%zu MB):\n",
           n, n, (size_t)n * n * sizeof(float) / (1024 * 1024));
    printf("  naive            : %7.3f s %s\n",
           t_naive, ok1 ? "" : "(WRONG)");

    for (int blk = 8; blk <= 64; blk *= 2) {
        t0 = now_sec();
        transpose_blocked(A, B, n, blk);
        double t = now_sec() - t0;
        int ok = check(A, B, n);
        printf("  blocked, B = %2d  : %7.3f s  (%.2fx faster)%s\n",
               blk, t, t_naive / t, ok ? "" : " (WRONG)");
    }

    printf("\nThe best block size makes the working set (one tile of A plus\n");
    printf("one tile of B) fit comfortably in your L1/L2 cache. Compare with\n");
    printf("your cache sizes from ./01-introduction/cpu_info.sh.\n");

    free(A); free(B);
    return 0;
}
