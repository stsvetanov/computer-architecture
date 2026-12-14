#!/usr/bin/env python3
"""
pagetable.py - address translation by hand.

Chapter 8, Sections 8.3 and 8.4, and Figures 8.3 and 8.5. A virtual address
splits into a page number and an offset; the page table maps the page number
to a physical frame; the physical address is frame*page_size + offset. This
script does it two ways:

  - single-level: 32-bit address, 4 KB pages -> 20-bit VPN + 12-bit offset.
  - two-level (classic 32-bit x86): 10-bit directory index + 10-bit table
    index + 12-bit offset. The directory points at second-level tables, each
    of which maps 1024 pages.

Run it to see each field and the resulting physical address, including what
happens on an unmapped page (a page fault).
"""

PAGE_BITS = 12                 # 4 KB pages
PAGE_SIZE = 1 << PAGE_BITS


def split_single(vaddr: int):
    offset = vaddr & (PAGE_SIZE - 1)
    vpn = vaddr >> PAGE_BITS
    return vpn, offset


def translate_single(vaddr: int, page_table: dict):
    vpn, offset = split_single(vaddr)
    print(f"  VA 0x{vaddr:08X}: VPN=0x{vpn:05X} ({vpn}), offset=0x{offset:03X}")
    if vpn not in page_table:
        print(f"    -> PAGE FAULT: VPN {vpn} is not mapped")
        return None
    frame = page_table[vpn]
    paddr = (frame << PAGE_BITS) | offset
    print(f"    -> frame 0x{frame:05X}, PA = 0x{paddr:08X}")
    return paddr


def split_two_level(vaddr: int):
    offset = vaddr & (PAGE_SIZE - 1)
    table_idx = (vaddr >> PAGE_BITS) & 0x3FF        # 10 bits
    dir_idx = (vaddr >> (PAGE_BITS + 10)) & 0x3FF   # 10 bits
    return dir_idx, table_idx, offset


def translate_two_level(vaddr: int, directory: dict):
    dir_idx, table_idx, offset = split_two_level(vaddr)
    print(f"  VA 0x{vaddr:08X}: dir={dir_idx}, table={table_idx}, "
          f"offset=0x{offset:03X}")
    if dir_idx not in directory:
        print(f"    -> PAGE FAULT: directory entry {dir_idx} is empty")
        return None
    table = directory[dir_idx]
    if table_idx not in table:
        print(f"    -> PAGE FAULT: table entry {table_idx} is empty")
        return None
    frame = table[table_idx]
    paddr = (frame << PAGE_BITS) | offset
    print(f"    -> frame 0x{frame:05X}, PA = 0x{paddr:08X}")
    return paddr


def main():
    print("Single-level page table (32-bit VA, 4 KB pages, 20-bit VPN)\n")
    # Map a few virtual pages to physical frames.
    pt = {0x00000: 0x12, 0x00001: 0x13, 0x0ABCD: 0x77}
    for va in (0x00000ABC, 0x00001004, 0x0ABCD123, 0x05000000):
        translate_single(va, pt)
    print()

    print("Two-level page table (10 + 10 + 12 bits, classic x86)\n")
    # directory[dir_idx] -> { table_idx -> frame }
    directory = {
        0: {0: 0x12, 1: 0x13},        # first 4 KB region
        4: {0x3FF: 0x55},             # some high region
    }
    # 0x00001004 -> dir 0, table 1, offset 4 -> frame 0x13
    # 0x01000000 -> dir 4, table 0, offset 0 -> empty table entry (fault)
    # 0x013FF000 -> dir 4, table 0x3FF, offset 0 -> frame 0x55
    for va in (0x00001004, 0x01000000, 0x013FF000, 0x08000000):
        translate_two_level(va, directory)
    print()
    print("Note: the two-level scheme only allocates second-level tables for")
    print("regions that are actually used, so a sparse address space needs")
    print("far less memory for page tables than one flat 2^20-entry table.")


if __name__ == "__main__":
    main()
