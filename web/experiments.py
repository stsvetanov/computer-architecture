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
    # ---- Chapter 9 ----
    {
        "id": "ch9_amdahl", "chapter": 9, "kind": "json",
        "title": "Amdahl's law (model)",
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
        "id": "ch9_topology", "chapter": 9, "kind": "json",
        "title": "Interconnect topologies (model)",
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
        "references": ["Textbook Chapter 9."]},
    "ch9_topology": {
        "objectives": ["Compare interconnect topologies by degree, diameter, "
                       "bisection width and link count."],
        "background": "A network's diameter bounds worst-case latency; bisection "
                      "width bounds global bandwidth; degree and links measure "
                      "cost.",
        "observe": "The hypercube keeps both degree and diameter small (log n); "
                   "the mesh grows as sqrt(n).",
        "interpret": "Exact graph metrics (a model, not a measurement).",
        "references": ["Textbook Chapter 9."]},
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
            "params": [{k: v for k, v in spec.items()}
                       for spec in e.get("params", [])],
        })
    return out
