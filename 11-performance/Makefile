# Chapter 11 - Performance Measurement and Optimisation
#
#   make        build the C programs
#   make run    build and run everything (matmul at N=1024 takes a few seconds)
#   make perf   run matmul under perf stat (Linux)
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

.PHONY: all run perf clean
all: matmul timing_pitfalls

# matmul benefits from -O3 and the machine's SIMD
matmul: matmul.c
	$(CC) -O3 -march=native -Wall -Wextra -std=gnu11 -I../common -o $@ $<

timing_pitfalls: timing_pitfalls.c
	$(CC) $(CFLAGS) -o $@ $< -lm

run: all
	@echo "===== timing_pitfalls ====="; ./timing_pitfalls; echo
	@echo "===== roofline.py ====="; python3 roofline.py; echo
	@echo "===== matmul (N=1024) ====="; ./matmul 1024 64

perf: matmul
	perf stat -e cycles,instructions,L1-dcache-load-misses,LLC-load-misses ./matmul 1024 64

clean:
	rm -f matmul timing_pitfalls
