/*
 * asm_main.c - C driver that calls the RISC-V assembly routines.
 *
 * Chapter 13. Links against count_ones.s and fib.s and checks their results,
 * demonstrating that hand-written assembly interoperates with C through the
 * calling convention (arguments in a0, a1, ...; result in a0).
 *
 * Build and run (needs the cross toolchain + QEMU, see README):
 *   riscv64-linux-gnu-gcc -static -o asm_demo asm_main.c count_ones.s fib.s
 *   qemu-riscv64 ./asm_demo
 */
#include <stdio.h>

int count_ones(unsigned x);   /* count_ones.s */
int fib(int n);               /* fib.s */

int main(void)
{
    unsigned tests[] = {0u, 1u, 0xFFu, 0xFFFFFFFFu, 0x5555u};
    int expect[]     = {0,  1,  8,     32,           8};

    printf("count_ones (RISC-V assembly):\n");
    int ok = 1;
    for (int i = 0; i < 5; i++) {
        int got = count_ones(tests[i]);
        ok &= (got == expect[i]);
        printf("  count_ones(0x%08X) = %2d (expect %2d) %s\n",
               tests[i], got, expect[i], got == expect[i] ? "" : "<- WRONG");
    }

    printf("\nfib (RISC-V assembly, recursive):\n");
    int fib_expect[] = {0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55};
    for (int n = 0; n <= 10; n++) {
        int got = fib(n);
        ok &= (got == fib_expect[n]);
        printf("  fib(%2d) = %3d %s\n", n, got,
               got == fib_expect[n] ? "" : "<- WRONG");
    }

    printf("\n%s\n", ok ? "All assembly routines correct."
                        : "Some results are WRONG.");
    return ok ? 0 : 1;
}
