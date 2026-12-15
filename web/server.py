#!/usr/bin/env python3
"""
server.py - the web server for the Computer Architecture visualizer.

It prefers Flask (the requested backend; listed in requirements.txt) and uses
it automatically when installed. If Flask is not available it falls back to a
small server built on Python's standard library, so `make web` works on any
machine with Python and no extra packages - which is exactly what headless and
remote hosts need. Both paths serve the same static files and call the same
JSON API (api.dispatch), so behaviour is identical.

By default it binds to 127.0.0.1 (localhost only). For remote access use SSH
port forwarding (see web/README.md); do not expose it directly.

    python3 web/server.py [--host 127.0.0.1] [--port 8000]
    make web
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")
sys.path.insert(0, HERE)        # so 'import api' etc. work from any cwd

import api                      # noqa: E402

_CTYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


def static_response(relpath):
    """Return (status, content_type, body_bytes) for a static file.

    Path traversal outside STATIC_DIR is rejected.
    """
    if relpath in ("", "/"):
        relpath = "index.html"
    relpath = relpath.lstrip("/")
    full = os.path.normpath(os.path.join(STATIC_DIR, relpath))
    if not full.startswith(STATIC_DIR + os.sep) and full != STATIC_DIR:
        return 403, "text/plain", b"forbidden"
    if not os.path.isfile(full):
        return 404, "text/plain", b"not found"
    ext = os.path.splitext(full)[1].lower()
    ctype = _CTYPES.get(ext, "application/octet-stream")
    with open(full, "rb") as f:
        return 200, ctype, f.read()


# ===========================================================================
# Flask adapter (preferred)
# ===========================================================================
def create_flask_app():
    """Build the Flask application (also used by web/tests/test_server.py)."""
    from flask import Flask, request, Response

    app = Flask(__name__)

    @app.route("/", defaults={"path": "index.html"})
    @app.route("/<path:path>")
    def static_files(path):
        if path.startswith("api/"):
            return Response("not found", status=404)
        st, ct, body = static_response(path)
        return Response(body, status=st, content_type=ct)

    # Every /api/... request goes to api.dispatch, exactly as in the stdlib
    # server, so new endpoints (e.g. /api/arch/...) need no Flask wiring.
    @app.route("/api/<path:subpath>", methods=["GET", "POST"])
    def api_route(subpath):
        body_in = request.get_data() if request.method == "POST" else b""
        st, ct, body = api.dispatch(request.method, "/api/" + subpath, body_in)
        return Response(body, status=st, content_type=ct)

    return app


def run_flask(host, port):
    app = create_flask_app()
    print("Backend: Flask")
    _banner(host, port)
    app.run(host=host, port=port, threaded=True)


# ===========================================================================
# Standard-library fallback (no dependencies)
# ===========================================================================
def create_stdlib_server(host, port, quiet=False):
    """Build the stdlib HTTP server (also used by web/tests/test_server.py).

    Port 0 picks a free port: read it back from server.server_address.
    """
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, ctype, body):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path.startswith("/api/"):
                st, ct, body = api.dispatch("GET", path, b"")
            else:
                st, ct, body = static_response(path)
            self._send(st, ct, body)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length", 0))
            body_in = self.rfile.read(length) if length else b""
            st, ct, body = api.dispatch("POST", path, body_in)
            self._send(st, ct, body)

        def log_message(self, fmt, *args):      # concise logging
            if not quiet:
                sys.stderr.write("  %s - %s\n" % (self.address_string(),
                                                  fmt % args))

    return ThreadingHTTPServer((host, port), Handler)


def run_stdlib(host, port):
    httpd = create_stdlib_server(host, port)
    print("Backend: standard library (Flask not installed)")
    _banner(host, port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")


def _banner(host, port):
    url = "http://%s:%d/" % (host if host != "0.0.0.0" else "localhost", port)
    print("Computer Architecture web interface running at %s" % url)
    print("Bound to %s:%d. Press Ctrl+C to stop." % (host, port))
    if host in ("127.0.0.1", "localhost"):
        print("Remote access: ssh -L %d:localhost:%d user@host  (see web/README.md)"
              % (port, port))


def main():
    ap = argparse.ArgumentParser(description="CA web visualizer")
    ap.add_argument("--host", default=os.environ.get("CA_WEB_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int,
                    default=int(os.environ.get("CA_WEB_PORT", "8000")))
    ap.add_argument("--stdlib", action="store_true",
                    help="force the standard-library server even if Flask exists")
    args = ap.parse_args()

    if not args.stdlib:
        try:
            import flask  # noqa: F401
            run_flask(args.host, args.port)
            return
        except ImportError:
            pass
    run_stdlib(args.host, args.port)


if __name__ == "__main__":
    main()
