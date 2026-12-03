"""hookhunt.py -- find a FRESH, REAL, RELEVANT trending clip to stitch (@robertmckeaveney shape).

The 2026-12-03 test failed three ways: the clip was AI-generated (AI voice, AI
office), it wasn't a moment anyone recognises, and its line had nothing to do
with what the avatar said. So a clip only passes if ALL of these hold:

  1. viral        >= MIN_VIEWS views, a Short (<= MAX_DUR s)
  2. unused       its id is not in scripts/stitch-used.jsonl (fresh every time)
  3. clean cut    its opening ends a full sentence inside 1.5-6 s (no "...or speak")
  4. real         vision check on frames: a real person filmed on camera; no AI
                  avatar, AI voiceover slideshow, stock-footage ad or text-only video
  5. a claim      Groq: the opening is a clear, debatable claim (score >= 7)
  6. on topic     ... that YOUR topic directly answers

Search runs locally (YouTube blocks GitHub's runners); hookwriter --hunt then
writes the twist against that exact claim and ships the clip to CI.

    python -m vtuber.hookhunt "AI receptionists are overpriced" --print
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from vtuber import stitch

ROOT = Path(__file__).resolve().parents[1]
USED = ROOT / "scripts" / "stitch-used.jsonl"
MIN_VIEWS = 150_000
MAX_DUR = 240   # only the opening is used
MIN_SCORE = 8
VISION = ("qwen/qwen3.8-27b",)
ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _json(tier, prompt: str, max_tokens: int = 500, content=None) -> dict:
    from vtuber import groq_pool  # noqa: PLC0415
    msg = {"role": "user", "content": content if content is not None else prompt}
    kw = {} if content is not None else {"response_format": {"type": "json_object"}}
    r = groq_pool.chat(tier, messages=[msg], max_tokens=max_tokens, require_content=True, **kw)
    txt = r.choices[0].message.content or ""
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        return json.loads(m.group(0) if m else txt)
    except (ValueError, AttributeError):
        return {}


def queries_for(topic: str) -> list[str]:
    """6 YouTube searches that surface famous, recognisable moments (a known person's known claim) that
    this topic answers. Robert's stitches work because viewers RECOGNISE the clip."""
    from vtuber import groq_pool  # noqa: PLC0415
    d = _json(groq_pool.SMART, (
        "I make short reels that STITCH a viral clip: a famous real person states a popular claim on camera, "
        "then I answer it.\n"
        f"My point: {topic}\n"
        "List 6 YouTube searches (3-6 words) for well-known moments where a NAMED famous person (tech CEO, "
        "investor, big podcaster or creator, e.g. Sam Altman, Jensen Huang, Alex Hormozi, Elon Musk, "
        "Satya Nadella, Mark Zuckerberg) says something my point answers or contradicts. Keep each query "
        "SHORT and broad: the name plus 2-3 key words (e.g. 'Sam Altman AI jobs'), never a full invented "
        "quote; vary the people.\n"
        'Reply JSON: {"queries": ["...", "...", "...", "...", "...", "..."]}'))
    qs = [q for q in d.get("queries", []) if isinstance(q, str) and 2 <= len(q) <= 70]
    return [re.sub(r"[^\w $'+.-]", "", q).strip() for q in qs][:6] or [topic[:60]]


# YouTube results filters (yt-dlp can't read the Shorts shelf, so: short videos sorted by views)
RECENT = "CAMSBAgEGAE%3D"    # this month, under 4 min, by views: what is trending now
ALLTIME = "CAMSAhgB"         # under 4 min, by views: the classics everyone has seen
RECENT_BOOST = 3             # a this-month clip beats an all-time one with up to 3x its views


def search(queries: list[str], per: int = 12) -> list[dict]:
    from urllib.parse import quote_plus  # noqa: PLC0415
    exe = shutil.which("yt-dlp")
    cmd = [exe] if exe else [sys.executable, "-m", "yt_dlp"]
    seen, out = set(), []
    for q in queries:
        for sp, boost in ((RECENT, RECENT_BOOST), (ALLTIME, 1)):
            url = f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp={sp}"
            r = subprocess.run(cmd + [url, "--flat-playlist", "-J", "--no-warnings", "--playlist-end", str(per)],
                               capture_output=True, text=True, timeout=120)
            entries = []
            if r.returncode == 0:
                try:
                    entries = json.loads(r.stdout).get("entries") or []
                except ValueError:
                    pass
            else:
                print(f"    search failed ({q!r}): {r.stderr.strip()[-160:]}", file=sys.stderr)
            for e in entries:
                vid, views, dur = e.get("id") or "", e.get("view_count") or 0, e.get("duration") or 0
                if not ID.match(vid) or vid in seen or views < MIN_VIEWS or not 0 < dur <= MAX_DUR:
                    continue
                seen.add(vid)
                out.append({"id": vid, "title": e.get("title") or "", "views": int(views), "rank": views * boost,
                            "channel": e.get("channel") or e.get("uploader") or "",
                            "url": f"https://www.youtube.com/watch?v={vid}"})
    return sorted(out, key=lambda c: -c["rank"])


def used() -> set[str]:
    if not USED.exists():
        return set()
    ids = set()
    for line in USED.read_text(encoding="utf-8").splitlines():
        try:
            ids.add(json.loads(line)["id"])
        except (ValueError, KeyError, TypeError):
            continue
    return ids


def used_hooks(n: int = 20) -> list[str]:
    if not USED.exists():
        return []
    out = []
    for line in USED.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line).get("hook", ""))
        except ValueError:
            continue
    return [h for h in out if h]


def mark_used(c: dict, hook: str) -> None:
    USED.parent.mkdir(parents=True, exist_ok=True)
    with USED.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": c["id"], "date": dt.date.today().isoformat(), "claim": c.get("claim", ""),
                             "hook": hook}, ensure_ascii=False) + "\n")


HORIZON = 45.0        # seconds of each clip searched for the claim
MAX_LINE = 7.0        # a stitched line longer than this stops being a hook


def candidate_lines(segments: list[dict], horizon: float = HORIZON) -> list[tuple[float, float, str]]:
    """Whole sentences (and 2-sentence pairs) of 1.5-7 s inside the first `horizon` s: the windows we
    may cut. A window always starts and ends on a sentence boundary, so nothing reads mid-thought."""
    sents = []
    for s in segments:
        a, b, t = float(s.get("start", 0)), float(s.get("end", 0)), str(s.get("text", "")).strip()
        if t and b <= horizon:
            sents.append((a, b, t))
    out = []
    for i, (a, b, t) in enumerate(sents):
        for j in (i, i + 1):
            if j >= len(sents):
                break
            end, text = sents[j][1], " ".join(x[2] for x in sents[i:j + 1])
            if stitch.MIN_S <= end - a <= MAX_LINE and text.endswith((".", "!", "?")):
                out.append((round(max(0.0, a - 0.1), 2), round(end + 0.15, 2), text))
    return out


def _frames(clip: Path, start: float, end: float, work: Path) -> list[Path]:
    out = []
    for i, t in enumerate((start + 0.3, (start + end) / 2, max(start + 0.4, end - 0.4))):
        p = work / f"f{i}.jpg"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(clip), "-frames:v", "1",
                            "-vf", "scale=480:-2", str(p)], capture_output=True)
        if r.returncode == 0 and p.exists():
            out.append(p)
    return out


def is_real(frames: list[Path], says: str) -> tuple[bool, str]:
    content = [{"type": "text", "text": (
        "Frames from the first seconds of a short video. Its audio says: \"" + says[:300] + "\"\n"
        "Is this a REAL person filmed on a camera talking (podcast, interview, vlog, stage, news, street)? "
        "Reject: AI-generated people or scenes, AI avatars, stock-footage ads with voiceover, slideshows, "
        "text-only or screen-recording videos, cartoons, music videos, costumed skits or parody. "
        'Reply JSON only: {"real_person": true|false, "ai_generated": true|false, "reason": "short"}')}]
    for p in frames:
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()}})
    d = _json(VISION, "", 200, content=content)
    ok = bool(d.get("real_person")) and not bool(d.get("ai_generated", True))
    return ok, str(d.get("reason", ""))[:120]


def judge_claim(lines: list[str], topic: str, speaker: str = "") -> dict:
    """Pick the line that works best as the stitched setup. {'best': index, 'score': 1-10, 'claim': ...}"""
    from vtuber import groq_pool  # noqa: PLC0415
    numbered = "\n".join(f"{i}: {t}" for i, t in enumerate(lines))
    d = _json(groq_pool.SMART, (
        f"Lines from a viral clip{(' of ' + speaker) if speaker else ''}:\n{numbered}\n\nMy reel's point: {topic}\n"
        "I play ONE line, then answer it. Pick the line that works best: a clear, confident, debatable claim "
        "that makes sense on its own (no greeting, no 'he/it/this' that needs context, not mid-thought), which "
        "my point DIRECTLY answers or contradicts. It must be someone sincerely stating a view (interview, "
        "podcast, talk, news): song lyrics, rap, skits, parody or acting score 1. Score 1-10; unrelated = 1.\n"
        "Also name who is speaking if the title/channel makes it clear (e.g. 'Jeff Bezos'), else ''.\n"
        'Reply JSON: {"best": <line number>, "score": 1-10, "claim": "the claim in <= 12 words", '
        '"speaker": "name or empty", "reason": "short"}'))
    try:
        d["score"], d["best"] = int(d.get("score", 0)), int(d.get("best", -1))
    except (TypeError, ValueError):
        d["score"], d["best"] = 0, -1
    if not 0 <= d["best"] < len(lines):
        d["score"] = 0
    return d


def prefilter(cands: list[dict], topic: str, keep: int = 10) -> list[dict]:
    """One cheap Groq call on titles, before any download: keep sincere, on-topic speech (interviews,
    podcasts, talks, news) and drop music, parody, skits and off-topic mega-hits that views alone favour."""
    from vtuber import groq_pool  # noqa: PLC0415
    if not cands:
        return []
    numbered = "\n".join(f"{i}: {c['title'][:90]} (channel: {c['channel'][:30]})" for i, c in enumerate(cands[:40]))
    d = _json(groq_pool.SMART, (
        f"My reel's point: {topic}\nVideos:\n{numbered}\n\nWhich videos most likely show a real, well-known person "
        "SINCERELY stating a view my point answers (interview, podcast, keynote, news)? Exclude music, rap, "
        "parody, skits, compilations, reaction channels and anything off-topic. Best first, max "
        f"{keep}.\nReply JSON: {{\"keep\": [indices]}}"))
    idx = [i for i in d.get("keep", []) if isinstance(i, int) and 0 <= i < min(len(cands), 40)]
    return [cands[i] for i in dict.fromkeys(idx)][:keep]


def hunt(topic: str, work: Path, max_checks: int = 10, log=print) -> dict:
    from vtuber import performance  # noqa: PLC0415
    qs = queries_for(topic)
    log(f"searching: {qs}")
    taken = used()
    cands = [c for c in search(qs) if c["id"] not in taken]
    log(f"{len(cands)} unused viral clips")
    cands = prefilter(cands, topic, keep=max_checks)
    log(f"{len(cands)} look like sincere, on-topic speech: " + ", ".join(c["title"][:30] for c in cands[:5]))
    for c in cands:
        tag = f"  {c['id']} {c['views']:>11,} {c['title'][:50]!r}"
        d = work / c["id"]
        d.mkdir(parents=True, exist_ok=True)
        try:
            clip = stitch.fetch(c["url"], d, seconds=HORIZON + 2)
            dur, has_audio = stitch._probe(clip)
            if not has_audio:
                log(f"{tag}: no audio"); continue
            segs = performance.transcribe(str(stitch._audio_only(clip, HORIZON, d / "a.wav")))
        except Exception as e:  # noqa: BLE001 -- one bad clip never ends the hunt
            log(f"{tag}: skip ({str(e)[:80]})"); continue
        lines = candidate_lines(segs)
        if not lines:
            log(f"{tag}: no clean 1.5-7 s sentence in the first {HORIZON:g} s"); continue
        j = judge_claim([t for _, _, t in lines], topic, f"{c.get('title', '')} (channel: {c.get('channel', '')})")
        if j["score"] < MIN_SCORE:
            log(f"{tag}: best claim {j['score']}/10 ({j.get('claim', '')[:60]!r})"); continue
        start, end, says = lines[j["best"]]
        real, why = is_real(_frames(clip, start, end, d), says)
        if not real:
            log(f"{tag}: not real footage ({why})"); continue
        log(f"{tag}: PASS {j['score']}/10 [{start:.1f}-{end:.1f}s] {says!r}")
        return {**c, "clip": str(clip), "start": start, "cut": round(end - start, 2), "end": end, "says": says,
                "claim": j.get("claim", says), "score": j["score"],
                "speaker": stitch.clean_label(str(j.get("speaker") or ""))}
    raise RuntimeError("no clip passed (viral + unused + clean claim + real + on topic); try a sharper topic")


def main() -> int:
    import argparse  # noqa: PLC0415
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("topic", help="the point your reel makes (what the twist says)")
    a = ap.parse_args()
    work = ROOT / "output" / ".hunt"
    work.mkdir(parents=True, exist_ok=True)
    c = hunt(a.topic, work)
    print(json.dumps({k: c[k] for k in ("url", "channel", "views", "cut", "says", "claim", "score")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
