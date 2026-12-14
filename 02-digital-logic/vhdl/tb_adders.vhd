-- tb_adders.vhd - self-checking testbench for adders.vhd.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_adders is end entity;

architecture sim of tb_adders is
    signal fa_a, fa_b, fa_cin, fa_sum, fa_cout : std_logic := '0';
    signal a16, b16, sum16, inc_out : std_logic_vector(15 downto 0) := (others => '0');
begin
    u_fa  : entity work.full_adder port map (a => fa_a, b => fa_b, cin => fa_cin,
                                             sum => fa_sum, cout => fa_cout);
    u_add : entity work.add16 port map (a => a16, b => b16, sum => sum16);
    u_inc : entity work.inc16 port map (a => a16, y => inc_out);

    process
        variable s : integer;
        variable esum, ecout : std_logic;
        procedure check_add(av, bv : integer) is
        begin
            a16 <= std_logic_vector(to_unsigned(av, 16));
            b16 <= std_logic_vector(to_unsigned(bv, 16));
            wait for 10 ns;
            assert sum16 = std_logic_vector(to_unsigned((av + bv) mod 65536, 16))
                report "add16 wrong for " & integer'image(av) & "+" & integer'image(bv)
                severity failure;
            assert inc_out = std_logic_vector(to_unsigned((av + 1) mod 65536, 16))
                report "inc16 wrong for " & integer'image(av) severity failure;
        end procedure;
    begin
        -- Full adder: all 8 input combinations.
        for i in 0 to 7 loop
            fa_a   <= '1' when (i / 4) mod 2 = 1 else '0';
            fa_b   <= '1' when (i / 2) mod 2 = 1 else '0';
            fa_cin <= '1' when i mod 2 = 1 else '0';
            wait for 10 ns;
            s := ((i / 4) mod 2) + ((i / 2) mod 2) + (i mod 2);
            if (s mod 2) = 1 then esum := '1'; else esum := '0'; end if;
            if s >= 2 then ecout := '1'; else ecout := '0'; end if;
            assert fa_sum  = esum  report "full_adder sum wrong"   severity failure;
            assert fa_cout = ecout report "full_adder carry wrong" severity failure;
        end loop;

        -- 16-bit adder and incrementer, including wraparound.
        check_add(0, 0);
        check_add(5, 3);
        check_add(255, 1);
        check_add(65535, 1);     -- wraps to 0
        check_add(12345, 54321);

        report "tb_adders: full_adder, add16 and inc16 correct" severity note;
        finish;
    end process;
end architecture;
