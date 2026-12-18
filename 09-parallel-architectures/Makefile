# Chapter 9 - Parallel Computer Architectures
#
#   make               build the C programs
#   make run           build and run everything (short runs)
#   make check-scalar  prove that the scalar reference of simd_bench contains
#                      no packed (SIMD) instructions
#   make cuda          build the optional CUDA example (needs nvcc + an NVIDIA GPU
#                      to run; nothing else in this chapter needs a GPU)
#   make clean

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=gnu11 -I../common
NVCC    ?= nvcc

BINS = false_sharing vectorize simd_bench

.PHONY: all run clean check-scalar cuda
all: $(BINS)

# false sharing needs threads
false_sharing: false_sharing.c
	$(CC) $(CFLAGS) -pthread -o $@ $<

# vectorisation needs -O3 and the machine's SIMD instructions
vectorize: vectorize.c
	$(CC) -O3 -march=native -Wall -Wextra -std=gnu11 -I../common -o $@ $<

# Hand-written intrinsics. NOT -march=native: every SIMD function selects its
# own instruction set with __attribute__((target)), and the program checks at
# run time which ones the CPU has. -fno-tree-vectorize keeps the compiler from
# vectorising the scalar reference behind our back.
simd_bench: simd_bench.c
	$(CC) -O2 -fno-tree-vectorize -Wall -Wextra -std=gnu11 -I../common -o $@ $<

# Packed arithmetic (addps, vpaddb, vfmadd...pd) or ymm/zmm registers inside a
# *_scalar_* function would mean the compiler vectorised the reference.
check-scalar: simd_bench
	@if ! command -v objdump >/dev/null; then echo "objdump not found (binutils)"; exit 0; fi; \
	objdump -d --no-show-raw-insn simd_bench \
	  | awk '/<(add|dot|image)_scalar_[a-z0-9]+>:/{p=1;print;next} /^$$/{p=0} p' > .scalar.dis; \
	n=$$(grep -c '>:$$' .scalar.dis); \
	if grep -E -q '\b(v?(add|sub|mul|div|max|min)p[sd]|v?p(add|sub|mul)[a-z]*|vfn?m(add|sub)[0-9]*p[sd])\b|[yz]mm' .scalar.dis; then \
	  echo "FAIL: packed instructions in the scalar reference:"; \
	  grep -E '\b(v?(add|sub|mul|div|max|min)p[sd]|v?p(add|sub|mul)[a-z]*|vfn?m(add|sub)[0-9]*p[sd])\b|[yz]mm' .scalar.dis; \
	  rm -f .scalar.dis; exit 1; \
	fi; rm -f .scalar.dis; echo "OK: $$n scalar functions, no packed instructions"

cuda: cuda/simt_demo.cu
	@command -v $(NVCC) >/dev/null || { echo "nvcc not found: the CUDA example is optional (the web lab needs no GPU)"; exit 0; }; \
	$(NVCC) -O2 -o cuda/simt_demo cuda/simt_demo.cu && echo "built cuda/simt_demo"

run: all
	@echo "===== amdahl.py ====="; python3 amdahl.py; echo
	@echo "===== topology.py ====="; python3 topology.py; echo
	@echo "===== false_sharing ====="; ./false_sharing -i 20000000 -l all; echo
	@echo "===== vectorize ====="; ./vectorize; echo
	@echo "===== simd_bench ====="; ./simd_bench --detect; ./simd_bench --n 65536 --iters 500; echo
	@echo "===== simd_model.py ====="; python3 simd_model.py; echo
	@echo "===== simt.py ====="; python3 simt.py; echo
	@echo "===== wormhole.py ====="; python3 wormhole.py; echo
	@echo "===== hpc_htc.py ====="; python3 hpc_htc.py; echo
	@echo "===== mesi.py ====="; python3 mesi.py

clean:
	rm -f $(BINS) cuda/simt_demo .scalar.dis
