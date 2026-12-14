#!/usr/bin/env bash
#
# vulns.sh - what microarchitectural vulnerabilities does your CPU have, and
# how is each one mitigated?
#
# Chapter 12, Sections 12.3-12.4. The Linux kernel reports, for every known
# transient-execution vulnerability (Meltdown, Spectre, MDS, ...), whether
# your CPU is affected and which mitigation is active. Reading these is the
# single most useful defensive habit this chapter teaches. Linux only.

dir=/sys/devices/system/cpu/vulnerabilities
if [ ! -d "$dir" ]; then
    echo "$dir not present (needs a recent Linux kernel)."
    exit 1
fi

echo "CPU vulnerability status (from $dir):"
echo
for f in "$dir"/*; do
    name=$(basename "$f")
    status=$(cat "$f")
    printf "  %-22s : %s\n" "$name" "$status"
done

echo
echo "How to read this:"
echo "  'Not affected'  - your hardware does not have this flaw."
echo "  'Mitigation: X' - a software/microcode workaround X is active."
echo "  'Vulnerable'    - no mitigation (update your microcode/kernel)."
echo
echo "Exercise: pick two entries, look up what the vulnerability was"
echo "(e.g. 'spectre_v2', 'meltdown') and explain the mitigation in one line."
