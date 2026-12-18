"""
reuse.py - thin wrappers that call the EXISTING chapter programs.

The whole point of the web layer is not to re-implement the experiments but to
present them. This module imports the Python modules that already live in the
chapter folders and calls their functions, returning JSON-able dicts for the
browser. If a module needs a chapter folder on sys.path, we add it here.

Each wrapper notes whether its result is a real computation/simulation or an
illustrative model, so the front end can label it honestly.
"""
from __future__ import annotations

import io
import os
import struct
import sys
from contextlib import redirect_stdout

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_CHAPTER_DIRS = {
    "cache_sim": "04-caches-memory-hierarchy",
    "pagetable": "08-virtual-memory",
    "amdahl":    "09-parallel-architectures",
    "topology":  "09-parallel-architectures",
    "simd_model": "09-parallel-architectures",
    "simt":      "09-parallel-architectures",
    "wormhole":  "09-parallel-architectures",
    "hpc_htc":   "09-parallel-architectures",
    "mesi":      "09-parallel-architectures",
    "roofline":  "11-performance",
    "decode":    "13-riscv",
}

_cache = {}


def _load(mod_name):
    """Import a chapter module, adding its folder to sys.path first."""
    if mod_name in _cache:
        return _cache[mod_name]
    folder = os.path.join(REPO_ROOT, _CHAPTER_DIRS[mod_name])
    if folder not in sys.path:
        sys.path.insert(0, folder)
    mod = __import__(mod_name)
    _cache[mod_name] = mod
    return mod


# --------------------------------------------------------------------------
# Chapter 4 - cache simulator (REAL simulation via cache_sim.Cache)
# --------------------------------------------------------------------------
def cache_simulate(size, line, ways, pattern, n):
    cs = _load("cache_sim")
    cache = cs.Cache(size, line, ways)
    base = 0x100000
    addrs = []
    if pattern == "sequential":            # every 4-byte word in order
        addrs = [base + i * 4 for i in range(n)]
    elif pattern == "stride-line":         # one access per cache line
        addrs = [base + i * line for i in range(n)]
    elif pattern == "loop":                # small set, repeated (temporal)
        setsz = max(1, n // 8)
        addrs = [base + (i % setsz) * 4 for i in range(n)]
    elif pattern == "random":              # pseudo-random within a window
        window = n * 4
        seed = 1
        for _ in range(n):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            addrs.append(base + (seed % window // 4) * 4)
    else:
        addrs = [base + i * 4 for i in range(n)]

    accesses = []
    for a in addrs:
        tag, index, offset, _ = cache.split(a)
        res = cache.access(a)
        if len(accesses) < 256:            # cap per-access detail for payload
            accesses.append({"addr": a, "tag": tag, "index": index,
                             "offset": offset, "result": res})

    return {
        "real": True,
        "params": {"size": size, "line": line, "ways": ways,
                   "sets": cache.num_sets, "offset_bits": cache.offset_bits,
                   "index_bits": cache.index_bits},
        "stats": cache.stats,
        "accesses": accesses,
        "total": len(addrs),
    }


def decode_address(addr, size, line, ways):
    cs = _load("cache_sim")
    cache = cs.Cache(size, line, ways)
    tag, index, offset, block = cache.split(addr)
    tag_bits = 64 - cache.offset_bits - cache.index_bits
    return {
        "real": True, "addr": addr,
        "offset_bits": cache.offset_bits, "index_bits": cache.index_bits,
        "tag_bits": tag_bits, "offset": offset, "index": index, "tag": tag,
        "block": block, "sets": cache.num_sets, "lines": cache.num_lines,
    }


# --------------------------------------------------------------------------
# Chapter 8 - address translation (reuses pagetable.split_* decomposition)
# --------------------------------------------------------------------------
def translate(vaddr, scheme, frame):
    pt = _load("pagetable")
    if scheme == "two-level":
        d, t, off = pt.split_two_level(vaddr)
        pa = (frame << pt.PAGE_BITS) | off
        fields = [{"name": "dir index", "bits": 10, "value": d},
                  {"name": "table index", "bits": 10, "value": t},
                  {"name": "offset", "bits": pt.PAGE_BITS, "value": off}]
    else:
        vpn, off = pt.split_single(vaddr)
        pa = (frame << pt.PAGE_BITS) | off
        fields = [{"name": "VPN", "bits": 32 - pt.PAGE_BITS, "value": vpn},
                  {"name": "offset", "bits": pt.PAGE_BITS, "value": off}]
    return {"real": True, "model": True, "vaddr": vaddr, "scheme": scheme,
            "page_bits": pt.PAGE_BITS, "page_size": pt.PAGE_SIZE,
            "fields": fields, "frame": frame, "paddr": pa}


# --------------------------------------------------------------------------
# Chapter 9 - Amdahl's law and interconnect topologies (reuses the modules)
# --------------------------------------------------------------------------
def amdahl_curve(p, nmax):
    am = _load("amdahl")
    ns = [n for n in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024) if n <= nmax]
    points = [{"n": n, "speedup": round(am.speedup(p, n), 4)} for n in ns]
    ceiling = None if p >= 1.0 else round(1.0 / (1.0 - p), 3)
    return {"real": True, "model": True, "p": p, "points": points,
            "ceiling": ceiling}


def topology_metrics(n):
    tp = _load("topology")
    builders = [("line", tp.line), ("ring", tp.ring), ("star", tp.star),
                ("2-D mesh", tp.mesh2d), ("2-D torus", tp.torus2d),
                ("hypercube", tp.hypercube),
                ("fully connected", tp.fully_connected)]
    rows = []
    for name, fn in builders:
        m = fn(n)
        if m is None:
            continue
        rows.append({"topology": name, "degree": str(m["degree"]),
                     "diameter": str(m["diameter"]),
                     "bisection": str(m["bisection"]),
                     "links": str(m["links"])})
    return {"real": True, "model": True, "n": n, "rows": rows}


# --------------------------------------------------------------------------
# Chapter 9 - parallel architecture models (simd_model.py, simt.py,
# wormhole.py, hpc_htc.py, mesi.py). Each returns its own data structure;
# the evidence type (simulation / analytical model) is stated by the
# experiment registry and shown by the browser.
# --------------------------------------------------------------------------
def simd_model(kernel, typ, n, iters, aligned):
    sm = _load("simd_model")
    out = sm.model(kernel, typ, n, iters, aligned)
    eb = sm.TYPES[typ][0]
    out["lanes"] = {str(b): sm.lane_trace(kernel, typ, b, 4)
                    for b in (0, 128, 256, 512, 1024)}
    out["mnemonics"] = {isa: sm.mnemonic(isa, kernel, typ)
                        for isa, _b, _r, _d in sm.ISAS
                        if sm.supported(isa, kernel, typ)}
    out["registers"] = {str(b): r for _i, b, r, _d in sm.ISAS}
    out["elem_bits"] = eb
    return out


def simt_simulate(p):
    return _load("simt").simulate(
        kernel=p["kernel"], rows=p["rows"], cols=p["cols"],
        block_x=p["block_x"], block_y=p["block_y"], grid_x=p["grid_x"],
        grid_y=p["grid_y"], warp_size=p["warp_size"], lanes=p["lanes"],
        sms=p["sms"], max_blocks=p["max_blocks"],
        mem_latency=p["mem_latency"], split=p["split"])


def wormhole_simulate(p):
    return _load("wormhole").simulate(
        w=p["w"], h=p["h"], pattern=p["pattern"], src=p["src"], dst=p["dst"],
        npackets=p["npackets"], length=p["length"], buf=p["buf"],
        vcs=p["vcs"], routing=p["routing"], vc_policy=p["vc_policy"],
        rate=p["rate"], max_cycles=p["max_cycles"], seed=p["seed"])


def hpc_htc_compare(p):
    return _load("hpc_htc").compare(
        nodes=p["nodes"], work=p["work"], steps=p["steps"], comm=p["comm"],
        comm_pattern=p["comm_pattern"], serial_pct=p["serial_pct"],
        imbalance_pct=p["imbalance_pct"], njobs=p["njobs"],
        var_pct=p["var_pct"], policy=p["policy"], dispatch=p["dispatch"],
        arrival=p["arrival"], seed=p["seed"])


def mesi_run(scenario, ops, ncores, lines, rounds):
    me = _load("mesi")
    if scenario == "custom":
        out = me.run(me.parse_ops(ops, ncores), ncores, lines)
        out.update(scenario="custom", title="Your operations",
                   explain="Operations entered by you (P<core> R|W|I <addr> "
                           "[value]; I = increment = read + write).")
        return out
    return me.scenario(scenario, ncores, lines, rounds)


def mesi_false_sharing_pair(ncores, rounds):
    """The same increments with packed and with padded counters."""
    me = _load("mesi")
    return {"packed": me.scenario("false-sharing", ncores, 4, rounds),
            "padded": me.scenario("false-sharing-padded", ncores, 4, rounds)}


# --------------------------------------------------------------------------
# Chapter 11 - roofline model (reuses roofline.attainable)
# --------------------------------------------------------------------------
def roofline_data(peak, bw):
    rf = _load("roofline")
    rf.PEAK_GFLOPS = float(peak)
    rf.BANDWIDTH_GBPS = float(bw)
    intensities = [0.0625, 0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128]
    points = [{"intensity": I, "attainable": round(rf.attainable(I), 3)}
              for I in intensities]
    kernels = []
    for name, I in [("dot product", 0.125), ("SAXPY", 0.0833),
                    ("matmul naive", 0.125), ("matmul blocked", 42.667)]:
        a = rf.attainable(I)
        bound = "compute" if bw * I >= peak else "memory"
        kernels.append({"name": name, "intensity": I,
                        "attainable": round(a, 2), "bound": bound})
    return {"real": True, "model": True, "peak": peak, "bw": bw,
            "ridge": round(rf.ridge_point(), 3), "points": points,
            "kernels": kernels}


# --------------------------------------------------------------------------
# Chapter 13 - RISC-V decode (reuses decode.decode and decode.bits)
# --------------------------------------------------------------------------
def riscv_decode(word):
    dc = _load("decode")
    f = io.StringIO()
    with redirect_stdout(f):          # decode.decode() also prints; suppress it
        asm = dc.decode(word)
    fields = {
        "opcode": dc.bits(word, 6, 0), "rd": dc.bits(word, 11, 7),
        "funct3": dc.bits(word, 14, 12), "rs1": dc.bits(word, 19, 15),
        "rs2": dc.bits(word, 24, 20), "funct7": dc.bits(word, 31, 25),
    }
    return {"real": True, "word": word, "asm": asm, "fields": fields,
            "binary": format(word, "032b")}


# --------------------------------------------------------------------------
# Chapter 5 - data representation (exact, via struct; no illustrative fudge)
# --------------------------------------------------------------------------
def datarep(value, width):
    mask = (1 << width) - 1
    u = value & mask
    signed = u - (1 << width) if (u >> (width - 1)) & 1 else u
    nbytes = width // 8
    le = [(u >> (8 * i)) & 0xFF for i in range(nbytes)]        # little-endian
    be = list(reversed(le))                                    # big-endian
    out = {
        "real": True, "value": value, "width": width,
        "unsigned": u, "signed": signed,
        "binary": format(u, "0{}b".format(width)),
        "hex": format(u, "0{}X".format(width // 4)),
        "little_endian": ["%02x" % b for b in le],
        "big_endian": ["%02x" % b for b in be],
    }
    if width == 32:
        # Two distinct meanings of "this integer as a float", shown together:
        #  (a) reinterpret the 32 raw bits as an IEEE-754 float (bit-cast), and
        #  (b) convert the integer VALUE numerically to the nearest float.
        bitcast_f = struct.unpack("<f", struct.pack("<I", u))[0]
        out["float_bitcast"] = _float32_info(u, bitcast_f)

        numeric_f = struct.unpack("<f", struct.pack("<f", float(signed)))[0]
        numeric_bits = struct.unpack("<I", struct.pack("<f", numeric_f))[0]
        info = _float32_info(numeric_bits, numeric_f)
        info["source_int"] = signed
        info["rounded"] = (float(signed) != numeric_f)
        out["float_numeric"] = info
    return out


def _fmt_float(f):
    """Format a float for display, including the non-finite special values."""
    import math
    if math.isnan(f):
        return "NaN"
    if math.isinf(f):
        return "+Infinity" if f > 0 else "-Infinity"
    return repr(f)


def _float32_info(ubits, fval):
    """Decode a 32-bit pattern as IEEE-754 single precision, with class."""
    ubits &= 0xFFFFFFFF
    bits = format(ubits, "032b")
    sign, exp_s, frac_s = bits[0], bits[1:9], bits[9:]
    exp_field = int(exp_s, 2)
    frac_field = int(frac_s, 2)
    if exp_field == 0xFF:
        cls = "infinity" if frac_field == 0 else "NaN"
        exp_value = None
    elif exp_field == 0:
        cls = "negative zero" if (frac_field == 0 and sign == "1") else (
            "zero" if frac_field == 0 else "subnormal")
        exp_value = (1 - 127) if frac_field else None     # subnormals use 2^-126
    else:
        cls = "normal"
        exp_value = exp_field - 127
    return {
        "sign": sign, "exponent": exp_s, "fraction": frac_s,
        "exp_field": exp_field, "frac_field": frac_field,
        "exp_value": exp_value, "class": cls,
        "hex": format(ubits, "08X"),
        "value": _fmt_float(fval),      # a string, so NaN/Inf stay valid JSON
        "negative": sign == "1",
    }
