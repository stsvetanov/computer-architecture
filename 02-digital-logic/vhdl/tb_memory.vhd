-- tb_memory.vhd - self-checking testbench for memory.vhd (ram16, rom16).

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
use work.hack_types.all;

entity tb_memory is end entity;

architecture sim of tb_memory is
    signal clk, load : std_logic := '0';
    signal address   : std_logic_vector(7 downto 0) := (others => '0');
    signal d, q      : word := (others => '0');

    -- A tiny program for the ROM.
    constant PROG : word_array := (
        x"0001",   -- address 0
        x"0002",   -- address 1
        x"ABCD");  -- address 2
    signal rom_addr : std_logic_vector(14 downto 0) := (others => '0');
    signal rom_q    : word;
begin
    u_ram : entity work.ram16
        generic map (addr_bits => 8)
        port map (clk => clk, load => load, address => address, d => d, q => q);

    u_rom : entity work.rom16
        generic map (program => PROG)
        port map (address => rom_addr, q => rom_q);

    process
        procedure tick is
        begin
            clk <= '1'; wait for 5 ns;
            clk <= '0'; wait for 5 ns;
        end procedure;
    begin
        -- RAM: write 0x1234 to address 5, 0x00FF to address 6, read back.
        address <= std_logic_vector(to_unsigned(5, 8)); d <= x"1234"; load <= '1'; tick;
        address <= std_logic_vector(to_unsigned(6, 8)); d <= x"00FF"; tick;
        load <= '0';
        address <= std_logic_vector(to_unsigned(5, 8)); wait for 5 ns;
        assert q = x"1234" report "ram16: addr 5 read-back wrong" severity failure;
        address <= std_logic_vector(to_unsigned(6, 8)); wait for 5 ns;
        assert q = x"00FF" report "ram16: addr 6 read-back wrong" severity failure;

        -- ROM: check the three program words.
        rom_addr <= std_logic_vector(to_unsigned(0, 15)); wait for 5 ns;
        assert rom_q = x"0001" report "rom16: addr 0 wrong" severity failure;
        rom_addr <= std_logic_vector(to_unsigned(1, 15)); wait for 5 ns;
        assert rom_q = x"0002" report "rom16: addr 1 wrong" severity failure;
        rom_addr <= std_logic_vector(to_unsigned(2, 15)); wait for 5 ns;
        assert rom_q = x"ABCD" report "rom16: addr 2 wrong" severity failure;
        rom_addr <= std_logic_vector(to_unsigned(9, 15)); wait for 5 ns;
        assert rom_q = x"0000" report "rom16: past end should read 0" severity failure;

        report "tb_memory: ram16 and rom16 correct" severity note;
        finish;
    end process;
end architecture;
