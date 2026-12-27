import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ship  # noqa: E402

from vtuber import hookbank as hb  # noqa: E402

URL = "https://v45.tiktokcdn-eu.com/a/b/video.mp4"
GOOD = {"aweme_id": "7719887263131405570", "description": "AI will take your job, says a professor", "description_language": "en",
        "author": {"unique_id": "steven"}, "statistics": {"play_count": 900000}, "restrictions": {"allow_stitch": True},
        "ai_labels": {"is_ai_generated": False}, "is_paid_partnership": False,
        "media": {"duration_ms": 60000, "original_language": "en", "playback_variants": [
            {"url_key": "x_bytevc1_540p_1", "url_list": ["https://v45.tiktokcdn-eu.com/small"]}, {"url_key": "x_h264_1080p_1", "url_list": [URL]}]}}


def but(**changes):
    v = copy.deepcopy(GOOD)
    for path, x in changes.items():
        *up, last = path.split("__")
        d = v
        for p in up:
            d = d[p]
        d[last] = x
    return v


def test_only_clips_we_may_and_should_stitch():
    assert hb.to_clip(GOOD)["src"] == URL        # the sharpest file
    for bad in (dict(restrictions__allow_stitch=False), dict(ai_labels__is_ai_generated=True), dict(is_paid_partnership=True),
                dict(statistics__play_count=900), dict(media__original_language="de"), dict(aweme_id="1; rm"),
                dict(description="Parent of a suicide victim testifies"), dict(author__unique_id="a/../b")):
        assert not hb.to_clip(but(**bad)), bad


def test_only_tiktoks_own_servers():
    for u in ("https://evil.example/tiktokcdn.com/a", "http://v45.tiktokcdn.com/a", "https://tiktokcdn.com.evil.io/a"):
        assert not hb.HOST.match(u), u


def test_best_pair_first_and_never_a_used_clip(monkeypatch):
    index = {k: {"says": k, "score": 8, "views": v} for k, v in (("a", 5), ("b", 9), ("gone", 99))}
    monkeypatch.setattr(hb, "ask", lambda p: {"pairs": [{"line": 0, "reel": "t1", "score": 8}, {"line": 1, "reel": "t1", "score": 8},
                                                        {"line": 1, "reel": "t2", "score": 9}, {"line": 0, "reel": "t2", "score": 5},
                                                        {"line": 7, "reel": "t1", "score": 9}, {"line": 0, "reel": "no", "score": 9}]})
    assert hb.pairs(index, {"t1": "", "t2": ""}, {"gone"}) == [(9, "b", "t2"), (8, "b", "t1"), (8, "a", "t1")]


def test_the_sweep_stops_at_the_budget_and_goes_deeper_next_day(monkeypatch):
    asked = []

    def call(path, **q):
        hb.spent += 1
        asked.append(q.get("cursor", 0))
        return {"videos": [], "cursor": q.get("cursor", 0) + 30, "has_more": True}
    monkeypatch.setattr(hb, "call", call)
    monkeypatch.setattr(hb, "TAGS", ("ai", "tech"))
    monkeypatch.setattr(hb, "CHANNELS", ())
    monkeypatch.setattr(hb, "spent", 0)
    state = {}
    hb.sweep(state, 5, 1, log=lambda *_: None)
    assert len(asked) == 5 and max(asked) == 60 and state["at"]["tag:ai"] == 90


def test_the_creator_is_credited_in_every_caption():
    body = "Is it?\n\nComment AI.\n\nClip: @steven on TikTok\nMusic: X by Kevin MacLeod (incompetech.com), CC BY 4.0"
    snap = ship.snap_caption(body, "#ai")
    assert "Clip: @steven" in snap and "Kevin MacLeod" in snap and len(snap) <= ship.SNAP_CAPTION


def test_an_empty_groq_reply_does_not_end_the_day(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("json_validate_failed")
    monkeypatch.setattr(hb.hookhunt, "_json", boom)
    assert hb.best_line({"by": "x", "text": "t", "lines": [[0, 3, "AI will take your job."]]}) is None
    assert hb.pairs({"a": {"says": "x"}}, {"t": "q"}, set()) == []
