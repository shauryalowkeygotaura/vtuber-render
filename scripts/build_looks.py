"""Render the code-drawn scenes in scenes/looks.html: python scripts/build_looks.py [--aspect 16x9 --out DIR] [--sheet] [scene ...]

About 10 to 25 s a scene (more when the PC is busy): a headless browser draws every frame. Needs the channel-style-explainer skill
(python scripts/install_skills.py, then npm install in its vendor folder). --sheet = one still sheet per scene.
"""
import argparse
import pathlib
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT / "vendor/skill-repos/doorlessai_explainer-video"
PAGE = ROOT / "scenes/looks.html"


def names():
    return re.findall(r"^  ([a-z]\w+): \{ dur:", PAGE.read_text("utf-8"), re.M)


def build(name, aspect, out, sheet):
    t, dest = time.time(), out / f"{name}.mp4"
    part = out / f"{name}.part.mp4"
    r = subprocess.run(["node", "core/render/render-video.mjs", f"{PAGE.as_posix()}?scene={name}", "--aspect", aspect.replace("x", ":"),
                        "--out", str(part)], cwd=ENGINE, capture_output=True, text=True, errors="replace")
    if r.returncode or not part.is_file():
        return f"FAILED {name}: {(r.stderr or r.stdout)[-400:]}"
    for wait in (1, 2, 4, 8, 0):        # OneDrive may hold a new file while it syncs it
        try:
            part.replace(dest)
            break
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)
    if sheet:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dest), "-vf", f"fps=2,scale={200 if aspect == '9x16' else 380}:-1,tile=5x1",
                        "-frames:v", "1", str(out / f"{name}.png")], check=True)
    return f"done {name} {time.time() - t:.0f}s"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenes", nargs="*")
    ap.add_argument("--aspect", default="9x16", choices=["9x16", "16x9"])
    ap.add_argument("--out", default="assets/scenes")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--sheet", action="store_true")
    a = ap.parse_args()
    out = (ROOT / a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if unknown := set(a.scenes) - set(names()):
        sys.exit(f"no such scene: {', '.join(sorted(unknown))}")
    with ThreadPoolExecutor(a.workers) as pool:
        got = list(pool.map(lambda n: build(n, a.aspect, out, a.sheet), a.scenes or names()))
    print("\n".join(got))
    sys.exit(any(m.startswith("FAILED") for m in got))
