# Chapter 3 - Microarchitecture
#
#   make        build the C programs
#   make run    build and run them (and the Python simulator)
#   make perf   run the branch experiment under 'perf stat' (Linux, needs perf)
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = ilp_accumulators branch_prediction

.PHONY: all run perf clean
all: $(BINS)

ilp_accumulators: ilp_accumulators.c
	$(CC) $(CFLAGS) -o $@ $<
branch_prediction: branch_prediction.c
	$(CC) $(CFLAGS) -o $@ $<

run: all
	@echo "===== ilp_accumulators ====="; ./ilp_accumulators; echo
	@echo "===== branch_prediction ====="; ./branch_prediction; echo
	@echo "===== toycpu.py ====="; python3 toycpu.py

perf: branch_prediction
	perf stat -e cycles,instructions,branches,branch-misses ./branch_prediction

clean:
	rm -f $(BINS)
