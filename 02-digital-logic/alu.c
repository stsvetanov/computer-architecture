/*
 * alu.c - a 1-bit ALU slice, and an n-bit ALU built by stacking slices.
 *
 * Chapter 2, Section 2.3.3. This is the classic Patterson & Hennessy ALU.
 * Each 1-bit slice can compute AND, OR, or ADD of its two input bits. A
 * multiplexer (see mux_decoder.c) selects which result leaves the slice.
 * Two control tricks give us everything an integer ALU needs:
 *
 *   - "b_invert": feed NOT b into the adder. With carry-in = 1 at the bottom,
 *     a + (~b) + 1 = a - b in two's complement. So SUB reuses the adder.
 *   - the same inverted-b path computes a < b (via the sign of a - b) and
 *     the NOR needed for logical operations.
 *
 * Operation select:   0 = AND   1 = OR   2 = ADD   3 = SUB
 *
 * We check the n-bit ALU against C's own &, |, +, - for many random inputs.
 */
#include <stdio.h>
#include <stdint.h>

enum { OP_AND = 0, OP_OR = 1, OP_ADD = 2, OP_SUB = 3 };

/* The multiplexer that picks the slice's output (see mux_decoder.c). */
static int mux4(int d0, int d1, int d2, int d3, int sel)
{
    switch (sel & 3) {
        case 0:  return d0;
        case 1:  return d1;
        case 2:  return d2;
        default: return d3;
    }
}

/*
 * One 1-bit ALU slice.
 *   a, b       : the input bits
 *   b_invert   : if 1, use NOT b instead of b (used for SUB)
 *   carry_in   : carry into this slice
 *   op         : which result to output (AND/OR/ADD/SUB share the adder)
 * Returns the result bit; writes the carry-out through *carry_out.
 */
static int alu1(int a, int b, int b_invert, int carry_in, int op,
                int *carry_out)
{
    int bb = b_invert ? !b : b;

    int and_res = a & bb;
    int or_res  = a | bb;

    /* Full adder for a + bb + carry_in */
    int sum  = a ^ bb ^ carry_in;
    int cout = (a & bb) | (carry_in & (a ^ bb));
    *carry_out = cout;

    /* ADD and SUB both come out of the adder; AND/OR are the logic paths. */
    return mux4(and_res, or_res, sum, sum, op);
}

/* n-bit ALU: stack n slices, rippling the carry. Returns result; sets the
 * zero flag through *zero. For SUB we invert b and inject carry-in = 1. */
static uint64_t alu(uint64_t a, uint64_t b, int op, int n, int *zero)
{
    int b_invert = (op == OP_SUB);
    int carry = (op == OP_SUB) ? 1 : 0;   /* the "+1" of two's complement */
    uint64_t result = 0;
    for (int i = 0; i < n; i++) {
        int ai = (a >> i) & 1;
        int bi = (b >> i) & 1;
        int co;
        int r = alu1(ai, bi, b_invert, carry, op, &co);
        result |= (uint64_t)r << i;
        carry = co;
    }
    if (n < 64) result &= ((uint64_t)1 << n) - 1;
    *zero = (result == 0);
    return result;
}

int main(void)
{
    const int N = 16;                 /* 16-bit ALU */
    const uint64_t mask = ((uint64_t)1 << N) - 1;
    const char *names[] = {"AND", "OR ", "ADD", "SUB"};

    /* A deterministic pseudo-random sweep (no library needed). */
    uint64_t seed = 0x1234;
    int errors = 0, zero_seen = 0, tests = 0;
    for (int t = 0; t < 40000; t++) {
        seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
        uint64_t a = (seed >> 16) & mask;
        seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
        uint64_t b = (seed >> 16) & mask;

        for (int op = 0; op <= 3; op++) {
            int zero;
            uint64_t got = alu(a, b, op, N, &zero);
            uint64_t want;
            switch (op) {
                case OP_AND: want = (a & b) & mask; break;
                case OP_OR:  want = (a | b) & mask; break;
                case OP_ADD: want = (a + b) & mask; break;
                default:     want = (a - b) & mask; break;
            }
            if (got != want) errors++;
            if (zero != (want == 0)) errors++;
            if (zero) zero_seen = 1;
            tests++;
        }
    }

    printf("16-bit ALU, operations AND/OR/ADD/SUB\n");
    printf("Sample:\n");
    for (int op = 0; op <= 3; op++) {
        int zero;
        uint64_t a = 0xF0F0, b = 0x0FF0;
        uint64_t r = alu(a, b, op, N, &zero);
        printf("  %04llx %s %04llx = %04llx  (zero=%d)\n",
               (unsigned long long)a, names[op], (unsigned long long)b,
               (unsigned long long)r, zero);
    }
    printf("\n%d random checks against C &,|,+,- : %s\n",
           tests, errors == 0 ? "all correct" : "WRONG");
    printf("zero flag exercised: %s\n", zero_seen ? "yes" : "no");
    return 0;
}
