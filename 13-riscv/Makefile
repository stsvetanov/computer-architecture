# Chapter 13 - From C to Machine Code on RISC-V
#
# The decoder (decode.py) needs only Python and always works.
# The assembly examples need the RISC-V cross toolchain and QEMU:
#   sudo apt install gcc-riscv64-linux-gnu qemu-user
#
#   make decode     run the instruction decoder (no toolchain needed)
#   make hello      build+run hello.s under QEMU
#   make asm        build+run count_ones.s and fib.s via the C driver
#   make run        decode + (if toolchain present) hello + asm
#   make clean

RISCV_CC ?= riscv64-linux-gnu-gcc
QEMU     ?= qemu-riscv64

.PHONY: decode hello asm run clean have-toolchain

decode:
	python3 decode.py

hello:
	$(RISCV_CC) -nostdlib -static -o hello hello.s
	$(QEMU) ./hello

asm:
	$(RISCV_CC) -static -o asm_demo asm_main.c count_ones.s fib.s
	$(QEMU) ./asm_demo

# Disassemble the assembly objects to see pseudo-instruction expansions.
disasm:
	$(RISCV_CC) -c -o count_ones.o count_ones.s
	riscv64-linux-gnu-objdump -d count_ones.o

run: decode
	@if command -v $(RISCV_CC) >/dev/null 2>&1 && command -v $(QEMU) >/dev/null 2>&1; then \
		echo; echo "===== hello.s ====="; $(MAKE) -s hello; \
		echo; echo "===== count_ones.s + fib.s ====="; $(MAKE) -s asm; \
	else \
		echo; echo "RISC-V toolchain/QEMU not found - skipping the assembly examples."; \
		echo "Install with: sudo apt install gcc-riscv64-linux-gnu qemu-user"; \
	fi

clean:
	rm -f hello asm_demo count_ones.o
