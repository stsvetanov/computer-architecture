"""
experiments.py - the whitelist of experiments the web interface can run.

Everything the browser can trigger is defined here. There is no way to run an
arbitrary command: each experiment names a fixed program (or a reuse.py
function), declares its parameters with types and ranges, and the dispatcher
validates every parameter before building a fixed argv list for runner.py.

Experiment kinds:
  vcd   - run a GHDL testbench, return the parsed waveform + simulation log
  cpu   - like vcd, plus a step-by-step CPU trace (cputrace.py)
  proc  - build and run a real program, return its (parsed) text output
  json  - call a reuse.py wrapper (existing chapter code) and return data
  client- rendered entirely in the browser (no backend call)
"""
from __future__ import annotations

import os
import tempfile
import shutil

import runner
import vcd as vcd_mod
import cputrace
import reuse
import osmodels

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- VHDL source lists (mirror the chapter Makefiles) ----------------------
CH2_DIR = "02-digital-logic/vhdl"
CH2_SOURCES = ["hack_types.vhd", "gates.vhd", "mux.vhd", "adders.vhd",
               "alu.vhd", "sequential.vhd", "memory.vhd",
               "tb_gates.vhd", "tb_mux.vhd", "tb_adders.vhd",
               "tb_alu.vhd", "tb_sequential.vhd", "tb_memory.vhd"]
CH2_TBS = ["tb_gates", "tb_mux", "tb_adders", "tb_alu",
           "tb_sequential", "tb_memory"]

CH3_DIR = "03-microarchitecture/vhdl"
_CH2_PREFIXED = ["../../02-digital-logic/vhdl/" + s
                 for s in CH2_SOURCES if not s.startswith("tb_")]
CH3_SOURCES = _CH2_PREFIXED + ["cpu.vhd", "programs_pkg.vhd",
                               "computer.vhd", "tb_computer.vhd"]
CH3_TBS = ["tb_add", "tb_sum"]


# ===========================================================================
# Parameter validation
# ===========================================================================
class ParamError(ValueError):
    pass


def validate(params, specs):
    """Validate a dict of raw params against the experiment's specs.

    Returns a cleaned dict; raises ParamError on any invalid value.
    """
    clean = {}
    for spec in specs:
        name = spec["name"]
        raw = params.get(name, spec.get("default"))
        typ = spec["type"]
        try:
            if typ == "int":
                v = int(raw)
            elif typ == "float":
                v = float(raw)
            elif typ == "hex":
                v = int(str(raw), 16) if isinstance(raw, str) else int(raw)
            elif typ == "bool":
                v = str(raw).lower() in ("1", "true", "yes", "on")
            elif typ == "enum":
                v = str(raw)
                if v not in spec["choices"]:
                    raise ParamError("%s must be one of %s" %
                                     (name, spec["choices"]))
            else:
                v = str(raw)
        except (TypeError, ValueError):
            raise ParamError("invalid value for %s: %r" % (name, raw))

        if typ in ("int", "float", "hex"):
            if "min" in spec and v < spec["min"]:
                raise ParamError("%s must be >= %s" % (name, spec["min"]))
            if "max" in spec and v > spec["max"]:
                raise ParamError("%s must be <= %s" % (name, spec["max"]))
        clean[name] = v
    return clean


# ===========================================================================
# Runners for each kind
# ===========================================================================
def _run_vhdl(vhdl_dir, sources, tb, stop="1ms", timeout=60):
    cwd = os.path.join(REPO_ROOT, vhdl_dir)
    workdir = tempfile.mkdtemp(prefix="ghdl_")
    vcd_path = os.path.join(workdir, "out.vcd")
    try:
        analyze = ["ghdl", "-a", "--std=08", "--workdir=" + workdir] + sources
        simulate = ["ghdl", "--elab-run", "--std=08", "--workdir=" + workdir,
                    tb, "--vcd=" + vcd_path, "--ieee-asserts=disable-at-0",
                    "--stop-time=" + stop]
        res = runner.run_sequence([analyze, simulate], cwd=cwd,
                                  timeout=timeout, mem_mb=1024)
        data = None
        if os.path.exists(vcd_path):
            data = vcd_mod.parse_vcd(vcd_path)
        return res, data
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_experiment(exp, raw_params):
    specs = exp.get("params", [])
    params = validate(raw_params, specs)
    kind = exp["kind"]

    if kind == "vcd":
        tb = params["tb"]
        res, data = _run_vhdl(exp["dir"], exp["sources"], tb)
        if data is None and res["ok"]:
            res["ok"] = False
            res["stderr"] += "\n(no VCD produced)"
        return {"ok": res["ok"], "timed_out": res["timed_out"],
                "log": (res["stdout"] + "\n" + res["stderr"]).strip(),
                "duration": res["duration"], "vcd": data, "tb": tb}

    if kind == "cpu":
        tb = params["tb"]
        res, data = _run_vhdl(exp["dir"], exp["sources"], tb)
        trace = cputrace.build_cpu_trace(data) if data else {"steps": []}
        return {"ok": res["ok"], "timed_out": res["timed_out"],
                "log": (res["stdout"] + "\n" + res["stderr"]).strip(),
                "duration": res["duration"], "trace": trace, "vcd": data,
                "tb": tb}

    if kind == "proc":
        return exp["handler"](params)

    if kind == "json":
        # A handler may reject a valid-individually but invalid-together
        # parameter combination (e.g. a cache size that is not a multiple of
        # line x ways). Surface that as a clean 400, not a 500.
        try:
            return {"ok": True, "data": exp["handler"](params)}
        except (ValueError, KeyError) as e:
            raise ParamError(str(e))

    if kind == "client":
        return {"ok": True, "data": {}}

    return {"ok": False, "error": "unknown experiment kind"}


# ===========================================================================
# proc handlers (real programs)
# ===========================================================================
def _matmul(params):
    n, bs = params["n"], params["block"]
    build = ["make", "-C", "11-performance", "matmul"]
    r1 = runner.run(build, cwd=REPO_ROOT, timeout=60)
    if not r1["ok"]:
        return {"ok": False, "log": r1["stdout"] + r1["stderr"]}
    r2 = runner.run([os.path.join(REPO_ROOT, "11-performance", "matmul"),
                     str(n), str(bs)], cwd=REPO_ROOT, timeout=120, mem_mb=2048)
    rows = []
    for line in r2["stdout"].splitlines():
        for key in ("ijk", "ikj", "blocked", "bs ="):
            if key in line and "GFLOP/s" in line:
                rows.append(line.strip())
                break
    return {"ok": r2["ok"], "timed_out": r2["timed_out"],
            "log": r2["stdout"], "rows": rows, "real": True,
            "duration": round(r1["duration"] + r2["duration"], 3)}


CH9_DIR = "09-parallel-architectures"


def _build_ch9(target):
    """Build one Chapter 9 program; returns (ok, log)."""
    r = runner.run(["make", "-C", CH9_DIR, target], cwd=REPO_ROOT, timeout=90)
    return r["ok"], (r["stdout"] + r["stderr"]).strip()


def _run_json(argv, timeout, mem_mb=1024):
    """Run a Chapter 9 program that prints one JSON object."""
    import json
    r = runner.run(argv, cwd=os.path.join(REPO_ROOT, CH9_DIR),
                   timeout=timeout, mem_mb=mem_mb)
    data = None
    if r["ok"]:
        try:
            data = json.loads(r["stdout"])
        except ValueError:
            r["ok"] = False
    return r, data


def _simd(params):
    """Scalar vs SIMD: real measurements where the CPU allows, plus the model."""
    kernel, typ = params["kernel"], params["type"]
    if kernel == "image":
        typ = "u8"
    elif kernel == "dot" and typ not in ("f32", "f64"):
        raise ParamError("the dot product is defined for f32 and f64; choose "
                         "one of those types")
    elif kernel == "add" and typ == "u8":
        raise ParamError("u8 is the pixel type of the image kernel; use i8 "
                         "for an 8-bit addition")
    n, iters = params["n"], params["iters"]
    if n * iters > 2_000_000_000:
        raise ParamError("n x iterations must be at most 2e9 (keeps a run "
                         "under a few seconds)")
    aligned = params["alignment"] == "aligned"
    model = reuse.simd_model(kernel, typ, n, iters, aligned)
    out = {"mode": params["mode"], "kernel": kernel, "type": typ,
           "model": model, "measured": None, "detect": None, "warning": None}
    log = ""
    if params["mode"] == "measure":
        ok, log = _build_ch9("simd_bench")
        exe = os.path.join(REPO_ROOT, CH9_DIR, "simd_bench")
        if ok:
            _r, out["detect"] = _run_json([exe, "--detect", "--json"], 10)
            isa = "all" if params["isa"] == "all" else "scalar," + params["isa"]
            argv = [exe, "--kernel", kernel, "--type", typ, "--n", str(n),
                    "--iters", str(iters), "--isa", isa, "--json"]
            if not aligned:
                argv.append("--unaligned")
            r, out["measured"] = _run_json(argv, 120, mem_mb=2048)
            log += "\n$ " + " ".join(argv[1:]) + "\n" + r["stdout"] + r["stderr"]
            if out["measured"] is None:
                out["warning"] = ("The benchmark did not complete (see the "
                                  "log); showing the model only.")
        else:
            out["warning"] = ("simd_bench could not be built here (is a C "
                              "compiler installed?); showing the simulation "
                              "and the analytical model only.")
    return {"ok": True, "data": out, "log": log.strip()}


# A seed for which random traffic with mixed XY/YX routing deadlocks within
# the first few dozen cycles (checked by web/tests/test_parallel.py).
RANDOM_DEADLOCK_SEED = 8


def _simt(p):
    """Validate the combinations of SIMT parameters, then simulate."""
    if p["kernel"] == "matmul" and max(p["rows"], p["cols"]) > 16:
        raise ValueError("matrix multiplication: at most 16 x 16 (each thread "
                         "loops over a whole row)")
    if p["block_x"] * p["block_y"] > 1024:
        raise ValueError("a thread block has at most 1024 threads")
    if p["lanes"] > p["warp_size"]:
        raise ValueError("lanes per SM cannot exceed the warp size in this "
                         "model (one warp instruction at a time)")
    return reuse.simt_simulate(p)


FS_LAYOUTS = ["packed,padded,aligned", "packed,padded,aligned,local,shared",
              "packed,padded", "packed,shared"]


def _false_sharing(params):
    """Real multithreaded measurement + the simulated coherence traffic."""
    t, iters = params["threads"], params["iters"]
    if t * iters > 1_000_000_000:
        raise ParamError("threads x iterations must be at most 1e9")
    sim = reuse.mesi_false_sharing_pair(min(4, max(2, t)), params["rounds"])
    out = {"measured": None, "simulated": sim, "warning": None}
    ok, log = _build_ch9("false_sharing")
    if ok:
        argv = [os.path.join(REPO_ROOT, CH9_DIR, "false_sharing"), "-t", str(t),
                "-i", str(iters), "-l", params["layouts"],
                "-a", params["affinity"], "--json"]
        if params["perf"]:
            argv.append("--perf")
        r, out["measured"] = _run_json(argv, 120)
        log += "\n$ false_sharing " + " ".join(argv[1:]) + "\n" + \
            r["stdout"] + r["stderr"]
        if out["measured"] is None:
            out["warning"] = "The benchmark did not complete (see the log)."
    else:
        out["warning"] = ("false_sharing could not be built here (is a C "
                          "compiler with pthreads installed?); showing the "
                          "simulated coherence traffic only.")
    return {"ok": True, "data": out, "log": log.strip()}


# ===========================================================================
# The registry
# ===========================================================================
EXPERIMENTS = [
    # ---- Chapter 2 ----
    {
        "id": "ch2_waveform", "chapter": 2, "kind": "vcd", "hdl": True,
        "title": "Digital-logic waveforms (GHDL)",
        "dir": CH2_DIR, "sources": CH2_SOURCES,
        "description": "Run a Chapter 2 VHDL testbench in GHDL and view the "
                       "resulting waveform in the browser - the headless "
                       "alternative to GTKWave. Each testbench self-checks "
                       "with assertions; the log shows the result.",
        "params": [{"name": "tb", "type": "enum", "choices": CH2_TBS,
                    "default": "tb_alu", "label": "Testbench"}],
        "questions": [
            "In tb_alu, set the radix to hex and read x, y and result for each "
            "operation. Which control bits (zx,nx,zy,ny,f,no) produce x-y?",
            "In tb_adders, watch the carry ripple: which inputs make it travel "
            "the furthest?",
            "In tb_sequential, confirm the D flip-flop only changes on the "
            "rising clock edge.",
        ],
    },
    {
        "id": "ch2_logic", "chapter": 2, "kind": "client",
        "title": "Interactive gates, mux and ALU (model)",
        "description": "A client-side logic model: toggle inputs and control "
                       "bits and watch gates, a multiplexer and the Hack ALU "
                       "respond, with live truth tables. Illustrative model "
                       "(the real hardware is the VHDL above and gates.c).",
        "params": [], "questions": [
            "Build XOR from the NAND truth table shown. How many NANDs does "
            "the circuit in gates.vhd use?",
            "Set the ALU control bits to compute 0, 1, -1 and D-A.",
        ],
    },
    # ---- Chapter 3 ----
    {
        "id": "ch3_cpu", "chapter": 3, "kind": "cpu", "hdl": True,
        "title": "Hack CPU step-by-step (real trace)",
        "dir": CH3_DIR, "sources": CH3_SOURCES,
        "description": "Run a real program on the Hack CPU in GHDL and step "
                       "through the recorded trace cycle by cycle: program "
                       "counter, instruction (disassembled), A/D registers, "
                       "ALU output, control signals and memory writes.",
        "params": [{"name": "tb", "type": "enum", "choices": CH3_TBS,
                    "default": "tb_sum", "label": "Program"}],
        "questions": [
            "Step through tb_sum. At which cycle does the JGE finally jump to "
            "the end, and what is the counter i (RAM[1]) then?",
            "Watch RAM[0] receive the partial sums 1, 3, 6, 10, 15.",
            "For tb_add, confirm the three computations @2;D=A, D=D+A, M=D.",
        ],
    },
    {
        "id": "ch3_waveform", "chapter": 3, "kind": "vcd", "hdl": True,
        "title": "CPU waveforms (GHDL)",
        "dir": CH3_DIR, "sources": CH3_SOURCES,
        "description": "The same CPU programs as raw waveforms: inspect pc, "
                       "the instruction, the A and D registers and the write "
                       "bus signal by signal.",
        "params": [{"name": "tb", "type": "enum", "choices": CH3_TBS,
                    "default": "tb_sum", "label": "Program"}],
        "questions": [
            "Select pc and set the radix to decimal; watch it jump back to 4 "
            "at the end of each loop iteration.",
        ],
    },
    # ---- Chapter 4 ----
    {
        "id": "ch4_cache", "chapter": 4, "kind": "json",
        "title": "Cache simulator (real simulation)",
        "handler": lambda p: reuse.cache_simulate(
            p["size"], p["line"], p["ways"], p["pattern"], p["n"]),
        "description": "Run the Chapter 4 set-associative LRU cache simulator "
                       "(cache_sim.py) over a chosen access pattern and see "
                       "hits, misses and the three-Cs breakdown, plus the "
                       "tag/index/offset of each access.",
        "params": [
            {"name": "size", "type": "int", "default": 2048, "min": 64,
             "max": 1 << 20, "label": "Cache size (bytes)"},
            {"name": "line", "type": "int", "default": 64, "min": 8,
             "max": 4096, "label": "Line size (bytes)"},
            {"name": "ways", "type": "int", "default": 4, "min": 1, "max": 64,
             "label": "Associativity (ways)"},
            {"name": "pattern", "type": "enum",
             "choices": ["sequential", "stride-line", "loop", "random"],
             "default": "sequential", "label": "Access pattern"},
            {"name": "n", "type": "int", "default": 256, "min": 1, "max": 20000,
             "label": "Number of accesses"},
        ],
        "questions": [
            "With 'sequential', why is the hit rate (line/4 - 1)/(line/4)?",
            "Switch to 'stride-line': why does every access miss?",
            "Shrink the cache below the 'loop' working set - watch capacity "
            "misses appear.",
        ],
    },
    # ---- Chapter 5 ----
    {
        "id": "ch5_datarep", "chapter": 5, "kind": "json",
        "title": "Data representation (exact)",
        "handler": lambda p: reuse.datarep(p["value"], int(p["width"])),
        "description": "Show a number's exact binary, hexadecimal, two's-"
                       "complement and little-/big-endian bytes, and (for "
                       "32-bit) its IEEE-754 float TWO ways: reinterpreting the "
                       "raw bits (bit-cast) and converting the value numerically.",
        "params": [
            {"name": "value", "type": "int", "default": -5,
             "min": -(1 << 31), "max": (1 << 31) - 1, "label": "Integer value"},
            {"name": "width", "type": "enum", "choices": ["8", "16", "32"],
             "default": "32", "label": "Width (bits)"},
        ],
        "questions": [
            "Enter -5 at width 32: why is the bit-cast a NaN while the numeric "
            "conversion is -5.0? (Look at the exponent field.)",
            "Enter -2147483648 (INT_MIN): the bit-cast is negative zero. What "
            "bit pattern is -0.0, and how does it differ from +0.0?",
            "Enter 2147483647 (INT_MAX): why does the numeric conversion round? "
            "What is the largest exactly representable 32-bit integer in float?",
            "Try 2143289344 (NaN), 2139095040 (+Inf) and -8388608 (-Inf) and "
            "read the classification. Try 1 for a subnormal.",
        ],
    },
    # ---- Chapter 8 ----
    {
        "id": "ch8_translate", "chapter": 8, "kind": "json",
        "title": "Virtual address translation (model)",
        "handler": lambda p: reuse.translate(p["vaddr"], p["scheme"],
                                             p["frame"]),
        "description": "Split a virtual address into page number and offset "
                       "(single-level) or directory/table/offset (two-level), "
                       "and form the physical address from a chosen frame. "
                       "Uses the Chapter 8 decomposition (pagetable.py).",
        "params": [
            {"name": "vaddr", "type": "hex", "default": "0x00001ABC",
             "min": 0, "max": (1 << 32) - 1, "label": "Virtual address (hex)"},
            {"name": "scheme", "type": "enum", "choices": ["single", "two-level"],
             "default": "single", "label": "Page-table scheme"},
            {"name": "frame", "type": "int", "default": 0x55, "min": 0,
             "max": (1 << 20) - 1, "label": "Physical frame number"},
        ],
        "questions": [
            "For 4 KB pages, how many bits are the offset? Change the address "
            "within the same page - which field stays constant?",
            "Switch to two-level: how is the 20-bit page number split?",
        ],
    },
    # ---- Chapter 9 (ordered by textbook section) ----
    {
        "id": "ch9_amdahl", "chapter": 9, "kind": "json",
        "title": "Amdahl's law (model)",
        "evidence": ["analytical"],
        "code": [CH9_DIR + "/amdahl.py"],
        "handler": lambda p: reuse.amdahl_curve(p["p"], p["nmax"]),
        "description": "Plot the speedup predicted by Amdahl's law for a "
                       "parallel fraction p (amdahl.py), and show the ceiling "
                       "1/(1-p).",
        "params": [
            {"name": "p", "type": "float", "default": 0.95, "min": 0.0,
             "max": 1.0, "label": "Parallel fraction p"},
            {"name": "nmax", "type": "int", "default": 128, "min": 1,
             "max": 1024, "label": "Max processors"},
        ],
        "questions": [
            "At p=0.95, what is the ceiling? How many cores reach half of it?",
            "Why does raising p from 0.95 to 0.99 matter more than doubling "
            "the cores?",
        ],
    },
    {
        "id": "ch9_mesi", "chapter": 9, "kind": "json",
        "title": "MESI cache coherence (simulation)",
        "evidence": ["simulation"],
        "code": [CH9_DIR + "/mesi.py"],
        "player": True,
        "handler": lambda p: reuse.mesi_run(p["scenario"], p["ops"],
                                            p["ncores"], p["lines"],
                                            p["rounds"]),
        "description": "Step through the MESI snooping protocol: private caches, "
                       "a shared bus and memory. Issue reads and writes yourself "
                       "or run a scenario, and watch the line states, the bus "
                       "transactions, invalidations and ownership transfers "
                       "(mesi.py).",
        "params": [
            {"name": "scenario", "type": "enum",
             "choices": ["read-then-write", "multiple-readers",
                         "competing-writers", "true-sharing", "false-sharing",
                         "false-sharing-padded", "custom"],
             "default": "read-then-write", "label": "Scenario"},
            {"name": "ncores", "type": "int", "default": 2, "min": 2, "max": 4,
             "label": "Cores"},
            {"name": "lines", "type": "int", "default": 4, "min": 1, "max": 8,
             "label": "Lines per cache"},
            {"name": "rounds", "type": "int", "default": 3, "min": 1, "max": 10,
             "label": "Rounds (sharing scenarios)"},
            {"name": "ops", "type": "str",
             "default": "P0 R 0x00; P1 R 0x00; P1 W 0x00 1; P0 R 0x00",
             "label": "Operations (custom)", "wide": True},
        ],
        "presets": [
            {"label": "Textbook exercise 7", "params": {"scenario": "read-then-write", "ncores": 2}},
            {"label": "Multiple readers", "params": {"scenario": "multiple-readers", "ncores": 4}},
            {"label": "Competing writers", "params": {"scenario": "competing-writers", "ncores": 2}},
            {"label": "True sharing", "params": {"scenario": "true-sharing", "ncores": 2}},
            {"label": "False sharing", "params": {"scenario": "false-sharing", "ncores": 2}},
            {"label": "Padded (no false sharing)", "params": {"scenario": "false-sharing-padded", "ncores": 2}},
        ],
        "questions": [
            "Run 'read-then-write' and compare every step with the answer to "
            "textbook exercise 7. Why does the first read end in E, not S?",
            "In 'multiple-readers' with 4 cores, how many bus transactions do "
            "four reads cost? Which cache supplies the data?",
            "Why can a core write a line in E without any bus transaction, "
            "but not a line in S?",
            "Compare 'true-sharing' and 'false-sharing': the bus traffic is the "
            "same. What is different about the final memory contents?",
            "Shrink the caches to 1 line and read two different lines from one "
            "core. When is a write-back needed?",
        ],
    },
    {
        "id": "ch9_false_sharing", "chapter": 9, "kind": "proc",
        "title": "False sharing (real benchmark)",
        "evidence": ["measured", "simulation"],
        "code": [CH9_DIR + "/false_sharing.c"],
        "player": True,
        "handler": _false_sharing,
        "description": "Compile and run false_sharing.c: every thread "
                       "increments its own counter, with the counters packed "
                       "into one cache line, padded or aligned to separate "
                       "lines, counted locally, or truly shared. The times are "
                       "REAL measurements on this machine; the animation below "
                       "them is a SIMULATION of the coherence traffic "
                       "(mesi.py).",
        "params": [
            {"name": "threads", "type": "int", "default": 4, "min": 1,
             "max": 64, "label": "Threads"},
            {"name": "iters", "type": "int", "default": 20000000, "min": 1000,
             "max": 200000000, "label": "Increments per thread"},
            {"name": "layouts", "type": "enum", "choices": FS_LAYOUTS,
             "default": FS_LAYOUTS[1], "label": "Data layouts"},
            {"name": "affinity", "type": "enum",
             "choices": ["none", "compact", "spread"], "default": "none",
             "label": "Thread affinity (Linux)"},
            {"name": "perf", "type": "bool", "default": False,
             "label": "Hardware counters (perf)"},
            {"name": "rounds", "type": "int", "default": 3, "min": 1, "max": 8,
             "label": "Simulated increments per core"},
        ],
        "questions": [
            "The threads never touch each other's counters. Why is 'packed' "
            "still slower? Explain it with 64-byte lines and the MESI states "
            "in the animation.",
            "How much padding is needed, and why is 'aligned' (alignas(64)) "
            "as fast as 'padded'?",
            "Run with 1 thread, then 2, 4 and 8. How does the packed time "
            "change, and how does the padded time change?",
            "'shared' uses one atomic counter (true sharing). Why is it even "
            "slower than 'packed', and why is its result still correct?",
            "Why is false sharing a performance problem and not a correctness "
            "problem (textbook exercise 8)?",
            "Try the affinity options. Does placing the threads on "
            "neighbouring or distant CPUs change the packed time?",
        ],
    },
    {
        "id": "ch9_simd", "chapter": 9, "kind": "proc",
        "title": "SIMD: scalar vs SSE/AVX/AVX-512 (real benchmark)",
        "evidence": ["measured", "analytical", "simulation"],
        "code": [CH9_DIR + "/simd_bench.c", CH9_DIR + "/simd_model.py"],
        "player": True,
        "handler": _simd,
        "description": "Compile and run simd_bench.c, which implements each "
                       "kernel with scalar code and with SSE, AVX, AVX2 and "
                       "AVX-512 intrinsics, detects the CPU's instruction sets "
                       "and measures time, throughput, GFLOP/s and bandwidth. "
                       "Instruction sets the CPU lacks are SIMULATED with an "
                       "analytical model; the register view shows every lane.",
        "params": [
            {"name": "mode", "type": "enum", "choices": ["measure", "simulate"],
             "default": "measure", "label": "Mode"},
            {"name": "kernel", "type": "enum", "choices": ["add", "dot", "image"],
             "default": "add", "label": "Kernel"},
            {"name": "type", "type": "enum",
             "choices": ["f32", "f64", "i8", "i16", "i32", "i64", "u8"],
             "default": "f32", "label": "Element type"},
            {"name": "isa", "type": "enum",
             "choices": ["all", "sse", "avx", "avx2", "avx512"],
             "default": "all", "label": "Instruction set (width)"},
            {"name": "n", "type": "int", "default": 16384, "min": 1,
             "max": 1 << 24, "label": "Elements"},
            {"name": "iters", "type": "int", "default": 5000, "min": 1,
             "max": 1000000, "label": "Iterations"},
            {"name": "alignment", "type": "enum",
             "choices": ["aligned", "unaligned"], "default": "aligned",
             "label": "Memory alignment"},
        ],
        "presets": [
            {"label": "In L1 cache (f32)", "params": {"kernel": "add", "type": "f32", "n": 4096, "iters": 20000}},
            {"label": "From DRAM (f32)", "params": {"kernel": "add", "type": "f32", "n": 16777216, "iters": 10}},
            {"label": "8-bit lanes", "params": {"kernel": "add", "type": "i8", "n": 16384, "iters": 20000}},
            {"label": "Image (u8, saturating)", "params": {"kernel": "image", "type": "u8", "n": 65536, "iters": 5000}},
            {"label": "Dot product (f64)", "params": {"kernel": "dot", "type": "f64", "n": 16384, "iters": 5000}},
            {"label": "Simulate AVX-512 & 1024-bit", "params": {"mode": "simulate", "kernel": "add", "type": "f32", "n": 4096, "iters": 20000}},
        ],
        "questions": [
            "With 'In L1 cache', how close to the number of lanes does each "
            "instruction set get? With 'From DRAM'? Explain the difference "
            "with the bandwidth column.",
            "AVX and AVX2 are both 256 bits wide. Why is there no AVX row for "
            "integer types?",
            "Compare i8 with i64 at the same number of elements. Why does the "
            "8-bit version gain more from SIMD?",
            "Switch to unaligned memory. Which instruction sets suffer most, "
            "and why (think of 64-byte cache lines)?",
            "The scalar dot product is limited by the latency of the "
            "floating-point addition. How could several accumulators (Chapter "
            "3, ILP) speed up both the scalar and the SIMD version?",
            "Why must the scalar reference be compiled with "
            "-fno-tree-vectorize? Run `make check-scalar`.",
            "One AVX-512 FMA unit per cycle: how many double-precision FLOPs "
            "per cycle is that? Compare with Section 9.7.1.",
        ],
    },
    {
        "id": "ch9_simt", "chapter": 9, "kind": "json",
        "title": "GPU SIMT execution (simulation)",
        "evidence": ["simulation", "illustration"],
        "code": [CH9_DIR + "/simt.py", CH9_DIR + "/cuda/simt_demo.cu"],
        "player": True,
        "handler": lambda p: _simt(p),
        "description": "A hardware-independent model of how a GPU runs a "
                       "kernel: the grid of thread blocks is scheduled onto "
                       "streaming multiprocessors, blocks are split into "
                       "warps, and each warp instruction is executed by the "
                       "SM's lanes for all its threads at once. Watch which "
                       "thread computes which matrix element or pixel, and "
                       "how bounds checks and divergent branches idle lanes "
                       "(simt.py).",
        "params": [
            {"name": "kernel", "type": "enum",
             "choices": ["matadd", "matmul", "image", "branch"],
             "default": "matadd", "label": "Kernel"},
            {"name": "rows", "type": "int", "default": 12, "min": 1, "max": 64,
             "label": "Data rows"},
            {"name": "cols", "type": "int", "default": 20, "min": 1, "max": 64,
             "label": "Data columns"},
            {"name": "block_x", "type": "int", "default": 8, "min": 1,
             "max": 64, "label": "Block dim x"},
            {"name": "block_y", "type": "int", "default": 4, "min": 1,
             "max": 32, "label": "Block dim y"},
            {"name": "grid_x", "type": "int", "default": 0, "min": 0, "max": 64,
             "label": "Grid dim x (0 = auto)"},
            {"name": "grid_y", "type": "int", "default": 0, "min": 0, "max": 64,
             "label": "Grid dim y (0 = auto)"},
            {"name": "warp_size", "type": "int", "default": 8, "min": 2,
             "max": 64, "label": "Warp size"},
            {"name": "lanes", "type": "int", "default": 8, "min": 1, "max": 64,
             "label": "Lanes per SM"},
            {"name": "sms", "type": "int", "default": 2, "min": 1, "max": 16,
             "label": "SMs"},
            {"name": "max_blocks", "type": "int", "default": 2, "min": 1,
             "max": 8, "label": "Resident blocks per SM"},
            {"name": "mem_latency", "type": "int", "default": 4, "min": 0,
             "max": 50, "label": "Memory latency (cycles)"},
            {"name": "split", "type": "int", "default": 2, "min": 0, "max": 64,
             "label": "Then-lanes per warp (branch)"},
        ],
        "presets": [
            {"label": "Matrix addition", "params": {"kernel": "matadd", "rows": 12, "cols": 20, "block_x": 8, "block_y": 4, "grid_x": 0, "grid_y": 0, "warp_size": 8, "lanes": 8, "sms": 2}},
            {"label": "Matrix multiplication", "params": {"kernel": "matmul", "rows": 8, "cols": 8, "block_x": 4, "block_y": 4, "grid_x": 0, "grid_y": 0, "warp_size": 8, "lanes": 4, "sms": 2}},
            {"label": "Image (data-dependent branch)", "params": {"kernel": "image", "rows": 16, "cols": 24, "block_x": 8, "block_y": 4, "grid_x": 0, "grid_y": 0, "warp_size": 8, "lanes": 8, "sms": 3}},
            {"label": "Divergence (textbook ex. 11)", "params": {"kernel": "branch", "cols": 64, "block_x": 32, "warp_size": 32, "lanes": 32, "sms": 1, "split": 8}},
            {"label": "Latency hiding: 1 SM", "params": {"kernel": "matadd", "rows": 16, "cols": 16, "block_x": 8, "block_y": 4, "grid_x": 0, "grid_y": 0, "warp_size": 8, "lanes": 8, "sms": 1, "max_blocks": 4, "mem_latency": 12}},
        ],
        "questions": [
            "With 'Matrix addition', which block, warp and lane computes "
            "element (row 5, col 17)? Hover over it to check.",
            "Why does a 12 x 20 matrix with 8 x 4 blocks need idle threads? "
            "How many lane-slots are lost at the edges?",
            "Textbook exercise 11: 8 of 32 threads take the then-branch. Run "
            "the divergence preset and confirm the 50% efficiency of the branch.",
            "In the image kernel, which warps diverge and which do not? Relate "
            "it to the bright disc in the picture.",
            "Increase the memory latency on one SM with 1 and then 4 resident "
            "blocks. Why does having more warps hide the latency?",
            "Set the warp size to 32 and the lanes to 8. How many cycles does "
            "one warp instruction take, and why?",
            "Explain the difference between CPU SIMD (one thread, a wide "
            "register) and GPU SIMT (many threads, one instruction).",
        ],
    },
    {
        "id": "ch9_hpc_htc", "chapter": 9, "kind": "json",
        "title": "HPC vs HTC on one cluster (model)",
        "evidence": ["analytical"],
        "code": [CH9_DIR + "/hpc_htc.py"],
        "player": True,
        "handler": lambda p: reuse.hpc_htc_compare(p),
        "description": "The same pool of nodes runs two workload models: HPC "
                       "(all nodes cooperate on one distributed matrix "
                       "computation, with communication and barriers) and HTC "
                       "(independent image-processing jobs from a queue). "
                       "Compare makespan, throughput, utilisation, "
                       "communication overhead and scalability (hpc_htc.py).",
        "params": [
            {"name": "nodes", "type": "int", "default": 8, "min": 1, "max": 32,
             "label": "Nodes"},
            {"name": "work", "type": "float", "default": 960.0, "min": 10.0,
             "max": 100000.0, "label": "Total work (time units)"},
            {"name": "steps", "type": "int", "default": 8, "min": 1, "max": 50,
             "label": "HPC iterations"},
            {"name": "comm", "type": "float", "default": 2.0, "min": 0.0,
             "max": 200.0, "label": "HPC comm. cost per step"},
            {"name": "comm_pattern", "type": "enum",
             "choices": ["halo+allreduce", "halo", "allreduce"],
             "default": "halo+allreduce", "label": "HPC communication"},
            {"name": "serial_pct", "type": "float", "default": 5.0, "min": 0.0,
             "max": 90.0, "label": "HPC serial part (%)"},
            {"name": "imbalance_pct", "type": "float", "default": 10.0,
             "min": 0.0, "max": 90.0, "label": "HPC load imbalance (%)"},
            {"name": "njobs", "type": "int", "default": 48, "min": 1,
             "max": 400, "label": "HTC jobs"},
            {"name": "var_pct", "type": "float", "default": 50.0, "min": 0.0,
             "max": 100.0, "label": "HTC duration variation (%)"},
            {"name": "policy", "type": "enum", "choices": ["fifo", "sjf", "ljf"],
             "default": "fifo", "label": "HTC scheduling"},
            {"name": "dispatch", "type": "float", "default": 0.5, "min": 0.0,
             "max": 50.0, "label": "HTC dispatch overhead"},
            {"name": "arrival", "type": "float", "default": 0.0, "min": 0.0,
             "max": 100.0, "label": "HTC arrival interval (0 = batch)"},
            {"name": "seed", "type": "int", "default": 1, "min": 0,
             "max": 100000, "label": "Random seed"},
        ],
        "presets": [
            {"label": "Default comparison", "params": {"nodes": 8, "comm": 2, "steps": 8, "njobs": 48, "var_pct": 50, "policy": "fifo"}},
            {"label": "Communication-heavy HPC", "params": {"nodes": 16, "comm": 8, "steps": 20}},
            {"label": "Few long HTC jobs", "params": {"nodes": 8, "njobs": 10, "var_pct": 90, "policy": "fifo"}},
            {"label": "Longest job first", "params": {"nodes": 8, "njobs": 10, "var_pct": 90, "policy": "ljf"}},
            {"label": "Jobs arriving over time", "params": {"nodes": 8, "njobs": 48, "arrival": 4}},
        ],
        "questions": [
            "With 8 nodes, which paradigm finishes the 960 time units of work "
            "first, and why? What does each one optimise?",
            "Raise the HPC communication cost. How do speedup and efficiency "
            "change, and where does the time go in the timeline?",
            "What is the barrier waiting (grey) caused by? Set the load "
            "imbalance to 0 and compare.",
            "With 'Few long HTC jobs', why does utilisation drop at the end? "
            "Does 'longest job first' help?",
            "Use the scalability chart: up to how many nodes is HPC still "
            "more than 50% efficient? When does HTC stop scaling?",
            "Give a workload that is both HPC and HTC (for example many "
            "independent MPI simulations).",
        ],
    },
    {
        "id": "ch9_topology", "chapter": 9, "kind": "json",
        "title": "Interconnect topologies (model)",
        "evidence": ["analytical"],
        "code": [CH9_DIR + "/topology.py"],
        "handler": lambda p: reuse.topology_metrics(p["n"]),
        "description": "Compare degree, diameter, bisection width and link "
                       "count of common network topologies (topology.py).",
        "params": [
            {"name": "n", "type": "int", "default": 16, "min": 2, "max": 1024,
             "label": "Number of nodes"},
        ],
        "questions": [
            "Rank the topologies by diameter at n=64. Which keeps both degree "
            "and diameter small?",
            "Why does the hypercube need n to be a power of two?",
        ],
    },
    {
        "id": "ch9_wormhole", "chapter": 9, "kind": "json",
        "title": "Wormhole switching in a 2-D mesh (simulation)",
        "evidence": ["simulation"],
        "code": [CH9_DIR + "/wormhole.py"],
        "player": True,
        "handler": lambda p: reuse.wormhole_simulate(p),
        "description": "A cycle-by-cycle simulation of wormhole switching: "
                       "packets split into head, body and tail flits cross a "
                       "mesh of routers with small virtual-channel buffers. "
                       "Watch channels being reserved and released, buffers "
                       "filling up, backpressure, head-of-line blocking and - "
                       "with a routing policy that allows cyclic channel "
                       "dependencies - deadlock (wormhole.py).",
        "params": [
            {"name": "w", "type": "int", "default": 4, "min": 2, "max": 8,
             "label": "Mesh width"},
            {"name": "h", "type": "int", "default": 4, "min": 2, "max": 8,
             "label": "Mesh height"},
            {"name": "pattern", "type": "enum",
             "choices": ["single", "uniform", "hotspot", "hol", "cycle"],
             "default": "cycle", "label": "Traffic"},
            {"name": "src", "type": "int", "default": 0, "min": 0, "max": 63,
             "label": "Source node"},
            {"name": "dst", "type": "int", "default": 15, "min": 0, "max": 63,
             "label": "Destination node"},
            {"name": "npackets", "type": "int", "default": 4, "min": 1,
             "max": 64, "label": "Packets"},
            {"name": "length", "type": "int", "default": 4, "min": 2,
             "max": 16, "label": "Packet length (flits)"},
            {"name": "buf", "type": "int", "default": 2, "min": 1, "max": 8,
             "label": "Buffer (flits per VC)"},
            {"name": "vcs", "type": "int", "default": 1, "min": 1, "max": 4,
             "label": "Virtual channels"},
            {"name": "routing", "type": "enum",
             "choices": ["xy", "yx", "xy-yx", "adaptive"], "default": "xy-yx",
             "label": "Routing"},
            {"name": "vc_policy", "type": "enum", "choices": ["any", "class"],
             "default": "any", "label": "VC allocation"},
            {"name": "rate", "type": "float", "default": 0.2, "min": 0.01,
             "max": 1.0, "label": "Injection rate (pkt/node/cycle)"},
            {"name": "max_cycles", "type": "int", "default": 400, "min": 20,
             "max": 3000, "label": "Max cycles"},
            {"name": "seed", "type": "int", "default": 1, "min": 0,
             "max": 100000, "label": "Random seed"},
        ],
        "presets": [
            {"label": "Normal delivery", "params": {"w": 4, "h": 4, "pattern": "single", "src": 0, "dst": 15, "npackets": 1, "length": 6, "buf": 2, "vcs": 1, "routing": "xy", "vc_policy": "any"}},
            {"label": "Multiple flows", "params": {"w": 4, "h": 4, "pattern": "uniform", "npackets": 10, "length": 4, "buf": 2, "vcs": 1, "routing": "xy", "vc_policy": "any", "rate": 0.15, "seed": 3}},
            {"label": "Congestion (hotspot)", "params": {"w": 4, "h": 4, "pattern": "hotspot", "dst": 5, "npackets": 12, "length": 4, "buf": 2, "vcs": 1, "routing": "xy", "vc_policy": "any", "rate": 0.5}},
            {"label": "Head-of-line blocking (1 VC)", "params": {"w": 4, "h": 3, "pattern": "hol", "length": 4, "buf": 2, "vcs": 1, "routing": "xy", "vc_policy": "any"}},
            {"label": "HOL relieved (2 VCs)", "params": {"w": 4, "h": 3, "pattern": "hol", "length": 4, "buf": 2, "vcs": 2, "routing": "xy", "vc_policy": "any"}},
            {"label": "Deadlock (mixed XY/YX)", "params": {"w": 4, "h": 4, "pattern": "cycle", "npackets": 4, "length": 4, "buf": 2, "vcs": 1, "routing": "xy-yx", "vc_policy": "any"}},
            {"label": "Avoided: XY routing", "params": {"w": 4, "h": 4, "pattern": "cycle", "npackets": 4, "length": 4, "buf": 2, "vcs": 1, "routing": "xy", "vc_policy": "any"}},
            {"label": "Avoided: VC classes", "params": {"w": 4, "h": 4, "pattern": "cycle", "npackets": 8, "length": 4, "buf": 2, "vcs": 2, "routing": "xy-yx", "vc_policy": "class"}},
            {"label": "Random traffic, cyclic routing", "params": {"w": 4, "h": 4, "pattern": "uniform", "npackets": 64, "length": 8, "buf": 2, "vcs": 1, "routing": "xy-yx", "vc_policy": "any", "rate": 0.5, "seed": RANDOM_DEADLOCK_SEED, "max_cycles": 600}},
        ],
        "questions": [
            "Normal delivery: a 6-flit packet crosses 6 hops. Count the cycles "
            "and compare with D + L - 1 (textbook exercise 13). Where do the "
            "two extra cycles come from in this model?",
            "In the hotspot scenario, which links are most used, and why do "
            "packets far from the hotspot also wait (backpressure)?",
            "Head-of-line blocking: why is packet B (to (1,1)) delayed although "
            "the link it needs is free? Why do two VCs help?",
            "Deadlock: draw the channel dependency cycle shown under the "
            "wait-for graph on the mesh. Which turns does it use?",
            "Why can XY routing never deadlock? Which turns does it forbid?",
            "With 2 VCs, why does 'class' allocation (XY packets on one VC, "
            "YX packets on the other) prevent deadlock while 'any' does not "
            "guarantee it?",
            "In the hotspot run many packets are blocked for many cycles. Why "
            "is this congestion and not deadlock?",
        ],
    },
    # ---- Chapter 11 ----
    {
        "id": "ch11_matmul", "chapter": 11, "kind": "proc",
        "title": "Matrix-multiply optimisation (real benchmark)",
        "handler": _matmul,
        "description": "Compile and run the Chapter 11 matrix-multiply "
                       "benchmark (naive ijk, loop-reordered ikj, and blocked) "
                       "and compare the measured GFLOP/s. These are REAL "
                       "measurements on this machine.",
        "params": [
            {"name": "n", "type": "int", "default": 512, "min": 64, "max": 1024,
             "label": "Matrix size N"},
            {"name": "block", "type": "int", "default": 64, "min": 8, "max": 256,
             "label": "Block size"},
        ],
        "questions": [
            "Why is ikj so much faster than ijk? Which operand has the bad "
            "stride in ijk?",
            "Which block size is fastest, and does a tile of B fit in your L1?",
        ],
    },
    {
        "id": "ch11_roofline", "chapter": 11, "kind": "json",
        "title": "Roofline model (model)",
        "handler": lambda p: reuse.roofline_data(p["peak"], p["bw"]),
        "description": "Draw the roofline (compute ceiling + bandwidth slope) "
                       "for a machine you describe, and place several kernels "
                       "on it (roofline.py).",
        "params": [
            {"name": "peak", "type": "float", "default": 100.0, "min": 1.0,
             "max": 100000.0, "label": "Peak GFLOP/s"},
            {"name": "bw", "type": "float", "default": 25.0, "min": 1.0,
             "max": 10000.0, "label": "Bandwidth GB/s"},
        ],
        "questions": [
            "What is the ridge point for your numbers?",
            "Is the dot product memory- or compute-bound on your machine?",
        ],
    },
    # ---- Chapter 13 ----
    {
        "id": "ch13_decode", "chapter": 13, "kind": "json",
        "title": "RISC-V instruction decode (real)",
        "handler": lambda p: reuse.riscv_decode(p["word"]),
        "description": "Decode a 32-bit RISC-V instruction word into its "
                       "fields and assembly, using the Chapter 13 decoder "
                       "(decode.py).",
        "params": [
            {"name": "word", "type": "hex", "default": "0x00C68633",
             "min": 0, "max": (1 << 32) - 1, "label": "Instruction word (hex)"},
        ],
        "questions": [
            "Decode 0x00C68633. Which fields are rd, rs1, rs2? Why is it "
            "R-type?",
            "Try 0x00008067 (ret). What real instruction is it?",
        ],
    },
    # ---- Chapter 3: pipeline (microarchitecture experiment) ----
    {
        "id": "ch3_pipeline", "chapter": 3, "kind": "json",
        "title": "Five-stage pipeline (model)",
        "handler": lambda p: osmodels.pipeline(p["program"], p["forwarding"]),
        "description": "Visualise a classic IF/ID/EX/MEM/WB pipeline on a short "
                       "instruction sequence. Toggle data forwarding and see how "
                       "hazards insert stalls (bubbles).",
        "params": [
            {"name": "program", "type": "enum",
             "choices": ["independent", "raw", "loaduse", "branch"],
             "default": "raw", "label": "Instruction sequence"},
            {"name": "forwarding", "type": "bool", "default": True,
             "label": "Data forwarding"},
        ],
        "questions": [
            "For the 'raw' chain, how many bubbles appear with and without "
            "forwarding?",
            "Why does 'loaduse' still stall one cycle even with forwarding?",
            "Which pipeline registers carry the forwarded value?",
        ],
    },
    # ---- Chapter 7: process states + scheduling (OS experiment) ----
    {
        "id": "ch7_procstates", "chapter": 7, "kind": "json",
        "title": "Process states & round-robin scheduling (model)",
        "handler": lambda p: osmodels.scheduler(p["quantum"]),
        "description": "Four processes alternate CPU and I/O bursts under a "
                       "round-robin scheduler. Watch the ready/running/waiting "
                       "states and the CPU timeline (Gantt chart).",
        "params": [
            {"name": "quantum", "type": "int", "default": 2, "min": 1, "max": 8,
             "label": "Time quantum"},
        ],
        "questions": [
            "Which state transitions occur when the quantum expires vs when a "
            "process starts I/O?",
            "How does a larger quantum change context switches and response "
            "time?",
            "When is the CPU idle, and why?",
        ],
    },
    # ---- Chapter 8: memory allocation (OS experiment) ----
    {
        "id": "ch8_memalloc", "chapter": 8, "kind": "json",
        "title": "Memory allocation & fragmentation (model)",
        "handler": lambda p: osmodels.mem_alloc(p["policy"]),
        "description": "Apply first-fit, best-fit or worst-fit to the same "
                       "sequence of allocate/free requests and compare the "
                       "resulting external fragmentation.",
        "params": [
            {"name": "policy", "type": "enum",
             "choices": ["first", "best", "worst"], "default": "first",
             "label": "Placement policy"},
        ],
        "questions": [
            "Which policy leaves the largest single free hole here?",
            "Define external fragmentation. Which policy tends to create many "
            "small holes?",
            "How would compaction help, and what does it cost?",
        ],
    },
    # ---- Chapter 8: demand paging (OS experiment) ----
    {
        "id": "ch8_paging", "chapter": 8, "kind": "json",
        "title": "Demand paging & page replacement (model)",
        "handler": lambda p: osmodels.paging(p["refs"], p["frames"], p["policy"]),
        "description": "Run a page reference string through a small set of "
                       "frames with FIFO, LRU or optimal (OPT) replacement and "
                       "count the page faults.",
        "params": [
            {"name": "refs", "type": "str",
             "default": "7 0 1 2 0 3 0 4 2 3 0 3 2", "label": "Reference string"},
            {"name": "frames", "type": "int", "default": 3, "min": 1, "max": 8,
             "label": "Number of frames"},
            {"name": "policy", "type": "enum", "choices": ["fifo", "lru", "opt"],
             "default": "lru", "label": "Replacement policy"},
        ],
        "questions": [
            "Order FIFO, LRU and OPT by page faults. Why is OPT a lower bound?",
            "Add a frame: do faults always decrease? (Look up Belady's "
            "anomaly for FIFO.)",
            "How does the reference string's locality affect the fault rate?",
        ],
    },
]

BY_ID = {e["id"]: e for e in EXPERIMENTS}

# Concise theoretical background shown in an expandable panel for each
# experiment (learning objectives / background / what to observe / how to
# interpret / references). Exercises are the per-experiment "questions".
_HDL_MAP = (
    "Every box in the diagram is one concurrent statement of the VHDL "
    "architecture, and every wire is a port or a signal. An instance "
    "('label : entity work.X port map (...)') is a sub-block you can open; "
    "its port map lists which wire connects to which pin. A concurrent "
    "assignment ('y <= ...') is a piece of combinational logic. A process "
    "with rising_edge(clk) is storage. The order of the statements in the "
    "file does not matter - they all run in parallel, like real hardware. "
    "Select a block or wire to see its lines highlighted in the HDL Code "
    "view.")
_WAVE_LINK = (
    "GHDL records every port and internal signal of every instance, so each "
    "wire in the diagram has its own row in the waveform. Click a wire to "
    "highlight its row; click a row to find the wire. Place the time cursor "
    "and the diagram shows each wire's value at that instant, so you can "
    "follow a change from the inputs through the internal signals to the "
    "outputs.")

_CPU_STRUCTURE = (
    "Three levels. The computer wires a ROM (the program), the CPU and a RAM "
    "(the data). The CPU is built from Chapter 2 chips: two reg16 registers "
    "(A and D), the ALU and the program counter (pc16). The only new logic "
    "is the decoder: a handful of assignments that turn instruction bits "
    "into control signals (is_c, load_a, load_d, writeM, jump, load_pc, "
    "inc_pc) and three multiplexers that steer data (a_in, alu_y, and the "
    "PC's load/increment choice). Open CPU, then ALU or a register, to go "
    "down to the Chapter 2 level.")
_CPU_PROPAGATION = (
    "Within one clock cycle everything between the registers is "
    "combinational: pc selects an instruction in the ROM; the instruction "
    "bits set the ALU function and the control signals; A selects a RAM "
    "word (inM); the ALU computes; the jump logic compares the ALU flags "
    "with the jump bits. On the next rising edge the enabled registers "
    "(A, D), the RAM and the PC store their new values together, which "
    "starts the next cycle. Reading the diagram left to right follows this "
    "flow; the wires that return to the left are the feedback paths through "
    "the registers.")

THEORY = {
    "ch2_waveform": {
        "objectives": ["Read a digital waveform: levels, edges and multi-bit buses.",
                       "Relate the ALU control bits to the operation performed.",
                       "Connect three views of one circuit: its waveform, "
                       "its block diagram and its VHDL source.",
                       "Follow the hierarchy from a chip down to NAND gates."],
        "structure": "Each chip is built from simpler chips: NAND -> NOT / "
                     "AND / OR / XOR -> multiplexers and adders -> the ALU; "
                     "a flip-flop -> registers -> the program counter and "
                     "RAM. The diagram shows one level at a time: the chip's "
                     "ports on the left (inputs) and right (outputs), its "
                     "sub-blocks, and the internal wires between them. "
                     "Double-click a sub-block to open it, and use the path "
                     "bar to go back up. The top level is the testbench, "
                     "which contains the chips under test and a stimulus "
                     "process.",
        "propagation": "Combinational chips (gates, mux, adders, ALU) have "
                       "no memory: an input change flows left to right "
                       "through the blocks and the outputs follow at once "
                       "(this simulation has no gate delays). In add16 the "
                       "carry passes through all sixteen full adders - the "
                       "longest path. Sequential chips (dff, registers, PC, "
                       "RAM) change only on the rising clock edge: the "
                       "clocked process samples its inputs at the edge and "
                       "holds the result until the next one.",
        "hdl_map": _HDL_MAP,
        "waveform_link": _WAVE_LINK,
        "background": "A waveform plots each signal's value against time. A "
                      "1-bit signal is a level (0/1); a bus is shown as a value "
                      "box (binary/decimal/hex). A testbench drives inputs and "
                      "GHDL records every signal.",
        "observe": "At each time step the ALU inputs (x, y) and control bits "
                   "determine the result bus; zr/ng flag zero and negative.",
        "interpret": "This is a real hardware (VHDL) simulation; time is in "
                     "simulated nanoseconds, not wall-clock time.",
        "references": ["Textbook Chapter 2; nand2tetris projects 1-3."]},
    "ch2_logic": {
        "objectives": ["Build intuition for gates, a multiplexer and the ALU.",
                       "Set ALU control bits to produce specific operations."],
        "background": "Boolean logic gates combine 0/1 inputs; a multiplexer "
                      "selects one input; the Hack ALU computes 18 functions of "
                      "two 16-bit inputs from six control bits.",
        "observe": "Toggling inputs/control bits immediately updates the truth "
                   "tables and the ALU output.",
        "interpret": "This is an illustrative client-side model; the real "
                     "hardware is the VHDL and gates.c.",
        "references": ["Textbook Chapter 2."]},
    "ch3_cpu": {
        "objectives": ["Trace the fetch-decode-execute cycle on a real CPU.",
                       "Follow PC, registers, ALU and control signals.",
                       "Locate each control signal in the datapath diagram "
                       "and in the VHDL that generates it."],
        "structure": _CPU_STRUCTURE,
        "propagation": _CPU_PROPAGATION,
        "hdl_map": _HDL_MAP,
        "waveform_link": _WAVE_LINK + " Stepping the CPU moves the time "
                         "cursor to just before that cycle's clock edge, so "
                         "the diagram shows the values that are about to be "
                         "stored.",
        "background": "The Hack CPU executes one instruction per clock cycle. "
                      "A-instructions load A; C-instructions compute with the "
                      "ALU, store into A/D/M and may jump.",
        "observe": "Step the cycles and watch the program counter, A/D "
                   "registers and the memory write bus build the result.",
        "interpret": "Steps here are real hardware clock cycles (VHDL), unlike "
                     "the functional simulators.",
        "references": ["Textbook Chapter 3; nand2tetris project 5."]},
    "ch3_waveform": {
        "objectives": ["Inspect the CPU's internal signals as waveforms.",
                       "Relate each waveform to a wire of the datapath and "
                       "to the VHDL statement that drives it."],
        "structure": _CPU_STRUCTURE,
        "propagation": _CPU_PROPAGATION,
        "hdl_map": _HDL_MAP,
        "waveform_link": _WAVE_LINK,
        "background": "The same program as the step view, shown as raw signals: "
                      "pc, the instruction, the A/D registers and the write bus.",
        "observe": "Select pc and watch it jump back at the end of each loop "
                   "iteration.",
        "interpret": "A hardware (VHDL) simulation.",
        "references": ["Textbook Chapter 3."]},
    "ch4_cache": {
        "objectives": ["See how hits/misses depend on geometry and access order.",
                       "Classify misses as compulsory, capacity or conflict."],
        "background": "A cache stores recently used blocks. An address splits "
                      "into tag | index | offset. Set-associative placement and "
                      "LRU replacement decide what stays. The 'three Cs' explain "
                      "why misses happen.",
        "observe": "Sequential access reuses each line (high hit rate); strided "
                   "or random access misses far more.",
        "interpret": "A real simulation of the Chapter 4 cache model (hit/miss "
                     "counts are exact, not timings).",
        "references": ["Textbook Chapter 4."]},
    "ch5_datarep": {
        "objectives": ["Convert between binary, hex, two's complement and float.",
                       "Understand endianness and IEEE-754 fields."],
        "background": "Integers use two's complement; 32-bit floats use IEEE-754 "
                      "(sign, 8-bit exponent with bias 127, 23-bit fraction). "
                      "Endianness is the byte order in memory.",
        "observe": "Negative integers are all-ones at the top; the float fields "
                   "decode to the shown value.",
        "interpret": "These conversions are exact (computed with struct).",
        "references": ["Textbook Chapter 5."]},
    "ch8_translate": {
        "objectives": ["Split a virtual address into page number and offset.",
                       "Form the physical address from a page-table entry."],
        "background": "Paging maps virtual pages to physical frames. The offset "
                      "(low bits) is unchanged; the page number indexes the page "
                      "table (one or two levels) to find the frame.",
        "observe": "Changing the address within a page keeps the frame; crossing "
                   "a page boundary changes the page number.",
        "interpret": "An exact decomposition using a chosen frame (a model of "
                     "the translation mechanism).",
        "references": ["Textbook Chapter 8."]},
    "ch9_amdahl": {
        "objectives": ["Predict speedup from the parallel fraction p.",
                       "Explain why a serial part caps the speedup."],
        "background": "Amdahl's law: S(N) = 1 / ((1-p) + p/N). As N grows the "
                      "speedup approaches the ceiling 1/(1-p).",
        "observe": "Even 95%-parallel code caps at 20x; the curve flattens as N "
                   "increases.",
        "interpret": "An analytical model (ignores communication/overhead).",
        "references": ["Textbook Section 9.1.4 (Amdahl's law and Gustafson's "
                       "law)."]},
    "ch9_mesi": {
        "objectives": [
            "Name the four MESI states and when a line is in each of them.",
            "Predict the bus transaction caused by a read or write and the "
            "state changes it causes in every cache.",
            "Explain invalidations and ownership transfers of dirty lines.",
            "Distinguish true sharing from false sharing."],
        "background": "Every core has private caches, so one memory line can "
                      "be cached several times. A cache coherence protocol "
                      "makes the cores agree on a single order of writes to "
                      "each location. In a snooping protocol every cache "
                      "watches the shared bus. MESI keeps a state per line: "
                      "Modified (only copy, dirty), Exclusive (only copy, "
                      "clean), Shared (clean, possibly in other caches) and "
                      "Invalid. A core may write only in M or E; to write a "
                      "Shared line it first broadcasts an invalidate. When "
                      "another core reads a Modified line, the owner supplies "
                      "the data and writes it back, and both copies become "
                      "Shared. The E state lets a core write data that it read "
                      "and nobody else has without any bus traffic.",
        "extra": [
            ["Bus transactions in this model",
             "BusRd (read miss), BusRdX (write miss: read with intent to "
             "modify), BusUpgr (write to a Shared line: invalidate the other "
             "copies), Flush (a cache supplies a dirty line and writes it "
             "back), MemRead (memory supplies a line) and WriteBack (eviction "
             "of a Modified line). Invalidate arrows show the copies a "
             "BusRdX/BusUpgr destroys."],
            ["Coherence versus consistency",
             "Coherence is about ONE location: all cores see its writes in "
             "the same order, and nobody keeps reading a stale copy. The "
             "memory consistency model is about the ORDER in which writes to "
             "DIFFERENT locations become visible (x86 total store order, the "
             "weaker Arm and RISC-V models; Section 9.5.4). This simulation "
             "executes one operation at a time, so it shows coherence only."],
            ["True and false sharing",
             "True sharing: cores really use the same variable, so the line "
             "must move. False sharing: cores use different variables that "
             "happen to share a line; the protocol works per line, so the "
             "line moves anyway (Section 9.5.3)."],
            ["Simplified assumptions",
             "One atomic snooping bus, no timing, fully associative LRU "
             "caches, 64-byte lines of eight 8-byte words. Real CPUs use "
             "MESIF (Intel) or MOESI (AMD) and directories for many cores."]],
        "observe": "The first reader of a line gets E; a second reader turns "
                   "both copies into S. A write to S invalidates every other "
                   "copy (BusUpgr). Reading a line another cache holds in M "
                   "forces a Flush: an ownership transfer.",
        "interpret": "A FUNCTIONAL SIMULATION: the counts of transactions, "
                     "invalidations and transfers are exact for these "
                     "operations in this model; they are not hardware "
                     "measurements.",
        "references": ["Textbook Section 9.5.2 (cache coherence, Figure 9.4), "
                       "9.5.3 (false sharing), 9.5.4 (memory consistency); "
                       "review question 7.",
                       "Hennessy & Patterson, Chapter 5."]},
    "ch9_false_sharing": {
        "objectives": [
            "Measure the cost of false sharing on a real multicore CPU.",
            "Fix it by padding or aligning per-thread data to cache lines, or "
            "by accumulating locally.",
            "Relate the measured slowdown to the coherence traffic of the "
            "MESI protocol.",
            "Distinguish measured hardware counters from simulated events."],
        "background": "Coherence works on whole cache lines, not on variables. "
                      "If two threads repeatedly write two different variables "
                      "that lie in the same 64-byte line, the line bounces "
                      "between the two cores' caches with every write, as if "
                      "the variables were shared. The fix is to keep per-"
                      "thread data in separate lines - struct { long value; "
                      "char pad[56]; } or alignas(64) - or, better, to "
                      "accumulate in a local variable and write the shared "
                      "result once.",
        "extra": [
            ["Layouts in false_sharing.c",
             "packed: counters adjacent in an array (8 per line). padded: "
             "each counter followed by 56 bytes of padding. aligned: each "
             "counter declared _Alignas(64), so the compiler starts every "
             "counter on a new line. local: each thread counts in its own "
             "stack variable and writes once. shared: all threads atomically "
             "increment one counter (true sharing)."],
            ["Measured versus simulated",
             "The times and, if enabled and permitted by the kernel, the "
             "hardware counters (perf_event_open) are MEASURED. The animation "
             "and its invalidation counts come from the MESI SIMULATION "
             "(mesi.py) of the same access pattern with up to 4 cores; real "
             "CPUs do not report invalidations directly (perf c2c estimates "
             "contended lines from sampled loads)."],
            ["True sharing, false sharing, coherence, consistency",
             "Coherence keeps every copy of one location up to date. True "
             "sharing is necessary communication: threads use the same data. "
             "False sharing is unnecessary communication caused by placing "
             "independent data in one line. Neither changes results: "
             "coherence guarantees correctness. Memory consistency (Section "
             "9.5.4) is a different question: in what order writes to "
             "different locations become visible."]],
        "observe": "packed is many times slower than padded/aligned although "
                   "every thread does the same work. In the animation every "
                   "packed write invalidates the other cores' copies; padded "
                   "lines stay in M in their owner's cache.",
        "interpret": "REAL measurements: they depend on the CPU, the number "
                     "of cores, SMT and the operating system. In a container "
                     "or WSL, hardware counters are usually unavailable; the "
                     "program reports that instead of inventing numbers.",
        "references": ["Textbook Sections 9.5.2-9.5.3 and 9.10 ('See false "
                       "sharing'); review question 8.",
                       "Linux: perf c2c record ./false_sharing; perf c2c "
                       "report."]},
    "ch9_simd": {
        "objectives": [
            "Relate register width and element size to the number of SIMD "
            "lanes.",
            "Measure scalar versus SSE, AVX, AVX2 and AVX-512 code and compare "
            "the speedup with the theoretical one.",
            "Explain why wider SIMD registers do not give proportionally "
            "higher performance.",
            "Read SIMD intrinsics and recognise the instructions they produce."],
        "background": "A SIMD instruction applies one operation to every lane "
                      "of a wide register. The x86 history runs from MMX "
                      "(64-bit) through SSE (128-bit) and AVX (256-bit) to "
                      "AVX-512 (512-bit); a single AVX-512 instruction adds "
                      "16 floats or 8 doubles. A W-bit register with B-bit "
                      "elements has W/B lanes, so the ideal speedup over "
                      "scalar code is W/B. Intrinsics such as _mm256_add_ps "
                      "are C functions that map to single instructions.",
        "extra": [
            ["Why wider is not proportionally faster",
             "1) Memory bandwidth: an addition needs 12 bytes per float; once "
             "the arrays exceed the L1/L2 cache the memory system, not the "
             "SIMD unit, sets the pace (roofline, Chapter 11). 2) Loads and "
             "stores: every vector needs two loads and a store; the number of "
             "load/store ports limits throughput. 3) Latency chains: a dot "
             "product with one accumulator waits for each addition. 4) "
             "Clock frequency: some CPUs lower the clock when 512-bit units "
             "are busy. 5) Alignment: unaligned vectors that cross a cache "
             "line need two accesses. 6) The scalar remainder, the horizontal "
             "reduction and loop overhead do not vectorise. 7) Some CPUs "
             "execute 512-bit instructions as two 256-bit halves."],
            ["How the comparison is kept fair",
             "The scalar reference is compiled with -fno-tree-vectorize and "
             "carries a no-vectorise attribute; `make check-scalar` "
             "disassembles it and fails if it finds packed instructions. All "
             "versions use the same data and their results are compared "
             "exactly. Every SIMD function is compiled for its own "
             "instruction set (__attribute__((target))) and is called only "
             "if the CPU reports that instruction set at run time."],
            ["Simulation mode and the analytical model",
             "Instruction sets the host lacks (often AVX-512, always the "
             "hypothetical 1024-bit width) are shown with an ANALYTICAL MODEL "
             "of a generic x86 core: time = max(compute, memory), with the "
             "assumptions listed under the table. The register view is a "
             "FUNCTIONAL SIMULATION that computes every lane exactly."]],
        "observe": "With data in L1 the speedup approaches the lane count for "
                   "narrow registers; from DRAM every version runs at the same "
                   "memory-bound speed. 8-bit lanes give the largest speedups; "
                   "AVX has no integer version.",
        "interpret": "Rows marked 'measured' are REAL timings on this machine "
                     "(best of three). Rows marked 'model' are analytical "
                     "estimates for an assumed CPU and are not comparable "
                     "number-for-number with the measurements - compare their "
                     "trends.",
        "references": ["Textbook Section 9.7 (SIMD and vectorisation), 9.2 "
                       "(data parallelism), 9.10 ('Check vectorisation').",
                       "Intel Intrinsics Guide; Hennessy & Patterson, Chapter "
                       "4.", "Chapter 11 (roofline model)."]},
    "ch9_simt": {
        "objectives": [
            "Describe the hierarchy GPU > SM > thread block > warp > thread "
            "and how the hierarchy maps onto data elements.",
            "Explain how blocks are scheduled onto SMs in waves and how warps "
            "are interleaved to hide memory latency.",
            "Explain divergence and inactive lanes and compute the SIMD "
            "efficiency.",
            "Contrast CPU SIMD with GPU SIMT."],
        "background": "A GPU consists of many streaming multiprocessors (SMs). "
                      "A kernel is executed by a grid of thread blocks; each "
                      "thread computes its global index from blockIdx, "
                      "blockDim and threadIdx and processes 'its' element. An "
                      "SM schedules threads in groups of 32 called warps; all "
                      "threads of a warp execute the same instruction, and if "
                      "they branch differently the paths are executed one "
                      "after another (divergence). While one warp waits for "
                      "memory the SM switches to another at no cost: fine-"
                      "grained multithreading on a massive scale.",
        "extra": [
            ["CPU SIMD versus GPU SIMT",
             "CPU SIMD: ONE thread executes an instruction on a wide register; "
             "the programmer or compiler packs data into lanes explicitly, "
             "and a branch cannot differ between lanes (masks must be "
             "programmed). GPU SIMT (single instruction, multiple threads): "
             "MANY scalar-looking threads, each with its own registers and "
             "program counter in the model; the hardware groups them into "
             "warps and runs a warp in lockstep, masking lanes automatically "
             "when threads diverge. Both share one instruction among many "
             "data elements; SIMT hides the vector width from the "
             "programmer."],
            ["Simplified architectural assumptions",
             "One warp scheduler and `lanes` execution units per SM; a warp "
             "instruction takes ceil(warp size / lanes) cycles; a memory "
             "instruction makes its warp wait 'memory latency' cycles; at "
             "most 'resident blocks' blocks per SM; both branch paths run "
             "then-first and re-converge immediately. No caches, shared "
             "memory, coalescing or register-file limits. Real GPUs have "
             "several schedulers per SM, 32-thread warps and hundreds of "
             "cycles of memory latency."],
            ["Optional: a real GPU",
             "cuda/simt_demo.cu runs a matrix addition and measures the cost "
             "of divergence on an NVIDIA GPU (make cuda; for example in "
             "Google Colab). The web laboratory needs no GPU."]],
        "observe": "Blocks receive an SM in order and run in waves. A warp's "
                   "lanes light up together for one instruction. Threads "
                   "beyond the matrix edge and threads on the other side of a "
                   "divergent branch are idle (hatched). More resident warps "
                   "fill the gaps left by memory latency.",
        "interpret": "A SIMULATION of an idealised GPU, labelled with its "
                     "assumptions. Cycle counts illustrate the mechanisms; "
                     "they are not predictions for a particular GPU.",
        "references": ["Textbook Sections 9.6.1 (SIMT), 9.8.1-9.8.2 (GPUs, "
                       "CUDA), 9.3.1 (fine-grained multithreading); review "
                       "question 11.",
                       "NVIDIA CUDA C++ Programming Guide (thread hierarchy, "
                       "SIMT architecture)."]},
    "ch9_hpc_htc": {
        "objectives": [
            "Distinguish HPC (one tightly coupled problem) from HTC (many "
            "independent jobs) on the same cluster.",
            "Identify partitioning, communication, synchronisation and data "
            "dependencies in an HPC computation.",
            "Explain job queues and dynamic resource allocation in HTC.",
            "Compare makespan, speedup, efficiency, throughput and "
            "utilisation, and how each scales with the number of nodes."],
        "background": "A multicomputer consists of nodes with their own "
                      "processors, memory and operating system connected by a "
                      "network; nodes communicate by messages. In HPC many "
                      "nodes cooperate on one tightly coupled problem; in HTC "
                      "many independent jobs are run, as in a search engine or "
                      "a render farm. HPC minimises the time to solve one "
                      "problem (strong scaling, Amdahl); HTC maximises the "
                      "jobs completed per unit of time.",
        "extra": [
            ["The HPC example",
             "A distributed matrix computation (a Jacobi iteration on a large "
             "grid): each node owns a strip of rows. Every iteration it "
             "updates its strip (compute), waits at a barrier for the "
             "slowest node (synchronisation), exchanges its boundary rows "
             "with its neighbours (halo exchange) and joins a global sum of "
             "the residual (allreduce, log2 P steps). Iteration k+1 needs the "
             "neighbours' rows from iteration k: a data dependency."],
            ["The HTC example",
             "A batch of independent image-processing jobs (or a parameter "
             "sweep). Jobs wait in a queue; whenever a node is free the "
             "scheduler dispatches the next job (FIFO, shortest job first or "
             "longest job first). No job waits for another."],
            ["They overlap",
             "A supercomputer runs many HPC jobs at once and is judged by its "
             "throughput too; an HTC sweep may consist of small parallel "
             "jobs. The distinction is about what you optimise."],
            ["Model assumptions",
             "Abstract time units. Compute work divides perfectly except for "
             "the serial part and the random load imbalance; communication "
             "cost per step is a parameter (constant for halo exchange, "
             "proportional to log2 P for the allreduce). Job durations are "
             "random around the mean with the chosen variation; the HTC batch "
             "contains exactly the same total work as the HPC problem."]],
        "observe": "HPC timelines show the rhythm compute - wait - "
                   "communicate; the communication share grows with the node "
                   "count. HTC timelines are packed with independent jobs "
                   "until the queue empties; long jobs at the end leave nodes "
                   "idle.",
        "interpret": "An ANALYTICAL (discrete-event) MODEL, not a "
                     "measurement. Use it to compare trends: where speedup "
                     "flattens, what limits utilisation.",
        "references": ["Textbook Sections 9.9.1 (message passing, HPC and "
                       "HTC), 9.1.4 (Amdahl and Gustafson), Chapter 10 (MPI)."]},
    "ch9_wormhole": {
        "objectives": [
            "Describe wormhole switching with head, body and tail flits and "
            "channel reservation.",
            "Recognise contention, backpressure and head-of-line blocking.",
            "Explain how cyclic channel dependencies cause deadlock, and read "
            "a wait-for graph.",
            "Explain deadlock avoidance by dimension-order (XY) routing and by "
            "virtual-channel classes."],
        "background": "In wormhole switching a switch starts forwarding as soon "
                      "as the header has arrived, and the packet stretches "
                      "across several switches like a worm; latency becomes "
                      "almost independent of the distance (D + L - 1 cycles "
                      "instead of D x L for store-and-forward). The head "
                      "reserves each channel; the tail releases it. Buffers "
                      "hold only a few flits, so a blocked head stops the "
                      "whole worm and its reserved channels block other "
                      "packets.",
        "extra": [
            ["Deadlock and how to avoid it",
             "A packet holds channels while waiting for the next one. If "
             "packets wait for each other in a circle, none can ever move: "
             "deadlock. It is possible exactly when the channel dependency "
             "graph (CDG: channel c1 -> c2 if a packet may hold c1 and "
             "request c2) has a cycle. XY routing goes all the way in X "
             "first, so a packet never turns from Y back into X: no cycle "
             "can close. Mixing XY and YX packets allows all eight turns. "
             "Virtual channels split one physical link into several buffers; "
             "assigning XY packets to one VC class and YX packets to another "
             "gives two separate, acyclic CDGs."],
            ["Deadlock versus congestion",
             "The simulator reports deadlock only if a set of packets is "
             "closed - every member's head waits for virtual channels owned "
             "only by members - and none of their flits can move. Congested "
             "packets (hotspot, head-of-line blocking) wait too, but the "
             "chain of waiting always ends at a packet that is moving, so "
             "they eventually proceed; they are counted as blocked cycles, "
             "not as deadlock."],
            ["Simplified router assumptions",
             "Input-buffered routers with V virtual channels of B flits per "
             "input port; a VC belongs to one packet from head to tail; one "
             "flit per link, per input port and per output port per cycle; "
             "round-robin arbitration; one cycle per hop; credit-based "
             "backpressure; the local port injects and ejects one flit per "
             "cycle. Node numbers run row by row: node = y * width + x."]],
        "observe": "Coloured links are reserved by the packet of that colour. "
                   "In the deadlock scenario four packets each hold one link "
                   "of a square and want the next one: the wait-for graph is "
                   "a cycle and nothing moves again. XY routing or VC classes "
                   "deliver the same packets.",
        "interpret": "A cycle-accurate FUNCTIONAL SIMULATION of an idealised "
                     "router. Latencies are in router cycles of this model.",
        "references": ["Textbook Section 9.9.2 (interconnection networks, "
                       "switching); review question 13.",
                       "W. J. Dally and B. Towles, Principles and Practices of "
                       "Interconnection Networks (Chapters 13-14: deadlock, "
                       "virtual channels).",
                       "W. J. Dally and C. L. Seitz, Deadlock-free message "
                       "routing in multiprocessor interconnection networks "
                       "(1987); J. Duato (1993)."]},
    "ch9_topology": {
        "objectives": ["Compare interconnect topologies by degree, diameter, "
                       "bisection width and link count."],
        "background": "A network's diameter bounds worst-case latency; bisection "
                      "width bounds global bandwidth; degree and links measure "
                      "cost.",
        "observe": "The hypercube keeps both degree and diameter small (log n); "
                   "the mesh grows as sqrt(n).",
        "interpret": "Exact graph metrics (a model, not a measurement).",
        "references": ["Textbook Section 9.9.2 (interconnection networks, "
                       "Figure 9.6)."]},
    "ch11_matmul": {
        "objectives": ["Measure how loop order and blocking affect speed.",
                       "Connect the speedups to cache behaviour."],
        "background": "Matrix multiply is memory-bound when written naively. "
                      "Reordering loops (ikj) and blocking improve locality so "
                      "more work happens per cache miss.",
        "observe": "ikj is several times faster than ijk; a good block size "
                   "keeps a tile in cache.",
        "interpret": "These are REAL measurements (GFLOP/s) on this machine; "
                     "they vary by CPU and compiler.",
        "references": ["Textbook Chapters 4 and 11."]},
    "ch11_roofline": {
        "objectives": ["Place kernels on the roofline and read their limit.",
                       "Compute the ridge point of a machine."],
        "background": "Attainable = min(peak compute, bandwidth x arithmetic "
                      "intensity). Low-intensity kernels are memory-bound; "
                      "high-intensity ones are compute-bound.",
        "observe": "The dot product sits on the bandwidth slope; a blocked "
                   "matmul reaches the compute ceiling.",
        "interpret": "A model using the peak/bandwidth you enter.",
        "references": ["Textbook Chapter 11."]},
    "ch13_decode": {
        "objectives": ["Decode a RISC-V instruction word into fields + assembly."],
        "background": "RV32I instructions are 32 bits in one of six formats. The "
                      "opcode and funct fields select the operation; register "
                      "and immediate fields are at fixed positions.",
        "observe": "The same opcode bits appear for a whole instruction class; "
                   "immediates are assembled from scattered bit ranges.",
        "interpret": "An exact decode (the Chapter 13 decoder).",
        "references": ["Textbook Chapters 5 and 13; the RISC-V ISA manual."]},
    "ch3_pipeline": {
        "objectives": ["Read a pipeline diagram (stage x cycle).",
                       "Explain data and control hazards, stalls and forwarding."],
        "background": "A 5-stage pipeline (IF, ID, EX, MEM, WB) overlaps "
                      "instructions, ideally finishing one per cycle. A "
                      "read-after-write dependency is a data hazard; forwarding "
                      "sends a result straight from one stage to another, but a "
                      "load-use hazard still needs one bubble. A branch causes a "
                      "control hazard.",
        "observe": "With forwarding the dependent chain runs without stalls; "
                   "without it, each dependency inserts bubbles.",
        "interpret": "A timing MODEL with textbook assumptions (register file "
                     "written in WB and read in ID in the same cycle). Not a "
                     "measurement.",
        "references": ["Textbook Chapter 3; Hennessy & Patterson, Appendix C."]},
    "ch7_procstates": {
        "objectives": ["Follow the ready/running/waiting process states.",
                       "See how round-robin scheduling time-slices the CPU."],
        "background": "A process is new, then ready, running, waiting (blocked "
                      "on I/O) or terminated. The scheduler dispatches a ready "
                      "process; round-robin preempts it after a time quantum. "
                      "I/O moves it to waiting until the device completes.",
        "observe": "The Gantt chart shows which process holds the CPU each tick; "
                   "the state grid shows transitions as the quantum expires or "
                   "I/O starts/completes.",
        "interpret": "An illustrative OS model (abstract time units).",
        "references": ["TeachSim Process States tutorial; textbook Chapter 7."]},
    "ch8_memalloc": {
        "objectives": ["Compare first-/best-/worst-fit placement.",
                       "Explain external fragmentation."],
        "background": "A memory allocator places each request in a free hole. "
                      "First-fit takes the first large-enough hole; best-fit the "
                      "smallest; worst-fit the largest. Freed blocks merge with "
                      "neighbours. Leftover small holes are external "
                      "fragmentation.",
        "observe": "The same requests leave different hole patterns; best-fit "
                   "often leaves one large hole, worst-fit many medium ones.",
        "interpret": "A deterministic model of the placement policies.",
        "references": ["TeachSim Memory Management tutorial; textbook Chapter 8."]},
    "ch8_paging": {
        "objectives": ["Simulate demand paging with page replacement.",
                       "Compare FIFO, LRU and optimal (OPT) page faults."],
        "background": "With demand paging, a reference to a page not in a frame "
                      "causes a page fault and, if memory is full, a replacement. "
                      "FIFO evicts the oldest page, LRU the least-recently-used, "
                      "OPT the one used farthest in the future (an unrealisable "
                      "lower bound).",
        "observe": "OPT has the fewest faults, then usually LRU, then FIFO; "
                   "adding frames usually (but not always) helps.",
        "interpret": "A model of the replacement algorithms (fault counts are "
                     "exact for the given reference string).",
        "references": ["Textbook Chapter 8; Belady's anomaly for FIFO."]},
}


def source_files(exp_id):
    """The source files an experiment displays (only those it declares)."""
    exp = BY_ID.get(exp_id)
    if exp is None:
        return None
    files = []
    for rel in exp.get("code", []):
        path = os.path.realpath(os.path.join(REPO_ROOT, rel))
        if not path.startswith(os.path.realpath(REPO_ROOT) + os.sep):
            continue                                  # never leave the repo
        try:
            with open(path, encoding="utf-8") as f:
                files.append({"path": rel, "text": f.read(200000)})
        except OSError:
            files.append({"path": rel, "text": None})
    return files


def public_list():
    """The experiment metadata the browser needs (no handlers/functions)."""
    out = []
    for e in EXPERIMENTS:
        out.append({
            "id": e["id"], "chapter": e["chapter"], "kind": e["kind"],
            "title": e["title"], "description": e["description"],
            # hdl: the experiment has linked waveform / diagram / VHDL views
            "hdl": e.get("hdl", False),
            "questions": e.get("questions", []),
            "theory": THEORY.get(e["id"], {}),
            # evidence: measured / simulation / analytical / illustration
            "evidence": e.get("evidence", []),
            "code": e.get("code", []),           # repository source files
            "presets": e.get("presets", []),
            "player": e.get("player", False),    # step/play controls
            "params": [{k: v for k, v in spec.items()}
                       for spec in e.get("params", [])],
        })
    return out
