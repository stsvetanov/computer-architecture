# Chapter 3 — VHDL: a working processor

This folder completes the hardware story begun in
[Chapter 2's `vhdl/`](../../02-digital-logic/vhdl/): it assembles the chips you
built there into a **working Hack CPU** and a small **computer**, then runs real
machine-language programs on it in simulation. This is nand2tetris project 5.

The key lesson: the CPU is *not* a mountain of new logic. It is the Chapter 2
registers, ALU and program counter, wired together, plus a small **control**
block that decodes the 16-bit instruction. Read `cpu.vhd` and you can see every
chip from Chapter 2 being instantiated.

## Files

| File | What it is |
|------|------------|
| `cpu.vhd` | The Hack CPU: A/D registers (`reg16`), `alu16`, `pc16`, and the instruction decoder |
| `programs_pkg.vhd` | Two Hack programs as instruction arrays (Add, and Sum-with-loop) |
| `computer.vhd` | Top level: ROM (instructions) + CPU + RAM (data) |
| `tb_computer.vhd` | `tb_add` and `tb_sum` — run the programs and check memory |

## Prerequisites

```bash
sudo apt install ghdl gtkwave
```

See the [setup guide](../../docs/SETUP.md#vhdl-ghdl--gtkwave) for full setup.

## Run it

```bash
make test
```

Expected:

```
=== tb_add ===
tb_add: RAM[0] = 5 (2+3) - Add program executed correctly
=== tb_sum ===
tb_sum: RAM[0] = 15 (1+2+3+4+5) - loop and branch executed correctly
All Chapter 3 VHDL testbenches passed.
```

`tb_add` runs the official `Add.hack` (`@2; D=A; @3; D=D+A; @0; M=D`). `tb_sum`
runs a program with a **loop and a conditional jump** that sums 1..5 — so it
exercises the branch logic (`JGE`, `JMP`) of the control unit.

## Watch the processor run

```bash
make waves TB=tb_sum
gtkwave tb_sum.vcd
```

### In the browser (step through the CPU)

The [web interface](../../web/README.md) turns this recorded trace into an
interactive, cycle-by-cycle CPU view — no GTKWave required:

```bash
make web        # from the repository root, then open http://localhost:8000
```

Choose *Chapter 3 → Hack CPU step-by-step*, pick a program, and step through the
program counter, instruction, registers, ALU output and memory writes. (The
raw waveform is also available under *CPU waveforms*.)

<p align="center"><img src="../../docs/gifs/cpu-step.gif" alt="Cycle-by-cycle Hack CPU execution in the browser" width="820"></p>

### In GTKWave

Drag these signals into GTKWave to see the fetch-execute cycle (compare with
the trace printed by `../toycpu.py`):

- `pc` — the program counter stepping through instructions (and jumping back at
  the end of the loop),
- `dut.CPU.instruction` / `dut.CPU.d_out` / `dut.CPU.a_out` — the instruction
  and the A and D registers,
- `writeM`, `addressM`, `outM` — the write bus; watch RAM[0] receive the partial
  sums 1, 3, 6, 10, 15.

## How the CPU decodes an instruction

From `cpu.vhd`:

- bit 15 = 0 → **A-instruction**: load the 15-bit value into A.
- bit 15 = 1 → **C-instruction** `111 a cccccc ddd jjj`:
  - `a` (bit 12) picks the ALU's second operand: A or RAM[A];
  - `cccccc` (bits 11..6) are the ALU control bits `zx,nx,zy,ny,f,no`;
  - `ddd` (bits 5..3) say where to store the result: A, D, and/or M;
  - `jjj` (bits 2..0) say whether to jump based on the ALU flags (`<0`, `=0`, `>0`).

## Questions

1. In `cpu.vhd`, which chips from Chapter 2 are instantiated, and what single
   new responsibility does this file add on top of them?
2. Follow the Sum program in the `tb_sum` waveform. At which `pc` value does the
   `JGE` finally jump to the end, and what is `i` (RAM[1]) at that moment?
3. The `A` register loads either the instruction (A-instruction) or the ALU
   output (C-instruction with the A destination bit). Find the mux that chooses
   between them in `cpu.vhd`.
4. Write your own program in `programs_pkg.vhd` that computes RAM[2] = RAM[0] *
   RAM[1] by repeated addition, add a `tb_mult`, and verify it. (Hint: start
   from the Sum loop.)
5. This computer uses a plain RAM instead of the Hack screen and keyboard. What
   would you add to `computer.vhd` to support memory-mapped I/O?
