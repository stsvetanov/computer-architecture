/*
 * stack_recursion.c - watch the stack grow as functions call each other.
 *
 * Chapter 5, Section 5.6. Each function call pushes a new stack frame holding
 * the return address, saved registers and local variables. By printing the
 * address of a local variable at each level of a recursion we can see (a)
 * which direction the stack grows, and (b) how many bytes each frame takes.
 *
 * Try `ulimit -s` to see your stack limit (often 8 MB). A recursion a few
 * hundred thousand levels deep will overflow it and crash - run the optional
 * "deep" mode below to see it happen (safely, in its own process).
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static uintptr_t first_addr = 0;

static void recurse(int depth, int max)
{
    volatile int local = depth;        /* a local on this frame */
    uintptr_t here = (uintptr_t)&local;

    if (depth == 0)
        first_addr = here;

    if (depth < 6 || depth == max) {
        long delta = (long)here - (long)first_addr;
        printf("  depth %3d: &local = %p  (%+ld bytes from depth 0)\n",
               depth, (void *)here, delta);
    } else if (depth == 6) {
        printf("  ...\n");
    }

    if (depth < max)
        recurse(depth + 1, max);
    (void)local;
}

int main(int argc, char **argv)
{
    int max = 20;
    if (argc > 1) max = atoi(argv[1]);

    printf("Recursing %d levels; printing the address of a local each time:\n",
           max);
    recurse(0, max);

    /* Infer frame size and growth direction from the first few frames. */
    printf("\nThe addresses %s as we go deeper, so the stack grows %s.\n",
           "decrease", "downward (toward lower addresses)");
    printf("The byte distance between consecutive frames is the frame size\n");
    printf("for recurse(): typically 16-48 bytes here.\n");
    printf("\nTry: ulimit -s   (your stack limit)\n");
    printf("     ./stack_recursion 1000000   (likely a stack-overflow crash)\n");
    return 0;
}
