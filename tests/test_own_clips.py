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


def test_shots_follow_the_written_sentences_not_the_misheard_ones():
    heard = [{"start": 0, "end": 1, "text": "Grok listens.", "expression": "happy"}, {"start": 1, "end": 1.5, "text": "See where?", "expression": "sad"},
             {"start": 1.5, "end": 3, "text": "Oh, waits.", "expression": "relaxed"}]
    script = "Groq listens. Silero waits."
    words = talk.respell(talk.words_from_beats(heard), script)
    got = talk.by_sentence(heard, words, script)
    assert [b["text"] for b in got] == ["Groq listens.", "Silero waits."]
    assert got[1]["start"] == 1 and got[1]["end"] == 3 and got[1]["expression"] == "relaxed"
    assert talk.by_sentence(heard, words[:-1], script) is heard


def test_words_stay_inside_their_own_line_of_audio():
    heard = [("Silero", 0.0, 1.0), ("waits.", 1.0, 3.0), ("Groq", 2.5, 3.2), ("decides.", 3.2, 4.0)]
    got = talk.pin(heard, ["Silero waits.", "Groq decides."], [(0.0, 3.0), (3.0, 4.2)])
    assert got[:2] == heard[:2] and got[2][1] == 3.0 and got[3][2] == pytest.approx(4.0)
    assert all(a[2] <= b[1] + 1e-6 for a, b in zip(got, got[1:]))
    assert talk.pin([], ["a b."], [(0, 1)]) == []


def test_second_half_of_a_long_line_stays_marked():
    from vtuber import director
    long = [{"start": 0.0, "end": 9.0, "text": "one two three four, five six seven eight nine ten eleven twelve"}]
    shots = director.direct(long, use_llm=False)
    assert len(shots) == 1 or all(s.get("cont") for s in shots[1:])
    assert len(shots) > 1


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
