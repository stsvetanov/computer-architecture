/*
 * stack_overflow.c - a buffer overflow, and the defence that stops it.
 *
 * Chapter 12, Section 12.2 and Figure 12.1. THIS IS A DEFENSIVE DEMONSTRATION.
 * It shows *why* compilers add a stack canary, by letting you watch an
 * overflow get caught. It does NOT exploit anything: there is no shellcode and
 * no control-flow hijacking here. Run it only on your own machine.
 *
 * A fixed-size buffer `name[16]` lives on the stack, just below the saved
 * return address (Figure 12.1). Copying a string longer than 16 bytes writes
 * past the buffer and corrupts whatever is above it. The compiler's stack
 * protector places a random "canary" value between the buffer and the return
 * address and checks it before returning; if the canary was overwritten, the
 * program aborts with "*** stack smashing detected ***" instead of returning
 * to a corrupted address.
 *
 * Compile and run it BOTH ways to see the difference:
 *
 *   # with the protector (the default on modern distros):
 *   gcc -O0 -fstack-protector-all -o guard_on  stack_overflow.c
 *   ./guard_on 40        # -> "*** stack smashing detected ***", abort
 *
 *   # without it (what old/again-misconfigured builds look like):
 *   gcc -O0 -fno-stack-protector -o guard_off stack_overflow.c
 *   ./guard_off 40       # -> likely a segfault (corrupted return address)
 *
 * Inspect which protections a binary has with:  checksec --file=guard_on
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void greet(int fill_len)
{
    char name[16];

    /* Build a string of 'A's of the requested length and copy it in. With
     * fill_len > 15 this overflows `name` - the bug we are demonstrating. */
    char *input = malloc(fill_len + 1);
    memset(input, 'A', fill_len);
    input[fill_len] = '\0';

    /* strcpy does no bounds checking: this is the classic vulnerability. */
    strcpy(name, input);

    printf("Hello, %s\n", name);
    free(input);
}

int main(int argc, char **argv)
{
    int len = (argc > 1) ? atoi(argv[1]) : 8;

    printf("buffer size is 16 bytes; copying a %d-byte string into it\n", len);
    if (len <= 15)
        printf("(%d <= 15: fits, no overflow)\n", len);
    else
        printf("(%d > 15: OVERFLOW - watch what the stack protector does)\n",
               len);

    greet(len);

    printf("greet() returned normally.\n");
    return 0;
}
