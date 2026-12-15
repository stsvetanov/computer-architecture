"""
base.py - the common architecture abstraction for the multi-architecture
processor simulator.

Each supported instruction set (RISC-V, TeachSim, Mic-1/IJVM, and the VHDL Hack
CPU) is an Architecture subclass. The design is deliberately simple and
*stateless on the server*: assembling a program and running it produces a list
of immutable "snapshots" (one per executed step), which the browser then steps
through. No student code is ever executed as native code - every architecture
has its own parser and interpreter written in Python.

A snapshot is a plain dict the front end can render directly:

    {
      "i":        step index,
      "kind":     "instr" | "micro",     # functional step or microinstruction
      "pc":       program counter,
      "line":     source line index being executed (for highlighting), or None,
      "text":     the instruction / microinstruction being executed,
      "regs":     {name: value, ...},    # all registers shown by the UI
      "changed":  [register names changed by this step],
      "flags":    {name: 0/1, ...} or None,
      "stack":    [values, top last] or None,
      "mem":      {address: value, ...}, # data memory cells written so far
      "touched":  address just read/written, or None,
      "console":  output produced so far (string),
      "halted":   bool,
      "note":     one-line human explanation,
      "extra":    architecture-specific dict (e.g. Mic-1 datapath) or None,
    }

The common metadata (registers, instruction reference, examples, theory,
datapath description) is returned by metadata() and drives the dynamic UI.
"""
from __future__ import annotations


class AsmError(Exception):
    """Raised by an architecture's assembler on invalid student input."""


_REGISTRY = {}


def register(cls):
    """Class decorator: registers a singleton instance of the architecture."""
    _REGISTRY[cls.id] = cls()
    return cls


def get(arch_id):
    return _REGISTRY.get(arch_id)


def all_architectures():
    return list(_REGISTRY.values())


class Architecture:
    # ---- identity / metadata (override in subclasses) ----
    id = ""
    name = ""
    tagline = ""
    # "functional" = one step per ISA instruction;
    # "micro"      = also steps microinstructions (Mic-1);
    # "vhdl"       = executed by GHDL, handled specially (Hack).
    kind = "functional"
    supports_micro = False
    chapters = []              # related textbook chapters

    # Data the UI needs; subclasses set these.
    registers = []             # [{"name","group","bits"}]
    flags = []                 # [{"name","desc"}]
    addressing_modes = []      # [{"name","syntax","desc"}]
    instructions = []          # [{"mnemonic","format","desc"}]
    examples = []              # [{"id","name","desc","source","tags":[...]}]
    theory = {}                # see docs: objectives/background/terms/...
    datapath = None            # optional {"svg": "...", "signals":[...]}

    MAX_STEPS = 4000

    # ---- behaviour (override) ----
    def assemble(self, source):
        """Parse source text into an internal program object. Raise AsmError."""
        raise NotImplementedError

    def trace(self, program, max_steps, stdin):
        """Execute, returning a list of snapshots (see module docstring)."""
        raise NotImplementedError

    # ---- common API used by the server ----
    def metadata(self):
        return {
            "id": self.id, "name": self.name, "tagline": self.tagline,
            "kind": self.kind, "supports_micro": self.supports_micro,
            "chapters": self.chapters,
            "registers": self.registers, "flags": self.flags,
            "addressing_modes": self.addressing_modes,
            "instructions": self.instructions,
            "examples": [{"id": e["id"], "name": e["name"],
                          "desc": e.get("desc", ""), "tags": e.get("tags", []),
                          "source": e["source"]}
                         for e in self.examples],
            "editable": getattr(self, "editable", True),
            "theory": self.theory,
            "datapath": self.datapath,
        }

    def example_source(self, example_id):
        for e in self.examples:
            if e["id"] == example_id:
                return e["source"]
        return None

    def run(self, source, max_steps=None, stdin=""):
        limit = min(max_steps or self.MAX_STEPS, self.MAX_STEPS)
        try:
            program = self.assemble(source)
        except AsmError as e:
            return {"ok": False, "error": str(e)}
        try:
            steps = self.trace(program, limit, stdin or "")
        except AsmError as e:
            return {"ok": False, "error": str(e)}
        truncated = len(steps) >= limit
        return {
            "ok": True, "arch": self.id, "steps": steps,
            "truncated": truncated, "max_steps": limit,
        }


# ---- small helpers shared by the functional interpreters -----------------
def to_signed(value, bits):
    value &= (1 << bits) - 1
    if value & (1 << (bits - 1)):
        value -= (1 << bits)
    return value


def to_unsigned(value, bits):
    return value & ((1 << bits) - 1)
