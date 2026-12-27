"""Refuse a reel that is broken, so nobody has to catch it by watching. Exit 1 with the reasons.

    python scripts/check_reel.py output/<name>.mp4 edits/<name>.json

It checks what has really gone wrong before: no music or one flat bed, no silence before the answer, a dead or missing
voice, black or frozen picture, a video that is cut short. Whether the script is any good is judged before the render.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

QUIET = 14          # dB the pause before the answer must drop below the rest of the reel
BLACK, FROZEN = 0.7, 4.0        # seconds
TAIL = 1.5          # compose.TAIL_HOLD


def _ff(video: Path, *args: str) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), *args, "-f", "null", "-"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode:
        raise RuntimeError(f"ffmpeg could not read {video.name}: {r.stderr[-200:]}")
    return r.stderr


def loudness(video: Path, start: float, end: float) -> float:
    """Mean volume in dB between two moments."""
    m = re.search(r"mean_volume: (-?[\d.]+|-inf)", _ff(video, "-vn", "-af", f"atrim={start:.3f}:{end:.3f},volumedetect"))
    return -99.0 if not m or m[1] == "-inf" else float(m[1])


def seconds(video: Path, stream: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", "stream=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, timeout=60)
    try:
        return float(r.stdout.strip().splitlines()[0].strip(","))
    except (IndexError, ValueError):
        return 0.0


def problems(video: Path, beats: list[dict], lead: float = 0.0) -> list[str]:
    """`lead`: seconds of hook clip in front of the avatar's part, which the plan's times do not count."""
    out, end = [], beats[-1]["end"] + lead
    pic, snd = seconds(video, "v:0"), seconds(video, "a:0")
    if not snd:
        return ["it has no sound"]
    if min(pic, snd) < end - 0.3:
        out.append(f"it stops at {min(pic, snd):.1f}s but the script runs to {end:.1f}s")
    if not 12 <= pic <= 90:
        out.append(f"it is {pic:.0f}s long")
    body = loudness(video, lead, end)
    if body < -30:
        out.append(f"it is almost silent ({body:.0f} dB)")
    for a, b in zip(beats, beats[1:]):
        if a.get("held") and b["start"] - a["held"] > 0.3:
            hush = loudness(video, lead + a["held"] + 0.12, lead + b["start"] - 0.05)
            if hush > body - QUIET:
                out.append(f"no silence before the answer: {hush:.0f} dB at {lead + a['held']:.1f}s, the reel is {body:.0f} dB")
    seen = _ff(video, "-an", "-vf", f"blackdetect=d={BLACK}:pix_th=0.04,freezedetect=n=-60dB:d={FROZEN}")
    out += [f"black picture at {float(t):.1f}s" for t in re.findall(r"black_start:([\d.]+)", seen)]
    out += [f"the picture freezes at {float(t):.1f}s" for t in re.findall(r"freeze_start: ([\d.]+)", seen) if float(t) < end - FROZEN]
    return out


def main(video: str, plan: str) -> int:
    v, d = Path(video), json.loads(Path(plan).read_text(encoding="utf-8"))
    beats = d["beats"]
    lead = seconds(v, "v:0") - beats[-1]["end"] - TAIL       # what is left over is the hook clip in front
    lead = lead if lead > 1 else 0.0
    bad = problems(v, beats, lead)
    if not v.with_suffix(".mix.wav").is_file():
        bad.append("the soundtrack was not mixed: voice only")
    for b in bad:
        print(f"::error::reel check: {b}")
    print("reel check: " + ("FAILED" if bad else "ok"))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
