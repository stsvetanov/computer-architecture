# Chapter 2 - Digital Logic Level
#
#   make        build the C programs
#   make run    build and run all of them
#   make clean  remove binaries

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = gates mux_decoder adder alu

.PHONY: all run clean
all: $(BINS)

gates:       gates.c
	$(CC) $(CFLAGS) -o $@ $<
mux_decoder: mux_decoder.c
	$(CC) $(CFLAGS) -o $@ $<
adder:       adder.c
	$(CC) $(CFLAGS) -o $@ $<
alu:         alu.c
	$(CC) $(CFLAGS) -o $@ $<

run: all
	@for b in $(BINS); do echo "===== $$b ====="; ./$$b; echo; done
	@echo "===== sequential.py ====="; python3 sequential.py

clean:
	rm -f $(BINS)
