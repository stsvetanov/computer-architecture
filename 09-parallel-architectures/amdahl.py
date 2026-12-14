#!/usr/bin/env python3
"""
amdahl.py - how much can parallelism help?

Chapter 9, Section 9.1 and Figure 9.2. Amdahl's law: if a fraction p of a
program can be parallelised and the rest (1 - p) is serial, then with N
processors the speedup is

    S(N) = 1 / ((1 - p) + p / N)

and even with infinitely many processors it cannot exceed 1 / (1 - p). A
small serial part puts a hard ceiling on the speedup, which is why "just add
more cores" stops working.

The script prints the speedup curve for several values of p, the ceilings,
and then shows the reverse problem: estimating p from a measured speedup
(as in the "Measure Amdahl" exercise).
"""


def speedup(p: float, n: int) -> float:
    return 1.0 / ((1.0 - p) + p / n)


def estimate_p(n: int, measured_speedup: float) -> float:
    """Invert Amdahl's law: given the speedup at N processors, find p."""
    # S = 1/((1-p)+p/N)  =>  p = (1 - 1/S) / (1 - 1/N)
    return (1.0 - 1.0 / measured_speedup) / (1.0 - 1.0 / n)


def main():
    ps = [0.5, 0.9, 0.95, 0.99, 1.0]
    ns = [1, 2, 4, 8, 16, 32, 64, 128]

    print("Speedup S(N) for different parallel fractions p:\n")
    print("   p \\ N " + "".join(f"{n:>7}" for n in ns) + "     ceiling")
    for p in ps:
        row = "".join(f"{speedup(p, n):7.2f}" for n in ns)
        ceil = ("inf" if p >= 1.0 else f"{1/(1-p):.1f}")
        print(f"  {p:4.2f}  {row}   {ceil:>7}")

    print("\nEven 99% parallel code caps at 100x, no matter how many cores.")
    print("The serial 1% dominates once N is large. This is why reducing the")
    print("serial part matters more than adding processors.\n")

    print("Reverse problem: you measured these speedups. What is p?")
    for n, s in [(4, 3.0), (8, 5.0), (16, 8.0)]:
        p = estimate_p(n, s)
        print(f"  {n} cores gave {s:.1f}x speedup  ->  p ~= {p:.3f} "
              f"(ceiling {1/(1-p):.1f}x)")
    print("\nMeasure your own: parallelise a loop with OpenMP (see Chapter 10),")
    print("run it with OMP_NUM_THREADS = 1,2,4,8, plot the speedup, and fit p.")


if __name__ == "__main__":
    main()
