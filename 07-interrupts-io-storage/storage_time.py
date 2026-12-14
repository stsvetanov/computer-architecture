#!/usr/bin/env python3
"""
storage_time.py - how long does a disk access take?

Chapter 7, Section 7.5. A hard disk access is
    access time = seek time + rotational latency + transfer time
The seek (moving the head) and the rotational latency (waiting for the sector
to come round) dominate for small random reads, which is why a hard disk does
only ~80 random I/O operations per second however fast its interface is. An
SSD has no moving parts, so its latency is thousands of times smaller.

This script reproduces the worked example in the book and compares a hard disk
with an SSD for random 4 KB reads and for a large sequential read.
"""


def hdd_access(block_bytes, rpm=7200, avg_seek_ms=9.0, transfer_mbps=200):
    """Return the components and total access time (ms) for one HDD read."""
    seek = avg_seek_ms
    rot = 0.5 * (60_000.0 / rpm)            # ms for half a revolution
    transfer = block_bytes / (transfer_mbps * 1e6) * 1e3
    return seek, rot, transfer, seek + rot + transfer


def ssd_access(block_bytes, latency_us=80, transfer_mbps=3500):
    """Return (latency_ms, transfer_ms, total_ms) for one SSD read."""
    latency = latency_us / 1e3
    transfer = block_bytes / (transfer_mbps * 1e6) * 1e3
    return latency, transfer, latency + transfer


def main():
    block = 4096
    print(f"Random {block}-byte read\n")

    seek, rot, xfer, total = hdd_access(block)
    print("Hard disk (7200 RPM, 9 ms avg seek, 200 MB/s):")
    print(f"  seek             = {seek:6.2f} ms")
    print(f"  rotational latency = {rot:6.2f} ms (half a revolution)")
    print(f"  transfer         = {xfer:6.3f} ms")
    print(f"  total            = {total:6.2f} ms  ->  {1000/total:5.0f} IOPS")
    print("  (this ~80 IOPS is the worked example of Section 7.5.2)\n")

    lat, sxfer, stotal = ssd_access(block)
    print("SSD (80 us latency, 3500 MB/s):")
    print(f"  latency          = {lat:6.3f} ms")
    print(f"  transfer         = {sxfer:6.3f} ms")
    print(f"  total            = {stotal:6.3f} ms  ->  {1000/stotal:7.0f} IOPS")
    print(f"  -> the SSD does ~{(1000/stotal)/(1000/total):.0f}x more random "
          f"IOPS than the disk\n")

    # Large sequential read: now transfer rate dominates, so the gap shrinks.
    size = 1_000_000_000      # 1 GB
    hdd_seq = size / (200e6)
    ssd_seq = size / (3500e6)
    print(f"Large sequential read of {size//10**9} GB (transfer-bound):")
    print(f"  hard disk @ 200 MB/s : {hdd_seq:6.2f} s")
    print(f"  SSD       @ 3500 MB/s: {ssd_seq:6.2f} s")
    print(f"  -> sequentially the SSD is only ~{hdd_seq/ssd_seq:.0f}x faster,")
    print("     not thousands of times. Random access is where the disk hurts.")
    print()
    print("Lesson: for a hard disk, make accesses SEQUENTIAL. The seek and")
    print("rotational latency are fixed costs you pay on every random jump.")


if __name__ == "__main__":
    main()
