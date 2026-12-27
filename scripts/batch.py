"""Lay out today's reels for Shaurya to upload by hand between 2 and 4 pm.

    python scripts/batch.py                          # fills Deliverables/instagram/today/ and shows a notification
    python scripts/batch.py --done revengine.notes   # uploaded: files the reel under posted/ (the DONE buttons do this)

Takes one approved reel per account from ready/. A reel that is not marked done comes back the next day.
today/ is in OneDrive, so the videos and captions can also be opened on a phone.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

if __package__:
    from .post import BOX, IST, SLOTS, Problem, log, pick, read_post
else:
    from post import BOX, IST, SLOTS, Problem, log, pick, read_post

REPO = Path(__file__).resolve().parents[1]
WHERE = {"instagram": ("Instagram", "https://www.instagram.com/"), "facebook": ("Facebook", "https://www.facebook.com/reels/create"),
         "snapchat": ("Snapchat Spotlight", "https://my.snapchat.com/")}
CSS = """body{font:16px/1.5 system-ui;background:#111;color:#eee;max-width:1000px;margin:32px auto;padding:0 16px}
section{display:grid;grid-template-columns:260px 1fr;gap:24px;border-top:1px solid #444;padding:24px 0}video{width:260px;border-radius:8px}
textarea{width:100%;box-sizing:border-box;background:#1c1c1c;color:#eee;border:1px solid #444;border-radius:6px;padding:8px;font:14px/1.4 system-ui}
button{padding:6px 14px;margin:4px 0 14px;cursor:pointer}a{color:#8cf}@media(max-width:700px){section{grid-template-columns:1fr}}"""
JS = """function cp(b){const t=b.previousElementSibling;t.select();document.execCommand('copy');b.textContent='Copied';setTimeout(()=>b.textContent='Copy',1500)}"""


def page(items: list[tuple[str, dict]], notes: list[str], day: str) -> str:
    e, out = html.escape, []
    for acc, post in items:
        blocks = []
        for p in post["to"]:
            text = post["snap"] if p == "snapchat" else post["text"]
            blocks.append(f'<h3><a href="{WHERE[p][1]}" target="_blank" rel="noopener">{WHERE[p][0]}</a></h3>'
                          f'<textarea readonly rows="{2 if p == "snapchat" else 7}">{e(text)}</textarea><button onclick="cp(this)">Copy</button>')
        out.append(f'<section><div><video src="{e(acc)}.mp4" controls preload="metadata"></video><p>{e(acc)}.mp4</p></div>'
                   f'<div><h2>@{e(acc)}</h2>{"".join(blocks)}<p>All uploaded? Double-click <b>DONE {e(acc)}.cmd</b> in this folder.</p></div></section>')
    body = "".join(out) or "<p>No approved reels today.</p>"
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Upload {day}</title>'
            f"<style>{CSS}</style><h1>Upload between 2 and 4 pm, {day}</h1>{body}{''.join(f'<p>{e(n)}</p>' for n in notes)}<script>{JS}</script></html>")


def build(root: Path, now: dt.datetime) -> tuple[list[str], list[str]]:
    """Refill today/. Returns the accounts with a reel and the notes."""
    today = root / "today"
    today.mkdir(parents=True, exist_ok=True)
    for old in today.iterdir():                     # only names this script writes
        if old.name in ("index.html", "batch.json") or old.stem.removeprefix("DONE ") in SLOTS:
            old.unlink()
    items, notes = [], []
    for acc in SLOTS:
        try:
            folder = pick(root / acc, now.replace(hour=16, minute=0), "00:00")
            post = read_post(folder, acc) if folder else None
        except Problem as e:
            notes.append(f"{acc}: {e}")
            continue
        drafts = [d for d in (root / acc / "drafts").glob("*") if d.is_dir() and not d.name.startswith(".")]
        if drafts:
            notes.append(f"{acc}: {len(drafts)} in drafts, waiting for you to watch")
        if not post:
            continue
        shutil.copy2(folder / "reel.mp4", today / f"{acc}.mp4")
        if (folder / "cover.jpg").is_file():
            shutil.copy2(folder / "cover.jpg", today / f"{acc}.jpg")
        (today / f"{acc}.txt").write_text(f"{post['text']}\n\n\nSNAPCHAT:\n{post['snap']}\n", encoding="utf-8")
        (today / f"DONE {acc}.cmd").write_text(f'@cd /d "{REPO}"\r\n@python scripts\\batch.py --done {acc}\r\n@pause\r\n', encoding="utf-8", newline="")
        items.append((acc, post))
    (today / "index.html").write_text(page(items, notes, f"{now:%d %b %Y}"), encoding="utf-8")
    (today / "batch.json").write_text(json.dumps({a: p["dir"].name for a, p in items}), encoding="utf-8")
    return [a for a, _ in items], notes


def done(root: Path, acc: str, now: dt.datetime) -> str:
    listed = root / "today" / "batch.json"
    batch = json.loads(listed.read_text(encoding="utf-8")) if listed.exists() else {}
    name = batch.get(acc)
    src = root / acc / "ready" / str(name)
    if not name or not src.is_dir():
        raise SystemExit(f"{acc}: nothing waiting to be marked as uploaded")
    (root / acc / "posted").mkdir(exist_ok=True)
    shutil.move(str(src), str(root / acc / "posted" / name))
    log(root / acc, now, "POSTED", "by hand", name)
    batch.pop(acc)
    listed.write_text(json.dumps(batch), encoding="utf-8")
    return f"{acc}: {name} is filed as posted"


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--done", choices=list(SLOTS), metavar="ACCOUNT")
    a = ap.parse_args()
    now = dt.datetime.now(IST)
    if sys.stdout is None:                          # started by the daily schedule, without a console
        sys.stdout = (REPO / "output" / "batch.log").open("a", encoding="utf-8")
    if a.done:
        print(done(BOX, a.done, now))
        sys.exit(0)
    ready, notes = build(BOX, now)
    print(f"{now:%Y-%m-%d %H:%M} ready: {', '.join(ready) or 'none'}", *notes, sep="\n")
    toast(f"{len(ready)} reel{'s' * (len(ready) != 1)} to upload, 2 to 4 pm" if ready else "No approved reels for today",
          ", ".join(ready) if ready else ("; ".join(notes) or "Nothing in drafts either"), (BOX / "today" / "index.html").as_uri())
