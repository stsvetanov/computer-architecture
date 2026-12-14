# fib.s - recursive Fibonacci in RISC-V assembly, done by the book.
#
# Chapter 13, Section 13.6 and "Try It Yourself". This is a NON-leaf function:
# it calls itself, so it must follow the calling convention carefully. It
# saves the return address `ra` and the callee-saved registers it uses (s0, s1)
# on the stack, keeps the stack 16-byte aligned, and restores them before
# returning.
#
#   int fib(int n);   // fib(0)=0, fib(1)=1, fib(n)=fib(n-1)+fib(n-2)
#
# Called from asm_main.c. Step through it in GDB (see README) to watch the
# stack grow and shrink with the recursion.

        .section .text
        .global fib
fib:
        addi  sp, sp, -32     # allocate a 32-byte frame (aligned)
        sd    ra, 24(sp)      # save return address
        sd    s0, 16(sp)      # save callee-saved regs we will clobber
        sd    s1, 8(sp)

        li    t0, 2
        blt   a0, t0, .base   # if (n < 2) return n

        mv    s0, a0          # s0 = n
        addi  a0, s0, -1
        call  fib             # a0 = fib(n-1)
        mv    s1, a0          # s1 = fib(n-1)   (survives the next call)
        addi  a0, s0, -2
        call  fib             # a0 = fib(n-2)
        add   a0, a0, s1      # a0 = fib(n-1) + fib(n-2)
        j     .ret

.base:
        # a0 already holds n (0 or 1), which is the answer
.ret:
        ld    ra, 24(sp)      # restore
        ld    s0, 16(sp)
        ld    s1, 8(sp)
        addi  sp, sp, 32      # free the frame
        ret
