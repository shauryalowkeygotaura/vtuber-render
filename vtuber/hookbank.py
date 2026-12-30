"""hookbank.py -- a bank of hook clips, stocked while the Tapline credits last (they expire 2027-01-30).

YouTube refuses GitHub's runners. Tapline lists TikToks with their views, the creator's own "others may stitch
this" switch, AI and paid-ad labels, captions and the video link. The link dies within hours, so the clip itself
is saved. Two halves, both on GitHub:

  --stock   (daily, in the PRIVATE repo vtuber-render-memes) sweep hashtags and channels, a page deeper every day;
            read the captions; keep only videos with a line that stops a scroller; cut that line out and save it
  --pick    (daily, in the render job) weigh every saved line against every waiting topic, take the best pair.
            Needs no Tapline, so it goes on working after the credits are gone.

Trend jacking (2026-12-30): a clip is worth taking when people already passed it on, not when it is about AI. So next to
the talkers there is a second lane, "spark": everyday moments ranked by shares per view and by how many videos reuse
their sound. The clip sets up an expectation, one written line (the turn) breaks it, and the reel answers.

The shelf: hooks/index.json (one line per clip), hooks/<id>.mp4, hooks/state.json (how far each sweep got).

    python -m vtuber.hookbank --stock hooks --credits 2900 --clips 40
    python -m vtuber.hookbank --pick /tmp/memes/hooks --out work

--stock needs TAPLINE_API_KEY; both need the Groq keys.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vtuber import hookhunt, stitch

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "scripts" / "topics"
TURNS = ROOT / "scripts" / "turns.json"      # [{clip, topic, turn}] written by Claude: always before the machine's own
LINES = ROOT / "scripts" / "clips.json"      # what the saved clips say, so the nightly job can write turns for them
API = "https://api.tapline.sh"
TAGS = tuple("""artificialintelligence ai chatgpt openai samaltman elonmusk jensenhuang geoffreyhinton aijobs futureofwork
aivoice deepfake callcenter customerservice aiagents technews robots podcast agi machinelearning tech technology innovation
startup entrepreneur business coding programmer softwareengineer developer billgates markzuckerberg jeffbezos stevejobs
nvidia google gemini claudeai anthropic aitools automation jobs careeradvice money productivity future robotics humanoid
scamalert scamcalls voicecloning phonecall siri alexa gaming roblox gamedev aivideo sora hollywood language hindi
bilingual accent communication negotiation sales smallbusiness psychology listening interruptions education""".split())
CHANNELS = tuple("""steven theeconomist businessinsider cnbc bloomberg wsj bbcnews 60minutes ted wired cnn nbcnews abcnews
cbsnews forbes fortune fastcompany nytimes washingtonpost guardian dwnews skynews time garyvee 
lexfridman joerogan hubermanlab neildegrassetyson billnye mkbhd""".split())
# Moments anybody knows from their own life: what gets sent to a friend.
# Where people talk to a camera themselves: "relatable" and "funny" were reposted TV scenes (trial 2026-12-30).
SPARK = tuple("""streetinterview interview publicinterview askingstrangers comedyskit skit skits standupcomedy crowdwork
marriedlife husbandwife couplecomedy datingstories momlife dadsoftiktok grandma indianparents retailproblems serverlife
customerserviceproblems callcenterlife corporatelife corporatehumor officehumor coworkers rant storytime
originalsound""".split())
SENT = 0.02                   # shares per view that make an everyday clip worth hearing: 2 in 100 viewers sent it on
REUSED = 1000                 # videos on one sound: a trend. Then its original is taken, not a copy
MIN_VIEWS = 150_000
MIN_SCORE, MIN_LOOK = 8, 6
LANDS = 8                     # below this the turn is dropped and the clip must fit the topic by itself
PER_CREATOR = 8              # of one creator on the shelf: variety
LISTEN = 90.0                 # seconds of each video transcribed
MAX_BYTES = 80 << 20
VID = re.compile(r"^\d{15,22}$")
HANDLE = re.compile(r"^[A-Za-z0-9._]{2,30}$")
HOST = re.compile(r"^https://[a-z0-9-]+(\.[a-z0-9-]+)*\.(tiktokcdn(-[a-z]+)?\.com|tiktokv\.(com|eu|us))/", re.I)
# A reel that sells must never open on someone's worst day.
GRIEF = re.compile(r"suicid|murder|victim|\bdeath|\bdied\b|\bdead\b|kill|funeral|abus|assault|\bwars?\b|shooting|\bshot\b|terroris|genocide|"
                   r"\brap(e|ed|ist)\b|kidnap|abduct|traffick|drug|cartel|stab|\bgun|weapon|cancer|tumou?r|hospital|overdose|prison|"
                   r"\bsex|porn|nude|naked|have my way|trump|biden|kamala|obama|israel|gaza|palestin|ukrain|russia|\biran|immigra|abortion|militar", re.I)
# The sentences worth reading: AI, machines, voices, calls, code, work. Views alone picked "guess my job" shows.
ABOUT = re.compile(r"\bA\.?I\b|artificial intelligence|chat ?gpt|\bgpt|openai|\brobot|\bbots?\b|algorithm|deep ?fake|automat|"
                   r"\bagents?\b|phone calls?|on the phone|call cent|customer service|scam|voice|siri|alexa|computer|software|programm|"
                   r"\bcod(e|ing|er)|engineer|technolog|machine|silicon valley|start ?up|replace (you|us|jobs|people|workers)|"
                   r"interrupt|hesitat|accent|\bhindi\b|roblox|video games?", re.I)
VAGUE = re.compile(r"(and |but |so )?((it|he|she|they|him|her|his|its|these|those|yeah|the best part|shout ?out|somebody requested|the next one)\b"
                   r"|(number|step) \w+,)", re.I)      # "It gives him the code", "Number two, ...": the middle of something
PENDING = 800                 # good videos kept for a later day


spent = 0                     # credits charged in this run, as the API reports them


def call(path: str, **q) -> dict:
    """One Tapline request. Raises with the API's own message; the key is never shown."""
    key = os.environ.get("TAPLINE_API_KEY", "")
    if not key:
        raise SystemExit("TAPLINE_API_KEY is not set (Doppler portfolio/dev, or the GitHub repo's secrets)")
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(q)}", headers={"X-API-Key": key, "User-Agent": "clip-search/1.0"})
    global spent
    for wait in (5, 20, 0):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                spent += int(r.headers.get("x-credits-charged") or 1)
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 403):
                raise SystemExit(f"tapline {e.code}: key refused or out of credits: {e.read()[:160]!r}")
            err = f"{e.code} {e.read()[:120]!r}"
            if e.code < 500 and e.code != 429:
                break
        except (OSError, ValueError) as e:
            err = repr(e)[:120]
        time.sleep(wait)
    raise RuntimeError(f"tapline {path}: {err}")


def video_url(v: dict) -> str:
    """Its sharpest unwatermarked file on TikTok's own servers."""
    m = v.get("media") or {}
    files = [m.get("download_no_watermark") or {}, *(m.get("playback_variants") or [])]
    size = lambda f: int((re.search(r"_(\d{3,4})p", f.get("url_key") or "") or [0, 0])[1])  # noqa: E731
    for f in sorted(files, key=size, reverse=True):
        for u in f.get("url_list") or []:
            if HOST.match(u):
                return u
    return ""


def captions_url(v: dict) -> str:
    for c in (v.get("media") or {}).get("captions") or []:
        if c.get("language_code") == "en" and c.get("format") == "webvtt" and HOST.match(c.get("url") or ""):
            return c["url"]
    return ""


def to_clip(v: dict) -> dict | None:
    """A TikTok as a bank entry, or None if it may not or should not open one of our reels."""
    may, labels, who = v.get("restrictions") or {}, v.get("ai_labels") or {}, (v.get("author") or {}).get("unique_id") or ""
    views, text = int((v.get("statistics") or {}).get("play_count") or 0), str(v.get("description") or "")
    secs = int((v.get("media") or {}).get("duration_ms") or 0) / 1000
    if not (VID.match(str(v.get("aweme_id"))) and HANDLE.match(who) and views >= MIN_VIEWS and 5 <= secs <= 900):
        return None
    if not may.get("allow_stitch") or may.get("is_private") or labels.get("is_ai_generated"):
        return None
    if v.get("is_paid_partnership") or v.get("is_paid_content") or GRIEF.search(text):
        return None
    if ((v.get("media") or {}).get("original_language") or v.get("description_language") or "en") not in ("en", "un"):
        return None
    return {"by": who, "text": text[:200], "views": views, "secs": round(secs),
            "url": f"https://www.tiktok.com/@{who}/video/{v['aweme_id']}", "src": video_url(v), "cc": captions_url(v),
            "sent": sent(v), "made": int(v.get("create_time") or 0), "sound": sound(v)}


def sent(v: dict) -> float:
    """Shares and reposts per view."""
    s = v.get("statistics") or {}
    return round((int(s.get("share_count") or 0) + int(s.get("repost_count") or 0)) / max(1, int(s.get("play_count") or 0)), 4)


def sound(v: dict) -> dict:
    """{id, of, src}: the spoken sound under it, who made it and in which video. {} for released songs."""
    m = v.get("added_sound") or v.get("music") or {}
    of, src = str((m.get("owner") or {}).get("unique_id") or ""), str(m.get("extracted_from_aweme_id") or "")
    if m.get("external_songs") or not (VID.match(str(m.get("id"))) and VID.match(src) and HANDLE.match(of)):
        return {}
    return {"id": str(m["id"]), "of": of, "src": src}


def spark(c: dict) -> bool:
    return c.get("sent", 0) >= SENT and c["secs"] <= 90


def heat(c: dict) -> float:
    """How proven it is: passed on, reused, seen, and still young."""
    old = (time.time() - c["made"]) / 86400 if c.get("made") else 999
    return (math.log10(max(1, c["views"])) + min(5, c.get("sent", 0) * 60) + math.log10(max(1, c.get("reused", 0)))
            + (1.5 if old < 30 else 0.5 if old < 120 else 0))


def prove(pending: dict, seen: dict, n: int, log=print) -> None:
    """Ask how many videos reuse the sound of the n hottest everyday clips. A copy of a trend is swapped for its original."""
    ids = sorted((k for k, c in pending.items() if c.get("lane") == "spark" and "reused" not in c), key=lambda k: -heat(pending[k]))[:n]

    def one(k: str) -> tuple[str, str, dict | None]:
        c, s = pending[k], pending[k].get("sound") or {}
        c["reused"] = 0
        if not s:
            return k, k, c
        try:
            found = re.search(r'"video_count": (\d+)', json.dumps(call("/v1/tiktok/song", clipId=s["id"])))
            c["reused"] = int(found[1]) if found else 0
            if c["reused"] < REUSED or s["src"] == k:
                return k, k, c
            d = call("/v1/tiktok/video", url=f"https://www.tiktok.com/@{s['of']}/video/{s['src']}")
            first = to_clip(d.get("video") or d)
            return k, s["src"], first and {**first, "said": words(first)[:420] if first["cc"] else "", "lane": "spark", "reused": c["reused"]}
        except RuntimeError as e:
            log(f"  sound of @{c['by']}: {str(e)[:90]}")
            return k, k, c
    with ThreadPoolExecutor(max_workers=4) as ex:
        for k, new, c in ex.map(one, ids):
            if new == k:
                continue
            del pending[k]                       # its maker does not allow stitches, or it was looked at before: the copy goes too
            seen[k] = time.strftime("%Y-%m-%d")
            if c and new not in seen:
                pending[new] = c
    log(f"asked about {len(ids)} sounds, {sum(c.get('reused', 0) >= REUSED for c in pending.values())} waiting clips carry a trend")


def ask(prompt: str) -> dict:
    """Groq's JSON answer, {} when it keeps failing: an empty reply (it thinks past its budget) must not end the hunt."""
    from vtuber import groq_pool  # noqa: PLC0415
    for room in (3000, 5000):
        try:
            if d := hookhunt._json(groq_pool.SMART, prompt, room):
                return d
        except Exception as e:  # noqa: BLE001
            print(f"  groq: {str(e)[:110]}", file=sys.stderr)
    return {}


def download(c: dict, out: Path) -> Path:
    """The video file. Its link lives a few hours, so an old one is asked for again."""
    for fresh in (False, True):
        if fresh:
            d = call("/v1/tiktok/video", url=c["url"])
            c["src"] = video_url(d.get("video") or d)
        if not HOST.match(c.get("src") or ""):
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(c["src"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                data = r.read(MAX_BYTES + 1)
            if 50_000 < len(data) <= MAX_BYTES:
                out.write_bytes(data)
                return out
        except OSError:
            continue
    raise RuntimeError("no working video link")


def sentences(words: list[tuple[str, float, float]]) -> list[dict]:
    """Whole sentences with the exact times of their first and last word (Whisper's segments only allow a guess)."""
    out, now = [], []
    for i, (w, a, b) in enumerate(words):
        now.append((w.strip(), a, min(b, words[i + 1][1]) if i + 1 < len(words) else b))
        if re.search(r"[.?!][\"')]*$", w.strip()) and not w.strip().endswith("..."):
            out.append({"start": now[0][1], "end": max(now[-1][2], now[-1][1] + 0.15), "text": " ".join(x[0] for x in now)})
            now = []
    return out


def hear(sound: Path) -> list[dict]:
    from vtuber import groq_pool  # noqa: PLC0415
    r = groq_pool.get_client().audio.transcriptions.create(
        file=(sound.name, sound.read_bytes()), model="whisper-large-v3-turbo", response_format="verbose_json",
        timestamp_granularities=["word"])
    g = lambda w, k: w[k] if isinstance(w, dict) else getattr(w, k)  # noqa: E731
    return sentences([(g(w, "word"), float(g(w, "start")), float(g(w, "end"))) for w in getattr(r, "words", None) or []])


def listen(k: str, c: dict, work: Path) -> list[list]:
    d = work / k
    d.mkdir(parents=True, exist_ok=True)
    clip = download(c, d / "full.mp4")
    if not stitch._probe(clip)[1]:
        return []
    lines = hookhunt.candidate_lines(hear(stitch._audio_only(clip, LISTEN, d / "a.wav")), horizon=LISTEN)
    return [[s, e, t] for s, e, t in lines if hookhunt.is_english(t) and len(t.split()) >= 5 and not GRIEF.search(t) and not VAGUE.match(t)]


def sweep(state: dict, credits: int, minutes: float, log=print) -> dict[str, dict]:
    """Next page of every source, over and over, until the day's credits or minutes are used. New usable videos by id."""
    at, stop, found, listed = state.setdefault("at", {}), time.time() + minutes * 60, {}, 0
    seen = state.setdefault("seen", {})
    sources = [("tag", t) for t in SPARK + TAGS] + [("who", h) for h in CHANNELS]

    def one(src: tuple) -> list[dict]:
        kind, name = src
        key = f"{kind}:{name}"
        cur = at.get(key, 0)
        q = {"hashtag": name} if kind == "tag" else {"handle": name, "sort_by": "popular"}
        if cur:
            q["cursor"] = cur
        try:
            d = call("/v1/tiktok/search/hashtag" if kind == "tag" else "/v1/tiktok/profile/videos", **q)
        except RuntimeError as e:
            log(f"  {key}: {e}")
            at[key] = 0
            state.setdefault("dead", {})[key] = state.get("dead", {}).get(key, 0) + 1
            return []
        nxt = d.get("cursor") or (d.get("pagination") or {}).get("next_cursor")
        at[key] = nxt if nxt and d.get("has_more", True) else 0       # the end: start over, new videos come in on top
        return d.get("videos") or []

    while spent < credits and time.time() < stop:
        live = [x for x in sources if state.get("dead", {}).get(":".join(x), 0) < 5][:max(0, credits - spent)]
        if not live:
            break
        with ThreadPoolExecutor(max_workers=16) as ex:      # an answer takes 4-11 s, so this is 2-3 a second (5 allowed)
            for videos in ex.map(lambda x: one(x) if time.time() < stop else [], live):
                listed += len(videos)
                for v in videos:
                    if (c := to_clip(v)) and (c["cc"] or spark(c)) and str(v["aweme_id"]) not in seen:
                        found[str(v["aweme_id"])] = c
    log(f"{listed} videos listed for {spent} credits, {len(found)} new ones we may stitch")
    return found


def words(c: dict) -> str:
    """What is said, from TikTok's own captions: free, so thousands can be read."""
    try:
        with urllib.request.urlopen(urllib.request.Request(c["cc"], headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            vtt = r.read(400_000).decode("utf-8", "replace")
    except OSError:
        return ""
    rows = [x.strip() for x in vtt.splitlines() if x.strip() and "-->" not in x and not x.startswith("WEBVTT") and not x.strip().isdigit()]
    return " ".join(rows)[:6000]


def on_subject(said: str) -> str:
    """Only its sentences about our subjects, joined; '' when there are none or the video is about somebody's misery."""
    if len(GRIEF.findall(said)) >= 2:
        return ""
    hits = [x.strip() for x in re.split(r"(?<=[.?!])\s+", said) if ABOUT.search(x) and not GRIEF.search(x) and 5 <= len(x.split()) <= 40]
    return " | ".join(dict.fromkeys(hits))[:420]


def shortlist(found: dict, pending: dict, stop: float, log=print) -> None:
    """Read the captions of every new video (free) and add the on-subject ones to the waiting list, best PENDING kept."""
    def one(k: str) -> tuple[str, str]:
        return k, words(found[k]) if found[k]["cc"] and time.time() < stop else ""
    keep = ("by", "text", "views", "secs", "url", "src", "sent", "made", "sound")
    with ThreadPoolExecutor(max_workers=12) as ex:
        for k, said in ex.map(one, sorted(found, key=lambda k: -found[k]["views"])):
            if spark(found[k]):
                if not GRIEF.search(said):
                    pending[k] = {x: found[k][x] for x in keep} | {"said": said[:420], "lane": "spark"}
            elif hit := on_subject(said):
                pending[k] = {x: found[k][x] for x in keep} | {"said": hit}
    for lane, rank in (("spark", heat), (None, worth)):
        for k in sorted((k for k, c in pending.items() if c.get("lane") == lane), key=lambda k: -rank(pending[k]))[PENDING // 2:]:
            del pending[k]
    log(f"{len(pending)} videos waiting, {sum(c.get('lane') == 'spark' for c in pending.values())} of them everyday moments")


def worth(c: dict) -> float:
    """Views matter, but ten times the views is worth no more than one more sentence on our subject."""
    return math.log10(c["views"]) + min(5, len(ABOUT.findall(c["said"] + " " + c["text"])))


SPARK_READ = (
    "\n\nI open short reels with ONE line a real person says, let the viewer expect something, then turn it into something nobody saw "
    "coming. Score each video 1-10 on whether an ADULT in it says a line that works alone: clear in one second, a feeling everyone "
    "knows (ignored, cut off, caught, panicking, fed up, proud, tricked, waiting forever), the kind of line friends repeat to each "
    "other. 9-10 = you would quote it tomorrow; 5 = flat; 1-3 = song lyrics, a film or TV scene, tutorial, product, politics, "
    "religion, sex, insults, tragedy, a child talking, or only funny with the picture.\n"
    'Reply JSON: {"scores": [{"video": <number>, "score": 1-10}]}')


def promising(pending: dict, n: int, log=print, rank=None, how: str = "") -> list[str]:
    """Of the n best waiting videos, those with a line worth stitching, strongest first."""
    rank = rank or worth
    ids = sorted(pending, key=lambda k: -rank(pending[k]))[:n]
    packs = [ids[i:i + 10] for i in range(0, len(ids), 10)]

    def judge(pack: list[str]) -> list[tuple[int, str]]:
        d = ask("Sentences said in viral TikToks:\n" + "\n".join(f"{i}: (@{pending[k]['by']}) {pending[k]['said']}" for i, k in enumerate(pack)) + (how or
            "\n\nI open short reels about AI, voice agents, phone calls, coding, jobs, money and business by playing ONE sentence "
            "from someone else's video, then answering it. Score each video 1-10 on whether a REAL PERSON in it says a sentence "
            "that works: bold, surprising or worrying, complete on its own, sincere, about technology, AI, work, talking or money. "
            "9-10 = a stranger stops scrolling; 5 = flat; 1-3 = tutorial, product pitch, song, skit, party politics, tragedy, chit-chat.\n"
            'Reply JSON: {"scores": [{"video": <number>, "score": 1-10}]}'))
        out = []
        for x in d.get("scores", []):
            try:
                i, sc = int(x["video"]), int(x["score"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= i < len(pack) and sc >= 7:
                out.append((sc, pack[i]))
        return out
    with ThreadPoolExecutor(max_workers=2) as ex:
        good = [x for part in ex.map(judge, packs) for x in part]
    log(f"read {len(ids)}, {len(good)} hold a promising line")
    return [k for sc, k in sorted(good, key=lambda x: (-x[0], -rank(pending[x[1]])))]


SPARK_LINE = (
    "\n\nOne line will open a short reel: the viewer hears it, expects one thing, and I turn it into something nobody saw coming. "
    "Pick the line people would repeat to a friend. It must be clear in one second with no context, carry a feeling everyone knows "
    "(annoyed, caught, ignored, panicking, proud, jealous, fed up) and leave you wanting the reply. Score 1-10: 9-10 = quoted for "
    "weeks; 8 = strong; 5 = flat; 1-3 = song lyrics, a news headline, product talk, a tutorial, half a thought, insults, sex, "
    "politics or somebody's tragedy.\n"
    'Reply JSON: {"line": <number>, "score": 1-10, "claim": "<= 12 words", "about": "the feeling, 2-5 words", '
    '"expects": "what a viewer thinks comes next, <= 12 words", "speaker": ""}')


def best_line(c: dict) -> dict | None:
    """The one sentence worth stealing, as an index entry, or None."""
    lines = c["lines"][:60]
    if not lines:
        return None
    d = ask(f"Lines from a TikTok people keep sending to each other, by @{c['by']} ({c['text'][:120]!r}):\n"
            + "\n".join(f"{i}: {x[2]}" for i, x in enumerate(lines)) + SPARK_LINE) if c.get("lane") == "spark" else ask(f"Lines from a viral TikTok by @{c['by']} ({c['text'][:120]!r}):\n" + "\n".join(f"{i}: {x[2]}" for i, x in enumerate(lines)) + (
        "\n\nOne line will open a short reel by someone who builds AI; they play it, then answer it. Pick the strongest: it makes "
        "sense with no context (no 'he', 'this', 'that' pointing at something unheard), it is a bold claim, a fear or a question, "
        "it is about AI, technology, talking, calls, coding or work, and it is said sincerely. Score 1-10: 9-10 = you must hear the reply; 8 = strong; 5 = flat; 1-3 = greeting, sponsor, "
        "half a thought, party politics or somebody's tragedy.\n"
        'Reply JSON: {"line": <number>, "score": 1-10, "claim": "<= 12 words", "about": "2-5 words", '
        '"speaker": "the talker\'s name if the caption makes it certain, else empty"}'))
    try:
        i, sc = int(d["line"]), int(d["score"])
    except (KeyError, TypeError, ValueError):
        return None
    if not 0 <= i < len(lines) or sc < MIN_SCORE:
        return None
    return {"at": lines[i][:2], "says": lines[i][2], "score": sc, "claim": str(d.get("claim", ""))[:120],
            "about": str(d.get("about", ""))[:60], "speaker": stitch.clean_label(str(d.get("speaker") or "")),
            **({"lane": "spark", "expects": str(d.get("expects", ""))[:120]} if c.get("lane") == "spark" else {})}


def moment(frames: list, says: str) -> tuple[bool, str, int]:
    """(usable, reason, grabs 1-10) for an everyday clip. Acting is fine here; children, film footage and AI people are not."""
    import base64  # noqa: PLC0415
    content = [{"type": "text", "text": (
        "Frames from a short video. Its audio says: \"" + says[:300] + "\"\nusable = true only if an adult filmed by a normal "
        "camera is on screen (acting out a joke is fine). usable = false for: anyone who looks under 18 as the main person, film, TV "
        "or game footage, cartoons, AI-generated people, text-only or screen recordings, nudity, violence, injuries.\n"
        "grabs = 1-10: with the sound off, does the very first look make a scroller stop (a clear face, a strong expression, "
        "something happening)? 7 = an ordinary person talking straight to us; 5 = turned away, far off or dark.\n"
        'Reply JSON only: {"usable": true|false, "grabs": 1-10, "reason": "short"}')}]
    content += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()}} for p in frames]
    d = hookhunt._json(hookhunt.VISION, "", 200, content=content)
    try:
        return d.get("usable") is True, str(d.get("reason", ""))[:120], int(d.get("grabs", 0))
    except (TypeError, ValueError):
        return False, "no score", 0


def seen_as(frames: list, says: str, about: str, lane: str | None = None) -> tuple[bool, str, int]:
    """hookhunt.is_real (or moment, for everyday clips), waiting out Groq's per-minute limit on pictures."""
    for wait in (25, 45, 0):
        try:
            return moment(frames, says) if lane == "spark" else hookhunt.is_real(frames, says, about)
        except Exception as e:  # noqa: BLE001
            if "429" not in str(e) or not wait:
                raise
            time.sleep(wait)
    raise RuntimeError("unreachable")


def cut(clip: Path, start: float, end: float, out: Path) -> None:
    """Just the line, in its own shape; the render adds the frame and the name."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", str(clip), "-t", f"{end - start:.2f}",
                        "-vf", "scale='min(720,iw)':-2", "-c:v", "libx264", "-crf", "21", "-preset", "medium", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)], capture_output=True, text=True, timeout=180)
    if r.returncode or not out.exists():
        raise RuntimeError(f"cut: {r.stderr.strip()[-120:]}")


def read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def write(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")


def stock(shelf: Path, credits: int, clips: int, minutes: float, look_at: int, log=print) -> int:
    shelf.mkdir(parents=True, exist_ok=True)
    index, state = read(shelf / "index.json"), read(shelf / "state.json")
    today, stop, added = time.strftime("%Y-%m-%d"), time.time() + minutes * 60, 0
    work = ROOT / "output" / ".hunt"
    try:
        found = pending = state.setdefault("pending", {})
        new = {k: c for k, c in sweep(state, credits, minutes * 0.5, log).items() if k not in index and k not in pending}
        shortlist(new, pending, time.time() + minutes * 12, log)      # a fifth of the day's time

        def one(k: str) -> dict | None:
            c = found[k]
            if time.time() > stop or added >= clips or sum(x["by"] == c["by"] for x in index.values()) >= PER_CREATOR:
                return None
            d = work / k
            try:
                c["lines"] = listen(k, c, work)
                if not (b := best_line(c)):
                    return None
                real, why, looks = seen_as(hookhunt._frames(d / "full.mp4", *b["at"], d), b["says"], b["about"], b.get("lane"))
                if not real or looks < MIN_LOOK:
                    log(f"  no: @{c['by']} {b['says'][:60]!r} (real {real}, looks {looks}: {why})")
                    return None
                cut(d / "full.mp4", *b["at"], shelf / f"{k}.mp4")
                return {**{x: c[x] for x in ("by", "text", "views", "url", "sent", "made", "reused") if x in c}, **b, "looks": looks, "added": today}
            except Exception as e:  # noqa: BLE001 -- one bad video never ends the day
                log(f"  skip @{c['by']}: {str(e)[:100]}")
                return None
            finally:
                done.add(k)
                shutil.rmtree(d, ignore_errors=True)
        done: set[str] = set()
        prove(pending, state["seen"], 40, log)
        talk = {k: c for k, c in pending.items() if c.get("lane") != "spark"}
        judged = sorted(talk, key=lambda k: -worth(talk[k]))[:look_at]
        said = promising(talk, look_at, log)
        done |= set(judged) - set(said)
        # Their captions are free to read, so many are read and few are listened to. Without captions only a proven trend is heard.
        moments = {k: c for k, c in pending.items() if c.get("lane") == "spark" and k not in index}
        told = {k: c for k, c in moments.items() if len(c["said"].split()) >= 5}
        read_now = sorted(told, key=lambda k: -heat(told[k]))[:look_at]
        hot = promising(told, look_at, log, heat, SPARK_READ)
        done |= set(read_now) - set(hot)
        hot += sorted((k for k in moments if k not in told and moments[k].get("reused", 0) >= REUSED), key=lambda k: -heat(moments[k]))[:10]
        ids = [k for i in range(max(len(hot), len(said))) for k in (*hot[2 * i:2 * i + 2], *said[i:i + 1])]     # two moments, then one talker
        with ThreadPoolExecutor(max_workers=2) as ex:
            for k, got in zip(ids, ex.map(one, ids)):
                if got:
                    index[k] = got
                    added += 1
                    log(f"  + {got['score']}/10 @{got['by']} {got['views']:,}: {got['says']!r}")
        for k in done:                    # looked at: never again. Good ones we had no time for stay waiting
            pending.pop(k, None)
            state["seen"][k] = today
        for c in pending.values():
            c.pop("src", None)            # dead by tomorrow; download() asks for a fresh one
    finally:
        state["credits"] = state.get("credits", 0) + spent
        write(shelf / "index.json", index)
        write(shelf / "state.json", state)
    log(f"{added} clips added, {len(index)} on the shelf, {state['credits']} credits used so far")
    return added


ABOUT_CLIP = re.compile(r"\b(this|that|the) (clip|video|tiktok|guy|woman|man|lady|girl|person)\b|\bi (built|made|wrote|sell|created)\b|https?:", re.I)


EXAMPLE = "You only had to tell the laptop once."      # the model once handed the example back as its own (2026-12-30)


def plain(line: str) -> str:
    return re.sub(r"[^a-z]", "", line.lower())


def turn_ok(turn: str) -> bool:
    """A line the voice can say: short, plain, no question (the script's own comes next), no claim about the builder, no number."""
    return (turn.isascii() and 4 <= len(turn.split()) <= 18 and turn.endswith((".", "!")) and "?" not in turn
            and not re.search(r"\d|[<>{}\[\]\"]", turn) and not ABOUT_CLIP.search(turn) and not GRIEF.search(turn))


def lands(says: str, turn: str, question: str) -> tuple[int, str]:
    """A second reader, who only hears the three lines: 1-10, and why."""
    d = ask(f'A short video opens like this.\nClip of a stranger: "{says}"\nNarrator: "{turn} {question}"\n\nYou scroll fast and know '
            "nothing about the narrator. Score 1-10: 9-10 = you laugh or go 'wait, what', and the question feels like the only possible "
            "next line; 7 = it follows and surprises a little; 5 = you can see what they tried; 1-3 = two unrelated things glued together, "
            'or it only repeats the clip.\nReply JSON: {"score": 1-10, "why": "<= 12 words"}')
    try:
        return int(d["score"]), str(d.get("why", ""))[:100]
    except (KeyError, TypeError, ValueError):
        return 0, "no answer"


def pairs(index: dict, topics: dict[str, str], used: set) -> list[tuple[int, str, str, str]]:
    """(score, clip, topic, turn), best first: every free line on the shelf against every topic."""
    ids = [k for k in index if k not in used]
    packs = [ids[i:i + 50] for i in range(0, len(ids), 50)]

    def judge(pack: list[str]) -> list[tuple[int, str, str, str]]:
        d = ask("Lines real people say in viral clips:\n" + "\n".join(f"{i}: {index[k]['says']}" + (f" (viewer expects: {index[k]['expects']})" if index[k].get("expects") else "") for i, k in enumerate(pack)) +
                "\n\nMy short reels, each answers one question:\n" + "\n".join(f"R{i}: {q}" for i, q in enumerate(topics.values())) + (
                "\n\nThis is trend jacking: take a moment people already love and give it an ending they did not expect. A reel OPENS on one "
                "line, then I say one TURN sentence, then my question word for word. The link is the FEELING or the SITUATION, not the "
                "subject: a mother counting to three belongs to a reel about deadlines, even if the clip is about bedtime. "
                "The best pairs make the viewer think 'I did not see that coming', and then it makes perfect sense.\n"
                "The turn: 5 to 15 plain spoken words, one statement, no question. It takes the clip's situation and flips it toward my "
                "question. It never mentions a clip or video, never repeats the line, never answers my question, never says what I built, "
                "no numbers, no names.\n"
                f"Example, for a reel I do not have: line 'I've told you a hundred times!' + 'Why do computers never forget a password?' -> '{EXAMPLE}'\n"
                "Score 1-10: 9-10 = surprising and obvious at once; 8 = clear and strong; 5 = you have to explain the link. "
                "Up to 8 pairs, best first; none if none reach 7.\n"
                'Reply JSON: {"pairs": [{"line": <number>, "reel": "R<number>", "score": 1-10, "turns": ["<the sentence>", "<a different idea for it>"]}]}'))
        out = []
        for x in d.get("pairs", []):
            try:
                i, t, sc = int(x["line"]), list(topics)[int(str(x["reel"]).lstrip("R"))], int(x["score"])
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            if 0 <= i < len(pack) and sc >= MIN_SCORE - 1:       # lands() has the last word
                turns = x.get("turns") if isinstance(x.get("turns"), list) else []
                turns = [" ".join(str(y).replace("\u2019", "'").split()) for y in turns[:2]]
                out += [(sc, pack[i], t, y) for y in turns if plain(y) != plain(EXAMPLE)] or [(sc, pack[i], t, "")]
        return out
    with ThreadPoolExecutor(max_workers=2) as ex:
        out = [x for part in ex.map(judge, packs) for x in part]
    return sorted(out, key=lambda x: (-x[0], -index[x[1]]["score"], -heat(index[x[1]]), x[2]))


def pick(shelf: Path, topics: dict[str, str], checks: int = 10, log=print, turns: list | tuple = ()) -> dict:
    index = {k: c for k, c in read(shelf / "index.json").items() if (shelf / f"{k}.mp4").exists()}
    work = ROOT / "output" / ".hunt"

    def result(k: str, t: str, turn: str, sc: int, looks: int) -> dict:
        c, clip = index[k], shelf / f"{k}.mp4"
        secs = stitch._probe(clip)[0]
        return {"id": k, "title": c["text"], "channel": f"@{c['by']}", "views": c["views"], "url": c["url"], "clip": str(clip),
                "start": 0.0, "end": round(secs, 2), "cut": round(secs, 2), "says": c["says"], "claim": c["claim"], "score": sc,
                "looks": looks, "speaker": c["speaker"] or f"@{c['by']}", "credit": f"@{c['by']} on TikTok", "topic_file": t, "turn": turn}
    gone = hookhunt.used()
    written = [x for x in turns if x["clip"] in index and x["clip"] not in gone and x["topic"] in topics and turn_ok(x["turn"])]
    if written:
        x = max(written, key=lambda x: heat(index[x["clip"]]))
        log(f"  written: {index[x['clip']]['says']!r} -> {x['turn']!r} -> {topics[x['topic']]!r} ({len(written)} ready)")
        return result(x["clip"], x["topic"], x["turn"], 10, index[x["clip"]]["looks"])
    found = pairs(index, topics, hookhunt.used())[:checks * 2]
    tried = []
    for sc, k, t, turn in found:                 # a second reader hears clip, turn and question before anything is made of it
        ok, why = lands(index[k]["says"], turn, topics[t]) if turn_ok(turn) else (0, "not a line we can say")
        log(f"  {ok}/10 {index[k]['says']!r} -> {turn!r} -> {topics[t]!r} ({why})")
        tried.append((ok, sc, k, t, turn if ok >= LANDS else ""))
    if any(x[4] for x in tried):
        tried = [x for x in tried if x[4]]
    for ok, sc, k, t, turn in sorted(tried, key=lambda x: (-x[0], -x[1], -heat(index[x[2]])))[:checks]:
        c, clip = index[k], shelf / f"{k}.mp4"
        secs = stitch._probe(clip)[0]
        d = work / k
        d.mkdir(parents=True, exist_ok=True)
        # with a turn the clip need not look like the topic: that is the surprise
        real, why, looks = (True, "seen when it was saved", c["looks"]) if turn else seen_as(
            hookhunt._frames(clip, 0, secs, d), c["says"], f"{topics[t]} (AI, technology, phone calls)")
        log(f"  {sc}/10, looks {looks}, real {real} | {t} | @{c['by']}: {c['says']!r} ({why})")
        if real and looks >= MIN_LOOK:
            return result(k, t, turn, sc, looks)
    raise RuntimeError(f"none of the {len(index)} saved clips fits the {len(topics)} waiting topics well enough")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--stock", type=Path, metavar="SHELF")
    what.add_argument("--pick", type=Path, metavar="SHELF")
    ap.add_argument("--out", type=Path, default=Path("work"))
    ap.add_argument("--credits", type=int, default=2900, help="Tapline credits to spend today")
    ap.add_argument("--clips", type=int, default=40, help="stop after saving this many")
    ap.add_argument("--read", type=int, default=250, help="videos whose words are judged")
    ap.add_argument("--minutes", type=float, default=30)
    a = ap.parse_args()
    (ROOT / "output" / ".hunt").mkdir(parents=True, exist_ok=True)
    if a.stock:
        from vtuber import groq_pool  # noqa: PLC0415
        keys = groq_pool.api_keys()
        if len(keys) > 2:                        # the last key is left for tonight's reel: both live on the same daily quota
            groq_pool.api_keys = lambda: keys[:-1]
        stock(a.stock, a.credits, a.clips, a.minutes, a.read)
        return 0
    topics = {}
    for p in sorted(TOPICS.glob("*.txt")):
        rows = [x.strip() for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        if rows:
            topics[p.stem] = rows
    if not topics:
        print("no topics waiting in scripts/topics/")
        return 3
    turns = json.loads(TURNS.read_text(encoding="utf-8")) if TURNS.exists() else []
    found = pick(a.pick, {t: r[0] for t, r in topics.items()}, turns=turns)
    gone, has = hookhunt.used() | {found["id"]}, {x["clip"] for x in turns}
    write(LINES, {k: {x: c[x] for x in ("says", "expects", "views") if c.get(x)} for k, c in read(a.pick / "index.json").items()
                  if k not in gone and k not in has})
    hookhunt.LAST.write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
    a.out.mkdir(parents=True, exist_ok=True)
    rows = topics[found["topic_file"]]
    (a.out / "hunt_topic.txt").write_text(rows[0], encoding="utf-8")
    (a.out / "hunt_facts.txt").write_text(" ".join(rows[1:]), encoding="utf-8")
    (a.out / "hunt_file.txt").write_text(f"scripts/topics/{found['topic_file']}.txt", encoding="utf-8")
    print(json.dumps({k: found[k] for k in ("url", "views", "says", "speaker", "score", "looks", "topic_file", "turn")}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
