#!/usr/bin/env python3
"""
wormhole.py - a cycle-by-cycle simulation of wormhole switching in a 2-D mesh.

Chapter 9, Section 9.9.2 (interconnection networks, switching).

In wormhole switching a packet is cut into flits (flow-control digits): a
HEAD flit that carries the route, BODY flits and a TAIL flit. A router starts
forwarding the head as soon as it arrives; the body follows in a pipeline,
so the packet stretches across several routers like a worm. Each channel
(more precisely, each virtual channel of a link) is RESERVED by the head and
RELEASED only when the tail has passed. Buffers are small (a few flits), so a
blocked head stops the whole worm in place: the flits behind it wait in
their buffers and keep their channels reserved (backpressure).

That is efficient, but dangerous: packets that hold channels while waiting
for channels held by others can wait for each other in a circle - a DEADLOCK.
Dimension-order (XY) routing forbids the turns that close such circles;
virtual channels can separate packets into classes whose channel dependency
graphs have no cycles.

Simplified architectural assumptions (an educational model, not a specific
router):
  * one router per node; input-buffered; every input port has V virtual
    channels (VCs) of B flits each;
  * a VC is allocated to one packet from its head until its tail leaves it;
  * a link carries one flit per cycle (its VCs take turns); a router input
    port sends one flit per cycle; round-robin arbitration;
  * one cycle per hop; credit-based backpressure (a flit moves only into a
    buffer that had space at the start of the cycle);
  * ejection at the destination takes one flit per cycle; injection one flit
    per node per cycle.

Deadlock detection never mistakes congestion for deadlock: a set of packets
is reported as deadlocked only when (1) every packet in the set has its head
blocked waiting for virtual channels that are ALL owned by packets of the same
set, and (2) no flit of these packets can move any more. Such packets can
never move again. Packets that are merely slow (congestion, head-of-line
blocking) always wait, directly or indirectly, on a packet that can move.
"""
from __future__ import annotations

import random
from collections import deque

PORTS = ("L", "N", "E", "S", "W")             # L = local (injection/ejection)
DELTA = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}

ROUTINGS = ("xy", "yx", "xy-yx", "adaptive")
VC_POLICIES = ("any", "class")
PATTERNS = ("single", "uniform", "hotspot", "hol", "cycle")


# ---------------------------------------------------------------------------
# Routing functions
# ---------------------------------------------------------------------------
def productive_dirs(w, x, y, dx, dy):
    """The directions that bring (x, y) closer to (dx, dy), X first."""
    out = []
    if dx > x: out.append("E")
    if dx < x: out.append("W")
    if dy > y: out.append("S")
    if dy < y: out.append("N")
    return out


def route_dirs(routing, cls, x, y, dx, dy):
    """Candidate output directions for a head at (x, y) going to (dx, dy).

    cls is the packet's route class (0 = XY, 1 = YX) for 'xy-yx'.
    """
    if (x, y) == (dx, dy):
        return ["L"]
    prod = productive_dirs(None, x, y, dx, dy)
    xs = [d for d in prod if d in "EW"]
    ys = [d for d in prod if d in "NS"]
    if routing == "xy" or (routing == "xy-yx" and cls == 0):
        return (xs or ys)[:1]
    if routing == "yx" or (routing == "xy-yx" and cls == 1):
        return (ys or xs)[:1]
    return prod                                   # adaptive: any productive


# ---------------------------------------------------------------------------
# The network
# ---------------------------------------------------------------------------
class VC:
    __slots__ = ("buf", "owner", "out")

    def __init__(self):
        self.buf = deque()      # flits: (packet id, index)
        self.owner = None       # packet that holds this VC
        self.out = None         # (output port, downstream vc) or ("L", 0)


class Packet:
    def __init__(self, pid, src, dst, length, created, cls):
        self.id, self.src, self.dst, self.length = pid, src, dst, length
        self.created, self.cls = created, cls
        self.injected = 0            # flits that have entered the network
        self.delivered = 0           # flits that have left at the destination
        self.inject_cycle = None     # head entered the network
        self.done_cycle = None       # tail delivered
        self.blocked_cycles = 0      # cycles in the network without moving
        self.hops = 0


class Mesh:
    def __init__(self, w, h, vcs, buf, routing, vc_policy):
        self.w, self.h, self.V, self.B = w, h, vcs, buf
        self.routing, self.policy = routing, vc_policy
        n = w * h
        # in_vc[node][port] -> list of V virtual channels
        self.in_vc = [{p: [VC() for _ in range(vcs)] for p in PORTS}
                      for _ in range(n)]
        self.neighbor = {}
        for node in range(n):
            x, y = node % w, node // w
            for d, (ddx, ddy) in DELTA.items():
                nx, ny = x + ddx, y + ddy
                if 0 <= nx < w and 0 <= ny < h:
                    self.neighbor[(node, d)] = ny * w + nx

    def xy(self, node):
        return node % self.w, node // self.w

    def allowed_vcs(self, pkt, d):
        """Virtual channels a packet may request on output direction d."""
        V = self.V
        if self.policy == "class" and V >= 2:
            if self.routing == "xy-yx":
                # one class per routing function: XY packets on the even VCs,
                # YX packets on the odd VCs -> two acyclic sub-networks
                return [v for v in range(V) if v % 2 == pkt.cls]
            if self.routing == "adaptive":
                # Duato-style: VC 0 is the escape channel, used only in the XY
                # direction; the other VCs may be used adaptively.
                return None              # handled in candidates()
        return list(range(V))

    def candidates(self, pkt, node):
        """(direction, vc) pairs the head may take from this router."""
        x, y = self.xy(node)
        dx, dy = self.xy(pkt.dst)
        dirs = route_dirs(self.routing, pkt.cls, x, y, dx, dy)
        if dirs == ["L"]:
            return [("L", 0)]
        if self.routing == "adaptive" and self.policy == "class" and self.V >= 2:
            esc = route_dirs("xy", 0, x, y, dx, dy)[0]
            return ([(d, v) for d in dirs for v in range(1, self.V)] +
                    [(esc, 0)])
        return [(d, v) for d in dirs for v in self.allowed_vcs(pkt, d)]


# ---------------------------------------------------------------------------
# Traffic patterns
# ---------------------------------------------------------------------------
def make_traffic(pattern, w, h, src, dst, npackets, length, rate, seed):
    """Return a list of (create_cycle, src, dst, length) packet requests.

    Packets of the rate-driven patterns are created by a Bernoulli process:
    in every cycle each node creates a packet with probability `rate`.
    """
    rng = random.Random(seed)
    n = w * h
    reqs = []
    if pattern == "single":
        reqs = [(0, src, dst, length) for _ in range(npackets)]
    elif pattern in ("uniform", "hotspot"):
        cycle = 0
        while len(reqs) < npackets and cycle < 10000:
            for node in range(n):
                if len(reqs) >= npackets:
                    break
                if pattern == "hotspot" and node == dst:
                    continue
                if rng.random() < rate:
                    if pattern == "hotspot":
                        d = dst
                    else:
                        d = rng.randrange(n - 1)
                        d += d >= node
                    reqs.append((cycle, node, d, length))
            cycle += 1
    elif pattern == "hol":
        # A long message (4 x the packet length) occupies the east link of
        # node (1,0). Packet A (from (0,0) to (2,0)) waits behind them; packet B
        # (from (0,0) to (1,1)) needs only the free south link of (1,0) but,
        # with one VC, is stuck behind A: head-of-line blocking.
        if w < 3 or h < 2:
            raise ValueError("the head-of-line scenario needs a mesh of at "
                             "least 3 x 2")
        n10, n20, n00, n11 = 1, 2, 0, w + 1
        reqs = [(0, n10, n20, 4 * length)]
        reqs += [(0, n00, n20, length), (0, n00, n11, length)]
    elif pattern == "cycle":
        # Four packets turn around the 2 x 2 square at the top-left corner,
        # each one starting where the previous one wants to turn.
        a, b, c, d = 0, 1, w + 1, w                   # (0,0) (1,0) (1,1) (0,1)
        per = max(1, npackets // 4)
        for _ in range(per):
            reqs += [(0, a, c, length), (0, b, d, length),
                     (0, c, a, length), (0, d, b, length)]
    else:
        raise ValueError("unknown traffic pattern %r" % pattern)
    return reqs


# ---------------------------------------------------------------------------
# Static analysis: is the channel dependency graph cyclic?
# ---------------------------------------------------------------------------
def channel_dependency_cycle(w, h, routing, policy, vcs):
    """Find a cycle in the channel dependency graph (CDG), or return None.

    A channel is (node, direction, class). There is an edge c1 -> c2 when the
    routing function lets a packet hold c1 and then request c2. If the CDG is
    acyclic, deadlock is impossible (Dally and Seitz). With the 'class' VC
    policy the classes are separate graphs; for adaptive routing we check the
    escape sub-network (VC 0 with XY routing), as in Duato's theorem.
    """
    n = w * h
    split = policy == "class" and vcs >= 2
    if routing == "xy-yx":
        variants = [("xy-yx", 0), ("xy-yx", 1)]
    elif routing == "adaptive" and split:
        variants = [("xy", 0)]
    else:
        variants = [(routing, 0)]
    edges = {}
    for rt, cls in variants:
        tag = cls if split else 0
        for dst in range(n):
            dx, dy = dst % w, dst // w
            for u in range(n):
                if u == dst:
                    continue
                x, y = u % w, u // w
                for d1 in route_dirs(rt, cls, x, y, dx, dy):
                    vx, vy = x + DELTA[d1][0], y + DELTA[d1][1]
                    v = vy * w + vx
                    if v == dst:
                        continue
                    for d2 in route_dirs(rt, cls, vx, vy, dx, dy):
                        edges.setdefault((u, d1, tag), set()).add((v, d2, tag))
    # iterative DFS for a back edge
    color, parent = {}, {}
    for start in edges:
        if color.get(start):
            continue
        stack = [(start, iter(edges.get(start, ())))]
        color[start] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = 2
                stack.pop()
                continue
            if color.get(nxt) == 1:                     # back edge: a cycle
                cyc = [nxt]
                k = node
                while k != nxt:
                    cyc.append(k)
                    k = parent[k]
                cyc.reverse()                # now in edge order, ending at nxt
                return [ch_label(w, c) for c in _rotate(cyc, nxt)]
            if not color.get(nxt):
                color[nxt] = 1
                parent[nxt] = node
                stack.append((nxt, iter(edges.get(nxt, ()))))
    return None


def _rotate(cyc, first):
    i = cyc.index(first)
    return cyc[i:] + cyc[:i]


def ch_label(w, ch):
    node, d, cls = ch
    return "(%d,%d)%s%s" % (node % w, node // w, "->" + d,
                            "" if not cls else " c%d" % cls)


# ---------------------------------------------------------------------------
# The simulation
# ---------------------------------------------------------------------------
def simulate(w=4, h=4, pattern="uniform", src=0, dst=15, npackets=12,
             length=4, buf=2, vcs=1, routing="xy", vc_policy="any", rate=0.2,
             max_cycles=600, seed=1, trace_limit=600):
    if routing not in ROUTINGS:
        raise ValueError("routing must be one of %s" % (ROUTINGS,))
    if vc_policy not in VC_POLICIES:
        raise ValueError("VC policy must be one of %s" % (VC_POLICIES,))
    n = w * h
    if pattern == "single" and not 0 <= src < n:
        raise ValueError("the source must be a node 0..%d" % (n - 1))
    if pattern in ("single", "hotspot") and not 0 <= dst < n:
        raise ValueError("the destination must be a node 0..%d" % (n - 1))
    if pattern == "single" and src == dst:
        raise ValueError("source and destination must differ")
    if length < 2:
        raise ValueError("a packet needs at least a head and a tail flit")

    mesh = Mesh(w, h, vcs, buf, routing, vc_policy)
    reqs = make_traffic(pattern, w, h, src, dst, npackets, length, rate, seed)
    reqs.sort(key=lambda r: r[0])
    pending = deque(reqs)
    packets = []
    src_queue = [deque() for _ in range(n)]
    link_use = {}                                    # (node, dir) -> flits
    frames = []
    deadlock = None
    rr = 0                                           # round-robin offset

    def cls_of(pid):
        return pid % 2 if routing == "xy-yx" else 0

    cycle = 0
    for cycle in range(max_cycles):
        rr += 1
        # 1. packet creation
        while pending and pending[0][0] <= cycle:
            c0, s, d, ln = pending.popleft()
            p = Packet(len(packets), s, d, ln, cycle, cls_of(len(packets)))
            packets.append(p)
            src_queue[s].append(p)

        # 2. route computation + virtual-channel allocation for heads
        head_blocked = {}                            # pid -> set of owners
        for node in range(n):
            ports = PORTS[rr % 5:] + PORTS[:rr % 5]
            for port in ports:
                for vc in mesh.in_vc[node][port]:
                    if not vc.buf or vc.out is not None:
                        continue
                    pid, idx = vc.buf[0]
                    if idx != 0:
                        continue                     # not a head flit
                    pkt = packets[pid]
                    cands = mesh.candidates(pkt, node)
                    if cands == [("L", 0)]:
                        vc.out = ("L", 0)
                        continue
                    got = None
                    for d, v in cands:
                        nb = mesh.neighbor[(node, d)]
                        dvc = mesh.in_vc[nb][OPPOSITE[d]][v]
                        if dvc.owner is None:
                            got = (d, v)
                            dvc.owner = pid
                            break
                    if got:
                        vc.out = got
                    else:
                        head_blocked[pid] = {
                            mesh.in_vc[mesh.neighbor[(node, d)]][OPPOSITE[d]][v].owner
                            for d, v in cands}

        # 3. switch allocation and link traversal (one flit per input port and
        #    per output port each cycle; decisions use start-of-cycle state)
        moves = []                                   # (node, port, vc index)
        for node in range(n):
            used_out = set()
            ports = PORTS[rr % 5:] + PORTS[:rr % 5]
            for port in ports:
                vcl = mesh.in_vc[node][port]
                for k in range(len(vcl)):
                    vi = (k + rr) % len(vcl)
                    vc = vcl[vi]
                    if not vc.buf or vc.out is None:
                        continue
                    d, v = vc.out
                    if d in used_out:
                        continue
                    if d != "L":
                        nb = mesh.neighbor[(node, d)]
                        if len(mesh.in_vc[nb][OPPOSITE[d]][v].buf) >= buf:
                            continue                 # no credit: backpressure
                    used_out.add(d)
                    moves.append((node, port, vi))
                    break                            # one flit per input port
        moved = set()
        link_moves = []
        for node, port, vi in moves:
            vc = mesh.in_vc[node][port][vi]
            pid, idx = vc.buf.popleft()
            pkt = packets[pid]
            moved.add(pid)
            d, v = vc.out
            is_tail = idx == pkt.length - 1
            if d == "L":
                pkt.delivered += 1
                if is_tail:
                    pkt.done_cycle = cycle
            else:
                nb = mesh.neighbor[(node, d)]
                mesh.in_vc[nb][OPPOSITE[d]][v].buf.append((pid, idx))
                link_use[(node, d)] = link_use.get((node, d), 0) + 1
                link_moves.append([node, d, v, pid, idx])
                if idx == 0:
                    pkt.hops += 1
            if is_tail:                              # tail leaves: release VC
                vc.owner = None
                vc.out = None

        # 4. injection: give free local VCs to waiting packets, then one flit
        #    per node per cycle enters its local VC
        for node in range(n):
            q = src_queue[node]
            lvcs = mesh.in_vc[node]["L"]
            for vc in lvcs:
                if vc.owner is None and q:
                    vc.owner = q.popleft().id
            for k in range(len(lvcs)):
                vc = lvcs[(k + rr) % len(lvcs)]
                if vc.owner is None:
                    continue
                pkt = packets[vc.owner]
                if pkt.injected < pkt.length and len(vc.buf) < buf:
                    vc.buf.append((pkt.id, pkt.injected))
                    if pkt.injected == 0:
                        pkt.inject_cycle = cycle
                    pkt.injected += 1
                    moved.add(pkt.id)
                    break

        # statistics: a packet in the network that moved no flit is blocked
        in_net = [p for p in packets
                  if p.inject_cycle is not None and p.done_cycle is None]
        for p in in_net:
            if p.id not in moved:
                p.blocked_cycles += 1

        # 5. deadlock detection (see the module docstring)
        if deadlock is None and head_blocked:
            dl = set(head_blocked)
            changed = True
            while changed:
                changed = False
                for pid in list(dl):
                    if not head_blocked[pid] <= dl:
                        dl.discard(pid)
                        changed = True
                if dl and _can_advance(mesh, dl, buf):
                    dl -= _can_advance(mesh, dl, buf)
                    changed = True
            if dl:
                deadlock = _describe_deadlock(mesh, packets, dl, head_blocked,
                                              cycle)

        if len(frames) < trace_limit:
            frames.append(_frame(mesh, packets, cycle, link_moves,
                                 head_blocked, src_queue))
        all_done = (not pending and packets and
                    all(p.done_cycle is not None for p in packets))
        if all_done or (deadlock and cycle >= deadlock["cycle"] + 3):
            break

    cycles = cycle + 1
    done = [p for p in packets if p.done_cycle is not None]
    nlinks = len(mesh.neighbor)
    lat = [p.done_cycle - p.created + 1 for p in done]
    nlat = [p.done_cycle - p.inject_cycle + 1 for p in done]
    flits = sum(p.delivered for p in packets)
    util = {"%d%s" % k: round(v / cycles, 3) for k, v in link_use.items()}
    metrics = {
        "cycles": cycles,
        "packets": len(packets),
        "delivered": len(done),
        "flits_delivered": flits,
        "avg_latency": round(sum(lat) / len(lat), 2) if lat else None,
        "avg_network_latency": round(sum(nlat) / len(nlat), 2) if nlat else None,
        "max_latency": max(lat) if lat else None,
        "throughput_flits_per_cycle": round(flits / cycles, 3),
        "throughput_per_node": round(flits / cycles / n, 4),
        "avg_link_utilization": round(sum(link_use.values()) /
                                      (cycles * nlinks), 4) if nlinks else 0,
        "max_link_utilization": max(util.values()) if util else 0,
        "blocked_cycles": sum(p.blocked_cycles for p in packets),
        "deadlock": deadlock is not None,
    }
    cdg_cycle = channel_dependency_cycle(w, h, routing, vc_policy, vcs)
    return {
        "params": dict(w=w, h=h, pattern=pattern, src=src, dst=dst,
                       npackets=npackets, length=length, buf=buf, vcs=vcs,
                       routing=routing, vc_policy=vc_policy, rate=rate,
                       seed=seed),
        "packets": [{"id": p.id, "src": p.src, "dst": p.dst,
                     "length": p.length, "cls": p.cls, "created": p.created,
                     "injected": p.inject_cycle, "done": p.done_cycle,
                     "latency": (p.done_cycle - p.created + 1)
                     if p.done_cycle is not None else None,
                     "source_wait": (p.inject_cycle - p.created)
                     if p.inject_cycle is not None else None,
                     "blocked_cycles": p.blocked_cycles, "hops": p.hops}
                    for p in packets],
        "metrics": metrics,
        "link_utilization": util,
        "deadlock": deadlock,
        "cdg": {"acyclic": cdg_cycle is None, "cycle": cdg_cycle,
                "scope": ("escape sub-network (VC 0, XY)"
                          if routing == "adaptive" and vc_policy == "class"
                          and vcs >= 2 else
                          "per virtual-channel class"
                          if vc_policy == "class" and vcs >= 2 and
                          routing == "xy-yx" else "physical channels")},
        "frames": frames,
        "truncated": cycles > len(frames),
    }


def _can_advance(mesh, pids, buf):
    """Packets in `pids` that still have a flit able to move."""
    out = set()
    for node, ports in enumerate(mesh.in_vc):
        for vcl in ports.values():
            for vc in vcl:
                if not vc.buf or vc.out is None or vc.owner not in pids:
                    continue
                pid = vc.buf[0][0]
                d, v = vc.out
                if d == "L":
                    out.add(pid)
                else:
                    nb = mesh.neighbor[(node, d)]
                    if len(mesh.in_vc[nb][OPPOSITE[d]][v].buf) < buf:
                        out.add(pid)
    return out


def _describe_deadlock(mesh, packets, dl, head_blocked, cycle):
    w = mesh.w
    held, wanted = {}, {}
    for node, ports in enumerate(mesh.in_vc):
        for port, vcl in ports.items():
            for v, vc in enumerate(vcl):
                if vc.owner in dl and port != "L":
                    # this input VC is the end of the link from the neighbour
                    # in direction `port`, which sends towards OPPOSITE[port]
                    up = mesh.neighbor[(node, port)]
                    held.setdefault(vc.owner, []).append(
                        ch_label(w, (up, OPPOSITE[port], 0)) + " vc%d" % v)
                if vc.buf and vc.out is None and vc.buf[0][1] == 0 \
                        and vc.buf[0][0] in dl:
                    pkt = packets[vc.buf[0][0]]
                    wanted[pkt.id] = ["%s vc%d" % (ch_label(w, (node, d2, 0)), v2)
                                      for d2, v2 in mesh.candidates(pkt, node)]
    edges = [[p, q] for p in sorted(dl) for q in sorted(head_blocked[p])
             if q in dl]
    return {"cycle": cycle, "packets": sorted(dl), "wait_for": edges,
            "held": held, "wanted": wanted}


def _frame(mesh, packets, cycle, link_moves, head_blocked, src_queue):
    bufs = []
    for node, ports in enumerate(mesh.in_vc):
        for port, vcl in ports.items():
            for v, vc in enumerate(vcl):
                if vc.buf or vc.owner is not None:
                    bufs.append([node, port, v, vc.owner,
                                 [[pid, idx] for pid, idx in vc.buf]])
    return {"c": cycle, "bufs": bufs, "moves": link_moves,
            "blocked": sorted(head_blocked),
            "queued": [len(q) for q in src_queue],
            "done": [p.id for p in packets if p.done_cycle is not None
                     and p.done_cycle <= cycle]}


def main():
    print("Wormhole switching in a 2-D mesh (functional simulation)\n")
    runs = [
        ("normal delivery, XY", dict(pattern="single", src=0, dst=15,
                                     npackets=1, length=4)),
        ("congestion (hotspot)", dict(pattern="hotspot", dst=5, npackets=16,
                                      rate=0.5)),
        ("cycle, mixed XY/YX, 1 VC", dict(pattern="cycle", routing="xy-yx")),
        ("cycle, XY routing", dict(pattern="cycle", routing="xy")),
        ("cycle, mixed, 2 VCs by class", dict(pattern="cycle",
                                              routing="xy-yx", vcs=2,
                                              vc_policy="class", npackets=8)),
        ("cycle, mixed, 2 VCs any", dict(pattern="cycle", routing="xy-yx",
                                         vcs=2, npackets=8)),
    ]
    print("  %-30s %9s %8s %8s %8s %s" % ("scenario", "delivered", "cycles",
                                          "avg lat", "blocked", "deadlock"))
    for name, kw in runs:
        r = simulate(**kw)
        m = r["metrics"]
        print("  %-30s %4d/%-4d %8d %8s %8d %s" % (
            name, m["delivered"], m["packets"], m["cycles"],
            m["avg_latency"], m["blocked_cycles"],
            "YES: packets %s" % r["deadlock"]["packets"] if m["deadlock"]
            else "no"))
    print("\nTextbook exercise 13: 10 flits over 5 hops take 5 x 10 = 50 cycles")
    print("with store-and-forward but 5 + 10 - 1 = 14 with wormhole switching.")


if __name__ == "__main__":
    main()
