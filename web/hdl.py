"""
hdl.py - extract an educational structural model from the VHDL sources.

The web laboratory shows three linked views of the Chapter 2-3 hardware: the
waveform, a block diagram and the VHDL source. This module produces the data
for the last two by reading the real .vhd files, so the diagram always matches
the code that GHDL simulates. For every entity it extracts:

  * ports, generics and internal signals (name, direction, width, line),
  * the concurrent statements of the architecture, each of which becomes one
    diagram node:
        instance  label : entity work.X port map (...)     -> a sub-block
        assign    target <= expression;                    -> a logic node
        process   process (...) ... end process;           -> a process node
    with the signals each node reads and drives, and its source lines.

It is NOT a VHDL parser: it understands the small, regular subset used in this
repository (one statement style per construct, `entity work.X` instantiation,
`for ... generate`). web/tests/test_hdl.py checks the result against the
expected hierarchy and against GHDL's own view of the design, so a source
change that this module cannot handle fails the tests instead of silently
drawing a wrong diagram.

Explanations (what a signal means, what a block is for) are written by hand
in hdl_notes.py and merged in here.

Standard library only.
"""
from __future__ import annotations

import os
import re

import hdl_notes

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (chapter, folder) - every .vhd file in these folders is read.
VHDL_DIRS = [(2, "02-digital-logic/vhdl"), (3, "03-microarchitecture/vhdl")]

_IDENT = re.compile(r"[A-Za-z_]\w*")
_LITERAL = re.compile(r"[xXbBoO]?\"[^\"]*\"|'.'")


# ===========================================================================
# Small text helpers
# ===========================================================================
def _strip_comment(line):
    i = line.find("--")
    return line if i < 0 else line[:i]


def _matching_paren(text, start):
    """Index of the ')' matching the '(' at text[start]."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return len(text) - 1


def _split_top(text, sep):
    """Split on `sep` outside parentheses."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _paren_block(text, keyword):
    """Contents of `keyword ( ... )` in text, or None."""
    m = re.search(r"\b%s\s*\(" % keyword, text, re.I)
    if not m:
        return None
    open_i = m.end() - 1
    return text[open_i + 1:_matching_paren(text, open_i)]


def _type_width(typ):
    """(width or None, short type text) for a VHDL type string."""
    t = " ".join(typ.split())
    low = t.lower()
    if low == "std_logic":
        return 1, t
    if low == "word":
        return 16, t
    m = re.match(r"std_logic_vector\s*\(\s*(.+?)\s+downto\s+(.+?)\s*\)$", low)
    if m:
        try:
            return int(m.group(1)) - int(m.group(2)) + 1, t
        except ValueError:
            return None, t
    return None, t


def _names_in(expr, nets):
    """Net ids referenced in an expression, in order, without duplicates."""
    seen = []
    for ident in _IDENT.findall(_LITERAL.sub(" ", expr)):
        low = ident.lower()
        if low in nets and low not in seen:
            seen.append(low)
    return seen


def _pretty_slice(s):
    s = " ".join((s or "").split())
    return re.sub(r"\s+downto\s+", ":", s, flags=re.I)


def _split_statements(text, base_line):
    """Split architecture-body text into concurrent statements.

    Returns [(statement_text, first_line, last_line)] with 0-based lines.
    A statement ends at a ';' outside parentheses, except inside
    process ... end process and generate ... end generate.
    """
    out, buf, start, depth, line = [], "", None, 0, base_line
    for ch in text:
        if start is None and not ch.isspace():
            start = line
        if start is not None:
            buf += ch
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == ";" and depth == 0 and not _block_open(buf):
            out.append((buf, start, line))
            buf, start = "", None
        if ch == "\n":
            line += 1
    return out


def _block_open(buf):
    low = buf.lower()
    for kw in ("process", "generate"):
        n_all = len(re.findall(r"\b%s\b" % kw, low))
        n_end = len(re.findall(r"\bend\s+%s\b" % kw, low))
        if n_all - 2 * n_end > 0:
            return True
    return False


# ===========================================================================
# Parsing one file
# ===========================================================================
def _parse_decls(text, with_dir):
    """Parse 'a, b : in std_logic; y : out word' into dicts."""
    items = []
    for part in _split_top(text, ";"):
        if ":" not in part:
            continue
        names, rest = part.split(":", 1)
        rest = rest.split(":=")[0].strip()
        direction = ""
        if with_dir:
            m = re.match(r"(in|out|inout|buffer)\b\s*(.*)", rest, re.I | re.S)
            if m:
                direction, rest = m.group(1).lower(), m.group(2)
        width, typ = _type_width(rest)
        for name in names.split(","):
            name = name.strip()
            if name:
                items.append({"name": name, "id": name.lower(),
                              "dir": direction, "width": width, "type": typ})
    return items


def _find_line(code, first, last, name):
    pat = re.compile(r"\b%s\b" % re.escape(name), re.I)
    for i in range(first, last + 1):
        if pat.search(code[i]):
            return i + 1
    return first + 1


def _parse_file(rel, chapter):
    with open(os.path.join(REPO_ROOT, rel), "r", encoding="utf-8") as f:
        lines = f.read().split("\n")
    code = [_strip_comment(l) for l in lines]
    entities = []

    for i, line in enumerate(code):
        m = re.match(r"\s*entity\s+(\w+)\s+is\b", line, re.I)
        if not m:
            continue
        name = m.group(1)
        ent_end = next(j for j in range(i, len(code))
                       if re.search(r"\bend\s+(entity|%s)\b" % name, code[j], re.I))
        arch_pat = re.compile(r"\s*architecture\s+(\w+)\s+of\s+%s\s+is\b" % name,
                              re.I)
        arch_start = next(j for j in range(ent_end, len(code))
                          if arch_pat.match(code[j]))
        arch_name = arch_pat.match(code[arch_start]).group(1)
        arch_end = next(j for j in range(arch_start, len(code))
                        if re.match(r"\s*end\s+(architecture|%s)\b" % arch_name,
                                    code[j], re.I))
        begin = next(j for j in range(arch_start, arch_end)
                     if re.match(r"begin\b", code[j], re.I))

        # The excerpt starts with the comment / library lines above the entity.
        src_start = i
        j = i - 1
        while j >= 0 and (not code[j].strip() or
                          re.match(r"\s*(library|use)\b", code[j], re.I)):
            if lines[j].strip():
                src_start = j
            j -= 1

        header = "\n".join(code[i:ent_end + 1])
        ports = _parse_decls(_paren_block(header, "port") or "", True)
        generics = _parse_decls(_paren_block(header, "generic") or "", False)
        for p in ports + generics:
            p["line"] = _find_line(code, i, ent_end, p["name"])

        signals, constants = [], []
        for j in range(arch_start + 1, begin):
            m = re.match(r"\s*signal\s+([\w,\s]+?)\s*:\s*([^;]+)", code[j], re.I)
            if m:
                for s in _parse_decls(m.group(1) + ":" + m.group(2), False):
                    s["line"] = j + 1
                    signals.append(s)
            m = re.match(r"\s*constant\s+(\w+)", code[j], re.I)
            if m:
                constants.append(m.group(1).lower())

        ent = {
            "name": name, "file": rel, "chapter": chapter, "arch": arch_name,
            "testbench": not ports,
            "src": [src_start + 1, arch_end + 1],
            "regions": _regions(lines, src_start, i, ent_end, arch_start,
                                begin, arch_end),
            "ports": ports, "generics": generics, "signals": signals,
            "constants": constants,
        }
        nets = {n["id"] for n in ports + generics + signals}
        body = "\n".join(code[begin + 1:arch_end])
        ent["nodes"] = _parse_body(body, begin + 1, nets, ent["testbench"])
        entities.append(ent)
    return lines, entities


def _regions(lines, src_start, ent_start, ent_end, arch_start, begin, arch_end):
    """Foldable regions of the excerpt (1-based, inclusive)."""
    regions = []
    if ent_start > src_start:
        regions.append({"kind": "header", "label": "comments and libraries",
                        "from": src_start + 1, "to": ent_start})
    if ent_end > ent_start:
        regions.append({"kind": "entity", "label": "entity (the interface)",
                        "from": ent_start + 1, "to": ent_end + 1})
    if begin > arch_start + 1:
        regions.append({"kind": "decl", "label": "internal signal declarations",
                        "from": arch_start + 2, "to": begin})
    regions.append({"kind": "body", "label": "architecture body",
                    "from": begin + 2, "to": arch_end})
    return regions


# ===========================================================================
# Architecture body -> nodes
# ===========================================================================
def _parse_body(text, base_line, nets, testbench, gen=None):
    nodes = []
    counts = {}

    def unique(node_id):
        counts[node_id] = counts.get(node_id, 0) + 1
        return node_id if counts[node_id] == 1 else "%s#%d" % (node_id,
                                                               counts[node_id])

    for stmt, first, last in _split_statements(text, base_line):
        flat = " ".join(stmt.split())
        low = flat.lower()
        lines = [first + 1, last + 1]

        # ---- for ... generate: parse the statements inside it ------------
        m = re.match(r"(\w+)\s*:\s*for\s+(\w+)\s+in\s+(\S+)\s+to\s+(\S+)\s+"
                     r"generate\b", flat, re.I)
        if m:
            g_open = re.search(r"\bgenerate\b", stmt, re.I).end()
            g_close = [x.start() for x in
                       re.finditer(r"\bend\s+generate\b", stmt, re.I)][-1]
            inner_base = first + stmt[:g_open].count("\n")
            info = {"label": m.group(1).lower(), "var": m.group(2),
                    "from": m.group(3), "to": m.group(4), "lines": lines}
            try:
                info["count"] = int(m.group(4)) - int(m.group(3)) + 1
            except ValueError:
                info["count"] = None
            nodes += _parse_body(stmt[g_open:g_close], inner_base, nets,
                                 testbench, info)
            continue

        node = {"lines": lines, "code": stmt.strip(), "inputs": [],
                "outputs": [], "clocked": False}
        if gen:
            node["gen"] = gen

        # ---- process -------------------------------------------------------
        m = re.match(r"(?:(\w+)\s*:\s*)?process\b", flat, re.I)
        if m:
            node["kind"] = "process"
            node["clocked"] = "rising_edge" in low or "falling_edge" in low
            targets, reads = _process_io(stmt, nets)
            if testbench:           # a testbench "reads" only what it checks
                reads = [n for n in reads if n not in targets]
            node["id"] = unique((m.group(1) or
                                 ("stimulus" if testbench else
                                  "process_" + "_".join(targets[:2]))).lower())
            node["label"] = ("stimulus + checks" if testbench else
                             "clocked process" if node["clocked"]
                             else "process")
            node["inputs"] = [{"pin": n, "net": n, "slice": ""} for n in reads]
            node["outputs"] = [{"pin": n, "net": n, "slice": ""}
                               for n in targets]
            nodes.append(node)
            continue

        # ---- instance ------------------------------------------------------
        m = re.match(r"(\w+)\s*:\s*entity\s+work\.(\w+)", flat, re.I)
        if m:
            node["kind"] = "instance"
            node["id"] = unique(m.group(1).lower())
            node["label"] = m.group(1)
            node["entity"] = m.group(2).lower()
            node["assoc"] = []          # resolved to inputs/outputs later
            for part in _split_top(_paren_block(flat, r"port\s+map") or "", ","):
                formal, actual = (part.split("=>", 1) if "=>" in part
                                  else ("", part))
                node["assoc"].append((formal.strip().lower(), actual.strip()))
            node["generic_map"] = _paren_block(flat, r"generic\s+map") or ""
            node["_nets"] = nets
            nodes.append(node)
            continue

        # ---- concurrent signal assignment -----------------------------------
        m = re.match(r"(\w+)\s*(\(.*?\))?\s*<=\s*(.*);$", flat, re.S)
        if m and m.group(1).lower() in nets:
            target = m.group(1).lower()
            node["kind"] = "assign"
            node["id"] = unique("=" + target)
            node["label"] = _assign_label(m.group(3))
            node["outputs"] = [{"pin": target, "net": target,
                                "slice": _pretty_slice(m.group(2))}]
            node["inputs"] = [{"pin": n, "net": n, "slice": ""}
                              for n in _names_in(m.group(3), nets)]
            nodes.append(node)
    return nodes


def _assign_label(expr):
    """A short symbol for the kind of logic an assignment describes."""
    if re.fullmatch(r"\s*'1'\s+when\b.*\belse\s+'0'\s*", expr, re.I | re.S):
        return "condition"
    low = " " + _LITERAL.sub(" 0 ", expr).lower() + " "
    if re.fullmatch(r"\s*\w+\s*(\([^()]*\))?\s*", low):
        return "wire"
    if not _IDENT.search(low.replace(" others ", " ")):
        return "constant"
    if " when " in low:
        return "select"
    for kw, label in ((" + ", "+"), (" xor ", "XOR"), (" and ", "AND"),
                      (" or ", "OR"), (" not ", "NOT")):
        if kw in low.replace("(", " ( "):
            return label
    return "logic"


def _process_io(stmt, nets):
    """(signals assigned, signals read) inside a process."""
    body = _LITERAL.sub(" ", stmt)
    targets, reads = [], []
    fragments = re.split(r";|\bthen\b|\belse\b|\bbegin\b|\bloop\b|\bis\b",
                         body, flags=re.I)
    for frag in fragments:
        m = re.match(r"\s*(\w+)\s*(\([^<]*?\))?\s*<=(.*)", frag, re.S)
        if m and m.group(1).lower() in nets:
            if m.group(1).lower() not in targets:
                targets.append(m.group(1).lower())
            frag = (m.group(2) or "") + " " + m.group(3)
        for n in _names_in(frag, nets):
            if n not in reads:
                reads.append(n)
    return targets, reads


# ===========================================================================
# Whole design
# ===========================================================================
def _resolve_instances(entities):
    """Turn port-map associations into node inputs/outputs."""
    for ent in entities.values():
        ent["children"] = []
        for node in ent["nodes"]:
            if node["kind"] != "instance":
                continue
            nets = node.pop("_nets")
            child = entities.get(node["entity"])
            ports = child["ports"] if child else []
            if child and child["name"] not in ent["children"]:
                ent["children"].append(child["name"])
            node["clocked"] = any(p["id"] in ("clk", "clock") for p in ports)
            node["consts"] = []
            for idx, (formal, actual) in enumerate(node.pop("assoc")):
                if not formal and idx < len(ports):
                    formal = ports[idx]["id"]          # positional association
                port = next((p for p in ports if p["id"] == formal), None)
                m = re.fullmatch(r"(\w+)\s*(\(.*\))?", actual, re.S)
                if m and m.group(1).lower() in nets:
                    refs = [(m.group(1).lower(), _pretty_slice(m.group(2)))]
                else:
                    refs = [(n, "") for n in _names_in(actual, nets)]
                    if not refs:
                        node["consts"].append({"pin": formal, "value": actual})
                side = "outputs" if port and port["dir"] == "out" else "inputs"
                for net, sl in refs:
                    node[side].append({"pin": formal, "net": net, "slice": sl})
    for ent in entities.values():
        ent["parents"] = sorted(e["name"] for e in entities.values()
                                if ent["name"] in e["children"])


def _apply_notes(ent):
    note = hdl_notes.NOTES.get(ent["name"].lower(), {})
    ent["title"] = note.get("title", ent["name"])
    ent["summary"] = note.get("summary", "")
    ent["structure"] = note.get("structure", "")
    sig_notes = note.get("signals", {})
    for n in ent["ports"] + ent["generics"] + ent["signals"]:
        n["desc"] = sig_notes.get(n["id"], "")
    node_notes = note.get("nodes", {})
    for node in ent["nodes"]:
        extra = node_notes.get(node["id"], {})
        if isinstance(extra, str):
            extra = {"desc": extra}
        node["desc"] = extra.get("desc", "")
        if "label" in extra:
            node["label"] = extra["label"]
    ent["layout"] = note.get("layout", {})


_cache = {"stamp": None, "design": None}


def _source_files():
    files = []
    for chapter, folder in VHDL_DIRS:
        full = os.path.join(REPO_ROOT, folder)
        for name in sorted(os.listdir(full)):
            if name.endswith(".vhd"):
                files.append((chapter, folder + "/" + name))
    return files


def design():
    """The structural model of every VHDL entity (cached until a file changes).

    {"entities": {name: {...}}, "files": {path: [source lines]}}
    """
    files = _source_files()
    stamp = tuple((rel, os.path.getmtime(os.path.join(REPO_ROOT, rel)))
                  for _, rel in files)
    if _cache["stamp"] == stamp:
        return _cache["design"]

    entities, sources = {}, {}
    for chapter, rel in files:
        lines, ents = _parse_file(rel, chapter)
        sources[rel] = lines
        for e in ents:
            entities[e["name"].lower()] = e
    _resolve_instances(entities)
    for e in entities.values():
        _apply_notes(e)
    _cache["stamp"] = stamp
    _cache["design"] = {"entities": entities, "files": sources}
    return _cache["design"]


if __name__ == "__main__":          # quick look:  python3 web/hdl.py [entity]
    import sys
    d = design()["entities"]
    for name in (sys.argv[1:] or sorted(d)):
        e = d[name]
        print("%s (%s, lines %d-%d)" % (e["name"], e["file"], *e["src"]))
        for n in e["nodes"]:
            print("   %-9s %-22s in=%s out=%s" % (
                n["kind"], n["id"],
                [i["net"] + i["slice"] for i in n["inputs"]],
                [o["net"] + o["slice"] for o in n["outputs"]]))
