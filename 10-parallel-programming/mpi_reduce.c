/*
 * mpi_reduce.c - distributed sum with MPI (message passing).
 *
 * Chapter 10, Section 10.4. MPI is the model for clusters: there is no shared
 * memory, so processes cooperate by sending messages. Each of the P processes
 * (ranks 0..P-1) computes a partial sum over its slice of the numbers 1..N,
 * then MPI_Reduce combines the partials onto rank 0. We also show the same
 * result built by hand with MPI_Send / MPI_Recv, to reveal what the
 * collective does underneath.
 *
 * This example is OPTIONAL: it needs an MPI implementation.
 *   sudo apt install openmpi-bin libopenmpi-dev
 *   mpicc -O2 -o mpi_reduce mpi_reduce.c
 *   mpirun -np 4 ./mpi_reduce
 */
#include <stdio.h>
#include <mpi.h>

#define N 1000000       /* sum 1..N = N*(N+1)/2 */

int main(int argc, char **argv)
{
    MPI_Init(&argc, &argv);
    int rank, size;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    /* Each rank sums its slice of 1..N. */
    long start = (long)rank * N / size + 1;
    long end   = (long)(rank + 1) * N / size;
    long partial = 0;
    for (long i = start; i <= end; i++) partial += i;
    printf("rank %d/%d: sum of %ld..%ld = %ld\n",
           rank, size, start, end, partial);

    /* (a) The collective: one call combines all partials onto rank 0. */
    long total = 0;
    MPI_Reduce(&partial, &total, 1, MPI_LONG, MPI_SUM, 0, MPI_COMM_WORLD);

    /* (b) By hand with point-to-point messages, for comparison. */
    long manual = 0;
    if (rank == 0) {
        manual = partial;
        for (int src = 1; src < size; src++) {
            long got;
            MPI_Recv(&got, 1, MPI_LONG, src, 0, MPI_COMM_WORLD,
                     MPI_STATUS_IGNORE);
            manual += got;
        }
    } else {
        MPI_Send(&partial, 1, MPI_LONG, 0, 0, MPI_COMM_WORLD);
    }

    if (rank == 0) {
        long exact = (long)N * (N + 1) / 2;
        printf("\nMPI_Reduce total      = %ld\n", total);
        printf("Send/Recv total       = %ld\n", manual);
        printf("exact N*(N+1)/2       = %ld  %s\n", exact,
               (total == exact && manual == exact) ? "(both correct)"
                                                   : "(MISMATCH)");
    }

    MPI_Finalize();
    return 0;
}
