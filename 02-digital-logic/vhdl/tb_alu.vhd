-- tb_alu.vhd - self-checking testbench for the Hack ALU (alu.vhd).
--
-- Exercises the standard operations by setting the six control bits
-- (zx,nx,zy,ny,f,no) and checking the 16-bit result plus the zr and ng flags
-- against hand-computed values for x=5, y=3.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_alu is end entity;

architecture sim of tb_alu is
    signal x, y    : std_logic_vector(15 downto 0);
    signal zx, nx, zy, ny, f, no : std_logic := '0';
    signal result  : std_logic_vector(15 downto 0);
    signal zr, ng  : std_logic;
begin
    dut : entity work.alu16
        port map (x => x, y => y, zx => zx, nx => nx, zy => zy, ny => ny,
                  f => f, no => no, result => result, zr => zr, ng => ng);

    process
        procedure check(name : string;
                        czx, cnx, czy, cny, cf, cno : std_logic;
                        expv : integer) is
            variable ez, en : std_logic;
        begin
            zx <= czx; nx <= cnx; zy <= czy; ny <= cny; f <= cf; no <= cno;
            wait for 10 ns;
            assert result = std_logic_vector(to_signed(expv, 16))
                report "ALU " & name & " result wrong" severity failure;
            if expv = 0 then ez := '1'; else ez := '0'; end if;
            if expv < 0 then en := '1'; else en := '0'; end if;
            assert zr = ez report "ALU " & name & " zr wrong" severity failure;
            assert ng = en report "ALU " & name & " ng wrong" severity failure;
        end procedure;
    begin
        x <= std_logic_vector(to_signed(5, 16));
        y <= std_logic_vector(to_signed(3, 16));
        wait for 1 ns;
        --            name    zx nx zy ny f  no   expected
        check("0",    '1','0','1','0','1','0',  0);
        check("1",    '1','1','1','1','1','1',  1);
        check("-1",   '1','1','1','0','1','0', -1);
        check("x",    '0','0','1','1','0','0',  5);
        check("y",    '1','1','0','0','0','0',  3);
        check("x+y",  '0','0','0','0','1','0',  8);
        check("x-y",  '0','1','0','0','1','1',  2);
        check("y-x",  '0','0','0','1','1','1', -2);
        check("x&y",  '0','0','0','0','0','0',  1);
        check("x|y",  '0','1','0','1','0','1',  7);
        check("-x",   '0','0','1','1','1','1', -5);

        report "tb_alu: all ALU operations and flags correct" severity note;
        finish;
    end process;
end architecture;
