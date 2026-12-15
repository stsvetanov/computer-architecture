"""
mic1.py - the Mic-1 microarchitecture executing a subset of IJVM.

A faithful (if trimmed) educational model of Tanenbaum's Mic-1, driven by the
real IJVM microprogram (projects/Mic1EMU/mic1ijvm.mal). It keeps the authentic
register names and microinstruction semantics:

  Registers : MAR, MDR, PC, MBR (and MBRU, its unsigned form), SP, LV, CPP,
              TOS, OPC, H.
  Datapath  : one register drives the B bus; the ALU computes f(H, B); the
              shifter may shift the result; the C bus writes the result into
              any set of registers. Memory read/fetch results appear two cycles
              later (so the microprogram has explicit wait microinstructions).
  Control   : a microprogram counter (MPC) indexes the control store; Main1
              dispatches to an instruction's microcode via the opcode in MBR.

Supported IJVM subset: NOP, BIPUSH, ILOAD, ISTORE, IINC, POP, DUP, SWAP, IADD,
ISUB, IAND, IOR, IFEQ, IFLT, IF_ICMPEQ, GOTO, HALT. (INVOKEVIRTUAL/IRETURN and
the WIDE prefix are documented as not yet modelled.)

The simulator steps at the MICROINSTRUCTION level; snapshots are flagged at
IJVM-instruction boundaries so the UI can also step one IJVM instruction at a
time. This is a microarchitecture simulation - its steps are micro-cycles of
the Mic-1 datapath, not the clock cycles of any real chip.
"""
from __future__ import annotations

import re

from .base import Architecture, AsmError, register, to_signed, to_unsigned

W = 0xFFFFFFFF


def _alu(func, H, B):
    """Evaluate the Mic-1 ALU+shifter for a (H, B) pair. Returns 32-bit value."""
    H = to_signed(H, 32)
    B = to_signed(B, 32)
    if func == "B":       out = B
    elif func == "A+B":   out = H + B
    elif func == "B-A":   out = B - H
    elif func == "A&B":   out = (H & B)
    elif func == "A|B":   out = (H | B)
    elif func == "B+1":   out = B + 1
    elif func == "B-1":   out = B - 1
    elif func == "A+B+1": out = H + B + 1
    elif func == "B<<8":  out = (to_unsigned(B, 32) << 8)
    else:
        raise AsmError("internal: bad ALU func %s" % func)
    return out & W


# One microinstruction: label, B-bus source, ALU function, C-bus destinations,
# memory ops, next microlabel, and optional jam (dispatch / conditional).
def mi(label, b=None, alu=None, c=(), mem=(), nxt=None, jam=None, taken=None,
       halt=False):
    return {"label": label, "b": b, "alu": alu, "c": list(c),
            "mem": set(mem), "nxt": nxt, "jam": jam, "taken": taken,
            "halt": halt}


# The control store (microprogram), transcribed from mic1ijvm.mal.
MICROCODE = [
    mi("Main1", b="PC", alu="B+1", c=["PC"], mem=["fetch"], jam="jmpc"),
    mi("nop1", nxt="Main1"),

    mi("iadd1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="iadd2"),
    mi("iadd2", b="TOS", alu="B", c=["H"], nxt="iadd3"),
    mi("iadd3", b="MDR", alu="A+B", c=["MDR", "TOS"], mem=["wr"], nxt="Main1"),

    mi("isub1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="isub2"),
    mi("isub2", b="TOS", alu="B", c=["H"], nxt="isub3"),
    mi("isub3", b="MDR", alu="B-A", c=["MDR", "TOS"], mem=["wr"], nxt="Main1"),

    mi("iand1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="iand2"),
    mi("iand2", b="TOS", alu="B", c=["H"], nxt="iand3"),
    mi("iand3", b="MDR", alu="A&B", c=["MDR", "TOS"], mem=["wr"], nxt="Main1"),

    mi("ior1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="ior2"),
    mi("ior2", b="TOS", alu="B", c=["H"], nxt="ior3"),
    mi("ior3", b="MDR", alu="A|B", c=["MDR", "TOS"], mem=["wr"], nxt="Main1"),

    mi("dup1", b="SP", alu="B+1", c=["SP", "MAR"], nxt="dup2"),
    mi("dup2", b="TOS", alu="B", c=["MDR"], mem=["wr"], nxt="Main1"),

    mi("pop1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="pop2"),
    mi("pop2", b="PC", alu="B", c=["PC"], nxt="pop3"),
    mi("pop3", b="MDR", alu="B", c=["TOS"], nxt="Main1"),

    mi("swap1", b="SP", alu="B-1", c=["MAR"], mem=["rd"], nxt="swap2"),
    mi("swap2", b="SP", alu="B", c=["MAR"], nxt="swap3"),
    mi("swap3", b="MDR", alu="B", c=["H"], mem=["wr"], nxt="swap4"),
    mi("swap4", b="TOS", alu="B", c=["MDR"], nxt="swap5"),
    mi("swap5", b="SP", alu="B-1", c=["MAR"], mem=["wr"], nxt="swap6"),
    mi("swap6", b="H", alu="B", c=["TOS"], nxt="Main1"),

    mi("bipush1", b="SP", alu="B+1", c=["SP", "MAR"], nxt="bipush2"),
    mi("bipush2", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="bipush3"),
    mi("bipush3", b="MBR", alu="B", c=["MDR", "TOS"], mem=["wr"], nxt="Main1"),

    mi("iload1", b="LV", alu="B", c=["H"], nxt="iload2"),
    mi("iload2", b="MBRU", alu="A+B", c=["MAR"], mem=["rd"], nxt="iload3"),
    mi("iload3", b="SP", alu="B+1", c=["SP", "MAR"], nxt="iload4"),
    mi("iload4", b="PC", alu="B+1", c=["PC"], mem=["fetch", "wr"], nxt="iload5"),
    mi("iload5", b="MDR", alu="B", c=["TOS"], nxt="Main1"),

    mi("istore1", b="LV", alu="B", c=["H"], nxt="istore2"),
    mi("istore2", b="MBRU", alu="A+B", c=["MAR"], nxt="istore3"),
    mi("istore3", b="TOS", alu="B", c=["MDR"], mem=["wr"], nxt="istore4"),
    mi("istore4", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="istore5"),
    mi("istore5", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="istore6"),
    mi("istore6", b="MDR", alu="B", c=["TOS"], nxt="Main1"),

    mi("iinc1", b="LV", alu="B", c=["H"], nxt="iinc2"),
    mi("iinc2", b="MBRU", alu="A+B", c=["MAR"], mem=["rd"], nxt="iinc3"),
    mi("iinc3", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="iinc4"),
    mi("iinc4", b="MDR", alu="B", c=["H"], nxt="iinc5"),
    mi("iinc5", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="iinc6"),
    mi("iinc6", b="MBR", alu="A+B", c=["MDR"], mem=["wr"], nxt="Main1"),

    mi("goto1", b="PC", alu="B-1", c=["OPC"], nxt="goto2"),
    mi("goto2", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="goto3"),
    mi("goto3", b="MBR", alu="B<<8", c=["H"], nxt="goto4"),
    mi("goto4", b="MBRU", alu="A|B", c=["H"], nxt="goto5"),
    mi("goto5", b="OPC", alu="A+B", c=["PC"], mem=["fetch"], nxt="goto6"),
    mi("goto6", nxt="Main1"),

    mi("iflt1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="iflt2"),
    mi("iflt2", b="TOS", alu="B", c=["OPC"], nxt="iflt3"),
    mi("iflt3", b="MDR", alu="B", c=["TOS"], nxt="iflt4"),
    mi("iflt4", b="OPC", alu="B", c=[], jam="jamn", nxt="F", taken="T"),

    mi("ifeq1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"], nxt="ifeq2"),
    mi("ifeq2", b="TOS", alu="B", c=["OPC"], nxt="ifeq3"),
    mi("ifeq3", b="MDR", alu="B", c=["TOS"], nxt="ifeq4"),
    mi("ifeq4", b="OPC", alu="B", c=[], jam="jamz", nxt="F", taken="T"),

    mi("if_icmpeq1", b="SP", alu="B-1", c=["SP", "MAR"], mem=["rd"],
       nxt="if_icmpeq2"),
    mi("if_icmpeq2", b="SP", alu="B-1", c=["SP", "MAR"], nxt="if_icmpeq3"),
    mi("if_icmpeq3", b="MDR", alu="B", c=["H"], mem=["rd"], nxt="if_icmpeq4"),
    mi("if_icmpeq4", b="TOS", alu="B", c=["OPC"], nxt="if_icmpeq5"),
    mi("if_icmpeq5", b="MDR", alu="B", c=["TOS"], nxt="if_icmpeq6"),
    mi("if_icmpeq6", b="OPC", alu="B-A", c=[], jam="jamz", nxt="F", taken="T"),

    mi("T", b="PC", alu="B-1", c=["OPC"], mem=["fetch"], nxt="goto2"),
    mi("F", b="PC", alu="B+1", c=["PC"], nxt="F2"),
    mi("F2", b="PC", alu="B+1", c=["PC"], mem=["fetch"], nxt="F3"),
    mi("F3", nxt="Main1"),

    mi("halt1", nxt="halt1", halt=True),
]
LABELS = {m["label"]: i for i, m in enumerate(MICROCODE)}

# IJVM opcodes -> (mnemonic, operand bytes, microcode entry label)
OPCODES = {
    0x00: ("NOP", 0, "nop1"), 0x10: ("BIPUSH", 1, "bipush1"),
    0x15: ("ILOAD", 1, "iload1"), 0x36: ("ISTORE", 1, "istore1"),
    0x57: ("POP", 0, "pop1"), 0x59: ("DUP", 0, "dup1"),
    0x5F: ("SWAP", 0, "swap1"), 0x60: ("IADD", 0, "iadd1"),
    0x64: ("ISUB", 0, "isub1"), 0x7E: ("IAND", 0, "iand1"),
    0x84: ("IINC", 2, "iinc1"), 0x99: ("IFEQ", 2, "ifeq1"),
    0x9B: ("IFLT", 2, "iflt1"), 0x9F: ("IF_ICMPEQ", 2, "if_icmpeq1"),
    0xA7: ("GOTO", 2, "goto1"), 0xB0: ("IOR", 0, "ior1"),
    0xFF: ("HALT", 0, "halt1"),
}
MNEMONIC = {v[0]: (op, v[1]) for op, v in OPCODES.items()}
BRANCHES = {"GOTO", "IFEQ", "IFLT", "IF_ICMPEQ"}


@register
class Mic1(Architecture):
    id = "mic1"
    name = "Mic-1 / IJVM (Tanenbaum)"
    tagline = "A microprogrammed stack machine; step the microinstructions"
    kind = "micro"
    supports_micro = True
    chapters = [3]

    registers = [
        {"name": "MPC", "group": "control", "bits": 9},
        {"name": "PC", "group": "special", "bits": 32},
        {"name": "MBR", "group": "special", "bits": 8},
        {"name": "SP", "group": "special", "bits": 32},
        {"name": "LV", "group": "special", "bits": 32},
        {"name": "CPP", "group": "special", "bits": 32},
        {"name": "TOS", "group": "special", "bits": 32},
        {"name": "OPC", "group": "special", "bits": 32},
        {"name": "H", "group": "special", "bits": 32},
        {"name": "MAR", "group": "special", "bits": 32},
        {"name": "MDR", "group": "special", "bits": 32},
    ]
    flags = [{"name": "N", "desc": "ALU result negative"},
             {"name": "Z", "desc": "ALU result zero"}]
    addressing_modes = [
        {"name": "Operand stack", "syntax": "IADD, DUP, ...",
         "desc": "implicit operands come from the top of the stack"},
        {"name": "Local variable", "syntax": "ILOAD v / ISTORE v",
         "desc": "indexed from the local-variable frame pointer LV"},
        {"name": "Immediate", "syntax": "BIPUSH n",
         "desc": "a byte constant inside the instruction"},
    ]
    instructions = [
        {"mnemonic": "BIPUSH n", "format": "push", "desc": "push a byte"},
        {"mnemonic": "ILOAD v / ISTORE v", "format": "local",
         "desc": "load/store a local variable"},
        {"mnemonic": "IADD/ISUB/IAND/IOR", "format": "stack",
         "desc": "pop two, push the result"},
        {"mnemonic": "DUP/POP/SWAP", "format": "stack",
         "desc": "stack manipulation"},
        {"mnemonic": "IINC v c", "format": "local", "desc": "v += c"},
        {"mnemonic": "IFEQ/IFLT lbl", "format": "branch",
         "desc": "pop, branch if ==0 / <0"},
        {"mnemonic": "IF_ICMPEQ lbl", "format": "branch",
         "desc": "pop two, branch if equal"},
        {"mnemonic": "GOTO lbl / HALT", "format": "branch",
         "desc": "unconditional jump / stop"},
    ]
    datapath = {"signals": ["B bus source", "ALU function", "C bus targets",
                            "memory (rd/wr/fetch)", "MPC / next"]}

    # ---------------------------------------------------------------- assemble
    def assemble(self, source):
        lines = source.splitlines()
        toks = []
        labels = {}
        locals_map = {}
        n_locals = [0]

        def local_index(name):
            if name not in locals_map:
                locals_map[name] = n_locals[0]
                n_locals[0] += 1
            return locals_map[name]

        # pass 1: sizes + labels (byte addresses)
        pending = []
        addr = 0
        for idx, raw in enumerate(lines):
            line = raw.split("//", 1)[0].split(";", 1)[0].strip()
            if not line:
                continue
            m = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*)$", line)
            while m:
                labels[m.group(1)] = addr
                line = m.group(2).strip()
                m = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*)$", line)
            if not line:
                continue
            parts = line.split()
            mn = parts[0].upper()
            if mn == ".VAR":
                for v in parts[1:]:
                    local_index(v)
                continue
            if mn not in MNEMONIC:
                raise AsmError("unknown IJVM instruction: %s" % parts[0])
            size = 1 + MNEMONIC[mn][1]
            pending.append((mn, parts[1:], addr, idx))
            addr += size

        # pass 2: emit bytes
        prog = []
        src_of = {}
        for mn, args, a, idx in pending:
            op, nbytes = MNEMONIC[mn]
            src_of[a] = (mn, args, idx)
            prog.append(op)
            if mn in ("BIPUSH",):
                prog.append(to_unsigned(self._num(args[0]), 8))
            elif mn in ("ILOAD", "ISTORE"):
                prog.append(local_index(args[0]))
            elif mn == "IINC":
                prog.append(local_index(args[0]))
                prog.append(to_unsigned(self._num(args[1]), 8))
            elif mn in BRANCHES:
                tgt = args[0]
                if tgt not in labels:
                    raise AsmError("unknown label: %s" % tgt)
                off = labels[tgt] - a
                prog.append((off >> 8) & 0xFF)
                prog.append(off & 0xFF)
        if not prog:
            raise AsmError("no instructions")
        return {"prog": prog, "n_locals": max(1, n_locals[0]),
                "locals_map": locals_map, "src_of": src_of}

    def _num(self, s):
        try:
            return int(s, 16) if s.lower().startswith(("0x", "-0x")) else int(s, 10)
        except ValueError:
            raise AsmError("bad number: %r" % s)

    # ----------------------------------------------------------------- execute
    def trace(self, program, max_steps, stdin):
        prog = program["prog"]
        nloc = program["n_locals"]
        inv_locals = {v: k for k, v in program["locals_map"].items()}
        src_of = program["src_of"]

        # register file
        R = {k: 0 for k in ("MAR", "MDR", "PC", "MBR", "MBRU", "SP", "LV",
                            "CPP", "TOS", "OPC", "H")}
        LV_BASE = 0
        R["LV"] = LV_BASE
        R["SP"] = LV_BASE + nloc - 1           # empty operand stack
        R["CPP"] = 0
        R["PC"] = 0
        R["MBR"] = to_signed(prog[0], 8)
        R["MBRU"] = prog[0] & 0xFF
        wmem = {}
        for i in range(nloc):
            wmem[LV_BASE + i] = 0
        mpc = LABELS["Main1"]
        pending_mem = []     # [(remaining, kind, addr)]
        steps = []
        flagN = 0
        flagZ = 0
        n = 0

        def ijvm_at(pc):
            e = src_of.get(pc)
            if not e:
                return ""
            mn, args, _ = e
            return (mn + " " + " ".join(args)).strip()

        while n < max_steps:
            # 1. apply memory results that are due now (start of cycle)
            done = []
            for k in range(len(pending_mem)):
                rem, kind, a = pending_mem[k]
                rem -= 1
                if rem <= 0:
                    if kind == "rd":
                        R["MDR"] = wmem.get(a, 0) & W
                    else:   # fetch
                        byte = prog[a] if 0 <= a < len(prog) else 0
                        R["MBR"] = to_signed(byte, 8)
                        R["MBRU"] = byte & 0xFF
                    done.append(k)
                else:
                    pending_mem[k] = (rem, kind, a)
            for k in reversed(done):
                pending_mem.pop(k)

            m = MICROCODE[mpc]
            # 2. B bus + ALU
            out = 0
            if m["alu"] is not None:
                b = to_signed(R[m["b"]], 32) if m["b"] else 0
                out = _alu(m["alu"], R["H"], b)
                flagN = 1 if (out & 0x80000000) else 0
                flagZ = 1 if out == 0 else 0
            # 3. next MPC
            at_main1 = (m["label"] == "Main1")
            cur_ijvm = ijvm_at(R["PC"]) if at_main1 else None
            if m["jam"] == "jmpc":
                op = R["MBR"] & 0xFF
                if op not in OPCODES:
                    raise AsmError("illegal opcode 0x%02X at PC=%d" % (op, R["PC"]))
                nxt = LABELS[OPCODES[op][2]]
            elif m["jam"] == "jamn":
                nxt = LABELS[m["taken"]] if flagN else LABELS[m["nxt"]]
            elif m["jam"] == "jamz":
                nxt = LABELS[m["taken"]] if flagZ else LABELS[m["nxt"]]
            else:
                nxt = LABELS[m["nxt"]] if m["nxt"] else mpc
            # 4. C bus writes
            for dest in m["c"]:
                R[dest] = out & (0xFF if dest == "MBR" else W)
            # 5. memory issue (completes two cycles later)
            if "wr" in m["mem"]:
                wmem[R["MAR"]] = R["MDR"] & W
            if "rd" in m["mem"]:
                pending_mem.append((2, "rd", R["MAR"]))
            if "fetch" in m["mem"]:
                pending_mem.append((2, "fetch", R["PC"]))

            halted = m["halt"]
            steps.append(self._snap(len(steps), m, R, mpc, nxt, flagN, flagZ,
                                    wmem, nloc, LV_BASE, inv_locals, at_main1,
                                    cur_ijvm, halted))
            mpc = nxt
            n += 1
            if halted:
                break
        return steps

    def _snap(self, i, m, R, mpc, nxt, N, Z, wmem, nloc, lv, inv_locals,
              at_main1, cur_ijvm, halted):
        regs = {k: to_signed(R[k], 32) for k in
                ("PC", "SP", "LV", "CPP", "TOS", "OPC", "H", "MAR", "MDR")}
        regs["MBR"] = to_signed(R["MBR"], 8)
        regs["MPC"] = mpc
        # operand stack (memory words above the local frame)
        stack_base = lv + nloc
        top = R["SP"]
        stack = [to_signed(wmem.get(a, 0), 32) for a in range(stack_base, top + 1)]
        if stack:
            stack[-1] = to_signed(R["TOS"], 32)     # TOS caches the top word
        locals_view = [{"name": inv_locals.get(k, "v%d" % k),
                        "value": to_signed(wmem.get(lv + k, 0), 32)}
                       for k in range(nloc)]
        text = "%s: %s" % (m["label"], self._micro_text(m))
        return {
            "i": i, "kind": "micro", "pc": R["PC"], "line": None,
            "text": text, "regs": regs, "changed": m["c"],
            "flags": {"N": N, "Z": Z}, "stack": stack,
            "mem": None, "touched": None, "console": "",
            "halted": halted, "note": "",
            "extra": {
                "mpc": mpc, "micro_label": m["label"], "next_mpc": nxt,
                "b": m["b"], "alu": m["alu"], "c": m["c"],
                "mem": sorted(m["mem"]), "at_main1": at_main1,
                "ijvm": cur_ijvm, "locals": locals_view,
            },
        }

    def _micro_text(self, m):
        parts = []
        if m["alu"] is not None and m["c"]:
            rhs = self._alu_text(m)
            parts.append(" = ".join(m["c"]) + " = " + rhs)
        elif m["alu"] is not None:
            parts.append("ALU: " + self._alu_text(m))
        for mem in sorted(m["mem"]):
            parts.append(mem)
        if m["jam"] == "jmpc":
            parts.append("goto (MBR)")
        elif m["jam"] in ("jamn", "jamz"):
            parts.append("if (%s) goto %s else %s" %
                         (m["jam"][-1].upper(), m["taken"], m["nxt"]))
        elif m["nxt"] and m["nxt"] != m["label"]:
            parts.append("goto " + m["nxt"])
        return "; ".join(parts) if parts else "(wait)"

    def _alu_text(self, m):
        a, b = "H", m["b"]
        return {"B": b, "A+B": "%s + %s" % (a, b), "B-A": "%s - %s" % (b, a),
                "A&B": "%s AND %s" % (a, b), "A|B": "%s OR %s" % (a, b),
                "B+1": "%s + 1" % b, "B-1": "%s - 1" % b,
                "A+B+1": "%s + %s + 1" % (a, b), "B<<8": "%s << 8" % b}[m["alu"]]

    examples = [
        {"id": "add", "name": "Add two numbers", "tags": ["add"],
         "desc": "push 2 and 3, add them (TOS = 5)",
         "source": "BIPUSH 2\nBIPUSH 3\nIADD\nHALT"},
        {"id": "cond", "name": "Conditional (IFEQ)", "tags": ["conditional"],
         "desc": "if top == 0 push 100 else 200",
         "source": "BIPUSH 0\n"
                   "IFEQ zero\n"
                   "BIPUSH 200\n"
                   "GOTO end\n"
                   "zero:\n"
                   "BIPUSH 100\n"
                   "end:\n"
                   "HALT"},
        {"id": "loop", "name": "Sum 1..5 with locals", "tags": ["loop"],
         "desc": "sum the integers 1..5 using local variables (TOS = 15)",
         "source": ".var i sum\n"
                   "BIPUSH 0\nISTORE sum\n"
                   "BIPUSH 1\nISTORE i\n"
                   "loop:\n"
                   "ILOAD sum\nILOAD i\nIADD\nISTORE sum   // sum += i\n"
                   "IINC i 1                 // i++\n"
                   "ILOAD i\nBIPUSH 6\nIF_ICMPEQ done\n"
                   "GOTO loop\n"
                   "done:\n"
                   "ILOAD sum\nHALT"},
        {"id": "stack", "name": "Stack: DUP + IADD", "tags": ["stack"],
         "desc": "push 7, duplicate it, add (TOS = 14)",
         "source": "BIPUSH 7\nDUP\nIADD\nHALT"},
        {"id": "mem", "name": "Local variables", "tags": ["memory"],
         "desc": "store 42 in a local, load it back",
         "source": ".var x\nBIPUSH 42\nISTORE x\nILOAD x\nHALT"},
    ]

    theory = {
        "objectives": [
            "Follow how a microprogrammed control unit executes an instruction "
            "as a sequence of microinstructions.",
            "Identify the Mic-1 registers and the B-bus / ALU / C-bus datapath.",
            "Explain how the stack-based IJVM evaluates expressions.",
            "See how memory read latency forces explicit wait microinstructions.",
        ],
        "background": (
            "The Mic-1 (Tanenbaum) is a microprogrammed implementation of IJVM, "
            "a stack-oriented subset of the Java Virtual Machine. Each IJVM "
            "instruction is carried out by several microinstructions held in a "
            "control store and selected by the microprogram counter MPC. In one "
            "micro-cycle a single register drives the B bus, the ALU computes a "
            "function of H and the B bus, the shifter may shift it, and the "
            "result travels on the C bus into one or more registers. The Main1 "
            "microinstruction fetches the next byte and dispatches to an "
            "instruction's microcode using the opcode held in MBR."),
        "terms": [
            {"term": "Microinstruction",
             "def": "one control-store word; it sets the B source, ALU and "
                    "shifter function, C-bus targets, a memory op and the next "
                    "MPC."},
            {"term": "H / TOS",
             "def": "H is the ALU's latched left input; TOS caches the top word "
                    "of the operand stack."},
            {"term": "Memory latency",
             "def": "a value read from memory appears in MDR two cycles later, "
                    "so the microprogram inserts wait microinstructions."},
            {"term": "MPC and Main1",
             "def": "MPC indexes the control store; Main1 dispatches on the "
                    "opcode in MBR to the right microcode."},
        ],
        "controls": (
            "Pick an IJVM example or edit it, then step one MICROINSTRUCTION at "
            "a time, or one IJVM instruction at a time. The register panel shows "
            "all Mic-1 registers and MPC; the datapath panel highlights the B "
            "source, ALU function and C targets; the operand stack and local "
            "variables are shown separately."),
        "observe": (
            "Watch several microinstructions carry out one IADD: read the "
            "second operand from memory, copy TOS into H, add, and write the "
            "result back. Notice the wait cycles after a memory read, and how "
            "Main1 dispatches on the opcode."),
        "interpret": (
            "These steps are MICROINSTRUCTIONS of the Mic-1 datapath - a "
            "microarchitecture simulation. They are not the clock cycles of a "
            "real processor, and the micro-step count is not comparable to the "
            "instruction count of RISC-V or TeachSim (one IJVM instruction here "
            "takes several microinstructions)."),
        "exercises": [
            "Count the microinstructions used by IADD, by BIPUSH and by ILOAD. "
            "Why do they differ?",
            "Why is there a wait microinstruction (e.g. pop2) after a memory "
            "read?",
            "Follow Main1 and explain how the opcode in MBR selects the next "
            "microcode.",
            "Modify the loop example to sum 1..10.",
        ],
        "references": [
            "Tanenbaum & Austin, Structured Computer Organization, Chapter 4 "
            "(the Mic-1 and IJVM).",
            "The IJVM microprogram mic1ijvm.mal (Mic-1 simulator).",
            "Textbook Chapter 3 (microarchitecture).",
        ],
    }
