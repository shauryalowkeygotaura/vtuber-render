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
    "stitch": "React to a familiar clip or claim, then flip it: '{claim}... but watch this.'",
}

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
Reply JSON: {{"shape": "<shape key>", "hook": "<first sentence>", "question": "<the question the hook
makes the viewer ask>", "twist": "<what's new vs the original>", "script": "<full script, hook first>",
"slug": "<3-5 word kebab-case title>"}}"""

DASH = re.compile("[‒–—―]| - ")
NUM = re.compile(r"\d[\d,.]*|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|"
                 r"forty|fifty|hundred|thousand|million|billion|lakh|crore|percent)\b", re.I)
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,7}$")


def check(d: dict, facts: str = "") -> list[str]:
    """Problems with a draft, empty when it follows the rules."""
    probs = []
    allowed = {n.rstrip(".,").lower() for n in NUM.findall(facts)}
    made_up = sorted({n.rstrip(".,").lower() for n in NUM.findall(str(d.get("script", "")))} - allowed)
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


def write(topic: str, ref: str = "", facts: str = "", tries: int = 3, stitched: bool = False) -> dict:
    from vtuber import groq_pool  # noqa: PLC0415
    user = (f"Concept: {topic}\nFACTS: {facts or '(none given: every number must be [blank])'}"
            + (f"\nViral hook to steal and twist: {ref}" if ref else ""))
    if stitched:   # the clip already played: the script opens as the reply to it, never repeats it
        user += ("\nSTITCH: the viewer has JUST heard that clip. shape must be 'stitch'. The hook is your "
                 "reaction that flips it (e.g. 'That's true, until...' / 'Everyone believes that. Here's what "
                 "actually happens.'). Do not quote or restate the clip.")
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    last: dict = {}
    for _ in range(tries):
        resp = groq_pool.chat(groq_pool.SMART, messages=msgs, max_tokens=1400,
                              response_format={"type": "json_object"}, require_content=True)
        last = json.loads(resp.choices[0].message.content)
        probs = check(last, facts)
        if not probs:
            return last
        msgs += [{"role": "assistant", "content": json.dumps(last)},
                 {"role": "user", "content": "Fix these and reply with the full JSON again: " + "; ".join(probs)}]
    raise RuntimeError("script still breaks the rules after retries: " + "; ".join(check(last, facts)))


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
    ap.add_argument("--print", action="store_true", help="show only, don't add to scripts/queue/")
    a = ap.parse_args()
    ref = a.ref
    if a.stitch:
        from vtuber import stitch  # noqa: PLC0415
        work = Path("output") / ".stitch"
        work.mkdir(parents=True, exist_ok=True)
        clip = stitch.fetch(a.stitch, work) if stitch.is_url(a.stitch) else Path(a.stitch)
        cut, says = stitch.analyse(clip, work)
        ref = says or ref
        print(f"clip hook ({cut:.1f}s): {says or '(no speech)'}")
    d = write(a.topic, ref, a.facts, stitched=bool(a.stitch))
    if a.stitch and d.get("shape") != "stitch":
        d["shape"] = "stitch"
    print(f"shape: {d['shape']}\nhook: {d['hook']}\nviewer asks: {d['question']}\ntwist: {d['twist']}\n\n{d['script']}")
    if not a.print:
        p = queue(d)
        if a.stitch:   # CI can't download from YouTube/IG: ship the trimmed clip via the private repo
            name = f"{p.stem}.mp4"
            short = stitch.trim(clip, cut, work / name)
            p.with_suffix(".stitch").write_text(stitch.upload(short, name) + "\n", encoding="utf-8")
            print(f"clip -> {stitch.CLIP_REPO}/stitch/{name} ({cut:.1f}s)")
        print(f"\nqueued -> {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
