/*
 * alignment.c - why structs have holes in them.
 *
 * Chapter 5, Section 5.5.1. The hardware prefers (and sometimes requires)
 * that an N-byte value sit at an address that is a multiple of N. To satisfy
 * this, the compiler inserts padding between struct members, so the size of a
 * struct can be larger than the sum of its fields - and the order of the
 * fields changes the total. Reordering fields from largest to smallest packs
 * them more tightly.
 */
#include <stdio.h>
#include <stddef.h>

/* Poorly ordered: char, int, char, double -> lots of padding. */
struct Loose {
    char   a;      /* 1 byte  + 3 padding */
    int    b;      /* 4 bytes */
    char   c;      /* 1 byte  + 7 padding (to align the double) */
    double d;      /* 8 bytes */
};

/* Same fields, largest-first -> minimal padding. */
struct Tight {
    double d;      /* 8 bytes */
    int    b;      /* 4 bytes */
    char   a;      /* 1 byte  */
    char   c;      /* 1 byte  + 2 padding (to a multiple of 8) */
};

int main(void)
{
    printf("Field sizes: char=%zu int=%zu double=%zu\n",
           sizeof(char), sizeof(int), sizeof(double));
    printf("Sum of fields (char+int+char+double) = %zu bytes\n\n",
           sizeof(char) + sizeof(int) + sizeof(char) + sizeof(double));

    printf("struct Loose: sizeof = %zu bytes\n", sizeof(struct Loose));
    printf("  offsets: a=%zu b=%zu c=%zu d=%zu\n",
           offsetof(struct Loose, a), offsetof(struct Loose, b),
           offsetof(struct Loose, c), offsetof(struct Loose, d));

    printf("struct Tight: sizeof = %zu bytes  (same fields, reordered)\n",
           sizeof(struct Tight));
    printf("  offsets: d=%zu b=%zu a=%zu c=%zu\n",
           offsetof(struct Tight, d), offsetof(struct Tight, b),
           offsetof(struct Tight, a), offsetof(struct Tight, c));

    printf("\nThe 'holes' between offsets are padding inserted for alignment.\n");
    printf("Ordering fields from largest to smallest usually shrinks a struct.\n");
    return 0;
}
