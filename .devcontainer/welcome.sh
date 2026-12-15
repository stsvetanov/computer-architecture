#!/usr/bin/env bash
# Runs once after the Dev Container is created: shows which tools are
# available and how to get started. It changes nothing.

echo
echo "Computer Architecture Dev Container - installed tools:"
for t in gcc g++ make gdb python3 nasm ghdl mpicc mpirun \
         riscv64-linux-gnu-gcc qemu-riscv64; do
  if command -v "$t" >/dev/null 2>&1; then
    printf '  %-24s %s\n' "$t" "$("$t" --version 2>/dev/null | head -n 1)"
  else
    printf '  %-24s MISSING\n' "$t"
  fi
done
python3 -c 'import numpy; print("  %-24s %s" % ("numpy", numpy.__version__))' \
  2>/dev/null || echo "  numpy                    MISSING"

cat <<'EOF'

Get started (Terminal > Run Task... lists the same commands):
  make build-all        compile every C chapter
  make test             run all regression tests (simulators, web server,
                        chapters, VHDL)
  make web              start the web laboratory -> http://localhost:8000
  make -C 04-caches-memory-hierarchy run   run one chapter's examples

EOF
