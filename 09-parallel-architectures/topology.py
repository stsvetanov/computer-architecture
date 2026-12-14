#!/usr/bin/env python3
"""
topology.py - metrics of interconnection networks.

Chapter 9, Section 9.9 and Figure 9.6. When you connect many processors (or
cores, or chips) you must choose a topology. The key metrics are:

  - degree:     links per node (hardware cost per node)
  - diameter:   the largest number of hops between any two nodes (worst-case
                latency)
  - bisection width: the minimum number of links you must cut to split the
                network in half (a bound on global bandwidth)
  - links:      total number of links (total cost)

Good topologies keep the diameter and degree small while keeping the bisection
width large. This script computes the metrics for the common topologies as a
function of the number of nodes, so you can compare them.
"""
import math


def ring(n):
    return dict(degree=2, diameter=n // 2, bisection=2, links=n)


def line(n):
    return dict(degree=2, diameter=n - 1, bisection=1, links=n - 1)


def star(n):
    # one hub, n-1 leaves
    return dict(degree="1 or n-1", diameter=2, bisection=1, links=n - 1)


def fully_connected(n):
    return dict(degree=n - 1, diameter=1, bisection=(n // 2) * (n - n // 2),
                links=n * (n - 1) // 2)


def mesh2d(n):
    k = int(round(math.sqrt(n)))
    if k * k != n:
        return None
    return dict(degree="2-4", diameter=2 * (k - 1), bisection=k,
                links=2 * k * (k - 1))


def torus2d(n):
    k = int(round(math.sqrt(n)))
    if k * k != n:
        return None
    return dict(degree=4, diameter=2 * (k // 2), bisection=2 * k,
                links=2 * n)


def hypercube(n):
    d = int(round(math.log2(n)))
    if (1 << d) != n:
        return None
    return dict(degree=d, diameter=d, bisection=n // 2, links=n * d // 2)


def main():
    print("Interconnection topology metrics\n")
    print("Small values are better for degree/diameter/links;")
    print("large bisection width is better (more global bandwidth).\n")

    for n in (16, 64):
        print(f"=== {n} nodes ===")
        print(f"  {'topology':<16}{'degree':>8}{'diameter':>10}"
              f"{'bisection':>11}{'links':>8}")
        rows = [
            ("line (1-D)", line(n)),
            ("ring", ring(n)),
            ("star", star(n)),
            ("2-D mesh", mesh2d(n)),
            ("2-D torus", torus2d(n)),
            ("hypercube", hypercube(n)),
            ("fully connected", fully_connected(n)),
        ]
        for name, m in rows:
            if m is None:
                continue
            print(f"  {name:<16}{str(m['degree']):>8}{str(m['diameter']):>10}"
                  f"{str(m['bisection']):>11}{str(m['links']):>8}")
        print()

    print("Observations:")
    print("  * Fully connected: diameter 1 but degree and links explode (~n^2).")
    print("  * Hypercube: diameter and degree both grow only as log2(n) - a")
    print("    good compromise, popular in real supercomputers.")
    print("  * Mesh/torus: fixed small degree, easy to build in 2-D, but the")
    print("    diameter grows as sqrt(n).")


if __name__ == "__main__":
    main()
