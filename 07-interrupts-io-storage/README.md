# Chapter 7 — Interrupts, I/O and Secondary Memory

How does the CPU learn that a device needs attention, and how does data move
without the CPU copying every byte? And why is a hard disk so slow for random
access? These models answer those questions with numbers you can change, and
the inspection script shows real interrupts firing on your own machine.

## Examples

| File | Language | What it demonstrates |
|------|----------|----------------------|
| `io_methods.py` | Python | CPU cost of polling vs interrupts vs DMA for one transfer |
| `storage_time.py` | Python | HDD seek + rotational latency + transfer; ~80 IOPS; SSD vs HDD |
| `raid.py` | Python | Capacity, fault tolerance and throughput of RAID 0/1/5/6/10 |
| `watch_interrupts.sh` | shell | Live interrupt and softirq counters from `/proc` (Linux) |

## Prerequisites

`python3`. The inspection script and the `fio` experiment below are Linux.

## 1. Polling vs interrupts vs DMA (`io_methods.py`)

```bash
python3 io_methods.py
```

For a keyboard, a disk sector and a fast NIC, the model reports how much CPU
time each method costs and what fraction of the transfer that is. You will see
interrupts win for the very slow keyboard, but per-word interrupts become
absurdly expensive for the disk and NIC (thousands of interrupts), where **DMA**
reduces the CPU cost to a single setup plus one completion interrupt.

### Questions
1. For the fast NIC, how many per-word interrupts would the "interrupts"
   method generate, and why does its CPU cost exceed the transfer time itself?
2. DMA still raises one interrupt at the end. Why is that acceptable while one
   interrupt *per word* is not?
3. "Interrupt coalescing" makes a fast NIC raise one interrupt per *many*
   packets. Where does that fit between the three methods here?

## 2. Disk vs SSD timing (`storage_time.py`)

```bash
python3 storage_time.py
```

Reproduces the book's worked example: a 7200-RPM disk does only ~80 random
4 KB IOPS because seek (~9 ms) and rotational latency (~4 ms) dominate. An SSD
with ~80 µs latency does tens of thousands. For a *sequential* read, though,
both are limited by transfer rate and the gap shrinks to ~20×.

### Questions
1. Where does the "half a revolution" in the rotational latency come from?
   What is it for a 15 000-RPM disk?
2. Why is the SSD only ~20× faster for a large sequential read but ~1000×
   faster for random 4 KB reads?
3. A database does millions of small random reads. Estimate how long they take
   on the disk vs the SSD. Why did SSDs change database design?

## 3. RAID (`raid.py`)

```bash
python3 raid.py
```

For a 4-disk array, prints usable capacity, failures tolerated, and read/write
throughput for RAID 0, 1, 5, 6 and 10.

### Questions
1. Why does RAID 5 have a *write* penalty but not a read penalty? (Think about
   read-modify-write of the parity block.)
2. You have 6 disks. Which level gives the most usable capacity while
   surviving any single failure? Which survives any *two* failures?
3. RAID is not a backup. Give one failure mode (other than too many dead
   disks) that RAID does not protect against.

## 4. Watch real interrupts (`watch_interrupts.sh`)

```bash
./watch_interrupts.sh
# live:
watch -n1 cat /proc/interrupts
```

Move the mouse, copy a large file or start a download and watch the counters
for the input devices, the NVMe SSD and the network card climb.

### Questions
1. Which interrupt source fires most on an idle machine? (Often the timer.)
2. Your NVMe SSD and NIC have several interrupt lines (MSI-X), one per queue.
   Why does spreading interrupts across cores help a fast device?

## Going further — measure your storage with `fio`

```bash
# sequential read, big blocks:
fio --name=seq  --rw=read     --bs=1M --size=1G
# random 4 KB read, bypassing the page cache:
fio --name=rand --rw=randread --bs=4k --size=1G --direct=1
```

Compare the IOPS `fio` reports for the random test with the ~80 you computed
for a hard disk (if you have one) and the tens of thousands for your SSD.
