"""
teachsim.py - a TeachSim-inspired register machine.

Follows the programming model and instruction syntax documented in the TeachSim
"CPU-OS Simulator" Programming Model tutorials: 32 general-purpose registers
(R00..R31), the special registers PC, IR, SP, SR, BR, MAR, MDR, the status
flags OV/Z/N, a program stack, and the instruction set MOV, ADD, SUB, MUL, DIV,
CMP, LDB, LDW, STB, STW, PSH, POP, JMP, JEQ, JNE, JLT, JGT, JLE, JGE, JZR, MSF,
CAL, RET, IN, OUT, HLT. Operand order is SRC, DST (e.g. MOV #5, R01 sets R01=5).

Documented deviations from the original TeachSim (resolved by verification
against the tutorial example programs rather than guessing):
  * Addresses are instruction INDICES, not TeachSim's variable-length byte
    addresses. Example programs therefore use labels (e.g. $loop) for jumps.
    Numeric jump targets refer to an instruction index.
  * CMP sets Z (dst==src) and N (dst<src); ADD/SUB/MUL/DIV also update Z/N/OV
    from their result. MOV, loads, stores, PSH and POP do not change flags.
  * OUT src, 0 prints the NUL-terminated string stored at the source data
    address to the console (as in the tutorial's text-display subroutine).
  * IN Rxx reads the next whitespace-separated integer from the input box.
  * MSF reserves a return-address slot on the stack; CAL writes the return
    address there and jumps; RET restores the PC and unwinds the frame. This
    reproduces the tutorial's MSF/CAL/RET parameter-passing examples.
"""
from __future__ import annotations

import re

from .base import Architecture, AsmError, register, to_signed, to_unsigned

NREG = 32
MASK = 0xFFFFFFFF


def _is_reg(tok):
    return re.fullmatch(r"[Rr]\d{1,2}", tok) is not None


def _regnum(tok):
    n = int(tok[1:])
    if n >= NREG:
        raise AsmError("register out of range: %s (R00..R%d)" % (tok, NREG - 1))
    return n


def _parse_operand(tok):
    """Return a typed operand tuple."""
    t = tok.strip()
    if t == "":
        return None
    if t.startswith("#"):
        return ("imm", _num(t[1:]))
    if t.startswith("@") and _is_reg(t[1:]):
        return ("ind", _regnum(t[1:]))
    if _is_reg(t):
        return ("reg", _regnum(t))
    if t.startswith("$"):
        return ("label", t[1:].rstrip(":"))
    # bare number -> direct address / numeric target; bare word -> label
    try:
        return ("addr", _num(t))
    except AsmError:
        return ("label", t.rstrip(":"))


def _num(s):
    s = s.strip()
    try:
        return int(s, 16) if s.lower().startswith(("0x", "-0x")) else int(s, 10)
    except ValueError:
        raise AsmError("bad number: %r" % s)


@register
class TeachSim(Architecture):
    id = "teachsim"
    name = "TeachSim (register machine)"
    tagline = "A simple 32-register teaching CPU with a program stack"
    kind = "functional"
    chapters = [3, 5, 7]

    registers = (
        [{"name": "PC", "group": "special", "bits": 32},
         {"name": "IR", "group": "special", "bits": 32, "text": True},
         {"name": "SP", "group": "special", "bits": 32},
         {"name": "SR", "group": "special", "bits": 32},
         {"name": "BR", "group": "special", "bits": 32},
         {"name": "MAR", "group": "special", "bits": 32},
         {"name": "MDR", "group": "special", "bits": 32}] +
        [{"name": "R%02d" % i, "group": "general", "bits": 32} for i in range(NREG)]
    )
    flags = [{"name": "OV", "desc": "overflow"}, {"name": "Z", "desc": "zero"},
             {"name": "N", "desc": "negative"}]
    addressing_modes = [
        {"name": "Immediate", "syntax": "#n", "desc": "a literal constant"},
        {"name": "Register", "syntax": "Rxx", "desc": "a register's contents"},
        {"name": "Direct memory", "syntax": "addr",
         "desc": "a data-memory address (loads/stores/OUT)"},
        {"name": "Register-indirect", "syntax": "@Rxx",
         "desc": "address held in a register"},
    ]
    instructions = [
        {"mnemonic": "MOV src, Rd", "format": "data", "desc": "Rd = src"},
        {"mnemonic": "ADD/SUB/MUL/DIV src, Rd", "format": "arith",
         "desc": "Rd = Rd op src (sets flags)"},
        {"mnemonic": "CMP src, Rd", "format": "arith",
         "desc": "set Z/N from Rd - src"},
        {"mnemonic": "LDB/LDW src, Rd", "format": "mem",
         "desc": "load byte/word from memory"},
        {"mnemonic": "STB/STW src, dst", "format": "mem",
         "desc": "store byte/word to memory"},
        {"mnemonic": "PSH src / POP Rd", "format": "stack",
         "desc": "push/pop the program stack"},
        {"mnemonic": "JMP/JEQ/JNE/JLT/JGT/JLE/JGE/JZR tgt", "format": "ctrl",
         "desc": "unconditional / conditional jump"},
        {"mnemonic": "MSF / CAL tgt / RET", "format": "ctrl",
         "desc": "subroutine call via a marked stack frame"},
        {"mnemonic": "IN Rd / OUT src, 0", "format": "io",
         "desc": "console input / output"},
        {"mnemonic": "HLT", "format": "ctrl", "desc": "halt"},
    ]

    _NOFLAG_SRC = None

    # ---------------------------------------------------------------- assemble
    def assemble(self, source):
        insns = []
        labels = {}
        init_mem = {}
        for idx, raw in enumerate(source.splitlines()):
            line = raw.split(";", 1)[0].strip()
            if not line:
                continue
            # leading labels
            while True:
                m = re.match(r"^([A-Za-z_][\w]*)\s*:\s*(.*)$", line)
                if not m:
                    break
                labels[m.group(1)] = len(insns)
                line = m.group(2).strip()
            if not line:
                continue
            parts = line.split(None, 1)
            mn = parts[0].upper()
            ops = [p.strip() for p in parts[1].split(",")] if len(parts) > 1 else []
            # data-initialisation directives: DB/DW addr, v, v, ...  (not code)
            if mn in ("DB", "DW"):
                size = 1 if mn == "DB" else 2
                if not ops:
                    raise AsmError("DB/DW needs an address and values")
                addr = _num(ops[0])
                for v in ops[1:]:
                    val = _num(v)
                    for k in range(size):
                        init_mem[addr + k] = (val >> (8 * k)) & 0xFF
                    addr += size
                continue
            operands = [_parse_operand(o) for o in ops if o.strip() != ""]
            insns.append({"mn": mn, "ops": operands, "line": idx, "text": line})
        if not insns:
            raise AsmError("no instructions found")
        return {"insns": insns, "labels": labels, "init_mem": init_mem}

    # ----------------------------------------------------------------- execute
    def trace(self, program, max_steps, stdin):
        insns = program["insns"]
        labels = program["labels"]
        R = [0] * NREG
        special = {"PC": 0, "IR": 0, "SP": 0, "SR": 0, "BR": 0, "MAR": 0, "MDR": 0}
        flags = {"OV": 0, "Z": 0, "N": 0}
        mem = dict(program.get("init_mem", {}))
        stack = []
        frame_marks = []
        console = []
        in_vals = [int(x) for x in stdin.split()] if stdin.strip() else []
        in_ptr = [0]
        steps = []
        pc = 0
        n = 0

        def resolve(op):
            if op[0] == "label":
                if op[1] not in labels:
                    raise AsmError("unknown label: %s" % op[1])
                return labels[op[1]]
            if op[0] == "addr":
                return op[1]
            raise AsmError("expected a jump target")

        def src_val(op):
            if op[0] == "imm":
                return op[1]
            if op[0] == "reg":
                return to_signed(R[op[1]], 32)
            raise AsmError("expected #imm or register operand")

        def snap(ins, changed, touched, halted, note):
            reg_view = {"R%02d" % i: to_signed(R[i], 32) for i in range(NREG)}
            reg_view["PC"] = pc
            reg_view["SP"] = len(stack)
            reg_view["SR"] = (flags["OV"] << 2) | (flags["Z"] << 1) | flags["N"]
            for k in ("IR", "BR", "MAR", "MDR"):
                reg_view[k] = special[k]
            reg_view["IR_text"] = ins["text"] if ins else ""
            steps.append({
                "i": len(steps), "kind": "instr", "pc": pc,
                "line": ins["line"] if ins else None,
                "text": ins["text"] if ins else "(end)", "regs": reg_view,
                "changed": changed, "flags": dict(flags),
                "stack": list(stack), "mem": self._mem_view(mem),
                "touched": touched, "console": "".join(console),
                "halted": halted, "note": note, "extra": None,
            })

        while n < max_steps:
            if pc < 0 or pc >= len(insns):
                snap(None, [], None, True, "execution ended")
                break
            ins = insns[pc]
            mn, ops = ins["mn"], ins["ops"]
            before = R[:]
            next_pc = pc + 1
            halted = False
            note = ""
            touched = None
            special["IR"] = pc
            try:
                next_pc, halted, note, touched = self._exec(
                    mn, ops, pc, R, special, flags, mem, stack, frame_marks,
                    console, in_vals, in_ptr, resolve, src_val)
            except AsmError:
                raise
            except IndexError:
                raise AsmError("stack underflow at line %d" % (ins["line"] + 1))
            changed = ["R%02d" % i for i in range(NREG) if R[i] != before[i]]
            pc = next_pc
            snap(ins, changed, touched, halted, note)
            n += 1
            if halted:
                break
        return steps

    def _mem_view(self, mem):
        out = {}
        for addr in sorted(mem):
            out[str(addr)] = mem[addr]
        return out

    def _exec(self, mn, ops, pc, R, special, flags, mem, stack, frame_marks,
              console, in_vals, in_ptr, resolve, src_val):
        def set_flags(res):
            s = to_signed(res, 32)
            flags["Z"] = 1 if s == 0 else 0
            flags["N"] = 1 if s < 0 else 0
            flags["OV"] = 1 if (res > 0x7FFFFFFF or res < -0x80000000) else 0

        def addr_of(op):
            if op[0] == "addr":
                return op[1]
            if op[0] == "ind":
                return to_unsigned(R[op[1]], 32)
            raise AsmError("expected a memory address or @register")

        if mn == "MOV":
            d = ops[1]; v = src_val(ops[0])
            R[d[1]] = to_unsigned(v, 32)
            return pc + 1, False, "%s = %d" % (self._dname(d), v), None
        if mn in ("ADD", "SUB", "MUL", "DIV"):
            d = ops[1]; a = to_signed(R[d[1]], 32); b = src_val(ops[0])
            res = {"ADD": a + b, "SUB": a - b, "MUL": a * b,
                   "DIV": int(a / b) if b else 0}[mn]
            R[d[1]] = to_unsigned(res, 32); set_flags(res)
            return pc + 1, False, "%s = %d" % (self._dname(d), to_signed(res, 32)), None
        if mn == "CMP":
            a = to_signed(R[ops[1][1]], 32); b = src_val(ops[0])
            flags["Z"] = 1 if a == b else 0
            flags["N"] = 1 if a < b else 0
            flags["OV"] = 0
            return pc + 1, False, "compare %d with %d" % (a, b), None
        if mn in ("LDB", "LDW"):
            addr = addr_of(ops[0]); d = ops[1]
            size = 1 if mn == "LDB" else 2
            v = 0
            for k in range(size):
                v |= mem.get(addr + k, 0) << (8 * k)
            R[d[1]] = v; special["MAR"] = addr; special["MDR"] = v
            return pc + 1, False, "%s = mem[%d]" % (self._dname(d), addr), addr
        if mn in ("STB", "STW"):
            v = src_val(ops[0]); addr = addr_of(ops[1])
            size = 1 if mn == "STB" else 2
            for k in range(size):
                mem[addr + k] = (v >> (8 * k)) & 0xFF
            special["MAR"] = addr; special["MDR"] = v & ((1 << (8 * size)) - 1)
            return pc + 1, False, "mem[%d] = %d" % (addr, v), addr
        if mn == "PSH":
            stack.append(to_unsigned(src_val(ops[0]), 32))
            return pc + 1, False, "push %d" % src_val(ops[0]), None
        if mn == "POP":
            if not stack:
                raise AsmError("stack underflow (POP on empty stack)")
            v = stack.pop(); R[ops[0][1]] = v
            return pc + 1, False, "%s = pop() = %d" % (self._dname(ops[0]),
                                                       to_signed(v, 32)), None
        if mn == "JMP":
            return resolve(ops[0]), False, "jump", None
        if mn in ("JEQ", "JNE", "JLT", "JGT", "JLE", "JGE", "JZR"):
            cond = {
                "JEQ": flags["Z"], "JNE": not flags["Z"],
                "JLT": flags["N"], "JGE": not flags["N"],
                "JGT": (not flags["Z"] and not flags["N"]),
                "JLE": (flags["Z"] or flags["N"]), "JZR": flags["Z"],
            }[mn]
            return (resolve(ops[0]) if cond else pc + 1), False, \
                "%s %staken" % (mn, "" if cond else "not "), None
        if mn == "MSF":
            frame_marks.append(len(stack))
            stack.append(0)            # reserved return-address slot
            return pc + 1, False, "mark stack frame (reserve return slot)", None
        if mn == "CAL":
            if not frame_marks:
                raise AsmError("CAL without a preceding MSF")
            stack[frame_marks[-1]] = pc + 1       # save return address
            return resolve(ops[0]), False, "call subroutine (ret=%d)" % (pc + 1), None
        if mn == "RET":
            if not frame_marks:
                raise AsmError("RET without an active frame")
            idx = frame_marks.pop()
            ret = stack[idx]
            del stack[idx:]
            return ret, False, "return to %d" % ret, None
        if mn == "OUT":
            addr = addr_of(ops[0]); s = []
            a = addr
            while mem.get(a, 0) != 0 and len(s) < 256:
                s.append(chr(mem[a])); a += 1
            console.append("".join(s))
            return pc + 1, False, "output string at mem[%d]" % addr, addr
        if mn == "IN":
            v = in_vals[in_ptr[0]] if in_ptr[0] < len(in_vals) else 0
            in_ptr[0] += 1
            R[ops[0][1]] = to_unsigned(v, 32)
            return pc + 1, False, "%s = input %d" % (self._dname(ops[0]), v), None
        if mn in ("HLT", "SWI"):
            return pc + 1, True, "halt", None
        raise AsmError("unsupported instruction: %s" % mn)

    def _dname(self, op):
        return "R%02d" % op[1] if op[0] in ("reg", "ind") else str(op)

    examples = [
        {"id": "add", "name": "Add two numbers", "tags": ["add"],
         "desc": "R01 = 2 + 3",
         "source": "MOV #2, R01     ; R01 = 2\n"
                   "MOV #3, R02     ; R02 = 3\n"
                   "ADD R02, R01    ; R01 = R01 + R02 = 5\n"
                   "HLT"},
        {"id": "cond", "name": "Conditional (maximum)", "tags": ["conditional"],
         "desc": "R03 = max(7, 12)",
         "source": "MOV #7, R01\n"
                   "MOV #12, R02\n"
                   "CMP R02, R01    ; compare R01 with R02 (N set if R01<R02)\n"
                   "JLT $second     ; if R01 < R02\n"
                   "MOV R01, R03\n"
                   "JMP $done\n"
                   "second:\n"
                   "MOV R02, R03\n"
                   "done:\n"
                   "HLT"},
        {"id": "loop", "name": "Sum 1..5 with a loop", "tags": ["loop"],
         "desc": "R01 = 1+2+3+4+5 = 15",
         "source": "MOV #0, R01     ; sum\n"
                   "MOV #0, R02     ; i\n"
                   "loop:\n"
                   "ADD #1, R02     ; i++\n"
                   "ADD R02, R01    ; sum += i\n"
                   "CMP #5, R02     ; i == 5 ?\n"
                   "JNE $loop\n"
                   "HLT"},
        {"id": "array", "name": "Array sum (memory)", "tags": ["array"],
         "desc": "sum the bytes of an array in data memory",
         "source": "DB 20, 4, 8, 15, 16, 23   ; array at address 20\n"
                   "MOV #20, R00    ; pointer\n"
                   "MOV #5, R01     ; count\n"
                   "MOV #0, R02     ; sum\n"
                   "loop:\n"
                   "LDB @R00, R03   ; load byte\n"
                   "ADD R03, R02    ; sum += byte\n"
                   "ADD #1, R00     ; next element\n"
                   "SUB #1, R01     ; count--\n"
                   "CMP #0, R01\n"
                   "JNE $loop\n"
                   "HLT             ; R02 = 66"},
        {"id": "stack", "name": "Stack operations", "tags": ["stack"],
         "desc": "push 10,20,30 then pop (LIFO)",
         "source": "PSH #10\n"
                   "PSH #20\n"
                   "PSH #30\n"
                   "POP R01         ; 30\n"
                   "POP R02         ; 20\n"
                   "POP R03         ; 10\n"
                   "HLT"},
        {"id": "sub", "name": "Subroutine + parameter", "tags": ["subroutine"],
         "desc": "pass a count to a subroutine via the stack (MSF/CAL/RET)",
         "source": "MSF             ; reserve return slot\n"
                   "PSH #8          ; parameter\n"
                   "CAL $count      ; call subroutine\n"
                   "HLT\n"
                   "count:          ; loops 'param' times\n"
                   "POP R02         ; get parameter (8)\n"
                   "MOV #0, R01\n"
                   "cloop:\n"
                   "ADD #1, R01\n"
                   "CMP R02, R01\n"
                   "JNE $cloop\n"
                   "RET             ; R01 = 8"},
        {"id": "io", "name": "Console input / output", "tags": ["io"],
         "desc": "read a number (input box) and print a string",
         "source": "DB 24, 79, 75, 0   ; the text \"OK\" at address 24\n"
                   "IN R01          ; read a number into R01\n"
                   "OUT 24, 0       ; print the string at address 24\n"
                   "HLT"},
    ]

    theory = {
        "objectives": [
            "Trace a register-machine program and its special registers.",
            "Use immediate, register, direct-memory and register-indirect "
            "addressing.",
            "Implement comparisons and conditional jumps using the status flags.",
            "Use the program stack for PSH/POP and for subroutine calls with "
            "MSF/CAL/RET and parameter passing.",
        ],
        "background": (
            "TeachSim's programming model has 32 general-purpose registers "
            "(R00..R31) plus special registers: PC (program counter), IR "
            "(instruction register), SP (stack pointer), SR (status register), "
            "BR (base register), and MAR/MDR (memory address/data registers). "
            "The status flags OV (overflow), Z (zero) and N (negative) record "
            "the result of the last arithmetic or compare instruction. Operand "
            "order is source then destination, so 'MOV #5, R01' puts 5 into "
            "R01. A LIFO program stack supports PSH/POP and subroutine calls."),
        "terms": [
            {"term": "Status register (SR)",
             "def": "holds the OV/Z/N flags set by CMP and arithmetic."},
            {"term": "CMP src, Rd",
             "def": "sets Z if Rd==src and N if Rd<src; the J-conditionals test "
                    "these flags."},
            {"term": "MSF / CAL / RET",
             "def": "MSF reserves a return-address slot on the stack, CAL stores "
                    "the return address there and jumps, RET restores the PC."},
            {"term": "Register-indirect (@Rxx)",
             "def": "use the address held in a register, e.g. STB R4, @R8."},
        ],
        "controls": (
            "Choose an example or edit the program, then Run or single-step. "
            "Registers, flags, the stack and data memory update each step, with "
            "changes highlighted. The console shows OUT; the Input box feeds "
            "IN."),
        "observe": (
            "Watch Z and N after each CMP, and how the matching J-conditional "
            "branches. In the subroutine example, watch the stack: MSF reserves "
            "a slot, PSH adds the parameter, CAL fills the return slot, POP "
            "reads the parameter, and RET returns."),
        "interpret": (
            "Steps are functional-simulation steps (one per instruction), not "
            "hardware cycles. Addresses are instruction indices (see the "
            "documented deviations), so jumps use labels."),
        "exercises": [
            "Modify the loop to sum 1..N where N is read with IN.",
            "In the subroutine example, pass a second parameter and use it to "
            "initialise R01.",
            "Rewrite the array example using register-indirect stores to copy "
            "the array to a second location (memory copy).",
            "Which flags does ADD change that MOV does not? Verify by stepping.",
        ],
        "references": [
            "TeachSim CPU-OS Simulator, Programming Model 1-3 tutorials.",
            "Textbook Chapter 5 (ISA, addressing modes, stack) and Chapter 3.",
        ],
    }
