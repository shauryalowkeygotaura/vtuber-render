"""The upload page with a tick box per folder. A folder gets its next video only after its tick.

    python scripts/tick.py            opens the page (starts it first when it is not running)

Runs on this PC only (127.0.0.1). It never uploads or deletes anything: a tick is one line in today/.ticks.json.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

if __package__:
    from . import batch
    from .post import IST
else:
    import batch
    from post import IST

PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
NAME = "vrender-upload-page"
IDLE = 20 * 3600                      # stops by itself; the shortcut and the daily run start it again
TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg"}


def handler(box: Path, port: int):
    today, lock = box / "today", threading.Lock()

    class H(BaseHTTPRequestHandler):
        last = time.monotonic()

        def log_message(self, *a):
            pass

        def _send(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8", **extra):
            self.send_response(code)
            for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store", **extra}.items():
                self.send_header(k.replace("_", "-"), str(v))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _ours(self) -> bool:      # another website must not be able to reach this page
            H.last = time.monotonic()
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self._ours():
                return self._send(403)
            path = unquote(self.path.split("?")[0])
            if path == "/ping":
                return self._send(200, NAME.encode())
            if path == "/":
                now = dt.datetime.now(IST)
                return self._send(200, batch.page(today, batch.notes_for(today, f"{now:%Y-%m-%d}"), f"{now:%d %b %Y}", live=True).encode(),
                                  "text/html; charset=utf-8")
            m = re.fullmatch(r"/([a-z.-]+)/([A-Za-z0-9-]+\.(?:mp4|jpg))", path)
            f = today / m[1] / m[2] if m and m[1] in batch.SLOTS else None
            if not f or not f.is_file():
                return self._send(404)
            return self._file(f)

        do_HEAD = do_GET

        def _file(self, f: Path):
            size = f.stat().st_size
            r = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            a = int(r[1]) if r else 0
            b = min(int(r[2]), size - 1) if r and r[2] else size - 1
            if a > b:
                return self._send(416, Content_Range=f"bytes */{size}")
            self.send_response(206 if r else 200)
            for k, v in (("Content-Type", TYPES[f.suffix]), ("Accept-Ranges", "bytes"), ("Content-Length", b - a + 1),
                         *([("Content-Range", f"bytes {a}-{b}/{size}")] if r else [])):
                self.send_header(k, str(v))
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with f.open("rb") as fh:
                    fh.seek(a)
                    left = b - a + 1
                    while left and (part := fh.read(min(left, 1 << 20))):
                        self.wfile.write(part)
                        left -= len(part)
            except OSError:           # the browser moved to another spot in the video
                self.close_connection = True

        def do_POST(self):
            origin = self.headers.get("Origin", "")
            if not self._ours() or self.path != "/tick" or origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
                return self._send(403)
            n = self.headers.get("Content-Length", "")
            q = parse_qs(self.rfile.read(int(n)).decode("ascii", "replace")) if n.isdigit() and int(n) < 200 else {}
            slot, day, done = (q.get(k, [""])[0] for k in ("slot", "day", "done"))
            if slot not in batch.SLOTS or done not in ("0", "1"):
                return self._send(400)
            with lock:
                if batch.since(today).get(slot, "?") != day:      # an old tab: the folder holds another video by now
                    return self._send(409)
                batch.tick(today, slot, done == "1")
            return self._send(200, b"ok")

    return H


def running() -> bool:
    try:
        with urllib.request.urlopen(URL + "ping", timeout=2) as r:
            return r.read(100) == NAME.encode()
    except OSError:
        return False


def start() -> bool:
    """True when the page is up."""
    if running():
        return True
    exe = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(exe if exe.exists() else sys.executable), str(Path(__file__).resolve()), "--serve"], cwd=batch.REPO,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    for _ in range(20):
        time.sleep(0.3)
        if running():
            return True
    return False


def serve(box: Path = batch.BOX) -> None:
    h = handler(box, PORT)
    s = ThreadingHTTPServer(("127.0.0.1", PORT), h)
    s.daemon_threads = True

    def watch():
        while time.monotonic() - h.last < IDLE:
            time.sleep(60)
        s.shutdown()
    threading.Thread(target=watch, daemon=True).start()
    s.serve_forever()


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        webbrowser.open(URL if start() else (batch.BOX / "today" / "index.html").as_uri())
