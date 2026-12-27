import pytest

from scripts import ship
from vtuber import scenes, score, take


def _beats(*rows):
    return [{"start": s, "end": e, "text": t} for s, e, t in rows]


def test_scenes_are_back_to_back_and_neighbours_share_a_scene():
    p = take.plan(["clip", "cash_tower", "cash_tower", "comic_zero"], [(0, 1), (1.1, 2), (2, 3), (3, 6)],
                  [{"text": "Zero dollars", "start": 5.0}])
    assert [s["name"] for s in p["scenes"]] == ["clip", "cash_tower", "comic_zero"]
    assert all(a["end"] == b["start"] for a, b in zip(p["scenes"], p["scenes"][1:]))
    assert p["scenes"][2]["hit"] == 5.0
    assert p["duration"] >= 6 + 1.5   # the last scene outlives the music tail


def test_ball_never_travels_the_same_way_twice_or_dives_into_a_dot():
    names = ["clip", "pause", "vox", "ink_ear", "coin_monster", "felt_stitch", "flat_birds", "neon_comment"]
    w = take.ways(names)
    assert w[0] == "" and all(a != b for a, b in zip(w, w[1:]))
    assert all(not (via == "dive" and prev in take.SMALL_OUT) for via, prev in zip(w[1:], names))


def test_every_look_is_drawable_and_has_a_ball():
    page = take.PAGE.read_text(encoding="utf-8")
    for name in scenes.looks():
        assert f"  {name}: {{ in:" in page or f"CARRY.{name}" in page, f"{name}: no ball position"
        if name in take.VIDEOS:
            assert (scenes.LIBRARY / f"{name}.mp4").exists()


def test_music_follows_the_story():
    b = _beats((0, 2, "What does it cost me?"), (2, 6, "Platforms charge you for every minute."),
               (6, 9, "Groq Whisper listens."), (9, 12, "Silero waits for the pause."), (12, 14, "It books the appointment."),
               (14, 16, "Zero dollars."), (16, 18, "Comment ZERO."))
    assert score.sections(b) == [("price", 0.0), ("think", 6), ("win", 14)]


def test_own_copy_of_a_theme_beats_the_stand_in(tmp_path):
    (tmp_path / "investigations.mp3").write_bytes(b"x")
    assert score.track("think", tmp_path).stem == "investigations"
    (tmp_path / "think.mp3").write_bytes(b"x")
    assert score.track("think", tmp_path).stem == "think"


def test_free_said_early_is_not_the_win():
    assert score.sections(_beats((0, 3, "It is free."), (3, 10, "Groq decides.")))[0][0] != "win"


@pytest.fixture
def video(tmp_path):
    import subprocess
    v = tmp_path / "My Reel.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=270x480:d=6", "-f", "lavfi", "-i",
                    "sine=d=6", "-shortest", str(v)], check=True)
    return v


def test_ship_defaults_to_draft_and_moves_to_ready(video, tmp_path):
    box = tmp_path / "ig"
    d = ship.ship(video, "hi\n#ai", "revengine.notes", box=box, today="2026-12-26")
    assert d == box / "revengine.notes" / "drafts" / "2026-12-26-my-reel"
    assert {f.name for f in d.iterdir()} == {"reel.mp4", "cover.jpg", "post.txt"}
    post = (d / "post.txt").read_text(encoding="utf-8")
    assert "ACCOUNT: revengine.notes" in post and "WHEN: next" in post and "TAGS: #ai" in post
    r = ship.ship(video, "hi #ai", "revengine.notes", ready=True, box=box, today="2026-12-26")
    assert r.parent.name == "ready" and not d.exists()


def test_ship_refuses_reposts_bad_captions_and_unknown_accounts(video, tmp_path):
    (tmp_path / "revengine.notes" / "posted" / "2026-12-26-my-reel").mkdir(parents=True)
    for args, kw in ((("hi", "revengine.notes"), {"today": "2026-12-26"}), (("#a " * 31, "revengine.notes"), {}), (("hi", "someone"), {}),
                     (("hi", "revengine.notes"), {"when": "tomorrow"})):
        with pytest.raises(SystemExit):
            ship.ship(video, *args, box=tmp_path, **kw)


def test_ship_writes_for_all_three_platforms(video, tmp_path, monkeypatch):
    cap = "First line. Is it good? " + "Long " * 40 + "\n\nMusic: A, B by Kevin MacLeod (incompetech.com), CC BY 4.0\n#one #two"
    post = (ship.ship(video, cap, "revengine.notes", box=tmp_path) / "post.txt").read_text(encoding="utf-8")
    snap = next(x for x in post.splitlines() if x.startswith("SNAPCHAT: "))[10:]
    assert "POST TO: instagram, facebook, snapchat" in post and post.index("SNAPCHAT:") < post.index("CAPTION:")
    assert snap == "First line. Is it good? #one #two Music: Kevin MacLeod, CC BY 4.0" and len(snap) <= ship.SNAP_CAPTION
    with pytest.raises(SystemExit):
        ship.snap_caption("Hi. Tracks are CC BY 4.0", "")               # a credit it cannot read is never dropped quietly
    with pytest.raises(SystemExit):
        ship.ship(video, "hi", "revengine.notes", box=tmp_path, to=("tiktok",))


def test_ship_keeps_long_reels_off_snapchat(video, tmp_path, monkeypatch):
    monkeypatch.setattr(ship, "check", lambda _: {"width": 1080, "height": 1920, "seconds": 75.0})
    with pytest.raises(SystemExit):
        ship.ship(video, "hi", "revengine.notes", box=tmp_path)
    post = (ship.ship(video, "hi", "revengine.notes", box=tmp_path, to=("instagram", "facebook")) / "post.txt").read_text(encoding="utf-8")
    assert "POST TO: instagram, facebook\n" in post and "SNAPCHAT" not in post


def test_the_opening_asks_and_never_gives_the_answer_away():
    from vtuber.hookwriter import opening_problems
    bad = {"script": "Learning algorithm? My AI agents reject invented functions. Watch till the end.",
           "answer": "Yes, they reject invented functions automatically."}
    assert len(opening_problems(bad)) == 2
    good = {"script": "That caller is an AI. So what does it cost me to run my own? Stay, I'll tell you at the end.",
            "answer": "My platform fee is zero dollars a minute."}
    assert not opening_problems(good)


def test_every_world_can_be_drawn_and_handed_over():
    import json
    import re
    from vtuber import take
    page = take.PAGE.read_text(encoding="utf-8")
    drawn = set(re.findall(r"^  (\w+): \{ dur:", page, re.M)) | take.VIDEOS | {"comment"}
    carry = set(re.findall(r"^  (\w+): \{ (?:in|out):", page, re.M)) | {"comment"}
    names = {k for k, v in json.loads((take.ROOT / "assets/scenes/looks.json").read_text(encoding="utf-8")).items() if isinstance(v, str)}
    assert names <= drawn and names <= carry
