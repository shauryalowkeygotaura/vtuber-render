"""Put a finished reel in the account folder that Muse uploads from.

    python scripts/ship.py output/x.mp4 --account revengine.notes --caption "..."
        -> <account>/drafts/ (Muse ignores it)
    add --ready                      -> <account>/ready/ (Muse may post it)
    add --when "2026-12-28 19:00"    -> India time; left out, it is "next" (the account's next free daily slot)

One folder per post: reel.mp4, cover.jpg, post.txt. Muse moves the folder to posted/ when it is live.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

BOX = Path(__file__).resolve().parents[3] / "Deliverables" / "instagram"
ACCOUNTS = ("shauryascales", "revengine.notes", "revengineee")
MAX_CAPTION, MAX_TAGS = 2200, 30     # Instagram's own limits


def check(video: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
                        "-of", "json", str(video)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"not a readable video: {video}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if not v or not any(s["codec_type"] == "audio" for s in d["streams"]):
        raise SystemExit("the reel needs both picture and sound")
    if v["width"] * 16 != v["height"] * 9:
        raise SystemExit(f"a reel is 9:16, this is {v['width']}x{v['height']}")
    return {"width": v["width"], "height": v["height"], "seconds": round(float(d["format"]["duration"]), 1)}


def split_tags(caption: str) -> tuple[str, str]:
    """A last line made only of hashtags becomes the TAGS line."""
    body, _, last = caption.strip().rpartition("\n")
    if last and all(re.fullmatch(r"#\w+", w) for w in last.split()):
        return body.strip(), last.strip()
    return caption.strip(), ""


def check_when(when: str) -> str:
    if when == "next":
        return when
    try:
        return dt.datetime.strptime(when, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        raise SystemExit(f'--when is "next" or "YYYY-MM-DD HH:MM" (India time), not {when!r}')


def ship(video: Path, caption: str, account: str, ready: bool = False, when: str = "next", cover_at: float = 1.0,
         box: Path = BOX, today: str = "") -> Path:
    if account not in ACCOUNTS:
        raise SystemExit(f"unknown account {account!r}, use one of: {', '.join(ACCOUNTS)}")
    when, info, caption = check_when(when), check(video), caption.strip()
    box = box / account
    if not caption:
        raise SystemExit("a post needs a caption")
    if len(caption) > MAX_CAPTION or len(re.findall(r"#\w+", caption)) > MAX_TAGS:
        raise SystemExit(f"caption too long (max {MAX_CAPTION} characters, {MAX_TAGS} hashtags)")
    slug = re.sub(r"[^a-z0-9]+", "-", video.stem.lower()).strip("-")
    name = f"{today or dt.date.today().isoformat()}-{slug}"
    if (box / "posted" / name).exists():
        raise SystemExit(f"already posted: {name}")
    dest = box / ("ready" if ready else "drafts") / name
    part = box / "drafts" / f".{name}.part"      # built aside, then renamed: Muse never sees half a post
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    shutil.copy2(video, part / "reel.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(cover_at, max(0.0, info["seconds"] - 0.2))), "-i", str(video),
                    "-frames:v", "1", "-q:v", "2", str(part / "cover.jpg")], check=True)
    body, tags = split_tags(caption)
    (part / "post.txt").write_text(f"ACCOUNT: {account}\nWHEN: {when}\nTAGS: {tags}\nCAPTION:\n{body}\n", encoding="utf-8")
    for old in (box / "drafts" / name, box / "ready" / name):   # our own earlier export of this same reel
        if old.exists():
            shutil.rmtree(old)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part.rename(dest)
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--account", required=True, choices=ACCOUNTS)
    ap.add_argument("--when", default="next", help='"next" or "YYYY-MM-DD HH:MM", India time')
    ap.add_argument("--caption", required=True, help="text, or a path to a .txt")
    ap.add_argument("--ready", action="store_true", help="Muse may post it")
    ap.add_argument("--cover-at", type=float, default=1.0)
    a = ap.parse_args()
    text = Path(a.caption).read_text(encoding="utf-8") if a.caption.endswith(".txt") and Path(a.caption).is_file() else a.caption
    print(ship(a.video, text, a.account, a.ready, a.when, a.cover_at))
    sys.exit(0)
