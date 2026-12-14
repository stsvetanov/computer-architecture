#!/usr/bin/env python3
"""
io_methods.py - polling vs interrupts vs DMA.

Chapter 7, Section 7.4 and Figure 7.4 / Table 7.2. There are three ways for
the CPU to get data from a device:

  - polling: the CPU sits in a loop reading the device's status register until
    data is ready. Simple, but the CPU is busy 100% of the time, doing nothing
    useful.
  - interrupts: the CPU does other work; the device raises an interrupt when
    it needs attention. Each interrupt costs some overhead (save registers,
    run the handler, restore). Great for slow devices, wasteful for fast ones.
  - DMA: a DMA controller moves the whole block to memory on its own and
    raises a single interrupt at the end. The CPU is almost free during the
    transfer.

This model computes, for several devices, how much CPU time each method costs
to transfer one block, and the resulting CPU utilisation.
"""

# Fixed costs of the machine (illustrative, order-of-magnitude values).
ISR_OVERHEAD_US = 2.0      # time to take one interrupt and run a tiny handler
DMA_SETUP_US = 5.0         # time to program a DMA transfer


class Device:
    def __init__(self, name, block_bytes, bandwidth_mbps, word_bytes):
        self.name = name
        self.block = block_bytes
        self.bw = bandwidth_mbps * 1e6     # bytes/s
        self.word = word_bytes

    def transfer_time_us(self):
        return self.block / self.bw * 1e6

    def polling(self):
        # CPU busy the whole time the transfer takes.
        return self.transfer_time_us()

    def interrupts(self):
        # One interrupt per word the device delivers.
        n = self.block / self.word
        return n * ISR_OVERHEAD_US

    def dma(self):
        # Program the transfer, take one interrupt at the end.
        return DMA_SETUP_US + ISR_OVERHEAD_US


def report(dev: Device):
    t = dev.transfer_time_us()
    p, i, d = dev.polling(), dev.interrupts(), dev.dma()
    print(f"{dev.name}")
    print(f"  block {dev.block} B, {dev.bw/1e6:.0f} MB/s, "
          f"{dev.word} B/word -> transfer takes {t:.1f} us")
    print(f"    polling    : CPU busy {p:9.1f} us  ({100*p/t:5.1f}% of transfer)")
    print(f"    interrupts : CPU busy {i:9.1f} us  ({100*i/t:5.1f}% of transfer)")
    print(f"    DMA        : CPU busy {d:9.1f} us  ({100*d/t:5.1f}% of transfer)")
    best = min((p, "polling"), (i, "interrupts"), (d, "DMA"))[1]
    print(f"    -> least CPU time: {best}")
    print()


def main():
    print("CPU time to transfer ONE block, three ways")
    print(f"(interrupt overhead = {ISR_OVERHEAD_US} us, "
          f"DMA setup = {DMA_SETUP_US} us)\n")

    devices = [
        # A keyboard: tiny, very slow, one byte at a time.
        Device("Keyboard  (1 keypress)", block_bytes=1,
               bandwidth_mbps=0.0001, word_bytes=1),
        # A disk sector over an old interface, word by word.
        Device("Disk read (one 4 KB sector)", block_bytes=4096,
               bandwidth_mbps=100, word_bytes=4),
        # A fast NIC delivering a 64 KB buffer, word by word.
        Device("Fast NIC  (64 KB, 10 Gb/s)", block_bytes=65536,
               bandwidth_mbps=1250, word_bytes=8),
    ]
    for dev in devices:
        report(dev)

    print("Reading the table:")
    print("  * Keyboard: the device is so slow that interrupts win easily;")
    print("    polling would waste the whole (huge) transfer time.")
    print("  * Disk/NIC: per-word interrupts become very expensive because")
    print("    there are thousands of words; DMA moves the block with almost")
    print("    no CPU cost. This is why all fast I/O uses DMA (Section 7.4.3).")


if __name__ == "__main__":
    main()
