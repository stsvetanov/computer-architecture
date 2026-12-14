/*
 * float_demo.c - take an IEEE-754 float apart, bit by bit.
 *
 * Chapter 5, Section 5.5.4 and Figure 5.3. A single-precision float is
 *     sign (1 bit) | exponent (8 bits, bias 127) | fraction (23 bits)
 * and its value is  (-1)^sign * 1.fraction * 2^(exponent-127)  for normal
 * numbers. We decode several values and print the fields, then show two
 * famous consequences: rounding (0.1 is not exact) and the special values
 * (infinity and NaN).
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

static void decode(float f)
{
    uint32_t b;
    memcpy(&b, &f, sizeof b);

    uint32_t sign = b >> 31;
    uint32_t exp  = (b >> 23) & 0xFF;
    uint32_t frac = b & 0x7FFFFF;

    printf("%-14g  0x%08X  sign=%u exp=%3u(e=%+d) frac=0x%06X",
           f, b, sign, exp, (int)exp - 127, frac);

    if (exp == 0xFF)
        printf("  [%s]", frac ? "NaN" : (sign ? "-inf" : "+inf"));
    else if (exp == 0)
        printf("  [zero or subnormal]");
    printf("\n");
}

int main(void)
{
    printf("%-14s  %-10s  fields\n", "value", "bits");
    printf("-----------------------------------------------------------\n");
    decode(0.0f);
    decode(1.0f);
    decode(-2.0f);
    decode(0.15625f);     /* exact: 0x3E200000 */
    decode(0.1f);         /* NOT exact: note the repeating fraction */
    decode(3.14159f);
    decode(1.0f / 0.0f);  /* +infinity */
    decode(0.0f / 0.0f);  /* NaN */

    printf("\nRounding in action:\n");
    float a = 0.1f, b = 0.2f;
    printf("  0.1f + 0.2f = %.10f (not exactly 0.3 - the values are rounded)\n",
           a + b);
    printf("  0.1f stored is really %.10f\n", a);

    return 0;
}
