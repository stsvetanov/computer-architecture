/*
 * integers.c - two's complement, wraparound, and signed vs unsigned.
 *
 * Chapter 5, Section 5.5.2. Computers store signed integers in two's
 * complement: the top bit has negative weight, so an 8-bit byte represents
 * -128..127 and the same bit pattern 0xFF is 255 as unsigned or -1 as signed.
 * Arithmetic is modular: it wraps around at the ends of the range. This
 * program shows the wrap points and a classic signed/unsigned pitfall.
 */
#include <stdio.h>
#include <stdint.h>
#include <limits.h>

int main(void)
{
    /* The same byte, two interpretations. */
    uint8_t u = 0xFF;
    int8_t  s;
    __builtin_memcpy(&s, &u, 1);
    printf("bit pattern 0xFF  = %u unsigned,  %d signed (two's complement)\n",
           u, s);

    /* Unsigned wraparound: 255 + 1 = 0 (mod 256). */
    uint8_t a = 255;
    printf("\n8-bit unsigned wraps: 255 + 1 = %u\n", (uint8_t)(a + 1));

    /* Signed wraparound at the max. (Done on uint8_t to avoid C's undefined
     * signed overflow; the bit pattern is what a real 8-bit adder produces.) */
    int8_t smax = 127;
    uint8_t raw = (uint8_t)smax + 1;      /* 128 as a bit pattern */
    int8_t wrapped;
    __builtin_memcpy(&wrapped, &raw, 1);
    printf("8-bit signed wraps:   127 + 1 = %d (overflow to the negatives)\n",
           wrapped);

    /* 32-bit limits. */
    printf("\n32-bit ranges:\n");
    printf("  int:  %d .. %d\n", INT_MIN, INT_MAX);
    printf("  uint: 0 .. %u\n", UINT_MAX);

    /* The classic trap: comparing signed and unsigned. -1 becomes a huge
     * unsigned number, so the comparison is "backwards". */
    printf("\nSigned/unsigned comparison trap:\n");
    int i = -1;
    unsigned v = 1;
    printf("  int i = -1, unsigned v = 1\n");
    printf("  (i < v) evaluates to %s  <-- surprising!\n",
           (i < v) ? "true" : "false");
    printf("  because -1 converts to %u before the comparison\n",
           (unsigned)i);

    return 0;
}
