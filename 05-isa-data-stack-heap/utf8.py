#!/usr/bin/env python3
"""
utf8.py - characters, code points and bytes.

Chapter 5, Section 5.5.6. A string has a length in *characters* and a
(usually different) length in *bytes*. UTF-8 encodes each Unicode code point
in 1 to 4 bytes: ASCII stays one byte, but a Cyrillic letter takes two, and an
emoji takes four. This is why "number of characters" and "number of bytes" are
not the same thing - a frequent source of bugs.
"""


def show(label: str, text: str) -> None:
    encoded = text.encode("utf-8")
    hexbytes = " ".join(f"{b:02x}" for b in encoded)
    print(f"{label!r}")
    print(f"   characters : {len(text)}")
    print(f"   bytes      : {len(encoded)}  [{hexbytes}]")
    print(f"   code points: " +
          " ".join(f"U+{ord(c):04X}" for c in text))
    print()


def main() -> None:
    print("UTF-8: a code point is 1-4 bytes.\n")
    show("A", "A")                 # 1 byte  (ASCII)
    show("Ж", "Ж")            # 2 bytes (Cyrillic ZHE) -> d0 96
    show("€", "€")            # 3 bytes (euro sign)
    show("😀", "\U0001f600")       # 4 bytes (emoji)
    show("Жена", "Жена")  # 4 chars, 8 bytes

    print("Takeaways:")
    print("  * len(str) counts characters; len(str.encode()) counts bytes.")
    print("  * 'Жена' is 4 characters but 8 bytes.")
    print("  * ASCII is a subset of UTF-8, so plain English text is identical.")
    print()
    print("Compare on the shell:  echo -n 'Ж' | xxd   ->  d0 96")


if __name__ == "__main__":
    main()
