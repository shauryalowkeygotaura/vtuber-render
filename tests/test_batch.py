import datetime as dt
import json

import pytest

from scripts import batch
from scripts.post import IST, Problem

NOW = dt.datetime(2026, 12, 28, 13, 45, tzinfo=IST)


def reel(d, text="Hello"):
    d.mkdir(parents=True)
    (d / "reel.mp4").write_bytes(text.encode())
    (d / "post.txt").write_text(f"ACCOUNT: revengine.notes\nPOST TO: instagram, facebook, snapchat\nWHEN: next\nSNAPCHAT: short {text}\nCAPTION:\n{text}\n", encoding="utf-8")


def fake(tmp_path, have):
    """GitHub with these artifacts: {kind: [name, ...]}, oldest first."""
    def listing(kind):
        return [{"id": f"{kind}#{n}", "name": n, "run": "1", "at": "2026-12-28"} for n in have.get(kind, [])]

    def fetch(kind, art, to):
        if art["name"] == "broken":
            return
        if kind == "reel":
            reel(to / "ship", art["name"])
        elif kind == "football":
            for k, f in (("short", "a-short0"), ("doc", "a-doc")):
                (to / f"{f}.mp4").write_bytes(art["name"].encode())
                (to / f"{f}.meta.json").write_text(json.dumps({"asset": f"{f}.mp4", "kind": k, "title": f"T {k}", "description": "D", "tags": ["x"]}))
        else:
            (to / "v.mp4").write_bytes(b"long")
            (to / "manifest.json").write_text(json.dumps({"title": "L", "description": "Music: credit"}))
    return dict(listing=listing, fetch=fetch)


def tick_all(tmp_path, *slots):
    for s in slots or batch.SLOTS:
        batch.tick(tmp_path / "today", s, True)


def test_every_folder_is_filled_with_its_own_caption(tmp_path):
    fresh, _ = batch.build(tmp_path, NOW, **fake(tmp_path, {"reel": ["r1"], "football": ["f1"], "long-form": ["l1"]}))
    t = tmp_path / "today"
    assert set(fresh) == set(batch.SLOTS)
    assert (t / "snapchat" / "reel.txt").read_text().strip() == "short r1"
    assert (t / "facebook" / "reel.txt").read_text().strip() == "r1"
    assert {p.name for p in (t / "football").glob("*.mp4")} == {"short-1.mp4", "long-video.mp4"}
    assert "credit" in (t / "long-form" / "video.txt").read_text()


def test_tomorrow_brings_new_content_and_keeps_the_old(tmp_path):
    gh = fake(tmp_path, {"reel": ["r1", "r2"], "football": ["old", "new"]})
    batch.build(tmp_path, NOW, **gh)
    t = tmp_path / "today"
    assert (t / "football" / "short-1.mp4").read_bytes() == b"new"
    assert batch.build(tmp_path, NOW, **gh)[0] == []                       # the same day never swaps
    assert (t / "facebook" / "reel.mp4").read_bytes() == b"r1"
    tick_all(tmp_path)
    batch.build(tmp_path, NOW + dt.timedelta(days=1), **gh)
    assert (t / "facebook" / "reel.mp4").read_bytes() == b"r2"
    assert (tmp_path / "earlier" / "2026-12-28" / "facebook" / "reel.mp4").read_bytes() == b"r1"
    tick_all(tmp_path)
    fresh, notes = batch.build(tmp_path, NOW + dt.timedelta(days=2), **gh)  # nothing new: it stays, and says so
    assert fresh == [] and (t / "facebook" / "reel.mp4").exists() and any("nothing new" in n for n in notes)


def test_a_hand_made_reel_goes_first(tmp_path):
    reel(tmp_path / "instagram" / batch.ACC / "ready" / "mine", "mine")
    batch.build(tmp_path, NOW, **fake(tmp_path, {"reel": ["r1"]}))
    assert (tmp_path / "today" / batch.ACC / "reel.mp4").read_bytes() == b"mine"


def test_a_broken_render_or_no_internet_does_not_empty_the_folder(tmp_path):
    batch.build(tmp_path, NOW, **fake(tmp_path, {"reel": ["r1"]}))
    gh = fake(tmp_path, {"reel": ["r1", "broken", "r3"]})
    tick_all(tmp_path)
    _, notes = batch.build(tmp_path, NOW + dt.timedelta(days=1), **gh)
    assert any("skipped" in n for n in notes) and (tmp_path / "today" / "facebook" / "reel.mp4").read_bytes() == b"r1"
    batch.build(tmp_path, NOW + dt.timedelta(days=1), **gh)
    assert (tmp_path / "today" / "facebook" / "reel.mp4").read_bytes() == b"r3"

    tick_all(tmp_path)

    def down(kind):
        raise Problem("wait", "GitHub: offline")
    _, notes = batch.build(tmp_path, NOW + dt.timedelta(days=2), listing=down, fetch=None)
    assert any("offline" in n for n in notes) and (tmp_path / "today" / "facebook" / "reel.mp4").read_bytes() == b"r3"


def test_captions_cannot_break_the_page(tmp_path):
    batch.build(tmp_path, NOW, **fake(tmp_path, {"reel": ["</textarea><script>x</script>"]}))
    assert "<script>x" not in (tmp_path / "today" / "index.html").read_text(encoding="utf-8")


def test_only_real_unused_renders_are_offered(tmp_path, monkeypatch):
    rows = [{"id": i, "name": n, "size_in_bytes": 1, "workflow_run": {"id": 1}, "created_at": "2026-12-28T00:00:00Z", "expired": False}
            for i, n in ((1, "test-nobody-picked-up-58"), (2, "mona_tense-noir"), (3, "2026-12-28-reel-60"))]
    monkeypatch.setattr(batch, "_gh", lambda *a, **k: json.dumps({"artifacts": rows}))
    assert [a["name"] for a in batch.artifacts("reel")] == ["2026-12-28-reel-60"]
    (tmp_path / "today").mkdir()
    (tmp_path / "today" / ".state.json").write_text(json.dumps({"used": [3], "since": {}}), encoding="utf-8")
    batch.build(tmp_path, NOW, listing=lambda k: batch.artifacts(k) if k == "reel" else [], fetch=lambda *a: 1 / 0)


def test_missed_days_skip_nothing(tmp_path):
    gh = fake(tmp_path, {"reel": ["r1", "r2", "r3"], "long-form": ["l1", "l2"]})
    batch.build(tmp_path, NOW, **gh)
    reel_now = lambda: (tmp_path / "today" / "facebook" / "reel.mp4").read_bytes()
    for d in (1, 2, 3):
        fresh, notes = batch.build(tmp_path, NOW + dt.timedelta(days=d), **gh)
        assert fresh == [] and reel_now() == b"r1" and any("not ticked" in n for n in notes)
    tick_all(tmp_path, "facebook", "snapchat")                      # Instagram is still to do
    assert batch.build(tmp_path, NOW + dt.timedelta(days=4), **gh)[0] == []
    tick_all(tmp_path, batch.ACC)
    batch.build(tmp_path, NOW + dt.timedelta(days=5), **gh)
    assert reel_now() == b"r2"                                      # the next one, not the newest
    assert batch.build(tmp_path, NOW + dt.timedelta(days=6), **gh)[0] == []      # the old tick does not count for r2
    for s in batch.FROM_REEL:                                       # deleting the video (from a phone) also means done
        (tmp_path / "today" / s / "reel.mp4").unlink()
    batch.build(tmp_path, NOW + dt.timedelta(days=7), **gh)
    assert reel_now() == b"r3"


def test_the_page_saves_a_tick_and_refuses_strangers(tmp_path):
    import http.client
    import threading
    from http.server import ThreadingHTTPServer

    from scripts import tick
    batch.build(tmp_path, NOW, **fake(tmp_path, {"reel": ["r1"]}))
    s = ThreadingHTTPServer(("127.0.0.1", 0), BaseException)
    port = s.server_address[1]
    s.RequestHandlerClass = tick.handler(tmp_path, port)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ask(method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in head.items()})
        r = c.getresponse()
        return r.status, r.read()
    me = {"Origin": f"http://127.0.0.1:{port}"}
    try:
        assert b"data-slot" in ask("GET", "/")[1]
        assert ask("GET", "/facebook/reel.mp4", Range="bytes=1-") == (206, b"1")
        assert ask("GET", "/facebook/..%2F.state.json")[0] == 404 and ask("GET", "/", Host="evil.example")[0] == 403
        good = "slot=facebook&day=2026-12-28&done=1"
        assert ask("POST", "/tick", good, Origin="https://evil.example")[0] == 403 and batch.ticks(tmp_path / "today") == {}
        assert ask("POST", "/tick", good.replace("28", "27"), **me)[0] == 409
        assert ask("POST", "/tick", good, **me)[0] == 200 and batch.ticks(tmp_path / "today") == {"facebook": "2026-12-28"}
        assert ask("POST", "/tick", good.replace("done=1", "done=0"), **me)[0] == 200 and batch.ticks(tmp_path / "today") == {}
    finally:
        s.shutdown()
