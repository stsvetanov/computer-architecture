-- tb_sequential.vhd - self-checking testbench for sequential.vhd.
--
-- Clocks the D flip-flop, the 16-bit register and the program counter and
-- checks that each remembers / loads / counts as specified.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_sequential is end entity;

architecture sim of tb_sequential is
    signal clk    : std_logic := '0';
    signal d_dff, q_dff : std_logic := '0';
    signal load16 : std_logic := '0';
    signal din16, q16 : std_logic_vector(15 downto 0) := (others => '0');
    signal reset, loadpc, inc : std_logic := '0';
    signal din_pc, q_pc : std_logic_vector(15 downto 0) := (others => '0');
begin
    u_dff : entity work.dff   port map (clk => clk, d => d_dff, q => q_dff);
    u_reg : entity work.reg16 port map (clk => clk, load => load16, d => din16, q => q16);
    u_pc  : entity work.pc16  port map (clk => clk, reset => reset, load => loadpc,
                                        inc => inc, d => din_pc, q => q_pc);

    process
        procedure tick is
        begin
            clk <= '1'; wait for 5 ns;
            clk <= '0'; wait for 5 ns;
        end procedure;
    begin
        -- D flip-flop
        d_dff <= '1'; tick;
        assert q_dff = '1' report "dff did not capture 1" severity failure;
        d_dff <= '0'; tick;
        assert q_dff = '0' report "dff did not capture 0" severity failure;

        -- 16-bit register: load, then hold
        din16 <= x"1234"; load16 <= '1'; tick;
        assert q16 = x"1234" report "reg16 load failed" severity failure;
        load16 <= '0'; din16 <= x"5678"; tick;
        assert q16 = x"1234" report "reg16 did not hold" severity failure;

        -- Program counter: reset, inc, inc, load, inc
        reset <= '1'; tick;
        assert q_pc = x"0000" report "pc reset failed" severity failure;
        reset <= '0'; inc <= '1'; tick;
        assert q_pc = x"0001" report "pc inc 1 failed" severity failure;
        tick;
        assert q_pc = x"0002" report "pc inc 2 failed" severity failure;
        inc <= '0'; loadpc <= '1'; din_pc <= x"00FF"; tick;
        assert q_pc = x"00FF" report "pc load failed" severity failure;
        loadpc <= '0'; inc <= '1'; tick;
        assert q_pc = x"0100" report "pc inc after load failed" severity failure;

        report "tb_sequential: dff, reg16 and pc16 correct" severity note;
        finish;
    end process;
end architecture;
