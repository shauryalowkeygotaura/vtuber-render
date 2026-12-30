"""hookwriter.py -- topic in, a reel script out, written on @robertmckeaveney's rules (2026-12-03).

    doppler run -p philosopher-pipeline -c dev -- python -m vtuber.hookwriter "I rebuilt my AI receptionist for $0/min"
    ... --ref "This reel got 11 million views. Let's break it down."   # a viral hook to steal + twist
    ... --print                                                         # don't queue, just show it

His rules, from 80 transcribed reels (Deliverables/robertmckeaveney-hook-playbook-2026-12-03.md):
  1. Steal a concept that already went viral, then add YOUR twist (never a straight copy).
  2. The hook is a QUESTION the viewer wants answered (or a claim that forces one). A plain
     statement doesn't hold them. The payoff answers exactly that question.
  3. Open a loop early, close it late; pattern-break once in the middle.
Shape: the clip (or the hook) asks, the next line promises the answer at the end, the proof builds toward it,
and the answer is the LAST thing said before the comment line. All of it is checked (check + review).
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
3. Build it in this order:
   a. HOOK: opens ONE question the viewer can say back in under 8 words.
   b. PROMISE: one short sentence, 4-14 words, saying the answer is coming at the end ("I'll tell you at the
      end", "stay, the last line is the answer"), in your own words. Never hint at the real answer here.
   c. THE NORMAL WAY: 1-2 short sentences right after the promise: what everyone else pays, waits or puts up
      with, as a concrete number from FACTS. Without it the answer has nothing to beat ("zero dollars" only
      lands after "a thousand minutes can cost you three hundred dollars"). No number in FACTS: say it plainly.
      Tell it as ONE person losing something they care about (a caller, a player, you), never as an industry:
      "the caller waits, hears nothing, and hangs up", not "platforms have latency".
   d. PROOF: 3-5 short sentences of what you built, tried or measured, each one getting closer. One pattern
      break in here ("wait", a quick self-correction).
   e. THE WORST MOMENT: the ONE sentence right before the ANSWER, 6-18 words, starting with "Picture", "Imagine" or
      "Think of". That same person, at the second it goes wrong, and what they lose. One thing you could film.
      It is a what-if: never "I", never "my client", never a number, never say it really happened.
      The voice then stops, the music cuts out, and the ANSWER lands in silence.
   f. ANSWER, the reward: the LAST sentence before the CTA, 6-14 words. It answers the hook's question
      directly and concretely: name the thing, the number or yes/no. Someone who heard only the hook and this
      line would be satisfied. Never "it depends", never a tease. Nothing before it may give it away,
      and it must say something NEW: never the hook again in other words.
   g. CTA (rule 5).
   Every sentence follows from the one before it, so a stranger who knows no jargon can retell it: first WHAT
   the thing is in plain words, then what it does, then why that matters. Name the project once, never as a bare
   name ("I built a crew of 13 AI agents that makes games", not "Nightcrew runs 13 agents on Groq").
4. Spoken style, contractions, short sentences, Indian-English casual is fine. 75-120 words total.
   No em dashes, no hashtags, no stage directions, no emojis.
5. End with a comment CTA: 'comment <ONE WORD> and I'll send you <the thing>.'
6. FACTS ONLY. Use only the tools, numbers and results in FACTS. Never invent a number, a tool,
   a cost or a result: write [blank] where a number is needed and FACTS has none.
7. A boring topic (missed calls, paperwork, forms) does not need to be exciting, it needs to feel new.
   Build it from four parts: a REVEAL the viewer hasn't heard, a CONTRAST with what they believe now
   ("you think the risk is X, the bigger one is Y"), a CLOCK (what doing nothing costs per day or week),
   and PROOF they could see on screen. All four come from FACTS; no fact, drop that part.
8. IMPRESS A STRANGER. The viewer is a normal person, not a developer. Brag only about what would make them say
   "wait, it can do THAT?". Never show off something every ordinary app, game or phone already does: saving
   progress, buttons that work, not crashing, keeping a log, loading, being safe. If a fact is ordinary, leave it out.
Reply JSON: {{"shape": "<shape key>", "hook": "<first sentence>", "question": "<the question the hook
makes the viewer ask, max 8 words, ends with ?>", "promise": "<the PROMISE sentence, copied word for word>", "answer": "<the ANSWER sentence, copied word for word
from the script>", "worst": "<the WORST MOMENT sentence, copied word for word>", "twist": "<what's new vs the original>", "script": "<full script, hook first>",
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
    probs += answer_problems(str(d.get("answer", "")), script, str(d.get("promise", "")))
    probs += opening_problems(d)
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


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())}


def opening_problems(d: dict) -> list[str]:
    """2026-12-27: 'Learning algorithm? My AI agents reject invented functions.' ... 'Yes, they reject invented functions.'
    The first line was an echo, asked nothing and gave the answer away."""
    probs, script = [], str(d.get("script", "")).strip()
    parts = re.split(r"(?<=[.!?])\s+", script)
    if len(parts[0].split()) < 4:
        probs.append("the first sentence is a fragment: open with one full, natural sentence")
    if re.search(r"\b(?:that|this|the) (?:claim|skeptic|clip|video|quote|statement|speaker|line)\b", " ".join(parts[:2]), re.I):
        probs.append("the opening talks about the clip instead of reacting to it: react like a friend, then ask")
    if not any(p.rstrip("\"'").endswith("?") for p in parts[:3]):
        probs.append("no question is asked in the first two sentences: ask the viewer's question out loud")
    said = _stems(" ".join(p for p in parts[:3] if not p.rstrip("\"'").endswith("?")))
    ans = _stems(str(d.get("answer", "")))
    if len(ans) >= 3 and len(ans & said) / len(ans) >= 0.6:
        probs.append("the opening already gives the answer away: the answer must tell something new")
    return probs


def repeat_problems(d: dict) -> list[str]:
    """2026-12-27: 'the AI reads flat text' ... 'Because they read flat text': the reward was old news."""
    stems = lambda s: {w.rstrip("s")[:5] for w in re.findall(r"[a-z]{3,}", s.lower())  # noqa: E731
                       if w not in {"the", "and", "because", "they", "with", "without", "that", "this", "yes", "from", "for", "your"}}
    answer = str(d.get("answer", "")).strip()
    want = stems(answer)
    for line in re.split(r"(?<=[.!?])\s+", str(d.get("script", "")).strip()):
        if line.strip() == answer or line.rstrip("\"'").endswith("?") or len(want) < 3:
            continue
        if len(want & stems(line)) / len(want) >= 0.6:
            return [f"the answer only repeats an earlier line: {line[:80]!r}; keep the key fact out of that line, or answer with the result"]
    return []


ORDINARY = "so what, everything already does this:"
WHAT_IF = re.compile(r"^(?:now |so |and |but )?(?:just )?(?:picture|imagine|think of)\b", re.I)


def worst_problems(d: dict) -> list[str]:
    """Stakes: right before the answer, one person is about to lose something. Told as a what-if, so it can't be a made-up event."""
    norm = lambda s: re.sub(r"[^a-z0-9$ ]", "", s.lower()).strip()  # noqa: E731
    worst = str(d.get("worst", "")).strip()
    lines = [norm(s) for s in re.split(r"(?<=[.!?])\s+", str(d.get("script", "")).strip())]
    if not worst or norm(worst) not in lines:
        return ["no worst moment: one full sentence right before the answer, copied word for word"]
    probs = []
    if norm(str(d.get("answer", ""))) in lines and lines.index(norm(worst)) != lines.index(norm(str(d["answer"]))) - 1:
        probs.append("the worst moment must be the sentence right before the answer")
    if not WHAT_IF.match(worst) or re.search(r"\b(?:I|my|we|our)\b", worst) or _nums(worst).keys() - {"1"}:
        probs.append("the worst moment must start with Picture, Imagine or Think of, about someone else, with no number")
    if not 5 <= len(worst.split()) <= 20:
        probs.append("the worst moment must be 6-18 words")
    return probs


WOW = 5                      # a topic below this is not worth a reel


def wow(topics: dict[str, str]) -> dict[str, tuple[int, str]]:
    """{name: (0-10, why)}: how surprised a stranger is that a computer can do this. A reel once bragged that a game doesn't
    wipe your save, which every game manages (2026-12-27). All topics are judged side by side against fixed examples:
    asked about one topic alone, the judge calls everything amazing."""
    got = ask([{"role": "user", "content": (
        "Each line is a short video for ordinary people scrolling their phone. They are not developers, they do not own a "
        "business, and they expect all software to simply work. Score 0-10 how likely they are to say \"wait, it can do THAT?\" "
        "about what the SOFTWARE does. Ignore how dramatic the question sounds.\n"
        "Fixed examples: 0 = a game that doesn't lose your save; 0 = buttons big enough to tap; 1 = a program that continues "
        "where it stopped; 2 = an app that writes a summary or keeps a log; 2 = it asks a person before a big step; 7 = it hears "
        "in your voice that you are unsure; 9 = a whole film drawn by code with no camera.\n"
        "Use the whole scale; about a third of any list is below 5.\n\n"
        + "\n".join(f"{k}: {v}" for k, v in topics.items())
        + '\n\nReply JSON, every name once: {"scores": {"<name>": [<0-10>, "<why, eight words>"]}}')}], 4000)
    return {k: (int(v[0]), str(v[1])) for k, v in (got.get("scores") or {}).items()
            if k in topics and isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float))}


def label(d: dict) -> dict:
    """The answer is the line before the CTA and the worst moment the line before that. Read them off the script when the
    model's own copy doesn't match: four good drafts in a row died on a miscopied label (2026-12-27)."""
    lines = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(d.get("script", "")).strip()) if s.strip()]
    cta = next((i for i in range(len(lines) - 1, 0, -1) if re.search(r"\bcomment\b", lines[i], re.I)), 0)
    if cta >= 4:
        if str(d.get("answer", "")).strip() not in lines:
            d["answer"] = lines[cta - 1]
        if str(d.get("worst", "")).strip() not in lines and WHAT_IF.match(lines[cta - 2]):
            d["worst"] = lines[cta - 2]
    return d


def in_facts(quote: str, facts: str) -> bool:
    """The judge flagged "I built Nightcrew, a studio of 13 AI agents on Groq" although FACTS says exactly that."""
    want, have = _stems(quote) - {"built", "never"}, _stems(facts)
    return bool(want) and len(want & have) / len(want) >= (0.8 if len(want) >= 3 else 1) and not (_nums(quote).keys() - _nums(facts).keys())


def answer_problems(answer: str, script: str, promise: str = "") -> list[str]:
    """The promise comes early, the answer is one whole spoken sentence and the last one before the CTA."""
    norm = lambda s: re.sub(r"[^a-z0-9$ ]", "", s.lower()).strip()  # noqa: E731
    lines = [norm(s) for s in re.split(r"(?<=[.!?])\s+", script.strip())]
    want, vow = norm(answer), norm(promise)
    if not want:
        return ["no answer named: copy the one sentence that answers the hook's question"]
    if want not in lines:
        return ["answer must be one full sentence copied word for word from the script"]
    if want.startswith("comment ") or answer.rstrip("\"'").endswith("?"):
        return ["the answer can't be the CTA or a question"]
    probs = []
    at = lines.index(want)
    cta = next((i for i, s in enumerate(lines) if re.search(r"\bcomment\b", s) and i > 0), len(lines))
    if at != cta - 1:
        probs.append("the answer must be the last sentence before the comment line: keep the reward for the end")
    if len(want.split()) > 16:
        probs.append("the answer sentence is too long: 2-14 plain words")
    if vow not in lines[1:4]:
        probs.append("no promise: right after the hook, one full sentence must say the answer comes at the end")
    return probs


def claims(script: str) -> str:
    """The script without its questions and its comment CTA. Neither is a claim, but the model kept
    flagging them although told not to, and good drafts died on it (5 of 7 test drafts, 2026-12-20)."""
    parts = re.split(r"(?<=[.!?])\s+", script.strip())
    return " ".join(s for s in parts if not s.rstrip("\"'").endswith("?")
                    and not re.search(r"\bcomment\s+[\"']?\w+[\"']?,?\s+(?:and|below|to)\b", s, re.I))


def ask(messages: list[dict], tokens: int) -> dict:
    """One JSON answer. Groq refuses its own output when the model thinks past the limit, and throttles by the minute:
    five of six topics died on that, not on their writing (2026-12-27). More room, a short wait, then again."""
    import time  # noqa: PLC0415
    from vtuber import groq_pool  # noqa: PLC0415
    last: Exception | None = None
    for room, wait in ((tokens, 2), (int(tokens * 1.6), 15), (int(tokens * 1.6), 40), (tokens, 0)):
        try:
            got = json.loads(groq_pool.chat(groq_pool.SMART, messages=messages, max_tokens=room, require_content=True,
                                            response_format={"type": "json_object"}).choices[0].message.content)
            if isinstance(got, dict):
                return got
            last = ValueError("not a JSON object")
        except Exception as e:  # noqa: BLE001
            if not isinstance(e, ValueError) and not any(x in str(e) for x in ("json_validate_failed", "429", "empty content")):
                raise
            last = e
        time.sleep(wait)
    raise RuntimeError(f"Groq gave no usable answer: {str(last)[:160]}")


def review(d: dict, facts: str) -> list[str]:
    """What only a reader can judge, in one call: claims about the builder (events, clients, tools, results)
    that FACTS doesn't support (the 2026-12-03 draft made up 'a call from a clinic in Delhi'), and whether
    the answer line really answers the hook."""
    script = str(d.get("script", ""))
    if d.get("promise"):                         # "I'll tell you at the end" is no claim, but it kept being flagged
        script = script.replace(str(d["promise"]), "")
    if not worst_problems(d):                    # a what-if is no claim either
        script = script.replace(str(d["worst"]).strip(), "")
    script = claims(script)
    if not script:
        return []
    got = ask([{"role": "user", "content": (
                           f"FACTS:\n{facts or '(none)'}\n\nSCRIPT:\n{script}\n\nList every statement in SCRIPT about "
                           "what the speaker built, did, used, earned, or who their clients are, that FACTS does not "
                           "state or directly imply: a test, an event, a client, a result, a number, a tool. Saying a fact from FACTS "
                           "in other words is NOT invented, and neither are opinions, questions and the CTA.\n\n"
                           f"Then judge the payoff. A viewer hears this hook: \"{d.get('hook', '')}\" and wonders: "
                           f"\"{d.get('question', '')}\" Later they hear: \"{d.get('answer', '')}\" Is their question "
                           "answered directly and concretely by that line alone (a name, a number, yes/no, a clear "
                           "reason), not dodged or teased? "
                           "Then read SCRIPT as a stranger who knows nothing about the speaker. easy = true only if every "
                           "sentence follows from the one before and no name or term is left unexplained.\n"
                           'Reply JSON: {"invented": ["short quote", ...], "answered": true|false, '
                           '"why": "<if false, what is missing, max 15 words>", "easy": true|false, "lost_at": "<the sentence that loses them>", '
                           '"ordinary": "<the thing the speaker shows off, ONLY if everyday apps, games or phones already do it '
                           'and a normal person would say so what; else empty>", '
                           '"loser": "<who stands to lose something in SCRIPT or in this line: ' + str(d.get("worst", "")).replace('"', "'") + '>", '
                           '"loses": "<what they lose, max 8 words, or empty if nothing a stranger would care about>"}')}], 1000)
    made = [str(x)[:80] for x in got.get("invented") or [] if str(x).strip() and not in_facts(str(x), facts)][:5]
    probs = ["invented, not in FACTS (remove or rephrase as opinion): " + "; ".join(made)] if made else []
    if got.get("answered") is False:
        probs.append(f"the answer line doesn't answer the hook's question: {str(got.get('why', ''))[:120]}")
    if str(got.get("ordinary") or "").strip():
        probs.append(f"{ORDINARY} {str(got['ordinary'])[:100]!r}; brag about the part that sounds impossible instead")
    if "loses" in got and not str(got["loses"] or "").strip():
        probs.append("nobody loses anything a stranger would care about: name one person and what this costs them")
    if got.get("easy") is False:
        probs.append(f"a stranger gets lost at: {str(got.get('lost_at', ''))[:120]!r}; explain it in plain words or connect it")
    return probs


def _sentences(script: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", script.strip()) if x]


def by_hand(facts: str) -> dict | None:
    """The reel written by hand in the topic file (a last line "SCRIPT: ..."), or None. It is spoken word for word: the
    owner found the machine's own scripts "really dumb" (2026-12-27)."""
    script = facts.partition("SCRIPT:")[2].strip()
    if not script:
        return None
    lines = _sentences(script)
    if len(lines) < 7 or "?" not in lines[0] or not re.match(r"comment [A-Z]+\b", lines[-1], re.I):
        raise SystemExit("a handwritten script opens with its question and ends with 'Comment WORD ...'")
    return {"shape": "stitch", "hook": lines[0], "question": lines[0], "promise": lines[1], "worst": lines[-3],
            "answer": lines[-2], "twist": "", "script": script}


def write(topic: str, ref: str = "", facts: str = "", tries: int = 6, stitched: bool = False,
          previous: list[str] | None = None) -> dict:
    """`ref`: the viral line to twist (for a stitch: the clip's exact opening words).
    `previous`: hooks already used, so every new one is fresh."""
    if mine := by_hand(facts):
        return mine
    previous = previous or []
    user = (f"Concept: {topic}\nFACTS: {facts or '(none given: every number must be [blank])'}"
            + (f"\nViral hook to steal and twist: {ref}" if ref else ""))
    if stitched:   # the clip already played: the script opens as the reply to it, never repeats it
        user += ("\nSTITCH: the viewer has JUST heard a real person in a viral clip say: \"" + ref + "\"\n"
                 "shape must be 'stitch'. Your hook REACTS to that claim in one full, natural sentence and asks the reel's "
                 "question, so the clip becomes the question. Example: clip 'I'd like to book a haircut' -> 'That caller is "
                 "an AI. So what does it cost me to run my own?' The first two sentences together must contain that question "
                 "with a question mark. Two short sentences beat one long one: react like a friend sitting next to the "
                 "viewer (agree, laugh, worry, doubt), then ask. Never talk ABOUT the clip ('that claim', 'that skeptic', "
                 "'this video says'). Never echo a word of the clip as a fragment ('Learning algorithm?'), never give the "
                 "answer away in the hook. The script ends by settling the question. The very next sentence is the PROMISE. Do not repeat the clip word for word.")
    if previous:
        user += "\nHooks already used (yours must be different in wording AND structure):\n- " + "\n- ".join(previous)
    user += "\nNever open with stock phrases like: " + ", ".join(STALE_OPENERS) + "."
    from vtuber import winners  # noqa: PLC0415
    if (playbook := winners.brief(winners.load())):   # what top shorts on our topics do this month
        user += "\n\n" + playbook
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    last: dict = {}
    probs: list[str] = []
    spare: tuple[int, dict] | None = None
    for _ in range(tries):
        last = ask(msgs, 2000)
        for k in ("hook", "script", "promise", "answer", "worst"):   # typography is mechanical: fix it here, don't spend a retry on it
            if isinstance(last.get(k), str):   # Orpheus refuses non-ASCII like U+2011 ("zero‑cost" killed run 47323217442)
                last[k] = re.sub(r"\s*,\s*,", ",", DASH.sub(", ", last[k].translate(TYPO)))
        probs = check(label(last), facts)
        if (why := stale(str(last.get("hook", "")), previous)):
            probs.append("hook not fresh: " + why)
        if not probs:
            probs = review(last, facts) + repeat_problems(last) + worst_problems(last)
            if not probs:
                return last
            if not any(x.startswith(("invented", ORDINARY)) for x in probs) and (spare is None or len(probs) < spare[0]):
                spare = (len(probs), last)          # follows every hard rule, only a matter of taste is left
        msgs = msgs[:2] + [{"role": "assistant", "content": json.dumps(last)},
                 {"role": "user", "content": "Fix these and reply with the full JSON again: " + "; ".join(probs)}]
    if spare:
        return spare[1]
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
    if (turn := (found or {}).get("turn")) and "SCRIPT:" in a.facts:      # a handwritten reel is spoken word for word:
        d |= {"script": f"{turn} {d['script']}", "hook": f"{turn} {d['hook']}"}     # this one line ties the clip to it
    if stitched and d.get("shape") != "stitch":
        d["shape"] = "stitch"
    print(f"shape: {d['shape']}\nhook: {d['hook']}\nviewer asks: {d['question']}\npromise: {d.get('promise')}\nanswer: {d['answer']}\ntwist: {d['twist']}\n\n{d['script']}")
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
