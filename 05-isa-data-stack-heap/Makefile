# Chapter 5 - The ISA Level: Instructions, Data, Stack and Heap
#
#   make        build everything (needs nasm for the addressing example)
#   make run    build and run all examples
#   make clean
#
# If you do not have nasm, `make no-asm` builds everything except the
# addressing-modes example.

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common
NASM    ?= nasm

CBINS = endianness float_demo integers stack_recursion alignment

.PHONY: all run no-asm clean
all: $(CBINS) addressing

endianness:      endianness.c ;      $(CC) $(CFLAGS) -o $@ $<
float_demo:      float_demo.c ;      $(CC) $(CFLAGS) -o $@ $<
integers:        integers.c ;        $(CC) $(CFLAGS) -o $@ $<
stack_recursion: stack_recursion.c ; $(CC) $(CFLAGS) -o $@ $<
alignment:       alignment.c ;       $(CC) $(CFLAGS) -o $@ $<

# The assembly example: assemble with nasm, then link with the C driver.
addressing_modes.o: addressing_modes.asm
	$(NASM) -f elf64 $< -o $@
addressing: addressing_main.c addressing_modes.o
	$(CC) $(CFLAGS) -o $@ addressing_main.c addressing_modes.o

no-asm: $(CBINS)

run: all
	@for b in $(CBINS) addressing; do \
		echo "===== $$b ====="; ./$$b; echo; done
	@echo "===== float_demo.py ====="; python3 float_demo.py; echo
	@echo "===== utf8.py ====="; python3 utf8.py

clean:
	rm -f $(CBINS) addressing addressing_modes.o
