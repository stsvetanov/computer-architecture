-- programs_pkg.vhd - small Hack machine-language programs for the CPU.
--
-- Chapter 3. Each program is an array of 16-bit instructions that the ROM
-- feeds to the CPU. The comments show the equivalent Hack assembly. These are
-- real Hack binaries (PROG_ADD is the official nand2tetris Add.hack).
--
-- Instruction reference (see cpu.vhd):
--   0vvv...   A-instruction: A = v
--   111 a cccccc ddd jjj   C-instruction
--   dest bits ddd = A,D,M ;  jump bits jjj = <0,=0,>0

library ieee;
use ieee.std_logic_1164.all;
use work.hack_types.all;

package programs_pkg is

    -- Add: RAM[0] = 2 + 3 = 5. (The official Add.hack.)
    --   @2; D=A; @3; D=D+A; @0; M=D
    constant PROG_ADD : word_array := (
        "0000000000000010",   -- @2
        "1110110000010000",   -- D=A
        "0000000000000011",   -- @3
        "1110000010010000",   -- D=D+A
        "0000000000000000",   -- @0
        "1110001100001000");  -- M=D   -> RAM[0] = 5

    -- Sum 1..5 into RAM[0] (= 15), using a loop and a conditional jump.
    --   RAM[1] is the loop counter i, RAM[0] accumulates the sum.
    --     @0; M=0            // sum = 0
    --     @1; M=1            // i   = 1
    --   (LOOP = 4)
    --     @1; D=M            // D = i
    --     @6; D=D-A          // D = i - 6
    --     @20; D;JGE         // if i >= 6 goto END
    --     @0; D=M            // D = sum
    --     @1; D=D+M          // D = sum + i
    --     @0; M=D            // sum = sum + i
    --     @1; M=M+1          // i = i + 1
    --     @4; 0;JMP          // goto LOOP
    --   (END = 20)
    --     @20; 0;JMP         // halt
    constant PROG_SUM : word_array := (
        "0000000000000000",   --  0: @0
        "1110101010001000",   --  1: M=0
        "0000000000000001",   --  2: @1
        "1110111111001000",   --  3: M=1
        "0000000000000001",   --  4: @1        (LOOP)
        "1111110000010000",   --  5: D=M
        "0000000000000110",   --  6: @6
        "1110010011010000",   --  7: D=D-A
        "0000000000010100",   --  8: @20       (END)
        "1110001100000011",   --  9: D;JGE
        "0000000000000000",   -- 10: @0
        "1111110000010000",   -- 11: D=M
        "0000000000000001",   -- 12: @1
        "1111000010010000",   -- 13: D=D+M
        "0000000000000000",   -- 14: @0
        "1110001100001000",   -- 15: M=D
        "0000000000000001",   -- 16: @1
        "1111110111001000",   -- 17: M=M+1
        "0000000000000100",   -- 18: @4
        "1110101010000111",   -- 19: 0;JMP
        "0000000000010100",   -- 20: @20       (END)
        "1110101010000111");  -- 21: 0;JMP  (halt: jump to self)

end package;
