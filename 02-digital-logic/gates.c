/*
 * gates.c - every logic gate from a single NAND.
 *
 * Chapter 2, Section 2.2. The NAND gate is "functionally complete": with
 * enough NANDs you can build any Boolean function. We build NOT, AND, OR,
 * XOR, NOR and the 3-input majority function out of nothing but NAND, print
 * their truth tables, and check each one against the compiler's own
 * operators so you can trust the construction.
 *
 * A "wire" here is an int that is 0 or 1. This is a *gate-level* simulation:
 * we are modelling hardware, not using C's bitwise operators as the answer.
 */
#include <stdio.h>

/* The one primitive. Everything else is built from this. */
static int NAND(int a, int b) { return !(a && b); }

/* NOT a = a NAND a */
static int NOT(int a) { return NAND(a, a); }

/* AND = NOT(NAND) */
static int AND(int a, int b) { return NOT(NAND(a, b)); }

/* OR = NAND(NOT a, NOT b)   (De Morgan) */
static int OR(int a, int b) { return NAND(NOT(a), NOT(b)); }

/* NOR = NOT(OR) */
static int NOR(int a, int b) { return NOT(OR(a, b)); }

/* XOR from four NANDs - the classic textbook circuit. */
static int XOR(int a, int b)
{
    int n = NAND(a, b);
    return NAND(NAND(a, n), NAND(b, n));
}

/* 3-input majority: 1 when at least two inputs are 1. */
static int MAJ(int a, int b, int c)
{
    return OR(OR(AND(a, b), AND(a, c)), AND(b, c));
}

static void two_input(const char *name, int (*f)(int, int), int expect[4])
{
    printf("%-4s  a b | y\n", name);
    int i = 0, ok = 1;
    for (int a = 0; a <= 1; a++)
        for (int b = 0; b <= 1; b++) {
            int y = f(a, b);
            ok &= (y == expect[i++]);
            printf("      %d %d | %d\n", a, b, y);
        }
    printf("      -> %s\n\n", ok ? "matches reference" : "WRONG");
}

int main(void)
{
    /* NOT has its own small table. */
    printf("NOT   a | y\n      0 | %d\n      1 | %d\n\n", NOT(0), NOT(1));

    int and_t[4] = {0, 0, 0, 1};
    int or_t[4]  = {0, 1, 1, 1};
    int xor_t[4] = {0, 1, 1, 0};
    int nor_t[4] = {1, 0, 0, 0};
    two_input("AND", AND, and_t);
    two_input("OR",  OR,  or_t);
    two_input("XOR", XOR, xor_t);
    two_input("NOR", NOR, nor_t);

    printf("MAJ   a b c | y\n");
    int ok = 1;
    for (int a = 0; a <= 1; a++)
        for (int b = 0; b <= 1; b++)
            for (int c = 0; c <= 1; c++) {
                int y = MAJ(a, b, c);
                ok &= (y == ((a + b + c) >= 2));
                printf("      %d %d %d | %d\n", a, b, c, y);
            }
    printf("      -> %s\n", ok ? "matches reference" : "WRONG");
    return 0;
}
