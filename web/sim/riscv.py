"""
riscv.py - a small functional RV32I simulator.

A practical subset of the base integer instruction set: the R/I/S/B/U/J formats
with the common arithmetic, logical, load/store, branch and jump instructions,
32 registers (x0 hardwired to zero) and a byte-addressed data memory. It extends
the Chapter 13 decoder into an executing processor.

Semantics follow the official RISC-V unprivileged specification. Environment
calls (`ecall`) use a tiny RARS/Spike-like convention for teaching I/O:
    a7 = 1  -> print integer in a0      a7 = 11 -> print character in a0
    a7 = 5  -> read integer into a0     a7 = 10 -> halt
This I/O convention is a simplification and is documented as such in the UI.
"""
from __future__ import annotations

import re

from .base import Architecture, AsmError, register, to_signed, to_unsigned

ABI = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2",
       "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5",
       "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7",
       "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6"]
_NUM = {("x%d" % i): i for i in range(32)}
_NUM.update({name: i for i, name in enumerate(ABI)})
_NUM["fp"] = 8
DATA_BASE = 0x1000


def _reg(tok):
    t = tok.strip().lower()
    if t not in _NUM:
        raise AsmError("unknown register: %r" % tok)
    return _NUM[t]


def _imm(tok, labels=None, pc=None, rel=False):
    t = tok.strip()
    try:
        if t.lower().startswith("0x") or t.lower().startswith("-0x"):
            return int(t, 16)
        return int(t, 10)
    except ValueError:
        if labels is not None and t in labels:
            return labels[t] - (pc or 0) if rel else labels[t]
        raise AsmError("bad immediate / unknown label: %r" % tok)


# instructions grouped by how we parse/execute them
_R = {"add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"}
_I = {"addi", "slti", "sltiu", "xori", "ori", "andi", "slli", "srli", "srai"}
_LOAD = {"lw", "lh", "lb", "lhu", "lbu"}
_STORE = {"sw", "sh", "sb"}
_BRANCH = {"beq", "bne", "blt", "bge", "bltu", "bgeu"}


@register
class RiscV(Architecture):
    id = "riscv"
    name = "RISC-V (RV32I)"
    tagline = "A clean 32-bit RISC load/store architecture"
    kind = "functional"
    chapters = [5, 13]

    registers = ([{"name": "pc", "group": "special", "bits": 32}] +
                 [{"name": ABI[i], "group": "general", "bits": 32,
                   "alt": "x%d" % i} for i in range(32)])
    flags = []
    addressing_modes = [
        {"name": "Register", "syntax": "add rd, rs1, rs2",
         "desc": "operands are registers"},
        {"name": "Immediate", "syntax": "addi rd, rs1, imm",
         "desc": "a 12-bit sign-extended constant"},
        {"name": "Base + offset", "syntax": "lw rd, off(rs1)",
         "desc": "memory address = rs1 + offset (loads/stores)"},
        {"name": "PC-relative", "syntax": "beq rs1, rs2, label",
         "desc": "branches and jal target an offset from the PC"},
    ]
    instructions = [
        {"mnemonic": "add/sub/and/or/xor/sll/srl/sra/slt[u]", "format": "R",
         "desc": "rd = rs1 op rs2"},
        {"mnemonic": "addi/andi/ori/xori/slti/slli/srli/srai", "format": "I",
         "desc": "rd = rs1 op imm"},
        {"mnemonic": "lw/lh/lb/lhu/lbu", "format": "I",
         "desc": "rd = mem[rs1+off]"},
        {"mnemonic": "sw/sh/sb", "format": "S", "desc": "mem[rs1+off] = rs2"},
        {"mnemonic": "beq/bne/blt/bge/bltu/bgeu", "format": "B",
         "desc": "branch if condition on rs1,rs2"},
        {"mnemonic": "jal/jalr", "format": "J/I", "desc": "jump and link"},
        {"mnemonic": "lui/auipc", "format": "U", "desc": "upper immediate"},
        {"mnemonic": "li/mv/j/jr/ret/nop/la/beqz/bnez (pseudo)", "format": "-",
         "desc": "common pseudo-instructions"},
        {"mnemonic": "ecall", "format": "-",
         "desc": "teaching I/O (print/read int or char, halt)"},
    ]

    # ---------------------------------------------------------------- assemble
    def assemble(self, source):
        lines = source.splitlines()
        text = []           # (mnemonic, [raw operands], line_index)
        data = {}           # addr -> byte
        labels = {}
        data_labels = {}
        section = "text"
        data_ptr = DATA_BASE

        # pass 1: lay out, collect labels
        for idx, raw in enumerate(lines):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if line in (".text", ".data"):
                section = line[1:]
                continue
            # strip one or more leading "label:" prefixes
            while True:
                m = re.match(r"^([A-Za-z_.$][\w.$]*)\s*:\s*(.*)$", line)
                if not m:
                    break
                lab = m.group(1)
                if section == "text":
                    labels[lab] = len(text) * 4
                else:
                    data_labels[lab] = data_ptr
                line = m.group(2).strip()
            if not line:
                continue
            if section == "data":
                data_ptr = self._lay_data(line, data, data_ptr)
                continue
            parts = line.split(None, 1)
            mn = parts[0].lower()
            ops = [o.strip() for o in parts[1].split(",")] if len(parts) > 1 else []
            text.append((mn, ops, idx))

        all_labels = dict(labels)
        all_labels.update(data_labels)
        if not text:
            raise AsmError("no instructions found")
        return {"text": text, "data": data, "labels": labels,
                "data_labels": data_labels, "all_labels": all_labels}

    def _lay_data(self, line, data, ptr):
        parts = line.split(None, 1)
        d = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if d in (".word", ".half", ".byte"):
            size = {".word": 4, ".half": 2, ".byte": 1}[d]
            for v in rest.split(","):
                val = _imm(v)
                for b in range(size):
                    data[ptr + b] = (val >> (8 * b)) & 0xFF
                ptr += size
        elif d in (".asciz", ".string", ".ascii"):
            s = rest.strip()
            if s.startswith('"') and s.endswith('"'):
                s = s[1:-1].encode().decode("unicode_escape")
            for ch in s:
                data[ptr] = ord(ch) & 0xFF
                ptr += 1
            if d != ".ascii":
                data[ptr] = 0
                ptr += 1
        else:
            raise AsmError("unknown data directive: %s" % d)
        return ptr

    # ----------------------------------------------------------------- execute
    def trace(self, program, max_steps, stdin):
        text = program["text"]
        labels = program["all_labels"]
        regs = [0] * 32
        mem = dict(program["data"])          # byte-addressed
        pc = 0
        console = []
        in_vals = [int(x) for x in stdin.split()] if stdin.strip() else []
        in_ptr = [0]
        steps = []
        n = 0

        def snap(line, textstr, changed, touched, halted, note):
            reg_view = {ABI[i]: to_signed(regs[i], 32) for i in range(32)}
            reg_view["pc"] = pc
            memview = self._mem_view(mem)
            steps.append({
                "i": len(steps), "kind": "instr", "pc": pc, "line": line,
                "text": textstr, "regs": reg_view, "changed": changed,
                "flags": None, "stack": None, "mem": memview,
                "touched": touched, "console": "".join(console),
                "halted": halted, "note": note, "extra": None,
            })

        while n < max_steps:
            if pc < 0 or pc % 4 or pc // 4 >= len(text):
                snap(None, "(end of program)", [], None, True, "execution ended")
                break
            mn, ops, line = text[pc // 4]
            before = regs[:]
            next_pc = pc + 4
            halted = False
            note = ""
            touched = None
            try:
                next_pc, halted, note, touched = self._exec(
                    mn, ops, labels, pc, regs, mem, console, in_vals, in_ptr)
            except AsmError:
                raise
            except Exception as e:                   # pragma: no cover
                raise AsmError("runtime error at line %d: %s" % (line + 1, e))
            regs[0] = 0
            changed = [ABI[i] for i in range(32) if regs[i] != before[i]]
            pc = next_pc
            snap(line, self._fmt(mn, ops), changed, touched, halted, note)
            n += 1
            if halted:
                break
        return steps

    def _mem_view(self, mem):
        out = {}
        for addr in mem:
            base = addr & ~3
            if base not in out:
                w = 0
                for b in range(4):
                    w |= mem.get(base + b, 0) << (8 * b)
                out["0x%x" % base] = to_signed(w, 32)
        return out

    def _fmt(self, mn, ops):
        return (mn + " " + ", ".join(ops)).strip()

    def _exec(self, mn, ops, labels, pc, regs, mem, console, in_vals, in_ptr):
        R = regs
        def rv(i): return to_signed(R[i], 32)

        # ---- pseudo-instructions expand to base ops ----
        if mn == "nop":
            return pc + 4, False, "no operation", None
        if mn == "li":
            R[_reg(ops[0])] = to_unsigned(_imm(ops[1], labels), 32)
            return pc + 4, False, "%s = %d" % (ops[0], _imm(ops[1], labels)), None
        if mn == "la":
            R[_reg(ops[0])] = to_unsigned(_imm(ops[1], labels), 32)
            return pc + 4, False, "%s = &%s" % (ops[0], ops[1]), None
        if mn == "mv":
            R[_reg(ops[0])] = R[_reg(ops[1])]
            return pc + 4, False, "%s = %s" % (ops[0], ops[1]), None
        if mn == "j":
            return _imm(ops[0], labels), False, "jump %s" % ops[0], None
        if mn in ("jr",):
            return to_unsigned(R[_reg(ops[0])], 32), False, "jump to %s" % ops[0], None
        if mn == "ret":
            return to_unsigned(R[1], 32), False, "return (pc = ra)", None
        if mn in ("beqz", "bnez"):
            cond = (R[_reg(ops[0])] == 0) if mn == "beqz" else (R[_reg(ops[0])] != 0)
            return (_imm(ops[1], labels) if cond else pc + 4), False, \
                "branch %staken" % ("" if cond else "not "), None
        if mn in ("bgt", "ble"):
            a, b = rv(_reg(ops[0])), rv(_reg(ops[1]))
            cond = (a > b) if mn == "bgt" else (a <= b)
            return (_imm(ops[2], labels) if cond else pc + 4), False, "branch", None

        # ---- base integer instructions ----
        if mn in _R:
            d, a, b = _reg(ops[0]), _reg(ops[1]), _reg(ops[2])
            R[d] = to_unsigned(self._alu(mn, rv(a), R[a], rv(b), R[b]), 32)
            return pc + 4, False, "%s = %s %s %s" % (ops[0], ops[1], mn, ops[2]), None
        if mn in _I:
            d, a = _reg(ops[0]), _reg(ops[1])
            imm = _imm(ops[2], labels)
            op = mn[:-1] if mn.endswith("i") else mn
            op = {"slt": "slt", "sltu": "sltu", "add": "add", "and": "and",
                  "or": "or", "xor": "xor", "sll": "sll", "srl": "srl",
                  "sra": "sra"}.get(op, op)
            R[d] = to_unsigned(self._alu(op, rv(a), R[a], imm, to_unsigned(imm, 32)), 32)
            return pc + 4, False, "%s = %s %s %d" % (ops[0], ops[1], mn, imm), None
        if mn in _LOAD:
            d, off, base = self._mem_operand(ops)
            addr = to_unsigned(R[base] + off, 32)
            val = self._load(mem, addr, mn)
            R[d] = to_unsigned(val, 32)
            return pc + 4, False, "%s = mem[0x%x]" % (ops[0], addr), addr
        if mn in _STORE:
            s, off, base = self._mem_operand(ops)
            addr = to_unsigned(R[base] + off, 32)
            self._store(mem, addr, R[s], mn)
            return pc + 4, False, "mem[0x%x] = %s" % (addr, ops[0]), addr
        if mn in _BRANCH:
            a, b = _reg(ops[0]), _reg(ops[1])
            target = _imm(ops[2], labels)
            cond = self._branch(mn, rv(a), R[a], rv(b), R[b])
            return (target if cond else pc + 4), False, \
                "branch %staken" % ("" if cond else "not "), None
        if mn == "jal":
            if len(ops) == 1:
                rd, tgt = 1, _imm(ops[0], labels)
            else:
                rd, tgt = _reg(ops[0]), _imm(ops[1], labels)
            R[rd] = pc + 4
            return tgt, False, "call %s (ra=0x%x)" % (ops[-1], pc + 4), None
        if mn == "jalr":
            if len(ops) == 1:                       # jalr rs1   (pseudo)
                rd, base, off = 1, _reg(ops[0]), 0
            elif len(ops) == 2:                     # jalr rd, off(rs1)
                rd, off, base = self._mem_operand(ops)
            else:                                   # jalr rd, rs1, imm
                rd, base, off = _reg(ops[0]), _reg(ops[1]), _imm(ops[2], labels)
            target = to_unsigned((R[base] + off) & ~1, 32)
            R[rd] = pc + 4
            return target, False, "jump-and-link register", None
        if mn == "lui":
            R[_reg(ops[0])] = to_unsigned(_imm(ops[1], labels) << 12, 32)
            return pc + 4, False, "%s = imm<<12" % ops[0], None
        if mn == "auipc":
            R[_reg(ops[0])] = to_unsigned(pc + (_imm(ops[1], labels) << 12), 32)
            return pc + 4, False, "%s = pc + imm<<12" % ops[0], None
        if mn == "ecall":
            return self._ecall(pc, R, console, in_vals, in_ptr)

        raise AsmError("unsupported instruction: %s" % mn)

    def _alu(self, op, a_s, a_u, b_s, b_u):
        if op == "add": return a_s + b_s
        if op == "sub": return a_s - b_s
        if op == "and": return a_u & b_u
        if op == "or":  return a_u | b_u
        if op == "xor": return a_u ^ b_u
        if op == "sll": return a_u << (b_u & 31)
        if op == "srl": return a_u >> (b_u & 31)
        if op == "sra": return a_s >> (b_u & 31)
        if op == "slt": return 1 if a_s < b_s else 0
        if op == "sltu": return 1 if to_unsigned(a_u, 32) < to_unsigned(b_u, 32) else 0
        raise AsmError("bad ALU op %s" % op)

    def _branch(self, mn, a_s, a_u, b_s, b_u):
        if mn == "beq": return a_u == b_u
        if mn == "bne": return a_u != b_u
        if mn == "blt": return a_s < b_s
        if mn == "bge": return a_s >= b_s
        if mn == "bltu": return to_unsigned(a_u, 32) < to_unsigned(b_u, 32)
        if mn == "bgeu": return to_unsigned(a_u, 32) >= to_unsigned(b_u, 32)
        return False

    def _mem_operand(self, ops):
        # ops like ["rd", "off(rs1)"]
        rd = _reg(ops[0])
        m = ops[1].strip()
        if "(" in m:
            off_s, base_s = m.split("(", 1)
            off = _imm(off_s) if off_s.strip() else 0
            base = _reg(base_s.rstrip(")"))
        else:
            off, base = _imm(m), 0
        return rd, off, base

    def _load(self, mem, addr, mn):
        def byte(a): return mem.get(a, 0)
        if mn in ("lb", "lbu"):
            v = byte(addr); return to_signed(v, 8) if mn == "lb" else v
        if mn in ("lh", "lhu"):
            v = byte(addr) | (byte(addr + 1) << 8)
            return to_signed(v, 16) if mn == "lh" else v
        v = 0
        for b in range(4):
            v |= byte(addr + b) << (8 * b)
        return to_signed(v, 32)

    def _store(self, mem, addr, val, mn):
        size = {"sb": 1, "sh": 2, "sw": 4}[mn]
        for b in range(size):
            mem[addr + b] = (val >> (8 * b)) & 0xFF

    def _ecall(self, pc, R, console, in_vals, in_ptr):
        svc = R[17]                      # a7
        a0 = R[10]
        if svc == 1:
            console.append(str(to_signed(a0, 32)))
            return pc + 4, False, "print integer %d" % to_signed(a0, 32), None
        if svc == 11:
            console.append(chr(a0 & 0xFF))
            return pc + 4, False, "print char", None
        if svc == 5:
            v = in_vals[in_ptr[0]] if in_ptr[0] < len(in_vals) else 0
            in_ptr[0] += 1
            R[10] = to_unsigned(v, 32)
            return pc + 4, False, "read integer -> a0", None
        if svc == 10:
            return pc + 4, True, "exit", None
        return pc + 4, False, "ecall (service %d ignored)" % svc, None

    examples = [
        {"id": "add", "name": "Add two numbers", "tags": ["add"],
         "desc": "a0 = 2 + 3, then print it",
         "source": "# Add two numbers and print the result\n"
                   "li   t0, 2\n"
                   "li   t1, 3\n"
                   "add  a0, t0, t1   # a0 = t0 + t1\n"
                   "li   a7, 1\n"
                   "ecall             # print integer in a0\n"
                   "li   a7, 10\n"
                   "ecall             # halt\n"},
        {"id": "cond", "name": "Conditional (maximum)", "tags": ["conditional"],
         "desc": "a0 = max(7, 12)",
         "source": "# Compute max(7, 12)\n"
                   "li   t0, 7\n"
                   "li   t1, 12\n"
                   "blt  t0, t1, use1   # if t0 < t1 goto use1\n"
                   "mv   a0, t0\n"
                   "j    done\n"
                   "use1:\n"
                   "mv   a0, t1\n"
                   "done:\n"
                   "li   a7, 1\n"
                   "ecall\n"
                   "li   a7, 10\n"
                   "ecall\n"},
        {"id": "loop", "name": "Sum 1..5 with a loop", "tags": ["loop"],
         "desc": "sum = 1+2+3+4+5 = 15",
         "source": "# Sum the integers 1..5\n"
                   "li   t0, 0        # sum\n"
                   "li   t1, 1        # i\n"
                   "loop:\n"
                   "add  t0, t0, t1   # sum += i\n"
                   "addi t1, t1, 1    # i++\n"
                   "li   t2, 6\n"
                   "blt  t1, t2, loop # while i < 6\n"
                   "mv   a0, t0\n"
                   "li   a7, 1\n"
                   "ecall\n"
                   "li   a7, 10\n"
                   "ecall\n"},
        {"id": "array", "name": "Array sum (memory)", "tags": ["array"],
         "desc": "sum an array of words in data memory",
         "source": ".data\n"
                   "arr: .word 4, 8, 15, 16, 23, 42\n"
                   ".text\n"
                   "la   t0, arr      # pointer\n"
                   "li   t1, 6        # count\n"
                   "li   t2, 0        # sum\n"
                   "loop:\n"
                   "lw   t3, 0(t0)    # load element\n"
                   "add  t2, t2, t3\n"
                   "addi t0, t0, 4    # next word\n"
                   "addi t1, t1, -1\n"
                   "bnez t1, loop\n"
                   "mv   a0, t2\n"
                   "li   a7, 1\n"
                   "ecall\n"
                   "li   a7, 10\n"
                   "ecall\n"},
        {"id": "sub", "name": "Subroutine (call/return)", "tags": ["subroutine"],
         "desc": "call a function that adds 10 to its argument",
         "source": "# Call add10(32) using the calling convention\n"
                   "li   a0, 32\n"
                   "jal  add10        # ra = return address\n"
                   "li   a7, 1\n"
                   "ecall             # print result (42)\n"
                   "li   a7, 10\n"
                   "ecall\n"
                   "add10:            # a0 = a0 + 10; return\n"
                   "addi a0, a0, 10\n"
                   "ret               # pc = ra\n"},
    ]

    theory = {
        "objectives": [
            "Read and trace RV32I assembly instruction by instruction.",
            "Explain the R/I/S/B/U/J instruction formats and when each is used.",
            "Follow how registers, the PC and data memory change during execution.",
            "Implement conditionals, loops, arrays and subroutines in a RISC ISA.",
        ],
        "background": (
            "RISC-V is a clean, open load/store architecture. Arithmetic and "
            "logic instructions operate only on the 32 general-purpose "
            "registers (x0..x31); memory is touched only by explicit load (lw, "
            "lb, ...) and store (sw, sb, ...) instructions. Register x0 is "
            "hardwired to zero. Every instruction is 32 bits wide and falls "
            "into one of six formats (R, I, S, B, U, J) that differ only in how "
            "they encode registers and immediates."),
        "terms": [
            {"term": "Load/store architecture",
             "def": "only load and store instructions access memory; everything "
                    "else works on registers."},
            {"term": "x0 / zero",
             "def": "register 0 always reads as 0 and discards writes."},
            {"term": "Immediate",
             "def": "a constant encoded inside the instruction (12 bits for "
                    "I/S/B, 20 for U/J), sign-extended to 32 bits."},
            {"term": "PC-relative addressing",
             "def": "branches and jal compute the target as PC + offset, so code "
                    "is position independent."},
        ],
        "controls": (
            "Pick an example or edit the program, then Run or single-step. The "
            "register table shows x0..x31 (ABI names); changed registers are "
            "highlighted. Data memory and the console update as the program "
            "stores values and makes ecalls."),
        "observe": (
            "Watch the PC advance by 4 each step (except on taken branches and "
            "jumps), x0 stay at 0, and only loads/stores change memory. In the "
            "subroutine example, note how jal saves the return address in ra and "
            "ret jumps back to it."),
        "interpret": (
            "Step counts here are functional-simulation steps (one per executed "
            "instruction), not hardware clock cycles - a pipelined RV32I core "
            "would overlap these (see the pipeline experiment in Chapter 3)."),
        "exercises": [
            "Rewrite the loop example to sum 1..N where N is read with ecall "
            "service 5.",
            "In the array example, change the data and the count; what happens "
            "if the count is wrong?",
            "Add a second argument to the subroutine and return their sum.",
            "Replace 'blt t0, t1, use1' with branch-free code using slt.",
        ],
        "references": [
            "Textbook Chapters 5 (ISA) and 13 (RISC-V).",
            "The RISC-V Instruction Set Manual, Volume I (unprivileged ISA).",
        ],
    }
