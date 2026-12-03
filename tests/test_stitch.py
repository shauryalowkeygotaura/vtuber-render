import subprocess
from pathlib import Path

import pytest

from vtuber import stitch


def test_url_whitelist():
    assert stitch.is_url("https://www.youtube.com/shorts/abc_123-X")
    assert stitch.is_url("https://www.instagram.com/reel/Df7I0Cmv3r6/?igsh=x")
    assert not stitch.is_url("http://example.com/a")          # https only
    assert not stitch.is_url("https://x.com/a b")              # no spaces
    assert not stitch.is_url("https://x.com/a;rm -rf")         # no shell chars
    assert not stitch.is_url("--exec=evil")


def test_window_cuts_after_first_full_sentence_in_range():
    segs = [{"start": 0, "end": 0.9, "text": "Hey."},                       # too early
            {"start": 0.9, "end": 3.2, "text": "AI receptionists cost a fortune."},
            {"start": 3.2, "end": 7.5, "text": "Here's why."}]
    assert stitch.pick_window(segs, 20) == 3.35


def test_window_falls_back_to_max():
    segs = [{"start": 0, "end": 9.0, "text": "one long run on sentence"}]
    assert stitch.pick_window(segs, 20) == stitch.MAX_S
    assert stitch.pick_window([], 3.0) == 3.0                              # short clip: its own end


def _ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.mark.skipif(subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode != 0, reason="no ffmpeg")
def test_prepend_joins_landscape_clip_and_reel(tmp_path: Path):
    clip, reel, out = tmp_path / "c.mp4", tmp_path / "r.mp4", tmp_path / "o.mp4"
    _ff(["-f", "lavfi", "-i", "testsrc=s=640x360:d=4:r=25", "-f", "lavfi", "-i", "sine=d=4",
         "-shortest", str(clip)])
    _ff(["-f", "lavfi", "-i", "color=c=red:s=1080x1920:d=2:r=30", "-f", "lavfi", "-i", "sine=f=600:d=2",
         "-shortest", str(reel)])
    stitch.prepend(clip, 1.5, reel, out)
    dur, has_audio = stitch._probe(out)
    assert has_audio and 3.3 < dur < 3.8
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    assert r.stdout.strip() == "1080,1920"


def test_label_whitelist_blocks_filter_injection():
    assert stitch.clean_label("Jeff Bezos") == "Jeff Bezos"
    assert stitch.clean_label("x':drawtext=text='pwn;[0:v]") == "x'drawtexttext'pwn0v"
    assert len(stitch.clean_label("a" * 99)) == 40


@pytest.mark.skipif(subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode != 0, reason="no ffmpeg")
def test_trim_burns_label_and_makes_vertical(tmp_path: Path):
    clip, out = tmp_path / "c.mp4", tmp_path / "t.mp4"
    _ff(["-f", "lavfi", "-i", "testsrc=s=640x360:d=6:r=25", "-f", "lavfi", "-i", "sine=d=6", "-shortest", str(clip)])
    stitch.trim(clip, 2.0, out, start=1.0, label="Jeff Bezos")
    dur, _ = stitch._probe(out)
    assert 1.8 < dur < 2.3
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    assert r.stdout.strip() == "1080,1920"
