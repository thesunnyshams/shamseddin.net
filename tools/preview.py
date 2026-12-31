#!/usr/bin/env python3
"""Serve public/ on this computer with the redirects and rewrites from vercel.json.

Usage: python3 tools/preview.py [port]     (without one: the PORT setting, then 4322)

Plain http.server cannot show /blackhole-census/, because on the live site Vercel
fetches those pages from another address. This server does the same, so it needs
internet access for them. Standard library only. For previews, not for hosting.
"""
import functools
import json
import os
import re
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))


def rules(kind):
    """Turn each source into a pattern. ":name*" matches the rest of the path."""
    out = []
    for rule in CONFIG.get(kind, []):
        parts = re.split(r":(\w+)\*", rule["source"])
        pattern = "".join("(?P<%s>.*)" % p if i % 2 else re.escape(p) for i, p in enumerate(parts))
        out.append((re.compile(pattern + r"\Z"), rule["destination"]))
    return out


REDIRECTS, REWRITES = rules("redirects"), rules("rewrites")


def target(table, path):
    for pattern, destination in table:
        m = pattern.match(path)
        if m:
            return re.sub(r":(\w+)\*", lambda name: m.group(name.group(1)), destination)
    return None


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path, _, query = self.path.partition("?")
        query = "?" + query if query else ""
        to = target(REDIRECTS, path)
        if to:
            self.send_response(307)
            self.send_header("Location", to + query)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # Like Vercel, a real file wins over a rewrite.
        to = None if Path(self.translate_path(path)).is_file() else target(REWRITES, path)
        if to:
            self.fetch(to + query)
        else:
            super().do_GET()

    def fetch(self, url):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                status, kind, body = r.status, r.headers.get("Content-Type"), r.read()
        except urllib.error.HTTPError as e:
            status, kind, body = e.code, e.headers.get("Content-Type"), e.read()
        except OSError as e:
            self.send_error(502, "Could not reach the other site", str(e))
            return
        self.send_response(status)
        self.send_header("Content-Type", kind or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PORT", 4322))
    handler = functools.partial(Handler, directory=str(ROOT / "public"))
    print("Preview at http://localhost:%d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
