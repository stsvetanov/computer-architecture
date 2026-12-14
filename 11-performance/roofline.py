#!/usr/bin/env python3
"""
roofline.py - the roofline performance model.

Chapter 11, Section 11.6 and Figure 11.4. A kernel's speed is limited either
by the CPU's peak compute rate or by its memory bandwidth, whichever runs out
first. Plot peak GFLOP/s against "arithmetic intensity" (FLOPs performed per
byte moved from memory) and you get two straight lines - the "roofline":

    attainable GFLOP/s = min(peak_compute,  bandwidth x intensity)

A kernel with low intensity (few FLOPs per byte) sits on the slanted
bandwidth-bound part; a kernel with high intensity sits under the flat
compute-bound ceiling. This tells you whether to optimise compute or memory
traffic.

This script draws the roofline as ASCII and places two kernels on it:
  - dot product   : ~2 FLOPs per 16 bytes  -> intensity 0.125 (memory bound)
  - matrix product: reuses data heavily     -> intensity ~N/8 (compute bound)

Edit PEAK_GFLOPS and BANDWIDTH_GBPS to match your machine (measure them with
the matmul example and STREAM).
"""

PEAK_GFLOPS = 100.0        # e.g. 1 core, AVX2, FMA, ~3 GHz (edit for yours)
BANDWIDTH_GBPS = 25.0      # e.g. dual-channel DDR4 (edit for yours)


def attainable(intensity):
    return min(PEAK_GFLOPS, BANDWIDTH_GBPS * intensity)


def ridge_point():
    """Intensity where the two limits meet (bandwidth x I = peak)."""
    return PEAK_GFLOPS / BANDWIDTH_GBPS


def draw():
    print(f"Roofline  (peak {PEAK_GFLOPS:.0f} GFLOP/s, "
          f"bandwidth {BANDWIDTH_GBPS:.0f} GB/s)")
    print(f"ridge point at intensity = {ridge_point():.1f} FLOP/byte\n")

    # Log-log-ish ASCII plot: rows are GFLOP/s (log), cols are intensity (log).
    intensities = [0.0625, 0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64]
    height = 20
    top = PEAK_GFLOPS
    for row in range(height, -1, -1):
        level = top * row / height
        line = f"{level:6.0f} |"
        for I in intensities:
            a = attainable(I)
            line += " #" if a >= level - top/height/2 else "  "
        print(line)
    print("       +" + "--" * len(intensities))
    print("        (intensity, left to right, FLOP/byte):")
    print("        " + ", ".join(f"{I:g}" for I in intensities))
    print("        low intensity = memory bound (left),"
          " high = compute bound (right)\n")


def place():
    kernels = [
        ("dot product (double)", 0.125),
        ("SAXPY (double)", 0.0833),
        ("matmul N=1024, naive", 0.125),
        ("matmul N=1024, blocked", 1024 / 8 / 3),   # heavy reuse
    ]
    print("Where some kernels sit:")
    print(f"  {'kernel':<26}{'intensity':>10}{'attainable':>12}  limited by")
    for name, I in kernels:
        a = attainable(I)
        bound = "compute" if BANDWIDTH_GBPS * I >= PEAK_GFLOPS else "memory"
        print(f"  {name:<26}{I:>10.3f}{a:>10.1f} G  {bound}")
    print()
    print("Lesson: a memory-bound kernel will not go faster on a faster CPU -")
    print("you must raise its arithmetic intensity (e.g. cache blocking) to")
    print("move it right, under the compute ceiling.")


def main():
    draw()
    place()


if __name__ == "__main__":
    main()
