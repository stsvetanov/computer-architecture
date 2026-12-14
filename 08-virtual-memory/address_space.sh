#!/usr/bin/env bash
#
# address_space.sh - look at a real process's virtual address space.
#
# Chapter 8, Section 8.7.2. Linux exposes the memory map of any process under
# /proc. This script shows the page size and the regions of its OWN shell
# process: code, heap, stack, shared libraries, each with permissions.
#
# Linux only. On Windows use Sysinternals VMMap under WSL's limitations.

echo "=== Page size ==="
getconf PAGESIZE
echo

echo "=== Memory map of this shell (/proc/self/maps) ==="
echo "perm   region"
# Columns: address-range perms offset dev inode pathname
awk '{
    # Classify the region by its pathname/permissions.
    path = $6;
    perm = $2;
    if (path == "") path = "[anonymous]";
    printf "%-5s  %s\n", perm, path;
}' /proc/self/maps | uniq -c | awk '{printf "  x%-3s %-5s %s\n", $1, $2, $3}' \
    | head -30

echo
echo "Key things to notice:"
echo "  * r-xp regions are code (executable, not writable)."
echo "  * rw-p regions are data/heap/stack (writable, not executable)."
echo "  * No region is both writable AND executable (this is W^X)."
echo

echo "=== Page-table and huge-page memory (/proc/meminfo) ==="
grep -E "PageTables|AnonHugePages|Hugepagesize" /proc/meminfo 2>/dev/null
echo
echo "=== Transparent huge page policy ==="
cat /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null || \
    echo "  (not available)"

echo
echo "Try also:"
echo "  cat /proc/self/maps        # full map, with addresses"
echo "  /usr/bin/time -v ./page_faults   # counts major/minor page faults"
