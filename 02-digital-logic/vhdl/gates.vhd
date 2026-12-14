-- gates.vhd - the elementary logic gates, built from a single NAND.
--
-- Chapter 2, Section 2.2; nand2tetris project 1. This is the VHDL counterpart
-- of gates.c: the NAND gate is functionally complete, so NOT, AND, OR and XOR
-- are all built by wiring NAND gates together (structural VHDL, using direct
-- entity instantiation). Compare the structure here with the gate diagrams in
-- the textbook.
--
-- See tb_gates.vhd for the self-checking testbench and the Makefile for how to
-- simulate with GHDL and view the waveform in GTKWave.

library ieee;
use ieee.std_logic_1164.all;

-- The one primitive. y = NOT (a AND b).
entity nand_gate is
    port (a, b : in  std_logic;
          y    : out std_logic);
end entity;

architecture rtl of nand_gate is
begin
    y <= not (a and b);
end architecture;

-- ---------------------------------------------------------------------------
-- NOT a = a NAND a
library ieee;
use ieee.std_logic_1164.all;

entity not_gate is
    port (a : in std_logic; y : out std_logic);
end entity;

architecture struct of not_gate is
begin
    u : entity work.nand_gate port map (a => a, b => a, y => y);
end architecture;

-- ---------------------------------------------------------------------------
-- AND = NOT (a NAND b)
library ieee;
use ieee.std_logic_1164.all;

entity and_gate is
    port (a, b : in std_logic; y : out std_logic);
end entity;

architecture struct of and_gate is
    signal n : std_logic;
begin
    u1 : entity work.nand_gate port map (a => a, b => b, y => n);
    u2 : entity work.not_gate  port map (a => n, y => y);
end architecture;

-- ---------------------------------------------------------------------------
-- OR = (NOT a) NAND (NOT b)   (De Morgan)
library ieee;
use ieee.std_logic_1164.all;

entity or_gate is
    port (a, b : in std_logic; y : out std_logic);
end entity;

architecture struct of or_gate is
    signal na, nb : std_logic;
begin
    u1 : entity work.not_gate  port map (a => a,  y => na);
    u2 : entity work.not_gate  port map (a => b,  y => nb);
    u3 : entity work.nand_gate port map (a => na, b => nb, y => y);
end architecture;

-- ---------------------------------------------------------------------------
-- XOR from four NAND gates (the classic circuit).
library ieee;
use ieee.std_logic_1164.all;

entity xor_gate is
    port (a, b : in std_logic; y : out std_logic);
end entity;

architecture struct of xor_gate is
    signal nab, t1, t2 : std_logic;
begin
    u1 : entity work.nand_gate port map (a => a,   b => b,   y => nab);
    u2 : entity work.nand_gate port map (a => a,   b => nab, y => t1);
    u3 : entity work.nand_gate port map (a => b,   b => nab, y => t2);
    u4 : entity work.nand_gate port map (a => t1,  b => t2,  y => y);
end architecture;
