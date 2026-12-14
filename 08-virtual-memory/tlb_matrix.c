/*
 * tlb_matrix.c - the TLB, and why column access also strains it.
 *
 * Chapter 8, Sections 8.4 and 8.7.4. Every memory access must first translate
 * a virtual address to a physical one. The TLB caches recent translations; a
 * TLB miss means walking the page table, which is slow. The TLB only covers a
 * limited "reach" (entries x page size, often a few MB with 4 KB pages).
 *
 * We sum an N x N matrix of doubles row-wise and column-wise. Row-wise access
 * stays within a page for many elements. Column-wise access jumps a whole row
 * (here one row = several pages) on every step, so consecutive accesses land
 * on different pages and blow past the TLB reach - on top of the cache misses
 * of Chapter 4. This is why the column walk is dramatically slower for a large
 * matrix. Use 'perf stat -e dTLB-load-misses' to see the translations miss.
 *
 * Run with an optional N on the command line (default 4096 -> 128 MB).
 */
#include <stdio.h>
#include <stdlib.h>
#include "timer.h"

int main(int argc, char **argv)
{
    int n = (argc > 1) ? atoi(argv[1]) : 4096;
    size_t elems = (size_t)n * n;
    double *a = malloc(elems * sizeof *a);
    if (!a) { perror("malloc"); return 1; }

    for (size_t i = 0; i < elems; i++) a[i] = 1.0;

    long page = 4096;
    double row_bytes = (double)n * sizeof(double);
    printf("%d x %d doubles = %zu MB. One row = %.0f bytes = %.1f pages.\n\n",
           n, n, elems * sizeof(double) / (1024 * 1024),
           row_bytes, row_bytes / page);

    /* Row-wise: good locality, friendly to both cache and TLB. */
    double t0 = now_sec();
    double s = 0;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++)
            s += a[(size_t)i * n + j];
    double t_row = now_sec() - t0;
    do_not_optimise(&s);

    /* Column-wise: every step jumps one row -> new page almost every time. */
    t0 = now_sec();
    s = 0;
    for (int j = 0; j < n; j++)
        for (int i = 0; i < n; i++)
            s += a[(size_t)i * n + j];
    double t_col = now_sec() - t0;
    do_not_optimise(&s);

    printf("row-wise sum   : %7.3f s\n", t_row);
    printf("column-wise sum: %7.3f s   (%.1fx slower)\n",
           t_col, t_col / t_row);
    printf("\nConfirm the cause with hardware counters (Linux):\n");
    printf("  perf stat -e dTLB-loads,dTLB-load-misses,cache-misses ./tlb_matrix\n");
    printf("The column walk shows far more dTLB-load-misses. Try huge pages:\n");
    printf("add madvise(a, bytes, MADV_HUGEPAGE) after malloc and compare.\n");

    free(a);
    return 0;
}
