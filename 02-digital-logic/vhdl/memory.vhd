-- memory.vhd - read/write RAM and read-only ROM (nand2tetris project 3 / 5).
--
-- Chapter 2, Section 2.5.
--   ram16 : a word-addressable RAM. Reading is combinational (q always shows
--           the word at 'address'); writing is synchronous (on the rising
--           clock edge, if load=1, store d at 'address'). This is the Hack
--           memory behaviour and is exactly what the CPU needs: it reads
--           RAM[A] in the same cycle and writes it on the edge.
--   rom16 : a ROM initialised from a program (a word_array generic). Reading
--           is combinational. This holds the instructions in Chapter 3.
--
-- addr_bits keeps the simulated memory small (default 256 words); real Hack
-- uses a 15-bit address space.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.hack_types.all;

entity ram16 is
    generic (addr_bits : natural := 8);
    port (clk, load : in  std_logic;
          address    : in  std_logic_vector(addr_bits - 1 downto 0);
          d          : in  word;
          q          : out word);
end entity;

architecture rtl of ram16 is
    type mem_t is array (0 to 2 ** addr_bits - 1) of word;
    signal mem : mem_t := (others => (others => '0'));
begin
    process (clk) begin
        if rising_edge(clk) then
            if load = '1' then
                mem(to_integer(unsigned(address))) <= d;
            end if;
        end if;
    end process;
    q <= mem(to_integer(unsigned(address)));   -- combinational read
end architecture;

-- ---------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.hack_types.all;

entity rom16 is
    generic (program : word_array);
    port (address : in  std_logic_vector(14 downto 0);
          q       : out word);
end entity;

architecture rtl of rom16 is
begin
    process (address)
        variable idx : integer;
    begin
        idx := to_integer(unsigned(address));
        if idx < program'length then
            q <= program(idx);
        else
            q <= (others => '0');   -- past the program: read as 0 (a no-op @0)
        end if;
    end process;
end architecture;
