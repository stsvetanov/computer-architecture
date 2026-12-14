#!/usr/bin/env python3
"""
toycpu.py - a tiny fetch / decode / execute simulator.

Chapter 3, Sections 3.2-3.4. A processor repeats one loop forever: fetch the
instruction the program counter points at, decode it, execute it, and move on.
This simulator makes that loop visible. It models:

  - 4 general-purpose registers R0..R3,
  - a program counter PC,
  - a flat memory for data,
  - a tiny instruction set (a mix of register and memory operations).

Run it and watch the trace: each line is one trip around the fetch-decode-
execute loop - one "data path cycle" in the language of the book.

Instruction set (very small on purpose):
    LDI  r, imm      r <- imm                 (load immediate)
    MOV  r, s        r <- s
    ADD  r, s        r <- r + s
    SUB  r, s        r <- r - s
    MUL  r, s        r <- r * s
    LD   r, [addr]   r <- memory[addr]
    ST   [addr], r   memory[addr] <- r
    JMP  target      PC <- target
    JNZ  r, target   if r != 0: PC <- target   (branch: the predictor's job)
    HALT             stop
"""

REG = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}


class ToyCPU:
    def __init__(self, program, mem_size=16, trace=True):
        self.program = program
        self.regs = [0, 0, 0, 0]
        self.pc = 0
        self.mem = [0] * mem_size
        self.trace = trace
        self.cycles = 0
        self.branches = 0

    def _val(self, operand):
        """A source operand is either a register name or an integer."""
        if isinstance(operand, str) and operand in REG:
            return self.regs[REG[operand]]
        return int(operand)

    def run(self):
        if self.trace:
            print(f"{'cyc':>3} {'PC':>3}  {'instruction':<16} "
                  f"{'R0':>5}{'R1':>5}{'R2':>5}{'R3':>5}")
        while True:
            if self.pc < 0 or self.pc >= len(self.program):
                raise RuntimeError(f"PC out of range: {self.pc}")

            # ---- FETCH ----
            instr = self.program[self.pc]
            op = instr[0]
            next_pc = self.pc + 1      # default: the next instruction

            # ---- DECODE + EXECUTE ----
            if op == "LDI":
                self.regs[REG[instr[1]]] = int(instr[2])
            elif op == "MOV":
                self.regs[REG[instr[1]]] = self._val(instr[2])
            elif op == "ADD":
                self.regs[REG[instr[1]]] += self._val(instr[2])
            elif op == "SUB":
                self.regs[REG[instr[1]]] -= self._val(instr[2])
            elif op == "MUL":
                self.regs[REG[instr[1]]] *= self._val(instr[2])
            elif op == "LD":
                self.regs[REG[instr[1]]] = self.mem[int(instr[2])]
            elif op == "ST":
                self.mem[int(instr[1])] = self._val(instr[2])
            elif op == "JMP":
                next_pc = int(instr[1])
                self.branches += 1
            elif op == "JNZ":
                self.branches += 1
                if self.regs[REG[instr[1]]] != 0:
                    next_pc = int(instr[2])
            elif op == "HALT":
                self._print_cycle(instr)
                break
            else:
                raise RuntimeError(f"unknown opcode {op!r}")

            self._print_cycle(instr)
            self.pc = next_pc
            self.cycles += 1

    def _print_cycle(self, instr):
        if not self.trace:
            return
        text = " ".join(str(x) for x in instr)
        print(f"{self.cycles:>3} {self.pc:>3}  {text:<16} "
              f"{self.regs[0]:>5}{self.regs[1]:>5}"
              f"{self.regs[2]:>5}{self.regs[3]:>5}")


def main():
    # Program: compute 5! (factorial) with a loop, leave the result in R0
    # and also store it to memory[0].
    #
    #   R0 = 1   (running product)
    #   R1 = 5   (counter)
    # loop:
    #   R0 = R0 * R1
    #   R1 = R1 - 1
    #   if R1 != 0 goto loop
    #   mem[0] = R0
    program = [
        ("LDI", "R0", 1),     # 0
        ("LDI", "R1", 5),     # 1
        ("MUL", "R0", "R1"),  # 2  <- loop start
        ("SUB", "R1", 1),     # 3
        ("JNZ", "R1", 2),     # 4  branch back to the MUL
        ("ST", 0, "R0"),      # 5
        ("HALT",),            # 6
    ]

    cpu = ToyCPU(program)
    cpu.run()
    print()
    print(f"Result: R0 = {cpu.regs[0]} (5! = 120), memory[0] = {cpu.mem[0]}")
    print(f"Took {cpu.cycles} cycles, executed {cpu.branches} branches.")
    print("Each traced line is one fetch-decode-execute cycle. Notice how the")
    print("loop body (PC 2,3,4) repeats: a real CPU must PREDICT the JNZ at")
    print("PC 4 to keep its pipeline full (Section 3.6).")
    assert cpu.regs[0] == 120 and cpu.mem[0] == 120, "factorial wrong!"


if __name__ == "__main__":
    main()
