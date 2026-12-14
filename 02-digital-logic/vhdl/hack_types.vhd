-- hack_types.vhd - shared types for the Hack chips and computer.
--
-- Chapters 2 and 3. A single place to define the 16-bit word and an array of
-- words (used to hold a program in ROM, see memory.vhd and Chapter 3's
-- computer.vhd).

library ieee;
use ieee.std_logic_1164.all;

package hack_types is
    subtype word is std_logic_vector(15 downto 0);
    type word_array is array (natural range <>) of word;
end package;
