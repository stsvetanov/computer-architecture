-- tb_computer.vhd - run real programs on the Hack CPU and check the result.
--
-- Two self-checking testbenches:
--   tb_add : runs PROG_ADD and checks RAM[0] = 5   (2 + 3)
--   tb_sum : runs PROG_SUM and checks RAM[0] = 15  (1+2+3+4+5, with a loop)
--
-- Each drives the clock, and on every cycle (while the clock is low, before
-- the edge) it snoops the CPU's write bus (writeM/outM/addressM) into a shadow
-- copy of memory - the same values the RAM latches on the edge. After the
-- program has had time to finish, it checks the shadow memory.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
use work.programs_pkg.all;

-- ===========================================================================
entity tb_add is end entity;

architecture sim of tb_add is
    signal clk, reset : std_logic := '0';
    signal outM       : std_logic_vector(15 downto 0);
    signal writeM     : std_logic;
    signal addressM, pc : std_logic_vector(14 downto 0);
begin
    dut : entity work.computer
        generic map (program => PROG_ADD)
        port map (clk => clk, reset => reset, outM => outM, writeM => writeM,
                  addressM => addressM, pc => pc);

    process
        type shadow_t is array (0 to 255) of integer;
        variable shadow : shadow_t := (others => 0);
        variable addr   : integer;
    begin
        reset <= '1';
        wait for 2 ns;
        clk <= '1'; wait for 5 ns; clk <= '0'; wait for 5 ns;  -- reset edge
        reset <= '0';
        for i in 0 to 50 loop
            wait for 2 ns;                 -- let outputs settle
            if writeM = '1' then
                addr := to_integer(unsigned(addressM(7 downto 0)));
                shadow(addr) := to_integer(unsigned(outM));
            end if;
            clk <= '1'; wait for 5 ns;     -- edge: RAM latches, PC advances
            clk <= '0'; wait for 3 ns;
        end loop;

        assert shadow(0) = 5
            report "Add: RAM[0]=" & integer'image(shadow(0)) & " expected 5"
            severity failure;
        report "tb_add: RAM[0] = 5 (2+3) - Add program executed correctly"
            severity note;
        finish;
    end process;
end architecture;

-- ===========================================================================
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
use work.programs_pkg.all;

entity tb_sum is end entity;

architecture sim of tb_sum is
    signal clk, reset : std_logic := '0';
    signal outM       : std_logic_vector(15 downto 0);
    signal writeM     : std_logic;
    signal addressM, pc : std_logic_vector(14 downto 0);
begin
    dut : entity work.computer
        generic map (program => PROG_SUM)
        port map (clk => clk, reset => reset, outM => outM, writeM => writeM,
                  addressM => addressM, pc => pc);

    process
        type shadow_t is array (0 to 255) of integer;
        variable shadow : shadow_t := (others => 0);
        variable addr   : integer;
    begin
        reset <= '1';
        wait for 2 ns;
        clk <= '1'; wait for 5 ns; clk <= '0'; wait for 5 ns;  -- reset edge
        reset <= '0';
        for i in 0 to 400 loop
            wait for 2 ns;
            if writeM = '1' then
                addr := to_integer(unsigned(addressM(7 downto 0)));
                shadow(addr) := to_integer(unsigned(outM));
            end if;
            clk <= '1'; wait for 5 ns;
            clk <= '0'; wait for 3 ns;
        end loop;

        assert shadow(0) = 15
            report "Sum: RAM[0]=" & integer'image(shadow(0)) & " expected 15"
            severity failure;
        report "tb_sum: RAM[0] = 15 (1+2+3+4+5) - loop and branch executed correctly"
            severity note;
        finish;
    end process;
end architecture;
