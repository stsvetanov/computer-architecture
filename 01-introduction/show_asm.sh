#!/usr/bin/env bash
#
# show_asm.sh - emit the assembly of square_sum.c at two optimisation levels
# and count the instructions in the body of sum_of_squares().
#
# Usage:  ./show_asm.sh
#
# The generated .s files are written to ./build so you can open them in an
# editor and read them line by line.

set -e
cd "$(dirname "$0")"
mkdir -p build

CC="${CC:-gcc}"

echo "Compiler: $($CC --version | head -1)"
echo

for opt in O0 O2; do
    out="build/square_sum.$opt.s"
    # -fno-asynchronous-unwind-tables -fno-dwarf2-cfi-asm remove the .cfi
    # noise so the listing shows only real instructions.
    $CC -$opt -S -fno-asynchronous-unwind-tables -masm=intel \
        -o "$out" square_sum.c
    # Count instruction lines inside sum_of_squares (between its label and
    # the next label or .size directive). This is a rough but useful count.
    n=$(awk '
        /^sum_of_squares:/ {inside=1; next}
        inside && /^\s*\.(size|globl|type|cfi)/ {next}
        inside && /^[a-zA-Z_.][a-zA-Z0-9_.]*:/ {inside=0}
        inside && /^\s+[a-z]/ {count++}
        END {print count}
    ' "$out")
    echo "-$opt : $n instruction lines in sum_of_squares()  ->  $out"
done

echo
echo "Open the two files in build/ and compare the loop. At -O2 the compiler"
echo "typically unrolls and/or vectorises the loop; at -O0 every variable is"
echo "loaded from and stored to the stack on each iteration."
