"""Every line gets its own cinematic scene; the avatar stands under it; a stitched clip runs on behind the reply."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from vtuber import compose, scenes

LIB = {"vault_shut": "the answer is coming at the end", "vault_open": "the reward, zero cost", "microphone": "listening, hearing the caller",
       "machine": "stitching parts together", "comment": "comment, message me"}
LINES = ["I'll tell you at the end.", "Whisper listens to the caller.", "Zero dollars.", "Comment ZERO and I'll send it."]


def chat(shots):
    return lambda messages: json.dumps({"shots": shots})


def test_each_line_gets_a_different_scene_and_the_cta_is_the_comment_bubble():
    got = scenes.cast(LINES, "", LIB, chat([{"i": 0, "scenes": ["vault_shut"]}, {"i": 1, "scenes": ["vault_open", "microphone"]},
                                             {"i": 2, "scenes": ["vault_open"]}, {"i": 3, "scenes": ["machine"]}]))
    assert got[0] == "vault_shut" and got[3] == "comment" and len(set(got)) == 4


@pytest.mark.parametrize("reply", ["not json", '{"shots": [{"i": "x"}, 3, {"i": 0, "scenes": ["made_up", 4]}]}', '{"shots": null}'])
def test_a_bad_reply_still_casts_every_line(reply):
    got = scenes.cast(LINES, "", LIB, lambda m: reply)
    assert got[1] == "microphone" and got[3] == "comment" and set(got) <= set(LIB)


def test_scenes_follow_the_quoted_line_not_the_count():
    got = scenes.cast(LINES, "", LIB, chat([{"i": 0, "says": "Whisper listens to the caller", "scenes": ["machine"]},
                                             {"i": 1, "says": "Zero dollars", "scenes": ["vault_open"]}]))
    assert got[1] == "machine" and got[2] == "vault_open"


def test_the_strongest_match_is_served_first_and_tiny_lines_hold_the_scene():
    lib = {n: n for n in ("cash", "pause", "tag", "ear")}
    lines = ["A thousand minutes cost a lot.", "Mine doesn't.", "Silero waits for the pause.", "So, my fee per minute?", "Zero dollars."]
    marks = [{"cash": 9}, {"pause": 6}, {"pause": 10}, {"cash": 7}, {"tag": 10}]
    got = scenes.cast(lines, "", lib, chat([{"i": i, "scores": m} for i, m in enumerate(marks)]), hold=True)
    assert got == ["cash", "cash", "pause", "tag", "tag"]


def test_long_scripts_repeat_but_never_back_to_back():
    got = scenes.cast(["word"] * 17, "", LIB, chat([]))
    assert all(a != b for a, b in zip(got, got[1:]))
    with pytest.raises(RuntimeError, match="build_looks"):
        scenes.cast(LINES, "", {}, chat([]))


def test_library_matches_its_index():
    index = json.loads((scenes.LIBRARY / "index.json").read_text("utf-8"))
    assert {p.stem for p in scenes.LIBRARY.glob("*.mp4")} <= set(index)
    assert scenes.catalogue()


@pytest.mark.parametrize("seconds", [1.1, 2.6, 4.4])
def test_scene_lasts_the_whole_line(tmp_path, seconds):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=108x192:r=30:d=2.6", str(tmp_path / "a.mp4")], check=True)
    out = scenes.fit("a", seconds, tmp_path, tmp_path / "c")
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,duration", "-of", "csv=p=0", str(out)],
                       capture_output=True, text=True).stdout.strip().split(",")
    assert r[:2] == ["1080", "1920"] and float(r[2]) >= seconds
    assert scenes.fit("a", seconds, tmp_path, tmp_path / "c") == out


def test_avatar_moves_under_the_scene_and_split_lines_share_it(monkeypatch, tmp_path):
    monkeypatch.setattr(scenes, "cast", lambda lines, script: [f"s{i}" for i in range(len(lines))])
    monkeypatch.setattr(scenes, "fit", lambda name, sec: (name, round(sec, 2)))
    beats = [{"start": 0, "end": 1, "text": "own", "spot": "center"}, {"start": 1, "end": 2, "text": "a", "spot": "center", "enter": "drop_from_sky"},
             {"start": 2, "end": 3.5, "text": "a", "cont": True, "spot": "center"}, {"start": 3.5, "end": 5, "text": "b", "spot": "center"}]
    with ThreadPoolExecutor(1) as pool:
        clips = compose._backdrops("scenes", beats, "", {0}, pool)
    assert clips == [None, (("s0", 2.5), 0), (("s0", 2.5), 1), (("s1", 1.5), 0.0)]
    assert [b["spot"] for b in beats] == ["center", "under_left", "under_left", "under_right"]
    assert beats[1]["enter"] == "peek_from_bottom"


def test_a_line_nothing_shows_stays_in_the_world_it_is_in():
    lib = {n: n for n in ("cash", "pause", "tag", "ear")}
    lines = ["A thousand minutes cost a lot.", "My uncle likes this kind of thing.", "Silero waits for the pause."]
    marks = [{"cash": 9}, {"tag": 3, "ear": 2}, {"pause": 10}]
    assert scenes.cast(lines, "", lib, chat([{"i": i, "scores": m} for i, m in enumerate(marks)]), hold=True) == ["cash", "cash", "pause"]


def test_a_vote_without_real_scene_names_is_no_vote(capsys):
    lib = {"cash": "money piles up", "ear": "someone listening"}
    seen = []

    def model(messages):
        seen.append(messages[0]["content"])
        return json.dumps({"shots": [{"i": 0, "scores": {"best": 9, "second": 6}}, {"i": 1, "scores": {"best": 9}}]})
    assert scenes.cast(["It is listening closely.", "The money is gone."], "", lib, model, hold=True) == ["ear", "cash"]
    assert "fell back to keywords" in capsys.readouterr().err and "EXAMPLE" not in seen[0] and '"cash": 9' in seen[0]


def test_one_world_does_not_stay_for_ever():
    lib = {"ear": "someone listening", "pen": "a pen writes", "door": "a door opens"}
    line = "word " * 10

    def model(_messages):
        return json.dumps({"shots": [{"i": 0, "scores": {"ear": 9}}, {"i": 1, "scores": {"pen": 4}},
                                     {"i": 2, "scores": {"pen": 4}}, {"i": 3, "scores": {"door": 1}}]})
    assert scenes.cast([line] * 4, "", lib, model, hold=True) == ["ear", "ear", "pen", "pen"]
