#!/usr/bin/env python3
"""
matmul_numpy.py - the same matrix product, via a tuned BLAS library.

Chapter 11, Section 11.7. NumPy's `@` operator calls an optimised BLAS
(OpenBLAS or MKL): blocked, vectorised (AVX/AVX-512), multithreaded, and
hand-tuned in assembly for the cache sizes of your CPU. Comparing it with the
C versions in matmul.c shows how far a production library goes beyond a simple
blocked loop - and gives you a target to aim for.

    python3 matmul_numpy.py [N]     # default N = 1024

Requires NumPy:  pip install numpy
"""
import sys
import time

try:
    import numpy as np
except ImportError:
    print("NumPy is not installed. Run:  pip install numpy")
    sys.exit(1)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
    print(f"NumPy matrix product, N = {n}")

    rng = np.random.default_rng(0)
    A = rng.random((n, n))
    B = rng.random((n, n))

    # Warm up (first call may initialise threads / load the BLAS library).
    _ = A @ B

    best = min(_timeit(A, B) for _ in range(3))
    flops = 2.0 * n ** 3
    print(f"  best of 3: {best:.3f} s  ->  {flops/best/1e9:.1f} GFLOP/s")
    print(f"  threads used by BLAS: see `OMP_NUM_THREADS` / your BLAS config")
    print()
    print("Compare with ./matmul: a tuned BLAS is typically 10-100x faster")
    print("than a naive triple loop, and several times faster than a simple")
    print("blocked version, because it also vectorises and uses all cores.")


def _timeit(A, B):
    t0 = time.perf_counter()
    C = A @ B
    t = time.perf_counter() - t0
    # touch the result so it is not optimised away
    _ = C[0, 0]
    return t


if __name__ == "__main__":
    main()
