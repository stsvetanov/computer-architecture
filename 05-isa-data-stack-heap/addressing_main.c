/*
 * addressing_main.c - C driver for addressing_modes.asm.
 *
 * Calls each hand-written assembly routine and checks the result, so you can
 * see that the different addressing modes compute what the comments claim.
 * See addressing_modes.asm for the assembly and the explanation of each mode.
 */
#include <stdio.h>

/* These are implemented in addressing_modes.asm. */
long asm_immediate(void);
long asm_register_add(long a, long b);
long asm_load_global(void);
long asm_array_elem(long *arr, long i);
long asm_sum(long *arr, long n);

int main(void)
{
    long arr[] = {10, 20, 30, 40, 50};
    long n = sizeof arr / sizeof arr[0];

    printf("immediate    : asm_immediate()        = %ld (expect 1234)\n",
           asm_immediate());
    printf("register     : asm_register_add(7, 5) = %ld (expect 12)\n",
           asm_register_add(7, 5));
    printf("direct        : asm_load_global()      = %ld (expect 42)\n",
           asm_load_global());
    printf("base+index   : asm_array_elem(arr, 2) = %ld (expect 30)\n",
           asm_array_elem(arr, 2));
    printf("indexed loop : asm_sum(arr, %ld)        = %ld (expect 150)\n",
           n, asm_sum(arr, n));

    return 0;
}
