-- computer.vhd - a complete (tiny) Hack computer: CPU + ROM + RAM.
--
-- Chapter 3. This is the top level that makes a program run. It wires:
--   rom16  (instruction memory, holding the program passed as a generic)
--   hack_cpu
--   ram16  (data memory)
-- exactly as in Figure 3 of nand2tetris project 5, minus the memory-mapped
-- screen and keyboard (we use a plain RAM). The CPU's pc drives the ROM
-- address; the ROM's output is the instruction; the CPU's A drives the RAM
-- address; RAM[A] feeds back into the CPU as inM.
--
-- The debug outputs (outM/writeM/addressM/pc) let the testbench watch the
-- program execute and check the result in data memory.
--
-- Reuses rom16, ram16 (from ../../02-digital-logic/vhdl) and hack_cpu.

library ieee;
use ieee.std_logic_1164.all;
use work.hack_types.all;

entity computer is
    generic (program : word_array);
    port (clk, reset : in  std_logic;
          outM       : out std_logic_vector(15 downto 0);
          writeM     : out std_logic;
          addressM   : out std_logic_vector(14 downto 0);
          pc         : out std_logic_vector(14 downto 0));
end entity;

architecture struct of computer is
    signal instr       : std_logic_vector(15 downto 0);
    signal inM, c_outM : std_logic_vector(15 downto 0);
    signal c_writeM    : std_logic;
    signal c_addressM  : std_logic_vector(14 downto 0);
    signal c_pc        : std_logic_vector(14 downto 0);
begin
    -- Instruction memory: addressed by the program counter.
    ROM : entity work.rom16
        generic map (program => program)
        port map (address => c_pc, q => instr);

    -- The processor.
    CPU : entity work.hack_cpu
        port map (clk => clk, reset => reset, inM => inM, instruction => instr,
                  outM => c_outM, writeM => c_writeM,
                  addressM => c_addressM, pc => c_pc);

    -- Data memory: 256 words is plenty for these programs.
    RAM : entity work.ram16
        generic map (addr_bits => 8)
        port map (clk => clk, load => c_writeM,
                  address => c_addressM(7 downto 0), d => c_outM, q => inM);

    -- Expose internals for the testbench.
    outM     <= c_outM;
    writeM   <= c_writeM;
    addressM <= c_addressM;
    pc       <= c_pc;
end architecture;
