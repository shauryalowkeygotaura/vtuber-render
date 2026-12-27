"""Put a finished reel in the account folder that scripts/post.py posts from.

    python scripts/ship.py output/x.mp4 --account revengine.notes --caption "..."
        -> <account>/drafts/ (never posted)
    add --ready                      -> <account>/ready/ (post.py may post it)
    add --when "2026-12-28 19:00"    -> India time; left out, it is "next" (the account's next free daily slot)

    add --to instagram,facebook      -> leave a platform out (the default is all three, Snapchat Spotlight included)

One folder per post: reel.mp4, cover.jpg, post.txt. post.py moves the folder to posted/ when it is live.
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
PLATFORMS = ("instagram", "facebook", "snapchat")
SECONDS = {"instagram": (3, 900), "facebook": (3, 90), "snapchat": (5, 60)}     # what each platform takes
SNAP_CAPTION = 160     # kept short to be safe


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


def snap_caption(body: str, tags: str) -> str:
    """The opening of the caption, short enough for Spotlight. A music credit is a licence term, so it always stays."""
    who = re.search(r"^Music:.*? by ([^(\n]+?) \(.*(CC BY [\d.]+)", body, re.M)
    credit = f" Music: {who[1]}, {who[2]}" if who else ""
    clip = re.search(r"^Clip: (@[\w.]{2,30}) on ", body, re.M)
    credit += f" Clip: {clip[1]}" if clip else ""
    if "CC BY" in body and not who:
        raise SystemExit('write the music credit as "Music: <tracks> by <name> (<site>), CC BY 4.0"')
    room, text = SNAP_CAPTION - len(credit), ""
    for s in re.split(r"(?<=[.?!])\s+", body.split("\n")[0].strip()):
        if len(f"{text} {s}".strip()) > room:
            break
        text = f"{text} {s}".strip()
    text = text or body.split("\n")[0][:room].rsplit(" ", 1)[0]
    for t in tags.split():
        if len(text) + len(t) + 1 <= room:
            text += f" {t}"
    return text + credit


def auto_caption(edit: dict, used: list[dict]) -> str:
    """The caption of a reel rendered unattended: its opening, its comment request, and the credits the licences ask for."""
    from vtuber import score
    said = [x.strip() for x in re.split(r"(?<=[.?!])\s+", edit["script"].strip()) if x.strip()]
    clip = next((u for u in reversed(used) if u.get("hook") and u["hook"].strip()[:30] == edit["script"].strip()[:30]), {})
    lines = [" ".join(said[:2]), "", said[-1], ""]
    if clip.get("credit"):
        lines.append(f"Clip: {clip['credit']}")
    elif re.fullmatch(r"[A-Za-z0-9_-]{11}", clip.get("id", "")):
        lines.append(f"Clip: youtu.be/{clip['id']}")
    lines.append(score.credit(edit["beats"]))
    return "\n".join(lines).strip() + "\n#voiceai #aiagents #python #buildinpublic"


def check_when(when: str) -> str:
    if when == "next":
        return when
    try:
        return dt.datetime.strptime(when, "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        raise SystemExit(f'--when is "next" or "YYYY-MM-DD HH:MM" (India time), not {when!r}')


def ship(video: Path, caption: str, account: str, ready: bool = False, when: str = "next", cover_at: float = 1.0,
         box: Path = BOX, today: str = "", to: tuple[str, ...] = PLATFORMS) -> Path:
    if account not in ACCOUNTS:
        raise SystemExit(f"unknown account {account!r}, use one of: {', '.join(ACCOUNTS)}")
    when, info, caption = check_when(when), check(video), caption.strip()
    box = box / account
    if not to or set(to) - set(PLATFORMS):
        raise SystemExit(f"--to is a list of: {', '.join(PLATFORMS)}")
    for p in to:
        if not SECONDS[p][0] <= info["seconds"] <= SECONDS[p][1]:
            raise SystemExit(f"{p} takes {SECONDS[p][0]} to {SECONDS[p][1]} s, this is {info['seconds']} s: leave it out with --to")
    if not caption:
        raise SystemExit("a post needs a caption")
    if len(caption) > MAX_CAPTION or len(re.findall(r"#\w+", caption)) > MAX_TAGS:
        raise SystemExit(f"caption too long (max {MAX_CAPTION} characters, {MAX_TAGS} hashtags)")
    slug = re.sub(r"[^a-z0-9]+", "-", video.stem.lower()).strip("-")
    name = f"{today or dt.date.today().isoformat()}-{slug}"
    if (box / "posted" / name).exists():
        raise SystemExit(f"already posted: {name}")
    dest = box / ("ready" if ready else "drafts") / name
    part = box / "drafts" / f".{name}.part"      # built aside, then renamed: post.py never sees half a post
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    shutil.copy2(video, part / "reel.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(cover_at, max(0.0, info["seconds"] - 0.2))), "-i", str(video),
                    "-frames:v", "1", "-q:v", "2", str(part / "cover.jpg")], check=True)
    body, tags = split_tags(caption)
    snap = f"SNAPCHAT: {snap_caption(body, tags)}\n" if "snapchat" in to else ""
    (part / "post.txt").write_text(f"ACCOUNT: {account}\nPOST TO: {', '.join(p for p in PLATFORMS if p in to)}\nWHEN: {when}\nCOVER: {cover_at}\nTAGS: {tags}\n{snap}"
                                   f"CAPTION:\n{body}\n", encoding="utf-8")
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
    cap = ap.add_mutually_exclusive_group(required=True)
    cap.add_argument("--caption", help="text, or a path to a .txt")
    cap.add_argument("--auto", type=Path, metavar="edits/x.json", help="write the caption from the reel's own script (GitHub runs)")
    ap.add_argument("--box", type=Path, default=BOX, help="another place for the account folders")
    ap.add_argument("--ready", action="store_true", help="post.py may post it")
    ap.add_argument("--to", default=",".join(PLATFORMS), help="instagram,facebook,snapchat")
    ap.add_argument("--cover-at", type=float, default=1.0)
    a = ap.parse_args()
    if a.auto:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        log = Path(__file__).with_name("stitch-used.jsonl")
        a.caption = auto_caption(json.loads(a.auto.read_text(encoding="utf-8")),
                                 [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()])
    text = Path(a.caption).read_text(encoding="utf-8") if a.caption.endswith(".txt") and Path(a.caption).is_file() else a.caption
    print(ship(a.video, text, a.account, a.ready, a.when, a.cover_at, a.box, to=tuple(p.strip() for p in a.to.split(","))))
    sys.exit(0)
