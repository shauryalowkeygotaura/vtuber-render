"""winners.py -- what the best reels in OUR niche do, learnt from real views, as a playbook hookwriter reads.

Source: creators in our niche (AI agents, automation, voice) whose reels reel-brain has already
collected. For each creator, reels are ranked against THAT creator's own median views (reel-brain
breakouts), so a big account doesn't drown a small one and paid boosts on one post don't
define "good". The top reels and the same creators' weakest reels are compared on what was
actually SAID (transcripts in Vault/Research/Instagram/reels/), and Groq names the difference.

Every hook in the playbook must appear word for word in a real transcript; anything the model
paraphrased or made up is dropped. FACTS still gate every claim hookwriter writes.

Refresh (local; needs reel-brain's Instagram session):
    cd Code/reel-brain && python reel.py search "AI voice agent" --transcribe 12   # per topic, every phrasing
    cd Code/reel-brain && python reel.py breakouts <creator> --max 120     # per creator, updates views
    cd Code/vtuber-render && python -m vtuber.winners                      # rebuilds the playbook

(2026-12-18: YouTube Shorts search was tried first and dropped. Its top results on these topics
were brand ads with bought views, and YouTube now asks for sign-in before captions.)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAULT = ROOT.parents[1]
NOTES = VAULT / "Research" / "Instagram" / "reels"
STATE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "reel-brain" / "state.json"
OUT = ROOT / "scripts" / "winners" / "playbook.json"
CREATORS = ["angus.sewell", "mike_buildsai", "trevsagents", "justyn.ai", "robertmckeaveney"]
TOP, BOTTOM = 3.0, 0.6      # x the creator's own median: a winner / a weak one
MIN_REELS = 6               # fewer reels with views than this: no median worth trusting
FRESH_DAYS = 30             # an older playbook is ignored, not trusted
OPENING_WORDS = 60


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", t.lower())).strip()


def on_screen(note: str) -> str:
    """The first line of text quoted in a note's "On screen" section, "" when there is none."""
    part = re.search(r"^## On screen\s*\n(.*?)(?=^## |\Z)", note, re.M | re.S)
    quoted = re.findall(r'["\u201c]([^"\u201c\u201d\n]{12,200})["\u201d]', part.group(1)) if part else []
    return next((q.strip() for q in quoted if len(q.split()) >= 4), "")


def note_for(code: str, notes: Path = NOTES) -> dict | None:
    """Title and transcript opening of a reel note, matched by its shortcode."""
    hits = list(notes.glob(f"*-{code}.md")) if code and re.fullmatch(r"[A-Za-z0-9_-]+", code) else []
    if not hits:
        return None
    text = hits[0].read_text(encoding="utf-8", errors="replace")
    title = re.search(r"^# (.+)$", text, re.M)
    tr = re.search(r"^## Transcript\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    words = (tr.group(1).split() if tr else [])
    if len(words) < 8:   # a silent meme: its hook is the text on the screen, not the stray lyrics
        words = on_screen(text).split()
    if len(words) < 4:
        return None
    return {"title": title.group(1).strip() if title else "", "opening": " ".join(words[:OPENING_WORDS])}


def split(views: dict[str, int]) -> tuple[float, list[tuple[str, int, float]], list[tuple[str, int, float]]]:
    """(median, winners, weak ones) for one creator, each row (code, views, x median)."""
    vals = [v for v in views.values() if v and v > 0]
    if len(vals) < MIN_REELS:
        return 0, [], []
    mid = statistics.median(vals)
    rows = sorted(((c, v, v / mid) for c, v in views.items() if v and v > 0), key=lambda r: -r[2])
    return mid, [r for r in rows if r[2] >= TOP], [r for r in rows if r[2] <= BOTTOM]


def gather(creators: list[str], state: Path = STATE, notes: Path = NOTES, log=print) -> tuple[list, list]:
    try:
        st = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    views = st.get("views", {})
    top, weak = [], []
    seen: set[str] = set()
    # topic searches (`reel.py search "<topic>"`): breakouts across every phrasing of the topic
    for topic, found in (st.get("niche") or {}).items():
        got = 0
        for h in (found.get("hits") or [])[:12]:
            if h.get("code") in seen or not (n := note_for(str(h.get("code")), notes)):
                continue
            seen.add(h["code"])
            top.append({"creator": h.get("owner", ""), "code": h["code"], "views": int(h.get("plays", 0)),
                        "x": float(h.get("x", 0)), **n, "url": f"https://www.instagram.com/reel/{h['code']}/"})
            got += 1
        log(f"  search {topic!r} ({found.get('date')}): {len(found.get('hits') or [])} breakouts, {got} transcribed")
    for u in creators:
        mid, wins, lows = split(views.get(u, {}))
        if not mid:
            log(f"  @{u}: not enough view data (run: python reel.py breakouts {u})")
            continue
        got = 0
        for bucket, rows in ((top, wins), (weak, lows[::-1])):
            for code, v, x in rows[:8]:
                if code not in seen and (n := note_for(code, notes)):
                    seen.add(code)
                    bucket.append({"creator": u, "code": code, "views": v, "x": round(x, 1), **n,
                                   "url": f"https://www.instagram.com/reel/{code}/"})
                    got += 1
        log(f"  @{u}: median {mid:,.0f} views, {len(wins)} at {TOP}x+, {len(lows)} at {BOTTOM}x or less;"
            f" {got} have transcripts")
    best: dict[str, dict] = {}   # the same line posted twice is one lesson: keep its best run
    for r in sorted(top, key=lambda r: -r["x"]):
        best.setdefault(_norm(r["opening"]), r)
    return list(best.values())[:20], weak[:10]


PROMPT = """Short-form reels from creators in one niche (AI agents, automation, voice AI, building tools).
"x" = views divided by THAT creator's own median, so it measures what beat their usual, not account size.

WINNERS (3x+ their median):
{top}

WEAK ONES (same creators, 0.6x or less):
{weak}

Name what the winners do that the weak ones don't, so another creator in this niche can use the SHAPE.
Reply JSON:
{{"patterns": [{{"name": "<2-4 words>", "what": "<one concrete sentence: the move>", "seen_in": [<W numbers>]}}],
   // 4-7 patterns, each seen in 2+ winners, strongest first
  "hooks": [{{"n": <W number>, "hook": "<its FIRST SENTENCE copied EXACTLY from the opening above>",
             "shape": "<why it stops the scroll>"}}],   // best 6 winners
  "avoid": ["<what the weak ones do>"]}}   // 2-4, each seen in the weak ones"""


def learn(top: list[dict], weak: list[dict]) -> dict:
    from vtuber import hookhunt, groq_pool  # noqa: PLC0415
    fmt = lambda rows, p: "\n".join(  # noqa: E731
        f"{p}{i}. {r['x']}x (@{r['creator']}, {r['views']:,} views) | {r['title']} | opening: {r['opening']}"
        for i, r in enumerate(rows, 1))
    d = hookhunt._json(groq_pool.SMART, PROMPT.format(top=fmt(top, "W"), weak=fmt(weak, "L") or "(none)"),
                       max_tokens=2200)
    if not isinstance(d.get("patterns"), list) or not d["patterns"]:
        raise RuntimeError("Groq returned no patterns")
    return d


def real_hooks(d: dict, top: list[dict]) -> list[dict]:
    """Keep a hook only if it appears word for word in that winner's transcript."""
    out = []
    for h in d.get("hooks") or []:
        try:
            src = top[int(h.get("n")) - 1]
        except (TypeError, ValueError, IndexError):
            continue
        hook = str(h.get("hook") or "").strip()
        if len(hook.split()) >= 3 and _norm(hook) in _norm(src["opening"]):
            out.append({"hook": hook, "shape": str(h.get("shape") or ""), "x": src["x"],
                        "views": src["views"], "creator": src["creator"], "url": src["url"]})
    return out


def build(creators: list[str], log=print) -> dict:
    top, weak = gather(creators, log=log)
    if len(top) < 4:
        raise RuntimeError(f"only {len(top)} winners with transcripts; need 4+. Run reel.py breakouts "
                           "on more creators, then `python reel.py one <url>` for winners without notes.")
    d = learn(top, weak)
    dropped = len(d.get("hooks") or [])
    d["hooks"] = real_hooks(d, top)
    log(f"  {len(d['hooks'])} of {dropped} hooks are verbatim in a transcript (the rest dropped)")
    d.update(date=dt.date.today().isoformat(), creators=creators,
             sources=[{k: r[k] for k in ("url", "title", "views", "x", "creator")} for r in top])
    return d


def load(today: dt.date | None = None, path: Path = OUT) -> dict | None:
    """The saved playbook, or None when missing, unreadable or older than FRESH_DAYS."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        age = ((today or dt.date.today()) - dt.date.fromisoformat(d["date"])).days
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return d if 0 <= age <= FRESH_DAYS and d.get("patterns") else None


def brief(d: dict | None) -> str:
    """The playbook as a prompt block for hookwriter ('' when there is none)."""
    if not d:
        return ""
    lines = [f"What this niche's best reels do (beat their creator's usual views by 3x+; measured {d['date']}). "
             "Use the SHAPES. Never reuse their words, and FACTS still decide every claim:"]
    lines += [f"- {p.get('name')}: {p.get('what')}" for p in d["patterns"][:7]]
    if d.get("hooks"):
        lines.append("Real winning hooks, for their structure only:")
        lines += [f"- \"{h['hook']}\" ({h['x']}x their median): {h['shape']}" for h in d["hooks"][:5]]
    if d.get("avoid"):
        lines.append("What their weak reels do (avoid): " + "; ".join(map(str, d["avoid"][:4])))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("creators", nargs="*", default=CREATORS)
    a = ap.parse_args()
    d = build(a.creators)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved {OUT.relative_to(ROOT)}\n\n" + brief(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
