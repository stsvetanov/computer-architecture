-- cpu.vhd - the Hack CPU (nand2tetris project 5), in VHDL.
--
-- Chapter 3, Sections 3.1-3.4. This is the control + datapath of a working
-- processor, built by WIRING TOGETHER the chips from Chapter 2's vhdl/ folder:
-- two 16-bit registers (reg16) for A and D, the ALU (alu16), and the program
-- counter (pc16). The only new logic here is the control: decoding the 16-bit
-- instruction into the signals that steer those chips. That is the whole point
-- of this chapter - a CPU is the Chapter 2 chips plus a decoder.
--
-- Instruction formats (Hack):
--   A-instruction: 0vvvvvvvvvvvvvvv            -> load 15-bit value v into A
--   C-instruction: 111 a cccccc ddd jjj
--       a       : ALU y operand is A (0) or M=RAM[A] (1)
--       cccccc  : the six ALU control bits zx,nx,zy,ny,f,no
--       ddd     : destination  (bit for A, D, M)
--       jjj     : jump         (bits for <0, =0, >0)
--
-- The datapath reuses: reg16 (A, D), alu16, pc16  -> analyzed from
-- ../../02-digital-logic/vhdl by this chapter's Makefile.

library ieee;
use ieee.std_logic_1164.all;

entity hack_cpu is
    port (clk, reset   : in  std_logic;
          inM          : in  std_logic_vector(15 downto 0); -- RAM[A]
          instruction  : in  std_logic_vector(15 downto 0);
          outM         : out std_logic_vector(15 downto 0); -- value to write
          writeM       : out std_logic;                     -- write enable
          addressM     : out std_logic_vector(14 downto 0); -- = A
          pc           : out std_logic_vector(14 downto 0));
end entity;

architecture struct of hack_cpu is
    signal is_c                 : std_logic;  -- 1 = C-instruction
    signal a_in, a_out, d_out   : std_logic_vector(15 downto 0);
    signal alu_out              : std_logic_vector(15 downto 0);
    signal alu_y                : std_logic_vector(15 downto 0);
    signal load_a, load_d       : std_logic;
    signal zr, ng, pos          : std_logic;
    signal jump, load_pc, inc_pc : std_logic;
    signal pc_full              : std_logic_vector(15 downto 0);
begin
    is_c <= instruction(15);

    ----------------------------------------------------------------------
    -- A register: A-instruction loads the instruction value; a C-instruction
    -- with the A destination bit loads the ALU output.
    a_in   <= alu_out when is_c = '1' else instruction;
    load_a <= '1' when (is_c = '0') or (is_c = '1' and instruction(5) = '1')
              else '0';
    A_reg : entity work.reg16
        port map (clk => clk, load => load_a, d => a_in, q => a_out);

    -- D register: loaded only by a C-instruction with the D destination bit.
    load_d <= '1' when (is_c = '1' and instruction(4) = '1') else '0';
    D_reg : entity work.reg16
        port map (clk => clk, load => load_d, d => alu_out, q => d_out);

    ----------------------------------------------------------------------
    -- ALU: x is always D; y is A or M depending on the 'a' bit (i[12]).
    alu_y <= inM when (is_c = '1' and instruction(12) = '1') else a_out;
    ALU : entity work.alu16
        port map (x  => d_out, y => alu_y,
                  zx => instruction(11), nx => instruction(10),
                  zy => instruction(9),  ny => instruction(8),
                  f  => instruction(7),  no => instruction(6),
                  result => alu_out, zr => zr, ng => ng);

    ----------------------------------------------------------------------
    -- Memory write outputs.
    outM     <= alu_out;
    addressM <= a_out(14 downto 0);
    writeM   <= '1' when (is_c = '1' and instruction(3) = '1') else '0';

    ----------------------------------------------------------------------
    -- Jump logic: evaluate the three condition bits against the ALU flags.
    pos  <= '1' when (zr = '0' and ng = '0') else '0';
    jump <= '1' when (is_c = '1') and
                     ((instruction(2) = '1' and ng  = '1') or   -- JLT
                      (instruction(1) = '1' and zr  = '1') or   -- JEQ
                      (instruction(0) = '1' and pos = '1'))     -- JGT
            else '0';
    load_pc <= jump;
    inc_pc  <= not jump;

    -- Program counter: jump loads A into PC, otherwise it increments.
    PC_reg : entity work.pc16
        port map (clk => clk, reset => reset, load => load_pc, inc => inc_pc,
                  d => a_out, q => pc_full);
    pc <= pc_full(14 downto 0);
end architecture;
