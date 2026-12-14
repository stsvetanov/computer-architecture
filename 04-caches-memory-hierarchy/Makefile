# Chapter 4 - Caches and the Memory Hierarchy
#
#   make        build the C programs
#   make run    build and run them (the pointer chase takes ~30 s)
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = pointer_chase loop_order transpose

.PHONY: all run clean
all: $(BINS)

pointer_chase: pointer_chase.c
	$(CC) $(CFLAGS) -o $@ $<
loop_order: loop_order.c
	$(CC) $(CFLAGS) -o $@ $<
transpose: transpose.c
	$(CC) $(CFLAGS) -o $@ $<

run: all
	@echo "===== loop_order ====="; ./loop_order; echo
	@echo "===== transpose ====="; ./transpose; echo
	@echo "===== cache_sim.py demo ====="; python3 cache_sim.py demo; echo
	@echo "===== pointer_chase (slow) ====="; ./pointer_chase

clean:
	rm -f $(BINS)
