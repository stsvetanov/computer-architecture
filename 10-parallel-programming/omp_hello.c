/*
 * omp_hello.c - the smallest OpenMP program.
 *
 * Chapter 10, Section 10.3. OpenMP turns a serial program parallel with
 * compiler directives (#pragma omp ...). The parallel region below is run by
 * a team of threads; each prints its own id out of the total. Set the number
 * of threads with the environment variable OMP_NUM_THREADS.
 *
 * Build WITH OpenMP:     gcc -fopenmp -o omp_hello omp_hello.c
 * Build WITHOUT OpenMP:  gcc -o omp_hello omp_hello.c
 *   (the pragma is ignored and you get one thread - try both!)
 *
 * Run:   OMP_NUM_THREADS=4 ./omp_hello
 */
#include <stdio.h>
#ifdef _OPENMP
#include <omp.h>
#endif

int main(void)
{
#ifdef _OPENMP
    printf("Compiled WITH OpenMP (version date %d)\n", _OPENMP);
#else
    printf("Compiled WITHOUT OpenMP: the pragma below does nothing.\n");
#endif

    #pragma omp parallel
    {
#ifdef _OPENMP
        int id = omp_get_thread_num();
        int n = omp_get_num_threads();
#else
        int id = 0, n = 1;
#endif
        printf("  hello from thread %d of %d\n", id, n);
    }
    return 0;
}
