/*
 * vectorize.c - SIMD: one instruction, many data.
 *
 * Chapter 9, Section 9.7 (and Section 1.5.2). A SIMD instruction applies one
 * operation to a whole vector of values at once - 8 floats per AVX
 * instruction, 16 with AVX-512. Modern compilers do this automatically when
 * you compile with optimisation and tell them which instructions the machine
 * has (-O3 -march=native).
 *
 * We run the same SAXPY (y = a*x + y) two ways: a scalar version where we
 * have DISABLED vectorisation, and an identical loop the compiler is free to
 * vectorise. The vectorised version processes several elements per
 * instruction and is typically 4-8x faster. Same maths, same result.
 *
 * Build with -O3 -march=native (see the Makefile) and add
 * -fopt-info-vec-optimized to see which loops the compiler vectorised.
 */
#include <stdio.h>
#include <stdlib.h>
#include "timer.h"

#define N      (1 << 16)     /* 64K floats, fits in L2 */
#define REPEAT 20000

/* Scalar: the attribute forbids the compiler from vectorising this loop, so
 * it processes one element per instruction. */
__attribute__((optimize("no-tree-vectorize")))
static void saxpy_scalar(float a, const float *x, float *y, int n)
{
    for (int i = 0; i < n; i++)
        y[i] = a * x[i] + y[i];
}

/* Auto: identical loop; the compiler may use SIMD instructions. */
static void saxpy_auto(float a, const float *x, float *y, int n)
{
    for (int i = 0; i < n; i++)
        y[i] = a * x[i] + y[i];
}

int main(void)
{
    static float x[N], y1[N], y2[N];
    for (int i = 0; i < N; i++) { x[i] = 1.0f; y1[i] = y2[i] = 0.0f; }
    float a = 2.0f;

    double t0 = now_sec();
    for (int r = 0; r < REPEAT; r++) saxpy_scalar(a, x, y1, N);
    double t_scalar = now_sec() - t0;

    t0 = now_sec();
    for (int r = 0; r < REPEAT; r++) saxpy_auto(a, x, y2, N);
    double t_auto = now_sec() - t0;

    /* The two results must agree. */
    int same = 1;
    for (int i = 0; i < N; i++) if (y1[i] != y2[i]) { same = 0; break; }

    double flops = 2.0 * N * REPEAT;   /* one multiply + one add per element */
    printf("SAXPY y = a*x + y, %d elements x %d repeats\n\n", N, REPEAT);
    printf("  scalar (no SIMD) : %6.3f s  (%.2f GFLOP/s)\n",
           t_scalar, flops / t_scalar / 1e9);
    printf("  auto-vectorised  : %6.3f s  (%.2f GFLOP/s)\n",
           t_auto, flops / t_auto / 1e9);
    printf("  speedup from SIMD: %.2fx   (results match: %s)\n",
           t_scalar / t_auto, same ? "yes" : "NO");
    printf("\nSee which loops vectorised:\n");
    printf("  gcc -O3 -march=native -fopt-info-vec-optimized vectorize.c\n");
    printf("and look for 'vaddps'/'vfmadd' with ymm/zmm registers on godbolt.org\n");
    return 0;
}
