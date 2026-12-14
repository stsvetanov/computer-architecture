# Chapter 1 - Introduction
#
#   make        build the C programs
#   make run    build and run them
#   make asm    emit assembly at -O0 and -O2 and count loop instructions
#   make clean  remove build output

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common

BIN = square_sum

.PHONY: all run asm clean
all: $(BIN)

square_sum: square_sum.c
	$(CC) $(CFLAGS) -o $@ $<

run: all
	./square_sum

asm:
	./show_asm.sh

clean:
	rm -f $(BIN)
	rm -rf build
