#!/usr/bin/env bash
#
# watch_interrupts.sh - see interrupts happening on your machine.
#
# Chapter 7, "Try It Yourself". /proc/interrupts counts how many times each
# interrupt source has fired on each CPU core. Run this, then move the mouse,
# copy a big file, or start a download, and watch which counters grow.
#
# Linux only.

if [ ! -r /proc/interrupts ]; then
    echo "/proc/interrupts not readable (Linux only)."
    exit 1
fi

echo "=== Top interrupt sources right now (/proc/interrupts) ==="
echo "IRQ   total        device"
# Sum the per-CPU columns and show the busiest sources.
awk 'NR>1 {
        sum=0;
        for (i=2; i<=NF; i++) if ($i ~ /^[0-9]+$/) sum+=$i; else break;
        # the device description is the trailing non-numeric fields
        desc="";
        for (j=i; j<=NF; j++) desc=desc" "$j;
        printf "%-5s %-12d%s\n", $1, sum, desc;
     }' /proc/interrupts | sort -k2 -nr | head -15

echo
echo "=== Deferred work (/proc/softirqs), totals per type ==="
if [ -r /proc/softirqs ]; then
    awk 'NR>1 {sum=0; for(i=2;i<=NF;i++) sum+=$i; printf "  %-10s %d\n",$1,sum}' \
        /proc/softirqs
fi

echo
echo "Try, in another terminal:"
echo "    watch -n1 cat /proc/interrupts"
echo "then move the mouse / copy a large file / start a download and see which"
echo "counters climb. Look for the per-queue interrupts of the NVMe SSD and"
echo "the network card (MSI-X)."
