#!/usr/bin/env python3
"""
arbitration.py - who gets the bus next?

Chapter 6, Section 6.1.3. When several masters want the shared bus at the
same time, an arbiter must pick one. We simulate the two classic schemes on
the same stream of requests and compare how fair they are:

  - fixed priority (as in a daisy chain): master 0 always wins over master 1,
    which always wins over master 2, ... A busy high-priority master can
    starve the others.
  - round-robin: the arbiter remembers who went last and gives the next
    turn to the following requester, so everyone gets a fair share.

Each "cycle" a set of masters is requesting; the arbiter grants exactly one.
"""
from collections import Counter


def fixed_priority(requests):
    """Grant to the lowest-numbered requesting master every cycle."""
    grants = []
    for reqs in requests:
        winner = min(reqs) if reqs else None
        grants.append(winner)
    return grants


def round_robin(requests, n_masters):
    """Grant starting just after the master that was granted last cycle."""
    grants = []
    last = n_masters - 1
    for reqs in requests:
        if not reqs:
            grants.append(None)
            continue
        for step in range(1, n_masters + 1):
            cand = (last + step) % n_masters
            if cand in reqs:
                grants.append(cand)
                last = cand
                break
    return grants


def summarise(name, grants, n_masters):
    served = Counter(g for g in grants if g is not None)
    print(f"{name}")
    print("  grant sequence:", " ".join(
        str(g) if g is not None else "-" for g in grants))
    print("  times served  :", ", ".join(
        f"M{m}={served.get(m, 0)}" for m in range(n_masters)))
    print()


def main():
    n = 3
    # Each cycle: the set of masters currently requesting the bus.
    # Masters 0 and 1 are greedy (they request every cycle); master 2 asks
    # only now and then. This is the case where the arbiter's policy matters.
    requests = [
        {0, 1, 2},
        {0, 1},
        {0, 1, 2},
        {0, 1},
        {0, 1, 2},
        {0, 1},
    ]

    print("Three masters competing for one bus over 6 cycles.")
    print("Requesting sets per cycle:")
    for i, r in enumerate(requests):
        print(f"  cycle {i}: {{{', '.join('M'+str(m) for m in sorted(r))}}}")
    print()

    summarise("Fixed priority (M0 > M1 > M2):",
              fixed_priority(requests), n)
    summarise("Round-robin:",
              round_robin(requests, n), n)

    print("Fixed priority gives every cycle to M0 and starves M1 and M2,")
    print("while round-robin spreads the grants out (and still serves M2 on")
    print("the cycles it asks). Real systems often combine the two: priority")
    print("classes, with round-robin within a class.")


if __name__ == "__main__":
    main()
