#!/usr/bin/env python3
"""
bus_bandwidth.py - work out the bandwidth of common buses.

Chapter 6, Sections 6.1.4, 6.3, 6.4, 6.5. Bandwidth is just
    bandwidth = transfer_width x transfer_rate
with a correction for the line-coding overhead of serial links. This script
computes it for a classic parallel bus (PCI), for PCI Express (per lane and
per x16 link, like Table 6.2), for USB generations, and for a DDR memory
channel - so you can compare them and check the numbers in the book.
"""


def parallel_bus(width_bits: int, clock_mhz: float, transfers_per_cycle=1):
    """Classic synchronous parallel bus, e.g. 32-bit PCI at 33 MHz."""
    bytes_per_transfer = width_bits / 8
    rate = clock_mhz * 1e6 * transfers_per_cycle
    return bytes_per_transfer * rate            # bytes/s


# PCI Express: raw gigatransfers/s and the line-coding efficiency per gen.
#   Gen 1-2 use 8b/10b (80% efficient); Gen 3-5 use 128b/130b (~98.5%);
#   Gen 6 uses PAM4 with FLIT encoding (~98.5% of double the symbol rate).
PCIE_GEN = {
    1: (2.5,  8 / 10),
    2: (5.0,  8 / 10),
    3: (8.0,  128 / 130),
    4: (16.0, 128 / 130),
    5: (32.0, 128 / 130),
    6: (64.0, 128 / 130),   # PAM4 already folded into the 64 GT/s figure
}


def pcie_lane_bytes(gen: int) -> float:
    gt_s, eff = PCIE_GEN[gen]
    # Each transfer carries 1 bit per lane per direction.
    bits_per_s = gt_s * 1e9 * eff
    return bits_per_s / 8


def human(bps: float) -> str:
    """Format a bytes/second value in sensible units."""
    for unit, scale in (("GB/s", 1e9), ("MB/s", 1e6), ("kB/s", 1e3)):
        if bps >= scale:
            return f"{bps / scale:7.2f} {unit}"
    return f"{bps:7.2f}  B/s"


def ddr_channel(data_rate_mt_s: int, width_bits: int = 64) -> float:
    """One DDR channel: width x data rate. DDR4-3200 => 3200 MT/s, 64-bit."""
    return width_bits / 8 * data_rate_mt_s * 1e6


def main() -> None:
    print("=== Classic parallel buses ===")
    print(f"  PCI 32-bit @  33 MHz : {human(parallel_bus(32, 33))}")
    print(f"  PCI 64-bit @  66 MHz : {human(parallel_bus(64, 66))}")
    print("  (one shared bus: every device divides this up)")
    print()

    print("=== PCI Express (usable, per direction) ===")
    print(f"  {'gen':>3} {'per lane':>12} {'x4':>12} {'x16':>12}")
    for gen in sorted(PCIE_GEN):
        lane = pcie_lane_bytes(gen)
        print(f"  {gen:>3} {human(lane):>12} {human(lane*4):>12} "
              f"{human(lane*16):>12}")
    print("  (each lane is a private serial link; a slot bundles several)")
    print()

    print("=== USB (signalling rate; real throughput is lower) ===")
    usb = {
        "USB 1.1 Full-Speed": 12e6 / 8,
        "USB 2.0 High-Speed": 480e6 / 8,
        "USB 3.0 (5 Gb/s)":   5e9 * (8 / 10) / 8,
        "USB 3.1 (10 Gb/s)":  10e9 * (128 / 132) / 8,
        "USB4 (40 Gb/s)":     40e9 * (128 / 132) / 8,
    }
    for name, bps in usb.items():
        print(f"  {name:<20}: {human(bps)}")
    print()

    print("=== DDR memory channels (for comparison) ===")
    for name, mt in (("DDR4-3200", 3200), ("DDR5-6400", 6400)):
        one = ddr_channel(mt)
        print(f"  {name:<10} 1 channel: {human(one)}   "
              f"dual-channel: {human(2*one)}")
    print()
    print("Observations:")
    print("  * A PCIe 4.0 x16 link (~31 GB/s) rivals a dual-channel DDR4 bus.")
    print("  * Each PCIe generation roughly doubles the per-lane rate.")
    print("  * Serial links (PCIe, USB) replaced wide parallel buses because")
    print("    skew between parallel wires limits how fast they can be clocked")
    print("    (Section 6.3.3).")


if __name__ == "__main__":
    main()
