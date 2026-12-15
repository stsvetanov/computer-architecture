# Chapter 2 — VHDL: building the chips (nand2tetris in hardware)

This is the hardware-description-language companion to the C and Python
examples in the parent folder. Where `gates.c` *simulates* gates in software,
here we *describe hardware* in standard IEEE VHDL and simulate it with
**GHDL**, viewing the signals in **GTKWave**. The progression follows
nand2tetris projects 1–3 and builds, chip by chip, the parts a CPU is made of.
Chapter 3's `vhdl/` folder reuses these chips to assemble a working processor.

## The build-up

| File | Chips | nand2tetris |
|------|-------|-------------|
| `hack_types.vhd` | shared `word` / `word_array` types | — |
| `gates.vhd` | `nand` → `not`, `and`, `or`, `xor` (all from NAND) | project 1 |
| `mux.vhd` | `mux`, `dmux`, `mux16` | project 1 |
| `adders.vhd` | `half_adder`, `full_adder`, `add16`, `inc16` | project 2 |
| `alu.vhd` | `alu16` — the Hack ALU (zx/nx/zy/ny/f/no → out, zr, ng) | project 2 |
| `sequential.vhd` | `dff`, `bit_reg`, `reg16`, `pc16` | project 3 |
| `memory.vhd` | `ram16`, `rom16` | projects 3 / 5 |

Each chip has a self-checking testbench (`tb_*.vhd`) that asserts the expected
behaviour, so a passing run is proof the chip is correct.

## Prerequisites

```bash
sudo apt install ghdl gtkwave      # simulator + waveform viewer
```

See the [setup guide](../../docs/SETUP.md#vhdl-ghdl--gtkwave) for full setup,
including running GTKWave under WSL.

## Run the tests

```bash
make test        # analyze everything and run all six testbenches
```

Expected: each testbench prints a line ending in `correct`, and the run ends
with `All Chapter 2 VHDL testbenches passed.` A failed assertion stops the run
and prints which chip and case failed.

## Look at the waveforms

```bash
make waves TB=tb_alu     # writes tb_alu.vcd
gtkwave tb_alu.vcd       # open it (see root README for WSL notes)
```

Use any testbench: `tb_gates`, `tb_mux`, `tb_adders`, `tb_alu`,
`tb_sequential`, `tb_memory`. In GTKWave, drag the signals (e.g. `x`, `y`,
`result`, `zr`, `ng` for the ALU) into the wave window to see them change.

### In the browser (no GTKWave needed)

If you are on a headless machine, run the [web interface](../../web/README.md)
and view these same waveforms in your browser:

```bash
make web        # from the repository root, then open http://localhost:8000
```

Choose *Chapter 2 → Digital-logic waveforms*, pick a testbench, and use the
radix / zoom / pan / cursor controls.

<p align="center"><img src="../../docs/images/ch2_waveform.png" alt="ALU waveform in the browser viewer" width="820"></p>

## How it works (reading tips)

- **Everything from NAND.** In `gates.vhd`, `not`/`and`/`or`/`xor` are wired
  from `nand_gate` instances using *structural* VHDL (`entity work.nand_gate
  port map (...)`). This is the functional-completeness idea made literal.
- **Ripple carry.** `add16` uses a `for ... generate` loop to chain sixteen
  `full_adder`s; watch the carry propagate in the waveform.
- **State needs a clock.** The chips in `sequential.vhd` update on the rising
  clock edge; the testbench supplies the clock with a `tick` procedure.
- **The ALU** is written behaviourally for readability, but it computes exactly
  the 18 functions the Hack CPU needs from just six control bits.

## Questions

1. `xor_gate` uses four NAND gates. Trace the four signals in `gates.vhd` and
   confirm the truth table. Could you build XOR from fewer 2-input NANDs?
2. In `add16`, how long (in gate delays) is the worst-case carry path? Which
   input values trigger it? (See `adder.c` in the parent folder.)
3. Set the ALU control bits for the operation `x+1`. Check your answer by
   editing `tb_alu.vhd` to add the case (`x+1` is `011111`).
4. In `pc16`, `reset` has priority over `load`, which has priority over `inc`.
   Where is that priority visible in the VHDL, and why does the CPU need all
   three?
5. `ram16` reads combinationally but writes on the clock edge. Why must the CPU
   see `RAM[A]` immediately but only commit a write at the end of the cycle?
