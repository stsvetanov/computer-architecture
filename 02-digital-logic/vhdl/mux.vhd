-- mux.vhd - multiplexers and a demultiplexer.
--
-- Chapter 2, Section 2.3.1; nand2tetris project 1.
--   mux   : 2-to-1 multiplexer   y = sel ? b : a     (built from gates)
--   dmux  : 1-to-2 demultiplexer                     (built from gates)
--   mux16 : 16-bit 2-to-1 multiplexer                (word-wide, behavioural)
--
-- The mux chooses which value drives a wire; the datapath (Chapter 3) uses
-- mux16 to pick what goes into the A register and into the ALU.

library ieee;
use ieee.std_logic_1164.all;

-- 2-to-1 multiplexer: y = (a AND NOT sel) OR (b AND sel)
entity mux is
    port (a, b, sel : in std_logic; y : out std_logic);
end entity;

architecture struct of mux is
    signal nsel, a_term, b_term : std_logic;
begin
    u1 : entity work.not_gate port map (a => sel, y => nsel);
    u2 : entity work.and_gate port map (a => a, b => nsel, y => a_term);
    u3 : entity work.and_gate port map (a => b, b => sel,  y => b_term);
    u4 : entity work.or_gate  port map (a => a_term, b => b_term, y => y);
end architecture;

-- ---------------------------------------------------------------------------
-- 1-to-2 demultiplexer: routes 'd' to output a (sel=0) or b (sel=1).
library ieee;
use ieee.std_logic_1164.all;

entity dmux is
    port (d, sel : in std_logic; a, b : out std_logic);
end entity;

architecture struct of dmux is
    signal nsel : std_logic;
begin
    u1 : entity work.not_gate port map (a => sel, y => nsel);
    u2 : entity work.and_gate port map (a => d, b => nsel, y => a);
    u3 : entity work.and_gate port map (a => d, b => sel,  y => b);
end architecture;

-- ---------------------------------------------------------------------------
-- 16-bit 2-to-1 multiplexer. Written behaviourally: it is just 16 muxes
-- sharing one select line, which would be tedious to wire by hand.
library ieee;
use ieee.std_logic_1164.all;

entity mux16 is
    port (a, b : in  std_logic_vector(15 downto 0);
          sel  : in  std_logic;
          y    : out std_logic_vector(15 downto 0));
end entity;

architecture rtl of mux16 is
begin
    y <= b when sel = '1' else a;
end architecture;
