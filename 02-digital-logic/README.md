# Chapter 2 — Hardware Elements: The Digital Logic Level

At the digital logic level a computer is nothing but gates and wires. These
examples build the whole level from the bottom up **in software**, modelling
each wire as a `0` or `1`: gates from a single NAND, a multiplexer and a
decoder, a ripple-carry adder, a four-operation ALU, and finally the
sequential elements (latches, flip-flops, a counter) that give a circuit
memory. Every construction is checked against the compiler's own operators,
so you can trust that the gate-level circuit really computes what it claims.

> This mirrors the textbook's suggestion to build the same blocks in
> [Logisim-evolution](https://github.com/logisim-evolution/logisim-evolution)
> or in [nand2tetris](https://www.nand2tetris.org/). Here we do it in C and
> Python so it compiles and runs with no extra tools.

> **Hardware-description track (VHDL).** For the real thing — describing these
> chips as *hardware* and simulating them — see [`vhdl/`](vhdl/). It rebuilds
> the same gates, adder, ALU, flip-flops and memory in standard VHDL with
> self-checking testbenches you run in **GHDL** and view in **GTKWave**,
> following nand2tetris projects 1–3. Chapter 3's `vhdl/` then wires these
> chips into a working CPU.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `gates.c` | C | NOT/AND/OR/XOR/NOR and majority, all built from NAND (functional completeness) |
| `mux_decoder.c` | C | 2:1 and 4:1 multiplexers and a 2:4 decoder, built from gates |
| `adder.c` | C | Full adder → n-bit ripple-carry adder; why carry propagation makes it slow |
| `alu.c` | C | A 1-bit ALU slice stacked into a 16-bit ALU (AND/OR/ADD/SUB + zero flag) |
| `sequential.py` | Python | SR latch, edge-triggered D flip-flop, 3-bit ripple counter (timing diagram) |
| `full_adder.v` | Verilog | The full adder as a hardware description (reference only, not built) |

## Build and run

```bash
make run
```

Each program prints a truth table or a self-check line ending in
`matches reference`, `all correct`, or similar. If any program prints `WRONG`,
the build is broken — tell us.

## 1. Gates from a single NAND (`gates.c`)

The NAND gate is *functionally complete*: every other gate can be built from
NANDs alone. The program builds NOT, AND, OR, XOR and NOR this way and prints
their truth tables.

Expected (abridged):

```
NOT   a | y
      0 | 1
      1 | 0

AND   a b | y
      0 0 | 0
      ...
      -> matches reference
```

### Questions

1. `NOT(a) = NAND(a, a)`. Write `AND`, `OR` and `NOR` as NAND expressions and
   check them against the code.
2. The XOR here uses four NANDs. Can you do it in fewer? (Hint: it is possible
   with four 2-input NANDs; three is not enough with 2-input NANDs.)
3. NOR is also functionally complete. Pick any one gate in the file and
   rewrite it using only NOR.

## 2. Multiplexers and decoders (`mux_decoder.c`)

A 4:1 mux is built as a tree of three 2:1 muxes; a 2:4 decoder produces a
*one-hot* output (exactly one line high). These two blocks are the plumbing of
a CPU: the mux chooses which value drives a bus (Chapter 3), the decoder
selects one memory word (Section 2.5.1) or one register.

### Questions

1. How many 2:1 muxes do you need to build an 8:1 mux as a tree?
2. A decoder has `n` inputs and `2ⁿ` outputs. How does a memory with a 20-bit
   address use this idea, and how many output lines would a full decoder need?

## 3. The ripple-carry adder (`adder.c`)

A full adder adds three bits; chain `n` of them and the carry *ripples* from
the least significant bit upward. The program checks all 65 536 eight-bit sums
against C's `+` and reports how far the carry had to travel.

Expected (abridged):

```
Checking 8-bit ripple-carry adder against C '+' ...
  all 65536 sums correct (worst-case carry ripple reached bit 8)
```

### Questions

1. For which inputs does the carry ripple all the way through an 8-bit adder?
   (Try `255 + 1`.)
2. If one full adder has a delay of 100 ps, how long does a 64-bit ripple
   adder take in the worst case? This is why real CPUs use faster schemes such
   as **carry-lookahead**.

## 4. A 1-bit ALU, stacked into 16 bits (`alu.c`)

Each slice can do AND, OR or ADD; a multiplexer picks the output. Two tricks
turn this into a full integer ALU:

- **subtraction** reuses the adder: `a - b = a + (~b) + 1`, so SUB just
  inverts `b` and injects a carry-in of 1 at the bottom;
- the **zero flag** is just a NOR of all result bits.

The program checks 40 000 random operations against C's `&`, `|`, `+`, `-`.

Expected (abridged):

```
  f0f0 AND 0ff0 = 00f0  (zero=0)
  ...
  160000 random checks against C &,|,+,- : all correct
```

### Questions

1. Why does inverting `b` and setting carry-in to 1 compute `a - b`? Write out
   the two's-complement identity.
2. The ALU also naturally computes "set on less than" (`a < b`). Which bit of
   `a - b` tells you the signed comparison result, and when does that reasoning
   fail (overflow)?
3. Extend the code to add a `NOR` operation. Which control lines change?

## 5. Sequential logic (`sequential.py`)

```bash
python3 sequential.py
```

This simulates the elements that *remember*: a NOR SR latch (set/reset/hold),
an edge-triggered D flip-flop (Q copies D only on a rising clock edge), and a
3-bit ripple counter whose timing diagram counts 0→7→0.

### Questions

1. In the SR latch, why is `S = R = 1` forbidden? What happens to `Q` and `Q'`?
2. The D flip-flop changes `Q` only on the rising edge, even though `D` wiggles
   in between. Why is edge-triggering essential for building registers that
   update once per clock (Chapter 3)?
3. In the ripple counter, each flip-flop toggles after the one below it. Why
   does this make the counter's outputs briefly *wrong* right after a clock
   edge, and how does a synchronous counter avoid it?

## Going further

- Build the same circuits in **Logisim-evolution** or **Digital** and watch the
  carry ripple and the counter tick.
- Do **nand2tetris** projects 1–3: from a single NAND up to an ALU, registers
  and RAM, in a simple hardware description language, entirely in the browser.
- Install **Icarus Verilog** (`sudo apt install iverilog`) and run
  `full_adder.v` with the included testbench.
