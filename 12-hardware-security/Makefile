# Chapter 12 - Hardware Security
#
#   make        build the C demos
#   make run    build and run the safe demos
#   make clean
#
# The stack-overflow demo is built BOTH with and without the stack protector
# so you can compare them. flush_reload_timing is x86-64 only.

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

.PHONY: all run clean
all: guard_on guard_off constant_time_compare flush_reload_timing

# Same source, two protection settings:
guard_on: stack_overflow.c
	$(CC) -O0 -fstack-protector-all -o $@ $<
guard_off: stack_overflow.c
	$(CC) -O0 -fno-stack-protector -o $@ $<

constant_time_compare: constant_time_compare.c
	$(CC) $(CFLAGS) -o $@ $<

# x86-64 only (rdtscp / clflush)
flush_reload_timing: flush_reload_timing.c
	$(CC) $(CFLAGS) -o $@ $<

run: constant_time_compare flush_reload_timing
	@echo "===== constant_time_compare ====="; ./constant_time_compare; echo
	@echo "===== flush_reload_timing ====="; ./flush_reload_timing; echo
	@echo "===== vulns.sh ====="; ./vulns.sh
	@echo
	@echo "Run the overflow demo yourself to see the protector fire:"
	@echo "  make guard_on guard_off"
	@echo "  ./guard_on 40     # *** stack smashing detected ***"
	@echo "  ./guard_off 40    # likely a segfault"

clean:
	rm -f guard_on guard_off constant_time_compare flush_reload_timing
