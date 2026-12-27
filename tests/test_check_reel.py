"""The gate in front of the daily folder: it must refuse the faults that really shipped."""
import subprocess

import pytest

from scripts import check_reel

BEATS = [{"start": 0, "end": 7, "held": 7.0}, {"start": 7.7, "end": 13}]


def clip(path, hush):
    """14 s of moving picture and a tone, which stops from 7.0 to 7.7 s when `hush`."""
    vol = "volume=0:enable='between(t,7.0,7.7)'" if hush else "anull"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=180x320:r=15:d=14.5", "-f", "lavfi", "-i",
                    "sine=f=300:d=14.5", "-af", vol, "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def test_a_silence_before_the_answer_passes(tmp_path):
    assert check_reel.problems(clip(tmp_path / "a.mp4", True), BEATS) == []


def test_music_running_over_the_silence_is_refused(tmp_path):
    assert any("no silence" in p for p in check_reel.problems(clip(tmp_path / "a.mp4", False), BEATS))


def test_a_reel_cut_short_is_refused(tmp_path):
    long = [*BEATS, {"start": 13, "end": 30}]
    assert any("it stops at" in p for p in check_reel.problems(clip(tmp_path / "a.mp4", True), long))


@pytest.mark.parametrize("lead", [0.0, 1.0])
def test_the_clip_in_front_moves_the_silence(tmp_path, lead):
    beats = [{**b, "start": b["start"] - lead, "end": b["end"] - lead, **({"held": b["held"] - lead} if "held" in b else {})} for b in BEATS]
    assert check_reel.problems(clip(tmp_path / "a.mp4", True), beats, lead) == []
