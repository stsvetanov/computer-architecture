-- sequential.vhd - the elements that remember: flip-flop, registers, counter.
--
-- Chapter 2, Section 2.4; nand2tetris project 3. Combinational chips (gates,
-- adders, ALU) have no memory. These do:
--   dff     : a D flip-flop, the one built-in memory primitive. On each rising
--             clock edge q takes the value of d.
--   bit_reg : a 1-bit register with a load line (the Hack "Bit" chip).
--   reg16   : a 16-bit register (the Hack "Register").
--   pc16    : a 16-bit program counter with reset / load / inc (the Hack "PC").
--
-- All are clocked on the rising edge. Internal signals hold the state so the
-- value can be both read and written (and so simulation starts from 0).

library ieee;
use ieee.std_logic_1164.all;

-- D flip-flop: q(t+1) = d(t).
entity dff is
    port (clk : in std_logic; d : in std_logic; q : out std_logic);
end entity;

architecture rtl of dff is
    signal state : std_logic := '0';
begin
    process (clk) begin
        if rising_edge(clk) then
            state <= d;
        end if;
    end process;
    q <= state;
end architecture;

-- ---------------------------------------------------------------------------
-- 1-bit register with load: if load=1 then q(t+1)=d else q holds.
library ieee;
use ieee.std_logic_1164.all;

entity bit_reg is
    port (clk, load : in std_logic; d : in std_logic; q : out std_logic);
end entity;

architecture rtl of bit_reg is
    signal state : std_logic := '0';
begin
    process (clk) begin
        if rising_edge(clk) then
            if load = '1' then
                state <= d;
            end if;
        end if;
    end process;
    q <= state;
end architecture;

-- ---------------------------------------------------------------------------
-- 16-bit register with load.
library ieee;
use ieee.std_logic_1164.all;

entity reg16 is
    port (clk, load : in  std_logic;
          d         : in  std_logic_vector(15 downto 0);
          q         : out std_logic_vector(15 downto 0));
end entity;

architecture rtl of reg16 is
    signal state : std_logic_vector(15 downto 0) := (others => '0');
begin
    process (clk) begin
        if rising_edge(clk) then
            if load = '1' then
                state <= d;
            end if;
        end if;
    end process;
    q <= state;
end architecture;

-- ---------------------------------------------------------------------------
-- 16-bit program counter.
--   reset has priority, then load, then inc; otherwise it holds.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity pc16 is
    port (clk, reset, load, inc : in  std_logic;
          d                     : in  std_logic_vector(15 downto 0);
          q                     : out std_logic_vector(15 downto 0));
end entity;

architecture rtl of pc16 is
    signal state : std_logic_vector(15 downto 0) := (others => '0');
begin
    process (clk) begin
        if rising_edge(clk) then
            if reset = '1' then
                state <= (others => '0');
            elsif load = '1' then
                state <= d;
            elsif inc = '1' then
                state <= std_logic_vector(unsigned(state) + 1);
            end if;
        end if;
    end process;
    q <= state;
end architecture;
