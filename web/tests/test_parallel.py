"""
Tests for the Chapter 9 parallel-architecture laboratories.

Run:  python3 web/tests/test_parallel.py        (or: make test-web)

Covers the Python models in 09-parallel-architectures/ (MESI, wormhole
switching, GPU SIMT, HPC/HTC, SIMD model) - including the textbook exercises
they must reproduce - and their web API (every scenario preset, parameter
validation, the source-code endpoint). The C benchmarks (simd_bench,
false_sharing) are built and smoke-tested only where gcc and make exist;
otherwise those tests are reported as skipped.

Uses only the standard library (unittest). Exits non-zero on any failure.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(WEB)
CH9 = os.path.join(ROOT, "09-parallel-architectures")
sys.path.insert(0, WEB)
sys.path.insert(0, CH9)

import api                        # noqa: E402
import experiments                # noqa: E402
import hpc_htc                    # noqa: E402
import mesi                       # noqa: E402
import simd_model                 # noqa: E402
import simt                       # noqa: E402
import wormhole                   # noqa: E402

HAVE_C = bool(shutil.which("gcc") and shutil.which("make")) and os.name == "posix"


def run_api(exp_id, params):
    status, _ct, body = api.dispatch("POST", "/api/run/" + exp_id,
                                     json.dumps(params).encode())
    return status, json.loads(body)


class MesiTests(unittest.TestCase):
    def test_textbook_exercise_7(self):
        # P0 reads X: E. P1 reads X: S,S. P1 writes X: I,M. P0 reads X: S,S.
        run = mesi.run(mesi.parse_ops("P0 R 0x00; P1 R 0x00; P1 W 0x00 1; P0 R 0x00"), 2, 4)
        states = []
        for st in run["steps"]:
            line = {c: next((e["state"] for e in st["caches"][c] if e and e["line"] == 0), "I")
                    for c in (0, 1)}
            states.append((line[0], line[1]))
        self.assertEqual(states, [("E", "I"), ("S", "S"), ("I", "M"), ("S", "S")])
        last = run["steps"][-1]
        self.assertIn("Flush", [m["kind"] for m in last["messages"]])
        self.assertEqual(last["memory"][0]["data"][0], 1)      # written back

    def test_false_sharing_versus_padding(self):
        fs = mesi.scenario("false-sharing", 2, 4, 8)["stats"]
        pad = mesi.scenario("false-sharing-padded", 2, 4, 8)["stats"]
        self.assertGreater(fs["invalidations"], 10)
        self.assertGreater(fs["ownership_transfers"], 10)
        self.assertEqual(pad["invalidations"], 0)
        self.assertEqual(pad["ownership_transfers"], 0)

    def test_true_sharing_result_is_correct(self):
        # 4 cores x 3 rounds increment the SAME word: coherence keeps the count
        r = mesi.scenario("true-sharing", 4, 4, 3)
        owner = [e for c in r["final"]["caches"] for e in c if e and e["line"] == 0]
        self.assertEqual(len(owner), 1)
        self.assertEqual(owner[0]["state"], "M")
        self.assertEqual(owner[0]["data"][0], 12)
        self.assertGreater(r["stats"]["invalidations"], 0)

    def test_bad_operations_rejected(self):
        for bad in ("P9 R 0x00", "P0 X 0x00", "P0 R 0x03", "P0 W 0x00"):
            with self.assertRaises(ValueError):
                mesi.run(mesi.parse_ops(bad), 2, 4)


class WormholeTests(unittest.TestCase):
    def test_single_packet_latency(self):
        r = wormhole.simulate(w=4, h=4, pattern="single", src=0, dst=15,
                              npackets=1, length=10, buf=2, vcs=1, routing="xy")
        p = r["packets"][0]
        self.assertEqual(p["hops"], 6)
        # D + L - 1 pipelined cycles, plus injection and ejection
        self.assertEqual(p["latency"], p["hops"] + p["length"] - 1 + 2)
        self.assertIsNone(r["deadlock"])

    def test_cyclic_routing_deadlocks(self):
        r = wormhole.simulate(w=4, h=4, pattern="cycle", npackets=4, length=4,
                              buf=2, vcs=1, routing="xy-yx")
        self.assertIsNotNone(r["deadlock"])
        self.assertEqual(sorted(r["deadlock"]["packets"]), [0, 1, 2, 3])
        self.assertEqual(len(r["deadlock"]["wait_for"]), 4)
        self.assertFalse(r["cdg"]["acyclic"])
        self.assertLess(r["metrics"]["delivered"], 4)

    def test_xy_and_vc_classes_avoid_deadlock(self):
        for kw in ({"routing": "xy", "vcs": 1}, {"routing": "xy-yx", "vcs": 2, "vc_policy": "class"}):
            r = wormhole.simulate(w=4, h=4, pattern="cycle", npackets=8, length=4, buf=2, **kw)
            self.assertIsNone(r["deadlock"], kw)
            self.assertTrue(r["cdg"]["acyclic"], kw)
            self.assertEqual(r["metrics"]["delivered"], 8, kw)

    def test_congestion_is_not_deadlock(self):
        r = wormhole.simulate(w=4, h=4, pattern="hotspot", dst=5, npackets=12, length=4,
                              buf=2, vcs=1, routing="xy", rate=0.5)
        self.assertIsNone(r["deadlock"])
        self.assertGreater(r["metrics"]["blocked_cycles"], 0)
        self.assertEqual(r["metrics"]["delivered"], 12)

    def test_head_of_line_blocking_relieved_by_vcs(self):
        lat = {}
        for v in (1, 2):
            r = wormhole.simulate(w=4, h=3, pattern="hol", length=4, buf=2, vcs=v, routing="xy")
            self.assertIsNone(r["deadlock"])
            lat[v] = r["packets"][2]["latency"]          # packet B
        self.assertLess(lat[2], lat[1])

    def test_random_deadlock_preset(self):
        r = wormhole.simulate(w=4, h=4, pattern="uniform", npackets=64, length=8, buf=2,
                              vcs=1, routing="xy-yx", rate=0.5,
                              seed=experiments.RANDOM_DEADLOCK_SEED, max_cycles=600)
        self.assertIsNotNone(r["deadlock"])


class SimtTests(unittest.TestCase):
    def test_textbook_exercise_11_divergence(self):
        # 8 of 32 threads take the then-path: SIMD efficiency 50 %
        r = simt.simulate(kernel="branch", rows=1, cols=32, block_x=32, block_y=1,
                          warp_size=32, lanes=32, sms=1, split=8, mem_latency=0)
        div = [e for e in r["events"] if e["region"] in ("then", "else")]
        used = sum(e["mask"].count("1") for e in div)
        self.assertAlmostEqual(used / (32 * len(div)), 0.5)

    def test_every_element_mapped_once(self):
        r = simt.simulate(kernel="matadd", rows=10, cols=13, block_x=4, block_y=4)
        keys = {(e["row"], e["col"]) for e in r["elements"]}
        self.assertEqual(len(keys), 130)
        self.assertEqual(r["metrics"]["uncovered_elements"], 0)
        self.assertTrue(all(e["done"] is not None for e in r["elements"]))
        self.assertGreater(r["metrics"]["idle_lane_slots_bounds"], 0)   # 12 x 16 threads

    def test_too_small_grid_reported(self):
        r = simt.simulate(kernel="matadd", rows=8, cols=8, block_x=4, block_y=4,
                          grid_x=1, grid_y=1)
        self.assertEqual(r["metrics"]["uncovered_elements"], 48)


class HpcHtcTests(unittest.TestCase):
    def test_one_node_equals_total_work(self):
        r = hpc_htc.compare(nodes=1, work=960, imbalance_pct=10)
        self.assertAlmostEqual(r["hpc"]["makespan"], 960.0, places=6)

    def test_speedups_are_sane(self):
        r = hpc_htc.compare(nodes=8)
        for model in ("hpc", "htc"):
            self.assertGreater(r[model]["speedup"], 1)
            self.assertLessEqual(r[model]["speedup"], 8 + 1e-9)
        self.assertGreater(r["hpc"]["comm_fraction"], 0)
        effs = [x["hpc_efficiency"] for x in r["sweep"]]
        self.assertEqual(effs, sorted(effs, reverse=True))    # efficiency falls
        self.assertEqual(r["htc"]["jobs_completed"], r["params"]["njobs"])


class SimdModelTests(unittest.TestCase):
    def test_lane_trace_matches_c_data(self):
        tr = simd_model.lane_trace("add", "i16", 128, 2)
        self.assertEqual(tr["lanes"], 8)
        for st in tr["steps"]:
            for a, b, c in zip(st["a"], st["b"], st["c"]):
                self.assertEqual(c, simd_model.wrap("i16", a + b))

    def test_model_rows(self):
        m = simd_model.model("add", "f32", 4096, 1000, True)
        rows = {r["isa"]: r for r in m["results"]}
        self.assertAlmostEqual(rows["scalar"]["speedup"], 1.0)
        self.assertGreater(rows["avx2"]["speedup"], rows["sse"]["speedup"])
        self.assertFalse(rows["avx"]["supported"] and m["type"].startswith("i"))
        big = simd_model.model("add", "f32", 1 << 26, 1, True)
        self.assertNotEqual(big["level"], "L1 cache")
        mi = simd_model.model("add", "i32", 4096, 1, True)
        self.assertFalse({r["isa"]: r for r in mi["results"]}["avx"]["supported"])


class ApiTests(unittest.TestCase):
    CH9_IDS = ["ch9_amdahl", "ch9_mesi", "ch9_false_sharing", "ch9_simd", "ch9_simt",
               "ch9_hpc_htc", "ch9_topology", "ch9_wormhole"]

    def test_chapter_9_listed_in_order(self):
        status, _ct, body = api.dispatch("GET", "/api/experiments", b"")
        ids = [e["id"] for e in json.loads(body)["experiments"] if e["chapter"] == 9]
        self.assertEqual(ids, self.CH9_IDS)

    def test_every_json_preset_runs(self):
        for exp_id in ("ch9_mesi", "ch9_simt", "ch9_wormhole", "ch9_hpc_htc"):
            exp = experiments.BY_ID[exp_id]
            for preset in [{"label": "default", "params": {}}] + exp.get("presets", []):
                status, d = run_api(exp_id, preset["params"])
                self.assertEqual(status, 200, (exp_id, preset["label"], d))
                self.assertTrue(d["ok"], (exp_id, preset["label"]))

    def test_deadlock_presets_classified(self):
        exp = experiments.BY_ID["ch9_wormhole"]
        for preset in exp["presets"]:
            _s, d = run_api("ch9_wormhole", preset["params"])
            dead = d["data"]["deadlock"] is not None
            expect = preset["label"].startswith(("Deadlock", "Random traffic"))
            self.assertEqual(dead, expect, preset["label"])

    def test_simd_simulation_mode(self):
        status, d = run_api("ch9_simd", {"mode": "simulate", "kernel": "dot", "type": "f64"})
        self.assertEqual(status, 200)
        self.assertEqual(d["data"]["mode"], "simulate")
        self.assertIn("512", d["data"]["model"]["lanes"])

    def test_invalid_parameters_rejected(self):
        bad = [("ch9_wormhole", {"w": 1}), ("ch9_wormhole", {"routing": "zigzag"}),
               ("ch9_simt", {"lanes": 64, "warp_size": 32}), ("ch9_simt", {"block_x": 2048}),
               ("ch9_mesi", {"scenario": "custom", "ops": "P0 Q 0x00"}),
               ("ch9_simd", {"type": "f16"}), ("ch9_false_sharing", {"threads": 0}),
               ("ch9_hpc_htc", {"nodes": 0})]
        for exp_id, params in bad:
            status, d = run_api(exp_id, params)
            self.assertEqual(status, 400, (exp_id, params, d))
            self.assertFalse(d["ok"])

    def test_source_code_endpoint(self):
        status, _ct, body = api.dispatch("GET", "/api/code/ch9_wormhole", b"")
        self.assertEqual(status, 200)
        files = json.loads(body)["files"]
        self.assertTrue(any(f["path"].endswith("wormhole.py") and "def simulate" in f["text"]
                            for f in files))
        status, _ct, _b = api.dispatch("GET", "/api/code/../../etc/passwd", b"")
        self.assertEqual(status, 404)


@unittest.skipUnless(HAVE_C, "gcc/make not available")
class CBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["make", "-s", "-C", CH9, "simd_bench", "false_sharing"],
                       check=True, capture_output=True)

    def test_simd_bench_results_correct(self):
        for kernel, typ in (("add", "f32"), ("add", "i8"), ("dot", "f64"), ("image", "u8")):
            out = subprocess.run([os.path.join(CH9, "simd_bench"), "--kernel", kernel, "--type", typ,
                                  "--n", "4099", "--iters", "20", "--json"],
                                 check=True, capture_output=True, text=True).stdout
            res = json.loads(out)["results"]
            self.assertTrue(res[0]["available"])                 # scalar always runs
            for r in res:
                if r["available"]:
                    self.assertTrue(r["correct"], (kernel, typ, r["isa"]))
                else:
                    self.assertTrue(r["reason"])

    def test_scalar_reference_not_vectorised(self):
        r = subprocess.run(["make", "-s", "-C", CH9, "check-scalar"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK", r.stdout)

    def test_false_sharing_counts_correct(self):
        out = subprocess.run([os.path.join(CH9, "false_sharing"), "-t", "2", "-i", "200000",
                              "-l", "all", "--json"], check=True, capture_output=True, text=True).stdout
        d = json.loads(out)
        self.assertEqual({r["layout"] for r in d["results"]},
                         {"packed", "padded", "aligned", "local", "shared"})
        self.assertTrue(all(r["correct"] for r in d["results"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
