# Chapter 12 — Hardware Security

> **These are defensive, educational demonstrations.** Each one shows *why* a
> hardware or compiler protection exists by letting you observe the problem it
> solves. There is **no exploit code** here — no shellcode, no control-flow
> hijacking, no secret exfiltration, no working Spectre/Meltdown attack. Run
> everything on your own machine, for learning only.

Security is where all the microarchitecture of this book comes back as a
liability: caches leak timing, speculation leaves traces, and a stack buffer
sits right next to a return address. These examples make those facts concrete
and show the defences.

## Examples

| File | Language | What it demonstrates (defensively) |
|------|----------|------------------------------------|
| `stack_overflow.c` | C | A buffer overflow and the stack canary that catches it |
| `constant_time_compare.c` | C | A timing side channel in string compare, and the fix |
| `flush_reload_timing.c` | C (x86-64) | The cached-vs-flushed timing gap behind cache attacks |
| `aslr.sh` | shell | Address-space randomisation changing addresses each run |
| `vulns.sh` | shell | Your CPU's reported vulnerabilities and active mitigations |

## Prerequisites

`gcc`, `make`, Linux/WSL. `flush_reload_timing` needs an x86-64 CPU
(`rdtscp`, `clflush`). `checksec` (optional) inspects binary protections.

## 1. Buffer overflow and the stack canary (`stack_overflow.c`)

Built two ways so you can compare:

```bash
make guard_on guard_off
./guard_on  8     # fits, prints a greeting
./guard_on  40    # overflow -> "*** stack smashing detected ***", aborts
./guard_off 40    # overflow with no canary -> usually a segfault
checksec --file=guard_on    # see which protections are compiled in
```

The 16-byte buffer sits just below the saved return address (Figure 12.1).
Writing 40 bytes into it corrupts the canary the compiler placed in between;
the check before `return` sees the change and aborts instead of returning to a
corrupted address.

### Questions
1. Why does `guard_on` *abort cleanly* while `guard_off` *segfaults* (or worse)
   for the same input? What does the canary protect?
2. A canary stops a *return-address* overwrite being used silently. Name two
   other defences (in this folder) that also target memory-corruption bugs.
3. Why is `strcpy` the root cause here, and what should the code use instead?

## 2. Timing side channel (`constant_time_compare.c`)

```bash
make constant_time_compare && ./constant_time_compare
```

The naive compare returns at the first mismatching byte, so its time grows
with how many leading bytes a guess gets right — a leak. The constant-time
version always examines every byte and runs in flat time.

### Questions
1. Why does the naive column rise as the matching prefix grows? How could an
   attacker turn that into recovering a secret one byte at a time?
2. The constant-time version ORs all byte differences. Why must it avoid an
   early `return` and any data-dependent branch?
3. Where in real software must constant-time comparison be used (passwords,
   MACs, tokens)? Name a standard function that provides it.

## 3. The cache timing gap (`flush_reload_timing.c`)

```bash
make flush_reload_timing && ./flush_reload_timing
```

Measures the latency of reading one cache line when it is cached versus just
after flushing it, over 100 000 samples, and prints two histograms — the
two-humped picture of Figure 12.2. The gap (often 150–300 cycles) is the
signal every cache side channel depends on. **This program has no secret and
leaks nothing**; it only shows the gap exists.

### Questions
1. What is the cycle gap between the two humps on your CPU? Convert it to
   nanoseconds using your clock speed.
2. Why is this gap, on its own, enough to build a covert channel that reports
   "was address X accessed?" — the final step of Spectre/Meltdown?
3. Why does adding an `lfence` after a bounds check (Spectre v1 mitigation)
   cost performance? What does it prevent the CPU from doing?

## 4. ASLR (`aslr.sh`)

```bash
./aslr.sh
cat /proc/self/maps        # run twice; compare the stack/libc addresses
```

Shows the stack and libc at different addresses each run, then fixed when ASLR
is disabled with `setarch -R`.

### Questions
1. Why does randomising addresses defeat a "return to a known address" attack?
2. ASLR, W^X and the stack canary are separate defences. Why use all three
   (defence in depth) rather than relying on one?

## 5. Your CPU's vulnerabilities (`vulns.sh`)

```bash
./vulns.sh
grep -r . /sys/devices/system/cpu/vulnerabilities/
```

Lists each known transient-execution vulnerability and whether your CPU is
affected or mitigated.

### Questions
1. Which entries say "Not affected", and which show an active "Mitigation"?
2. Pick two (e.g. `meltdown`, `spectre_v2`) and explain the mitigation in one
   sentence each.
3. Many mitigations cost performance. Why is that an architecture trade-off,
   not just a software one?

## A note on scope

The textbook's Chapter 12 also discusses Rowhammer, full Flush+Reload attacks,
Spectre proof-of-concept code, and trusted execution (SGX/TrustZone). Those are
covered in the reading, not reproduced as runnable attacks here: this
repository deliberately stops at the *measurements and defences* that are safe
and instructive for a course. To study the attacks themselves, use the
references in the textbook in an isolated lab environment.
