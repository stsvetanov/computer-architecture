/*
 * adder.c - a full adder and an n-bit ripple-carry adder, from gates.
 *
 * Chapter 2, Section 2.3.2 and Figure 2.2. A full adder adds three bits
 * (a, b and a carry-in) and produces a sum bit and a carry-out. Chain n of
 * them, feeding each carry-out into the next carry-in, and you get an n-bit
 * adder - exactly the "ripple-carry adder" of Figure 2.2.
 *
 * We then check the hardware against C's own '+' for every pair of 8-bit
 * numbers (all 65536 combinations), and we measure how far the carry has to
 * ripple, which is why this simple adder is slow for wide words.
 */
#include <stdio.h>
#include <stdint.h>

static int XOR(int a, int b) { return a ^ b; }
static int AND(int a, int b) { return a & b; }
static int OR(int a, int b)  { return a | b; }

/* One full adder.  sum = a XOR b XOR cin;  cout = majority(a,b,cin). */
static void full_adder(int a, int b, int cin, int *sum, int *cout)
{
    int ab = XOR(a, b);
    *sum  = XOR(ab, cin);
    *cout = OR(AND(a, b), AND(cin, ab));
}

/*
 * n-bit ripple-carry adder. Adds a + b (n bits each, bit 0 = least
 * significant) plus an incoming carry. Returns the carry-out and, through
 * *max_ripple, the index of the highest bit position where the carry-out
 * was 1 - a measure of how far the carry had to travel.
 */
static uint64_t ripple_add(uint64_t a, uint64_t b, int n, int cin,
                           int *cout, int *max_ripple)
{
    uint64_t result = 0;
    int carry = cin;
    *max_ripple = 0;
    for (int i = 0; i < n; i++) {
        int ai = (a >> i) & 1;
        int bi = (b >> i) & 1;
        int s, co;
        full_adder(ai, bi, carry, &s, &co);
        result |= (uint64_t)s << i;
        if (co) *max_ripple = i + 1;   /* carry rippled past bit i */
        carry = co;
    }
    *cout = carry;
    return result;
}

int main(void)
{
    printf("Full adder truth table:\n");
    printf("a b cin | sum cout\n");
    for (int a = 0; a <= 1; a++)
        for (int b = 0; b <= 1; b++)
            for (int cin = 0; cin <= 1; cin++) {
                int s, co;
                full_adder(a, b, cin, &s, &co);
                printf("%d %d  %d  |  %d   %d\n", a, b, cin, s, co);
            }

    /* Exhaustive check of an 8-bit adder against the compiler's '+'. */
    printf("\nChecking 8-bit ripple-carry adder against C '+' ...\n");
    int errors = 0, worst = 0;
    for (int a = 0; a < 256; a++)
        for (int b = 0; b < 256; b++) {
            int cout, ripple;
            uint64_t got = ripple_add(a, b, 8, 0, &cout, &ripple);
            uint64_t want = (uint64_t)(a + b) & 0xFF;
            int want_cout = (a + b) > 255;
            if (got != want || cout != want_cout) errors++;
            if (ripple > worst) worst = ripple;
        }
    printf("  all 65536 sums %s (worst-case carry ripple reached bit %d)\n",
           errors == 0 ? "correct" : "WRONG", worst);
    printf("  -> the carry can ripple through all 8 stages (e.g. 255 + 1),\n");
    printf("     so an n-bit ripple adder takes time proportional to n.\n");
    return 0;
}
