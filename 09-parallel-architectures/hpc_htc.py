#!/usr/bin/env python3
"""
hpc_htc.py - High Performance Computing versus High Throughput Computing.

Chapter 9, Section 9.9.1 (multicomputers and clusters). The same pool of
computing nodes can be used in two fundamentally different ways:

  HPC  many nodes cooperate on ONE large, tightly coupled problem. The goal
       is to finish that problem as soon as possible (short makespan, high
       speedup). Example: a distributed matrix computation (a Jacobi
       iteration on a large grid) split into one strip of rows per node.
       Every iteration each node updates its strip, then exchanges boundary
       rows with its neighbours (halo exchange) and joins a global reduction
       of the residual: communication and synchronisation (a barrier). The
       next iteration depends on the neighbours' data, so a slow node delays
       everybody.

  HTC  many INDEPENDENT jobs (an image-processing batch, a parameter sweep)
       are queued and handed to whichever node becomes free. Jobs never wait
       for each other; the goal is the number of jobs completed per unit of
       time (throughput) and keeping the nodes busy (utilisation).

This is an analytical/discrete-event MODEL with abstract time units: compute
work, communication costs and job durations are parameters, not
measurements. The two paradigms overlap in practice: an HPC centre runs
many HPC jobs at once (throughput), and a big HTC sweep may contain small
parallel jobs.
"""
from __future__ import annotations

import math
import random

POLICIES = ("fifo", "sjf", "ljf")
COMM_PATTERNS = ("halo", "allreduce", "halo+allreduce")


# ---------------------------------------------------------------------------
# HPC: one tightly coupled problem (bulk-synchronous steps)
# ---------------------------------------------------------------------------
def hpc(nodes=8, work=960.0, steps=8, comm=2.0, comm_pattern="halo+allreduce",
        serial_pct=5.0, imbalance_pct=10.0, seed=1):
    """Simulate the bulk-synchronous execution and return a timeline."""
    rng = random.Random(seed)
    serial = work * serial_pct / 100.0
    parallel = work - serial
    per_step = parallel / steps / nodes
    timeline = [[] for _ in range(nodes)]
    comm_cost = comm_per_step(nodes, comm, comm_pattern)
    t = 0.0
    if serial > 0:                       # setup / input on node 0 (Amdahl)
        timeline[0].append([t, t + serial, "serial", -1])
        for n in range(1, nodes):
            timeline[n].append([t, t + serial, "wait", -1])
        t += serial
    busy = comm_time = wait_time = 0.0
    for s in range(steps):
        ends = []
        # load imbalance: each node's share of a step varies by up to
        # +-imbalance_pct, normalised so that the step's total work is fixed
        fs = [1.0 + rng.uniform(-1, 1) * imbalance_pct / 100.0
              for _ in range(nodes)]
        mean = sum(fs) / nodes
        for n in range(nodes):
            d = per_step * fs[n] / mean
            timeline[n].append([t, t + d, "compute", s])
            busy += d
            ends.append(t + d)
        barrier = max(ends)
        for n in range(nodes):              # early nodes wait at the barrier
            if ends[n] < barrier - 1e-9:
                timeline[n].append([ends[n], barrier, "wait", s])
                wait_time += barrier - ends[n]
        t = barrier
        if comm_cost > 0:
            for n in range(nodes):
                timeline[n].append([t, t + comm_cost, "comm", s])
            comm_time += comm_cost * nodes
            t += comm_cost
    makespan = t
    speedup = work / makespan if makespan else 0
    total = makespan * nodes
    return {
        "timeline": timeline,
        "makespan": round(makespan, 3),
        "speedup": round(speedup, 3),
        "efficiency": round(speedup / nodes, 4),
        "utilization": round((busy + serial) / total, 4) if total else 0,
        "comm_fraction": round(comm_time / total, 4) if total else 0,
        "wait_fraction": round(wait_time / total, 4) if total else 0,
        "comm_per_step": round(comm_cost, 3),
        "throughput": round(1.0 / makespan, 6) if makespan else 0,
        "problems_completed": 1,
    }


def comm_per_step(nodes, comm, pattern):
    """Communication time of one step.

    halo       exchange boundary rows with the two neighbours: constant
    allreduce  a global sum (tree): grows with log2(nodes)
    """
    if nodes <= 1:
        return 0.0
    halo = comm
    red = comm * math.ceil(math.log2(nodes)) / 2.0
    return {"halo": halo, "allreduce": red, "halo+allreduce": halo + red}[pattern]


# ---------------------------------------------------------------------------
# HTC: many independent jobs, dynamic allocation from a queue
# ---------------------------------------------------------------------------
def htc_jobs(njobs=48, work=960.0, var_pct=50.0, seed=1):
    rng = random.Random(seed + 1000)
    mean = work / njobs
    durs = [max(0.05 * mean, mean * (1 + rng.uniform(-1, 1) * var_pct / 100.0))
            for _ in range(njobs)]
    scale = work / sum(durs)                 # the batch has exactly `work`
    return [round(d * scale, 4) for d in durs]


def htc(nodes=8, durations=None, policy="fifo", dispatch=0.5, arrival=0.0):
    """List-schedule independent jobs on the nodes.

    Jobs arrive every `arrival` time units (0 = all queued at time 0). When a
    node becomes free the scheduler picks the next job from the queue by
    `policy` (fifo, sjf = shortest job first, ljf = longest job first); the
    dispatch itself costs `dispatch` time units on that node.
    """
    jobs = [{"id": i, "dur": d, "arrive": i * arrival}
            for i, d in enumerate(durations)]
    free_at = [0.0] * nodes
    timeline = [[] for _ in range(nodes)]
    queue_series = []
    waiting = []
    pending = list(jobs)
    done = []
    t = 0.0
    while pending or waiting:
        n = min(range(nodes), key=lambda k: (free_at[k], k))
        t = max(free_at[n], min([j["arrive"] for j in pending]) if
                (pending and not waiting) else free_at[n])
        while pending and pending[0]["arrive"] <= t + 1e-9:
            waiting.append(pending.pop(0))
        if not waiting:
            continue
        if policy == "sjf":
            job = min(waiting, key=lambda j: (j["dur"], j["id"]))
        elif policy == "ljf":
            job = max(waiting, key=lambda j: (j["dur"], -j["id"]))
        else:
            job = waiting[0]
        waiting.remove(job)
        queue_series.append([round(t, 3), len(waiting)])
        if t > free_at[n] + 1e-9:
            timeline[n].append([free_at[n], t, "idle", -1])
        s = t
        if dispatch > 0:
            timeline[n].append([s, s + dispatch, "dispatch", job["id"]])
            s += dispatch
        timeline[n].append([s, s + job["dur"], "job", job["id"]])
        job.update(start=round(s, 3), end=round(s + job["dur"], 3), node=n)
        done.append(job)
        free_at[n] = s + job["dur"]
    makespan = max(free_at) if done else 0.0
    for n in range(nodes):                     # idle tail until the end
        if free_at[n] < makespan - 1e-9:
            timeline[n].append([free_at[n], makespan, "idle", -1])
    busy = sum(j["dur"] for j in done)
    total = makespan * nodes
    waits = [j["start"] - j["arrive"] for j in done]
    return {
        "timeline": timeline,
        "jobs": [{k: j[k] for k in ("id", "dur", "arrive", "start", "end",
                                    "node")} for j in sorted(done,
                                                             key=lambda j: j["id"])],
        "queue": queue_series,
        "makespan": round(makespan, 3),
        "throughput": round(len(done) / makespan, 5) if makespan else 0,
        "utilization": round(busy / total, 4) if total else 0,
        "dispatch_fraction": round(dispatch * len(done) / total, 4)
        if total else 0,
        "avg_wait": round(sum(waits) / len(waits), 3) if waits else 0,
        "avg_turnaround": round(sum(j["end"] - j["arrive"] for j in done) /
                                len(done), 3) if done else 0,
        "speedup": round(sum(durations) / makespan, 3) if makespan else 0,
        "jobs_completed": len(done),
    }


# ---------------------------------------------------------------------------
# Both, on the same pool, plus a scalability sweep
# ---------------------------------------------------------------------------
def compare(nodes=8, work=960.0, steps=8, comm=2.0,
            comm_pattern="halo+allreduce", serial_pct=5.0, imbalance_pct=10.0,
            njobs=48, var_pct=50.0, policy="fifo", dispatch=0.5, arrival=0.0,
            seed=1):
    durs = htc_jobs(njobs, work, var_pct, seed)
    a = hpc(nodes, work, steps, comm, comm_pattern, serial_pct, imbalance_pct,
            seed)
    b = htc(nodes, durs, policy, dispatch, arrival)
    sweep = []
    for p in sorted({1, 2, 4, 8, 16, 32, nodes}):
        if p > max(32, nodes):
            continue
        ha = hpc(p, work, steps, comm, comm_pattern, serial_pct,
                 imbalance_pct, seed)
        hb = htc(p, durs, policy, dispatch, arrival)
        sweep.append({"nodes": p, "hpc_makespan": ha["makespan"],
                      "hpc_speedup": ha["speedup"],
                      "hpc_efficiency": ha["efficiency"],
                      "htc_makespan": hb["makespan"],
                      "htc_throughput": hb["throughput"],
                      "htc_speedup": hb["speedup"],
                      "htc_utilization": hb["utilization"]})
    return {"params": dict(nodes=nodes, work=work, steps=steps, comm=comm,
                           comm_pattern=comm_pattern, serial_pct=serial_pct,
                           imbalance_pct=imbalance_pct, njobs=njobs,
                           var_pct=var_pct, policy=policy, dispatch=dispatch,
                           arrival=arrival, seed=seed),
            "hpc": a, "htc": b, "sweep": sweep}


def main():
    print("HPC versus HTC on the same pool of nodes (analytical model)\n")
    print("  %5s | %10s %8s %8s | %10s %10s %8s" % (
        "nodes", "HPC time", "speedup", "effic.", "HTC time", "jobs/unit",
        "util."))
    for row in compare()["sweep"]:
        print("  %5d | %10.1f %8.2f %8.2f | %10.1f %10.3f %8.2f" % (
            row["nodes"], row["hpc_makespan"], row["hpc_speedup"],
            row["hpc_efficiency"], row["htc_makespan"],
            row["htc_throughput"], row["htc_utilization"]))
    print("\nHPC: communication and synchronisation grow with the node count,")
    print("so efficiency falls. HTC: independent jobs scale until the jobs run")
    print("out (or a few long jobs dominate the end of the schedule).")


if __name__ == "__main__":
    main()
