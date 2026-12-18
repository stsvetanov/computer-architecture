#!/usr/bin/env python3
"""
mesi.py - a functional simulation of the MESI cache coherence protocol.

Chapter 9, Section 9.5.2 (cache coherence) and 9.5.3 (false sharing).

Several cores each have a small private cache. All caches snoop one shared
bus. Every cache line is in one of four states (Figure 9.4):

  M  Modified   the only copy, dirty (newer than memory)
  E  Exclusive  the only copy, clean
  S  Shared     this and possibly other caches have clean copies
  I  Invalid    not valid in this cache

Processor requests and the bus transactions they cause:

  read hit  (M, E, S)  no bus traffic
  read miss            BusRd. A cache holding the line in M supplies the data
                       and writes it back (Flush); every copy becomes S. If no
                       other cache has the line, the reader gets it in E.
  write hit M          no bus traffic
  write hit E          silent upgrade to M (the point of the E state)
  write hit S          BusUpgr: invalidate every other copy, then M
  write miss           BusRdX: read the line with intent to modify. Other
                       copies are invalidated; an M copy is flushed first
                       (ownership transfer). The writer ends in M.
  eviction of M        write the line back to memory

This is an educational model: one atomic bus, no timing, no write buffers,
fully associative LRU caches. It counts coherence events exactly for the
operations you give it. They are SIMULATED events, not hardware counters.

The program runs the textbook's exercise (core 1 reads, core 2 reads, core 2
writes, core 1 reads) and a false-sharing comparison.
"""
from __future__ import annotations

LINE = 64             # bytes per cache line
WORD = 8              # bytes per word (a long)
WORDS = LINE // WORD

# Named variables used by the scenarios (byte addresses).
X = 0x00


class MesiSystem:
    def __init__(self, ncores=4, lines_per_cache=4):
        self.ncores = ncores
        self.capacity = lines_per_cache
        # cache[c] maps line address -> {"state", "data", "lru"}
        self.cache = [dict() for _ in range(ncores)]
        self.memory = {}                       # line address -> list of words
        self.tick = 0
        self.stats = dict(reads=0, writes=0, hits=0, misses=0,
                          bus_transactions=0, invalidations=0,
                          ownership_transfers=0, cache_to_cache=0,
                          memory_reads=0, writebacks=0)

    # ---- helpers ----
    @staticmethod
    def line_of(addr):
        return addr - addr % LINE

    def mem_line(self, la):
        return self.memory.setdefault(la, [0] * WORDS)

    def state(self, core, la):
        e = self.cache[core].get(la)
        return e["state"] if e else "I"

    def snapshot(self):
        lines = sorted(set(self.memory) |
                       {la for c in self.cache for la in c})
        return {
            "caches": [[{"line": la, "state": e["state"], "data": list(e["data"])}
                        for la, e in sorted(c.items())] for c in self.cache],
            "memory": [{"line": la, "data": list(self.mem_line(la))}
                       for la in lines],
        }

    def _evict_if_full(self, core, msgs, trans):
        c = self.cache[core]
        if len(c) < self.capacity:
            return
        victim = min(c, key=lambda la: c[la]["lru"])
        e = c.pop(victim)
        if e["state"] == "M":
            self.memory[victim] = list(e["data"])
            self.stats["writebacks"] += 1
            self.stats["bus_transactions"] += 1
            msgs.append({"kind": "WriteBack", "src": core, "dst": "mem",
                         "line": victim})
        trans.append({"core": core, "line": victim, "from": e["state"],
                      "to": "I", "why": "evicted (LRU)"})

    # ---- one processor request ----
    def access(self, core, op, addr, value=None):
        """Perform a read ('R') or write ('W') and return a step record."""
        if not 0 <= core < self.ncores:
            raise ValueError("core %d does not exist" % core)
        la, w = self.line_of(addr), (addr % LINE) // WORD
        self.tick += 1
        msgs, trans = [], []
        before = self.state(core, la)
        others = [o for o in range(self.ncores) if o != core]
        mine = self.cache[core].get(la)
        hit = mine is not None
        self.stats["reads" if op == "R" else "writes"] += 1
        self.stats["hits" if hit else "misses"] += 1

        if op == "R":
            if not hit:
                self._evict_if_full(core, msgs, trans)
                self.stats["bus_transactions"] += 1
                msgs.append({"kind": "BusRd", "src": core, "dst": "bus", "line": la})
                holders = [o for o in others if la in self.cache[o]]
                data = None
                for o in holders:
                    e = self.cache[o][la]
                    if e["state"] == "M":          # owner supplies + writes back
                        self.memory[la] = list(e["data"])
                        data = list(e["data"])
                        self.stats["writebacks"] += 1
                        self.stats["cache_to_cache"] += 1
                        self.stats["ownership_transfers"] += 1
                        msgs.append({"kind": "Flush", "src": o, "dst": core,
                                     "line": la, "note": "owner supplies the "
                                     "dirty line and writes it back"})
                    if e["state"] in ("M", "E"):
                        trans.append({"core": o, "line": la, "from": e["state"],
                                      "to": "S", "why": "snooped BusRd"})
                        e["state"] = "S"
                if data is None:
                    self.stats["memory_reads"] += 1
                    data = list(self.mem_line(la))
                    msgs.append({"kind": "MemRead", "src": "mem", "dst": core,
                                 "line": la})
                new = "S" if holders else "E"
                mine = self.cache[core][la] = {"state": new, "data": data,
                                               "lru": self.tick}
                trans.append({"core": core, "line": la, "from": "I", "to": new,
                              "why": "read miss" + (" (other copies exist)"
                                                    if holders else
                                                    " (no other copy)")})
            mine["lru"] = self.tick
            result = mine["data"][w]

        elif op == "W":
            if value is None:
                raise ValueError("a write needs a value")
            if hit and mine["state"] == "M":
                pass                                # private and dirty already
            elif hit and mine["state"] == "E":
                trans.append({"core": core, "line": la, "from": "E", "to": "M",
                              "why": "silent upgrade (no bus traffic)"})
                mine["state"] = "M"
            else:
                if hit:                             # S: invalidate the others
                    kind = "BusUpgr"
                else:
                    self._evict_if_full(core, msgs, trans)
                    kind = "BusRdX"
                self.stats["bus_transactions"] += 1
                msgs.append({"kind": kind, "src": core, "dst": "bus", "line": la})
                data = list(mine["data"]) if hit else None
                for o in others:
                    e = self.cache[o].get(la)
                    if not e:
                        continue
                    if e["state"] == "M":           # ownership transfer
                        self.memory[la] = list(e["data"])
                        data = list(e["data"])
                        self.stats["writebacks"] += 1
                        self.stats["cache_to_cache"] += 1
                        self.stats["ownership_transfers"] += 1
                        msgs.append({"kind": "Flush", "src": o, "dst": core,
                                     "line": la, "note": "ownership transfer"})
                    msgs.append({"kind": "Invalidate", "src": core, "dst": o,
                                 "line": la})
                    trans.append({"core": o, "line": la, "from": e["state"],
                                  "to": "I", "why": "snooped " + kind})
                    del self.cache[o][la]
                    self.stats["invalidations"] += 1
                if data is None:
                    self.stats["memory_reads"] += 1
                    data = list(self.mem_line(la))
                    msgs.append({"kind": "MemRead", "src": "mem", "dst": core,
                                 "line": la})
                trans.append({"core": core, "line": la, "from": before,
                              "to": "M", "why": "write " +
                              ("hit in S" if hit else "miss")})
                mine = self.cache[core][la] = {"state": "M", "data": data,
                                               "lru": self.tick}
            mine["data"][w] = int(value)
            mine["lru"] = self.tick
            result = int(value)
        else:
            raise ValueError("op must be R or W")

        return {"core": core, "op": op, "addr": addr, "line": la, "word": w,
                "value": result, "hit": hit, "before": before,
                "after": self.state(core, la), "messages": msgs,
                "transitions": trans, "stats": dict(self.stats),
                **self.snapshot()}


# ---------------------------------------------------------------------------
# Operation lists and scenarios
# ---------------------------------------------------------------------------
def parse_ops(text, ncores=4):
    """Parse 'P0 R 0x00; P1 W 0x08 5; P0 I 0x00' (I = increment = R then W)."""
    ops = []
    for raw in text.replace("\n", ";").split(";"):
        tok = raw.split()
        if not tok:
            continue
        if len(tok) < 3 or tok[0][0] not in "Pp" or tok[1].upper() not in "RWI":
            raise ValueError("bad operation %r (use e.g. 'P0 R 0x00', "
                             "'P1 W 0x08 5' or 'P0 I 0x00')" % raw.strip())
        core = int(tok[0][1:])
        if not 0 <= core < ncores:
            raise ValueError("core P%d does not exist (%d cores)" % (core, ncores))
        addr = int(tok[2], 0)
        if addr < 0 or addr > 0x3FF or addr % WORD:
            raise ValueError("address %s must be a multiple of 8 in 0..0x3F8"
                             % tok[2])
        op = tok[1].upper()
        if op == "W":
            if len(tok) < 4:
                raise ValueError("write needs a value: %r" % raw.strip())
            ops.append((core, "W", addr, int(tok[3], 0)))
        else:
            ops.append((core, op, addr, None))
    if len(ops) > 200:
        raise ValueError("at most 200 operations")
    return ops


def _incs(pairs, rounds):
    """Interleaved increments: for each round, each (core, addr) does R+W."""
    return [(c, "I", a, None) for _ in range(rounds) for c, a in pairs]


SCENARIOS = {
    "multiple-readers": {
        "title": "Multiple readers",
        "ops": lambda n, r: [(c, "R", X, None) for c in range(n)],
        "explain": "The first reader gets the line in E (no one else has it). "
                   "The second read is snooped: the first copy drops to S and "
                   "both share it. Further reads add S copies; reads of S "
                   "lines never cause invalidations."},
    "read-then-write": {
        "title": "Reader followed by a writer (textbook exercise 7)",
        "ops": lambda n, r: [(0, "R", X, None), (1, "R", X, None),
                             (1, "W", X, 1), (0, "R", X, None)],
        "explain": "P0 reads: E. P1 reads: S, S. P1 writes: BusUpgr "
                   "invalidates P0's copy, P1 goes to M. P0 reads again: P1 "
                   "supplies the dirty line (Flush, written back), both S."},
    "competing-writers": {
        "title": "Competing writers",
        "ops": lambda n, r: [(i % 2, "W", X, i + 1) for i in range(2 * r)],
        "explain": "Two cores write the same word in turn. Every write misses "
                   "and steals the line in M from the other core: an "
                   "ownership transfer and an invalidation per write."},
    "true-sharing": {
        "title": "True sharing (all cores increment the same counter)",
        "ops": lambda n, r: _incs([(c, X) for c in range(n)], r),
        "explain": "Every core updates the SAME variable x, so they genuinely "
                   "need each other's data. The line moves on every update; "
                   "the final value counts every increment."},
    "false-sharing": {
        "title": "False sharing (independent counters in one line)",
        "ops": lambda n, r: _incs([(c, c * WORD) for c in range(n)], r),
        "explain": "Core c increments its own counter at 0x00 + 8c (P0 x at "
                   "0x00, P1 y at 0x08, ...). No two cores touch the same "
                   "variable, but all counters live in line 0x00, so every "
                   "write invalidates the other cores' copies."},
    "false-sharing-padded": {
        "title": "Padded alternative (one counter per line)",
        "ops": lambda n, r: _incs([(c, c * LINE) for c in range(n)], r),
        "explain": "The same increments with every counter padded to its own "
                   "64-byte line (0x00, 0x40, 0x80, ...). After the first miss "
                   "each core keeps its line in M and needs no more bus "
                   "traffic."},
}


def run(ops, ncores=4, lines_per_cache=4):
    """Run a list of (core, op, addr, value) and return all step records."""
    sysm = MesiSystem(ncores, lines_per_cache)
    steps = []
    for core, op, addr, value in ops:
        if op == "I":                       # increment: read, then write + 1
            r = sysm.access(core, "R", addr)
            r["label"] = "P%d reads 0x%02X (increment)" % (core, addr)
            steps.append(r)
            w = sysm.access(core, "W", addr, r["value"] + 1)
            w["label"] = "P%d writes 0x%02X = %d" % (core, addr, r["value"] + 1)
            steps.append(w)
        else:
            s = sysm.access(core, op, addr, value)
            s["label"] = ("P%d reads 0x%02X" % (core, addr) if op == "R" else
                          "P%d writes 0x%02X = %d" % (core, addr, value))
            steps.append(s)
    return {"ncores": ncores, "lines_per_cache": lines_per_cache,
            "line_bytes": LINE, "word_bytes": WORD, "steps": steps,
            "stats": dict(sysm.stats), "final": sysm.snapshot()}


def scenario(name, ncores=4, lines_per_cache=4, rounds=4):
    s = SCENARIOS[name]
    out = run(s["ops"](ncores, rounds), ncores, lines_per_cache)
    out.update(scenario=name, title=s["title"], explain=s["explain"])
    return out


def main():
    print("MESI cache coherence - functional simulation (simulated events)\n")
    r = scenario("read-then-write", ncores=2)
    print(r["title"])
    for s in r["steps"]:
        states = "  ".join("P%d:%s" % (c, s["caches"][c][0]["state"]
                                      if s["caches"][c] else "I")
                           for c in range(2))
        bus = ", ".join(m["kind"] for m in s["messages"]) or "-"
        print("  %-26s %-14s bus: %s" % (s["label"], states, bus))
    print()
    print("Coherence events for 8 interleaved increments per core:")
    print("  %-22s %8s %12s %10s" % ("layout", "bus txn", "invalidations",
                                     "transfers"))
    for name in ("false-sharing", "false-sharing-padded", "true-sharing"):
        st = scenario(name, ncores=2, rounds=8)["stats"]
        print("  %-22s %8d %12d %10d" % (name, st["bus_transactions"],
                                         st["invalidations"],
                                         st["ownership_transfers"]))
    print("\nFalse sharing causes the same traffic as true sharing, although")
    print("the two cores never use the same variable. Padding removes it.")


if __name__ == "__main__":
    main()
