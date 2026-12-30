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
Reply JSON {"shots": [{"i": 0, "says": "first five words of it", "scores": {"EXAMPLE_A": 9, "EXAMPLE_B": 6, "EXAMPLE_C": 3}}]}
The keys of "scores" are scene names copied from the library, the three best for that line. Scores are 0 to 10: 9 or 10
shows the very thing the line means, 6 fits, 3 only shares a word or a mood. Judge the meaning, not matching words. If
nothing fits, say so with low scores."""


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


def _marks(got: dict, lines: list[str], library: dict[str, str]) -> dict[int, dict[str, float]]:
    """{line: {scene: score}} from one answer; anything malformed is dropped."""
    marks: dict[int, dict[str, float]] = {}
    for g in got.get("shots", []):
        if not isinstance(g, dict) or (k := _whose(g, lines)) is None:
            continue
        if isinstance(g.get("scenes"), list):
            marks[k] = {n: 8.0 - d for d, n in enumerate(g["scenes"]) if isinstance(n, str) and n in library}
        elif isinstance(g.get("scores"), dict):
            marks[k] = {n: float(v) for n, v in g["scores"].items()
                        if n in library and isinstance(v, (int, float)) and not isinstance(v, bool)}
    return marks


# The worst moment gets one of these and nothing else does: a cheerful "$0" played behind a kid losing years (2026-12-27).
DARK = {"last_light": ("a child alone in front of a screen, the screen dies", r"\b(kid|child|player|game|screen|work|files?|save[ds]?|logs?|laptop|email)\b"),
        "rain_call": ("someone on the phone in the rain, the street lamp goes out", r"\b(calls?|caller|phone|line|rings?|customer|patient|waits?|waiting|hangs?|voice)\b"),
        "let_go": ("a child loses hold of a red balloon", r"\b(lose[s]?|lost|gone|money|trust|years?|slips?)\b")}


def dark(line: str) -> str:
    """The dark scene for the worst moment: by its words, else by a steady pick so that reels differ."""
    hits = {n: len(re.findall(rx, line, re.I)) for n, (_, rx) in DARK.items()}
    best = max(hits, key=hits.get)
    return best if hits[best] else sorted(DARK)[sum(map(ord, line)) % len(DARK)]


# Scenes that lie unless the line says so: cash piled up on "years of progress, gone" (2026-12-27).
MONEY = r"\$|\b(dollars?|rupees?|cents?|costs?|pay(s|ing)?|paid|money|cash|price[sd]?|bills?|charge[sd]?|expensive|fees?)\b"
NEEDS = {"cash_tower": MONEY, "vox": MONEY, "comic_zero": r"\$0|\b(zero|free|nothing)\b",
         "pause": r"\b(pauses?|waits?|waiting|silen\w*|quiet|turns?|stops?|finish\w*|silero|interrupt\w*)\b"}


def allowed(name: str, line: str) -> bool:
    return name not in NEEDS or bool(re.search(NEEDS[name], line, re.I))


def key(line: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", line.lower().replace("'", "")))


def chosen() -> dict[str, str]:
    """{sentence: world}, picked by hand for the handwritten reels (scripts/pick_pictures.py)."""
    try:
        return json.loads((LIBRARY / "pictures.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


LONGEST = 24                      # words in one world, about 8 s: after that a fair match beats staying put


def cast(lines: list[str], script: str = "", library: dict[str, str] | None = None, chat=None, hold: bool = False,
         worst: int | None = None) -> list[str]:
    """One scene name per line, none twice until the library runs out. `worst`: the line that gets a dark scene."""
    mine = chosen()
    if lines and all(key(x) in mine for x in lines):
        return [mine[key(x)] for x in lines]
    if len(lines) > 2 and all(key(x) in mine for x in lines[1:]):      # the turn after the clip (hookbank) shares the question's world
        return [mine[key(x)] for x in lines[1:2] + lines[1:]]
    library = {n: t for n, t in (catalogue() if library is None else library).items() if n not in DARK}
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
        some = (list(library) * 3)[:3]           # real names in the example: with "best" there, the model answered "best"
        how = PROMPT
        for tag, n in zip(("EXAMPLE_A", "EXAMPLE_B", "EXAMPLE_C"), some):
            how = how.replace(tag, n)
        ask = [{"role": "system", "content": how},
               {"role": "user", "content": "Library:\n" + "\n".join(f"{n}: {t}" for n, t in library.items())
                + f"\n\nScript: {script or ' '.join(lines)}\n\nLines:\n" + "\n".join(f"{i}: {x}" for i, x in enumerate(lines))}]
        votes: list[dict[int, dict[str, float]]] = []
        for _ in range(2):                       # one vote is a coin toss (2026-12-27: robots for "marks it as angry")
            try:
                votes.append(_marks(json.loads(chat(ask)), lines, library))
            except Exception:  # noqa: BLE001 - one good vote is enough
                if _ and not votes:
                    raise
        votes = [v for v in votes if any(v.values())]
        if not votes:
            raise ValueError("no vote named a scene from the library")
        for i in {k for v in votes for k in v}:
            mine = [v[i] for v in votes if i in v]
            marks[i] = {n: sum(m.get(n, 0) for m in mine) / len(mine) for n in {n for m in mine for n in m}}
        marks = {i: {n: v for n, v in m.items() if allowed(n, lines[i])} for i, m in marks.items()}
        wanted = {i: sorted(m, key=lambda n: (-m[n], n)) for i, m in marks.items()}
    except Exception as e:  # noqa: BLE001 - a worse cast, never a lost reel
        print(f"  scene casting fell back to keywords: {str(e)[:100]}", file=sys.stderr)
    if worst is not None:                        # its own scene, and the answer after it always moves on
        name = dark(lines[worst])
        library = {**library, name: DARK[name][0]}
        marks[worst], wanted[worst] = {name: 12.0}, [name]
        if worst + 1 < len(lines) and max(marks.get(worst + 1, {}).values(), default=0) < 5 and "vault_open" in library:
            marks[worst + 1], wanted[worst + 1] = {"vault_open": 6.0}, ["vault_open"]
    ranked = [([("comment")] if re.search(r"\bcomment\b", x, re.I) and "comment" in library else []) + wanted.get(i, [])
              + sorted((n for n in library if n not in DARK), key=lambda n: (not allowed(n, x), "ONLY" in library[n], -_overlap(x, library[n]))) for i, x in enumerate(lines)]
    out: list[str | None] = [None] * len(lines)
    if hold:                                     # one take: a tiny line stays in the world it finishes
        for i in range(1, len(lines)):
            answer = lines[i - 1].rstrip().endswith("?") and len(lines[i].split()) <= 4
            if answer or (len(lines[i].split()) <= 2 and ranked[i][0] != "comment" and max(marks.get(i, {}).values(), default=0) < 8):
                held.add(i - 1 if answer else i)
        said = len(lines[0].split())             # words spoken in the current world
        for i in range(1, len(lines)):           # nothing in the library shows this line: stay put, never cut to a random world
            if i in marks and max(marks[i].values(), default=0) < 5 and i not in held and i - 1 not in held \
                    and ranked[i][0] != "comment" and not lines[i - 1].rstrip().endswith("?"):
                if said + len(lines[i].split()) <= LONGEST or max(marks[i].values(), default=0) < 3:
                    held.add(i)
            said = said + len(lines[i].split()) if i in held else len(lines[i].split())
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
