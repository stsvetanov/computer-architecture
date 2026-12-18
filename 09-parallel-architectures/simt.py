#!/usr/bin/env python3
"""
simt.py - how a GPU executes a kernel: grid, blocks, warps, lanes (SIMT).

Chapter 9, Sections 9.6.1 (SIMT) and 9.8 (GPUs, the CUDA programming model).

A kernel is launched as a GRID of thread BLOCKS. The block scheduler assigns
whole blocks to streaming multiprocessors (SMs); an SM keeps a few blocks
resident and, when one finishes, receives the next one, so a large grid runs
in "waves". Inside an SM the threads of a block are grouped into WARPS of
(typically) 32 consecutive threads. A warp is the unit of execution: its warp
scheduler issues ONE instruction for all its threads, and the SM's execution
LANES perform it for each thread on its own data - single instruction,
multiple threads. If the warp is wider than the lanes, the instruction takes
several cycles. While one warp waits for memory the scheduler issues from
another (fine-grained multithreading, Section 9.3.1).

If the threads of a warp branch differently (DIVERGENCE), the warp runs both
paths one after the other, with the lanes of the other path masked off.
Threads outside the data (the bounds check `if (row < n && col < m)`) are
inactive lanes too. Both waste execution slots: the SIMD efficiency is the
fraction of lane-slots that did useful work.

Simplified architectural assumptions (hardware independent, illustrative):
  * one warp scheduler and one group of `lanes` execution units per SM;
  * every warp instruction occupies the execution units for
    ceil(warp_size / lanes) cycles; a memory instruction additionally makes
    its warp wait `mem_latency` cycles (other warps may issue meanwhile);
  * at most `max_blocks` blocks are resident per SM; blocks are handed out in
    order to the SM with a free slot;
  * divergent paths are executed then-path first, then else-path, and
    re-converge immediately after the branch;
  * no caches, shared-memory banks, coalescing or register limits.
"""
from __future__ import annotations

import math

KERNELS = ("matadd", "matmul", "image", "branch")


# ---------------------------------------------------------------------------
# Kernels as small instruction lists
# ---------------------------------------------------------------------------
def kernel_source(kernel):
    """CUDA-like source shown in the laboratory."""
    common = ("int col = blockIdx.x * blockDim.x + threadIdx.x;\n"
              "int row = blockIdx.y * blockDim.y + threadIdx.y;\n")
    if kernel == "matadd":
        return ("__global__ void matAdd(const float *A, const float *B, float *C,\n"
                "                       int n, int m) {\n" + _ind(common) +
                "    if (row < n && col < m)\n"
                "        C[row*m + col] = A[row*m + col] + B[row*m + col];\n}")
    if kernel == "matmul":
        return ("__global__ void matMul(const float *A, const float *B, float *C,\n"
                "                       int n, int m, int K) {\n" + _ind(common) +
                "    if (row < n && col < m) {\n"
                "        float sum = 0;\n"
                "        for (int k = 0; k < K; k++)\n"
                "            sum += A[row*K + k] * B[k*m + col];\n"
                "        C[row*m + col] = sum;\n    }\n}")
    if kernel == "image":
        return ("__global__ void contrast(const unsigned char *in, unsigned char *out,\n"
                "                         int n, int m) {\n" + _ind(common) +
                "    if (row < n && col < m) {\n"
                "        int p = in[row*m + col];\n"
                "        if (p > 127)            // bright pixel: darken it\n"
                "            p = 255 - (255 - p) / 2;\n"
                "        else                    // dark pixel: brighten it\n"
                "            p = p / 2;\n"
                "        out[row*m + col] = p;\n    }\n}")
    return ("__global__ void branch(float *x, int n, int split) {\n" +
            _ind("int i = blockIdx.x * blockDim.x + threadIdx.x;\n") +
            "    if (i < n) {\n"
            "        if (threadIdx.x % warpSize < split)   // 'split' lanes\n"
            "            x[i] = x[i] * 2 + 1;              //   then-path\n"
            "        else\n"
            "            x[i] = x[i] - 3;                  //   else-path\n"
            "    }\n}")


def _ind(s):
    return "".join("    " + line + "\n" for line in s.splitlines())


def image_pixel(r, c, rows, cols):
    """A synthetic grayscale image: a diagonal gradient with a bright disc."""
    v = int(255 * (r + c) / max(1, rows + cols - 2))
    cy, cx, rad = rows * 0.4, cols * 0.6, min(rows, cols) * 0.25
    if (r - cy) ** 2 + (c - cx) ** 2 < rad * rad:
        v = 255 - v // 3
    return max(0, min(255, v))


def program(kernel, K, split):
    """The instruction list: (text, kind, region).

    kind is 'alu', 'mem' or 'branch'; region is None, 'then' or 'else' (the
    instructions of a divergent branch).
    """
    head = [("col = blockIdx.x*blockDim.x + threadIdx.x", "alu", None),
            ("row = blockIdx.y*blockDim.y + threadIdx.y", "alu", None),
            ("if (row < n && col < m)  // bounds check", "branch", "bounds")]
    if kernel == "matadd":
        return head + [("a = A[row][col]", "mem", None),
                       ("b = B[row][col]", "mem", None),
                       ("c = a + b", "alu", None),
                       ("C[row][col] = c", "mem", "store")]
    if kernel == "matmul":
        body = [("sum = 0", "alu", None)]
        for k in range(K):
            body += [("a = A[row][%d]" % k, "mem", None),
                     ("b = B[%d][col]" % k, "mem", None),
                     ("sum += a * b   (k=%d)" % k, "alu", None)]
        return head + body + [("C[row][col] = sum", "mem", "store")]
    if kernel == "image":
        return head + [("p = in[row][col]", "mem", None),
                       ("if (p > 127)", "branch", "cond"),
                       ("p = 255 - p", "alu", "then"),
                       ("p = p / 2", "alu", "then"),
                       ("p = 255 - p", "alu", "then"),
                       ("p = p / 2", "alu", "else"),
                       ("out[row][col] = p", "mem", "store")]
    # branch: 1-D, the first `split` lanes of every warp take the then-path
    return [("i = blockIdx.x*blockDim.x + threadIdx.x", "alu", None),
            ("if (i < n)  // bounds check", "branch", "bounds"),
            ("v = x[i]", "mem", None),
            ("if (lane < split)", "branch", "cond"),
            ("v = v * 2 + 1   (one FMA)", "alu", "then"),
            ("v = v - 3", "alu", "else"),
            ("x[i] = v", "mem", "store")]


# ---------------------------------------------------------------------------
# The simulation
# ---------------------------------------------------------------------------
def simulate(kernel="matadd", rows=16, cols=16, block_x=8, block_y=4,
             grid_x=0, grid_y=0, warp_size=8, lanes=8, sms=2, max_blocks=2,
             mem_latency=4, split=8, max_events=60000):
    if kernel not in KERNELS:
        raise ValueError("kernel must be one of %s" % (KERNELS,))
    if kernel == "branch":
        rows, block_y, grid_y = 1, 1, 1
    threads_per_block = block_x * block_y
    if threads_per_block > 1024:
        raise ValueError("a block has at most 1024 threads")
    gx = grid_x or math.ceil(cols / block_x)
    gy = grid_y or math.ceil(rows / block_y)
    K = cols if kernel == "matmul" else 0
    prog = program(kernel, K, split)
    issue = math.ceil(warp_size / lanes)              # cycles per warp instr.
    warps_per_block = math.ceil(threads_per_block / warp_size)

    # ---- threads -> data elements ----
    def thread_info(bid, t):
        bx, by = bid % gx, bid // gx
        tx, ty = t % block_x, t // block_x
        col, row = bx * block_x + tx, by * block_y + ty
        return row, col

    pixels = None
    if kernel == "image":
        pixels = [[image_pixel(r, c, rows, cols) for c in range(cols)]
                  for r in range(rows)]

    def lane_masks(bid, w):
        """Per-lane flags for warp w of block bid: (exists, in_bounds, cond)."""
        out = []
        for lane in range(warp_size):
            t = w * warp_size + lane
            if t >= threads_per_block:
                out.append((False, False, False))
                continue
            row, col = thread_info(bid, t)
            inb = row < rows and col < cols
            if kernel == "image":
                cond = inb and pixels[row][col] > 127
            elif kernel == "branch":
                cond = lane < split
            else:
                cond = True
            out.append((True, inb, cond))
        return out

    nblocks = gx * gy
    events, blocks, warps = [], [], []
    stats = dict(lane_slots=0, active_slots=0, idle_bounds=0,
                 idle_divergence=0, idle_partial=0, warp_instructions=0)
    element = {}                       # (row, col) -> mapping + finish time

    # per-SM state
    sm_blocks = [[] for _ in range(sms)]           # resident block ids
    sm_busy_until = [0] * sms
    sm_rr = [0] * sms
    sm_busy = [0] * sms
    next_block = 0
    warp_state = {}                                # (bid, w) -> dict
    block_left = {}

    def dispatch(cycle):
        nonlocal next_block
        progress = True
        while next_block < nblocks and progress:
            progress = False
            # the SM with the fewest resident blocks (ties: lowest id)
            s = min(range(sms), key=lambda i: (len(sm_blocks[i]), i))
            if len(sm_blocks[s]) >= max_blocks:
                break
            bid = next_block
            next_block += 1
            sm_blocks[s].append(bid)
            blocks.append({"id": bid, "bx": bid % gx, "by": bid // gx,
                           "sm": s, "start": cycle, "end": None})
            block_left[bid] = warps_per_block
            for w in range(warps_per_block):
                gw = bid * warps_per_block + w
                lm = lane_masks(bid, w)
                warp_state[(bid, w)] = {"pc": 0, "ready": cycle, "sm": s,
                                        "lanes": lm, "gw": gw, "phase": None}
                warps.append({"id": gw, "block": bid, "w": w, "sm": s})
                for lane, (ex, inb, _c) in enumerate(lm):
                    if ex and inb:
                        row, col = thread_info(bid, w * warp_size + lane)
                        element[(row, col)] = {
                            "block": bid, "thread": w * warp_size + lane,
                            "tx": (w * warp_size + lane) % block_x,
                            "ty": (w * warp_size + lane) // block_x,
                            "warp": gw, "lane": lane, "sm": s,
                            "done": None}
            progress = True

    cycle = 0
    dispatch(0)
    finished_blocks = 0
    while finished_blocks < nblocks and len(events) < max_events:
        for s in range(sms):
            if sm_busy_until[s] > cycle:
                continue
            res = [(bid, w) for bid in sm_blocks[s] for w in range(warps_per_block)
                   if warp_state[(bid, w)]["pc"] < len(prog)]
            if not res:
                continue
            ready = None
            for k in range(len(res)):              # round-robin warp scheduler
                cand = res[(sm_rr[s] + k) % len(res)]
                if warp_state[cand]["ready"] <= cycle:
                    ready = cand
                    sm_rr[s] = (sm_rr[s] + k + 1) % max(1, len(res))
                    break
            if ready is None:
                continue
            ws = warp_state[ready]
            text, kind, region = prog[ws["pc"]]
            lm = ws["lanes"]
            # which lanes are active for this instruction?
            if region == "then":
                act = [ex and inb and c for ex, inb, c in lm]
            elif region == "else":
                act = [ex and inb and not c for ex, inb, c in lm]
            elif region == "bounds":
                act = [ex for ex, _i, _c in lm]          # all threads test
            else:
                act = [ex and inb for ex, inb, _c in lm]
            nact = sum(act)
            pc = ws["pc"]
            if region in ("then", "else") and nact == 0:
                # no lane takes this path: the warp skips it entirely
                ws["pc"] += 1
                continue
            stats["warp_instructions"] += 1
            stats["lane_slots"] += warp_size
            stats["active_slots"] += nact
            exists = sum(1 for ex, _i, _c in lm if ex)
            inb = sum(1 for ex, i, _c in lm if ex and i)
            stats["idle_partial"] += warp_size - exists
            if region == "bounds":
                pass
            elif region in ("then", "else"):
                stats["idle_bounds"] += exists - inb
                stats["idle_divergence"] += inb - nact
            else:
                stats["idle_bounds"] += exists - nact
            events.append({"sm": s, "t": cycle, "d": issue, "block": ready[0],
                           "warp": ws["gw"], "pc": pc, "kind": kind,
                           "region": region,
                           "mask": "".join("1" if a else "0" for a in act)})
            sm_busy_until[s] = cycle + issue
            sm_busy[s] += issue
            ws["ready"] = cycle + issue + (mem_latency if kind == "mem" else 0)
            ws["pc"] += 1
            if region == "store":
                for lane, a in enumerate(act):
                    if a:
                        row, col = thread_info(ready[0],
                                               (ready[1]) * warp_size + lane)
                        element[(row, col)]["done"] = cycle + issue
            if ws["pc"] >= len(prog):
                block_left[ready[0]] -= 1
        # retire finished blocks (all warps done and their last op complete)
        for s in range(sms):
            for bid in list(sm_blocks[s]):
                if block_left[bid] == 0 and all(
                        warp_state[(bid, w)]["ready"] <= cycle + 1
                        for w in range(warps_per_block)):
                    sm_blocks[s].remove(bid)
                    blocks[[b["id"] for b in blocks].index(bid)]["end"] = cycle + 1
                    finished_blocks += 1
        dispatch(cycle + 1)
        cycle += 1

    total = max([b["end"] or cycle for b in blocks] + [cycle])
    covered = len(element)
    eff = stats["active_slots"] / stats["lane_slots"] if stats["lane_slots"] else 0
    elements = [dict(row=r, col=c, **v) for (r, c), v in sorted(element.items())]
    out_pixels = None
    if pixels:
        out_pixels = [[(255 - (255 - p) // 2) if p > 127 else p // 2
                       for p in row] for row in pixels]
    return {
        "params": dict(kernel=kernel, rows=rows, cols=cols, block_x=block_x,
                       block_y=block_y, grid_x=gx, grid_y=gy,
                       warp_size=warp_size, lanes=lanes, sms=sms,
                       max_blocks=max_blocks, mem_latency=mem_latency,
                       split=split),
        "program": [{"text": t, "kind": k, "region": r} for t, k, r in prog],
        "source": kernel_source(kernel),
        "issue_cycles": issue,
        "warps_per_block": warps_per_block,
        "threads_per_block": threads_per_block,
        "blocks": blocks, "warps": warps, "events": events,
        "elements": elements,
        "pixels": pixels, "out_pixels": out_pixels,
        "metrics": {
            "cycles": total,
            "blocks": nblocks,
            "threads": nblocks * threads_per_block,
            "elements": rows * cols,
            "covered_elements": covered,
            "uncovered_elements": rows * cols - covered,
            "warp_instructions": stats["warp_instructions"],
            "simd_efficiency": round(eff, 4),
            "idle_lane_slots_bounds": stats["idle_bounds"],
            "idle_lane_slots_divergence": stats["idle_divergence"],
            "idle_lane_slots_partial_warp": stats["idle_partial"],
            "lane_slots": stats["lane_slots"],
            "sm_utilization": [round(b / total, 3) if total else 0
                               for b in sm_busy],
            "waves": math.ceil(nblocks / (sms * max_blocks)),
            "truncated": len(events) >= max_events,
        },
    }


def main():
    print("GPU SIMT execution model (hardware independent, illustrative)\n")
    print("Textbook exercise 11: 8 of 32 threads take the then-branch.")
    r = simulate(kernel="branch", cols=32, block_x=32, warp_size=32, lanes=32,
                 sms=1, split=8)
    ev = [e for e in r["events"] if e["region"] in ("then", "else")]
    for e in ev:
        print("  %-5s active lanes %2d/32" % (e["region"], e["mask"].count("1")))
    useful = sum(e["mask"].count("1") for e in ev)
    print("  -> %d useful lane-cycles out of %d: %.0f%% efficiency in the branch"
          % (useful, 32 * len(ev), 100 * useful / (32 * len(ev))))
    print()
    print("Matrix addition 20 x 20, blocks of 8 x 4, warps of 8, 2 SMs:")
    r = simulate(kernel="matadd", rows=20, cols=20)
    m = r["metrics"]
    print("  grid %d x %d = %d blocks, %d threads for %d elements" % (
        r["params"]["grid_x"], r["params"]["grid_y"], m["blocks"],
        m["threads"], m["elements"]))
    print("  %d cycles, %d warp instructions, SIMD efficiency %.0f%%, "
          "%d idle lane-slots at the matrix edge" % (
              m["cycles"], m["warp_instructions"],
              100 * m["simd_efficiency"], m["idle_lane_slots_bounds"]))


if __name__ == "__main__":
    main()
