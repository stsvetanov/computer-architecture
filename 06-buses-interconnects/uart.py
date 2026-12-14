#!/usr/bin/env python3
"""
uart.py - a UART frame, bit by bit.

Chapter 6, Section 6.7.1 and Figure 6.5. A UART sends a byte as a frame: an
idle-high line, one start bit (low), the data bits (least significant first),
an optional parity bit, and one or more stop bits (high). There is no clock
wire - both ends must agree on the baud rate in advance.

This script draws the waveform for a byte in "8N1" format (8 data bits, No
parity, 1 stop bit) and computes how long the frame takes and the effective
byte throughput at a given baud rate.

    python3 uart.py            # default: byte 0x41 ('A') at 9600 baud
    python3 uart.py 0x53 115200
"""
import sys


def frame_bits(byte: int, data_bits=8, parity="N", stop_bits=1):
    """Return the list of logic levels for one frame, plus a label for each."""
    bits = []
    labels = []

    bits.append(1); labels.append("idle")      # line idle (high) before start
    bits.append(0); labels.append("start")     # start bit (low)

    data = [(byte >> i) & 1 for i in range(data_bits)]   # LSB first
    for i, b in enumerate(data):
        bits.append(b); labels.append(f"d{i}")

    if parity in ("E", "O"):
        ones = sum(data)
        p = (ones % 2) if parity == "E" else (1 - ones % 2)
        bits.append(p); labels.append("par")

    for _ in range(stop_bits):
        bits.append(1); labels.append("stop")

    return bits, labels


def waveform(bits):
    """Return a one-line level diagram: a 3-char cell per bit (1 or 0)."""
    return "".join(" 1 " if b else " 0 " for b in bits)


def main():
    byte = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x41
    baud = int(sys.argv[2]) if len(sys.argv) > 2 else 9600

    bits, labels = frame_bits(byte, 8, "N", 1)
    levels = waveform(bits)

    ch = chr(byte) if 32 <= byte < 127 else "?"
    print(f"Byte 0x{byte:02X} ('{ch}') = binary {byte:08b} (LSB first on the wire)")
    print(f"Format: 8N1 (8 data bits, no parity, 1 stop bit), {baud} baud\n")

    print("  bit : " + "".join(f"{l:<3}" for l in labels))
    print("  val : " + levels)
    print("         (1 = high/idle, 0 = low; data goes LSB first)\n")

    bit_time = 1.0 / baud
    nbits = len(bits) - 1          # the leading 'idle' is not part of the frame
    frame_time = nbits * bit_time
    print(f"Timing:")
    print(f"  bit time   = 1/{baud} = {bit_time*1e6:.2f} us")
    print(f"  frame      = {nbits} bits = {frame_time*1e6:.2f} us "
          f"(1 start + 8 data + 1 stop)")
    print(f"  throughput = {1/frame_time:.0f} bytes/s "
          f"({baud/nbits:.0f} effective, "
          f"{8/nbits*100:.0f}% of the line carries data)")


if __name__ == "__main__":
    main()
