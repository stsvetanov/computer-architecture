#!/usr/bin/env bash
#
# aslr.sh - see Address Space Layout Randomisation at work.
#
# Chapter 12, Section 12.2. ASLR places the stack, heap and shared libraries
# at a different random address every time a program runs, so an attacker
# cannot know where to jump. This script prints the stack and libc addresses
# of two runs and shows they differ - then disables ASLR to show them become
# fixed. Linux only.

echo "ASLR status (0=off, 1=partial, 2=full):"
cat /proc/sys/kernel/randomize_va_space 2>/dev/null
echo

addr_lines() {
    # Print the stack region and the libc mapping of a short-lived process.
    cat /proc/self/maps | grep -E "\[stack\]|libc" | head -3
}

echo "=== Run 1: stack and libc addresses ==="
addr_lines
echo
echo "=== Run 2: same program, addresses should DIFFER (ASLR) ==="
addr_lines
echo

echo "=== With ASLR disabled, the addresses are FIXED ==="
if command -v setarch >/dev/null 2>&1; then
    echo "run A:"; setarch "$(uname -m)" -R cat /proc/self/maps | \
        grep -E "\[stack\]|libc" | head -1
    echo "run B:"; setarch "$(uname -m)" -R cat /proc/self/maps | \
        grep -E "\[stack\]|libc" | head -1
    echo "(these two should be identical)"
else
    echo "setarch not available; try: sudo sysctl kernel.randomize_va_space=0"
fi

echo
echo "ASLR makes 'return to a known address' attacks unreliable: the attacker"
echo "would have to guess the random offset. Combined with W^X and the stack"
echo "canary (stack_overflow.c), it raises the bar for memory-corruption bugs."
