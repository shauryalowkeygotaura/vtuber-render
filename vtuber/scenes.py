"""Every spoken line gets a cinematic scene that acts it out, with no words in it.

The clips are ours, drawn in code, each in its own style (scenes/looks.html, scenes/scenes.html, scenes/demo) and kept in
assets/scenes, so CI only plays them back. index.json says what each one shows and can stand for.
Add a scene: render it, drop <name>.mp4 in assets/scenes, describe it in index.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

LIBRARY = Path(__file__).resolve().parent.parent / "assets" / "scenes"
CACHE = LIBRARY / ".fit"
FPS = 30
SPEED = (0.5, 1.35)     # how far a scene may be sped up or slowed so its action ends with the line

PROMPT = """You direct a fast vertical reel. An avatar talks in front of one short animated scene per spoken line. For every
numbered line pick the scene from the library that ACTS OUT what the line says, so a viewer with the sound off gets it.
The literal thing beats a metaphor. The line that promises the answer later gets the locked vault; the line that finally
gives the answer gets the reward. Never use a scene twice. Neighbouring lines should look different from each other.
One entry per numbered line, never merged; copy the line's first five words into "says".
Reply JSON {"shots": [{"i": 0, "says": "first five words of it", "scores": {"best": 9, "second": 6, "third": 4}}]}
Scores are 0 to 10: 9 or 10 shows the very thing the line names, 3 only shares its mood."""


def catalogue(root: Path = LIBRARY) -> dict[str, str]:
    """{scene: what it shows} for every described scene whose clip exists."""
    try:
        about = json.loads((root / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {n: t for n, t in about.items() if (root / f"{n}.mp4").is_file()}


def looks(root: Path = LIBRARY) -> dict[str, str]:
    """Scenes the one take can draw: the `take` list in index.json."""
    d = json.loads((root / "looks.json").read_text(encoding="utf-8"))
    return {k: v for k, v in d.items() if isinstance(v, str)}


def _whose(entry: dict, lines: list[str]) -> int | None:
    """Which line an answer is about: its quote of the line decides, because the model joins half sentences and loses
    count (format-render, 2026-12-26: every scene sat one line late)."""
    i = entry.get("i")
    i = i if isinstance(i, int) and 0 <= i < len(lines) else None
    said = re.findall(r"[a-z0-9']+", str(entry.get("says", "")).lower())[:5]
    if len(said) < 2:
        return i if not said else None
    hits = [k for k, x in enumerate(lines) if re.findall(r"[a-z0-9']+", x.lower())[:len(said)] == said]
    return min(hits, key=lambda k: abs(k - (i or 0))) if hits else None


def _overlap(line: str, about: str) -> int:
    stems = lambda s: {w[:5] for w in re.findall(r"[a-z]{4,}", s.lower())}  # noqa: E731
    return len(stems(line) & stems(about))


def cast(lines: list[str], script: str = "", library: dict[str, str] | None = None, chat=None, hold: bool = False) -> list[str]:
    """One scene name per line, none twice until the library runs out."""
    library = catalogue() if library is None else library
    if not library:
        raise RuntimeError(f"no scenes in {LIBRARY}: run scripts/build_looks.py")
    wanted: dict[int, list[str]] = {}
    marks: dict[int, dict[str, float]] = {}
    held: set[int] = set()
    try:
        if chat is None:
            from vtuber import groq_pool  # noqa: PLC0415

            def chat(messages):
                return groq_pool.chat(groq_pool.SMART, max_tokens=2500, response_format={"type": "json_object"},
                                      require_content=True, messages=messages).choices[0].message.content
        got = json.loads(chat([
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": "Library:\n" + "\n".join(f"{n}: {t}" for n, t in library.items())
             + f"\n\nScript: {script or ' '.join(lines)}\n\nLines:\n" + "\n".join(f"{i}: {x}" for i, x in enumerate(lines))}]))
        for g in got.get("shots", []):
            if isinstance(g, dict) and isinstance(g.get("scenes"), list) and (k := _whose(g, lines)) is not None:
                marks[k] = {n: 8.0 - d for d, n in enumerate(g["scenes"]) if isinstance(n, str) and n in library}
            elif isinstance(g, dict) and isinstance(g.get("scores"), dict) and (k := _whose(g, lines)) is not None:
                marks[k] = {n: float(v) for n, v in g["scores"].items()
                            if n in library and isinstance(v, (int, float)) and not isinstance(v, bool)}
        wanted = {i: sorted(m, key=lambda n: -m[n]) for i, m in marks.items()}
    except Exception as e:  # noqa: BLE001 - a worse cast, never a lost reel
        print(f"  scene casting fell back to keywords: {str(e)[:100]}", file=sys.stderr)
    ranked = [([("comment")] if re.search(r"\bcomment\b", x, re.I) and "comment" in library else []) + wanted.get(i, [])
              + sorted(library, key=lambda n: -_overlap(x, library[n])) for i, x in enumerate(lines)]
    out: list[str | None] = [None] * len(lines)
    if hold:                                     # one take: a tiny line stays in the world it finishes
        for i in range(1, len(lines)):
            answer = lines[i - 1].rstrip().endswith("?") and len(lines[i].split()) <= 4
            if answer or (len(lines[i].split()) <= 2 and max(marks.get(i, {}).values(), default=0) < 8):
                held.add(i - 1 if answer else i)
        for i in range(1, len(lines)):           # nothing in the library shows this line: stay put, never cut to a random world
            if i in marks and max(marks[i].values(), default=0) < 5 and i not in held and i - 1 not in held \
                    and ranked[i][0] != "comment" and not lines[i - 1].rstrip().endswith("?"):
                held.add(i)
    # The strongest match is served first, so a so-so line cannot take the scene another line is about.
    claims = [(11 if n == "comment" and re.search(r"\bcomment\b", lines[i], re.I) else v, -i, n)
              for i, m in marks.items() for n, v in ({**m, "comment": 11} if ranked[i][0] == "comment" else m).items()]
    for v, i, n in sorted(claims, reverse=True):
        if v >= 5 and out[-i] is None and -i not in held and n not in out:
            out[-i] = n
    for depth in range(max(map(len, ranked), default=0)):
        for i, r in enumerate(ranked):
            if out[i] is None and i not in held and depth < len(r) and r[depth] not in out:
                out[i] = r[depth]
    for i in sorted(held):                       # a question waits in the world of its answer, any other line in the last one
        out[i] = out[i + 1] if lines[i].rstrip().endswith("?") and i + 1 < len(out) and out[i + 1] else out[i - 1]
    for i, r in enumerate(ranked):               # more lines than scenes: repeat, never next to itself
        if out[i] is None:
            near = {out[i - 1] if i else None, out[i + 1] if i + 1 < len(out) else None}
            out[i] = min((n for n in r if n not in near), key=out.count, default=r[0])
    return out


def fit(name: str, seconds: float, root: Path = LIBRARY, cache: Path | None = None) -> Path:
    """The scene retimed to last the whole line, so what it acts out is finished before the cut."""
    src, cache = root / f"{name}.mp4", cache or CACHE
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                       capture_output=True, text=True)
    try:
        have = float(r.stdout)
    except ValueError:
        raise RuntimeError(f"unreadable scene {src.name}") from None
    slow = max(SPEED[0], min(SPEED[1], seconds / have))
    stamp = src.stat()
    out = cache / f"{name}-{hashlib.sha1(f'{stamp.st_mtime_ns}{stamp.st_size}{seconds:.2f}2'.encode()).hexdigest()[:10]}.mp4"
    if out.exists():
        return out
    cache.mkdir(parents=True, exist_ok=True)
    rate = f"minterpolate=fps={FPS}:mi_mode=blend" if slow > 1.02 else f"fps={FPS}"
    tmp = out.with_suffix(".part.mp4")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf",
                        f"setpts=PTS*{slow:.4f},{rate},scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                        f"crop=1080:1920,tpad=stop_mode=clone:stop_duration={seconds + 1:.2f},setsar=1,format=yuv420p",
                        "-t", f"{seconds + 0.3:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(tmp)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"scene {name} failed: {r.stderr[-200:]}")
    tmp.replace(out)
    return out
