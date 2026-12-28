"""Render a story's drawn scenes, one clip per shot, 16:9.

    python scripts/build_story.py mona_lisa --sheet DIR [scene ...]                       # stills, to look at them
    python scripts/build_story.py mona_lisa --joins DIR --take take.json [scene ...]        # stills of the camera moves
    python scripts/build_story.py mona_lisa --out ../format-render/assets/stories/x --take take.json
take.json is [["scene", frames], ...] in story order (format-render writes it). The clips are slices of one camera move:
played back to back there is no cut. Only clips whose drawing, neighbours or length changed are rendered again.
Scenes and the LINKS between them are in scenes/stories/<story>.js.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "vendor/skill-repos/doorlessai_explainer-video"
PAGE = ROOT / "scenes/story.html"


def names(story):
    return re.findall(r"^  ([a-z]\w+): \{", (ROOT / f"scenes/stories/{story}.js").read_text("utf-8").partition("export const LINKS")[0], re.M)


def looks():
    return re.findall(r"^  (\w+): \{ style:", (ROOT / "scenes/stories/kit.js").read_text("utf-8").partition("export const LOOKS")[2].partition("};")[0], re.M)


def parts(story):
    """{scene: its source}: the part of the story file a clip depends on, its link out included; "" is what all share."""
    text = (ROOT / f"scenes/stories/{story}.js").read_text("utf-8")
    drawn, _, links = text.partition("export const LINKS")
    pieces = re.split(r"^  (?=[a-z]\w+: \{)", drawn, flags=re.M)
    out = {re.match(r"\w+", p)[0]: p for p in pieces[1:]}
    for n, row in re.findall(r"^  (\w+): (\{.*\}),$", links, re.M):
        out[n] = out.get(n, "") + row
    out[""] = pieces[0] + (ROOT / "scenes/stories/kit.js").read_text("utf-8") + (ROOT / "scenes/stories/lib/cast.js").read_text("utf-8") + PAGE.read_text("utf-8")
    return out


def plan(story, take, look=""):
    """[(scene, query, frames, key)]: what each slice of the take needs, and a key that changes when it must be redrawn."""
    src, rows = parts(story), []
    for i, (name, n) in enumerate(take):
        q, near = f"story={story}{f'&look={look}' if look else ''}&scene={name}&dur={n / 30:.6f}", [src[name]]
        for word, j in (("prev", i - 1), ("next", i + 1)):
            if 0 <= j < len(take):
                q += f"&{word}={take[j][0]}&{word}dur={take[j][1] / 30:.6f}"
                near.append(src[take[j][0]])
        rows.append((name, q, n, hashlib.sha1("|".join([src[""], q, *near]).encode()).hexdigest()))
    return rows


def build(story, name, out, seconds, query="", look=""):
    t, dest, part = time.time(), out / f"{name}.mp4", out / f"{name}.{os.getpid()}.part.mp4"   # own name: a killed run can leave a renderer writing
    r = subprocess.run(["node", "core/render/render-video.mjs", f"{PAGE.as_posix()}?{query or f'story={story}&scene={name}&dur={seconds}' + (f'&look={look}' if look else '')}",
                        "--aspect", "16:9", "--duration", str(seconds), "--out", str(part)],
                       cwd=ENGINE, capture_output=True, text=True, errors="replace")
    if r.returncode or not part.is_file():
        return f"FAILED {name}: {(r.stderr or r.stdout)[-300:]}"
    for wait in (1, 2, 4, 8, 0):        # OneDrive may hold a new file while it syncs it
        try:
            part.replace(dest)
            break
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)
    if name == "thumb":                 # one still, for the thumbnail
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dest), "-frames:v", "1", "-vf", "scale=1280:720:flags=lanczos", "-q:v", "2",
                        str(out / "thumb.jpg")], check=True)
        dest.unlink()
    return f"done {name} {seconds}s in {time.time() - t:.0f}s"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("story")
    ap.add_argument("scenes", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--lengths")
    ap.add_argument("--take")
    ap.add_argument("--joins")
    ap.add_argument("--sheet")
    ap.add_argument("--at", default="0.8,3,5.5")
    ap.add_argument("--look", default="", help="one drawing style for the whole video: a name from LOOKS in kit.js")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9_]+", a.story):
        sys.exit("bad story name")
    if a.look and a.look not in looks():
        sys.exit(f"no such look: {a.look}. There are: {', '.join(looks())}")
    todo = a.scenes or names(a.story)
    if unknown := set(todo) - set(names(a.story)):
        sys.exit(f"no such scene: {', '.join(sorted(unknown))}")
    if a.sheet:
        sys.exit(subprocess.run(["node", "scripts/story_sheet.mjs", a.story + (f"&look={a.look}" if a.look else ""), str(Path(a.sheet).resolve()), a.at, *todo], cwd=ROOT).returncode)
    if a.take:
        take = [(str(n), int(f)) for n, f in json.loads(Path(a.take).read_text("utf-8"))]
        if unknown := {n for n, _ in take} - set(names(a.story)):
            sys.exit(f"no such scene: {', '.join(sorted(unknown))}")
        rows = plan(a.story, take, a.look)
        if a.joins:
            todo = [f"{n}|{q}|{f / 30}|{rows[i + 1][1]}" for i, (n, q, f, _) in enumerate(rows[:-1]) if not a.scenes or n in a.scenes]
            sys.exit(subprocess.run(["node", "scripts/story_sheet.mjs", a.story, str(Path(a.joins).resolve()), "joins", *todo], cwd=ROOT).returncode)
        out = Path(a.out).resolve()
        out.mkdir(parents=True, exist_ok=True)
        keys = out / "keys.json"
        have = json.loads(keys.read_text("utf-8")) if keys.is_file() else {}
        old = [r for r in rows if have.get(r[0]) != r[3] or not (out / f"{r[0]}.mp4").is_file()]
        print(f"{len(rows) - len(old)} clips up to date, {len(old)} to draw", flush=True)
        failed = 0
        with ThreadPoolExecutor(a.workers) as pool:
            for r, m in zip(old, pool.map(lambda r: build(a.story, r[0], out, f"{r[2] / 30:.6f}", r[1]), old)):
                print(m, flush=True)
                if m.startswith("FAILED"):
                    failed += 1
                    continue
                have[r[0]] = r[3]
                keys.write_text(json.dumps(have, indent=1), encoding="utf-8")
        if not failed:
            (out / "take.json").write_text(json.dumps(take), encoding="utf-8")
        sys.exit(bool(failed))
    lengths = json.loads(Path(a.lengths).read_text("utf-8")) if a.lengths else {}
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(a.workers) as pool:
        got = []
        for m in pool.map(lambda n: build(a.story, n, out, lengths.get(n, 1 if n == "thumb" else 6), look=a.look), todo):
            print(m, flush=True)
            got.append(m)
    sys.exit(any(m.startswith("FAILED") for m in got))
