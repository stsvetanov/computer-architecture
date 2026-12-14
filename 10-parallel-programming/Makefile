# Chapter 10 - Parallel Programming Models
#
#   make        build the OpenMP and pthreads examples
#   make mpi    build the MPI example (needs mpicc / Open MPI)
#   make run    build and run the core examples
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = omp_hello omp_dotproduct race_counter

.PHONY: all mpi run clean
all: $(BINS)

omp_hello: omp_hello.c
	$(CC) $(CFLAGS) -fopenmp -o $@ $<
omp_dotproduct: omp_dotproduct.c
	$(CC) $(CFLAGS) -fopenmp -o $@ $<
race_counter: race_counter.c
	$(CC) $(CFLAGS) -pthread -o $@ $<

# Optional: needs an MPI implementation (sudo apt install openmpi-bin libopenmpi-dev)
mpi: mpi_reduce.c
	mpicc -O2 -Wall -o mpi_reduce mpi_reduce.c

run: all
	@echo "===== omp_hello (4 threads) ====="; OMP_NUM_THREADS=4 ./omp_hello; echo
	@echo "===== omp_dotproduct (4 threads) ====="; OMP_NUM_THREADS=4 ./omp_dotproduct; echo
	@echo "===== race_counter ====="; ./race_counter; echo
	@echo "===== mapreduce_wordcount.py ====="; python3 mapreduce_wordcount.py

clean:
	rm -f $(BINS) mpi_reduce
