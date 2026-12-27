"""The worst moment, the held breath, then the answer."""
import wave

import numpy as np

import talk
from vtuber import hookwriter as hw, score

WORST = "Picture a kid who logs in and finds years of work gone."
GOOD = {"worst": WORST, "answer": "It wipes your save.",
        "script": f"What scares me most? Stay for the end. I built a crew. {WORST} It wipes your save. Comment SAVE and I'll send it."}


def test_worst_moment_sits_right_before_the_answer_and_is_a_what_if():
    assert hw.worst_problems(GOOD) == []
    assert hw.worst_problems({**GOOD, "worst": ""})
    for said, fine in (("sees level one", True), ("loses 300 hours", False)):
        w = f"Picture a kid who logs in and {said}."
        assert (hw.worst_problems({**GOOD, "worst": w, "script": GOOD["script"].replace(WORST, w)}) == []) is fine
    assert hw.worst_problems({**GOOD, "worst": "I built a crew."})
    fake = WORST.replace("Picture a kid", "My client had a kid")
    assert hw.worst_problems({**GOOD, "worst": fake, "script": GOOD["script"].replace(WORST, fake)})
    assert hw.worst_problems({**GOOD, "script": GOOD["script"].replace("It wipes", "Wait for it. It wipes")})


def test_answer_is_the_line_before_the_cta():
    assert talk.reveal(["a", "b", "worst", "answer", "Comment X."]) == 3
    assert talk.reveal(["a", "b"]) == -1


def test_voice_goes_silent_before_the_answer(tmp_path, monkeypatch):
    class Orp:
        SR = 24000
        speakable = staticmethod(lambda s: True)
        align = staticmethod(lambda pcm, text: [(w, 0.0, 0.1) for w in text.split()])
    moods = []

    def said(orp, s, voice, tries=3, mood=""):
        moods.append(mood)
        return (np.ones(24000, np.int16) * 9000).tobytes()
    monkeypatch.setattr(talk, "_orpheus", lambda: Orp)
    monkeypatch.setattr(talk, "_verified", said)
    words = talk.synth_script("Who? Wait. Picture it. Yes. Comment X.", "troy", tmp_path / "v.wav")
    with wave.open(str(tmp_path / "v.wav")) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    quiet = pcm[int(24000 * 3.2):int(24000 * 3.8)]
    assert not quiet.any() and moods == ["", "", "serious", "", ""]
    yes = next(a for w, a, _ in words if w == "Yes.")
    assert yes >= 3.12 + talk.HOLD_S - 0.01


def beats(gap):
    rows = [("What does it do?", 3), ("Python runs the server.", 5), ("Picture a kid losing it all.", 2), ("It wipes your save.", 2), ("Comment SAVE.", 2)]
    out, at = [], 0.0
    for i, (t, d) in enumerate(rows):
        at += gap if i == 3 else 0
        out.append({"start": at, "end": at + d, "text": t})
        at += d
    return out


def test_music_turns_tense_then_stops_dead():
    assert score.sections(beats(.5))[-3:] == [("tense", 8.0), ("silence", 10.0), ("win", 10.5)]
    assert "tense" not in dict(score.sections(beats(0)))


def test_the_bed_is_really_silent_before_the_answer(tmp_path):
    import subprocess
    for stem in ("scheming", "investigations", "dread", "monkeys"):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=300:d=20", str(tmp_path / f"{stem}.wav")], check=True)
    f = score.bed(beats(.5), tmp_path, tmp_path)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"], capture_output=True, check=True).stdout
    x = np.abs(np.frombuffer(raw, np.int16).astype(int))
    assert x[int(8000 * 10.05):int(8000 * 10.45)].max() < 30 < x[int(8000 * 9):int(8000 * 9.8)].max()
    assert x[int(8000 * 11):int(8000 * 12)].max() > 300


def test_a_miscopied_label_is_read_off_the_script():
    d = hw.label({**GOOD, "answer": "It wipes your save, so mine can't.", "worst": "picture a kid"})
    assert d["answer"] == "It wipes your save." and d["worst"] == WORST


def test_lines_taken_from_the_facts_are_not_invented():
    facts = "I built nightcrew, a studio of 13 AI agents on Groq that pitches, designs, writes and reviews Roblox games."
    assert hw.in_facts("I built Nightcrew, a studio of 13 AI agents that designs, writes and reviews Roblox games.", facts)
    assert not hw.in_facts("I built Nightcrew, a studio of 40 AI agents that designs, writes and reviews Roblox games.", facts)
    assert not hw.in_facts("A clinic in Delhi signed with my studio last week.", facts)
