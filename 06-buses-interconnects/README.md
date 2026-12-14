# Chapter 6 — Buses and Interconnects

Buses move data between the parts of a computer, and their bandwidth is often
what limits real performance. This chapter is hands-on in a different way:
most of what you can "run" is arithmetic (bandwidth, frame timing, arbitration)
plus looking at the buses in your own machine. The calculators let you check
the book's numbers (Table 6.2, Figure 6.5) and reason about your own hardware.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `bus_bandwidth.py` | Python | Bandwidth of parallel buses, PCIe (per lane and ×16), USB, DDR |
| `uart.py` | Python | A UART frame (start/data/stop), its timing and efficiency |
| `arbitration.py` | Python | Fixed-priority vs round-robin bus arbitration and fairness |
| `inspect_buses.sh` | shell | Your machine's PCIe and USB trees and link speeds (Linux) |

## Prerequisites

`python3`. The inspection script needs Linux `lspci`/`lsusb` (`pciutils`,
`usbutils`); on Windows use Device Manager → *View* → *Devices by connection*.

## 1. Bus bandwidth (`bus_bandwidth.py`)

```bash
python3 bus_bandwidth.py
```

Computes `bandwidth = width × rate` (with serial line-coding overhead) for a
classic PCI bus, every PCI Express generation (per lane, ×4, ×16), USB
generations, and DDR channels. Use it to reproduce Table 6.2.

### Questions
1. A PCIe 4.0 link runs at 16 GT/s per lane with 128b/130b coding. Show that
   one lane carries ≈ 1.97 GB/s and a ×16 slot ≈ 31.5 GB/s.
2. Each PCIe generation roughly doubles the per-lane rate. By what two
   mechanisms (symbol rate and line coding) did Gen 3 achieve more than double
   Gen 2?
3. How does a PCIe 4.0 ×16 link compare with your measured DRAM bandwidth
   (Chapter 11, STREAM)? Which is the bottleneck for a GPU?

## 2. A UART frame (`uart.py`)

```bash
python3 uart.py            # 'A' (0x41) at 9600 baud
python3 uart.py 0x53 115200
```

Draws the frame as a level diagram and computes the bit time, the total frame
time, and what fraction of the line actually carries data.

### Questions
1. In 8N1, a frame is 10 bits for 8 data bits. What is the maximum byte
   throughput at 115 200 baud, and what is the data efficiency?
2. Why does a UART need no clock wire, and what happens if the two ends
   disagree about the baud rate by more than a few percent?
3. Add a parity bit (`parity="E"`) in the code. How does the frame length and
   efficiency change?

## 3. Bus arbitration (`arbitration.py`)

```bash
python3 arbitration.py
```

Runs the same request stream through fixed-priority and round-robin arbiters
and shows how fixed priority can starve low-priority masters while round-robin
is fair.

### Questions
1. In the fixed-priority run, how many times is master 2 served? Why?
2. Daisy-chain arbitration implements fixed priority in hardware with almost
   no wires. What is its main weakness (hint: starvation and chain length)?

## 4. Inspect your machine (`inspect_buses.sh`)

```bash
./inspect_buses.sh
# richer detail:
sudo lspci -vv | grep -E "LnkCap|LnkSta"
lsusb -t
```

Find your GPU's and SSD's PCIe generation and lane count, then check their
bandwidth against `bus_bandwidth.py`.

### Questions
1. What PCIe generation and width is your NVMe SSD? Your GPU? Do `LnkCap`
   (maximum) and `LnkSta` (current) agree?
2. `lsusb -t` shows a tree. Which devices share a single USB controller's
   bandwidth, and what happens if two of them are busy at once?

## Going further

- Capture USB traffic with Wireshark + USBPcap (Windows) or the `usbmon`
  module (Linux) and watch a keyboard enumerate and send keystrokes.
- With an ESP32-C3 and a cheap logic analyser + PulseView/sigrok, decode I²C
  and UART frames on the actual wires.
