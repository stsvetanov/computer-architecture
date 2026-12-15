"""
hack.py - the Hack CPU (nand2tetris) architecture entry.

Hack is special: it is already implemented in VHDL and executed by GHDL
(Chapters 2-3). Rather than re-implement it as a Python interpreter, this
architecture exposes metadata and the two preset programs, and the web API
runs the real VHDL simulation and converts the recorded trace into the common
snapshot format. The program is therefore selected from a list (not freely
edited), and execution is a VHDL HARDWARE simulation, not a functional model.
"""
from __future__ import annotations

from .base import Architecture, AsmError, register


@register
class Hack(Architecture):
    id = "hack"
    name = "Hack CPU (nand2tetris)"
    tagline = "A real VHDL CPU executed in GHDL (hardware simulation)"
    kind = "vhdl"
    supports_micro = False
    editable = False
    chapters = [2, 3]

    registers = [
        {"name": "PC", "group": "special", "bits": 15},
        {"name": "A", "group": "general", "bits": 16},
        {"name": "D", "group": "general", "bits": 16},
        {"name": "ALUout", "group": "special", "bits": 16},
    ]
    flags = []
    addressing_modes = [
        {"name": "A-instruction", "syntax": "@value",
         "desc": "load a 15-bit constant into A"},
        {"name": "Destination/computation", "syntax": "dest=comp;jump",
         "desc": "the C-instruction computes with the ALU and may jump"},
    ]
    instructions = [
        {"mnemonic": "@value", "format": "A", "desc": "A = value"},
        {"mnemonic": "dest=comp;jump", "format": "C",
         "desc": "ALU computation, optional store (A/D/M) and jump"},
    ]
    examples = [
        {"id": "add", "name": "Add (2 + 3)", "tags": ["add"],
         "desc": "the official Add.hack: RAM[0] = 2 + 3",
         "source": "tb_add"},
        {"id": "sum", "name": "Sum 1..5 (loop)", "tags": ["loop"],
         "desc": "a loop with a conditional jump: RAM[0] = 15",
         "source": "tb_sum"},
    ]

    def metadata(self):
        d = super().metadata()
        d["editable"] = False
        return d

    # Hack is executed by the VHDL pipeline in api.py; these are not used.
    def assemble(self, source):
        raise AsmError("Hack programs are preset and run in GHDL (not editable)")

    def trace(self, program, max_steps, stdin):
        raise AsmError("handled by the VHDL pipeline")

    theory = {
        "objectives": [
            "See a real hardware CPU (described in VHDL) execute a program.",
            "Relate the A/D/PC registers and the ALU to the Chapter 2 chips.",
            "Contrast a hardware (VHDL) simulation with the functional models.",
        ],
        "background": (
            "The Hack CPU is the nand2tetris processor built from gates up in "
            "Chapter 2's VHDL and wired together in Chapter 3. It has two "
            "registers (A and D), a program counter, and an ALU. Instructions "
            "are either A-instructions (@value, which load A) or C-instructions "
            "(dest=comp;jump). Here the program runs in GHDL - an actual "
            "hardware simulation - and the recorded signal trace is replayed "
            "cycle by cycle."),
        "terms": [
            {"term": "A-instruction", "def": "@n loads the 15-bit constant n "
                                             "into the A register."},
            {"term": "C-instruction", "def": "dest=comp;jump: the ALU computes "
                                             "comp, stores it in A/D/M, and may "
                                             "jump."},
            {"term": "M", "def": "the memory word addressed by A (RAM[A])."},
        ],
        "controls": (
            "Pick one of the two preset programs and step through it. Because "
            "this is a VHDL simulation, the program is fixed (edit it in the "
            "Chapter 3 VHDL files). The registers and the memory write bus come "
            "straight from the GHDL waveform."),
        "observe": (
            "Watch the PC advance, A and D change, and the write bus store the "
            "partial sums into RAM. Compare the same 'add' and 'sum' tasks with "
            "the functional architectures."),
        "interpret": (
            "These steps are real HARDWARE clock cycles of the VHDL CPU - unlike "
            "the functional simulators, where a step is one ISA instruction. So "
            "this is the one architecture whose step count corresponds to clock "
            "cycles."),
        "exercises": [
            "Count the clock cycles per instruction. Why does each take one "
            "cycle on this single-cycle datapath?",
            "Compare the Hack 'sum 1..5' with the RISC-V and TeachSim versions: "
            "which uses the fewest instructions?",
            "Open the same run as a waveform (Chapter 3) and find the pc signal.",
        ],
        "references": [
            "Nisan & Schocken, The Elements of Computing Systems (nand2tetris).",
            "Textbook Chapters 2 (digital logic) and 3 (microarchitecture).",
            "The VHDL implementation in 02-digital-logic/vhdl and "
            "03-microarchitecture/vhdl.",
        ],
    }
