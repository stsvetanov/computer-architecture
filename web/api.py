"""
api.py - HTTP-agnostic request dispatch.

Both server adapters (Flask in server.py, and the standard-library fallback)
call dispatch() so the two share exactly one implementation of the JSON API.
dispatch() never touches sockets; it takes a method, a path and a request body
and returns (status_code, content_type, body_bytes).
"""
from __future__ import annotations

import json
import math
import traceback

import experiments
import sim
import cputrace
import hdl


def _sanitize(o):
    """Make an object standards-compliant-JSON safe.

    Plain json.dumps emits NaN / Infinity / -Infinity, which are NOT valid
    JSON and make the browser's response.json() fail. Non-finite floats are
    legitimate educational values (IEEE-754), so we PRESERVE them as explicit
    string tokens ("NaN", "Infinity", "-Infinity") rather than dropping them.
    Finite numbers, ints, bools, strings and None are left unchanged.
    """
    if isinstance(o, float):
        if math.isnan(o):
            return "NaN"
        if math.isinf(o):
            return "Infinity" if o > 0 else "-Infinity"
        return o
    if isinstance(o, dict):
        return {k: _sanitize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sanitize(x) for x in o]
    return o

CHAPTER_TITLES = {
    1: "Introduction", 2: "Digital Logic", 3: "Microarchitecture",
    4: "Caches & Memory Hierarchy", 5: "ISA, Data, Stack & Heap",
    6: "Buses & Interconnects", 7: "Interrupts, I/O & Storage",
    8: "Virtual Memory", 9: "Parallel Architectures",
    10: "Parallel Programming", 11: "Performance", 12: "Hardware Security",
    13: "RISC-V",
}


def _json(obj, status=200):
    # allow_nan=False is a guard: after _sanitize nothing non-finite remains,
    # so any residual would surface as a caught 500 rather than invalid JSON.
    body = json.dumps(_sanitize(obj), allow_nan=False).encode("utf-8")
    return status, "application/json; charset=utf-8", body


def _run_hack(program):
    """Run a preset Hack program in GHDL and convert the trace to snapshots."""
    if program not in ("tb_add", "tb_sum"):
        return {"ok": False, "error": "unknown Hack program (use tb_add/tb_sum)"}
    res, data = experiments._run_vhdl(experiments.CH3_DIR,
                                      experiments.CH3_SOURCES, program)
    if not data:
        return {"ok": False,
                "error": "GHDL produced no trace (is ghdl installed?)",
                "log": (res["stdout"] + res["stderr"])[:4000]}
    trace = cputrace.build_cpu_trace(data)
    steps = []
    prev = {}
    for s in trace["steps"]:
        regs = {"PC": s["pc"], "A": s["A"], "D": s["D"], "ALUout": s["alu_out"]}
        changed = [k for k in regs if prev.get(k) != regs[k]]
        prev = dict(regs)
        memview = {"RAM[%s]" % k: v for k, v in (s.get("mem") or {}).items()}
        note = ("write %s -> RAM[%s]" % (s["outM"], s["addressM"])
                if s["writeM"] else "")
        steps.append({
            "i": s["cycle"], "kind": "instr", "pc": s["pc"], "line": None,
            "text": s["asm"], "regs": regs, "changed": changed, "flags": None,
            "stack": None, "mem": memview, "touched": None, "console": "",
            "halted": False, "note": note,
            "extra": {"control": {"is_c": s["is_c"], "load_a": s["load_a"],
                                  "load_d": s["load_d"], "writeM": s["writeM"],
                                  "jump": s["jump"]},
                      "bits": s["instruction"]},
        })
    if steps:
        steps[-1]["halted"] = True
    return {"ok": True, "arch": "hack", "steps": steps,
            "truncated": trace.get("truncated", False)}


def dispatch(method, path, body_bytes):
    """Handle an /api/... request. Returns (status, content_type, body)."""
    try:
        if path == "/api/experiments" and method == "GET":
            exps = experiments.public_list()
            chapters = sorted({e["chapter"] for e in exps})
            return _json({
                "chapters": [{"num": c, "title": CHAPTER_TITLES.get(c, "")}
                             for c in chapters],
                "experiments": exps,
            })

        if path.startswith("/api/run/") and method == "POST":
            exp_id = path[len("/api/run/"):]
            exp = experiments.BY_ID.get(exp_id)
            if exp is None:
                return _json({"ok": False, "error": "unknown experiment"}, 404)
            params = {}
            if body_bytes:
                try:
                    params = json.loads(body_bytes.decode("utf-8"))
                except ValueError:
                    return _json({"ok": False, "error": "invalid JSON body"}, 400)
            if not isinstance(params, dict):
                return _json({"ok": False, "error": "body must be an object"}, 400)
            try:
                result = experiments.run_experiment(exp, params)
            except experiments.ParamError as e:
                return _json({"ok": False, "error": str(e)}, 400)
            return _json(result)

        # ---- source code an experiment declares (read-only, whitelisted) ----
        if path.startswith("/api/code/") and method == "GET":
            files = experiments.source_files(path[len("/api/code/"):])
            if files is None:
                return _json({"ok": False, "error": "unknown experiment"}, 404)
            return _json({"ok": True, "files": files})

        # ---- structure of the VHDL components (diagram + source views) ----
        if path == "/api/hdl" and method == "GET":
            return _json(hdl.design())

        # ---- multi-architecture processor simulator ----
        if path == "/api/arch/list" and method == "GET":
            return _json({"architectures": [
                {"id": a.id, "name": a.name, "tagline": a.tagline,
                 "kind": a.kind, "chapters": a.chapters,
                 "supports_micro": a.supports_micro}
                for a in sim.all_architectures()]})

        if path.startswith("/api/arch/") and path.endswith("/run") \
                and method == "POST":
            aid = path[len("/api/arch/"):-len("/run")]
            a = sim.get(aid)
            if a is None:
                return _json({"ok": False, "error": "unknown architecture"}, 404)
            body = {}
            if body_bytes:
                try:
                    body = json.loads(body_bytes.decode("utf-8"))
                except ValueError:
                    return _json({"ok": False, "error": "invalid JSON body"}, 400)
            if not isinstance(body, dict):
                return _json({"ok": False, "error": "body must be an object"}, 400)
            source = str(body.get("source", ""))
            stdin = str(body.get("stdin", ""))
            if len(source) > 20000:
                return _json({"ok": False,
                              "error": "program too long (max 20000 chars)"}, 400)
            if len(stdin) > 4000:
                return _json({"ok": False, "error": "input too long"}, 400)
            ms = body.get("max_steps")
            ms = int(ms) if isinstance(ms, (int, float)) else None
            if a.kind == "vhdl":
                return _json(_run_hack(source))
            return _json(a.run(source, max_steps=ms, stdin=stdin))

        if path.startswith("/api/arch/") and method == "GET":
            a = sim.get(path[len("/api/arch/"):])
            if a is None:
                return _json({"ok": False, "error": "unknown architecture"}, 404)
            return _json(a.metadata())

        return _json({"ok": False, "error": "not found"}, 404)

    except Exception as e:                       # never leak a stack to HTTP
        traceback.print_exc()
        return _json({"ok": False, "error": "internal error: %s" % e}, 500)
