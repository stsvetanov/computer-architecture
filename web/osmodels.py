"""
osmodels.py - small, self-contained educational models for the micro-
architecture and operating-system/memory experiments.

Everything here is an illustrative MODEL (not a measurement): a 5-stage
pipeline timing model, a round-robin scheduler with process states, three
memory-placement policies with fragmentation, and demand paging with page
replacement. They are dependency-free and return JSON-able dicts for the
browser to draw.
"""
from __future__ import annotations


# ===========================================================================
# 1. Five-stage pipeline (IF ID EX MEM WB) with hazards / forwarding / stalls
# ===========================================================================
STAGES = ["IF", "ID", "EX", "MEM", "WB"]

_PIPE_PROGRAMS = {
    "independent": [
        ("add x1, x2, x3", "x1", ["x2", "x3"], False, False),
        ("add x4, x5, x6", "x4", ["x5", "x6"], False, False),
        ("or  x7, x8, x9", "x7", ["x8", "x9"], False, False),
        ("sub x10,x11,x12", "x10", ["x11", "x12"], False, False),
    ],
    "raw": [       # a dependent chain (read-after-write hazards)
        ("add x1, x2, x3", "x1", ["x2", "x3"], False, False),
        ("add x4, x1, x5", "x4", ["x1", "x5"], False, False),
        ("add x6, x4, x7", "x6", ["x4", "x7"], False, False),
        ("sub x8, x6, x9", "x8", ["x6", "x9"], False, False),
    ],
    "loaduse": [   # a load-use hazard (needs a stall even with forwarding)
        ("lw  x1, 0(x2)", "x1", ["x2"], True, False),
        ("add x3, x1, x4", "x3", ["x1", "x4"], False, False),
        ("sub x5, x3, x6", "x5", ["x3", "x6"], False, False),
    ],
    "branch": [    # a control hazard
        ("add x1, x2, x3", "x1", ["x2", "x3"], False, False),
        ("beq x1, x4, L", None, ["x1", "x4"], False, True),
        ("add x5, x6, x7", "x5", ["x6", "x7"], False, False),
        ("sub x8, x9, x10", "x8", ["x9", "x10"], False, False),
    ],
}


def pipeline(program="raw", forwarding=True, branch_penalty=1):
    insns = _PIPE_PROGRAMS.get(program, _PIPE_PROGRAMS["raw"])
    ex = [0] * len(insns)
    producer = {}            # reg -> (index, is_load)
    notes = []
    for i, (text, dst, srcs, is_load, is_branch) in enumerate(insns):
        # ideal: one cycle after the previous instruction's EX
        e = (ex[i - 1] + 1) if i > 0 else 2
        reason = ""
        for r in srcs:
            if r in producer:
                j, jload = producer[r]
                if forwarding:
                    need = ex[j] + (2 if jload else 1)
                else:
                    need = ex[j] + 3     # wait for producer WB, read in ID
                if need > e:
                    e = need
                    reason = ("load-use on %s" % r) if jload else ("RAW on %s" % r)
        # control hazard: a branch delays the following instruction's fetch
        if i > 0 and insns[i - 1][4]:
            e = max(e, ex[i - 1] + 1 + branch_penalty)
            if not reason:
                reason = "control hazard (branch)"
        ex[i] = e
        if reason:
            notes.append({"i": i, "reason": reason})
        if dst:
            producer[dst] = (i, is_load)

    rows = []
    total = 0
    bubbles = 0
    for i, (text, dst, srcs, is_load, is_branch) in enumerate(insns):
        e = ex[i]
        cycles = {e - 2: "IF", e - 1: "ID", e: "EX", e + 1: "MEM", e + 2: "WB"}
        if i > 0:
            bubbles += (ex[i] - (ex[i - 1] + 1))
        total = max(total, e + 2)
        rows.append({"text": text, "stages": cycles})
    ncycles = total + 1
    ideal = len(insns) + 4          # no-hazard 5-stage pipeline
    return {
        "real": False, "model": True, "program": program,
        "forwarding": forwarding, "stages": STAGES,
        "rows": rows, "ncycles": ncycles, "bubbles": bubbles,
        "notes": notes, "ideal_cycles": ideal,
        "cpi": round(ncycles / len(insns), 2),
    }


# ===========================================================================
# 2. Process states + round-robin scheduling
# ===========================================================================
# Each process: list of bursts alternating CPU, IO, CPU, ...  (first is CPU)
_PROCS = [
    {"pid": "P1", "arrival": 0, "bursts": [4, 2, 4]},    # CPU 4, IO 2, CPU 4
    {"pid": "P2", "arrival": 1, "bursts": [3, 3, 2]},
    {"pid": "P3", "arrival": 2, "bursts": [5]},
    {"pid": "P4", "arrival": 3, "bursts": [2, 2, 2]},
]


def scheduler(quantum=2, max_time=60):
    procs = {p["pid"]: dict(p, bi=0, left=p["bursts"][0], state="new",
                            io_until=0, done=0) for p in _PROCS}
    ready = []
    gantt = []
    waiting_io = []
    t = 0
    running = None
    run_left = 0
    states_log = []
    order = sorted(procs.values(), key=lambda p: p["arrival"])
    arrived = set()

    def admit(now):
        for p in order:
            if p["pid"] not in arrived and p["arrival"] <= now:
                arrived.add(p["pid"])
                p["state"] = "ready"
                ready.append(p["pid"])

    while t < max_time:
        admit(t)
        # return finished IO processes to ready
        for pid in list(waiting_io):
            if procs[pid]["io_until"] <= t:
                waiting_io.remove(pid)
                procs[pid]["state"] = "ready"
                ready.append(pid)
        # pick a process if CPU idle
        if running is None and ready:
            running = ready.pop(0)
            procs[running]["state"] = "running"
            run_left = quantum
        if running is None:
            gantt.append("idle")
            states_log.append(_snapshot(t, procs))
            if not waiting_io and all(p["state"] == "done" for p in procs.values()):
                break
            t += 1
            continue
        # run one time unit
        gantt.append(running)
        procs[running]["left"] -= 1
        run_left -= 1
        states_log.append(_snapshot(t, procs))
        t += 1
        p = procs[running]
        if p["left"] == 0:                 # CPU burst finished
            p["bi"] += 1
            if p["bi"] >= len(p["bursts"]):
                p["state"] = "done"
                p["done"] = t
                running = None
            else:                          # next burst is I/O
                io_len = p["bursts"][p["bi"]]
                p["io_until"] = t + io_len
                p["state"] = "waiting"
                waiting_io.append(p["pid"])
                p["bi"] += 1
                p["left"] = p["bursts"][p["bi"]] if p["bi"] < len(p["bursts"]) else 0
                running = None
        elif run_left == 0:                # quantum expired
            p["state"] = "ready"
            ready.append(running)
            running = None
    return {
        "real": False, "model": True, "quantum": quantum,
        "gantt": gantt, "pids": [p["pid"] for p in _PROCS],
        "states": states_log,
        "transitions": [
            "new -> ready (admitted)", "ready -> running (dispatch)",
            "running -> ready (quantum expired)",
            "running -> waiting (I/O request)",
            "waiting -> ready (I/O complete)", "running -> done (exit)"],
    }


def _snapshot(t, procs):
    return {"t": t, "procs": {pid: p["state"] for pid, p in procs.items()}}


# ===========================================================================
# 3. Memory placement: first / best / worst fit, with fragmentation
# ===========================================================================
_MEM_SIZE = 32
# (op, arg): allocate a block of size, or free a previously allocated id
_MEM_REQUESTS = [("A", 5), ("A", 10), ("A", 3), ("F", 1), ("A", 6),
                 ("A", 2), ("F", 2), ("A", 8)]


def mem_alloc(policy="first"):
    # memory as a list of segments: {start, size, free, id}
    segs = [{"start": 0, "size": _MEM_SIZE, "free": True, "id": None}]
    log = []
    next_id = [0]

    def merge():
        segs.sort(key=lambda s: s["start"])
        i = 0
        while i < len(segs) - 1:
            if segs[i]["free"] and segs[i + 1]["free"]:
                segs[i]["size"] += segs[i + 1]["size"]
                del segs[i + 1]
            else:
                i += 1

    def choose(size):
        cands = [s for s in segs if s["free"] and s["size"] >= size]
        if not cands:
            return None
        if policy == "first":
            cands.sort(key=lambda s: s["start"])
        elif policy == "best":
            cands.sort(key=lambda s: (s["size"], s["start"]))
        else:   # worst
            cands.sort(key=lambda s: (-s["size"], s["start"]))
        return cands[0]

    allocated = {}
    step = 0
    for op, arg in _MEM_REQUESTS:
        step += 1
        if op == "A":
            seg = choose(arg)
            if seg is None:
                log.append({"step": step, "action": "alloc %d" % arg,
                            "result": "FAILED (no hole)", "map": _snap_mem(segs)})
                continue
            bid = next_id[0] = next_id[0] + 1
            allocated[bid] = seg["start"]
            if seg["size"] > arg:
                segs.append({"start": seg["start"] + arg,
                             "size": seg["size"] - arg, "free": True, "id": None})
            seg["size"] = arg
            seg["free"] = False
            seg["id"] = bid
            segs.sort(key=lambda s: s["start"])
            log.append({"step": step, "action": "alloc %d -> block %d" % (arg, bid),
                        "result": "at %d" % allocated[bid], "map": _snap_mem(segs)})
        else:   # free block number arg (the arg-th allocation)
            bid = arg
            if bid in allocated:
                for s in segs:
                    if s["id"] == bid:
                        s["free"] = True
                        s["id"] = None
                merge()
                log.append({"step": step, "action": "free block %d" % bid,
                            "result": "freed", "map": _snap_mem(segs)})
    free_holes = [s["size"] for s in segs if s["free"]]
    return {
        "real": False, "model": True, "policy": policy, "size": _MEM_SIZE,
        "log": log, "final": _snap_mem(segs),
        "free_total": sum(free_holes), "holes": len(free_holes),
        "largest_hole": max(free_holes) if free_holes else 0,
    }


def _snap_mem(segs):
    return [{"start": s["start"], "size": s["size"], "free": s["free"],
             "id": s["id"]} for s in sorted(segs, key=lambda x: x["start"])]


# ===========================================================================
# 4. Demand paging with page replacement (FIFO / LRU / OPT)
# ===========================================================================
def paging(refstr="7 0 1 2 0 3 0 4 2 3 0 3 2", frames=3, policy="lru"):
    try:
        refs = [int(x) for x in refstr.replace(",", " ").split()]
    except ValueError:
        refs = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2]
    frames = max(1, min(8, int(frames)))
    mem = []            # list of pages currently in frames
    fifo = []
    recent = []
    faults = 0
    steps = []
    for i, p in enumerate(refs):
        hit = p in mem
        evicted = None
        if not hit:
            faults += 1
            if len(mem) < frames:
                mem.append(p)
                fifo.append(p)
            else:
                if policy == "fifo":
                    victim = fifo.pop(0)
                elif policy == "opt":
                    victim = _opt_victim(mem, refs, i)
                    fifo = [x for x in fifo if x != victim]
                else:  # lru
                    victim = min(mem, key=lambda x: recent.index(x)
                                 if x in recent else -1)
                    fifo = [x for x in fifo if x != victim]
                mem[mem.index(victim)] = p
                fifo.append(p)
                evicted = victim
        if p in recent:
            recent.remove(p)
        recent.append(p)
        steps.append({"ref": p, "hit": hit, "frames": list(mem),
                      "evicted": evicted})
    return {
        "real": False, "model": True, "policy": policy, "frames": frames,
        "refs": refs, "steps": steps, "faults": faults,
        "hits": len(refs) - faults,
        "fault_rate": round(100.0 * faults / len(refs), 1) if refs else 0,
    }


def _opt_victim(mem, refs, i):
    # evict the page whose next use is farthest in the future
    best = None
    best_next = -1
    for p in mem:
        try:
            nxt = refs.index(p, i)
        except ValueError:
            return p
        if nxt > best_next:
            best_next = nxt
            best = p
    return best
