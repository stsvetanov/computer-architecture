/*
 * branch_prediction.c - the cost of a mispredicted branch.
 *
 * Chapter 3, Section 3.6 (and revisited in Chapter 11). A deep pipeline must
 * guess which way a branch will go before it knows the answer. A correct
 * guess is free; a wrong guess throws away the work in the pipeline and costs
 * ~15-20 cycles.
 *
 * We sum the elements of an array that are >= a threshold, using an if inside
 * the loop. We run it on the SAME data in two orders:
 *
 *   - sorted    : the branch is taken for a long run, then not taken for a
 *                 long run. The predictor learns it almost perfectly.
 *   - shuffled  : the branch goes each way at random. The predictor is right
 *                 about half the time, and every miss costs a flush.
 *
 * Same instructions, same number of iterations, same answer - only the data
 * order differs. The shuffled version is typically several times slower.
 *
 * Then a BRANCHLESS version computes the same sum with no data-dependent
 * branch (using a mask), so its speed no longer depends on the data order.
 * This is the "conditional move" trick the compiler often applies for you.
 */
#include <stdio.h>
#include <stdlib.h>
#include "timer.h"

#define N (1 << 20)          /* 1,048,576 elements */

/* Branchy: the if is a data-dependent branch. */
static long sum_if(const int *a, int n, int threshold)
{
    long s = 0;
    for (int i = 0; i < n; i++)
        if (a[i] >= threshold)
            s += a[i];
    return s;
}

/* Branchless: build a mask (0 or -1) and AND it with the value. No branch
 * depends on the data, so misprediction cannot happen. */
static long sum_branchless(const int *a, int n, int threshold)
{
    long s = 0;
    for (int i = 0; i < n; i++) {
        int take = -(a[i] >= threshold);   /* 0 or -1 (all ones) */
        s += a[i] & take;
    }
    return s;
}

static void shuffle(int *a, int n)
{
    for (int i = n - 1; i > 0; i--) {
        int j = rand() % (i + 1);
        int t = a[i]; a[i] = a[j]; a[j] = t;
    }
}

static double timed(long (*f)(const int *, int, int),
                    const int *a, int n, int thr, long *out)
{
    double t0 = now_sec();
    long s = 0;
    for (int r = 0; r < 100; r++) s += f(a, n, thr);
    double t = now_sec() - t0;
    *out = s;
    return t;
}

int main(void)
{
    int *a = malloc(N * sizeof *a);
    if (!a) { perror("malloc"); return 1; }

    srand(1);                     /* fixed seed: reproducible */
    for (int i = 0; i < N; i++)
        a[i] = rand() % 256;      /* values 0..255 */
    int threshold = 128;          /* about half the elements pass */

    long s;
    /* Sorted data: predictable branch. */
    /* (sort ascending with a simple counting sort since values are 0..255) */
    int count[256] = {0};
    for (int i = 0; i < N; i++) count[a[i]]++;
    int k = 0;
    for (int v = 0; v < 256; v++)
        for (int c = 0; c < count[v]; c++) a[k++] = v;

    double t_sorted = timed(sum_if, a, N, threshold, &s);
    long sorted_sum = s;

    /* Same data, shuffled: unpredictable branch. */
    shuffle(a, N);
    double t_shuf = timed(sum_if, a, N, threshold, &s);
    long shuf_sum = s;

    /* Branchless, on the shuffled data. */
    double t_bl = timed(sum_branchless, a, N, threshold, &s);
    long bl_sum = s;

    printf("Summing elements >= %d of %d ints, 100 repetitions:\n",
           threshold, N);
    printf("  branchy, sorted data    : %7.3f s\n", t_sorted);
    printf("  branchy, shuffled data  : %7.3f s   <- mispredictions here\n",
           t_shuf);
    printf("  branchless, shuffled    : %7.3f s\n", t_bl);
    printf("\n");
    printf("  sorted is %.2fx faster than shuffled (same work!)\n",
           t_shuf / t_sorted);
    printf("  branchless removes the data dependence: %.2fx vs branchy sorted\n",
           t_shuf / t_bl);
    printf("  (sums must match: sorted=%ld shuffled=%ld branchless=%ld)\n",
           sorted_sum, shuf_sum, bl_sum);

    free(a);
    return 0;
}
