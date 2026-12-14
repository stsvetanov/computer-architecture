#!/usr/bin/env bash
#
# cpu_info.sh - report the things about your processor that matter for the
# rest of this book: how many cores, how big the caches are, and which SIMD
# instruction sets it supports.
#
# Chapter 1, "Try It Yourself": find out what processor you have. You will
# meet all of these numbers again in later chapters (caches in Chapter 4,
# SIMD in Chapters 1 and 9, cores in Chapters 9 and 10).
#
# Usage:  ./cpu_info.sh
#
# Linux only. On Windows use CPU-Z; on macOS use "About This Mac" or
#   sysctl -a | grep machdep.cpu

echo "=== Model and cores ==="
if command -v lscpu >/dev/null 2>&1; then
    lscpu | grep -E "Model name|Socket|Core|Thread|CPU\(s\)|MHz|NUMA node\(s\)" || true
else
    echo "lscpu not found; falling back to /proc/cpuinfo"
    grep -E "model name|siblings|cpu cores" /proc/cpuinfo | sort -u
fi

echo
echo "=== Cache sizes ==="
if command -v lscpu >/dev/null 2>&1; then
    lscpu --caches 2>/dev/null || lscpu | grep -E "cache"
fi
# The sysfs tree is authoritative and shows which cores share each cache.
if [ -d /sys/devices/system/cpu/cpu0/cache ]; then
    echo
    echo "From sysfs (cpu0):"
    for idx in /sys/devices/system/cpu/cpu0/cache/index*; do
        [ -d "$idx" ] || continue
        lvl=$(cat "$idx/level")
        typ=$(cat "$idx/type")
        size=$(cat "$idx/size")
        ways=$(cat "$idx/ways_of_associativity" 2>/dev/null || echo "?")
        line=$(cat "$idx/coherency_line_size" 2>/dev/null || echo "?")
        printf "  L%s %-12s size=%-6s ways=%-3s line=%s bytes\n" \
               "$lvl" "$typ" "$size" "$ways" "$line"
    done
fi

echo
echo "=== SIMD / ISA extensions ==="
# Pull a few interesting flags out of the long list in /proc/cpuinfo.
flags=$(grep -m1 -E "^flags|^Features" /proc/cpuinfo | cut -d: -f2)
for f in sse2 sse4_1 sse4_2 avx avx2 avx512f fma asimd sve; do
    if echo "$flags" | grep -qw "$f"; then
        echo "  present: $f"
    fi
done
echo
echo "Record the number of cores, the L1/L2/L3 sizes and the widest SIMD"
echo "extension. You will use them in Chapters 4, 9 and 11."
