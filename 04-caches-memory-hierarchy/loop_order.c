/*
 * loop_order.c - why the order you touch memory matters.
 *
 * Chapter 4, Sections 4.2 and 4.8.1, and Figure 4.4. A 2-D array is stored
 * row by row in memory (row-major, as in C). Summing it row by row walks
 * through memory in order, so every byte of each 64-byte cache line is used
 * before the line is evicted - great spatial locality. Summing it column by
 * column jumps a whole row between accesses, touching one element per cache
 * line before moving on - most of each line is wasted.
 *
 * We also repeat the column sum with a row length of 4096 (a power of two)
 * and 4097. With 4096, successive column elements tend to map to the SAME
 * cache set, causing conflict misses; 4097 breaks that alignment and is often
 * noticeably faster. Same data, same number of additions - only the stride
 * and the alignment change.
 */
#include <stdio.h>
#include <stdlib.h>
#include "timer.h"

static double sum_rows(const float *a, int rows, int cols)
{
    double t0 = now_sec();
    double s = 0;
    for (int i = 0; i < rows; i++)
        for (int j = 0; j < cols; j++)
            s += a[(size_t)i * cols + j];
    do_not_optimise(&s);
    return now_sec() - t0;
}

static double sum_cols(const float *a, int rows, int cols)
{
    double t0 = now_sec();
    double s = 0;
    for (int j = 0; j < cols; j++)
        for (int i = 0; i < rows; i++)
            s += a[(size_t)i * cols + j];
    do_not_optimise(&s);
    return now_sec() - t0;
}

static float *make_matrix(int rows, int cols)
{
    float *a = malloc((size_t)rows * cols * sizeof *a);
    if (!a) { perror("malloc"); exit(1); }
    for (size_t i = 0; i < (size_t)rows * cols; i++)
        a[i] = 1.0f;
    return a;
}

int main(void)
{
    const int N = 4096;

    float *a = make_matrix(N, N);
    double tr = sum_rows(a, N, N);
    double tc = sum_cols(a, N, N);
    printf("%d x %d float matrix (%zu MB):\n",
           N, N, (size_t)N * N * sizeof(float) / (1024 * 1024));
    printf("  row-major sum (good locality) : %7.3f s\n", tr);
    printf("  column sum    (bad locality)  : %7.3f s\n", tc);
    printf("  columns are %.1fx slower\n\n", tc / tr);
    free(a);

    /* The power-of-two alignment effect: 4096 vs 4097 columns. */
    printf("Column-sum with a power-of-two vs odd row length:\n");
    for (int cols = 4096; cols <= 4097; cols++) {
        float *m = make_matrix(N, cols);
        double t = sum_cols(m, N, cols);
        printf("  cols = %d : %7.3f s %s\n", cols, t,
               cols == 4096 ? "(conflict misses: columns alias in the cache)"
                            : "(alignment broken: fewer conflicts)");
        free(m);
    }
    printf("\nConfirm with: perf stat -e cache-misses,L1-dcache-load-misses ./loop_order\n");
    return 0;
}
