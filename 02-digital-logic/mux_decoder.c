/*
 * mux_decoder.c - multiplexers and decoders, built from gates.
 *
 * Chapter 2, Section 2.3.1. A multiplexer ("mux") selects one of several
 * inputs with a set of select lines; a decoder turns an n-bit number into
 * one-hot select lines. These two blocks appear everywhere: the mux is how a
 * CPU picks which register drives a bus (Chapter 3), and the decoder is how a
 * memory selects one word (Section 2.5.1).
 *
 * Wires are ints that are 0 or 1.
 */
#include <stdio.h>

static int NOT(int a)        { return !a; }
static int AND(int a, int b) { return a && b; }
static int OR(int a, int b)  { return a || b; }

/* 2:1 mux. y = s ? b : a, built from gates:  y = (a AND NOT s) OR (b AND s) */
static int mux2(int a, int b, int s)
{
    return OR(AND(a, NOT(s)), AND(b, s));
}

/* 4:1 mux from three 2:1 muxes (a tree). s1 is the high select bit. */
static int mux4(int d0, int d1, int d2, int d3, int s1, int s0)
{
    int lo = mux2(d0, d1, s0);   /* choose within the low pair  */
    int hi = mux2(d2, d3, s0);   /* choose within the high pair */
    return mux2(lo, hi, s1);     /* choose between the pairs    */
}

/* 2:4 decoder. Inputs a1,a0; outputs y0..y3, exactly one of which is 1. */
static void decoder2to4(int a1, int a0, int y[4])
{
    y[0] = AND(NOT(a1), NOT(a0));   /* 00 */
    y[1] = AND(NOT(a1), a0);        /* 01 */
    y[2] = AND(a1, NOT(a0));        /* 10 */
    y[3] = AND(a1, a0);             /* 11 */
}

int main(void)
{
    printf("4:1 multiplexer:  y = d[(s1<<1)|s0]\n");
    printf("s1 s0 | picks | y (with d0..d3 = 1 0 1 1)\n");
    int d0 = 1, d1 = 0, d2 = 1, d3 = 1;
    int d[4] = {d0, d1, d2, d3};
    int ok = 1;
    for (int s1 = 0; s1 <= 1; s1++)
        for (int s0 = 0; s0 <= 1; s0++) {
            int y = mux4(d0, d1, d2, d3, s1, s0);
            int idx = (s1 << 1) | s0;
            ok &= (y == d[idx]);
            printf("  %d  %d |  d%d   | %d\n", s1, s0, idx, y);
        }
    printf("  -> %s\n\n", ok ? "mux selects the right input" : "WRONG");

    printf("2:4 decoder:  exactly one output is high\n");
    printf("a1 a0 | y3 y2 y1 y0\n");
    ok = 1;
    for (int a1 = 0; a1 <= 1; a1++)
        for (int a0 = 0; a0 <= 1; a0++) {
            int y[4];
            decoder2to4(a1, a0, y);
            int hot = (a1 << 1) | a0;
            ok &= (y[hot] == 1 && (y[0] + y[1] + y[2] + y[3]) == 1);
            printf("  %d  %d |  %d  %d  %d  %d\n", a1, a0, y[3], y[2], y[1], y[0]);
        }
    printf("  -> %s\n", ok ? "one-hot output correct" : "WRONG");
    return 0;
}
