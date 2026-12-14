#!/usr/bin/env python3
"""
raid.py - capacity, fault tolerance and speed of RAID levels.

Chapter 7, Section 7.5.3 and Figure 7.7. RAID combines several disks into one
logical drive to gain capacity, speed, reliability, or a mix. This script
computes, for N disks of a given size, the usable capacity, how many disk
failures the array survives, and a simple model of read/write throughput
(in units of one disk's throughput).
"""


def raid0(n, cap, bw):
    return dict(level="RAID 0 (striping)",
                usable=n * cap, tolerate=0,
                read=n * bw, write=n * bw,
                note="fast, but ANY disk failure loses everything")


def raid1(n, cap, bw):
    # Mirror: here modelled as a 2-way mirror set (n should be even).
    return dict(level="RAID 1 (mirroring)",
                usable=cap * (n // 2) if n >= 2 else 0,
                tolerate=1,                       # at least one per mirror pair
                read=n * bw,                      # read from any copy
                write=(n // 2) * bw,              # each write goes to 2 disks
                note="every block stored twice; survives one disk per pair")


def raid5(n, cap, bw):
    # One disk's worth of parity, distributed. Needs n >= 3.
    return dict(level="RAID 5 (striping + parity)",
                usable=(n - 1) * cap,
                tolerate=1,
                read=(n - 1) * bw,
                write=0.5 * (n - 1) * bw,         # read-modify-write penalty
                note="survives 1 failure; writes pay a parity penalty")


def raid6(n, cap, bw):
    return dict(level="RAID 6 (dual parity)",
                usable=(n - 2) * cap,
                tolerate=2,
                read=(n - 2) * bw,
                write=0.33 * (n - 2) * bw,
                note="survives 2 failures; more write overhead than RAID 5")


def raid10(n, cap, bw):
    return dict(level="RAID 10 (mirror + stripe)",
                usable=cap * (n // 2),
                tolerate=1,
                read=n * bw,
                write=(n // 2) * bw,
                note="speed of striping with the safety of mirroring")


def show(builder, n, cap_tb, bw):
    r = builder(n, cap_tb, bw)
    print(f"{r['level']}")
    print(f"  usable capacity : {r['usable']:.1f} TB of {n*cap_tb:.0f} TB raw "
          f"({100*r['usable']/(n*cap_tb):.0f}%)")
    print(f"  survives        : {r['tolerate']} disk failure(s)"
          + (" (guaranteed; possibly more with luck)"
             if "mirror" in r['level'].lower() else ""))
    print(f"  read  throughput: {r['read']:.1f}x one disk")
    print(f"  write throughput: {r['write']:.1f}x one disk")
    print(f"  note            : {r['note']}")
    print()


def main():
    n = 4
    cap = 2.0      # TB per disk
    bw = 1.0       # one disk's throughput = 1 unit

    print(f"Array of {n} disks, {cap:.0f} TB each "
          f"({n*cap:.0f} TB raw), throughput in units of one disk:\n")
    show(raid0, n, cap, bw)
    show(raid1, n, cap, bw)
    show(raid5, n, cap, bw)
    show(raid6, n, cap, bw)
    show(raid10, n, cap, bw)

    print("Trade-off summary:")
    print("  RAID 0  : max capacity + speed, zero safety.")
    print("  RAID 1  : max safety, half the capacity.")
    print("  RAID 5  : good capacity + 1-disk safety, slow writes.")
    print("  RAID 6  : 2-disk safety for large arrays.")
    print("  RAID 10 : fast and safe, but you pay for half the disks.")


if __name__ == "__main__":
    main()
