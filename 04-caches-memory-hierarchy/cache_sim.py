#!/usr/bin/env python3
"""
cache_sim.py - decompose an address and simulate a cache.

Chapter 4, Sections 4.3.3 and 4.4.2. Two things in one small tool:

  1. Address breakdown. Given a cache (total size, line size, associativity),
     an address splits into  TAG | INDEX | OFFSET . This is exactly the
     "address structure" exam-style exercise. Run:

         python3 cache_sim.py decode 0x1A2B3C --size 32768 --line 64 --ways 8

  2. A cache simulator. A set-associative, LRU cache runs over an access
     trace and reports hits, misses, and the "three Cs" classification of
     each miss (compulsory / capacity / conflict). The demo at the bottom
     shows why walking a matrix by columns misses far more than by rows,
     tying back to loop_order.c.

         python3 cache_sim.py demo
"""
import argparse
from collections import OrderedDict


def log2_exact(x: int) -> int:
    """Return log2(x), requiring x to be a power of two."""
    if x <= 0 or (x & (x - 1)) != 0:
        raise ValueError(f"{x} is not a power of two")
    return x.bit_length() - 1


class Cache:
    def __init__(self, size_bytes, line_bytes, ways):
        if size_bytes % (line_bytes * ways) != 0:
            raise ValueError("size must be a multiple of line*ways")
        self.line = line_bytes
        self.ways = ways
        self.num_lines = size_bytes // line_bytes
        self.num_sets = self.num_lines // ways
        self.offset_bits = log2_exact(line_bytes)
        self.index_bits = log2_exact(self.num_sets)
        # One OrderedDict per set, acting as an LRU list of tags.
        self.sets = [OrderedDict() for _ in range(self.num_sets)]
        # Bookkeeping for the three-Cs classification.
        self.seen_blocks = set()        # every block ever requested
        self.fully = OrderedDict()      # a same-size fully-associative LRU
        self.fully_cap = self.num_lines
        self.stats = dict(hits=0, compulsory=0, capacity=0, conflict=0)

    def split(self, addr):
        offset = addr & (self.line - 1)
        index = (addr >> self.offset_bits) & (self.num_sets - 1)
        tag = addr >> (self.offset_bits + self.index_bits)
        block = addr >> self.offset_bits
        return tag, index, offset, block

    def access(self, addr):
        tag, index, _, block = self.split(addr)
        s = self.sets[index]
        if tag in s:
            s.move_to_end(tag)          # LRU: mark as most-recently used
            self._fully_access(block)
            self.stats["hits"] += 1
            return "hit"

        # It is a miss in our cache. Classify it.
        if block not in self.seen_blocks:
            kind = "compulsory"         # never requested before
        else:
            # Would a same-size FULLY-associative cache have hit? If not, the
            # block was evicted for lack of capacity -> capacity miss.
            # If it would have hit, our limited associativity is to blame ->
            # conflict miss.
            kind = "conflict" if block in self.fully else "capacity"
        self.stats[kind] += 1

        # Install the block (evict LRU if the set is full).
        if len(s) >= self.ways:
            s.popitem(last=False)
        s[tag] = True
        self.seen_blocks.add(block)
        self._fully_access(block)
        return kind

    def _fully_access(self, block):
        if block in self.fully:
            self.fully.move_to_end(block)
        else:
            if len(self.fully) >= self.fully_cap:
                self.fully.popitem(last=False)
            self.fully[block] = True

    def report(self, title):
        s = self.stats
        total_miss = s["compulsory"] + s["capacity"] + s["conflict"]
        total = s["hits"] + total_miss
        print(f"{title}")
        print(f"  accesses : {total}")
        print(f"  hits     : {s['hits']} ({100 * s['hits'] / total:.1f}%)")
        print(f"  misses   : {total_miss} ({100 * total_miss / total:.1f}%)")
        print(f"    compulsory : {s['compulsory']}")
        print(f"    capacity   : {s['capacity']}")
        print(f"    conflict   : {s['conflict']}")


def cmd_decode(args):
    c = Cache(args.size, args.line, args.ways)
    addr = int(args.address, 0)
    tag, index, offset, _ = c.split(addr)
    tag_bits = 64 - c.offset_bits - c.index_bits
    print(f"Cache: {args.size} B, {args.line} B lines, {args.ways}-way "
          f"({c.num_sets} sets, {c.num_lines} lines)")
    print(f"Address 0x{addr:X} ({addr}) splits as:")
    print(f"  offset : {c.offset_bits:2d} bits -> {offset}  (byte within line)")
    print(f"  index  : {c.index_bits:2d} bits -> {index}  (which set)")
    print(f"  tag    : {tag_bits:2d} bits -> 0x{tag:X}")
    print(f"  => block address = 0x{addr >> c.offset_bits:X}")


def cmd_demo(args):
    # Model a tiny cache so the effects are visible: 2 KB, 64 B lines, 4-way.
    # Walk an N x N matrix of 4-byte elements by rows and by columns.
    N = 64
    elem = 4
    base = 0x100000

    def addr(i, j):
        return base + (i * N + j) * elem

    print("Walking a 64x64 matrix of 4-byte floats through a small cache")
    print("(2 KB, 64 B lines, 4-way set-associative, LRU):\n")

    row = Cache(2048, 64, 4)
    for i in range(N):
        for j in range(N):
            row.access(addr(i, j))
    row.report("Row-major access  (for i: for j: A[i][j])")

    print()
    col = Cache(2048, 64, 4)
    for j in range(N):
        for i in range(N):
            col.access(addr(i, j))
    col.report("Column access     (for j: for i: A[i][j])")

    print("\nRow-major reuses each 64-byte line for 16 consecutive floats;")
    print("column access touches one float per line, so it misses far more.")
    print("This is loop_order.c, counted exactly instead of timed.")


def main():
    p = argparse.ArgumentParser(description="address decode + cache simulator")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("decode", help="split an address into tag/index/offset")
    d.add_argument("address", help="e.g. 0x1A2B3C or 1715004")
    d.add_argument("--size", type=int, default=32768, help="cache size (bytes)")
    d.add_argument("--line", type=int, default=64, help="line size (bytes)")
    d.add_argument("--ways", type=int, default=8, help="associativity")
    d.set_defaults(func=cmd_decode)

    dm = sub.add_parser("demo", help="simulate row vs column matrix access")
    dm.set_defaults(func=cmd_demo)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
