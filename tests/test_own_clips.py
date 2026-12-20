"""A shot's own clip, the "all" mode's spelling fix, and their fallbacks."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import talk  # noqa: E402
from vtuber import compose  # noqa: E402


def test_respell_keeps_timing_and_uses_the_script():
    heard = [("Grok", 0.0, 0.4), ("listens.", 0.4, 1.0), ("See,", 1.2, 1.4), ("Ler-O", 1.4, 1.8), ("waits.", 1.8, 2.2)]
    got = talk.respell(heard, "Groq listens. Silero waits.")
    assert [w[0] for w in got] == ["Groq", "listens.", "Silero", "waits."]
    assert got[2][1:] == pytest.approx((1.2, 1.8)) and got[3][1:] == (1.8, 2.2)


def test_respell_never_drops_or_reorders_script_words():
    got = talk.respell([("hello", 0.0, 0.5)], "Well hello there my friend")
    assert " ".join(w[0] for w in got) == "Well hello there my friend"
    assert all(a[1] <= b[1] for a, b in zip(got, got[1:]))
    assert talk.respell([], "x") == []


def test_own_clip_is_fitted_and_bad_paths_fall_back(tmp_path):
    src = tmp_path / "wide.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=2", str(src)], check=True)
    beat = {"start": 1.0, "end": 2.0, "clip": str(src), "clip_from": 0.5}
    out = compose.own_clip(beat, tmp_path / "c")
    info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                           "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    assert info.stdout.strip() == "1080,1920,30/1"
    assert compose.own_clip({**beat, "clip": "nope.mp4"}, tmp_path / "c") is None
    assert compose.own_clip({"start": 0, "end": 1}, tmp_path / "c") is None


def test_small_avatar_never_sits_on_a_drawn_headline():
    assert compose.card_spot("tiny_top", 6) == "under_left"
    assert compose.card_spot("tiny_top", 7) == "under_right"
    assert compose.card_spot("corner_left", 6) == "corner_left"


def test_a_stalled_search_is_retried_then_reported_not_raised_raw(monkeypatch):
    from vtuber import broll
    calls = []

    def stall(url):
        calls.append(url)
        raise TimeoutError("The read operation timed out")
    monkeypatch.setattr(broll, "_get_once", stall)
    with pytest.raises(RuntimeError, match="unreachable"):
        broll._get("https://example.invalid")
    assert len(calls) == 2
