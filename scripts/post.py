"""Post approved reels to Instagram and Facebook with Meta's own API. Snapchat has no open API, so it becomes a to-do.

Optional and not scheduled: Shaurya uploads by hand from scripts/batch.py.

    doppler run -- python scripts/post.py            # says what it would post, posts nothing
    doppler run -- python scripts/post.py --live     # posts what is due
    doppler run -- python scripts/post.py --check    # are the accounts connected?
    ... --retry <post folder>                        # allow a failed post to be tried again

Reads Deliverables/instagram/<account>/ready/ (made by scripts/ship.py) and needs META_PAGES (made by scripts/meta_connect.py).
Rules: only ready/, one new reel per account per day after its slot, never the same reel twice. Progress is saved in the
post's state.json BEFORE each publish, so after a crash or a lost answer the next run asks Meta what happened first.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import requests

BOX = Path(__file__).resolve().parents[3] / "Deliverables" / "instagram"
SLOTS = {"shauryascales": "12:30", "revengine.notes": "18:00", "revengineee": "20:30"}     # India time
PLATFORMS = ("instagram", "facebook", "snapchat")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
GRAPH, UPLOAD = "https://graph.facebook.com/v27.0", "https://rupload.facebook.com"
STOP_CODES = {10, 102, 190, 200, 368}        # token, permission or "you are blocked": a person has to look
WAIT_CODES = {1, 2, 4, 17, 32, 613}          # Meta is busy or we asked too often: the next run tries again


class Problem(Exception):
    """kind: stop (all posting stops), wait (next run tries again), fail (this post on this platform only)."""

    def __init__(self, kind: str, text: str):
        super().__init__(text)
        self.kind = kind


# ---------- Meta ----------
def call(method: str, url: str, token: str, **kw) -> dict:
    """The token only ever travels in a header, so it can never show up in an error text."""
    headers = {"Authorization": f"{'OAuth' if url.startswith(UPLOAD) else 'Bearer'} {token}", **kw.pop("headers", {})}
    try:
        r = requests.request(method, url, headers=headers, timeout=kw.pop("timeout", 60), **kw)
    except requests.RequestException as e:
        raise Problem("wait", f"no answer from Meta ({type(e).__name__})") from None
    try:
        d = r.json()
    except ValueError:
        raise Problem("wait" if r.status_code >= 500 else "fail", f"HTTP {r.status_code}, unreadable answer") from None
    if not isinstance(d, dict):
        raise Problem("fail", f"HTTP {r.status_code}, unexpected answer")
    if r.ok and "error" not in d:
        return d
    e = d.get("error") if isinstance(d.get("error"), dict) else {}
    text = f"HTTP {r.status_code}, code {e.get('code')}/{e.get('error_subcode')}: {e.get('error_user_msg') or e.get('message') or d.get('debug_info')}"
    kind = "stop" if e.get("code") in STOP_CODES or r.status_code == 401 else \
        "wait" if e.get("code") in WAIT_CODES or r.status_code >= 500 or r.status_code == 429 else "fail"
    raise Problem(kind, text)


def number(d: dict, key: str) -> str:
    v = str(d.get(key, ""))
    if not v.isdigit():
        raise Problem("fail", f"Meta sent no {key}")
    return v


def upload(url: str, token: str, video: Path) -> None:
    with video.open("rb") as f:
        d = call("POST", url, token, data=f, headers={"offset": "0", "file_size": str(video.stat().st_size)}, timeout=600)
    if not d.get("success"):
        raise Problem("fail", "the upload was not accepted")


def instagram(post: dict, page: dict, st: dict, save, sleep=time.sleep) -> str:
    """Post one reel, or pick up where an earlier run stopped. Returns its link."""
    tok, ig = page["token"], page["ig_id"]

    def status() -> str:
        return call("GET", f"{GRAPH}/{st['container']}", tok, params={"fields": "status_code"}).get("status_code", "")

    code = status() if st.get("container") else ""
    if code in ("ERROR", "EXPIRED") or (code == "IN_PROGRESS" and not st.get("uploaded")):
        st.clear()                                  # that try never went live: start again
    if not st.get("container"):
        d = call("POST", f"{GRAPH}/{ig}/media", tok, data={"media_type": "REELS", "upload_type": "resumable", "caption": post["text"],
                                                          "share_to_feed": "true", "thumb_offset": post["cover_ms"]})
        st["container"] = number(d, "id")
        save()
        upload(f"{UPLOAD}/ig-api-upload/v27.0/{st['container']}", tok, post["dir"] / "reel.mp4")
        st["uploaded"] = True
        save()
        code = status()
    for _ in range(10):                             # Meta asks for at most one look a minute, for about 5 minutes
        if code != "IN_PROGRESS":
            break
        sleep(60)
        code = status()
    if code == "IN_PROGRESS":
        raise Problem("wait", "Instagram is still processing the video")
    if code == "FINISHED":
        st["media"] = number(call("POST", f"{GRAPH}/{ig}/media_publish", tok, data={"creation_id": st["container"]}), "id")
        save()
    elif code != "PUBLISHED":
        raise Problem("fail", f"Instagram could not use the video ({code or 'no status'})")
    if st.get("media"):
        try:
            return call("GET", f"{GRAPH}/{st['media']}", tok, params={"fields": "permalink"}).get("permalink", "live")
        except Problem:
            pass                                    # it is live; a missing link must not look like a failure
    return "live (link not returned)"


def facebook(post: dict, page: dict, st: dict, save, sleep=time.sleep) -> str:
    tok, pid = page["token"], page["page_id"]

    def status() -> dict:
        s = call("GET", f"{GRAPH}/{st['video']}", tok, params={"fields": "status"}).get("status")
        return s if isinstance(s, dict) else {}

    def live(s: dict) -> bool:
        return (s.get("publishing_phase") or {}).get("status") == "complete"

    s = status() if st.get("video") else {}
    broken = s.get("video_status") in ("error", "expired", "upload_failed")
    if st.get("video") and not live(s) and (broken or not st.get("uploaded")):
        st.clear()
    if not st.get("video"):
        d = call("POST", f"{GRAPH}/{pid}/video_reels", tok, data={"upload_phase": "start"})
        st["video"] = number(d, "video_id")
        save()
        upload(f"{UPLOAD}/video-upload/v27.0/{st['video']}", tok, post["dir"] / "reel.mp4")
        st["uploaded"] = True
        save()
        s = {}
    # Sending "finish" again for the same video cannot make a second reel, and we only do it if Meta has not started.
    if not live(s) and (s.get("publishing_phase") or {}).get("status") != "in_progress":
        call("POST", f"{GRAPH}/{pid}/video_reels", tok, data={"upload_phase": "finish", "video_id": st["video"],
                                                            "video_state": "PUBLISHED", "description": post["text"]})
    for i in range(10):
        s = status()
        if live(s):
            return f"https://www.facebook.com/reel/{st['video']}"
        if s.get("video_status") == "error":
            raise Problem("fail", "Facebook could not use the video")
        if i < 9:
            sleep(30)
    raise Problem("wait", "Facebook is still processing the video")


# ---------- the folders ----------
def read_post(folder: Path, account: str) -> dict:
    head, sep, body = (folder / "post.txt").read_text(encoding="utf-8").partition("CAPTION:\n")
    f = dict(re.findall(r"^([A-Z ]+): *(.*)$", head, re.M))
    to = [p.strip() for p in f.get("POST TO", "").split(",") if p.strip()]
    when = f.get("WHEN", "").strip()
    if not sep or not body.strip():
        raise Problem("fail", "post.txt has no caption")
    if f.get("ACCOUNT", "").strip() != account:
        raise Problem("fail", f"post.txt says {f.get('ACCOUNT')!r}, the folder is {account}")
    if not to or set(to) - set(PLATFORMS):
        raise Problem("fail", "POST TO must name instagram, facebook or snapchat")
    if not (folder / "reel.mp4").is_file():
        raise Problem("fail", "reel.mp4 is missing")
    try:
        at = None if when == "next" else dt.datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
        cover = int(float(f.get("COVER", "1") or 1) * 1000)
    except ValueError:
        raise Problem("fail", "WHEN or COVER is not readable") from None
    return {"dir": folder, "to": to, "at": at, "cover_ms": cover, "snap": f.get("SNAPCHAT", "").strip(),
            "text": f"{body.strip()}\n\n{f.get('TAGS', '').strip()}".strip()}


def state(folder: Path) -> dict:
    p = folder / "state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def put_state(folder: Path, st: dict) -> None:
    tmp = folder / "state.json.part"
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    os.replace(tmp, folder / "state.json")


def log(box: Path, now: dt.datetime, *cells: str) -> None:
    with (box / "log.txt").open("a", encoding="utf-8") as f:
        f.write(" | ".join([now.strftime("%Y-%m-%d %H:%M"), *(c.replace("\n", " ") for c in cells)]) + "\n")


def started(st: dict) -> bool:
    return any(k in s for s in st.values() for k in ("container", "video", "url", "todo"))


def pick(box: Path, now: dt.datetime, slot: str) -> Path | None:
    """A half-finished post first. Otherwise one new post: exact times before "next", oldest folder first."""
    folders = sorted(p for p in (box / "ready").glob("*") if p.is_dir() and not p.name.startswith(".")) if (box / "ready").is_dir() else []
    todo = [p for p in folders if not (state(p) and all(s.get("failed") or s.get("url") or s.get("todo") for s in state(p).values())
                                       and set(state(p)) >= set(read_post(p, box.name)["to"]))]
    for p in todo:
        if started(state(p)):
            return p
    lines = (box / "log.txt").read_text(encoding="utf-8").splitlines() if (box / "log.txt").exists() else []
    if any(x.startswith(now.strftime("%Y-%m-%d")) and " | POSTED | " in x for x in lines):
        return None
    posts = [(p, read_post(p, box.name)["at"]) for p in todo]
    exact = sorted((at, p) for p, at in posts if at and at <= now)
    if exact:
        return exact[0][1]
    h, m = map(int, slot.split(":"))
    if now < now.replace(hour=h, minute=m, second=0, microsecond=0):
        return None
    return next((p for p, at in posts if at is None), None)


def run_account(root: Path, account: str, page: dict | None, now: dt.datetime, live: bool, sleep=time.sleep) -> list[str]:
    box = root / account
    try:
        folder = pick(box, now, SLOTS[account])
        if not folder:
            return [f"{account}: nothing due"]
        post = read_post(folder, account)
    except Problem as e:
        return [f"{account}: PROBLEM {e}"]
    if (box / "posted" / folder.name).exists():
        return [f"{account}: PROBLEM {folder.name} is already in posted/"]
    if not live:
        return [f"{account}: would post {folder.name} to {', '.join(post['to'])}" + ("" if page else " (NOT CONNECTED)")]
    st, out = state(folder), []

    def save():
        put_state(folder, st)

    for p in [p for p in PLATFORMS if p in post["to"]]:
        s = st.setdefault(p, {})
        if s.get("url") or s.get("todo") or s.get("failed"):
            continue
        if p == "snapchat":
            with (root / "snapchat-todo.md").open("a", encoding="utf-8") as f:
                f.write(f"- [ ] **{account}** `{box / 'posted' / folder.name / 'reel.mp4'}`\n  Caption: {post['snap']}\n")
            s["todo"] = True
            save()
            out.append(f"{account}: snapchat added to snapchat-todo.md")
            continue
        try:
            if not page or (p == "instagram" and not page.get("ig_id")):
                raise Problem("wait", "not connected, run scripts/meta_connect.py")
            s["url"] = {"instagram": instagram, "facebook": facebook}[p](post, page, s, save, sleep)
            save()
            log(box, now, "POSTED", p, folder.name, s["url"])
            out.append(f"{account}: {p} posted {s['url']}")
        except Problem as e:
            save()
            out.append(f"{account}: {p} PROBLEM ({e.kind}) {e}")
            if e.kind == "stop":
                (root / "STOP.txt").write_text(f"{now:%Y-%m-%d %H:%M} {account} {p}: {e}\nFix it, then delete this file.\n", encoding="utf-8")
                raise SystemExit("\n".join(out + ["All posting is stopped. See STOP.txt"])) from None
            if e.kind == "fail":
                s["failed"] = str(e)
                save()
                log(box, now, "FAILED", p, folder.name, str(e))
    if all(st[p].get("url") or st[p].get("todo") for p in post["to"]):
        (box / "posted").mkdir(exist_ok=True)
        shutil.move(str(folder), str(box / "posted" / folder.name))
    return out


def pages() -> dict:
    raw = os.environ.get("META_PAGES", "")
    if not raw:
        return {}
    try:
        d = json.loads(raw)
        return {a: p for a, p in d.items() if a in SLOTS and str(p["page_id"]).isdigit() and str(p.get("ig_id") or "0").isdigit() and p["token"]}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SystemExit("META_PAGES is not readable: run scripts/meta_connect.py again") from None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="really post")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--retry", metavar="FOLDER")
    a = ap.parse_args()
    known, now = pages(), dt.datetime.now(IST)
    if a.retry:
        hits = [f for acc in SLOTS for f in (BOX / acc / "ready").glob("*") if f.name == a.retry]
        if not hits:
            raise SystemExit("no such folder in ready/")
        put_state(hits[0], {p: s for p, s in state(hits[0]).items() if not s.get("failed")})
        print(f"{a.retry} can be tried again")
        return 0
    if a.check:
        for acc in SLOTS:
            try:
                p = known.get(acc)
                got = call("GET", f"{GRAPH}/{p['page_id']}", p["token"], params={"fields": "name,instagram_business_account{username}"}) if p else {}
                print(f"{acc}: " + (f"Page {got.get('name')!r}, Instagram {(got.get('instagram_business_account') or {}).get('username')}" if p else "not connected"))
            except Problem as e:
                print(f"{acc}: PROBLEM {e}")
        return 0
    if (BOX / "STOP.txt").exists():
        raise SystemExit("STOP.txt is there, nothing is posted:\n" + (BOX / "STOP.txt").read_text(encoding="utf-8"))
    lock = BOX / ".posting"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > 3 * 3600:
            lock.unlink()                           # left behind by a run that was killed
        lock.touch(exist_ok=False) if a.live else None
    except FileExistsError:
        raise SystemExit("another run is posting right now") from None
    try:
        for acc in SLOTS:
            print("\n".join(run_account(BOX, acc, known.get(acc), now, a.live)), flush=True)
    finally:
        if a.live:
            lock.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
