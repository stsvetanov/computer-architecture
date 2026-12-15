"""
cputrace.py - turn a Hack-CPU simulation VCD into a step-by-step trace.

Chapter 3's VHDL testbenches (tb_add, tb_sum) dump every internal CPU signal
to a VCD. This module reads that recorded trace (via vcd.py) and produces one
row per clock cycle holding the architectural state the student cares about:
the program counter, the instruction (disassembled), the A and D registers,
the ALU output, the control signals, and the memory write bus. The browser
(static/js/cpu.js) then lets the student step forward and backward through the
program's execution - a headless, trace-driven alternative to single-stepping
in a simulator.

This consumes a REAL simulation trace; nothing here is modelled or faked.
"""
from __future__ import annotations

from bisect import bisect_right

# CPU signals we extract, by their (lower-cased) VHDL name. They all live in
# the CPU scope (path ending in "cpu").
_CPU_SIGNALS = ["pc", "instruction", "a_out", "d_out", "alu_out",
                "writem", "addressm", "outm", "is_c", "load_a", "load_d",
                "jump"]

_DEST = ["", "M", "D", "MD", "A", "AM", "AD", "AMD"]
_JUMP = ["", "JGT", "JEQ", "JGE", "JLT", "JNE", "JLE", "JMP"]
# comp field (bits a c1..c6) -> mnemonic, for the common Hack computations
_COMP = {
    "0101010": "0", "0111111": "1", "0111010": "-1", "0001100": "D",
    "0110000": "A", "0001101": "!D", "0110001": "!A", "0001111": "-D",
    "0110011": "-A", "0011111": "D+1", "0110111": "A+1", "0001110": "D-1",
    "0110010": "A-1", "0000010": "D+A", "0010011": "D-A", "0000111": "A-D",
    "0000000": "D&A", "0010101": "D|A",
    "1110000": "M", "1110001": "!M", "1110011": "-M", "1110111": "M+1",
    "1110010": "M-1", "1000010": "D+M", "1010011": "D-M", "1000111": "M-D",
    "1000000": "D&M", "1010101": "D|M",
}


def _bits_defined(bits):
    return all(c in "01" for c in bits)


def hack_disasm(bits):
    """Disassemble a 16-bit Hack instruction (a string of '0'/'1')."""
    if not _bits_defined(bits) or len(bits) != 16:
        return "?"
    if bits[0] == "0":
        return "@" + str(int(bits, 2))            # A-instruction
    comp = bits[3:10]                             # a + c1..c6
    dest = _DEST[int(bits[10:13], 2)]
    jump = _JUMP[int(bits[13:16], 2)]
    mn = _COMP.get(comp, "?")
    out = (dest + "=" if dest else "") + mn
    if jump:
        out += ";" + jump
    return out


def _as_int(bits):
    return int(bits, 2) if _bits_defined(bits) else None


def _signed(bits):
    if not _bits_defined(bits):
        return None
    v = int(bits, 2)
    if bits[0] == "1":
        v -= (1 << len(bits))
    return v


class _SignalView:
    """Random access to a signal's value at (strictly before) a given time."""

    def __init__(self, changes):
        self.times = [c[0] for c in changes]
        self.vals = [c[1] for c in changes]

    def before(self, t):
        i = bisect_right(self.times, t - 1) - 1   # last change with time < t
        if i < 0:
            return None
        return self.vals[i]


def _find(signals, changes, name, prefer_scope="cpu"):
    """Return a _SignalView for the signal 'name', preferring the CPU scope."""
    best = None
    for s in signals:
        if s["name"] != name:
            continue
        if s["path"].endswith(prefer_scope):
            return _SignalView(changes[s["id"]])
        best = s
    return _SignalView(changes[best["id"]]) if best else None


def build_cpu_trace(vcd_data, max_steps=400):
    """Build the step list from a parsed VCD (see vcd.parse_vcd)."""
    signals = vcd_data["signals"]
    changes = vcd_data["changes"]

    clk = _find(signals, changes, "clk", prefer_scope="")
    if clk is None:
        return {"error": "no clk signal found in VCD", "steps": []}

    views = {}
    missing = []
    for name in _CPU_SIGNALS:
        v = _find(signals, changes, name)
        if v is None:
            missing.append(name)
        views[name] = v

    # Rising edges of the clock.
    edges = []
    prev = "0"
    for t, val in zip(clk.times, clk.vals):
        if prev == "0" and val == "1":
            edges.append(t)
        prev = val

    steps = []
    mem = {}                       # address(int) -> value(int), accumulated
    truncated = len(edges) > max_steps
    for cyc, t in enumerate(edges[:max_steps]):
        def g(name):
            v = views.get(name)
            return v.before(t) if v else None

        instr = g("instruction") or ""
        pc = _as_int(g("pc") or "")
        writem = (g("writem") == "1")
        addr = _as_int(g("addressm") or "")
        outm = _as_int(g("outm") or "")
        if writem and addr is not None and outm is not None:
            mem[addr] = outm

        steps.append({
            "cycle": cyc,
            "time": t - 1,          # VCD time just before the clock edge
            "pc": pc,
            "instruction": instr,
            "asm": hack_disasm(instr),
            "A": _as_int(g("a_out") or ""),
            "D": _signed(g("d_out") or ""),
            "alu_out": _signed(g("alu_out") or ""),
            "writeM": writem,
            "addressM": addr,
            "outM": _signed(g("outm") or ""),
            "is_c": g("is_c") == "1",
            "load_a": g("load_a") == "1",
            "load_d": g("load_d") == "1",
            "jump": g("jump") == "1",
            "mem": {str(k): v for k, v in sorted(mem.items())},
        })

    return {
        "steps": steps,
        "truncated": truncated,
        "missing_signals": missing,
        "num_edges": len(edges),
    }
