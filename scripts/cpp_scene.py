"""Render a C++ scene (skill: code-to-video-cpp, 630 looks) to a clip, on this PC, several frames at a time.

    python scripts/cpp_scene.py --get 503 scenes/cpp/tram          # editable copy of look 503
    python scripts/cpp_scene.py scenes/cpp/tram --still 76         # one frame: scenes/cpp/tram/still-76.png
    python scripts/cpp_scene.py scenes/cpp/tram --out scenes/out/tram.mp4            # 1080x1920
    python scripts/cpp_scene.py scenes/cpp/tram --out x.mp4 --size 1920x1080         # for format-render

Needs `pip install ziglang==0.17.1` (the C++ compiler; the very first build takes about 5 minutes, later ones seconds).
Studies run 6 seconds, 144 frames at 24 fps. Edit the C++ in the copy: ours must show our story, never the sample's.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "code-to-video-cpp"
QUIET = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)     # keep the PC usable while it renders


def get(number: str, dest: Path) -> None:
    if not re.fullmatch(r"\d{1,3}", number) or dest.exists():
        raise SystemExit("give a look number, and a folder that does not exist yet")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "scripts/styles.py", "extract", number, str(dest.resolve())], cwd=SKILL, check=True)


def build(study: Path) -> list[str]:
    """Compile the study. Returns the command that prints raw frames: + width, height, first frame, count."""
    m = re.search(r"tools/(render|print_study)\.py (\d{2,3})([a-d])\b", (study / "run.sh").read_text(encoding="utf-8"))
    if not m:
        raise SystemExit(f"{study} is not a study from the skill")
    src = study / "src" / m[2]
    env = {**os.environ, "PATH": f"{ROOT / 'scripts' / 'cpp'}{os.pathsep}{os.environ['PATH']}"}
    bash = r"C:\Program Files\Git\bin\bash.exe" if os.name == "nt" else "bash"      # plain "bash" is WSL on Windows
    r = subprocess.run([bash, "build.sh"], cwd=src, env=env, capture_output=True, text=True)
    exe = src / "render"
    if not exe.exists() or exe.stat().st_mtime < time.time() - 600 and r.returncode:
        raise SystemExit(f"the C++ did not compile:\n{r.stderr[-3000:]}")
    if os.name == "nt":                                                             # Windows only starts *.exe
        os.replace(exe, src / "render.exe")
        exe = src / "render.exe"
    return [str(exe), m[3] if m[1] == "render" else "a"]


def frame(cmd: list[str], w: int, h: int, n: int) -> bytes:
    r = subprocess.run([*cmd, str(w), str(h), str(n), "1"], cwd=Path(cmd[0]).parent, capture_output=True, creationflags=QUIET)
    if r.returncode or len(r.stdout) != w * h * 3:
        raise SystemExit(f"frame {n} failed (exit {r.returncode}, {len(r.stdout)} bytes, expected {w * h * 3})")
    return r.stdout


def ffmpeg(w: int, h: int, *out: str) -> list[str]:
    return ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-", *out]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("study", type=Path)
    ap.add_argument("--get", metavar="LOOK")
    ap.add_argument("--still", type=int)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--frames", type=int, default=144)
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) // 2))
    a = ap.parse_args()
    if a.get:
        get(a.get, a.study)
        return 0
    m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", a.size)
    if not m or (a.still is None) == (a.out is None):
        raise SystemExit("give --still N or --out clip.mp4, and --size like 1080x1920")
    W, H = int(m[1]), int(m[2])
    w, h = -(-W // 32) * 32, -(-H // 32) * 32          # the renderers want multiples of 32; the extra edge is cropped
    crop, cmd, t0 = f"crop={W}:{H}", build(a.study), time.time()
    if a.still is not None:
        out = a.study / f"still-{a.still}.png"
        subprocess.run(ffmpeg(w, h, "-vf", crop, "-frames:v", "1", str(out)), input=frame(cmd, w, h, a.still), check=True)
    else:
        out = a.out
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part.mp4")
        ff = subprocess.Popen(ffmpeg(w, h, "-vf", f"{crop},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264",
                                     "-crf", "15", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(part)), stdin=subprocess.PIPE)
        with ThreadPoolExecutor(a.jobs) as ex:
            for i in range(0, a.frames, a.jobs):       # in small groups, so finished frames never pile up in memory
                for raw in ex.map(lambda n: frame(cmd, w, h, n), range(i, min(i + a.jobs, a.frames))):
                    ff.stdin.write(raw)
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
        os.replace(part, out)
    print(json.dumps({"out": str(out), "seconds_to_render": round(time.time() - t0)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
