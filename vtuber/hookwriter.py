"""hookwriter.py -- topic in, a reel script out, written on @robertmckeaveney's rules (2026-12-03).

    doppler run -p philosopher-pipeline -c dev -- python -m vtuber.hookwriter "I rebuilt my AI receptionist for $0/min"
    ... --ref "This reel got 11 million views. Let's break it down."   # a viral hook to steal + twist
    ... --print                                                         # don't queue, just show it

His rules, from 80 transcribed reels (Deliverables/robertmckeaveney-hook-playbook-2026-12-03.md):
  1. Steal a concept that already went viral, then add YOUR twist (never a straight copy).
  2. The hook is a QUESTION the viewer wants answered (or a claim that forces one). A plain
     statement doesn't hold them. The payoff answers exactly that question.
  3. Open a loop early, close it late; pattern-break once in the middle.
Our twist is always the same lens: a manhwa avatar with robot hands who builds AI tools for $0.

The script lands in scripts/queue/<date>-<slug>.txt, which the daily CI render picks up.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "scripts" / "queue"

# His hook shapes (each cites the reel it comes from in the playbook)
SHAPES = {
    "which": "Which {A or B} got more {result}? (show both, then reveal the surprising one)",
    "breakdown": "This {thing} got {number}. Let's break down why.",
    "funnel": "If {everyday situation}, you have a {X} problem. (analogy that maps onto the topic)",
    "contrast": "{This} feels good now. {That} feels better later. (repeat as a loop)",
    "risky": "Start mid-risk: a moment where something could go wrong, and ask when / whether it will.",
    "stitch": "The clip just made a claim. Your first line answers THAT claim: reuse its key word and "
              "contradict it with something concrete you built or measured.",
}
# Template openers that made the 2026-12-03 test feel generic; a fresh hook never leans on these.
STALE_OPENERS = ("everyone says", "but watch this", "here's the thing", "let me tell you", "did you know",
                 "you won't believe", "nobody talks about", "stop doing")


def stale(hook: str, previous: list[str], limit: float = 0.55) -> str:
    """Why a hook is not fresh ('' if it is): a stock opener, or too close to a hook already used."""
    import difflib  # noqa: PLC0415
    h = re.sub(r"[^a-z0-9 ]", "", hook.lower()).split()
    if any(o in " ".join(h) for o in STALE_OPENERS):
        return "uses a stock opener (" + ", ".join(o for o in STALE_OPENERS if o in " ".join(h)) + ")"
    for p in previous:
        q = re.sub(r"[^a-z0-9 ]", "", p.lower()).split()
        if (h[:3] and h[:3] == q[:3]) or difflib.SequenceMatcher(a=h, b=q).ratio() > limit:
            return f"too close to an earlier hook: {p!r}"
    return ""

SYSTEM = f"""You write 30-45 second vertical reel scripts spoken by a cartoon manhwa-style avatar with robot
hands, who builds AI tools (voice agents, automations) for $0 and shows how.
Rules, from a creator who grew to a million followers:
1. Take the concept the user gives (it went viral already or is a proven idea) and ADD A TWIST:
   tell it through this avatar's lens, with a real build, a real number or a real result.
   Never a straight copy.
2. The hook (first sentence) must make the viewer ask a specific question they want answered:
   either it IS a question, or it is a claim so specific it forces one. Max 14 words.
   Use one of these shapes: {json.dumps(SHAPES)}.
3. Open a loop in the hook, keep it open, pay it off near the end. One pattern break in the middle
   ("wait", "but here's the thing", a quick self-correction).
4. Spoken style, contractions, short sentences, Indian-English casual is fine. 70-110 words total.
   No em dashes, no hashtags, no stage directions, no emojis.
5. End with a comment CTA: 'comment <ONE WORD> and I'll send you <the thing>.'
6. FACTS ONLY. Use only the tools, numbers and results in FACTS. Never invent a number, a tool,
   a cost or a result: write [blank] where a number is needed and FACTS has none.
7. A boring topic (missed calls, paperwork, forms) does not need to be exciting, it needs to feel new.
   Build it from four parts: a REVEAL the viewer hasn't heard, a CONTRAST with what they believe now
   ("you think the risk is X, the bigger one is Y"), a CLOCK (what doing nothing costs per day or week),
   and PROOF they could see on screen. All four come from FACTS; no fact, drop that part.
Reply JSON: {{"shape": "<shape key>", "hook": "<first sentence>", "question": "<the question the hook
makes the viewer ask>", "twist": "<what's new vs the original>", "script": "<full script, hook first>",
"slug": "<3-5 word kebab-case title>"}}"""

DASH = re.compile("[‒–—―]| - ")
TYPO = str.maketrans({"‐": "-", "‑": "-", " ": " ", " ": " ", "‘": "'", "’": "'",
                      "“": '"', "”": '"', "…": "..."})
NUM = re.compile(r"\d[\d,.]*|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|"
                 r"forty|fifty|hundred|thousand|million|billion|lakh|crore|percent)\b", re.I)
# "zero dollars" in FACTS must allow "$0" in the script (2026-12-04: it forced [blank] for the price)
WORD_NUM = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
            "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "twenty": "20", "thirty": "30",
            "forty": "40", "fifty": "50"}


def _nums(text: str) -> dict[str, str]:
    """{normalised: as written}. The CTA keyword ("comment ZERO") is a word to type, not a claim."""
    text = re.sub(r"\bcomment\s+\w+", "", text, flags=re.I)
    out = {}
    for n in NUM.findall(text):
        n = n.rstrip(".,").lower()
        out.setdefault(WORD_NUM.get(n, n), n)
    return out


SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,7}$")


def check(d: dict, facts: str = "") -> list[str]:
    """Problems with a draft, empty when it follows the rules."""
    probs = []
    said, allowed = _nums(str(d.get("script", ""))), _nums(facts)
    made_up = sorted(said[k] for k in said.keys() - allowed.keys() - {"1"})   # "one" is too common a word
    if made_up:
        probs.append(f"numbers not in FACTS (invented): {', '.join(made_up)}; use [blank]")
    hook, script = str(d.get("hook", "")).strip(), str(d.get("script", "")).strip()
    if not hook or not script.startswith(hook[: max(8, len(hook) // 2)]):
        probs.append("script must start with the hook")
    if len(hook.split()) > 14:
        probs.append(f"hook is {len(hook.split())} words, max 14")
    if not str(d.get("question", "")).strip():
        probs.append("no viewer question named: the hook must raise one")
    n = len(script.split())
    if not 60 <= n <= 125:
        probs.append(f"script is {n} words, want 70-110")
    if DASH.search(script):
        probs.append("contains an em/en dash")
    if not re.search(r"\bcomment\b", script, re.I):
        probs.append("no comment CTA at the end")
    if d.get("shape") not in SHAPES:
        probs.append("shape must be one of " + ", ".join(SHAPES))
    return probs


def claims(script: str) -> str:
    """The script without its questions and its comment CTA. Neither is a claim, but the model kept
    flagging them although told not to, and good drafts died on it (5 of 7 test drafts, 2026-12-20)."""
    parts = re.split(r"(?<=[.!?])\s+", script.strip())
    return " ".join(s for s in parts if not s.rstrip("\"'").endswith("?")
                    and not re.search(r"\bcomment\s+[\"']?\w+[\"']?,?\s+(?:and|below|to)\b", s, re.I))


def invented(script: str, facts: str) -> list[str]:
    """Claims about the builder (events, clients, tools, results) that FACTS doesn't support.
    The number check misses these: the 2026-12-03 draft made up 'a call from a clinic in Delhi'."""
    script = claims(script)
    if not script:
        return []
    from vtuber import groq_pool  # noqa: PLC0415
    r = groq_pool.chat(groq_pool.SMART, max_tokens=400, response_format={"type": "json_object"},
                       require_content=True, messages=[{"role": "user", "content": (
                           f"FACTS:\n{facts or '(none)'}\n\nSCRIPT:\n{script}\n\nList every statement in SCRIPT about "
                           "what the speaker built, did, used, earned, or who their clients are, that FACTS does not "
                           "state or directly imply. Opinions, questions and the CTA are fine. "
                           'Reply JSON: {"invented": ["short quote", ...]}')}])
    try:
        out = json.loads(r.choices[0].message.content).get("invented") or []
    except (ValueError, AttributeError):
        return []
    return [str(x)[:80] for x in out if str(x).strip()][:5]


def write(topic: str, ref: str = "", facts: str = "", tries: int = 4, stitched: bool = False,
          previous: list[str] | None = None) -> dict:
    """`ref`: the viral line to twist (for a stitch: the clip's exact opening words).
    `previous`: hooks already used, so every new one is fresh."""
    from vtuber import groq_pool  # noqa: PLC0415
    previous = previous or []
    user = (f"Concept: {topic}\nFACTS: {facts or '(none given: every number must be [blank])'}"
            + (f"\nViral hook to steal and twist: {ref}" if ref else ""))
    if stitched:   # the clip already played: the script opens as the reply to it, never repeats it
        user += ("\nSTITCH: the viewer has JUST heard a real person in a viral clip say: \"" + ref + "\"\n"
                 "shape must be 'stitch'. Your hook replies to THAT exact claim: reuse its key word and "
                 "contradict or extend it with something concrete from FACTS. The whole script stays on that "
                 "claim and ends by settling it. Do not repeat the clip word for word.")
    if previous:
        user += "\nHooks already used (yours must be different in wording AND structure):\n- " + "\n- ".join(previous)
    user += "\nNever open with stock phrases like: " + ", ".join(STALE_OPENERS) + "."
    from vtuber import winners  # noqa: PLC0415
    if (playbook := winners.brief(winners.load())):   # what top shorts on our topics do this month
        user += "\n\n" + playbook
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    last: dict = {}
    probs: list[str] = []
    for _ in range(tries):
        try:
            resp = groq_pool.chat(groq_pool.SMART, messages=msgs, max_tokens=1400,
                                  response_format={"type": "json_object"}, require_content=True)
        except Exception as exc:  # noqa: BLE001
            if "json_validate_failed" not in str(exc):
                raise
            probs = probs or ["the model's reply was not valid JSON"]   # Groq refused its own output: ask again
            continue
        last = json.loads(resp.choices[0].message.content)
        for k in ("hook", "script"):   # typography is mechanical: fix it here, don't spend a retry on it
            if isinstance(last.get(k), str):   # Orpheus refuses non-ASCII like U+2011 ("zero‑cost" killed run 47323217442)
                last[k] = re.sub(r"\s*,\s*,", ",", DASH.sub(", ", last[k].translate(TYPO)))
        probs = check(last, facts)
        if (why := stale(str(last.get("hook", "")), previous)):
            probs.append("hook not fresh: " + why)
        if not probs and (made := invented(str(last.get("script", "")), facts)):
            probs.append("invented, not in FACTS (remove or rephrase as opinion): " + "; ".join(made))
        if not probs:
            return last
        msgs += [{"role": "assistant", "content": json.dumps(last)},
                 {"role": "user", "content": "Fix these and reply with the full JSON again: " + "; ".join(probs)}]
    raise RuntimeError("script still breaks the rules after retries: " + "; ".join(probs))


def queue(d: dict, day: dt.date | None = None) -> Path:
    if "[blank]" in d.get("script", ""):   # the voice would literally say "blank": fill it first
        raise ValueError("script has [blank] gaps: pass the real number in --facts, or edit it and queue by hand")
    slug = str(d.get("slug", "")).lower().strip()
    slug = slug if SLUG.match(slug) else re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:48] or "reel"
    QUEUE.mkdir(parents=True, exist_ok=True)
    p = QUEUE / f"{(day or dt.date.today()).isoformat()}-{slug}.txt"
    p.write_text(DASH.sub(", ", d["script"]).strip() + "\n", encoding="utf-8")
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("topic")
    ap.add_argument("--ref", default="", help="a viral hook to steal and twist")
    ap.add_argument("--facts", default="", help="the real tools/numbers/results; nothing else may be claimed")
    ap.add_argument("--stitch", default="", help="trending clip URL/file: its opening becomes the --ref and the "
                                                 "reel opens on it (writes scripts/queue/<name>.stitch for CI)")
    ap.add_argument("--hunt", action="store_true", help="find a fresh, real, viral clip whose claim this topic "
                                                         "answers (vtuber/hookhunt.py) and stitch it")
    ap.add_argument("--last", action="store_true", help="stitch the clip the last `python -m vtuber.hookhunt` "
                                                         "run picked (after you looked at it), no new search")
    ap.add_argument("--clip-dir", default="", help="keep the trimmed clip here instead of uploading it "
                                                   "(CI: hunt, write and render in one job)")
    ap.add_argument("--print", action="store_true", help="show only, don't add to scripts/queue/")
    a = ap.parse_args()
    ref = a.ref
    from vtuber import hookhunt, stitch  # noqa: PLC0415
    found = None
    if a.hunt or a.last:
        work = Path("output") / ".hunt"
        work.mkdir(parents=True, exist_ok=True)
        if a.last:
            if not hookhunt.LAST.exists():
                raise SystemExit("no saved hunt: run `python -m vtuber.hookhunt \"<topic>\"` first")
            found = json.loads(hookhunt.LAST.read_text(encoding="utf-8"))
            if found["id"] in hookhunt.used():
                raise SystemExit(f"{found['id']} was already used: hunt again")
        else:
            found = hookhunt.hunt(a.topic, work)
        clip, cut, ref = Path(found["clip"]), found["cut"], found["says"]
        print(f"clip: {found['url']} ({found['views']:,} views, {found['channel']})")
        print(f"claim ({cut:.1f}s): {ref}")
    elif a.stitch:
        work = Path("output") / ".stitch"
        work.mkdir(parents=True, exist_ok=True)
        clip = stitch.fetch(a.stitch, work) if stitch.is_url(a.stitch) else Path(a.stitch)
        cut, says = stitch.analyse(clip, work)
        ref = says or ref
        print(f"clip hook ({cut:.1f}s): {says or '(no speech)'}")
    stitched = bool(a.stitch or found)
    if found and found.get("speaker"):   # the writer should know who the viewer just heard
        ref = f"{found['speaker']}: {ref}"
    d = write(a.topic, ref, a.facts, stitched=stitched, previous=hookhunt.used_hooks())
    if stitched and d.get("shape") != "stitch":
        d["shape"] = "stitch"
    print(f"shape: {d['shape']}\nhook: {d['hook']}\nviewer asks: {d['question']}\ntwist: {d['twist']}\n\n{d['script']}")
    if not a.print:
        p = queue(d)
        if stitched:   # CI can't download from YouTube/IG: ship the trimmed clip via the private repo
            name = f"{p.stem}.mp4"
            keep = Path(a.clip_dir) if a.clip_dir else work
            keep.mkdir(parents=True, exist_ok=True)
            short = stitch.trim(clip, cut, keep / name, start=(found or {}).get("start", 0.0),
                                label=(found or {}).get("speaker", ""))
            if a.clip_dir:   # on CI the render runs in this same job: the clip never leaves the machine
                p.with_suffix(".stitch").write_text(f"clip:{name}\n", encoding="utf-8")
                print(f"clip -> {short} ({cut:.1f}s)")
            else:
                p.with_suffix(".stitch").write_text(stitch.upload(short, name) + "\n", encoding="utf-8")
                print(f"clip -> {stitch.CLIP_REPO}/stitch/{name} ({cut:.1f}s)")
        hookhunt.mark_used(found or {"id": a.stitch[-11:], "claim": ref}, d["hook"])   # never reuse clip or hook
        print(f"\nqueued -> {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
