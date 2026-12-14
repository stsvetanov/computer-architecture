/*
 * square_sum.c - a tiny program whose assembly we read.
 *
 * Chapter 1, "Try It Yourself": compile with
 *     gcc -O0 -S square_sum.c   and   gcc -O2 -S square_sum.c
 * and count the instructions in the loop body in each case. Then paste the
 * function into Compiler Explorer (https://godbolt.org) and compare the
 * x86-64, ARM64 and RISC-V output.
 *
 * The point: one line of C ("s += a[i]*a[i]") turns into very different
 * machine code depending on the compiler and the optimisation level. This
 * is the gap between the language level and the hardware that the whole book
 * is about.
 */
#include <stdio.h>

/* The function we study. Keeping it separate (and not 'static') makes the
 * optimiser emit it as a self-contained block that is easy to find in the
 * assembly listing. */
long sum_of_squares(const int *a, int n)
{
    long s = 0;
    for (int i = 0; i < n; i++)
        s += (long)a[i] * a[i];
    return s;
}

int main(void)
{
    int a[100];
    for (int i = 0; i < 100; i++)
        a[i] = i;                 /* 0, 1, 2, ... 99 */

    long s = sum_of_squares(a, 100);

    /* 0^2 + 1^2 + ... + 99^2 = 99*100*199/6 = 328350 */
    printf("sum of squares 0..99 = %ld (expected 328350)\n", s);
    return 0;
}
