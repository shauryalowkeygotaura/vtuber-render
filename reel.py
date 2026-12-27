"""reel.py -- script in, finished avatar reel out (voice, lip sync, director, scenes, captions).

    doppler run -p philosopher-pipeline -c dev -- python reel.py --script scripts/dashboard-not-broken.txt

  1. voice      Groq Orpheus (default, --voice troy) or --tts edge; --audio uses a real take instead
  2. beats      performance.direct: Whisper + Groq emotion per sentence
  3. director   Groq picks spot / entrance / camera / arms / emotion per shot
  4. edit.json  written to edits/<name>.json: edit any line by hand and re-run with --edit
  5. compose    a cinematic scene per line (vtuber/scenes.py) + puppet + moves + rim + captions -> output/<name>.mp4
  6. soundtrack sound effects on the words + on the moves, voice kept clean (vtuber/soundtrack.py)

Audio-only preview of a plan (20 s instead of minutes):  python -m vtuber.soundtrack edits/<name>.json --print

Re-render a hand-edited plan without calling Groq again:
    python reel.py --edit edits/<name>.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

import talk
from vtuber import compose, director, lipsync, motion, performance
from vtuber.avatar import Rig

ROOT = Path(__file__).resolve().parent


def mouth_tracks(audio: Path, fps: int) -> tuple[list[float], list[float]]:
    lip = lipsync.visemes(lipsync.load_audio(str(audio)), fps)
    tl = motion.build(lip, [], fps)
    v = {k: np.asarray(tl["visemes"][k]) for k in ("aa", "ih", "ou", "ee", "oh")}
    open_ = np.minimum(1.0, v["aa"] + 0.8 * v["oh"] + 0.55 * v["ou"] + 0.45 * v["ih"] + 0.45 * v["ee"])
    widen = np.clip(v["ee"] + 0.6 * v["ih"] - v["ou"] - 0.6 * v["oh"], -1, 1)
    return [round(float(x), 3) for x in open_], [round(float(x), 3) for x in widen]


def speed_edit(edit: dict, factor: float, audio_out: Path) -> dict:
    """The same plan, `factor`x faster: voice re-timed (pitch kept), every timing divided,
    per-frame mouth tracks resampled. Lip sync and sound cues stay on their words."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(edit["audio"]), "-filter:a", f"atempo={factor}",
                        str(audio_out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"speed-up failed: {r.stderr[-300:]}")
    e = json.loads(json.dumps(edit))
    e["audio"] = str(audio_out)
    for b in e["beats"]:
        b["start"], b["end"] = round(b["start"] / factor, 3), round(b["end"] / factor, 3)
        if b.get("held"):
            b["held"] = round(b["held"] / factor, 3)
    for c in e.get("captions", []):
        c["start"], c["end"] = round(c["start"] / factor, 3), round(c["end"] / factor, 3)
    for k in ("mouth", "widen"):
        if e.get(k):
            old = np.asarray(e[k], dtype=float)
            n = max(1, int(round(len(old) / factor)))
            e[k] = [round(float(x), 3) for x in np.interp(np.arange(n) * factor, np.arange(len(old)), old)]
    return e


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--script", help="text or a .txt path")
    src.add_argument("--audio", help="a real voice take")
    src.add_argument("--edit", help="re-render an existing edits/*.json")
    ap.add_argument("--tts", choices=("orpheus", "edge"), default="orpheus",
                    help="orpheus = Groq Orpheus (default, expressive); edge = free Microsoft voice")
    ap.add_argument("--voice", help="orpheus: troy (default), austin, daniel...; edge: en-IN-PrabhatNeural")
    ap.add_argument("--speed", type=float, default=1.5,
                    help="voice tempo for new reels (1.5 = short-attention reel pace; pitch is kept)")
    ap.add_argument("--speedup", type=float,
                    help="with --edit: make an existing plan this many times faster (writes edits/<name>-x<F>.json)")
    ap.add_argument("--workers", type=int, help="parallel render processes (default: fits free RAM, max 6)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--background", choices=("take", "scenes", "explain", "none"),
                    help="scenes = a cinematic scene acts out every line, avatar under it (default); explain = drawn "
                         "word graphics; none = avatar only. A shot's own \"clip\" in the plan replaces its scene")
    ap.add_argument("--plan", action="store_true",
                    help="stop after writing edits/<name>.json, so shots can be given their own \"clip\" before --edit")
    ap.add_argument("--music", default=None,
                    help="music bed: funky, lofi, chiptune, hiphop, piano, auto (default), a file path, or none")
    ap.add_argument("--dry", action="store_true", help="no music / voice FX / SFX, just the voice")
    ap.add_argument("--stitch", help="trending clip (https URL or file) played first as the hook; "
                                     "the avatar's script is the twist (@robertmckeaveney stitch shape)")
    ap.add_argument("--name")
    a = ap.parse_args()

    (ROOT / "output").mkdir(exist_ok=True)
    (ROOT / "edits").mkdir(exist_ok=True)
    if a.edit:
        edit_path = Path(a.edit)
        edit = json.loads(edit_path.read_text(encoding="utf-8"))
        name = edit_path.stem
        if a.speedup and abs(a.speedup - 1) > 0.01:
            name = f"{name}-x{a.speedup:g}"
            edit = speed_edit(edit, a.speedup, ROOT / "output" / f"{name}.voice.wav")
            (ROOT / "edits" / f"{name}.json").write_text(json.dumps(edit, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"  plan -> edits/{name}.json ({a.speedup:g}x)")
    else:
        name = a.name or (Path(a.script).stem if a.script and Path(a.script).is_file() else
                          Path(a.audio).stem if a.audio else "reel")
        words = []
        if a.script:
            text = Path(a.script).read_text(encoding="utf-8") if Path(a.script).is_file() else a.script
            if a.tts == "orpheus":
                audio = ROOT / "output" / f"{name}.voice.wav"
                words = talk.synth_script(text, a.voice or "troy", audio)
            else:
                audio = ROOT / "output" / f"{name}.voice.mp3"
                words = talk.synth_edge(text, a.voice or "en-IN-PrabhatNeural", audio)
        else:
            audio = Path(a.audio)
        if a.speed and abs(a.speed - 1) > 0.01:   # whole-track tempo, pitch kept
            fast = audio.with_name(audio.stem + f".x{a.speed:g}.wav")
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-filter:a", f"atempo={a.speed}",
                                str(fast)], capture_output=True, text=True)
            if r.returncode == 0:
                audio = fast
                words = [(w, s_ / a.speed, e / a.speed) for w, s_, e in words]
            else:
                print(f"  speed-up failed, keeping normal tempo: {r.stderr[-200:]}", file=sys.stderr)
        beats = performance.direct(str(audio), use_llm=not a.no_llm, expressions=tuple(Rig.LOOKS))
        if not beats:
            print("no speech found in the audio", file=sys.stderr)
            return 1
        words = words or talk.words_from_beats(beats)
        if a.script:   # words and shots follow the script as written, not as Whisper heard it
            words = talk.respell(words, text)
            beats = talk.by_sentence(beats, words, text)
        shots = director.direct(beats, seed=a.seed, use_llm=not a.no_llm)
        mouth, widen = mouth_tracks(audio, compose.FPS)
        caps = talk.caption_chunks(words)
        edit = {"seed": a.seed, "audio": str(audio), "beats": shots,
                "captions": [{"text": c[0], "start": round(c[1], 3), "end": round(c[2], 3)} for c in caps],
                "mouth": mouth, "widen": widen,
                # the written script: scenes are cast and graphics spell names from it, not from Whisper's
                # transcript of the TTS ("Grok model", "Seal arrow VAD" for Silero in run 47376933674)
                "script": text if a.script else ""}
        edit_path = ROOT / "edits" / f"{name}.json"
        # beats first and readable; the long per-frame tracks last
        edit_path.write_text(json.dumps(edit, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"  plan -> {edit_path} ({len(shots)} shots)")
    if a.music:
        edit["music"] = None if a.music == "none" else {"file": a.music} if Path(a.music).is_file() else {"mood": a.music}
    if a.dry:
        edit["soundtrack"] = False
    if a.background:   # saved into the plan, so a later --edit re-render keeps it
        edit["background"] = a.background
    if a.background and not a.edit:
        edit_path.write_text(json.dumps(edit, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.plan:
        return 0
    clip = None
    if a.stitch:   # their clip is the question: it plays first, then the avatar answers in front of it
        from vtuber import stitch
        work = ROOT / "output" / f".{name}_stitch"
        work.mkdir(parents=True, exist_ok=True)
        clip = (stitch.fetch(a.stitch, work) if stitch.is_url(a.stitch) else Path(a.stitch)).resolve()
        dur, _ = stitch._probe(clip)
        # an already-trimmed clip (hookwriter --stitch) is used whole; a full video is cut at its first sentence
        cut, says = (dur, "") if 0 < dur <= stitch.TRIMMED_MAX else stitch.analyse(clip, work)
        if edit.get("beats"):
            # The avatar must already be standing there on the first frame. The director's loud shot-0 entrance
            # (drop_from_sky...) showed only his feet right after the cut (run 47352894388).
            first = edit["beats"][0]
            first["enter"] = "none"
            if edit.get("background", "take") == "take":   # one take: it carries on from the clip's last frame
                edit["take_clip"] = {"path": str(clip), "cut": cut}
            elif not first.get("clip"):   # same shot, muted, behind the reply: it reads as a reaction to THAT clip
                first["clip"], first["clip_from"] = str(clip), max(0.0, cut - (first["end"] - first["start"]) - 0.4)
    edit.setdefault("background", "take")
    out = compose.render(edit, ROOT / "output" / f"{name}.mp4", workers=a.workers)
    if clip:   # their clip first, hard cut to the avatar
        twist = out.with_name(f"{name}.twist.mp4")
        out.replace(twist)
        stitch.prepend(clip, cut, twist, out)
        print(f"  stitch: {cut:.1f}s of the clip first ({says[:80]!r})")
    print(f"  video -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
