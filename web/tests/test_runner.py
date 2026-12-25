"""
Regression tests for web/runner.py.

Run:  python3 web/tests/test_runner.py        (or: make test-web)
"""
import os
import sys
import threading
import unittest

WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

import runner                     # noqa: E402


class ProcessLimitTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
    def test_can_fork_when_user_has_many_threads(self):
        """RLIMIT_NPROC counts every task of the user, so a fixed cap of 256
        broke all builds ("cc: Resource temporarily unavailable")."""
        stop = threading.Event()
        threads = [threading.Thread(target=stop.wait, daemon=True)
                   for _ in range(300)]
        try:
            for t in threads:
                t.start()
            r = runner.run(["sh", "-c", "(echo child) & wait"], cwd=WEB,
                           timeout=10)
        finally:
            stop.set()
            for t in threads:
                if t.ident:
                    t.join()
        self.assertTrue(r["ok"], r["stderr"])
        self.assertEqual(r["stdout"].strip(), "child")


if __name__ == "__main__":
    unittest.main()
