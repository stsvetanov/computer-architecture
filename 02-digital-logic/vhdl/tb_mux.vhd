-- tb_mux.vhd - self-checking testbench for mux.vhd (mux, dmux, mux16).

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_mux is end entity;

architecture sim of tb_mux is
    signal a, b, sel, y     : std_logic := '0';
    signal dmux_a, dmux_b   : std_logic;
    signal a16, b16, y16    : std_logic_vector(15 downto 0) := (others => '0');
begin
    u_mux   : entity work.mux   port map (a => a, b => b, sel => sel, y => y);
    u_dmux  : entity work.dmux  port map (d => a, sel => sel, a => dmux_a, b => dmux_b);
    u_mux16 : entity work.mux16 port map (a => a16, b => b16, sel => sel, y => y16);

    process
    begin
        -- 2:1 mux and 1:2 dmux over all input combinations
        for i in 0 to 7 loop
            a   <= '1' when (i / 4) mod 2 = 1 else '0';
            b   <= '1' when (i / 2) mod 2 = 1 else '0';
            sel <= '1' when i mod 2 = 1 else '0';
            wait for 10 ns;
            if sel = '0' then
                assert y = a report "mux: sel=0 should pass a" severity failure;
                assert dmux_a = a and dmux_b = '0'
                    report "dmux: sel=0 should route to a" severity failure;
            else
                assert y = b report "mux: sel=1 should pass b" severity failure;
                assert dmux_b = a and dmux_a = '0'
                    report "dmux: sel=1 should route to b" severity failure;
            end if;
        end loop;

        -- 16-bit mux
        a16 <= x"AAAA"; b16 <= x"5555";
        sel <= '0'; wait for 10 ns;
        assert y16 = x"AAAA" report "mux16: sel=0 wrong" severity failure;
        sel <= '1'; wait for 10 ns;
        assert y16 = x"5555" report "mux16: sel=1 wrong" severity failure;

        report "tb_mux: mux, dmux and mux16 correct" severity note;
        finish;
    end process;
end architecture;
