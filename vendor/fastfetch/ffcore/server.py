"""server - warm helper so each call skips Python start-up, imports and TLS handshakes.

Binds 127.0.0.1 only, random port. Every request needs the secret token stored in
run/server.json (readable by this Windows user only). Exits after IDLE_EXIT seconds idle.
"""
import json
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import RUN_DIR

IDLE_EXIT = 1800
MAX_BODY = 64_000
INFO = os.path.join(RUN_DIR, "server.json")
_last = [time.monotonic()]


class H(BaseHTTPRequestHandler):
    token = ""

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        _last[0] = time.monotonic()
        if not secrets.compare_digest(self.headers.get("X-FF-Token", ""), self.token):
            return self._send(403, {"error": "bad token"})
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return self._send(403, {"error": "bad host"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._send(400, {"error": "bad body size"})
        try:
            req = json.loads(self.rfile.read(n))
        except Exception:
            return self._send(400, {"error": "bad json"})
        if req.get("op") == "stop":
            self._send(200, {"ok": True, "stopping": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        from .ops import run
        self._send(200, run(req.get("op"), req.get("args")))

    def do_GET(self):
        self._send(405, {"error": "use POST"})


def _warm():
    """Pre-import and pre-open connections so the first real call is fast."""
    try:
        from . import extract, net, pipeline, search  # noqa: F401
        import lxml.html  # noqa: F401
        extract.fast("<p>warm up text</p>")
        net.get("https://www.bing.com/", how="browser", timeout=3)
        if net.HAS_CHROME:
            net.get("https://www.bing.com/", how="chrome", timeout=3)
    except Exception:
        pass


def serve():
    os.makedirs(RUN_DIR, exist_ok=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    H.token = secrets.token_urlsafe(24)
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    tmp = INFO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"port": port, "token": H.token, "pid": os.getpid()}, f)
    os.replace(tmp, INFO)
    threading.Thread(target=_warm, daemon=True).start()

    def idle_watch():
        while True:
            time.sleep(30)
            if time.monotonic() - _last[0] > IDLE_EXIT:
                srv.shutdown()
                return
    threading.Thread(target=idle_watch, daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        try:
            with open(INFO, encoding="utf-8") as f:
                if json.load(f).get("pid") == os.getpid():
                    os.remove(INFO)
        except Exception:
            pass
