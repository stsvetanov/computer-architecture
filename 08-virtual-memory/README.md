# Chapter 8 — Virtual Memory

Every address your program uses is *virtual*; the hardware and the OS translate
it to a physical address on every access, through page tables and the TLB.
These examples make the invisible machinery visible: two processes using the
same address for different memory (copy-on-write), memory that does not exist
until you touch it (lazy allocation and page faults), address translation done
by hand, and the performance cost of missing in the TLB.

> These experiments need Linux. Use **WSL** on Windows (the whole repository
> targets WSL). macOS/Windows alternatives are noted in the book.

> **Interactive OS/memory models (`make web`).** The web interface adds
> browser experiments for **demand paging & page replacement** (FIFO / LRU /
> OPT page faults) and **memory allocation & fragmentation** (first/best/worst
> fit), complementing the command-line tools below.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `cow_fork.c` | C | Same virtual address, different physical memory; copy-on-write |
| `page_faults.c` | C | Lazy allocation: first touch faults a page in, later touches are free |
| `pagetable.py` | Python | Single-level and two-level address translation by hand |
| `tlb_matrix.c` | C | TLB misses: why a column walk of a big matrix is so slow |
| `address_space.sh` | shell | A real process's memory map from `/proc` |

## Prerequisites

`gcc`, `make`, `python3`, Linux/WSL. Optional: `perf` for the TLB counters.

## 1. Copy-on-write (`cow_fork.c`)

```bash
make cow_fork && ./cow_fork
```

```
child : &x = 0x55... x = 2
parent: &x = 0x55... x = 1
```

The address is identical in both processes, but the values differ: each has
its own physical page. The child got its private copy only when it wrote to
`x` — that is copy-on-write, and it makes `fork()` cheap.

### Questions
1. Why do both processes print the *same* address for `x`?
2. If the child only *read* `x` and never wrote it, would the kernel ever copy
   the page? Why does that make launching a big program fast?

## 2. Lazy allocation and page faults (`page_faults.c`)

```bash
make page_faults && ./page_faults
```

Allocates 256 MB and touches one byte per page, twice. The first pass causes
~65 000 minor page faults (one per page) and is slow; the second pass touches
the same memory with almost no faults.

Also try:

```bash
/usr/bin/time -v ./page_faults   # see "Minor (reclaiming a frame) page faults"
```

### Questions
1. 256 MB with 4 KB pages is 65 536 pages. Does the first-pass fault count
   match? What are the leftover faults from?
2. Why does `malloc` of 256 MB return almost instantly, even though the memory
   is not yet backed by physical frames?
3. What is the difference between a *minor* and a *major* page fault?

## 3. Address translation by hand (`pagetable.py`)

```bash
python3 pagetable.py
```

Splits virtual addresses into page number and offset (and into directory/table
indices for the two-level scheme), walks the page table, and prints the
physical address — or a page fault for unmapped pages.

### Questions
1. For a 32-bit address and 4 KB pages, how many entries does a single flat
   page table have, and how much memory does it need (4 bytes/entry)?
2. A process uses only 8 MB near address 0 and 4 KB near the top of memory.
   How many second-level tables does the two-level scheme allocate, and how
   much page-table memory does that save versus the flat table?
3. Modern x86-64 uses a *four-level* table (9+9+9+9+12 bits). Extend the script
   to translate a 48-bit address.

## 4. The TLB (`tlb_matrix.c`)

```bash
make tlb_matrix && ./tlb_matrix
# see the translations miss:
perf stat -e dTLB-loads,dTLB-load-misses,cache-misses ./tlb_matrix
```

Summing a 128 MB matrix by columns jumps a whole row (several pages) on every
step, so it misses in the TLB *and* the cache. Expect the column walk to be
many times slower, with a large `dTLB-load-misses` count.

### Questions
1. If your L2 TLB has 2048 entries for 4 KB pages, its reach is 8 MB. The
   128 MB matrix is far bigger — why does that doom the column walk?
2. Huge pages (2 MB) multiply the TLB reach by 512. Add
   `madvise(a, bytes, MADV_HUGEPAGE)` after the `malloc` and re-measure. Does
   the column walk speed up?
3. How is this related to, but different from, the cache effect in Chapter 4's
   `loop_order.c`? (Hint: cache lines vs pages.)

## 5. Your own address space (`address_space.sh`)

```bash
./address_space.sh
cat /proc/self/maps     # the full map with addresses
```

Shows the page size, the regions of a process (code `r-xp`, data/heap/stack
`rw-p`, libraries), and confirms that no region is both writable and
executable (W^X). Also shows page-table memory from `/proc/meminfo`.

### Questions
1. Find the stack and a shared library in the map. Which permissions does each
   have, and why is the stack not executable?
2. Run `cat /proc/self/maps` twice. Do the addresses change between runs? (That
   is ASLR — see Chapter 12.)
