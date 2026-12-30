"""Background music that changes with what is being said: one recognisable track per section, crossfaded.

sections: price (the normal, expensive way) -> think (the technical lines) -> tense (the worst moment) -> silence ->
win (the answer and the CTA). Tense and silence happen only where the voice itself stops before the answer.
Tracks live in assets/music/themes/ (gitignored, they are big). `think.*` is Shaurya's own copy of L's theme: drop it
in and every technical section uses it. Until then `investigations` stands in. The others are Kevin MacLeod
(incompetech.com, CC BY 4.0): credit() is the line that has to go in the caption.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

THEMES = Path(__file__).resolve().parent.parent / "assets" / "music" / "themes"
SECTIONS = {"price": ("price", "sneaky"), "think": ("think", "investigations"), "win": ("win", "monkeys"),
            "hook": ("hook", "scheming"), "tense": ("tense", "dread")}       # own copy first, then the free track
TITLES = {"dread": "Gathering Darkness", "sneaky": "Sneaky Snitch", "investigations": "Investigations", "monkeys": "Monkeys Spinning Monkeys",
          "scheming": "Scheming Weasel (faster version)", "duck": "Fluffing a Duck", "elevator": "Local Forecast - Elevator"}
THINK = re.compile(r"\b(groq|whisper|silero|orpheus|pipecat|python|model|llm|api|latency|tokens?|vad|open.?source|"
                   r"pipeline|neural|algorithm|decides?|server|code|speech|so (i|mine)|(it|and) learns|(it|mine) (tracks|measures|studies|knows|listens)|"
                   r"researchers|students built)\b", re.I)      # plain scripts have no jargon: the clever part starts at "So I built"
WIN = re.compile(r"\b(zero dollars|free|nothing|comment|follow|link in bio|i'?ll send)\b", re.I)
PRICE = re.compile(r"\b(costs?|price|pay|charges?|bills?|dollars?|cents|expensive|per minute|every (single )?minute)\b", re.I)
XFADE = 0.35
BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"


def fetch(stem: str, root: Path) -> Path | None:
    """A free track, downloaded once (whole, or not at all)."""
    import requests
    out, tmp = root / f"{stem}.mp3", root / f"{stem}.part"
    try:
        r = requests.get(BASE + requests.utils.quote(TITLES[stem].replace(" (faster version)", " faster")) + ".mp3", timeout=(10, 240))
        r.raise_for_status()
        if "audio" not in r.headers.get("content-type", "") or len(r.content) < 500_000:
            raise ValueError("not a full audio file")
    except (requests.RequestException, ValueError) as e:
        print(f"  music: could not fetch {stem}: {e}")
        return None
    root.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(r.content)
    tmp.replace(out)
    return out


def track(section: str, root: Path = THEMES) -> Path | None:
    for stem in SECTIONS[section]:
        for p in sorted(root.glob(f"{stem}.*")):
            if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".opus"):
                return p
    return fetch(SECTIONS[section][-1], root) if root == THEMES else None


def sections(beats: list[dict]) -> list[tuple[str, float]]:
    """[(section, start)]. A line with no signal keeps the section it is in. The win starts only in the last third,
    so "free" said early does not spoil the answer."""
    total, out = beats[-1]["end"], []
    for b in beats:
        text, now = b.get("text", ""), out[-1][0] if out else "hook"
        if b["start"] > total * 0.6 and (WIN.search(text) or now == "win"):
            kind = "win"
        elif THINK.search(text):
            kind = "think"
        elif PRICE.search(text) and now != "think":
            kind = "price"
        else:
            kind = now
        if not out or out[-1][0] != kind:
            out.append((kind, b["start"] if out else 0.0))
    h = next((i for i, b in enumerate(beats[:-1]) if b.get("held")), None)      # director.py marks the pause
    if h is not None:
        first = h
        while first and beats[first].get("cont"):
            first -= 1
        at = beats[first]["start"]
        out = [x for x in out if x[1] < at] + [("tense", at), ("silence", beats[h]["held"]), ("win", beats[h + 1]["start"])]
    # a section under 2 s is a blip, not a mood
    ends = [s for _, s in out[1:]] + [total]
    keep = [x for x, e in zip(out, ends) if e - x[1] >= 2.0 or x[0] in ("win", "tense", "silence")] or out[:1]
    keep[0] = (keep[0][0], 0.0)
    return [x for i, x in enumerate(keep) if i == 0 or keep[i - 1][0] != x[0]]


def bed(beats: list[dict], dest_dir: Path, root: Path = THEMES) -> Path | None:
    """The mixed music for the reel, or None when a track is missing (the caller uses a single bed)."""
    secs = sections(beats)
    files = [track(k, root) for k, _ in secs if k != "silence"]
    if not files or not all(files):
        return None
    ends = {s: e for (_, s), e in zip(secs, [s for _, s in secs[1:]] + [beats[-1]["end"] + 1.6])}
    hushed = {s for k, s in secs if k == "silence"}      # music that runs into silence stops dead, no crossfade
    secs = [x for x in secs if x[0] != "silence"]
    total = beats[-1]["end"] + 1.6
    key = hashlib.sha1(repr([(k, s, f.name, f.stat().st_size) for (k, s), f in zip(secs, files)] + [total, sorted(hushed)]).encode()).hexdigest()[:12]
    out = dest_dir / f".score_{key}.wav"
    if out.exists():
        return out
    graph, cmd = [], ["ffmpeg", "-v", "error", "-y"]
    for i, (f, (_, s)) in enumerate(zip(files, secs)):
        cmd += ["-i", str(f)]
        e = ends[s]
        over = XFADE if i < len(secs) - 1 and e not in hushed else 0
        fade = 0.08 if e in hushed else XFADE
        d = e - s + over
        graph.append(f"[{i}:a]silenceremove=start_periods=1:start_threshold=-45dB,aformat=sample_rates=48000:"
                     f"channel_layouts=stereo,atrim=0:{d:.3f},asetpts=PTS-STARTPTS,loudnorm=I=-17:TP=-2:LRA=9,"
                     f"aresample=48000,afade=t=in:d={XFADE if i else 0.05},afade=t=out:st={max(0.0, d - fade):.3f}:d={fade},"
                     f"adelay={int(s * 1000)}:all=1[m{i}]")
    graph.append("".join(f"[m{i}]" for i in range(len(files))) + f"amix=inputs={len(files)}:duration=longest:normalize=0[o]")
    r = subprocess.run([*cmd, "-filter_complex", ";".join(graph), "-map", "[o]", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  score failed, using one track: {r.stderr[-300:]}")
        return None
    print("  music: " + ", ".join(f"{k} {f.stem} @{s:.1f}s" for (k, s), f in zip(secs, files)))
    return out


def credit(beats: list[dict], root: Path = THEMES) -> str:
    names = []
    for k, _ in sections(beats):
        f = track(k, root) if k != "silence" else None
        if f and f.stem in TITLES and TITLES[f.stem] not in names:
            names.append(TITLES[f.stem])
    return f'Music: {", ".join(names)} by Kevin MacLeod (incompetech.com), CC BY 4.0' if names else ""
