# count_ones.s - count the set bits of an unsigned int, in RISC-V assembly.
#
# Chapter 13, "Try It Yourself". A leaf function (it calls nothing), so it
# needs no stack frame. It follows the calling convention: the argument comes
# in a0 and the result is returned in a0.
#
#   int count_ones(unsigned x);
#
# Called from asm_main.c. See the Makefile for the build.
#
# Bonus: with the Zbb extension (-march=rv64gc_zbb) the compiler would use the
# single `cpop` instruction instead of this loop.

        .section .text
        .global count_ones
count_ones:
        # The RV64 ABI passes a 32-bit 'unsigned' sign-extended into the
        # 64-bit a0, so 0xFFFFFFFF would arrive as 64 one-bits. Zero-extend
        # back to the true 32-bit value before counting.
        slli  a0, a0, 32
        srli  a0, a0, 32
        li    a1, 0           # count = 0
.loop:
        beqz  a0, .done       # while (x != 0)
        andi  a2, a0, 1       #   bit = x & 1
        add   a1, a1, a2      #   count += bit
        srli  a0, a0, 1       #   x >>= 1   (logical shift: unsigned)
        j     .loop
.done:
        mv    a0, a1          # return count
        ret
