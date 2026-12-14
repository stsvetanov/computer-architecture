/*
 * endianness.c - how a multi-byte value is laid out in memory.
 *
 * Chapter 5, Section 5.5.1. This is the textbook's "Try It Yourself" program,
 * extended with a short explanation. A 32-bit integer occupies four bytes;
 * endianness decides whether the least significant byte comes first (little-
 * endian: x86, most ARM, RISC-V) or last (big-endian: network byte order,
 * older architectures).
 *
 * We take the address of an int and read its bytes one at a time. On a
 * little-endian machine the low byte 0x0D is stored first, so the output is
 *     0d 0c 0b 0a
 */
#include <stdio.h>
#include <stdint.h>

int main(void)
{
    uint32_t x = 0x0A0B0C0D;
    unsigned char *p = (unsigned char *)&x;

    printf("value 0x%08X stored as bytes: ", x);
    for (int i = 0; i < 4; i++)
        printf("%02x ", p[i]);
    printf("\n");
    printf("  -> %s-endian\n",
           p[0] == 0x0D ? "little" : (p[0] == 0x0A ? "big" : "mixed?"));

    /* Look at the bits of a float (see float_demo.c for the full breakdown).
     * 0.15625 = 2^-3 + 2^-5, which is exactly representable, with bit pattern
     * 0x3E200000 in IEEE-754 single precision. */
    float f = 0.15625f;
    uint32_t bits;
    /* Copy the bytes rather than aliasing through an int* (which is undefined
     * behaviour in strict C). memcpy is the portable, correct way. */
    __builtin_memcpy(&bits, &f, sizeof bits);
    printf("float %g has bit pattern 0x%08X (expected 0x3E200000)\n", f, bits);

    return 0;
}
