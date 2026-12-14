# Chapter 13 — From C to Machine Code on RISC-V

RISC-V is a clean, open instruction set that is easy to read, which makes it
the perfect place to close the loop: from a line of C, down through assembly,
to the actual 32-bit instruction words. The decoder here needs nothing but
Python; the assembly examples run on a RISC-V emulator (QEMU), so you do not
need RISC-V hardware.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `decode.py` | Python | Decode a 32-bit RISC-V word into fields + assembly (no toolchain) |
| `hello.s` | RISC-V asm | A freestanding program making `write`/`exit` system calls |
| `count_ones.s` | RISC-V asm | A leaf function following the calling convention |
| `fib.s` | RISC-V asm | A recursive function: saving `ra`/`s` registers on the stack |
| `asm_main.c` | C | Driver that calls the assembly routines and checks them |

## Prerequisites

- `decode.py`: just `python3`.
- The assembly examples: the cross toolchain and emulator —
  `sudo apt install gcc-riscv64-linux-gnu qemu-user`.

## 1. Decode instructions by hand (`decode.py`)

```bash
python3 decode.py                 # built-in examples
python3 decode.py 0x00C68633      # the book's worked example
python3 decode.py 00450513 00b51063 00008067
```

Splits each word into opcode / rd / funct3 / rs1 / rs2 / funct7, reconstructs
the immediate with the right sign extension, and prints the assembly. The
worked example decodes to `add x12, x13, x12`, matching Figure 13.4.

### Questions
1. Decode `0x00C68633` by hand on paper (opcode, rd, funct3, rs1, rs2,
   funct7), then check with the script. Why is it an R-type?
2. `0x00008067` is the `ret` pseudo-instruction. What real instruction is it,
   and why is `ret = jalr x0, 0(x1)`?
3. All four base formats put the opcode in the same 7 bits and `rd`/`rs1` in
   the same places. Why does that regularity make the hardware decoder simpler
   than x86's variable-length encoding (Chapter 5)?

## 2. Hello, system call (`hello.s`)

```bash
make hello        # builds with the cross compiler and runs under QEMU
```

Prints `Hello from RISC-V assembly!` using two `ecall`s (write, then exit),
with no C library.

### Questions
1. Which registers hold the syscall number and the arguments? What are the
   RV64 Linux numbers for `write` and `exit`?
2. Disassemble it: `riscv64-linux-gnu-objdump -d hello`. Find the expansions
   of the `li` and `la` pseudo-instructions (Table 13.3).

## 3. Assembly functions from C (`count_ones.s`, `fib.s`)

```bash
make asm          # links the .s files with asm_main.c, runs under QEMU
```

`count_ones` is a leaf function (no stack frame needed); `fib` is recursive and
must save `ra`, `s0` and `s1` on the stack and keep it 16-byte aligned. The C
driver checks both against known values.

### Questions
1. Why does `count_ones` need no stack frame while `fib` does? Which registers
   must a function preserve across a call (callee-saved) versus not
   (caller-saved)?
2. In `fib`, why must `fib(n-1)` be saved in a callee-saved register (`s1`)
   before the call to `fib(n-2)`? What would break if you kept it in `a0` or a
   `t` register?
3. Step through `fib(4)` in GDB and watch the stack:
   ```bash
   riscv64-linux-gnu-gcc -g -static -o asm_demo asm_main.c count_ones.s fib.s
   qemu-riscv64 -g 1234 ./asm_demo &
   gdb-multiarch ./asm_demo -ex 'target remote :1234' -ex 'break fib'
   ```
   How deep does the stack get for `fib(4)`?

## 4. Optimisation levels and extensions

```bash
# compare instruction counts and sizes at different -O and ISA levels:
riscv64-linux-gnu-gcc -O0 -c -o /tmp/a0.o asm_main.c && riscv64-linux-gnu-size /tmp/a0.o
riscv64-linux-gnu-gcc -O2 -c -o /tmp/a2.o asm_main.c && riscv64-linux-gnu-size /tmp/a2.o
```

### Questions
1. Compile `count_ones` as C (`int count_ones(unsigned)`) with
   `-march=rv64gc_zbb` and find the single `cpop` instruction that replaces the
   whole loop. What does the "B" (bit-manipulation) extension buy you?
2. Paste a small function into [Compiler Explorer](https://godbolt.org) for
   RISC-V, ARM64 and x86-64 at `-O2`. Which has the fewest instructions in the
   loop, and why (Chapter 5's fixed vs variable-length encodings)?

## Going further

- Configure a RISC-V **PMP** entry in QEMU to make a region inaccessible to
  U-mode and observe the access fault (Chapter 12).
- Flash `hello`-style GPIO code to an **ESP32-C3** (a RISC-V microcontroller)
  with ESP-IDF and toggle an LED using the registers of Section 13.7.3.
