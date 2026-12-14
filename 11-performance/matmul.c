/*
 * matmul.c - the same matrix product, made faster step by step.
 *
 * Chapter 11, Section 11.7 and Figure 11.5 / Table 11.2. Matrix multiplication
 * is the "hello world" of optimisation. The arithmetic never changes - only
 * how we walk memory - yet each version explains one chapter of this book:
 *
 *   ijk  (naive)   : the inner loop walks a COLUMN of B, one element per cache
 *                    line. Terrible locality (Chapter 4).
 *   ikj  (reorder) : swap the two inner loops so the inner loop walks ROWS of
 *                    B and C. Now every cache line is fully used, and the
 *                    compiler can vectorise the inner loop (Chapters 4, 9).
 *   blocked        : process the matrices in tiles that fit in cache, so each
 *                    block of B is reused many times before eviction
 *                    (Chapter 4, cache blocking).
 *
 * We report GFLOP/s for each and check them against the naive result.
 *
 * Build:  gcc -O3 -march=native -o matmul matmul.c
 * Run:    ./matmul [N] [block]      (defaults N=1024, block=64)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "timer.h"

static void ijk(const double *A, const double *B, double *C, int n)
{
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++) {
            double s = 0.0;
            for (int k = 0; k < n; k++)
                s += A[i*n+k] * B[k*n+j];     /* B walked down a column */
            C[i*n+j] = s;
        }
}

static void ikj(const double *A, const double *B, double *C, int n)
{
    memset(C, 0, (size_t)n*n*sizeof(double));
    for (int i = 0; i < n; i++)
        for (int k = 0; k < n; k++) {
            double a = A[i*n+k];
            for (int j = 0; j < n; j++)
                C[i*n+j] += a * B[k*n+j];     /* B and C walked along rows */
        }
}

static void blocked(const double *A, const double *B, double *C, int n, int bs)
{
    memset(C, 0, (size_t)n*n*sizeof(double));
    for (int ii = 0; ii < n; ii += bs)
      for (int kk = 0; kk < n; kk += bs)
        for (int jj = 0; jj < n; jj += bs)
          for (int i = ii; i < ii+bs && i < n; i++)
            for (int k = kk; k < kk+bs && k < n; k++) {
                double a = A[i*n+k];
                for (int j = jj; j < jj+bs && j < n; j++)
                    C[i*n+j] += a * B[k*n+j];
            }
}

static double gflops(int n, double seconds)
{
    return 2.0 * n * n * n / seconds / 1e9;   /* 2 n^3 flops */
}

static int close_enough(const double *X, const double *Y, int n)
{
    for (int i = 0; i < n*n; i += (n*n/997 + 1))
        if (X[i] < Y[i] - 1e-6 || X[i] > Y[i] + 1e-6) return 0;
    return 1;
}

int main(int argc, char **argv)
{
    int n  = (argc > 1) ? atoi(argv[1]) : 1024;
    int bs = (argc > 2) ? atoi(argv[2]) : 64;

    size_t bytes = (size_t)n*n*sizeof(double);
    double *A = malloc(bytes), *B = malloc(bytes);
    double *C = malloc(bytes), *ref = malloc(bytes);
    if (!A||!B||!C||!ref){ perror("malloc"); return 1; }
    for (int i = 0; i < n*n; i++){ A[i] = (i%7)*0.5; B[i] = (i%5)*0.25; }

    printf("Matrix product, N = %d (%zu MB per matrix), block = %d\n\n",
           n, bytes/(1024*1024), bs);

    double t0 = now_sec(); ijk(A,B,ref,n); double t_ijk = now_sec()-t0;
    printf("  ijk  (naive)      : %7.3f s  %6.2f GFLOP/s   (baseline)\n",
           t_ijk, gflops(n,t_ijk));

    t0 = now_sec(); ikj(A,B,C,n); double t_ikj = now_sec()-t0;
    printf("  ikj  (loop order) : %7.3f s  %6.2f GFLOP/s   %.1fx  %s\n",
           t_ikj, gflops(n,t_ikj), t_ijk/t_ikj,
           close_enough(C,ref,n)?"ok":"WRONG");

    t0 = now_sec(); blocked(A,B,C,n,bs); double t_blk = now_sec()-t0;
    printf("  blocked (bs=%d)   : %7.3f s  %6.2f GFLOP/s   %.1fx  %s\n",
           bs, t_blk, gflops(n,t_blk), t_ijk/t_blk,
           close_enough(C,ref,n)?"ok":"WRONG");

    printf("\nBlock-size sweep (blocked version):\n");
    for (int b = 16; b <= 256; b *= 2) {
        t0 = now_sec(); blocked(A,B,C,n,b); double t = now_sec()-t0;
        printf("  bs = %3d : %6.2f GFLOP/s\n", b, gflops(n,t));
    }
    printf("\nThe best block size makes a tile of B (bs*bs doubles) fit in your\n");
    printf("L1/L2 cache (lscpu). Compare the peak here with NumPy:\n");
    printf("  python3 matmul_numpy.py %d\n", n);

    free(A);free(B);free(C);free(ref);
    return 0;
}
