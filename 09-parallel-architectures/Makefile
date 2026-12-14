# Chapter 9 - Parallel Computer Architectures
#
#   make        build the C programs
#   make run    build and run everything
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = false_sharing vectorize

.PHONY: all run clean
all: $(BINS)

# false sharing needs threads
false_sharing: false_sharing.c
	$(CC) $(CFLAGS) -pthread -o $@ $<

# vectorisation needs -O3 and the machine's SIMD instructions
vectorize: vectorize.c
	$(CC) -O3 -march=native -Wall -Wextra -std=gnu11 -I../common -o $@ $<

run: all
	@echo "===== amdahl.py ====="; python3 amdahl.py; echo
	@echo "===== topology.py ====="; python3 topology.py; echo
	@echo "===== false_sharing ====="; ./false_sharing; echo
	@echo "===== vectorize ====="; ./vectorize

clean:
	rm -f $(BINS)
