-- tb_gates.vhd - self-checking testbench for gates.vhd.
--
-- Drives every input combination into the NAND-built gates and checks each
-- output against VHDL's own boolean operators. Run with GHDL (see Makefile);
-- add --vcd=tb_gates.vcd to record a waveform for GTKWave.

library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_gates is end entity;

architecture sim of tb_gates is
    signal a, b : std_logic := '0';
    signal y_nand, y_not, y_and, y_or, y_xor : std_logic;
begin
    u_nand : entity work.nand_gate port map (a, b, y_nand);
    u_not  : entity work.not_gate  port map (a, y_not);
    u_and  : entity work.and_gate  port map (a, b, y_and);
    u_or   : entity work.or_gate   port map (a, b, y_or);
    u_xor  : entity work.xor_gate  port map (a, b, y_xor);

    process
        procedure check(va, vb : std_logic) is
        begin
            a <= va; b <= vb;
            wait for 10 ns;
            assert y_nand = (not (va and vb)) report "NAND wrong" severity failure;
            assert y_not  = (not va)          report "NOT wrong"  severity failure;
            assert y_and  = (va and vb)       report "AND wrong"  severity failure;
            assert y_or   = (va or vb)        report "OR wrong"   severity failure;
            assert y_xor  = (va xor vb)       report "XOR wrong"  severity failure;
        end procedure;
    begin
        check('0', '0');
        check('0', '1');
        check('1', '0');
        check('1', '1');
        report "tb_gates: all gate truth tables correct" severity note;
        finish;
    end process;
end architecture;
