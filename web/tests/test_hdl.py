"""
Tests for the structural model behind the Diagram / HDL Code views
(web/hdl.py, web/hdl_notes.py, GET /api/hdl).

Run:  python3 web/tests/test_hdl.py        (or: make test-web)

They check the three links the laboratory depends on:
  * model -> VHDL    the parsed hierarchy is the one written in the sources,
                     and every block points at real source lines;
  * notes -> model   every hand-written explanation refers to a signal or
                     block that exists (a renamed signal fails here);
  * model -> GHDL    every signal in a simulated waveform is found in the
                     model under the same hierarchical name, so a click on a
                     waveform row can always be shown in the diagram.

The last group needs GHDL and is skipped if it is not installed.
Uses only the standard library (unittest). Exits non-zero on any failure.
"""
import json
import os
import shutil
import sys
import unittest

WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

import api                        # noqa: E402
import experiments                # noqa: E402
import hdl                        # noqa: E402
import hdl_notes                  # noqa: E402

# Sub-components each design is built from, as written in the VHDL sources.
HIERARCHY = {
    "nand_gate": [], "not_gate": ["nand_gate"],
    "and_gate": ["nand_gate", "not_gate"],
    "or_gate": ["nand_gate", "not_gate"],
    "xor_gate": ["nand_gate"],
    "mux": ["and_gate", "not_gate", "or_gate"],
    "dmux": ["and_gate", "not_gate"],
    "half_adder": ["and_gate", "xor_gate"],
    "full_adder": ["half_adder", "or_gate"],
    "add16": ["full_adder"], "inc16": ["add16"],
    "hack_cpu": ["alu16", "pc16", "reg16"],
    "computer": ["hack_cpu", "ram16", "rom16"],
}
# Described directly (no sub-components).
LEAVES = ["mux16", "alu16", "dff", "bit_reg", "reg16", "pc16", "ram16", "rom16"]
TESTBENCHES = ["tb_gates", "tb_mux", "tb_adders", "tb_alu", "tb_sequential",
               "tb_memory", "tb_add", "tb_sum"]


class ModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = hdl.design()
        cls.ents = cls.design["entities"]

    def test_all_components_found(self):
        for name in list(HIERARCHY) + LEAVES + TESTBENCHES:
            self.assertIn(name, self.ents)
        for name in TESTBENCHES:
            self.assertTrue(self.ents[name]["testbench"], name)

    def test_hierarchy_matches_sources(self):
        for name, children in HIERARCHY.items():
            self.assertEqual(sorted(self.ents[name]["children"]), children, name)
        for name in LEAVES:
            self.assertEqual(self.ents[name]["children"], [], name)

    def test_instances_resolve_and_are_fully_connected(self):
        for ent in self.ents.values():
            for node in ent["nodes"]:
                if node["kind"] != "instance":
                    continue
                where = "%s.%s" % (ent["name"], node["id"])
                child = self.ents.get(node["entity"])
                self.assertIsNotNone(child, where + ": unknown entity")
                pins = {p["pin"] for p in node["inputs"] + node["outputs"]}
                pins |= {c["pin"] for c in node.get("consts", [])}
                ports = {p["id"] for p in child["ports"]}
                self.assertEqual(pins, ports, where + ": port map")

    def test_every_connection_names_a_declared_signal(self):
        for ent in self.ents.values():
            known = {s["id"] for s in ent["ports"] + ent["signals"]}
            known |= {g["id"] for g in ent["generics"]}
            known |= set(ent["constants"])
            for node in ent["nodes"]:
                for p in node["inputs"] + node["outputs"]:
                    self.assertIn(p["net"], known,
                                  "%s.%s" % (ent["name"], node["id"]))

    def test_every_output_and_internal_signal_has_a_driver(self):
        for ent in self.ents.values():
            driven = {p["net"] for n in ent["nodes"] for p in n["outputs"]}
            for s in ent["ports"] + ent["signals"]:
                if s.get("dir") == "in":
                    continue
                self.assertIn(s["id"], driven, "%s.%s" % (ent["name"], s["id"]))

    def test_blocks_point_at_their_source_lines(self):
        files = self.design["files"]
        for ent in self.ents.values():
            lines = files[ent["file"]]
            first, last = ent["src"]
            self.assertIn("entity " + ent["name"],
                          " ".join(lines[first - 1:last]).lower())
            for node in ent["nodes"]:
                a, b = node["lines"]
                self.assertTrue(first <= a <= b <= last, node["id"])
                text = " ".join(lines[a - 1:b]).lower()
                if node["kind"] == "instance":
                    self.assertIn(node["entity"], text)
                elif node["kind"] == "assign":
                    self.assertIn(node["outputs"][0]["net"], text)

    def test_notes_refer_to_existing_signals_and_blocks(self):
        for name, note in hdl_notes.NOTES.items():
            self.assertIn(name, self.ents, "note for unknown entity")
            ent = self.ents[name]
            signals = {s["id"] for s in ent["ports"] + ent["signals"]}
            signals |= {g["id"] for g in ent["generics"]}
            nodes = {n["id"] for n in ent["nodes"]}
            for key in note.get("signals", {}):
                self.assertIn(key, signals, "%s: signal note" % name)
            for key in note.get("nodes", {}):
                self.assertIn(key, nodes, "%s: block note" % name)
            for key in note.get("layout", {}):
                if key.startswith("port:"):
                    self.assertIn(key[5:], signals, "%s: layout" % name)
                else:
                    self.assertIn(key, nodes, "%s: layout" % name)
            if "layout" in note:      # a hand layout must place every block
                self.assertEqual(nodes - set(note["layout"]), set(), name)

    def test_every_design_has_an_explanation(self):
        for ent in self.ents.values():
            self.assertTrue(ent["title"] and ent["summary"], ent["name"])

    def test_api_route(self):
        status, ctype, body = api.dispatch("GET", "/api/hdl", b"")
        self.assertEqual(status, 200)
        self.assertIn("application/json", ctype)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.assertIn("hack_cpu", json.loads(body)["entities"])

    def test_experiments_are_marked(self):
        marked = {e["id"] for e in experiments.public_list() if e.get("hdl")}
        self.assertEqual(marked, {"ch2_waveform", "ch3_cpu", "ch3_waveform"})
        for exp_id in marked:
            theory = experiments.THEORY[exp_id]
            for key in ("structure", "propagation", "hdl_map", "waveform_link"):
                self.assertTrue(theory.get(key), "%s: theory.%s" % (exp_id, key))


@unittest.skipUnless(shutil.which("ghdl"), "GHDL is not installed")
class WaveformLinkTest(unittest.TestCase):
    """The model's hierarchical names are the ones GHDL writes to the VCD."""

    @classmethod
    def setUpClass(cls):
        cls.ents = hdl.design()["entities"]

    def scopes(self, tb):
        """{VCD scope path: entity} for every instance below testbench tb."""
        found = {}

        def walk(path, ent):
            found[path] = ent
            for node in ent["nodes"]:
                if node["kind"] != "instance":
                    continue
                child = self.ents[node["entity"]]
                gen = node.get("gen")
                if gen:
                    for k in range(gen["count"]):
                        walk("%s/%s(%d)/%s" % (path, gen["label"], k, node["id"]), child)
                else:
                    walk(path + "/" + node["id"], child)
        walk(tb, self.ents[tb])
        return found

    def check(self, exp_id, tb):
        out = experiments.run_experiment(experiments.BY_ID[exp_id], {"tb": tb})
        self.assertTrue(out["ok"], out.get("stderr"))
        vcd = out["vcd"]
        scopes = self.scopes(tb)
        seen = set()
        for sig in vcd["signals"]:                 # waveform -> diagram
            ent = scopes.get(sig["path"])
            self.assertIsNotNone(ent, "VCD scope not in model: " + sig["path"])
            names = {s["id"] for s in ent["ports"] + ent["signals"]}
            self.assertIn(sig["name"], names, sig["path"])
            seen.add((sig["path"], sig["name"]))
        if vcd["total_signals"] == len(vcd["signals"]):   # diagram -> waveform
            for path, ent in scopes.items():
                for s in ent["ports"] + ent["signals"]:
                    if s["type"].startswith(("std_logic", "unsigned")):
                        self.assertIn((path, s["id"]), seen)

    def test_chapter2_testbenches(self):
        for tb in TESTBENCHES[:6]:
            with self.subTest(tb=tb):
                self.check("ch2_waveform", tb)

    def test_chapter3_programs(self):
        for tb in TESTBENCHES[6:]:
            with self.subTest(tb=tb):
                self.check("ch3_waveform", tb)

    def test_cpu_trace_steps_carry_a_time(self):
        out = experiments.run_experiment(experiments.BY_ID["ch3_cpu"], {"tb": "tb_sum"})
        self.assertTrue(out["ok"])
        times = [s["time"] for s in out["trace"]["steps"]]
        self.assertEqual(times, sorted(times))
        self.assertIn("vcd", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
