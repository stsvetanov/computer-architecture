# Chapter 5 — The ISA Level: Instructions, Data, Stack and Heap

The instruction set architecture is the contract between software and
hardware: the registers, the instruction formats, the addressing modes, and
how numbers and text are represented in bits. These examples make that
representation visible — the bytes of an integer and a float, the traps of
two's-complement and floating-point arithmetic, how UTF-8 encodes text, how
addressing modes find operands (in real x86-64 assembly), and how the stack
grows during recursion.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `endianness.c` | C | Byte order of a 32-bit value; the bits of a float |
| `float_demo.c` | C | IEEE-754 single precision taken apart field by field |
| `float_demo.py` | Python | Floating-point surprises: 0.1+0.2, (non-)associativity, inf/NaN |
| `integers.c` | C | Two's complement, wraparound, the signed/unsigned comparison trap |
| `utf8.py` | Python | Characters vs code points vs bytes in UTF-8 |
| `alignment.c` | C | Struct padding; why field order changes `sizeof` |
| `addressing_modes.asm` + `addressing_main.c` | x86-64 asm + C | Immediate, register, direct, base+index addressing |
| `stack_recursion.c` | C | Stack frames, growth direction, frame size |

## Prerequisites

`gcc`, `make`, `python3`. The addressing-modes example also needs **`nasm`**
(`sudo apt install nasm`). If you do not have nasm, run `make no-asm`.

## Build and run

```bash
make run        # everything
make no-asm     # skip the nasm example
```

## 1. Endianness and float bits (`endianness.c`)

```
value 0x0A0B0C0D stored as bytes: 0d 0c 0b 0a
  -> little-endian
float 0.15625 has bit pattern 0x3E200000 (expected 0x3E200000)
```

On x86-64, ARM and RISC-V the low byte is stored first (little-endian).

### Questions
1. What would the byte output be on a big-endian machine?
2. Network protocols use big-endian ("network byte order"). What do `htonl`
   and `ntohl` do, and why are they needed?

## 2. Floating point (`float_demo.c`, `float_demo.py`)

The C program prints the sign/exponent/fraction of several floats and flags
infinities and NaNs. The Python program shows why `0.1 + 0.2 != 0.3` and why
floating-point addition is **not associative** — properties of binary IEEE 754,
not of any one language.

### Questions
1. Why is `0.15625` exact but `0.1` is not? (Write each as a sum of powers of
   two.)
2. `(0.1+0.2)+0.3` and `0.1+(0.2+0.3)` differ. What does this imply for
   parallel reductions, where the order of additions is not fixed (Chapter 10)?
3. For the float `-2.0`, predict the sign/exponent/fraction and check it.

## 3. Integers (`integers.c`)

Shows that `0xFF` is `255` unsigned or `-1` signed, that arithmetic wraps
around, and the classic bug where `-1 < 1u` is **false** because `-1` converts
to a huge unsigned value.

### Questions
1. On an 8-bit signed type, what is `127 + 1`? Why?
2. Explain in one sentence why `for (unsigned i = n-1; i >= 0; i--)` is an
   infinite loop.

## 4. UTF-8 (`utf8.py`)

```bash
python3 utf8.py
```

Shows that `"Жена"` is 4 characters but 8 bytes, and that an emoji is 4 bytes.

### Questions
1. How many bytes does UTF-8 use for a code point in the ranges U+0000–007F,
   U+0080–07FF, U+0800–FFFF, U+10000–10FFFF?
2. Why can you not find the character length of a UTF-8 string by counting
   bytes?

## 5. Alignment and padding (`alignment.c`)

Two structs with the *same* fields have different sizes because of padding
inserted for alignment; largest-field-first packs tightest.

### Questions
1. Compute the size of `struct Loose` by hand from the alignment rules, then
   check it.
2. Why might a misaligned 8-byte load be slower (or, on some ISAs, trap)?

## 6. Addressing modes (`addressing_modes.asm`)

Real x86-64 assembly (System V ABI) called from C. Each function uses one
addressing mode: immediate, register, direct (RIP-relative), base+index*scale,
and an indexed loop.

```
immediate    : asm_immediate()        = 1234 (expect 1234)
register     : asm_register_add(7, 5) = 12 (expect 12)
direct        : asm_load_global()      = 42 (expect 42)
base+index   : asm_array_elem(arr, 2) = 30 (expect 30)
indexed loop : asm_sum(arr, 5)        = 150 (expect 150)
```

### Questions
1. `mov rax, [rdi + rsi*8]` loads `arr[i]` in one instruction. What are the
   base, index and scale, and why is the scale 8?
2. Disassemble the object with `objdump -d addressing_modes.o` and find the
   RIP-relative addressing used by `asm_load_global`.
3. Compare the same array-sum function in Compiler Explorer for x86-64, ARM64
   and RISC-V. Which ISAs have a scaled-index addressing mode, and which make
   you compute the address with a separate instruction?

## 7. The stack and recursion (`stack_recursion.c`)

```bash
./stack_recursion
```

Prints the address of a local variable at each recursion level, showing that
the stack grows downward and revealing the per-call frame size.

### Questions
1. From the byte distance between consecutive frames, what is the frame size
   of `recurse()`? Does it match what you expect for one `int` plus the saved
   return address and alignment?
2. Run `ulimit -s` (your stack limit) and `./stack_recursion 1000000`. Roughly
   at what depth does it crash, and does `depth × frame_size` match your stack
   limit?
3. In `gdb`, set a breakpoint inside `recurse`, use `bt` to see the frames and
   `info frame` to see the saved return address.
