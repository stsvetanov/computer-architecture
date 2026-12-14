"""
api.py - HTTP-agnostic request dispatch.

Both server adapters (Flask in server.py, and the standard-library fallback)
call dispatch() so the two share exactly one implementation of the JSON API.
dispatch() never touches sockets; it takes a method, a path and a request body
and returns (status_code, content_type, body_bytes).
"""
from __future__ import annotations

import json
import traceback

import experiments

CHAPTER_TITLES = {
    1: "Introduction", 2: "Digital Logic", 3: "Microarchitecture",
    4: "Caches & Memory Hierarchy", 5: "ISA, Data, Stack & Heap",
    6: "Buses & Interconnects", 7: "Interrupts, I/O & Storage",
    8: "Virtual Memory", 9: "Parallel Architectures",
    10: "Parallel Programming", 11: "Performance", 12: "Hardware Security",
    13: "RISC-V",
}


def _json(obj, status=200):
    body = json.dumps(obj).encode("utf-8")
    return status, "application/json; charset=utf-8", body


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

        return _json({"ok": False, "error": "not found"}, 404)

    except Exception as e:                       # never leak a stack to HTTP
        traceback.print_exc()
        return _json({"ok": False, "error": "internal error: %s" % e}, 500)
