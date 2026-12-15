"""
Regression tests for the two web-server backends in web/server.py.

Run:  python3 web/tests/test_server.py        (or: make test-web)

The same HTTP-level checks run against
  * the Flask backend (through Flask's test client), and
  * the dependency-free standard-library backend (a real server on a free
    localhost port).
Both must route every /api/... request to api.dispatch. (The Flask backend
once served only /api/experiments and /api/run/..., so the processor
simulator's /api/arch/... requests failed with 404.)

If Flask is not installed, the Flask tests are reported as skipped, not failed.
Uses only the standard library (unittest). Exits non-zero on any failure.
"""
import http.client
import json
import os
import shutil
import sys
import threading
import unittest

# put web/ on the path so that 'import server' works from any directory
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

import server                     # noqa: E402

try:
    import flask                  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False

ARCHITECTURES = {"riscv", "teachsim", "mic1", "hack"}


class BackendTests:
    """HTTP checks shared by both backends. Subclasses implement request()."""

    def request(self, method, path, body=None):
        """Return (status, content_type, body_bytes)."""
        raise NotImplementedError

    def get_json(self, path, expect=200):
        st, ct, body = self.request("GET", path)
        self.assertEqual(st, expect, "%s -> %s %r" % (path, st, body[:200]))
        self.assertIn("application/json", ct)
        return json.loads(body)

    def post_json(self, path, payload, expect=200):
        st, ct, body = self.request("POST", path,
                                    json.dumps(payload).encode("utf-8"))
        self.assertEqual(st, expect, "%s -> %s %r" % (path, st, body[:200]))
        return json.loads(body)

    # ---- static files ---------------------------------------------------
    def test_index_page(self):
        st, ct, body = self.request("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", ct)
        self.assertIn(b"<html", body.lower())

    def test_static_asset(self):
        st, ct, _ = self.request("GET", "/css/style.css")
        self.assertEqual(st, 200)
        self.assertIn("text/css", ct)

    def test_missing_static_file(self):
        st, _, _ = self.request("GET", "/no-such-file.js")
        self.assertEqual(st, 404)

    def test_no_path_traversal(self):
        st, _, body = self.request("GET", "/../server.py")
        self.assertNotEqual(st, 200)
        self.assertNotIn(b"def main", body)

    # ---- experiments API -------------------------------------------------
    def test_experiment_list(self):
        data = self.get_json("/api/experiments")
        ids = {e["id"] for e in data["experiments"]}
        self.assertIn("ch9_amdahl", ids)
        self.assertIn("ch2_waveform", ids)

    def test_run_model_experiment(self):
        r = self.post_json("/api/run/ch9_amdahl", {})
        self.assertIsNot(r.get("ok"), False, r)

    def test_invalid_parameter_rejected(self):
        for bad in ({"size": "not-a-number"}, {"size": 10 ** 9}):
            st, _, body = self.request("POST", "/api/run/ch4_cache",
                                       json.dumps(bad).encode("utf-8"))
            self.assertEqual(st, 400, "%r -> %s %r" % (bad, st, body[:200]))

    def test_unknown_api_path(self):
        self.get_json("/api/does-not-exist", expect=404)

    # ---- multi-architecture simulator API (the Flask regression) ---------
    def test_architecture_list(self):
        data = self.get_json("/api/arch/list")
        self.assertEqual({a["id"] for a in data["architectures"]}, ARCHITECTURES)

    def test_architecture_metadata(self):
        for aid in sorted(ARCHITECTURES):
            meta = self.get_json("/api/arch/" + aid)
            self.assertTrue(meta.get("examples"), aid)

    def test_unknown_architecture(self):
        self.get_json("/api/arch/z80", expect=404)

    def test_run_functional_architectures(self):
        # Hack needs GHDL; the other three are pure-Python interpreters.
        for aid in ("riscv", "teachsim", "mic1"):
            meta = self.get_json("/api/arch/" + aid)
            source = meta["examples"][0]["source"]
            r = self.post_json("/api/arch/%s/run" % aid, {"source": source})
            self.assertIsNot(r.get("ok"), False, "%s: %s" % (aid, r))
            self.assertGreater(len(r["steps"]), 0, aid)

    @unittest.skipUnless(shutil.which("ghdl"), "GHDL not installed")
    def test_run_hack_in_ghdl(self):
        meta = self.get_json("/api/arch/hack")
        source = meta["examples"][0]["source"]
        r = self.post_json("/api/arch/hack/run", {"source": source})
        self.assertIsNot(r.get("ok"), False, r)
        self.assertGreater(len(r["steps"]), 0)

    def test_invalid_json_body(self):
        st, _, body = self.request("POST", "/api/arch/riscv/run", b"{not json")
        self.assertEqual(st, 400, body)


@unittest.skipUnless(HAVE_FLASK, "Flask not installed (optional backend)")
class FlaskBackendTest(BackendTests, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = server.create_flask_app().test_client()

    def request(self, method, path, body=None):
        r = self.client.open(path, method=method, data=body,
                             content_type="application/json")
        return r.status_code, r.content_type or "", r.get_data()


class StdlibBackendTest(BackendTests, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.create_stdlib_server("127.0.0.1", 0, quiet=True)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        try:
            headers = {"Content-Type": "application/json"} if body else {}
            conn.request(method, path, body=body, headers=headers)
            r = conn.getresponse()
            return r.status, r.getheader("Content-Type", ""), r.read()
        finally:
            conn.close()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() else 1)
