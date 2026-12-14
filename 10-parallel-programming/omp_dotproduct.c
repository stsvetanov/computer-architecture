/*
 * omp_dotproduct.c - a parallel reduction, done right and wrong.
 *
 * Chapter 10, Sections 10.2 and 10.3. A dot product sums many independent
 * products - a perfect parallel job, EXCEPT that all threads must add into one
 * running total. If they do that without coordination, they race and the
 * result is wrong. OpenMP's 'reduction(+:sum)' clause gives each thread its
 * own partial sum and adds them up safely at the end.
 *
 * This program computes the same dot product three ways:
 *   1. serial (the reference answer),
 *   2. parallel WITH reduction (correct and fast),
 *   3. parallel WITHOUT reduction (a data race: usually wrong).
 * Then it times the reduction version for the current OMP_NUM_THREADS.
 *
 * Build:  gcc -O2 -fopenmp -o omp_dotproduct omp_dotproduct.c
 * Run:    OMP_NUM_THREADS=4 ./omp_dotproduct
 */
#include <stdio.h>
#include <stdlib.h>
#ifdef _OPENMP
#include <omp.h>
#endif

#define N 50000000      /* 50 million elements */

static double *x, *y;

static double serial(void)
{
    double s = 0.0;
    for (int i = 0; i < N; i++) s += x[i] * y[i];
    return s;
}

static double parallel_reduction(void)
{
    double s = 0.0;
    #pragma omp parallel for reduction(+:s)
    for (int i = 0; i < N; i++) s += x[i] * y[i];
    return s;
}

static double parallel_race(void)
{
    double s = 0.0;
    /* WRONG ON PURPOSE: shared 's' updated with no synchronisation. */
    #pragma omp parallel for
    for (int i = 0; i < N; i++) s += x[i] * y[i];
    return s;
}

static double wtime(void)
{
#ifdef _OPENMP
    return omp_get_wtime();
#else
    return (double)clock() / CLOCKS_PER_SEC;
#endif
}

int main(void)
{
    x = malloc(N * sizeof *x);
    y = malloc(N * sizeof *y);
    if (!x || !y) { perror("malloc"); return 1; }
    for (int i = 0; i < N; i++) { x[i] = 1.0; y[i] = 2.0; }
    /* exact answer = N * (1*2) = 2N */

    int threads = 1;
#ifdef _OPENMP
    #pragma omp parallel
    { int id = omp_get_thread_num(); if (id == 0) threads = omp_get_num_threads(); }
#endif

    double ref = serial();

    double t0 = wtime();
    double red = parallel_reduction();
    double t_red = wtime() - t0;

    double race = parallel_race();

    printf("Dot product of %d elements (exact answer = %.0f)\n\n",
           N, 2.0 * N);
    printf("  serial                 : %.1f\n", ref);
    printf("  parallel + reduction   : %.1f  %s\n",
           red, red == ref ? "(correct)" : "(WRONG)");
    printf("  parallel WITHOUT reduction (race): %.1f  %s\n",
           race, race == ref ? "(happened to match)" : "(WRONG - data race)");
    printf("\nUsing %d thread(s): reduction took %.3f s\n", threads, t_red);
    printf("\nRun again with OMP_NUM_THREADS=1,2,4,8 and watch the reduction\n");
    printf("time fall - then plot the speedup and estimate Amdahl's p\n");
    printf("(see ../09-parallel-architectures/amdahl.py). The racy version\n");
    printf("gives a different wrong answer on most runs.\n");

    free(x); free(y);
    return 0;
}
