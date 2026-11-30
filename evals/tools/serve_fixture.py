#!/usr/bin/env python3
"""Serve an eval fixture app the way a small real backend would.

    python evals/tools/serve_fixture.py --dir <fixture dir> [--port 8765]

- static files from --dir (no security headers, like many dev servers)
- GET /api/stock answers 500 (the app is expected to handle it, and does not)
- GET /config.js is generated in memory with a fake live-looking payment key, so the
  key never exists as a literal in the repository (secret scanners would block a push)
"""
from __future__ import annotations

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

FAKE_KEY = "sk_" + "live_" + "QALENSFAKE" + "0" * 16  # matches the probe's pattern, not a real key


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/stock":
            body = b'{"error":"stock service unavailable"}'
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/config.js":
            body = f'window.SHOP_CONFIG = {{ currency: "THB", paymentKey: "{FAKE_KEY}" }};\n'.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, *args):
        pass


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir", required=True)
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", a.port), functools.partial(Handler, directory=a.dir))
    print(f"serving {a.dir} on http://127.0.0.1:{a.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
