# Top-level Makefile for the Computer Architecture examples.
#
#   make build-all   compile the C/C++ in every chapter (checks the toolchain)
#   make clean-all   remove all build output
#
# Running the examples is done per chapter (sizes/times vary), e.g.:
#   make -C 04-caches-memory-hierarchy run
#
# Chapters 6 and 7 are Python-only (nothing to compile). Chapter 13's assembly
# needs the RISC-V cross toolchain; `make build-all` skips it (run
# `make -C 13-riscv decode` for the Python decoder).

C_CHAPTERS = \
	01-introduction \
	02-digital-logic \
	03-microarchitecture \
	04-caches-memory-hierarchy \
	05-isa-data-stack-heap \
	08-virtual-memory \
	09-parallel-architectures \
	10-parallel-programming \
	11-performance \
	12-hardware-security

VHDL_DIRS = 02-digital-logic/vhdl 03-microarchitecture/vhdl

# Web interface (Chapter-organised browser visualizer). Override host/port:
#   make web CA_WEB_HOST=127.0.0.1 CA_WEB_PORT=8000
CA_WEB_HOST ?= 127.0.0.1
CA_WEB_PORT ?= 8000

.PHONY: build-all clean-all vhdl-test web $(C_CHAPTERS)

build-all:
	@for d in $(C_CHAPTERS); do \
		echo "=== building $$d ==="; \
		$(MAKE) -C $$d all || exit 1; \
	done
	@echo "All chapters compiled successfully."

# Analyze + run every VHDL testbench (needs GHDL).
vhdl-test:
	@for d in $(VHDL_DIRS); do \
		echo "=== VHDL $$d ==="; \
		$(MAKE) -C $$d test || exit 1; \
	done
	@echo "All VHDL testbenches passed."

# Start the web interface (prefers Flask, falls back to the stdlib server).
web:
	CA_WEB_HOST=$(CA_WEB_HOST) CA_WEB_PORT=$(CA_WEB_PORT) python3 web/server.py

clean-all:
	@for d in $(C_CHAPTERS); do $(MAKE) -C $$d clean; done
	@for d in $(VHDL_DIRS); do $(MAKE) -C $$d clean 2>/dev/null || true; done
	@$(MAKE) -C 13-riscv clean 2>/dev/null || true
