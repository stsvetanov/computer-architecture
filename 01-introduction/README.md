# Chapter 1 — Introduction: Abstraction Levels, History and Trends

These examples make the central idea of Chapter 1 concrete: a computer is a
stack of abstraction levels, and the same task looks completely different at
each level. We look at how one line of C becomes machine code, we tabulate a
polynomial the way the Difference Engine did, and we read off the key numbers
of our own processor.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `square_sum.c` | C | One C loop → very different assembly at `-O0` vs `-O2` (the language/hardware gap) |
| `show_asm.sh` | shell | Emits the assembly and counts the loop instructions for you |
| `difference_engine.py` | Python | Computing `n² + n + 41` with additions only (method of finite differences) |
| `cpu_info.sh` | shell | Your processor's cores, cache sizes and SIMD extensions |

## Prerequisites

`gcc`, GNU `make`, `python3`, and a Linux shell (WSL is fine). See the
[top-level README](../README.md#prerequisites).

## 1. One line of C, many machine instructions

**Build and run:**

```bash
make run
```

Expected output:

```
sum of squares 0..99 = 328350 (expected 328350)
```

**Now look at the assembly:**

```bash
make asm
```

This writes `build/square_sum.O0.s` and `build/square_sum.O2.s` and prints a
rough instruction count for the body of `sum_of_squares()`, for example:

```
-O0 : 20 instruction lines in sum_of_squares()  ->  build/square_sum.O0.s
-O2 : 11 instruction lines in sum_of_squares()  ->  build/square_sum.O2.s
```

(The exact numbers depend on your compiler version.)

Open the two files and compare the loop:

- At **`-O0`** every variable (`i`, `s`) lives on the stack and is loaded and
  stored on every iteration. The code is a literal translation of the C.
- At **`-O2`** the variables stay in registers, the loop is often unrolled,
  and on an x86-64 machine with AVX you will see **vector** instructions
  (`paddq`, `pmuludq`, `ymm` registers) that process several array elements
  at once — a first glimpse of the SIMD idea from Section 1.5.2.

**Go further:** paste `sum_of_squares` into
[Compiler Explorer](https://godbolt.org) and switch the compiler between
x86-64, ARM64 and RISC-V. The same C produces three different instruction
sets — that is exactly the "ISA level" the book keeps returning to.

### Questions

1. How many times is the array value `a[i]` loaded from memory in the `-O0`
   version of one loop iteration? And in the `-O2` version?
2. At `-O2`, does the compiler use a multiply instruction, or does it do
   something else? Why might `a[i]*a[i]` be cheap?
3. In Compiler Explorer, which of the three ISAs uses the fewest instructions
   in the loop? Does fewer instructions mean faster? (Keep this question in
   mind for Chapters 3 and 11.)

## 2. The Difference Engine: a polynomial with additions only

```bash
python3 difference_engine.py
```

Expected output (first lines):

```
  n    additions   direct  match
----------------------------------
  0           41       41  yes
  1           43       43  yes
  2           47       47  yes
  ...
```

The program never multiplies in the `f_by_differences` routine: each new
value needs just two additions. This is why a purely mechanical adder — much
easier to build than a multiplier — can still tabulate a polynomial.

### Questions

1. The second difference of `n² + n + 41` is constant and equal to 2. What is
   the second difference of a general quadratic `a·n² + b·n + c`?
2. How many running values (and additions per step) would you need to
   tabulate a **cubic** polynomial this way?

## 3. Know your machine

```bash
./cpu_info.sh
```

This prints your CPU model, the number of cores and threads, the L1/L2/L3
cache sizes (and which cores share them), and the SIMD extensions your CPU
supports. **Write these numbers down.** You will use them to predict and
explain measurements in:

- Chapter 4 (cache sizes → where the latency curve steps up),
- Chapter 9 (cores and SIMD width → how much parallel speedup to expect),
- Chapter 11 (choosing a cache-blocking size).

On Windows use [CPU-Z](https://www.cpuid.com/softwares/cpu-z.html); on macOS
use *About This Mac* or `sysctl -a | grep machdep.cpu`.

### Questions

1. How many *physical* cores does your CPU have, and how many *hardware
   threads*? If they differ, what feature is responsible (Chapter 9)?
2. How much bigger is your L3 cache than your L1 data cache? By what factor?
3. What is the widest SIMD register your CPU supports (128, 256 or 512 bits),
   and how many single-precision floats fit in it?
