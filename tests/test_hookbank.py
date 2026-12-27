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


def test_a_line_is_cut_on_its_own_words():
    w = [("How", 0.16, 0.3), ("tell?", 0.4, 2.66), ("Oh,", 2.46, 2.9), ("is", 2.9, 3.0), ("that...", 3.0, 3.4), ("real?", 3.5, 4.0), ("And", 4.1, 4.2)]
    assert [(x["start"], x["end"], x["text"]) for x in hb.sentences(w)] == [(0.16, 2.46, "How tell?"), (2.46, 4.0, "Oh, is that... real?")]


def test_only_sentences_on_our_subjects_are_read():
    assert hb.on_subject("Hi guys. AI will replace your doctor in ten years. I like cheese a lot today.") == "AI will replace your doctor in ten years."
    assert not hb.on_subject("I'm gonna have my way with her and drop her in Mexico. He used drugs. The AI in the car saw it.")
    assert not hb.on_subject("You will never guess what I had for lunch.")


def test_subject_beats_raw_views():
    fun = {"views": 90_000_000, "said": "a machine", "text": ""}
    ours = {"views": 900_000, "said": "AI voice agents take phone calls and replace jobs", "text": "#ai"}
    assert hb.worth(ours) > hb.worth(fun)


def test_a_line_that_points_at_nothing_is_not_a_hook():
    assert hb.VAGUE.match("It gives him the code in ten seconds.") and hb.VAGUE.match("And they never told us.") and hb.VAGUE.match("Number two, upload a photo.")
    assert not hb.VAGUE.match("Do you want to know the scariest thing about AI?") and not hb.VAGUE.match("Italy banned it.")
