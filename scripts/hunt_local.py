"""hunt_local.py -- the BACKUP hook hunt, run on Shaurya's PC by a Windows scheduled task.

GitHub finds its own clips now (vtuber/hookbank.py, the bank of saved TikTok clips). This only runs when GitHub made no reel
in the last 20 hours, and looks on YouTube instead.

Why local: GitHub's runners can SEARCH YouTube but every download hits the "confirm you're not a
bot" wall (runs 47370548585, 47371324199). So this PC does only the part that needs YouTube:

  1. oldest scripts/topics/*.txt  (line 1 = the reel's point, the rest = FACTS)
  2. python -m vtuber.hookhunt     (fresh, real, viral clip that LOOKS related)
  3. python -m vtuber.hookwriter --last  (Groq script; clip uploaded to the private clip repo)
  4. commit scripts/queue + scripts/stitch-used.jsonl, delete the topic, push

The push starts the GitHub render, which opens a review issue. Nothing is ever posted.
A topic that fails MAX_FAILS days in a row moves to scripts/topics/failed/.

    python scripts/hunt_local.py            # what the task runs
    python scripts/hunt_local.py --dry      # show what it would do
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "scripts" / "topics"
QUEUE = ROOT / "scripts" / "queue"
LOG = ROOT / "output" / "hunt-local.log"
STATE = ROOT / "output" / "hunt-local.json"     # failure counts per topic (checkpoint between days)
LOCK = ROOT / "output" / "hunt-local.lock"
MAX_QUEUE = 2      # never pile up more than 2 unrendered reels
MAX_FAILS = 3
TRIES = 3          # topics tried in one day before giving up
DOPPLER = ["-p", "philosopher-pipeline", "-c", "dev"]


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M} {msg}"
    print(line)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def run(cmd: list[str], timeout: int = 1800, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env,
                          encoding="utf-8", errors="replace")


def git(*args: str) -> subprocess.CompletedProcess:
    """git with the gh token as a basic auth header (plain push hangs on this PC's credential helper)."""
    tok = run(["gh", "auth", "token"]).stdout.strip()
    pre = []
    if tok:
        hdr = base64.b64encode(f"x-access-token:{tok}".encode()).decode()
        pre = ["-c", f"http.extraheader=Authorization: Basic {hdr}"]
    return run(["git", *pre, *args], timeout=180)


def read_topic(p: Path) -> tuple[str, str]:
    lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        raise ValueError(f"{p.name} is empty")
    return lines[0], " ".join(lines[1:])


def locked() -> bool:
    """Another hunt is really running. A killed one leaves its lock behind (2026-12-27): that must not stop the next."""
    import psutil
    try:
        pid, age = int(LOCK.read_text(encoding="utf-8")), dt.datetime.now().timestamp() - LOCK.stat().st_mtime
        return age < 3 * 3600 and "python" in psutil.Process(pid).name().lower()
    except (OSError, ValueError, psutil.Error):
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    if locked():
        log("another hunt is running (lock < 3 h old): exit")
        return 0
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    try:
        return _hunt(a.dry)
    finally:
        LOCK.unlink(missing_ok=True)


def _hunt(dry: bool) -> int:
    for exe in ("git", "gh", "doppler"):
        if not shutil.which(exe):
            log(f"FAIL: {exe} not on PATH")
            return 1
    r = git("pull", "-q", "--rebase", "--autostash")
    if r.returncode:
        log(f"FAIL: git pull: {r.stderr.strip()[-200:]}")
        return 1
    queued = sorted(QUEUE.glob("*.txt"))
    if len(queued) >= MAX_QUEUE:
        log(f"queue already has {len(queued)} reels: no hunt today")
        return 0
    if run(["git", "log", "--since=20 hours ago", "--format=%h", "--", "scripts/done"]).stdout.strip():
        log("GitHub already made today's reel: nothing to hunt")
        return 0
    topics = sorted(TOPICS.glob("*.txt"))
    if not topics:
        log("no topics in scripts/topics/: nothing to hunt")
        return 0
    fails = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    topics.sort(key=lambda p: (fails.get(p.name, 0), p.name))     # one that found no clip waits behind the others
    for topic_file in topics[:1 if dry else TRIES]:
        if _one(topic_file, queued, dry) == 0:
            return 0
    return 1


def _one(topic_file: Path, queued: list[Path], dry: bool) -> int:
    topic, facts = read_topic(topic_file)
    log(f"hunting {topic_file.name}: {topic[:80]}")
    if dry:
        log(f"(dry) would run hookhunt + hookwriter --last, then push; facts: {facts[:80]}")
        return 0

    py = [sys.executable, "-m"]
    dop = ["doppler", "run", *DOPPLER, "--"]
    h = run(dop + py + ["vtuber.hookhunt", topic])
    ok = h.returncode == 0
    (LOG.parent / "hunt-last.txt").write_text(f"{topic}\n{h.stdout}\n{h.stderr}", encoding="utf-8")   # why each clip was refused
    if ok:
        log("clip: " + " ".join(h.stdout.split("\n")[-9:]).strip()[:240])
        for i in range(3):   # the writer's rule gates sometimes need a reroll
            w = run(dop + py + ["vtuber.hookwriter", topic, "--last", "--facts", facts])
            if w.returncode == 0:
                break
            log(f"writer try {i + 1} failed: {w.stderr.strip()[-160:]}")
        ok = w.returncode == 0
    else:
        log(f"hunt failed: {h.stderr.strip()[-200:]}")

    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if not ok:
        n = state.get(topic_file.name, 0) + 1
        state[topic_file.name] = n
        STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
        if n >= MAX_FAILS:
            (TOPICS / "failed").mkdir(exist_ok=True)
            topic_file.replace(TOPICS / "failed" / topic_file.name)
            log(f"{topic_file.name} failed {n} days running: moved to topics/failed/ (sharpen it)")
            git("add", "-A", "scripts/topics")
            git("commit", "-q", "-m", f"hunt: {topic_file.name} parked after {n} failed hunts")
            git("push", "-q")
        return 1

    state.pop(topic_file.name, None)
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    new = sorted(set(QUEUE.glob("*")) - set(queued) - {QUEUE / "README.md"})
    topic_file.unlink()
    git("add", "scripts/queue", "scripts/stitch-used.jsonl", "scripts/topics")
    c = git("commit", "-q", "-m", f"hunt: queue {', '.join(p.name for p in new if p.suffix == '.txt')}")
    p = git("push", "-q")
    if c.returncode or p.returncode:
        log(f"FAIL: commit/push: {(c.stderr + p.stderr).strip()[-200:]}")
        return 1
    log(f"queued + pushed: {', '.join(p.name for p in new)} (GitHub starts rendering now)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
