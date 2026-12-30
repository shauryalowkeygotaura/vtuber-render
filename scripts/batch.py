"""Fill Deliverables/today/ with the videos to upload by hand between 2 and 4 pm. New content every day.

    today/revengine.notes/  the reel for Instagram        today/football/   the football Shorts + long video
    today/facebook/         the same reel, its caption    today/long-form/  the format-render video
    today/snapchat/         the same reel, short caption

The videos are rendered on GitHub (vtuber-render, football-shorts-autopilot, format-render) and wait there as run
artifacts; this pulls the finished ones down, because GitHub cannot write to this PC. Hand-made videos come first:
a reel in instagram/revengine.notes/ready/, a long video in long-form/ready/<name>/.
A video stays until it is ticked as uploaded on the page (scripts/tick.py) or deleted from its folder: days can be
missed, nothing is skipped. The reel is one video in three folders, so its next one needs all three ticks. Ticked files
move to Deliverables/earlier/<date>/ when the next one comes.

    python scripts/batch.py
"""
from __future__ import annotations

import datetime as dt
import html
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

if __package__:
    from .post import IST, Problem, read_post
else:
    from post import IST, Problem, read_post

REPO = Path(__file__).resolve().parents[1]
BOX = REPO.parents[1] / "Deliverables"
PARTS = Path(tempfile.gettempdir()) / "vrender-downloads"      # half-finished downloads; not in OneDrive
OWNER = "shauryalowkeygotaura"
SINCE = "2026-12-27"            # older renders are the rejected look, or have the lost-narration bug
ACC = "revengine.notes"
SLOTS = {ACC: ("Instagram, @revengine.notes", "https://www.instagram.com/"),
         "facebook": ("Facebook", "https://www.facebook.com/reels/create"),
         "snapchat": ("Snapchat Spotlight", "https://my.snapchat.com/"),
         "football": ("Football, YouTube", "https://studio.youtube.com/"),
         "long-form": ("Long form, YouTube", "https://studio.youtube.com/")}
# football's script writer works from memory and got facts, and even the player in the photo, wrong (2026-12-27)
WARN = {"football": "CHECK THE FACTS AND THE FACES BEFORE YOU UPLOAD: this script is written without sources."}
FROM_REEL = (ACC, "facebook", "snapchat")
SOURCES = {"reel": "vtuber-render", "football": "football-shorts-autopilot", "long-form": "format-render"}
CSS = """body{font:16px/1.5 system-ui;background:#111;color:#eee;max-width:1000px;margin:32px auto;padding:0 16px}
section{border-top:1px solid #444;padding:16px 0}div{display:grid;grid-template-columns:260px 1fr;gap:24px;margin:16px 0}video{width:260px;border-radius:8px}
textarea{width:100%;box-sizing:border-box;background:#1c1c1c;color:#eee;border:1px solid #444;border-radius:6px;padding:8px;font:14px/1.4 system-ui}
label{display:inline-block;padding:10px 16px;border:1px solid #666;border-radius:8px;cursor:pointer;font-weight:600}label.on{background:#17452a;border-color:#3c9}
input{width:20px;height:20px;vertical-align:-4px;margin-right:8px}button{padding:6px 14px;margin:4px 0;cursor:pointer}a{color:#8cf}@media(max-width:700px){div{grid-template-columns:1fr}}"""
JS = """function cp(b){const t=b.previousElementSibling;t.select();document.execCommand('copy');b.textContent='Copied';setTimeout(()=>b.textContent='Copy',1500)}
async function tk(b){const on=b.checked;b.disabled=true;let r=null;
try{r=await fetch('/tick',{method:'POST',body:new URLSearchParams({slot:b.dataset.slot,day:b.dataset.day,done:on?1:0})})}catch(e){}
b.disabled=false;if(r&&r.ok){b.parentNode.className=on?'on':'';return}
b.checked=!on;if(r&&r.status===409){location.reload();return}
alert('Not saved. Open the page again with the shortcut Upload page.')}"""


def _gh(*args: str, timeout: int = 60) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise Problem("wait", f"GitHub: {r.stderr.strip()[-160:]}")
    return r.stdout


def artifacts(kind: str) -> list[dict]:
    """Finished renders on GitHub, oldest first."""
    raw = json.loads(_gh("api", f"repos/{OWNER}/{SOURCES[kind]}/actions/artifacts?per_page=100"))["artifacts"]
    return sorted(({"id": f"{SOURCES[kind]}#{a['id']}", "name": a["name"], "run": str(a["workflow_run"]["id"]), "at": a["created_at"], "size": a["size_in_bytes"]}
                   for a in raw if not a["expired"] and a["created_at"] >= SINCE
                   and not a["name"].startswith(("test-", "mona_"))), key=lambda a: a["at"])


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _signed(kind: str, art: dict) -> str:
    """GitHub answers with a short-lived link to the zip. The token goes to GitHub only, never to that link."""
    req = urllib.request.Request(f"https://api.github.com/repos/{OWNER}/{SOURCES[kind]}/actions/artifacts/{art['id'].split('#')[1]}/zip",
                                 headers={"Authorization": f"Bearer {_gh('auth', 'token').strip()}"})
    try:
        urllib.request.build_opener(_NoRedirect).open(req, timeout=30).close()
    except urllib.error.HTTPError as e:
        link = e.headers.get("Location") or ""
        if e.code == 302 and link.startswith("https://"):
            return link
        raise Problem("wait", f"GitHub gave no download link ({e.code})") from None
    raise Problem("wait", "GitHub gave no download link")


def download(kind: str, art: dict, to: Path, link=_signed, parts: Path = PARTS, tries: int = 40, pause: float = 5,
             limit: float = 1800) -> None:
    """A long video is 1.5 GB and the connection drops: carry on from where it stopped, also in the next run."""
    parts.mkdir(parents=True, exist_ok=True)
    for old in parts.glob("*.zip"):
        if time.time() - old.stat().st_mtime > 3 * 86400:
            old.unlink(missing_ok=True)
    part, size, end, why = parts / f"{art['id'].replace('#', '-')}.zip", art["size"], time.monotonic() + limit, ""
    for _ in range(tries):
        have = part.stat().st_size if part.exists() else 0
        if have >= size or time.monotonic() > end:
            break
        try:
            req = urllib.request.Request(link(kind, art), headers={"Range": f"bytes={have}-"})
            with urllib.request.urlopen(req, timeout=60) as got, part.open("ab" if have and got.status == 206 else "wb") as f:
                while time.monotonic() < end and (chunk := got.read(1 << 20)):
                    f.write(chunk)
        except (OSError, http.client.HTTPException) as e:      # URLError and timeouts are OSErrors
            why = f" ({type(e).__name__})"
            time.sleep(pause)
    have = part.stat().st_size if part.exists() else 0
    if have < size:
        raise Problem("wait", f"download stopped at {have * 100 // size}%{why}; the next run carries on from there")
    try:
        with zipfile.ZipFile(part) as z:
            z.extractall(to)                                   # checks every file's checksum
    except (zipfile.BadZipFile, zlib.error):
        part.unlink(missing_ok=True)
        raise Problem("wait", "the download was damaged; the next run starts it again") from None
    part.unlink(missing_ok=True)


# ── one finished item -> {slot: [(file name, source, caption)]} ─────────────────────────────────────────────────────
def unpack_reel(d: Path) -> dict[str, list]:
    post = next(iter(sorted(d.rglob("post.txt"))), None)
    if not post:
        raise Problem("fail", "the render has no post.txt")
    p = read_post(post.parent, ACC)
    slots = {"instagram": ACC, "facebook": "facebook", "snapchat": "snapchat"}
    return {slots[x]: [("reel", post.parent / "reel.mp4", p["snap"] if x == "snapchat" else p["text"])] for x in p["to"]}


def unpack_football(d: Path) -> dict[str, list]:
    out = []
    for m in sorted(d.rglob("*.meta.json"), key=lambda m: ("-doc" in m.name, m.name)):
        x = json.loads(m.read_text(encoding="utf-8"))
        video = m.with_name(Path(x["asset"]).name)
        if video.is_file():
            n = "long-video" if x["kind"] == "doc" else f"short-{len(out) + 1}"
            out.append((n, video, f"{x['title']}\n\n{x['description']}\n\nTags: {', '.join(x['tags'])}"))
    if not out:
        raise Problem("fail", "the football render holds no videos")
    return {"football": out}


def unpack_long(d: Path) -> dict[str, list]:
    for m in sorted(d.rglob("manifest.json")):
        x = json.loads(m.read_text(encoding="utf-8"))
        videos = sorted(m.parent.glob("*.mp4"), key=lambda v: -v.stat().st_size)
        if videos:
            return {"long-form": [("video", videos[0], f"{x['title']}\n\n{x['description']}")]}
    raise Problem("fail", "the long video has no manifest.json")


UNPACK = {"reel": unpack_reel, "football": unpack_football, "long-form": unpack_long}


def local(kind: str, box: Path) -> list[Path]:
    root = {"reel": box / "instagram" / ACC / "ready", "long-form": box / "long-form" / "ready"}.get(kind)
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")) if root and root.is_dir() else []


def _copy(src: Path, dest: Path) -> None:
    """The same file under a second name where the disk allows it: a long video is 700 MB."""
    try:
        os.link(src, dest)
    except OSError:
        shutil.copy2(src, dest)


def _put(slot_dir: Path, items: list) -> None:
    """Built aside, then swapped in, so a half-copied video is never in the folder."""
    part = slot_dir.with_name(f".{slot_dir.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    for name, src, text in items:
        _copy(src, part / f"{name}.mp4")
        (part / f"{name}.txt").write_text(text + "\n", encoding="utf-8")
        for pic in (src.with_name("cover.jpg"), src.with_name("thumbnail.jpg"), *src.parent.glob("*-thumb.jpg")):
            if pic.is_file() and name in ("reel", "video", "long-video"):
                shutil.copy2(pic, part / f"{name}.jpg")
    if slot_dir.exists():
        shutil.rmtree(slot_dir)          # holds nothing by now but the "nothing yet" note
    part.rename(slot_dir)


def _retire(today: Path, slot: str, day: str) -> None:
    d = today / slot
    if not any(d.glob("*.mp4")):
        return
    dest = today.parent / "earlier" / day / slot
    while dest.exists():
        dest = dest.with_name(dest.name + "-2")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(d), str(dest))


def _read(f: Path) -> dict:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def since(today: Path) -> dict[str, str]:
    """{slot: the day its video arrived}. A slot changes at most once a day, so the day names the video."""
    return _read(today / ".state.json").get("since") or {}


def ticks(today: Path) -> dict[str, str]:
    return _read(today / ".ticks.json")


def tick(today: Path, slot: str, done: bool) -> None:
    t = ticks(today)
    t.pop(slot, None)
    if done:
        t[slot] = since(today).get(slot, "?")
    part = today / ".ticks.part"
    part.write_text(json.dumps(t, indent=1), encoding="utf-8")
    part.replace(today / ".ticks.json")


def waits(today: Path, slot: str, came: dict, done: dict) -> bool:
    """A video is in the folder and nobody said it is uploaded."""
    return any((today / slot).glob("*.mp4")) and done.get(slot) != came.get(slot, "?")


def notes_for(today: Path, day: str) -> list[str]:
    came, done, out = since(today), ticks(today), []
    for s in SLOTS:
        if not any((today / s).glob("*.mp4")):
            out.append(f"{s}: nothing yet")
        elif waits(today, s, came, done) and came.get(s) != day:
            out.append(f"{s}: the video from {came.get(s, 'earlier')} is not ticked yet; the next one waits")
        elif not waits(today, s, came, done) and came.get(s) != day:
            out.append(f"{s}: ticked, nothing new is ready")
    return out


def build(box: Path, now: dt.datetime, listing=artifacts, fetch=download) -> tuple[list[str], list[str]]:
    """Returns the slots that got new content in this run, and notes."""
    today, day = box / "today", f"{now:%Y-%m-%d}"
    done = ticks(today)
    today.mkdir(parents=True, exist_ok=True)
    sf = today / ".state.json"
    st = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {"used": [], "since": {}}
    st["used"] = [f"{SOURCES['reel']}#{u}" if isinstance(u, int) else u for u in st["used"]]      # how reels were noted at first
    fresh, notes = [], []
    for kind in SOURCES:
        slots = FROM_REEL if kind == "reel" else (kind,)
        if any(st["since"].get(s) == day for s in slots):
            continue                                     # today's is already here; the next one is for tomorrow
        if any(waits(today, s, st["since"], done) for s in slots):
            continue                                     # not uploaded yet
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            try:
                mine = [p for p in local(kind, box) if p.name not in st["used"]]
                if mine:
                    key, src = mine[0].name, mine[0]
                else:
                    todo = [a for a in listing(kind) if a["id"] not in st["used"]]
                    if not todo:
                        continue
                    art = todo[-1] if kind == "football" else todo[0]      # football: only the newest is worth it
                    if kind == "football":
                        st["used"] += [a["id"] for a in todo[:-1]]
                    key, src = art["id"], Path(tmp)
                    fetch(kind, art, src)
                try:
                    got = UNPACK[kind](src)
                except (Problem, ValueError, KeyError, TypeError) as e:
                    st["used"].append(key)               # a broken render must not block the next one
                    raise Problem("fail", f"{key} skipped: {e}") from None
                for s in slots:
                    _retire(today, s, st["since"].get(s, day))
                    st["since"].pop(s, None)
                    if s in got:
                        _put(today / s, got[s])
                        st["since"][s] = day
                        fresh.append(s)
                st["used"].append(key)
            except (Problem, OSError, subprocess.TimeoutExpired) as e:
                notes.append(f"{kind}: {e}")
            finally:
                sf.write_text(json.dumps(st, indent=1), encoding="utf-8")
    for s in SLOTS:
        (today / s).mkdir(exist_ok=True)
        note = today / s / "NOTHING YET.txt"
        if any((today / s).glob("*.mp4")):
            note.unlink(missing_ok=True)
            if s in WARN:
                (today / s / "CHECK FACTS FIRST.txt").write_text(WARN[s] + "\n", encoding="utf-8")
        else:
            note.write_text("No finished video for this folder yet. It fills by itself when one is rendered.\n", encoding="utf-8")
    notes += notes_for(today, day)
    (today / "index.html").write_text(page(today, notes, f"{now:%d %b %Y}"), encoding="utf-8")
    return fresh, notes


def page(today: Path, notes: list[str], day: str, live: bool = False) -> str:
    """`live`: served by tick.py, so the boxes work. The file on disk shows them greyed out."""
    e, out, came, done = html.escape, [], since(today), ticks(today)

    def box(s: str) -> str:
        on = not waits(today, s, came, done)
        return (f'<label class="{"on" if on else ""}"><input type="checkbox" autocomplete="off" data-slot="{e(s)}" data-day="{e(came.get(s, "?"))}" '
                f'{"checked " if on else ""}{"" if live else "disabled "}onchange="tk(this)"> Uploaded (or skip it): bring the next one</label>')

    def poster(s: str, v: Path) -> str:
        return f'poster="{e(s)}/{e(v.stem)}.jpg" ' if v.with_suffix(".jpg").is_file() else ""

    for s, (label, link) in SLOTS.items():
        rows = []
        for v in sorted((today / s).glob("*.mp4")):
            text = v.with_suffix(".txt").read_text(encoding="utf-8").strip()
            rows.append(f'<div><video src="{e(s)}/{e(v.name)}" {poster(s, v)}controls preload="metadata"></video><p>{e(s)}/{e(v.name)}<br>'
                        f'<textarea readonly rows="8">{e(text)}</textarea><button onclick="cp(this)">Copy</button></p></div>')
        out.append(f'<section><h2><a href="{link}" target="_blank" rel="noopener">{e(label)}</a></h2>{f"<p><b>{e(WARN[s])}</b></p>" if s in WARN and rows else ""}{box(s) if rows else ""}{"".join(rows) or "<p>Nothing yet.</p>"}</section>')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Upload {day}</title>'
            f"<style>{CSS}</style><h1>Upload between 2 and 4 pm, {day}</h1><p>Watch each one before you upload it, then tick it. "
            "An unticked video stays here until you are back. The next one comes on the next day at 1:45 pm. "
            "The reel is the same video in three places: tick all three.</p>"
            f"{'' if live else '<p><b>To tick, open the page with the shortcut Upload page in this folder.</b></p>'}"
            f"{''.join(out)}{''.join(f'<p>{e(n)}</p>' for n in notes)}<script>{JS}</script></html>")


def toast(title: str, text: str, link: str) -> None:
    """A Windows notification that opens the page. If it cannot show, the page is still there."""
    e = html.escape
    xml = (f'<toast activationType="protocol" launch="{e(link)}"><visual><binding template="ToastGeneric"><text>{e(title)}</text>'
           f"<text>{e(text)}</text></binding></visual></toast>").replace("'", "''")
    ps = ("[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
          "[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime];"
          f"$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml('{xml}');"
          "$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show((New-Object Windows.UI.Notifications.ToastNotification $x))")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        print("notification shown" if r.returncode == 0 and not r.stderr else f"no notification: {r.stderr[:200]}")
    except (OSError, subprocess.TimeoutExpired) as ex:
        print(f"no notification: {type(ex).__name__}")


if __name__ == "__main__":
    now = dt.datetime.now(IST)
    if sys.stdout is None:                          # started by the daily schedule, without a console
        sys.stdout = (REPO / "output" / "batch.log").open("a", encoding="utf-8")
    fresh, notes = build(BOX, now)
    print(f"{now:%Y-%m-%d %H:%M} new: {', '.join(fresh) or 'none'}", *notes, sep="\n")
    if fresh or now.hour < 14:                       # the second run of the day only speaks up when it found something
        if __package__:
            from . import tick as pg
        else:
            import tick as pg
        left = [s for s in SLOTS if waits(BOX / "today", s, since(BOX / "today"), ticks(BOX / "today"))]
        text = f"New: {', '.join(fresh)}" if fresh else "Tick what you uploaded, then the next ones come" if left else "Nothing new is ready"
        toast(f"{len(left)} of {len(SLOTS)} folders to upload", text,
              pg.URL if pg.start() else (BOX / "today" / "index.html").as_uri())
