-- adders.vhd - half adder, full adder, 16-bit ripple adder, incrementer.
--
-- Chapter 2, Section 2.3.2; nand2tetris project 2. The half adder adds two
-- bits; the full adder adds three (including a carry-in); Add16 chains sixteen
-- full adders so the carry ripples from bit 0 upward; Inc16 is Add16 with a
-- constant 1. These are the arithmetic core of the ALU.

library ieee;
use ieee.std_logic_1164.all;

-- Half adder: sum = a XOR b, carry = a AND b.
entity half_adder is
    port (a, b : in std_logic; sum, carry : out std_logic);
end entity;

architecture struct of half_adder is
begin
    u1 : entity work.xor_gate port map (a => a, b => b, y => sum);
    u2 : entity work.and_gate port map (a => a, b => b, y => carry);
end architecture;

-- ---------------------------------------------------------------------------
-- Full adder from two half adders and an OR.
library ieee;
use ieee.std_logic_1164.all;

entity full_adder is
    port (a, b, cin : in std_logic; sum, cout : out std_logic);
end entity;

architecture struct of full_adder is
    signal s1, c1, c2 : std_logic;
begin
    ha1 : entity work.half_adder port map (a => a,  b => b,   sum => s1,  carry => c1);
    ha2 : entity work.half_adder port map (a => s1, b => cin, sum => sum, carry => c2);
    orc : entity work.or_gate    port map (a => c1, b => c2,  y => cout);
end architecture;

-- ---------------------------------------------------------------------------
-- 16-bit ripple-carry adder: a + b (carry out is discarded, as in Hack).
library ieee;
use ieee.std_logic_1164.all;

entity add16 is
    port (a, b : in  std_logic_vector(15 downto 0);
          sum  : out std_logic_vector(15 downto 0));
end entity;

architecture struct of add16 is
    signal carry : std_logic_vector(16 downto 0);
begin
    carry(0) <= '0';
    gen : for i in 0 to 15 generate
        fa : entity work.full_adder
            port map (a => a(i), b => b(i), cin => carry(i),
                      sum => sum(i), cout => carry(i + 1));
    end generate;
end architecture;

-- ---------------------------------------------------------------------------
-- 16-bit incrementer: out = in + 1.
library ieee;
use ieee.std_logic_1164.all;

entity inc16 is
    port (a   : in  std_logic_vector(15 downto 0);
          y   : out std_logic_vector(15 downto 0));
end entity;

architecture struct of inc16 is
    constant one : std_logic_vector(15 downto 0) := (0 => '1', others => '0');
begin
    u : entity work.add16 port map (a => a, b => one, sum => y);
end architecture;
