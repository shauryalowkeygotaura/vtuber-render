"""The daily pickup carries on after a dropped connection, and never hands over a damaged video."""
import http.server
import io
import os
import threading
import zipfile

import pytest

from scripts import batch
from scripts.post import Problem


@pytest.fixture
def server():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("v/video.mp4", os.urandom(3_000_000))
    state = {"data": buf.getvalue(), "cut": 0, "ranges": []}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            start = int(self.headers["Range"].split("=")[1].rstrip("-"))
            state["ranges"].append(start)
            body = state["data"][start:]
            self.send_response(206)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if state["cut"]:
                state["cut"] -= 1
                body = body[:1_200_000]                 # the line drops here
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    state["link"] = lambda kind, art: f"http://127.0.0.1:{s.server_port}/x"
    state["art"] = {"id": "format-render#7", "size": len(state["data"])}
    yield state
    s.shutdown()


def get(server, tmp_path, **k):
    batch.download("long-form", server["art"], tmp_path / "out", link=server["link"], parts=tmp_path / "parts", pause=0, **k)


def test_carries_on_after_a_drop(server, tmp_path):
    server["cut"] = 1
    get(server, tmp_path)
    assert (tmp_path / "out/v/video.mp4").stat().st_size == 3_000_000
    assert len(server["ranges"]) == 2 and server["ranges"][1] > 0
    assert not list((tmp_path / "parts").iterdir())


def test_the_next_run_carries_on(server, tmp_path):
    server["cut"] = 1
    with pytest.raises(Problem, match="carries on"):
        get(server, tmp_path, tries=1)
    get(server, tmp_path)
    assert server["ranges"][1] > 0 and (tmp_path / "out/v/video.mp4").is_file()


def test_a_damaged_file_is_thrown_away(server, tmp_path):
    d = bytearray(server["data"])
    d[1_500_000] ^= 255
    server["data"] = bytes(d)
    with pytest.raises(Problem, match="damaged"):
        get(server, tmp_path)
    assert not list((tmp_path / "parts").iterdir())
