#!/usr/bin/env python3
"""
float_demo.py - floating-point surprises, from the textbook.

Chapter 5, Section 5.5.4, "Try It Yourself". Python's float is the same IEEE
754 double-precision number used by C's `double`, so these surprises are not
Python's fault - they are a property of binary floating point.
"""
import struct


def bits_of(x: float) -> str:
    """Return the 64 bits of a double as sign|exponent|fraction."""
    (packed,) = struct.unpack("<Q", struct.pack("<d", x))
    s = f"{packed:064b}"
    return f"{s[0]} {s[1:12]} {s[12:]}"


def main() -> None:
    print("1) 0.1 + 0.2 is not 0.3")
    print(f"   0.1 + 0.2       = {0.1 + 0.2!r}")
    print(f"   0.1 + 0.2 == 0.3? {0.1 + 0.2 == 0.3}")
    print()

    print("2) addition is not associative")
    left = (0.1 + 0.2) + 0.3
    right = 0.1 + (0.2 + 0.3)
    print(f"   (0.1+0.2)+0.3   = {left!r}")
    print(f"   0.1+(0.2+0.3)   = {right!r}")
    print(f"   equal?            {left == right}")
    print()

    print("3) a big number swallows a small one (limited precision)")
    print(f"   1e16 + 1 - 1e16 = {1e16 + 1 - 1e16!r}  (expected 1.0)")
    print(f"   1e15 + 1 - 1e15 = {1e15 + 1 - 1e15!r}")
    print()

    print("4) infinity and NaN")
    inf = float("inf")
    print(f"   1e308 * 10      = {1e308 * 10!r}  (overflow to infinity)")
    print(f"   inf - inf       = {inf - inf!r}  (NaN: undefined)")
    print(f"   nan == nan?       {float('nan') == float('nan')}")
    print()

    print("5) the actual bits (sign | 11-bit exponent | 52-bit fraction)")
    for v in (0.0, 1.0, 0.1, 0.2, 0.3):
        print(f"   {v!r:>6} -> {bits_of(v)}")
    print()
    print("   Note 0.1 and 0.2 have non-terminating fractions in binary,")
    print("   which is why their sum is slightly off. See float.exposed to")
    print("   explore the bits interactively.")


if __name__ == "__main__":
    main()
