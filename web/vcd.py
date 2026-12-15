"""
vcd.py - a small, dependency-free VCD (Value Change Dump) parser.

GHDL writes a .vcd file when a simulation is run with --vcd=file.vcd. This
module turns that text file into a compact, JSON-serialisable dictionary that
the browser waveform viewer (static/js/wave.js) can draw. It is the headless
replacement for loading the .vcd into GTKWave.

Only the subset of VCD that GHDL emits is supported (scopes, scalar and vector
`wire` variables, `#time` markers, scalar and `b...` vector value changes).

The result looks like:

    {
      "timescale_fs": 1000000,          # one VCD tick in femtoseconds
      "end_time": 4022000000,           # last timestamp (in ticks)
      "signals": [
         {"id": "!", "name": "clk", "path": "tb_sum", "width": 1},
         {"id": "#", "name": "pc",  "path": "tb_sum/dut", "width": 15},
         ...
      ],
      "changes": {"!": [[0,"0"],[5000000,"1"],...], "#": [[0,"000...0"],...]}
    }

Vector values are zero-padded to the signal width so the front end can show
them directly in binary / decimal / hex.
"""
from __future__ import annotations

_UNIT_TO_FS = {
    "s": 10 ** 15, "ms": 10 ** 12, "us": 10 ** 9,
    "ns": 10 ** 6, "ps": 10 ** 3, "fs": 1,
}


def _parse_timescale(tokens):
    """tokens like ['1', 'ns'] or ['1ns'] -> femtoseconds per tick."""
    text = "".join(tokens).strip()
    num = ""
    unit = ""
    for ch in text:
        if ch.isdigit():
            num += ch
        else:
            unit += ch
    unit = unit.strip()
    mult = _UNIT_TO_FS.get(unit, 1)
    return int(num or "1") * mult


def parse_vcd(path, max_signals=400, max_changes_per_signal=20000):
    """Parse a VCD file into a dict (see module docstring).

    The limits keep the JSON payload bounded for the browser; if a signal has
    more changes than the limit, extra changes are dropped and the signal is
    flagged as truncated.
    """
    timescale_fs = 1
    signals = []          # list of signal dicts in declaration order
    by_id = {}            # vcd id -> signal dict
    scope = []            # current hierarchical scope stack
    changes = {}          # vcd id -> list of [time, value]
    widths = {}           # vcd id -> width
    truncated = set()
    end_time = 0
    total_signals = 0

    in_defs = True
    with open(path, "r", errors="replace") as f:
        pending = []
        for raw in f:
            line = raw.strip()
            if not line:
                continue

            if in_defs:
                parts = line.split()
                kw = parts[0]
                if kw == "$timescale":
                    # value may be on same line or following lines until $end
                    body = parts[1:]
                    if body and body[-1] == "$end":
                        body = body[:-1]
                    timescale_fs = _parse_timescale(body) if body else 1
                elif kw == "$scope":
                    # $scope module <name> $end
                    if len(parts) >= 3:
                        scope.append(parts[2])
                elif kw == "$upscope":
                    if scope:
                        scope.pop()
                elif kw == "$var":
                    # $var wire <size> <id> <name> [range] $end
                    size = int(parts[2])
                    vid = parts[3]
                    # GHDL appends the bit range to vector names, e.g.
                    # "x[15:0]"; keep just the identifier (width carries the
                    # range). Names are lowercased (VHDL is case-insensitive).
                    name = parts[4].split("[")[0]
                    sig = by_id.get(vid)
                    if sig is None:
                        sig = {
                            "id": vid,
                            "name": name,
                            "path": "/".join(scope),
                            "width": size,
                        }
                        by_id[vid] = sig
                        signals.append(sig)
                        changes[vid] = []
                        widths[vid] = size
                elif kw == "$enddefinitions":
                    in_defs = False
                    total_signals = len(signals)
                    if len(signals) > max_signals:
                        # Bound the payload. Keep the signals nearest the top
                        # of the hierarchy (a deep design such as add16 has
                        # thousands of gate-level wires), in file order.
                        by_depth = sorted(signals,
                                          key=lambda s: s["path"].count("/"))
                        keep = {s["id"] for s in by_depth[:max_signals]}
                        for s in signals:
                            if s["id"] not in keep:
                                changes.pop(s["id"], None)
                        signals[:] = [s for s in signals if s["id"] in keep]
                continue

            # ---- value-change section ----
            c0 = line[0]
            if c0 == "#":
                t = int(line[1:])
                end_time = max(end_time, t)
                pending = [t]
            elif c0 in "01xXzZ":
                # scalar change: <value><id>
                val = c0.lower()
                vid = line[1:]
                _record(changes, widths, truncated, vid, pending, val,
                        max_changes_per_signal)
            elif c0 in "bB":
                # vector change: b<bits> <id>
                sp = line.split()
                bits = sp[0][1:]
                vid = sp[1] if len(sp) > 1 else ""
                w = widths.get(vid, len(bits))
                # VCD drops leading zeros; left-pad (x/z extend with themselves
                # per the spec, but zero-pad is the common, readable choice).
                pad = "0" if bits[:1] not in ("x", "z") else bits[0]
                val = bits.rjust(w, pad)[-w:] if w else bits
                _record(changes, widths, truncated, vid, pending, val,
                        max_changes_per_signal)
            elif c0 in "rR":
                pass  # real values: not used by these digital designs
            # ignore $dumpvars/$end markers in the data section

    # current simulation time of last marker
    cur = pending[0] if pending else end_time
    end_time = max(end_time, cur)

    for s in signals:
        s["truncated"] = s["id"] in truncated

    return {
        "total_signals": total_signals,
        "timescale_fs": timescale_fs,
        "end_time": end_time,
        "signals": signals,
        "changes": changes,
    }


def _record(changes, widths, truncated, vid, pending, val, limit):
    if vid not in changes:
        return
    t = pending[0] if pending else 0
    lst = changes[vid]
    if len(lst) >= limit:
        truncated.add(vid)
        return
    # collapse repeated identical values at the same logical step
    if lst and lst[-1][1] == val:
        return
    lst.append([t, val])
