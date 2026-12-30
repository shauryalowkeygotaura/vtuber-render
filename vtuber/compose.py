"""compose.py -- render an edit.json: a cinematic scene per line + puppet + moves (+ optional audio).

edit.json (written by the director, editable by hand):
{
  "seed": 7,
  "audio": "output/x.voice.mp3" | null,
  "beats": [
    {"start": 0.0, "end": 2.2, "text": "...", "emotion": "happy", "talk": [0..1 per frame] (optional),
     "spot": "center_big", "enter": "drop_from_sky", "camera": "zoom_punch",
     "arms": "wave",
     "vfx": "chipmunk", "mfx": "drop", "sfx": "boing",      (optional, see soundtrack.py)
     "clip": "scenes/out/x.mp4", "clip_from": 2.0}          (optional: this shot's own clip instead of a scene)
  ],
  "music": {"mood": "funky" | "auto", "file": null, "gain_db": -17} | null,
  "background": "scenes" | "explain" | "none",   (a cinematic scene per line, a drawn graphic, or the avatar alone)
  "soundtrack": true      (false = dry voice only)
}
Unknown names fall back to safe defaults, so a hand edit can never crash a render.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from vtuber import moves
from vtuber.mechhand import TOOLS
from vtuber.avatar import Rig
from vtuber.puppet import Puppet

W, H, FPS = moves.W, moves.H, 30
TAIL_HOLD = 1.5   # seconds the last frame is held when a soundtrack is mixed in (reverb tail + music fade)
FEET = (390.0, 1335.0)     # body centre x and feet y in rig-base.png
EMOTIONS = tuple(Rig.LOOKS)
GLIDE = 0.42   # seconds the avatar takes to move to the next spot in a one-take reel


def _m(tx=0.0, ty=0.0, rot=0.0, sx=1.0, sy=1.0):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float32)
    S = np.diag([sx, sy, 1]).astype(np.float32)
    T = np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1]], np.float32)
    return T @ R @ S


def clean(beat: dict) -> dict:
    """Whitelist every field: anything unknown becomes the safe default."""
    b = dict(beat)
    b["spot"] = b.get("spot") if b.get("spot") in moves.SPOTS else "center"
    b["enter"] = b.get("enter") if b.get("enter") in moves.ENTRANCES else "none"
    b["camera"] = b.get("camera") if b.get("camera") in moves.CAMERAS else "none"
    b["arms"] = b.get("arms") if b.get("arms") in moves.ARMS else "idle"
    b["emotion"] = b.get("emotion") if b.get("emotion") in EMOTIONS else "neutral"
    b["hand"] = b.get("hand") if b.get("hand") in TOOLS else "none"
    if b["hand"] != "none" and b["spot"] in ("center_big", "half_left", "half_right"):
        b["spot"] = "center"   # a tool at the end of a raised arm is off-frame in close-ups
    return b


class ClipReader:
    def __init__(self, path: Path | None):
        self.cap = cv2.VideoCapture(str(path)) if path else None
        self.last = None

    def frame(self) -> np.ndarray:
        if self.cap is not None:
            ok, fr = self.cap.read()
            if not ok:  # loop the clip if the beat outlasts it
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, fr = self.cap.read()
            if ok:
                self.last = cv2.resize(fr, (W, H)) if fr.shape[:2] != (H, W) else fr
        if self.last is None:
            self.last = np.full((H, W, 3), (55, 47, 114), np.uint8)
        return self.last


FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "JetBrainsMono-ExtraBold.ttf"
_fonts: dict = {}


def _caption(frame: np.ndarray, text: str, pop: float) -> np.ndarray:
    """Word-chunk caption, cream on a heavy outline, popping in."""
    from PIL import Image, ImageDraw, ImageFont  # noqa: PLC0415
    size = int(84 * pop)
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(str(FONT), max(8, size))
    y0 = int(H * 0.66)
    band = Image.fromarray(cv2.cvtColor(frame[y0:y0 + 260], cv2.COLOR_BGR2RGB))
    ImageDraw.Draw(band).text((W / 2, 130), text.upper(), font=_fonts[size], fill=(240, 228, 204),
                              stroke_width=10, stroke_fill=(16, 12, 14), anchor="mm")
    frame[y0:y0 + 260] = cv2.cvtColor(np.asarray(band), cv2.COLOR_RGB2BGR)
    return frame


def _soften(canvas: np.ndarray, k: float) -> None:
    """Blur and darken in place, k 0 (untouched) to 1."""
    if k <= 0:
        return
    small = cv2.GaussianBlur(cv2.resize(canvas, (W // 8, H // 8), interpolation=cv2.INTER_AREA), (0, 0), 3.0)
    canvas *= 1 - k
    canvas += cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR) * (0.72 * k)


RIM = (236, 246, 255)   # BGR, cool white


def _rim(canvas: np.ndarray, layer: np.ndarray, a: np.ndarray, px: int = 7):
    """Comic sticker edge + soft glow behind the avatar so it reads on any background.
    layer + a = premultiplied BGR and its alpha (puppet.draw output). The outline is built at half
    resolution and the glow at 1/4 (full-res morphology cost ~700 ms a frame)."""
    ys, xs = np.nonzero(a[::4, ::4] > 8)
    if not len(ys):
        return
    y0, y1 = max(0, ys.min() * 4 - 44), min(H, ys.max() * 4 + 48)
    x0, x1 = max(0, xs.min() * 4 - 44), min(W, xs.max() * 4 + 48)
    sub = a[y0:y1, x0:x1]
    h, w = sub.shape
    half = cv2.resize(sub, (w // 2, h // 2), interpolation=cv2.INTER_AREA).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (px + 1, px + 1))
    edge = cv2.dilate(half, k)
    quarter = cv2.resize(edge, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    glow = cv2.resize(cv2.GaussianBlur(quarter, (0, 0), 3.5), (w // 2, h // 2), interpolation=cv2.INTER_LINEAR)
    rim = cv2.max(edge, (glow.astype(np.float32) * 0.55).astype(np.uint8))
    rim = cv2.resize(rim, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32) * (1 / 255.0)
    roi = canvas[y0:y1, x0:x1]
    inv = 1 - rim
    cv2.multiply(roi, cv2.merge([inv, inv, inv]), dst=roi)
    cv2.add(roi, cv2.merge([rim * np.float32(c) for c in RIM]), dst=roi)
    inv = 1 - sub * (1 / 255.0)
    cv2.multiply(roi, cv2.merge([inv, inv, inv]), dst=roi)
    cv2.add(roi, layer[y0:y1, x0:x1], dst=roi)


def _puff(canvas: np.ndarray, p: Puppet, pose: dict, root: np.ndarray, side: str, u: float):
    """Cartoon smoke puff at the wrist while a tool snaps on."""
    T = p.transforms(pose)[f"{side}_hand"]
    w = p.j[side]["wrist"]
    c = (root @ T) @ np.array([w[0], w[1], 1.0])
    k = u / 0.4
    s = math.sqrt(abs(np.linalg.det(root[:2, :2])))
    alpha = (1 - k) ** 1.5
    for j in range(7):
        ang = j * 2 * math.pi / 7 + 0.4
        r = (18 + 70 * k) * s * (0.8 + 0.4 * ((j * 37) % 5) / 5)
        cx, cy = int(c[0] + math.cos(ang) * r), int(c[1] + math.sin(ang) * r)
        rad = max(2, int((26 - 10 * k) * s))
        layer = canvas.copy()
        cv2.circle(layer, (cx, cy), rad, (245, 245, 250), -1, cv2.LINE_AA)
        cv2.circle(layer, (cx, cy), rad, (40, 36, 44), max(1, int(2 * s)), cv2.LINE_AA)
        canvas[...] = canvas * (1 - alpha) + layer * alpha


RIG = Path(__file__).resolve().parent.parent / "assets/avatar/rig-base.png"
_P: Puppet | None = None


def _frames(edit: dict, beats: list[dict], clips: list, i0: int, i1: int, out: Path) -> Path:
    """Render frames [i0, i1) to a silent segment. Runs in a worker process."""
    global _P
    if _P is None:
        _P = Puppet.build(RIG)
    p = _P
    seed = int(edit.get("seed", 7))
    one_take = edit.get("background") == "take"
    caps = edit.get("captions") or []
    mtrack, wtrack = edit.get("mouth") or [], edit.get("widen") or []
    readers: dict[int, ClipReader] = {}
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-framerate", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                           "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    bi = 0
    canvas, warped = np.empty((H, W, 3), np.float32), np.empty((H, W, 3), np.float32)   # reused every frame
    layer, alpha = np.empty((H, W, 3), np.float32), np.empty((H, W), np.float32)
    for i in range(i0, i1):
        t = i / FPS
        while bi < len(beats) - 1 and t >= beats[bi]["end"]:
            bi += 1
        b = beats[bi]
        u = max(0.0, t - b["start"])
        if bi not in readers:  # open this beat's clip at the right frame for this segment
            src = clips[bi]   # a path, or (path, offset s) when a split line shares one graphic
            path, off = src if isinstance(src, tuple) else (src, 0.0)
            readers[bi] = ClipReader(path)
            if readers[bi].cap is not None:
                readers[bi].cap.set(cv2.CAP_PROP_POS_FRAMES, int((u + off) * FPS))
        rng = np.random.default_rng(seed * 1000 + bi)

        canvas[...] = readers[bi].frame()
        if b.get("soft"):    # our first line over the still-moving hook clip: the clip blurs, so its own captions don't fight ours
            _soften(canvas, min(1.0, (t - b["soft"][0]) / 0.3, max(0.0, b["soft"][1] - t) / 0.3))
        scale, sx_, fy = moves.SPOTS[b["spot"]]
        glide = moves.smooth(u / GLIDE) if one_take and bi else 1.0
        if glide < 1:   # one take: he hops across to the next spot, never jumps there
            s0, x0, y0 = moves.SPOTS[beats[bi - 1]["spot"]]
            hop = math.sin(glide * math.pi) * 90 * (x0 != sx_)
            scale, sx_, fy = s0 + (scale - s0) * glide, x0 + (sx_ - x0) * glide, y0 + (fy - y0) * glide - hop
        dx, dy, rot, qx, qy = moves.enter(b["enter"], u, rng)
        breathe = 1 + 0.012 * math.sin(t * 3.1)
        bob = 10 * math.sin(t * 4.4)
        root = _m(sx_ + dx, fy + dy + bob, rot + 1.5 * math.sin(t * 1.7), scale * qx, scale * qy * breathe) @ \
            _m(-FEET[0], -FEET[1])
        pose = moves.arms(b["arms"], u)
        if glide < 1:   # the arms leave from where the last line left them
            prev = moves.arms(beats[bi - 1]["arms"], beats[bi]["start"] - beats[bi - 1]["start"] + u)
            for k_ in set(prev) | set(pose):
                a_, b_ = prev.get(k_, 0.0), pose.get(k_, 0.0)
                if isinstance(a_, (int, float)) and isinstance(b_, (int, float)):
                    pose[k_] = a_ + (b_ - a_) * glide
        pose["head"] = pose.get("head", 0) + 4 * math.sin(t * 2.3)
        side = None
        if b["hand"] != "none":   # tool swap: pops onto the free arm with a smoke puff
            side = "A" if b["arms"] == "point_left" else "B"
            if b["arms"] in ("idle", "shrug") and b["hand"] != "rocket":
                pose.update({f"{side}_shoulder": 70 * moves.back(u / 0.35), f"{side}_elbow": 100 * moves.back(u / 0.35)})
            if b["hand"] == "rocket":   # fist fires off along the arm and flies back
                pose.update({f"{side}_shoulder": 90 * moves.back(u / 0.3), f"{side}_elbow": 0})
                out_k = moves.smooth((u - 0.45) / 0.35) - moves.smooth((u - 1.3) / 0.5)
                pose[f"{side}_hand_launch"] = 950 * out_k
            pose[f"{side}_hand_kind"] = b["hand"]
            pose[f"{side}_hand_scale"] = moves.back(u / 0.28, 2.2)
            pose[f"{side}_hand_phase"] = int(t * 15)
        mouth = float(mtrack[i]) * 1.1 if i < len(mtrack) else 0.0
        widen = float(wtrack[i]) if i < len(wtrack) else 0.0
        face = {"emotion": b["emotion"], "t": t, "open_": min(1.0, mouth), "widen": widen,
                "blink": 1.0 if (t % 3.1) < 0.09 else 0.0}
        layer.fill(0)
        alpha.fill(0)
        p.draw(pose, root, layer, alpha, face)
        _rim(canvas, layer, alpha)
        if side and u < 0.4:
            _puff(canvas, p, pose, root, side, u)
        cdx, cdy, z, crot = moves.camera(b["camera"], u, seed * 7919 + bi)
        if (cdx, cdy, z, crot) != (0, 0, 1, 0):
            M = cv2.getRotationMatrix2D((W / 2, H / 2), crot, z)
            M[0, 2] += cdx
            M[1, 2] += cdy
            cv2.warpAffine(canvas, M, (W, H), dst=warped, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            canvas, warped = warped, canvas
        frame = np.clip(canvas, 0, 255, out=canvas).astype(np.uint8)
        cap = next((c for c in caps if c["start"] - 0.02 <= t <= c["end"] + 0.12), None)
        if cap:
            frame = _caption(frame, cap["text"], min(1.0, (t - cap["start"]) * 8 + 0.6))
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on segment {out.name}")
    return out


# A worker holds a puppet, decoded clips and an ffmpeg encoder. The old
# comment said ~0.6 GB, but 6 workers + a Claude session OOM-killed the
# reel-v5 render on this 15 GB laptop (2026-10-31), so size the pool from
# memory that is actually FREE, not from core count (18 cores said 6).
WORKER_GB = 1.5
RESERVE_GB = 3.0  # left for the OS, the browser and the Claude session


def default_workers(free_gb: float | None = None, cpus: int | None = None) -> int:
    import os
    if free_gb is None:
        try:
            import psutil
            free_gb = psutil.virtual_memory().available / 1024**3
        except Exception:
            free_gb = RESERVE_GB + 2 * WORKER_GB  # unknown: assume room for 2
    cpus = cpus or os.cpu_count() or 2
    by_mem = int((free_gb - RESERVE_GB) // WORKER_GB)
    return max(1, min(6, cpus // 3, by_mem))


CLIPS = Path(__file__).resolve().parent.parent / "assets" / "clips"   # fitted own clips, cached


def own_clip(b: dict, cache: Path = CLIPS) -> Path | None:
    """A shot's own clip (a skill's scene, a product demo, a screen recording), fitted to the reel:
    30 fps, 1080x1920, and a wide clip sits whole on a blurred copy of itself instead of being cropped."""
    if not b.get("clip"):
        return None
    src = Path(b["clip"])
    src = src if src.is_absolute() else Path(__file__).resolve().parent.parent / src
    if not src.is_file():
        print(f"  clip not found, using a scene: {src}", file=sys.stderr)
        return None
    start, secs = max(0.0, float(b.get("clip_from") or 0)), b["end"] - b["start"] + 0.2
    st = src.stat()
    key = hashlib.sha1(f"{src}|{st.st_mtime_ns}|{st.st_size}|{start}|{secs:.2f}|2".encode()).hexdigest()[:16]
    out = cache / f"own_{key}.mp4"
    if out.exists():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.mp4")
    vf = (f"[0:v]fps={FPS},split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"boxblur=40:3,eq=brightness=-0.12[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
          f"[bg][fg]overlay=(W-w)/2:'if(lt(h,H*0.9),H*0.30-h/2,(H-h)/2)',format=yuv420p[v]")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start}", "-i", str(src), "-t", f"{secs:.3f}",
                        "-filter_complex", vf, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "17",
                        "-preset", "veryfast", str(tmp)], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  clip failed, using a scene: {r.stderr[-200:]}", file=sys.stderr)
        return None
    tmp.replace(out)
    return out


def _lines(beats: list[dict], skip: set[int]) -> list[list[int]]:
    """Shots grouped by spoken line: a split long line keeps one picture. `skip`: shots with their own clip."""
    groups: list[list[int]] = []
    for i, b in enumerate(beats):
        if i in skip:
            continue
        if b.get("cont") and groups and groups[-1][-1] == i - 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def _backdrops(kind: str, beats: list[dict], script: str, skip: set[int], pool) -> list:
    """One picture per spoken line, the avatar moved under it, alternating sides so neighbours never look the same.
    kind "scenes": a cinematic scene acting the line out (scenes.py). "explain": a drawn graphic (explainer.py).
    Returns (clip, offset) per beat."""
    groups = _lines(beats, skip)
    if not groups:
        return [None] * len(beats)
    lines = [" ".join(dict.fromkeys(beats[k].get("text", "") for k in g)) for g in groups]
    spans = [beats[g[-1]]["end"] - beats[g[0]]["start"] for g in groups]
    if kind == "scenes":
        from vtuber import scenes
        names = scenes.cast(lines, script)
        jobs = [pool.submit(scenes.fit, n, sec) for n, sec in zip(names, spans)]
    else:
        from vtuber import explainer
        specs = explainer.plan(lines, script)
        names = [sp["type"] for sp in specs]
        jobs = [pool.submit(explainer.render, sp, sec + 0.25, gi) for gi, (sp, sec) in enumerate(zip(specs, spans))]
    clips: list = [None] * len(beats)
    for gi, (g, job) in enumerate(zip(groups, jobs)):
        try:
            path = job.result()
        except RuntimeError as e:
            print(f"  background failed, line {gi}: {e}", file=sys.stderr)
            continue
        for k in g:
            clips[k] = (path, beats[k]["start"] - beats[g[0]]["start"])
            if not beats[k].get("keep_spot"):
                beats[k]["spot"] = "under_left" if gi % 2 == 0 else "under_right"
                if beats[k].get("enter") == "drop_from_sky":   # falling in would cover the picture as it plays
                    beats[k]["enter"] = "peek_from_bottom" if gi % 2 == 0 else "slide_in_right"
    print(f"  {kind}: " + ", ".join(names))
    return clips


def _take(edit: dict, beats: list[dict], workers: int) -> list:
    """The reel as one shot (take.py). The avatar stays in frame and hops from side to side."""
    from vtuber import scenes, take
    groups = _lines(beats, set())
    clip = edit.get("take_clip")
    lines = [" ".join(dict.fromkeys(beats[k].get("text", "") for k in g)) for g in groups]
    fixed = [next((beats[k]["scene"] for k in g if beats[k].get("scene")), None) for g in groups]
    if clip:
        fixed[0] = "clip"
    todo = [i for i, f in enumerate(fixed) if not f]
    if todo:
        pool = {n: d for n, d in scenes.looks().items() if n not in fixed}
        held = next((gi for gi, g in enumerate(groups) if any(beats[k].get("held") for k in g)), None)
        for i, n in zip(todo, scenes.cast([lines[i] for i in todo], edit.get("script", ""), pool,
                                             hold=todo == list(range(todo[0], len(groups))),
                                             worst=todo.index(held) if held in todo else None)):
            fixed[i] = n
    spans = [(beats[g[0]]["start"], beats[g[-1]]["end"]) for g in groups]
    quiet = next((b["held"] for b in beats if b.get("held")), None)
    p = take.plan(fixed, spans, edit.get("captions") or [], {n: quiet for n in scenes.DARK} if quiet else None)
    print("  one take: " + " ".join(f"{'-' + s['via'] + '-> ' if s['via'] else ''}{s['name']}" for s in p["scenes"]))
    path = take.render(p, Path(clip["path"]) if clip else None, float(clip["cut"]) if clip else 0.0, workers)
    side, last = 0, None
    for gi, g in enumerate(groups):
        if last is not None and fixed[gi] != last:
            side ^= 1
        last = fixed[gi]
        for k in g:
            beats[k]["spot"] = "under_left" if side == 0 else "under_right"
            beats[k]["camera"], beats[k]["hand"] = "none", "none"
            beats[k]["enter"] = "peek_from_bottom" if k == 0 else "none"
            if fixed[gi] == "clip":
                beats[k]["soft"] = spans[gi]
    return [(path, b["start"]) for b in beats]


def render(edit: dict, out: Path, workers: int | None = None) -> Path:
    """Get a picture per line, render the frames in parallel segments, then join + add audio."""
    import time
    from concurrent.futures import ProcessPoolExecutor

    t0 = time.time()
    beats = [clean(b) for b in edit["beats"]]
    # Old plans' stock/mix/styled, and anything unknown, get scenes.
    kind = edit.get("background", "none" if edit.get("broll_mode") == "none" else "scenes")
    kind = kind if kind in ("take", "scenes", "explain", "none") else "scenes"
    if kind == "take":
        from vtuber import take
        if not take.ready():
            print("  no node or drawing engine here: cutting between scenes instead of one take", file=sys.stderr)
            kind = "scenes"
    edit = {**edit, "background": kind}
    own = {i: c for i, b in enumerate(beats) if kind not in ("none", "take") and (c := own_clip(b))}
    workers = workers or default_workers()
    # one take: the last world keeps moving through the music's tail, instead of a frozen frame
    n = int(round((beats[-1]["end"] + (TAIL_HOLD if kind == "take" else 0.0)) * FPS))
    seg_dir = out.parent / f".{out.stem}_segs"
    seg_dir.mkdir(exist_ok=True)
    bounds = [round(n * k / workers) for k in range(workers + 1)]
    segs = [seg_dir / f"seg{k:02d}.mp4" for k in range(workers)]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        clips: list = [None] * len(beats)
        if kind == "take":
            clips = _take(edit, beats, min(3, workers))
        elif kind != "none":
            clips = _backdrops(kind, beats, edit.get("script", ""), set(own), ex)
        for i, clip in own.items():
            clips[i] = clip
            if not beats[i].get("keep_spot"):   # the scene is the point: avatar small, under it
                beats[i]["spot"] = "under_left" if i % 2 == 0 else "under_right"
        print(f"  backgrounds ready in {time.time() - t0:.0f}s ({len(own)} own clips)")
        futs = [ex.submit(_frames, edit, beats, clips, bounds[k], bounds[k + 1], segs[k]) for k in range(workers)]
        for f in futs:
            f.result()
    print(f"  frames done in {time.time() - t0:.0f}s ({workers} workers)")
    lst = seg_dir / "list.txt"
    lst.write_text("".join(f"file '{s_.name}'\n" for s_ in segs), encoding="utf-8")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst)]
    audio = edit.get("audio")
    hold = 0.0
    if audio and edit.get("soundtrack", True):   # music + voice FX + move SFX (vtuber/soundtrack.py)
        from vtuber import soundtrack
        mixed = soundtrack.build(edit, out.with_suffix(".mix.wav"))
        hold = TAIL_HOLD if mixed != Path(audio) and kind != "take" else 0.0
        audio = mixed
    if audio:
        cmd += ["-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
    if hold:   # freeze the last frame so the reverb tail and music fade-out are heard, not cut
        cmd += ["-vf", f"tpad=stop_mode=clone:stop_duration={hold}", "-c:v", "libx264", "-crf", "18",
                "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "copy"]
    cmd += ["-movflags", "+faststart", "-t", f"{n / FPS + hold:.3f}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg join failed: {r.stderr[-300:]}")
    for s_ in segs + [lst]:
        s_.unlink(missing_ok=True)
    seg_dir.rmdir()
    print(f"  total {time.time() - t0:.0f}s")
    return out


if __name__ == "__main__":
    e = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(render(e, Path(sys.argv[2])))
