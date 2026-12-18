#!/usr/bin/env python3
"""
simd_model.py - SIMD lanes and an analytical performance model.

Chapter 9, Section 9.7 (SIMD and vectorisation). Companion of simd_bench.c.

Two things a real benchmark cannot show directly:

1. FUNCTIONAL SIMULATION of the registers. For the first few loop
   iterations we compute what every lane of a 128/256/512/1024-bit register
   holds: the operands loaded from a[] and b[] (the same test data as
   simd_bench.c) and the results of the one instruction that processes all
   lanes at once. This works for any width, including widths the host CPU
   does not have (1024 bits is a hypothetical width; Arm SVE and RISC-V V
   allow vector lengths up to 2048 bits).

2. An ANALYTICAL MODEL of the run time, used when an instruction set is not
   available on this machine. It is a roofline-style estimate:

        time = max(compute time, memory time)

   compute: cycles per vector from the instruction mix (loads, stores,
            arithmetic, and for the dot product the latency of the
            loop-carried addition), plus the scalar remainder and a split
            penalty for unaligned vectors that cross cache lines;
   memory:  bytes moved / the bandwidth of the level the working set fits in.

   The assumptions (clock, cache sizes, bandwidths, latencies) are listed in
   ASSUMPTIONS and returned with every result. They describe a generic
   modern x86 core, NOT this machine. The model explains why a wider
   register does not give a proportionally higher speedup: once the data
   comes from L2, L3 or DRAM, the memory system - not the SIMD unit - sets
   the pace.
"""
from __future__ import annotations

import math
import struct

ASSUMPTIONS = {
    "clock_ghz": 3.0,
    "wide_vector_clock_factor": 0.9,   # some CPUs lower the clock for 512-bit
    "datapath_bits": 512,              # wider vectors are split into pieces
    "loads_per_cycle": 2,
    "stores_per_cycle": 1,
    "alu_ops_per_cycle": 2,
    "fp_add_latency_cycles": 4,        # dot product: one accumulator chain
    "loop_overhead_cycles": 10,        # per call (setup, branch mispredict)
    "cache_line_bytes": 64,
    "l1_bytes": 48 * 1024, "l1_bytes_per_cycle": 128,
    "l2_bytes": 1280 * 1024, "l2_bytes_per_cycle": 48,
    "l3_bytes": 24 * 1024 * 1024, "l3_bytes_per_cycle": 20,
    "dram_gb_per_s": 25.0,
}

TYPES = {"i8": (8, "int"), "i16": (16, "int"), "i32": (32, "int"),
         "i64": (64, "int"), "f32": (32, "float"), "f64": (64, "float"),
         "u8": (8, "uint")}

# name, register bits, register prefix, note
ISAS = [("scalar", 0, "", "one element per instruction"),
        ("sse", 128, "xmm", "SSE/SSE2, 128-bit"),
        ("avx", 256, "ymm", "AVX, 256-bit floating point only"),
        ("avx2", 256, "ymm", "AVX2, 256-bit integers too"),
        ("avx512", 512, "zmm", "AVX-512, 512-bit"),
        ("v1024", 1024, "v", "hypothetical 1024-bit vector (SVE/RVV-like)")]

SUFFIX = {"i8": "b", "i16": "w", "i32": "d", "i64": "q", "u8": "usb",
          "f32": "ps", "f64": "pd"}


def lanes_of(bits, elem_bits):
    return bits // elem_bits if bits else 1


def supported(isa, kernel, typ):
    """Can this kernel/type be expressed with this instruction set at all?"""
    if kernel == "dot" and typ not in ("f32", "f64"):
        return False
    if kernel == "image" and typ != "u8":
        return False
    if isa == "avx" and TYPES[typ][1] != "float":
        return False                     # AVX (1) has no 256-bit integer ops
    return True


def mnemonic(isa, kernel, typ):
    bits = dict((n, b) for n, b, _p, _d in ISAS)[isa]
    if kernel == "image":
        base = "paddusb"
    elif kernel == "dot":
        base = "mul" + SUFFIX[typ] + " + add" + SUFFIX[typ]
    elif TYPES[typ][1] == "float":
        base = "add" + SUFFIX[typ]
    else:
        base = "padd" + SUFFIX[typ]
    if isa == "scalar":
        return {"f32": "addss", "f64": "addsd"}.get(typ, "add") \
            if kernel != "dot" else ("mulss + addss" if typ == "f32"
                                     else "mulsd + addsd")
    return ("v" + base.replace(" + add", " + vadd") if bits >= 256 else base)


# ---------------------------------------------------------------------------
# Test data, identical to simd_bench.c fill()
# ---------------------------------------------------------------------------
def value(typ, i, which):
    if typ == "u8":
        return (i * 37) & 255 if which == 0 else (i * 11) & 127
    v = (i % 17) - 8 if which == 0 else (i % 13) - 6
    if typ == "f32":
        return f32(v * (0.25 if which else 0.125))
    if typ == "f64":
        return v * (0.25 if which else 0.125)
    return v


def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


def wrap(typ, x):
    bits, kind = TYPES[typ]
    if kind == "float":
        return f32(x) if typ == "f32" else x
    if kind == "uint":
        return max(0, min(255, x))                   # saturating
    m = 1 << bits
    x %= m
    return x - m if x >= m // 2 else x


def lane_trace(kernel, typ, bits, nvec=4):
    """What the registers hold during the first `nvec` vector iterations."""
    eb = TYPES[typ][0]
    L = lanes_of(bits, eb)
    steps = []
    acc = [0] * L
    for k in range(nvec):
        i0 = k * L
        a = [value(typ, i0 + j, 0) for j in range(L)]
        b = [value(typ, i0 + j, 1) for j in range(L)]
        if kernel == "dot":
            prod = [wrap(typ, x * y) for x, y in zip(a, b)]
            acc = [wrap(typ, s + p) for s, p in zip(acc, prod)]
            steps.append({"i0": i0, "a": a, "b": b, "prod": prod,
                          "acc": list(acc)})
        else:
            c = [wrap(typ, x + y) for x, y in zip(a, b)]
            steps.append({"i0": i0, "a": a, "b": b, "c": c})
    return {"bits": bits, "lanes": L, "elem_bits": eb, "steps": steps}


# ---------------------------------------------------------------------------
# The analytical performance model
# ---------------------------------------------------------------------------
def _bandwidth_cycles(ws, A):
    """Bytes per cycle of the level that holds a working set of ws bytes."""
    if ws <= A["l1_bytes"]:
        return A["l1_bytes_per_cycle"], "L1 cache"
    if ws <= A["l2_bytes"]:
        return A["l2_bytes_per_cycle"], "L2 cache"
    if ws <= A["l3_bytes"]:
        return A["l3_bytes_per_cycle"], "L3 cache"
    return A["dram_gb_per_s"] / A["clock_ghz"], "DRAM"


def model(kernel="add", typ="f32", n=65536, iters=1000, aligned=True,
          assumptions=None):
    A = dict(ASSUMPTIONS, **(assumptions or {}))
    eb, kind = TYPES[typ]
    esz = eb // 8
    loads = 2
    stores = 0 if kernel == "dot" else 1
    bytes_per_elem = (loads + stores) * esz
    ws = n * bytes_per_elem
    bpc, level = _bandwidth_cycles(ws, A)
    flops = (2 if kernel == "dot" else 1) if kind == "float" else 0
    rows = []
    base = None
    for isa, bits, _reg, note in ISAS:
        if not supported(isa, kernel, typ):
            rows.append({"isa": isa, "bits": bits, "supported": False,
                         "note": note})
            continue
        L = lanes_of(bits, eb)
        pieces = max(1, math.ceil(bits / A["datapath_bits"]))  # split uops
        vec_bytes = L * esz
        # cycles per vector iteration (throughput), whole register at once
        c_load = loads * pieces / A["loads_per_cycle"]
        c_store = stores * pieces / A["stores_per_cycle"]
        c_alu = (2 if kernel == "dot" else 1) * pieces / A["alu_ops_per_cycle"]
        per_vec = max(c_load, c_store, c_alu)
        bound = "throughput"
        if kernel == "dot":                 # the add waits for the previous one
            lat = A["fp_add_latency_cycles"] * pieces
            if lat > per_vec:
                per_vec, bound = lat, "add latency (one accumulator)"
        if kernel == "image" and isa == "scalar":
            per_vec += 1                    # compare + select per pixel
        # unaligned vectors that straddle two cache lines cost a second access
        split = 0.0
        if not aligned and bits:
            split = min(1.0, vec_bytes / A["cache_line_bytes"])
            per_vec *= 1 + 0.5 * split
        nvec, tail = divmod(n, L)
        compute = nvec * per_vec + tail * (1 if kernel != "dot" else
                                           A["fp_add_latency_cycles"]) \
            + A["loop_overhead_cycles"]
        memory = ws / bpc
        cycles = max(compute, memory)
        if memory > compute:
            bound = level + " bandwidth"
        clock = A["clock_ghz"] * (A["wide_vector_clock_factor"]
                                  if bits >= 512 else 1.0)
        t = cycles * iters / (clock * 1e9)
        if base is None:
            base = t
        elems = n * iters
        rows.append({
            "isa": isa, "bits": bits or eb, "lanes": L, "supported": True,
            "note": note, "time_s": t, "ns_per_elem": t / elems * 1e9,
            "elems_per_s": elems / t, "speedup": base / t,
            "theoretical_speedup": L,
            "gflops": elems * flops / t / 1e9 if flops else None,
            "bandwidth_gbs": elems * bytes_per_elem / t / 1e9,
            "bound": bound, "clock_ghz": clock,
            "compute_cycles": round(compute), "memory_cycles": round(memory),
            "split_fraction": round(split, 3),
        })
    return {"kernel": kernel, "type": typ, "elem_bits": eb, "n": n,
            "iters": iters, "aligned": aligned, "working_set_bytes": ws,
            "level": level, "bytes_per_elem": bytes_per_elem,
            "assumptions": A, "results": rows}


def main():
    print("SIMD analytical model (assumed generic x86 core, NOT a measurement)\n")
    for n in (4096, 1 << 20, 1 << 24):
        m = model("add", "f32", n, 10)
        print("add f32, n = %d, working set %.0f KiB -> %s" % (
            n, m["working_set_bytes"] / 1024, m["level"]))
        for r in m["results"]:
            if r["supported"]:
                print("  %-7s %3d lanes  speedup %5.2fx of %2dx   (%s)" % (
                    r["isa"], r["lanes"], r["speedup"],
                    r["theoretical_speedup"], r["bound"]))
        print()
    t = lane_trace("add", "i16", 128, 1)["steps"][0]
    print("One 128-bit paddw adds 8 lanes of 16 bits at once:")
    print("  a =", t["a"]); print("  b =", t["b"]); print("  c =", t["c"])


if __name__ == "__main__":
    main()
