#!/usr/bin/env python3
"""
difference_engine.py - compute a polynomial with additions only.

Chapter 1, "Try It Yourself": compute the first values of

    f(n) = n^2 + n + 41

using only additions, as Babbage's Difference Engine did.

The method of finite differences works like this. For a polynomial of
degree d, the d-th differences are constant. For the quadratic above:

    n        0   1   2   3   4   5
    f(n)    41  43  47  53  61  71
    1st diff    2   4   6   8  10        (differences of f)
    2nd diff      2   2   2   2          (constant!)

So we can produce each new value with two additions and no multiplication:
keep a running value f and a running first difference d1; each step do
f += d1 and then d1 += 2. A machine that can only add (and that is far
easier to build than one that can multiply) can still tabulate the
polynomial. That is exactly what a difference engine does.
"""


def f_direct(n: int) -> int:
    """The straightforward definition, using multiplication."""
    return n * n + n + 41


def f_by_differences(count: int):
    """Yield f(0), f(1), ... f(count-1) using only additions."""
    f = 41          # f(0)
    d1 = 2          # first difference f(1) - f(0)
    d2 = 2          # constant second difference
    for _ in range(count):
        yield f
        f += d1     # one addition
        d1 += d2    # one addition
    return


def main() -> None:
    count = 10
    print(f"{'n':>3} {'additions':>12} {'direct':>8}  match")
    print("-" * 34)
    ok = True
    for n, value in enumerate(f_by_differences(count)):
        direct = f_direct(n)
        same = value == direct
        ok = ok and same
        print(f"{n:>3} {value:>12} {direct:>8}  {'yes' if same else 'NO'}")
    print("-" * 34)
    print("all values match the direct formula" if ok else "MISMATCH!")

    # A famous aside: this very polynomial is prime for n = 0..39
    # (Euler's prime-generating polynomial). It first fails at n = 40,
    # where f(40) = 1681 = 41 * 41.
    print()
    print("Bonus: f(n) is prime for n = 0..39, then f(40) =", f_direct(40),
          "= 41 * 41.")


if __name__ == "__main__":
    main()
