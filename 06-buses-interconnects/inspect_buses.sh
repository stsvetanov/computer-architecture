#!/usr/bin/env bash
#
# inspect_buses.sh - look at the buses in your own machine.
#
# Chapter 6, "Try It Yourself". Shows the PCI Express tree, each link's speed
# and width, and the USB tree. Compare the link speeds you see here with the
# theoretical numbers from bus_bandwidth.py.
#
# Linux only. Some details need root (run with sudo to see link capabilities).

echo "=== PCI Express tree (lspci -tv) ==="
if command -v lspci >/dev/null 2>&1; then
    lspci -tv 2>/dev/null | head -40
    echo
    echo "=== Link speed/width of each PCIe device ==="
    echo "(needs sudo to show LnkCap/LnkSta; otherwise may be blank)"
    lspci -vv 2>/dev/null | grep -E "^[0-9a-f]|LnkCap:|LnkSta:" | \
        grep -A2 -E "VGA|NVMe|Ethernet|Network" | \
        grep -E "LnkCap:|LnkSta:|VGA|NVMe|Ethernet|Network" || \
        echo "  (run: sudo lspci -vv | grep -E 'LnkCap|LnkSta')"
else
    echo "  lspci not found (install pciutils). On Windows use Device Manager"
    echo "  -> View -> Devices by connection."
fi

echo
echo "=== USB tree (lsusb -t) ==="
if command -v lsusb >/dev/null 2>&1; then
    lsusb -t 2>/dev/null
    echo
    echo "Device list:"
    lsusb 2>/dev/null | head -20
else
    echo "  lsusb not found (install usbutils)."
fi

echo
echo "Now compare: for your GPU or NVMe SSD, read off 'Speed' and 'Width'"
echo "(e.g. 16GT/s x4 = PCIe 4.0 x4) and check the bandwidth against"
echo "  python3 bus_bandwidth.py"
