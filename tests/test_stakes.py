"""The worst moment, the held breath, then the answer."""
import subprocess
import sys
import wave

import numpy as np

import talk
from vtuber import director, hookwriter as hw, scenes, score, take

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
    return director.direct(out, use_llm=False)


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


def test_the_worst_moment_gets_a_dark_scene_no_joke_and_the_light_dies_with_the_voice():
    b = beats(.5)
    worst = [x for x in b if x.get("held")]
    assert len(worst) == 1 and worst[0]["held"] == 10.0 and worst[0]["cue"] == "none"
    assert b[b.index(worst[0]) + 1]["cue"] == "none"
    lines = [x["text"] for x in b if not x.get("cont")]
    lib = {**scenes.looks(), "vault_open": "the answer"}
    got = scenes.cast(["What does it do?", "Python runs it.", "Picture a kid losing it all.", "It wipes your save.", "Comment SAVE."], "", lib,
                      lambda m: "{}", hold=True, worst=2)
    assert got[2] == "last_light" and got[3] == "vault_open" and got[4] == "comment" and lines
    assert not set(scenes.DARK) & set(scenes.cast(["Picture a kid."] * 9, "", lib, lambda m: "{}"))
    p = take.plan(["pause", "last_light", "comment"], [(0, 3), (3, 6), (6, 8)], [], {n: 5.5 for n in scenes.DARK})
    assert p["scenes"][1]["hit"] == 5.5 and "hit" not in p["scenes"][0]


def test_dark_scenes_are_drawn_and_have_a_ball():
    page = take.PAGE.read_text(encoding="utf-8")
    for n in scenes.DARK:
        assert f"  {n}: {{ dur:" in page and f"  {n}: {{ in:" in page and f"{n}: " in page.split("HIT = {")[1][:90]


def test_money_and_phone_scenes_need_a_line_about_them():
    import json
    lib = {"cash_tower": "ONLY for money", "game_crash": "lost progress", "pause": "ONLY for turns"}
    model = lambda m: json.dumps({"shots": [{"i": 0, "scores": {"cash_tower": 9, "game_crash": 6}}]})  # noqa: E731
    assert scenes.cast(["Years of progress are just gone."], "", lib, model) == ["game_crash"]
    assert scenes.cast(["It costs hundreds of dollars."], "", lib, model) == ["cash_tower"]


def test_an_ordinary_boast_is_never_used(monkeypatch):
    monkeypatch.setattr(hw, "ask", lambda m, n: {"invented": [], "answered": True, "easy": True, "loses": "years", "ordinary": "saving the game"})
    assert any(p.startswith(hw.ORDINARY) for p in hw.review(GOOD, "x"))
    monkeypatch.setattr(hw, "ask", lambda m, n: {"scores": {"a": [0, "normal"], "b": "9", "zz": [9, "not asked"]}})
    assert hw.wow({"a": "saves your game", "b": "hears anger"}) == {"a": (0, "normal")}


def test_retired_topics_are_not_waiting():
    waiting = {p.name[:2] for p in (hw.ROOT / "scripts/topics").glob("*.txt")}
    assert not waiting & {p.name[:2] for p in (hw.ROOT / "scripts/topics/retired").glob("*.txt")}


def test_a_look_changes_every_clip_and_unknown_looks_are_refused():
    sys.path.insert(0, str(hw.ROOT / "scripts"))
    import build_story as b
    take = [["one_question", 60], ["lift_off", 60]]
    a, c = b.plan("mona_tense", take, "noir"), b.plan("mona_tense", take)
    assert len(b.looks()) == 10 and all("look=noir" in r[1] for r in a) and not {r[3] for r in a} & {r[3] for r in c}
    r = subprocess.run([sys.executable, "scripts/build_story.py", "mona_tense", "--look", "x&y"], cwd=hw.ROOT, capture_output=True, text=True)
    assert r.returncode and "no such look" in r.stderr


def test_every_waiting_topic_has_a_handwritten_reel(monkeypatch):
    monkeypatch.setattr(hw, "ask", lambda *a: (_ for _ in ()).throw(AssertionError("the machine must not rewrite it")))
    for f in (hw.ROOT / "scripts/topics").glob("*.txt"):
        rows = f.read_text("utf-8").splitlines()
        d = hw.write(rows[0], "x", " ".join(rows[1:]), stitched=True)
        lines, words = hw._sentences(d["script"]), len(d["script"].split())
        assert d["hook"] == rows[0] and lines[talk.reveal(lines)] == d["answer"], f.name
        assert 65 <= words <= 125 and "\u2014" not in d["script"] and d["script"].isascii(), (f.name, words)


def test_every_handwritten_sentence_has_a_picture_that_exists():
    sys.path.insert(0, str(hw.ROOT / "scripts"))
    import build_looks
    import pick_pictures
    got = pick_pictures.pictures()
    assert got.items() <= scenes.chosen().items(), "run python scripts/pick_pictures.py"      # used topics leave theirs behind
    assert set(got.values()) <= set(build_looks.names()) | {"comment"} | take.VIDEOS
    for f in (hw.ROOT / "scripts/topics").glob("*.txt"):
        lines = hw._sentences(f.read_text("utf-8").partition("SCRIPT:")[2])
        assert scenes.cast(lines, library={}, chat=None)[-2:] == ["vault_open", "comment"]


def test_a_breath_after_the_answer_is_not_the_dark_moment():
    beats = [{"start": a, "end": b, "text": x} for a, b, x in
             [(0, 2, "Will it work?"), (2.1, 4, "He waits."), (4.9, 6, "It answers."), (6.35, 7, "Comment PHONE now.")]]
    shots = director.direct(beats, use_llm=False)
    assert [s["text"] for s in shots if s.get("held")] == ["He waits."]


def test_a_slow_line_early_on_does_not_take_the_silence():
    beats = [{"start": a, "end": b, "text": x} for a, b, x in
             [(0, 2, "Can it hear you?"), (2.1, 4, "You said that's fine."), (5.0, 6, "It wasn't."), (6.2, 8, "Nobody asks twice."),
              (8.7, 10, "Mine hears you."), (10.2, 11, "Comment TONE now.")]]
    shots = director.direct(beats, use_llm=False)
    assert [s["text"] for s in shots if s.get("held")] == ["Nobody asks twice."]


def test_nothing_sounds_in_the_pause_before_the_answer():
    from vtuber import soundtrack
    beats = [{"start": 0.0, "end": 3.0, "text": "Ask it."}, {"start": 3.0, "end": 6.0, "held": 5.2, "text": "It works for them."},
             {"start": 6.0, "end": 9.0, "text": "Yes you can."}, {"start": 9.0, "end": 11.0, "text": "Comment TRICK."}]
    got = soundtrack.plan({"beats": beats, "background": "take", "captions": []})
    assert got[2]["sfx"] == "none" and got[1]["sfx"] != "none"


def test_the_hook_clip_softens_under_our_first_line():
    import numpy as np
    from vtuber import compose
    img = np.zeros((compose.H, compose.W, 3), np.float32)
    img[:, ::2] = 255
    same = img.copy()
    compose._soften(same, 0)
    assert (same == img).all()
    compose._soften(img, 1)
    assert img.std() < 25 and img.mean() < 110
