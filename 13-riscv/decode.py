#!/usr/bin/env python3
"""
decode.py - decode a 32-bit RISC-V instruction by hand.

Chapter 13, Sections 13.3-13.4 and Figures 13.3-13.4. A RISC-V instruction is
a fixed 32-bit word split into fields whose meaning depends on the format
(R, I, S, B, U, J). This script splits a word into its fields, reconstructs
the immediate with the correct sign extension, and prints the assembly - the
same thing `objdump -d` does, but step by step so you can check it by hand.

    python3 decode.py                 # decode a built-in set of examples
    python3 decode.py 0x00C68633      # decode your own word(s)
    python3 decode.py 00450513 00b51063 00008067

The worked example from the book, 0x00C68633, decodes to  add x12, x13, x12.
"""
import sys

REG = [f"x{i}" for i in range(32)]
# ABI names (shown alongside), Table 13.2
ABI = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2",
       "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5",
       "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7",
       "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6"]

R_FUNCT = {
    (0x0, 0x00): "add", (0x0, 0x20): "sub",
    (0x1, 0x00): "sll", (0x2, 0x00): "slt", (0x3, 0x00): "sltu",
    (0x4, 0x00): "xor", (0x5, 0x00): "srl", (0x5, 0x20): "sra",
    (0x6, 0x00): "or",  (0x7, 0x00): "and",
}
I_FUNCT = {0x0: "addi", 0x2: "slti", 0x3: "sltiu", 0x4: "xori",
           0x6: "ori", 0x7: "andi", 0x1: "slli", 0x5: "srli/srai"}
LOAD_FUNCT = {0x0: "lb", 0x1: "lh", 0x2: "lw", 0x3: "ld",
              0x4: "lbu", 0x5: "lhu", 0x6: "lwu"}
STORE_FUNCT = {0x0: "sb", 0x1: "sh", 0x2: "sw", 0x3: "sd"}
BRANCH_FUNCT = {0x0: "beq", 0x1: "bne", 0x4: "blt", 0x5: "bge",
                0x6: "bltu", 0x7: "bgeu"}


def sign_extend(value, bits):
    if value & (1 << (bits - 1)):
        value -= (1 << bits)
    return value


def bits(word, hi, lo):
    return (word >> lo) & ((1 << (hi - lo + 1)) - 1)


def reg(n):
    return f"{REG[n]}({ABI[n]})"


def decode(word):
    opcode = bits(word, 6, 0)
    rd = bits(word, 11, 7)
    funct3 = bits(word, 14, 12)
    rs1 = bits(word, 19, 15)
    rs2 = bits(word, 24, 20)
    funct7 = bits(word, 31, 25)

    print(f"0x{word:08X}  opcode=0x{opcode:02X} rd={rd} funct3={funct3} "
          f"rs1={rs1} rs2={rs2} funct7=0x{funct7:02X}")

    if opcode == 0x33:                      # R-type
        name = R_FUNCT.get((funct3, funct7), "?")
        asm = f"{name} {REG[rd]}, {REG[rs1]}, {REG[rs2]}"
    elif opcode == 0x13:                    # I-type ALU
        imm = sign_extend(bits(word, 31, 20), 12)
        name = I_FUNCT.get(funct3, "?")
        asm = f"{name} {REG[rd]}, {REG[rs1]}, {imm}"
    elif opcode == 0x03:                    # loads (I-type)
        imm = sign_extend(bits(word, 31, 20), 12)
        name = LOAD_FUNCT.get(funct3, "?")
        asm = f"{name} {REG[rd]}, {imm}({REG[rs1]})"
    elif opcode == 0x67:                    # jalr (I-type)
        imm = sign_extend(bits(word, 31, 20), 12)
        asm = f"jalr {REG[rd]}, {imm}({REG[rs1]})"
        if rd == 0 and rs1 == 1 and imm == 0:
            asm += "   (= ret)"
    elif opcode == 0x23:                    # stores (S-type)
        imm = sign_extend((funct7 << 5) | rd, 12)
        name = STORE_FUNCT.get(funct3, "?")
        asm = f"{name} {REG[rs2]}, {imm}({REG[rs1]})"
    elif opcode == 0x63:                    # branches (B-type)
        imm = ((bits(word, 31, 31) << 12) | (bits(word, 7, 7) << 11) |
               (bits(word, 30, 25) << 5) | (bits(word, 11, 8) << 1))
        imm = sign_extend(imm, 13)
        name = BRANCH_FUNCT.get(funct3, "?")
        asm = f"{name} {REG[rs1]}, {REG[rs2]}, {imm:+d}"
    elif opcode in (0x37, 0x17):            # lui / auipc (U-type)
        imm = bits(word, 31, 12) << 12
        name = "lui" if opcode == 0x37 else "auipc"
        asm = f"{name} {REG[rd]}, 0x{imm >> 12:X}"
    elif opcode == 0x6F:                    # jal (J-type)
        imm = ((bits(word, 31, 31) << 20) | (bits(word, 19, 12) << 12) |
               (bits(word, 20, 20) << 11) | (bits(word, 30, 21) << 1))
        imm = sign_extend(imm, 21)
        asm = f"jal {REG[rd]}, {imm:+d}"
    else:
        asm = "(unknown / unsupported opcode)"

    print(f"            => {asm}\n")
    return asm


def main():
    if len(sys.argv) > 1:
        words = [int(a, 16) for a in sys.argv[1:]]
    else:
        print("Built-in examples (pass your own hex words as arguments):\n")
        words = [0x00C68633,   # add  x12, x13, x12   (book's worked example)
                 0x00450513,   # addi x10, x10, 4
                 0x00b51063,   # bne  x10, x11, ...
                 0x00008067,   # ret  (jalr x0, 0(x1))
                 0x00a60633,   # add  x12, x12, x10
                 0x02a00513]   # addi x10, x0, 42
    for w in words:
        decode(w)


if __name__ == "__main__":
    main()
