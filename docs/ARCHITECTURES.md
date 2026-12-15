# Supported processor architectures

The [web laboratory](../web/)'s **Processor Simulator** runs programs on four
very different processors through one interface. This page documents, for each
one, the **simulation fidelity**, the **supported instructions**, and the
**deliberate deviations and limitations** of the educational model. Every
architecture is implemented in [`web/sim/`](../web/sim/) and covered by the
tests in [`web/sim/tests/test_sim.py`](../web/sim/tests/test_sim.py).

## Simulation-fidelity legend

Not all four are simulated at the same level. This matters when comparing them
(for example, step counts are **not** directly comparable across models):

| Fidelity | Meaning | What a "step" is |
|----------|---------|------------------|
| **VHDL hardware** | a real gate-level/RTL design executed in GHDL | one clock cycle |
| **Microarchitecture** | the datapath + microprogram of a specific implementation | one microinstruction |
| **Functional ISA** | the architectural effect of each instruction, no timing | one ISA instruction |
| **Model** | an illustrative formula or algorithm | n/a |

## Feature comparison

| Feature | Hack | Mic-1 / IJVM | TeachSim | RISC-V RV32I |
|---|---|---|---|---|
| Source / inspiration | nand2tetris | Tanenbaum SCO | TeachSim CPU-OS Sim | RISC-V ISA |
| Fidelity | **VHDL hardware** (GHDL) | **Microarchitecture** | **Functional ISA** | **Functional ISA** |
| Programming model | register (A, D) | stack machine | register + stack | register (load/store) |
| General registers | A, D | — (operand stack) | 32 (R00–R31) | 32 (x0–x31, x0=0) |
| Special registers | PC | MAR, MDR, PC, MBR, SP, LV, CPP, TOS, OPC, H, MPC | PC, IR, SP, SR, BR, MAR, MDR | PC |
| Status flags | — | N, Z (ALU) | OV, Z, N | — |
| Memory model | RAM (word) via A | word data + byte method area | byte data memory | byte data memory |
| Addressing modes | @value; dest=comp;jump | stack, local-variable, immediate | immediate, register, direct, register-indirect | register, immediate, base+offset, PC-relative |
| Stack | — | operand stack + locals | program stack (PSH/POP) | software (convention) |
| Subroutines | jumps | *(not in this subset)* | MSF / CAL / RET | jal / jalr / ret |
| Console I/O | — | IN / OUT (via microcode) | IN / OUT | ecall (teaching) |
| Step granularity | clock cycle | **microinstruction** (+ IJVM boundaries) | instruction | instruction |
| Program editable? | no (preset, VHDL) | yes | yes | yes |
| Datapath view | (waveform, Ch 3) | **B-bus / ALU / C-bus activity** | registers | registers |

## Hack (nand2tetris)

- **Fidelity:** VHDL hardware simulation. The CPU is built from gates up in
  [`02-digital-logic/vhdl`](../02-digital-logic/vhdl) and wired together in
  [`03-microarchitecture/vhdl`](../03-microarchitecture/vhdl); the simulator
  runs it in **GHDL** and replays the recorded signal trace. Steps are real
  clock cycles.
- **Instructions:** `@value` (A-instruction) and `dest=comp;jump`
  (C-instruction), the full Hack instruction set.
- **Deviations / limitations:** programs are **preset** (the two nand2tetris
  programs `Add` and `Max`/`Sum`); edit them in the Chapter 3 VHDL files. The
  memory-mapped screen and keyboard are not modelled (a plain RAM is used).

## Mic-1 / IJVM (Tanenbaum)

- **Fidelity:** microarchitecture simulation. The datapath (B bus → ALU(H, B) →
  shifter → C bus), the two-cycle memory read latency, and the control store
  with its microprogram counter are modelled faithfully, driven by the real
  IJVM microprogram. Steps are **microinstructions**; snapshots are flagged at
  IJVM-instruction boundaries so you can also step one IJVM instruction at a
  time.
- **Registers:** MAR, MDR, PC, MBR (and MBRU), SP, LV, CPP, TOS, OPC, H, plus
  the microprogram counter MPC.
- **Supported IJVM instructions:** `NOP`, `BIPUSH`, `ILOAD`, `ISTORE`, `IINC`,
  `POP`, `DUP`, `SWAP`, `IADD`, `ISUB`, `IAND`, `IOR`, `IFEQ`, `IFLT`,
  `IF_ICMPEQ`, `GOTO`, `HALT`. Assembler directives: `.var` (named locals),
  `DB`/`DW` (initialise data memory), labels.
- **Deviations / limitations:**
  - `INVOKEVIRTUAL`, `IRETURN` (method calls) and the `WIDE` prefix are **not**
    in this subset, so IJVM subroutines are not available (use TeachSim or
    RISC-V to compare subroutines).
  - For simplicity the byte-addressed **method area** (fetched by PC/MBR) is
    kept separate from the word-addressed **data memory** (used by MAR/MDR),
    rather than sharing one address space as in the book.
  - The local-variable frame starts at address 0; there is no constant pool or
    screen/keyboard map.

## TeachSim (register machine)

- **Fidelity:** functional ISA simulation. Follows the TeachSim CPU-OS
  Simulator programming model and instruction syntax (operand order is
  `SRC, DST`).
- **Registers:** 32 general-purpose (`R00`–`R31`) plus `PC`, `IR`, `SP`, `SR`,
  `BR`, `MAR`, `MDR`; status flags `OV`, `Z`, `N`.
- **Supported instructions:** `MOV`, `ADD`, `SUB`, `MUL`, `DIV`, `CMP`, `LDB`,
  `LDW`, `STB`, `STW`, `PSH`, `POP`, `JMP`, `JEQ`, `JNE`, `JLT`, `JGT`, `JLE`,
  `JGE`, `JZR`, `MSF`, `CAL`, `RET`, `IN`, `OUT`, `HLT`. Directives `DB`/`DW`
  initialise data memory.
- **Documented deviations** (resolved against the tutorial example programs,
  not invented):
  - Addresses are **instruction indices**, not TeachSim's variable-length byte
    addresses, so jumps use labels (`$label`); numeric targets are instruction
    indices.
  - `CMP src, Rd` sets `Z` (Rd == src) and `N` (Rd < src); `ADD/SUB/MUL/DIV`
    also update `Z/N/OV`; `MOV`, loads, stores, `PSH`, `POP` do not.
  - `OUT src, 0` prints the NUL-terminated string at the source data address
    (as in the tutorial's text-display routine); `IN Rxx` reads the next
    integer from the input box.
  - `MSF` reserves a return-address slot, `CAL` writes the return address there
    and jumps, `RET` restores the PC and unwinds the frame — reproducing the
    tutorial's parameter-passing examples.

## RISC-V (RV32I)

- **Fidelity:** functional ISA simulation, following the official unprivileged
  specification.
- **Registers:** 32 (`x0`–`x31`, with `x0` hardwired to zero) plus `PC`; ABI
  names are shown.
- **Supported instructions:** the base integer set — R-type
  (`add sub and or xor sll srl sra slt sltu`), I-type
  (`addi andi ori xori slti sltiu slli srli srai`), loads
  (`lw lh lb lhu lbu`), stores (`sw sh sb`), branches
  (`beq bne blt bge bltu bgeu`), `jal`, `jalr`, `lui`, `auipc`, common
  pseudo-instructions (`li mv j jr ret nop la beqz bnez bgt ble`), and `ecall`.
  Assembler directives: `.data`, `.text`, `.word/.half/.byte`,
  `.asciz/.string/.ascii`, labels.
- **Deviations / limitations:**
  - `ecall` uses a small **RARS/Spike-like teaching convention**
    (`a7=1` print int, `a7=11` print char, `a7=5` read int, `a7=10` halt) rather
    than a full OS ABI.
  - No M/A/F/D standard extensions, CSRs, `fence`, or privileged modes — this is
    the base RV32I only, for teaching.

## Overall known limitations

- **Step counts are not comparable across fidelities.** One IJVM instruction is
  several Mic-1 microinstructions; Hack steps are clock cycles; functional
  steps are instructions. The comparison view says so explicitly.
- The OS and pipeline experiments are **lightweight educational models** (see
  the [roadmap](../ROADMAP.md) for intended extensions such as configurable
  pipelines, interrupts, multi-level caches and cache coherence).
- The simulators prioritise clarity over completeness: they implement a
  practical subset of each ISA, not the full architecture.
