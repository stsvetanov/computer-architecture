# Chapter 8 - Virtual Memory
#
#   make        build the C programs
#   make run    build and run everything
#   make clean
#
# The C programs use Linux-only features (fork, getrusage). Run under WSL.

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BINS = cow_fork page_faults tlb_matrix

.PHONY: all run clean
all: $(BINS)

cow_fork:    cow_fork.c   ; $(CC) $(CFLAGS) -o $@ $<
page_faults: page_faults.c; $(CC) $(CFLAGS) -o $@ $<
tlb_matrix:  tlb_matrix.c ; $(CC) $(CFLAGS) -o $@ $<

run: all
	@echo "===== cow_fork ====="; ./cow_fork; echo
	@echo "===== page_faults ====="; ./page_faults; echo
	@echo "===== pagetable.py ====="; python3 pagetable.py; echo
	@echo "===== tlb_matrix ====="; ./tlb_matrix

clean:
	rm -f $(BINS)
