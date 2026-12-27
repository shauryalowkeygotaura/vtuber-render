"""The whole reel as one take: no cuts. A ball leaves the circle one world ends on and becomes the circle the next
world starts with (scenes/looks.html, `take`). One background video for the full reel, rendered in slices.

Needs node and the drawing engine in vendor/ (python scripts/install_skills.py); `ready()` says if they are there.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "scenes" / "looks.html"
OUT = ROOT / "scenes" / "out"            # beside the page, so the page can fetch from it; gitignored
ENGINE = ROOT / "vendor" / "skill-repos" / "doorlessai_explainer-video" / "core" / "render" / "render-video.mjs"
FPS = 30
VIDEOS = {"pause", "vox"}                # drawn earlier, played back from assets/scenes
HIT = {"comic_zero": r"\b(zero|free|nothing)\b"}   # the moment inside a scene that must land on its word
WAYS = ("drop", "dive", "pack", "splash", "roll")
SMALL_OUT = {"last_light", "let_go", "rain_call", "clip", "pause", "vox", "ink_ear", "felt_stitch", "neon_comment"}   # circles too small to fly into


def ready() -> bool:
    return ENGINE.exists() and shutil.which("node") is not None


def ways(names: list[str]) -> list[str]:
    """How the ball travels into each scene. Never the same twice in a row; no diving into a tiny circle."""
    out, k = [""], 0
    for i in range(1, len(names)):
        while WAYS[k % len(WAYS)] == out[-1] or (WAYS[k % len(WAYS)] == "dive" and names[i - 1] in SMALL_OUT):
            k += 1
        out.append(WAYS[k % len(WAYS)])
        k += 1
    return out


def plan(names: list[str], spans: list[tuple[float, float]], captions: list[dict], dies: dict[str, float] | None = None) -> dict:
    """Scenes back to back over the reel. Neighbouring lines with one scene share it.
    `dies`: {dark scene: the second its light goes out}, the moment the voice stops."""
    scenes: list[dict] = []
    for name, (s, e) in zip(names, spans):
        if scenes and scenes[-1]["name"] == name:
            scenes[-1]["end"] = e
        else:
            scenes.append({"name": name, "start": s, "end": e})
    for a, b in zip(scenes, scenes[1:]):
        a["end"] = b["start"]
    for s, via in zip(scenes, ways([s["name"] for s in scenes])):
        s["via"] = via
        if s["name"] in (dies or {}):
            s["hit"] = round(dies[s["name"]], 3)
        if s["name"] in HIT:
            said = [c["start"] for c in captions if s["start"] - 0.05 <= c["start"] < s["end"]
                    and re.search(HIT[s["name"]], c["text"], re.I)]
            if said:
                s["hit"] = round(said[-1], 3)
    scenes[0]["first"] = True
    return {"duration": scenes[-1]["end"] + 1.6, "scenes": scenes}


def _run(cmd: list[str], what: str) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f"{what} failed: {(r.stderr or r.stdout)[-400:]}")


def _frames(src: Path, extra: list[str], vf: str) -> tuple[str, int]:
    """The clip as stills the page can draw. Returns (path from the page, count)."""
    st = src.stat()
    d = OUT / "frames" / hashlib.sha1(f"{src}|{st.st_mtime_ns}|{extra}|{vf}".encode()).hexdigest()[:14]
    if not (d / "done").exists():
        d.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-v", "error", "-y", *extra, "-i", str(src), "-vf", vf, "-q:v", "2", str(d / "%04d.jpg")], "frames")
        (d / "done").write_text("")
    return f"out/frames/{d.name}", len(list(d.glob("*.jpg")))


def render(p: dict, clip: Path | None = None, cut: float = 0.0, workers: int = 3) -> Path:
    """`clip`/`cut`: the hook clip and the second it stops at. Its last moments run backwards behind the first
    line, so the picture carries on from the exact frame the clip ended on, with no jump."""
    fit = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
    for s in p["scenes"]:
        if s["name"] == "clip":
            if clip is None:
                raise RuntimeError("the take has a clip scene but no clip")
            back = min(cut, s["end"] - s["start"] + 0.8)
            s["frames"], s["n"] = _frames(clip, ["-ss", f"{cut - back:.3f}", "-t", f"{back:.3f}"], f"{fit},reverse")
        elif s["name"] in VIDEOS:
            s["frames"], s["n"] = _frames(ROOT / "assets" / "scenes" / f"{s['name']}.mp4", [], fit)
    text = json.dumps(p, sort_keys=True)
    key = hashlib.sha1((text + PAGE.read_text(encoding="utf-8")).encode()).hexdigest()[:14]
    out = OUT / f"take_{key}.mp4"
    if out.exists():
        return out
    OUT.mkdir(parents=True, exist_ok=True)
    pj = OUT / f"take_{key}.json"
    pj.write_text(text, encoding="utf-8")
    n, parts = round(p["duration"] * FPS), max(1, workers) * 2
    marks = [round(n * k / parts) / FPS for k in range(parts + 1)]
    segs = [OUT / f"take_{key}.{k:02d}.mp4" for k in range(parts)]

    def one(k: int) -> None:
        a, b = marks[k], marks[k + 1]
        if not segs[k].exists():
            tmp = segs[k].with_suffix(".part.mp4")
            cmd = ["node", "scripts/take.mjs", f"scenes/looks.html?scene=take&plan=out/{pj.name}&from={a:.3f}&to={b:.3f}",
                   f"{a:.6f}", f"{b:.6f}", str(tmp)]
            try:
                _run(cmd, f"take slice {k}")
            except RuntimeError as e:   # the page has 15 s to load; a busy machine can miss it once
                if "Timeout" not in str(e):
                    raise
                _run(cmd, f"take slice {k}")
            tmp.replace(segs[k])
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(one, range(parts)))
    lst = OUT / f"take_{key}.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs), encoding="utf-8")
    tmp = out.with_suffix(".part.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(tmp)], "take join")
    tmp.replace(out)
    for f in segs + [lst]:
        f.unlink(missing_ok=True)
    return out
