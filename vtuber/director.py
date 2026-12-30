"""director.py -- Groq picks the moves, rules keep it watchable, code does the motion.

Input: timed beats from performance.direct ([{start, end, text, expression, intensity}]).
Output: edit.json beats with spot / enter / camera / arms, ready for compose.

Groq only chooses names from fixed menus (the part language models are good at).
Every answer is whitelist-checked; a bad or missing answer falls back to the
rules below, so a render never depends on the LLM behaving.
"""
from __future__ import annotations

import json
import random
import re
import sys

from vtuber import groq_pool, moves
from vtuber.soundtrack import CUES
from vtuber.mechhand import TOOLS
from vtuber.avatar import Rig

MAX_SHOT = 3.2   # seconds; longer beats are cut into two shots so the frame keeps moving

SYSTEM = f"""You direct a fast, funny vertical reel starring a cartoon avatar (a manhwa-style guy in a white shirt
and black tie, with robot hands). For EACH numbered line, choose:
- spot: one of {moves.DIRECTOR_SPOTS}
- enter: one of {list(moves.ENTRANCES)}  (how he appears for this shot; "none" = he's already there)
- camera: one of {list(moves.CAMERAS)}
- arms: one of {list(moves.ARMS)}
- emotion: one of {list(Rig.LOOKS)}
- hand: "none" or a robot-hand tool that swaps in, ONLY when the line clearly earns it:
  {"; ".join(f"{k} = {v}" for k, v in TOOLS.items())}. Use it on at most a third of the lines.
- sound: a sound effect that plays what the line SAYS (like a party popper on a win), one of:
  {"; ".join(f"{k} = {v[1]}" for k, v in CUES.items())}; or "none". Only when a word in the line clearly
  earns it; about half the lines, never the same sound on neighbouring lines. His voice itself stays clean.
Rules: the first line is the hook, make it loud (drop_from_sky or spin_in, zoom_punch or shake_heavy).
Match arms to meaning (pointing at the viewer for "you", shrug for doubt, flex for wins, fan_spin for hype,
thumbs_up for approval, wave for hello/bye). Vary everything: never repeat an entrance or spot back to back.
Reply JSON: {{"shots": [{{"i": 0, "spot": ..., "enter": ..., "camera": ..., "arms": ..., "emotion": ..., "hand": ..., "sound": ...}}]}}"""


HELD = 0.3    # a pause this long is no breath


def _split(beats: list[dict]) -> list[dict]:
    out = []
    for b in beats:
        n = max(1, round((b["end"] - b["start"]) / MAX_SHOT))
        words = b["text"].split()
        for k in range(n):
            s = b["start"] + (b["end"] - b["start"]) * k / n
            e = b["start"] + (b["end"] - b["start"]) * (k + 1) / n
            part = " ".join(words[len(words) * k // n: len(words) * (k + 1) // n])
            out.append({**b, "start": round(s, 3), "end": round(e, 3), "text": part or b["text"], "cont": k > 0})
    return out


def _ask(shots: list[dict]) -> dict[int, dict]:
    lines = "\n".join(f"{i}: {s['text']}" for i, s in enumerate(shots))
    try:
        resp = groq_pool.chat(groq_pool.SMART,
                              messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": lines}],
                              max_tokens=min(4000, 120 + 90 * len(shots)),
                              response_format={"type": "json_object"}, require_content=True)
        data = json.loads(resp.choices[0].message.content)
        got = data.get("shots", []) if isinstance(data, dict) else []
        return {int(g["i"]): g for g in got if isinstance(g, dict) and str(g.get("i", "")).isdigit()}
    except Exception as e:  # noqa: BLE001 - rules take over
        print(f"  director: Groq unavailable ({str(e)[:120]}); rules only", file=sys.stderr)
        return {}


def direct(beats: list[dict], seed: int = 7, use_llm: bool = True) -> list[dict]:
    rng = random.Random(seed)
    shots = _split(beats)
    # shots must tile the timeline: a pause between sentences belongs to the shot before it,
    # otherwise the next shot's entrance (e.g. drop_from_sky) sits off-screen through the gap
    for a, b in zip(shots, shots[1:]):
        if b["start"] - a["end"] >= HELD and re.search(r"\bcomment\b", " ".join(s["text"] for s in shots[-3:]), re.I):
            a["held"], a["gap"] = a["end"], b["start"] - a["end"]    # the voice stops on purpose here (talk.HOLD_S), right before the answer
        a["end"] = b["start"]
    pauses = [s for s in shots if s.get("held")]
    first = [i for i, s in enumerate(shots) if not s.get("cont")]      # where each sentence starts
    c = next((n for n, i in enumerate(first) if i >= len(shots) - 3 and re.search(r"\bcomment\b", shots[i]["text"], re.I)), None)
    before = shots[first[c - 1] - 1] if c and c > 1 else None          # the shot right before the answer, the last sentence but one
    right = before if before in pauses else max(pauses, key=lambda x: x["gap"], default=None)
    for s in pauses:                             # one pause is on purpose; a slow "that's fine." early on was longer once (30 Dec)
        if s is not right:
            del s["held"]
    if shots:
        shots[0]["start"] = 0.0
    picks = _ask(shots) if use_llm else {}
    out, prev = [], {}
    for i, s in enumerate(shots):
        g = picks.get(i, {})
        b = {"start": s["start"], "end": s["end"], "text": s["text"], **({"cont": True} if s.get("cont") else {}),
             **({"held": s["held"]} if s.get("held") else {})}
        b["emotion"] = g.get("emotion") if g.get("emotion") in Rig.LOOKS else \
            s.get("expression") if s.get("expression") in Rig.LOOKS else "neutral"
        b["spot"] = g.get("spot") if g.get("spot") in moves.DIRECTOR_SPOTS else rng.choice(moves.DIRECTOR_SPOTS)
        b["enter"] = g.get("enter") if g.get("enter") in moves.ENTRANCES else rng.choice(moves.ENTRANCES[:-1])
        b["camera"] = g.get("camera") if g.get("camera") in moves.CAMERAS else rng.choice(moves.CAMERAS)
        b["arms"] = g.get("arms") if g.get("arms") in moves.ARMS else rng.choice(moves.ARMS)
        b["hand"] = g.get("hand") if g.get("hand") in TOOLS else "none"
        # a swap only lands if it's rare: never two shots in a row, never the same tool within ~5 s
        if b["hand"] != "none" and prev and (prev.get("hand") != "none" or
                                             any(o.get("hand") == b["hand"] and s["start"] - o["start"] < 5
                                                 for o in out)):
            b["hand"] = "none"
        # meaning sound; "auto" = soundtrack keyword rules decide. Voice FX are not the director's call.
        b["cue"] = g.get("sound") if g.get("sound") in CUES or g.get("sound") == "none" else "auto"
        # ── rules layer ─────────────────────────────────────────────────────
        if i == 0:   # hook: loud entrance, hard camera
            if b["enter"] not in ("drop_from_sky", "spin_in", "pop_in_left", "pop_in_right"):
                b["enter"] = "drop_from_sky"
            if b["camera"] not in ("zoom_punch", "shake_heavy"):
                b["camera"] = "zoom_punch"
        if prev:
            if b["enter"] == prev["enter"] and b["enter"] != "none":
                b["enter"] = rng.choice([e for e in moves.ENTRANCES[:-1] if e != prev["enter"]])
            if b["spot"] == prev["spot"]:
                b["spot"] = rng.choice([p for p in moves.DIRECTOR_SPOTS if p != prev["spot"]])
        if s.get("cont"):     # second half of a long line: new framing only
            if b["enter"] in ("drop_from_sky", "spin_in"):
                b["enter"] = rng.choice(["slide_in_left", "slide_in_right", "pop_in_left", "pop_in_right"])
        if s.get("held"):         # no joke sounds and no waving on the worst moment
            b["cue"], b["emotion"], b["camera"], b["arms"] = "none", "sad", "slow_push", "none"
        if prev.get("held"):      # the answer lands in silence, with nothing on top of it
            b["cue"] = "none"
        if i == len(shots) - 1:   # end on a spike
            b["camera"] = "shake_heavy" if b["camera"] in ("none", "slow_push") else b["camera"]
        out.append(b)
        prev = b
    return out
