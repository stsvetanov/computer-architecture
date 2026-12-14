-- alu.vhd - the Hack ALU (nand2tetris project 2), 16-bit.
--
-- Chapter 2, Section 2.3.3. Six control bits transform the inputs x and y and
-- then select addition or AND, with an optional final negation:
--
--   if zx=1 set x=0 ;  if nx=1 set x=NOT x
--   if zy=1 set y=0 ;  if ny=1 set y=NOT y
--   if f=1  out = x + y   else   out = x AND y
--   if no=1 out = NOT out
--   zr = 1 if out = 0 ;  ng = 1 if out < 0 (its sign bit)
--
-- Those 18 combinations give every operation the CPU needs: x+y, x-y, y-x,
-- 0, 1, -1, x, y, -x, -y, x&y, x|y, and so on. This matches the behaviour of
-- alu.c; here it is written for synthesis (it could be built structurally from
-- mux16 and add16, but the behavioural form is easier to read).

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity alu16 is
    port (x, y               : in  std_logic_vector(15 downto 0);
          zx, nx, zy, ny, f, no : in std_logic;
          result             : out std_logic_vector(15 downto 0);
          zr, ng             : out std_logic);
end entity;

architecture rtl of alu16 is
    constant ZERO : std_logic_vector(15 downto 0) := (others => '0');
    signal x1, x2, y1, y2, fres, outv : std_logic_vector(15 downto 0);
begin
    -- x conditioning: zero, then optional negate
    x1 <= ZERO when zx = '1' else x;
    x2 <= (not x1) when nx = '1' else x1;
    -- y conditioning
    y1 <= ZERO when zy = '1' else y;
    y2 <= (not y1) when ny = '1' else y1;
    -- function: add or and
    fres <= std_logic_vector(unsigned(x2) + unsigned(y2)) when f = '1'
            else (x2 and y2);
    -- optional output negation
    outv <= (not fres) when no = '1' else fres;

    result <= outv;
    zr     <= '1' when outv = ZERO else '0';
    ng     <= outv(15);
end architecture;
