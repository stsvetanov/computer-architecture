#!/usr/bin/env python3
"""
sequential.py - latches, flip-flops and a ripple counter.

Chapter 2, Section 2.4. Combinational circuits (gates.c, adder.c, alu.c)
have no memory: their output depends only on the present input. Sequential
circuits remember. We simulate:

  1. an SR latch built from two cross-coupled NOR gates (Figure 2.3),
  2. a D flip-flop that samples its input on the rising clock edge,
  3. a 3-bit ripple counter (Figure 2.4), printing its timing diagram.

Everything is modelled at the gate level with 0/1 integers.
"""


def NOR(a: int, b: int) -> int:
    return 0 if (a or b) else 1


def sr_latch(s: int, r: int, q: int) -> int:
    """One settling step of a NOR SR latch given the previous output q.

    The two NOR gates feed each other, so we iterate until the outputs stop
    changing (real gates settle in a few gate delays).
    """
    qn = NOR(s, q)        # bottom gate: Q' = NOR(S, Q)   [one convention]
    for _ in range(4):    # let it settle
        q = NOR(r, qn)    # top gate:    Q  = NOR(R, Q')
        qn = NOR(s, q)
    return q


class DFlipFlop:
    """Edge-triggered D flip-flop: Q takes the value of D at each rising
    clock edge, and holds it otherwise."""

    def __init__(self, q: int = 0):
        self.q = q
        self._prev_clk = 0

    def tick(self, d: int, clk: int) -> int:
        if clk == 1 and self._prev_clk == 0:   # rising edge
            self.q = d
        self._prev_clk = clk
        return self.q


def demo_sr_latch() -> None:
    print("== SR latch (NOR) ==")
    print(" S R | Q   meaning")
    q = 0
    for s, r, meaning in [(0, 0, "hold"), (1, 0, "set"),
                          (0, 0, "hold"), (0, 1, "reset"),
                          (0, 0, "hold")]:
        q = sr_latch(s, r, q)
        print(f" {s} {r} | {q}   {meaning}")
    print(" (S=R=1 is the forbidden input and is not shown)\n")


def demo_d_flipflop() -> None:
    print("== D flip-flop: Q follows D only on a rising clock edge ==")
    ff = DFlipFlop()
    d_seq = [1, 1, 0, 0, 1, 0]      # D can wiggle between edges...
    clk_seq = [0, 1, 1, 0, 1, 0]    # ...but Q only changes on 0->1
    print(" t | D clk | Q")
    for t, (d, clk) in enumerate(zip(d_seq, clk_seq)):
        rising = clk == 1 and t > 0 and clk_seq[t - 1] == 0
        q = ff.tick(d, clk)
        edge = "  <- rising edge: Q samples D" if rising else ""
        print(f" {t} | {d}  {clk}  | {q}{edge}")
    print()


def demo_ripple_counter(bits: int = 3, cycles: int = 10) -> None:
    """A ripple counter: flip-flop 0 toggles every clock; each higher
    flip-flop toggles when the one below it falls from 1 to 0."""
    print(f"== {bits}-bit ripple counter timing diagram ==")
    ffs = [DFlipFlop() for _ in range(bits)]
    # Each stage's clock is the inverted output of the previous stage; we
    # model it directly: stage i toggles when stage i-1 goes 1 -> 0.
    rows = []
    state = [0] * bits
    for c in range(cycles):
        # value BEFORE this clock edge
        rows.append(list(state))
        # ripple: stage 0 toggles on every clock
        i = 0
        state[0] ^= 1
        # carry the "fall" up the chain
        while i + 1 < bits and state[i] == 0:  # stage i just fell to 0
            state[i + 1] ^= 1
            i += 1
    # print as a timing diagram, Q2 Q1 Q0 and the decimal value
    header = "clk: " + " ".join(f"{c:>2}" for c in range(cycles))
    print(header)
    for b in range(bits - 1, -1, -1):
        line = f"Q{b}:  " + " ".join(f"{rows[c][b]:>2}" for c in range(cycles))
        print(line)
    dec = "dec: " + " ".join(
        f"{sum(rows[c][b] << b for b in range(bits)):>2}"
        for c in range(cycles))
    print(dec)
    print(f" -> the counter cycles 0,1,...,{(1 << bits) - 1},0,...\n")


def main() -> None:
    demo_sr_latch()
    demo_d_flipflop()
    demo_ripple_counter()


if __name__ == "__main__":
    main()
